"""Small adapters around Fluent and SuperQt widgets used by FRHEED."""

from __future__ import annotations

from PyQt6 import QtCore, QtGui, QtWidgets
from qfluentwidgets import (
    CheckBox,
    ComboBox,
    DoubleSpinBox,
    LineEdit,
    ListWidget,
    PrimaryPushButton,
    PushButton,
    SpinBox,
    SimpleCardWidget,
    SwitchButton,
    TabBar,
    TabCloseButtonDisplayMode,
    TeachingTip,
    TeachingTipTailPosition,
    TextEdit,
    ToggleToolButton,
    TransparentPushButton,
    TransparentToolButton,
)
from superqt import QColorComboBox, QElidingLabel, QLabeledDoubleSlider, QLabeledSlider

from .. import i18n
from .scientific_icons import ScientificIcon, scientific_icon
from .theme import TOKENS


class ToolbarCommandButton(TransparentPushButton):
    """Compact icon-and-label command that remains readable at narrow widths."""

    def __init__(
        self,
        text: str,
        icon: QtGui.QIcon,
        tooltip: str,
        *,
        compact_text: str | None = None,
        checkable: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self._full_text_source = i18n.source_text(text)
        self._compact_text_source = i18n.source_text(compact_text or text)
        self._text_source = self._full_text_source
        self._tooltip_source = i18n.source_text(tooltip)
        self.setProperty("uiRole", "toolbarCommand")
        self.setCheckable(checkable)
        self.setIcon(icon)
        self.setIconSize(QtCore.QSize(18, 18))
        self.setMinimumHeight(36)
        self.setMaximumHeight(36)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Minimum,
            QtWidgets.QSizePolicy.Policy.Fixed,
        )
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.retranslate()

    def setCommandText(self, text: str, compact_text: str | None = None) -> None:
        expanded = self._text_source == self._full_text_source
        self._full_text_source = i18n.source_text(text)
        self._compact_text_source = i18n.source_text(compact_text or text)
        self._text_source = (
            self._full_text_source
            if expanded
            else self._compact_text_source
        )
        self.setText(i18n.tr(self._text_source))
        self._updateMinimumWidth()

    def _drawIcon(self, icon, painter, rect, state=QtGui.QIcon.State.Off) -> None:
        icon_state = QtGui.QIcon.State.On if self.isChecked() else state
        super()._drawIcon(icon, painter, rect, icon_state)

    def setDensity(self, mode: str) -> None:
        self._text_source = (
            self._full_text_source
            if mode == "expanded"
            else self._compact_text_source
        )
        self.setText(i18n.tr(self._text_source))
        self._updateMinimumWidth()

    def setDetailedToolTip(self, tooltip: str) -> None:
        self._tooltip_source = i18n.source_text(tooltip)
        translated = i18n.tr(self._tooltip_source)
        self.setToolTip(translated)
        self.setAccessibleName(translated)

    def retranslate(self) -> None:
        self.setText(i18n.tr(self._text_source))
        translated = i18n.tr(self._tooltip_source)
        self.setToolTip(translated)
        self.setAccessibleName(translated)
        self._updateMinimumWidth()

    def _updateMinimumWidth(self) -> None:
        icon_width = 0 if self.icon().isNull() else self.iconSize().width() + 6
        text_width = self.fontMetrics().horizontalAdvance(self.text())
        self.setMinimumWidth(text_width + icon_width + 18)


