import dataclasses
import math
import random
import unittest

import numpy as np

from air_whiteboard.gestures.state_machine import (
    ClearAll, EraseTo, GestureState, SelectColour, StartStroke, Undo,
)
from tests.fake_hands import OPEN, curl, make_hand
from tests.test_reliability import Hands

FRAME_S = 1 / 30
FINGERS = ("index", "middle", "ring", "pinky")
POSES = {
    "draw": (0, 0, 1, 1, 0, 0), "red": (1, 1, 1, 1, 1, 0), "green": (0, 1, 1, 1, 1, 0),
    "yellow": (0, 0, 1, 1, 1, 20), "palm": (0, 0, 0, 0, 1, 15), "fist": (1, 1, 1, 1, 0, 0),
}
SPLIT = (0, 0, 1, 1, 0, 20)
EXPECTED = {"draw": ["start"], "red": ["red"], "green": ["green"], "yellow": ["yellow"],
            "palm": [], "fist": ["undo"]}


def hand_between(pose, x, noise):
    *folded, thumb, spread = pose
    thumb_out = make_hand(up=OPEN, spread=spread, wrist=(x, 0.75))
    thumb_in = make_hand(up="index middle ring pinky", spread=spread, wrist=(x, 0.75))
    hand = dataclasses.replace(
        thumb_out, points=thumb_out.points * thumb + thumb_in.points * (1 - thumb),
        world=thumb_out.world * thumb + thumb_in.world * (1 - thumb),
    )
    for name, amount in zip(FINGERS, folded):
        if amount > 0:
            hand = curl(hand, name, 0.75 * amount)
    return dataclasses.replace(
        hand, points=hand.points + noise.normal(0, 0.0015, hand.points.shape),
        world=hand.world + noise.normal(0, 0.0008, hand.world.shape),
    )


class SwitchingTests(unittest.TestCase):
    def switch(self, start, target, rng, noise):
        hands = Hands()
        for x in (100, 300):
            hands.document.start_stroke((x, 950))
            hands.document.end_stroke()
        x = 0.6
        hands.hold(0.4, hand_between(SPLIT, x, noise))
        for i in range(45):
            if start == "draw" or (start == "palm" and i > 12):
                x -= 0.003
            hands.see([hand_between(POSES[start], x, noise)])
        duration = rng.uniform(0.12, 0.8)
        delays = [rng.uniform(0, 0.25) for _ in range(6)]
        happened = []
        for i in range(round((duration + 1.7) / FRAME_S)):
            pose = []
            for old, new, delay in zip(POSES[start], POSES[target], delays):
                part = min(1.0, max(0.0, (i * FRAME_S - delay) / duration))
                pose.append(old + (new - old) * (1 - math.cos(math.pi * part)) / 2)
            result = hands.see([hand_between(pose, x, noise)])[1]
            for action in result.actions:
                match action:
                    case StartStroke():
                        happened.append("start")
                    case SelectColour(name):
                        happened.append(name)
                    case Undo():
                        happened.append("undo")
                    case EraseTo() if start != "palm":
                        happened.append("erase")
                    case ClearAll():
                        happened.append("clear")
        return happened, result

    def test_every_change_gives_only_the_new_gesture(self):
        rng, noise = random.Random(11), np.random.default_rng(11)
        for start in POSES:
            for target in POSES:
                if start == target:
                    continue
                expected = EXPECTED[target]
                if (start, target) == ("palm", "fist"):
                    expected = []
                for attempt in range(8):
                    with self.subTest(start=start, target=target, attempt=attempt):
                        happened, result = self.switch(start, target, rng, noise)
                        self.assertEqual(happened, expected)
                        if target == "palm":
                            self.assertIs(result.state, GestureState.ERASER_READY)


if __name__ == "__main__":
    unittest.main()
