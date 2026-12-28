import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from tools.tracking_check import STEPS, Sample, build_report, diagnose, step_passed


def recording(label, accepted, start_x=0.5, end_x=0.5):
    count = 40
    return [
        Sample(time=i / 30, accepted=accepted, status="test", labels=(label,), score=0.95,
               tilt=5.0, position=(start_x + (end_x - start_x) * i / (count - 1), 0.5),
               tracking_ms=12.0, age_ms=15.0, following=True)
        for i in range(count)
    ]


STEP = {step.key: step for step in STEPS}


class ReportTests(unittest.TestCase):
    def test_healthy_setup_has_no_warnings(self):
        data = {"right palm": recording("Right", True),
                "move right": recording("Right", True, 0.2, 0.8)}
        self.assertEqual(diagnose(data), [])
        self.assertTrue(step_passed(STEP["move right"], data["move right"]))
        self.assertIn("[PASS] right palm", build_report(data, "Camera 0", "640x480"))

    def test_swapped_labels_are_explained(self):
        data = {"right palm": recording("Left", False),
                "move right": recording("Left", False, 0.2, 0.8)}
        self.assertIn("LABELS SWAPPED", diagnose(data)[0])

    def test_mirrored_webcam_is_explained(self):
        data = {"right palm": recording("Left", False),
                "move right": recording("Left", False, 0.8, 0.2)}
        self.assertIn("DIRECTION REVERSED", diagnose(data)[0])

    def test_swapping_hands_must_end_with_nothing_accepted(self):
        right, left = recording("Right", True), recording("Left", False)
        self.assertTrue(step_passed(STEP["swap to left"], right[:15] + left[:25]))
        self.assertFalse(step_passed(STEP["swap to left"], right))

    def test_wrong_direction_and_missing_pictures_fail(self):
        self.assertFalse(step_passed(STEP["move right"], recording("Right", True, 0.8, 0.2)))
        self.assertFalse(step_passed(STEP["no hands"], []))


if __name__ == "__main__":
    unittest.main()
