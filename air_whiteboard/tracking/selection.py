import logging
import math
from dataclasses import dataclass
from enum import Enum

import numpy as np

from air_whiteboard.config.settings import MappingSettings, TrackingSettings
from air_whiteboard.tracking import landmarks as lm
from air_whiteboard.tracking.landmarks import RawHand

log = logging.getLogger(__name__)


class HandStatus(Enum):
    OK = "Right hand accepted"
    NO_HAND = "No hand visible"
    LEFT_HAND = "Left hand ignored"
    UNSURE = "Not sure which hand this is"
    PALM_AWAY = "Palm is not facing the camera"
    ROTATED = "Hand is rotated too far"
    TOO_FAR = "Hand is too far away"
    JUMPED = "Hand position jumped"


@dataclass(frozen=True)
class HandResult:
    timestamp: float
    status: HandStatus
    stable: bool = False
    cursor: tuple[float, float] | None = None
    palm: tuple[float, float] | None = None
    palm_in_picture: tuple[float, float] | None = None
    points: np.ndarray | None = None
    world: np.ndarray | None = None
    left_world: np.ndarray | None = None
    closeness: float | None = None


class HandSelector:
    def __init__(self, tracking: TrackingSettings, mapping: MappingSettings, canvas_aspect: float):
        self._tracking = tracking
        self._mapping = mapping
        self._canvas_aspect = canvas_aspect
        self._last_status = HandStatus.NO_HAND
        self.reset()

    def reset(self) -> None:
        self._good_since: float | None = None
        self._last_time: float | None = None
        self._last_wrist: tuple[float, float] | None = None

    def process(self, hands: list[RawHand], timestamp: float, picture_aspect: float) -> HandResult:
        if (
            self._last_time is not None
            and timestamp - self._last_time > self._tracking.max_frame_gap_s
        ):
            self.reset()

        status, hand = self._choose(hands, picture_aspect)
        if hand is not None and self._jumped(hand, timestamp, picture_aspect):
            status, hand = HandStatus.JUMPED, None
        if status is not self._last_status:
            log.info("Hand: %s", status.value)
            self._last_status = status
        if hand is None:
            self.reset()
            return HandResult(timestamp, status)

        if self._good_since is None:
            self._good_since = timestamp
        self._last_time = timestamp
        self._last_wrist = (float(hand.points[lm.WRIST, 0]), float(hand.points[lm.WRIST, 1]))
        x, y = lm.drawing_point(hand.points)
        return HandResult(
            timestamp=timestamp,
            status=HandStatus.OK,
            stable=timestamp - self._good_since >= self._tracking.stable_time_s,
            cursor=lm.to_canvas(x, y, picture_aspect, self._canvas_aspect, self._mapping),
            palm=self._palm_on_canvas(hand, picture_aspect),
            palm_in_picture=self._palm_in_picture(hand, picture_aspect),
            points=hand.points,
            world=hand.world,
            left_world=self._left_hand(hands),
            closeness=lm.closeness(hand.points, hand.world, picture_aspect),
        )

    def _left_hand(self, hands: list[RawHand]) -> np.ndarray | None:
        limits = self._tracking
        left = [h for h in hands
                if h.label != limits.right_hand_label and h.score >= limits.min_handedness_score]
        return max(left, key=lambda h: h.score).world if left else None

    @staticmethod
    def _palm_in_picture(hand: RawHand, picture_aspect: float) -> tuple[float, float]:
        x, y = lm.palm_centre(hand.points)
        return x * picture_aspect, y

    def _palm_on_canvas(self, hand: RawHand, picture_aspect: float) -> tuple[float, float]:
        x, y = lm.palm_centre(hand.points)
        y -= self._mapping.palm_center_y - self._mapping.center_y
        return lm.to_canvas(x, y, picture_aspect, self._canvas_aspect, self._mapping)

    def _choose(
        self, hands: list[RawHand], picture_aspect: float
    ) -> tuple[HandStatus, RawHand | None]:
        if not hands:
            return HandStatus.NO_HAND, None
        right_hands = [h for h in hands if h.label == self._tracking.right_hand_label]
        if not right_hands:
            return HandStatus.LEFT_HAND, None
        hand = max(right_hands, key=lambda h: h.score)
        status = self._check(hand, picture_aspect)
        return status, hand if status is HandStatus.OK else None

    def _check(self, hand: RawHand, picture_aspect: float) -> HandStatus:
        limits = self._tracking
        already_accepted = self._good_since is not None
        ease = limits.keep_tolerance if already_accepted else 1.0
        if hand.score < limits.min_handedness_score / ease:
            return HandStatus.UNSURE
        if lm.palm_size(hand.points, picture_aspect) < limits.min_palm_size / ease:
            return HandStatus.TOO_FAR
        if lm.palm_tilt_deg(hand.world) > limits.max_palm_tilt_deg * ease:
            return HandStatus.PALM_AWAY
        if lm.roll_deg(hand.points, picture_aspect) > limits.max_roll_deg * ease:
            return HandStatus.ROTATED
        return HandStatus.OK

    def _jumped(self, hand: RawHand, timestamp: float, picture_aspect: float) -> bool:
        if self._last_wrist is None or self._last_time is None:
            return False
        elapsed = max(timestamp - self._last_time, 1e-3)
        dx = float(hand.points[lm.WRIST, 0]) - self._last_wrist[0]
        dy = (float(hand.points[lm.WRIST, 1]) - self._last_wrist[1]) / picture_aspect
        return math.hypot(dx, dy) / elapsed > self._tracking.max_jump_per_s
