import unittest

from air_whiteboard.config.settings import (
    GestureSettings, MappingSettings, SmoothingSettings, TrackingSettings,
)
from air_whiteboard.gestures.state_machine import (
    ClearAll, EndErase, EraseTo, GestureMachine, GestureState, StartStroke, Undo,
)
from air_whiteboard.tracking.selection import HandSelector
from tests.fake_hands import DRAW, OPEN, PICTURE_ASPECT, make_hand

FRAME_S = 1 / 30
SCREEN = 16 / 9


def right(up=OPEN, **details):
    return make_hand(up=up, wrist=(0.3, 0.75), **details)


def left(up=OPEN, **details):
    return make_hand(side="Left", up=up, wrist=(0.7, 0.75), **details)


class BothPalmsTests(unittest.TestCase):
    def setUp(self):
        self.now = 10.0
        self.selector = HandSelector(TrackingSettings(), MappingSettings(), SCREEN)
        self.machine = GestureMachine(GestureSettings(), SmoothingSettings(), SCREEN)
        self.actions = []

    def see(self, seconds, *hands):
        for _ in range(round(seconds / FRAME_S)):
            self.now += FRAME_S
            hand = self.selector.process(list(hands), self.now, PICTURE_ASPECT)
            result = self.machine.process(hand)
            self.actions += result.actions
        return result

    def count(self, kind):
        return sum(isinstance(a, kind) for a in self.actions)

    def test_both_palms_clear_once_after_the_hold_time(self):
        result = self.see(0.7, right(), left())
        self.assertIs(result.state, GestureState.CLEAR_READY)
        self.assertEqual(self.count(ClearAll), 0)
        self.see(5.0, right(), left())
        self.assertEqual(self.count(ClearAll), 1)
        self.assertEqual(self.count(EraseTo), 0)

    def test_order_of_the_hands_does_not_matter(self):
        for first in (right(), left()):
            self.setUp()
            self.see(1.0, first)
            self.see(1.0, right(), left())
            self.assertEqual(self.count(ClearAll), 1)

    def test_second_clear_needs_the_hands_apart_first(self):
        self.see(1.2, right(), left())
        self.see(0.034, right())
        self.see(1.2, right(), left())
        self.assertEqual(self.count(ClearAll), 1)
        self.see(0.3, right())
        self.see(1.2, right(), left())
        self.assertEqual(self.count(ClearAll), 2)

    def test_short_showing_does_not_clear(self):
        for _ in range(5):
            self.see(0.5, right(), left())
            self.see(0.3, right())
        self.assertEqual(self.count(ClearAll), 0)

    def test_one_palm_alone_never_clears(self):
        self.see(5.0, right())
        self.see(5.0, left())
        self.assertEqual(self.count(ClearAll), 0)

    def test_both_hands_must_be_open_and_face_the_camera(self):
        for name, hands in {
            "left fist": (right(), left("")),
            "right fist": (right(""), left()),
            "left three fingers": (right(), left("index middle ring")),
            "left back of hand": (right(), left(back=True)),
            "left edge-on": (right(), left(tilt=75)),
            "left uncertain": (right(), left(score=0.5)),
            "two right hands": (right(), make_hand(wrist=(0.7, 0.75))),
        }.items():
            with self.subTest(name):
                self.setUp()
                self.see(3.0, *hands)
                self.assertEqual(self.count(ClearAll), 0)

    def test_left_hand_does_not_disturb_drawing_or_undo(self):
        self.see(0.4, right(DRAW, spread=20), left())
        self.assertIs(self.see(1.0, right(DRAW), left()).state, GestureState.DRAWING)
        self.see(1.0, right(""), left())
        self.assertEqual((self.count(StartStroke), self.count(Undo), self.count(ClearAll)), (1, 1, 0))

    def test_left_hand_alone_still_controls_nothing(self):
        for up in (OPEN, DRAW, "", "thumb", "thumb index"):
            self.assertIs(self.see(1.0, left(up)).state, GestureState.NO_HAND)
        self.assertEqual(self.actions, [])

    def test_left_palm_stops_the_eraser_and_it_does_not_come_back(self):
        self.see(0.6, make_hand(wrist=(0.45, 0.75)))
        for i in range(15):
            self.see(FRAME_S, make_hand(wrist=(0.45 - 0.01 * i, 0.75)))
        self.assertGreater(self.count(EraseTo), 0)
        self.see(1.0, right(), left())
        self.assertEqual((self.count(EndErase), self.count(ClearAll)), (1, 1))
        erased = self.count(EraseTo)
        for i in range(20):
            self.see(FRAME_S, make_hand(wrist=(0.3 + 0.01 * i, 0.75)))
        self.assertEqual(self.count(EraseTo), erased)

    def test_losing_the_right_hand_starts_the_hold_time_again(self):
        self.see(0.6, right(), left())
        self.see(0.1, left())
        self.see(0.6, right(), left())
        self.assertEqual(self.count(ClearAll), 0)

    def test_tracker_is_asked_for_both_hands_only_while_the_right_is_open(self):
        for up, expected in ((OPEN, True), (DRAW, False), ("", False), (OPEN, True)):
            self.see(0.4, right(up))
            self.assertEqual(self.machine.right_hand_open, expected)
        self.see(0.1)
        self.assertFalse(self.machine.right_hand_open)


if __name__ == "__main__":
    unittest.main()
