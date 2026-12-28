import math
import random
import unittest

from air_whiteboard.config.settings import (
    GestureSettings, MappingSettings, SmoothingSettings, TrackingSettings,
)
from air_whiteboard.gestures.state_machine import (
    ClearAll, EndErase, EraseTo, GestureMachine, GestureState, SelectColour, StartStroke, Undo,
)
from air_whiteboard.tracking.selection import HandSelector
from tests.fake_hands import DRAW, OPEN, PICTURE_ASPECT, make_hand

FRAME_S = 1 / 30
SCREEN = 16 / 9


class FistTests(unittest.TestCase):
    def setUp(self):
        self.now = 10.0
        self.selector = HandSelector(TrackingSettings(), MappingSettings(), SCREEN)
        self.machine = GestureMachine(GestureSettings(), SmoothingSettings(), SCREEN)
        self.actions = []
        self.size = 0.18
        self.at = [0.0, 0.0]
        self.hold(OPEN, 0.4)

    def see(self, up):
        self.now += FRAME_S
        hands = []
        if up is not None:
            per_cm = self.size / 9
            wrist = (0.5 - self.at[0] * per_cm / PICTURE_ASPECT, 0.65 + self.at[1] * per_cm)
            hands = [make_hand(up=up, size=self.size, wrist=wrist)]
        result = self.machine.process(self.selector.process(hands, self.now, PICTURE_ASPECT))
        self.actions += result.actions
        return result

    def hold(self, up, seconds):
        for _ in range(round(seconds / FRAME_S)):
            result = self.see(up)
        return result

    def move(self, right_cm, down_cm, seconds, up=""):
        start = list(self.at)
        count = max(1, round(seconds / FRAME_S))
        for i in range(1, count + 1):
            part = (1 - math.cos(math.pi * i / count)) / 2
            self.at = [start[0] + right_cm * part, start[1] + down_cm * part]
            result = self.see(up)
        return result

    def commands(self):
        return [type(a).__name__ for a in self.actions if isinstance(a, (Undo, ClearAll))]


class UndoTests(FistTests):
    def test_still_fist_is_one_undo_however_long_it_is_held(self):
        self.hold("", 0.4)
        self.assertEqual(self.commands(), [])
        result = self.hold("", 5.0)
        self.assertEqual(self.commands(), ["Undo"])
        self.assertIs(result.state, GestureState.UNDO)

    def test_hand_must_open_before_the_next_undo(self):
        self.hold("", 1.0)
        self.hold("thumb", 0.5)
        self.hold("", 1.0)
        self.assertEqual(self.commands(), ["Undo"])
        for expected in (2, 3):
            self.hold(OPEN, 0.3)
            self.hold("", 1.0)
            self.assertEqual(self.commands(), ["Undo"] * expected)

    def test_one_blurred_picture_is_not_an_opening(self):
        self.hold("", 1.0)
        self.see(OPEN)
        self.hold("", 1.0)
        self.assertEqual(self.commands(), ["Undo"])

    def test_hand_that_appears_with_a_fist_does_nothing(self):
        self.hold(None, 0.5)
        self.hold("", 2.0)
        self.assertEqual(self.commands(), [])

    def test_losing_the_hand_does_not_allow_a_second_undo(self):
        self.hold("", 1.0)
        for _ in range(5):
            self.hold(None, 0.1)
            self.hold("", 1.0)
        self.assertEqual(self.commands(), ["Undo"])

    def test_trembling_hand_can_undo(self):
        rng = random.Random(1)
        for _ in range(30):
            self.at = [rng.gauss(0, 0.25), rng.gauss(0, 0.25)]
            self.see("")
        self.assertEqual(self.commands(), ["Undo"])

    def test_small_movement_while_closing_only_delays_undo(self):
        self.move(2, 2, 0.2)
        self.hold("", 0.7)
        self.assertEqual(self.commands(), ["Undo"])

    def test_undo_ends_drawing_first(self):
        self.hold("index middle", 0.1)
        self.setUp()
        self.hold(DRAW, 0.5)
        self.assertEqual(sum(isinstance(a, StartStroke) for a in self.actions), 1)
        self.hold("", 1.0)
        kinds = [type(a).__name__ for a in self.actions]
        self.assertLess(kinds.index("EndStroke"), kinds.index("Undo"))


class MovingFistTests(FistTests):
    def test_moving_fist_never_clears_and_does_not_undo_while_moving(self):
        for right, down in ((25, 0), (-25, 0), (18, 18), (0, 25)):
            for seconds in (0.3, 0.6):
                with self.subTest(right=right, down=down, seconds=seconds):
                    self.setUp()
                    self.hold("", 0.1)
                    self.move(right, down, seconds)
                    self.hold("", 1.5)
                    self.assertEqual(self.commands(), [])

    def test_undo_works_when_the_hand_moves_a_little_while_closing(self):
        self.move(1, 8, 0.35)
        self.hold("", 0.8)
        self.assertEqual(self.commands(), ["Undo"])

    def test_random_movements_never_clear(self):
        rng = random.Random(5)
        for _ in range(100):
            self.setUp()
            self.hold("", rng.uniform(0.05, 0.4))
            angle, distance = rng.uniform(0, 2 * math.pi), rng.uniform(3, 30)
            self.move(distance * math.cos(angle), distance * math.sin(angle), rng.uniform(0.2, 1.5))
            self.hold("", 0.3)
            self.assertNotIn("ClearAll", self.commands())


