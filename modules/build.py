# -*- coding: utf-8 -*-
'''
FRHEED
Author: Elliot Young
'''
from matplotlib import cm
from . import fastplot_compat as pg
import numpy as np
from PIL import Image
from colormap import Colormap
from qfluentwidgets import FluentIcon
from loguru import logger
import os
import re
import time

# =============================================================================
# Updated Imports
# =============================================================================

from . import cameras, utils, guifuncs, i18n, mpl_compat, version
from .qt_compat import (
    QPushButton,
    QLabel,
    QSizePolicy,
    QPixmap,
    QFont,
    QIcon,
    QImage,
    Qt,
    QSize,
    QTimer,
    QtWidgets,
    QtGui,
    QtCore,
)
from .ui.components import (
    CheckBox,
    PushButton as FluentPushButton,
    SpinBox as FluentSpinBox,
    StatusChip,
    ToolbarCommandButton,
    TransparentPushButton,
    TransparentToolButton,
)
from .ui.theme import PLOT_BACKGROUND, PLOT_FOREGROUND, TOKENS
from .ui.scientific_icons import ScientificIcon, scientific_icon
from .logging_utils import LOG_EVENTS
from .ui.dialogs import StatusDiagnosticsDialog
from .ui.log_viewer import LiveLogDialog, log_icon

def _rgb_array_to_qimage(array):
    array = np.require(array, np.uint8, 'C')
    height, width, _ = array.shape
    return QImage(array.data, width, height, 3*width, QImage.Format_RGB888).copy()

def _optimized_plot_item(color):
    item = pg.PlotDataItem(
        pen=pg.mkPen(color, width=1),
        antialias=False,
        skipFiniteCheck=True,
        clipToView=True,
    )
    item.setClipToView(True)
    item.setSkipFiniteCheck(True)
    item.setDownsampling(ds=1, auto=True, method='peak')
    return item

def mainmenu(self, system):
    # Setting top menu bar functionality
    self.menuExit.triggered.connect(self.closeEvent)
    dlg = cameras.selectionDialog(self)
    self.changesourceButton.triggered.connect(lambda: dlg.chooseCamera(system, quitting=False))
    if not hasattr(self, 'menuOpenBaseDirectory'):
        self.menuOpenBaseDirectory = QtGui.QAction(self)
        self.menuOpenBaseDirectory.setObjectName('menuOpenBaseDirectory')
        self.menuOpenBaseDirectory.setText('Open Base Directory')
        self.menuOpenBaseDirectory.setToolTip('Open the configured FRHEED base directory')
        if hasattr(self, 'menuFile') and hasattr(self, 'menuChangeDirectory'):
            self.menuFile.insertAction(self.menuChangeDirectory, self.menuOpenBaseDirectory)
        elif hasattr(self, 'menuFile'):
            self.menuFile.addAction(self.menuOpenBaseDirectory)
    self.menuOpenBaseDirectory.triggered.connect(lambda: utils.openBaseDirectory(self))
    if not hasattr(self, 'menuOpenOutputDirectory'):
        self.menuOpenOutputDirectory = QtGui.QAction(self)
        self.menuOpenOutputDirectory.setObjectName('menuOpenOutputDirectory')
        self.menuOpenOutputDirectory.setText('Open Screenshot/Recording Directory')
        self.menuOpenOutputDirectory.setToolTip(
            'Open the active sample directory where screenshots and videos are saved'
        )
        if hasattr(self, 'menuFile') and hasattr(self, 'menuChangeDirectory'):
            self.menuFile.insertAction(self.menuChangeDirectory, self.menuOpenOutputDirectory)
        elif hasattr(self, 'menuFile'):
            self.menuFile.addAction(self.menuOpenOutputDirectory)
    self.menuOpenOutputDirectory.triggered.connect(lambda: utils.openOutputDirectory(self))
    self.actionShowLiveLogs.triggered.connect(lambda: _show_live_logs(self))
    if not hasattr(self, 'menuRawSequenceRecording'):
        self.menuRawSequenceRecording = QtWidgets.QMenu('Raw Sequence Recording', self)
        self.menuRawSequenceRecording.setObjectName('menuRawSequenceRecording')
        self.menuStartTiffRawSequence = QtGui.QAction(self)
        self.menuStartTiffRawSequence.setObjectName('menuStartTiffRawSequence')
        self.menuStartTiffRawSequence.setText('Start TIFF Raw Sequence')
        self.menuStartNpyRawSequence = QtGui.QAction(self)
        self.menuStartNpyRawSequence.setObjectName('menuStartNpyRawSequence')
        self.menuStartNpyRawSequence.setText('Start NPY Raw Sequence')
        self.menuStopRawSequence = QtGui.QAction(self)
        self.menuStopRawSequence.setObjectName('menuStopRawSequence')
        self.menuStopRawSequence.setText('Stop Raw Sequence')
        self.menuRawSequenceRecording.addAction(self.menuStartTiffRawSequence)
        self.menuRawSequenceRecording.addAction(self.menuStartNpyRawSequence)
        self.menuRawSequenceRecording.addSeparator()
        self.menuRawSequenceRecording.addAction(self.menuStopRawSequence)
        if hasattr(self, 'menuFile') and hasattr(self, 'menuChangeDirectory'):
            self.menuFile.insertMenu(self.menuChangeDirectory, self.menuRawSequenceRecording)
        elif hasattr(self, 'menuFile'):
            self.menuFile.addMenu(self.menuRawSequenceRecording)
    self.menuStartTiffRawSequence.triggered.connect(lambda: guifuncs.recordRawSequence(self, 'tiff'))
    self.menuStartNpyRawSequence.triggered.connect(lambda: guifuncs.recordRawSequence(self, 'npy'))
    self.menuStopRawSequence.triggered.connect(lambda: guifuncs.stopRawSequence(self))
    guifuncs.updateRawSequenceActions(self)
    self.menuChangeDirectory.triggered.connect(lambda: utils.setBasepath(self, change=True))
    
