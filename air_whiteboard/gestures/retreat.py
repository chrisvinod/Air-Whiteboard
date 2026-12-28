from collections import deque

from air_whiteboard.config.settings import GestureSettings


class RetreatDetector:
    def __init__(self, settings: GestureSettings):
        self._window_s = settings.retreat_window_s
        self.reset()

    def reset(self) -> None:
        self._recent: deque[tuple[float, float]] = deque()
        self._average: float | None = None

    def update(self, closeness: float, now: float) -> float:
        if self._average is None:
            self._average = closeness
        else:
            self._average += 0.5 * (closeness - self._average)
        self._recent.append((now, self._average))
        while now - self._recent[0][0] > self._window_s:
            self._recent.popleft()
        return self._average / max(value for _, value in self._recent)
