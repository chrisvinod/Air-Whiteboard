import logging
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from air_whiteboard import app as app_module
from air_whiteboard import worker as worker_module
from air_whiteboard.app import Startup
from air_whiteboard.camera.capture import CameraError
from air_whiteboard.config.settings import Settings
from air_whiteboard.gui.window import WhiteboardWindow
from air_whiteboard.tracking import tracker
from air_whiteboard.utils import logging_setup, startup_checks
from air_whiteboard.utils.startup_checks import CheckResult
from tests.test_worker import FakeCamera, FakeTracker

GOOD = tuple((name, lambda: "fine") for name, _ in startup_checks.CHECKS)


class QtTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_until(self, condition, seconds=10):
        deadline = time.monotonic() + seconds
        while not condition():
            self.assertLess(time.monotonic(), deadline, "Timed out")
            self.app.processEvents()
            time.sleep(0.002)


class CheckTests(unittest.TestCase):
    def test_installed_libraries_pass(self):
        for name, check in startup_checks.CHECKS[:2]:
            self.assertTrue(startup_checks.run_check(name, check).ok, name)

    def test_model_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.task"
            with mock.patch.object(startup_checks, "asset_path", return_value=path):
                def result():
                    return startup_checks.run_check("Hand model", startup_checks.check_model)

                self.assertIn("missing", result().detail)
                path.write_bytes(b"<html>Not found</html>")
                self.assertFalse(result().ok)
                self.assertIn("could not start", result().detail)

    def test_only_mediapipe_decides_whether_the_model_is_good(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.task"
            path.write_bytes(b"any beginning is fine" + bytes(2_000_000))
            with mock.patch.object(startup_checks, "asset_path", return_value=path), \
                    mock.patch.object(tracker, "MediaPipeDetector") as detector:
                result = startup_checks.run_check("Hand model", startup_checks.check_model)
            self.assertEqual(result, CheckResult("Hand model", True, "2.0 MB"))
            detector.return_value.close.assert_called_once()

    def test_library_that_cannot_be_loaded_is_a_failed_check(self):
        with mock.patch.dict(sys.modules, {"cv2": None}):
            result = startup_checks.run_check("OpenCV", startup_checks.check_opencv)
        self.assertFalse(result.ok)
        self.assertIn("cv2", result.detail)


class StartupTests(QtTestCase):
    def start(self, cameras=(), checks=GOOD, tracker=FakeTracker):
        for target, name, value in (
            (app_module, "CHECKS", checks), (app_module, "READ_RESULT_MS", 20),
            (app_module, "CHECK_FOCUS_MS", 10_000_000),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        for name, value in (("open_camera", cameras), ("HandTracker", tracker)):
            patch = mock.patch.object(worker_module, name, side_effect=value)
            patch.start()
            self.addCleanup(patch.stop)
        hooks = sys.excepthook, threading.excepthook
        self.addCleanup(lambda: (setattr(sys, "excepthook", hooks[0]),
                                 setattr(threading, "excepthook", hooks[1])))
        startup = Startup(self.app)
        self.addCleanup(lambda: (startup.splash.close(), startup.window and startup.window.close()))
        startup.begin()
        return startup

    def test_everything_works(self):
        startup = self.start([FakeCamera(frames=100_000)])
        self.wait_until(startup.window.isVisible)
        self.assertFalse(startup.splash.isVisible())
        self.assertNotIn("\u2717", startup.splash.text())
        self.wait_until(lambda: startup.window.panel.status.startswith(("Ready", "Hand", "Drawing")))
        self.assertTrue(startup.shut_down())

    def test_no_webcam_opens_the_whiteboard_and_keeps_trying(self):
        startup = self.start([CameraError("None")] * 100_000)
        self.wait_until(startup.window.isVisible)
        self.assertIn("trying again", startup.splash.text())
        self.assertIn("Webcam unavailable", startup.window.panel.status)

    def test_broken_library_opens_the_whiteboard_without_gestures(self):
        def broken():
            raise ImportError("DLL load failed")

        startup = self.start(checks=(("OpenCV", broken), *GOOD[1:]))
        self.wait_until(startup.window.isVisible)
        self.assertIn("Gestures are off", startup.window.panel.status)
        self.assertIn("DLL load failed", startup.window.panel.status)
        startup.window.set_in_use(False)
        startup.window.set_in_use(True)

    def test_mediapipe_that_never_starts_opens_the_whiteboard(self):
        with mock.patch.object(worker_module.TrackingWorker, "_wait", lambda *_: time.sleep(0.01)):
            startup = self.start(tracker=RuntimeError("Broken"))
            self.wait_until(startup.window.isVisible)
            self.assertIn("Hand tracking does not work", startup.window.panel.status)

    def test_mistake_in_the_settings_is_shown(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text('{"overrides": {"gestures": {"undo": 1}}}')
            with mock.patch.dict(os.environ, {"AIR_WHITEBOARD_SETTINGS": str(path)}):
                startup = self.start([FakeCamera(frames=100_000)])
            self.wait_until(startup.window.isVisible)
            self.assertIn("gestures.undo is not known", startup.window.panel.text())

    def test_unexpected_error_is_shown_and_does_not_close_anything(self):
        startup = self.start([FakeCamera(frames=100_000)])
        self.wait_until(startup.window.isVisible)
        thread = threading.Thread(target=lambda: 1 / 0)
        thread.start()
        thread.join()
        self.wait_until(lambda: "division by zero" in startup.window.panel.text())
        self.assertTrue(startup.window.isVisible())


class WindowTests(QtTestCase):
    def setUp(self):
        self.window = WhiteboardWindow(None, Settings(), 16 / 9)
        self.addCleanup(self.window.close)

    def press(self, key):
        self.window.keyPressEvent(
            QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
        self.app.processEvents()

    def test_fullscreen_and_back_to_the_same_size(self):
        for show, is_same in ((self.window.showMaximized, self.window.isMaximized),
                              (self.window.showNormal, lambda: not self.window.isMaximized())):
            for leave in (Qt.Key.Key_F11, Qt.Key.Key_Escape):
                show()
                self.press(Qt.Key.Key_F11)
                self.assertTrue(self.window.isFullScreen())
                self.press(leave)
                self.assertFalse(self.window.isFullScreen())
                self.assertTrue(is_same())

    def test_hidden_window_does_not_pause_the_webcam(self):
        self.window.check_focus()
        self.assertTrue(self.window.in_use)
        with mock.patch.object(self.window, "_has_focus", return_value=False):
            self.window.show()
            self.window.check_focus()
        self.assertFalse(self.window.in_use)

    def test_escape_does_not_close_the_window_and_no_key_changes_the_drawing(self):
        self.window.show()
        self.window.document.start_stroke((10, 10))
        self.window.document.end_stroke()
        for key in (Qt.Key.Key_Escape, Qt.Key.Key_Z, Qt.Key.Key_Delete, Qt.Key.Key_Space, Qt.Key.Key_R):
            self.press(key)
        self.assertTrue(self.window.isVisible())
        self.assertEqual(len(self.window.document.strokes), 1)
        self.assertEqual(self.window.document.colour_name, "red")

    def test_panel_stays_inside_the_window(self):
        self.window.show()
        for size in ((1600, 900), (480, 320)):
            self.window.resize(*size)
            self.window.panel.show_notice("A long explanation of a problem. " * 8)
            self.app.processEvents()
            panel = self.window.panel.geometry()
            self.assertTrue(self.window.rect().contains(panel), size)
            self.window.panel.show_notice("")
            self.assertEqual(self.window.panel.text(), self.window.panel.status)


class LoggingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "logs"
        root = logging.getLogger()
        before = list(root.handlers)
        logging.disable(logging.NOTSET)

        def restore():
            logging.disable(logging.CRITICAL)
            for handler in list(root.handlers):
                if handler not in before:
                    root.removeHandler(handler)
                    handler.close()
            logging_setup.faulthandler.disable()
            if logging_setup._crash_file is not None:
                logging_setup._crash_file.close()
                logging_setup._crash_file = None

        self.addCleanup(restore)

    def set_up(self):
        with mock.patch.dict(os.environ, {"AIR_WHITEBOARD_LOGS": str(self.folder)}), \
                mock.patch.object(sys, "stderr", None):
            return logging_setup.set_up_logging()

    def test_errors_are_written_with_details(self):
        path = self.set_up()
        messages = []
        hooks = sys.excepthook, threading.excepthook
        self.addCleanup(lambda: (setattr(sys, "excepthook", hooks[0]),
                                 setattr(threading, "excepthook", hooks[1])))
        logging_setup.catch_unexpected_errors(messages.append)
        try:
            raise ValueError("something odd")
        except ValueError as error:
            sys.excepthook(type(error), error, error.__traceback__)
        text = path.read_text(encoding="utf-8")
        self.assertIn("something odd", text)
        self.assertIn("test_errors_are_written_with_details", text)
        self.assertEqual(len(messages), 1)

    def test_size_is_limited(self):
        with mock.patch.object(logging_setup, "MAX_BYTES", 2_000):
            self.set_up()
            for i in range(500):
                logging.getLogger("test").info("Message number %d", i)
        logs = list(self.folder.glob("air-whiteboard.log*"))
        self.assertEqual(len(logs), 1 + logging_setup.OLD_FILES)
        self.assertLess(sum(f.stat().st_size for f in logs), 10_000)

    def test_without_a_writable_folder_the_program_still_runs(self):
        self.folder.write_text("a file where the folder should be")
        self.assertIsNone(self.set_up())


if __name__ == "__main__":
    unittest.main()
