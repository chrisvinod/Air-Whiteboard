import logging
import math
from collections import deque
from dataclasses import dataclass, field, replace
from enum import Enum

from air_whiteboard.config.settings import CANVAS_HEIGHT, GestureSettings, SmoothingSettings
from air_whiteboard.gestures.both_palms import (
    BothPalms, BothPalmsDetector, is_open_hand, is_open_left_palm,
)
from air_whiteboard.gestures.change import ChangeDetector
from air_whiteboard.gestures.fingers import (
    COLOUR_POSES, Fingers, Pose, can_keep_erasing, can_start_drawing, is_pointing,
    measure_fingers, pose_changed, reason_to_stop, recognise_pose,
)
from air_whiteboard.gestures.fist import FistDetector, Spot
from air_whiteboard.gestures.retreat import RetreatDetector
from air_whiteboard.tracking.landmarks import palm_tilt_deg
from air_whiteboard.tracking.selection import HandResult, HandStatus
from air_whiteboard.tracking.smoothing import OneEuroFilter, Point

log = logging.getLogger(__name__)


class GestureState(Enum):
    NO_HAND = "No hand"
    UNRELIABLE = "Unreliable tracking"
    NEUTRAL = "Neutral"
    DRAWING = "Drawing"
    RED = "Red selection"
    GREEN = "Green selection"
    YELLOW = "Yellow selection"
    ERASER_READY = "Eraser ready"
    ERASING = "Erasing"
    UNDO = "Undo"
    CLEAR_READY = "Keep both palms open to clear all"
    CLEAR_ALL = "Clear All"


COLOUR_STATES = {
    Pose.RED: GestureState.RED, Pose.GREEN: GestureState.GREEN, Pose.YELLOW: GestureState.YELLOW,
}


@dataclass(frozen=True)
class StartStroke:
    point: Point


@dataclass(frozen=True)
class AddPoint:
    point: Point
    changing: bool = False


@dataclass(frozen=True)
class EndStroke:
    pass


@dataclass(frozen=True)
class SelectColour:
    name: str


@dataclass(frozen=True)
class EraseTo:
    point: Point


@dataclass(frozen=True)
class EndErase:
    pass


@dataclass(frozen=True)
class Undo:
    pass


@dataclass(frozen=True)
class ClearAll:
    pass


Action = StartStroke | AddPoint | EndStroke | SelectColour | EraseTo | EndErase | Undo | ClearAll


@dataclass(frozen=True)
class GestureResult:
    state: GestureState
    cursor: Point | None = None
    eraser: Point | None = None
    actions: list[Action] = field(default_factory=list)
    doubtful_points: list[Point] = field(default_factory=list)


