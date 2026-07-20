"""Live application logs and non-blocking GUI error notifications."""

from __future__ import annotations

import os
import sys
import threading

from loguru import logger
from PyQt6 import QtCore, QtGui, QtWidgets
from .. import i18n
from ..logging_utils import LOG_EVENTS, LogEntry
from .components import (
    CheckBox,
    ComboBox,
    LineEdit,
    PrimaryPushButton,
    PushButton,
    StatusChip,
)
from .theme import TOKENS
from .system_notifications import NotificationResult


LEVEL_COLORS = {
    "TRACE": "#718392",
    "DEBUG": "#8193A2",
    "INFO": "#75C7D3",
    "SUCCESS": TOKENS.success,
    "WARNING": TOKENS.warning,
    "ERROR": TOKENS.danger,
    "CRITICAL": "#FF8290",
}


def log_icon(size: int = 24) -> QtGui.QIcon:
    """Return a platform-neutral terminal icon instead of a C:\\ prompt."""
    size = max(16, int(size))
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    pen = QtGui.QPen(QtGui.QColor(TOKENS.text), max(1.4, size / 14))
    painter.setPen(pen)
    margin = size * 0.12
    painter.drawRoundedRect(
        QtCore.QRectF(margin, margin, size - 2 * margin, size - 2 * margin),
        size * 0.13,
        size * 0.13,
    )
    painter.drawLine(
        QtCore.QPointF(size * 0.29, size * 0.38),
        QtCore.QPointF(size * 0.43, size * 0.50),
    )
    painter.drawLine(
        QtCore.QPointF(size * 0.43, size * 0.50),
        QtCore.QPointF(size * 0.29, size * 0.62),
    )
    painter.drawLine(
        QtCore.QPointF(size * 0.52, size * 0.65),
        QtCore.QPointF(size * 0.70, size * 0.65),
    )
    painter.end()
    return QtGui.QIcon(pixmap)


def _text_format(
    color: str,
    *,
    bold: bool = False,
    monospace: bool = True,
) -> QtGui.QTextCharFormat:
    value = QtGui.QTextCharFormat()
    value.setForeground(QtGui.QColor(color))
    if bold:
        value.setFontWeight(QtGui.QFont.Weight.DemiBold)
    if monospace:
        value.setFontFamilies(
            [QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont).family()]
        )
    return value


