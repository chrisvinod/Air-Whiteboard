from air_whiteboard.config.settings import GestureSettings
from air_whiteboard.gestures.fingers import Fingers

AVERAGE_OVER_S = 0.3


class ChangeDetector:
    def __init__(self, limits: GestureSettings):
        self._limits = limits
        self.reset()

    def reset(self) -> None:
        self._usual: dict[str, float] = {}
        self._last_time = 0.0
        self._changing_since: float | None = None

    def update(self, fingers: Fingers, now: float) -> bool:
        current = {
            name: getattr(fingers, name) for name in ("index", "middle", "ring", "pinky", "thumb")
        }
        if not self._usual:
            self._usual, self._last_time = current, now
            return False
        elapsed, self._last_time = now - self._last_time, now

        limits = self._limits
        lowered = max(self._usual[name] - current[name] for name in ("index", "middle"))
        raised = max(current[name] - self._usual[name] for name in ("ring", "pinky"))
        thumb = current["thumb"] - self._usual["thumb"]
        if (
            lowered > limits.change_lowered
            or raised > limits.change_raised
            or thumb > limits.change_thumb
        ):
            if self._changing_since is None:
                self._changing_since = now
            if now - self._changing_since <= limits.change_max_s:
                return True
            self._usual = current
        self._changing_since = None
        part = min(1.0, elapsed / AVERAGE_OVER_S)
        self._usual = {name: old + part * (current[name] - old) for name, old in self._usual.items()}
        return False
