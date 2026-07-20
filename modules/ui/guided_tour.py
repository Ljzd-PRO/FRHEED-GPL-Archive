"""Interactive first-run tour for the modern FRHEED interface."""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
from loguru import logger
from PyQt6 import QtCore, QtGui, QtWidgets
from qfluentwidgets import (
    PrimaryPushButton,
    PushButton,
    TeachingTip,
    TeachingTipTailPosition,
    TeachingTipView,
)

from .. import i18n, utils
from .theme import TOKENS


CURRENT_GUIDED_TOUR_VERSION = 1


@dataclass(frozen=True)
class TourStep:
    key: str
    title: str
    content: str
    target: str
    context: str | None = None
    completion: str | None = None


@dataclass
class TourSessionState:
    bottom_tab_index: int
    oscillation_tab_index: int
    simulation: dict[str, object]
    rois: dict[str, dict[str, object]]
    roi_ui: dict[str, object]
    live_plot_view: dict[str, object] | None
    fft_plot_view: dict[str, object] | None
    camera: object
    camera_type: object
    camera_settings: dict[str, float]
    control_states: dict[str, bool]
    liveplot_enabled: bool
    fft_enabled: bool


TOUR_STEPS = (
    TourStep(
        "welcome",
        "Welcome to FRHEED",
        "This short tour introduces the core analysis workflow. You can use Next at any time, or skip and restart the tour later from the Guide menu.",
        "guide_menu",
    ),
    TourStep(
        "simulation",
        "Start with Simulation RHEED",
        "Enable the synthetic RHEED source so you can practice without occupying an industrial camera. The previous simulation state will be restored when the tour ends.",
        "enableSimulationButton",
        "simulation",
        "simulation",
    ),
    TourStep(
        "roi",
        "Draw an ROI frame",
        "Drag on the camera viewport to create a rectangle around an intensity feature. ROI coordinates are stored in the original camera frame, so preview resizing does not move the analysis region.",
        "cameraViewport",
        completion="roi",
    ),
    TourStep(
        "roi_plot",
        "Plot ROI intensity",
        "Select ROI Plot to collect and display intensity from the current ROI. Select it again to stop. ROI editing remains locked while ROI Plot or FFT is active.",
        "liveplotButton",
        "live_plot",
        "roi_plot",
    ),
    TourStep(
        "fft",
        "Open the live FFT spectrum",
        "FFT becomes available after ROI Plot has collected data. Select FFT to display the dominant frequency spectrum, and select it again to stop.",
        "fftButton",
        "live_plot",
        "fft",
    ),
    TourStep(
        "x_axis",
        "Adjust the X axis",
        "Drag the horizontal axis to zoom only X. Double-click the axis to restore its automatic range. Shift+Wheel is the matching shortcut.",
        "live_x_axis",
        "live_plot",
        "x_axis",
    ),
    TourStep(
        "y_axis",
        "Adjust the Y axis",
        "Drag the vertical axis to zoom only Y. Double-click to restore its automatic range. Option/Alt+Wheel does the same, and both gestures also work on FFT.",
        "live_y_axis",
        "live_plot",
        "y_axis",
    ),
    TourStep(
        "camera_settings",
        "Adjust camera parameters",
        "Image Settings exposes the parameters supported by the connected camera. Exposure, Gain, Gamma and Black Level are applied immediately; values changed during this tour are restored afterwards.",
        "camera_settings",
        "camera_settings",
        "camera_settings",
    ),
    TourStep(
        "finish",
        "Core workflow complete",
        "You can now enable Simulation, draw source-stable ROI frames, plot intensity and FFT data, adjust either plot axis, and tune available camera parameters. Finish restores your previous workspace.",
        "guide_menu",
    ),
)


def _copy_qt_value(value):
    if isinstance(value, QtCore.QRectF):
        return QtCore.QRectF(value)
    if isinstance(value, QtCore.QRect):
        return QtCore.QRect(value)
    if isinstance(value, QtCore.QPointF):
        return QtCore.QPointF(value)
    if isinstance(value, QtCore.QPoint):
        return QtCore.QPoint(value)
    return value


def _replace_sequence(buffer, values) -> None:
    buffer.clear()
    if hasattr(buffer, "extend"):
        buffer.extend(values)
        return
    for value in values:
        buffer.append(value)


