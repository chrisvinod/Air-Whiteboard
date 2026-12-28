import logging
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import cv2
import numpy as np

from air_whiteboard.config.settings import CameraSettings

log = logging.getLogger(__name__)


class CameraError(RuntimeError):
    pass


class FrameTimeout(CameraError):
    pass


@dataclass(frozen=True)
class Frame:
    image: np.ndarray
    timestamp: float


def available_backends() -> list[tuple[str, int]]:
    if sys.platform == "win32":
        return [("DirectShow", cv2.CAP_DSHOW), ("Media Foundation", cv2.CAP_MSMF)]
    return [("Default", cv2.CAP_ANY)]


def quiet_opencv() -> None:
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)


class Camera:
    def __init__(self, capture, name: str, settings: CameraSettings):
        self.name = name
        self._capture = capture
        self._settings = settings
        self._condition = threading.Condition()
        self._latest: Frame | None = None
        self._failed = False
        self._stopping = False
        self._thread = threading.Thread(target=self._read_loop, name="camera", daemon=True)
        self._thread.start()

    def _read_loop(self) -> None:
        last_good = time.perf_counter()
        previous: np.ndarray | None = None
        try:
            while not self._stopping:
                ok, image = self._capture.read()
                now = time.perf_counter()
                if ok and image is not None and not np.array_equal(image, previous):
                    last_good = now
                    previous = image
                    with self._condition:
                        self._latest = Frame(image, now)
                        self._condition.notify()
                elif now - last_good > self._settings.lost_after_s:
                    log.warning("%s stopped: %s", self.name,
                                "it only repeats an old picture" if ok else "no pictures arrive")
                    break
                else:
                    time.sleep(0.01)
        except Exception:
            log.exception("Reading from %s failed", self.name)
        finally:
            self._capture.release()
            with self._condition:
                self._failed = True
                self._latest = None
                self._condition.notify()

    def next_frame(self, timeout_s: float) -> Frame:
        with self._condition:
            self._condition.wait_for(lambda: self._latest or self._failed, timeout_s)
            frame, self._latest = self._latest, None
            failed = self._failed
        if frame is None and not failed:
            raise FrameTimeout(f"{self.name} sent no picture for {timeout_s:.1f} s.")
        if frame is None:
            raise CameraError(f"{self.name} stopped sending pictures.")
        return frame

    def close(self) -> None:
        self._stopping = True
        self._thread.join(timeout=3.0)
        if self._thread.is_alive():
            log.warning("%s is still busy and will be released when its driver answers", self.name)


def open_one(index: int, backend_name: str, backend: int, settings: CameraSettings) -> Camera:
    name = f"Camera {index} ({backend_name})"
    capture = cv2.VideoCapture(index, backend)
    if not capture.isOpened():
        capture.release()
        raise CameraError(f"{name} is not available.")
    capture.set(cv2.CAP_PROP_FRAME_WIDTH, settings.width)
    capture.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.height)
    capture.set(cv2.CAP_PROP_FPS, settings.fps)
    camera = Camera(capture, name, settings)
    try:
        camera.next_frame(settings.first_frame_timeout_s)
        camera.next_frame(settings.first_frame_timeout_s)
    except CameraError:
        camera.close()
        raise
    return camera


def open_camera(
    settings: CameraSettings, still_wanted: Callable[[], bool] = lambda: True
) -> Camera:
    others = [i for i in range(settings.max_index + 1) if i != settings.index]
    for index in [settings.index, *others]:
        for backend_name, backend in available_backends():
            if not still_wanted():
                raise CameraError("The webcam is no longer needed.")
            try:
                camera = open_one(index, backend_name, backend, settings)
            except CameraError as error:
                log.info("%s", error)
            else:
                log.info("Using %s", camera.name)
                return camera
    raise CameraError("No working webcam was found.")
