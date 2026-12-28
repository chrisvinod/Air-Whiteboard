import dataclasses
import math
import unittest
from unittest import mock

import numpy as np

from air_whiteboard.config.settings import (
    CANVAS_HEIGHT, GestureSettings, MappingSettings, SmoothingSettings, TrackingSettings,
)
from air_whiteboard.gestures.fingers import (
    Fingers, can_start_drawing, measure_fingers, reason_to_stop,
)
from air_whiteboard.gestures import state_machine
from air_whiteboard.gestures.state_machine import (
    AddPoint, EndStroke, GestureMachine, GestureState, StartStroke,
)
from air_whiteboard.tracking.selection import HandSelector
from tests.fake_hands import DRAW, OPEN, PICTURE_ASPECT, SLIGHT, SPLIT, make_hand

FRAME_S = 1 / 30
SCREEN = 16 / 9
LIMITS = GestureSettings()


def can_start(fingers, turned=0):
    return can_start_drawing(fingers, turned, LIMITS)


def can_keep(fingers, turned=0):
    return reason_to_stop(fingers, turned, LIMITS) is None


def pose(up, **details):
    return measure_fingers(make_hand(up=up, **details).world)


class FingerTests(unittest.TestCase):
    def test_only_the_drawing_gesture_can_start_a_stroke(self):
        self.assertTrue(can_start(pose(DRAW)))
        for name, up, spread in (
            ("fist", "", 0), ("red", "thumb", 0), ("green", "thumb index", 0),
            ("yellow", "thumb index middle", SPLIT), ("spaced", DRAW, SPLIT), ("open palm", OPEN, 0),
            ("index only", "index", 0), ("three fingers", "index middle ring", 0),
        ):
            with self.subTest(name):
                self.assertFalse(can_start(pose(up, spread=spread)))

    def test_works_at_any_size_and_angle(self):
        for details in ({"size": 0.08}, {"size": 0.3}, {"tilt": 45}, {"tilt": -45}, {"roll": 40}):
            with self.subTest(**details):
                self.assertTrue(can_start(pose(DRAW, **details)))

    def test_thumb_out_ends_a_stroke_and_prevents_a_new_one(self):
        fingers = pose("thumb index middle")
        self.assertFalse(can_keep(fingers))
        self.assertFalse(can_start(fingers))

    def test_clear_separation_and_open_palm_end_a_stroke(self):
        self.assertFalse(can_keep(pose(DRAW, spread=SPLIT)))
        self.assertFalse(can_keep(pose(OPEN)))

    def test_split_ignores_depth_errors_and_finger_length(self):
        hand = make_hand(up=DRAW).world
        joined = measure_fingers(hand).split
        for landmark, change in ((8, (0, 0, 0.02)), (12, (0, 0, -0.02)), (12, (0, -0.01, 0))):
            moved = hand.copy()
            moved[landmark] += change
            with self.subTest(landmark=landmark, change=change):
                self.assertAlmostEqual(measure_fingers(moved).split, joined, delta=0.02)

    def test_gap_is_found_when_the_hand_is_turned_and_depth_is_missed(self):
        for turned in (0, 25, 45, -45):
            for spread, joined in ((0, True), (8, False)):
                world = make_hand(up=DRAW, spread=spread, tilt=turned).world.copy()
                world[[8, 12], 2] = world[[8, 12], 2].mean()
                fingers = measure_fingers(world)
                with self.subTest(turned=turned, spread=spread):
                    self.assertEqual(can_start(fingers), joined)
                    self.assertEqual(can_keep(fingers), joined)

    def test_small_separation_keeps_drawing_but_does_not_start(self):
        fingers = pose(DRAW, spread=SLIGHT)
        self.assertTrue(LIMITS.fingers_joined < fingers.split < LIMITS.fingers_separated)
        self.assertTrue(can_keep(fingers))
        self.assertFalse(can_start(fingers))


