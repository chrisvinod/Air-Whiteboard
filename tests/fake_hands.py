import dataclasses
import math

import numpy as np

from air_whiteboard.tracking.landmarks import RawHand

PICTURE_ASPECT = 640 / 480

_SHAPE = np.array([
    (0.0, 0.0), (0.35, -0.2), (0.6, -0.45), (0.8, -0.65), (0.95, -0.8),
    (0.25, -1.0), (0.27, -1.45), (0.28, -1.75), (0.29, -2.0),
    (0.0, -1.0), (0.0, -1.5), (0.0, -1.85), (0.0, -2.1),
    (-0.22, -0.95), (-0.24, -1.4), (-0.25, -1.7), (-0.26, -1.95),
    (-0.42, -0.85), (-0.47, -1.15), (-0.5, -1.35), (-0.52, -1.55),
])


_FINGERS = {"index": 5, "middle": 9, "ring": 13, "pinky": 17}


def _posed(up: str, spread: float) -> np.ndarray:
    shape = _SHAPE.copy()
    for name, knuckle in _FINGERS.items():
        if name not in up:
            for joint, height in ((1, 1.25), (2, 1.0), (3, 0.75)):
                shape[knuckle + joint] = shape[knuckle] * height
    if "thumb" not in up:
        shape[2:5] = (0.4, -0.45), (0.2, -0.65), (0.0, -0.75)
    angle = math.radians(spread - 10)
    base = shape[5].copy()
    x, y = (shape[6:9] - base).T
    shape[6:9] = np.column_stack([x * math.cos(angle) - y * math.sin(angle),
                                  x * math.sin(angle) + y * math.cos(angle)]) + base
    return shape


OPEN = "thumb index middle ring pinky"
DRAW = "index middle"
SPLIT = 9
SLIGHT = 4


def make_hand(*, side="Right", back=False, tilt=0.0, roll=0.0, wrist=(0.5, 0.75),
              size=0.18, score=0.97, up=OPEN, spread=0.0) -> RawHand:
    shape = np.column_stack([_posed(up, spread), np.zeros(21)])
    if side == "Left":
        shape[:, 0] *= -1
    turn = math.radians(tilt + (180 if back else 0))
    x, z = shape[:, 0].copy(), shape[:, 2].copy()
    shape[:, 0] = x * math.cos(turn) + z * math.sin(turn)
    shape[:, 2] = -x * math.sin(turn) + z * math.cos(turn)
    lean = math.radians(roll)
    x, y = shape[:, 0].copy(), shape[:, 1].copy()
    shape[:, 0] = x * math.cos(lean) - y * math.sin(lean)
    shape[:, 1] = x * math.sin(lean) + y * math.cos(lean)
    points = shape * size
    points[:, 0] = points[:, 0] / PICTURE_ASPECT + wrist[0]
    points[:, 1] += wrist[1]
    return RawHand(side, score, points, shape * 0.09)


def curl(hand: RawHand, fingers: str, amount: float) -> RawHand:
    points, world = hand.points.copy(), hand.world.copy()
    scale_y = np.ptp(points[:, 1]) / np.ptp(world[:, 1])
    scale_x = scale_y / PICTURE_ASPECT
    for name in fingers.split():
        knuckle = _FINGERS[name]
        bones = np.diff(hand.world[knuckle : knuckle + 4], axis=0)
        for joint, bone in enumerate(bones):
            bend = math.radians(amount * (70, 160, 220)[joint])
            length_down, sideways = -bone[1], bone[0]
            turned = np.array([sideways, -length_down * math.cos(bend), -length_down * math.sin(bend)])
            here = knuckle + joint
            world[here + 1] = world[here] + turned
            points[here + 1] = points[here] + turned * (scale_x, scale_y, scale_y)
    return dataclasses.replace(hand, points=points, world=world)
