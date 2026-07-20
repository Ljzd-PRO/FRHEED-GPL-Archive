#!/usr/bin/env python3
"""Capture deterministic FRHEED UI review screenshots with real Qt widgets."""

from __future__ import annotations

import argparse
import configparser
import os
from pathlib import Path
import subprocess
import sys
import time

os.environ.setdefault("QT_API", "pyqt6")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

TOOL_TABS = {
    "annotate": 0,
    "settings": 1,
    "colormap": 2,
    "timer": 3,
    "notes": 4,
    "simulation": 5,
}
REVIEW_SCENARIOS = (
    "standard",
    "long-text",
    "empty",
    "low-contrast",
    "simulation-enabled",
    "profile-edit",
    "diagnostics",
    "live-logs",
    "error-popup",
    "analysis-active",
    "camera-zoom-pan",
    "recording-active",
    "old-data",
    "old-data-x-manual",
    "old-data-y-manual",
    "axis-x-hover",
    "axis-y-hover",
    "peak-info",
    "file-menu",
    "view-menu",
    "tour-welcome",
    "tour-roi",
    "tour-axis",
    "tour-settings",
)
REVIEW_SIZES = ((800, 600), (1024, 720), (1440, 900), (1920, 1080))
LANGUAGES = ("en_US", "zh_CN", "zh_TW")


def _load_ui_dependencies() -> None:
    """Keep the matrix orchestrator free of Qt/VisPy process state."""
    if "QtWidgets" in globals():
        return
    global QtCore, QtGui, QtWidgets, np
    global build, guifuncs, i18n, utils, version, RoiOverlay, GuidedTourController, ModernUi
    global PlotWidget
    global LOG_EVENTS, LogEntry, ErrorNotificationDialog
    import numpy as np
    from PyQt6 import QtCore, QtGui, QtWidgets

    import resources_rc  # noqa: F401
    from modules import build, guifuncs, i18n, utils, version
    from modules.fastplot_compat import PlotWidget
    from modules.logging_utils import LOG_EVENTS, LogEntry
    from modules.ui.camera_viewport import RoiOverlay
    from modules.ui.guided_tour import GuidedTourController
    from modules.ui.log_viewer import ErrorNotificationDialog
    from modules.ui.modern_main import ModernUi


def parse_size(value: str) -> tuple[int, int]:
    try:
        width, height = (int(part) for part in value.lower().split("x", 1))
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("size must use WIDTHxHEIGHT") from exc
    if width < 800 or height < 600:
        raise argparse.ArgumentTypeError("minimum review size is 800x600")
    return width, height


