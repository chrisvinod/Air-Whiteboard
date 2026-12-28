import numpy as np

from air_whiteboard.drawing.stroke import Stroke
from air_whiteboard.tracking.smoothing import Point


def ink_line(points: list[Point]) -> np.ndarray:
    p = np.asarray(points, dtype=np.float64)
    if len(p) < 3:
        return p
    middles = (p[:-1] + p[1:]) / 2
    bends = p[1:-1]
    starts = np.vstack([p[:1], middles[1:-1]])
    ends = middles[1:]
    pieces = [
        (1 - t) ** 2 * starts + 2 * t * (1 - t) * bends + t**2 * ends
        for t in (0.25, 0.5, 0.75, 1.0)
    ]
    curve = np.stack(pieces, axis=1).reshape(-1, 2)
    return np.vstack([p[:1], curve, p[-1:]])


def _distance_to_pieces(point: np.ndarray, starts: np.ndarray, ends: np.ndarray) -> np.ndarray:
    along = ends - starts
    length_squared = np.maximum((along**2).sum(axis=1), 1e-12)
    part = np.clip(((point - starts) * along).sum(axis=1) / length_squared, 0.0, 1.0)
    return np.linalg.norm(starts + part[:, None] * along - point, axis=1)


def _cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def path_distance(start: Point, end: Point, line: np.ndarray) -> float:
    a, b = np.asarray(start, dtype=np.float64), np.asarray(end, dtype=np.float64)
    starts, ends = (line[:-1], line[1:]) if len(line) > 1 else (line, line)
    crossing = (
        (_cross(b - a, starts - a) * _cross(b - a, ends - a) < 0)
        & (_cross(ends - starts, a - starts) * _cross(ends - starts, b - starts) < 0)
    )
    if crossing.any():
        return 0.0
    return float(min(
        _distance_to_pieces(a, starts, ends).min(),
        _distance_to_pieces(b, starts, ends).min(),
        _distance_to_pieces(line, a[None], b[None]).min(),
    ))


def eraser_touches(start: Point, end: Point, radius: float, stroke: Stroke, line: np.ndarray) -> bool:
    reach = radius + stroke.width / 2
    low, high = np.minimum(start, end) - reach, np.maximum(start, end) + reach
    if (line.max(axis=0) < low).any() or (line.min(axis=0) > high).any():
        return False
    return path_distance(start, end, line) <= reach
