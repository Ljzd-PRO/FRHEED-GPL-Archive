from types import SimpleNamespace

from modules import guifuncs
from modules.qt_compat import QPoint, QRect


def _owner(source_shape=(1000, 2000), preview_size=(500, 250)):
    return SimpleNamespace(
        frame_source_shape=source_shape,
        frame_render_size=preview_size,
        shapes={},
        plot_roi_cache=[],
        plot_roi_cache_shape=None,
        plot_roi_cache_dirty=True,
    )


def _coords(rect):
    return rect.normalized().getCoords()


def test_roi_source_preview_roundtrip_stays_in_source_coordinates():
    owner = _owner(source_shape=(1000, 2000), preview_size=(500, 250))
    source_rect = QRect(QPoint(200, 100), QPoint(800, 400))

    preview_rect = guifuncs.sourceToPreviewRect(owner, source_rect)
    roundtrip_rect = guifuncs.previewToSourceRect(owner, preview_rect)

    assert _coords(preview_rect) == (50, 25, 200, 100)
    assert _coords(roundtrip_rect) == _coords(source_rect)


def test_refresh_plot_roi_cache_uses_source_rect_after_preview_size_changes():
    owner = _owner(source_shape=(1000, 2000), preview_size=(500, 250))
    owner.shapes = {
        "red": {
            "rect": QRect(QPoint(50, 25), QPoint(200, 100)),
            "source_rect": QRect(QPoint(200, 100), QPoint(800, 400)),
            "top left": None,
            "bottom right": None,
        }
    }

    first = guifuncs.refreshPlotRoiCache(owner, owner.frame_source_shape)
    owner.frame_render_size = (1000, 500)
    second = guifuncs.refreshPlotRoiCache(owner, owner.frame_source_shape)

    assert first[0]["bounds"] == (200, 100, 800, 400)
    assert second[0]["bounds"] == (200, 100, 800, 400)


def test_legacy_preview_rect_is_migrated_to_source_rect():
    owner = _owner(source_shape=(1000, 2000), preview_size=(500, 250))
    owner.shapes = {
        "red": {
            "rect": QRect(QPoint(50, 25), QPoint(200, 100)),
            "source_rect": None,
            "top left": None,
            "bottom right": None,
        }
    }

    rois = guifuncs.refreshPlotRoiCache(owner, owner.frame_source_shape)

    assert rois[0]["bounds"] == (200, 100, 800, 400)
    assert _coords(owner.shapes["red"]["source_rect"]) == (200, 100, 800, 400)