class AfterFistTests(FistTests):
    def erasing(self):
        return sum(isinstance(a, EraseTo) for a in self.actions)

    def test_opening_the_hand_after_a_fist_never_erases(self):
        self.hold("", 1.0)
        self.assertIsNone(self.hold(OPEN, 0.4).eraser)
        self.move(25, 0, 0.5, up=OPEN)
        self.assertEqual(self.erasing(), 0)

    def test_blurred_picture_after_undo_does_not_shorten_the_wait(self):
        self.hold("", 1.0)
        self.see(OPEN)
        self.hold("", 0.5)
        self.assertEqual(self.commands(), ["Undo"])
        self.assertIsNone(self.hold(OPEN, 1.2).eraser)

    def test_fist_without_undo_needs_only_one_second(self):
        self.hold("", 1.0)
        self.hold("index", 0.4)
        self.hold(OPEN, 0.5)
        self.move(20, 0, 0.5, up=OPEN)
        self.hold("", 1.0)
        self.assertEqual(self.commands(), ["Undo"])
        self.assertIsNone(self.hold(OPEN, 0.85).eraser)
        self.assertIsNotNone(self.hold(OPEN, 0.3).eraser)

    def test_palm_kept_open_always_brings_the_eraser(self):
        self.hold("", 1.0)
        self.assertIsNone(self.hold(OPEN, 1.2).eraser)
        self.assertIs(self.hold(OPEN, 0.3).state, GestureState.ERASER_READY)
        self.assertEqual(self.erasing(), 0)
        self.move(20, 0, 0.5, up=OPEN)
        self.assertGreater(self.erasing(), 0)

    def test_palm_with_a_folded_thumb_also_works_after_a_second(self):
        four = "index middle ring pinky"
        self.hold("index", 0.3)
        self.assertIsNone(self.hold(four, 0.8).eraser)
        self.assertIsNotNone(self.hold(four, 0.4).eraser)

    def test_eraser_returns_after_another_gesture(self):
        for up in ("index", DRAW, "thumb index"):
            with self.subTest(up):
                self.setUp()
                self.hold("", 1.0)
                self.hold(OPEN, 0.3)
                self.hold(up, 0.4)
                self.hold(OPEN, 0.5)
                self.move(20, 0, 0.5, up=OPEN)
                self.assertGreater(self.erasing(), 0)

    def test_eraser_returns_after_the_hand_was_away(self):
        self.hold("", 1.0)
        self.hold(None, 1.2)
        self.hold(OPEN, 0.6)
        self.move(20, 0, 0.5, up=OPEN)
        self.assertGreater(self.erasing(), 0)

    def test_brief_tracking_loss_does_not_bring_the_eraser_back(self):
        self.hold("", 1.0)
        self.hold(None, 0.2)
        self.hold(OPEN, 0.6)
        self.move(20, 0, 0.5, up=OPEN)
        self.assertEqual(self.erasing(), 0)

    def test_first_fist_after_erasing_only_puts_the_eraser_away(self):
        self.move(20, 0, 0.5, up=OPEN)
        self.assertGreater(self.erasing(), 0)
        self.hold("", 3.0)
        self.assertEqual(sum(isinstance(a, EndErase) for a in self.actions), 1)
        self.assertEqual(self.commands(), [])
        self.hold(OPEN, 0.4)
        self.hold("", 1.0)
        self.assertEqual(self.commands(), ["Undo"])

    def test_fingers_that_close_one_by_one_after_erasing_do_not_undo(self):
        for slowest in (0.2, 0.4):
            with self.subTest(slowest=slowest):
                self.setUp()
                self.move(20, 0, 0.5, up=OPEN)
                self.assertGreater(self.erasing(), 0)
                self.hold("index middle", 0.1)
                self.hold("index", slowest)
                self.hold("", 2.0)
                self.assertEqual(self.commands(), [])

    def test_eraser_that_was_never_used_does_not_cost_an_extra_fist(self):
        self.assertIsNotNone(self.hold(OPEN, 1.0).eraser)
        self.hold("", 1.0)
        self.assertEqual(self.commands(), ["Undo"])

    def test_another_gesture_after_erasing_makes_the_next_fist_an_undo(self):
        for up, seconds in (("thumb", 0.45), ("thumb index", 0.45), (DRAW, 0.35), ("index", 0.8)):
            with self.subTest(up):
                self.setUp()
                self.move(20, 0, 0.5, up=OPEN)
                self.assertGreater(self.erasing(), 0)
                self.hold(up, seconds)
                self.hold("", 1.0)
                self.assertEqual(self.commands(), ["Undo"])

    def test_a_fist_selects_no_colour(self):
        self.hold("", 3.0)
        self.assertFalse(any(isinstance(a, SelectColour) for a in self.actions))


if __name__ == "__main__":
    unittest.main()
