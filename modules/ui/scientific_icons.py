"""Scalable scientific command icons used by the modern FRHEED UI."""

from __future__ import annotations

from enum import StrEnum

from PyQt6 import QtCore, QtGui

from .theme import TOKENS


class ScientificIcon(StrEnum):
    CAMERA_FIT = "camera_fit"
    PAN_IMAGE = "pan_image"
    ROI_PLOT = "roi_plot"
    FFT_SPECTRUM = "fft_spectrum"
    FIT_XY = "fit_xy"
    FIT_X = "fit_x"
    FIT_Y = "fit_y"
    INFO = "info"
    RECORD = "record"
    STOP = "stop"


def _pen(color: QtGui.QColor, width: float) -> QtGui.QPen:
    pen = QtGui.QPen(color, width)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
    return pen


def _draw_arrow(
    painter: QtGui.QPainter,
    start: QtCore.QPointF,
    end: QtCore.QPointF,
    *,
    head: float,
) -> None:
    painter.drawLine(start, end)
    delta = end - start
    length = max((delta.x() ** 2 + delta.y() ** 2) ** 0.5, 1.0)
    direction = QtCore.QPointF(delta.x() / length, delta.y() / length)
    normal = QtCore.QPointF(-direction.y(), direction.x())
    base = end - direction * head
    painter.drawLine(end, base + normal * head * 0.55)
    painter.drawLine(end, base - normal * head * 0.55)


def _draw_double_arrow(
    painter: QtGui.QPainter,
    start: QtCore.QPointF,
    end: QtCore.QPointF,
    *,
    head: float,
) -> None:
    _draw_arrow(painter, start, end, head=head)
    _draw_arrow(painter, end, start, head=head)


