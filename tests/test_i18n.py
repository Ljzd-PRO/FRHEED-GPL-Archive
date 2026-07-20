import os
from string import Formatter

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6 import QtWidgets

from modules import build, i18n, utils
from modules.ui.components import FluentTabContainer
from modules.ui.dialogs import ValidatedTextDialog
from modules.ui.modern_main import ModernUi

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


def test_language_normalization_and_formatted_translation():
    assert i18n.normalize_language("en") == i18n.ENGLISH
    assert i18n.normalize_language("zh-Hans") == i18n.SIMPLIFIED_CHINESE
    assert i18n.normalize_language("zh-Hant") == i18n.TRADITIONAL_CHINESE
    assert i18n.normalize_language("unsupported") == i18n.ENGLISH

    i18n.set_language("zh_CN")
    assert i18n.tr("Camera Source") == "相机来源"
    assert i18n.tr("{name} (Current)", name="Basler") == "Basler（当前）"
    assert i18n.tr(
        "Failed to start raw {format} sequence:\n{error_type}: {error}",
        format="TIFF",
        error_type="OSError",
        error="disk full",
    ) == "无法开始 TIFF 原始序列录制：\nOSError: disk full"
    assert i18n.tr("ROI editing locked") == "ROI 编辑已锁定"
    assert i18n.tr("Video recording started") == "视频录制已开始"
    assert i18n.tr("FFT stopped") == "FFT 绘制已停止"
    assert i18n.tr("&Guide") == "引导(&G)"
    assert i18n.tr("Start Guided Tour") == "开始使用引导"
    i18n.set_language("zh_TW")
    assert i18n.tr("Camera Source") == "相機來源"
    assert i18n.tr(
        "Stop ROI Plot and FFT before adding or adjusting ROI frames."
    ) == "請先停止 ROI 曲線和 FFT，再新增或調整 ROI 框。"
    assert i18n.tr("&Guide") == "導覽(&G)"
    assert i18n.tr("Start Guided Tour") == "開始使用導覽"


def test_catalog_translations_preserve_format_fields():
    def fields(value):
        return {
            field_name
            for _literal, field_name, _format_spec, _conversion in Formatter().parse(value)
            if field_name is not None
        }

    for source, translations in i18n._CATALOG.items():
        expected = fields(source)
        assert fields(translations[0]) == expected, source
        assert fields(translations[1]) == expected, source


def test_config_adds_and_normalizes_language(monkeypatch, tmp_path):
    config_path = tmp_path / "config.ini"
    # An existing empty file exercises default insertion without copying the
    # developer's local project configuration into this isolated test.
    config_path.touch()
    monkeypatch.setenv(utils.CONFIG_ENV, str(config_path))
    path, config = utils.getConfig()
    assert path == str(config_path)
    assert config["Default"]["language"] == i18n.ENGLISH

    config["Default"]["language"] = "zh-Hant"
    utils.writeConfig(path, config)
    _path, normalized = utils.getConfig()
    assert normalized["Default"]["language"] == i18n.TRADITIONAL_CHINESE


def test_config_upgrade_adds_guided_tour_version(monkeypatch, tmp_path):
    config_path = tmp_path / "config.ini"
    config_path.write_text("[Default]\nlanguage = en_US\n", encoding="utf-8")
    monkeypatch.setenv(utils.CONFIG_ENV, str(config_path))

    _path, config = utils.getConfig()

    assert config["Default"]["guided_tour_version"] == "0"
    assert config["Default"].getboolean("system_notifications") is True
    assert "guided_tour_version = 0" in config_path.read_text(encoding="utf-8")
    assert "system_notifications = true" in config_path.read_text(encoding="utf-8")


def test_bound_dynamic_text_keeps_its_source_and_format_arguments():
    _app()
    label = QtWidgets.QLabel()
    i18n.set_language(i18n.SIMPLIFIED_CHINESE)
    i18n.set_text(label, "Skipped preview frames: {count} ", count=12)
    assert label.text() == "跳过的预览帧：12 "

    i18n.set_language(i18n.TRADITIONAL_CHINESE)
    i18n.retranslate_widget_tree(label)
    assert label.text() == "略過的預覽影格：12 "

    i18n.set_language(i18n.ENGLISH)
    i18n.retranslate_widget_tree(label)
    assert label.text() == "Skipped preview frames: 12 "
    label.close()


def test_validated_dialog_uses_active_language():
    _app()
    i18n.set_language(i18n.SIMPLIFIED_CHINESE)
    dialog = ValidatedTextDialog(
        None,
        title="Change Sample",
        label="Sample name used for the data folder:",
        validator=lambda value: bool(value),
        invalid_message="Use a folder-safe sample name without path separators.",
        accept_text="Use Sample",
    )
    assert dialog.windowTitle() == "更改样品"
    assert dialog.acceptButton.text() == "使用该样品"
    assert dialog.cancelButton.text() == "取消"
    dialog.lineEdit.setText("GaAs")
    assert dialog.acceptButton.isEnabled()
    dialog.close()


