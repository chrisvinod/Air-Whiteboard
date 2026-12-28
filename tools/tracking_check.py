import statistics
import sys
from dataclasses import dataclass

from air_whiteboard.config.loader import load_settings
from air_whiteboard.tracking import landmarks as lm
from air_whiteboard.tracking.selection import HandStatus
from air_whiteboard.worker import TrackingUpdate
from tools.guided_window import run_guided_check


@dataclass(frozen=True)
class Step:
    key: str
    instruction: str
    min_accepted: float = 0.0
    max_accepted: float = 1.0
    direction: str = ""
    must_end_rejected: bool = False


STEPS = [
    Step("right palm", "RIGHT hand: palm facing the camera, fingers up", 0.90),
    Step("right fist", "RIGHT hand: closed fist, fingers towards the camera", 0.80),
    Step("right leaning", "RIGHT palm: lean your hand about 30 degrees to one side", 0.90),
    Step("right back", "RIGHT hand: BACK of the hand facing the camera", 0.0, 0.05),
    Step("left palm", "LEFT hand only: palm facing the camera", 0.0, 0.02),
    Step("left back", "LEFT hand only: BACK of the hand facing the camera", 0.0, 0.02),
    Step("both hands", "BOTH hands up, palms facing the camera", 0.90),
    Step("move right", "RIGHT palm: start at your LEFT, then move slowly to your RIGHT",
         0.80, direction="right"),
    Step("move up", "RIGHT palm: start LOW, then move slowly UP", 0.80, direction="up"),
    Step("left joins", "RIGHT palm first. When MEASURING appears, raise your LEFT palm too", 0.90),
    Step("swap to left",
         "RIGHT palm first. When MEASURING appears, lower it and raise only your LEFT palm",
         must_end_rejected=True),
    Step("no hands", "Keep BOTH hands out of view", 0.0, 0.0),
]


@dataclass(frozen=True)
class Sample:
    time: float
    accepted: bool
    status: str
    labels: tuple[str, ...]
    score: float | None
    tilt: float | None
    position: tuple[float, float] | None
    tracking_ms: float
    age_ms: float
    following: bool


def make_sample(update: TrackingUpdate) -> Sample:
    hand = update.raw_hands[0] if update.raw_hands else None
    position = None
    if hand is not None:
        x, y = lm.drawing_point(hand.points)
        position = (1.0 - x, y)
    return Sample(
        time=update.result.timestamp,
        accepted=update.result.status is HandStatus.OK,
        status=update.result.status.value,
        labels=tuple(sorted(h.label for h in update.raw_hands)),
        score=hand.score if hand else None,
        tilt=lm.palm_tilt_deg(hand.world) if hand else None,
        position=position,
        tracking_ms=update.tracking_ms,
        age_ms=update.age_ms,
        following=update.following,
    )


def accepted_share(samples: list[Sample]) -> float:
    return sum(s.accepted for s in samples) / len(samples) if samples else 0.0


def movement(samples: list[Sample]) -> tuple[float, float]:
    spots = [s.position for s in samples if s.position]
    if len(spots) < 8:
        return 0.0, 0.0
    quarter = len(spots) // 4
    start, end = spots[:quarter], spots[-quarter:]
    right = statistics.median(p[0] for p in end) - statistics.median(p[0] for p in start)
    down = statistics.median(p[1] for p in end) - statistics.median(p[1] for p in start)
    return right, -down


def step_passed(step: Step, samples: list[Sample]) -> bool:
    if len(samples) < 10:
        return False
    if not step.min_accepted <= accepted_share(samples) <= step.max_accepted:
        return False
    if step.must_end_rejected and accepted_share(samples[-(len(samples) // 4):]) > 0:
        return False
    right, up = movement(samples)
    if step.direction == "right":
        return right > 0.15
    if step.direction == "up":
        return up > 0.10
    return True


def most_common(values: list) -> str:
    counts = {value: values.count(value) for value in set(values)}
    ordered = sorted(counts.items(), key=lambda item: -item[1])
    return ", ".join(f"{name} {100 * n // len(values)}%" for name, n in ordered[:3])


def median_text(values: list, digits: int) -> str:
    known = [v for v in values if v is not None]
    return f"{statistics.median(known):.{digits}f}" if known else "-"


def diagnose(recordings: dict[str, list[Sample]]) -> list[str]:
    hints = []
    expected = load_settings().settings.tracking.right_hand_label
    labels = [label for s in recordings.get("right palm", []) for label in s.labels]
    wrong = sum(label != expected for label in labels)
    moved_right, _ = movement(recordings.get("move right", []))
    if moved_right < -0.15:
        hints.append("DIRECTION REVERSED: the webcam driver probably mirrors its picture.")
    elif labels and wrong > len(labels) / 2:
        hints.append("LABELS SWAPPED: MediaPipe calls your right hand the left one.")
    return hints


def build_report(recordings: dict[str, list[Sample]], camera: str, picture: str) -> str:
    lines = ["AIR WHITEBOARD - TRACKING REPORT", f"{camera}, picture {picture}", ""]
    for step in STEPS:
        samples = recordings.get(step.key)
        if samples is None:
            lines.append(f"[SKIP] {step.key}")
            continue
        verdict = "PASS" if step_passed(step, samples) else "FAIL"
        lines.append(f"[{verdict}] {step.key}: accepted {accepted_share(samples):.0%} "
                     f"of {len(samples)} pictures, "
                     f"one-hand search {sum(s.following for s in samples)}")
        if samples:
            labels = most_common(["+".join(s.labels) or "none" for s in samples])
            lines.append(f"       MediaPipe said: {labels}; "
                         f"score {median_text([s.score for s in samples], 2)}, "
                         f"palm tilt {median_text([s.tilt for s in samples], 0)} deg")
            lines.append(f"       result: {most_common([s.status for s in samples])}")
        if step.direction:
            right, up = movement(samples)
            lines.append(f"       moved right {right:+.2f}, up {up:+.2f}")
    everything = [s for samples in recordings.values() for s in samples]
    rates = [(len(r) - 1) / (r[-1].time - r[0].time)
             for r in recordings.values() if len(r) > 1 and r[-1].time > r[0].time]
    if everything and rates:
        ages = sorted(s.age_ms for s in everything)
        lines += ["", f"Speed: {statistics.median(rates):.1f} pictures/s, "
                      f"tracking {median_text([s.tracking_ms for s in everything], 1)} ms, "
                      f"picture to result {statistics.median(ages):.1f} ms "
                      f"(slowest 5%: over {ages[int(len(ages) * 0.95)]:.1f} ms)"]
    lines += ["", *diagnose(recordings)]
    return "\n".join(lines).rstrip()


def main() -> int:
    return run_guided_check(
        "Air Whiteboard - tracking check", STEPS, make_sample, build_report
    )


if __name__ == "__main__":
    sys.exit(main())
