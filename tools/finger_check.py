import dataclasses
import sys
from dataclasses import dataclass

from air_whiteboard.config.loader import load_settings
from air_whiteboard.gestures.fingers import (
    Fingers, can_start_drawing, measure_fingers, reason_to_stop,
)
from air_whiteboard.worker import TrackingUpdate
from tools.guided_window import run_guided_check


@dataclass(frozen=True)
class Step:
    key: str
    instruction: str


STEPS = [
    Step("draw still", "INDEX + MIDDLE up and JOINED, other fingers and thumb folded. Hold still"),
    Step("draw moving", "Same gesture (joined). Slowly draw big circles in the air"),
    Step("spaced", "INDEX + MIDDLE up but SPREAD like a V, other fingers and thumb folded"),
    Step("red", "THUMB only, pointing out to the side"),
    Step("green", "THUMB + INDEX, other fingers folded"),
    Step("yellow", "THUMB + INDEX + MIDDLE, with index and middle SPREAD"),
    Step("open palm", "Open palm, all five fingers out"),
    Step("fist", "Closed fist"),
]


def make_sample(update: TrackingUpdate) -> Fingers | None:
    world = update.result.world
    return None if world is None else measure_fingers(world)


def spread(values: list[float]) -> str:
    ordered = sorted(values)
    last = len(ordered) - 1
    return "/".join(f"{ordered[round(last * part)]:.2f}" for part in (0.05, 0.5, 0.95))


def build_report(recordings: dict[str, list[Fingers | None]], camera: str, picture: str) -> str:
    limits = load_settings().settings.gestures
    names = [field.name for field in dataclasses.fields(Fingers)]
    lines = ["AIR WHITEBOARD - FINGER REPORT", f"{camera}, picture {picture}",
             "Each value: low/middle/high", ""]
    for step in STEPS:
        samples = recordings.get(step.key, [])
        fingers = [s for s in samples if s is not None]
        if not fingers:
            lines.append(f"{step.key}: no right hand accepted in {len(samples)} pictures")
            continue
        starts = sum(can_start_drawing(f, 0, limits) for f in fingers) / len(fingers)
        keeps = sum(reason_to_stop(f, 0, limits) is None for f in fingers) / len(fingers)
        lines.append(f"{step.key}: hand accepted {len(fingers)}/{len(samples)}, "
                     f"can start drawing {starts:.0%}, can keep drawing {keeps:.0%}")
        measured = [f"{name} {spread([getattr(f, name) for f in fingers])}" for name in names]
        lines.append("    " + "  ".join(measured[:3]))
        lines.append("    " + "  ".join(measured[3:]))
    return "\n".join(lines)


def main() -> int:
    return run_guided_check("Air Whiteboard - finger check", STEPS, make_sample, build_report)


if __name__ == "__main__":
    sys.exit(main())