def populate_demo(window) -> None:
    _load_ui_dependencies()
    window.userLabel.setText("ljzd")
    window.sampleLabel.setText("GaAs calibration")
    window.activePathLabel.setText("/data/FRHEED/GaAs/2026-07-14")
    i18n.set_text(window.livePlotFreqLabel, "Live ROI intensity")
    i18n.set_text(window.livePlotTEqualsLabel, "Period")
    window.livePlotTLabel.setText("3.12 s")
    i18n.set_text(window.fftPlotPeakLabel, "Frequency spectrum")
    window.fftPlotFLabel.setText("0.320 Hz")
    i18n.set_text(window.mainstatus, "Acquiring simulation frame")
    i18n.set_text(window.droppedframestatus, "Skipped preview frames: {count} ", count=0)
    i18n.set_text(window.colormapstatus, "Colormap: Gray")
    i18n.set_text(window.camerastatus, "Simulation")
    window.serialstatus.setText("S/N: DEMO-001")
    window.fpsstatus.setText(" | ".join((
        i18n.tr("Capture FPS: {value}", value="60.00"),
        i18n.tr("Display FPS: {value}", value="60.00"),
    )))
    window.setSampleName.setText("GaAs (001)")
    window.setOrientation.setText("[110]")
    window.setGrowthLayer.setText("GaAs buffer")
    window.setMisc.setText("RHEED intensity calibration")

    image = QtGui.QImage(str(PROJECT_ROOT / "rheed_spots.png"))
    if image.isNull():
        raise RuntimeError("Could not load rheed_spots.png")
    window.cameraViewport.set_frame(image, (480, 640), frame_id=18432)
    window.cameraViewport.set_rois({
        "red": RoiOverlay("red", (228, 88, 101), QtCore.QRectF(267, 168, 108, 132), True),
        "green": RoiOverlay("green", (155, 229, 100), QtCore.QRectF(174, 216, 92, 94)),
        "blue": RoiOverlay("blue", (0, 167, 209), QtCore.QRectF(386, 214, 86, 98)),
    })

    rng = np.random.default_rng(7)
    seconds = np.linspace(0.0, 30.0, 2400)
    signals = {
        "red": 1.58 + 0.24*np.sin(2*np.pi*0.320*seconds) + rng.normal(0, 0.012, seconds.size),
        "green": 1.05 + 0.16*np.sin(2*np.pi*0.320*seconds + 0.55) + rng.normal(0, 0.010, seconds.size),
        "blue": 0.67 + 0.11*np.sin(2*np.pi*0.320*seconds + 1.25) + rng.normal(0, 0.008, seconds.size),
    }
    for color, values in signals.items():
        window.shapes[color]["plot"].setData(seconds, values)

    frequencies = np.linspace(0.0, 2.0, 1200)
    spectra = {
        "red": np.exp(-0.5*((frequencies-0.320)/0.025)**2),
        "green": 0.68*np.exp(-0.5*((frequencies-0.320)/0.029)**2),
        "blue": 0.45*np.exp(-0.5*((frequencies-0.320)/0.032)**2),
    }
    for color, values in spectra.items():
        window.shapes[color]["fftline"].setData(frequencies, values)
    window.livePlotAxes.enableAutoRange()
    window.fftPlotAxes.enableAutoRange()
    window.livePlotAxes.update()
    window.fftPlotAxes.update()


