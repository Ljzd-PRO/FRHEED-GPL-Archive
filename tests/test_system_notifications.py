import os
import threading
import time

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6 import QtCore, QtGui, QtTest, QtWidgets

from modules import i18n
from modules.ui.native_notifications import (
    NativeNotificationBackend,
    NativeSendResult,
    NotificationPermissionState,
)
from modules.ui.system_notifications import (
    NotificationResult,
    SystemNotificationController,
)


_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


@pytest.fixture(autouse=True)
def reset_language():
    i18n.set_language(i18n.ENGLISH)
    yield
    i18n.set_language(i18n.ENGLISH)


class FakeTray(QtCore.QObject):
    activated = QtCore.pyqtSignal(object)
    messageClicked = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        self.visible = False
        self.menu = None

    def setContextMenu(self, menu):
        self.menu = menu

    def setToolTip(self, _tooltip):
        pass

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False


class FakeBackend(NativeNotificationBackend):
    def __init__(
        self,
        state=NotificationPermissionState.ALLOWED,
        send_result=NativeSendResult.SHOWN,
    ):
        super().__init__(cache_seconds=60)
        self.sent = []
        self.refreshes = []
        self.permission_requests = 0
        self.send_result = send_result
        self._set_permission_state(state)

    def refresh_permission(self, *, force=False):
        self.refreshes.append(force)
        self._permission_checked_at = time.monotonic()
        return self.permission_state()

    def request_permission(self):
        self.permission_requests += 1
        return self.permission_state()

    def send(self, request):
        self.sent.append(request)
        return self.send_result

    def set_state(self, state):
        self._set_permission_state(state)


def _controller(*, state=NotificationPermissionState.ALLOWED, backend=None, **kwargs):
    tray = FakeTray()
    backend = backend or FakeBackend(state)
    controller = SystemNotificationController(
        _app(),
        tray_icon=tray,
        tray_available=True,
        backend=backend,
        **kwargs,
    )
    return controller, tray, backend


def test_native_notification_delivery_and_duplicate_suppression():
    controller, tray, backend = _controller()

    result = controller.notify(
        "Camera ready",
        "Streaming",
        level="success",
        key="camera-ready",
        timeout_ms=2300,
    )
    duplicate = controller.notify(
        "Camera ready",
        "Streaming",
        level="success",
        key="camera-ready",
        timeout_ms=2300,
    )
    warning = controller.notify("Warning", "Packets lost", level="warning")

    assert result is NotificationResult.SHOWN
    assert duplicate is NotificationResult.SUPPRESSED
    assert warning is NotificationResult.SHOWN
    assert len(backend.sent) == 2
    assert backend.sent[0].level == "success"
    assert backend.sent[0].timeout_ms == 2300
    controller.shutdown()
    assert not tray.visible


@pytest.mark.parametrize(
    ("state", "expected"),
    (
        (NotificationPermissionState.DENIED, NotificationResult.PERMISSION_DENIED),
        (
            NotificationPermissionState.NOT_DETERMINED,
            NotificationResult.PERMISSION_NOT_DETERMINED,
        ),
        (NotificationPermissionState.UNSUPPORTED, NotificationResult.UNSUPPORTED),
        (NotificationPermissionState.UNKNOWN, NotificationResult.PERMISSION_UNKNOWN),
    ),
)
def test_permission_state_controls_delivery(state, expected):
    controller, _tray, backend = _controller(state=state)

    assert controller.notify("Title", "Content") is expected
    assert backend.sent == []
    controller.shutdown()


def test_notification_toggle_and_file_action_stay_synchronized():
    controller, _tray, backend = _controller()
    toggle = QtGui.QAction()
    toggle.setCheckable(True)
    test_action = QtGui.QAction()
    changed = []
    controller.enabledChanged.connect(changed.append)
    controller.bind_file_actions(toggle, test_action)

    toggle.setChecked(False)

    assert controller.is_enabled() is False
    assert controller.enabled_action.isChecked() is False
    assert changed == [False]
    assert controller.notify("Hidden", "Disabled") is NotificationResult.DISABLED
    assert backend.sent == []

    controller.enabled_action.setChecked(True)
    assert controller.is_enabled() is True
    assert toggle.isChecked() is True
    assert backend.refreshes[-1] is True
    controller.shutdown()


