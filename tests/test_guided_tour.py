import configparser
import os

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
import numpy as np
from PyQt6 import QtCore, QtWidgets

from modules import build, i18n
from modules.ui.guided_tour import (
    CURRENT_GUIDED_TOUR_VERSION,
    GuidedTourController,
)
from modules.ui.modern_main import ModernUi
from modules import utils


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


def _make_window(tmp_path):
    app = _app()
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)
    build.core_ui(window)

    config = configparser.ConfigParser()
    config.read_string(utils._defaultConfigText())
    window.config = config
    window.configfile = str(tmp_path / "config.ini")
    window.cam = object()
    window.camtype = "TestCamera"
    window.recording = False
    window.raw_recording = False
    window.plotting = False
    window.closing = False
    window.running = False
    window.cimg = None
    window.frame_thread = lambda: setattr(window, "running", True)
    for name in GuidedTourController._CAMERA_SETTINGS:
        getattr(window, name).setEnabled(False)

    window.resize(1200, 760)
    window.show()
    app.processEvents()
    return window


def _controller_without_popups(window, monkeypatch):
    controller = GuidedTourController(window)
    monkeypatch.setattr(controller, "_show_current_step", lambda: None)
    monkeypatch.setattr(controller, "_notify", lambda *args, **kwargs: None)
    return controller


def _close_window(window, controller=None):
    if controller is not None and controller.isActive():
        controller.shutdown()
    for name in ("livePlotAxes", "fftPlotAxes"):
        plot = getattr(window, name, None)
        canvas = getattr(plot, "canvas", None)
        if canvas is not None:
            canvas.close()
    window.close()
    window.deleteLater()
    app = _app()
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    app.processEvents()


def test_first_run_skip_marks_tour_seen_and_manual_restart_still_works(
    monkeypatch,
    tmp_path,
):
    window = _make_window(tmp_path)
    controller = _controller_without_popups(window, monkeypatch)

    assert controller.shouldAutoStart()
    assert controller.start(auto=True)
    assert controller.isActive()
    assert window._guided_tour_practice_active
    assert not window.captureButton.isEnabled()

    controller.skip()

    assert not controller.isActive()
    assert not window._guided_tour_practice_active
    assert window.config["Default"]["guided_tour_version"] == str(
        CURRENT_GUIDED_TOUR_VERSION
    )
    assert "guided_tour_version = 1" in (tmp_path / "config.ini").read_text(
        encoding="utf-8"
    )
    assert not controller.shouldAutoStart()
    assert window.captureButton.isEnabled()
    window.actionStartGuidedTour.trigger()
    assert controller.isActive()
    assert not window.actionStartGuidedTour.isEnabled()
    controller.shutdown()
    _close_window(window, controller)


def test_tour_refuses_to_start_while_experiment_work_is_active(monkeypatch, tmp_path):
    window = _make_window(tmp_path)
    controller = GuidedTourController(window)
    notices = []
    monkeypatch.setattr(
        controller,
        "_notify",
        lambda title, content, **kwargs: notices.append((title, content, kwargs)),
    )
    window.plotting = True

    assert not controller.start(auto=False)
    assert not controller.isActive()
    assert notices[0][0] == "Guided tour unavailable"
    _close_window(window, controller)


def test_new_tour_schema_runs_again_after_an_upgrade(monkeypatch, tmp_path):
    window = _make_window(tmp_path)
    window.config["Default"]["guided_tour_version"] = str(
        CURRENT_GUIDED_TOUR_VERSION
    )
    controller = _controller_without_popups(window, monkeypatch)
    assert not controller.shouldAutoStart()

    monkeypatch.setattr(
        "modules.ui.guided_tour.CURRENT_GUIDED_TOUR_VERSION",
        CURRENT_GUIDED_TOUR_VERSION + 1,
    )
    assert controller.shouldAutoStart()
    _close_window(window, controller)


def test_tour_tracks_optional_practice_actions(monkeypatch, tmp_path):
    window = _make_window(tmp_path)
    controller = _controller_without_popups(window, monkeypatch)
    assert controller.start()

    controller.next()
    window.enableSimulationButton.setChecked(True)
    assert "simulation" in controller._completed_steps

    controller.next()
    window.cameraViewport.roiCreated.emit("red", QtCore.QRectF(10, 20, 30, 40))
    assert "roi" in controller._completed_steps

    controller.next()
    window.liveplotButton.setChecked(True)
    assert "roi_plot" in controller._completed_steps

    controller.next()
    window.fftButton.setChecked(True)
    assert "fft" in controller._completed_steps

    controller.next()
    window.livePlotAxes.setXRange(2, 8)
    assert "x_axis" in controller._completed_steps

    controller.next()
    window.livePlotAxes.setYRange(-4, 9)
    assert "y_axis" in controller._completed_steps

    controller.shutdown()
    _close_window(window, controller)