def toolbar(self):
    toolbuttons = {
                  'autoscaleCheckbox': lambda: guifuncs.setCameraAutoScale(self),
                  'panViewportButton': lambda: guifuncs.setViewportPanMode(self),
                  'captureButton': lambda: self.grab_frame(),
                  'recordButton': lambda: guifuncs.recordVideo(self),
                  'liveplotButton': lambda: guifuncs.togglePlot(self),
                  'drawButton': lambda: guifuncs.showShapes(self),
                  'moveshapesButton': lambda: guifuncs.moveShapes(self),
                  'rectButton': lambda: guifuncs.cycleColors(self),
                  'fftButton': lambda: guifuncs.toggleFFT(self),
                  'userButton': lambda: utils.setUser(self),
                  'sampleButton': lambda: utils.setSample(self),
                  'directoryButton': lambda: utils.openOutputDirectory(self),
                  }
    for button, function in toolbuttons.items():
        self.button = getattr(self, button, None)
        if self.button is None:
            raise RuntimeError(f'Modern UI is missing toolbar button {button}.')
        self.button.clicked.connect(function)

    self.liveplotButton.setIcon(scientific_icon(ScientificIcon.ROI_PLOT))
    guifuncs.updateFFTButtonIcon(self)
    guifuncs.updateRecordingButton(self)

    # Start with the camera image fitted to the viewport.
    self.autoscaleCheckbox.setChecked(True)
    self.cameraViewport.set_auto_scale(True)

def statusbar(self):
    self.mainstatus = StatusChip()
    self.droppedframestatus = StatusChip()
    self.messagestatus = StatusChip()
    self.camerastatus = StatusChip()
    self.fpsstatus = StatusChip()
    self.serialstatus = StatusChip()
    self.colormapstatus = StatusChip()
    self.versionstatus = StatusChip()
    for b in (self.mainstatus, self.droppedframestatus, self.camerastatus, 
              self.fpsstatus, self.serialstatus, self.colormapstatus,
              self.versionstatus):
        b.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        b.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    self.fpsstatus.setMinimumWidth(190)
    self.fpsstatus.setMaximumWidth(300)
    self.fpsstatus.setToolTip(
        'Capture FPS: camera frames received by FRHEED. '
        'Display FPS: preview refresh rate. '
        'Data FPS: ROI live-plot data update rate from capture frames. '
        'Video FPS: frames written to the recording file from capture frames. '
        'These are downstream rates, not guaranteed camera acquisition FPS.'
    )
    self.mainstatus.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
    self.versionstatus.setText(version.display_version())
    self.versionstatus.setToolTip('FRHEED application version')
    self.versionstatus.setFixedWidth(138)
    self.colormapstatus.setText('Current colormap: Gray')
    self.droppedframestatus.setText('Skipped preview frames: 0 ')
    self.droppedframestatus.setToolTip(
        'Preview frames skipped by the latest-frame display buffer. '
        'This is not a camera SDK packet-loss counter.'
    )
    self.droppedframestatus.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)

    camera_header = getattr(getattr(self, 'cameraPanel', None), 'header', None)
    if camera_header is not None:
        self.camerastatus.bindMirror(camera_header.setSubtitle)
        self.fpsstatus.bindMirror(
            lambda text: camera_header.setMetric(_compact_fps_metric(text))
        )
    
    # Add the statusbar widgets
    s = self.statusBar()
    s.addWidget(self.mainstatus)
    s.addPermanentWidget(self.fpsstatus)
    self.logStatusButton = TransparentPushButton()
    self.logStatusButton.setObjectName('logStatusButton')
    self.logStatusButton.setProperty('uiRole', 'logStatus')
    self.logStatusButton.setIcon(log_icon(16))
    self.logStatusButton.setIconSize(QSize(15, 15))
    self.logStatusButton.setAccessibleName('Open live application logs')
    self.logStatusButton.setMinimumSize(76, 24)
    self.logStatusButton.setMaximumHeight(24)
    self.logStatusButton.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
    i18n.set_text(self.logStatusButton, 'Logs')
    i18n.set_tooltip(
        self.logStatusButton,
        'Open the real-time application log viewer',
    )
    self.logStatusButton.clicked.connect(lambda: _show_live_logs(self))
    self.diagnosticsStatusButton = TransparentToolButton()
    self.diagnosticsStatusButton.setObjectName('diagnosticsStatusButton')
    self.diagnosticsStatusButton.setIcon(QtGui.QIcon.fromTheme('dialog-information'))
    self.diagnosticsStatusButton.setText('i')
    self.diagnosticsStatusButton.setToolTip('Show camera and display diagnostics')
    self.diagnosticsStatusButton.setAccessibleName('Show camera and display diagnostics')
    self.diagnosticsStatusButton.setFixedSize(26, 22)
    self.diagnosticsStatusButton.clicked.connect(lambda: _show_status_diagnostics(self))
    s.addPermanentWidget(self.diagnosticsStatusButton)
    s.addPermanentWidget(self.logStatusButton)
    s.addPermanentWidget(self.versionstatus)

    controller = getattr(self, 'logController', None)
    if controller is not None:
        controller.unreadErrorCountChanged.connect(
            lambda count: _update_log_status_button(self, count)
        )
        _update_log_status_button(self, controller.unread_error_count)