def test_native_notification_click_restores_window_and_opens_logs():
    controller, _tray, backend = _controller()
    parent = QtWidgets.QMainWindow()
    logs_opened = []
    controller.set_parent_window(parent)
    controller.set_log_callback(lambda: logs_opened.append(True))

    backend.notificationActivated.emit(True)
    _app().processEvents()

    assert parent.isVisible()
    assert logs_opened == [True]
    controller.shutdown()
    parent.close()


def test_test_notification_uses_in_app_fallback_when_permission_denied():
    controller, _tray, backend = _controller(
        state=NotificationPermissionState.DENIED
    )
    fallbacks = []
    controller.set_in_app_callback(
        lambda title, content, level, duration: fallbacks.append(
            (title, content, level, duration)
        )
    )

    result = controller.send_test_notification()

    assert result is NotificationResult.PERMISSION_DENIED
    assert backend.sent == []
    assert fallbacks[0][0] == "System notifications unavailable"
    assert fallbacks[0][2] == "info"
    controller.shutdown()


def test_permission_request_signal_is_emitted_once():
    backend = FakeBackend(NotificationPermissionState.ALLOWED)
    controller, _tray, _backend = _controller(backend=backend)
    requested = []
    controller.permissionRequestNeeded.connect(lambda: requested.append(True))

    backend.set_state(NotificationPermissionState.NOT_DETERMINED)
    backend.set_state(NotificationPermissionState.ALLOWED)
    backend.set_state(NotificationPermissionState.NOT_DETERMINED)

    assert requested == [True]
    controller.request_permission()
    assert backend.permission_requests == 1
    controller.shutdown()


def test_tray_menu_retranslates_without_changing_enabled_state():
    controller, _tray, _backend = _controller(enabled=False)
    i18n.set_language(i18n.SIMPLIFIED_CHINESE)
    controller.retranslate()

    assert controller.show_action.text() == "显示 FRHEED"
    assert controller.enabled_action.text() == "系统通知"
    assert controller.test_action.text() == "发送测试通知"
    assert controller.enabled_action.isChecked() is False
    controller.shutdown()


def test_worker_thread_notification_is_queued_to_gui_thread():
    controller, _tray, backend = _controller()
    results = []
    worker = threading.Thread(
        target=lambda: results.append(
            controller.notify("Worker event", "Frame pipeline completed")
        )
    )

    worker.start()
    worker.join()
    QtTest.QTest.qWait(20)

    assert results == [NotificationResult.SHOWN]
    assert [(item.title, item.content) for item in backend.sent] == [
        ("Worker event", "Frame pipeline completed")
    ]
    controller.shutdown()


def test_worker_thread_delivery_failure_requests_in_app_fallback():
    backend = FakeBackend(send_result=NativeSendResult.FAILED)
    controller, _tray, _backend = _controller(backend=backend)
    fallbacks = []
    controller.set_in_app_callback(
        lambda title, content, level, duration: fallbacks.append(
            (title, content, level, duration)
        )
    )
    worker = threading.Thread(
        target=lambda: controller.notify(
            "Worker event",
            "Native delivery failed",
            level="warning",
            timeout_ms=2500,
        )
    )

    worker.start()
    worker.join()
    QtTest.QTest.qWait(20)

    assert fallbacks == [
        ("Worker event", "Native delivery failed", "warning", 2500)
    ]
    controller.shutdown()


def test_native_delivery_failure_returns_failed_without_raising():
    backend = FakeBackend(send_result=NativeSendResult.FAILED)
    controller, _tray, _backend = _controller(backend=backend)

    assert controller.notify("Failure", "Use fallback") is NotificationResult.FAILED
    controller.shutdown()


def test_async_native_delivery_failure_requests_in_app_fallback():
    controller, _tray, backend = _controller()
    fallbacks = []
    controller.set_in_app_callback(
        lambda title, content, level, duration: fallbacks.append(
            (title, content, level, duration)
        )
    )
    controller.notify("Capture", "Frame saved", level="success")

    backend.deliveryFailed.emit(backend.sent[-1])

    assert fallbacks == [("Capture", "Frame saved", "success", 4000)]
    controller.shutdown()
