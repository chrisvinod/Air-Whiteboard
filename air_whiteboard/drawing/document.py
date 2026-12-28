import math
from weakref import WeakKeyDictionary

import numpy as np

from air_whiteboard.config.settings import CanvasSettings
from air_whiteboard.drawing.collision import eraser_touches, ink_line
from air_whiteboard.drawing.stroke import Stroke
from air_whiteboard.history.undo import CanvasCleared, History, StrokeAdded, StrokesErased
from air_whiteboard.tracking.smoothing import Point

COLOURS = {"red": "#E53935", "green": "#2E9E44", "yellow": "#E0A800"}
INK_NEIGHBOURS = 3
MAX_INK_SHIFT = 2.0


def smooth_line(raw: list[Point], strength: float) -> list[Point]:
    if strength <= 0:
        return list(raw)
    weights = [math.exp(-(k * k) / (2 * strength * strength)) for k in range(INK_NEIGHBOURS + 1)]
    smooth = []
    for i in range(len(raw)):
        reach = min(INK_NEIGHBOURS, i, len(raw) - 1 - i)
        nearby = [(weights[abs(k)], raw[i + k]) for k in range(-reach, reach + 1)]
        total = sum(weight for weight, _ in nearby)
        x, y = raw[i]
        dx = sum(weight * p[0] for weight, p in nearby) / total - x
        dy = sum(weight * p[1] for weight, p in nearby) / total - y
        part = min(1.0, MAX_INK_SHIFT / max(math.hypot(dx, dy), 1e-9))
        smooth.append((x + dx * part, y + dy * part))
    return smooth


class Document:
    def __init__(self, settings: CanvasSettings):
        self.strokes: list[Stroke] = []
        self.active: Stroke | None = None
        self.provisional: list[Point] = []
        self._steady_points = 0
        self.colour_name = "red"
        self.history = History(settings.max_undo_operations)
        self.removals = 0
        self._settings = settings
        self._lines: WeakKeyDictionary[Stroke, np.ndarray] = WeakKeyDictionary()
        self._eraser_at: Point | None = None
        self._erased: list[tuple[int, Stroke]] = []

    @property
    def colour(self) -> str:
        return COLOURS[self.colour_name]

    def start_stroke(self, point: Point) -> None:
        self.end_stroke()
        self.active = Stroke(self.colour, self._settings.brush_width, [point])
        self._steady_points = 1

    def add_point(self, point: Point, changing: bool = False) -> None:
        if self.active is None:
            return
        if math.dist(point, self.active.points[-1]) >= self._settings.min_point_distance:
            self.active.points.append(point)
        if not changing:
            self._steady_points = len(self.active.points)

    def visible_active_stroke(self) -> Stroke | None:
        if self.active is None:
            return None
        return Stroke(self.active.colour, self.active.width, self.active.points + self.provisional)

    def end_stroke(self) -> None:
        self.provisional = []
        if self.active is None:
            return
        del self.active.points[self._steady_points:]
        self.active.points = smooth_line(self.active.points, self._settings.ink_smoothing)
        self._lines[self.active] = ink_line(self.active.points)
        self.strokes.append(self.active)
        self.history.record(StrokeAdded(self.active))
        self.active = None

    def select_colour(self, name: str) -> None:
        self.end_stroke()
        self.colour_name = name

    def erase_to(self, point: Point) -> None:
        self.end_stroke()
        start = self._eraser_at or point
        self._eraser_at = point
        for stroke in list(self.strokes):
            if eraser_touches(start, point, self._settings.eraser_radius, stroke, self._line_of(stroke)):
                position = self.strokes.index(stroke)
                self._erased.append((position, stroke))
                del self.strokes[position]
                self.removals += 1

    def end_erase(self) -> None:
        self._eraser_at = None
        if self._erased:
            self.history.record(StrokesErased(tuple(self._erased)))
            self._erased = []

    def _line_of(self, stroke: Stroke) -> np.ndarray:
        if stroke not in self._lines:
            self._lines[stroke] = ink_line(stroke.points)
        return self._lines[stroke]

    def clear_all(self) -> bool:
        self.end_stroke()
        self.end_erase()
        if not self.strokes:
            return False
        self.history.record(CanvasCleared(tuple(self.strokes)))
        self.strokes.clear()
        self.removals += 1
        return True

    def undo(self) -> bool:
        self.end_stroke()
        self.end_erase()
        done = self.history.undo(self.strokes)
        self.removals += done
        return done