def test_dynamic_stored_data_tab_retranslates():
    _app()
    tabs = FluentTabContainer()
    tabs.addTab(QtWidgets.QWidget(), "Data 01")
    i18n.set_language(i18n.SIMPLIFIED_CHINESE)
    tabs.retranslate()
    assert tabs.tabText(0) == "数据 01"
    i18n.set_language(i18n.TRADITIONAL_CHINESE)
    tabs.retranslate()
    assert tabs.tabText(0) == "資料 01"
    i18n.set_language(i18n.ENGLISH)
    tabs.retranslate()
    assert tabs.tabText(0) == "Data 01"
    tabs.close()


def test_modern_ui_switches_all_three_languages_without_rebuild():
    app = _app()
    i18n.set_language(i18n.SIMPLIFIED_CHINESE)
    window = QtWidgets.QMainWindow()
    ModernUi().setupUi(window)
    build.core_ui(window)
    window.userLabel.setText("Sample")
    window.resize(1440, 900)
    window.show()
    window.responsiveUi.applyNow(force=True)
    app.processEvents()

    assert window.menuFile.title() == "文件(&F)"
    assert window.menuLanguage.title() == "语言(&L)"
    assert window.menuGuide.title() == "引导(&G)"
    assert window.actionStartGuidedTour.text() == "开始使用引导"
    assert window.cameraPanel.header.titleLabel.text() == "相机"
    assert window.OscillationTabs.tabText(0) == "实时数据"
    assert window.bottomTabs.tabText(1) == "图像设置"
    assert window.bottomTabs.count() == 6
    assert window.autoscaleCheckbox.text() == "自动缩放"
    assert window.panViewportButton.text() == "平移画面"
    assert window.drawButton.text() == "显示 ROI 框"
    assert window.moveshapesButton.text() == "移动 ROI 框"
    assert window.rectButton.text() == "绘制 ROI 框"
    assert window.captureButton.text() == "保存当前帧"
    assert window.recordButton.text() == "录制视频"
    assert window.livePlotAutoRangeButton.text() == "XY 自动"
    assert window.livePlotXAutoButton.text() == "X 自动"
    assert window.livePlotYAutoButton.text() == "Y 自动"
    assert window.menuOpenOutputDirectory.text() == "打开截图/录制目录"
    assert window.livePlotAxes._x_axis._label == "时间 (s)"
    assert window.livePlotAxes._x_axis._effective_label == "时间 (s)"
    assert window.livePlotAxes._y_label._text == "强度（计数/像素）"
    assert window.userLabel.text() == "Sample"

    window.languageActions[i18n.TRADITIONAL_CHINESE].trigger()
    app.processEvents()
    assert window.menuFile.title() == "檔案(&F)"
    assert window.menuGuide.title() == "導覽(&G)"
    assert window.actionStartGuidedTour.text() == "開始使用導覽"
    assert window.menuOpenOutputDirectory.text() == "開啟截圖/錄製目錄"
    assert window.cameraPanel.header.titleLabel.text() == "相機"
    assert window.bottomTabs.tabText(1) == "影像設定"
    assert window.autoscaleCheckbox.text() == "自動縮放"
    assert window.panViewportButton.text() == "平移畫面"
    assert window.captureButton.text() == "儲存目前畫面"
    assert window.livePlotAutoRangeButton.text() == "XY 自動"
    assert window.livePlotAxes._x_axis._label == "時間 (s)"
    assert window.livePlotAxes._x_axis._effective_label == "時間 (s)"

    window.languageActions[i18n.ENGLISH].trigger()
    app.processEvents()
    assert window.menuFile.title() == "&File"
    assert window.menuGuide.title() == "&Guide"
    assert window.actionStartGuidedTour.text() == "Start Guided Tour"
    assert window.menuOpenOutputDirectory.text() == "Open Screenshot/Recording Directory"
    assert window.cameraPanel.header.titleLabel.text() == "CAMERA"
    assert window.OscillationTabs.tabText(0) == "LiveData"
    assert window.autoscaleCheckbox.text() == "Auto Scale"
    assert window.panViewportButton.text() == "Pan Image"
    assert window.captureButton.text() == "Save Frame"
    assert window.livePlotAutoRangeButton.text() == "Auto XY"
    assert window.livePlotAxes._x_axis._label == "Time (s)"
    assert window.userLabel.text() == "Sample"
    window.close()