class TourSpotlightOverlay(QtWidgets.QWidget):
    """Mouse-transparent dimmer that keeps the active target unobscured."""

    def __init__(self, parent: QtWidgets.QWidget):
        super().__init__(parent)
        self._target = None
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.hide()

    def setTarget(self, target: QtWidgets.QWidget | None) -> None:
        self._target = target
        self.updateGeometryFromParent()
        self.update()

    def updateGeometryFromParent(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.setGeometry(parent.rect())
        self.raise_()

    def targetRect(self) -> QtCore.QRectF | None:
        target = self._target
        parent = self.parentWidget()
        if target is None or parent is None or not target.isVisible():
            return None
        top_left = target.mapTo(parent, QtCore.QPoint(0, 0))
        rect = QtCore.QRectF(QtCore.QRect(top_left, target.size())).adjusted(
            -7,
            -7,
            7,
            7,
        )
        return rect.intersected(QtCore.QRectF(self.rect()))

    def paintEvent(self, event) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        outer = QtGui.QPainterPath()
        outer.addRect(QtCore.QRectF(self.rect()))
        target_rect = self.targetRect()
        if target_rect is not None and not target_rect.isEmpty():
            hole = QtGui.QPainterPath()
            hole.addRoundedRect(target_rect, 7, 7)
            outer = outer.subtracted(hole)
        painter.fillPath(outer, QtGui.QColor(4, 9, 14, 122))
        if target_rect is not None and not target_rect.isEmpty():
            painter.setPen(QtGui.QPen(QtGui.QColor(TOKENS.accent), 2))
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(target_rect, 7, 7)


class TourTipView(TeachingTipView):
    def __init__(
        self,
        *,
        title: str,
        content: str,
        progress: str,
        first: bool,
        last: bool,
        on_back,
        on_next,
        on_skip,
        tail_position,
    ):
        super().__init__(
            title=title,
            content=content,
            isClosable=False,
            tailPosition=tail_position,
        )
        self.setMinimumWidth(360)
        self.setMaximumWidth(460)
        self.titleLabel.setMaximumWidth(400)
        self.contentLabel.setWordWrap(True)
        self.contentLabel.setMinimumWidth(0)
        self.contentLabel.setMaximumWidth(400)
        self.contentLabel.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Preferred,
        )

        self.progressLabel = QtWidgets.QLabel(progress, self)
        self.progressLabel.setProperty("uiRole", "muted")
        self.addWidget(self.progressLabel)

        self.statusLabel = QtWidgets.QLabel("", self)
        self.statusLabel.setWordWrap(True)
        self.statusLabel.setMaximumWidth(400)
        self.statusLabel.setProperty("uiRole", "muted")
        self.addWidget(
            self.statusLabel,
            align=QtCore.Qt.AlignmentFlag(0),
        )

        footer = QtWidgets.QWidget(self)
        footer_layout = QtWidgets.QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(6)
        self.skipButton = PushButton(i18n.tr("Skip Tour"), footer)
        self.backButton = PushButton(i18n.tr("Back"), footer)
        self.nextButton = PrimaryPushButton(
            i18n.tr("Finish") if last else i18n.tr("Next"),
            footer,
        )
        self.backButton.setEnabled(not first)
        self.skipButton.clicked.connect(on_skip)
        self.backButton.clicked.connect(on_back)
        self.nextButton.clicked.connect(on_next)
        footer_layout.addWidget(self.skipButton)
        footer_layout.addStretch(1)
        footer_layout.addWidget(self.backButton)
        footer_layout.addWidget(self.nextButton)
        self.addWidget(footer, align=QtCore.Qt.AlignmentFlag.AlignRight)

        self.setTabOrder(self.skipButton, self.backButton)
        self.setTabOrder(self.backButton, self.nextButton)
        self.nextButton.setDefault(True)

    def setStepStatus(self, text: str, *, completed: bool = False) -> None:
        self.statusLabel.setText(text)
        self.statusLabel.setProperty(
            "statusRole",
            "success" if completed else "",
        )
        self.statusLabel.style().unpolish(self.statusLabel)
        self.statusLabel.style().polish(self.statusLabel)
        self.statusLabel.updateGeometry()
        QtCore.QTimer.singleShot(0, self._resize_tip_window)

    def _resize_tip_window(self) -> None:
        tip = self.window()
        if not isinstance(tip, TeachingTip):
            return
        tip.adjustSize()
        tip.move(tip.manager.position(tip))


