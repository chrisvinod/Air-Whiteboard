import logging
import os
import sys

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from air_whiteboard.config.loader import load_settings, settings_path
from air_whiteboard.gui.splash import FAILED, OK, WAITING, Splash
from air_whiteboard.gui.window import WhiteboardWindow
from air_whiteboard.utils.logging_setup import catch_unexpected_errors, set_up_logging
from air_whiteboard.utils.startup_checks import CHECKS, run_check

log = logging.getLogger(__name__)

WEBCAM_WAIT_MS = 8_000
READ_RESULT_MS = 700
CHECK_FOCUS_MS = 1_000


class Startup(QObject):
    error_happened = Signal(str)

    def __init__(self, app: QApplication):
        super().__init__()
        self._app = app
        self.splash = Splash()
        self.window: WhiteboardWindow | None = None
        self._problems: list[str] = []
        self._opened = False
        self.error_happened.connect(self._show_error)
        catch_unexpected_errors(self.error_happened.emit)

    def begin(self) -> None:
        self.splash.show_line("Settings", WAITING)
        self.splash.show()
        loaded = load_settings(create=True)
        self._problems += [f"Settings: {problem}" for problem in loaded.problems]
        self.splash.show_line("Settings", FAILED if loaded.problems else OK,
                              loaded.problems[0] if loaded.problems else "")
        log.info("Settings file: %s", settings_path())

        size = self._app.primaryScreen().size()
        aspect = loaded.settings.canvas.aspect or size.width() / max(1, size.height())
        self.splash.show_line("Screen", OK, f"{size.width()} x {size.height()}")
        log.info("Screen %dx%d, canvas %.3f : 1", size.width(), size.height(), aspect)

        broken = ""
        for name, check in CHECKS:
            self.splash.show_line(name, WAITING)
            result = run_check(name, check)
            self.splash.show_line(name, OK if result.ok else FAILED, result.detail)
            if not result.ok:
                broken = broken or f"Gestures are off. {name}: {result.detail}"

        worker = None
        if not broken:
            from air_whiteboard.camera.capture import quiet_opencv
            from air_whiteboard.worker import TrackingWorker

            quiet_opencv()
            worker = TrackingWorker(loaded.settings, aspect)
        self.window = WhiteboardWindow(worker, loaded.settings, aspect)
        if worker is None:
            self.window.panel.show_status(broken)
            QTimer.singleShot(3 * READ_RESULT_MS, self._open_whiteboard)
            return
        self.splash.show_line("Webcam", WAITING)
        worker.camera_checked.connect(self._webcam_checked)
        worker.failed.connect(self._tracking_failed)
        worker.start()
        QTimer.singleShot(WEBCAM_WAIT_MS, self._open_whiteboard)

    def _tracking_failed(self, message: str) -> None:
        self._open_whiteboard()

    def _webcam_checked(self, works: bool) -> None:
        if self._opened:
            return
        self.splash.show_line("Webcam", OK if works else FAILED,
                              "" if works else "not available, trying again")
        QTimer.singleShot(READ_RESULT_MS, self._open_whiteboard)

    def _open_whiteboard(self) -> None:
        if self._opened or self.window is None:
            return
        self._opened = True
        self.window.showMaximized()
        self.window.activateWindow()
        self.splash.close()
        if self._problems:
            self.window.panel.show_notice("\n".join(self._problems[:3]))
        QTimer.singleShot(CHECK_FOCUS_MS, self.window.check_focus)
        log.info("Whiteboard opened")

    def shut_down(self) -> bool:
        return self.window is None or self.window.stop_tracking()

    def _show_error(self, message: str) -> None:
        if self.window is not None:
            self.window.panel.show_notice(message)


def run() -> int:
    log_file = set_up_logging()
    log.info("Air Whiteboard starts. Python %s, log file: %s", sys.version.split()[0], log_file)
    app = QApplication(sys.argv)
    app.setApplicationName("Air Whiteboard")
    startup = Startup(app)
    startup.begin()
    code = app.exec()
    log.info("Air Whiteboard ends")
    if not startup.shut_down():
        logging.shutdown()
        os._exit(code)
    return code
