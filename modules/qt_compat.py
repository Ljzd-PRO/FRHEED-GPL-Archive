# -*- coding: utf-8 -*-
"""PyQt6 imports plus a thin PyQt5-style compatibility shim."""

import os

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("PYQTGRAPH_QT_LIB", "PyQt6")

from PyQt6 import QtCore, QtGui, QtWidgets


def _alias(owner, name, value):
    if not hasattr(owner, name):
        setattr(owner, name, value)


def _copy_enum_members(owner, enum):
    for member in enum:
        _alias(owner, member.name, member)


def _patch_qt_namespace():
    qt = QtCore.Qt
    aliases = {
        "AlignRight": qt.AlignmentFlag.AlignRight,
        "AlignVCenter": qt.AlignmentFlag.AlignVCenter,
        "AlignLeft": qt.AlignmentFlag.AlignLeft,
        "AlignCenter": qt.AlignmentFlag.AlignCenter,
        "AlignTop": qt.AlignmentFlag.AlignTop,
        "AlignTrailing": qt.AlignmentFlag.AlignTrailing,
        "AlignLeading": qt.AlignmentFlag.AlignLeading,
        "ElideNone": qt.TextElideMode.ElideNone,
        "Horizontal": qt.Orientation.Horizontal,
        "Vertical": qt.Orientation.Vertical,
        "LeftToRight": qt.LayoutDirection.LeftToRight,
        "NoFocus": qt.FocusPolicy.NoFocus,
        "StrongFocus": qt.FocusPolicy.StrongFocus,
        "WheelFocus": qt.FocusPolicy.WheelFocus,
        "ScrollBarAsNeeded": qt.ScrollBarPolicy.ScrollBarAsNeeded,
        "SolidPattern": qt.BrushStyle.SolidPattern,
        "NoBrush": qt.BrushStyle.NoBrush,
        "LeftButton": qt.MouseButton.LeftButton,
        "RightButton": qt.MouseButton.RightButton,
        "MidButton": qt.MouseButton.MiddleButton,
        "ShiftModifier": qt.KeyboardModifier.ShiftModifier,
        "Key_Control": qt.Key.Key_Control,
        "Key_Delete": qt.Key.Key_Delete,
        "ArrowCursor": qt.CursorShape.ArrowCursor,
        "SizeHorCursor": qt.CursorShape.SizeHorCursor,
        "SizeVerCursor": qt.CursorShape.SizeVerCursor,
        "SizeFDiagCursor": qt.CursorShape.SizeFDiagCursor,
        "SizeBDiagCursor": qt.CursorShape.SizeBDiagCursor,
    }
    for name, value in aliases.items():
        _alias(qt, name, value)


def _patch_gui_widgets():
    _copy_enum_members(QtWidgets.QSizePolicy, QtWidgets.QSizePolicy.Policy)
    _copy_enum_members(QtWidgets.QFrame, QtWidgets.QFrame.Shape)
    _copy_enum_members(QtWidgets.QFrame, QtWidgets.QFrame.Shadow)
    _copy_enum_members(QtWidgets.QLayout, QtWidgets.QLayout.SizeConstraint)
    _copy_enum_members(QtWidgets.QAbstractSpinBox, QtWidgets.QAbstractSpinBox.ButtonSymbols)
    _copy_enum_members(
        QtWidgets.QAbstractScrollArea,
        QtWidgets.QAbstractScrollArea.SizeAdjustPolicy,
    )
    _copy_enum_members(QtWidgets.QSlider, QtWidgets.QSlider.TickPosition)
    _copy_enum_members(QtWidgets.QTabWidget, QtWidgets.QTabWidget.TabShape)
    _copy_enum_members(QtWidgets.QFormLayout, QtWidgets.QFormLayout.ItemRole)
    _copy_enum_members(QtWidgets.QLCDNumber, QtWidgets.QLCDNumber.SegmentStyle)
    _copy_enum_members(QtWidgets.QMainWindow, QtWidgets.QMainWindow.DockOption)


    _alias(QtWidgets.QDialog, "Accepted", QtWidgets.QDialog.DialogCode.Accepted)
    _alias(QtWidgets.QDialog, "Rejected", QtWidgets.QDialog.DialogCode.Rejected)

    if not hasattr(QtWidgets.QDialog, "exec_"):
        def exec_(self):
            return self.exec()

        QtWidgets.QDialog.exec_ = exec_

    if not hasattr(QtWidgets.QApplication, "exec_"):
        def exec_(self):
            return self.exec()

        QtWidgets.QApplication.exec_ = exec_

    _alias(QtWidgets.QMessageBox, "Yes", QtWidgets.QMessageBox.StandardButton.Yes)
    _alias(QtWidgets.QMessageBox, "No", QtWidgets.QMessageBox.StandardButton.No)


def _patch_gui_namespace():
    _alias(QtGui.QImage, "Format_RGB888", QtGui.QImage.Format.Format_RGB888)
    _copy_enum_members(QtGui.QIcon, QtGui.QIcon.Mode)
    _copy_enum_members(QtGui.QIcon, QtGui.QIcon.State)

    for name in ("Active", "Inactive", "Disabled"):
        _alias(QtGui.QPalette, name, getattr(QtGui.QPalette.ColorGroup, name))

    for name in (
        "WindowText",
        "Button",
        "Text",
        "ButtonText",
        "Base",
        "Window",
        "PlaceholderText",
    ):
        _alias(QtGui.QPalette, name, getattr(QtGui.QPalette.ColorRole, name))

    _alias(QtGui.QGradient, "PadSpread", QtGui.QGradient.Spread.PadSpread)
    _alias(
        QtGui.QGradient,
        "ObjectBoundingMode",
        QtGui.QGradient.CoordinateMode.ObjectBoundingMode,
    )


def _patch_core_namespace():
    _alias(
        QtCore.QEventLoop,
        "ExcludeUserInputEvents",
        QtCore.QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents,
    )


_patch_qt_namespace()
_patch_gui_widgets()
_patch_gui_namespace()
_patch_core_namespace()

Qt = QtCore.Qt
QApplication = QtWidgets.QApplication
QMainWindow = QtWidgets.QMainWindow
QSizePolicy = QtWidgets.QSizePolicy
QPushButton = QtWidgets.QPushButton
QLabel = QtWidgets.QLabel
QDialog = QtWidgets.QDialog
QMessageBox = QtWidgets.QMessageBox
QInputDialog = QtWidgets.QInputDialog
QVBoxLayout = QtWidgets.QVBoxLayout
QPixmap = QtGui.QPixmap
QFont = QtGui.QFont
QImage = QtGui.QImage
QIcon = QtGui.QIcon
QColor = QtGui.QColor
QPen = QtGui.QPen
QPainter = QtGui.QPainter
QMouseEvent = QtGui.QMouseEvent
QCursor = QtGui.QCursor
QObject = QtCore.QObject
QRunnable = QtCore.QRunnable
QThreadPool = QtCore.QThreadPool
QSize = QtCore.QSize
QTimer = QtCore.QTimer
QRect = QtCore.QRect
QPoint = QtCore.QPoint
QEventLoop = QtCore.QEventLoop
pyqtSlot = QtCore.pyqtSlot
pyqtSignal = QtCore.pyqtSignal
