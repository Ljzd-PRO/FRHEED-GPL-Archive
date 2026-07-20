import os
from types import SimpleNamespace

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PyQt6 import QtWidgets

from modules import guifuncs, i18n
from modules.ui.system_notifications import NotificationResult


_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


@pytest.fixture(autouse=True)
def reset_language():
    i18n.set_language(i18n.ENGLISH)
    yield
    i18n.set_language(i18n.ENGLISH)


class FakeNotificationController:
    def __init__(self):
        self.calls = []

    def notify(self, title, content, **kwargs):
        self.calls.append((title, content, kwargs))
        return NotificationResult.SHOWN


class FakeInfoBar:
    calls = []

    @classmethod
    def _show(cls, level, **kwargs):
        cls.calls.append((level, kwargs))
        return level

    @classmethod
    def info(cls, **kwargs):
        return cls._show("info", **kwargs)

    @classmethod
    def success(cls, **kwargs):
        return cls._show("success", **kwargs)

    @classmethod
    def warning(cls, **kwargs):
        return cls._show("warning", **kwargs)

    @classmethod
    def error(cls, **kwargs):
        return cls._show("error", **kwargs)


def test_source_run_operation_notice_uses_in_window_info_bar(monkeypatch):
    _app()
    FakeInfoBar.calls = []
    monkeypatch.setattr(guifuncs.utils, "isFrozenApp", lambda: False)
    monkeypatch.setattr(guifuncs, "InfoBar", FakeInfoBar)
    window = QtWidgets.QMainWindow()
    window.systemNotificationController = FakeNotificationController()

    result = guifuncs.showOperationNotice(
        window,
        "Frame saved",
        "Image saved as {filename}",
        level="success",
        filename="frame.png",
    )

    assert result == "success"
    assert len(FakeInfoBar.calls) == 1
    level, options = FakeInfoBar.calls[0]
    assert level == "success"
    assert options["title"] == "Frame saved"
    assert options["content"] == "Image saved as frame.png"
    assert options["parent"] is window
    assert window.systemNotificationController.calls == []
    assert window._last_operation_info_bar == "success"
    window.close()


def test_frozen_operation_notice_uses_requested_system_notification_level(monkeypatch):
    _app()
    monkeypatch.setattr(guifuncs.utils, "isFrozenApp", lambda: True)
    window = QtWidgets.QMainWindow()
    window.systemNotificationController = FakeNotificationController()
    window.mainstatus = QtWidgets.QLabel(window)

    info = guifuncs.showOperationNotice(
        window,
        "FFT started",
        "The live FFT spectrum is running.",
        level="info",
    )
    success = guifuncs.showOperationNotice(
        window,
        "Frame saved",
        "Image saved as {filename}",
        level="success",
        filename="frame.png",
    )

    assert info is NotificationResult.SHOWN
    assert success is NotificationResult.SHOWN
    calls = window.systemNotificationController.calls
    assert [call[2]["level"] for call in calls] == ["info", "success"]
    assert calls[0][0] == "FFT started"
    assert calls[1][1] == "Image saved as frame.png"
    assert window.mainstatus.text() == "Image saved as frame.png"
    window.close()


@pytest.mark.parametrize(
    "result",
    (
        NotificationResult.DISABLED,
        NotificationResult.UNSUPPORTED,
        NotificationResult.FAILED,
        NotificationResult.PERMISSION_DENIED,
        NotificationResult.PERMISSION_NOT_DETERMINED,
        NotificationResult.PERMISSION_UNKNOWN,
    ),
)
def test_frozen_operation_notice_falls_back_to_info_bar(monkeypatch, result):
    _app()
    FakeInfoBar.calls = []
    monkeypatch.setattr(guifuncs.utils, "isFrozenApp", lambda: True)
    monkeypatch.setattr(guifuncs, "InfoBar", FakeInfoBar)
    window = QtWidgets.QMainWindow()
    window.systemNotificationController = FakeNotificationController()
    window.systemNotificationController.notify = lambda *args, **kwargs: result

    notice = guifuncs.showOperationNotice(
        window,
        "Frame saved",
        "Image saved as frame.png",
        level="success",
    )

    assert notice == "success"
    assert FakeInfoBar.calls[0][1]["title"] == "Frame saved"
    assert FakeInfoBar.calls[0][1]["content"] == "Image saved as frame.png"
    window.close()


