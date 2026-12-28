from collections import deque
from dataclasses import dataclass

from air_whiteboard.drawing.stroke import Stroke


@dataclass(frozen=True)
class StrokeAdded:
    stroke: Stroke

    def undo(self, strokes: list[Stroke]) -> None:
        strokes.remove(self.stroke)


@dataclass(frozen=True)
class StrokesErased:
    removed: tuple[tuple[int, Stroke], ...]

    def undo(self, strokes: list[Stroke]) -> None:
        for position, stroke in reversed(self.removed):
            strokes.insert(position, stroke)


@dataclass(frozen=True)
class CanvasCleared:
    strokes: tuple[Stroke, ...]

    def undo(self, strokes: list[Stroke]) -> None:
        strokes[:0] = self.strokes


Operation = StrokeAdded | StrokesErased | CanvasCleared


class History:
    def __init__(self, max_operations: int):
        self._operations: deque[Operation] = deque(maxlen=max_operations)

    def __len__(self) -> int:
        return len(self._operations)

    def record(self, operation: Operation) -> None:
        self._operations.append(operation)

    def undo(self, strokes: list[Stroke]) -> bool:
        if not self._operations:
            return False
        self._operations.pop().undo(strokes)
        return True
