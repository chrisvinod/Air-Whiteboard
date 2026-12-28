from dataclasses import dataclass
from enum import Enum

import numpy as np

from air_whiteboard.config.settings import GestureSettings
from air_whiteboard.tracking.landmarks import (
    INDEX_MCP, INDEX_TIP, MIDDLE_MCP, MIDDLE_TIP, PINKY_MCP, RING_MCP, THUMB_TIP,
    WRIST,
)

MIN_VISIBLE_PART = 0.5


@dataclass(frozen=True)
class Fingers:
    index: float
    middle: float
    ring: float
    pinky: float
    thumb: float
    split: float


def _distance(world: np.ndarray, a: int, b: int) -> float:
    return float(np.linalg.norm(world[a] - world[b]))


def _reach(world: np.ndarray, knuckle: int) -> float:
    tip = knuckle + 3
    length = sum(_distance(world, joint, joint + 1) for joint in range(knuckle, tip))
    if length < 1e-9:
        return 0.0
    return (_distance(world, tip, WRIST) - _distance(world, knuckle, WRIST)) / length


def _sideways_distance(world: np.ndarray) -> float:
    fingers = (world[INDEX_TIP] - world[INDEX_MCP]) + (world[MIDDLE_TIP] - world[MIDDLE_MCP])
    out_of_palm = np.cross(world[INDEX_MCP] - world[WRIST], world[PINKY_MCP] - world[WRIST])
    across = np.cross(out_of_palm, fingers)
    across_length, fingers_length = np.linalg.norm(across), np.linalg.norm(fingers)
    if across_length < 1e-12 or fingers_length < 1e-12:
        return _distance(world, INDEX_TIP, MIDDLE_TIP)
    across, fingers = across / across_length, fingers / fingers_length
    tips = world[INDEX_TIP] - world[MIDDLE_TIP]
    seen = tips[0] * fingers[1] - tips[1] * fingers[0]
    seen_per_unit = across[0] * fingers[1] - across[1] * fingers[0]
    return float(abs(seen) / max(abs(seen_per_unit), MIN_VISIBLE_PART))


def measure_fingers(world: np.ndarray) -> Fingers:
    palm_length = max(_distance(world, WRIST, MIDDLE_MCP), 1e-9)
    palm_width = max(_distance(world, INDEX_MCP, PINKY_MCP), 1e-9)
    return Fingers(
        index=_reach(world, INDEX_MCP),
        middle=_reach(world, MIDDLE_MCP),
        ring=_reach(world, RING_MCP),
        pinky=_reach(world, PINKY_MCP),
        thumb=_distance(world, THUMB_TIP, PINKY_MCP) / palm_width,
        split=_sideways_distance(world) / palm_length,
    )


class Pose(Enum):
    RED = "red"
    GREEN = "green"
    YELLOW = "yellow"
    OPEN_PALM = "open palm"


COLOUR_POSES = (Pose.RED, Pose.GREEN, Pose.YELLOW)


def recognise_pose(fingers: Fingers, limits: GestureSettings) -> Pose | None:
    raised = []
    for reach in (fingers.index, fingers.middle, fingers.ring, fingers.pinky):
        if limits.folded_reach < reach < limits.extended_reach:
            return None
        raised.append(reach >= limits.extended_reach)
    if all(raised):
        return Pose.OPEN_PALM if fingers.thumb >= limits.thumb_open_palm else None
    if fingers.thumb < limits.thumb_out:
        return None
    if raised == [False, False, False, False]:
        return Pose.RED
    if raised == [True, False, False, False]:
        return Pose.GREEN
    if raised == [True, True, False, False] and fingers.split >= limits.fingers_separated:
        return Pose.YELLOW
    return None


def can_keep_erasing(fingers: Fingers, limits: GestureSettings) -> bool:
    reaches = (fingers.index, fingers.middle, fingers.ring, fingers.pinky)
    return min(reaches) >= limits.erasing_min_reach


def is_pointing(fingers: Fingers, limits: GestureSettings) -> bool:
    return min(fingers.index, fingers.middle) >= limits.drawing_min_reach


def reason_to_stop(fingers: Fingers, turned: float, limits: GestureSettings) -> str | None:
    pose = pose_changed(fingers, limits)
    if pose is not None:
        return pose
    if turned > limits.drawing_turn_stop:
        return f"hand turned too far ({turned:.0f} degrees)"
    return None


def pose_changed(fingers: Fingers, limits: GestureSettings) -> str | None:
    if min(fingers.index, fingers.middle) < limits.drawing_min_reach:
        return "index or middle finger lowered"
    if max(fingers.ring, fingers.pinky) >= limits.extended_reach:
        return "another finger raised"
    if fingers.thumb >= limits.thumb_out:
        return f"thumb out ({fingers.thumb:.2f})"
    if fingers.split >= limits.fingers_separated:
        return f"fingers separated ({fingers.split:.2f})"
    return None


def can_start_drawing(fingers: Fingers, turned: float, limits: GestureSettings) -> bool:
    return (
        min(fingers.index, fingers.middle) >= limits.extended_reach
        and max(fingers.ring, fingers.pinky) <= limits.folded_reach
        and fingers.thumb <= limits.thumb_folded
        and turned <= limits.drawing_turn_start
        and fingers.split <= limits.fingers_joined
    )
