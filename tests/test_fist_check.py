import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from air_whiteboard.gestures.fingers import measure_fingers
from air_whiteboard.gestures.state_machine import GestureState
from air_whiteboard.tracking.selection import HandStatus
from tests.fake_hands import make_hand
from tools.fist_check import STEPS, Sample, build_report, step_passed

STEP = {step.key: step for step in STEPS}
FIST = measure_fingers(make_hand(up="").world)
N, U, C, E = (GestureState[name] for name in ("NEUTRAL", "UNDO", "CLEAR_ALL", "ERASING"))


def recording(*states):
    return [Sample(i / 30, state, HandStatus.OK, FIST, False)
            for i, state in enumerate(s for s in states for _ in range(20))]


class ReportTests(unittest.TestCase):
    def test_commands_are_counted_exactly(self):
        self.assertTrue(step_passed(STEP["undo"], recording(N, U)))
        self.assertFalse(step_passed(STEP["undo"], recording(N, U, N, U)))
        self.assertTrue(step_passed(STEP["undo twice"], recording(N, U, N, U)))
        self.assertTrue(step_passed(STEP["both palms"], recording(N, C)))
        self.assertFalse(step_passed(STEP["both palms"], recording(N, C, N, C)))
        self.assertFalse(step_passed(STEP["right palm only"], recording(N, C)))
        self.assertTrue(step_passed(STEP["erase, fist"], recording(N, E, N, E, N)))
        self.assertFalse(step_passed(STEP["erase, fist"], recording(N, E, N, U)))

    def test_report(self):
        report = build_report({"both palms": recording(N, C)}, "Camera 0", "640x480")
        self.assertIn("[PASS] both palms: CLEAR ALL at 0.67 s", report)


if __name__ == "__main__":
    unittest.main()
