import math
from dataclasses import dataclass

import numpy as np

from air_whiteboard.config.settings import MappingSettings

WRIST = 0
THUMB_TIP = 4
INDEX_MCP, INDEX_TIP = 5, 8
MIDDLE_MCP, MIDDLE_TIP = 9, 12
RING_MCP = 13
PINKY_MCP = 17


@dataclass(frozen=True)
class RawHand:
    label: str
    score: float
    points: np.ndarray
    world: np.ndarray


def palm_tilt_deg(world: np.ndarray) -> float:
    arrow = np.cross(world[INDEX_MCP] - world[WRIST], world[PINKY_MCP] - world[WRIST])
    length = float(np.linalg.norm(arrow))
    if length < 1e-9:
        return 180.0
    towards_camera = -float(arrow[2]) / length
    return math.degrees(math.acos(max(-1.0, min(1.0, towards_camera))))


def roll_deg(points: np.ndarray, picture_aspect: float) -> float:
    dx = float(points[MIDDLE_MCP, 0] - points[WRIST, 0]) * picture_aspect
    dy = float(points[MIDDLE_MCP, 1] - points[WRIST, 1])
    return abs(math.degrees(math.atan2(dx, -dy)))


def palm_size(points: np.ndarray, picture_aspect: float) -> float:
    dx = float(points[MIDDLE_MCP, 0] - points[WRIST, 0]) * picture_aspect
    dy = float(points[MIDDLE_MCP, 1] - points[WRIST, 1])
    return math.hypot(dx, dy)


def closeness(points: np.ndarray, world: np.ndarray, picture_aspect: float) -> float:
    in_picture = points[:, :2] * (picture_aspect, 1.0)
    real = world[:, :2]
    real_size = float(np.linalg.norm(real - real.mean(axis=0)))
    if real_size < 1e-9:
        return 0.0
    return float(np.linalg.norm(in_picture - in_picture.mean(axis=0))) / real_size


def drawing_point(points: np.ndarray) -> tuple[float, float]:
    middle = (points[INDEX_TIP, :2] + points[MIDDLE_TIP, :2]) / 2
    return float(middle[0]), float(middle[1])


def palm_centre(points: np.ndarray) -> tuple[float, float]:
    knuckles = points[[INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP], :2].mean(axis=0)
    centre = (points[WRIST, :2] + knuckles) / 2
    return float(centre[0]), float(centre[1])


def to_canvas(
    x: float, y: float, picture_aspect: float, canvas_aspect: float, settings: MappingSettings
) -> tuple[float, float]:
    width = settings.region_width
    height = width * picture_aspect / canvas_aspect
    if height > settings.region_max_height:
        width *= settings.region_max_height / height
        height = settings.region_max_height
    canvas_x = ((1.0 - x) - (1.0 - settings.center_x)) / width + 0.5
    canvas_y = (y - settings.center_y) / height + 0.5
    return min(1.0, max(0.0, canvas_x)), min(1.0, max(0.0, canvas_y))
