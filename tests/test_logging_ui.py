import os
import sys

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from loguru import logger
from PyQt6 import QtCore, QtTest, QtWidgets

from modules import build, i18n
from modules.logging_utils import LOG_EVENTS, LogEntry, LogEventHub, setup_logging
from modules.ui.log_viewer import GuiLogController, LiveLogDialog
from modules.ui.modern_main import ModernUi
from modules.ui.native_notifications import NativeNotificationRequest
from modules.ui.system_notifications import NotificationResult


_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def _entry(sequence, level_name="INFO", level_no=20, message="ready"):
    return LogEntry(
        sequence=sequence,
        timestamp="2026-07-16 12:00:00.000",
        level_name=level_name,
        level_no=level_no,
        source="tests:test_logging:42",
        message=message,
    )


def test_log_event_hub_is_bounded_and_notifies_listeners():
    hub = LogEventHub(capacity=3)
    received = []
    hub.subscribe(received.append)

    for sequence in range(105):
        hub.publish(_entry(sequence))

    assert len(hub.entries()) == 100
    assert hub.entries()[0].sequence == 5
    assert len(received) == 105


def test_live_log_dialog_filters_and_uses_fixed_width_font():
    _app()
    dialog = LiveLogDialog()
    dialog.set_entries((
        _entry(1, message="camera ready"),
        _entry(2, "WARNING", 30, "preview delayed"),
        _entry(3, "ERROR", 40, "camera disconnected"),
    ))

    assert dialog.logView.font().fixedPitch()
    assert "camera ready" in dialog.logView.toPlainText()
    dialog.levelCombo.setCurrentIndex(dialog.levelCombo.findData(40))
    assert "camera disconnected" in dialog.logView.toPlainText()
    assert "camera ready" not in dialog.logView.toPlainText()
    dialog.close()


def test_live_log_dialog_fits_compact_parent_window():
    _app()
    parent = QtWidgets.QWidget()
    parent.resize(800, 600)

    dialog = LiveLogDialog(parent)

    assert dialog.width() <= parent.width() - 64
    assert dialog.height() <= parent.height() - 80
    assert dialog.width() >= dialog.minimumWidth()
    assert dialog.height() >= dialog.minimumHeight()
    dialog.close()
    parent.close()


def test_logger_error_opens_one_aggregated_non_modal_alert(tmp_path):
    app = _app()
    i18n.set_language(i18n.ENGLISH)
    setup_logging(str(tmp_path), level="INFO")
    controller = GuiLogController(
        app,
        log_dir=str(tmp_path),
        error_aggregation_ms=10,
    )
    parent = QtWidgets.QMainWindow()
    controller.set_parent_window(parent)
    original_hook = controller._previous_sys_hook

    logger.error("first camera failure")
    logger.error("second camera failure")
    QtTest.QTest.qWait(25)

    assert controller.error_dialog is not None
    assert controller.error_dialog.isVisible()
    assert controller.error_dialog._count == 2
    assert controller.error_dialog.messageLabel.text() == "second camera failure"
    assert sys.excepthook is controller._sys_hook

    controller.show_log_window()
    assert "first camera failure" in controller.log_dialog.logView.toPlainText()
    assert controller.unread_error_count == 0

    controller.shutdown()
    parent.close()
    assert sys.excepthook is original_hook
    logger.remove()
    LOG_EVENTS.clear()


def test_source_run_logger_error_opens_immediate_non_modal_alert():
    app = _app()
    parent = QtWidgets.QMainWindow()
    controller = GuiLogController(app, aggregate_errors=False)
    controller.set_parent_window(parent)

    controller._receive_entry(
        _entry(1, "ERROR", 40, "source run camera failure")
    )

    assert controller.error_dialog is not None
    assert controller.error_dialog.isVisible()
    assert controller.error_dialog._count == 1
    assert controller.error_dialog.messageLabel.text() == "source run camera failure"
    assert controller._pending_errors == []
    assert not controller._error_timer.isActive()

    controller.shutdown()
    parent.close()


