import os
from types import SimpleNamespace

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtCore, QtGui, QtWidgets
from qfluentwidgets import fontFamilies

from modules import frame_pipeline, guifuncs, mpl_compat
from modules.ui.components import (
    FluentTabContainer,
    InfoTipButton,
    LeadingLineEdit,
    ScientificFloatSlider,
    SelectableCard,
    ToolbarCommandButton,
)
from modules.ui.camera_viewport import CameraViewport
from modules.ui.contracts import UI_REQUIRED_OBJECTS, validate_ui_contract
from modules.ui.modern_main import ModernUi

_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def test_modern_ui_builds_complete_layout_contract():
    _app()
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)

    validate_ui_contract(window)
    system_font = QtGui.QFontDatabase.systemFont(
        QtGui.QFontDatabase.SystemFont.GeneralFont
    )
    assert fontFamilies() == [system_font.family()]
    assert all(hasattr(window, name) for name in UI_REQUIRED_OBJECTS)
    assert window.OscillationTabs.count() == 2
    assert window.bottomTabs.count() == 6
    assert [action.menu() for action in window.menubar.actions()] == [
        window.menuFile,
        window.menu_Camera,
        window.menuView,
        window.menuLanguage,
        window.menuGuide,
    ]
    assert window.menuGuide.actions() == [window.actionStartGuidedTour]
    assert window.actionSystemNotifications.isCheckable()
    assert window.actionSystemNotifications.isChecked()
    assert window.actionTestSystemNotification in window.menuFile.actions()
    assert window.notificationMenuSeparatorAfter.isSeparator()
    assert window.ExtraPlotTabs.count() == 1
    assert window.ExtraPlotTabs.tabBar().isHidden()
    assert (
        window.scrollColormap.horizontalScrollBarPolicy()
        == QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    )
    assert window.topSplitter.orientation() == QtCore.Qt.Orientation.Horizontal
    assert window.horizontalSplitter.orientation() == QtCore.Qt.Orientation.Vertical
    assert all(
        hasattr(window, name)
        for name in ("cameraPanel", "signalPanel", "toolsPanel", "fftPanel")
    )
    root_layout = window.mainLayout.layout()
    assert root_layout.indexOf(window.toolbarHost) < root_layout.indexOf(window.mainFrame)
    assert window.captureButton.icon().isNull() is False
    window.resize(1440, 900)
    window.responsiveUi.applyNow()
    window.show()
    _app().processEvents()
    assert window.userLabel.width() >= 48
    assert window.sampleLabel.width() >= 90
    assert window.activePathLabel.width() >= 260
    assert window.colormapGrid.getItemPosition(2) == (0, 2, 1, 1)
    assert (
        window.gist_grayLabel.sizePolicy().horizontalPolicy()
        == QtWidgets.QSizePolicy.Policy.Ignored
    )
    window.resize(800, 600)
    window.responsiveUi.applyNow()
    window.show()
    _app().processEvents()
    assert not window.parentScrollArea.horizontalScrollBar().isVisible()
    assert not window.parentScrollArea.verticalScrollBar().isVisible()
    assert isinstance(window.gainSlider, ScientificFloatSlider)
    assert window.gainSlider.value() == 25.0
    assert isinstance(window.autoscaleCheckbox, ToolbarCommandButton)
    assert window.autoscaleCheckbox.isCheckable()
    assert window.autoscaleCheckbox.height() == 36
    assert not window.autoscaleCheckbox.icon().isNull()
    assert window.colormapGrid.getItemPosition(2) == (1, 0, 1, 1)
    window.close()


def test_fluent_tab_container_supports_dynamic_plot_tabs():
    _app()
    tabs = FluentTabContainer()
    first = QtWidgets.QWidget()
    second = QtWidgets.QWidget()
    assert tabs.addTab(first, "First") == 0
    assert tabs.addTab(second, "Second label", "Second") == 1
    tabs.setDensity("compact")
    assert tabs.tabBar().items[1].text() == "Second"
    tabs.setCurrentIndex(1)
    assert tabs.currentWidget() is second
    assert tabs.indexOf(first) == 0
    tabs.setTabText(1, "Updated")
    assert tabs.tabText(1) == "Updated"
    tabs.removeTab(0)
    assert tabs.count() == 1
    assert tabs.currentWidget() is second
    tabs.close()


def test_leading_line_edit_preserves_start_of_loaded_text():
    _app()
    edit = LeadingLineEdit()
    edit.setText("RHEED intensity calibration")
    assert edit.cursorPosition() == 0
    edit.close()


