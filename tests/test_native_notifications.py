import os
from types import SimpleNamespace

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtWidgets

from modules.ui import native_notifications
from modules.ui.native_notifications import (
    NativeNotificationRequest,
    NativeSendResult,
    NotificationPermissionState,
    UnsupportedNotificationBackend,
    WindowsNotificationBackend,
)


_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def test_macos_authorization_status_mapping():
    notifications = SimpleNamespace(
        UNAuthorizationStatusNotDetermined=0,
        UNAuthorizationStatusDenied=1,
        UNAuthorizationStatusAuthorized=2,
        UNAuthorizationStatusProvisional=3,
        UNAuthorizationStatusEphemeral=4,
    )

    assert native_notifications._macos_permission_state(0, notifications) is (
        NotificationPermissionState.NOT_DETERMINED
    )
    assert native_notifications._macos_permission_state(1, notifications) is (
        NotificationPermissionState.DENIED
    )
    for value in (2, 3, 4):
        assert native_notifications._macos_permission_state(
            value, notifications
        ) is NotificationPermissionState.ALLOWED
    assert native_notifications._macos_permission_state(99, notifications) is (
        NotificationPermissionState.UNKNOWN
    )


class FakeDocument:
    def __init__(self):
        self.xml = ""

    def load_xml(self, xml):
        self.xml = xml


class FakeToast:
    def __init__(self, document):
        self.document = document
        self.handlers = {}

    def _add(self, name, callback):
        self.handlers[name] = callback
        return name

    def add_activated(self, callback):
        return self._add("activated", callback)

    def add_dismissed(self, callback):
        return self._add("dismissed", callback)

    def add_failed(self, callback):
        return self._add("failed", callback)


class FakeNotifier:
    def __init__(self, setting=0):
        self.setting = setting
        self.shown = []

    def show(self, toast):
        self.shown.append(toast)


def test_windows_backend_queries_permission_and_escapes_toast_xml():
    _app()
    notifier = FakeNotifier(setting=0)
    backend = WindowsNotificationBackend(
        app_user_model_id="FRHEED.FRHEED.FRHEED.FRHEED",
        notifier=notifier,
        xml_document_cls=FakeDocument,
        toast_notification_cls=FakeToast,
    )

    assert backend.permission_state() is NotificationPermissionState.ALLOWED
    result = backend.send(
        NativeNotificationRequest(
            title="RHEED <ready>",
            content="Gain & exposure",
            open_logs=True,
        )
    )

    assert result is NativeSendResult.SHOWN
    assert "RHEED &lt;ready&gt;" in notifier.shown[0].document.xml
    assert "Gain &amp; exposure" in notifier.shown[0].document.xml

    activated = []
    backend.notificationActivated.connect(activated.append)
    notifier.shown[0].handlers["activated"](None, None)
    assert activated == [True]

    notifier.setting = 1
    assert backend.refresh_permission(force=True) is (
        NotificationPermissionState.DENIED
    )
    backend.shutdown()


def test_windows_backend_reports_async_delivery_failure():
    _app()
    notifier = FakeNotifier(setting=0)
    backend = WindowsNotificationBackend(
        app_user_model_id="FRHEED.FRHEED.FRHEED.FRHEED",
        notifier=notifier,
        xml_document_cls=FakeDocument,
        toast_notification_cls=FakeToast,
    )
    failures = []
    backend.deliveryFailed.connect(failures.append)
    request = NativeNotificationRequest("Failure", "Toast failed")

    backend.send(request)
    notifier.shown[0].handlers["failed"](None, None)

    assert failures == [request]
    backend.shutdown()


def test_factory_safely_degrades_on_unknown_platform(monkeypatch):
    _app()
    monkeypatch.setattr(native_notifications.sys, "platform", "unsupported-os")

    backend = native_notifications.create_native_notification_backend()

    assert isinstance(backend, UnsupportedNotificationBackend)
    assert backend.permission_state() is NotificationPermissionState.UNSUPPORTED