def _paint_icon(
    kind: ScientificIcon,
    size: int,
    color: QtGui.QColor,
    *,
    checked: bool = False,
) -> QtGui.QPixmap:
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)

    scale = size / 24.0
    painter.scale(scale, scale)
    painter.setPen(_pen(color, 1.8))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)

    if kind == ScientificIcon.CAMERA_FIT:
        for points in (
            (3, 8, 3, 3, 8, 3),
            (16, 3, 21, 3, 21, 8),
            (3, 16, 3, 21, 8, 21),
            (16, 21, 21, 21, 21, 16),
        ):
            path = QtGui.QPainterPath(QtCore.QPointF(points[0], points[1]))
            path.lineTo(points[2], points[3])
            path.lineTo(points[4], points[5])
            painter.drawPath(path)
        _draw_double_arrow(
            painter,
            QtCore.QPointF(8.2, 12),
            QtCore.QPointF(15.8, 12),
            head=2.0,
        )

    elif kind == ScientificIcon.PAN_IMAGE:
        pointer = QtGui.QPainterPath(QtCore.QPointF(5, 3))
        pointer.lineTo(QtCore.QPointF(5.2, 18.5))
        pointer.lineTo(QtCore.QPointF(9.2, 14.6))
        pointer.lineTo(QtCore.QPointF(13.1, 21))
        pointer.lineTo(QtCore.QPointF(16, 19.3))
        pointer.lineTo(QtCore.QPointF(12.1, 13.1))
        pointer.lineTo(QtCore.QPointF(18.2, 13.1))
        pointer.closeSubpath()
        painter.setBrush(color if checked else QtCore.Qt.BrushStyle.NoBrush)
        painter.drawPath(pointer)

    elif kind == ScientificIcon.ROI_PLOT:
        painter.drawRoundedRect(QtCore.QRectF(3, 3, 7, 7), 1.2, 1.2)
        painter.drawLine(QtCore.QPointF(4, 20), QtCore.QPointF(21, 20))
        painter.drawLine(QtCore.QPointF(4, 20), QtCore.QPointF(4, 12))
        path = QtGui.QPainterPath(QtCore.QPointF(5, 18))
        path.cubicTo(7, 18, 7.5, 13.3, 10, 13.3)
        path.cubicTo(12.5, 13.3, 12.5, 18.2, 15, 18.2)
        path.cubicTo(17.5, 18.2, 18, 12, 21, 12)
        painter.drawPath(path)

    elif kind == ScientificIcon.FFT_SPECTRUM:
        painter.drawLine(QtCore.QPointF(3, 20), QtCore.QPointF(21, 20))
        painter.drawLine(QtCore.QPointF(3, 20), QtCore.QPointF(3, 4))
        path = QtGui.QPainterPath(QtCore.QPointF(4, 19))
        path.lineTo(6.3, 18.5)
        path.lineTo(8.2, 11)
        path.lineTo(10, 18.2)
        path.lineTo(12.3, 17.7)
        path.lineTo(14.2, 6)
        path.lineTo(16.1, 17.2)
        path.lineTo(18, 12.8)
        path.lineTo(20.5, 18.4)
        painter.drawPath(path)

    elif kind == ScientificIcon.FIT_XY:
        painter.setPen(_pen(color, 1.65))
        painter.drawLine(QtCore.QPointF(4, 20), QtCore.QPointF(21, 20))
        painter.drawLine(QtCore.QPointF(4, 20), QtCore.QPointF(4, 3))
        _draw_double_arrow(
            painter,
            QtCore.QPointF(7, 14),
            QtCore.QPointF(19, 14),
            head=2.0,
        )
        _draw_double_arrow(
            painter,
            QtCore.QPointF(11, 5),
            QtCore.QPointF(11, 12),
            head=2.0,
        )

    elif kind in (ScientificIcon.FIT_X, ScientificIcon.FIT_Y):
        painter.setPen(_pen(color, 1.65))
        if kind == ScientificIcon.FIT_X:
            painter.drawLine(QtCore.QPointF(3, 18), QtCore.QPointF(21, 18))
            painter.drawLine(QtCore.QPointF(4, 15.5), QtCore.QPointF(4, 20.5))
            painter.drawLine(QtCore.QPointF(20, 15.5), QtCore.QPointF(20, 20.5))
            _draw_double_arrow(
                painter,
                QtCore.QPointF(6.2, 11.5),
                QtCore.QPointF(17.8, 11.5),
                head=2.0,
            )
        if kind == ScientificIcon.FIT_Y:
            x = 12
            painter.drawLine(QtCore.QPointF(x, 3), QtCore.QPointF(x, 21))
            painter.drawLine(QtCore.QPointF(x - 2.5, 4), QtCore.QPointF(x + 2.5, 4))
            painter.drawLine(QtCore.QPointF(x - 2.5, 20), QtCore.QPointF(x + 2.5, 20))
            arrow_x = 18
            _draw_double_arrow(
                painter,
                QtCore.QPointF(arrow_x, 6.2),
                QtCore.QPointF(arrow_x, 17.8),
                head=2.0,
            )

    elif kind == ScientificIcon.INFO:
        painter.drawEllipse(QtCore.QRectF(3.5, 3.5, 17, 17))
        painter.setBrush(color)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.drawEllipse(QtCore.QRectF(10.8, 7, 2.4, 2.4))
        painter.drawRoundedRect(QtCore.QRectF(10.8, 10.6, 2.4, 6.6), 1.2, 1.2)

    elif kind == ScientificIcon.RECORD:
        painter.setPen(_pen(color, 1.5))
        painter.drawRoundedRect(QtCore.QRectF(3.5, 5, 17, 14), 3, 3)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QtCore.QRectF(8, 7.5, 8, 8))

    elif kind == ScientificIcon.STOP:
        painter.setPen(_pen(color, 1.5))
        painter.drawRoundedRect(QtCore.QRectF(3.5, 3.5, 17, 17), 3, 3)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QtCore.QRectF(8, 8, 8, 8), 1.2, 1.2)

    if kind in (ScientificIcon.ROI_PLOT, ScientificIcon.FFT_SPECTRUM):
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(color)
        if checked:
            painter.drawRoundedRect(QtCore.QRectF(17.0, 3.2, 4.8, 4.8), 0.8, 0.8)
        else:
            play = QtGui.QPainterPath(QtCore.QPointF(17.0, 2.8))
            play.lineTo(QtCore.QPointF(22.0, 5.6))
            play.lineTo(QtCore.QPointF(17.0, 8.4))
            play.closeSubpath()
            painter.drawPath(play)

    painter.end()
    return pixmap


def scientific_icon(
    kind: ScientificIcon | str,
    *,
    color: str | QtGui.QColor = TOKENS.text,
    active_color: str | QtGui.QColor = TOKENS.accent,
) -> QtGui.QIcon:
    """Return a multi-resolution icon with distinct checked and disabled states."""

    kind = ScientificIcon(kind)
    normal = QtGui.QColor(color)
    active = QtGui.QColor(active_color)
    disabled = QtGui.QColor(TOKENS.muted)
    disabled.setAlpha(105)

    icon = QtGui.QIcon()
    for size in (16, 20, 24, 32, 40, 48):
        icon.addPixmap(
            _paint_icon(kind, size, normal, checked=False),
            QtGui.QIcon.Mode.Normal,
            QtGui.QIcon.State.Off,
        )
        icon.addPixmap(
            _paint_icon(kind, size, active, checked=True),
            QtGui.QIcon.Mode.Normal,
            QtGui.QIcon.State.On,
        )
        disabled_pixmap = _paint_icon(kind, size, disabled, checked=False)
        disabled_checked_pixmap = _paint_icon(kind, size, disabled, checked=True)
        icon.addPixmap(
            disabled_pixmap,
            QtGui.QIcon.Mode.Disabled,
            QtGui.QIcon.State.Off,
        )
        icon.addPixmap(
            disabled_checked_pixmap,
            QtGui.QIcon.Mode.Disabled,
            QtGui.QIcon.State.On,
        )
    return icon


__all__ = ["ScientificIcon", "scientific_icon"]
