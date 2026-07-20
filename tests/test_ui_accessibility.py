import os

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtCore, QtWidgets

from modules import build
from modules.ui.modern_main import ModernUi

_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def test_primary_viewport_controls_are_discoverable_and_keyboard_accessible():
    app = _app()
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)
    build.core_ui(window)
    window.show()
    app.processEvents()

    assert window.cameraViewport.accessibleName()
    assert "ROI controls" in window.cameraViewport.toolTip()
    assert "wheel" in window.cameraViewport.toolTip().lower()
    assert window.streamToggleButton.accessibleName()
    assert window.streamToggleButton.toolTip()
    assert (
        window.streamToggleButton.focusPolicy()
        == QtCore.Qt.FocusPolicy.StrongFocus
    )
    window.streamToggleButton.setFocus()
    app.processEvents()
    assert window.streamToggleButton.hasFocus()
    assert window.diagnosticsStatusButton.accessibleName()

    # Camera state is mirrored into the Camera panel header instead of being
    # repeated as a second status-bar chip.
    assert window.camerastatus.parentWidget() is None
    assert window.camerastatus not in window.statusbar.findChildren(QtWidgets.QWidget)
    window.close()
