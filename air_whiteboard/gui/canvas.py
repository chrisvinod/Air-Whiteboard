from weakref import WeakKeyDictionary

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from air_whiteboard.config.settings import CANVAS_HEIGHT
from air_whiteboard.drawing.document import Document
from air_whiteboard.drawing.renderer import paint_stroke, stroke_path
from air_whiteboard.drawing.stroke import Stroke
from air_whiteboard.tracking.smoothing import Point

MARGIN_COLOUR = QColor("#ECECEC")
POINTER_RADIUS = 8.0
PALE, STRONG = 70, 255
ERASER_OUTLINE = QColor("#606060")


class CanvasView(QWidget):
    def __init__(self, document: Document, canvas_aspect: float, eraser_radius: float, parent=None):
        super().__init__(parent)
        self._document = document
        self._aspect = canvas_aspect
        self._pointer: Point | None = None
        self._drawing = False
        self._eraser: Point | None = None
        self._erasing = False
        self._eraser_radius = eraser_radius
        self._finished: QPixmap | None = None
        self._finished_count = 0
        self._removals_seen = 0
        self._paths: WeakKeyDictionary[Stroke, QPainterPath] = WeakKeyDictionary()

    def set_pointer(self, point: Point | None, drawing: bool = False) -> None:
        self._pointer = point
        self._drawing = drawing

    def set_eraser(self, point: Point | None, erasing: bool = False) -> None:
        self._eraser = point
        self._erasing = erasing

    def canvas_rect(self) -> QRectF:
        width = min(self.width(), self.height() * self._aspect)
        height = width / self._aspect
        return QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def resizeEvent(self, event) -> None:
        self._finished = None
        super().resizeEvent(event)

    def _finished_strokes(self, area: QRectF) -> QPixmap:
        ratio = self.devicePixelRatioF()
        if (
            self._finished is None
            or self._finished.devicePixelRatioF() != ratio
            or self._removals_seen != self._document.removals
        ):
            self._removals_seen = self._document.removals
            size = (area.size() * ratio).toSize()
            self._finished = QPixmap(max(1, size.width()), max(1, size.height()))
            self._finished.setDevicePixelRatio(ratio)
            self._finished.fill(Qt.GlobalColor.white)
            self._finished_count = 0
        new_strokes = self._document.strokes[self._finished_count:]
        if new_strokes:
            painter = QPainter(self._finished)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(area.height() / CANVAS_HEIGHT, area.height() / CANVAS_HEIGHT)
            for stroke in new_strokes:
                if stroke not in self._paths:
                    self._paths[stroke] = stroke_path(stroke.points)
                paint_stroke(painter, stroke, self._paths[stroke])
            painter.end()
            self._finished_count = len(self._document.strokes)
        return self._finished

    def paintEvent(self, event) -> None:
        area = self.canvas_rect()
        painter = QPainter(self)
        painter.fillRect(self.rect(), MARGIN_COLOUR)
        painter.drawPixmap(area.topLeft(), self._finished_strokes(area))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRect(area)
        painter.translate(area.topLeft())
        painter.scale(area.height() / CANVAS_HEIGHT, area.height() / CANVAS_HEIGHT)
        active = self._document.visible_active_stroke()
        if active is not None:
            paint_stroke(painter, active)
        if self._eraser is not None:
            outline = QColor(ERASER_OUTLINE)
            outline.setAlpha(STRONG if self._erasing else 2 * PALE)
            painter.setPen(QPen(outline, 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(*self._eraser), self._eraser_radius, self._eraser_radius)
        if self._pointer is not None:
            outline = QColor(self._document.colour).darker(140)
            fill = QColor(outline)
            fill.setAlpha(STRONG if self._drawing else PALE)
            outline.setAlpha(STRONG if self._drawing else 2 * PALE)
            painter.setPen(QPen(outline, 1.5))
            painter.setBrush(fill)
            painter.drawEllipse(QPointF(*self._pointer), POINTER_RADIUS, POINTER_RADIUS)
