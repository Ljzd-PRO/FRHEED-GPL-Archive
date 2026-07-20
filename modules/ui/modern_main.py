"""Programmatic modern UI that preserves the established FRHEED layout."""

from __future__ import annotations

from PyQt6 import QtCore, QtGui, QtWidgets
from qfluentwidgets import FluentIcon

from .. import i18n
from ..fastplot_compat import PlotWidget
from .annotation_preview import AnnotationPreview
from .camera_viewport import CameraViewport
from .components import (
    AdaptiveFormSection,
    CheckBox,
    DoubleSpinBox,
    ElidingPathLabel,
    FluentTabContainer,
    InfoTipButton,
    LeadingLineEdit,
    LineEdit,
    MetricBadge,
    PanelCard,
    ProfileRow,
    PrimaryPushButton,
    PushButton,
    QColorComboBox,
    ScientificFloatSlider,
    SelectableCard,
    SpinBox,
    TextEdit,
    ToolbarCommandButton,
    ToolbarCommandGroup,
    ToggleToolButton,
    TransparentToolButton,
)
from .contracts import validate_ui_contract
from .log_viewer import log_icon
from .responsive import ResponsiveUiController
from .scientific_icons import ScientificIcon, scientific_icon
from .theme import TOKENS, apply_modern_theme


def _bind(owner, name: str, widget):
    widget.setObjectName(name)
    setattr(owner, name, widget)
    return widget


def _label(owner, name: str, text: str = "", parent=None, *, muted=False):
    widget = _bind(owner, name, QtWidgets.QLabel(text, parent))
    if muted:
        widget.setProperty("uiRole", "muted")
    return widget


def _button(owner, name: str, text: str, parent=None, *, primary=False):
    widget = PrimaryPushButton(parent) if primary else PushButton(parent)
    widget.setText(text)
    return _bind(owner, name, widget)


def _line(owner, name: str, parent=None):
    line = _bind(owner, name, QtWidgets.QFrame(parent))
    line.setFrameShape(QtWidgets.QFrame.Shape.HLine)
    line.setFrameShadow(QtWidgets.QFrame.Shadow.Plain)
    line.setStyleSheet(f"background: {TOKENS.border}; max-height: 1px;")
    return line


def _command_divider(parent):
    line = QtWidgets.QFrame(parent)
    line.setProperty("uiRole", "commandDivider")
    line.setFrameShape(QtWidgets.QFrame.Shape.VLine)
    return line


def _roi_icon(color=(228, 88, 101)) -> QtGui.QIcon:
    pixmap = QtGui.QPixmap(22, 22)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setPen(QtGui.QPen(QtGui.QColor(*color), 2))
    painter.drawRoundedRect(QtCore.QRectF(3, 3, 16, 16), 2, 2)
    painter.end()
    return QtGui.QIcon(pixmap)