def _update_log_status_button(self, count):
    button = getattr(self, 'logStatusButton', None)
    if button is None:
        return
    count = max(0, int(count))
    if count:
        i18n.set_text(button, 'Logs ({count})', count=count)
    else:
        i18n.set_text(button, 'Logs')
    button.setProperty('hasUnreadErrors', bool(count))
    icon_width = button.iconSize().width() + 6 if not button.icon().isNull() else 0
    button.setMinimumWidth(max(
        76,
        button.fontMetrics().horizontalAdvance(button.text()) + icon_width + 18,
    ))
    button.style().unpolish(button)
    button.style().polish(button)


def _show_live_logs(self):
    controller = getattr(self, 'logController', None)
    if controller is None:
        app = QtWidgets.QApplication.instance()
        controller = getattr(app, 'frheedLogController', None) if app is not None else None
    if controller is not None:
        if controller.parent_window is None:
            controller.set_parent_window(self)
        dialog = controller.show_log_window()
    else:
        dialog = getattr(self, 'liveLogDialog', None)
        if dialog is None:
            dialog = LiveLogDialog(self, log_dir=utils.getLogPath())
            dialog.set_entries(LOG_EVENTS.entries())
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
    self.liveLogDialog = dialog
    return dialog


def _show_status_diagnostics(self):
    dialog = getattr(self, 'statusDiagnosticsDialog', None)
    if dialog is None:
        dialog = StatusDiagnosticsDialog(self)
        self.statusDiagnosticsDialog = dialog
    serial = re.sub(r'^(?:S/N|SN)\s*:\s*', '', self.serialstatus.text().strip())
    dialog.update_snapshot({
        'camera': self.camerastatus.text(),
        'serial': serial,
        'rates': self.fpsstatus.text(),
        'preview': self.droppedframestatus.text(),
        'colormap': self.colormapstatus.text(),
    })
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()


def _compact_fps_metric(text):
    values = re.findall(r'\d+(?:\.\d+)?', text or '')
    return f'{values[0]} FPS' if values else ''


def stream_toggle_button(self):
    parent = getattr(self, 'cameraViewport', self.parentFrame)
    self.streamToggleButton = FluentPushButton(parent)
    self.streamToggleButton.setObjectName('streamToggleButton')
    self.streamToggleButton.setProperty('uiRole', 'viewportControl')
    self.streamToggleButton.setFocusPolicy(Qt.StrongFocus)
    self.streamToggleButton.setAccessibleName('Pause or resume camera stream')
    self.streamToggleButton.setToolTip(
        'Release the camera for another application, or reconnect it to FRHEED.'
    )
    self.streamToggleButton.clicked.connect(lambda: guifuncs.toggleCameraStream(self))
    viewport = getattr(self, 'cameraViewport', None)
    if viewport is not None:
        viewport.set_stream_button(self.streamToggleButton)
    guifuncs.updateStreamToggleButton(self)
    self.streamToggleButton.show()


def viewport(self):
    widget = self.cameraViewport
    widget.set_active_roi(self.activecolor)
    widget.roiCreated.connect(
        lambda color, rect: guifuncs.setSourceRoi(self, color, rect)
    )
    widget.roiChanged.connect(
        lambda color, rect: guifuncs.setSourceRoi(self, color, rect)
    )
    widget.roiSelected.connect(lambda color: guifuncs.selectSourceRoi(self, color))
    widget.roiDeleteRequested.connect(
        lambda color: guifuncs.deleteSourceRoi(self, color)
    )
    widget.cycleColorRequested.connect(lambda: guifuncs.cycleColors(self))
    widget.roiEditBlocked.connect(
        lambda operation: guifuncs.notifyRoiEditingLocked(self, operation)
    )
    widget.autoScaleChanged.connect(
        lambda enabled: guifuncs.syncCameraAutoScaleButton(self, enabled)
    )
    widget.interactionModeChanged.connect(
        lambda mode: guifuncs.syncViewportInteractionButtons(self, mode)
    )
    guifuncs.syncViewportRois(self)
  
def splitters(self):
    self.cam_index = self.topSplitter.indexOf(
        getattr(self, 'cameraPanel', self.parentScrollArea)
    )
    self.topSplitter.setCollapsible(self.cam_index, False) 
    self.horizontalSplitter.setCollapsible(0, False)

def fix_bottom_row_layout(self):
    def set_expanding(widget):
        policy = widget.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Expanding)
        policy.setVerticalPolicy(QSizePolicy.Expanding)
        widget.setSizePolicy(policy)
        widget.setMinimumSize(0, 0)
        widget.setMaximumSize(QSize(16777215, 16777215))

    for name in (
            'bottomWidget',
            'bottomScrollArea',
            'bottomScrollAreaLayout',
            'bottomSplitter',
            'bottomTabs',
            'ExtraPlotTabs',
            ):
        widget = getattr(self, name, None)
        if widget is None:
            continue
        set_expanding(widget)

    bottom_scroll = getattr(self, 'bottomScrollArea', None)
    if bottom_scroll is not None:
        bottom_scroll.setWidgetResizable(True)
        bottom_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        bottom_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
 
def annotation(self):
    self.bgc = self.annobgcolorButton.currentColor().name()
    self.txtc = self.annotextcolorButton.currentColor().name()
    self.annobgcolorButton.currentColorChanged.connect(
        lambda color: guifuncs.setAnnotationColor(self, background=color)
    )
    self.annotextcolorButton.currentColorChanged.connect(
        lambda color: guifuncs.setAnnotationColor(self, text=color)
    )
    guifuncs.setAnnotationColor(self)
    self.setSampleName.textChanged.connect(lambda: guifuncs.annotationSampleText(self))
    self.setOrientation.textChanged.connect(lambda: guifuncs.annotationOrientationText(self))
    self.setGrowthLayer.textChanged.connect(lambda: guifuncs.annotationLayerText(self))
    self.setMisc.textChanged.connect(lambda: guifuncs.annotationMiscText(self))
    guifuncs.syncAnnotationPreview(self)
    self.anno_height = 70
        
