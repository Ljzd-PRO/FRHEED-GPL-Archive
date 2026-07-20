import os

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtWidgets

from modules.ui.dialogs import (
    StatusDiagnosticsDialog,
    ValidatedTextDialog,
    add_dialog_actions,
)


_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def test_validated_text_dialog_blocks_invalid_path_component():
    _app()
    dialog = ValidatedTextDialog(
        None,
        title="Change Sample",
        label="Sample name:",
        validator=lambda value: bool(value) and "/" not in value,
        invalid_message="Invalid sample name.",
    )
    dialog.lineEdit.setText("bad/name")
    assert not dialog.acceptButton.isEnabled()
    assert dialog.validationLabel.text() == "Invalid sample name."

    dialog.lineEdit.setText("GaAs calibration")
    assert dialog.acceptButton.isEnabled()
    assert dialog.validationLabel.text() == ""
    assert dialog.value() == "GaAs calibration"
    dialog.close()


def test_dialog_action_row_has_one_primary_action():
    _app()
    dialog = QtWidgets.QDialog()
    layout = QtWidgets.QVBoxLayout(dialog)
    called = []
    cancel, primary = add_dialog_actions(
        layout,
        dialog,
        primary_text="Connect Selected",
        on_accept=lambda: called.append(True),
    )
    assert cancel.text() == "Cancel"
    assert primary.text() == "Connect Selected"
    assert primary.isDefault()
    primary.click()
    assert called == [True]
    dialog.close()


def test_status_diagnostics_dialog_structures_and_copies_snapshot():
    app = _app()
    dialog = StatusDiagnosticsDialog()
    dialog.update_snapshot({
        "camera": "HikRobot USB",
        "serial": "DA0971723",
        "rates": "Capture 60.0 FPS",
        "preview": "0 skipped",
        "colormap": "Gray",
    })
    assert dialog.cells["camera"].value() == "HikRobot USB"
    assert dialog.cells["serial"].valueLabel.toolTip() == "DA0971723"
    dialog.copy_diagnostics()
    copied = app.clipboard().text()
    assert "Camera: HikRobot USB" in copied
    assert "Serial number: DA0971723" in copied
    dialog.close()
