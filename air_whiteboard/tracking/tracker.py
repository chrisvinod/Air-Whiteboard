import logging
import math
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from air_whiteboard.config.settings import TrackingSettings
from air_whiteboard.tracking.landmarks import WRIST, RawHand

log = logging.getLogger(__name__)


class TrackerError(RuntimeError):
    pass


def _to_array(landmarks) -> np.ndarray:
    return np.array([(p.x, p.y, p.z) for p in landmarks], dtype=np.float64)


class MediaPipeDetector:
    def __init__(self, model: bytes, settings: TrackingSettings, hands_to_find: int):
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(
                model_asset_buffer=model, delegate=BaseOptions.Delegate.CPU
            ),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=hands_to_find,
            min_hand_detection_confidence=settings.detection_confidence,
            min_hand_presence_confidence=settings.presence_confidence,
            min_tracking_confidence=settings.tracking_confidence,
        )
        try:
            self._landmarker = vision.HandLandmarker.create_from_options(options)
        except Exception as error:
            raise TrackerError(f"MediaPipe could not start: {error}") from error
        self._last_ms = -1

    def find(self, picture: mp.Image, timestamp: float) -> list[RawHand]:
        timestamp_ms = max(int(timestamp * 1000), self._last_ms + 1)
        self._last_ms = timestamp_ms
        result = self._landmarker.detect_for_video(picture, timestamp_ms)
        return [
            RawHand(sides[0].category_name, float(sides[0].score), _to_array(points), _to_array(world))
            for sides, points, world in zip(
                result.handedness, result.hand_landmarks, result.hand_world_landmarks
            )
        ]

    def close(self) -> None:
        self._landmarker.close()


def read_model(model_path: Path) -> bytes:
    try:
        return Path(model_path).read_bytes()
    except OSError as error:
        raise TrackerError(f"The hand model could not be read: {model_path}") from error


def to_mediapipe(image_bgr: np.ndarray) -> mp.Image:
    image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=image_rgb)


class HandTracker:
    def __init__(self, model_path: Path, settings: TrackingSettings):
        model = read_model(model_path)
        self._settings = settings
        self._search = MediaPipeDetector(model, settings, hands_to_find=2)
        try:
            self._follow = MediaPipeDetector(model, settings, hands_to_find=1)
        except TrackerError:
            self._search.close()
            raise
        self.following = False
        self.look_for_both = False
        self._pictures_with_only_right = 0

    def find_hands(self, image_bgr: np.ndarray, timestamp: float) -> list[RawHand]:
        picture = to_mediapipe(image_bgr)
        if self.look_for_both:
            self.following = False
            self._pictures_with_only_right = 0
            return self._search.find(picture, timestamp)
        if self.following:
            hands = self._follow.find(picture, timestamp)
            if self._only_right(hands):
                return hands
            self.following = False

        hands = self._search.find(picture, timestamp)
        self._prepare_to_follow(picture, timestamp, hands)
        return hands

    def _only_right(self, hands: list[RawHand]) -> bool:
        return (
            len(hands) == 1
            and hands[0].label == self._settings.right_hand_label
            and hands[0].score >= self._settings.min_handedness_score
        )

    def _prepare_to_follow(self, picture: mp.Image, timestamp: float, hands: list[RawHand]) -> None:
        if not self._only_right(hands):
            self._pictures_with_only_right = 0
            return
        self._pictures_with_only_right += 1
        if self._pictures_with_only_right < self._settings.pictures_before_following:
            return
        self._pictures_with_only_right = 0
        candidate = self._follow.find(picture, timestamp)
        if self._only_right(candidate):
            distance = math.dist(candidate[0].points[WRIST, :2], hands[0].points[WRIST, :2])
            self.following = distance < self._settings.same_hand_distance

    def close(self) -> None:
        self._search.close()
        self._follow.close()