def test_tour_restores_simulation_roi_plot_and_selected_tabs(monkeypatch, tmp_path):
    window = _make_window(tmp_path)
    original_rect = QtCore.QRectF(25, 35, 80, 90)
    shape = window.shapes["red"]
    shape["source_rect"] = QtCore.QRectF(original_rect)
    shape["rect"] = QtCore.QRectF(original_rect)
    shape["fft_freq"] = np.array([0.1, 0.2])
    shape["fft_psd"] = np.array([3.0, 4.0])
    for value in (0.0, 1.0):
        shape["time"].append(value)
    for value in (4.0, 5.0):
        shape["data"].append(value)
    window.bottomTabs.setCurrentIndex(2)
    window.OscillationTabs.setCurrentIndex(1)
    original_live_view = window.livePlotAxes.viewState()
    original_fft_view = window.fftPlotAxes.viewState()
    original_spacing = window.spacingFrequencySpinbox.value()
    window.livePlotTLabel.setText("4.50 s")
    window.fftPlotFLabel.setText("0.220 Hz")

    controller = _controller_without_popups(window, monkeypatch)
    assert controller.start()

    window.enableSimulationButton.setChecked(True)
    window.spacingFrequencySpinbox.setValue(original_spacing + 0.5)
    shape["source_rect"] = QtCore.QRectF(1, 2, 3, 4)
    shape["time"].append(2.0)
    shape["data"].append(99.0)
    shape["fft_freq"] = np.array([9.0])
    shape["fft_psd"] = np.array([8.0])
    window.livePlotTLabel.setText("tour period")
    window.fftPlotFLabel.setText("tour frequency")
    window.livePlotAxes.setXRange(4, 7)
    window.fftPlotAxes.setYRange(-2, 5)

    controller.finish()

    assert not window.enableSimulationButton.isChecked()
    assert window.spacingFrequencySpinbox.value() == pytest.approx(original_spacing)
    assert shape["source_rect"] == original_rect
    assert list(shape["time"]) == [0.0, 1.0]
    assert list(shape["data"]) == [4.0, 5.0]
    assert np.array_equal(shape["fft_freq"], [0.1, 0.2])
    assert np.array_equal(shape["fft_psd"], [3.0, 4.0])
    assert window.livePlotTLabel.text() == "4.50 s"
    assert window.fftPlotFLabel.text() == "0.220 Hz"
    assert window.livePlotAxes.viewState() == original_live_view
    assert window.fftPlotAxes.viewState() == original_fft_view
    assert window.bottomTabs.currentIndex() == 2
    assert window.OscillationTabs.currentIndex() == 1
    _close_window(window, controller)


def test_teaching_tip_and_spotlight_present_and_retranslate(tmp_path):
    app = _app()
    window = _make_window(tmp_path)
    controller = GuidedTourController(window)
    controller._notify = lambda *args, **kwargs: None
    steps = []
    controller.stepChanged.connect(lambda index, key: steps.append((index, key)))

    assert controller.start()
    app.processEvents()
    app.processEvents()

    assert steps[-1] == (0, "welcome")
    assert controller._tip is not None
    assert controller._tip_view.progressLabel.text() == "Step 1 of 9"
    assert controller._tip_view.contentLabel.wordWrap()
    assert controller._tip_view.contentLabel.maximumWidth() == 400
    assert controller._overlay.isVisible()
    assert controller._target is controller._resolve_target("guide_menu")

    i18n.set_language(i18n.SIMPLIFIED_CHINESE)
    controller.retranslate()
    app.processEvents()
    app.processEvents()
    assert controller._tip_view.progressLabel.text() == "第 1 / 9 步"
    assert controller._tip_view.nextButton.text() == "下一步"

    controller.next()
    app.processEvents()
    app.processEvents()
    window.enableSimulationButton.setChecked(True)
    app.processEvents()
    assert controller._tip_view.statusLabel.property("statusRole") == "success"
    assert controller._tip_view.nextButton.isEnabled()

    controller.shutdown()
    app.processEvents()
    assert not controller._overlay.isVisible()
    _close_window(window, controller)
