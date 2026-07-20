"""Deterministic experiment metadata preview used by the UI and captures."""

from __future__ import annotations

from PyQt6 import QtCore, QtGui, QtWidgets

from .. import i18n


_FIELDS = (
    ("sample", "Sample"),
    ("orientation", "Orientation"),
    ("growth_layer", "Growth Layer"),
    ("notes", "Notes"),
)


def _relative_luminance(color: QtGui.QColor) -> float:
    channels = []
    for value in (color.redF(), color.greenF(), color.blueF()):
        channels.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(foreground: QtGui.QColor, background: QtGui.QColor) -> float:
    lighter = max(_relative_luminance(foreground), _relative_luminance(background))
    darker = min(_relative_luminance(foreground), _relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def _wrapped_elided_lines(
    text: str,
    metrics: QtGui.QFontMetrics,
    width: int,
    max_lines: int,
) -> list[str]:
    """Wrap text without assuming whitespace and elide the final line."""
    remaining = " ".join(str(text).splitlines()).strip()
    if not remaining or width <= 0 or max_lines <= 0:
        return []

    lines: list[str] = []
    for line_index in range(max_lines):
        if metrics.horizontalAdvance(remaining) <= width:
            lines.append(remaining)
            break
        if line_index == max_lines - 1:
            lines.append(
                metrics.elidedText(
                    remaining,
                    QtCore.Qt.TextElideMode.ElideRight,
                    width,
                )
            )
            break

        low, high = 1, len(remaining)
        while low < high:
            middle = (low + high + 1) // 2
            if metrics.horizontalAdvance(remaining[:middle]) <= width:
                low = middle
            else:
                high = middle - 1
        split_at = max(1, low)
        whitespace = remaining.rfind(" ", 0, split_at + 1)
        if whitespace >= max(1, split_at // 2):
            split_at = whitespace
        line = remaining[:split_at].rstrip()
        lines.append(line)
        remaining = remaining[split_at:].lstrip()
        if not remaining:
            break
    return lines


def _draw_text_lines(
    painter: QtGui.QPainter,
    rect: QtCore.QRectF,
    text: str,
    font: QtGui.QFont,
    color: QtGui.QColor,
    *,
    max_lines: int,
) -> None:
    painter.save()
    painter.setFont(font)
    painter.setPen(color)
    metrics = QtGui.QFontMetrics(font)
    lines = _wrapped_elided_lines(text, metrics, max(1, int(rect.width())), max_lines)
    baseline = rect.top() + metrics.ascent()
    for line in lines:
        painter.drawText(QtCore.QPointF(rect.left(), baseline), line)
        baseline += metrics.lineSpacing()
    painter.restore()


class _MetadataValueLabel(QtWidgets.QLabel):
    """Two-line label with deterministic right elision and a full tooltip."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._full_text = ""
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Ignored,
            QtWidgets.QSizePolicy.Policy.Preferred,
        )
        self.setMinimumWidth(0)

    def setText(self, text: str) -> None:
        self._full_text = str(text)
        self.setToolTip(self._full_text)
        super().setText(self._full_text)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QtCore.QSize:
        metrics = self.fontMetrics()
        return QtCore.QSize(120, metrics.lineSpacing() * 2 + 2)

    def minimumSizeHint(self) -> QtCore.QSize:
        return QtCore.QSize(0, self.sizeHint().height())

    def paintEvent(self, event) -> None:
        del event
        painter = QtGui.QPainter(self)
        color = self.palette().color(QtGui.QPalette.ColorRole.WindowText)
        _draw_text_lines(
            painter,
            QtCore.QRectF(self.rect()),
            self._full_text,
            self.font(),
            color,
            max_lines=2,
        )


class _MetadataCell(QtWidgets.QWidget):
    def __init__(self, source: str, parent=None):
        super().__init__(parent)
        self.source = source
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(3)
        self.captionLabel = QtWidgets.QLabel(i18n.tr(source), self)
        self.captionLabel.setProperty("uiRole", "metadataCaption")
        self.valueLabel = _MetadataValueLabel(self)
        self.valueLabel.setProperty("uiRole", "metadataValue")
        font = self.valueLabel.font()
        font.setWeight(QtGui.QFont.Weight.DemiBold)
        self.valueLabel.setFont(font)
        layout.addWidget(self.captionLabel)
        layout.addWidget(self.valueLabel, 1)

    def retranslate(self) -> None:
        self.captionLabel.setText(i18n.tr(self.source))

    def set_colors(self, foreground: QtGui.QColor, background: QtGui.QColor) -> None:
        value_palette = self.valueLabel.palette()
        value_palette.setColor(QtGui.QPalette.ColorRole.WindowText, foreground)
        self.valueLabel.setPalette(value_palette)

        caption = QtGui.QColor(foreground)
        caption.setAlphaF(0.66)
        caption_palette = self.captionLabel.palette()
        caption_palette.setColor(QtGui.QPalette.ColorRole.WindowText, caption)
        self.captionLabel.setPalette(caption_palette)
        self.setPalette(value_palette)
        self.setAutoFillBackground(False)


class AnnotationPreview(QtWidgets.QFrame):
    """Professional metadata strip with deterministic capture rendering."""

    contrastChanged = QtCore.pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._background = QtGui.QColor("#111A24")
        self._foreground = QtGui.QColor("#EAF1F7")
        self._values = {key: "" for key, _source in _FIELDS}
        self._cells: dict[str, _MetadataCell] = {}
        self.setMinimumHeight(126)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )

        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(0)
        grid.setVerticalSpacing(0)
        for index, (key, source) in enumerate(_FIELDS):
            cell = _MetadataCell(source, self)
            self._cells[key] = cell
            row, column = divmod(index, 2)
            grid.addWidget(cell, row, column)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 1)
        self.set_colors(self._background, self._foreground)

    def value_label(self, key: str) -> QtWidgets.QLabel:
        return self._cells[key].valueLabel

    def set_values(
        self,
        *,
        sample: str | None = None,
        orientation: str | None = None,
        growth_layer: str | None = None,
        notes: str | None = None,
    ) -> None:
        updates = {
            "sample": sample,
            "orientation": orientation,
            "growth_layer": growth_layer,
            "notes": notes,
        }
        for key, value in updates.items():
            if value is None:
                continue
            self._values[key] = str(value)
            self._cells[key].valueLabel.setText(self._display_value(key))
        self.update()

    def values(self) -> dict[str, str]:
        return dict(self._values)

    def _display_value(self, key: str) -> str:
        return self._values[key].strip() or i18n.tr("Not set")

    def set_colors(self, background, foreground) -> None:
        self._background = QtGui.QColor(background)
        self._foreground = QtGui.QColor(foreground)
        for cell in self._cells.values():
            cell.set_colors(self._foreground, self._background)
        ratio = contrast_ratio(self._foreground, self._background)
        self.contrastChanged.emit(ratio)
        self.update()

    def colors(self) -> tuple[QtGui.QColor, QtGui.QColor]:
        return QtGui.QColor(self._background), QtGui.QColor(self._foreground)

    def retranslate(self) -> None:
        for key, cell in self._cells.items():
            cell.retranslate()
            cell.valueLabel.setText(self._display_value(key))
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), self._background)
        divider = QtGui.QColor(self._foreground)
        divider.setAlpha(42)
        painter.setPen(QtGui.QPen(divider, 1))
        center_x = self.rect().center().x()
        center_y = self.rect().center().y()
        painter.drawLine(center_x, 10, center_x, self.height() - 10)
        painter.drawLine(10, center_y, self.width() - 10, center_y)

    def render_image(self, width: int) -> QtGui.QImage:
        width = max(1, int(width))
        scale = min(2.0, max(0.8, width / 800.0))
        height = max(92, int(round(144 * scale)))
        image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
        image.fill(self._background)

        painter = QtGui.QPainter(image)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        divider = QtGui.QColor(self._foreground)
        divider.setAlpha(48)
        painter.setPen(QtGui.QPen(divider, max(1.0, scale)))
        painter.drawLine(width // 2, int(10 * scale), width // 2, height - int(10 * scale))
        painter.drawLine(int(10 * scale), height // 2, width - int(10 * scale), height // 2)

        base_font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.GeneralFont)
        caption_font = QtGui.QFont(base_font)
        caption_font.setPixelSize(max(9, int(round(12 * scale))))
        value_font = QtGui.QFont(base_font)
        value_font.setPixelSize(max(12, int(round(16 * scale))))
        value_font.setWeight(QtGui.QFont.Weight.DemiBold)
        caption_color = QtGui.QColor(self._foreground)
        caption_color.setAlphaF(0.66)

        inset_x = 18 * scale
        inset_y = 11 * scale
        caption_height = QtGui.QFontMetrics(caption_font).lineSpacing()
        cell_width = width / 2.0
        cell_height = height / 2.0
        for index, (key, source) in enumerate(_FIELDS):
            row, column = divmod(index, 2)
            cell = QtCore.QRectF(
                column * cell_width + inset_x,
                row * cell_height + inset_y,
                cell_width - 2 * inset_x,
                cell_height - 2 * inset_y,
            )
            _draw_text_lines(
                painter,
                cell,
                i18n.tr(source),
                caption_font,
                caption_color,
                max_lines=1,
            )
            value_rect = QtCore.QRectF(
                cell.left(),
                cell.top() + caption_height + 4 * scale,
                cell.width(),
                max(1.0, cell.height() - caption_height - 4 * scale),
            )
            _draw_text_lines(
                painter,
                value_rect,
                self._display_value(key),
                value_font,
                self._foreground,
                max_lines=2,
            )
        painter.end()
        return image


__all__ = ["AnnotationPreview", "contrast_ratio"]
