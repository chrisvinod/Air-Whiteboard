import re
import subprocess
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]

LIKE_THE_EXE = """
import runpy, sys
errors = sys.stderr
sys.stdout = sys.stderr = None
try:
    sys.modules["sounddevice"] = None
    runpy.run_path("build_files/leave_out_matplotlib.py")
    from air_whiteboard.tracking import tracker
    from air_whiteboard import app, worker
    from mediapipe.tasks.python import vision
    vision.HandLandmarker, vision.HandLandmarkerOptions
    assert not hasattr(sys.modules["matplotlib"], "__file__")
except BaseException:
    import traceback
    traceback.print_exc(file=errors)
    sys.exit(1)
"""


class PackagingTests(unittest.TestCase):
    def test_works_without_the_libraries_that_are_left_out(self):
        done = subprocess.run(
            [sys.executable, "-c", LIKE_THE_EXE], cwd=PROJECT, capture_output=True, text=True,
            timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_build_file_is_valid_and_its_files_exist(self):
        text = (PROJECT / "air_whiteboard.spec").read_text(encoding="utf-8")
        compile(text, "air_whiteboard.spec", "exec")
        for name in ("main.py", "README.md", "config.template.json",
                     "build_files/leave_out_matplotlib.py"):
            self.assertIn(name.rsplit("/")[-1], text)
            self.assertTrue((PROJECT / name).is_file(), name)

    def test_build_and_requirements_agree_on_the_mediapipe_version(self):
        requirements = (PROJECT / "requirements.txt").read_text(encoding="utf-8")
        pinned = re.search(r"^mediapipe==(\S+)", requirements, re.MULTILINE).group(1)
        self.assertIn(f'!= "{pinned}"', (PROJECT / "air_whiteboard.spec").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
