from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from air_whiteboard.drawing.stroke import Stroke
from air_whiteboard.tracking.smoothing import Point


def stroke_path(points: list[Point]) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for previous, point in zip(points[1:], points[2:]):
        middle = QPointF((previous[0] + point[0]) / 2, (previous[1] + point[1]) / 2)
        path.quadTo(QPointF(*previous), middle)
    path.lineTo(QPointF(*points[-1]))
    return path


def paint_stroke(painter: QPainter, stroke: Stroke, path: QPainterPath | None = None) -> None:
    colour = QColor(stroke.colour)
    if len(stroke.points) == 1:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        painter.drawEllipse(QPointF(*stroke.points[0]), stroke.width / 2, stroke.width / 2)
        return
    painter.setPen(QPen(colour, stroke.width, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path or stroke_path(stroke.points))
