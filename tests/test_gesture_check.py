import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from air_whiteboard.gestures.fingers import measure_fingers
from air_whiteboard.gestures.state_machine import GestureState
from tests.fake_hands import make_hand
from tools.gesture_check import STEPS, Sample, build_report, step_passed

STEP = {step.key: step for step in STEPS}
FINGERS = measure_fingers(make_hand().world)
N, R, G, D, E = (GestureState[name] for name in ("NEUTRAL", "RED", "GREEN", "DRAWING", "ERASING"))


def recording(*states):
    return [Sample(i / 30, state, FINGERS)
            for i, state in enumerate(s for s in states for _ in range(20))]


class GestureReportTests(unittest.TestCase):
    def test_only_the_expected_gestures_in_order_pass(self):
        self.assertTrue(step_passed(STEP["red"], recording(N, R)))
        self.assertFalse(step_passed(STEP["red"], recording(N, R, N, G)))
        self.assertFalse(step_passed(STEP["red"], recording(N)))
        self.assertTrue(step_passed(STEP["fist"], recording(N, N)))
        self.assertFalse(step_passed(STEP["fist"], recording(N, R)))
        self.assertTrue(step_passed(STEP["erase, then draw"], recording(N, E, N, D, N, D)))
        self.assertFalse(step_passed(STEP["erase, then draw"], recording(N, E, N, R, D)))

    def test_no_hand_never_passes(self):
        empty = [Sample(i / 30, GestureState.NO_HAND, None) for i in range(60)]
        self.assertFalse(step_passed(STEP["fist"], empty))

    def test_report(self):
        report = build_report({"red": recording(N, R)}, "Camera 0", "640x480")
        self.assertIn("[PASS] red: red at 0.67 s", report)


if __name__ == "__main__":
    unittest.main()
