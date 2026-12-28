import logging
from collections.abc import Callable
from dataclasses import dataclass

from air_whiteboard.utils.paths import MODEL_FILENAME, asset_path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def check_opencv() -> str:
    import cv2
    import numpy as np

    picture = cv2.cvtColor(np.zeros((8, 8, 3), np.uint8), cv2.COLOR_BGR2RGB)
    if picture.shape != (8, 8, 3) or not hasattr(cv2, "VideoCapture"):
        raise RuntimeError("OpenCV gives wrong results")
    return cv2.__version__


def check_mediapipe() -> str:
    import mediapipe
    from mediapipe.tasks.python import vision

    if not hasattr(vision, "HandLandmarker"):
        raise RuntimeError("this version has no hand landmarker")
    return mediapipe.__version__


def check_model() -> str:
    from air_whiteboard.config.settings import TrackingSettings
    from air_whiteboard.tracking.tracker import MediaPipeDetector, read_model

    path = asset_path(MODEL_FILENAME)
    if not path.is_file():
        raise RuntimeError(f"the file is missing: {path}")
    model = read_model(path)
    MediaPipeDetector(model, TrackingSettings(), hands_to_find=1).close()
    return f"{len(model) / 1_000_000:.1f} MB"


CHECKS: tuple[tuple[str, Callable[[], str]], ...] = (
    ("OpenCV", check_opencv),
    ("MediaPipe", check_mediapipe),
    ("Hand model", check_model),
)


def run_check(name: str, check: Callable[[], str]) -> CheckResult:
    try:
        detail = check()
    except Exception as error:
        log.exception("Startup check failed: %s", name)
        return CheckResult(name, False, str(error) or type(error).__name__)
    log.info("Startup check passed: %s (%s)", name, detail)
    return CheckResult(name, True, detail)