def apply_review_scenario(window, scenario: str) -> None:
    """Apply deterministic edge-case state without starting acquisition."""
    _load_ui_dependencies()
    if scenario not in REVIEW_SCENARIOS:
        raise ValueError(f"Unknown review scenario: {scenario}")
    if scenario == "long-text":
        window.setSampleName.setText(
            "Molecular-beam epitaxy calibration sample GaAs (001) run 2026-07-15"
        )
        window.setOrientation.setText("[1 -1 0] azimuth with extended alignment note")
        window.setGrowthLayer.setText(
            "GaAs buffer / AlGaAs superlattice / quantum-well calibration layer"
        )
        window.setMisc.setText(
            "RHEED intensity calibration during a deliberately long experimental note "
            "used to verify two-line elision and full-value tooltips."
        )
    elif scenario == "empty":
        for edit in (
            window.setSampleName,
            window.setOrientation,
            window.setGrowthLayer,
            window.setMisc,
        ):
            edit.clear()
    elif scenario == "low-contrast":
        background = QtGui.QColor("#24313B")
        foreground = QtGui.QColor("#3A4853")
        window.annobgcolorButton.setCurrentColor(background)
        window.annotextcolorButton.setCurrentColor(foreground)
        window.annotationFrame.set_colors(background, foreground)
    elif scenario == "simulation-enabled":
        i18n.set_text(window.enableSimulationButton, "Disable RHEED Simulation")
        window.enableSimulationButton.setChecked(True)
        window.simulatedShutterButton.setEnabled(True)
        for widgets in window.simulationOscillationRows:
            for widget in widgets:
                widget.setEnabled(True)
        window.simulationTestModeCheckbox.setEnabled(True)
    elif scenario == "profile-edit":
        names = ("Low noise", "Fast alignment", "Long exposure")
        for row, name in zip(window.profileRows, names, strict=True):
            row.nameEdit.setText(name)
    elif scenario == "diagnostics":
        build._show_status_diagnostics(window)
    elif scenario in {"live-logs", "error-popup"}:
        LOG_EVENTS.clear()
        entries = (
            LogEntry(
                1,
                "2026-07-16 15:42:10.114",
                "INFO",
                20,
                "modules.cameras:autoConnect:1021",
                "HikRobot USB camera selected: MV-CS016-10UC [DA4861380]",
            ),
            LogEntry(
                2,
                "2026-07-16 15:42:10.287",
                "SUCCESS",
                25,
                "FRHEED:__init__:142",
                "Camera stream initialized at 60.00 FPS",
            ),
            LogEntry(
                3,
                "2026-07-16 15:42:12.603",
                "WARNING",
                30,
                "modules.guifuncs:applyRenderResult:1008",
                "Preview skipped 2 stale frames while analysis remained active",
            ),
            LogEntry(
                4,
                "2026-07-16 15:42:18.912",
                "ERROR",
                40,
                "modules.guifuncs:recordVideo:1934",
                "Failed to open video writer in the selected output directory",
                "PermissionError: [Errno 13] Permission denied: 'recording.mp4'",
            ),
        )
        for entry in entries:
            LOG_EVENTS.publish(entry)
        if scenario == "live-logs":
            build._show_live_logs(window)
        else:
            dialog = ErrorNotificationDialog(window)
            dialog.add_error(entries[-1])
            window.errorNotificationDialog = dialog
    elif scenario == "analysis-active":
        window.liveplotButton.setEnabled(True)
        window.liveplotButton.setChecked(True)
        window.fftButton.setEnabled(True)
        window.fftButton.setChecked(True)
        guifuncs.updateFFTButtonIcon(window)
    elif scenario == "camera-zoom-pan":
        viewport = window.cameraViewport
        viewport.zoom_at(viewport.content_rect().center(), 1.8)
        if not window.panViewportButton.isChecked():
            window.panViewportButton.click()
    elif scenario == "recording-active":
        window.recording = True
        guifuncs.updateRecordingButton(window)
    elif scenario.startswith("old-data"):
        seconds = np.linspace(0.0, 30.0, 2400)
        window.stored_data = {
            "1": {
                "red": {
                    "time": seconds.copy(),
                    "data": 1.58 + 0.24*np.sin(2*np.pi*0.320*seconds),
                },
                "green": {
                    "time": seconds.copy(),
                    "data": 1.05 + 0.16*np.sin(2*np.pi*0.320*seconds + 0.55),
                },
                "blue": {
                    "time": seconds.copy(),
                    "data": 0.67 + 0.11*np.sin(2*np.pi*0.320*seconds + 1.25),
                },
            }
        }
        axes = guifuncs.plotStoredData(window, "1")
        window.OscillationTabs.setCurrentWidget(window.tabOldData)
        if scenario == "old-data-x-manual":
            axes.setXRange(8.0, 18.0)
            axes.update()
        elif scenario == "old-data-y-manual":
            axes.setYRange(0.8, 1.4)
            axes.update()
    elif scenario == "axis-x-hover":
        window.livePlotAxes._x_axis._hovered = True
        window.livePlotAxes._x_axis.update()
    elif scenario == "axis-y-hover":
        window.livePlotAxes._y_label._hovered = True
        window.livePlotAxes._y_label.update()
    elif scenario == "peak-info":
        window.livePlotPeaksInfoButton.showTeachingTip()
        window._review_popup = window.livePlotPeaksInfoButton._tip
    elif scenario == "file-menu":
        window.menuFile.popup(window.mapToGlobal(QtCore.QPoint(20, 42)))
        window._review_popup = window.menuFile
    elif scenario == "view-menu":
        window.menuView.popup(window.mapToGlobal(QtCore.QPoint(130, 42)))
        window._review_popup = window.menuView
    elif scenario.startswith("tour-"):
        step_indexes = {
            "tour-welcome": 0,
            "tour-roi": 2,
            "tour-axis": 5,
            "tour-settings": 7,
        }
        if not hasattr(window, "config"):
            config = configparser.ConfigParser()
            config.read_string(utils._defaultConfigText())
            window.config = config
            window.configfile = os.devnull
        for name, value in (
            ("cam", None),
            ("camtype", None),
            ("recording", False),
            ("raw_recording", False),
            ("plotting", False),
            ("closing", False),
            ("running", False),
        ):
            if not hasattr(window, name):
                setattr(window, name, value)
        controller = GuidedTourController(window)
        controller._notify = lambda *args, **kwargs: None
        controller.start(auto=False)
        for _ in range(step_indexes[scenario]):
            controller.next()
        window._review_tour = controller


