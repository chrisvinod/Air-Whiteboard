import statistics
import sys
from dataclasses import dataclass

from air_whiteboard.gestures.fingers import Fingers, measure_fingers
from air_whiteboard.gestures.state_machine import GestureState
from air_whiteboard.worker import TrackingUpdate
from tools.guided_window import run_guided_check

RED, GREEN, YELLOW = GestureState.RED, GestureState.GREEN, GestureState.YELLOW
DRAWING, ERASING = GestureState.DRAWING, GestureState.ERASING


@dataclass(frozen=True)
class Step:
    key: str
    instruction: str
    expected: tuple[GestureState, ...]


STEPS = [
    Step("red", "Start with a FIST. At MEASURING: THUMB only, and hold it", (RED,)),
    Step("green", "Start with a FIST. At MEASURING: THUMB + INDEX, and hold it", (GREEN,)),
    Step("yellow", "Start with a FIST. At MEASURING: THUMB + INDEX + MIDDLE, spread", (YELLOW,)),
    Step("open palm", "Start with INDEX finger up. At MEASURING: OPEN PALM, and MOVE it around",
         (ERASING,)),
    Step("still palm", "Start with INDEX finger up. At MEASURING: OPEN PALM, but keep it STILL", ()),
    Step("fist", "Keep a closed FIST the whole time, and move it slowly", ()),
    Step("draw and split", "DRAW a line, then SPLIT your fingers and hold. Thumb stays FOLDED",
         (DRAWING,)),
    Step("erase, then draw", "INDEX finger up. At MEASURING: OPEN PALM, MOVE it for 1 s, then change to DRAWING",
         (ERASING, DRAWING)),
    Step("red, then draw", "At MEASURING: THUMB only for 1 second, then change to DRAWING",
         (RED, DRAWING)),
]


@dataclass(frozen=True)
class Sample:
    time: float
    state: GestureState
    fingers: Fingers | None


def make_sample(update: TrackingUpdate) -> Sample:
    world = update.result.world
    return Sample(update.result.timestamp, update.gesture.state,
                  None if world is None else measure_fingers(world))


def events(samples: list[Sample]) -> list[tuple[float, GestureState]]:
    active = {RED, GREEN, YELLOW, DRAWING, ERASING}
    found = []
    previous = None
    for sample in samples:
        if sample.state in active and sample.state is not previous:
            found.append((sample.time - samples[0].time, sample.state))
        previous = sample.state
    return found


def step_passed(step: Step, samples: list[Sample]) -> bool:
    if not any(s.fingers for s in samples):
        return False
    states = [state for _, state in events(samples)]
    without_repeats = [s for i, s in enumerate(states) if i == 0 or s is not states[i - 1]]
    return tuple(without_repeats) == step.expected


def build_report(recordings: dict[str, list[Sample]], camera: str, picture: str) -> str:
    lines = ["AIR WHITEBOARD - GESTURE REPORT", f"{camera}, picture {picture}", ""]
    for step in STEPS:
        samples = recordings.get(step.key, [])
        verdict = "PASS" if step_passed(step, samples) else "FAIL"
        happened = ", ".join(f"{state.name.lower()} at {time:.2f} s" for time, state in events(samples))
        lines.append(f"[{verdict}] {step.key}: {happened or 'nothing'}")
        fingers = [s.fingers for s in samples[len(samples) // 2:] if s.fingers]
        if fingers:
            lines.append("       " + ", ".join(
                f"{name} {statistics.median(getattr(f, name) for f in fingers):.2f}"
                for name in vars(fingers[0])
            ))
    return "\n".join(lines)


def main() -> int:
    return run_guided_check("Air Whiteboard - gesture check", STEPS, make_sample, build_report)


if __name__ == "__main__":
    sys.exit(main())
