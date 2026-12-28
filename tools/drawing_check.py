import statistics
import sys
from dataclasses import dataclass

from air_whiteboard.config.loader import load_settings
from air_whiteboard.gestures.fingers import Fingers, measure_fingers
from air_whiteboard.gestures.retreat import RetreatDetector
from air_whiteboard.gestures.state_machine import GestureState
from air_whiteboard.tracking.landmarks import palm_tilt_deg
from air_whiteboard.worker import TrackingUpdate
from tools.guided_window import run_guided_check


@dataclass(frozen=True)
class Step:
    key: str
    instruction: str
    rule: str


STEPS = [
    Step("big circles", "Fingers JOINED: draw BIG circles, keep the fingers joined", "always"),
    Step("small loops", "Fingers JOINED: draw a row of SMALL loops, keep the fingers joined", "always"),
    Step("not quite joined", "Same gesture but with a SMALL GAP between the two fingers", "never"),
    Step("pen lifts", "Draw short lines: JOIN and SPLIT your fingers again and again", "lifts"),
    Step("turned, joined", "TURN your hand until it says 30 to 40 degrees. Fingers JOINED: draw circles",
         "always"),
    Step("turned, gap", "TURN your hand until it says 30 to 40 degrees, with a SMALL GAP between the fingers",
         "never"),
    Step("small split", "Drawing gesture first. At MEASURING, spread the two fingers a LITTLE", "stop"),
    Step("thumb out", "Drawing gesture first. At MEASURING, stick your THUMB out", "stop"),
    Step("pull back", "Drawing gesture first. At MEASURING, pull your hand BACK towards you", "stop"),
    Step("return joined", "At MEASURING: hide your hand, then bring it back with fingers ALREADY JOINED",
         "stop"),
]


@dataclass(frozen=True)
class Sample:
    time: float
    drawing: bool
    fingers: Fingers | None
    closeness: float | None
    tilt: float | None
    age_ms: float


def make_sample(update: TrackingUpdate) -> Sample:
    world = update.result.world
    return Sample(
        time=update.result.timestamp,
        drawing=update.gesture.state is GestureState.DRAWING,
        fingers=None if world is None else measure_fingers(world),
        closeness=update.result.closeness,
        tilt=None if world is None else palm_tilt_deg(world),
        age_ms=update.age_ms,
    )


def start_delays(samples: list[Sample]) -> list[float | None]:
    limits = load_settings().settings.gestures
    delays: list[float | None] = []
    joined_at = None
    apart = False
    for sample in samples:
        split = sample.fingers.split if sample.fingers else 1.0
        if split >= limits.fingers_separated:
            if joined_at is not None and sample.time - joined_at >= 0.25:
                delays.append(None)
            apart, joined_at = True, None
        elif apart and split <= limits.fingers_joined:
            apart, joined_at = False, sample.time
        if joined_at is not None and sample.drawing:
            delays.append(sample.time - joined_at)
            joined_at = None
    return delays


def step_passed(step: Step, samples: list[Sample]) -> bool:
    if len(samples) < 10:
        return False
    if step.rule == "never":
        return not any(s.drawing for s in samples) and any(s.fingers for s in samples)
    if step.rule == "lifts":
        delays = start_delays(samples)
        return len(delays) >= 2 and None not in delays
    if step.key != "return joined":
        samples = samples[next((i for i, s in enumerate(samples) if s.drawing), len(samples)):]
        if len(samples) < 45:
            return False
    if step.rule == "stop":
        return not any(s.drawing for s in samples[-(len(samples) // 4):])
    return all(s.drawing for s in samples)


def spread(values: list[float]) -> str:
    ordered = sorted(values)
    last = len(ordered) - 1
    return "/".join(f"{ordered[round(last * part)]:.2f}" for part in (0, 0.05, 0.5, 0.95, 1))


def describe(sample: Sample) -> str:
    if sample.fingers is None:
        return "no valid hand"
    return ", ".join(f"{name} {value:.2f}" for name, value in vars(sample.fingers).items())


def build_report(recordings: dict[str, list[Sample]], camera: str, picture: str) -> str:
    lines = ["AIR WHITEBOARD - DRAWING REPORT", f"{camera}, picture {picture}", ""]
    for step in STEPS:
        samples = recordings.get(step.key, [])
        verdict = "PASS" if step_passed(step, samples) else "FAIL"
        tilts = [s.tilt for s in samples if s.tilt is not None]
        limit = load_settings().settings.gestures.drawing_turn_start
        if step.rule == "always" and tilts and statistics.median(tilts) > limit:
            verdict = f"NOT JUDGED, turned more than {limit:.0f} degrees"
        began = "drawing" if samples and samples[0].drawing else "NOT drawing"
        stops = [i for i in range(1, len(samples))
                 if samples[i - 1].drawing and not samples[i].drawing]
        lines.append(f"[{verdict}] {step.key}: began {began}, stopped {len(stops)}x"
                     + "".join(f"\n       stop at {samples[i].time - samples[0].time:.2f} s: "
                               f"{describe(samples[i])}" for i in stops[:4]))
        if step.rule == "lifts":
            delays = start_delays(samples)
            worked = [d for d in delays if d is not None]
            lines.append(f"       joined {len(delays)}x, drawing started {len(worked)}x"
                         + (f", typical delay {statistics.median(worked):.2f} s, "
                            f"longest {max(worked):.2f} s" if worked else ""))
        fingers = [s.fingers for s in samples if s.fingers]
        if fingers:
            thumbs = [f.thumb for f in fingers]
            detector = RetreatDetector(load_settings().settings.gestures)
            sizes = [detector.update(s.closeness, s.time) for s in samples if s.closeness]
            lines.append(f"       split {spread([f.split for f in fingers])}, "
                         f"thumb {min(thumbs):.2f} to {max(thumbs):.2f}, "
                         f"smallest size while moving back {min(sizes):.2f}, "
                         f"palm turned {statistics.median(tilts):.0f} deg")
    recorded = [r for r in recordings.values() if len(r) > 1]
    if recorded:
        rates = [(len(r) - 1) / (r[-1].time - r[0].time) for r in recorded]
        pauses = [b.time - a.time for r in recorded for a, b in zip(r, r[1:])]
        ages = [s.age_ms for r in recorded for s in r]
        lines += ["", f"Speed: {statistics.median(rates):.1f} pictures/s, "
                      f"longest pause {max(pauses) * 1000:.0f} ms, "
                      f"picture to result {statistics.median(ages):.1f} ms"]
    return "\n".join(lines)


def main() -> int:
    return run_guided_check(
        "Air Whiteboard - drawing check", STEPS, make_sample, build_report,
        countdown_hint="Get into position. To draw: SPLIT your fingers, then JOIN them",
    )


if __name__ == "__main__":
    sys.exit(main())