class RealHandTests(unittest.TestCase):
    MEASURED = {
        "draw still": ((.83, .84, .85), (.91, .91, .92), (-.23, -.18, -.12),
                       (-.30, -.26, -.21), (.82, .84, .87), (.15, .16, .18)),
        "draw moving": ((.80, .88, .90), (.88, .96, .98), (-.18, -.09, .09),
                        (-.21, -.09, .05), (.73, .90, .98), (.18, .22, .26)),
        "spaced": ((.84, .86, .87), (.90, .91, .92), (-.08, .01, .05),
                   (-.20, -.14, -.06), (.81, .87, .91), (.33, .35, .37)),
        "red": ((-.22, -.19, -.17), (-.10, -.09, -.08), (-.17, -.16, -.15),
                (-.15, -.09, -.05), (1.90, 1.93, 1.97), (.32, .33, .34)),
        "green": ((.79, .80, .81), (.08, .11, .14), (-.16, -.13, -.11),
                  (.04, .06, .08), (2.13, 2.15, 2.17), (.70, .72, .74)),
        "yellow": ((.83, .85, .85), (.92, .93, .93), (.08, .11, .13),
                   (.10, .12, .15), (1.88, 1.90, 1.93), (.37, .38, .40)),
        "open palm": ((.75, .76, .78), (.79, .80, .81), (.80, .81, .81),
                      (.89, .90, .90), (1.91, 1.94, 1.95), (.36, .37, .38)),
        "fist": ((-.26, -.24, -.22), (-.12, -.11, -.10), (-.25, -.24, -.23),
                 (-.35, -.33, -.32), (1.22, 1.25, 1.27), (.27, .29, .30)),
    }

    def test_limits_fit_the_real_hand(self):
        for name, ranges in self.MEASURED.items():
            if name == "spaced":
                continue
            drawing = name.startswith("draw")
            for level in range(3):
                fingers = Fingers(*(values[level] for values in ranges[:5]), split=0.12)
                with self.subTest(name, level=level):
                    self.assertEqual(can_start(fingers), drawing)
                    self.assertEqual(can_keep(fingers), drawing)