def colormaps(self):
    cmp = Colormap()
    frheed_cmap = cmp.cmap_linear('black', 'green', 'white')
    mpl_compat.register_cmap(name='frheed_green', cmap=frheed_cmap)
    frheed_green = mpl_compat.get_cmap('frheed_green')
    cmaps = {
            'gist_gray': (cm.gist_gray, 0),
            'frheed_green': (frheed_green, 1),
            'hot': (cm.hot, 2),
            'plasma': (cm.plasma, 3),
            'seismic': (cm.seismic, 4),
            'hsv': (cm.hsv, 5),
            'viridis': (cm.viridis, 6),
            'cividis': (cm.cividis, 7),
            'magma': (cm.magma, 8),
            'inferno': (cm.inferno, 9),
            'gist_stern': (cm.gist_stern, 10),
            'ocean': (cm.ocean, 11),
            'gist_earth': (cm.gist_earth, 12),
            'terrain': (cm.terrain, 13),
            'jet': (cm.jet, 14),
            'nipy_spectral': (cm.nipy_spectral, 15),
            'cubehelix': (cm.cubehelix, 16),
            }
    gradient = np.linspace(0, 1, 500)
    gradient = np.vstack((gradient,)*34)
    for key in sorted(cmaps, key = lambda k: cmaps[k][1]):
        self.b = self.findChild(QPushButton, '{}Button'.format(key))
        self.b.clicked.connect(lambda state, k=key: guifuncs.changeColormap(self, k))
        self.L = self.findChild(QLabel, '{}Label'.format(key))
        cmap_image = np.uint8(cmaps[key][0](gradient)[:, :, :3]*255)
        self.L.setPixmap(QPixmap.fromImage(_rgb_array_to_qimage(cmap_image)))

def timing(self):
    for b in self.setHours, self.setMinutes, self.setSeconds:
        b.valueChanged.connect(lambda: guifuncs.changeTime(self))
    self.stopwatchScreen.display('0.00')
    self.timerScreen.display('00:00:00.00')
    self.starttimerButton.clicked.connect(lambda: guifuncs.runTimer(self))
    self.resettimerButton.clicked.connect(lambda: guifuncs.resetTimer(self))
    self.startstopwatchButton.clicked.connect(lambda: guifuncs.runStopwatch(self))
    self.resetstopwatchButton.clicked.connect(lambda: guifuncs.clearStopwatch(self))
    
def notebook(self):
    self.savenotesButton.clicked.connect(lambda: guifuncs.saveNotes(self))
    self.clearnotesButton.clicked.connect(lambda: guifuncs.clearNotes(self))

def plots(self):
    pg.setConfigOption("useNumba", True)
    pg.setConfigOption("useOpenGL", True)
    pg.setConfigOption("enableExperimental", True) 
    pg.setConfigOption('background', PLOT_BACKGROUND)
    pg.setConfigOption('foreground', PLOT_FOREGROUND)
    self.oldDataTabs.tabCloseRequested.connect(
        lambda i: guifuncs.removeStoredDataTab(self, i)
    )
    guifuncs.updateOldDataEmptyState(self)
    
    areaplots = [self.livePlotAxes]
    fftplots = [self.fftPlotAxes]
    allplots = areaplots + fftplots
    plotfont = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.GeneralFont)
    fontstyle = {
        'color': TOKENS.text,
        'font-size': '11pt', 
        'font-family': plotfont.family()}
    tickstyle = {'tickTextOffset': 10}
    plotfont.setPixelSize(12)
    plot_zoom_tooltip = (
        'Wheel: zoom both axes. Shift+Wheel: zoom X only. '
        'Option/Alt+Wheel: zoom Y only. Drag an axis to zoom that axis; '
        'double-click an axis to auto-range it.'
    )
    for p in allplots:
        p.setXRange(0, 1, padding=0)
        p.setToolTip(plot_zoom_tooltip)
        p.plotItem.showGrid(True, False, 0.05)
        p.plotItem.getAxis('bottom').tickFont = plotfont
        p.plotItem.getAxis('bottom').setStyle(**tickstyle)
        for axis in ['right', 'top', 'left']:
            p.plotItem.getAxis(axis).show()
            if axis != 'top':
                p.plotItem.getAxis(axis).setWidth(4)
            else:
                p.plotItem.getAxis(axis).setHeight(4)
            p.plotItem.getAxis(axis).setStyle(tickTextOffset = 200)
        
    for p in areaplots:
        p.setContentsMargins(0, 4, 10, 0)
        p.setLimits(xMin=0)
        p.setLabel('bottom', 'Time (s)', **fontstyle)
        p.setLabel('left', 'Intensity (Counts/Pixel)', **fontstyle)
        p.plotItem.getAxis('bottom').setHeight(42)
        p.plotItem.getAxis('left').setWidth(24)

    for p in fftplots:
        p.setContentsMargins(0, 4, 10, 0)
        p.setLabel('bottom', 'Frequency (Hz)', **fontstyle)
        p.setLabel('left', 'FFT Amplitude (a.u.)', **fontstyle)
        
    for s in self.shapes.keys():
        self.livePlotAxes.addItem(self.shapes[s]['plot'])
        self.livePlotAxes.addItem(self.shapes[s]['filtered'])
        self.fftPlotAxes.addItem(self.shapes[s]['fftline'])
        
    for p in allplots:
        utils.sendCursorPos(self, p)
        p.enableAutoRange()
    for p in areaplots:
        utils.sendClickPos(self, p)
        
    self.livePlotNumPeaks.valueChanged.connect(lambda: guifuncs.manualFreqCalc(
                                                            self,
                                                            self.livePlotAxes))

    _build_plot_header_controls(
        self,
        prefix='livePlot',
        panel=self.signalPanel,
        plot=lambda: guifuncs.activeSignalPlot(self),
        display_enabled=self.live_plot_display_enabled,
        display_limit=self.plot_max_display_points,
        set_display=lambda enabled: guifuncs.setLivePlotDisplayEnabled(self, enabled),
        set_limit=lambda value: guifuncs.setPlotDisplayLimit(self, value),
        display_spinbox_name='displayLimitSpinbox',
    )
    _build_plot_header_controls(
        self,
        prefix='fftPlot',
        panel=self.fftPanel,
        plot=self.fftPlotAxes,
        display_enabled=self.fft_plot_display_enabled,
        display_limit=self.fft_max_display_points,
        set_display=lambda enabled: guifuncs.setFFTDisplayEnabled(self, enabled),
        set_limit=lambda value: guifuncs.setFFTDisplayLimit(self, value),
        display_spinbox_name='fftDisplayLimitSpinbox',
    )