def audit_active_tool_page(window) -> list[str]:
    """Return high-signal layout issues for the currently visible tool page."""
    _load_ui_dependencies()
    issues: list[str] = []
    page = window.bottomTabs.currentWidget()
    if page is None:
        return ["No active tool page"]
    for scroll in page.findChildren(QtWidgets.QScrollArea):
        if scroll.horizontalScrollBar().isVisible():
            issues.append(f"horizontal scrollbar visible: {scroll.objectName() or scroll.__class__.__name__}")
    for button in page.findChildren(QtWidgets.QAbstractButton):
        identity = button.objectName() or button.text().strip()
        minimum_height = 20 if isinstance(button, QtWidgets.QCheckBox) else 24
        if (
            identity
            and button.isVisible()
            and (button.width() < 32 or button.height() < minimum_height)
        ):
            issues.append(
                f"small click target: {identity} "
                f"({button.width()}x{button.height()})"
            )
    for name in (
        "autoscaleCheckbox", "panViewportButton", "drawButton", "moveshapesButton", "rectButton",
        "captureButton", "recordButton", "liveplotButton", "fftButton",
    ):
        button = getattr(window, name, None)
        if button is None or not button.isVisible():
            continue
        icon_width = button.iconSize().width() + 6 if not button.icon().isNull() else 0
        required = button.fontMetrics().horizontalAdvance(button.text()) + icon_width + 18
        if button.width() < required:
            issues.append(
                f"toolbar text clipped: {name} ({button.width()} < {required})"
            )
        if button.height() < 36:
            issues.append(f"small toolbar target: {name} ({button.width()}x{button.height()})")
    command_host = getattr(window, "toolbarCommandHost", None)
    if command_host is not None:
        host_rect = command_host.rect()
        groups = (
            window.viewportCommandGroup,
            window.roiCommandGroup,
            window.captureCommandGroup,
            window.analysisCommandGroup,
        )
        for group in groups:
            if group.isVisible() and not host_rect.contains(group.geometry()):
                issues.append(
                    f"toolbar group clipped: {group.objectName()} "
                    f"({group.geometry().getRect()} outside {host_rect.getRect()})"
                )
    for name in (
        "livePlotAutoRangeButton", "livePlotXAutoButton", "livePlotYAutoButton",
        "fftPlotAutoRangeButton", "fftPlotXAutoButton", "fftPlotYAutoButton",
    ):
        button = getattr(window, name, None)
        if button is None or not button.isVisible():
            continue
        icon_width = button.iconSize().width() + 6 if not button.icon().isNull() else 0
        required = button.fontMetrics().horizontalAdvance(button.text()) + icon_width + 18
        if button.width() < required:
            issues.append(
                f"plot auto-range text clipped: {name} ({button.width()} < {required})"
            )
    visible_plots = (
        ("signal", guifuncs.activeSignalPlot(window)),
        ("spectrum", getattr(window, "fftPlotAxes", None)),
    )
    for name, plot in visible_plots:
        if plot is not None and plot.isVisible() and plot.height() < 80:
            issues.append(f"plot canvas too short: {name} ({plot.height()} < 80)")
    peak_edit = window.livePlotNumPeaks.lineEdit()
    peak_required = peak_edit.fontMetrics().horizontalAdvance("99") + 8
    if peak_edit.width() < peak_required:
        issues.append(
            f"peak value clipped: line edit width {peak_edit.width()} < {peak_required}"
        )
    return issues