class DrawingTests(unittest.TestCase):
    def setUp(self):
        self.now = 50.0
        self.selector = HandSelector(TrackingSettings(), MappingSettings(), SCREEN)
        self.machine = GestureMachine(LIMITS, SmoothingSettings(), SCREEN)
        self.actions = []
        self.see(make_hand(up=DRAW, spread=20), pictures=10)

    def split(self, **details):
        return self.see(make_hand(up=DRAW, spread=20, **details), pictures=8)

    def see(self, *hands, pictures=1):
        for _ in range(pictures):
            self.now += FRAME_S
            hand = self.selector.process(list(hands), self.now, PICTURE_ASPECT)
            result = self.machine.process(hand)
            self.actions += result.actions
        return result

    def draw(self, pictures=15, **details):
        return self.see(make_hand(up=DRAW, **details), pictures=pictures)

    def count(self, kind):
        return sum(isinstance(action, kind) for action in self.actions)

    def test_drawing_starts_only_after_the_hold_time(self):
        self.assertIs(self.draw(pictures=3).state, GestureState.NEUTRAL)
        self.assertIs(self.draw(pictures=2).state, GestureState.DRAWING)
        self.assertEqual(self.actions, [])
        self.draw(pictures=5)
        self.assertEqual(self.count(StartStroke), 1)

    def test_ink_starts_where_the_hand_is_after_the_delay(self):
        for i in range(12):
            result = self.draw(pictures=1, wrist=(0.5 - 0.01 * i, 0.75))
            if self.actions:
                break
        self.assertEqual(self.actions, [StartStroke(result.cursor)])
        self.assertGreaterEqual(i, 5)

    def test_splitting_before_the_ink_starts_leaves_nothing(self):
        for _ in range(5):
            self.assertIs(self.draw(pictures=5).state, GestureState.DRAWING)
            self.split()
        self.assertEqual(self.actions, [])

    def test_a_short_flash_of_the_gesture_draws_nothing(self):
        for _ in range(5):
            self.see(make_hand(up="index"), pictures=10)
            self.draw(pictures=3)
        self.assertEqual(self.actions, [])

    def test_opening_and_closing_the_hand_draws_nothing(self):
        for up in ("", "index", "index middle", "index middle ring", OPEN, "", OPEN, DRAW, ""):
            self.see(make_hand(up=up), pictures=3)
        self.assertEqual(self.actions, [])

    def test_separating_ends_and_rejoining_starts_a_new_stroke(self):
        self.draw()
        self.see(make_hand(up=DRAW, spread=SPLIT), pictures=6)
        self.assertEqual(self.count(EndStroke), 1)
        self.draw()
        self.assertEqual(self.count(StartStroke), 2)

    def test_brief_separation_does_not_cut_the_stroke_or_lose_points(self):
        self.draw()
        before = self.count(AddPoint)
        self.see(make_hand(up=DRAW, spread=20))
        self.assertEqual(self.count(AddPoint), before)
        self.draw(pictures=3)
        self.assertEqual(self.count(AddPoint), before + 4)
        self.assertEqual(self.count(EndStroke), 0)

    def test_drawing_starts_quickly_with_real_measurements(self):
        rng = np.random.default_rng(4)
        real = state_machine.measure_fingers
        delays = []
        for _ in range(100):
            self.setUp()
            with mock.patch.object(state_machine, "measure_fingers", lambda world: dataclasses.replace(
                    real(world), split=float(np.clip(rng.normal(0.14, 0.02), 0.08, 0.188)))):
                pictures = 1
                while self.draw(pictures=1).state is not GestureState.DRAWING:
                    pictures += 1
            delays.append(pictures * FRAME_S)
        self.assertLessEqual(np.percentile(delays, 95), 0.25)

    def test_fingers_that_are_not_quite_joined_almost_never_start(self):
        rng = np.random.default_rng(4)
        real = state_machine.measure_fingers
        with mock.patch.object(state_machine, "measure_fingers", lambda world: dataclasses.replace(
                real(world), split=float(np.clip(rng.normal(0.21, 0.025), 0.15, 0.27)))):
            self.draw(pictures=900)
        self.assertLessEqual(self.count(StartStroke), 1)

    def test_visible_ink_is_kept_when_the_hand_drifts_back(self):
        self.draw(pictures=15, wrist=(0.65, 0.7))
        for i in range(24):
            shrink = 1 - 0.12 * max(0, i - 12) / 12
            result = self.draw(pictures=1, wrist=(0.65 - 0.012 * i, 0.7), size=0.18 * shrink)
        visible_end = result.cursor
        self.see(make_hand(up=DRAW, spread=SPLIT, size=0.16, wrist=(0.36, 0.7)), pictures=6)
        self.assertEqual(self.count(EndStroke), 1)
        kept_end = [a for a in self.actions if isinstance(a, AddPoint)][-1].point
        self.assertGreaterEqual(kept_end[0], visible_end[0])

    def test_hand_turned_too_far_does_not_draw(self):
        self.draw(pictures=30, tilt=60)
        self.assertEqual(self.actions, [])
        self.draw(pictures=30, tilt=30)
        self.assertEqual(self.count(StartStroke), 1)

    def test_leaving_the_gesture_adds_no_hook(self):
        self.draw()
        before = self.count(AddPoint)
        for step in range(6):
            self.see(make_hand(up=DRAW, spread=SPLIT, wrist=(0.5, 0.75 + step * 0.02)))
        self.assertLessEqual(self.count(AddPoint), before + 1)
        self.assertEqual(self.count(EndStroke), 1)

    def test_tracking_loss_ends_the_stroke_at_once(self):
        self.draw()
        result = self.see()
        self.assertIsInstance(self.actions[-1], EndStroke)
        self.assertIs(result.state, GestureState.NO_HAND)
        self.assertIsNone(result.cursor)

    def test_after_tracking_loss_a_new_stroke_starts_at_the_new_place(self):
        self.draw(wrist=(0.7, 0.75))
        self.see()
        self.split(wrist=(0.4, 0.75))
        self.actions.clear()
        self.draw(wrist=(0.4, 0.75))
        self.assertIsInstance(self.actions[0], StartStroke)
        starts_at = self.actions[0].point
        ends_at = self.actions[-1].point
        self.assertAlmostEqual(starts_at[0], ends_at[0], delta=6)

    def test_left_hand_never_draws(self):
        self.see(make_hand(side="Left", up=DRAW), pictures=60)
        self.assertEqual(self.actions, [])

    def test_pointer_is_shown_whenever_index_and_middle_are_up(self):
        self.assertIsNotNone(self.draw().cursor)
        for details in ({"up": DRAW, "spread": SPLIT}, {"up": "thumb index middle"}):
            result = self.see(make_hand(**details), pictures=6)
            self.assertIs(result.state, GestureState.NEUTRAL)
            self.assertIsNotNone(result.cursor)
        for up in ("", "index", "thumb"):
            self.assertIsNone(self.see(make_hand(up=up), pictures=6).cursor)

    def pull_back(self, seconds, start_m=0.55, end_m=0.85):
        count = round(seconds / FRAME_S)
        for i in range(1, count + 1):
            shrink = start_m / (start_m + (end_m - start_m) * i / count)
            wrist = (0.5 + 0.1 * shrink, 0.5 + 0.1 * shrink)
            result = self.see(make_hand(up=DRAW, size=0.18 * shrink, wrist=wrist))
        return result

    def test_pulling_the_hand_back_ends_the_stroke_without_a_tail(self):
        for seconds in (0.3, 0.5, 0.8):
            with self.subTest(seconds=seconds):
                self.setUp()
                self.draw(pictures=30, wrist=(0.6, 0.6))
                lifted_at = [a for a in self.actions if not isinstance(a, EndStroke)][-1].point
                self.assertIs(self.pull_back(seconds).state, GestureState.NEUTRAL)
                self.assertEqual(self.count(EndStroke), 1)
                last = [a for a in self.actions if not isinstance(a, EndStroke)][-1].point
                self.assertLess(math.dist(lifted_at, last), 25)

    def test_after_pulling_back_the_fingers_must_be_rejoined(self):
        self.draw(pictures=30, wrist=(0.6, 0.6))
        self.pull_back(0.5)
        far = {"size": 0.115, "wrist": (0.565, 0.565)}
        self.draw(pictures=60, **far)
        self.assertEqual(self.count(StartStroke), 1)
        self.split(**far)
        self.draw(pictures=10, **far)
        self.assertEqual(self.count(StartStroke), 2)

    def test_returning_with_joined_fingers_never_resumes_drawing(self):
        self.draw(pictures=30)
        self.pull_back(0.5)
        for _ in range(5):
            self.see(pictures=10)
            result = self.draw(pictures=30)
        self.assertEqual(self.count(StartStroke), 1)
        self.assertIsNotNone(result.cursor)
        self.split()
        self.draw()
        self.assertEqual(self.count(StartStroke), 2)

    def test_new_hand_with_joined_fingers_does_not_draw_yet(self):
        self.see(pictures=5)
        self.draw(pictures=60)
        self.assertEqual(self.actions, [])

    def test_turning_the_hand_away_and_back_is_not_a_release(self):
        self.draw()
        self.draw(pictures=20, tilt=60)
        self.assertEqual(self.count(EndStroke), 1)
        self.draw(pictures=60)
        self.assertEqual(self.count(StartStroke), 1)

    def test_briefly_loose_fingers_in_small_loops_do_not_end_a_stroke(self):
        self.draw()
        for _ in range(10):
            self.draw(pictures=3, spread=5)
            self.draw(pictures=5)
        self.assertEqual(self.count(EndStroke), 0)

    def test_fingers_that_stay_loose_end_the_stroke(self):
        self.draw()
        self.draw(pictures=15, spread=5)
        self.assertEqual(self.count(EndStroke), 1)

    def test_slowly_drifting_back_keeps_the_whole_stroke(self):
        self.draw(pictures=30, wrist=(0.6, 0.6))
        before = self.count(AddPoint)
        self.assertIs(self.pull_back(4.0).state, GestureState.DRAWING)
        self.assertEqual(self.count(EndStroke), 0)
        self.assertGreater(self.count(AddPoint) - before, 100)

    def test_noisy_measurements_do_not_end_a_stroke(self):
        rng = np.random.default_rng(5)
        self.draw(pictures=10)
        for _ in range(900):
            hand = make_hand(up=DRAW)
            noisy = dataclasses.replace(
                hand,
                points=hand.points + rng.normal(0, 0.002, hand.points.shape),
                world=hand.world + rng.normal(0, 0.0015, hand.world.shape),
            )
            self.see(noisy)
        self.assertEqual(self.count(EndStroke), 0)

    def test_cursor_uses_canvas_units(self):
        x, y = self.draw(pictures=60, wrist=(-1, 3)).cursor
        self.assertAlmostEqual(x, CANVAS_HEIGHT * SCREEN, places=3)
        self.assertAlmostEqual(y, CANVAS_HEIGHT, places=3)

    def test_interrupt_ends_a_stroke_only_once(self):
        self.draw()
        self.assertEqual(self.machine.interrupt(), [EndStroke()])
        self.assertEqual(self.machine.interrupt(), [])


if __name__ == "__main__":
    unittest.main()
