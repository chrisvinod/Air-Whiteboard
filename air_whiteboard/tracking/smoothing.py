import math

from air_whiteboard.config.settings import SmoothingSettings

Point = tuple[float, float]


def _mix(cutoff_hz: float, elapsed_s: float) -> float:
    time_constant = 1.0 / (2.0 * math.pi * cutoff_hz)
    return elapsed_s / (elapsed_s + time_constant)


class OneEuroFilter:
    def __init__(self, settings: SmoothingSettings):
        self._settings = settings
        self.reset()

    def reset(self) -> None:
        self._time: float | None = None
        self._point: Point = (0.0, 0.0)
        self._velocity: Point = (0.0, 0.0)

    def smooth(self, point: Point, timestamp: float) -> Point:
        if self._time is None:
            self._time, self._point = timestamp, point
            return point
        elapsed = timestamp - self._time
        if elapsed <= 0:
            return self._point
        self._time = timestamp

        mix = _mix(self._settings.speed_cutoff, elapsed)
        self._velocity = tuple(
            old + mix * ((new - previous) / elapsed - old)
            for old, new, previous in zip(self._velocity, point, self._point)
        )
        speed = math.hypot(*self._velocity)
        mix = _mix(self._settings.min_cutoff + self._settings.beta * speed, elapsed)
        self._point = tuple(
            previous + mix * (new - previous) for previous, new in zip(self._point, point)
        )
        return self._point
