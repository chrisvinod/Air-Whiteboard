import os
import unittest
from dataclasses import replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from air_whiteboard.gestures.fingers import measure_fingers
from tests.fake_hands import DRAW, make_hand
from tools.drawing_check import STEPS, Sample, build_report, start_delays, step_passed

STEP = {step.key: step for step in STEPS}
FINGERS = measure_fingers(make_hand(up=DRAW).world)


def recording(*drawing):
    return [Sample(i / 30, state, FINGERS, 2.0, 5.0, 24.0)
            for i, state in enumerate(state for state in drawing for _ in range(30))]


class DrawingReportTests(unittest.TestCase):
    def test_continuous_drawing(self):
        self.assertTrue(step_passed(STEP["big circles"], recording(True, True)))
        self.assertFalse(step_passed(STEP["big circles"], recording(True, False, True)))

    def test_stopping(self):
        self.assertTrue(step_passed(STEP["pull back"], recording(True, False, False, False)))
        self.assertFalse(step_passed(STEP["pull back"], recording(True, False, False, True)))
        self.assertFalse(step_passed(STEP["pull back"], recording(False, False)))

    def test_pen_lifts_count_every_joining(self):
        def samples(*parts):
            states = [(joined, drawing) for joined, drawing, n in parts for _ in range(n)]
            return [Sample(i / 30, drawing, replace(FINGERS, split=0.1 if joined else 0.3), 2.0, 5.0, 24.0)
                    for i, (joined, drawing) in enumerate(states)]

        lift, good = (False, False, 9), [(True, False, 6), (True, True, 15)]
        delays = start_delays(samples(lift, *good, lift, *good, lift))
        self.assertEqual([round(d, 2) for d in delays], [0.2, 0.2])
        self.assertTrue(step_passed(STEP["pen lifts"], samples(lift, *good, lift, *good, lift)))
        missed = samples(lift, *good, lift, (True, False, 20), lift)
        self.assertEqual(start_delays(missed)[-1], None)
        self.assertFalse(step_passed(STEP["pen lifts"], missed))

    def test_hand_turned_too_far_is_not_judged(self):
        turned = [replace(s, tilt=58.0) for s in recording(False, False)]
        self.assertIn("[NOT JUDGED, turned more than 45 degrees] turned, joined",
                      build_report({"turned, joined": turned}, "Camera 0", "640x480"))

    def test_not_quite_joined_must_never_draw(self):
        self.assertTrue(step_passed(STEP["not quite joined"], recording(False, False)))
        self.assertFalse(step_passed(STEP["not quite joined"], recording(False, True)))

    def test_report(self):
        report = build_report({"thumb out": recording(True, False)}, "Camera 0", "640x480")
        self.assertIn("[PASS] thumb out: began drawing, stopped 1x", report)
        self.assertIn("Speed: 30.0 pictures/s, longest pause 33 ms", report)
        self.assertIn("stop at 1.00 s: index ", report)


if __name__ == "__main__":
    unittest.main()
