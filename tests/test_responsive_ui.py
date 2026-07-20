import os

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtWidgets

from modules.ui.components import PanelCard, PanelHeader
from modules.ui.responsive import ResponsiveUiController, UiDensity, density_for_size


_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def test_density_breakpoints_are_stable():
    assert density_for_size(1440, 900) == UiDensity.EXPANDED
    assert density_for_size(1024, 720) == UiDensity.COMPACT
    assert density_for_size(800, 600) == UiDensity.NARROW


def test_controller_emits_only_after_crossing_breakpoint():
    _app()
    window = QtWidgets.QWidget()
    window.resize(1440, 900)
    controller = ResponsiveUiController(window)
    seen = []
    controller.densityChanged.connect(seen.append)
    controller.applyNow()
    controller.applyNow()
    window.resize(1024, 720)
    controller.applyNow()
    assert seen == ["expanded", "compact"]
    window.close()


def test_controller_can_force_initial_geometry_pass():
    _app()
    window = QtWidgets.QWidget()
    window.resize(1024, 720)
    controller = ResponsiveUiController(window)
    seen = []
    controller.densityChanged.connect(seen.append)
    controller.applyNow()
    controller.applyNow(force=True)
    assert seen == ["compact", "compact"]
    window.close()


def test_panel_components_expose_compact_header_contract():
    _app()
    card = PanelCard("Camera", "Connected")
    assert isinstance(card.header, PanelHeader)
    card.header.setMetric("60 FPS")
    card.setDensity("narrow")
    assert card.header.metricLabel.text() == "60 FPS"
    assert card.header.height() == 36
    card.close()


def test_panel_header_hides_secondary_text_when_compact_actions_need_space():
    _app()
    header = PanelHeader("Signal", "ROI intensity")
    header.addActionWidget(QtWidgets.QPushButton("Auto XY", header))

    header.setDensity("compact")
    assert header.subtitleLabel.isHidden()

    header.setDensity("expanded")
    assert not header.subtitleLabel.isHidden()
    header.close()
