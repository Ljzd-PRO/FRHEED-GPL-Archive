from types import SimpleNamespace

from PyQt6 import QtCore

from modules import guifuncs


class FakeButton:
    def __init__(self, checked=False):
        self.checked = checked
        self.signals_blocked = False

    def isChecked(self):
        return self.checked

    def setChecked(self, checked):
        self.checked = bool(checked)

    def blockSignals(self, blocked):
        previous = self.signals_blocked
        self.signals_blocked = bool(blocked)
        return previous


class FakeViewport:
    def __init__(self):
        self.locked = False
        self.mode = "move"

    def set_roi_edit_locked(self, locked):
        self.locked = bool(locked)

    def set_roi_mode(self, mode):
        self.mode = mode


def test_roi_edit_lock_tracks_live_plot_and_fft_independently():
    fft_button = FakeButton(False)
    move_button = FakeButton(True)
    viewport = FakeViewport()
    owner = SimpleNamespace(
        plotting=True,
        fftButton=fft_button,
        moveshapesButton=move_button,
        cameraViewport=viewport,
    )

    assert guifuncs.updateRoiEditingLock(owner)
    assert viewport.locked
    assert viewport.mode == "draw"
    assert not move_button.isChecked()

    owner.plotting = False
    fft_button.setChecked(True)
    assert guifuncs.updateRoiEditingLock(owner)
    assert viewport.locked

    fft_button.setChecked(False)
    assert not guifuncs.updateRoiEditingLock(owner)
    assert not viewport.locked


def test_direct_roi_update_is_guarded_while_plotting(monkeypatch):
    original = QtCore.QRectF(1, 2, 3, 4)
    viewport = FakeViewport()
    owner = SimpleNamespace(
        plotting=True,
        fftButton=FakeButton(False),
        moveshapesButton=FakeButton(False),
        cameraViewport=viewport,
        shapes={"red": {"source_rect": original}},
    )
    notices = []
    monkeypatch.setattr(
        guifuncs,
        "notifyRoiEditingLocked",
        lambda target, operation="edit": notices.append(operation),
    )

    guifuncs.setSourceRoi(owner, "red", QtCore.QRectF(10, 20, 30, 40))

    assert owner.shapes["red"]["source_rect"] == original
    assert notices == ["adjust"]
    assert viewport.locked