def test_annotation_editor_reflows_with_window_density():
    _app()
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)

    window.resize(800, 600)
    window.responsiveUi.applyNow()
    assert window.bottomTabs._density == "narrow"
    assert not window.annotationModeBar.isHidden()
    assert not window.annotationEditorScroll.isHidden()
    assert window.annotationPreviewPane.isHidden()

    window.annotationPreviewModeButton.click()
    assert window.annotationEditorScroll.isHidden()
    assert not window.annotationPreviewPane.isHidden()

    window.resize(1440, 900)
    window.responsiveUi.applyNow()
    assert window.bottomTabs._density == "expanded"
    assert window.annotationModeBar.isHidden()
    assert not window.annotationEditorScroll.isHidden()
    assert not window.annotationPreviewPane.isHidden()
    window.close()


def test_information_sections_reflow_without_horizontal_clipping():
    _app()
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)

    window.resize(800, 600)
    window.responsiveUi.applyNow()
    assert (
        window.imageProcessingActionsLayout.direction()
        == QtWidgets.QBoxLayout.Direction.TopToBottom
    )
    assert (
        window.simulationControlLayout.direction()
        == QtWidgets.QBoxLayout.Direction.TopToBottom
    )
    profile = window.profileRows[0]
    assert profile.rowLayout.getItemPosition(profile.rowLayout.indexOf(profile.loadButton))[0] == 1
    spacing_row = window.simulationOscillationRows[0]
    assert window.simulationOscillationGrid.getItemPosition(
        window.simulationOscillationGrid.indexOf(spacing_row[3])
    )[0] == 2

    window.resize(1440, 900)
    window.responsiveUi.applyNow()
    assert (
        window.imageProcessingActionsLayout.direction()
        == QtWidgets.QBoxLayout.Direction.LeftToRight
    )
    assert (
        window.simulationControlLayout.direction()
        == QtWidgets.QBoxLayout.Direction.LeftToRight
    )
    assert profile.rowLayout.getItemPosition(profile.rowLayout.indexOf(profile.loadButton))[0] == 0
    assert window.simulationOscillationGrid.getItemPosition(
        window.simulationOscillationGrid.indexOf(spacing_row[1])
    )[0] == 1
    assert window.livePlotNumPeaks.width() >= window.livePlotNumPeaks.sizeHint().width()
    assert (
        window.livePlotNumPeaks.lineEdit().width()
        >= window.livePlotNumPeaks.lineEdit().fontMetrics().horizontalAdvance("99") + 8
    )
    assert isinstance(window.livePlotPeaksInfoButton, InfoTipButton)
    window.close()


def test_toolbar_groups_related_commands_and_reflows_at_narrow_width():
    app = _app()
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)
    window.resize(1440, 900)
    window.show()
    window.responsiveUi.applyNow()
    app.processEvents()

    assert window.captureCommandGroup.commandLayout.indexOf(window.captureButton) == 0
    assert window.captureCommandGroup.commandLayout.indexOf(window.recordButton) == 1
    assert window.analysisCommandGroup.commandLayout.indexOf(window.liveplotButton) == 0
    assert window.analysisCommandGroup.commandLayout.indexOf(window.fftButton) == 1
    assert window.viewportCommandGroup.commandLayout.indexOf(window.autoscaleCheckbox) == 0
    assert window.viewportCommandGroup.commandLayout.indexOf(window.panViewportButton) == 1
    assert not hasattr(window, "zoomSlider")
    assert window.roiCommandGroup.commandLayout.indexOf(window.drawButton) == 0
    assert window.roiCommandGroup.commandLayout.indexOf(window.moveshapesButton) == 1
    assert window.roiCommandGroup.commandLayout.indexOf(window.rectButton) == 2
    command_layout = window.toolbarCommandLayout
    assert command_layout.getItemPosition(
        command_layout.indexOf(window.viewportCommandGroup)
    )[1] == 0
    assert command_layout.getItemPosition(
        command_layout.indexOf(window.roiCommandGroup)
    )[1] == 2
    assert command_layout.getItemPosition(
        command_layout.indexOf(window.captureCommandGroup)
    )[1] == 3
    assert command_layout.getItemPosition(
        command_layout.indexOf(window.analysisCommandGroup)
    )[1] == 4
    assert command_layout.columnStretch(1) == 1
    assert window.viewportCommandGroup.x() < window.roiCommandGroup.x()
    assert window.analysisCommandGroup.geometry().right() >= (
        window.toolbarCommandHost.width() - command_layout.contentsMargins().right() - 2
    )
    assert window.autoscaleCheckbox.text() == "Auto Scale"
    assert window.drawButton.text() == "Show ROI Boxes"
    assert window.captureButton.text() == "Save Frame"
    assert window.recordButton.text() == "Record Video"
    for name in (
        "autoscaleCheckbox",
        "panViewportButton",
        "drawButton",
        "moveshapesButton",
        "rectButton",
        "captureButton",
        "recordButton",
        "liveplotButton",
        "fftButton",
    ):
        button = getattr(window, name)
        assert isinstance(button, ToolbarCommandButton)
        assert button.text()
        assert button.toolTip()
        assert button.accessibleName() == button.toolTip()
        assert not button.icon().isNull()
        assert button.height() == 36

    window.resize(1024, 720)
    window.responsiveUi.applyNow()
    app.processEvents()
    layout = window.toolbarRootLayout
    session_row = layout.getItemPosition(layout.indexOf(window.toolbarSessionHost))[0]
    command_row = layout.getItemPosition(layout.indexOf(window.toolbarCommandHost))[0]
    assert session_row == 0
    assert command_row == 0

    window.resize(800, 600)
    window.responsiveUi.applyNow()
    app.processEvents()
    session_row = layout.getItemPosition(layout.indexOf(window.toolbarSessionHost))[0]
    command_row = layout.getItemPosition(layout.indexOf(window.toolbarCommandHost))[0]
    assert session_row == 0
    assert command_row == 0
    assert window.autoscaleCheckbox.text() == "Auto"
    assert window.panViewportButton.text() == "Pan"
    assert window.drawButton.text() == "ROIs"
    assert window.captureButton.text() == "Save"
    assert window.recordButton.text() == "Record"
    assert command_layout.getItemPosition(
        command_layout.indexOf(window.viewportCommandGroup)
    )[:2] == (0, 0)
    assert command_layout.getItemPosition(
        command_layout.indexOf(window.roiCommandGroup)
    )[:2] == (0, 4)
    assert command_layout.getItemPosition(
        command_layout.indexOf(window.captureCommandGroup)
    )[:2] == (1, 3)
    assert command_layout.getItemPosition(
        command_layout.indexOf(window.analysisCommandGroup)
    )[:2] == (1, 4)
    assert command_layout.columnStretch(1) == 1
    window.close()


