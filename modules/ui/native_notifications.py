"""Platform-native notification permission and delivery backends."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import ctypes
import sys
import time
import uuid
from xml.sax.saxutils import escape

from loguru import logger
from PyQt6 import QtCore


class NotificationPermissionState(str, Enum):
    ALLOWED = "allowed"
    DENIED = "denied"
    NOT_DETERMINED = "not_determined"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class NativeSendResult(str, Enum):
    SHOWN = "shown"
    FAILED = "failed"


@dataclass(frozen=True)
class NativeNotificationRequest:
    title: str
    content: str
    level: str = "info"
    key: str = ""
    timeout_ms: int = 4000
    open_logs: bool = False


class NativeNotificationBackend(QtCore.QObject):
    """Base contract shared by native notification implementations."""

    permissionChanged = QtCore.pyqtSignal(object)
    notificationActivated = QtCore.pyqtSignal(bool)
    deliveryFailed = QtCore.pyqtSignal(object)

    def __init__(self, parent=None, *, cache_seconds: float = 5.0):
        super().__init__(parent)
        self.cache_seconds = max(0.0, float(cache_seconds))
        self._permission_state = NotificationPermissionState.UNKNOWN
        self._permission_checked_at = 0.0
        self._shutdown = False

    def permission_state(self) -> NotificationPermissionState:
        return self._permission_state

    def permission_is_stale(self) -> bool:
        return (
            time.monotonic() - self._permission_checked_at
            >= self.cache_seconds
        )

    def _set_permission_state(self, state: NotificationPermissionState) -> None:
        state = NotificationPermissionState(state)
        changed = state is not self._permission_state
        self._permission_state = state
        self._permission_checked_at = time.monotonic()
        if changed:
            self.permissionChanged.emit(state)

    def refresh_permission(self, *, force: bool = False) -> NotificationPermissionState:
        raise NotImplementedError

    def request_permission(self) -> NotificationPermissionState:
        return self.permission_state()

    def send(self, request: NativeNotificationRequest) -> NativeSendResult:
        raise NotImplementedError

    def shutdown(self) -> None:
        self._shutdown = True


class UnsupportedNotificationBackend(NativeNotificationBackend):
    def __init__(self, parent=None, *, reason: str = ""):
        super().__init__(parent)
        self.reason = reason
        self._set_permission_state(NotificationPermissionState.UNSUPPORTED)

    def refresh_permission(self, *, force: bool = False) -> NotificationPermissionState:
        return self.permission_state()

    def send(self, request: NativeNotificationRequest) -> NativeSendResult:
        return NativeSendResult.FAILED


def _macos_permission_state(status, notifications) -> NotificationPermissionState:
    value = int(status)
    if value == int(notifications.UNAuthorizationStatusNotDetermined):
        return NotificationPermissionState.NOT_DETERMINED
    if value == int(notifications.UNAuthorizationStatusDenied):
        return NotificationPermissionState.DENIED
    allowed = {
        int(notifications.UNAuthorizationStatusAuthorized),
        int(getattr(notifications, "UNAuthorizationStatusProvisional", -1)),
        int(getattr(notifications, "UNAuthorizationStatusEphemeral", -2)),
    }
    if value in allowed:
        return NotificationPermissionState.ALLOWED
    return NotificationPermissionState.UNKNOWN


def _windows_permission_state(setting) -> NotificationPermissionState:
    return (
        NotificationPermissionState.ALLOWED
        if int(setting) == 0
        else NotificationPermissionState.DENIED
    )


class MacOSNotificationBackend(NativeNotificationBackend):
    """UserNotifications backend used by frozen macOS application bundles."""

    def __init__(self, parent=None, *, cache_seconds: float = 5.0):
        super().__init__(parent, cache_seconds=cache_seconds)
        self._callbacks: list[object] = []
        self._query_in_flight = False
        self._load_bridge()
        self.refresh_permission(force=True)

    def _load_bridge(self) -> None:
        import objc
        from Foundation import NSBundle, NSObject
        import UserNotifications as notifications

        bundle_path = str(NSBundle.mainBundle().bundlePath() or "")
        if not bundle_path.lower().endswith(".app"):
            raise RuntimeError(
                "macOS UserNotifications requires a bundled .app process"
            )
        self._objc = objc
        self._notifications = notifications
        self._center = notifications.UNUserNotificationCenter.currentNotificationCenter()
        owner = self

        class NotificationDelegate(NSObject):
            def userNotificationCenter_willPresentNotification_withCompletionHandler_(
                delegate_self,
                center,
                notification,
                completion_handler,
            ):
                del delegate_self, center, notification
                options = 0
                for name in (
                    "UNNotificationPresentationOptionBanner",
                    "UNNotificationPresentationOptionList",
                ):
                    options |= int(getattr(notifications, name, 0))
                if not options:
                    options = int(
                        getattr(
                            notifications,
                            "UNNotificationPresentationOptionAlert",
                            0,
                        )
                    )
                completion_handler(options)

            def userNotificationCenter_didReceiveNotificationResponse_withCompletionHandler_(
                delegate_self,
                center,
                response,
                completion_handler,
            ):
                del delegate_self, center
                try:
                    user_info = response.notification().request().content().userInfo()
                    open_logs = bool(user_info.get("open_logs", False))
                    owner.notificationActivated.emit(open_logs)
                finally:
                    completion_handler()

        self._delegate = NotificationDelegate.alloc().init()
        self._center.setDelegate_(self._delegate)

    def _map_authorization_status(self, status) -> NotificationPermissionState:
        return _macos_permission_state(status, self._notifications)

    def refresh_permission(self, *, force: bool = False) -> NotificationPermissionState:
        if self._shutdown:
            return self.permission_state()
        if not force and not self.permission_is_stale():
            return self.permission_state()
        if self._query_in_flight:
            return self.permission_state()
        self._query_in_flight = True

        def completed(settings):
            self._query_in_flight = False
            self._release_callback(completed)
            try:
                self._set_permission_state(
                    self._map_authorization_status(settings.authorizationStatus())
                )
            except Exception as exc:
                logger.debug("Could not read macOS notification permission: {}", exc)
                self._set_permission_state(NotificationPermissionState.UNKNOWN)

        self._callbacks.append(completed)
        try:
            self._center.getNotificationSettingsWithCompletionHandler_(completed)
        except Exception as exc:
            self._query_in_flight = False
            self._release_callback(completed)
            logger.debug("Could not query macOS notification permission: {}", exc)
            self._set_permission_state(NotificationPermissionState.UNKNOWN)
        return self.permission_state()

    def request_permission(self) -> NotificationPermissionState:
        if self._shutdown:
            return self.permission_state()
        if self.permission_state() is not NotificationPermissionState.NOT_DETERMINED:
            return self.refresh_permission(force=True)
        options = int(self._notifications.UNAuthorizationOptionAlert)

        def completed(granted, error):
            del granted
            self._release_callback(completed)
            if error is not None:
                logger.debug("macOS notification permission request failed: {}", error)
            self.refresh_permission(force=True)

        self._callbacks.append(completed)
        try:
            self._center.requestAuthorizationWithOptions_completionHandler_(
                options,
                completed,
            )
        except Exception as exc:
            self._release_callback(completed)
            logger.debug("Could not request macOS notification permission: {}", exc)
            self._set_permission_state(NotificationPermissionState.UNKNOWN)
        return self.permission_state()

    def send(self, request: NativeNotificationRequest) -> NativeSendResult:
        if self.permission_state() is not NotificationPermissionState.ALLOWED:
            return NativeSendResult.FAILED
        notifications = self._notifications
        content = notifications.UNMutableNotificationContent.alloc().init()
        content.setTitle_(request.title)
        content.setBody_(request.content)
        content.setUserInfo_({"open_logs": bool(request.open_logs)})
        identifier = f"frheed-{uuid.uuid4()}"
        native_request = notifications.UNNotificationRequest.requestWithIdentifier_content_trigger_(
            identifier,
            content,
            None,
        )

        def completed(error):
            self._release_callback(completed)
            if error is not None and not self._shutdown:
                logger.debug("macOS notification submission failed: {}", error)
                self.deliveryFailed.emit(request)

        self._callbacks.append(completed)
        try:
            self._center.addNotificationRequest_withCompletionHandler_(
                native_request,
                completed,
            )
        except Exception as exc:
            self._release_callback(completed)
            logger.debug("Could not submit macOS notification: {}", exc)
            return NativeSendResult.FAILED
        return NativeSendResult.SHOWN

    def _release_callback(self, callback) -> None:
        try:
            self._callbacks.remove(callback)
        except ValueError:
            pass

    def shutdown(self) -> None:
        super().shutdown()
        self._callbacks.clear()
        try:
            self._center.setDelegate_(None)
        except Exception:
            pass


class WindowsNotificationBackend(NativeNotificationBackend):
    """Lightweight Windows Runtime toast backend."""

    def __init__(
        self,
        parent=None,
        *,
        app_user_model_id: str,
        cache_seconds: float = 5.0,
        notifier=None,
        xml_document_cls=None,
        toast_notification_cls=None,
    ):
        super().__init__(parent, cache_seconds=cache_seconds)
        self.app_user_model_id = str(app_user_model_id).strip()
        self._active_toasts: dict[str, tuple[object, ...]] = {}
        if all(
            item is not None
            for item in (notifier, xml_document_cls, toast_notification_cls)
        ):
            self._notifier = notifier
            self._XmlDocument = xml_document_cls
            self._ToastNotification = toast_notification_cls
        else:
            self._load_bridge()
        self.refresh_permission(force=True)

    @staticmethod
    def _is_elevated() -> bool:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    def _load_bridge(self) -> None:
        if self._is_elevated():
            raise RuntimeError("Windows app notifications do not support elevated apps")
        if not self.app_user_model_id:
            raise RuntimeError("Windows AppUserModelID is missing")
        from winrt.windows.data.xml.dom import XmlDocument
        from winrt.windows.ui.notifications import (
            ToastNotification,
            ToastNotificationManager,
        )

        self._XmlDocument = XmlDocument
        self._ToastNotification = ToastNotification
        self._notifier = ToastNotificationManager.create_toast_notifier(
            self.app_user_model_id
        )

    def refresh_permission(self, *, force: bool = False) -> NotificationPermissionState:
        if self._shutdown:
            return self.permission_state()
        if not force and not self.permission_is_stale():
            return self.permission_state()
        try:
            setting = self._notifier.setting
            state = _windows_permission_state(setting)
        except Exception as exc:
            logger.debug("Could not query Windows notification permission: {}", exc)
            state = NotificationPermissionState.UNKNOWN
        self._set_permission_state(state)
        return state

    def send(self, request: NativeNotificationRequest) -> NativeSendResult:
        if self.permission_state() is not NotificationPermissionState.ALLOWED:
            return NativeSendResult.FAILED
        xml = (
            '<toast><visual><binding template="ToastGeneric">'
            f"<text>{escape(request.title)}</text>"
            f"<text>{escape(request.content)}</text>"
            "</binding></visual></toast>"
        )
        try:
            document = self._XmlDocument()
            document.load_xml(xml)
            toast = self._ToastNotification(document)
            identifier = str(uuid.uuid4())

            def activated(sender, args):
                del sender, args
                self.notificationActivated.emit(bool(request.open_logs))
                self._active_toasts.pop(identifier, None)

            def dismissed(sender, args):
                del sender, args
                self._active_toasts.pop(identifier, None)

            def failed(sender, args):
                del sender, args
                self._active_toasts.pop(identifier, None)
                if not self._shutdown:
                    self.deliveryFailed.emit(request)

            tokens = (
                toast.add_activated(activated),
                toast.add_dismissed(dismissed),
                toast.add_failed(failed),
            )
            self._active_toasts[identifier] = (
                toast,
                activated,
                dismissed,
                failed,
                tokens,
            )
            self._notifier.show(toast)
        except Exception as exc:
            logger.debug("Could not submit Windows notification: {}", exc)
            return NativeSendResult.FAILED
        return NativeSendResult.SHOWN

    def shutdown(self) -> None:
        super().shutdown()
        self._active_toasts.clear()


def create_native_notification_backend(
    parent=None,
    *,
    app_user_model_id: str = "FRHEED.FRHEED.FRHEED.FRHEED",
    cache_seconds: float = 5.0,
) -> NativeNotificationBackend:
    try:
        if sys.platform == "darwin":
            return MacOSNotificationBackend(parent, cache_seconds=cache_seconds)
        if sys.platform.startswith("win"):
            return WindowsNotificationBackend(
                parent,
                app_user_model_id=app_user_model_id,
                cache_seconds=cache_seconds,
            )
    except Exception as exc:
        logger.debug("Native notification backend is unavailable: {}", exc)
        return UnsupportedNotificationBackend(parent, reason=str(exc))
    return UnsupportedNotificationBackend(
        parent,
        reason=f"Unsupported platform: {sys.platform}",
    )


__all__ = [
    "MacOSNotificationBackend",
    "NativeNotificationBackend",
    "NativeNotificationRequest",
    "NativeSendResult",
    "NotificationPermissionState",
    "UnsupportedNotificationBackend",
    "WindowsNotificationBackend",
    "create_native_notification_backend",
]
