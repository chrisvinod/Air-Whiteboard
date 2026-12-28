import logging
import sys
import time
from collections.abc import Callable, Sequence

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from air_whiteboard.camera.capture import quiet_opencv
from air_whiteboard.config.loader import load_settings
from air_whiteboard.tracking.landmarks import palm_tilt_deg
from air_whiteboard.tracking.selection import HandStatus
from air_whiteboard.worker import TrackingUpdate, TrackingWorker

COUNTDOWN_S = 3.0
RECORD_S = 4.0


class GuidedWindow(QWidget):
    def __init__(self, title: str, worker: TrackingWorker, steps: Sequence,
                 make_sample: Callable, build_report: Callable,
                 countdown_hint: str = "Get into position"):
        super().__init__()
        self.setWindowTitle(title)
        self.resize(1120, 780)
        self._worker = worker
        self._steps = steps
        self._make_sample = make_sample
        self._build_report = build_report
        self._countdown_hint = countdown_hint
        self._step = 0
        self._phase = "waiting"
        self._phase_started = 0.0
        self._recordings: dict[str, list] = {}
        self._samples: list = []
        self._last: TrackingUpdate | None = None
        self._status = "Starting"
        self._camera = "No camera"
        self._picture = "?"
        self._report = ""

        worker.update_ready.connect(self._collect)
        worker.status_changed.connect(self._show_status)
        worker.failed.connect(self._show_status)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)

    def _show_status(self, text: str) -> None:
        self._status = text
        self._last = None
        if text.startswith("Ready - "):
            self._camera = text.removeprefix("Ready - ")
        elif text.startswith("Webcam") and self._phase in ("countdown", "recording"):
            self._phase = "waiting"
        self.update()

    def _collect(self) -> None:
        update, _ = self._worker.take_all()
        if update is None:
            return
        self._last = update
        self._picture = "{}x{}".format(*update.picture_size)
        if self._phase == "recording":
            self._samples.append(self._make_sample(update))
        self.update()

    def _tick(self) -> None:
        elapsed = time.perf_counter() - self._phase_started
        if self._phase == "countdown" and elapsed >= COUNTDOWN_S:
            self._samples = []
            self._start_phase("recording")
        elif self._phase == "recording" and elapsed >= RECORD_S:
            self._recordings[self._steps[self._step].key] = self._samples
            self._step += 1
            if self._step == len(self._steps):
                self._finish()
            else:
                self._start_phase("waiting")
        self.update()

    def _start_phase(self, phase: str) -> None:
        self._phase = phase
        self._phase_started = time.perf_counter()

    def _finish(self) -> None:
        self._phase = "finished"
        self._report = self._build_report(self._recordings, self._camera, self._picture)
        QApplication.clipboard().setText(self._report)
        print("\n" + self._report + "\n", flush=True)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Space and self._phase == "waiting" and self._last:
            self._start_phase("countdown")
        elif event.key() == Qt.Key.Key_R and self._phase == "waiting" and self._step > 0:
            self._step -= 1
        elif event.key() == Qt.Key.Key_Escape:
            self.close()

    def closeEvent(self, event) -> None:
        self._timer.stop()
        self.hide()
        self._worker.stop()
        event.accept()

    def _messages(self) -> tuple[str, str]:
        if self._phase == "finished":
            return "Finished", "The report is copied. Paste it into the chat. Esc closes this window."
        step = f"Step {self._step + 1} of {len(self._steps)}: {self._steps[self._step].instruction}"
        remaining = time.perf_counter() - self._phase_started
        if self._phase == "countdown":
            return step, f"{self._countdown_hint}... {max(0.0, COUNTDOWN_S - remaining):.0f}"
        if self._phase == "recording":
            return step, f"MEASURING - keep going... {max(0.0, RECORD_S - remaining):.0f}"
        return step, "Press SPACE to start this step.   R = redo the previous step"

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), Qt.GlobalColor.white)
        title, hint = self._messages()
        painter.setPen(QColor("#202020"))
        painter.setFont(QFont("Segoe UI", 16, QFont.Weight.DemiBold))
        painter.drawText(QRectF(24, 16, self.width() - 48, 36), title)
        painter.setPen(QColor("#C00000" if self._phase == "recording" else "#505050"))
        painter.setFont(QFont("Segoe UI", 13))
        painter.drawText(QRectF(24, 54, self.width() - 48, 30), hint)
        painter.setPen(QColor("#505050"))

        if self._phase == "finished":
            painter.setFont(QFont("Consolas", 9))
            painter.drawText(QRectF(24, 96, self.width() - 48, self.height() - 110), self._report)
            return
        status = self._status
        if self._last is not None:
            result = self._last.result
            status = result.status.value
            if result.status is HandStatus.OK and not result.stable:
                status = "Right hand found, waiting until it is stable"
            elif result.world is not None:
                status += f"   (palm turned {palm_tilt_deg(result.world):.0f} degrees)"
            if result.stable and result.cursor is not None:
                area = QRectF(0, 96, self.width(), self.height() - 146)
                spot = QPointF(area.x() + result.cursor[0] * area.width(),
                               area.y() + result.cursor[1] * area.height())
                painter.setBrush(QColor("#D32F2F"))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(spot, 10, 10)
                painter.setPen(QColor("#505050"))
        painter.drawText(QRectF(24, self.height() - 40, self.width() - 48, 30), status)


def run_guided_check(title: str, steps: Sequence, make_sample: Callable,
                     build_report: Callable, **options) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    quiet_opencv()
    app = QApplication(sys.argv)
    screen = app.primaryScreen().size()
    worker = TrackingWorker(load_settings().settings, canvas_aspect=screen.width() / screen.height())
    window = GuidedWindow(title, worker, steps, make_sample, build_report, **options)
    window.show()
    worker.start()
    return app.exec()
