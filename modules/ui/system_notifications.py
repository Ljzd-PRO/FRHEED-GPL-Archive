"""System notification orchestration, tray UI, and delivery policy."""

from __future__ import annotations

from enum import Enum
import time
from typing import Callable

from loguru import logger
from PyQt6 import QtCore, QtGui, QtWidgets

from .. import i18n
from .native_notifications import (
    NativeNotificationRequest,
    NativeSendResult,
    NotificationPermissionState,
    create_native_notification_backend,
)
from .theme import TOKENS


class NotificationResult(str, Enum):
    SHOWN = "shown"
    DISABLED = "disabled"
    UNSUPPORTED = "unsupported"
    SUPPRESSED = "suppressed"
    FAILED = "failed"
    PERMISSION_DENIED = "permission_denied"
    PERMISSION_NOT_DETERMINED = "permission_not_determined"
    PERMISSION_UNKNOWN = "permission_unknown"


def notification_icon(size: int = 32) -> QtGui.QIcon:
    """Create a compact high-contrast status icon for the tray/menu bar."""
    size = max(16, int(size))
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(TOKENS.accent))
    margin = size * 0.10
    painter.drawRoundedRect(
        QtCore.QRectF(margin, margin, size - 2 * margin, size - 2 * margin),
        size * 0.24,
        size * 0.24,
    )
    painter.setBrush(QtGui.QColor("#F7FCFF"))
    bar_width = max(2.0, size * 0.11)
    for index, height in enumerate((0.38, 0.64, 0.48)):
        x = size * (0.30 + index * 0.20) - bar_width / 2
        y = size * (0.50 - height / 2)
        painter.drawRoundedRect(
            QtCore.QRectF(x, y, bar_width, size * height),
            bar_width / 2,
            bar_width / 2,
        )
    painter.end()
    return QtGui.QIcon(pixmap)


