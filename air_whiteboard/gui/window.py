import logging
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from air_whiteboard.config.settings import Settings
from air_whiteboard.drawing.document import Document
from air_whiteboard.gestures.state_machine import (
    Action, AddPoint, ClearAll, EndErase, EndStroke, EraseTo, GestureState, SelectColour,
    StartStroke, Undo,
)
from air_whiteboard.gui.canvas import CanvasView
from air_whiteboard.gui.status_panel import StatusPanel
from air_whiteboard.tracking.selection import HandStatus

if TYPE_CHECKING:
    from air_whiteboard.worker import TrackingUpdate, TrackingWorker

log = logging.getLogger(__name__)

HAND_NOT_DETECTED = "Hand Not Detected"
SHOWN_AS_THEY_ARE = (
    GestureState.DRAWING, GestureState.ERASER_READY, GestureState.ERASING,
    GestureState.UNDO, GestureState.CLEAR_READY, GestureState.CLEAR_ALL,
)


def status_text(update: "TrackingUpdate", colour: str) -> str:
    state = update.gesture.state
    if state in SHOWN_AS_THEY_ARE:
        return state.value
    if state in (GestureState.RED, GestureState.GREEN, GestureState.YELLOW):
        return f"{colour.capitalize()} selected"
    status = update.result.status
    if status is HandStatus.OK:
        return f"Ready - {colour}" if update.result.stable else "Tracking initialising"
    if status is HandStatus.NO_HAND:
        return HAND_NOT_DETECTED
    return f"{HAND_NOT_DETECTED} - {status.value.lower()}"


class WhiteboardWindow(QWidget):
    def __init__(self, worker: "TrackingWorker | None", settings: Settings, canvas_aspect: float):
        super().__init__()
        self.setWindowTitle("Air Whiteboard")
        self.setMinimumSize(480, 320)
        self.document = Document(settings.canvas)
        self.canvas = CanvasView(
            self.document, canvas_aspect, settings.canvas.eraser_radius, self
        )
        self.panel = StatusPanel(self)
        self.in_use = True
        self._was_shown = False
        self._maximised_before = True
        self._worker = worker
        if worker is not None:
            worker.update_ready.connect(self._collect)
            worker.status_changed.connect(self.show_message)
            worker.failed.connect(self.show_message)
        QGuiApplication.instance().applicationStateChanged.connect(self.check_focus)

    def _collect(self) -> None:
        if self._worker is None or not self.in_use:
            return
        update, actions = self._worker.take_all()
        for action in actions:
            self._apply(action)
        if update is not None:
            gesture = update.gesture
            self.document.provisional = gesture.doubtful_points
            self.panel.show_status(status_text(update, self.document.colour_name))
            self.canvas.set_eraser(gesture.eraser, gesture.state is GestureState.ERASING)
            self.canvas.set_pointer(gesture.cursor, gesture.state is GestureState.DRAWING)
        self.canvas.update()

    def _apply(self, action: Action) -> None:
        match action:
            case StartStroke(point):
                self.document.start_stroke(point)
            case AddPoint(point, changing):
                self.document.add_point(point, changing)
            case EndStroke():
                self.document.end_stroke()
            case SelectColour(name):
                self.document.select_colour(name)
            case EraseTo(point):
                self.document.erase_to(point)
            case EndErase():
                self.document.end_erase()
            case Undo():
                self.document.undo()
            case ClearAll():
                self.document.clear_all()

    def show_message(self, text: str) -> None:
        if not self.in_use:
            return
        self._collect()
        self._hide_indicators()
        self.panel.show_status(text)

    def _hide_indicators(self) -> None:
        self.canvas.set_pointer(None)
        self.canvas.set_eraser(None)
        self.canvas.update()

    def _has_focus(self) -> bool:
        active = QGuiApplication.applicationState() is Qt.ApplicationState.ApplicationActive
        return active and self.isVisible() and not self.isMinimized()

    def check_focus(self) -> None:
        if not self._was_shown:
            return
        if self._has_focus() != self.in_use:
            self.set_in_use(not self.in_use)

    def set_in_use(self, in_use: bool) -> None:
        if in_use:
            log.info("Window has the focus again")
            self.in_use = True
            if self._worker is not None:
                self.panel.show_status("Tracking initialising")
                self._worker.resume()
            return
        log.info("Window lost the focus")
        self._collect()
        self.in_use = False
        self.document.end_stroke()
        self.document.end_erase()
        self._hide_indicators()
        if self._worker is not None:
            self._worker.pause()
            self.panel.show_status("Webcam paused - click here to continue")

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            self.check_focus()
        super().changeEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._was_shown = True
        self.panel.place()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_F11 and not event.isAutoRepeat():
            self._switch_fullscreen()
        elif event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self._leave_fullscreen()
        else:
            super().keyPressEvent(event)

    def _switch_fullscreen(self) -> None:
        if self.isFullScreen():
            self._leave_fullscreen()
            return
        log.info("Fullscreen on")
        self._maximised_before = self.isMaximized()
        self.showFullScreen()

    def _leave_fullscreen(self) -> None:
        log.info("Fullscreen off")
        if self._maximised_before:
            self.showMaximized()
        else:
            self.showNormal()

    def resizeEvent(self, event) -> None:
        self.canvas.setGeometry(self.rect())
        self.panel.place()
        super().resizeEvent(event)

    def closeEvent(self, event) -> None:
        self.hide()
        self.stop_tracking()
        event.accept()

    def stop_tracking(self) -> bool:
        return self._worker is None or self._worker.stop()