def _looks_like_frheed_window(pixmap) -> bool:
    """Reject unrelated or incompletely composed main-window captures."""
    if pixmap.isNull() or pixmap.width() < 80 or pixmap.height() < 80:
        return False
    image = pixmap.toImage()
    sample_y = range(8, min(72, image.height()), 12)
    sample_x = range(8, image.width(), max(24, image.width() // 18))
    luminances = []
    for y in sample_y:
        for x in sample_x:
            color = image.pixelColor(x, y)
            luminances.append(
                0.2126 * color.red() + 0.7152 * color.green() + 0.0722 * color.blue()
            )
    sample_rows = range(8, image.height(), max(20, image.height() // 16))
    sample_columns = range(8, image.width(), max(20, image.width() // 24))
    surface_luminances = []
    for y in sample_rows:
        for x in sample_columns:
            color = image.pixelColor(x, y)
            surface_luminances.append(
                0.2126 * color.red() + 0.7152 * color.green() + 0.0722 * color.blue()
            )
    # A valid FRHEED frame has a dark top bar and non-black panel surfaces
    # across most of the window. Windows can briefly return a pure-black
    # compositor surface with only the native camera child visible.
    dark_top = (
        bool(luminances)
        and sum(value < 92 for value in luminances) / len(luminances) >= 0.72
    )
    composed_surface = (
        bool(surface_luminances)
        and sum(value > 6 for value in surface_luminances) / len(surface_luminances) >= 0.45
    )
    return dark_top and composed_surface


def uses_desktop_compositor_capture(platform: str | None = None) -> bool:
    """Return whether Qt widget grabs omit native child surfaces on this platform."""
    return (platform or sys.platform) in {"darwin", "win32"}


def grab_review_widget(widget):
    """Capture the final desktop composition, including native VisPy children."""
    validate_main_window = hasattr(widget, "toolbarHost")
    if uses_desktop_compositor_capture() and widget.isWindow():
        app = QtWidgets.QApplication.instance()
        screen = widget.screen() or QtWidgets.QApplication.primaryScreen()
        if screen is not None:
            attempts = 12 if validate_main_window else 4
            for _attempt in range(attempts):
                widget.showNormal()
                widget.raise_()
                widget.activateWindow()
                if app is not None:
                    app.setActiveWindow(widget)
                    app.processEvents(
                        QtCore.QEventLoop.ProcessEventsFlag.AllEvents,
                        50,
                    )
                time.sleep(0.12)
                top_left = widget.mapToGlobal(QtCore.QPoint(0, 0))
                pixmap = screen.grabWindow(
                    0,
                    top_left.x(),
                    top_left.y(),
                    widget.width(),
                    widget.height(),
                )
                if not pixmap.isNull() and (
                    not validate_main_window or _looks_like_frheed_window(pixmap)
                ):
                    return pixmap

    fallback = widget.grab()
    if validate_main_window and not _looks_like_frheed_window(fallback):
        raise RuntimeError(
            "Could not capture the FRHEED window; macOS returned another surface."
        )
    return fallback


def prime_review_surfaces(window, app) -> None:
    """Force native VisPy canvases to finish one frame before screen capture."""
    plots = window.findChildren(PlotWidget)
    for plot in plots:
        plot.update()
        plot.canvas.update()
    app.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 50)
    for plot in plots:
        try:
            plot.canvas.render()
        except Exception:
            # The normal paint event remains the fallback for constrained CI
            # backends that cannot expose an off-screen OpenGL framebuffer.
            pass
    window.repaint()
    app.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 50)


def dispose_review_window(window, app) -> None:
    """Deterministically release native plot canvases used by screenshot workers."""
    for plot in window.findChildren(PlotWidget):
        plot.shutdown()
    window.close()
    window.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    app.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 50)


def capture(
    size: tuple[int, int],
    output_dir: Path,
    app,
    language: str,
    *,
    tab: str = "annotate",
    scenario: str = "standard",
    strict_layout: bool = False,
) -> Path:
    _load_ui_dependencies()
    i18n.set_language(language)
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)
    build.core_ui(window)
    window.setWindowTitle(f"FRHEED UI Review | {version.display_version()}")
    window.resize(*size)
    window.show()
    window.raise_()
    window.activateWindow()
    app.processEvents()

    populate_demo(window)
    window.bottomTabs.setCurrentIndex(TOOL_TABS[tab])
    apply_review_scenario(window, scenario)
    prime_review_surfaces(window, app)
    # Dynamic VisPy canvases can briefly take native focus on macOS. Bring the
    # main window back before Cocoa capture so grabWindow targets FRHEED.
    window.raise_()
    window.activateWindow()
    if (
        tab == "annotate"
        and size[0] < 1200
        and scenario in {"long-text", "empty", "low-contrast"}
    ):
        window.annotationPreviewModeButton.click()

    deadline = time.monotonic() + 0.4
    while time.monotonic() < deadline:
        app.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 30)
        time.sleep(0.01)
    app.processEvents()
    window.raise_()
    window.activateWindow()
    app.processEvents()
    prime_review_surfaces(window, app)

    review_tour = getattr(window, "_review_tour", None)
    if review_tour is not None:
        window._review_popup = review_tour._tip

    output_dir.mkdir(parents=True, exist_ok=True)
    issues = audit_active_tool_page(window)
    if issues:
        message = "; ".join(issues)
        if strict_layout:
            dispose_review_window(window, app)
            raise RuntimeError(f"Layout audit failed: {message}")
        print(f"LAYOUT WARNING [{language} {size[0]}x{size[1]} {tab} {scenario}]: {message}")

    path = output_dir / (
        f"frheed-{language}-{size[0]}x{size[1]}-{tab}-{scenario}.png"
    )
    pixmap = grab_review_widget(window)
    if not pixmap.save(str(path)):
        raise RuntimeError(f"Could not save {path}")
    review_dialogs = (
        ("statusDiagnosticsDialog", "dialog"),
        ("liveLogDialog", "logs"),
        ("errorNotificationDialog", "error"),
    )
    for attribute, suffix in review_dialogs:
        dialog = getattr(window, attribute, None)
        if dialog is None or not dialog.isVisible():
            continue
        dialog_path = path.with_name(f"{path.stem}-{suffix}.png")
        if not grab_review_widget(dialog).save(str(dialog_path)):
            raise RuntimeError(f"Could not save {dialog_path}")
        dialog.close()
    popup = getattr(window, "_review_popup", None)
    if isinstance(popup, QtWidgets.QWidget) and popup.isVisible():
        popup_path = path.with_name(f"{path.stem}-popup.png")
        if not grab_review_widget(popup).save(str(popup_path)):
            raise RuntimeError(f"Could not save {popup_path}")
        if review_tour is None:
            popup.close()
    if review_tour is not None:
        review_tour.shutdown()
    dispose_review_window(window, app)
    return path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", action="append", type=parse_size)
    parser.add_argument("--language", action="append", choices=LANGUAGES)
    parser.add_argument("--tab", action="append", choices=TOOL_TABS)
    parser.add_argument("--all-tabs", action="store_true")
    parser.add_argument("--scenario", action="append", choices=REVIEW_SCENARIOS)
    parser.add_argument(
        "--full-matrix",
        action="store_true",
        help="Capture all standard sizes, languages, and tool tabs.",
    )
    parser.add_argument(
        "--strict-layout",
        action="store_true",
        help="Fail when a horizontal scrollbar or undersized click target is visible.",
    )
    parser.add_argument("--single-capture", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "build" / "ui-review")
    args = parser.parse_args()
    sizes = list(REVIEW_SIZES) if args.full_matrix else args.size or [(1440, 900)]
    languages = (
        list(LANGUAGES)
        if args.full_matrix
        else args.language or ["en_US"]
    )
    tabs = list(TOOL_TABS) if args.full_matrix or args.all_tabs else args.tab or ["annotate"]
    scenarios = args.scenario or ["standard"]
    combinations = [
        (language, size, tab, scenario)
        for language in languages
        for size in sizes
        for tab in tabs
        for scenario in scenarios
    ]
    if len(combinations) > 1 and not args.single_capture:
        for language, size, tab, scenario in combinations:
            command = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--single-capture",
                "--size",
                f"{size[0]}x{size[1]}",
                "--language",
                language,
                "--tab",
                tab,
                "--scenario",
                scenario,
                "--output-dir",
                str(args.output_dir),
            ]
            if args.strict_layout:
                command.append("--strict-layout")
            subprocess.run(command, check=True)
            time.sleep(0.6)
        return 0

    _load_ui_dependencies()
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    for language, size, tab, scenario in combinations:
        print(capture(
            size,
            args.output_dir,
            app,
            language,
            tab=tab,
            scenario=scenario,
            strict_layout=args.strict_layout,
        ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