class GestureMachine:
    def __init__(
        self, gestures: GestureSettings, smoothing: SmoothingSettings, canvas_aspect: float
    ):
        self._limits = gestures
        self._canvas_aspect = canvas_aspect
        self._filter = OneEuroFilter(smoothing)
        self._palm_filter = OneEuroFilter(smoothing)
        self._retreat = RetreatDetector(gestures)
        self._change = ChangeDetector(gestures)
        self._drawing = False
        self._ink_from: float | None = None
        self._switched = False
        self._split: float | None = None
        self._seen_released = False
        self._changing_points = 0
        self._eraser_shown = False
        self._erasing = False
        self._palm_path: deque[tuple[float, Point]] = deque()
        self._not_erasing_since: float | None = None
        self._pose: Pose | None = None
        self._pose_since = 0.0
        self._selected_pose: Pose | None = None
        self._both_palms = BothPalmsDetector(gestures)
        self.right_hand_open = False
        self._fist = FistDetector(gestures)
        self._fist_state: GestureState | None = None
        self._palm_blocked = False
        self._after_undo = False
        self._other_gesture_since: float | None = None
        self._last_seen = 0.0
        self._open_since: float | None = None
        self._not_open_since: float | None = None
        self._forget_timers()

    def _forget_timers(self) -> None:
        self._ready_since: float | None = None
        self._waiting_splits: list[float] = []
        self._leaving_since: float | None = None
        self._loose_since: float | None = None
        self._retreating_since: float | None = None
        self._retreat_points: list[AddPoint] = []
        self._leaving_points: list[AddPoint] = []

    def interrupt(self) -> list[Action]:
        actions = self._end_stroke("tracking lost") + self._end_erase("tracking lost")
        self._filter.reset()
        self._palm_filter.reset()
        self._retreat.reset()
        self._split = None
        self._seen_released = False
        self._pose = None
        self._selected_pose = None
        self._open_since = None
        self._fist.reset()
        self._both_palms.reset()
        self.right_hand_open = False
        self._fist_state = None
        self._other_gesture_since = None
        return actions

    def _end_stroke(self, reason: str, pulled_back: bool = False) -> list[Action]:
        kept = [] if pulled_back else self._retreat_points
        dropped = len(self._leaving_points) + len(self._retreat_points) - len(kept)
        self._forget_timers()
        if not self._drawing:
            return []
        self._drawing = False
        self._seen_released = False
        if self._ink_from is not None:
            self._ink_from = None
            log.info("Drawing cancelled before any ink: %s", reason)
            return []
        log.info("Stroke ended: %s. Last points dropped: %d",
                 reason, max(dropped, self._changing_points))
        return [*kept, EndStroke()]

    def process(self, hand: HandResult) -> GestureResult:
        if hand.status is not HandStatus.OK or hand.cursor is None:
            nothing_there = hand.status in (HandStatus.NO_HAND, HandStatus.LEFT_HAND)
            state = GestureState.NO_HAND if nothing_there else GestureState.UNRELIABLE
            return GestureResult(state, actions=self.interrupt())

        if hand.timestamp - self._last_seen > self._limits.forget_hand_s:
            self._palm_blocked = False
        self._last_seen = hand.timestamp
        point = self._filter.smooth(self._canvas_units(hand.cursor), hand.timestamp)
        palm = self._palm_filter.smooth(self._canvas_units(hand.palm), hand.timestamp)
        closeness = self._retreat.update(hand.closeness, hand.timestamp)
        if not hand.stable:
            return GestureResult(GestureState.UNRELIABLE)

        now = measure_fingers(hand.world)
        turned = palm_tilt_deg(hand.world)
        self._split = now.split if self._split is None else (self._split + now.split) / 2
        averaged = replace(now, split=self._split)
        undo = self._fist.update(now, Spot(hand.timestamp, *hand.palm_in_picture, hand.closeness))
        self.right_hand_open = is_open_hand(now, self._limits)
        open_for = self._open_time(self.right_hand_open, hand.timestamp)
        if self._drawing:
            stop_reason = reason_to_stop(averaged, turned, self._limits)
            new = AddPoint(point, self._change.update(now, hand.timestamp))
            self._changing_points = self._changing_points + 1 if new.changing else 0
            return self._continue_drawing(new, stop_reason, closeness, hand.timestamp)
        left_open = hand.left_world is not None and is_open_left_palm(hand.left_world, self._limits)
        both = self._both_palms.update(self.right_hand_open and left_open, hand.timestamp)
        if both is not BothPalms.NO:
            return self._handle_both_palms(both)
        if self._eraser_shown:
            return self._continue_erasing(palm, averaged, hand.timestamp)
        if pose_changed(averaged, self._limits) is not None:
            self._seen_released = True

        pose = recognise_pose(averaged, self._limits)
        if pose is not self._pose:
            self._pose, self._pose_since = pose, hand.timestamp
        held = hand.timestamp - self._pose_since
        if pose is not self._selected_pose and held >= self._limits.gesture_release_s:
            self._selected_pose = None
        if self._fist.closed:
            return self._handle_fist(undo)
        needed = self._limits.palm_always_s
        if self._palm_blocked and self._after_undo:
            needed = self._limits.palm_after_undo_s
        if open_for >= needed:
            self._palm_blocked = False
            return self._show_eraser(palm, hand.timestamp)
        self._fist_state = None
        self._watch_for_other_gesture(averaged, hand.timestamp)
        if pose in COLOUR_POSES:
            return self._show_colour(pose, held, point if pose is Pose.YELLOW else None)
        if pose is Pose.OPEN_PALM and self._palm_blocked:
            self._forget_timers()
            return GestureResult(GestureState.NEUTRAL)
        if pose is Pose.OPEN_PALM:
            return self._wait_for_eraser(palm, held, hand.timestamp)
        return self._wait_for_drawing(point, now, turned, closeness, hand.timestamp)

    def _canvas_units(self, position: Point) -> Point:
        x, y = position
        return x * self._canvas_aspect * CANVAS_HEIGHT, y * CANVAS_HEIGHT

    def _handle_both_palms(self, both: BothPalms) -> GestureResult:
        self._forget_timers()
        actions = self._end_erase("second palm")
        self._open_since = None
        self._palm_blocked = True
        self._other_gesture_since = None
        if both is BothPalms.CLEAR:
            actions.append(ClearAll())
            self._after_undo = False
            self._switched = True
        state = GestureState.CLEAR_READY if both is BothPalms.HOLDING else GestureState.CLEAR_ALL
        return GestureResult(state, actions=actions)

    def _handle_fist(self, undo: bool) -> GestureResult:
        self._forget_timers()
        if not self._palm_blocked:
            self._after_undo = False
        self._palm_blocked = True
        self._other_gesture_since = None
        if undo:
            self._fist_state = GestureState.UNDO
            self._switched = True
            self._after_undo = True
            return GestureResult(GestureState.UNDO, actions=[Undo()])
        return GestureResult(self._fist_state or GestureState.NEUTRAL)

    def _watch_for_other_gesture(self, fingers: Fingers, now: float) -> None:
        limits = self._limits
        pointing = (
            fingers.index >= limits.extended_reach
            and max(fingers.ring, fingers.pinky) <= limits.folded_reach
        )
        if not pointing:
            self._other_gesture_since = None
        elif self._other_gesture_since is None:
            self._other_gesture_since = now
        elif now - self._other_gesture_since >= limits.other_gesture_s:
            self._palm_blocked = False
        if self._selected_pose is not None:
            self._palm_blocked = False

    def _show_colour(self, pose: Pose, held: float, pointer: Point | None) -> GestureResult:
        self._forget_timers()
        if pose is self._selected_pose:
            return GestureResult(COLOUR_STATES[pose], pointer)
        if held < self._limits.colour_hold_s:
            return GestureResult(GestureState.NEUTRAL, pointer)
        self._selected_pose = pose
        self._switched = True
        self._fist.another_gesture_used()
        log.info("Colour selected: %s", pose.value)
        return GestureResult(COLOUR_STATES[pose], pointer, actions=[SelectColour(pose.value)])

    def _wait_for_eraser(self, palm: Point, held: float, now: float) -> GestureResult:
        self._forget_timers()
        if held < self._limits.eraser_hold_s:
            return GestureResult(GestureState.NEUTRAL)
        return self._show_eraser(palm, now)

    def _open_time(self, is_open: bool, now: float) -> float:
        if is_open:
            self._not_open_since = None
            if self._open_since is None:
                self._open_since = now
        elif self._not_open_since is None:
            self._not_open_since = now
        if self._not_open_since is not None and (
            now - self._not_open_since >= self._limits.gesture_release_s
        ):
            self._open_since = None
        return 0.0 if self._open_since is None else now - self._open_since

    def _show_eraser(self, palm: Point, now: float) -> GestureResult:
        self._forget_timers()
        self._eraser_shown = True
        self._switched = True
        self._not_erasing_since = None
        self._palm_path = deque([(now, palm)])
        return GestureResult(GestureState.ERASER_READY, eraser=palm)

    def _continue_erasing(self, palm: Point, fingers: Fingers, now: float) -> GestureResult:
        state = GestureState.ERASING if self._erasing else GestureState.ERASER_READY
        if not can_keep_erasing(fingers, self._limits):
            if self._not_erasing_since is None:
                self._not_erasing_since = now
            if now - self._not_erasing_since < self._limits.gesture_release_s:
                return GestureResult(state, eraser=palm)
            return GestureResult(GestureState.NEUTRAL, actions=self._end_erase("hand closed"))
        self._not_erasing_since = None
        if self._erasing:
            return GestureResult(state, eraser=palm, actions=[EraseTo(palm)])

        self._palm_path.append((now, palm))
        while now - self._palm_path[0][0] > self._limits.eraser_move_time_s:
            self._palm_path.popleft()
        start = self._palm_path[0][1]
        if math.dist(start, palm) < self._limits.eraser_move_distance:
            return GestureResult(state, eraser=palm)
        self._erasing = True
        log.info("Erasing started")
        return GestureResult(
            GestureState.ERASING, eraser=palm, actions=[EraseTo(start), EraseTo(palm)]
        )

    def _end_erase(self, reason: str) -> list[Action]:
        was_erasing, self._erasing = self._erasing, False
        if self._eraser_shown:
            self._eraser_shown = False
            self._pose = None
        if not was_erasing:
            return []
        self._fist.ignore_next(self._last_seen)
        log.info("Erasing ended: %s", reason)
        return [EndErase()]

    def _wait_for_drawing(
        self, point: Point, fingers: Fingers, turned: float, closeness: float, now: float
    ) -> GestureResult:
        pointer = point if is_pointing(fingers, self._limits) else None
        if self._ready_since is None:
            ready = can_start_drawing(fingers, turned, self._limits)
        else:
            ready = reason_to_stop(fingers, turned, self._limits) is None
        if not ready or not self._seen_released or closeness < self._limits.retreat_certain:
            self._forget_timers()
            return GestureResult(GestureState.NEUTRAL, pointer)
        if self._ready_since is None:
            self._ready_since = now
        self._waiting_splits.append(fingers.split)
        if now - self._ready_since < self._limits.drawing_hold_s:
            return GestureResult(GestureState.NEUTRAL, pointer)
        average = sum(self._waiting_splits) / len(self._waiting_splits)
        if average > self._limits.fingers_joined:
            self._forget_timers()
            return GestureResult(GestureState.NEUTRAL, pointer)
        self._forget_timers()
        self._drawing = True
        self._fist.another_gesture_used()
        limits = self._limits
        self._ink_from = now + (
            limits.ink_delay_after_switch_s if self._switched else limits.ink_delay_s
        )
        self._split = average
        self._change.reset()
        self._changing_points = 0
        self._palm_blocked = False
        log.info("Drawing locked (split %.2f)", average)
        return GestureResult(GestureState.DRAWING, point)

    def _continue_drawing(
        self, new: AddPoint, stop_reason: str | None, closeness: float, now: float
    ) -> GestureResult:
        point = new.point
        if closeness < self._limits.retreat_certain:
            return GestureResult(
                GestureState.NEUTRAL, point,
                actions=self._end_stroke("hand pulled back", pulled_back=True),
            )
        if stop_reason is not None:
            if self._leaving_since is None:
                self._leaving_since = now
            if now - self._leaving_since >= self._limits.drawing_release_s:
                return GestureResult(
                    GestureState.NEUTRAL, point, actions=self._end_stroke(stop_reason)
                )
            self._leaving_points.append(new)
            return GestureResult(
                GestureState.DRAWING, point, doubtful_points=[p.point for p in self._retreat_points]
            )
        self._leaving_since = None
        if self._ink_from is not None:
            if now < self._ink_from:
                return GestureResult(GestureState.DRAWING, point)
            self._ink_from = None
            self._switched = False
            self._leaving_points.clear()
            return GestureResult(GestureState.DRAWING, point, actions=[StartStroke(point)])
        if self._split < self._limits.fingers_loose:
            self._loose_since = None
        elif self._loose_since is None:
            self._loose_since = now
        elif now - self._loose_since >= self._limits.loose_time_s:
            reason = f"fingers no longer fully joined ({self._split:.2f})"
            return GestureResult(GestureState.NEUTRAL, point, actions=self._end_stroke(reason))
        self._retreat_points += [*self._leaving_points, new]
        self._leaving_points.clear()

        if closeness >= self._limits.retreat_suspected:
            self._retreating_since = None
        elif self._retreating_since is None:
            self._retreating_since = now
        if (
            self._retreating_since is not None
            and now - self._retreating_since < self._limits.retreat_window_s
        ):
            return GestureResult(
                GestureState.DRAWING, point, doubtful_points=[p.point for p in self._retreat_points]
            )
        actions = list(self._retreat_points)
        self._retreat_points.clear()
        return GestureResult(GestureState.DRAWING, point, actions=actions)
