import dataclasses
import random
import unittest

from air_whiteboard.config.settings import MappingSettings, TrackingSettings
from air_whiteboard.tracking.selection import HandSelector, HandStatus
from tests.fake_hands import PICTURE_ASPECT, make_hand

FRAME_S = 1 / 30


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.use(TrackingSettings())

    def use(self, tracking):
        self.selector = HandSelector(tracking, MappingSettings(), 16 / 9)

    def see(self, *hands, wait=FRAME_S):
        self.now += wait
        return self.selector.process(list(hands), self.now, PICTURE_ASPECT)

    def see_for(self, seconds, *hands):
        for _ in range(round(seconds / FRAME_S)):
            result = self.see(*hands)
        return result

    def assert_rejected(self, result, status):
        self.assertIs(result.status, status)
        self.assertFalse(result.stable)
        self.assertIsNone(result.cursor)
        self.assertIsNone(result.points)
        self.assertIsNone(result.world)

    def test_right_palm_is_accepted(self):
        result = self.see_for(0.5, make_hand())
        self.assertIs(result.status, HandStatus.OK)
        self.assertTrue(result.stable)
        self.assertIsNotNone(result.cursor)

    def test_left_hand_is_rejected_either_way_round(self):
        self.assert_rejected(self.see(make_hand(side="Left")), HandStatus.LEFT_HAND)
        self.assert_rejected(self.see(make_hand(side="Left", back=True)), HandStatus.LEFT_HAND)

    def test_left_hand_mistaken_for_right_is_still_rejected(self):
        wrong = dataclasses.replace(make_hand(side="Left"), label="Right")
        self.assert_rejected(self.see(wrong), HandStatus.PALM_AWAY)

    def test_right_hand_is_used_when_both_are_visible(self):
        right = make_hand(wrist=(0.3, 0.75))
        left = make_hand(side="Left", wrist=(0.7, 0.75), score=0.99)
        for hands in ((right, left), (left, right)):
            self.assertIs(self.see(*hands).points, right.points)

    def test_labels_can_be_swapped(self):
        self.use(TrackingSettings(right_hand_label="Left"))
        relabelled = dataclasses.replace(make_hand(), label="Left")
        self.assertIs(self.see(relabelled).status, HandStatus.OK)

    def test_back_of_hand_and_extreme_angles_are_rejected(self):
        self.assert_rejected(self.see(make_hand(back=True)), HandStatus.PALM_AWAY)
        self.assert_rejected(self.see(make_hand(tilt=75)), HandStatus.PALM_AWAY)
        self.assert_rejected(self.see(make_hand(roll=85)), HandStatus.ROTATED)

    def test_small_rotations_are_tolerated(self):
        for angles in ({"tilt": 50}, {"tilt": -50}, {"roll": 35}, {"roll": -35}):
            with self.subTest(**angles):
                self.assertIs(self.see(make_hand(**angles)).status, HandStatus.OK)
                self.selector.reset()

    def test_hand_close_to_a_limit_is_not_lost_and_found_all_the_time(self):
        rng = random.Random(1)
        statuses = [self.see(make_hand(tilt=64 + rng.gauss(0, 1.5))).status for _ in range(300)]
        changes = sum(a is not b for a, b in zip(statuses, statuses[1:]))
        self.assertLessEqual(changes, 5)

    def test_doubtful_and_distant_hands_are_rejected(self):
        self.assert_rejected(self.see(make_hand(score=0.6)), HandStatus.UNSURE)
        self.assert_rejected(self.see(make_hand(size=0.03)), HandStatus.TOO_FAR)

    def test_new_hand_must_be_stable_first(self):
        self.assertFalse(self.see(make_hand()).stable)
        self.assertFalse(self.see_for(0.1, make_hand()).stable)
        self.assertTrue(self.see_for(0.2, make_hand()).stable)

    def test_loss_removes_coordinates_at_once_and_recovery_waits(self):
        self.assertTrue(self.see_for(0.5, make_hand()).stable)
        self.assert_rejected(self.see(), HandStatus.NO_HAND)
        self.assertFalse(self.see(make_hand()).stable)
        self.assertTrue(self.see_for(0.2, make_hand()).stable)

    def test_impossible_jump_is_rejected_then_recovers(self):
        self.see_for(0.5, make_hand(wrist=(0.2, 0.75)))
        far = make_hand(wrist=(0.8, 0.75))
        self.assert_rejected(self.see(far), HandStatus.JUMPED)
        self.assertFalse(self.see(far).stable)
        self.assertTrue(self.see_for(0.2, far).stable)

    def test_fast_real_movement_is_not_a_jump(self):
        x = 0.9
        while x > 0.1:
            self.assertIs(self.see(make_hand(wrist=(x, 0.75))).status, HandStatus.OK)
            x -= 2 * FRAME_S

    def test_long_pause_between_pictures_restarts_the_wait(self):
        self.assertTrue(self.see_for(0.5, make_hand()).stable)
        self.assertFalse(self.see(make_hand(), wait=1.0).stable)


if __name__ == "__main__":
    unittest.main()
