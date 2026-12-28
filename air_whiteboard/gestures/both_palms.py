import logging
from enum import Enum

import numpy as np

from air_whiteboard.config.settings import GestureSettings
from air_whiteboard.gestures.fingers import Fingers, measure_fingers
from air_whiteboard.tracking.landmarks import palm_tilt_deg

log = logging.getLogger(__name__)


class BothPalms(Enum):
    NO = "no"
    HOLDING = "holding"
    CLEAR = "clear"
    DONE = "done"


def is_open_hand(fingers: Fingers, limits: GestureSettings) -> bool:
    return min(fingers.index, fingers.middle, fingers.ring, fingers.pinky) >= limits.extended_reach


def is_open_left_palm(world: np.ndarray, limits: GestureSettings) -> bool:
    turned = 180.0 - palm_tilt_deg(world)
    return turned <= limits.both_palms_max_tilt and is_open_hand(measure_fingers(world), limits)


class BothPalmsDetector:
    def __init__(self, limits: GestureSettings):
        self._limits = limits
        self.reset()

    def reset(self) -> None:
        self._since: float | None = None
        self._missing_since: float | None = None
        self._done = False

    def update(self, both_open: bool, now: float) -> BothPalms:
        if not both_open:
            if self._missing_since is None:
                self._missing_since = now
            if self._since is None or now - self._missing_since >= self._limits.gesture_release_s:
                self.reset()
                return BothPalms.NO
            return BothPalms.DONE if self._done else BothPalms.HOLDING
        self._missing_since = None
        if self._since is None:
            self._since = now
        if self._done:
            return BothPalms.DONE
        if now - self._since < self._limits.both_palms_hold_s:
            return BothPalms.HOLDING
        self._done = True
        log.info("Both palms held: clear all")
        return BothPalms.CLEAR