class LiveLogDialog(QtWidgets.QDialog):
    """Filterable, colorized view of the in-memory application log stream."""

    def __init__(self, parent=None, *, log_dir: str = ""):
        super().__init__(parent)
        self.setObjectName("liveLogDialog")
        self.setModal(False)
        self.setMinimumSize(680, 420)
        if parent is not None:
            target_width = max(680, min(920, parent.width() - 64))
            target_height = max(420, min(600, parent.height() - 80))
            self.resize(target_width, target_height)
        else:
            self.resize(920, 600)
        self._log_dir = os.path.abspath(log_dir) if log_dir else ""
        self._entries: list[LogEntry] = []
        self._visible_entries: list[LogEntry] = []

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        header = QtWidgets.QHBoxLayout()
        header.setSpacing(10)
        self.iconLabel = QtWidgets.QLabel(self)
        self.iconLabel.setPixmap(log_icon(28).pixmap(28, 28))
        self.iconLabel.setFixedSize(32, 32)
        header.addWidget(self.iconLabel, 0, QtCore.Qt.AlignmentFlag.AlignTop)

        title_stack = QtWidgets.QVBoxLayout()
        title_stack.setSpacing(2)
        self.titleLabel = QtWidgets.QLabel(self)
        self.titleLabel.setProperty("uiRole", "sectionTitle")
        title_font = self.titleLabel.font()
        title_font.setPointSizeF(14)
        title_font.setWeight(QtGui.QFont.Weight.DemiBold)
        self.titleLabel.setFont(title_font)
        self.descriptionLabel = QtWidgets.QLabel(self)
        self.descriptionLabel.setProperty("uiRole", "muted")
        title_stack.addWidget(self.titleLabel)
        title_stack.addWidget(self.descriptionLabel)
        header.addLayout(title_stack, 1)
        self.liveBadge = StatusChip("", self)
        self.liveBadge.setProperty("statusRole", "success")
        self.liveBadge.setText("LIVE")
        self.liveBadge.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.liveBadge.setFixedWidth(62)
        header.addWidget(self.liveBadge, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        controls = QtWidgets.QHBoxLayout()
        controls.setSpacing(8)
        self.levelCombo = ComboBox(self)
        self.levelCombo.setMinimumWidth(145)
        self.searchEdit = LineEdit(self)
        self.searchEdit.setClearButtonEnabled(True)
        self.searchEdit.setMinimumWidth(220)
        self.autoScrollCheck = CheckBox(self)
        self.autoScrollCheck.setChecked(True)
        controls.addWidget(self.levelCombo)
        controls.addWidget(self.searchEdit, 1)
        controls.addWidget(self.autoScrollCheck)
        root.addLayout(controls)

        self.logView = QtWidgets.QTextEdit(self)
        self.logView.setObjectName("liveLogView")
        self.logView.setProperty("uiRole", "logConsole")
        self.logView.setReadOnly(True)
        self.logView.setAcceptRichText(False)
        self.logView.setLineWrapMode(QtWidgets.QTextEdit.LineWrapMode.WidgetWidth)
        self.logView.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.logView.document().setMaximumBlockCount(12000)
        fixed_font = QtGui.QFontDatabase.systemFont(
            QtGui.QFontDatabase.SystemFont.FixedFont
        )
        fixed_font.setPointSizeF(10.5)
        fixed_font.setFixedPitch(True)
        fixed_font.setStyleHint(QtGui.QFont.StyleHint.Monospace)
        self.logView.setFont(fixed_font)
        root.addWidget(self.logView, 1)

        footer = QtWidgets.QHBoxLayout()
        footer.setSpacing(8)
        self.summaryLabel = QtWidgets.QLabel(self)
        self.summaryLabel.setProperty("uiRole", "muted")
        footer.addWidget(self.summaryLabel, 1)
        self.clearButton = PushButton(self)
        self.copyButton = PushButton(self)
        self.openFolderButton = PushButton(self)
        self.closeButton = PrimaryPushButton(self)
        self.clearButton.clicked.connect(self.clear_view)
        self.copyButton.clicked.connect(self.copy_visible)
        self.openFolderButton.clicked.connect(self.open_log_folder)
        self.closeButton.clicked.connect(self.close)
        footer.addWidget(self.clearButton)
        footer.addWidget(self.copyButton)
        footer.addWidget(self.openFolderButton)
        footer.addWidget(self.closeButton)
        root.addLayout(footer)

        self.levelCombo.currentIndexChanged.connect(self._rebuild)
        self.searchEdit.textChanged.connect(self._rebuild)
        self.retranslate()

    def set_entries(self, entries) -> None:
        self._entries = list(entries)[-2500:]
        self._rebuild()

    def add_entry(self, entry: LogEntry) -> None:
        self._entries.append(entry)
        if len(self._entries) > 2500:
            del self._entries[: len(self._entries) - 2500]
        if self._matches(entry):
            self._visible_entries.append(entry)
            cursor = self.logView.textCursor()
            cursor.movePosition(QtGui.QTextCursor.MoveOperation.End)
            self._insert_entry(cursor, entry)
            if self.autoScrollCheck.isChecked():
                self.logView.verticalScrollBar().setValue(
                    self.logView.verticalScrollBar().maximum()
                )
        self._update_summary()

    def _minimum_level(self) -> int:
        value = self.levelCombo.currentData()
        return int(value) if value is not None else 0

    def _matches(self, entry: LogEntry) -> bool:
        if entry.level_no < self._minimum_level():
            return False
        query = self.searchEdit.text().strip().casefold()
        return not query or query in entry.plain_text().casefold()

    def _rebuild(self, *_args) -> None:
        self._visible_entries = [entry for entry in self._entries if self._matches(entry)]
        self.logView.clear()
        cursor = self.logView.textCursor()
        cursor.beginEditBlock()
        for entry in self._visible_entries:
            self._insert_entry(cursor, entry)
        cursor.endEditBlock()
        if self.autoScrollCheck.isChecked():
            self.logView.verticalScrollBar().setValue(
                self.logView.verticalScrollBar().maximum()
            )
        self._update_summary()

    def _insert_entry(self, cursor: QtGui.QTextCursor, entry: LogEntry) -> None:
        entry_block = QtGui.QTextBlockFormat()
        entry_block.setLeftMargin(0)
        entry_block.setBottomMargin(0)
        cursor.setBlockFormat(entry_block)
        cursor.insertText(entry.timestamp, _text_format(TOKENS.muted))
        cursor.insertText("  │  ", _text_format(TOKENS.border_strong))
        color = LEVEL_COLORS.get(entry.level_name, TOKENS.text)
        cursor.insertText(
            f"{entry.level_name:<8}",
            _text_format(color, bold=True),
        )
        cursor.insertText("  │  ", _text_format(TOKENS.border_strong))
        message_color = TOKENS.danger if entry.level_no >= 40 else TOKENS.text
        cursor.insertText(entry.message, _text_format(message_color))
        cursor.insertBlock()
        source_block = cursor.blockFormat()
        source_block.setLeftMargin(22)
        source_block.setBottomMargin(5)
        cursor.setBlockFormat(source_block)
        cursor.insertText("↳  ", _text_format(TOKENS.border_strong))
        cursor.insertText(entry.source, _text_format(TOKENS.accent))
        cursor.insertBlock()
        if entry.exception_text:
            for line in entry.exception_text.rstrip().splitlines():
                exception_block = cursor.blockFormat()
                exception_block.setLeftMargin(22)
                cursor.setBlockFormat(exception_block)
                cursor.insertText(
                    line,
                    _text_format("#F08A95"),
                )
                cursor.insertBlock()

    def _update_summary(self) -> None:
        error_count = sum(entry.level_no >= 40 for entry in self._entries)
        self.summaryLabel.setText(
            i18n.tr(
                "Showing {visible} of {total} entries · {errors} errors",
                visible=len(self._visible_entries),
                total=len(self._entries),
                errors=error_count,
            )
        )

    def clear_view(self) -> None:
        self._entries.clear()
        self._rebuild()

    def copy_visible(self) -> None:
        text = "\n".join(entry.plain_text() for entry in self._visible_entries)
        QtWidgets.QApplication.clipboard().setText(text)

    def open_log_folder(self) -> None:
        if not self._log_dir:
            return
        QtGui.QDesktopServices.openUrl(
            QtCore.QUrl.fromLocalFile(self._log_dir)
        )

    def retranslate(self) -> None:
        self.setWindowTitle(i18n.tr("Live Application Logs"))
        self.titleLabel.setText(i18n.tr("Live Application Logs"))
        self.descriptionLabel.setText(
            i18n.tr("Runtime events from the camera, analysis pipeline, and user interface.")
        )
        current_level = self._minimum_level() if self.levelCombo.count() else 0
        self.levelCombo.blockSignals(True)
        self.levelCombo.clear()
        for text, value in (
            ("All levels", 0),
            ("Info and above", 20),
            ("Warnings and above", 30),
            ("Errors only", 40),
        ):
            self.levelCombo.addItem(i18n.tr(text), userData=value)
        selected = max(0, self.levelCombo.findData(current_level))
        self.levelCombo.setCurrentIndex(selected)
        self.levelCombo.blockSignals(False)
        self.searchEdit.setPlaceholderText(i18n.tr("Search logs"))
        self.autoScrollCheck.setText(i18n.tr("Auto-scroll"))
        self.clearButton.setText(i18n.tr("Clear View"))
        self.copyButton.setText(i18n.tr("Copy Visible"))
        self.openFolderButton.setText(i18n.tr("Open Log Folder"))
        self.closeButton.setText(i18n.tr("Close"))
        self._rebuild()


class ErrorNotificationDialog(QtWidgets.QDialog):
    """Single non-modal alert that aggregates errors without popup storms."""

    logsRequested = QtCore.pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("errorNotificationDialog")
        self.setModal(False)
        self.resize(560, 260)
        self.setMinimumSize(480, 235)
        self._count = 0
        self._latest: LogEntry | None = None

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        header = QtWidgets.QHBoxLayout()
        self.iconLabel = QtWidgets.QLabel(self)
        icon = self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_MessageBoxCritical)
        self.iconLabel.setPixmap(icon.pixmap(32, 32))
        self.iconLabel.setFixedSize(36, 36)
        header.addWidget(self.iconLabel, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        title_stack = QtWidgets.QVBoxLayout()
        self.titleLabel = QtWidgets.QLabel(self)
        self.titleLabel.setProperty("uiRole", "sectionTitle")
        title_font = self.titleLabel.font()
        title_font.setPointSizeF(13.5)
        title_font.setWeight(QtGui.QFont.Weight.DemiBold)
        self.titleLabel.setFont(title_font)
        self.countLabel = QtWidgets.QLabel(self)
        self.countLabel.setProperty("statusRole", "danger")
        title_stack.addWidget(self.titleLabel)
        title_stack.addWidget(self.countLabel)
        header.addLayout(title_stack, 1)
        root.addLayout(header)

        self.messageLabel = QtWidgets.QLabel(self)
        self.messageLabel.setWordWrap(True)
        self.messageLabel.setTextInteractionFlags(
            QtCore.Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.messageLabel.setProperty("uiRole", "errorMessage")
        root.addWidget(self.messageLabel)

        self.sourceLabel = QtWidgets.QLabel(self)
        self.sourceLabel.setProperty("uiRole", "muted")
        self.sourceLabel.setTextInteractionFlags(
            QtCore.Qt.TextInteractionFlag.TextSelectableByMouse
        )
        fixed_font = QtGui.QFontDatabase.systemFont(
            QtGui.QFontDatabase.SystemFont.FixedFont
        )
        fixed_font.setPointSizeF(9.5)
        fixed_font.setFixedPitch(True)
        fixed_font.setStyleHint(QtGui.QFont.StyleHint.Monospace)
        self.sourceLabel.setFont(fixed_font)
        root.addWidget(self.sourceLabel)
        root.addStretch(1)

        actions = QtWidgets.QHBoxLayout()
        actions.addStretch(1)
        self.logsButton = PushButton(self)
        self.dismissButton = PrimaryPushButton(self)
        self.logsButton.clicked.connect(self.logsRequested)
        self.dismissButton.clicked.connect(self.close)
        actions.addWidget(self.logsButton)
        actions.addWidget(self.dismissButton)
        root.addLayout(actions)
        self.retranslate()

    def add_error(self, entry: LogEntry) -> None:
        self._count += 1
        self._latest = entry
        self.messageLabel.setText(entry.message)
        self.sourceLabel.setText(f"{entry.timestamp}  ·  {entry.source}")
        self._update_count()
        self.show()
        self.raise_()
        self.activateWindow()

    def _update_count(self) -> None:
        self.countLabel.setText(
            i18n.tr(
                "{count} error events in this alert",
                count=self._count,
            )
        )

    def retranslate(self) -> None:
        self.setWindowTitle(i18n.tr("Application Error"))
        self.titleLabel.setText(i18n.tr("FRHEED encountered an error"))
        self.logsButton.setText(i18n.tr("View Live Logs"))
        self.dismissButton.setText(i18n.tr("Dismiss"))
        self._update_count()


class _LogSignalBridge(QtCore.QObject):
    entryReceived = QtCore.pyqtSignal(object)

    def publish(self, entry: LogEntry) -> None:
        self.entryReceived.emit(entry)


class GuiLogController(QtCore.QObject):
    """Routes Loguru events and uncaught exceptions into Qt safely."""

    unreadErrorCountChanged = QtCore.pyqtSignal(int)

    def __init__(
        self,
        app: QtWidgets.QApplication,
        *,
        log_dir: str = "",
        notification_controller=None,
        error_aggregation_ms: int = 3000,
        aggregate_errors: bool = True,
    ):
        super().__init__(app)
        self.app = app
        self.log_dir = log_dir
        self.parent_window: QtWidgets.QWidget | None = None
        self.log_dialog: LiveLogDialog | None = None
        self.error_dialog: ErrorNotificationDialog | None = None
        self.notification_controller = None
        self.aggregate_errors = bool(aggregate_errors)
        self.unread_error_count = 0
        self.error_popups_enabled = True
        self._shutdown = False
        self._bridge = _LogSignalBridge(self)
        self._bridge.entryReceived.connect(self._receive_entry)
        self._pending_errors: list[LogEntry] = []
        self._system_error_fallbacks: dict[tuple[str, str, str], list[LogEntry]] = {}
        self._error_timer = QtCore.QTimer(self)
        self._error_timer.setSingleShot(True)
        self._error_timer.setInterval(max(1, int(error_aggregation_ms)))
        self._error_timer.timeout.connect(self._flush_pending_errors)
        LOG_EVENTS.subscribe(self._bridge.publish)
        self._install_exception_hooks()
        self.set_notification_controller(notification_controller)

    def set_parent_window(self, window: QtWidgets.QWidget) -> None:
        self.parent_window = window
        window.logController = self
        if (
                self._pending_errors
                and not self.aggregate_errors
                and self.notification_controller is None
        ):
            entries = self._pending_errors
            self._pending_errors = []
            self._show_error_dialog(entries)
        elif self._pending_errors and not self._error_timer.isActive():
            self._error_timer.start()

    def set_notification_controller(self, controller) -> None:
        previous = self.notification_controller
        if previous is not None and hasattr(previous, "deliveryFailed"):
            try:
                previous.deliveryFailed.disconnect(
                    self._system_notification_delivery_failed
                )
            except (RuntimeError, TypeError):
                pass
        self.notification_controller = controller
        if controller is not None and hasattr(controller, "deliveryFailed"):
            controller.deliveryFailed.connect(
                self._system_notification_delivery_failed
            )

    @QtCore.pyqtSlot(object)
    def _receive_entry(self, entry: LogEntry) -> None:
        if self._shutdown:
            return
        if self.log_dialog is not None:
            self.log_dialog.add_entry(entry)
        if entry.level_no < 40:
            return
        self.unread_error_count += 1
        self.unreadErrorCountChanged.emit(self.unread_error_count)
        if not self.error_popups_enabled:
            return
        if self.parent_window is not None and getattr(self.parent_window, "closing", False):
            return
        if not self.aggregate_errors and self.notification_controller is None:
            if self.parent_window is None:
                self._pending_errors.append(entry)
            else:
                self._show_error_dialog((entry,))
            return
        self._pending_errors.append(entry)
        if self.parent_window is not None and not self._error_timer.isActive():
            self._error_timer.start()

    @QtCore.pyqtSlot()
    def _flush_pending_errors(self) -> None:
        if self._shutdown or not self.error_popups_enabled:
            self._pending_errors.clear()
            return
        if not self._pending_errors or self.parent_window is None:
            return
        if getattr(self.parent_window, "closing", False):
            self._pending_errors.clear()
            return

        entries = self._pending_errors
        self._pending_errors = []
        latest = entries[-1]
        title = i18n.tr(
            "FRHEED encountered {count} errors",
            count=len(entries),
        )
        content = f"{latest.message}\n{i18n.tr('Open Live Logs for details.')}"
        key = "runtime-errors"
        result = NotificationResult.UNSUPPORTED
        if self.notification_controller is not None:
            result = self.notification_controller.notify(
                title,
                content,
                level="critical",
                key=key,
                timeout_ms=7000,
                open_logs=True,
            )
        if result is NotificationResult.SHOWN:
            self._system_error_fallbacks = {
                (key, title, content): entries,
            }
            return
        if result is NotificationResult.SUPPRESSED:
            return

        self._show_error_dialog(entries)

    @QtCore.pyqtSlot(object)
    def _system_notification_delivery_failed(self, request) -> None:
        if not getattr(request, "open_logs", False):
            return
        signature = (
            getattr(request, "key", ""),
            getattr(request, "title", ""),
            getattr(request, "content", ""),
        )
        entries = self._system_error_fallbacks.pop(signature, None)
        if entries:
            self._show_error_dialog(entries)

    def _show_error_dialog(self, entries) -> None:
        if self.parent_window is None:
            return

        if self.error_dialog is None:
            self.error_dialog = ErrorNotificationDialog(self.parent_window)
            self.error_dialog.logsRequested.connect(self.show_log_window)
        for entry in entries:
            self.error_dialog.add_error(entry)

    @QtCore.pyqtSlot()
    def show_log_window(self) -> LiveLogDialog:
        if self.log_dialog is None:
            self.log_dialog = LiveLogDialog(self.parent_window, log_dir=self.log_dir)
            self.log_dialog.set_entries(LOG_EVENTS.entries())
        self.unread_error_count = 0
        self.unreadErrorCountChanged.emit(0)
        self.log_dialog.show()
        self.log_dialog.raise_()
        self.log_dialog.activateWindow()
        return self.log_dialog

    def report_exception(self, exc_type, exc_value, exc_traceback, context: str) -> None:
        if exc_type is KeyboardInterrupt:
            self._previous_sys_hook(exc_type, exc_value, exc_traceback)
            return
        logger.opt(exception=(exc_type, exc_value, exc_traceback)).critical(context)

    def _install_exception_hooks(self) -> None:
        self._previous_sys_hook = sys.excepthook
        self._sys_hook = self._handle_sys_exception
        sys.excepthook = self._sys_hook

        self._previous_thread_hook = getattr(threading, "excepthook", None)
        self._thread_hook = self._handle_thread_exception
        if self._previous_thread_hook is not None:
            threading.excepthook = self._thread_hook

        self._previous_unraisable_hook = getattr(sys, "unraisablehook", None)
        self._unraisable_hook = self._handle_unraisable
        if self._previous_unraisable_hook is not None:
            sys.unraisablehook = self._unraisable_hook

    def _handle_sys_exception(self, exc_type, exc_value, exc_traceback) -> None:
        self.report_exception(
            exc_type,
            exc_value,
            exc_traceback,
            "Unhandled application exception",
        )

    def _handle_thread_exception(self, args) -> None:
        thread_name = getattr(getattr(args, "thread", None), "name", "worker")
        self.report_exception(
            args.exc_type,
            args.exc_value,
            args.exc_traceback,
            f"Unhandled exception in thread {thread_name}",
        )

    def _handle_unraisable(self, args) -> None:
        self.report_exception(
            type(args.exc_value),
            args.exc_value,
            args.exc_traceback,
            "Unraisable application exception",
        )

    def shutdown(self) -> None:
        if self._shutdown:
            return
        self._shutdown = True
        self._error_timer.stop()
        self._pending_errors.clear()
        self._system_error_fallbacks.clear()
        self.set_notification_controller(None)
        LOG_EVENTS.unsubscribe(self._bridge.publish)
        if sys.excepthook is self._sys_hook:
            sys.excepthook = self._previous_sys_hook
        if (
            self._previous_thread_hook is not None
            and threading.excepthook is self._thread_hook
        ):
            threading.excepthook = self._previous_thread_hook
        if (
            self._previous_unraisable_hook is not None
            and sys.unraisablehook is self._unraisable_hook
        ):
            sys.unraisablehook = self._previous_unraisable_hook
        if self.log_dialog is not None:
            self.log_dialog.close()
        if self.error_dialog is not None:
            self.error_dialog.close()


__all__ = [
    "ErrorNotificationDialog",
    "GuiLogController",
    "LiveLogDialog",
    "log_icon",
]