class ToolbarCommandGroup(QtWidgets.QWidget):
    """Subtle visual grouping for related top-bar commands."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("uiRole", "toolbarCommandGroup")
        self.commandLayout = QtWidgets.QHBoxLayout(self)
        self.commandLayout.setContentsMargins(3, 2, 3, 2)
        self.commandLayout.setSpacing(1)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Minimum,
            QtWidgets.QSizePolicy.Policy.Fixed,
        )

    def addCommand(self, widget: QtWidgets.QWidget, stretch: int = 0) -> None:
        self.commandLayout.addWidget(widget, stretch)


class InfoTipButton(TransparentToolButton):
    """Keyboard-accessible information button with an anchored teaching tip."""

    def __init__(self, title: str, content: str, parent=None):
        super().__init__(parent)
        self._title_source = i18n.source_text(title)
        self._content_source = i18n.source_text(content)
        self._tip = None
        self.setProperty("uiRole", "infoButton")
        self.setIcon(scientific_icon(ScientificIcon.INFO))
        self.setIconSize(QtCore.QSize(16, 16))
        self.setFixedSize(28, 28)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self.showTeachingTip)
        self.retranslate()

    def showTeachingTip(self) -> None:
        self._tip = TeachingTip.create(
            self,
            title=i18n.tr(self._title_source),
            content=i18n.tr(self._content_source),
            icon=scientific_icon(ScientificIcon.INFO),
            isClosable=True,
            duration=10000,
            tailPosition=TeachingTipTailPosition.BOTTOM,
            parent=self.window(),
        )

    def retranslate(self) -> None:
        tooltip = i18n.tr(self._title_source)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)


class FluentTabContainer(QtWidgets.QWidget):
    """Fluent tabs with the QTabWidget subset used by FRHEED."""

    currentChanged = QtCore.pyqtSignal(int)
    tabCloseRequested = QtCore.pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pages: list[QtWidgets.QWidget] = []
        self._labels: list[tuple[str, str]] = []
        self._label_sources: list[tuple[str, str]] = []
        self._route_counter = 0
        self._changing = False
        self._hide_single_tab_bar = False
        self._density = "expanded"

        self._tab_bar = TabBar(self)
        self._tab_bar.setMovable(False)
        self._tab_bar.setScrollable(False)
        self._tab_bar.setAddButtonVisible(False)
        self._tab_bar.setTabMinimumWidth(58)
        self._tab_bar.setTabMaximumWidth(180)
        self._tab_bar.setCloseButtonDisplayMode(TabCloseButtonDisplayMode.NEVER)
        self._stack = QtWidgets.QStackedWidget(self)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self._tab_bar)
        layout.addWidget(self._stack, 1)

        self._tab_bar.currentChanged.connect(self._on_tab_changed)
        self._tab_bar.tabCloseRequested.connect(self.tabCloseRequested)
        self._tab_bar.tabMoved.connect(self._on_tab_moved)

    def _route_key(self, widget: QtWidgets.QWidget) -> str:
        self._route_counter += 1
        name = widget.objectName() or "page"
        return f"frheed-{id(self):x}-{self._route_counter}-{name}"

    def _on_tab_changed(self, index: int) -> None:
        if self._changing or not 0 <= index < self.count():
            return
        self._changing = True
        self._stack.setCurrentIndex(index)
        self._changing = False
        self.currentChanged.emit(index)

    def _on_tab_moved(self, source: int, destination: int) -> None:
        if not (0 <= source < self.count() and 0 <= destination < self.count()):
            return
        current = self.currentWidget()
        page = self._pages.pop(source)
        self._pages.insert(destination, page)
        self._stack.removeWidget(page)
        self._stack.insertWidget(destination, page)
        if current is not None:
            self._stack.setCurrentWidget(current)

    def _refresh_tab_labels(self) -> None:
        if not self._labels:
            return
        metrics = self._tab_bar.fontMetrics()
        available = max(self.width(), self._tab_bar.viewport().width())
        full_widths = [
            max(58, metrics.horizontalAdvance(full) + 30)
            for full, _compact in self._labels
        ]
        use_compact = (
            self._density != "expanded"
            or not self._tab_bar.isScrollable() and sum(full_widths) > available
        )
        base_width = {"expanded": 58, "compact": 52, "narrow": 44}[self._density]

        for index, (full, compact) in enumerate(self._labels):
            item = self._tab_bar.items[index]
            visible = compact if use_compact else full
            item.setText(visible)
            item.setToolTip(full if visible != full else "")
            if self._tab_bar.isScrollable():
                minimum_width = self._tab_bar.tabMaximumWidth()
            else:
                minimum_width = max(base_width, metrics.horizontalAdvance(visible) + 24)
            item.setMinimumWidth(minimum_width)

    def addTab(
        self,
        widget: QtWidgets.QWidget,
        text: str,
        compact_text: str | None = None,
    ) -> int:
        return self.insertTab(self.count(), widget, text, compact_text)

    def insertTab(
        self,
        index: int,
        widget: QtWidgets.QWidget,
        text: str,
        compact_text: str | None = None,
    ) -> int:
        index = max(0, min(int(index), self.count()))
        full_source = i18n.source_text(text)
        compact_source = i18n.source_text(compact_text or text)
        self._pages.insert(index, widget)
        self._label_sources.insert(index, (full_source, compact_source))
        self._labels.insert(index, (i18n.tr(full_source), i18n.tr(compact_source)))
        self._stack.insertWidget(index, widget)
        self._tab_bar.insertTab(index, self._route_key(widget), text)
        self._refresh_tab_labels()
        self._sync_tab_bar_visibility()
        if self.count() == 1:
            self.setCurrentIndex(0)
        return index

    def removeTab(self, index: int) -> None:
        if not 0 <= index < self.count():
            return
        page = self._pages.pop(index)
        self._labels.pop(index)
        self._label_sources.pop(index)
        self._stack.removeWidget(page)
        self._tab_bar.removeTab(index)
        self._refresh_tab_labels()
        self._sync_tab_bar_visibility()
        if self.count():
            self.setCurrentIndex(min(index, self.count() - 1))
        page.setParent(None)
        page.deleteLater()

    def count(self) -> int:
        return len(self._pages)

    def widget(self, index: int):
        return self._pages[index] if 0 <= index < self.count() else None

    def indexOf(self, widget: QtWidgets.QWidget) -> int:
        try:
            return self._pages.index(widget)
        except ValueError:
            return -1

    def currentIndex(self) -> int:
        return self._stack.currentIndex() if self.count() else -1

    def currentWidget(self):
        return self._stack.currentWidget()

    def setCurrentIndex(self, index: int) -> None:
        if not 0 <= index < self.count():
            return
        changed = index != self.currentIndex()
        self._changing = True
        self._stack.setCurrentIndex(index)
        self._tab_bar.setCurrentIndex(index)
        self._changing = False
        if changed:
            self.currentChanged.emit(index)

    def setCurrentWidget(self, widget: QtWidgets.QWidget) -> None:
        self.setCurrentIndex(self.indexOf(widget))

    def setTabText(self, index: int, text: str) -> None:
        if 0 <= index < self.count():
            old_full, old_compact = self._label_sources[index]
            full = i18n.source_text(text)
            compact = full if old_compact == old_full else old_compact
            self._label_sources[index] = (full, compact)
            self._labels[index] = (i18n.tr(full), i18n.tr(compact))
            self._refresh_tab_labels()

    def setTabCompactText(self, index: int, text: str) -> None:
        if 0 <= index < self.count():
            full, _compact = self._label_sources[index]
            compact = i18n.source_text(text)
            self._label_sources[index] = (full, compact)
            self._labels[index] = (i18n.tr(full), i18n.tr(compact))
            self._refresh_tab_labels()

    def retranslate(self) -> None:
        self._labels = [
            (i18n.tr(full), i18n.tr(compact))
            for full, compact in self._label_sources
        ]
        self._refresh_tab_labels()

    def tabText(self, index: int) -> str:
        if not 0 <= index < self.count():
            return ""
        return self._labels[index][0]

    def setTabsClosable(self, closable: bool) -> None:
        mode = TabCloseButtonDisplayMode.ON_HOVER if closable else TabCloseButtonDisplayMode.NEVER
        self._tab_bar.setCloseButtonDisplayMode(mode)

    def setMovable(self, movable: bool) -> None:
        self._tab_bar.setMovable(bool(movable))

    def setScrollable(self, scrollable: bool) -> None:
        self._tab_bar.setScrollable(bool(scrollable))
        self._refresh_tab_labels()

    def tabBar(self) -> TabBar:
        return self._tab_bar

    def setSingleTabBarHidden(self, hidden: bool) -> None:
        self._hide_single_tab_bar = bool(hidden)
        self._sync_tab_bar_visibility()

    def _sync_tab_bar_visibility(self) -> None:
        self._tab_bar.setVisible(not (self._hide_single_tab_bar and self.count() <= 1))

    def setDensity(self, mode: str) -> None:
        self._density = mode if mode in {"expanded", "compact", "narrow"} else "expanded"
        self._tab_bar.setFixedHeight(34 if self._density == "narrow" else 38)
        self._refresh_tab_labels()

    def minimumSizeHint(self) -> QtCore.QSize:
        # QStackedWidget otherwise propagates the widest page as a hard splitter
        # minimum, producing an unnecessary horizontal scrollbar at 800 px.
        return QtCore.QSize(120, 80)

    def sizeHint(self) -> QtCore.QSize:
        return QtCore.QSize(480, 300)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh_tab_labels()


class ScientificFloatSlider(QLabeledDoubleSlider):
    def __init__(self, parent=None, *, decimals: int = 2):
        super().__init__(QtCore.Qt.Orientation.Horizontal, parent)
        self.setDecimals(decimals)
        self.setEdgeLabelMode(self.EdgeLabelMode.NoLabel)


class LeadingLineEdit(LineEdit):
    """Keep programmatically loaded values readable from their leading edge."""

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setCursorPosition(0)


class ScientificIntSlider(QLabeledSlider):
    def __init__(self, parent=None):
        super().__init__(QtCore.Qt.Orientation.Horizontal, parent)
        self.setEdgeLabelMode(self.EdgeLabelMode.NoLabel)


class ElidingPathLabel(QElidingLabel):
    def setText(self, text: str) -> None:
        super().setText(text)
        self.setToolTip(text)


class KeyValueCell(QtWidgets.QWidget):
    """Structured label/value display with elision and stable semantics."""

    def __init__(self, caption: str, value: str = "", parent=None):
        super().__init__(parent)
        self._caption_source = i18n.source_text(caption)
        self.setProperty("uiRole", "keyValueCell")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(2)
        self.captionLabel = QtWidgets.QLabel(i18n.tr(self._caption_source), self)
        self.captionLabel.setProperty("uiRole", "metadataCaption")
        self.valueLabel = QElidingLabel(value, self)
        self.valueLabel.setProperty("uiRole", "keyValueValue")
        self.valueLabel.setToolTip(value)
        self.valueLabel.setTextInteractionFlags(
            QtCore.Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self.captionLabel)
        layout.addWidget(self.valueLabel)

    def setValue(self, value: str) -> None:
        value = str(value)
        self.valueLabel.setText(value)
        self.valueLabel.setToolTip(value)

    def value(self) -> str:
        return self.valueLabel.text()

    def retranslate(self) -> None:
        self.captionLabel.setText(i18n.tr(self._caption_source))


class MetricBadge(QtWidgets.QWidget):
    """Compact horizontal metric with separate caption and value hierarchy."""

    def __init__(self, caption: str, value: str = "", parent=None):
        super().__init__(parent)
        self._caption_source = i18n.source_text(caption)
        self.setProperty("uiRole", "metricBadge")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(7)
        self.captionLabel = QtWidgets.QLabel(i18n.tr(self._caption_source), self)
        self.captionLabel.setProperty("uiRole", "muted")
        self.valueLabel = QtWidgets.QLabel(value, self)
        self.valueLabel.setProperty("uiRole", "metric")
        layout.addWidget(self.captionLabel)
        layout.addWidget(self.valueLabel)

    def setValue(self, value: str) -> None:
        self.valueLabel.setText(str(value))

    def retranslate(self) -> None:
        self.captionLabel.setText(i18n.tr(self._caption_source))


class AdaptiveFormSection(QtWidgets.QWidget):
    """Flat scientific settings section with title and optional description."""

    def __init__(self, title: str, description: str = "", parent=None):
        super().__init__(parent)
        self._title_source = i18n.source_text(title)
        self._description_source = i18n.source_text(description)
        self.setProperty("uiRole", "formSection")
        self.rootLayout = QtWidgets.QVBoxLayout(self)
        self.rootLayout.setContentsMargins(10, 8, 10, 9)
        self.rootLayout.setSpacing(6)
        self.titleLabel = QtWidgets.QLabel(i18n.tr(self._title_source), self)
        self.titleLabel.setProperty("uiRole", "sectionTitle")
        self.rootLayout.addWidget(self.titleLabel)
        self.descriptionLabel = QtWidgets.QLabel(i18n.tr(self._description_source), self)
        self.descriptionLabel.setProperty("uiRole", "muted")
        self.descriptionLabel.setWordWrap(True)
        self.descriptionLabel.setVisible(bool(description))
        self.rootLayout.addWidget(self.descriptionLabel)
        self.content = QtWidgets.QWidget(self)
        self.contentLayout = QtWidgets.QVBoxLayout(self.content)
        self.contentLayout.setContentsMargins(0, 0, 0, 0)
        self.contentLayout.setSpacing(6)
        self.rootLayout.addWidget(self.content)

    def setContentLayout(self, layout: QtWidgets.QLayout) -> None:
        current = self.content.layout()
        if current is not None:
            QtWidgets.QWidget().setLayout(current)
        self.content.setLayout(layout)

    def setDensity(self, mode: str) -> None:
        compact = mode != "expanded"
        self.rootLayout.setContentsMargins(8 if compact else 10, 6, 8 if compact else 10, 7)
        self.descriptionLabel.setVisible(bool(self._description_source) and mode == "expanded")

    def retranslate(self) -> None:
        self.titleLabel.setText(i18n.tr(self._title_source))
        self.descriptionLabel.setText(i18n.tr(self._description_source))


class ProfileRow(QtWidgets.QWidget):
    """Named camera profile with explicit load and save actions."""

    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        self.index = int(index)
        self.setProperty("uiRole", "profileRow")
        layout = QtWidgets.QGridLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(6)
        self.rowLayout = layout
        self.captionLabel = QtWidgets.QLabel(i18n.tr(f"Profile {self.index}"), self)
        self.captionLabel.setProperty("uiRole", "muted")
        self.captionLabel.setMinimumWidth(58)
        self.nameEdit = LineEdit(self)
        self.nameEdit.setClearButtonEnabled(True)
        self.loadButton = PushButton(self)
        self.loadButton.setText(i18n.tr("Load"))
        self.saveButton = PrimaryPushButton(self)
        self.saveButton.setText(i18n.tr("Save"))
        self.setDensity("expanded")

    def setDensity(self, mode: str) -> None:
        layout = self.rowLayout
        while layout.count():
            layout.takeAt(0)
        if mode == "narrow":
            layout.addWidget(self.captionLabel, 0, 0)
            layout.addWidget(self.nameEdit, 0, 1, 1, 2)
            layout.addWidget(self.loadButton, 1, 1)
            layout.addWidget(self.saveButton, 1, 2)
            layout.setColumnStretch(0, 0)
            layout.setColumnStretch(1, 1)
            layout.setColumnStretch(2, 1)
        else:
            layout.addWidget(self.captionLabel, 0, 0)
            layout.addWidget(self.nameEdit, 0, 1)
            layout.addWidget(self.loadButton, 0, 2)
            layout.addWidget(self.saveButton, 0, 3)
            layout.setColumnStretch(0, 0)
            layout.setColumnStretch(1, 1)
            layout.setColumnStretch(2, 0)
            layout.setColumnStretch(3, 0)

    def retranslate(self) -> None:
        self.captionLabel.setText(i18n.tr(f"Profile {self.index}"))
        self.loadButton.setText(i18n.tr("Load"))
        self.saveButton.setText(i18n.tr("Save"))


class SelectableCard(QtWidgets.QFrame):
    """Keyboard-accessible card whose selected state is themeable."""

    clicked = QtCore.pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("uiRole", "selectableCard")
        self.setProperty("selected", False)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)

    def setSelected(self, selected: bool) -> None:
        self.setProperty("selected", bool(selected))
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def isSelected(self) -> bool:
        return bool(self.property("selected"))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == QtCore.Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter, QtCore.Qt.Key.Key_Space):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class StatusChip(QtWidgets.QLabel):
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._mirrors = []
        self.setProperty("uiRole", "muted")
        self.setContentsMargins(5, 0, 5, 0)

    def setText(self, text: str) -> None:
        super().setText(text)
        for callback in tuple(self._mirrors):
            callback(text)

    def bindMirror(self, callback) -> None:
        self._mirrors.append(callback)
        if self.text():
            callback(self.text())

    def set_status_role(self, role: str = "") -> None:
        self.setProperty("statusRole", role)
        self.style().unpolish(self)
        self.style().polish(self)


class PanelHeader(QtWidgets.QWidget):
    """Compact scientific-panel title row with optional metrics and actions."""

    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("panelHeader")
        self.setFixedHeight(40)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(12, 4, 8, 4)
        layout.setSpacing(8)

        self.titleLabel = QtWidgets.QLabel(title, self)
        self.titleLabel.setObjectName("panelTitle")
        title_font = self.titleLabel.font()
        title_font.setPointSizeF(10.5)
        title_font.setWeight(QtGui.QFont.Weight.DemiBold)
        self.titleLabel.setFont(title_font)
        layout.addWidget(self.titleLabel)

        self.subtitleLabel = QtWidgets.QLabel(subtitle, self)
        self.subtitleLabel.setObjectName("panelSubtitle")
        self.subtitleLabel.setProperty("uiRole", "muted")
        self.subtitleLabel.setVisible(bool(subtitle))
        layout.addWidget(self.subtitleLabel)
        layout.addStretch(1)

        self.metricLabel = QtWidgets.QLabel("", self)
        self.metricLabel.setObjectName("panelMetric")
        self.metricLabel.setProperty("uiRole", "metric")
        self.metricLabel.hide()
        layout.addWidget(self.metricLabel)

        self.actionHost = QtWidgets.QWidget(self)
        self.actionLayout = QtWidgets.QHBoxLayout(self.actionHost)
        self.actionLayout.setContentsMargins(0, 0, 0, 0)
        self.actionLayout.setSpacing(4)
        layout.addWidget(self.actionHost)

    def setSubtitle(self, text: str) -> None:
        self.subtitleLabel.setText(text)
        self.subtitleLabel.setVisible(bool(text))

    def setMetric(self, text: str) -> None:
        self.metricLabel.setText(text)
        self.metricLabel.setVisible(bool(text))

    def addActionWidget(self, widget: QtWidgets.QWidget) -> None:
        widget.setParent(self.actionHost)
        self.actionLayout.addWidget(widget)

    def setDensity(self, mode: str) -> None:
        narrow = mode == "narrow"
        has_header_actions = self.actionLayout.count() > 0
        show_subtitle = bool(self.subtitleLabel.text()) and (
            mode == "expanded" or not has_header_actions
        )
        self.subtitleLabel.setVisible(show_subtitle)
        self.setFixedHeight(36 if narrow else 40)


class PanelCard(SimpleCardWidget):
    """Bordered, shadow-free panel used for the four primary work areas."""

    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("panelCard")
        self.setProperty("uiRole", "panel")
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )

        self.rootLayout = QtWidgets.QVBoxLayout(self)
        self.rootLayout.setContentsMargins(0, 0, 0, 0)
        self.rootLayout.setSpacing(0)
        self.header = PanelHeader(title, subtitle, self)
        self.rootLayout.addWidget(self.header)

        self.body = QtWidgets.QWidget(self)
        self.body.setObjectName("panelBody")
        self.bodyLayout = QtWidgets.QVBoxLayout(self.body)
        self.bodyLayout.setContentsMargins(6, 4, 6, 6)
        self.bodyLayout.setSpacing(4)
        self.rootLayout.addWidget(self.body, 1)

    def setContentWidget(self, widget: QtWidgets.QWidget) -> None:
        self.bodyLayout.addWidget(widget, 1)

    def setDensity(self, mode: str) -> None:
        self.header.setDensity(mode)
        margin = 4 if mode == "narrow" else 6
        self.bodyLayout.setContentsMargins(margin, 3, margin, margin)


class SettingsSection(QtWidgets.QWidget):
    """Small titled group for dense settings pages without nested shadows."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setProperty("uiRole", "section")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 9)
        layout.setSpacing(6)
        self.titleLabel = QtWidgets.QLabel(title, self)
        self.titleLabel.setProperty("uiRole", "sectionTitle")
        layout.addWidget(self.titleLabel)
        self.content = QtWidgets.QWidget(self)
        self.contentLayout = QtWidgets.QVBoxLayout(self.content)
        self.contentLayout.setContentsMargins(0, 0, 0, 0)
        self.contentLayout.setSpacing(6)
        layout.addWidget(self.content)

    def setContentLayout(self, layout: QtWidgets.QLayout) -> None:
        current = self.content.layout()
        if current is not None:
            QtWidgets.QWidget().setLayout(current)
        self.content.setLayout(layout)


__all__ = [
    "CheckBox",
    "ComboBox",
    "DoubleSpinBox",
    "AdaptiveFormSection",
    "ElidingPathLabel",
    "FluentTabContainer",
    "InfoTipButton",
    "LineEdit",
    "LeadingLineEdit",
    "KeyValueCell",
    "MetricBadge",
    "ListWidget",
    "PanelCard",
    "PanelHeader",
    "PrimaryPushButton",
    "PushButton",
    "QColorComboBox",
    "ProfileRow",
    "ScientificFloatSlider",
    "ScientificIntSlider",
    "SelectableCard",
    "SettingsSection",
    "SpinBox",
    "StatusChip",
    "SwitchButton",
    "TextEdit",
    "ToolbarCommandButton",
    "ToolbarCommandGroup",
    "ToggleToolButton",
    "TransparentPushButton",
    "TransparentToolButton",
]
