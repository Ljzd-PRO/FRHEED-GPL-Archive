"""Reusable native-window dialogs with Fluent content and action hierarchy."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6 import QtCore, QtGui, QtWidgets

from .. import i18n
from .components import KeyValueCell, LineEdit, PrimaryPushButton, PushButton


def add_dialog_actions(
    layout: QtWidgets.QVBoxLayout,
    parent: QtWidgets.QDialog,
    *,
    primary_text: str,
    on_accept: Callable[[], None],
    primary_enabled: bool = True,
) -> tuple[PushButton, PrimaryPushButton]:
    """Append a right-aligned Cancel/primary row to a dialog layout."""
    row = QtWidgets.QHBoxLayout()
    row.setSpacing(8)
    row.addStretch(1)

    cancel_button = PushButton(parent)
    cancel_button.setText(i18n.tr("Cancel"))
    cancel_button.setAccessibleName("Cancel")
    cancel_button.clicked.connect(parent.reject)
    row.addWidget(cancel_button)

    primary_button = PrimaryPushButton(parent)
    primary_button.setText(i18n.tr(primary_text))
    primary_button.setAccessibleName(primary_text)
    primary_button.setEnabled(primary_enabled)
    primary_button.clicked.connect(on_accept)
    primary_button.setDefault(True)
    row.addWidget(primary_button)
    layout.addLayout(row)
    return cancel_button, primary_button


class ValidatedTextDialog(QtWidgets.QDialog):
    """Compact text prompt with inline validation and one primary action."""

    def __init__(
        self,
        parent,
        *,
        title: str,
        label: str,
        initial_text: str = "",
        validator: Callable[[str], bool] | None = None,
        invalid_message: str = "Enter a valid value.",
        accept_text: str = "Save",
    ):
        super().__init__(parent)
        self._validator = validator or (lambda value: bool(value))
        self._invalid_message = invalid_message
        title = i18n.tr(title)
        label = i18n.tr(label)
        invalid_message = i18n.tr(invalid_message)
        accept_text = i18n.tr(accept_text)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(420)
        self.resize(460, 210)

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(10)

        heading = QtWidgets.QLabel(title, self)
        heading_font = heading.font()
        heading_font.setPointSizeF(14)
        heading_font.setWeight(QtGui.QFont.Weight.DemiBold)
        heading.setFont(heading_font)
        root.addWidget(heading)

        prompt = QtWidgets.QLabel(label, self)
        prompt.setProperty("uiRole", "muted")
        root.addWidget(prompt)

        self.lineEdit = LineEdit(self)
        self.lineEdit.setText(initial_text)
        self.lineEdit.setClearButtonEnabled(True)
        self.lineEdit.setAccessibleName(label.rstrip(":"))
        root.addWidget(self.lineEdit)

        self.validationLabel = QtWidgets.QLabel("", self)
        self.validationLabel.setProperty("statusRole", "danger")
        self.validationLabel.setMinimumHeight(18)
        root.addWidget(self.validationLabel)

        self.cancelButton, self.acceptButton = add_dialog_actions(
            root,
            self,
            primary_text=accept_text,
            on_accept=self._accept_if_valid,
            primary_enabled=False,
        )

        self.lineEdit.textChanged.connect(self._update_validation)
        self.lineEdit.returnPressed.connect(self._accept_if_valid)
        self._update_validation(self.lineEdit.text())
        QtCore.QTimer.singleShot(0, self._focus_input)

    def _focus_input(self) -> None:
        self.lineEdit.setFocus(QtCore.Qt.FocusReason.OtherFocusReason)
        self.lineEdit.selectAll()

    def _is_valid(self, text: str) -> bool:
        try:
            return bool(self._validator(text.strip()))
        except Exception:
            return False

    def _update_validation(self, text: str) -> None:
        valid = self._is_valid(text)
        self.acceptButton.setEnabled(valid)
        self.validationLabel.setText("" if valid or not text else self._invalid_message)

    def _accept_if_valid(self) -> None:
        if self._is_valid(self.lineEdit.text()):
            self.accept()

    def value(self) -> str:
        return self.lineEdit.text().strip()


def prompt_validated_text(parent, **kwargs) -> tuple[str, bool]:
    dialog = ValidatedTextDialog(parent, **kwargs)
    accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
    return dialog.value(), accepted


class StatusDiagnosticsDialog(QtWidgets.QDialog):
    """Non-modal structured camera and display diagnostics."""

    _FIELDS = (
        ("camera", "Camera"),
        ("serial", "Serial number"),
        ("rates", "Frame rates"),
        ("preview", "Preview buffer"),
        ("colormap", "Colormap"),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(i18n.tr("Camera and Display Diagnostics"))
        self.setModal(False)
        self.resize(520, 330)
        self.setMinimumSize(420, 290)
        self._snapshot: dict[str, str] = {}
        self.cells: dict[str, KeyValueCell] = {}

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        heading = QtWidgets.QLabel(i18n.tr("Camera and Display Diagnostics"), self)
        heading.setProperty("uiRole", "sectionTitle")
        root.addWidget(heading)
        description = QtWidgets.QLabel(
            i18n.tr("Current acquisition, rendering, and display state."),
            self,
        )
        description.setProperty("uiRole", "muted")
        root.addWidget(description)

        grid = QtWidgets.QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        for index, (key, caption) in enumerate(self._FIELDS):
            cell = KeyValueCell(caption, i18n.tr("Not available"), self)
            self.cells[key] = cell
            row, column = divmod(index, 2)
            if index == len(self._FIELDS) - 1:
                grid.addWidget(cell, row, 0, 1, 2)
            else:
                grid.addWidget(cell, row, column)
        root.addLayout(grid)
        root.addStretch(1)

        actions = QtWidgets.QHBoxLayout()
        actions.addStretch(1)
        self.copyButton = PushButton(self)
        self.copyButton.setText(i18n.tr("Copy Diagnostics"))
        self.copyButton.clicked.connect(self.copy_diagnostics)
        self.closeButton = PrimaryPushButton(self)
        self.closeButton.setText(i18n.tr("Close"))
        self.closeButton.clicked.connect(self.close)
        actions.addWidget(self.copyButton)
        actions.addWidget(self.closeButton)
        root.addLayout(actions)

    def update_snapshot(self, snapshot: dict[str, str]) -> None:
        self._snapshot = {key: str(value or "").strip() for key, value in snapshot.items()}
        for key, cell in self.cells.items():
            cell.setValue(self._snapshot.get(key) or i18n.tr("Not available"))

    def copy_diagnostics(self) -> None:
        lines = []
        captions = dict(self._FIELDS)
        for key, _caption in self._FIELDS:
            lines.append(f"{i18n.tr(captions[key])}: {self._snapshot.get(key) or i18n.tr('Not available')}")
        QtWidgets.QApplication.clipboard().setText("\n".join(lines))

    def retranslate(self) -> None:
        self.setWindowTitle(i18n.tr("Camera and Display Diagnostics"))
        for cell in self.cells.values():
            cell.retranslate()
        self.copyButton.setText(i18n.tr("Copy Diagnostics"))
        self.closeButton.setText(i18n.tr("Close"))


__all__ = [
    "StatusDiagnosticsDialog",
    "ValidatedTextDialog",
    "add_dialog_actions",
    "prompt_validated_text",
]