def test_frozen_suppressed_notification_does_not_fall_back(monkeypatch):
    _app()
    FakeInfoBar.calls = []
    monkeypatch.setattr(guifuncs.utils, "isFrozenApp", lambda: True)
    monkeypatch.setattr(guifuncs, "InfoBar", FakeInfoBar)
    window = QtWidgets.QMainWindow()
    window.systemNotificationController = FakeNotificationController()
    window.systemNotificationController.notify = (
        lambda *args, **kwargs: NotificationResult.SUPPRESSED
    )

    result = guifuncs.showOperationNotice(window, "FFT started", "Running")

    assert result is NotificationResult.SUPPRESSED
    assert FakeInfoBar.calls == []
    window.close()


def test_guided_tour_suppresses_routine_notices_but_keeps_warnings(monkeypatch):
    _app()
    monkeypatch.setattr(guifuncs.utils, "isFrozenApp", lambda: True)
    window = QtWidgets.QMainWindow()
    window.systemNotificationController = FakeNotificationController()
    window._guided_tour_suppress_notices = True

    assert guifuncs.showOperationNotice(window, "FFT started", "Running") is None
    assert guifuncs.showOperationNotice(
        window,
        "Camera error",
        "Connection lost",
        level="warning",
    ) is NotificationResult.SHOWN

    assert [
        call[2]["level"]
        for call in window.systemNotificationController.calls
    ] == ["warning"]
    window.close()