def _build_plot_header_controls(
        self,
        *,
        prefix,
        panel,
        plot,
        display_enabled,
        display_limit,
        set_display,
        set_limit,
        display_spinbox_name,
        ):
    header = panel.header

    def resolve_plot():
        return plot() if callable(plot) else plot

    def auto_range_button(name, text, compact_text, icon_kind, tooltip):
        button = ToolbarCommandButton(
            text,
            scientific_icon(icon_kind),
            tooltip,
            compact_text=compact_text,
            checkable=True,
            parent=header,
        )
        button.setObjectName(name)
        button.setIconSize(QSize(16, 16))
        button.setFixedHeight(30)
        return button

    auto_button = auto_range_button(
        f'{prefix}AutoRangeButton',
        'Auto XY',
        'XY',
        ScientificIcon.FIT_XY,
        'Fit both plot axes',
    )
    auto_button.clicked.connect(lambda _checked=False: (
        guifuncs.resetPlotAutoRange(self, resolve_plot()), sync_auto_buttons()
    ))

    x_button = auto_range_button(
        f'{prefix}XAutoButton',
        'Auto X',
        'X',
        ScientificIcon.FIT_X,
        'Fit the X axis',
    )
    x_button.clicked.connect(lambda _checked=False: (
        guifuncs.resetPlotAxisAutoRange(self, resolve_plot(), 'x'), sync_auto_buttons()
    ))

    y_button = auto_range_button(
        f'{prefix}YAutoButton',
        'Auto Y',
        'Y',
        ScientificIcon.FIT_Y,
        'Fit the Y axis',
    )
    y_button.clicked.connect(lambda _checked=False: (
        guifuncs.resetPlotAxisAutoRange(self, resolve_plot(), 'y'), sync_auto_buttons()
    ))

    registered_plots = set()

    def register_plot(candidate):
        if candidate is None or id(candidate) in registered_plots:
            return
        if hasattr(candidate, 'axisAutoRangeChanged'):
            candidate.axisAutoRangeChanged.connect(sync_auto_buttons)
        registered_plots.add(id(candidate))

    density_mode = 'expanded'

    def sync_auto_buttons(*_args):
        current_plot = resolve_plot()
        register_plot(current_plot)
        enabled = current_plot is not None
        for button in (auto_button, x_button, y_button):
            button.setEnabled(enabled)
        if current_plot is None:
            return
        states = (
            (auto_button, current_plot.isAxisAuto('x') and current_plot.isAxisAuto('y'), ScientificIcon.FIT_XY),
            (x_button, current_plot.isAxisAuto('x'), ScientificIcon.FIT_X),
            (y_button, current_plot.isAxisAuto('y'), ScientificIcon.FIT_Y),
        )
        for button, checked, icon_kind in states:
            previous = button.blockSignals(True)
            button.setChecked(checked)
            button.blockSignals(previous)
            button.setIcon(scientific_icon(
                icon_kind,
                color=TOKENS.accent if checked else TOKENS.text,
            ))
        history_context = (
            prefix == 'livePlot'
            and self.OscillationTabs.currentWidget() is self.tabOldData
        )
        display_checkbox.setVisible(not history_context and density_mode == 'expanded')
        options_button.setVisible(not history_context)

    display_checkbox = CheckBox(header)
    display_checkbox.setObjectName(f'{prefix}DisplayCheckbox')
    display_checkbox.setText('Plot')
    display_checkbox.setChecked(display_enabled)
    display_checkbox.setToolTip('Toggle plot rendering without stopping data collection')
    display_checkbox.setAccessibleName('Toggle plot rendering')
    display_checkbox.stateChanged.connect(lambda _: set_display(display_checkbox.isChecked()))

    options_button = QtWidgets.QToolButton(header)
    options_button.setObjectName(f'{prefix}OptionsButton')
    options_button.setProperty('uiRole', 'headerMenu')
    options_button.setIcon(FluentIcon.MORE.icon())
    options_button.setIconSize(QSize(16, 16))
    options_button.setToolTip('Plot display options')
    options_button.setAccessibleName('Plot display options')
    options_button.setFixedSize(34, 30)

    menu = QtWidgets.QMenu(options_button)
    container = QtWidgets.QWidget(menu)
    option_layout = QtWidgets.QFormLayout(container)
    option_layout.setContentsMargins(10, 8, 10, 8)
    option_layout.setSpacing(8)
    menu_display_checkbox = CheckBox(container)
    menu_display_checkbox.setObjectName(f'{prefix}MenuDisplayCheckbox')
    menu_display_checkbox.setText('Plot')
    menu_display_checkbox.setChecked(display_enabled)

    def set_display_from_menu(_state):
        checked = menu_display_checkbox.isChecked()
        previous = display_checkbox.blockSignals(True)
        display_checkbox.setChecked(checked)
        display_checkbox.blockSignals(previous)
        set_display(checked)

    def sync_menu_display(_state):
        previous = menu_display_checkbox.blockSignals(True)
        menu_display_checkbox.setChecked(display_checkbox.isChecked())
        menu_display_checkbox.blockSignals(previous)

    menu_display_checkbox.stateChanged.connect(set_display_from_menu)
    display_checkbox.stateChanged.connect(sync_menu_display)
    option_layout.addRow(menu_display_checkbox)
    display_spinbox = FluentSpinBox(container)
    display_spinbox.setObjectName(display_spinbox_name)
    display_spinbox.setRange(0, 1000000)
    display_spinbox.setSingleStep(500)
    display_spinbox.setSpecialValueText(i18n.tr('Off'))
    display_spinbox.setSuffix(' pts')
    display_spinbox.setValue(display_limit)
    display_spinbox.setMinimumWidth(130)
    display_spinbox.valueChanged.connect(set_limit)
    option_layout.addRow('Display limit', display_spinbox)
    hint = QLabel('Drag an axis to zoom; double-click it to reset.', container)
    hint.setWordWrap(True)
    hint.setProperty('uiRole', 'muted')
    option_layout.addRow(hint)
    widget_action = QtWidgets.QWidgetAction(menu)
    widget_action.setDefaultWidget(container)
    menu.addAction(widget_action)
    options_button.clicked.connect(
        lambda: menu.popup(options_button.mapToGlobal(QtCore.QPoint(0, options_button.height())))
    )

    for widget in (auto_button, x_button, y_button, display_checkbox):
        header.addActionWidget(widget)
    # Fluent CheckBox paints slightly beyond its layout geometry; the extra
    # spacing keeps the menu button visually distinct from the "Plot" label.
    header.actionLayout.addSpacing(11)
    header.addActionWidget(options_button)

    setattr(self, f'{prefix}AutoRangeButton', auto_button)
    setattr(self, f'{prefix}XAutoButton', x_button)
    setattr(self, f'{prefix}YAutoButton', y_button)
    setattr(self, f'{prefix}DisplayCheckbox', display_checkbox)
    setattr(self, f'{prefix}OptionsButton', options_button)
    setattr(self, display_spinbox_name, display_spinbox)
    setattr(self, f'{prefix}OptionsMenu', menu)
    setattr(self, f'{prefix}MenuDisplayCheckbox', menu_display_checkbox)

    def apply_density(mode):
        nonlocal density_mode
        density_mode = str(mode)
        for button in (auto_button, x_button, y_button):
            button.setDensity(density_mode)
        sync_auto_buttons()

    handlers = getattr(self, 'plotHeaderDensityHandlers', None)
    if handlers is None:
        handlers = []
        self.plotHeaderDensityHandlers = handlers
    handlers.append(apply_density)

    register_plot(resolve_plot())
    if prefix == 'livePlot':
        self.OscillationTabs.currentChanged.connect(sync_auto_buttons)
        self.oldDataTabs.currentChanged.connect(sync_auto_buttons)
        setattr(self, 'registerLivePlotAxes', register_plot)
        setattr(self, 'syncLivePlotAutoButtons', sync_auto_buttons)
    responsive = getattr(self, 'responsiveUi', None)
    current_density = getattr(getattr(responsive, 'mode', None), 'value', 'expanded')
    apply_density(current_density)
        