class ModernUi:
    """Build the complete UI without loading Qt Designer XML at runtime."""

    def setupUi(self, window: QtWidgets.QMainWindow) -> None:
        window.setObjectName("mainWindow")
        window.resize(1155, 890)
        window.setMinimumSize(800, 600)
        window.setMouseTracking(True)
        window.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        window.setWindowIcon(QtGui.QIcon(":/icons/icons/updated FRHEED icon png.png"))
        apply_modern_theme(window)

        self._build_menu(window)
        self._build_workspace(window)
        self._build_toolbar(window)
        window.setStatusBar(_bind(window, "statusbar", QtWidgets.QStatusBar(window)))
        window.responsiveUi = ResponsiveUiController(window)
        window.responsiveUi.densityChanged.connect(
            lambda mode: self._apply_density(window, mode)
        )
        window.responsiveUi.applyNow()
        # The first pass runs before the native window has its final geometry.
        # Reapply once on the event loop using the actual splitter dimensions.
        QtCore.QTimer.singleShot(0, lambda: window.responsiveUi.applyNow(force=True))
        i18n.install_language_menu(window, getattr(window, "changeLanguage", None))
        window.menuBar().addMenu(window.menuGuide)
        i18n.retranslate_widget_tree(window)
        validate_ui_contract(window)
        QtCore.QMetaObject.connectSlotsByName(window)

    def _build_menu(self, window) -> None:
        menubar = _bind(window, "menubar", QtWidgets.QMenuBar(window))
        window.setMenuBar(menubar)
        menu_file = _bind(window, "menuFile", QtWidgets.QMenu("&File", menubar))
        menu_camera = _bind(window, "menu_Camera", QtWidgets.QMenu("&Camera", menubar))
        menu_view = _bind(window, "menuView", QtWidgets.QMenu("&View", menubar))
        menu_guide = _bind(window, "menuGuide", QtWidgets.QMenu("&Guide", menubar))
        menubar.addMenu(menu_file)
        menubar.addMenu(menu_camera)
        menubar.addMenu(menu_view)

        def action(name, text, parent=window):
            value = _bind(window, name, QtGui.QAction(text, parent))
            return value

        window.menuChangeDirectory = action("menuChangeDirectory", "Change Base Directory")
        window.menuOpenBaseDirectory = action("menuOpenBaseDirectory", "Open Base Directory")
        window.menuOpenBaseDirectory.setToolTip(
            "Open the configured FRHEED base directory"
        )
        window.menuOpenOutputDirectory = action(
            "menuOpenOutputDirectory", "Open Screenshot/Recording Directory"
        )
        window.menuOpenOutputDirectory.setToolTip(
            "Open the active sample directory where screenshots and videos are saved"
        )
        window.menuExit = action("menuExit", "Exit")
        window.changesourceButton = action("changesourceButton", "Change Source")
        window.actionStartGuidedTour = action(
            "actionStartGuidedTour",
            "Start Guided Tour",
        )
        window.actionShowLiveLogs = action(
            "actionShowLiveLogs",
            "Live Application Logs",
        )
        window.actionShowLiveLogs.setIcon(log_icon(18))
        window.actionShowLiveLogs.setShortcut(QtGui.QKeySequence("Ctrl+Shift+L"))
        window.actionShowLiveLogs.setToolTip("Open live application logs")
        window.actionSystemNotifications = action(
            "actionSystemNotifications",
            "System Notifications",
        )
        window.actionSystemNotifications.setCheckable(True)
        window.actionSystemNotifications.setChecked(True)
        window.actionTestSystemNotification = action(
            "actionTestSystemNotification",
            "Send Test Notification",
        )
        window.actionSimulate_RHEED = action("actionSimulate_RHEED", "Simulate RHEED")
        for name, text in (
            ("action_Capture", "Capture"), ("action_Record", "Record"),
            ("action_FFT", "FFT"), ("action_Replot", "Replot"),
            ("action_Add_rectangle", "Add Rectangle"),
            ("action_Colormap_2", "Colormap"),
        ):
            action(name, text)
        menu_file.addAction(window.menuOpenBaseDirectory)
        menu_file.addAction(window.menuOpenOutputDirectory)
        menu_file.addAction(window.menuChangeDirectory)
        menu_file.addSeparator()
        menu_file.addAction(window.actionSystemNotifications)
        menu_file.addAction(window.actionTestSystemNotification)
        window.notificationMenuSeparatorAfter = menu_file.addSeparator()
        menu_file.addAction(window.menuExit)
        menu_camera.addAction(window.changesourceButton)
        menu_view.addAction(window.actionShowLiveLogs)
        menu_guide.addAction(window.actionStartGuidedTour)

    def _build_workspace(self, window) -> None:
        main_layout_widget = _bind(window, "mainLayout", QtWidgets.QWidget(window))
        window.setCentralWidget(main_layout_widget)
        root = QtWidgets.QVBoxLayout(main_layout_widget)
        root.setContentsMargins(6, 6, 6, 0)
        root.setSpacing(6)

        toolbar_host = _bind(window, "toolbarHost", QtWidgets.QWidget(main_layout_widget))
        toolbar_host.setProperty("uiRole", "toolbar")
        root.addWidget(toolbar_host)

        main_frame = _bind(window, "mainFrame", QtWidgets.QWidget(main_layout_widget))
        workspace_layout = QtWidgets.QVBoxLayout(main_frame)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        root.addWidget(main_frame, 1)

        outer = _bind(window, "horizontalSplitter", QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical, main_frame))
        outer.setHandleWidth(6)
        workspace_layout.addWidget(outer)

        self._build_top_workspace(window, outer)
        self._build_bottom_workspace(window, outer)
        outer.setStretchFactor(0, 3)
        outer.setStretchFactor(1, 2)
        outer.setSizes([510, 330])

    def _build_top_workspace(self, window, outer) -> None:
        top_widget = _bind(window, "topWidget", QtWidgets.QWidget(outer))
        layout = QtWidgets.QVBoxLayout(top_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        top_splitter = _bind(window, "topSplitter", QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal, top_widget))
        top_splitter.setHandleWidth(6)
        layout.addWidget(top_splitter)

        camera_card = _bind(window, "cameraPanel", PanelCard("CAMERA", "Live viewport", top_splitter))
        parent_scroll = _bind(window, "parentScrollArea", QtWidgets.QScrollArea(camera_card.body))
        parent_scroll.setWidgetResizable(True)
        parent_scroll.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        parent_scroll.setMinimumSize(160, 120)
        parent_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        parent_scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        parent_frame = _bind(window, "parentFrame", QtWidgets.QWidget())
        parent_frame.setMinimumSize(1, 1)
        parent_frame_layout = QtWidgets.QVBoxLayout(parent_frame)
        parent_frame_layout.setContentsMargins(0, 0, 0, 0)
        parent_frame_layout.setSpacing(0)
        parent_scroll.setWidget(parent_frame)
        viewport = _bind(window, "cameraViewport", CameraViewport(parent_frame))
        parent_frame_layout.addWidget(viewport)
        window.cameraCanvas = viewport
        window.drawCanvas = viewport
        camera_card.setContentWidget(parent_scroll)

        signal_card = _bind(window, "signalPanel", PanelCard("SIGNAL", "ROI intensity", top_splitter))
        oscillation_tabs = _bind(window, "OscillationTabs", FluentTabContainer(signal_card.body))
        self._build_live_data(window, oscillation_tabs)
        self._build_old_data(window, oscillation_tabs)
        signal_card.setContentWidget(oscillation_tabs)
        top_splitter.addWidget(camera_card)
        top_splitter.addWidget(signal_card)
        top_splitter.setStretchFactor(0, 3)
        top_splitter.setStretchFactor(1, 2)
        top_splitter.setSizes([690, 450])

    def _build_live_data(self, window, tabs) -> None:
        page = _bind(window, "tabLiveData", QtWidgets.QWidget())
        grid = _bind(window, "gridLayout_6", QtWidgets.QGridLayout(page))
        grid.setContentsMargins(8, 8, 8, 6)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)

        window.livePlotFreqLabel = _label(window, "livePlotFreqLabel", "Live ROI intensity", page)
        window.livePlotFreqLabel.setProperty("uiRole", "sectionTitle")

        peaks_badge = _bind(window, "livePlotPeaksBadge", QtWidgets.QWidget(page))
        peaks_badge.setProperty("uiRole", "metricBadge")
        peaks_layout = QtWidgets.QHBoxLayout(peaks_badge)
        peaks_layout.setContentsMargins(8, 4, 8, 4)
        peaks_layout.setSpacing(7)
        window.numpeaks1Label = _label(window, "numpeaks1Label", "Peaks", peaks_badge, muted=True)
        peaks = _bind(window, "livePlotNumPeaks", SpinBox(peaks_badge))
        peaks.setRange(1, 99)
        peaks.setValue(10)
        peaks.setKeyboardTracking(False)
        peaks.setMinimumWidth(max(132, peaks.sizeHint().width() + 8))
        peaks.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Minimum,
            QtWidgets.QSizePolicy.Policy.Fixed,
        )
        peaks_info = _bind(
            window,
            "livePlotPeaksInfoButton",
            InfoTipButton(
                "How peak count works",
                "Click the live ROI plot twice to place two guide lines. Peak count is the number of oscillation periods between them; frequency = peak count / time interval. Shift-click the plot to clear the guide lines.",
                peaks_badge,
            ),
        )
        peaks_layout.addWidget(window.numpeaks1Label)
        peaks_layout.addWidget(peaks)
        peaks_layout.addWidget(peaks_info)

        period_badge = _bind(window, "livePlotPeriodBadge", MetricBadge("Period", "", page))
        window.livePlotTEqualsLabel = period_badge.captionLabel
        window.livePlotTEqualsLabel.setObjectName("livePlotTEqualsLabel")
        window.livePlotTLabel = period_badge.valueLabel
        window.livePlotTLabel.setObjectName("livePlotTLabel")

        metrics_host = _bind(window, "livePlotMetricsHost", QtWidgets.QWidget(page))
        metrics_layout = QtWidgets.QGridLayout(metrics_host)
        metrics_layout.setContentsMargins(0, 0, 0, 0)
        metrics_layout.setHorizontalSpacing(6)
        metrics_layout.setVerticalSpacing(4)
        window.livePlotMetricsLayout = metrics_layout
        metrics_layout.addWidget(window.livePlotFreqLabel, 0, 0)
        metrics_layout.addWidget(peaks_badge, 0, 1)
        metrics_layout.addWidget(period_badge, 0, 2)
        metrics_layout.setColumnStretch(0, 1)
        grid.addWidget(metrics_host, 0, 0, 1, 3)

        axes = _bind(window, "livePlotAxes", PlotWidget(page))
        grid.addWidget(axes, 1, 0, 1, 3)
        grid.setRowStretch(1, 1)
        tabs.addTab(page, "LiveData")

    def _build_old_data(self, window, tabs) -> None:
        page = _bind(window, "tabOldData", QtWidgets.QWidget())
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)

        history_stack = _bind(window, "oldDataStack", QtWidgets.QStackedWidget(page))
        empty_page = _bind(window, "oldDataEmptyPage", QtWidgets.QWidget(history_stack))
        empty_layout = QtWidgets.QVBoxLayout(empty_page)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.addStretch(1)
        empty_label = _bind(
            window,
            "oldDataEmptyState",
            QtWidgets.QLabel(
                i18n.tr(
                    "No historical ROI data yet. Start and stop ROI Plot to create a snapshot."
                ),
                empty_page,
            ),
        )
        empty_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        empty_label.setWordWrap(True)
        empty_label.setProperty("uiRole", "muted")
        empty_layout.addWidget(empty_label)
        empty_layout.addStretch(1)

        old_tabs = _bind(window, "oldDataTabs", FluentTabContainer(history_stack))
        old_tabs.setTabsClosable(True)
        old_tabs.setMovable(True)
        old_tabs.setScrollable(True)
        history_stack.addWidget(empty_page)
        history_stack.addWidget(old_tabs)
        history_stack.setCurrentWidget(empty_page)
        layout.addWidget(history_stack)
        tabs.addTab(page, "OldData")

    def _build_bottom_workspace(self, window, outer) -> None:
        bottom_widget = _bind(window, "bottomWidget", QtWidgets.QWidget(outer))
        layout = QtWidgets.QVBoxLayout(bottom_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = _bind(window, "bottomScrollArea", QtWidgets.QScrollArea(bottom_widget))
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = _bind(window, "bottomScrollAreaLayout", QtWidgets.QWidget())
        host_layout = QtWidgets.QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        splitter = _bind(window, "bottomSplitter", QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal, host))
        splitter.setHandleWidth(6)
        host_layout.addWidget(splitter)
        scroll.setWidget(host)
        layout.addWidget(scroll)

        tools_card = _bind(window, "toolsPanel", PanelCard("TOOLS", "Experiment controls", splitter))
        bottom_tabs = _bind(window, "bottomTabs", FluentTabContainer(tools_card.body))
        self._build_annotation_tab(window, bottom_tabs)
        self._build_camera_settings_tab(window, bottom_tabs)
        self._build_colormap_tab(window, bottom_tabs)
        self._build_timer_tab(window, bottom_tabs)
        self._build_notes_tab(window, bottom_tabs)
        self._build_simulation_tab(window, bottom_tabs)

        tools_card.setContentWidget(bottom_tabs)

        fft_card = _bind(window, "fftPanel", PanelCard("SPECTRUM", "Frequency domain", splitter))
        extra_tabs = _bind(window, "ExtraPlotTabs", FluentTabContainer(fft_card.body))
        self._build_fft_tab(window, extra_tabs)
        extra_tabs.setSingleTabBarHidden(True)
        fft_card.setContentWidget(extra_tabs)
        splitter.addWidget(tools_card)
        splitter.addWidget(fft_card)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([570, 570])

    def _build_annotation_tab(self, window, tabs) -> None:
        page = _bind(window, "tabAnnotate", QtWidgets.QWidget())
        root = QtWidgets.QVBoxLayout(page)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        mode_bar = _bind(window, "annotationModeBar", QtWidgets.QWidget(page))
        mode_layout = QtWidgets.QHBoxLayout(mode_bar)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(6)
        edit_mode = _button(window, "annotationEditModeButton", "Edit", mode_bar)
        preview_mode = _button(window, "annotationPreviewModeButton", "Preview", mode_bar)
        for button in (edit_mode, preview_mode):
            button.setCheckable(True)
            mode_layout.addWidget(button)
        mode_layout.addStretch(1)
        mode_group = QtWidgets.QButtonGroup(page)
        mode_group.setExclusive(True)
        mode_group.addButton(edit_mode)
        mode_group.addButton(preview_mode)
        edit_mode.setChecked(True)
        window.annotationModeGroup = mode_group
        root.addWidget(mode_bar)

        content = _bind(window, "annotationContent", QtWidgets.QWidget(page))
        content_layout = QtWidgets.QHBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(8)
        root.addWidget(content, 1)

        edit_frame = _bind(window, "annoeditFrame", QtWidgets.QWidget(page))
        editor_grid = QtWidgets.QGridLayout(edit_frame)
        editor_grid.setContentsMargins(0, 0, 0, 0)
        editor_grid.setHorizontalSpacing(6)
        editor_grid.setVerticalSpacing(4)
        window.annotationEditorGrid = editor_grid
        window.annotationFieldLabels = {}
        window.annotationFieldWidgets = {}
        for name, title in (
            ("setSampleName", "Sample"), ("setOrientation", "Orientation"),
            ("setGrowthLayer", "Growth Layer"), ("setMisc", "Notes"),
        ):
            field = QtWidgets.QWidget(edit_frame)
            field_layout = QtWidgets.QVBoxLayout(field)
            field_layout.setContentsMargins(0, 0, 0, 0)
            field_layout.setSpacing(3)
            edit = _bind(window, name, LeadingLineEdit(field))
            edit.setMinimumWidth(80)
            edit.setClearButtonEnabled(True)
            edit.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
            label = QtWidgets.QLabel(title, field)
            label.setProperty("uiRole", "muted")
            label.setBuddy(edit)
            field_layout.addWidget(label)
            field_layout.addWidget(edit)
            window.annotationFieldLabels[name] = label
            window.annotationFieldWidgets[name] = field

        color_widget = QtWidgets.QWidget(edit_frame)
        color_layout = QtWidgets.QVBoxLayout(color_widget)
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_layout.setSpacing(3)
        color_row = QtWidgets.QHBoxLayout()
        color_row.setContentsMargins(0, 0, 0, 0)
        color_row.setSpacing(6)
        color_row.addWidget(QtWidgets.QLabel("Background"))
        bg_combo = _bind(window, "annobgcolorButton", QColorComboBox(color_widget))
        bg_combo.setUserColorsAllowed(True)
        bg_combo.addColors([
            QtGui.QColor(TOKENS.background), QtGui.QColor(TOKENS.surface),
            QtGui.QColor("#000000"), QtGui.QColor("#FFFFFF"),
        ])
        bg_combo.setCurrentColor(QtGui.QColor(TOKENS.surface))
        color_row.addWidget(bg_combo)
        color_row.addWidget(QtWidgets.QLabel("Text"))
        text_combo = _bind(window, "annotextcolorButton", QColorComboBox(color_widget))
        text_combo.setUserColorsAllowed(True)
        text_combo.addColors([
            QtGui.QColor(TOKENS.text), QtGui.QColor(TOKENS.muted),
            QtGui.QColor(TOKENS.accent), QtGui.QColor("#FFFFFF"),
        ])
        text_combo.setCurrentColor(QtGui.QColor(TOKENS.text))
        color_row.addWidget(text_combo)
        contrast_label = _bind(window, "annotationContrastLabel", QtWidgets.QLabel("", color_widget))
        contrast_label.setProperty("uiRole", "muted")
        contrast_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        color_layout.addLayout(color_row)
        color_layout.addWidget(contrast_label)
        window.annotationColorsWidget = color_widget

        editor_scroll = _bind(window, "annotationEditorScroll", QtWidgets.QScrollArea(content))
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor_scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        editor_scroll.setWidget(edit_frame)
        content_layout.addWidget(editor_scroll, 1)

        scroll = _bind(window, "annotationScrollArea", QtWidgets.QScrollArea(page))
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        preview_host = _bind(window, "scrollAreaWidgetContents", QtWidgets.QWidget())
        preview_layout = QtWidgets.QVBoxLayout(preview_host)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview = _bind(window, "annotationFrame", AnnotationPreview(preview_host))
        for name, key in (
            ("annotateSampleName", "sample"),
            ("annotateOrientation", "orientation"),
            ("annotateLayer", "growth_layer"),
            ("annotateMisc", "notes"),
        ):
            value_label = preview.value_label(key)
            value_label.setObjectName(name)
            setattr(window, name, value_label)
        preview_layout.addWidget(preview)
        scroll.setWidget(preview_host)
        window.annotationPreviewPane = scroll
        content_layout.addWidget(scroll, 1)
        edit_mode.clicked.connect(lambda: self._show_annotation_panel(window, "edit"))
        preview_mode.clicked.connect(lambda: self._show_annotation_panel(window, "preview"))
        preview.contrastChanged.connect(lambda ratio: self._update_annotation_contrast(window, ratio))
        self._layout_annotation_editor(window, "expanded")
        tabs.addTab(page, "Annotate", "Anno")

    def _show_annotation_panel(self, window, panel: str) -> None:
        window.annotationActivePanel = "preview" if panel == "preview" else "edit"
        if getattr(window.responsiveUi, "mode", None) is None:
            return
        mode = window.responsiveUi.mode.value
        self._apply_annotation_panel_visibility(window, mode)

    def _apply_annotation_panel_visibility(self, window, mode: str) -> None:
        expanded = mode == "expanded"
        active = getattr(window, "annotationActivePanel", "edit")
        window.annotationModeBar.setVisible(not expanded)
        window.annotationEditorScroll.setVisible(expanded or active == "edit")
        window.annotationPreviewPane.setVisible(expanded or active == "preview")
        window.annotationEditModeButton.setChecked(active == "edit")
        window.annotationPreviewModeButton.setChecked(active == "preview")

    def _update_annotation_contrast(self, window, ratio: float) -> None:
        if ratio >= 4.5:
            source = "Good contrast ({ratio:.1f}:1)"
            role = "success"
        else:
            source = "Low contrast ({ratio:.1f}:1)"
            role = "warning"
        i18n.set_text(window.annotationContrastLabel, source, ratio=ratio)
        window.annotationContrastLabel.setProperty("statusRole", role)
        window.annotationContrastLabel.style().unpolish(window.annotationContrastLabel)
        window.annotationContrastLabel.style().polish(window.annotationContrastLabel)

    def _layout_annotation_editor(self, window, mode: str) -> None:
        grid = window.annotationEditorGrid
        while grid.count():
            grid.takeAt(0)
        names = ("setSampleName", "setOrientation", "setGrowthLayer", "setMisc")
        columns = 1 if mode == "narrow" else 2
        for index, name in enumerate(names):
            row, column = divmod(index, columns)
            grid.addWidget(window.annotationFieldWidgets[name], row, column)
        color_row = (len(names) + columns - 1) // columns
        grid.addWidget(window.annotationColorsWidget, color_row, 0, 1, columns)
        for column in range(2):
            grid.setColumnStretch(column, 1 if column < columns else 0)
        self._apply_annotation_panel_visibility(window, mode)

    def _build_camera_settings_tab(self, window, tabs) -> None:
        page = _bind(window, "tabImagesettings", QtWidgets.QWidget())
        page_layout = QtWidgets.QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        settings_host = QtWidgets.QWidget(scroll)
        scroll.setWidget(settings_host)
        page_layout.addWidget(scroll)
        root = QtWidgets.QVBoxLayout(settings_host)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)
        window.settingsSections = []

        processing_section = AdaptiveFormSection(
            "Image Processing",
            "Preview transformations do not change raw frame analysis.",
            settings_host,
        )
        window.settingsSections.append(processing_section)
        image_actions = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight)
        image_actions.setContentsMargins(0, 0, 0, 0)
        image_actions.setSpacing(7)
        window.imageProcessingActionsLayout = image_actions
        image_actions.addWidget(_button(window, "invertButton", "Invert Image", page))
        image_actions.addWidget(_button(window, "backgroundButton", "Set Background", page))
        clear_bg = _button(window, "clearbgButton", "No Background Set", page)
        clear_bg.setEnabled(False)
        image_actions.addWidget(clear_bg)
        processing_section.contentLayout.addLayout(image_actions)
        root.addWidget(processing_section)

        camera_section = AdaptiveFormSection(
            "Camera Parameters",
            "Available ranges come from the connected camera.",
            settings_host,
        )
        window.settingsSections.append(camera_section)
        settings = QtWidgets.QGridLayout()
        settings.setHorizontalSpacing(8)
        settings.setVerticalSpacing(7)
        exposure_label = _label(window, "exposuretimeLabel", "Exposure", page, muted=True)
        exposure = _bind(window, "changeExposure", DoubleSpinBox(page))
        exposure.setRange(0.25, 100.0)
        exposure.setDecimals(3)
        exposure.setSuffix(" ms")
        settings.addWidget(exposure_label, 0, 0)
        settings.addWidget(exposure, 0, 1)

        controls = (
            ("gain", "Gain", 0.0, 47.99, 25.0),
            ("gamma", "Gamma", 0.25, 4.0, 0.6),
            ("blacklevel", "Black Level", -5.0, 10.0, 0.0),
        )
        for row, (prefix, title, minimum, maximum, value) in enumerate(controls, 1):
            label = _label(window, f"{prefix}Label", title, page, muted=True)
            slider = _bind(window, f"{prefix}Slider", ScientificFloatSlider(page, decimals=2))
            slider.setRange(minimum, maximum)
            slider.setSingleStep(0.01)
            slider.setValue(value)
            value_label = _label(window, f"{prefix}Value_Label", f"{value:.2f}", page)
            value_label.hide()
            settings.addWidget(label, row, 0)
            settings.addWidget(slider, row, 1)
        settings.setColumnStretch(1, 1)
        camera_section.contentLayout.addLayout(settings)

        defaults_section = AdaptiveFormSection(
            "Defaults",
            "Use the current camera values when this camera type reconnects.",
            settings_host,
        )
        window.settingsSections.append(defaults_section)
        default_button = _button(
            window,
            "defaultconditionsButton",
            "Set Default Conditions",
            page,
            primary=True,
        )
        defaults_section.contentLayout.addWidget(default_button)
        root.addWidget(camera_section)
        root.addWidget(defaults_section)

        profiles_section = AdaptiveFormSection(
            "Profiles",
            "Load a saved setup or replace it with the current values.",
            settings_host,
        )
        window.settingsSections.append(profiles_section)
        profile_layout = _bind(window, "profileLayout", QtWidgets.QVBoxLayout())
        profile_layout.setContentsMargins(0, 0, 0, 0)
        profile_layout.setSpacing(6)
        window.profileRows = []
        for row in range(1, 4):
            profile_row = ProfileRow(row, profiles_section)
            window.profileRows.append(profile_row)
            _bind(window, f"editProfile{row}Name", profile_row.nameEdit)
            _bind(window, f"loadProfile{row}", profile_row.loadButton)
            _bind(window, f"saveProfile{row}", profile_row.saveButton)
            profile_layout.addWidget(profile_row)
        profiles_section.contentLayout.addLayout(profile_layout)
        root.addWidget(profiles_section)
        root.addStretch(1)
        tabs.addTab(page, "Image Settings", "Setup")

    def _build_colormap_tab(self, window, tabs) -> None:
        page = _bind(window, "colormapTab", QtWidgets.QWidget())
        page_layout = QtWidgets.QVBoxLayout(page)
        page_layout.setContentsMargins(4, 4, 4, 4)
        scroll = _bind(window, "scrollColormap", QtWidgets.QScrollArea(page))
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = _bind(window, "colormapLayout", QtWidgets.QWidget())
        grid = QtWidgets.QGridLayout(host)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(6)
        window.colormapGrid = grid
        window.colormapCards = []
        window.colormapCardByKey = {}
        maps = (
            ("gist_gray", "Gray"), ("frheed_green", "Green"), ("hot", "Hot"),
            ("plasma", "Plasma"), ("seismic", "Seismic"), ("hsv", "HSV"),
            ("viridis", "Viridis"), ("cividis", "Cividis"), ("magma", "Magma"),
            ("inferno", "Inferno"), ("gist_stern", "Stern"), ("ocean", "Ocean"),
            ("gist_earth", "Earth"), ("terrain", "Terrain"), ("jet", "Jet"),
            ("nipy_spectral", "Spectral"), ("cubehelix", "Helix"),
        )
        for index, (key, text) in enumerate(maps):
            row, column = divmod(index, 3)
            card = SelectableCard(host)
            card.setAccessibleName(i18n.tr("Select {name} colormap", name=text))
            card_layout = QtWidgets.QVBoxLayout(card)
            card_layout.setContentsMargins(6, 6, 6, 6)
            preview = _label(window, f"{key}Label", "", card)
            preview.setMinimumWidth(0)
            preview.setFixedHeight(24)
            preview.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Ignored,
                QtWidgets.QSizePolicy.Policy.Fixed,
            )
            preview.setScaledContents(True)
            card_layout.addWidget(preview)
            button = _button(window, f"{key}Button", text, card)
            card.clicked.connect(button.click)
            card_layout.addWidget(button)
            grid.addWidget(card, row, column)
            window.colormapCards.append(card)
            window.colormapCardByKey[key] = card
        window.colormapCardByKey["gist_gray"].setSelected(True)
        scroll.setWidget(host)
        page_layout.addWidget(scroll)
        tabs.addTab(page, "Colormap", "Color")

    def _layout_colormap_cards(self, window, mode: str) -> None:
        grid = window.colormapGrid
        while grid.count():
            grid.takeAt(0)
        columns = 3 if mode == "expanded" else 2
        for index, card in enumerate(window.colormapCards):
            row, column = divmod(index, columns)
            grid.addWidget(card, row, column)
        for column in range(3):
            grid.setColumnStretch(column, 1 if column < columns else 0)

    def _build_timer_tab(self, window, tabs) -> None:
        page = _bind(window, "tabTimer", QtWidgets.QWidget())
        page_layout = QtWidgets.QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        timer_host = QtWidgets.QWidget(scroll)
        scroll.setWidget(timer_host)
        page_layout.addWidget(scroll)
        root = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight, timer_host)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(12)
        window.timerCardsLayout = root

        stopwatch_card = QtWidgets.QWidget(page)
        stopwatch_card.setProperty("uiRole", "surface")
        stopwatch_layout = QtWidgets.QVBoxLayout(stopwatch_card)
        title = QtWidgets.QLabel("Stopwatch")
        title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        title.setProperty("uiRole", "sectionTitle")
        stopwatch_layout.addWidget(title)
        stopwatch = _bind(window, "stopwatchScreen", QtWidgets.QLCDNumber(stopwatch_card))
        stopwatch.setDigitCount(11)
        stopwatch.setSegmentStyle(QtWidgets.QLCDNumber.SegmentStyle.Flat)
        stopwatch_layout.addWidget(stopwatch)
        stopwatch_buttons = QtWidgets.QHBoxLayout()
        start_sw = _button(window, "startstopwatchButton", "Start", stopwatch_card, primary=True)
        start_sw.setCheckable(True)
        reset_sw = _button(window, "resetstopwatchButton", "Reset", stopwatch_card)
        reset_sw.setEnabled(False)
        stopwatch_buttons.addWidget(start_sw)
        stopwatch_buttons.addWidget(reset_sw)
        stopwatch_layout.addLayout(stopwatch_buttons)
        root.addWidget(stopwatch_card, 1)

        timer_card = QtWidgets.QWidget(page)
        timer_card.setProperty("uiRole", "surface")
        timer_layout = QtWidgets.QVBoxLayout(timer_card)
        timer_title = QtWidgets.QLabel("Timer")
        timer_title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        timer_title.setProperty("uiRole", "sectionTitle")
        timer_layout.addWidget(timer_title)
        timer = _bind(window, "timerScreen", QtWidgets.QLCDNumber(timer_card))
        timer.setDigitCount(11)
        timer.setSegmentStyle(QtWidgets.QLCDNumber.SegmentStyle.Flat)
        timer_layout.addWidget(timer)
        values = QtWidgets.QHBoxLayout()
        for name, title, maximum in (
            ("setHours", "Hours", 10), ("setMinutes", "Minutes", 59),
            ("setSeconds", "Seconds", 59),
        ):
            column = QtWidgets.QVBoxLayout()
            spin = _bind(window, name, SpinBox(timer_card))
            spin.setRange(0, maximum)
            spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            column.addWidget(spin)
            caption = QtWidgets.QLabel(title)
            caption.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            column.addWidget(caption)
            values.addLayout(column)
        timer_layout.addLayout(values)
        timer_buttons = QtWidgets.QHBoxLayout()
        start_timer = _button(window, "starttimerButton", "Start", timer_card, primary=True)
        start_timer.setCheckable(True)
        start_timer.setEnabled(False)
        reset_timer = _button(window, "resettimerButton", "Reset", timer_card)
        reset_timer.setEnabled(False)
        timer_buttons.addWidget(start_timer)
        timer_buttons.addWidget(reset_timer)
        timer_layout.addLayout(timer_buttons)
        root.addWidget(timer_card, 1)
        window.timerCards = (stopwatch_card, timer_card)
        tabs.addTab(page, "Timer")

    def _build_notes_tab(self, window, tabs) -> None:
        page = _bind(window, "tabNotes", QtWidgets.QWidget())
        root = QtWidgets.QVBoxLayout(page)
        root.setContentsMargins(8, 8, 8, 8)
        heading = QtWidgets.QLabel("Experiment Notes", page)
        heading.setProperty("uiRole", "sectionTitle")
        root.addWidget(heading)
        note = _bind(window, "noteEntry", TextEdit(page))
        note.setPlaceholderText("Record experiment notes here...")
        root.addWidget(note, 1)
        actions = QtWidgets.QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(_button(window, "clearnotesButton", "Clear", page))
        actions.addWidget(_button(window, "savenotesButton", "Save Notes", page, primary=True))
        root.addLayout(actions)
        tabs.addTab(page, "Notes")

    def _build_simulation_tab(self, window, tabs) -> None:
        page = _bind(window, "simulationTab", QtWidgets.QWidget())
        page_layout = QtWidgets.QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        simulation_host = QtWidgets.QWidget(scroll)
        scroll.setWidget(simulation_host)
        page_layout.addWidget(scroll)
        grid = _bind(window, "gridLayout_30", QtWidgets.QGridLayout(simulation_host))
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setHorizontalSpacing(0)
        grid.setVerticalSpacing(8)
        window.simulationSections = []

        control_section = AdaptiveFormSection(
            "Simulation Control",
            "Use the synthetic RHEED source without changing analysis tools.",
            simulation_host,
        )
        window.simulationSections.append(control_section)
        control_layout = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight)
        control_layout.setContentsMargins(0, 0, 0, 0)
        control_layout.setSpacing(7)
        window.simulationControlLayout = control_layout
        enable = _button(window, "enableSimulationButton", "Enable RHEED Simulation", page, primary=True)
        enable.setCheckable(True)
        shutter = _button(window, "simulatedShutterButton", "Open RHEED Shutter", page)
        shutter.setCheckable(True)
        shutter.setEnabled(False)
        control_layout.addWidget(enable, 1)
        control_layout.addWidget(shutter, 1)
        control_section.contentLayout.addLayout(control_layout)
        grid.addWidget(control_section, 0, 0)

        oscillation_section = AdaptiveFormSection(
            "Oscillation Parameters",
            "Enable synthetic spacing or intensity oscillations independently.",
            simulation_host,
        )
        window.simulationSections.append(oscillation_section)
        oscillation_grid = QtWidgets.QGridLayout()
        oscillation_grid.setContentsMargins(0, 0, 0, 0)
        oscillation_grid.setHorizontalSpacing(8)
        oscillation_grid.setVerticalSpacing(6)
        window.simulationOscillationGrid = oscillation_grid
        window.simulationOscillationRows = []
        for row, prefix, title, minimum, maximum, value in (
            (0, "spacing", "Spot Spacing Oscillation", 0.01, 1.0, 0.05),
            (1, "intensity", "Spot Intensity Oscillation", 0.05, 10.0, 1.0),
        ):
            checkbox = _bind(window, f"{prefix}Checkbox", CheckBox(page))
            checkbox.setText(title)
            checkbox.setEnabled(False)
            frequency = _bind(window, f"{prefix}FrequencySpinbox", DoubleSpinBox(page))
            frequency.setRange(minimum, maximum)
            frequency.setSingleStep(minimum)
            frequency.setValue(value)
            frequency.setSuffix(" Hz")
            frequency.setEnabled(False)
            frequency_label = _label(
                window,
                f"{prefix}FrequencyLabel",
                "Frequency",
                page,
                muted=True,
            )
            frequency_label.setEnabled(False)
            variance_label = _label(window, f"{prefix}VarianceLabel", "Random Variance", page, muted=True)
            variance_label.setEnabled(False)
            variance = _bind(window, f"{prefix}VarianceSpinbox", DoubleSpinBox(page))
            variance.setRange(0, 50)
            variance.setSuffix(" %")
            variance.setEnabled(False)
            window.simulationOscillationRows.append(
                (checkbox, frequency_label, frequency, variance_label, variance)
            )
        oscillation_section.contentLayout.addLayout(oscillation_grid)
        grid.addWidget(oscillation_section, 1, 0)

        performance_section = AdaptiveFormSection(
            "Performance Test",
            "Accelerate simulated oscillations and virtual elapsed time.",
            simulation_host,
        )
        window.simulationSections.append(performance_section)
        performance_grid = QtWidgets.QGridLayout()
        performance_grid.setContentsMargins(0, 0, 0, 0)
        performance_grid.setHorizontalSpacing(8)
        performance_grid.setVerticalSpacing(6)
        test_mode = _bind(window, "simulationTestModeCheckbox", CheckBox(page))
        test_mode.setText("Performance Test Mode")
        test_mode.setEnabled(False)
        test_mode.setToolTip(
            "Multiply simulated oscillation frequencies and plotted time for performance testing."
        )
        performance_grid.addWidget(test_mode, 0, 0, 1, 2)

        multiplier_label = _label(
            window,
            "simulationTestMultiplierLabel",
            "Frequency Multiplier",
            page,
            muted=True,
        )
        multiplier_label.setEnabled(False)
        multiplier = _bind(window, "simulationTestMultiplierSpinbox", DoubleSpinBox(page))
        multiplier.setEnabled(False)
        multiplier.setRange(1.0, 100.0)
        multiplier.setDecimals(1)
        multiplier.setSingleStep(1.0)
        multiplier.setSuffix(" x")
        multiplier.setValue(10.0)
        performance_grid.addWidget(multiplier_label, 1, 0)
        performance_grid.addWidget(multiplier, 1, 1)

        speed_label = _label(
            window,
            "simulationTimeSpeedLabel",
            "Virtual Time Speed",
            page,
            muted=True,
        )
        speed_label.setEnabled(False)
        speed = _bind(window, "simulationTimeSpeedSpinbox", DoubleSpinBox(page))
        speed.setEnabled(False)
        speed.setRange(1.0, 1000.0)
        speed.setDecimals(1)
        speed.setSingleStep(1.0)
        speed.setSuffix(" x")
        speed.setValue(10.0)
        speed.setToolTip("Accelerate plotted time during simulation performance testing.")
        performance_grid.addWidget(speed_label, 2, 0)
        performance_grid.addWidget(speed, 2, 1)
        performance_grid.setColumnStretch(0, 1)
        performance_section.contentLayout.addLayout(performance_grid)
        grid.addWidget(performance_section, 2, 0)
        grid.setRowStretch(3, 1)
        self._layout_simulation_controls(window, "expanded")
        tabs.addTab(page, "Simulation", "Sim")

    def _layout_simulation_controls(self, window, mode: str) -> None:
        grid = window.simulationOscillationGrid
        while grid.count():
            grid.takeAt(0)
        compact = mode != "expanded"
        for index, widgets in enumerate(window.simulationOscillationRows):
            checkbox, frequency_label, frequency, variance_label, variance = widgets
            if compact:
                base_row = index * 3
                grid.addWidget(checkbox, base_row, 0, 1, 2)
                grid.addWidget(frequency_label, base_row + 1, 0)
                grid.addWidget(frequency, base_row + 1, 1)
                grid.addWidget(variance_label, base_row + 2, 0)
                grid.addWidget(variance, base_row + 2, 1)
            else:
                base_row = index * 2
                grid.addWidget(checkbox, base_row, 0, 1, 4)
                grid.addWidget(frequency_label, base_row + 1, 0)
                grid.addWidget(frequency, base_row + 1, 1)
                grid.addWidget(variance_label, base_row + 1, 2)
                grid.addWidget(variance, base_row + 1, 3)
        if compact:
            for widgets in window.simulationOscillationRows:
                widgets[0].setMinimumWidth(0)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
        else:
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            grid.setColumnStretch(2, 1)
            grid.setColumnStretch(3, 1)
            grid.setColumnStretch(4, 0)

    def _build_fft_tab(self, window, tabs) -> None:
        page = _bind(window, "FFTPlotTab", QtWidgets.QWidget())
        grid = _bind(window, "gridLayout_3", QtWidgets.QGridLayout(page))
        grid.setContentsMargins(8, 8, 8, 6)
        grid.setSpacing(4)
        window.fftPlotPeakLabel = _label(window, "fftPlotPeakLabel", "Frequency spectrum", page)
        window.fftPlotPeakLabel.setProperty("uiRole", "sectionTitle")
        frequency_badge = _bind(window, "fftFrequencyBadge", MetricBadge("Dominant oscillation", "", page))
        window.fftPlotFLabel = frequency_badge.valueLabel
        window.fftPlotFLabel.setObjectName("fftPlotFLabel")
        top = QtWidgets.QHBoxLayout()
        top.addWidget(window.fftPlotPeakLabel, 1)
        top.addWidget(frequency_badge)
        grid.addLayout(top, 0, 0, 1, 2)
        axes = _bind(window, "fftPlotAxes", PlotWidget(page))
        grid.addWidget(axes, 1, 0, 1, 2)
        grid.setRowStretch(1, 1)
        tabs.addTab(page, "FFT")

    def _build_toolbar(self, window) -> None:
        host = window.toolbarHost
        layout = QtWidgets.QGridLayout(host)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setHorizontalSpacing(5)
        layout.setVerticalSpacing(3)
        window.toolbarRootLayout = layout

        session_host = _bind(window, "toolbarSessionHost", QtWidgets.QWidget(host))
        session_layout = QtWidgets.QHBoxLayout(session_host)
        session_layout.setContentsMargins(0, 0, 0, 0)
        session_layout.setSpacing(3)
        command_host = _bind(window, "toolbarCommandHost", QtWidgets.QWidget(host))
        command_layout = QtWidgets.QGridLayout(command_host)
        command_layout.setContentsMargins(0, 0, 2, 0)
        command_layout.setHorizontalSpacing(9)
        command_layout.setVerticalSpacing(4)
        window.toolbarCommandLayout = command_layout

        def session_tool(name, icon, tooltip):
            widget = TransparentToolButton(session_host)
            _bind(window, name, widget)
            widget.setIcon(icon.icon() if hasattr(icon, "icon") else icon)
            widget.setIconSize(QtCore.QSize(20, 20))
            i18n.set_tooltip(widget, tooltip)
            widget.setAccessibleName(i18n.tr(tooltip))
            widget.setFixedSize(34, 34)
            return widget

        def command(
            name, text, icon, tooltip, *, compact_text=None,
            toggle=False, enabled=True,
        ):
            widget = ToolbarCommandButton(
                text,
                icon.icon() if hasattr(icon, "icon") else icon,
                tooltip,
                compact_text=compact_text,
                checkable=toggle,
                parent=command_host,
            )
            _bind(window, name, widget)
            widget.setEnabled(enabled)
            return widget

        session_layout.addWidget(session_tool("userButton", FluentIcon.PEOPLE, "Change active user"))
        user_label = _bind(window, "userLabel", ElidingPathLabel("—", session_host))
        user_label.setProperty("responsiveRole", "sessionLabel")
        user_label.setMinimumWidth(48)
        user_label.setMaximumWidth(96)
        session_layout.addWidget(user_label)
        session_layout.addWidget(session_tool("sampleButton", FluentIcon.EDIT, "Change sample"))
        sample_label = _bind(window, "sampleLabel", ElidingPathLabel("—", session_host))
        sample_label.setProperty("responsiveRole", "sessionLabel")
        sample_label.setMinimumWidth(90)
        sample_label.setMaximumWidth(150)
        session_layout.addWidget(sample_label)
        session_layout.addWidget(session_tool("directoryButton", FluentIcon.FOLDER, "Open data folder"))

        active_path = _bind(window, "activePathLabel", ElidingPathLabel(i18n.tr("Data directory"), session_host))
        active_path.setProperty("uiRole", "muted")
        active_path.setProperty("responsiveRole", "path")
        active_path.setMinimumWidth(100)
        active_path.setMaximumWidth(420)
        session_layout.addWidget(active_path)
        session_layout.addStretch(1)

        viewport_group = _bind(window, "viewportCommandGroup", ToolbarCommandGroup(command_host))
        roi_group = _bind(window, "roiCommandGroup", ToolbarCommandGroup(command_host))
        capture_group = _bind(window, "captureCommandGroup", ToolbarCommandGroup(command_host))
        analysis_group = _bind(window, "analysisCommandGroup", ToolbarCommandGroup(command_host))

        viewport_group.addCommand(command(
            "autoscaleCheckbox", "Auto Scale", scientific_icon(ScientificIcon.CAMERA_FIT),
            "Automatically fit the camera image to the preview area",
            compact_text="Auto", toggle=True,
        ))
        viewport_group.addCommand(command(
            "panViewportButton", "Pan Image", scientific_icon(ScientificIcon.PAN_IMAGE),
            "Enable the pointer tool, then drag the enlarged camera image to pan it",
            compact_text="Pan", toggle=True,
        ))

        roi_group.addCommand(command(
            "drawButton", "Show ROI Boxes", FluentIcon.VIEW,
            "Show or hide ROI frames on the camera preview",
            compact_text="ROIs", toggle=True,
        ))
        roi_group.addCommand(command(
            "moveshapesButton", "Move ROI Boxes", FluentIcon.MOVE,
            "Enable moving existing ROI frames",
            compact_text="Move", toggle=True,
        ))
        roi_group.addCommand(command(
            "rectButton", "Draw ROI Box", _roi_icon(),
            "Cycle the active ROI drawing color", compact_text="Draw",
        ))

        capture_group.addCommand(command(
            "captureButton", "Save Frame", FluentIcon.PHOTO,
            "Save the current camera frame to the active sample directory",
            compact_text="Save",
        ))
        capture_group.addCommand(command(
            "recordButton", "Record Video", scientific_icon(ScientificIcon.RECORD),
            "Start or stop video recording in the active sample directory",
            compact_text="Record", toggle=True,
        ))
        analysis_group.addCommand(command(
            "liveplotButton", "ROI Plot", scientific_icon(ScientificIcon.ROI_PLOT),
            "Start or stop plotting intensity from the selected ROI frames",
            toggle=True, enabled=False,
        ))
        analysis_group.addCommand(command(
            "fftButton", "FFT", scientific_icon(ScientificIcon.FFT_SPECTRUM),
            "Start or stop the live FFT spectrum",
            toggle=True, enabled=False,
        ))

        command_layout.addWidget(
            viewport_group, 0, 0, alignment=QtCore.Qt.AlignmentFlag.AlignLeft
        )
        command_layout.addWidget(roi_group, 0, 2)
        command_layout.addWidget(capture_group, 0, 3)
        command_layout.addWidget(analysis_group, 0, 4)
        command_layout.setColumnStretch(1, 1)

        layout.addWidget(session_host, 0, 0)
        layout.addWidget(command_host, 0, 1)
        layout.setColumnStretch(0, 1)

    def _layout_live_plot_metrics(self, window, mode: str) -> None:
        layout = window.livePlotMetricsLayout
        widgets = (
            window.livePlotFreqLabel,
            window.livePlotPeaksBadge,
            window.livePlotPeriodBadge,
        )
        for widget in widgets:
            layout.removeWidget(widget)
        if mode == "expanded":
            layout.addWidget(window.livePlotFreqLabel, 0, 0)
            layout.addWidget(window.livePlotPeaksBadge, 0, 1)
            layout.addWidget(window.livePlotPeriodBadge, 0, 2)
            layout.setColumnStretch(0, 1)
            layout.setColumnStretch(1, 0)
        else:
            layout.addWidget(window.livePlotFreqLabel, 0, 0, 1, 2)
            layout.addWidget(window.livePlotPeaksBadge, 1, 0)
            layout.addWidget(window.livePlotPeriodBadge, 1, 1)
            layout.setColumnStretch(0, 1)
            layout.setColumnStretch(1, 0)

    def _apply_density(self, window, mode: str) -> None:
        narrow = mode == "narrow"
        compact = mode == "compact"
        for name in ("userLabel", "sampleLabel"):
            getattr(window, name).setVisible(mode == "expanded")
        window.activePathLabel.setVisible(mode == "expanded")
        window.activePathLabel.setMinimumWidth(260 if mode == "expanded" else 100)
        for name in (
            "autoscaleCheckbox", "panViewportButton", "drawButton", "moveshapesButton", "rectButton",
            "captureButton", "recordButton", "liveplotButton", "fftButton",
        ):
            getattr(window, name).setDensity(mode)

        command_layout = window.toolbarCommandLayout
        command_groups = (
            window.viewportCommandGroup,
            window.roiCommandGroup,
            window.captureCommandGroup,
            window.analysisCommandGroup,
        )
        for group in command_groups:
            command_layout.removeWidget(group)
        for column in range(5):
            command_layout.setColumnStretch(column, 0)
        if narrow:
            command_layout.addWidget(
                window.viewportCommandGroup,
                0,
                0,
                alignment=QtCore.Qt.AlignmentFlag.AlignLeft,
            )
            command_layout.addWidget(window.roiCommandGroup, 0, 4)
            command_layout.addWidget(window.captureCommandGroup, 1, 3)
            command_layout.addWidget(window.analysisCommandGroup, 1, 4)
        else:
            command_layout.addWidget(
                window.viewportCommandGroup,
                0,
                0,
                alignment=QtCore.Qt.AlignmentFlag.AlignLeft,
            )
            command_layout.addWidget(window.roiCommandGroup, 0, 2)
            command_layout.addWidget(window.captureCommandGroup, 0, 3)
            command_layout.addWidget(window.analysisCommandGroup, 0, 4)
        command_layout.setColumnStretch(1, 1)

        toolbar_layout = window.toolbarRootLayout
        toolbar_layout.removeWidget(window.toolbarSessionHost)
        toolbar_layout.removeWidget(window.toolbarCommandHost)
        if mode == "expanded":
            toolbar_layout.addWidget(window.toolbarSessionHost, 0, 0, 1, 2)
            toolbar_layout.addWidget(window.toolbarCommandHost, 1, 0, 1, 2)
            toolbar_layout.setColumnStretch(0, 1)
            toolbar_layout.setColumnStretch(1, 0)
        else:
            toolbar_layout.addWidget(window.toolbarSessionHost, 0, 0)
            toolbar_layout.addWidget(window.toolbarCommandHost, 0, 1)
            toolbar_layout.setColumnStretch(0, 0)
            toolbar_layout.setColumnStretch(1, 1)
        self._layout_live_plot_metrics(window, mode)

        for name in ("cameraPanel", "signalPanel", "toolsPanel", "fftPanel"):
            getattr(window, name).setDensity(mode)
        for apply_plot_density in getattr(window, "plotHeaderDensityHandlers", ()):
            apply_plot_density(mode)
        for name in ("OscillationTabs", "bottomTabs", "ExtraPlotTabs", "oldDataTabs"):
            getattr(window, name).setDensity(mode)
        for section in (
            *getattr(window, "settingsSections", ()),
            *getattr(window, "simulationSections", ()),
        ):
            section.setDensity(mode)
        for profile_row in getattr(window, "profileRows", ()):
            profile_row.setDensity(mode)
        window.imageProcessingActionsLayout.setDirection(
            QtWidgets.QBoxLayout.Direction.TopToBottom
            if narrow
            else QtWidgets.QBoxLayout.Direction.LeftToRight
        )
        window.simulationControlLayout.setDirection(
            QtWidgets.QBoxLayout.Direction.TopToBottom
            if mode != "expanded"
            else QtWidgets.QBoxLayout.Direction.LeftToRight
        )
        window.timerCardsLayout.setDirection(
            QtWidgets.QBoxLayout.Direction.TopToBottom
            if narrow
            else QtWidgets.QBoxLayout.Direction.LeftToRight
        )
        self._layout_annotation_editor(window, mode)
        self._layout_colormap_cards(window, mode)
        self._layout_simulation_controls(window, mode)

        outer_ratio = {"expanded": 0.60, "compact": 0.58, "narrow": 0.60}[mode]
        top_ratio = {"expanded": 0.58, "compact": 0.55, "narrow": 0.50}[mode]
        outer_total = max(1, sum(window.horizontalSplitter.sizes()))
        top_total = max(1, sum(window.topSplitter.sizes()))
        window.horizontalSplitter.setSizes([
            int(outer_total * outer_ratio),
            int(outer_total * (1.0 - outer_ratio)),
        ])
        window.topSplitter.setSizes([
            int(top_total * top_ratio),
            int(top_total * (1.0 - top_ratio)),
        ])
        window.bottomSplitter.setSizes([500, 500])
