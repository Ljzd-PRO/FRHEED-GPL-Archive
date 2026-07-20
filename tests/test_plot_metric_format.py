import numpy as np

from modules import guifuncs


def test_plot_metric_keeps_normal_values_readable():
    assert guifuncs.formatPlotMetric(12.345, "s", decimals=2) == "12.35 s"
    assert guifuncs.formatPlotMetric(0.1254, "Hz", decimals=3) == "0.125 Hz"


def test_plot_metric_uses_scientific_notation_for_extreme_values():
    assert "e+15" in guifuncs.formatPlotMetric(1e15, "s", decimals=2)
    assert "e-09" in guifuncs.formatPlotMetric(1e-9, "Hz", decimals=3)


def test_plot_metric_rejects_non_finite_values():
    assert guifuncs.formatPlotMetric(np.inf, "s") == "-- s"
    assert guifuncs.formatPlotMetric(np.nan, "Hz") == "-- Hz"
    assert guifuncs.formatPlotMetric("invalid", "Hz") == "-- Hz"
