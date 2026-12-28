import dataclasses
import random
import unittest

import numpy as np

from air_whiteboard.config.settings import Settings
from air_whiteboard.drawing.document import Document
from air_whiteboard.gestures.fingers import (
    Fingers, Pose, can_start_drawing, reason_to_stop, recognise_pose,
)
from air_whiteboard.gestures.fist import is_fist
from air_whiteboard.gestures.state_machine import (
    AddPoint, ClearAll, EndErase, EndStroke, EraseTo, GestureMachine, GestureState,
    SelectColour, StartStroke, Undo,
)
from air_whiteboard.tracking.selection import HandSelector, HandStatus
from tests.fake_hands import DRAW, OPEN, PICTURE_ASPECT, make_hand
from tests.test_drawing_gesture import RealHandTests

FRAME_S = 1 / 30
SCREEN = 16 / 9
MEASURED_SPLIT = {"draw still": 0.11, "draw moving": 0.13, "spaced": 0.27, "red": 0.26,
                  "green": 0.30, "yellow": 0.44, "open palm": 0.32, "fist": 0.27}


class Hands:
    def __init__(self):
        settings = Settings()
        self.selector = HandSelector(settings.tracking, settings.mapping, SCREEN)
        self.machine = GestureMachine(settings.gestures, settings.smoothing, SCREEN)
        self.document = Document(settings.canvas)
        self.now = 1.0

    def see(self, hands, elapsed=FRAME_S):
        self.now += elapsed
        hand = self.selector.process(hands, self.now, PICTURE_ASPECT)
        result = self.machine.process(hand)
        for action in result.actions:
            self.apply(action)
        return hand, result

    def apply(self, action):
        document = self.document
        match action:
            case StartStroke(point):
                document.start_stroke(point)
            case AddPoint(point, changing):
                document.add_point(point, changing)
            case EndStroke():
                document.end_stroke()
            case SelectColour(name):
                document.select_colour(name)
            case EraseTo(point):
                document.erase_to(point)
            case EndErase():
                document.end_erase()
            case Undo():
                document.undo()
            case ClearAll():
                document.clear_all()

    def hold(self, seconds, *hands):
        for _ in range(round(seconds / FRAME_S)):
            result = self.see(list(hands))[1]
        return result


class MeasuredHandTests(unittest.TestCase):
    def test_every_measured_pose_is_exactly_one_gesture(self):
        poses = {"red": Pose.RED, "green": Pose.GREEN, "yellow": Pose.YELLOW,
                 "open palm": Pose.OPEN_PALM}
        limits = Settings().gestures
        for name, ranges in RealHandTests.MEASURED.items():
            for level in range(3):
                fingers = Fingers(*(v[level] for v in ranges[:5]), split=MEASURED_SPLIT[name])
                with self.subTest(pose=name, level=level):
                    drawing = name.startswith("draw")
                    self.assertEqual(can_start_drawing(fingers, 25, limits), drawing)
                    self.assertEqual(reason_to_stop(fingers, 25, limits) is None, drawing)
                    self.assertIs(recognise_pose(fingers, limits), poses.get(name))
                    self.assertEqual(is_fist(fingers, limits), name == "fist")

    def test_one_session_with_every_gesture(self):
        hands = Hands()
        hands.hold(0.6, make_hand(up=DRAW, spread=20))
        self.assertIs(hands.hold(1.0, make_hand(up=DRAW)).state, GestureState.DRAWING)
        self.assertIs(hands.hold(0.8, make_hand(up="thumb index")).state, GestureState.GREEN)
        self.assertEqual(len(hands.document.strokes), 1)
        self.assertIs(hands.hold(0.8, make_hand()).state, GestureState.ERASER_READY)
        self.assertIs(hands.hold(1.2, make_hand(up="")).state, GestureState.UNDO)
        self.assertEqual(hands.document.strokes, [])
        hands.hold(0.6, make_hand(up=DRAW, spread=20))
        hands.hold(1.0, make_hand(up=DRAW))
        both = (make_hand(), make_hand(side="Left", wrist=(0.8, 0.75)))
        self.assertIs(hands.hold(1.6, *both).state, GestureState.CLEAR_ALL)
        self.assertEqual(hands.document.strokes, [])


