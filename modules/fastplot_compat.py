# -*- coding: utf-8 -*-
"""VisPy-backed plotting compatibility layer for FRHEED.

This module intentionally exposes a small pyqtgraph-like surface used by the
application while rendering curves with VisPy SceneCanvas and Line visuals.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
from vispy import app as vispy_app, scene
from loguru import logger

from . import i18n
from .qt_compat import QtCore, QtGui, QtWidgets


try:
    vispy_app.use_app("pyqt6")
except Exception:
    logger.opt(exception=True).debug("VisPy app backend 'pyqt6' unavailable; using default backend.")

_ANTIALIASING = getattr(
    QtGui.QPainter,
    "Antialiasing",
    QtGui.QPainter.RenderHint.Antialiasing,
)
_ALIGN_CENTER = getattr(QtCore.Qt, "AlignCenter", QtCore.Qt.AlignmentFlag.AlignCenter)
_ALIGN_HCENTER = getattr(QtCore.Qt, "AlignHCenter", QtCore.Qt.AlignmentFlag.AlignHCenter)
_ALIGN_TOP = getattr(QtCore.Qt, "AlignTop", QtCore.Qt.AlignmentFlag.AlignTop)
_LEFT_BUTTON = getattr(QtCore.Qt, "LeftButton", QtCore.Qt.MouseButton.LeftButton)
_SHIFT_MODIFIER = getattr(QtCore.Qt, "ShiftModifier", QtCore.Qt.KeyboardModifier.ShiftModifier)
_ALT_MODIFIER = getattr(QtCore.Qt, "AltModifier", QtCore.Qt.KeyboardModifier.AltModifier)
_SIZE_HOR_CURSOR = getattr(QtCore.Qt, "SizeHorCursor", QtCore.Qt.CursorShape.SizeHorCursor)
_SIZE_VER_CURSOR = getattr(QtCore.Qt, "SizeVerCursor", QtCore.Qt.CursorShape.SizeVerCursor)
_WHEEL_EVENT = getattr(QtCore.QEvent, "Wheel", QtCore.QEvent.Type.Wheel)


def setConfigOption(*args, **kwargs):
    return None


@dataclass
class Pen:
    color: tuple
    width: float = 1.0


def _to_rgba(color):
    if isinstance(color, Pen):
        color = color.color
    if color is None:
        return (1.0, 1.0, 1.0, 1.0)
    if isinstance(color, str):
        return color
    values = tuple(color)
    if len(values) == 3:
        return (
            values[0] / 255.0,
            values[1] / 255.0,
            values[2] / 255.0,
            1.0,
        )
    if len(values) == 4 and max(values) > 1:
        return (
            values[0] / 255.0,
            values[1] / 255.0,
            values[2] / 255.0,
            values[3] / 255.0,
        )
    return values


def mkPen(color=None, width=1.0, *args, **kwargs):
    return Pen(_to_rgba(color), float(width))


def _next_power_of_two(value):
    value = max(1, int(value))
    return 1 << (value - 1).bit_length()


def _axis_drag_zoom_factor(delta, span):
    span = max(float(span), 1.0)
    exponent = -float(delta) / span * 2.0
    exponent = min(max(exponent, math.log(0.05)), math.log(20.0))
    return math.exp(exponent)


_MAX_PLOT_COORDINATE = 1e15
_MIN_PLOT_SPAN = 1e-9
_MIN_RELATIVE_PLOT_SPAN = 1e-12


def _sanitize_plot_range(value_range, fallback=(0.0, 1.0)):
    try:
        vmin = float(value_range[0])
        vmax = float(value_range[1])
    except (TypeError, ValueError, IndexError, OverflowError):
        vmin, vmax = float(fallback[0]), float(fallback[1])

    if not math.isfinite(vmin) or not math.isfinite(vmax):
        vmin, vmax = float(fallback[0]), float(fallback[1])
    if not math.isfinite(vmin) or not math.isfinite(vmax):
        vmin, vmax = 0.0, 1.0

    vmin = min(max(vmin, -_MAX_PLOT_COORDINATE), _MAX_PLOT_COORDINATE)
    vmax = min(max(vmax, -_MAX_PLOT_COORDINATE), _MAX_PLOT_COORDINATE)
    if vmax > vmin:
        center = vmin + (vmax - vmin) / 2.0
        span = vmax - vmin
    else:
        center = vmin
        span = 0.0

    minimum_span = max(
        _MIN_PLOT_SPAN,
        abs(center) * _MIN_RELATIVE_PLOT_SPAN,
    )
    span = min(max(span, minimum_span), _MAX_PLOT_COORDINATE * 2.0)
    half_span = span / 2.0
    center = min(max(center, -_MAX_PLOT_COORDINATE), _MAX_PLOT_COORDINATE)
    if center - half_span < -_MAX_PLOT_COORDINATE:
        center = -_MAX_PLOT_COORDINATE + half_span
    if center + half_span > _MAX_PLOT_COORDINATE:
        center = _MAX_PLOT_COORDINATE - half_span
    return center - half_span, center + half_span


def _qt_event_pos(event):
    if hasattr(event, "position"):
        return event.position().toPoint()
    return event.pos()


def _peak_downsample(x_arr, y_arr, max_points):
    if max_points is None or max_points <= 0 or len(y_arr) <= max_points:
        return x_arr, y_arr

    max_buckets = max(1, (max_points - 2) // 2)
    bucket_size = _next_power_of_two(math.ceil(len(y_arr) / max_buckets))
    bucket_count = len(y_arr) // bucket_size
    if bucket_count <= 0:
        return x_arr, y_arr

    trimmed = bucket_count * bucket_size
    grouped = y_arr[:trimmed].reshape(bucket_count, bucket_size)
    starts = np.arange(bucket_count, dtype=np.int64) * bucket_size
    imin = starts + np.argmin(grouped, axis=1)
    imax = starts + np.argmax(grouped, axis=1)
    first = np.minimum(imin, imax)
    second = np.maximum(imin, imax)
    paired = np.column_stack((first, second)).ravel()
    last_idx = len(y_arr) - 1
    out_indices = np.concatenate((
        np.array([0], dtype=np.int64),
        paired,
        np.array([last_idx], dtype=np.int64),
    ))
    out_indices = out_indices[np.concatenate(([True], np.diff(out_indices) != 0))]
    if out_indices.size > max_points:
        out_indices = np.concatenate((
            out_indices[:max_points - 1],
            np.array([last_idx], dtype=np.int64),
        ))
    return x_arr[out_indices], y_arr[out_indices]


class _Signal:
    def __init__(self):
        self._callbacks = []

    def connect(self, callback):
        self._callbacks.append(callback)

    def emit(self):
        for callback in list(self._callbacks):
            callback()


class _Point:
    def __init__(self, x=0.0, y=0.0):
        self._x = float(x)
        self._y = float(y)

    def x(self):
        return self._x

    def y(self):
        return self._y


class _AxisAdapter:
    def __init__(self):
        self.tickFont = None

    def setStyle(self, **kwargs):
        return None

    def show(self):
        return None

    def setWidth(self, width):
        return None

    def setHeight(self, height):
        return None


class _ViewBoxAdapter:
    def __init__(self, plot):
        self._plot = plot

    def mapSceneToView(self, event):
        return self._plot.mapEventToView(event)


class _PlotItemAdapter:
    def __init__(self, plot):
        self._plot = plot
        self.vb = _ViewBoxAdapter(plot)
        self._axes = {
            "bottom": _AxisAdapter(),
            "left": _AxisAdapter(),
            "top": _AxisAdapter(),
            "right": _AxisAdapter(),
        }

    def showGrid(self, *args, **kwargs):
        self._plot.grid_lines.visible = True

    def getAxis(self, name):
        return self._axes[name]


class _RotatedLabel(QtWidgets.QWidget):
    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._text = text
        self._plot = parent
        self.setFixedWidth(58)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Fixed,
            QtWidgets.QSizePolicy.Expanding,
        )
        self.setCursor(_SIZE_VER_CURSOR)
        self.setMouseTracking(True)
        self._tooltip_source = "Drag to zoom Y axis; double-click to auto range"
        self._drag_start_pos = None
        self._drag_start_range = None
        self._hovered = False
        self._dragging = False
        self.retranslate()

    def setText(self, text):
        self._text = str(text)
        self._update_tooltip()
        self.update()

    def retranslate(self):
        self._update_tooltip()

    def _update_tooltip(self):
        tooltip = i18n.tr(self._tooltip_source)
        if self._text:
            tooltip = f"{tooltip}\n{self._text}"
        self.setToolTip(tooltip)

    def displayText(self):
        available = max(0, int(self.labelRect().height()) - 8)
        return self.fontMetrics().elidedText(
            self._text,
            QtCore.Qt.TextElideMode.ElideRight,
            available,
        )

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._dragging:
            self._hovered = False
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == _LEFT_BUTTON:
            self._drag_start_pos = _qt_event_pos(event)
            self._drag_start_range = getattr(self._plot, "_y_range", None)
            self._dragging = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start_pos is None or self._drag_start_range is None:
            super().mouseMoveEvent(event)
            return
        pos = _qt_event_pos(event)
        delta = float(self._drag_start_pos.y() - pos.y())
        factor = _axis_drag_zoom_factor(delta, max(1, self.height()))
        self._plot.setYRangeAround(self._drag_start_range, factor)
        event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_start_pos = None
        self._drag_start_range = None
        self._dragging = False
        self._hovered = self.rect().contains(_qt_event_pos(event))
        self.update()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == _LEFT_BUTTON:
            self._plot.enableAutoRange(axis="y")
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def handleRect(self):
        return QtCore.QRectF(0.0, 0.0, 18.0, float(self.height()))

    def labelRect(self):
        return QtCore.QRectF(
            24.0,
            0.0,
            max(0.0, float(self.width()) - 24.0),
            float(self.height()),
        )

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(_ANTIALIASING, True)
        active = self._hovered or self._dragging
        accent = QtGui.QColor(34, 184, 200)
        handle = accent if active else QtGui.QColor(143, 162, 178, 150)
        if active:
            painter.fillRect(self.handleRect(), QtGui.QColor(34, 184, 200, 22))
            painter.setPen(QtGui.QPen(accent, 1.4))
            painter.drawLine(18, 2, 18, self.height() - 2)

        label_rect = self.labelRect()
        painter.save()
        painter.setClipRect(label_rect)
        painter.setPen(QtGui.QColor(230, 235, 240))
        painter.translate(label_rect.center())
        painter.rotate(-90)
        rect = QtCore.QRectF(
            -label_rect.height() / 2,
            -label_rect.width() / 2,
            label_rect.height(),
            label_rect.width(),
        )
        painter.drawText(rect, _ALIGN_CENTER, self.displayText())
        painter.restore()

        handle_pen = QtGui.QPen(handle, 1.4)
        handle_pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        painter.setPen(handle_pen)
        x = 9.0
        center_y = self.height() / 2.0
        y1, y2 = center_y - 9.0, center_y + 9.0
        painter.drawLine(QtCore.QPointF(x, y1), QtCore.QPointF(x, y2))
        painter.drawLine(QtCore.QPointF(x, y1), QtCore.QPointF(x - 2.5, y1 + 3))
        painter.drawLine(QtCore.QPointF(x, y1), QtCore.QPointF(x + 2.5, y1 + 3))
        painter.drawLine(QtCore.QPointF(x, y2), QtCore.QPointF(x - 2.5, y2 - 3))
        painter.drawLine(QtCore.QPointF(x, y2), QtCore.QPointF(x + 2.5, y2 - 3))
        for y in (center_y - 3.5, center_y, center_y + 3.5):
            painter.drawLine(QtCore.QPointF(13.5, y), QtCore.QPointF(16.5, y))


class _XAxisWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._plot = parent
        self._label = ""
        self._effective_label = ""
        self._xmin = 0.0
        self._xmax = 1.0
        self._display_scale = 1.0
        self._auto_time_units = False
        self.setFixedHeight(48)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding,
            QtWidgets.QSizePolicy.Fixed,
        )
        self.setCursor(_SIZE_HOR_CURSOR)
        self.setMouseTracking(True)
        self._tooltip_source = "Drag to zoom X axis; double-click to auto range"
        self._drag_start_pos = None
        self._drag_start_range = None
        self._hovered = False
        self._dragging = False
        self.retranslate()

    def retranslate(self):
        self.setToolTip(i18n.tr(self._tooltip_source))

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._dragging:
            self._hovered = False
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == _LEFT_BUTTON:
            self._drag_start_pos = _qt_event_pos(event)
            self._drag_start_range = getattr(self._plot, "_x_range", None)
            self._dragging = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start_pos is None or self._drag_start_range is None:
            super().mouseMoveEvent(event)
            return
        pos = _qt_event_pos(event)
        delta = float(pos.x() - self._drag_start_pos.x())
        factor = _axis_drag_zoom_factor(delta, max(1, self.width()))
        self._plot.setXRangeAround(self._drag_start_range, factor)
        event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_start_pos = None
        self._drag_start_range = None
        self._dragging = False
        self._hovered = self.rect().contains(_qt_event_pos(event))
        self.update()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == _LEFT_BUTTON:
            self._plot.enableAutoRange(axis="x")
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def setLabel(self, text, source=None):
        self._label = str(text)
        normalized = str(source or self._label).strip().lower()
        self._auto_time_units = normalized.startswith("time") and "(s)" in normalized
        self._update_display_unit()
        self.update()

    def setRange(self, xmin, xmax):
        self._xmin, self._xmax = _sanitize_plot_range(
            (xmin, xmax),
            fallback=(self._xmin, self._xmax),
        )
        self._update_display_unit()
        self.update()

    def _update_display_unit(self):
        if not self._auto_time_units:
            self._display_scale = 1.0
            self._effective_label = self._label
            return

        span = abs(self._xmax - self._xmin)
        if span < 120:
            unit = "s"
            scale = 1.0
        elif span < 7200:
            unit = "min"
            scale = 60.0
        elif span < 172800:
            unit = "h"
            scale = 3600.0
        else:
            unit = "days"
            scale = 86400.0

        self._display_scale = scale
        self._effective_label = i18n.tr("Time ({unit})", unit=unit)

    def _ticks(self):
        xmin = self._xmin / self._display_scale
        xmax = self._xmax / self._display_scale
        span = xmax - xmin
        if not math.isfinite(span) or span <= 0:
            return [self._xmin]
        raw_step = span / 5.0
        if not math.isfinite(raw_step) or raw_step <= 0:
            return [self._xmin, self._xmax]
        power = math.pow(10.0, math.floor(math.log10(raw_step)))
        step = power
        for factor in (1, 2, 5, 10):
            candidate = factor * power
            if raw_step <= candidate:
                step = candidate
                break
        first = math.ceil(xmin / step) * step
        values = []
        current = first
        while current <= xmax + step * 0.5 and len(values) < 8:
            values.append(current * self._display_scale)
            current += step
        return values or [self._xmin, self._xmax]

    def _format_tick(self, value):
        display_value = value / self._display_scale
        if not math.isfinite(display_value):
            return "--"
        if abs(display_value) < 1e-12:
            display_value = 0.0
        magnitude = abs(display_value)
        if magnitude >= 1e6 or (0 < magnitude < 1e-3):
            return f"{display_value:.3g}"
        if abs(display_value) >= 100:
            return f"{display_value:.0f}"
        if abs(display_value) >= 10:
            return f"{display_value:.1f}".rstrip("0").rstrip(".")
        return f"{display_value:.2f}".rstrip("0").rstrip(".")

    def handleRect(self):
        return QtCore.QRectF(
            max(0.0, float(self.width()) - 38.0),
            24.0,
            min(38.0, float(self.width())),
            24.0,
        )

    def labelRect(self):
        return QtCore.QRectF(
            44.0,
            27.0,
            max(0.0, float(self.width()) - 88.0),
            17.0,
        )

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(_ANTIALIASING, True)
        active = self._hovered or self._dragging
        accent = QtGui.QColor(34, 184, 200)
        handle = accent if active else QtGui.QColor(143, 162, 178, 150)
        if active:
            painter.fillRect(self.handleRect(), QtGui.QColor(34, 184, 200, 22))
        axis_pen = QtGui.QPen(accent if active else QtGui.QColor(210, 220, 230), 1.4 if active else 1)
        tick_pen = QtGui.QPen(QtGui.QColor(210, 220, 230, 170), 1)
        text_pen = QtGui.QColor(225, 230, 235)
        y0 = 2
        painter.setPen(axis_pen)
        painter.drawLine(0, y0, self.width(), y0)
        span = max(self._xmax - self._xmin, 1e-12)
        ticks = self._ticks()
        for index, value in enumerate(ticks):
            x = int((value - self._xmin) / span * self.width())
            painter.setPen(tick_pen)
            painter.drawLine(x, y0, x, y0 + 6)
            painter.setPen(text_pen)
            label = self._format_tick(value)
            if index == 0:
                text_rect = QtCore.QRectF(max(0, x), y0 + 7, 70, 14)
                alignment = _ALIGN_TOP
            elif index == len(ticks) - 1:
                text_rect = QtCore.QRectF(min(self.width() - 70, x - 70), y0 + 7, 70, 14)
                alignment = QtCore.Qt.AlignmentFlag.AlignRight | _ALIGN_TOP
            else:
                text_rect = QtCore.QRectF(x - 35, y0 + 7, 70, 14)
                alignment = _ALIGN_HCENTER | _ALIGN_TOP
            painter.drawText(text_rect, alignment, label)
        painter.setPen(text_pen)
        label_rect = self.labelRect()
        label = painter.fontMetrics().elidedText(
            self._effective_label,
            QtCore.Qt.TextElideMode.ElideRight,
            max(0, int(label_rect.width())),
        )
        painter.drawText(label_rect, _ALIGN_CENTER, label)
        handle_rect = self.handleRect()
        x1 = handle_rect.left() + 8.0
        x2 = handle_rect.right() - 8.0
        y = handle_rect.center().y()
        handle_pen = QtGui.QPen(handle, 1.4)
        handle_pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        painter.setPen(handle_pen)
        painter.drawLine(QtCore.QPointF(x1, y), QtCore.QPointF(x2, y))
        painter.drawLine(QtCore.QPointF(x1, y), QtCore.QPointF(x1 + 3, y - 2.5))
        painter.drawLine(QtCore.QPointF(x1, y), QtCore.QPointF(x1 + 3, y + 2.5))
        painter.drawLine(QtCore.QPointF(x2, y), QtCore.QPointF(x2 - 3, y - 2.5))
        painter.drawLine(QtCore.QPointF(x2, y), QtCore.QPointF(x2 - 3, y + 2.5))
        for x in (x1 + 7.0, x1 + 10.0, x1 + 13.0):
            painter.drawPoint(QtCore.QPointF(x, y - 5.0))


class PlotDataItem:
    def __init__(self, *args, **kwargs):
        pen = kwargs.get("pen", mkPen((200, 200, 200), width=1))
        self.pen = pen if isinstance(pen, Pen) else mkPen(pen)
        self.opts = {
            "antialias": kwargs.get("antialias", False),
            "skipFiniteCheck": kwargs.get("skipFiniteCheck", True),
            "clipToView": kwargs.get("clipToView", True),
            "autoDownsample": kwargs.get("autoDownsample", False),
            "downsampleMethod": kwargs.get("downsampleMethod", "peak"),
            "autoDownsampleFactor": kwargs.get("autoDownsampleFactor", 5.0),
            "downsample": kwargs.get("downsample", 1),
        }
        self._plot = None
        self._visual = None
        self._x = np.empty(0, dtype=float)
        self._y = np.empty(0, dtype=float)
        self._bounds_all = None
        self._display_cache_key = None
        self._display_cache = (self._x, self._y)
        self._data_version = 0

        if args:
            self.setData(*args)

    def attach(self, plot):
        if self._plot is plot and self._visual is not None:
            return
        self._plot = plot
        self._visual = scene.visuals.Line(
            pos=np.empty((0, 2), dtype=np.float32),
            color=self.pen.color,
            width=self.pen.width,
            parent=plot.view.scene,
            method="gl",
        )
        self._refresh_visual()

    def detach(self):
        if self._visual is not None:
            self._visual.parent = None
        self._plot = None
        self._visual = None

    def setClipToView(self, state):
        self.opts["clipToView"] = bool(state)

    def setSkipFiniteCheck(self, state):
        self.opts["skipFiniteCheck"] = bool(state)

    def setDownsampling(self, ds=None, auto=None, method="peak"):
        changed = False
        if ds is not None:
            changed = changed or self.opts.get("downsample") != ds
            self.opts["downsample"] = ds
        if auto is not None:
            changed = changed or self.opts.get("autoDownsample") != bool(auto)
            self.opts["autoDownsample"] = bool(auto)
        if method is not None:
            changed = changed or self.opts.get("downsampleMethod") != method
            self.opts["downsampleMethod"] = method
        if not changed:
            return
        self._invalidate_display_cache()
        if self._plot is None:
            self._refresh_visual()
        else:
            self._plot._mark_data_dirty()

    def setData(self, *args, **kwargs):
        if len(args) >= 2:
            x, y = args[0], args[1]
        elif len(args) == 1:
            y = args[0]
            x = np.arange(len(y), dtype=float)
        else:
            x = kwargs.get("x", [])
            y = kwargs.get("y", [])

        self._x = np.asarray(x, dtype=float)
        self._y = np.asarray(y, dtype=float)
        if self._x.size != self._y.size:
            size = min(self._x.size, self._y.size)
            self._x = self._x[:size]
            self._y = self._y[:size]
        self._update_bounds_cache()
        self._invalidate_display_cache()
        self._data_version += 1
        if self._plot is not None:
            self._plot._mark_data_dirty()
        else:
            self._refresh_visual()

    def _update_bounds_cache(self):
        if self._x.size == 0 or self._y.size == 0:
            self._bounds_all = None
            return
        self._bounds_all = (
            float(np.nanmin(self._x)),
            float(np.nanmax(self._x)),
            float(np.nanmin(self._y)),
            float(np.nanmax(self._y)),
        )

    def _invalidate_display_cache(self):
        self._display_cache_key = None

    def _display_data(self):
        if self._plot is None or not self.opts.get("autoDownsample", False):
            return self._x, self._y
        target = int(
            max(1.0, float(self.opts.get("autoDownsampleFactor", 5.0)))
            * max(1, self._plot.width())
        )
        key = (
            self._x.size,
            self._y.size,
            self._data_version,
            target,
            self.opts.get("downsampleMethod", "peak"),
        )
        if self._display_cache_key == key:
            return self._display_cache

        self._display_cache = _peak_downsample(self._x, self._y, target)
        self._display_cache_key = key
        return self._display_cache

    def _refresh_visual(self):
        if self._visual is None:
            return
        x, y = self._display_data()
        if x.size == 0 or y.size == 0:
            self._visual.visible = False
            self._visual.set_data(pos=np.empty((0, 2), dtype=np.float32))
            return
        pos = np.column_stack((x, y)).astype(np.float32, copy=False)
        self._visual.visible = True
        self._visual.set_data(pos=pos, color=self.pen.color, width=self.pen.width)

    def bounds(self, x_range=None):
        if self._bounds_all is None:
            return None
        if x_range is None:
            return self._bounds_all
        x = self._x
        y = self._y
        xmin, xmax = x_range
        mask = (x >= xmin) & (x <= xmax)
        if np.any(mask):
            y = y[mask]
        else:
            return self._bounds_all
        return (
            self._bounds_all[0],
            self._bounds_all[1],
            float(np.nanmin(y)),
            float(np.nanmax(y)),
        )


class InfiniteLine:
    def __init__(self, pos=0.0, angle=90):
        self._x = float(pos)
        self._plot = None
        self._visual = None
        self._name = ""
        self._pen = mkPen((255, 241, 157), width=1.0)
        self.sigDragged = _Signal()

    def attach(self, plot):
        self._plot = plot
        self._visual = scene.visuals.Line(
            pos=np.empty((0, 2), dtype=np.float32),
            color=self._pen.color,
            width=self._pen.width,
            parent=plot.view.scene,
            method="gl",
        )
        self.update_range()

    def detach(self):
        if self._visual is not None:
            self._visual.parent = None
        self._plot = None
        self._visual = None

    def setMovable(self, state):
        return None

    def setPen(self, pen):
        self._pen = pen if isinstance(pen, Pen) else mkPen(pen)
        self.update_range()

    def setHoverPen(self, pen):
        return None

    def setName(self, name):
        self._name = str(name)

    def value(self):
        return self._x

    def update_range(self):
        if self._visual is None or self._plot is None:
            return
        ymin, ymax = self._plot.current_y_range()
        pos = np.array([[self._x, ymin], [self._x, ymax]], dtype=np.float32)
        self._visual.set_data(pos=pos, color=self._pen.color, width=self._pen.width)


class PlotWidget(QtWidgets.QFrame):
    axisAutoRangeChanged = QtCore.pyqtSignal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setMouseTracking(True)
        self._items = []
        self._mouse_move_callbacks = []
        self._mouse_click_callbacks = []
        self._x_range = (0.0, 1.0)
        self._y_range = (0.0, 1.0)
        self._auto_range = True
        self._auto_x_range = True
        self._auto_y_range = True
        self._last_auto_states = {"x": True, "y": True}
        self._manual_x_range = False
        self._programmatic_x_range = False
        self._programmatic_y_range = False
        self._user_view_active = False
        self._applying_camera = False
        self._data_dirty = False
        self._layout_ready = False
        self._label_sources = {}
        self._shutdown_complete = False

        self.canvas = scene.SceneCanvas(
            keys=None,
            show=False,
            bgcolor=(25 / 255.0, 35 / 255.0, 45 / 255.0, 1.0),
        )
        self.canvas.native.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding,
            QtWidgets.QSizePolicy.Expanding,
        )
        self.canvas.native.installEventFilter(self)
        self.view = self.canvas.central_widget.add_view(camera="panzoom")
        self.view.camera.rect = (0, 0, 1, 1)
        self.grid_lines = scene.visuals.GridLines(
            color=(1, 1, 1, 0.08),
            parent=self.view.scene,
        )

        self._y_label = _RotatedLabel("", self)
        self._x_axis = _XAxisWidget(self)
        self._plot_column = QtWidgets.QVBoxLayout()
        self._plot_column.setContentsMargins(0, 0, 0, 0)
        self._plot_column.setSpacing(0)
        self._plot_column.addWidget(self.canvas.native, 1)
        self._plot_column.addWidget(self._x_axis, 0)

        self.plotItem = _PlotItemAdapter(self)
        self.canvas.events.mouse_move.connect(self._on_mouse_move)
        self.canvas.events.mouse_press.connect(self._on_mouse_press)
        self.canvas.events.mouse_wheel.connect(self._on_user_view_event)
        self.canvas.events.mouse_release.connect(self._on_user_view_event)
        self.canvas.events.resize.connect(lambda event: self._handle_resize())
        self.view.camera.events.transform_change.connect(
            lambda event: self._camera_changed()
        )

        if self.layout() is not None:
            self._ensure_layout()
        else:
            QtCore.QTimer.singleShot(0, self._ensure_layout)

    def _ensure_layout(self):
        if self._layout_ready:
            return
        root = self.layout()
        if root is None:
            root = QtWidgets.QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(2)
        root.addWidget(self._y_label)
        root.addLayout(self._plot_column, 1)
        self._layout_ready = True

    def _on_mouse_move(self, event):
        if getattr(event, "is_dragging", False):
            self._mark_user_view_active()
        for callback in list(self._mouse_move_callbacks):
            callback(event)

    def _on_mouse_press(self, event):
        if getattr(event, "button", None) != 1:
            return
        for callback in list(self._mouse_click_callbacks):
            callback(event)

    def _on_user_view_event(self, event):
        self._mark_user_view_active()
        QtCore.QTimer.singleShot(0, self._sync_ranges_from_camera)

    def _sync_auto_flags(self):
        self._auto_range = bool(self._auto_x_range and self._auto_y_range)
        self._manual_x_range = not bool(self._auto_x_range)
        states = {
            "x": bool(self._auto_x_range),
            "y": bool(self._auto_y_range),
        }
        previous = getattr(self, "_last_auto_states", {})
        for axis, enabled in states.items():
            if previous.get(axis) != enabled:
                self.axisAutoRangeChanged.emit(axis, enabled)
        self._last_auto_states = states

    def _mark_user_view_active(self, axis=None):
        self._user_view_active = True
        if axis == "x":
            self._auto_x_range = False
            self._programmatic_x_range = False
        elif axis == "y":
            self._auto_y_range = False
            self._programmatic_y_range = False
        else:
            self._auto_x_range = False
            self._auto_y_range = False
            self._programmatic_x_range = False
            self._programmatic_y_range = False
        self._sync_auto_flags()

    def connectMouseMoved(self, callback):
        self._mouse_move_callbacks.append(callback)

    def connectMouseClicked(self, callback):
        self._mouse_click_callbacks.append(callback)

    def mapEventToView(self, event):
        pos = getattr(event, "pos", event)
        if hasattr(pos, "x") and hasattr(pos, "y"):
            pos = (pos.x(), pos.y())
        rect = self.view.camera.rect
        width = max(1, self.canvas.size[0])
        height = max(1, self.canvas.size[1])
        return _Point(
            rect.left + rect.width * float(pos[0]) / width,
            rect.top + rect.height * (1.0 - float(pos[1]) / height),
        )

    def eventFilter(self, source, event):
        if source is self.canvas.native and event.type() == _WHEEL_EVENT:
            modifiers = event.modifiers()
            axis = None
            if modifiers & _SHIFT_MODIFIER:
                axis = "x"
            elif modifiers & _ALT_MODIFIER:
                axis = "y"
            delta = event.angleDelta().y()
            if delta == 0:
                delta = event.pixelDelta().y()
            if delta != 0:
                exponent = -float(delta) / 120.0 * 0.18
                exponent = min(max(exponent, math.log(0.05)), math.log(20.0))
                factor = math.exp(exponent)
                pos = event.position() if hasattr(event, "position") else event.pos()
                center_point = self.mapEventToView((pos.x(), pos.y()))
                axes = (axis,) if axis is not None else ("x", "y")
                for target_axis in axes:
                    center = center_point.x() if target_axis == "x" else center_point.y()
                    self.zoomAxis(target_axis, factor, center=center)
                event.accept()
                return True
        return super().eventFilter(source, event)

    def setXRange(self, xmin, xmax, padding=0, manual=True):
        self._x_range = _sanitize_plot_range(
            (xmin, xmax),
            fallback=self._x_range,
        )
        if manual:
            self._auto_x_range = False
            self._programmatic_x_range = False
        else:
            self._programmatic_x_range = True
        self._sync_auto_flags()
        self._apply_camera_rect()

    def setYRange(self, ymin, ymax, padding=0, manual=True):
        self._y_range = _sanitize_plot_range(
            (ymin, ymax),
            fallback=self._y_range,
        )
        if manual:
            self._auto_y_range = False
            self._programmatic_y_range = False
        else:
            self._programmatic_y_range = True
        self._sync_auto_flags()
        self._apply_camera_rect()

    def setXRangeAround(self, start_range, factor, center=None):
        xmin, xmax = self._scaled_range(start_range, factor, center)
        self.setXRange(xmin, xmax, padding=0)

    def setYRangeAround(self, start_range, factor, center=None):
        ymin, ymax = self._scaled_range(start_range, factor, center)
        self.setYRange(ymin, ymax, padding=0)

    def zoomAxis(self, axis, factor, center=None):
        axis = str(axis).lower()
        if axis == "x":
            self.setXRangeAround(self._x_range, factor, center=center)
        elif axis == "y":
            self.setYRangeAround(self._y_range, factor, center=center)

    def _scaled_range(self, value_range, factor, center=None):
        vmin, vmax = _sanitize_plot_range(value_range)
        try:
            factor = float(factor)
        except (TypeError, ValueError, OverflowError):
            factor = 1.0
        if not math.isfinite(factor):
            factor = 1.0
        factor = min(max(factor, 0.05), 20.0)
        if center is None:
            center = (vmin + vmax) / 2.0
        try:
            center = float(center)
        except (TypeError, ValueError, OverflowError):
            center = (vmin + vmax) / 2.0
        if not math.isfinite(center):
            center = (vmin + vmax) / 2.0
        center = min(max(center, vmin), vmax)
        return _sanitize_plot_range(
            (
                center - (center - vmin) * factor,
                center + (vmax - center) * factor,
            ),
            fallback=(vmin, vmax),
        )

    def setAutoRange(self, x=None, y=None):
        if x is not None:
            self._auto_x_range = bool(x)
            self._programmatic_x_range = False
        if y is not None:
            self._auto_y_range = bool(y)
            self._programmatic_y_range = False
        self._user_view_active = False
        self._sync_auto_flags()
        self._mark_data_dirty()

    def isAxisAuto(self, axis):
        axis = str(axis).lower()
        if axis == "x":
            return bool(self._auto_x_range)
        if axis == "y":
            return bool(self._auto_y_range)
        return bool(self._auto_x_range and self._auto_y_range)

    def setLimits(self, *args, **kwargs):
        return None

    def setLabel(self, axis, text, **kwargs):
        source = i18n.source_text(text)
        self._label_sources[str(axis)] = source
        text = i18n.tr(source)
        if axis == "bottom":
            self._x_axis.setLabel(text, source=source)
        elif axis == "left":
            self._y_label.setText(text)

    def retranslate(self):
        for axis, source in self._label_sources.items():
            text = i18n.tr(source)
            if axis == "bottom":
                self._x_axis.setLabel(text, source=source)
            elif axis == "left":
                self._y_label.setText(text)

    def addItem(self, item):
        if item in self._items:
            return
        self._items.append(item)
        if hasattr(item, "attach"):
            item.attach(self)
        self._mark_data_dirty()

    def removeItem(self, item):
        if item in self._items:
            self._items.remove(item)
        if hasattr(item, "detach"):
            item.detach()
        self._mark_data_dirty()

    def listDataItems(self):
        return [item for item in self._items if isinstance(item, PlotDataItem)]

    def plot(self, *args, **kwargs):
        clear = kwargs.pop("clear", False)
        if clear:
            for item in list(self._items):
                self.removeItem(item)
        item = PlotDataItem(*args, **kwargs)
        self.addItem(item)
        return item

    def enableAutoRange(self, axis=None):
        if axis is None:
            self._auto_x_range = True
            self._auto_y_range = True
            self._programmatic_x_range = False
            self._programmatic_y_range = False
        elif str(axis).lower() == "x":
            self._auto_x_range = True
            self._programmatic_x_range = False
        elif str(axis).lower() == "y":
            self._auto_y_range = True
            self._programmatic_y_range = False
        self._user_view_active = False
        self._sync_auto_flags()
        self._mark_data_dirty()

    def update(self):
        if self._data_dirty:
            self._data_dirty = False
            self._data_changed()
            return
        self._refresh_items()

    def current_y_range(self):
        return self._y_range

    def current_x_range(self):
        return self._x_range

    def axisWidget(self, axis):
        axis = str(axis).lower()
        if axis == "x":
            return self._x_axis
        if axis == "y":
            return self._y_label
        raise ValueError(f"Unsupported plot axis: {axis}")

    def shutdown(self):
        """Release native VisPy/OpenGL resources before Qt tears down the window."""
        if self._shutdown_complete:
            return
        self._shutdown_complete = True
        try:
            self.canvas.native.removeEventFilter(self)
        except (AttributeError, RuntimeError):
            pass
        for item in tuple(self._items):
            if hasattr(item, "detach"):
                item.detach()
        try:
            self.grid_lines.parent = None
        except (AttributeError, RuntimeError):
            pass
        try:
            self.canvas.close()
        except (AttributeError, RuntimeError):
            logger.opt(exception=True).debug("Could not close VisPy plot canvas cleanly.")

    def closeEvent(self, event):
        self.shutdown()
        super().closeEvent(event)

    def viewState(self):
        return {
            "x_range": tuple(self._x_range),
            "y_range": tuple(self._y_range),
            "auto_x": bool(self._auto_x_range),
            "auto_y": bool(self._auto_y_range),
        }

    def restoreViewState(self, state):
        if not isinstance(state, dict):
            raise TypeError("Plot view state must be a dictionary")
        x_range = tuple(state["x_range"])
        y_range = tuple(state["y_range"])
        if len(x_range) != 2 or len(y_range) != 2:
            raise ValueError("Plot view ranges must contain two values")
        self._x_range = _sanitize_plot_range(x_range, fallback=self._x_range)
        self._y_range = _sanitize_plot_range(y_range, fallback=self._y_range)
        self._auto_x_range = bool(state.get("auto_x", True))
        self._auto_y_range = bool(state.get("auto_y", True))
        self._programmatic_x_range = False
        self._programmatic_y_range = False
        self._user_view_active = False
        self._sync_auto_flags()
        self._apply_camera_rect()

    def _mark_data_dirty(self):
        self._data_dirty = True

    def _refresh_items(self):
        for item in self._items:
            if hasattr(item, "_refresh_visual"):
                item._refresh_visual()
            if hasattr(item, "update_range"):
                item.update_range()
        self.canvas.update()

    def _data_changed(self):
        if self._user_view_active:
            self._sync_ranges_from_camera()

        if not self._auto_x_range and not self._auto_y_range:
            self._programmatic_x_range = False
            self._programmatic_y_range = False
            self._refresh_items()
            return

        data_items = self.listDataItems()
        all_bounds = []
        for item in data_items:
            bounds_value = item.bounds(None)
            if bounds_value is not None:
                all_bounds.append(bounds_value)
        if not all_bounds:
            self._programmatic_x_range = False
            self._programmatic_y_range = False
            self._apply_camera_rect()
            return

        if self._auto_x_range and not self._programmatic_x_range:
            xmin = min(bound[0] for bound in all_bounds)
            xmax = max(bound[1] for bound in all_bounds)
            if xmax <= xmin:
                xmax = xmin + 1.0
            self._x_range = _sanitize_plot_range(
                (xmin, xmax),
                fallback=self._x_range,
            )

        if self._auto_y_range and not self._programmatic_y_range:
            visible_bounds = []
            for item in data_items:
                bounds_value = item.bounds(self._x_range)
                if bounds_value is not None:
                    visible_bounds.append(bounds_value)
            bounds = visible_bounds or all_bounds
            ymin = min(bound[2] for bound in bounds)
            ymax = max(bound[3] for bound in bounds)
            if ymax <= ymin:
                pad = max(abs(ymax), 1.0) * 0.05
                ymin -= pad
                ymax += pad
            else:
                pad = (ymax - ymin) * 0.05
                ymin -= pad
                ymax += pad
            self._y_range = _sanitize_plot_range(
                (ymin, ymax),
                fallback=self._y_range,
            )
        self._programmatic_x_range = False
        self._programmatic_y_range = False
        self._apply_camera_rect()

    def _apply_camera_rect(self):
        xmin, xmax = self._x_range
        ymin, ymax = self._y_range
        self._applying_camera = True
        self.view.camera.rect = (
            xmin,
            ymin,
            max(xmax - xmin, _MIN_PLOT_SPAN),
            max(ymax - ymin, _MIN_PLOT_SPAN),
        )
        self._applying_camera = False
        self._x_axis.setRange(xmin, xmax)
        self._refresh_items()

    def _sync_ranges_from_camera(self):
        rect = self.view.camera.rect
        raw_x_range = (float(rect.left), float(rect.right))
        raw_y_range = (float(rect.bottom), float(rect.top))
        self._x_range = _sanitize_plot_range(raw_x_range, fallback=self._x_range)
        self._y_range = _sanitize_plot_range(raw_y_range, fallback=self._y_range)
        if self._x_range != raw_x_range or self._y_range != raw_y_range:
            self._apply_camera_rect()
        else:
            self._x_axis.setRange(*self._x_range)

    def _camera_changed(self):
        if self._applying_camera:
            return
        if self._user_view_active:
            self._sync_ranges_from_camera()

    def _handle_resize(self):
        for item in self._items:
            if hasattr(item, "_refresh_visual"):
                item._invalidate_display_cache()
                item._refresh_visual()
        self._x_axis.setRange(*self._x_range)
