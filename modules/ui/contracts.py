"""Runtime contract between the modern UI and legacy business functions."""

from __future__ import annotations


UI_REQUIRED_OBJECTS = (
    "horizontalSplitter", "topSplitter", "bottomSplitter",
    "parentScrollArea", "parentFrame", "cameraViewport",
    "OscillationTabs", "oldDataTabs", "oldDataStack", "oldDataEmptyState",
    "bottomTabs", "ExtraPlotTabs",
    "tabLiveData", "FFTPlotTab", "livePlotAxes", "fftPlotAxes",
    "gridLayout_6", "gridLayout_3", "gridLayout_30",
    "userButton", "userLabel", "sampleButton", "sampleLabel", "directoryButton",
    "viewportCommandGroup", "roiCommandGroup", "captureCommandGroup",
    "analysisCommandGroup", "autoscaleCheckbox", "panViewportButton", "drawButton",
    "moveshapesButton", "rectButton",
    "captureButton", "liveplotButton",
    "recordButton", "fftButton", "livePlotNumPeaks",
    "annobgcolorButton", "annotextcolorButton", "annotationFrame",
    "setSampleName", "setOrientation", "setGrowthLayer", "setMisc",
    "annotateSampleName", "annotateOrientation", "annotateLayer", "annotateMisc",
    "invertButton", "backgroundButton", "clearbgButton", "changeExposure",
    "gainSlider", "gammaSlider", "blacklevelSlider", "gainValue_Label",
    "gammaValue_Label", "blacklevelValue_Label", "defaultconditionsButton",
    "editProfile1Name", "editProfile2Name", "editProfile3Name",
    "loadProfile1", "loadProfile2", "loadProfile3",
    "saveProfile1", "saveProfile2", "saveProfile3",
    "stopwatchScreen", "timerScreen", "startstopwatchButton",
    "resetstopwatchButton", "starttimerButton", "resettimerButton",
    "setHours", "setMinutes", "setSeconds", "noteEntry",
    "savenotesButton", "clearnotesButton", "simulationTab",
    "enableSimulationButton", "simulatedShutterButton", "spacingCheckbox",
    "spacingFrequencySpinbox", "spacingVarianceSpinbox", "spacingVarianceLabel",
    "intensityCheckbox", "intensityFrequencySpinbox", "intensityVarianceSpinbox",
    "intensityVarianceLabel", "menuFile", "menuExit", "menuChangeDirectory",
    "menuOpenBaseDirectory", "menuOpenOutputDirectory",
    "changesourceButton", "menuView", "actionShowLiveLogs",
    "menuGuide", "actionStartGuidedTour",
)


def validate_ui_contract(window) -> None:
    missing = [name for name in UI_REQUIRED_OBJECTS if not hasattr(window, name)]
    if missing:
        raise RuntimeError("Modern UI is missing required objects: " + ", ".join(missing))
