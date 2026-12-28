import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from air_whiteboard.config.settings import TrackingSettings
from air_whiteboard.tracking import tracker as tracker_module
from air_whiteboard.tracking.tracker import HandTracker, TrackerError
from tests.fake_hands import make_hand

RIGHT = make_hand(wrist=(0.3, 0.75))
LEFT = make_hand(side="Left", wrist=(0.7, 0.75))
PICTURE = np.zeros((48, 64, 3), np.uint8)


class FakeDetector:
    scene: list = []
    created: list = []

    def __init__(self, _model, _settings, hands_to_find):
        self.hands_to_find = hands_to_find
        self.override = None
        self.calls = 0
        self.closed = False
        FakeDetector.created.append(self)

    def find(self, _picture, _timestamp):
        self.calls += 1
        hands = FakeDetector.scene if self.override is None else self.override
        return hands[: self.hands_to_find]

    def close(self):
        self.closed = True


class SwitchingTests(unittest.TestCase):
    def setUp(self):
        FakeDetector.created = []
        patch = mock.patch.object(tracker_module, "MediaPipeDetector", FakeDetector)
        patch.start()
        self.addCleanup(patch.stop)
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "model.task"
            model.write_bytes(b"model")
            self.tracker = HandTracker(model, TrackingSettings())
        self.search, self.follow = FakeDetector.created

    def see(self, *hands, times=1):
        FakeDetector.scene = list(hands)
        for _ in range(times):
            result = self.tracker.find_hands(PICTURE, 0.0)
        return result

    def test_follows_the_right_hand_after_a_few_pictures(self):
        self.see(RIGHT, times=4)
        self.assertFalse(self.tracker.following)
        self.see(RIGHT)
        self.assertTrue(self.tracker.following)
        searches = self.search.calls
        self.assertIs(self.see(RIGHT, times=20)[0], RIGHT)
        self.assertEqual(self.search.calls, searches)

    def test_never_follows_a_left_hand_or_two_hands(self):
        for scene in ([LEFT], [LEFT, RIGHT], [RIGHT, LEFT], []):
            with self.subTest(hands=len(scene)):
                self.see(*scene, times=30)
                self.assertFalse(self.tracker.following)

    def test_right_hand_is_still_found_when_the_left_is_listed_first(self):
        self.assertIn(RIGHT, self.see(LEFT, RIGHT, times=30))

    def test_losing_the_hand_searches_the_same_picture_again(self):
        self.see(RIGHT, times=10)
        self.assertEqual(self.see(), [])
        self.assertFalse(self.tracker.following)

    def test_swapping_to_the_left_hand_is_noticed_at_once(self):
        self.see(RIGHT, times=10)
        self.assertEqual([h.label for h in self.see(LEFT)], ["Left"])
        self.assertFalse(self.tracker.following)

    def test_follower_slipping_to_the_left_hand_does_not_hide_the_right(self):
        self.see(RIGHT, times=10)
        self.follow.override = [LEFT]
        self.assertIn(RIGHT, self.see(LEFT, RIGHT))

    def test_follower_with_an_old_position_does_not_take_over(self):
        self.follow.override = [make_hand(wrist=(0.8, 0.75))]
        for _ in range(12):
            self.assertIs(self.see(RIGHT)[0], RIGHT)
        self.assertFalse(self.tracker.following)
        self.follow.override = None
        self.see(RIGHT, times=5)
        self.assertTrue(self.tracker.following)

    def test_looks_for_both_hands_when_asked(self):
        self.see(RIGHT, times=10)
        self.assertTrue(self.tracker.following)
        self.tracker.look_for_both = True
        self.assertEqual(len(self.see(RIGHT, LEFT)), 2)
        self.see(RIGHT, times=20)
        self.assertFalse(self.tracker.following)
        self.tracker.look_for_both = False
        self.see(RIGHT, times=5)
        self.assertTrue(self.tracker.following)

    def test_both_detectors_are_closed(self):
        self.tracker.close()
        self.assertTrue(self.search.closed and self.follow.closed)


class StartupTests(unittest.TestCase):
    def test_damaged_model_file_gives_a_clear_error(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "model.task"
            model.write_bytes(b"this is not a model")
            with self.assertRaisesRegex(TrackerError, "could not start"):
                HandTracker(model, TrackingSettings())


if __name__ == "__main__":
    unittest.main()