def camsettings(self):
    self.scaled_gamma = float(self.config['Default']['flir_gamma'])
    self.scaled_blacklevel = float(self.config['Default']['flir_blacklevel'])
    self.scaled_gain = float(self.config['Default']['flir_gain'])
    self.flir_exposure = float(self.config['Default']['flir_exposure'])
    self.usb_exposure = int(self.config['Default']['usb_exposure'])
   
    self.editProfile1Name.setText(self.config['Profile 1']['profile_name'])
    self.editProfile2Name.setText(self.config['Profile 2']['profile_name'])
    self.editProfile3Name.setText(self.config['Profile 3']['profile_name'])
    if self.camtype is None:
        self.changeExposure.setEnabled(False)
        for b in (self.gainSlider, self.gammaSlider, self.blacklevelSlider):
            b.setEnabled(False)
        i18n.set_text(self.camerastatus, 'No camera detected')
        self.serialstatus.setText('')
        self.fpsstatus.setText('FPS: ')
        return

    if self.camtype == 'USB':
        self.changeExposure.setEnabled(True)
        self.minexp = -13
        self.maxexp = -1
        self.changeExposure.setRange(self.minexp, self.maxexp)
        self.changeExposure.setSuffix('')
        self.changeExposure.setSingleStep(1.0)
        self.changeExposure.setDecimals(0)
        self.changeExposure.setValue(self.usb_exposure)
        for b in (self.gainSlider, self.gammaSlider, self.blacklevelSlider):
            b.setEnabled(False)
        i18n.set_text(self.camerastatus, 'Connected to USB camera')
        self.serialstatus.setText('S/N: ')
        self.fpsstatus.setText('FPS: ')
    if self.camtype == 'Basler':
        self.changeExposure.setEnabled(False)
        for b in (self.gainSlider, self.gammaSlider, self.blacklevelSlider):
            b.setEnabled(False)
        i18n.set_text(self.camerastatus, 'Connected to Basler camera')
        self.serialstatus.setText('S/N: ')
        self.fpsstatus.setText('FPS: ')
    if self.camtype in ('HikRobot', 'HikRobotPoE'):
        guifuncs.setupHikRobotCameraSettings(
            self,
            'Connected to HikRobot PoE camera',
        )
    if self.camtype == 'HikRobotUSB':
        guifuncs.setupHikRobotCameraSettings(
            self,
            'Connected to HikRobot USB camera',
        )
    if self.camtype == 'FLIR':
        self.changeExposure.setEnabled(True)
        for b in (self.gainSlider, self.gammaSlider, self.blacklevelSlider):
            b.setEnabled(True)
        self.minexp = 0.011
        self.maxexp = 29999.998
        self.changeExposure.setRange(self.minexp, self.maxexp)
        self.changeExposure.setValue(self.flir_exposure/1000)
        self.changeExposure.setSingleStep(0.5)
        self.changeExposure.setDecimals(3)
        self.gammaSlider.setValue(self.scaled_gamma)
        self.blacklevelSlider.setValue(self.scaled_blacklevel)
        self.gainSlider.setValue(self.scaled_gain)
        self.gammaValue_Label.setText("{:.2f}".format(self.scaled_gamma))
        self.blacklevelValue_Label.setText("{:.2f}".format(self.scaled_blacklevel))
        self.gainValue_Label.setText("{:.2f}".format(self.scaled_gain))
       
    guifuncs.showSerial(self)

