import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from modules.fastplot_compat import (  # noqa: E402
    PlotDataItem,
    PlotWidget,
    _MAX_PLOT_COORDINATE,
    _MIN_PLOT_SPAN,
    _axis_drag_zoom_factor,
    _sanitize_plot_range,
)
from modules.qt_compat import QApplication  # noqa: E402


@pytest.fixture
def qt_app():
    app = QApplication.instance() or QApplication([])
    return app


@pytest.fixture
def plot(qt_app):
    widget = PlotWidget()
    yield widget
    widget.deleteLater()


def _assert_range(actual, expected):
    assert actual[0] == pytest.approx(expected[0])
    assert actual[1] == pytest.approx(expected[1])


def test_axis_drag_zoom_factor_is_smooth_and_clamped():
    assert _axis_drag_zoom_factor(50, 100) < 1.0
    assert _axis_drag_zoom_factor(-50, 100) > 1.0
    assert 0.05 <= _axis_drag_zoom_factor(10_000, 100) <= 20.0
    assert 0.05 <= _axis_drag_zoom_factor(-10_000, 100) <= 20.0
    assert 0.05 <= _axis_drag_zoom_factor(-1e300, 1) <= 20.0


def test_sanitize_plot_range_rejects_non_finite_and_extreme_values():
    assert _sanitize_plot_range((float("-inf"), float("inf"))) == (0.0, 1.0)

    minimum, maximum = _sanitize_plot_range((-1e300, 1e300))
    assert minimum == -_MAX_PLOT_COORDINATE
    assert maximum == _MAX_PLOT_COORDINATE

    minimum, maximum = _sanitize_plot_range((1.0, 1.0))
    assert maximum > minimum
    assert maximum - minimum >= _MIN_PLOT_SPAN


def test_repeated_extreme_zoom_stays_within_safe_finite_ranges(plot):
    plot.setXRange(-1, 1)
    plot.setYRange(-1, 1)

    for _ in range(400):
        plot.zoomAxis("x", 20.0, center=0.0)
        plot.zoomAxis("y", 20.0, center=0.0)

    for value_range in (plot.current_x_range(), plot.current_y_range()):
        assert all(np.isfinite(value_range))
        assert min(value_range) >= -_MAX_PLOT_COORDINATE
        assert max(value_range) <= _MAX_PLOT_COORDINATE

    for _ in range(400):
        plot.zoomAxis("x", 0.05, center=0.0)
        plot.zoomAxis("y", 0.05, center=0.0)

    for value_range in (plot.current_x_range(), plot.current_y_range()):
        assert all(np.isfinite(value_range))
        assert value_range[1] - value_range[0] >= _MIN_PLOT_SPAN


def test_axis_ticks_use_compact_scientific_notation_for_large_values(plot):
    axis = plot.axisWidget("x")
    axis.setRange(1e14, 1e15)

    labels = [axis._format_tick(value) for value in axis._ticks()]

    assert labels
    assert all(len(label) <= 12 for label in labels)
    assert any("e" in label for label in labels)


def test_single_axis_auto_flags_are_independent(plot):
    assert plot.isAxisAuto("x")
    assert plot.isAxisAuto("y")

    plot.setXRange(1, 2)
    assert not plot.isAxisAuto("x")
    assert plot.isAxisAuto("y")

    plot.enableAutoRange(axis="x")
    assert plot.isAxisAuto("x")
    assert plot.isAxisAuto("y")

    plot.setYRange(-2, 2)
    assert plot.isAxisAuto("x")
    assert not plot.isAxisAuto("y")

    plot.enableAutoRange()
    assert plot.isAxisAuto("x")
    assert plot.isAxisAuto("y")


def test_zoom_axis_only_changes_requested_range(plot):
    plot.setXRange(0, 10)
    plot.setYRange(-5, 5)

    plot.zoomAxis("x", 0.5, center=5)
    _assert_range(plot.current_x_range(), (2.5, 7.5))
    _assert_range(plot.current_y_range(), (-5, 5))

    plot.zoomAxis("y", 0.5, center=0)
    _assert_range(plot.current_x_range(), (2.5, 7.5))
    _assert_range(plot.current_y_range(), (-2.5, 2.5))


def test_y_auto_range_uses_visible_x_range_when_x_is_manual(plot):
    item = PlotDataItem([0, 1, 2, 3], [0, 100, 0, 0])
    plot.addItem(item)
    plot.update()

    plot.setXRange(2, 3)
    item.setData([0, 1, 2, 3], [0, 100, 0, 0])
    plot.update()

    ymin, ymax = plot.current_y_range()
    assert ymin < 0 < ymax
    assert ymax < 10


def test_programmatic_x_range_keeps_live_scroll_window_for_one_refresh(plot):
    item = PlotDataItem(np.arange(11), np.arange(11))
    plot.addItem(item)
    plot.update()

    plot.setXRange(8, 10, manual=False)
    assert plot.isAxisAuto("x")
    item.setData(np.arange(12), np.arange(12))
    plot.update()

    _assert_range(plot.current_x_range(), (8, 10))

    item.setData(np.arange(13), np.arange(13))
    plot.update()

    _assert_range(plot.current_x_range(), (0, 12))


def test_plot_view_state_and_axis_widgets_support_guided_tour_restore(plot):
    original = plot.viewState()

    plot.setXRange(2, 8)
    plot.setYRange(-4, 12)
    assert plot.axisWidget("x") is plot._x_axis
    assert plot.axisWidget("y") is plot._y_label
    assert plot.viewState() != original

    plot.restoreViewState(original)

    assert plot.viewState() == original
    with pytest.raises(ValueError):
        plot.axisWidget("z")


def test_axis_handle_and_title_regions_do_not_overlap(plot, qt_app):
    plot.resize(720, 420)
    plot.show()
    qt_app.processEvents()

    y_handle = plot.axisWidget("y").handleRect()
    y_label = plot.axisWidget("y").labelRect()
    assert y_handle.right() + 6 <= y_label.left()

    x_handle = plot.axisWidget("x").handleRect()
    x_label = plot.axisWidget("x").labelRect()
    assert x_label.right() + 6 <= x_handle.left()


def test_short_y_axis_elides_title_instead_of_clipping_it(plot, qt_app):
    title = "Intensity (Counts/Pixel)"
    plot.axisWidget("y").setText(title)
    plot.axisWidget("y").resize(58, 72)
    qt_app.processEvents()

    displayed = plot.axisWidget("y").displayText()
    assert displayed != title
    assert displayed.startswith("Int")
    assert title in plot.axisWidget("y").toolTip()


def test_plot_shutdown_is_idempotent(plot):
    plot.shutdown()
    plot.shutdown()
    assert plot._shutdown_complete is True


def test_axis_auto_range_signal_reports_each_independent_axis(plot):
    changes = []
    plot.axisAutoRangeChanged.connect(lambda axis, enabled: changes.append((axis, enabled)))

    plot.setXRange(1, 2)
    plot.setYRange(-1, 1)
    plot.enableAutoRange(axis="x")

    assert ("x", False) in changes
    assert ("y", False) in changes
    assert changes[-1] == ("x", True)
