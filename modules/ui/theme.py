"""Central visual tokens for the modern FRHEED interface."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6 import QtGui, QtWidgets
from qfluentwidgets import Theme, setFontFamilies, setTheme, setThemeColor


@dataclass(frozen=True)
class ThemeTokens:
    background: str = "#090F15"
    surface: str = "#101922"
    elevated: str = "#16222D"
    canvas: str = "#0C141D"
    border: str = "#253544"
    border_strong: str = "#34495B"
    text: str = "#E8F0F6"
    muted: str = "#8FA2B2"
    accent: str = "#22B8C8"
    success: str = "#72C58B"
    warning: str = "#E3B458"
    danger: str = "#E06470"


TOKENS = ThemeTokens()
PLOT_BACKGROUND = (12, 20, 29)
PLOT_FOREGROUND = (232, 240, 246)


APP_STYLE_SHEET = f"""
QMainWindow, QWidget#mainLayout {{
    background: {TOKENS.background};
    color: {TOKENS.text};
}}
QDialog#liveLogDialog, QDialog#errorNotificationDialog {{
    background: {TOKENS.surface};
    color: {TOKENS.text};
}}
QTextEdit[uiRole="logConsole"] {{
    background: #071018;
    color: {TOKENS.text};
    border: 1px solid {TOKENS.border_strong};
    border-radius: 7px;
    padding: 10px;
    selection-background-color: rgba(34, 184, 200, 95);
}}
QLabel[uiRole="errorMessage"] {{
    background: rgba(224, 100, 112, 24);
    color: #FFD9DD;
    border: 1px solid rgba(224, 100, 112, 105);
    border-radius: 7px;
    padding: 11px 12px;
}}
QAbstractButton[uiRole="logStatus"] {{
    color: {TOKENS.muted};
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 1px 7px;
}}
QAbstractButton[uiRole="logStatus"]:hover {{
    color: {TOKENS.text};
    background: {TOKENS.elevated};
    border-color: {TOKENS.border_strong};
}}
QAbstractButton[uiRole="logStatus"][hasUnreadErrors="true"] {{
    color: #FFD9DD;
    background: rgba(224, 100, 112, 24);
    border-color: rgba(224, 100, 112, 105);
}}
QWidget[uiRole="surface"], QFrame[uiRole="surface"] {{
    background: {TOKENS.surface};
    border: 1px solid {TOKENS.border};
    border-radius: 8px;
}}
QWidget[uiRole="panel"] {{
    background: {TOKENS.surface};
    border: 1px solid {TOKENS.border};
    border-radius: 8px;
}}
QWidget#panelBody {{
    background: transparent;
    border: none;
}}
QWidget#panelHeader {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {TOKENS.border};
}}
QLabel#panelTitle, QLabel[uiRole="sectionTitle"] {{
    color: {TOKENS.text};
    font-weight: 600;
}}
QLabel#panelSubtitle {{ color: {TOKENS.muted}; }}
QLabel#panelMetric, QLabel[uiRole="metric"] {{
    color: {TOKENS.accent};
    font-weight: 600;
}}
QWidget[uiRole="section"] {{
    background: {TOKENS.elevated};
    border: 1px solid {TOKENS.border};
    border-radius: 7px;
}}
QWidget[uiRole="formSection"] {{
    background: rgba(22, 34, 45, 150);
    border: 1px solid {TOKENS.border};
    border-radius: 7px;
}}
QWidget[uiRole="metricBadge"] {{
    background: {TOKENS.elevated};
    border: 1px solid {TOKENS.border};
    border-radius: 6px;
}}
QWidget[uiRole="keyValueCell"] {{
    background: {TOKENS.canvas};
    border: 1px solid {TOKENS.border};
    border-radius: 6px;
}}
QLabel[uiRole="keyValueValue"] {{ color: {TOKENS.text}; font-weight: 600; }}
QWidget[uiRole="profileRow"] {{
    background: {TOKENS.canvas};
    border: 1px solid {TOKENS.border};
    border-radius: 6px;
}}
QFrame[uiRole="selectableCard"] {{
    background: {TOKENS.canvas};
    border: 1px solid {TOKENS.border};
    border-radius: 7px;
}}
QFrame[uiRole="selectableCard"]:hover,
QFrame[uiRole="selectableCard"]:focus {{ border-color: {TOKENS.border_strong}; }}
QFrame[uiRole="selectableCard"][selected="true"] {{
    background: {TOKENS.elevated};
    border: 2px solid {TOKENS.accent};
}}
QPushButton[uiRole="viewportControl"] {{
    background: rgba(12, 20, 29, 218);
    color: {TOKENS.text};
    border: 1px solid {TOKENS.border_strong};
    border-radius: 6px;
    padding: 4px 9px;
}}
QPushButton[uiRole="viewportControl"]:hover {{
    background: rgba(22, 34, 45, 238);
    border-color: {TOKENS.accent};
}}
QToolButton[uiRole="headerMenu"] {{
    background: {TOKENS.elevated};
    border: 1px solid {TOKENS.border};
    border-radius: 5px;
}}
QToolButton[uiRole="headerMenu"]:hover {{
    background: {TOKENS.border};
    border-color: {TOKENS.border_strong};
}}
QToolButton[uiRole="headerMenu"]:pressed {{
    background: {TOKENS.border_strong};
}}
QWidget[uiRole="toolbar"] {{
    background: {TOKENS.surface};
    border: 1px solid {TOKENS.border};
    border-radius: 8px;
}}
QWidget[uiRole="toolbarCommandGroup"] {{
    background: {TOKENS.elevated};
    border: 1px solid {TOKENS.border_strong};
    border-radius: 7px;
}}
QPushButton[uiRole="toolbarCommand"] {{
    color: {TOKENS.text};
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 0 8px;
}}
QPushButton[uiRole="toolbarCommand"]:hover {{
    background: {TOKENS.border};
    border-color: {TOKENS.border_strong};
}}
QPushButton[uiRole="toolbarCommand"]:checked {{
    color: {TOKENS.accent};
    background: rgba(34, 184, 200, 30);
    border-color: rgba(34, 184, 200, 120);
}}
QPushButton[uiRole="toolbarCommand"]:disabled {{ color: rgba(143, 162, 178, 105); }}
QToolButton[uiRole="infoButton"] {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 14px;
}}
QToolButton[uiRole="infoButton"]:hover {{
    background: rgba(34, 184, 200, 24);
    border-color: rgba(34, 184, 200, 110);
}}
QFrame[uiRole="commandDivider"] {{
    background: {TOKENS.border};
    min-width: 1px;
    max-width: 1px;
    margin: 7px 4px;
}}
QLabel {{
    color: {TOKENS.text};
    background: transparent;
}}
QLabel[uiRole="muted"] {{ color: {TOKENS.muted}; }}
QLabel[uiRole="metadataCaption"] {{
    color: {TOKENS.muted};
    font-size: 9pt;
}}
QLabel[uiRole="metadataValue"] {{
    color: {TOKENS.text};
    font-size: 11pt;
    font-weight: 600;
}}
QLabel[statusRole="success"] {{ color: {TOKENS.success}; }}
QLabel[statusRole="warning"] {{ color: {TOKENS.warning}; }}
QLabel[statusRole="danger"] {{ color: {TOKENS.danger}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 1px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 1px 2px;
}}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: {TOKENS.border_strong};
    border-radius: 3px;
}}
QScrollBar::handle:vertical {{ min-height: 28px; }}
QScrollBar::handle:horizontal {{ min-width: 28px; }}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{
    background: {TOKENS.accent};
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    width: 0;
    height: 0;
    border: none;
    background: transparent;
}}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle {{ background: {TOKENS.background}; }}
QSplitter::handle:hover {{ background: {TOKENS.accent}; }}
QStatusBar {{
    background: {TOKENS.surface};
    color: {TOKENS.muted};
    border-top: 1px solid {TOKENS.border};
}}
QStatusBar::item {{ border: none; }}
QMenuBar {{ background: {TOKENS.surface}; color: {TOKENS.text}; }}
QMenuBar::item:selected {{ background: {TOKENS.elevated}; }}
QMenu {{
    background: {TOKENS.elevated};
    color: {TOKENS.text};
    border: 1px solid {TOKENS.border};
}}
QMenu::item:selected {{ background: {TOKENS.accent}; color: {TOKENS.background}; }}
QLCDNumber {{
    background: {TOKENS.background};
    color: {TOKENS.success};
    border: 1px solid {TOKENS.border};
    border-radius: 8px;
}}
QTextEdit {{
    background: {TOKENS.background};
    color: {TOKENS.text};
    border: 1px solid {TOKENS.border};
    border-radius: 7px;
    padding: 6px;
}}
QWidget[uiDensity="narrow"] QLabel[responsiveRole="secondary"] {{
    color: {TOKENS.muted};
}}
"""


def apply_modern_theme(window: QtWidgets.QWidget) -> None:
    """Apply one lightweight dark theme without styling hot paint surfaces."""
    app = QtWidgets.QApplication.instance()
    if app is not None:
        font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.GeneralFont)
        # QFluentWidgets defaults to Segoe UI on every platform. Configure its
        # widget fonts before constructing controls so macOS does not search
        # for that unavailable Windows family.
        setFontFamilies([font.family()])
        font.setPointSizeF(10.0)
        app.setFont(font)

        palette = QtGui.QPalette()
        palette.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor(TOKENS.background))
        palette.setColor(QtGui.QPalette.ColorRole.WindowText, QtGui.QColor(TOKENS.text))
        palette.setColor(QtGui.QPalette.ColorRole.Base, QtGui.QColor(TOKENS.surface))
        palette.setColor(QtGui.QPalette.ColorRole.AlternateBase, QtGui.QColor(TOKENS.elevated))
        palette.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor(TOKENS.text))
        palette.setColor(QtGui.QPalette.ColorRole.Button, QtGui.QColor(TOKENS.surface))
        palette.setColor(QtGui.QPalette.ColorRole.ButtonText, QtGui.QColor(TOKENS.text))
        palette.setColor(QtGui.QPalette.ColorRole.Highlight, QtGui.QColor(TOKENS.accent))
        palette.setColor(QtGui.QPalette.ColorRole.HighlightedText, QtGui.QColor(TOKENS.background))
        palette.setColor(QtGui.QPalette.ColorRole.PlaceholderText, QtGui.QColor(TOKENS.muted))
        app.setPalette(palette)

    setTheme(Theme.DARK)
    setThemeColor(QtGui.QColor(TOKENS.accent))
    window.setStyleSheet(APP_STYLE_SHEET)
