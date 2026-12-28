from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

WAITING, OK, FAILED = "\u2026", "\u2713", "\u2717"
COLOURS = {WAITING: "#808080", OK: "#2E9E44", FAILED: "#C62828"}


class Splash(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("Air Whiteboard")
        self.setFixedWidth(420)
        self.setStyleSheet("background: white; color: #303030; font-size: 14px;")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(32, 26, 32, 26)
        self._layout.setSpacing(8)
        title = QLabel("Air Whiteboard")
        title.setStyleSheet("font-size: 24px; font-weight: 600; margin-bottom: 8px;")
        self._layout.addWidget(title)
        self._lines: dict[str, QLabel] = {}

    def show_line(self, name: str, mark: str, detail: str = "") -> None:
        if name not in self._lines:
            label = QLabel()
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.RichText)
            self._layout.addWidget(label)
            self._lines[name] = label
        safe = detail.replace("&", "&amp;").replace("<", "&lt;")
        extra = f" <span style='color:#808080'>{safe}</span>" if detail else ""
        self._lines[name].setText(
            f"<span style='color:{COLOURS[mark]}'><b>{mark}</b></span>&nbsp; {name}{extra}"
        )
        self.adjustSize()
        self._centre()
        QApplication.processEvents()

    def text(self) -> str:
        return "\n".join(label.text() for label in self._lines.values())

    def _centre(self) -> None:
        screen = self.screen().availableGeometry()
        self.move(screen.center() - self.rect().center())
