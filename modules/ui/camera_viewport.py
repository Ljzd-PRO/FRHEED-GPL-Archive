"""Single-pass camera image and source-coordinate ROI viewport."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping

from PyQt6 import QtCore, QtGui, QtWidgets

from .. import i18n
from .theme import TOKENS


@dataclass(frozen=True)
class RoiOverlay:
    id: str
    color: tuple[int, int, int]
    source_rect: QtCore.QRectF | QtCore.QRect | None
    active: bool = False
    visible: bool = True


class CameraViewport(QtWidgets.QWidget):
    roiCreated = QtCore.pyqtSignal(str, QtCore.QRectF)
    roiChanged = QtCore.pyqtSignal(str, QtCore.QRectF)
    roiSelected = QtCore.pyqtSignal(str)
    roiDeleteRequested = QtCore.pyqtSignal(str)
    cycleColorRequested = QtCore.pyqtSignal()
    roiEditBlocked = QtCore.pyqtSignal(str)
    autoScaleChanged = QtCore.pyqtSignal(bool)
    viewTransformChanged = QtCore.pyqtSignal()
    interactionModeChanged = QtCore.pyqtSignal(str)

    MIN_VIEW_SCALE = 0.02
    MAX_VIEW_SCALE = 16.0
    WHEEL_ZOOM_FACTOR = 1.15

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("cameraViewport")
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Camera preview and ROI editor")
        i18n.set_tooltip(
            self,
            "Camera view and ROI controls: wheel over the image to zoom at the pointer. Enable Pan Image to drag the enlarged image. Disable it to draw or edit ROI boxes.",
        )
        self.setMinimumSize(160, 120)
        self.setAutoFillBackground(False)

        self._image = QtGui.QImage()
        self._source_shape: tuple[int, int] | None = None
        self._frame_id = -1
        self._rois: dict[str, RoiOverlay] = {}
        self._active_roi = "red"
        self._rois_visible = True
        self._interaction_mode = "roi_draw"
        self._auto_scale = True
        self._view_scale: float | None = None
        self._view_offset = QtCore.QPointF()
        self._roi_edit_locked = False
        self._operation: str | None = None
        self._operation_roi: str | None = None
        self._operation_edges: tuple[str, ...] = ()
        self._press_source = QtCore.QPointF()
        self._original_rect = QtCore.QRectF()
        self._draft_rect: QtCore.QRectF | None = None
        self._pan_press_view = QtCore.QPointF()
        self._pan_original_offset = QtCore.QPointF()
        self._zoom_badge_text = ""
        self._zoom_badge_timer = QtCore.QTimer(self)
        self._zoom_badge_timer.setSingleShot(True)
        self._zoom_badge_timer.setInterval(900)
        self._zoom_badge_timer.timeout.connect(self._clear_zoom_badge)
        self._stream_button: QtWidgets.QWidget | None = None

    def set_frame(self, image: QtGui.QImage, source_shape=None, frame_id: int = -1) -> None:
        self._image = image
        self._frame_id = int(frame_id)
        if source_shape is not None:
            self.set_source_shape(source_shape)
        self.update()

    def setPixmap(self, pixmap: QtGui.QPixmap) -> None:
        self.set_frame(pixmap.toImage(), self._source_shape, self._frame_id)

    def clear_frame(self) -> None:
        self._image = QtGui.QImage()
        self.update()

    def set_source_shape(self, source_shape) -> None:
        try:
            height, width = int(source_shape[0]), int(source_shape[1])
        except (TypeError, ValueError, IndexError):
            return
        if height <= 0 or width <= 0:
            return
        shape = (height, width)
        if shape == self._source_shape:
            return
        self._source_shape = shape
        self._view_scale = None
        self._view_offset = QtCore.QPointF()
        was_auto = self._auto_scale
        self._auto_scale = True
        if not was_auto:
            self.autoScaleChanged.emit(True)
        self.viewTransformChanged.emit()
        self.update()

    def set_rois(self, rois: Mapping[str, RoiOverlay | Mapping]) -> None:
        converted = {}
        for roi_id, value in rois.items():
            if isinstance(value, RoiOverlay):
                overlay = value
            else:
                overlay = RoiOverlay(
                    id=str(roi_id),
                    color=tuple(value.get("color", (255, 255, 255))),
                    source_rect=value.get("source_rect"),
                    active=bool(value.get("active", roi_id == self._active_roi)),
                    visible=bool(value.get("visible", True)),
                )
            converted[str(roi_id)] = overlay
        self._rois = converted
        self.update()

    def set_active_roi(self, roi_id: str) -> None:
        self._active_roi = str(roi_id)
        self.update()

    def set_roi_mode(self, mode: str) -> None:
        if mode not in {"draw", "move"}:
            raise ValueError(f"Unsupported ROI mode: {mode}")
        self.set_interaction_mode(f"roi_{mode}")

    def set_interaction_mode(self, mode: str) -> None:
        if mode not in {"roi_draw", "roi_move", "pan"}:
            raise ValueError(f"Unsupported viewport interaction mode: {mode}")
        if self._interaction_mode == mode:
            self._update_idle_cursor()
            return
        self._interaction_mode = mode
        self._operation = None
        self._operation_roi = None
        self._operation_edges = ()
        self._draft_rect = None
        self._update_idle_cursor()
        self.interactionModeChanged.emit(mode)
        self.update()

    def interaction_mode(self) -> str:
        return self._interaction_mode

    def set_auto_scale(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled:
            changed = not self._auto_scale
            self._auto_scale = True
            self._view_scale = None
            self._view_offset = QtCore.QPointF()
            if changed:
                self.autoScaleChanged.emit(True)
            self.viewTransformChanged.emit()
            self.update()
            return
        if not self._auto_scale:
            return
        content = self.content_rect()
        self._auto_scale = False
        if self._source_shape is not None:
            source_h, source_w = self._source_shape
            self._view_scale = content.width() / max(float(source_w), 1.0)
            self._view_offset = QtCore.QPointF(content.topLeft())
            self._clamp_view_offset()
        self.autoScaleChanged.emit(False)
        self.viewTransformChanged.emit()
        self.update()

    def is_auto_scale(self) -> bool:
        return self._auto_scale

    def reset_view(self) -> None:
        self.set_auto_scale(True)

    def view_scale(self) -> float:
        if self._source_shape is None:
            return 1.0
        if self._auto_scale or self._view_scale is None:
            return self._fit_scale()
        return self._view_scale

    def view_state(self) -> dict:
        return {
            "auto_scale": self._auto_scale,
            "scale": self.view_scale(),
            "offset": (self._view_offset.x(), self._view_offset.y()),
            "interaction_mode": self._interaction_mode,
        }

    def restore_view_state(self, state: Mapping) -> None:
        if bool(state.get("auto_scale", True)):
            self.set_auto_scale(True)
        else:
            try:
                scale = float(state["scale"])
                offset_x, offset_y = state["offset"]
            except (KeyError, TypeError, ValueError):
                self.set_auto_scale(True)
            else:
                self._auto_scale = False
                self._view_scale = self._bounded_scale(scale)
                self._view_offset = QtCore.QPointF(float(offset_x), float(offset_y))
                self._clamp_view_offset()
                self.autoScaleChanged.emit(False)
                self.viewTransformChanged.emit()
                self.update()
        mode = state.get("interaction_mode")
        if mode in {"roi_draw", "roi_move", "pan"}:
            self.set_interaction_mode(mode)

    def render_target_size(self) -> tuple[int, int] | None:
        if self._source_shape is None:
            return None
        source_h, source_w = self._source_shape
        render_scale = min(1.0, self.view_scale() * max(self.devicePixelRatioF(), 1.0))
        return (
            max(1, min(source_w, int(round(source_w * render_scale)))),
            max(1, min(source_h, int(round(source_h * render_scale)))),
        )

    def _fit_scale(self, size: QtCore.QSizeF | QtCore.QSize | None = None) -> float:
        if self._source_shape is None:
            return 1.0
        source_h, source_w = self._source_shape
        size = size or self.size()
        width, height = max(float(size.width()), 1.0), max(float(size.height()), 1.0)
        return min(width / source_w, height / source_h)

    def _bounded_scale(self, value: float) -> float:
        fit_scale = self._fit_scale()
        minimum = min(self.MIN_VIEW_SCALE, fit_scale)
        maximum = max(self.MAX_VIEW_SCALE, fit_scale)
        if not math.isfinite(value):
            return fit_scale
        return min(max(float(value), minimum), maximum)

    def _clamp_view_offset(self) -> None:
        if self._source_shape is None or self._view_scale is None:
            return
        source_h, source_w = self._source_shape
        image_w = source_w * self._view_scale
        image_h = source_h * self._view_scale
        bounds = QtCore.QRectF(self.rect())
        if image_w <= bounds.width():
            x = bounds.left() + (bounds.width() - image_w) / 2.0
        else:
            x = min(max(self._view_offset.x(), bounds.right() - image_w), bounds.left())
        if image_h <= bounds.height():
            y = bounds.top() + (bounds.height() - image_h) / 2.0
        else:
            y = min(max(self._view_offset.y(), bounds.bottom() - image_h), bounds.top())
        self._view_offset = QtCore.QPointF(x, y)

    def zoom_at(self, view_position: QtCore.QPointF, factor: float) -> bool:
        if self._source_shape is None or not math.isfinite(factor) or factor <= 0:
            return False
        position = QtCore.QPointF(view_position)
        old_content = self.content_rect()
        if old_content.isEmpty() or not old_content.contains(position):
            return False
        old_scale = self.view_scale()
        source_anchor = QtCore.QPointF(
            (position.x() - old_content.left()) / old_scale,
            (position.y() - old_content.top()) / old_scale,
        )
        new_scale = self._bounded_scale(old_scale * factor)
        if math.isclose(new_scale, old_scale, rel_tol=1e-12, abs_tol=1e-12):
            return False
        was_auto = self._auto_scale
        self._auto_scale = False
        self._view_scale = new_scale
        self._view_offset = QtCore.QPointF(
            position.x() - source_anchor.x() * new_scale,
            position.y() - source_anchor.y() * new_scale,
        )
        self._clamp_view_offset()
        if was_auto:
            self.autoScaleChanged.emit(False)
        self._show_zoom_badge()
        self.viewTransformChanged.emit()
        self.update()
        return True

    def pan_by(self, delta: QtCore.QPointF) -> bool:
        if self._source_shape is None:
            return False
        if self._auto_scale:
            self.set_auto_scale(False)
        previous = QtCore.QPointF(self._view_offset)
        self._view_offset += QtCore.QPointF(delta)
        self._clamp_view_offset()
        changed = self._view_offset != previous
        if changed:
            self.viewTransformChanged.emit()
            self.update()
        return changed

    def _show_zoom_badge(self) -> None:
        self._zoom_badge_text = f"{self.view_scale() * 100:.0f}%"
        self._zoom_badge_timer.start()

    def _clear_zoom_badge(self) -> None:
        self._zoom_badge_text = ""
        self.update()

    def _update_idle_cursor(self) -> None:
        if self._interaction_mode == "pan":
            cursor = QtCore.Qt.CursorShape.OpenHandCursor
        elif self._roi_edit_locked:
            cursor = QtCore.Qt.CursorShape.ForbiddenCursor
        else:
            cursor = QtCore.Qt.CursorShape.ArrowCursor
        self.setCursor(cursor)

    def set_roi_edit_locked(self, locked: bool) -> None:
        locked = bool(locked)
        if self._roi_edit_locked == locked:
            return
        self._roi_edit_locked = locked
        self._operation = None
        self._operation_roi = None
        self._operation_edges = ()
        self._draft_rect = None
        self._update_idle_cursor()
        self.update()

    def is_roi_edit_locked(self) -> bool:
        return self._roi_edit_locked

    def _reject_roi_edit(self, operation: str, event) -> None:
        self._operation = None
        self._operation_roi = None
        self._operation_edges = ()
        self._draft_rect = None
        self.setCursor(QtCore.Qt.CursorShape.ForbiddenCursor)
        self.roiEditBlocked.emit(operation)
        self.update()
        event.accept()

    def set_rois_visible(self, visible: bool) -> None:
        self._rois_visible = bool(visible)
        self.update()

    def set_stream_button(self, button: QtWidgets.QWidget) -> None:
        self._stream_button = button
        button.setParent(self)
        button.show()
        self.position_overlay_button()

    def position_overlay_button(self) -> None:
        if self._stream_button is None:
            return
        margin = 10
        self._stream_button.adjustSize()
        size = self._stream_button.sizeHint()
        width = max(88, size.width())
        height = max(32, size.height())
        self._stream_button.setFixedSize(width, height)
        self._stream_button.move(margin, max(margin, self.height() - height - margin))
        self._stream_button.raise_()

    def content_rect(self) -> QtCore.QRectF:
        bounds = QtCore.QRectF(self.rect())
        if self._source_shape is None:
            return bounds
        source_h, source_w = self._source_shape
        if source_h <= 0 or source_w <= 0 or bounds.isEmpty():
            return bounds
        if not self._auto_scale and self._view_scale is not None:
            self._clamp_view_offset()
            return QtCore.QRectF(
                self._view_offset.x(),
                self._view_offset.y(),
                source_w * self._view_scale,
                source_h * self._view_scale,
            )
        scale = self._fit_scale()
        width, height = source_w * scale, source_h * scale
        return QtCore.QRectF(
            bounds.left() + (bounds.width() - width) / 2,
            bounds.top() + (bounds.height() - height) / 2,
            width,
            height,
        )

    def source_to_view(self, value):
        if self._source_shape is None:
            return QtCore.QPointF(value) if not isinstance(value, (QtCore.QRect, QtCore.QRectF)) else QtCore.QRectF(value)
        source_h, source_w = self._source_shape
        content = self.content_rect()
        sx, sy = content.width() / source_w, content.height() / source_h
        if isinstance(value, (QtCore.QRect, QtCore.QRectF)):
            rect = QtCore.QRectF(value)
            return QtCore.QRectF(
                content.left() + rect.left() * sx,
                content.top() + rect.top() * sy,
                rect.width() * sx,
                rect.height() * sy,
            )
        point = QtCore.QPointF(value)
        return QtCore.QPointF(content.left() + point.x() * sx, content.top() + point.y() * sy)

    def view_to_source(self, value):
        if self._source_shape is None:
            return QtCore.QPointF(value) if not isinstance(value, (QtCore.QRect, QtCore.QRectF)) else QtCore.QRectF(value)
        source_h, source_w = self._source_shape
        content = self.content_rect()
        sx, sy = source_w / max(content.width(), 1.0), source_h / max(content.height(), 1.0)
        if isinstance(value, (QtCore.QRect, QtCore.QRectF)):
            rect = QtCore.QRectF(value)
            result = QtCore.QRectF(
                (rect.left() - content.left()) * sx,
                (rect.top() - content.top()) * sy,
                rect.width() * sx,
                rect.height() * sy,
            )
            return self._clamp_source_rect(result)
        point = QtCore.QPointF(value)
        return QtCore.QPointF(
            min(max((point.x() - content.left()) * sx, 0.0), float(source_w)),
            min(max((point.y() - content.top()) * sy, 0.0), float(source_h)),
        )

    def _clamp_source_rect(self, rect: QtCore.QRectF) -> QtCore.QRectF:
        rect = QtCore.QRectF(rect).normalized()
        if self._source_shape is None:
            return rect
        source_h, source_w = self._source_shape
        left = min(max(rect.left(), 0.0), float(source_w))
        right = min(max(rect.right(), 0.0), float(source_w))
        top = min(max(rect.top(), 0.0), float(source_h))
        bottom = min(max(rect.bottom(), 0.0), float(source_h))
        return QtCore.QRectF(QtCore.QPointF(left, top), QtCore.QPointF(right, bottom)).normalized()

    def paintEvent(self, event) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, False)
        painter.fillRect(self.rect(), QtGui.QColor(TOKENS.background))
        content = self.content_rect()
        if not self._image.isNull():
            painter.drawImage(content, self._image)
        else:
            painter.setPen(QtGui.QColor(TOKENS.muted))
            painter.drawText(content, QtCore.Qt.AlignmentFlag.AlignCenter, "No camera frame")

        if self._rois_visible:
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
            for roi_id, overlay in self._rois.items():
                source_rect = self._draft_rect if roi_id == self._operation_roi and self._draft_rect is not None else overlay.source_rect
                if not overlay.visible or source_rect is None:
                    continue
                view_rect = self.source_to_view(source_rect)
                active = roi_id == self._active_roi or overlay.active
                pen = QtGui.QPen(QtGui.QColor(*overlay.color), 2.0 if active else 1.2)
                painter.setPen(pen)
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(view_rect, 2, 2)
                if active:
                    painter.setBrush(QtGui.QColor(*overlay.color))
                    for point in (view_rect.topLeft(), view_rect.topRight(), view_rect.bottomLeft(), view_rect.bottomRight()):
                        painter.drawRect(QtCore.QRectF(point.x() - 3, point.y() - 3, 6, 6))
        if self._zoom_badge_text:
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
            metrics = painter.fontMetrics()
            width = metrics.horizontalAdvance(self._zoom_badge_text) + 18
            height = metrics.height() + 10
            badge = QtCore.QRectF(self.width() - width - 12, 12, width, height)
            painter.setPen(QtGui.QPen(QtGui.QColor(TOKENS.border), 1))
            painter.setBrush(QtGui.QColor(TOKENS.elevated))
            painter.drawRoundedRect(badge, 6, 6)
            painter.setPen(QtGui.QColor(TOKENS.text))
            painter.drawText(badge, QtCore.Qt.AlignmentFlag.AlignCenter, self._zoom_badge_text)
        painter.end()

    def _overlay_rect(self, roi_id: str) -> QtCore.QRectF | None:
        overlay = self._rois.get(roi_id)
        if overlay is None or overlay.source_rect is None:
            return None
        return QtCore.QRectF(overlay.source_rect).normalized()

    def _hit_roi(self, point: QtCore.QPointF) -> str | None:
        source_point = self.view_to_source(point)
        ordered = [self._active_roi] + [key for key in self._rois if key != self._active_roi]
        for roi_id in ordered:
            rect = self._overlay_rect(roi_id)
            if rect is not None and rect.contains(source_point):
                return roi_id
        return None

    def _resize_edges(self, point: QtCore.QPointF) -> tuple[str, ...]:
        rect = self._overlay_rect(self._active_roi)
        if rect is None:
            return ()
        view_rect = self.source_to_view(rect)
        threshold = 12.0
        edges = []
        if abs(point.x() - view_rect.left()) <= threshold:
            edges.append("left")
        elif abs(point.x() - view_rect.right()) <= threshold:
            edges.append("right")
        if abs(point.y() - view_rect.top()) <= threshold:
            edges.append("top")
        elif abs(point.y() - view_rect.bottom()) <= threshold:
            edges.append("bottom")
        return tuple(edges)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        self.setFocus(QtCore.Qt.FocusReason.MouseFocusReason)
        point = event.position()
        if self._interaction_mode == "pan":
            if (
                event.button() == QtCore.Qt.MouseButton.LeftButton
                and self._source_shape is not None
                and self.content_rect().contains(point)
            ):
                self._operation = "pan"
                self._pan_press_view = QtCore.QPointF(point)
                self._pan_original_offset = QtCore.QPointF(
                    self.content_rect().topLeft()
                    if self._auto_scale
                    else self._view_offset
                )
                self.setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        source = self.view_to_source(point)
        if event.button() == QtCore.Qt.MouseButton.MiddleButton:
            self.cycleColorRequested.emit()
            event.accept()
            return
        if event.button() == QtCore.Qt.MouseButton.RightButton:
            edges = self._resize_edges(point)
            rect = self._overlay_rect(self._active_roi)
            if edges and rect is not None:
                if self._roi_edit_locked:
                    self._reject_roi_edit("resize", event)
                    return
                self._operation = "resize"
                self._operation_roi = self._active_roi
                self._operation_edges = edges
                self._press_source = source
                self._original_rect = rect
                self._draft_rect = QtCore.QRectF(rect)
                event.accept()
                return
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)

        hit = self._hit_roi(point)
        if self._roi_edit_locked:
            operation = "move" if self._interaction_mode == "roi_move" and hit is not None else "draw"
            self._reject_roi_edit(operation, event)
            return
        if hit is not None:
            self.roiSelected.emit(hit)
        if self._interaction_mode == "roi_move" and hit is not None:
            self._operation = "move"
            self._operation_roi = hit
            self._active_roi = hit
            self._press_source = source
            self._original_rect = self._overlay_rect(hit) or QtCore.QRectF()
            self._draft_rect = QtCore.QRectF(self._original_rect)
        else:
            self._operation = "draw"
            self._operation_roi = self._active_roi
            self._press_source = source
            self._original_rect = QtCore.QRectF(source, source)
            self._draft_rect = QtCore.QRectF(source, source)
        event.accept()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        point = event.position()
        if self._operation == "pan":
            delta = point - self._pan_press_view
            if delta.isNull():
                event.accept()
                return
            if self._auto_scale:
                self.set_auto_scale(False)
                self._pan_original_offset = QtCore.QPointF(self._view_offset)
            previous = QtCore.QPointF(self._view_offset)
            self._view_offset = self._pan_original_offset + delta
            self._clamp_view_offset()
            if self._view_offset != previous:
                self.viewTransformChanged.emit()
                self.update()
            event.accept()
            return
        if self._interaction_mode == "pan":
            self.setCursor(QtCore.Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        source = self.view_to_source(point)
        if self._roi_edit_locked and self._operation is None:
            self.setCursor(
                QtCore.Qt.CursorShape.ForbiddenCursor
                if self.content_rect().contains(point)
                else QtCore.Qt.CursorShape.ArrowCursor
            )
            event.accept()
            return
        if self._operation == "draw":
            self._draft_rect = self._clamp_source_rect(QtCore.QRectF(self._press_source, source))
        elif self._operation == "move":
            delta = source - self._press_source
            moved = self._original_rect.translated(delta)
            if self._source_shape is not None:
                source_h, source_w = self._source_shape
                if moved.left() < 0:
                    moved.moveLeft(0)
                if moved.top() < 0:
                    moved.moveTop(0)
                if moved.right() > source_w:
                    moved.moveRight(source_w)
                if moved.bottom() > source_h:
                    moved.moveBottom(source_h)
            self._draft_rect = moved
        elif self._operation == "resize":
            resized = QtCore.QRectF(self._original_rect)
            if "left" in self._operation_edges:
                resized.setLeft(source.x())
            if "right" in self._operation_edges:
                resized.setRight(source.x())
            if "top" in self._operation_edges:
                resized.setTop(source.y())
            if "bottom" in self._operation_edges:
                resized.setBottom(source.y())
            self._draft_rect = self._clamp_source_rect(resized)
        else:
            edges = self._resize_edges(point)
            if len(edges) == 2:
                cursor = QtCore.Qt.CursorShape.SizeFDiagCursor if set(edges) in ({"left", "top"}, {"right", "bottom"}) else QtCore.Qt.CursorShape.SizeBDiagCursor
            elif edges and edges[0] in {"left", "right"}:
                cursor = QtCore.Qt.CursorShape.SizeHorCursor
            elif edges:
                cursor = QtCore.Qt.CursorShape.SizeVerCursor
            elif self._interaction_mode == "roi_move" and self._hit_roi(point) is not None:
                cursor = QtCore.Qt.CursorShape.SizeAllCursor
            elif self._interaction_mode == "roi_draw" and self.content_rect().contains(point):
                cursor = QtCore.Qt.CursorShape.CrossCursor
            else:
                cursor = QtCore.Qt.CursorShape.ArrowCursor
            self.setCursor(cursor)
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._operation == "pan":
            self._operation = None
            self.setCursor(QtCore.Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        if self._operation is None or self._draft_rect is None or self._operation_roi is None:
            return super().mouseReleaseEvent(event)
        roi_id = self._operation_roi
        rect = self._clamp_source_rect(self._draft_rect)
        operation = self._operation
        self._operation = None
        self._operation_roi = None
        self._operation_edges = ()
        self._draft_rect = None
        if rect.width() >= 1 and rect.height() >= 1:
            if operation == "draw":
                self.roiCreated.emit(roi_id, rect)
            else:
                self.roiChanged.emit(roi_id, rect)
        self.update()
        event.accept()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        if (
            self._interaction_mode == "pan"
            and event.key() == QtCore.Qt.Key.Key_Delete
        ):
            event.accept()
            return
        if event.key() == QtCore.Qt.Key.Key_Delete:
            if self._roi_edit_locked:
                self._reject_roi_edit("delete", event)
                return
            self.roiDeleteRequested.emit(self._active_roi)
            event.accept()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        point = event.position()
        if self._source_shape is None or not self.content_rect().contains(point):
            return super().wheelEvent(event)
        delta = event.angleDelta().y()
        if delta == 0:
            delta = event.pixelDelta().y()
        if delta == 0:
            return super().wheelEvent(event)
        steps = float(delta) / 120.0
        factor = self.WHEEL_ZOOM_FACTOR ** steps
        if self.zoom_at(point, factor):
            event.accept()
            return
        super().wheelEvent(event)

    def resizeEvent(self, event) -> None:
        source_center = None
        if (
            not self._auto_scale
            and self._source_shape is not None
            and self._view_scale is not None
            and event.oldSize().width() > 0
            and event.oldSize().height() > 0
        ):
            source_center = QtCore.QPointF(
                (event.oldSize().width() / 2.0 - self._view_offset.x()) / self._view_scale,
                (event.oldSize().height() / 2.0 - self._view_offset.y()) / self._view_scale,
            )
        super().resizeEvent(event)
        if source_center is not None:
            self._view_offset = QtCore.QPointF(
                self.width() / 2.0 - source_center.x() * self._view_scale,
                self.height() / 2.0 - source_center.y() * self._view_scale,
            )
            self._clamp_view_offset()
        self.viewTransformChanged.emit()
        self.update()
        self.position_overlay_button()