def test_source_run_preserves_errors_until_main_window_is_ready():
    app = _app()
    controller = GuiLogController(app, aggregate_errors=False)
    controller._receive_entry(
        _entry(1, "ERROR", 40, "early source startup failure")
    )

    assert controller.error_dialog is None
    assert len(controller._pending_errors) == 1

    parent = QtWidgets.QMainWindow()
    controller.set_parent_window(parent)

    assert controller.error_dialog is not None
    assert controller.error_dialog.isVisible()
    assert controller.error_dialog.messageLabel.text() == "early source startup failure"
    assert controller._pending_errors == []

    controller.shutdown()
    parent.close()


def test_logger_errors_use_one_aggregated_system_notification():
    app = _app()

    class FakeNotifier:
        def __init__(self):
            self.calls = []

        def notify(self, title, content, **kwargs):
            self.calls.append((title, content, kwargs))
            return NotificationResult.SHOWN

    notifier = FakeNotifier()
    parent = QtWidgets.QMainWindow()
    controller = GuiLogController(
        app,
        notification_controller=notifier,
        error_aggregation_ms=10,
    )
    controller.set_parent_window(parent)
    controller._receive_entry(_entry(1, "ERROR", 40, "first failure"))
    controller._receive_entry(_entry(2, "CRITICAL", 50, "latest failure"))

    QtTest.QTest.qWait(25)

    assert len(notifier.calls) == 1
    title, content, options = notifier.calls[0]
    assert title == "FRHEED encountered 2 errors"
    assert "latest failure" in content
    assert options["level"] == "critical"
    assert options["open_logs"] is True
    assert controller.error_dialog is None
    controller.shutdown()
    parent.close()


def test_logger_error_uses_dialog_when_system_permission_is_denied():
    app = _app()

    class DeniedNotifier:
        def notify(self, *args, **kwargs):
            return NotificationResult.PERMISSION_DENIED

    parent = QtWidgets.QMainWindow()
    controller = GuiLogController(
        app,
        notification_controller=DeniedNotifier(),
        error_aggregation_ms=10,
    )
    controller.set_parent_window(parent)
    controller._receive_entry(_entry(1, "ERROR", 40, "permission fallback"))

    QtTest.QTest.qWait(25)

    assert controller.error_dialog is not None
    assert controller.error_dialog.messageLabel.text() == "permission fallback"
    controller.shutdown()
    parent.close()


def test_logger_error_falls_back_after_async_native_delivery_failure():
    app = _app()

    class AsyncNotifier(QtCore.QObject):
        deliveryFailed = QtCore.pyqtSignal(object)

        def notify(self, *args, **kwargs):
            self.request = NativeNotificationRequest(
                args[0],
                args[1],
                level=kwargs["level"],
                key=kwargs["key"],
                timeout_ms=kwargs["timeout_ms"],
                open_logs=kwargs["open_logs"],
            )
            return NotificationResult.SHOWN

    notifier = AsyncNotifier()
    parent = QtWidgets.QMainWindow()
    controller = GuiLogController(
        app,
        notification_controller=notifier,
        error_aggregation_ms=10,
    )
    controller.set_parent_window(parent)
    controller._receive_entry(_entry(1, "ERROR", 40, "async fallback"))
    QtTest.QTest.qWait(25)

    assert controller.error_dialog is None
    notifier.deliveryFailed.emit(notifier.request)

    assert controller.error_dialog is not None
    assert controller.error_dialog.messageLabel.text() == "async fallback"
    controller.shutdown()
    parent.close()


def test_main_ui_exposes_menu_and_status_log_entry_points():
    app = _app()
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)
    build.core_ui(window)
    window.resize(1200, 800)
    window.show()
    app.processEvents()

    assert window.menuView.actions() == [window.actionShowLiveLogs]
    assert window.logStatusButton.text() == i18n.tr("Logs")
    assert not window.logStatusButton.icon().isNull()
    assert window.fpsstatus.x() < window.diagnosticsStatusButton.x()
    assert window.diagnosticsStatusButton.x() < window.logStatusButton.x()
    assert window.logStatusButton.x() < window.versionstatus.x()

    LOG_EVENTS.clear()
    LOG_EVENTS.publish(_entry(1, message="viewer smoke test"))
    dialog = build._show_live_logs(window)
    app.processEvents()

    assert dialog.isVisible()
    assert "viewer smoke test" in dialog.logView.toPlainText()
    build._update_log_status_button(window, 3)
    assert "3" in window.logStatusButton.text()
    assert window.logStatusButton.property("hasUnreadErrors") is True

    dialog.close()
    window.close()
    LOG_EVENTS.clear()
