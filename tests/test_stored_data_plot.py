import os
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtWidgets  # noqa: E402

from modules import build, guifuncs, utils  # noqa: E402
from modules.ui.modern_main import ModernUi  # noqa: E402


_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def _buffer(values):
    result = utils.FloatArrayBuffer()
    for value in values:
        result.append(value)
    return result


def test_store_data_takes_an_independent_aligned_snapshot():
    times = _buffer([0.0, 1.0, 2.0, 3.0])
    values = _buffer([4.0, 5.0, np.nan])
    owner = SimpleNamespace(stored_data={})

    key = guifuncs.storeData(
        owner,
        {
            "red": {"time": times, "data": values},
            "green": {"time": [], "data": []},
        },
    )

    assert key == "1"
    times.clear()
    values.clear()
    snapshot = owner.stored_data[key]["red"]
    np.testing.assert_array_equal(snapshot["time"], [0.0, 1.0])
    np.testing.assert_array_equal(snapshot["data"], [4.0, 5.0])
    assert not snapshot["time"].flags.writeable
    assert not snapshot["data"].flags.writeable
    assert "green" not in owner.stored_data[key]


def test_store_data_does_not_create_an_empty_dataset():
    owner = SimpleNamespace(stored_data={})

    key = guifuncs.storeData(
        owner,
        {"red": {"time": [], "data": []}},
    )

    assert key is None
    assert owner.stored_data == {}


def _build_plot_window():
    app = _app()
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)
    window.shapes = {}
    window.live_plot_display_enabled = True
    window.fft_plot_display_enabled = True
    window.plot_max_display_points = 5000
    window.fft_max_display_points = 5000
    build.plots(window)
    window.stored_data = {
        "1": {
            "red": {
                "time": np.array([0.0, 1.0, 2.0, 3.0]),
                "data": np.array([1.0, 4.0, 2.0, 7.0]),
            },
            "green": {
                "time": np.array([0.0, 1.0, 2.0, 3.0]),
                "data": np.array([2.0, 3.0, 2.5, 3.5]),
            },
        }
    }
    axes = guifuncs.plotStoredData(window, "1")
    window.OscillationTabs.setCurrentWidget(window.tabOldData)
    window.show()
    app.processEvents()
    return app, window, axes


def test_stored_plot_renders_immediately_and_registers_with_history_page():
    _app_instance, window, axes = _build_plot_window()

    assert axes is not None
    assert window.oldDataStack.currentWidget() is window.oldDataTabs
    assert window.oldDataTabs.currentWidget().plotAxes is axes
    assert guifuncs.activeSignalPlot(window) is axes
    assert axes.current_x_range() == pytest.approx((0.0, 3.0))
    ymin, ymax = axes.current_y_range()
    assert ymin < 1.0
    assert ymax > 7.0

    window.close()


def test_history_auto_buttons_target_only_the_visible_stored_plot():
    app, window, axes = _build_plot_window()
    live_x_before = window.livePlotAxes.current_x_range()
    live_y_before = window.livePlotAxes.current_y_range()

    axes.setXRange(1.0, 2.0)
    axes.setYRange(2.0, 4.0)
    app.processEvents()
    window.livePlotXAutoButton.click()
    app.processEvents()

    assert axes.isAxisAuto("x")
    assert not axes.isAxisAuto("y")
    assert window.livePlotAxes.current_x_range() == live_x_before
    assert window.livePlotAxes.current_y_range() == live_y_before

    window.livePlotAutoRangeButton.click()
    app.processEvents()
    assert axes.isAxisAuto("x")
    assert axes.isAxisAuto("y")
    assert axes.current_x_range() == pytest.approx((0.0, 3.0))

    window.close()


def test_removing_last_history_tab_restores_the_empty_state():
    _app_instance, window, _axes = _build_plot_window()

    guifuncs.removeStoredDataTab(window, 0)

    assert window.oldDataTabs.count() == 0
    assert window.oldDataStack.currentWidget() is window.oldDataEmptyPage
    assert guifuncs.activeSignalPlot(window) is None
    window.close()