class GuidedTourController(QtCore.QObject):
    activeChanged = QtCore.pyqtSignal(bool)
    stepChanged = QtCore.pyqtSignal(int, str)
    ended = QtCore.pyqtSignal(str)

    _DISRUPTIVE_CONTROLS = (
        "changesourceButton",
        "captureButton",
        "recordButton",
        "userButton",
        "sampleButton",
        "directoryButton",
        "streamToggleButton",
        "menuChangeDirectory",
        "menuStartTiffRawSequence",
        "menuStartNpyRawSequence",
        "menuStopRawSequence",
    )
    _SIMULATION_CHECKS = (
        "enableSimulationButton",
        "simulatedShutterButton",
        "spacingCheckbox",
        "intensityCheckbox",
        "simulationTestModeCheckbox",
    )
    _SIMULATION_VALUES = (
        "spacingFrequencySpinbox",
        "spacingVarianceSpinbox",
        "intensityFrequencySpinbox",
        "intensityVarianceSpinbox",
        "simulationTestMultiplierSpinbox",
        "simulationTimeSpeedSpinbox",
    )
    _CAMERA_SETTINGS = (
        "changeExposure",
        "gainSlider",
        "gammaSlider",
        "blacklevelSlider",
    )

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.steps = TOUR_STEPS
        self._active = False
        self._index = -1
        self._state: TourSessionState | None = None
        self._tip = None
        self._tip_view = None
        self._target = None
        self._presentation_token = 0
        self._completed_steps: set[str] = set()
        self._overlay = TourSpotlightOverlay(window)
        start_action = getattr(window, "actionStartGuidedTour", None)
        if start_action is not None:
            start_action.triggered.connect(self._start_from_menu)
        self._connect_interaction_signals()
        self._connect_geometry_signals()
        window.installEventFilter(self)
        self.updateGuidePage()

    def isActive(self) -> bool:
        return self._active

    def shouldAutoStart(self) -> bool:
        try:
            seen = int(
                self.window.config["Default"].get("guided_tour_version", "0")
                or 0
            )
        except (AttributeError, KeyError, TypeError, ValueError):
            seen = 0
        return seen < CURRENT_GUIDED_TOUR_VERSION

    def startIfNeeded(self) -> bool:
        if not self.shouldAutoStart() or getattr(self.window, "closing", False):
            return False
        app = QtWidgets.QApplication.instance()
        if app is not None and app.activeModalWidget() is not None:
            QtCore.QTimer.singleShot(250, self.startIfNeeded)
            return False
        if not self.window.isVisible():
            QtCore.QTimer.singleShot(250, self.startIfNeeded)
            return False
        return self.start(auto=True)

    def start(self, auto: bool = False) -> bool:
        if self._active:
            return True
        if self._has_active_experiment_work():
            self._notify(
                "Guided tour unavailable",
                "Stop recording, ROI Plot and FFT before starting the guided tour.",
                level="info",
            )
            return False

        self._state = self._capture_state()
        self._active = True
        self._index = 0
        self._completed_steps.clear()
        self.window._guided_tour_suppress_notices = True
        self.window._guided_tour_practice_active = True
        self._set_disruptive_controls_enabled(False)
        self.updateGuidePage()
        self.activeChanged.emit(True)
        self._show_current_step()
        return True

    def next(self) -> None:
        if not self._active:
            return
        if self._index >= len(self.steps) - 1:
            self.finish()
            return
        self._index += 1
        self._show_current_step()

    def previous(self) -> None:
        if not self._active or self._index <= 0:
            return
        self._index -= 1
        self._show_current_step()

    def skip(self) -> None:
        self._end("skipped", mark_seen=True, notify=True)

    def finish(self) -> None:
        self._end("completed", mark_seen=True, notify=True)

    def shutdown(self) -> None:
        self._end("shutdown", mark_seen=False, notify=False)

    def retranslate(self) -> None:
        self.updateGuidePage()
        if self._active:
            self._show_current_step()

    def _start_from_menu(self, _checked: bool = False) -> None:
        self.start(auto=False)

    def updateGuidePage(self) -> None:
        action = getattr(self.window, "actionStartGuidedTour", None)
        if action is None:
            return
        if self._active:
            state = i18n.tr("Tour in progress")
        elif self.shouldAutoStart():
            state = i18n.tr("Ready to start")
        else:
            state = i18n.tr("Tour viewed")
        action.setText(i18n.tr("Start Guided Tour"))
        action.setToolTip(state)
        action.setStatusTip(state)
        action.setEnabled(not self._active)

    def eventFilter(self, watched, event):
        if self._active and event.type() in (
            QtCore.QEvent.Type.Resize,
            QtCore.QEvent.Type.Move,
            QtCore.QEvent.Type.LayoutRequest,
            QtCore.QEvent.Type.Show,
        ):
            self._schedule_geometry_refresh()
        return super().eventFilter(watched, event)

    def _has_active_experiment_work(self) -> bool:
        fft_button = getattr(self.window, "fftButton", None)
        return bool(
            getattr(self.window, "recording", False)
            or getattr(self.window, "raw_recording", False)
            or getattr(self.window, "raw_recorder", None) is not None
            or getattr(self.window, "plotting", False)
            or (fft_button is not None and fft_button.isChecked())
        )

    def _connect_interaction_signals(self) -> None:
        window = self.window
        simulation = getattr(window, "enableSimulationButton", None)
        if simulation is not None:
            simulation.toggled.connect(
                lambda checked: self._record_completion("simulation", checked)
            )
        viewport = getattr(window, "cameraViewport", None)
        if viewport is not None:
            viewport.roiCreated.connect(
                lambda *_args: self._record_completion("roi", True)
            )
        live_button = getattr(window, "liveplotButton", None)
        if live_button is not None:
            live_button.toggled.connect(
                lambda checked: self._record_completion("roi_plot", checked)
            )
        fft_button = getattr(window, "fftButton", None)
        if fft_button is not None:
            fft_button.toggled.connect(
                lambda checked: self._record_completion("fft", checked)
            )
        plot = getattr(window, "livePlotAxes", None)
        if plot is not None and hasattr(plot, "axisAutoRangeChanged"):
            plot.axisAutoRangeChanged.connect(self._on_axis_auto_changed)
        for name in self._CAMERA_SETTINGS:
            widget = getattr(window, name, None)
            if widget is not None and hasattr(widget, "valueChanged"):
                widget.valueChanged.connect(
                    lambda _value, widget_name=name: self._on_camera_setting_changed(
                        widget_name
                    )
                )

    def _connect_geometry_signals(self) -> None:
        for name in ("horizontalSplitter", "topSplitter", "bottomSplitter"):
            splitter = getattr(self.window, name, None)
            if splitter is not None:
                splitter.splitterMoved.connect(
                    lambda *_args: self._schedule_geometry_refresh()
                )
        for name in ("bottomTabs", "OscillationTabs"):
            tabs = getattr(self.window, name, None)
            if tabs is not None:
                tabs.currentChanged.connect(
                    lambda *_args: self._schedule_geometry_refresh()
                )

    def _on_axis_auto_changed(self, axis: str, enabled: bool) -> None:
        if not enabled and axis in ("x", "y"):
            self._record_completion(f"{axis}_axis", True)

    def _on_camera_setting_changed(self, name: str) -> None:
        if not self._active or self._state is None:
            return
        original = self._state.camera_settings.get(name)
        widget = getattr(self.window, name, None)
        if original is None or widget is None or not widget.isEnabled():
            return
        if not math.isclose(float(widget.value()), original, rel_tol=1e-9, abs_tol=1e-9):
            self._record_completion("camera_settings", True)

    def _record_completion(self, key: str, completed: bool) -> None:
        if not self._active or not completed:
            return
        self._completed_steps.add(key)
        if self.steps[self._index].completion == key:
            self._update_tip_status()

    def _show_current_step(self) -> None:
        if not self._active or not 0 <= self._index < len(self.steps):
            return
        self._presentation_token += 1
        token = self._presentation_token
        self._close_tip()
        step = self.steps[self._index]
        self._select_context(step.context)
        QtCore.QTimer.singleShot(
            0,
            lambda: self._present_step(token) if self._active else None,
        )

    def _present_step(self, token: int) -> None:
        if token != self._presentation_token or not self._active:
            return
        step = self.steps[self._index]
        target = self._resolve_target(step.target)
        if target is None:
            logger.warning("Guided tour target is unavailable: {}", step.target)
            target = getattr(self.window, "centralWidget", lambda: self.window)()
        self._ensure_target_visible(target)
        tail = self._tail_position(target)
        content = self._step_content(step)
        view = TourTipView(
            title=i18n.tr(step.title),
            content=content,
            progress=i18n.tr(
                "Step {current} of {total}",
                current=self._index + 1,
                total=len(self.steps),
            ),
            first=self._index == 0,
            last=self._index == len(self.steps) - 1,
            on_back=self.previous,
            on_next=self.next,
            on_skip=self.skip,
            tail_position=tail,
        )
        self._tip_view = view
        self._update_tip_status()
        self._tip = TeachingTip.make(
            view,
            target,
            duration=-1,
            tailPosition=tail,
            parent=self.window,
            isDeleteOnClose=True,
        )
        self._target = target
        target.installEventFilter(self)
        self._overlay.setTarget(target)
        self._overlay.show()
        self._overlay.raise_()
        self.stepChanged.emit(self._index, step.key)
        QtCore.QTimer.singleShot(0, self._refresh_geometry)

    def _resolve_target(self, target_name: str):
        if target_name == "guide_menu":
            menu_bar = getattr(self.window, "menubar", self.window.menuBar())
            if (
                menu_bar is not None
                and not menu_bar.isNativeMenuBar()
                and menu_bar.isVisible()
                and menu_bar.height() > 0
            ):
                return menu_bar
            return getattr(
                self.window,
                "toolbarHost",
                self.window.centralWidget(),
            )
        if target_name == "live_x_axis":
            plot = getattr(self.window, "livePlotAxes", None)
            return plot.axisWidget("x") if plot is not None else None
        if target_name == "live_y_axis":
            plot = getattr(self.window, "livePlotAxes", None)
            return plot.axisWidget("y") if plot is not None else None
        if target_name == "camera_settings":
            sections = getattr(self.window, "settingsSections", ())
            return sections[1] if len(sections) > 1 else getattr(
                self.window,
                "changeExposure",
                None,
            )
        return getattr(self.window, target_name, None)

    def _select_context(self, context: str | None) -> None:
        if context == "simulation":
            self.window.bottomTabs.setCurrentWidget(self.window.simulationTab)
        elif context == "camera_settings":
            self.window.bottomTabs.setCurrentWidget(self.window.tabImagesettings)
        if context == "live_plot":
            self.window.OscillationTabs.setCurrentWidget(self.window.tabLiveData)

    def _ensure_target_visible(self, target) -> None:
        page = target
        while page is not None and page is not self.window:
            if isinstance(page, QtWidgets.QScrollArea):
                page.ensureWidgetVisible(target, 18, 18)
                break
            page = page.parentWidget()
        for scroll in self.window.findChildren(QtWidgets.QScrollArea):
            if scroll.widget() is not None and scroll.widget().isAncestorOf(target):
                scroll.ensureWidgetVisible(target, 18, 18)

    def _tail_position(self, target) -> TeachingTipTailPosition:
        center = target.mapTo(self.window, target.rect().center())
        width = max(1, self.window.width())
        height = max(1, self.window.height())
        if center.y() < height * 0.38:
            return TeachingTipTailPosition.TOP
        if center.y() > height * 0.68:
            return TeachingTipTailPosition.BOTTOM
        if center.x() < width * 0.5:
            return TeachingTipTailPosition.LEFT
        return TeachingTipTailPosition.RIGHT

    def _step_content(self, step: TourStep) -> str:
        content = i18n.tr(step.content)
        if step.key == "roi" and getattr(self.window, "cimg", None) is None:
            content += "\n\n" + i18n.tr(
                "No preview frame is available yet. Enable Simulation RHEED or connect a camera before drawing an ROI."
            )
        if step.key == "fft":
            button = getattr(self.window, "fftButton", None)
            if button is not None and not button.isEnabled():
                content += "\n\n" + i18n.tr(
                    "FFT is waiting for ROI Plot data; you may continue and return later."
                )
        if step.key == "camera_settings" and not self._available_camera_settings():
            content += "\n\n" + i18n.tr(
                "The current camera exposes no adjustable parameters here. This step remains informational."
            )
        return content

    def _update_tip_status(self) -> None:
        if self._tip_view is None or not self._active:
            return
        step = self.steps[self._index]
        if step.completion is None:
            self._tip_view.setStepStatus(i18n.tr("Use Next when you are ready."))
            return
        completed = self._is_step_completed(step.completion)
        if completed:
            text = i18n.tr("Action completed. Continue when ready.")
        elif step.completion == "camera_settings" and not self._available_camera_settings():
            text = i18n.tr("No adjustable setting is available for this camera.")
        else:
            text = i18n.tr("Try the highlighted action, or continue without changing anything.")
        self._tip_view.setStepStatus(text, completed=completed)

    def _is_step_completed(self, completion: str) -> bool:
        if completion in self._completed_steps:
            return True
        if completion == "simulation":
            return bool(self.window.enableSimulationButton.isChecked())
        if completion == "roi":
            return any(
                shape.get("source_rect") is not None
                for shape in getattr(self.window, "shapes", {}).values()
            )
        if completion == "roi_plot":
            return bool(getattr(self.window, "plotting", False))
        if completion == "fft":
            return bool(self.window.fftButton.isChecked())
        if completion == "x_axis":
            return not self.window.livePlotAxes.isAxisAuto("x")
        if completion == "y_axis":
            return not self.window.livePlotAxes.isAxisAuto("y")
        return False

    def _available_camera_settings(self) -> list[str]:
        return [
            name
            for name in self._CAMERA_SETTINGS
            if getattr(self.window, name, None) is not None
            and getattr(self.window, name).isEnabled()
        ]

    def _schedule_geometry_refresh(self) -> None:
        if self._active:
            QtCore.QTimer.singleShot(0, self._refresh_geometry)

    def _refresh_geometry(self) -> None:
        if not self._active:
            return
        self._overlay.updateGeometryFromParent()
        self._overlay.update()
        if self._tip is not None and self._tip.isVisible():
            self._tip.move(self._tip.manager.position(self._tip))

    def _close_tip(self) -> None:
        if self._target is not None:
            self._target.removeEventFilter(self)
        self._target = None
        if self._tip is not None:
            try:
                self._tip.close()
            except RuntimeError:
                pass
        self._tip = None
        self._tip_view = None

    def _capture_state(self) -> TourSessionState:
        simulation = {}
        for name in self._SIMULATION_CHECKS:
            widget = getattr(self.window, name, None)
            if widget is not None:
                simulation[name] = bool(widget.isChecked())
        for name in self._SIMULATION_VALUES:
            widget = getattr(self.window, name, None)
            if widget is not None:
                simulation[name] = float(widget.value())

        rois = {}
        for color, shape in getattr(self.window, "shapes", {}).items():
            state = {
                name: _copy_qt_value(shape.get(name))
                for name in ("source_rect", "rect", "top left", "bottom right")
            }
            state["time"] = list(shape.get("time", ()))
            state["data"] = list(shape.get("data", ()))
            for item_name in ("plot", "filtered", "fftline"):
                item = shape.get(item_name)
                state[item_name] = (
                    np.array(getattr(item, "_x", ()), copy=True),
                    np.array(getattr(item, "_y", ()), copy=True),
                )
            for value_name in ("fft_freq", "fft_psd"):
                value = shape.get(value_name)
                state[value_name] = (
                    None if value is None else np.array(value, copy=True)
                )
            rois[color] = state

        roi_ui = {
            "activecolor": getattr(self.window, "activecolor", None),
            "colorindex": getattr(self.window, "colorindex", 0),
            "visibleshapes": getattr(self.window, "visibleshapes", True),
            "draw_checked": bool(self.window.drawButton.isChecked()),
            "move_checked": bool(self.window.moveshapesButton.isChecked()),
            "live_period_text": self.window.livePlotTLabel.text(),
            "fft_frequency_text": self.window.fftPlotFLabel.text(),
        }
        camera_settings = {
            name: float(getattr(self.window, name).value())
            for name in self._available_camera_settings()
        }
        control_states = {
            name: bool(getattr(self.window, name).isEnabled())
            for name in self._DISRUPTIVE_CONTROLS
            if getattr(self.window, name, None) is not None
        }
        live_plot_view = (
            self.window.livePlotAxes.viewState()
            if hasattr(self.window.livePlotAxes, "viewState")
            else None
        )
        fft_plot_view = (
            self.window.fftPlotAxes.viewState()
            if hasattr(self.window.fftPlotAxes, "viewState")
            else None
        )
        return TourSessionState(
            bottom_tab_index=self.window.bottomTabs.currentIndex(),
            oscillation_tab_index=self.window.OscillationTabs.currentIndex(),
            simulation=simulation,
            rois=rois,
            roi_ui=roi_ui,
            live_plot_view=live_plot_view,
            fft_plot_view=fft_plot_view,
            camera=getattr(self.window, "cam", None),
            camera_type=getattr(self.window, "camtype", None),
            camera_settings=camera_settings,
            control_states=control_states,
            liveplot_enabled=self.window.liveplotButton.isEnabled(),
            fft_enabled=self.window.fftButton.isEnabled(),
        )

    def _restore_state(self) -> list[str]:
        state = self._state
        if state is None:
            return []
        errors = []
        try:
            self._stop_tour_analysis()
        except Exception as exc:
            logger.exception("Failed to stop guided-tour analysis workers.")
            errors.append(str(exc))
        try:
            self._restore_simulation(state.simulation)
        except Exception as exc:
            logger.exception("Failed to restore simulation state after guided tour.")
            errors.append(str(exc))
        try:
            self._restore_rois(state)
        except Exception as exc:
            logger.exception("Failed to restore ROI state after guided tour.")
            errors.append(str(exc))
        try:
            if state.live_plot_view is not None:
                self.window.livePlotAxes.restoreViewState(state.live_plot_view)
            if state.fft_plot_view is not None:
                self.window.fftPlotAxes.restoreViewState(state.fft_plot_view)
        except Exception as exc:
            logger.exception("Failed to restore plot view after guided tour.")
            errors.append(str(exc))
        try:
            self._restore_camera_settings(state)
        except Exception as exc:
            logger.exception("Failed to restore camera settings after guided tour.")
            errors.append(str(exc))

        try:
            self.window.bottomTabs.setCurrentIndex(state.bottom_tab_index)
            self.window.OscillationTabs.setCurrentIndex(state.oscillation_tab_index)
        except Exception as exc:
            logger.exception("Failed to restore selected tabs after guided tour.")
            errors.append(str(exc))
        try:
            self._restore_disruptive_controls(state.control_states)
        except Exception as exc:
            logger.exception("Failed to restore controls after guided tour.")
            errors.append(str(exc))
        return errors

    def _restore_simulation(self, values: dict[str, object]) -> None:
        for name in (*self._SIMULATION_VALUES, *self._SIMULATION_CHECKS[1:]):
            widget = getattr(self.window, name, None)
            if widget is None or name not in values:
                continue
            previous = widget.blockSignals(True)
            try:
                if hasattr(widget, "setChecked"):
                    widget.setChecked(bool(values[name]))
                else:
                    widget.setValue(values[name])
            finally:
                widget.blockSignals(previous)

        enable = getattr(self.window, "enableSimulationButton", None)
        if enable is not None and "enableSimulationButton" in values:
            desired = bool(values["enableSimulationButton"])
            previous = enable.blockSignals(True)
            enable.setChecked(desired)
            enable.blockSignals(previous)
            from .. import guifuncs

            guifuncs.enableSimulation(self.window)

    def _restore_rois(self, state: TourSessionState) -> None:
        shapes = getattr(self.window, "shapes", {})
        for color, saved in state.rois.items():
            shape = shapes.get(color)
            if shape is None:
                continue
            for name in ("source_rect", "rect", "top left", "bottom right"):
                shape[name] = _copy_qt_value(saved.get(name))
            _replace_sequence(shape["time"], saved["time"])
            _replace_sequence(shape["data"], saved["data"])
            for item_name in ("plot", "filtered", "fftline"):
                item = shape.get(item_name)
                if item is not None:
                    item.setData(*saved[item_name])
            for value_name in ("fft_freq", "fft_psd"):
                value = saved[value_name]
                shape[value_name] = (
                    None if value is None else np.array(value, copy=True)
                )

        self.window.activecolor = state.roi_ui["activecolor"]
        self.window.colorindex = state.roi_ui["colorindex"]
        self.window.visibleshapes = state.roi_ui["visibleshapes"]
        for widget, checked in (
            (self.window.drawButton, state.roi_ui["draw_checked"]),
            (self.window.moveshapesButton, state.roi_ui["move_checked"]),
        ):
            previous = widget.blockSignals(True)
            widget.setChecked(checked)
            widget.blockSignals(previous)
        self.window.livePlotTLabel.setText(state.roi_ui["live_period_text"])
        self.window.fftPlotFLabel.setText(state.roi_ui["fft_frequency_text"])
        from .. import guifuncs

        guifuncs.syncViewportRois(self.window)

    def _restore_camera_settings(self, state: TourSessionState) -> None:
        if not state.camera_settings:
            return
        if (
            getattr(self.window, "cam", None) is not state.camera
            or getattr(self.window, "camtype", None) != state.camera_type
        ):
            raise RuntimeError(
                i18n.tr("The camera changed during the tour; previous parameters were not restored.")
            )
        for name, value in state.camera_settings.items():
            widget = getattr(self.window, name, None)
            if widget is None or not widget.isEnabled():
                continue
            if not math.isclose(
                float(widget.value()),
                value,
                rel_tol=1e-9,
                abs_tol=1e-9,
            ):
                widget.setValue(value)

    def _stop_tour_analysis(self) -> None:
        from .. import guifuncs

        fft_button = getattr(self.window, "fftButton", None)
        if fft_button is not None:
            previous = fft_button.blockSignals(True)
            fft_button.setChecked(False)
            fft_button.blockSignals(previous)
        guifuncs.stopFFTTimer(self.window)
        guifuncs.stopFFTProcess(self.window)
        guifuncs.updateFFTButtonIcon(self.window)

        self.window.plotting = False
        live_button = getattr(self.window, "liveplotButton", None)
        if live_button is not None:
            previous = live_button.blockSignals(True)
            live_button.setChecked(False)
            live_button.blockSignals(previous)
        guifuncs.stopPlotTimer(self.window)
        guifuncs.stopPlotProcess(self.window)
        guifuncs.updateRoiEditingLock(self.window)
        if self._state is not None:
            self.window.liveplotButton.setEnabled(self._state.liveplot_enabled)
            self.window.fftButton.setEnabled(self._state.fft_enabled)

    def _set_disruptive_controls_enabled(self, enabled: bool) -> None:
        for name in self._DISRUPTIVE_CONTROLS:
            widget = getattr(self.window, name, None)
            if widget is not None:
                widget.setEnabled(enabled)

    def _restore_disruptive_controls(self, states: dict[str, bool]) -> None:
        for name, enabled in states.items():
            widget = getattr(self.window, name, None)
            if widget is not None:
                widget.setEnabled(enabled)

    def _end(self, outcome: str, *, mark_seen: bool, notify: bool) -> None:
        if not self._active:
            return
        self._presentation_token += 1
        self._close_tip()
        self._overlay.hide()
        errors = self._restore_state()
        self._active = False
        self._index = -1
        self.window._guided_tour_suppress_notices = False
        self.window._guided_tour_practice_active = False
        if mark_seen:
            self._mark_seen()
        self.updateGuidePage()
        self.activeChanged.emit(False)
        self.ended.emit(outcome)
        self._state = None
        if notify and not getattr(self.window, "closing", False):
            if errors:
                self._notify(
                    "Guided tour ended with restore issues",
                    "Some workspace values could not be restored. Check the application status before continuing.",
                    level="warning",
                )
            elif outcome == "completed":
                self._notify(
                    "Guided tour completed",
                    "Your previous workspace has been restored. Restart the tour from the Guide menu at any time.",
                    level="success",
                )
            elif outcome == "skipped":
                self._notify(
                    "Guided tour skipped",
                    "Your previous workspace has been restored. Restart the tour from the Guide menu at any time.",
                    level="info",
                )

    def _mark_seen(self) -> None:
        try:
            self.window.config["Default"]["guided_tour_version"] = str(
                CURRENT_GUIDED_TOUR_VERSION
            )
            utils.writeConfig(self.window.configfile, self.window.config)
        except Exception:
            logger.exception("Failed to save guided tour completion state.")

    def _notify(self, title: str, content: str, *, level: str) -> None:
        from .. import guifuncs

        guifuncs.showOperationNotice(
            self.window,
            title,
            content,
            level=level,
            duration=4000,
        )


__all__ = [
    "CURRENT_GUIDED_TOUR_VERSION",
    "GuidedTourController",
    "TourSessionState",
    "TourSpotlightOverlay",
    "TourStep",
]