def test_camera_pan_tool_is_exclusive_with_roi_move_and_syncs_auto_scale():
    _app()
    viewport = CameraViewport()
    viewport.resize(800, 600)
    viewport.set_source_shape((400, 800))
    pan_button = QtWidgets.QPushButton()
    pan_button.setCheckable(True)
    move_button = QtWidgets.QPushButton()
    move_button.setCheckable(True)
    auto_button = QtWidgets.QPushButton()
    auto_button.setCheckable(True)
    auto_button.setChecked(True)
    owner = SimpleNamespace(
        cameraViewport=viewport,
        panViewportButton=pan_button,
        moveshapesButton=move_button,
        autoscaleCheckbox=auto_button,
        mainstatus=QtWidgets.QLabel(),
        plotting=False,
        fftButton=None,
    )
    viewport.autoScaleChanged.connect(
        lambda enabled: guifuncs.syncCameraAutoScaleButton(owner, enabled)
    )

    pan_button.setChecked(True)
    guifuncs.setViewportPanMode(owner)
    assert viewport.interaction_mode() == "pan"

    move_button.setChecked(True)
    guifuncs.moveShapes(owner)
    assert not pan_button.isChecked()
    assert viewport.interaction_mode() == "roi_move"

    viewport.zoom_at(QtCore.QPointF(400, 300), 1.15)
    assert not auto_button.isChecked()
    auto_button.setChecked(True)
    guifuncs.setCameraAutoScale(owner)
    assert viewport.is_auto_scale()
    viewport.close()


def test_camera_zoom_render_config_is_capped_at_source_resolution():
    _app()
    scroll_area = QtWidgets.QScrollArea()
    scroll_area.resize(800, 600)
    viewport = CameraViewport()
    viewport.resize(800, 600)
    owner = SimpleNamespace(
        closing=False,
        running=True,
        enableSimulationButton=QtWidgets.QCheckBox(),
        frame_source_shape=(1080, 1920),
        frame_render_config=frame_pipeline.AtomicValue(),
        frame_render_size=None,
        parentScrollArea=scroll_area,
        cameraViewport=viewport,
        cmap=mpl_compat.get_cmap("gist_gray"),
        inverted=False,
        background=None,
        backgroundset=False,
    )
    guifuncs.updateFrameRenderConfig(owner)
    viewport.zoom_at(viewport.content_rect().center(), 1000.0)

    guifuncs.updateFrameRenderConfig(owner)

    config = owner.frame_render_config.get()
    assert config.target_size == (1920, 1080)
    assert scroll_area.widgetResizable()
    assert (
        scroll_area.horizontalScrollBarPolicy()
        == QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    )
    viewport.close()
    scroll_area.close()


def test_selectable_colormap_card_supports_keyboard_activation():
    _app()
    card = SelectableCard()
    activations = []
    card.clicked.connect(lambda: activations.append(True))
    card.setSelected(True)
    assert card.isSelected()

    event = QtGui.QKeyEvent(
        QtCore.QEvent.Type.KeyPress,
        QtCore.Qt.Key.Key_Space,
        QtCore.Qt.KeyboardModifier.NoModifier,
    )
    QtWidgets.QApplication.sendEvent(card, event)
    assert activations == [True]
    card.close()
