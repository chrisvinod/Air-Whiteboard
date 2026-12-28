from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLabel, QWidget

NOTICE_MS = 12_000
DISTANCE_FROM_BOTTOM = 14


class StatusPanel(QLabel):
    def __init__(self, parent: QWidget):
        super().__init__("Starting", parent)
        self._status = "Starting"
        self._notice = ""
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setStyleSheet(
            "background: rgba(32, 32, 32, 150); color: white;"
            "border-radius: 8px; padding: 5px 14px; font-size: 13px;"
        )
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self.show_notice(""))

    def show_status(self, text: str) -> None:
        if text != self._status:
            self._status = text
            self._refresh()

    def show_notice(self, text: str) -> None:
        self._notice = text
        if text:
            self._timer.start(NOTICE_MS)
        self._refresh()

    @property
    def status(self) -> str:
        return self._status

    def _refresh(self) -> None:
        self.setText(f"{self._notice}\n{self._status}" if self._notice else self._status)
        self.place()

    def place(self) -> None:
        window = self.parentWidget().size()
        self.setWordWrap(False)
        self.setMinimumWidth(0)
        self.setMaximumWidth(16_777_215)
        self.adjustSize()
        limit = max(200, window.width() - 40)
        if self.width() > limit:
            self.setWordWrap(True)
            self.setFixedWidth(limit)
            self.adjustSize()
        self.move((window.width() - self.width()) // 2,
                  window.height() - self.height() - DISTANCE_FROM_BOTTOM)
