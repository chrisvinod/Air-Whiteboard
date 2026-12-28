import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from tests.fake_hands import DRAW, make_hand
from air_whiteboard.gestures.fingers import measure_fingers
from tools.finger_check import build_report


class FingerReportTests(unittest.TestCase):
    def test_report_contains_every_measurement(self):
        draw = [measure_fingers(make_hand(up=DRAW).world)] * 100 + [None] * 10
        report = build_report({"draw still": draw, "fist": [None] * 5}, "Camera 0", "640x480")
        self.assertIn("draw still: hand accepted 100/110, can start drawing 100%", report)
        self.assertIn("fist: no right hand accepted in 5 pictures", report)
        for name in ("index", "middle", "ring", "pinky", "thumb", "split"):
            self.assertIn(f"{name} ", report)


if __name__ == "__main__":
    unittest.main()