class RandomHandsTests(unittest.TestCase):
    KINDS = {StartStroke, AddPoint, EndStroke, SelectColour, EraseTo, EndErase, Undo, ClearAll}

    def random_scene(self, rng):
        odd = {"up": rng.choice(("", "thumb", "index", "index middle ring", DRAW, OPEN)),
               "spread": rng.choice((0, 4, 9, 20)), "tilt": rng.choice((0, 40, 62, 80)),
               "back": rng.random() < 0.1, "score": rng.choice((0.98, 0.75))}
        return rng.choices((
            ({"up": DRAW, "spread": 20}, None, True, 0.4),
            ({"up": DRAW}, None, True, 1.5),
            ({"up": rng.choice(("thumb", "thumb index"))}, None, False, 0.7),
            ({"up": OPEN}, None, True, 1.6),
            ({"up": ""}, None, False, 1.3),
            ({"up": OPEN}, OPEN, False, 1.6),
            (odd, rng.choice((None, "", OPEN)), rng.random() < 0.5, 0.6),
            (None, rng.choice((None, OPEN)), False, 0.5),
        ), weights=(5, 5, 2, 3, 3, 1, 2, 1))[0]

    def test_rules_hold(self):
        happened = set()
        for seed in range(6):
            with self.subTest(seed=seed):
                happened |= self.run_chaos(seed)
        self.assertEqual(happened, self.KINDS, "Not everything was tried")

    def run_chaos(self, seed):
        rng, noise = random.Random(seed), np.random.default_rng(seed)
        hands = Hands()
        x, y = 0.4, 0.72
        happened = set()
        drawing = erasing = False
        opened = apart = True
        for _ in range(150):
            fingers, left, moves, seconds = self.random_scene(rng)
            dx, dy = (rng.uniform(-0.012, 0.012), rng.uniform(-0.008, 0.008)) if moves else (0, 0)
            for _ in range(max(1, round(rng.uniform(0.3, 1.5) * seconds / FRAME_S))):
                x, y = min(0.6, max(0.2, x + dx)), min(0.85, max(0.6, y + dy))
                scene = []
                if fingers is not None:
                    scene.append(make_hand(wrist=(x, y), **fingers))
                if left is not None:
                    scene.append(make_hand(side="Left", up=left, wrist=(0.8, 0.75)))
                if rng.random() < 0.01:
                    scene = []
                scene = [dataclasses.replace(
                    h, points=h.points + noise.normal(0, 0.0015, h.points.shape),
                    world=h.world + noise.normal(0, 0.0008, h.world.shape)) for h in scene]
                hand, result = hands.see(scene, elapsed=rng.choice((FRAME_S, FRAME_S, FRAME_S, 0.07)))
                usable = hand.status is HandStatus.OK and hand.stable
                opened |= fingers is not None and "index" in fingers["up"]
                apart |= len(scene) < 2

                self.assertFalse(result.cursor and result.eraser)
                for action in result.actions:
                    happened.add(type(action))
                    if not usable:
                        self.assertIsInstance(action, (AddPoint, EndStroke, EndErase))
                    match action:
                        case StartStroke():
                            self.assertFalse(drawing or erasing)
                            drawing = True
                        case AddPoint():
                            self.assertTrue(drawing)
                        case EndStroke():
                            self.assertTrue(drawing)
                            drawing = False
                        case EraseTo():
                            self.assertFalse(drawing)
                            erasing = True
                        case EndErase():
                            self.assertTrue(erasing)
                            erasing = False
                        case SelectColour():
                            self.assertFalse(drawing or erasing)
                        case Undo():
                            self.assertFalse(drawing or erasing)
                            self.assertTrue(opened, "Second undo with the same closed fist")
                            opened = False
                        case ClearAll():
                            self.assertFalse(drawing or erasing)
                            self.assertEqual(len(scene), 2)
                            self.assertTrue(apart, "Cleared twice without taking the hands apart")
                            apart = False
                if not usable:
                    self.assertFalse(drawing or erasing)
                    self.assertIsNone(result.cursor)
                    self.assertIsNone(result.eraser)
        while hands.document.undo():
            pass
        self.assertEqual(hands.document.strokes, [])
        return happened


if __name__ == "__main__":
    unittest.main()
