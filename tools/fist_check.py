import sys
from dataclasses import dataclass

from air_whiteboard.config.loader import load_settings
from air_whiteboard.gestures.fingers import Fingers, measure_fingers
from air_whiteboard.gestures.fist import is_fist
from air_whiteboard.gestures.state_machine import GestureState
from air_whiteboard.tracking.selection import HandStatus
from air_whiteboard.worker import TrackingUpdate
from tools.guided_window import run_guided_check

RIGHT_LABEL = load_settings().settings.tracking.right_hand_label
UNDO, CLEAR, ERASING = GestureState.UNDO, GestureState.CLEAR_ALL, GestureState.ERASING
DRAWING = GestureState.DRAWING
NAMES = {UNDO: "undo", CLEAR: "CLEAR ALL", ERASING: "erasing", DRAWING: "drawing"}


@dataclass(frozen=True)
class Step:
    key: str
    instruction: str
    expected: tuple[GestureState, ...]


STEPS = [
    Step("undo", "Start: INDEX finger up. At MEASURING: FIST, hold it STILL until the end", (UNDO,)),
    Step("undo twice", "Start: INDEX up. At MEASURING: FIST still, OPEN, FIST still again",
         (UNDO, UNDO)),
    Step("moving fist", "Start: INDEX up. At MEASURING: FIST, move it around until the end", ()),
    Step("both palms", "Start: no hands. At MEASURING: show BOTH open palms and hold them", (CLEAR,)),
    Step("right palm only", "Start: INDEX up. At MEASURING: RIGHT palm open, keep it STILL", ()),
    Step("left palm only", "Start: no hands. At MEASURING: LEFT palm only", ()),
    Step("draw with left open", "SPLIT, JOIN and DRAW. At MEASURING: go on, and also show your LEFT palm",
         (DRAWING,)),
    Step("erase, fist", "Start: INDEX up. At MEASURING: PALM, erase 1 s, then FIST until the end",
         (ERASING,)),
    Step("erase, fist, fist", "Start: INDEX up. PALM, erase 1 s, short FIST, OPEN, FIST still",
         (ERASING, UNDO)),
]


@dataclass(frozen=True)
class Sample:
    time: float
    state: GestureState
    status: HandStatus
    fingers: Fingers | None
    left_seen: bool


def make_sample(update: TrackingUpdate) -> Sample:
    result = update.result
    left = any(hand.label != RIGHT_LABEL for hand in update.raw_hands)
    if result.world is None:
        return Sample(result.timestamp, update.gesture.state, result.status, None, left)
    return Sample(
        result.timestamp, update.gesture.state, result.status, measure_fingers(result.world),
        left,
    )


def events(samples: list[Sample]) -> list[tuple[float, GestureState]]:
    found = []
    previous = None
    for sample in samples:
        if sample.state in NAMES and sample.state is not previous:
            found.append((sample.time - samples[0].time, sample.state))
        previous = sample.state
    return found


def step_passed(step: Step, samples: list[Sample]) -> bool:
    if not any(s.fingers or s.left_seen for s in samples):
        return False
    states = [state for _, state in events(samples)]
    if ERASING in step.expected or DRAWING in step.expected:
        states = [s for i, s in enumerate(states) if i == 0 or s is not states[i - 1]]
    return tuple(states) == step.expected


def build_report(recordings: dict[str, list[Sample]], camera: str, picture: str) -> str:
    limits = load_settings().settings.gestures
    lines = ["AIR WHITEBOARD - UNDO AND CLEAR REPORT", f"{camera}, picture {picture}", ""]
    for step in STEPS:
        samples = recordings.get(step.key, [])
        verdict = "PASS" if step_passed(step, samples) else "FAIL"
        happened = ", ".join(f"{NAMES[state]} at {time:.2f} s" for time, state in events(samples))
        lines.append(f"[{verdict}] {step.key}: {happened or 'nothing'}")
        if not samples:
            continue
        fists = sum(bool(s.fingers) and is_fist(s.fingers, limits) for s in samples)
        problems = sorted({s.status.value for s in samples if s.status is not HandStatus.OK})
        lines.append(f"       of {len(samples)} pictures: "
                     f"right hand {sum(bool(s.fingers) for s in samples)}, "
                     f"left hand {sum(s.left_seen for s in samples)}, fist {fists}"
                     + (f"; {', '.join(problems)}" if problems else ""))
    return "\n".join(lines)


def main() -> int:
    return run_guided_check(
        "Air Whiteboard - undo and clear check", STEPS, make_sample, build_report,
        countdown_hint="Get into the START position",
    )


if __name__ == "__main__":
    sys.exit(main())
