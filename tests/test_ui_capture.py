import os

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtCore, QtGui, QtWidgets

from modules import build, guifuncs
from modules.ui.annotation_preview import contrast_ratio
from modules.ui.modern_main import ModernUi
from scripts.capture_ui_preview import (
    TOOL_TABS,
    _looks_like_frheed_window,
    apply_review_scenario,
    audit_active_tool_page,
    parse_size,
    uses_desktop_compositor_capture,
)

_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def _window():
    _app()
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)
    build.core_ui(window)
    return window


def _close_window(window):
    for name in ("livePlotAxes", "fftPlotAxes"):
        canvas = getattr(getattr(window, name, None), "canvas", None)
        if canvas is not None:
            canvas.close()
    window.close()
    window.deleteLater()
    app = _app()
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    app.processEvents()


def test_review_size_parser_and_edge_case_scenarios():
    assert parse_size("1440x900") == (1440, 900)
    assert "guide" not in TOOL_TABS
    window = _window()

    apply_review_scenario(window, "long-text")
    assert "Molecular-beam epitaxy" in window.annotationFrame.values()["sample"]
    apply_review_scenario(window, "empty")
    assert all(not value for value in window.annotationFrame.values().values())
    apply_review_scenario(window, "low-contrast")
    background, foreground = window.annotationFrame.colors()
    assert contrast_ratio(foreground, background) < 4.5
    window.cameraViewport.resize(800, 600)
    window.cameraViewport.set_source_shape((400, 800))
    apply_review_scenario(window, "camera-zoom-pan")
    assert not window.autoscaleCheckbox.isChecked()
    assert window.panViewportButton.isChecked()
    assert window.cameraViewport.interaction_mode() == "pan"
    _close_window(window)


def test_native_desktop_capture_is_used_for_composited_plot_platforms():
    assert uses_desktop_compositor_capture("darwin")
    assert uses_desktop_compositor_capture("win32")
    assert not uses_desktop_compositor_capture("linux")


def test_capture_validation_rejects_pure_black_or_bright_foreign_surfaces():
    _app()
    black = QtGui.QPixmap(320, 180)
    black.fill(QtCore.Qt.GlobalColor.black)
    assert not _looks_like_frheed_window(black)

    frheed_surface = QtGui.QPixmap(320, 180)
    frheed_surface.fill(QtGui.QColor("#111A24"))
    assert _looks_like_frheed_window(frheed_surface)

    bright = QtGui.QPixmap(320, 180)
    bright.fill(QtCore.Qt.GlobalColor.white)
    assert not _looks_like_frheed_window(bright)


def test_review_scenarios_expose_simulation_and_profile_states():
    window = _window()
    apply_review_scenario(window, "simulation-enabled")
    assert window.enableSimulationButton.isChecked()
    assert window.spacingFrequencySpinbox.isEnabled()
    apply_review_scenario(window, "profile-edit")
    assert window.profileRows[1].nameEdit.text() == "Fast alignment"

    window.resize(800, 600)
    window.show()
    window.responsiveUi.applyNow()
    _app().processEvents()
    assert audit_active_tool_page(window) == []
    assert window.livePlotAxes.height() >= 80
    _close_window(window)


def test_review_scenario_can_present_guided_axis_step():
    window = _window()
    window.resize(1200, 760)
    window.show()

    apply_review_scenario(window, "tour-axis")
    _app().processEvents()
    _app().processEvents()

    controller = window._review_tour
    assert controller.isActive()
    assert controller.steps[controller._index].key == "x_axis"
    assert controller._target is window.livePlotAxes.axisWidget("x")
    controller.shutdown()
    _close_window(window)


def test_recording_toolbar_command_exposes_running_state():
    window = _window()
    window.resize(1440, 900)
    window.responsiveUi.applyNow(force=True)
    window.recording = False
    guifuncs.updateRecordingButton(window)
    assert window.recordButton.text() == "Record Video"
    assert not window.recordButton.isChecked()

    window.recording = True
    guifuncs.updateRecordingButton(window)
    assert window.recordButton.text() == "Stop"
    assert window.recordButton.isChecked()
    assert "finish" in window.recordButton.toolTip()
    _close_window(window)


def test_old_data_review_scenario_creates_a_visible_three_series_history_plot():
    window = _window()
    window.resize(1440, 900)
    window.show()

    apply_review_scenario(window, "old-data")
    _app().processEvents()

    assert window.OscillationTabs.currentWidget() is window.tabOldData
    assert window.oldDataTabs.count() == 1
    axes = window.oldDataTabs.currentWidget().plotAxes
    populated_items = [
        item
        for item in axes.listDataItems()
        if item.bounds() is not None
    ]
    assert len(populated_items) == 3
    assert axes.current_x_range()[1] >= 30.0
    assert window.livePlotAutoRangeButton.isChecked()
    assert window.livePlotXAutoButton.isChecked()
    assert window.livePlotYAutoButton.isChecked()
    _close_window(window)
