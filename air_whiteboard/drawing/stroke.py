from dataclasses import dataclass, field

from air_whiteboard.tracking.smoothing import Point


@dataclass(eq=False)
class Stroke:
    colour: str
    width: float
    points: list[Point] = field(default_factory=list)