def cambuttons(self):
    self.invertButton.clicked.connect(lambda: guifuncs.invertImage(self))
    self.backgroundButton.clicked.connect(lambda: guifuncs.setBackground(self))
    self.clearbgButton.clicked.connect(lambda: guifuncs.clearBackground(self))
    self.clearbgButton.setEnabled(False)
    self.defaultconditionsButton.clicked.connect(lambda: guifuncs.setDefaultConditions(self))
    self.changeExposure.valueChanged.connect(lambda: guifuncs.setExposure(self))
    self.gammaSlider.valueChanged.connect(lambda: guifuncs.setGamma(self))
    self.blacklevelSlider.valueChanged.connect(lambda: guifuncs.setBlackLevel(self))
    self.gainSlider.valueChanged.connect(lambda: guifuncs.setGain(self))
    for b in (self.loadProfile1, self.loadProfile2, self.loadProfile3, 
              self.saveProfile1, self.saveProfile2, self.saveProfile3):
        b.clicked.connect(lambda: guifuncs.setImageProfile(self))


def _fallback_rheed_image():
    """Create a usable diffraction pattern when the packaged sample is absent."""
    height, width = 480, 640
    y, x = np.mgrid[:height, :width]
    image = np.full((height, width), 8.0, dtype=np.float32)
    image += 24.0 * np.exp(-((y - 250.0) ** 2) / (2.0 * 115.0 ** 2))
    spots = (
        (320, 240, 230, 10, 10),
        (250, 240, 185, 13, 9),
        (390, 240, 185, 13, 9),
        (180, 240, 125, 17, 11),
        (460, 240, 125, 17, 11),
        (285, 175, 105, 12, 12),
        (355, 175, 105, 12, 12),
        (320, 315, 80, 24, 10),
    )
    for center_x, center_y, amplitude, sigma_x, sigma_y in spots:
        exponent = (
            ((x - center_x) ** 2) / (2.0 * sigma_x ** 2)
            + ((y - center_y) ** 2) / (2.0 * sigma_y ** 2)
        )
        image += amplitude * np.exp(-exponent)
    return np.clip(image, 0, 255).astype(np.uint8)


def _load_simulation_image():
    image_path = utils.getAppResourcePath('rheed_spots.png')
    try:
        with Image.open(image_path) as image:
            return np.array(image.convert('L'))
    except (FileNotFoundError, OSError) as exc:
        logger.warning(
            'Simulation image unavailable at {} ({}: {}). Using generated fallback.',
            image_path,
            type(exc).__name__,
            exc,
        )
        return _fallback_rheed_image()


def simulation(self):
    self.rheed_sample_img = _load_simulation_image()
    
    self.enableSimulationButton.clicked.connect(lambda: guifuncs.enableSimulation(self))