def test_roi_plot_start_and_stop_emit_information_notices(monkeypatch):
    notices = []
    owner = SimpleNamespace(
        plotting=False,
        livePlotAxes=SimpleNamespace(enableAutoRange=lambda: None),
        shapes={},
    )
    for name in (
        "resetStatusFps",
        "clearFFTData",
        "refreshPlotRoiCache",
        "startPlotTimer",
        "stopPlotTimer",
        "stopPlotProcess",
        "storeData",
        "plotStoredData",
        "updateRoiEditingLock",
    ):
        monkeypatch.setattr(guifuncs, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(
        guifuncs,
        "showOperationNotice",
        lambda _owner, title, content, **kwargs: notices.append(
            (title, content, kwargs["level"])
        ),
    )

    guifuncs.togglePlot(owner)
    guifuncs.togglePlot(owner)

    assert notices == [
        (
            "ROI plot started",
            "ROI intensity data collection and plotting are running.",
            "info",
        ),
        (
            "ROI plot stopped",
            "ROI intensity data collection and plotting have stopped.",
            "info",
        ),
    ]


def test_guided_tour_plot_stop_does_not_create_old_data(monkeypatch):
    stored = []

    class FakePlot:
        def setData(self, x, y):
            self.data = (list(x), list(y))

    owner = SimpleNamespace(
        plotting=True,
        recording=False,
        _guided_tour_practice_active=True,
        shapes={
            "red": {
                "time": [0.0, 1.0],
                "data": [2.0, 3.0],
                "plot": FakePlot(),
            }
        },
    )
    for name in (
        "resetStatusFps",
        "stopPlotTimer",
        "stopPlotProcess",
        "updateRoiEditingLock",
        "showOperationNotice",
    ):
        monkeypatch.setattr(guifuncs, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(
        guifuncs,
        "storeData",
        lambda *args, **kwargs: stored.append("stored"),
    )
    monkeypatch.setattr(
        guifuncs,
        "plotStoredData",
        lambda *args, **kwargs: stored.append("tab"),
    )

    guifuncs.togglePlot(owner)

    assert not owner.plotting
    assert stored == []
    assert owner.shapes["red"]["time"] == [0.0, 1.0]
    assert owner.shapes["red"]["data"] == [2.0, 3.0]
    assert owner.shapes["red"]["plot"].data == ([0.0, 1.0], [2.0, 3.0])


def test_fft_start_and_stop_emit_information_notices(monkeypatch):
    notices = []

    class FakeButton:
        checked = True

        def isChecked(self):
            return self.checked

    button = FakeButton()
    owner = SimpleNamespace(fftButton=button)
    for name in (
        "updateFFTButtonIcon",
        "startFFTProcess",
        "startFFTTimer",
        "scheduleFFT",
        "stopFFTTimer",
        "stopFFTProcess",
        "updateRoiEditingLock",
    ):
        monkeypatch.setattr(guifuncs, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(
        guifuncs,
        "showOperationNotice",
        lambda _owner, title, content, **kwargs: notices.append(
            (title, content, kwargs["level"])
        ),
    )

    guifuncs.toggleFFT(owner)
    button.checked = False
    guifuncs.toggleFFT(owner)

    assert notices == [
        ("FFT started", "The live FFT spectrum is running.", "info"),
        ("FFT stopped", "The live FFT spectrum has stopped.", "info"),
    ]


def test_video_start_and_stop_use_info_then_success_notice(monkeypatch, tmp_path):
    _app()
    notices = []
    timestamp_formats = []

    class FakeWriter:
        def __init__(self):
            self.release_count = 0

        def isOpened(self):
            return True

        def release(self):
            self.release_count += 1

    writer = FakeWriter()
    owner = SimpleNamespace(
        recstart=None,
        recording=False,
        running=True,
        cimg=np.zeros((12, 16, 3), dtype=np.uint8),
        scaled_img=None,
        vid_number=0,
        sample="sample",
        activepath=str(tmp_path),
        mainstatus=QtWidgets.QLabel(),
    )
    monkeypatch.setattr(
        guifuncs,
        "createVideoWriter",
        lambda directory, stem, fps, frame_size: (
            writer,
            str(tmp_path / f"{stem}.mp4"),
            "mp4v",
            "TEST",
        ),
    )
    monkeypatch.setattr(
        guifuncs.time,
        "strftime",
        lambda value: timestamp_formats.append(value) or "2026-07-15 18_30_00",
    )
    monkeypatch.setattr(guifuncs, "chooseVideoWriterFps", lambda _owner: 24.0)
    monkeypatch.setattr(guifuncs, "resetStatusFps", lambda *args, **kwargs: None)
    monkeypatch.setattr(guifuncs, "updateStatusFpsText", lambda *args, **kwargs: None)
    monkeypatch.setattr(guifuncs, "updateRecordingButton", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        guifuncs,
        "showOperationNotice",
        lambda _owner, title, content, **kwargs: notices.append(
            (title, content, kwargs)
        ),
    )

    guifuncs.recordVideo(owner)
    owner.recstart -= 1.0
    guifuncs.recordVideo(owner)

    assert notices[0][0] == "Video recording started"
    assert notices[0][2]["level"] == "info"
    assert notices[1][0] == "Video recording stopped"
    assert notices[1][2]["level"] == "success"
    assert notices[1][2]["filename"].endswith(".mp4")
    assert timestamp_formats == ["%Y-%m-%d %H_%M_%S"]
    assert owner.vid_number == 1
    assert writer.release_count >= 1


def test_video_writer_falls_back_to_mjpeg_when_mp4_is_unavailable(
    monkeypatch,
    tmp_path,
):
    attempts = []

    class FakeWriter:
        def __init__(self, opened):
            self.opened = opened
            self.released = False

        def isOpened(self):
            return self.opened

        def getBackendName(self):
            return "TEST"

        def release(self):
            self.released = True

    writers = [FakeWriter(False), FakeWriter(True)]

    def writer_factory(filename, backend, fourcc, fps, frame_size, is_color):
        attempts.append((filename, backend, fps, frame_size, is_color))
        return writers[len(attempts) - 1]

    monkeypatch.setattr(
        guifuncs,
        "videoWriterProfiles",
        lambda: [(".mp4", "mp4v", 101), (".avi", "MJPG", 202)],
    )
    monkeypatch.setattr(guifuncs.cv2, "VideoWriter", writer_factory)

    writer, filepath, codec, backend = guifuncs.createVideoWriter(
        tmp_path,
        "sample 00 2026-07-15 18_30_00",
        24,
        (800, 600),
    )

    assert writer is writers[1]
    assert writers[0].released
    assert filepath.endswith(".avi")
    assert codec == "MJPG"
    assert backend == "TEST"
    assert [attempt[1] for attempt in attempts] == [101, 202]
