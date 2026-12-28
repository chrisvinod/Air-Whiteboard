import unittest

from air_whiteboard.gestures.state_machine import GestureState, StartStroke
from tests.fake_hands import DRAW, make_hand
from tests.test_reliability import FRAME_S, Hands

SPLIT = make_hand(up=DRAW, spread=20)
JOINED = make_hand(up=DRAW)
BOTH = (make_hand(), make_hand(side="Left", wrist=(0.8, 0.75)))


class InkDelayTests(unittest.TestCase):
    def setUp(self):
        self.hands = Hands()
        self.hands.hold(0.5, SPLIT)

    def seconds_until_ink(self):
        for pictures in range(1, 60):
            _, result = self.hands.see([JOINED])
            if any(isinstance(a, StartStroke) for a in result.actions):
                return pictures * FRAME_S
        self.fail("No ink")

    def test_writing_with_breaks_is_quick_every_time(self):
        for pause in (0.2, 0.5, 2.0, 6.0):
            with self.subTest(pause=pause):
                self.assertLessEqual(self.seconds_until_ink(), 0.25)
                self.hands.hold(0.4, JOINED)
                self.hands.hold(pause, SPLIT)

    def test_writing_stays_quick_when_the_hand_leaves_the_picture(self):
        self.seconds_until_ink()
        self.hands.hold(2.0)
        self.hands.hold(0.5, SPLIT)
        self.assertLessEqual(self.seconds_until_ink(), 0.25)

    def test_other_gestures_give_more_time_once(self):
        for name, scene, seconds, state in (
            ("colour", [make_hand(up="thumb index")], 0.8, GestureState.GREEN),
            ("eraser", [make_hand()], 1.3, GestureState.ERASER_READY),
            ("undo", [make_hand(up="")], 1.0, GestureState.UNDO),
            ("clear all", BOTH, 1.2, GestureState.CLEAR_ALL),
        ):
            with self.subTest(name):
                self.setUp()
                self.assertIs(self.hands.hold(seconds, *scene).state, state)
                self.hands.hold(0.2, SPLIT)
                self.assertGreaterEqual(self.seconds_until_ink(), 0.32)
                self.hands.hold(0.4, JOINED)
                self.hands.hold(0.3, SPLIT)
                self.assertLessEqual(self.seconds_until_ink(), 0.25)

    def test_pointer_is_dark_while_waiting(self):
        self.hands.hold(0.8, make_hand(up="thumb"))
        self.hands.hold(0.2, SPLIT)
        self.assertIs(self.hands.hold(0.25, JOINED).state, GestureState.DRAWING)
        self.assertIsNone(self.hands.document.active)


if __name__ == "__main__":
    unittest.main()
