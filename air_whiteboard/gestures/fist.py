import logging
import math
from collections import deque
from dataclasses import dataclass

from air_whiteboard.config.settings import GestureSettings
from air_whiteboard.gestures.fingers import Fingers

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Spot:
    time: float
    x: float
    y: float
    closeness: float


def distance_m(a: Spot, b: Spot) -> float:
    scale = max((a.closeness + b.closeness) / 2, 1e-6)
    return math.hypot(b.x - a.x, b.y - a.y) / scale


def is_fist(fingers: Fingers, limits: GestureSettings) -> bool:
    folded = max(fingers.index, fingers.middle, fingers.ring, fingers.pinky) <= limits.folded_reach
    return folded and fingers.thumb <= limits.thumb_fist


def is_opened(fingers: Fingers, limits: GestureSettings) -> bool:
    reaches = (fingers.index, fingers.middle, fingers.ring, fingers.pinky)
    return max(reaches) >= limits.extended_reach


class FistDetector:
    def __init__(self, limits: GestureSettings):
        self._limits = limits
        self._last_undo = -math.inf
        self.reset()

    def reset(self) -> None:
        self._armed = False
        self._closed_at: float | None = None
        self._path: deque[Spot] = deque()
        self._not_fist_since: float | None = None
        self._closing_since: float | None = None

    def ignore_next(self, now: float) -> None:
        self._armed = False
        self._closing_since = now

    def another_gesture_used(self) -> None:
        if self._closing_since is not None:
            self._closing_since = None
            self._armed = True

    @property
    def closed(self) -> bool:
        return self._closed_at is not None

    def update(self, fingers: Fingers, spot: Spot) -> bool:
        if not is_fist(fingers, self._limits):
            self._handle_open_hand(fingers, spot.time)
            return False
        self._not_fist_since = None
        self._closing_since = None
        if self._closed_at is None:
            self._closed_at = spot.time
            self._path.clear()
        self._path.append(spot)
        while spot.time - self._path[0].time > self._limits.undo_hold_s + 0.1:
            self._path.popleft()
        if not self._armed or spot.time - self._last_undo < self._limits.fist_cooldown_s:
            return False

        if any(distance_m(s, spot) > self._limits.undo_cancel_distance for s in self._path):
            log.info("Fist ignored: the hand moved too far")
            self._armed = False
            return False
        if not self._is_still(spot):
            return False
        log.info("Fist held still: undo")
        self._armed = False
        self._last_undo = spot.time
        return True

    def _handle_open_hand(self, fingers: Fingers, now: float) -> None:
        if self._not_fist_since is None:
            self._not_fist_since = now
        if self.closed and now - self._not_fist_since < self._limits.gesture_release_s:
            return
        self._closed_at = None
        self._path.clear()
        if not is_opened(fingers, self._limits):
            return
        if (
            self._closing_since is not None
            and now - self._closing_since < self._limits.closing_time_s
        ):
            return
        self._closing_since = None
        self._armed = True

    def _is_still(self, now: Spot) -> bool:
        hold = self._limits.undo_hold_s
        if now.time - self._path[0].time < hold:
            return False
        recent = [s for s in self._path if now.time - s.time <= hold + 0.02]
        return all(distance_m(s, now) <= self._limits.undo_max_movement for s in recent)
