import os

os.environ.setdefault("QT_API", "pyqt6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from types import SimpleNamespace

import numpy as np
from PIL import Image
from PyQt6 import QtGui, QtWidgets

from modules import guifuncs, i18n
from modules.ui.annotation_preview import AnnotationPreview, contrast_ratio


_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def test_annotation_preview_renders_at_source_width_and_preserves_values():
    _app()
    preview = AnnotationPreview()
    preview.set_values(
        sample="GaAs (001)",
        orientation="[110]",
        growth_layer="GaAs buffer",
        notes="A long calibration note that must be elided deterministically",
    )

    small = preview.render_image(640)
    large = preview.render_image(1920)

    assert small.width() == 640
    assert large.width() == 1920
    assert large.height() > small.height()
    assert preview.values()["notes"].startswith("A long calibration")
    preview.close()


def test_annotation_preview_retranslates_captions_without_translating_values():
    _app()
    original = i18n.current_language()
    try:
        preview = AnnotationPreview()
        preview.set_values(sample="GaAs sample")
        i18n.set_language(i18n.SIMPLIFIED_CHINESE)
        preview.retranslate()

        captions = [
            label.text()
            for label in preview.findChildren(QtWidgets.QLabel)
            if label.property("uiRole") == "metadataCaption"
        ]
        assert "样品" in captions
        assert preview.values()["sample"] == "GaAs sample"
        preview.close()
    finally:
        i18n.set_language(original)


def test_long_annotation_values_do_not_distort_metadata_columns():
    app = _app()
    preview = AnnotationPreview()
    preview.set_values(
        sample="A very long sample description that must not widen its column",
        orientation="[110]",
        growth_layer="A very long multilayer stack description",
        notes="A long note that must retain half of the preview width",
    )
    preview.resize(600, 200)
    preview.show()
    app.processEvents()

    sample_cell = preview.value_label("sample").parentWidget()
    orientation_cell = preview.value_label("orientation").parentWidget()
    assert abs(sample_cell.width() - orientation_cell.width()) <= 1
    assert preview.value_label("notes").toolTip().startswith("A long note")
    preview.close()


def test_annotation_contrast_ratio_reports_accessible_and_low_contrast_pairs():
    assert contrast_ratio(QtGui.QColor("white"), QtGui.QColor("black")) == 21.0
    assert contrast_ratio(QtGui.QColor("#111111"), QtGui.QColor("#111111")) == 1.0


def test_capture_image_uses_deterministic_annotation_renderer(tmp_path):
    _app()
    preview = AnnotationPreview()
    preview.set_values(sample="GaAs")
    frame = np.zeros((48, 64, 3), dtype=np.uint8)
    owner = SimpleNamespace(
        cimg=frame,
        scaled_img=None,
        annotationFrame=preview,
        running=True,
        sample="capture",
        img_number=0,
        activepath=str(tmp_path),
        mainstatus=QtWidgets.QLabel(),
    )

    filename = guifuncs.captureImage(owner)

    saved = list(tmp_path.glob("capture 00 *.png"))
    assert len(saved) == 1
    assert filename == saved[0].name
    with Image.open(saved[0]) as image:
        assert image.width == frame.shape[1]
        assert image.height == frame.shape[0] + preview.render_image(frame.shape[1]).height()
    assert not (tmp_path / "temp_annotation_stitch.png").exists()
    preview.close()
