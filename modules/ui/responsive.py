"""Responsive density control for the fixed four-region FRHEED workspace."""

from __future__ import annotations

from enum import StrEnum

from PyQt6 import QtCore


class UiDensity(StrEnum):
    EXPANDED = "expanded"
    COMPACT = "compact"
    NARROW = "narrow"


def density_for_size(width: int, height: int) -> UiDensity:
    if width >= 1280 and height >= 800:
        return UiDensity.EXPANDED
    if width >= 960 and height >= 680:
        return UiDensity.COMPACT
    return UiDensity.NARROW


class ResponsiveUiController(QtCore.QObject):
    """Emit only when the window crosses a density breakpoint."""

    densityChanged = QtCore.pyqtSignal(str)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.mode: UiDensity | None = None
        self._pending = False
        window.installEventFilter(self)
        QtCore.QTimer.singleShot(0, self.applyNow)

    def eventFilter(self, watched, event):
        if watched is self.window and event.type() == QtCore.QEvent.Type.Resize:
            self.scheduleUpdate()
        return super().eventFilter(watched, event)

    def scheduleUpdate(self) -> None:
        if self._pending:
            return
        self._pending = True
        QtCore.QTimer.singleShot(0, self.applyNow)

    def applyNow(self, *, force: bool = False) -> UiDensity:
        self._pending = False
        mode = density_for_size(self.window.width(), self.window.height())
        if mode == self.mode and not force:
            return mode
        self.mode = mode
        self.window.setProperty("uiDensity", mode.value)
        self.densityChanged.emit(mode.value)
        return mode