def variables(self):
    self.inverted = False
    self.background = None
    self.backgroundset = False
    self.droppedframes = 0
    self.img_number = 0
    self.vid_number = 0
    self.vidname = None
    self.img = None
    self.cimg = None
    self.pim = None
    self.realfps = None
    self.capturefps = None
    self.displayfps = None
    self.analysisfps = None
    self.recordfps = None
    self.video_writer_fps = None
    self.video_writer_codec = None
    self.video_writer_backend = None
    self.fps_sample_size = 30
    self.capture_fps_count = 0
    self.capture_fps_start = None
    self.display_fps_count = 0
    self.display_fps_start = None
    self.plot_fps_count = 0
    self.plot_fps_start = None
    self.video_fps_count = 0
    self.video_fps_start = None
    self.writer = None
    self.recstart = None
    self.recsize = None
    self.raw_recording = False
    self.raw_recorder = None
    self.raw_sequence_name = None
    self.raw_sequence_number = 0
    self.raw_sequence_queue_size = 256
    self.running = False
    self.closing = False
    self.recording = False
    self.frame_buffer = None
    self.frame_render_config = None
    self.frame_source_shape = None
    self.frame_simulation_enabled = False
    self.frame_workers = []
    self.frame_config_timer = None
    self.frame_render_size = None
    self.frame_pipeline_token = None
    self.latest_render_timing = {}
    self.camera_stream_paused = False
    self.paused_camtype = None
    self.paused_stream_was_plotting = False
    self.plotting = False
    self.drawing = False
    self.draw_started = False
    self.beginpos = None
    self.endpos = None
    self.currpos = None
    self.visibleshapes = True
    self.adjusting = None
    self.resizing = False
    self.cursornearshape = False
    self.movingside = None
    self.leftpressed = False
    self.rightpressed = False
    self.midpressed = False
    self.simulateRHEED = False
    self.simulation_time_origin = time.time()
    self.beeping = False
    self.plot_frame_queue = None
    self.plot_analysis_active = False
    self.plot_roi_cache = []
    self.plot_roi_cache_dirty = True
    self.plot_roi_cache_shape = None
    self.plot_visible_timespan = 5.0
    self.plot_filter_window = 11
    self.plot_filtering = True
    self.live_plot_display_enabled = True
    self.fft_plot_display_enabled = True
    self.plot_max_display_points = 5000
    self.fft_max_display_points = 5000
    self.plot_mode = 'sum'
    self.plot_offset = 0
    self.plot_timer = QTimer()
    self.plot_timer.setInterval(40)
    self.plot_result_timer = QTimer()
    self.plot_result_timer.setInterval(10)
    self.plot_process_ctx = None
    self.plot_process = None
    self.plot_task_queue = None
    self.plot_result_queue = None
    self.plot_stop_event = None
    self.plot_process_pending = False
    self.plot_latest_frame_id = -1
    self.plot_shm_slots = 4
    self.plot_shm = None
    self.plot_shm_ids = None
    self.plot_shm_array = None
    self.plot_shm_id_array = None
    self.plot_shm_shape = None
    self.plot_shm_dtype = None
    self.plot_frame_counter = 0
    self.plot_frame_metadata = []
    self.fft_timer = QTimer()
    self.fft_timer.setInterval(200)
    self.fft_result_timer = QTimer()
    self.fft_result_timer.setInterval(30)
    self.fft_process = None
    self.fft_task_queue = None
    self.fft_result_queue = None
    self.fft_stop_event = None
    self.fft_job_counter = 0
    self.fft_latest_job_id = -1
    self.fft_latest_result_job_id = -1
    self.fft_job_pending = False
    self.fft_pending_job_id = None
    self.shapes = {
        'red': {
            'top left': None,
            'bottom right': None,
            'color': (228, 88, 101),
            'rect': None,
            'source_rect': None,
            'time': utils.FloatArrayBuffer(),
            'data': utils.FloatArrayBuffer(),
            'fft_freq': None,
            'fft_psd': None,
            'plot': _optimized_plot_item((228, 88, 101)),
            'filtered': _optimized_plot_item((228, 133, 133)),
            'fftline': _optimized_plot_item((228, 88, 101)),
            },
        'green': {
            'top left': None,
            'bottom right': None,
            'color': (155, 229, 100),
            'rect': None,
            'source_rect': None,
            'time': utils.FloatArrayBuffer(),
            'data': utils.FloatArrayBuffer(),
            'fft_freq': None,
            'fft_psd': None,
            'plot': _optimized_plot_item((155, 229, 100)),
            'filtered': _optimized_plot_item((155, 229, 100)),
            'fftline': _optimized_plot_item((155, 229, 100)),
            },
        'blue': {
            'top left': None,
            'bottom right': None,
            'color': (0, 167, 209),
            'rect': None,
            'source_rect': None,
            'time': utils.FloatArrayBuffer(),
            'data': utils.FloatArrayBuffer(),
            'fft_freq': None,
            'fft_psd': None,
            'plot': _optimized_plot_item((0, 167, 209)),
            'filtered': _optimized_plot_item((0, 167, 209)),
            'fftline': _optimized_plot_item((0, 167, 209)),
            },
        'orange': {
            'top left': None,
            'bottom right': None,
            'color': (244, 187, 71),
            'rect': None,
            'source_rect': None,
            'time': utils.FloatArrayBuffer(),
            'data': utils.FloatArrayBuffer(),
            'fft_freq': None,
            'fft_psd': None,
            'plot': _optimized_plot_item((244, 187, 71)),
            'filtered': _optimized_plot_item((244, 187, 71)),
            'fftline': _optimized_plot_item((244, 187, 71)),
            },
        'purple': {
            'top left': None,
            'bottom right': None,
            'color': (125, 43, 155),
            'rect': None,
            'source_rect': None,
            'time': utils.FloatArrayBuffer(),
            'data': utils.FloatArrayBuffer(),
            'fft_freq': None,
            'fft_psd': None,
            'plot': _optimized_plot_item((125, 43, 155)),
            'filtered': _optimized_plot_item((125, 43, 155)),
            'fftline': _optimized_plot_item((125, 43, 155)),
            },
        }
    self.stored_data = {}
    self.colorindex = 0
    self.activecolor = list(self.shapes.keys())[self.colorindex]
    self.vlines = {}
    self.stopwatch = {
        'clock': QTimer(),
        'paused': False,
        'tstart': 0,
        'tpause': 0
        }
    self.timer = {
        'clock': QTimer(),
        'running': False,
        'paused': False,
        'hours': 0,
        'minutes': 0,
        'seconds': 0,
        'tstart': 0,
        'tpause': 0,
        'runtime': 0,
        'remaining': 0,
        }

def core_ui(self):
    variables(self)
    viewport(self)
    toolbar(self)
    statusbar(self)
    splitters(self)
    stream_toggle_button(self)
    annotation(self)
    colormaps(self)
    timing(self)
    notebook(self)
    plots(self)
    simulation(self)
    fix_bottom_row_layout(self)
    i18n.retranslate_widget_tree(self)
    
def camera_ui(self):
    camsettings(self)
    cambuttons(self)