class SystemNotificationController(QtCore.QObject):
    """Own native notification delivery, tray UI, and synchronized menus."""

    enabledChanged = QtCore.pyqtSignal(bool)
    permissionChanged = QtCore.pyqtSignal(object)
    permissionRequestNeeded = QtCore.pyqtSignal()
    deliveryFailed = QtCore.pyqtSignal(object)
    _notificationRequested = QtCore.pyqtSignal(object)

    def __init__(
        self,
        app: QtWidgets.QApplication,
        *,
        enabled: bool = True,
        backend=None,
        tray_icon=None,
        tray_available: bool | None = None,
        dedupe_seconds: float = 1.5,
        app_user_model_id: str = "FRHEED.FRHEED.FRHEED.FRHEED",
    ):
        super().__init__(app)
        self.app = app
        self.parent_window: QtWidgets.QWidget | None = None
        self._log_callback: Callable[[], object] | None = None
        self._enabled = bool(enabled)
        self._shutdown = False
        self._dedupe_seconds = max(0.0, float(dedupe_seconds))
        self._recent: dict[tuple[str, str, str], float] = {}
        self._bound_toggle_action: QtGui.QAction | None = None
        self._bound_test_action: QtGui.QAction | None = None
        self._in_app_callback: Callable[..., object] | None = None
        self._permission_request_announced = False

        self.tray_icon = tray_icon or QtWidgets.QSystemTrayIcon(
            notification_icon(32), self
        )
        self._tray_available = (
            QtWidgets.QSystemTrayIcon.isSystemTrayAvailable()
            if tray_available is None
            else bool(tray_available)
        )
        self.backend = backend or create_native_notification_backend(
            self,
            app_user_model_id=app_user_model_id,
        )
        self.backend.permissionChanged.connect(self._permission_changed)
        self.backend.notificationActivated.connect(self._native_notification_activated)
        self.backend.deliveryFailed.connect(self._native_delivery_failed)
        logger.info(
            "Native notification backend: {} (permission: {})",
            type(self.backend).__name__,
            self.backend.permission_state().value,
        )

        self._create_tray_menu()
        self._connect_tray_signals()
        self._notificationRequested.connect(
            self._deliver_queued,
            QtCore.Qt.ConnectionType.QueuedConnection,
        )
        self.retranslate()
        self._sync_enabled_actions()
        self.app.applicationStateChanged.connect(self._application_state_changed)
        if self._tray_available:
            try:
                self.tray_icon.show()
            except Exception as exc:
                self._tray_available = False
                logger.debug("Could not show system tray icon: {}", exc)

    def _create_tray_menu(self) -> None:
        self.tray_menu = QtWidgets.QMenu()
        self.show_action = QtGui.QAction(self.tray_menu)
        self.logs_action = QtGui.QAction(self.tray_menu)
        self.enabled_action = QtGui.QAction(self.tray_menu)
        self.enabled_action.setCheckable(True)
        self.test_action = QtGui.QAction(self.tray_menu)
        self.exit_action = QtGui.QAction(self.tray_menu)
        self.tray_menu.addAction(self.show_action)
        self.tray_menu.addAction(self.logs_action)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(self.enabled_action)
        self.tray_menu.addAction(self.test_action)
        self.tray_menu.addSeparator()
        self.tray_menu.addAction(self.exit_action)
        try:
            self.tray_icon.setContextMenu(self.tray_menu)
            self.tray_icon.setToolTip("FRHEED")
        except Exception as exc:
            logger.debug("Could not initialize system tray menu: {}", exc)

        self.show_action.triggered.connect(self._show_parent_window)
        self.logs_action.triggered.connect(self._show_logs)
        self.enabled_action.toggled.connect(self.set_enabled)
        self.test_action.triggered.connect(self.send_test_notification)
        self.exit_action.triggered.connect(self._quit_application)

    def _connect_tray_signals(self) -> None:
        activated = getattr(self.tray_icon, "activated", None)
        if activated is not None and hasattr(activated, "connect"):
            activated.connect(self._tray_activated)
        clicked = getattr(self.tray_icon, "messageClicked", None)
        if clicked is not None and hasattr(clicked, "connect"):
            clicked.connect(self._notification_clicked)

    def set_parent_window(self, window: QtWidgets.QWidget) -> None:
        self.parent_window = window
        window.systemNotificationController = self

    def set_log_callback(self, callback: Callable[[], object] | None) -> None:
        self._log_callback = callback

    def set_in_app_callback(self, callback: Callable[..., object] | None) -> None:
        self._in_app_callback = callback

    def bind_file_actions(
        self,
        toggle_action: QtGui.QAction,
        test_action: QtGui.QAction,
    ) -> None:
        self._bound_toggle_action = toggle_action
        self._bound_test_action = test_action
        toggle_action.toggled.connect(self.set_enabled)
        test_action.triggered.connect(self.send_test_notification)
        self._sync_enabled_actions()

    def is_enabled(self) -> bool:
        return self._enabled

    @QtCore.pyqtSlot(bool)
    def set_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if self._enabled == enabled:
            self._sync_enabled_actions()
            return
        self._enabled = enabled
        self._sync_enabled_actions()
        self.enabledChanged.emit(enabled)
        if enabled:
            self.refresh_permission(force=True)

    def permission_state(self) -> NotificationPermissionState:
        return self.backend.permission_state()

    def permission_request_is_needed(self) -> bool:
        return (
            self.permission_state()
            is NotificationPermissionState.NOT_DETERMINED
        )

    def refresh_permission(self, *, force: bool = False) -> NotificationPermissionState:
        state = self.backend.refresh_permission(force=force)
        if state is NotificationPermissionState.NOT_DETERMINED:
            self._announce_permission_request()
        return state

    def request_permission(self) -> NotificationPermissionState:
        self._permission_request_announced = True
        return self.backend.request_permission()

    def notify(
        self,
        title: str,
        content: str,
        level: str = "info",
        key: str = "",
        timeout_ms: int = 4000,
        open_logs: bool = False,
    ) -> NotificationResult:
        level = str(level).lower()
        if level not in ("info", "success", "warning", "error", "critical"):
            raise ValueError(f"Unsupported notification level: {level}")
        preflight = self._preflight()
        if preflight is not None:
            return preflight
        request = {
            "title": str(title),
            "content": str(content),
            "level": level,
            "key": str(key),
            "timeout_ms": max(0, int(timeout_ms)),
            "open_logs": bool(open_logs),
        }
        if QtCore.QThread.currentThread() is not self.thread():
            self._notificationRequested.emit(request)
            return NotificationResult.SHOWN
        return self._deliver(request)

    def _preflight(self) -> NotificationResult | None:
        if self._shutdown:
            return NotificationResult.SUPPRESSED
        if not self._enabled:
            return NotificationResult.DISABLED
        if self.backend.permission_is_stale():
            self.backend.refresh_permission()
        state = self.backend.permission_state()
        if state is NotificationPermissionState.DENIED:
            return NotificationResult.PERMISSION_DENIED
        if state is NotificationPermissionState.NOT_DETERMINED:
            self._announce_permission_request()
            return NotificationResult.PERMISSION_NOT_DETERMINED
        if state is NotificationPermissionState.UNSUPPORTED:
            return NotificationResult.UNSUPPORTED
        if state is NotificationPermissionState.UNKNOWN:
            return NotificationResult.PERMISSION_UNKNOWN
        return None

    @QtCore.pyqtSlot(object)
    def _deliver_queued(self, request: dict) -> None:
        result = self._deliver(request)
        if result is NotificationResult.FAILED and not request["open_logs"]:
            self._show_in_app(
                request["title"],
                request["content"],
                level=request["level"],
                duration=request["timeout_ms"],
            )

    def _deliver(self, request: dict) -> NotificationResult:
        preflight = self._preflight()
        if preflight is not None:
            return preflight
        signature = (
            request["key"],
            request["title"],
            request["content"],
        )
        now = time.monotonic()
        previous = self._recent.get(signature)
        if previous is not None and now - previous < self._dedupe_seconds:
            return NotificationResult.SUPPRESSED
        self._recent[signature] = now
        cutoff = now - max(10.0, self._dedupe_seconds * 4)
        self._recent = {
            item: timestamp
            for item, timestamp in self._recent.items()
            if timestamp >= cutoff
        }
        native_request = NativeNotificationRequest(**request)
        try:
            result = self.backend.send(native_request)
        except Exception as exc:
            logger.debug("System notification delivery failed: {}", exc)
            return NotificationResult.FAILED
        if result is not NativeSendResult.SHOWN:
            return NotificationResult.FAILED
        return NotificationResult.SHOWN

    @QtCore.pyqtSlot()
    def send_test_notification(self) -> NotificationResult:
        result = self.notify(
            i18n.tr("Test notification"),
            i18n.tr("FRHEED system notifications are working."),
            level="info",
            key="test-notification",
        )
        if result not in (NotificationResult.SHOWN, NotificationResult.SUPPRESSED):
            self._show_in_app(
                i18n.tr("System notifications unavailable"),
                i18n.tr("FRHEED is using in-app notifications instead."),
                level="info",
            )
        return result

    @QtCore.pyqtSlot(object)
    def _permission_changed(self, state) -> None:
        state = NotificationPermissionState(state)
        logger.info("System notification permission changed to: {}", state.value)
        if state in (
            NotificationPermissionState.ALLOWED,
            NotificationPermissionState.DENIED,
        ):
            self._permission_request_announced = True
        self.permissionChanged.emit(state)
        if state is NotificationPermissionState.NOT_DETERMINED:
            self._announce_permission_request()

    def _announce_permission_request(self) -> None:
        if (
            self._shutdown
            or not self._enabled
            or self._permission_request_announced
        ):
            return
        self._permission_request_announced = True
        self.permissionRequestNeeded.emit()

    def _application_state_changed(self, state) -> None:
        if state == QtCore.Qt.ApplicationState.ApplicationActive:
            self.refresh_permission(force=True)

    @QtCore.pyqtSlot(bool)
    def _native_notification_activated(self, open_logs: bool) -> None:
        self._show_parent_window()
        if open_logs:
            self._show_logs()

    @QtCore.pyqtSlot(object)
    def _native_delivery_failed(self, request) -> None:
        self.deliveryFailed.emit(request)
        if not getattr(request, "open_logs", False):
            self._show_in_app(
                request.title,
                request.content,
                level=request.level,
                duration=request.timeout_ms,
            )

    def _show_in_app(
        self,
        title: str,
        content: str,
        *,
        level: str,
        duration: int = 4000,
    ) -> None:
        if self._in_app_callback is None:
            return
        self._in_app_callback(title, content, level, duration)

    @QtCore.pyqtSlot()
    def _show_parent_window(self) -> None:
        window = self.parent_window
        if window is None:
            return
        if window.isMinimized():
            window.showNormal()
        else:
            window.show()
        window.raise_()
        window.activateWindow()

    @QtCore.pyqtSlot()
    def _show_logs(self) -> None:
        self._show_parent_window()
        if self._log_callback is not None:
            self._log_callback()

    def _tray_activated(self, reason) -> None:
        if reason in (
            QtWidgets.QSystemTrayIcon.ActivationReason.Trigger,
            QtWidgets.QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._show_parent_window()

    @QtCore.pyqtSlot()
    def _notification_clicked(self) -> None:
        self._show_parent_window()

    @QtCore.pyqtSlot()
    def _quit_application(self) -> None:
        if self.parent_window is not None:
            self.parent_window.close()
        else:
            self.app.quit()

    def _sync_enabled_actions(self) -> None:
        for action in (self.enabled_action, self._bound_toggle_action):
            if action is None:
                continue
            blocker = QtCore.QSignalBlocker(action)
            action.setChecked(self._enabled)
            del blocker

    def retranslate(self) -> None:
        self.show_action.setText(i18n.tr("Show FRHEED"))
        self.logs_action.setText(i18n.tr("Live Application Logs"))
        self.enabled_action.setText(i18n.tr("System Notifications"))
        self.test_action.setText(i18n.tr("Send Test Notification"))
        self.exit_action.setText(i18n.tr("Exit"))
        if self._bound_toggle_action is not None:
            self._bound_toggle_action.setText(i18n.tr("System Notifications"))
        if self._bound_test_action is not None:
            self._bound_test_action.setText(i18n.tr("Send Test Notification"))

    def shutdown(self) -> None:
        if self._shutdown:
            return
        self._shutdown = True
        try:
            self.app.applicationStateChanged.disconnect(
                self._application_state_changed
            )
        except (RuntimeError, TypeError):
            pass
        self.backend.shutdown()
        try:
            self.tray_icon.hide()
        except Exception as exc:
            logger.debug("Could not hide system tray icon during shutdown: {}", exc)
        self.tray_menu.close()


__all__ = [
    "NotificationResult",
    "SystemNotificationController",
    "notification_icon",
]
