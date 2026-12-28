import math
import random
import unittest

from air_whiteboard.config.settings import (
    GestureSettings, MappingSettings, SmoothingSettings, TrackingSettings,
)
from air_whiteboard.gestures.fingers import Fingers, Pose, recognise_pose
from air_whiteboard.gestures.state_machine import (
    EndErase, EndStroke, EraseTo, GestureMachine, GestureState, SelectColour, StartStroke,
)
from air_whiteboard.tracking.selection import HandSelector
from tests.fake_hands import DRAW, OPEN, PICTURE_ASPECT, make_hand
from tests.test_drawing_gesture import RealHandTests

FRAME_S = 1 / 30
SCREEN = 16 / 9
LIMITS = GestureSettings()
RED, GREEN = {"up": "thumb"}, {"up": "thumb index"}
YELLOW = {"up": "thumb index middle", "spread": 20}
REST, PALM = {"up": "index"}, {"up": OPEN}


class PoseTests(unittest.TestCase):
    def test_real_measurements_give_the_right_pose(self):
        expected = {"red": Pose.RED, "green": Pose.GREEN, "yellow": Pose.YELLOW,
                    "open palm": Pose.OPEN_PALM}
        for name, ranges in RealHandTests.MEASURED.items():
            for level in range(3):
                fingers = Fingers(*(v[level] for v in ranges[:5]),
                                  split=0.12 if name.startswith("draw") else 0.30)
                with self.subTest(name, level=level):
                    self.assertIs(recognise_pose(fingers, LIMITS), expected.get(name))

    def test_half_bent_fingers_are_no_gesture(self):
        for finger in range(4):
            reaches = [0.8, 0.8, 0.8, 0.8]
            reaches[finger] = 0.5
            self.assertIsNone(recognise_pose(Fingers(*reaches, thumb=1.9, split=0.3), LIMITS))

    def test_open_palm_works_with_a_relaxed_thumb(self):
        self.assertIs(recognise_pose(Fingers(0.76, 0.81, 0.82, 0.90, thumb=1.40, split=0.3), LIMITS),
                      Pose.OPEN_PALM)
        self.assertIsNone(recognise_pose(Fingers(0.8, 0.8, 0.8, 0.8, thumb=0.9, split=0.3), LIMITS))

    def test_loose_thumb_on_a_drawing_hand_is_not_yellow(self):
        self.assertIsNone(recognise_pose(Fingers(0.9, 0.9, 0, 0, thumb=1.9, split=0.1), LIMITS))


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.now = 10.0
        self.selector = HandSelector(TrackingSettings(), MappingSettings(), SCREEN)
        self.machine = GestureMachine(LIMITS, SmoothingSettings(), SCREEN)
        self.actions = []
        self.see(REST, 0.5)

    def see(self, hand, seconds, **details):
        for _ in range(round(seconds / FRAME_S)):
            self.now += FRAME_S
            hands = [make_hand(**hand, **details)] if hand is not None else []
            result = self.machine.process(self.selector.process(hands, self.now, PICTURE_ASPECT))
            self.actions += result.actions
        return result

    def selections(self):
        return [a.name for a in self.actions if isinstance(a, SelectColour)]

    def count(self, kind):
        return sum(isinstance(a, kind) for a in self.actions)

    def start_drawing(self):
        self.see({"up": DRAW, "spread": 20}, 0.3)
        result = self.see({"up": DRAW}, 0.5)
        self.assertIs(result.state, GestureState.DRAWING)

    def test_each_gesture_selects_its_colour_once(self):
        for gesture, name, state in (
            (RED, "red", GestureState.RED), (GREEN, "green", GestureState.GREEN),
            (YELLOW, "yellow", GestureState.YELLOW),
        ):
            with self.subTest(name):
                self.actions.clear()
                self.see(REST, 0.3)
                self.assertIs(self.see(gesture, 5.0).state, state)
                self.assertEqual(self.selections(), [name])

    def test_same_colour_needs_a_release_first(self):
        self.see(RED, 1.0)
        self.see(REST, 0.04)
        self.see(RED, 1.0)
        self.assertEqual(self.selections(), ["red"])
        self.see(REST, 0.3)
        self.see(RED, 1.0)
        self.assertEqual(self.selections(), ["red", "red"])

    def test_a_short_flash_selects_nothing(self):
        for gesture in (RED, GREEN, YELLOW, PALM):
            self.see(gesture, 0.2)
            self.see(REST, 0.2)
        self.assertEqual(self.actions, [])

    def test_opening_the_hand_finger_by_finger_selects_nothing(self):
        for up in ("thumb", "thumb index", "thumb index middle", "thumb index middle ring", OPEN):
            self.see({"up": up, "spread": 20}, 0.1)
        self.assertEqual(self.selections(), [])

    def test_colour_gesture_stops_a_stroke_and_drawing_needs_a_new_start(self):
        self.start_drawing()
        self.see(YELLOW, 0.6)
        kinds = [type(a) for a in self.actions if isinstance(a, (EndStroke, SelectColour))]
        self.assertEqual(kinds, [EndStroke, SelectColour])
        self.see({"up": DRAW}, 0.5)
        self.assertEqual(self.count(StartStroke), 2)

    def test_splitting_the_fingers_with_a_folded_thumb_selects_nothing(self):
        self.start_drawing()
        self.see({"up": DRAW, "spread": 20}, 2.0)
        self.assertEqual(self.selections(), [])

    def move_palm(self, seconds=0.5, start=0.5, up=OPEN):
        for i in range(round(seconds / FRAME_S)):
            result = self.see({"up": up}, FRAME_S, wrist=(start - 0.01 * i, 0.75))
        return result

    def test_open_palm_shows_the_eraser_but_deletes_nothing_until_it_moves(self):
        self.assertIsNone(self.see(PALM, 0.25).eraser)
        result = self.see(PALM, 5.0)
        self.assertIs(result.state, GestureState.ERASER_READY)
        self.assertIsNotNone(result.eraser)
        self.assertIsNone(result.cursor)
        self.assertEqual(self.actions, [])
        result = self.move_palm()
        self.assertIs(result.state, GestureState.ERASING)
        self.assertGreater(self.count(EraseTo), 0)

    def test_erasing_begins_where_the_movement_began(self):
        resting = self.see(PALM, 2.0).eraser
        self.move_palm()
        first = next(a for a in self.actions if isinstance(a, EraseTo)).point
        self.assertLess(math.dist(first, resting), 10)

    def test_trembling_and_slow_drifting_do_not_erase(self):
        rng = random.Random(4)
        for i in range(300):
            self.see(PALM, FRAME_S, wrist=(0.5 + rng.gauss(0, 0.0015),
                                           0.72 + 0.05 * i / 300 + rng.gauss(0, 0.0015)))
        self.assertEqual(self.actions, [])

    def test_erasing_continues_when_the_hand_stops_again(self):
        self.see(PALM, 0.5)
        self.move_palm()
        self.assertIs(self.see(PALM, 2.0, wrist=(0.36, 0.75)).state, GestureState.ERASING)
        self.assertEqual(self.count(EndErase), 0)

    def test_closing_the_hand_ends_erasing_once_and_it_must_move_again(self):
        self.see(PALM, 0.5)
        self.move_palm()
        result = self.see(REST, 0.5, wrist=(0.36, 0.75))
        self.assertIsNone(result.eraser)
        self.assertEqual(self.count(EndErase), 1)
        self.actions.clear()
        self.assertIs(self.see(PALM, 2.0, wrist=(0.36, 0.75)).state, GestureState.ERASER_READY)
        self.assertEqual(self.actions, [])

    def test_brief_finger_movement_does_not_end_erasing(self):
        self.see(PALM, 0.5)
        self.move_palm()
        there = {"wrist": (0.36, 0.75)}
        self.see({"up": "thumb index middle ring"}, 0.07, **there)
        self.see({"up": "index middle ring pinky"}, 1.0, **there)
        self.assertEqual(self.count(EndErase), 0)

    def test_tracking_loss_ends_erasing_at_once(self):
        self.see(PALM, 0.5)
        self.move_palm()
        result = self.see(None, 0.034)
        self.assertIsInstance(self.actions[-1], EndErase)
        self.assertIsNone(result.eraser)

    def test_eraser_follows_the_palm_naturally_and_reaches_every_edge(self):
        def eraser(x, y):
            self.setUp()
            return self.see(PALM, 2.0, wrist=(x, y)).eraser

        middle = eraser(0.5, 0.7)
        self.assertGreater(eraser(0.4, 0.7)[0], middle[0])
        self.assertLess(eraser(0.5, 0.6)[1], middle[1])
        self.assertLess(eraser(0.5, 0.43)[1], 1)
        self.assertGreater(eraser(0.5, 0.99)[1], 999)

    def test_opening_the_hand_puts_the_eraser_near_the_pointer(self):
        self.see({"up": DRAW, "spread": 20}, 0.5)
        pointer = self.see({"up": DRAW}, 0.05).cursor
        eraser = self.see(PALM, 1.0).eraser
        self.assertLess(abs(pointer[1] - eraser[1]), 200)

    def test_drawing_and_erasing_never_overlap(self):
        self.start_drawing()
        self.see(PALM, 0.5)
        self.move_palm()
        self.see({"up": DRAW}, 1.0, wrist=(0.36, 0.75))
        self.assertEqual((self.count(StartStroke), self.count(EndErase)), (2, 1))
        drawing = erasing = False
        for action in self.actions:
            drawing = isinstance(action, StartStroke) or (drawing and not isinstance(action, EndStroke))
            erasing = isinstance(action, EraseTo) or (erasing and not isinstance(action, EndErase))
            self.assertFalse(drawing and erasing)


if __name__ == "__main__":
    unittest.main()
