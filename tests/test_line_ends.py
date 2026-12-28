import dataclasses
import math
import random
import unittest

from air_whiteboard.config.settings import (
    CanvasSettings, GestureSettings, MappingSettings, SmoothingSettings, TrackingSettings,
)
from air_whiteboard.drawing.document import Document
from air_whiteboard.gestures.change import ChangeDetector
from air_whiteboard.gestures.fingers import Fingers
from air_whiteboard.gestures.state_machine import (
    AddPoint, EndStroke, GestureMachine, StartStroke,
)
from air_whiteboard.tracking.selection import HandSelector
from tests.fake_hands import DRAW, OPEN, PICTURE_ASPECT, curl, make_hand

FRAME_S = 1 / 30
SCREEN = 16 / 9


def blend(a, b, part):
    return dataclasses.replace(a, points=a.points * (1 - part) + b.points * part,
                               world=a.world * (1 - part) + b.world * part)


def changing_hand(target, x, part):
    drawing = make_hand(up=DRAW, wrist=(x, 0.75))
    thumb_out = blend(drawing, make_hand(up="thumb index middle", wrist=(x, 0.75)), part)
    if target == "fist":
        return curl(drawing, "index middle", part)
    if target == "red":
        return curl(thumb_out, "index middle", part)
    if target == "green":
        return curl(thumb_out, "middle", part)
    if target == "yellow":
        return blend(drawing, make_hand(up="thumb index middle", spread=20, wrist=(x, 0.75)), part)
    if target == "open palm":
        return blend(drawing, make_hand(up=OPEN, spread=20, wrist=(x, 0.75)), part)
    return blend(drawing, make_hand(up=DRAW, spread=20, wrist=(x, 0.75)), part)


class LineEndTests(unittest.TestCase):
    def setUp(self):
        self.now = 5.0
        self.selector = HandSelector(TrackingSettings(), MappingSettings(), SCREEN)
        self.machine = GestureMachine(GestureSettings(), SmoothingSettings(), SCREEN)
        self.document = Document(CanvasSettings(ink_smoothing=0))
        self.x = 0.65

    def see(self, hand):
        self.now += FRAME_S
        result = self.machine.process(self.selector.process([hand], self.now, PICTURE_ASPECT))
        for action in result.actions:
            if isinstance(action, StartStroke):
                self.document.start_stroke(action.point)
            elif isinstance(action, AddPoint):
                self.document.add_point(action.point, action.changing)
            elif isinstance(action, EndStroke):
                self.document.end_stroke()
        return result

    def draw(self):
        for _ in range(10):
            self.see(make_hand(up=DRAW, spread=20, wrist=(self.x, 0.75)))
        for _ in range(25):
            self.x -= 0.004
            result = self.see(make_hand(up=DRAW, wrist=(self.x, 0.75)))
        return result.cursor

    def test_changing_to_another_gesture_does_not_extend_the_line(self):
        for target in ("fist", "red", "green", "yellow", "open palm", "split"):
            for seconds in (0.15, 0.3, 0.45):
                with self.subTest(target, seconds=seconds):
                    self.setUp()
                    end = self.draw()
                    pictures = round(seconds / FRAME_S)
                    for i in range(1, pictures + 12):
                        self.see(changing_hand(target, self.x, min(1.0, i / pictures)))
                    self.assertEqual(len(self.document.strokes), 1)
                    self.assertLess(math.dist(self.document.strokes[0].points[-1], end), 30)

    def test_splitting_in_full_movement_keeps_the_end_of_the_line(self):
        self.draw()
        for i in range(1, 16):
            self.x -= 0.012
            before_split = self.see(changing_hand("split", self.x, 0 if i < 8 else 1))
            if i == 7:
                last_drawn = before_split.cursor
        self.assertGreaterEqual(self.document.strokes[0].points[-1][0], last_drawn[0])


class ChangeDetectorTests(unittest.TestCase):
    def test_normal_finger_movement_while_drawing_is_not_a_change(self):
        rng = random.Random(2)
        detector = ChangeDetector(GestureSettings())
        flagged = 0
        for i in range(900):
            wave = math.sin(i * FRAME_S * 2 * math.pi)
            fingers = Fingers(
                0.85 + 0.04 * wave + rng.gauss(0, 0.006), 0.93 + 0.04 * wave + rng.gauss(0, 0.006),
                -0.05 + 0.1 * wave, -0.08 + 0.1 * wave, thumb=0.86 + 0.12 * wave, split=0.13,
            )
            flagged += detector.update(fingers, i * FRAME_S)
        self.assertEqual(flagged, 0)

    def test_a_lasting_difference_becomes_normal(self):
        detector = ChangeDetector(GestureSettings())
        usual = Fingers(0.85, 0.93, 0, 0, thumb=0.8, split=0.1)
        looser = dataclasses.replace(usual, thumb=1.2)
        for i in range(30):
            detector.update(usual, i * FRAME_S)
        results = [detector.update(looser, (30 + i) * FRAME_S) for i in range(30)]
        self.assertTrue(results[0])
        self.assertFalse(results[-1])


if __name__ == "__main__":
    unittest.main()
