import logging
import threading
import time
from dataclasses import dataclass

from PySide6.QtCore import QThread, Signal

from air_whiteboard.camera.capture import CameraError, FrameTimeout, open_camera
from air_whiteboard.config.settings import Settings
from air_whiteboard.gestures.state_machine import Action, GestureMachine, GestureResult
from air_whiteboard.tracking.landmarks import RawHand
from air_whiteboard.tracking.selection import HandResult, HandSelector
from air_whiteboard.tracking.tracker import HandTracker
from air_whiteboard.utils.paths import MODEL_FILENAME, asset_path

log = logging.getLogger(__name__)

TRACKER_ATTEMPTS = 3
HEALTHY_AFTER_S = 10.0


@dataclass(frozen=True)
class TrackingUpdate:
    result: HandResult
    gesture: GestureResult
    raw_hands: list[RawHand]
    picture_size: tuple[int, int]
    tracking_ms: float
    age_ms: float
    following: bool


class TrackingWorker(QThread):
    update_ready = Signal()
    status_changed = Signal(str)
    camera_checked = Signal(bool)
    failed = Signal(str)

    def __init__(self, settings: Settings, canvas_aspect: float, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._canvas_aspect = canvas_aspect
        self._lock = threading.Condition()
        self._stopping = False
        self._active = True
        self._session = 0
        self._latest: TrackingUpdate | None = None
        self._actions: list[Action] = []

    def take_all(self) -> tuple[TrackingUpdate | None, list[Action]]:
        with self._lock:
            update, self._latest = self._latest, None
            actions, self._actions = self._actions, []
        return update, actions

    def pause(self) -> None:
        self._change_session(active=False)

    def resume(self) -> None:
        self._change_session(active=True)

    def _change_session(self, active: bool) -> None:
        with self._lock:
            if active == self._active:
                return
            self._active = active
            self._session += 1
            self._latest = None
            self._actions = []
            self._lock.notify_all()

    def stop(self) -> bool:
        with self._lock:
            self._stopping = True
            self._lock.notify_all()
        if self.wait(30_000):
            return True
        log.error("The tracking thread did not stop in time")
        return False

    def _is_current(self, session: int) -> bool:
        with self._lock:
            return self._active and session == self._session and not self._stopping

    def _wait(self, session: int, seconds: float) -> None:
        with self._lock:
            self._lock.wait_for(
                lambda: self._stopping or not self._active or session != self._session, seconds
            )

    def _wait_for_session(self, not_this_one: int | None) -> int | None:
        with self._lock:
            self._lock.wait_for(
                lambda: self._stopping or (self._active and self._session != not_this_one)
            )
            return None if self._stopping else self._session

    def run(self) -> None:
        tracker: HandTracker | None = None
        failures = 0
        given_up: int | None = None
        try:
            while (session := self._wait_for_session(given_up)) is not None:
                started = time.perf_counter()
                try:
                    if tracker is None:
                        self.status_changed.emit("Tracking initialising")
                        tracker = HandTracker(asset_path(MODEL_FILENAME), self._settings.tracking)
                    self._run_session(tracker, session)
                    failures = 0
                except Exception as error:
                    log.exception("Hand tracking failed")
                    if tracker is not None:
                        self._close_tracker(tracker)
                        tracker = None
                    if time.perf_counter() - started > HEALTHY_AFTER_S:
                        failures = 0
                    failures += 1
                    if failures < TRACKER_ATTEMPTS:
                        self.status_changed.emit("Hand tracking failed - trying again")
                        self._wait(session, self._settings.camera.retry_every_s)
                    else:
                        self.failed.emit(f"Hand tracking does not work: {error}")
                        failures, given_up = 0, session
        finally:
            if tracker is not None:
                self._close_tracker(tracker)

    @staticmethod
    def _close_tracker(tracker: HandTracker) -> None:
        try:
            tracker.close()
        except Exception:
            log.exception("MediaPipe could not be closed cleanly")

    def _run_session(self, tracker: HandTracker, session: int) -> None:
        machine = GestureMachine(
            self._settings.gestures, self._settings.smoothing, self._canvas_aspect
        )
        while self._is_current(session):
            try:
                self._track_until_camera_lost(tracker, machine, session)
            except CameraError as error:
                self._publish(session, None, machine.interrupt())
                if not self._is_current(session):
                    break
                log.warning("%s", error)
                self.status_changed.emit("Webcam unavailable - retrying")
                self.camera_checked.emit(False)
                self._wait(session, self._settings.camera.retry_every_s)
        log.info("Webcam released")

    def _publish(
        self, session: int, update: TrackingUpdate | None, actions: list[Action]
    ) -> None:
        with self._lock:
            if session != self._session:
                return
            nothing_waiting = self._latest is None
            self._latest = update
            self._actions += actions
        if nothing_waiting:
            self.update_ready.emit()

    def _track_until_camera_lost(
        self, tracker: HandTracker, machine: GestureMachine, session: int
    ) -> None:
        camera = open_camera(self._settings.camera, lambda: self._is_current(session))
        try:
            if not self._is_current(session):
                return
            self.status_changed.emit(f"Ready - {camera.name}")
            self.camera_checked.emit(True)
            selector = HandSelector(
                self._settings.tracking, self._settings.mapping, self._canvas_aspect
            )
            last_picture = time.perf_counter()
            while self._is_current(session):
                try:
                    frame = camera.next_frame(self._settings.tracking.max_frame_gap_s)
                except FrameTimeout:
                    self._publish(session, None, machine.interrupt())
                    self.status_changed.emit("Hand Not Detected")
                    if time.perf_counter() - last_picture > self._settings.camera.lost_after_s:
                        raise
                    continue
                last_picture = time.perf_counter()
                self._handle_frame(frame, tracker, selector, machine, session)
        finally:
            camera.close()

    def _handle_frame(self, frame, tracker, selector, machine, session: int) -> None:
        height, width = frame.image.shape[:2]
        started = time.perf_counter()
        hands = tracker.find_hands(frame.image, frame.timestamp)
        finished = time.perf_counter()
        result = selector.process(hands, frame.timestamp, width / height)
        gesture = machine.process(result)
        tracker.look_for_both = machine.right_hand_open
        self._publish(session, TrackingUpdate(
            result=result,
            gesture=gesture,
            raw_hands=hands,
            picture_size=(width, height),
            tracking_ms=(finished - started) * 1000,
            age_ms=(finished - frame.timestamp) * 1000,
            following=tracker.following,
        ), gesture.actions)
