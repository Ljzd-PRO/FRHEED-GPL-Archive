import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtCore, QtGui, QtTest, QtWidgets

from modules.ui.camera_viewport import CameraViewport, RoiOverlay

_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


def test_camera_viewport_source_mapping_survives_letterboxing():
    _app()
    viewport = CameraViewport()
    viewport.resize(1000, 800)
    viewport.set_source_shape((500, 1000))
    source = QtCore.QRectF(100, 50, 300, 200)

    view = viewport.source_to_view(source)
    restored = viewport.view_to_source(view)

    assert view.top() == 200
    assert abs(restored.left() - source.left()) < 0.01
    assert abs(restored.top() - source.top()) < 0.01
    assert abs(restored.width() - source.width()) < 0.01
    assert abs(restored.height() - source.height()) < 0.01
    viewport.close()


def test_camera_viewport_emits_source_roi_from_mouse_drag():
    _app()
    viewport = CameraViewport()
    viewport.resize(400, 200)
    viewport.set_source_shape((100, 200))
    viewport.set_rois({
        "red": RoiOverlay("red", (228, 88, 101), None, active=True),
    })
    viewport.show()
    spy = QtTest.QSignalSpy(viewport.roiCreated)
    content = viewport.content_rect()
    start = QtCore.QPoint(int(content.left() + 40), int(content.top() + 20))
    end = QtCore.QPoint(int(content.left() + 240), int(content.top() + 120))

    QtTest.QTest.mousePress(
        viewport,
        QtCore.Qt.MouseButton.LeftButton,
        pos=start,
    )
    QtTest.QTest.mouseMove(viewport, end)
    QtTest.QTest.mouseRelease(
        viewport,
        QtCore.Qt.MouseButton.LeftButton,
        pos=end,
    )

    assert len(spy) == 1
    roi_id, rect = spy[0]
    assert roi_id == "red"
    assert rect == QtCore.QRectF(20, 10, 100, 50)
    viewport.close()


def test_camera_viewport_keeps_latest_qimage_without_pixmap_conversion():
    _app()
    viewport = CameraViewport()
    image = QtGui.QImage(64, 32, QtGui.QImage.Format.Format_Grayscale8)
    image.fill(120)
    viewport.set_frame(image, source_shape=(32, 64), frame_id=7)
    assert viewport._frame_id == 7
    assert viewport._image.cacheKey() == image.cacheKey()
    viewport.close()


def test_camera_viewport_cursor_exposes_draw_and_move_modes():
    _app()
    viewport = CameraViewport()
    viewport.resize(400, 200)
    viewport.set_source_shape((100, 200))
    viewport.show()
    center = QtCore.QPoint(200, 100)

    QtTest.QTest.mouseMove(viewport, center)
    assert viewport.cursor().shape() == QtCore.Qt.CursorShape.CrossCursor

    viewport.set_rois({
        "red": RoiOverlay("red", (228, 88, 101), QtCore.QRectF(50, 25, 100, 50), True),
    })
    viewport.set_roi_mode("move")
    QtTest.QTest.mouseMove(viewport, QtCore.QPoint(20, 20))
    QtTest.QTest.mouseMove(viewport, center)
    assert viewport.cursor().shape() == QtCore.Qt.CursorShape.SizeAllCursor
    viewport.close()


def test_camera_viewport_blocks_new_roi_while_editing_is_locked():
    _app()
    viewport = CameraViewport()
    viewport.resize(400, 200)
    viewport.set_source_shape((100, 200))
    viewport.set_rois({
        "red": RoiOverlay("red", (228, 88, 101), None, active=True),
    })
    viewport.set_roi_edit_locked(True)
    viewport.show()
    blocked = QtTest.QSignalSpy(viewport.roiEditBlocked)
    created = QtTest.QSignalSpy(viewport.roiCreated)

    QtTest.QTest.mousePress(
        viewport,
        QtCore.Qt.MouseButton.LeftButton,
        pos=QtCore.QPoint(80, 50),
    )
    QtTest.QTest.mouseMove(viewport, QtCore.QPoint(240, 130))
    QtTest.QTest.mouseRelease(
        viewport,
        QtCore.Qt.MouseButton.LeftButton,
        pos=QtCore.QPoint(240, 130),
    )

    assert len(blocked) == 1
    assert blocked[0][0] == "draw"
    assert len(created) == 0
    assert viewport._draft_rect is None
    viewport.close()


def test_camera_viewport_blocks_move_resize_and_delete_while_locked():
    _app()
    viewport = CameraViewport()
    viewport.resize(400, 200)
    viewport.set_source_shape((100, 200))
    viewport.set_rois({
        "red": RoiOverlay(
            "red",
            (228, 88, 101),
            QtCore.QRectF(50, 25, 100, 50),
            active=True,
        ),
    })
    viewport.set_roi_mode("move")
    viewport.set_roi_edit_locked(True)
    viewport.show()
    blocked = QtTest.QSignalSpy(viewport.roiEditBlocked)
    changed = QtTest.QSignalSpy(viewport.roiChanged)
    deleted = QtTest.QSignalSpy(viewport.roiDeleteRequested)

    QtTest.QTest.mouseClick(
        viewport,
        QtCore.Qt.MouseButton.LeftButton,
        pos=QtCore.QPoint(200, 100),
    )
    QtTest.QTest.mouseClick(
        viewport,
        QtCore.Qt.MouseButton.RightButton,
        pos=QtCore.QPoint(100, 100),
    )
    QtTest.QTest.keyClick(viewport, QtCore.Qt.Key.Key_Delete)

    assert [entry[0] for entry in blocked] == ["move", "resize", "delete"]
    assert len(changed) == 0
    assert len(deleted) == 0
    viewport.close()


def test_camera_viewport_zoom_keeps_source_anchor_and_disables_auto_scale():
    _app()
    viewport = CameraViewport()
    viewport.resize(800, 600)
    viewport.set_source_shape((400, 800))
    anchor = QtCore.QPointF(600, 300)
    source_before = viewport.view_to_source(anchor)
    auto_changed = QtTest.QSignalSpy(viewport.autoScaleChanged)

    assert viewport.zoom_at(anchor, 1.15)

    source_after = viewport.view_to_source(anchor)
    assert not viewport.is_auto_scale()
    assert auto_changed[-1][0] is False
    assert abs(source_after.x() - source_before.x()) < 0.01
    assert abs(source_after.y() - source_before.y()) < 0.01
    viewport.close()


def test_camera_viewport_wheel_event_uses_pointer_zoom():
    app = _app()
    viewport = CameraViewport()
    viewport.resize(800, 600)
    viewport.set_source_shape((400, 800))
    viewport.show()
    anchor = QtCore.QPointF(600, 300)
    source_before = viewport.view_to_source(anchor)
    event = QtGui.QWheelEvent(
        anchor,
        QtCore.QPointF(viewport.mapToGlobal(anchor.toPoint())),
        QtCore.QPoint(0, 0),
        QtCore.QPoint(0, 120),
        QtCore.Qt.MouseButton.NoButton,
        QtCore.Qt.KeyboardModifier.NoModifier,
        QtCore.Qt.ScrollPhase.ScrollUpdate,
        False,
    )

    app.sendEvent(viewport, event)

    source_after = viewport.view_to_source(anchor)
    assert event.isAccepted()
    assert not viewport.is_auto_scale()
    assert abs(source_after.x() - source_before.x()) < 0.01
    assert abs(source_after.y() - source_before.y()) < 0.01
    viewport.close()


def test_camera_viewport_auto_scale_resets_manual_transform():
    _app()
    viewport = CameraViewport()
    viewport.resize(800, 600)
    viewport.set_source_shape((400, 800))
    viewport.zoom_at(QtCore.QPointF(400, 300), 2.0)
    viewport.pan_by(QtCore.QPointF(-80, 0))

    viewport.set_auto_scale(True)

    assert viewport.is_auto_scale()
    assert viewport.content_rect() == QtCore.QRectF(0, 100, 800, 400)
    viewport.close()


def test_camera_viewport_pan_mode_moves_image_without_creating_roi():
    _app()
    viewport = CameraViewport()
    viewport.resize(400, 200)
    viewport.set_source_shape((100, 200))
    viewport.set_rois({
        "red": RoiOverlay("red", (228, 88, 101), None, active=True),
    })
    viewport.zoom_at(QtCore.QPointF(200, 100), 2.0)
    viewport.set_interaction_mode("pan")
    viewport.show()
    created = QtTest.QSignalSpy(viewport.roiCreated)
    before = viewport.content_rect()

    QtTest.QTest.mousePress(
        viewport, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(200, 100)
    )
    QtTest.QTest.mouseMove(viewport, QtCore.QPoint(150, 100))
    QtTest.QTest.mouseRelease(
        viewport, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(150, 100)
    )

    assert viewport.content_rect().left() < before.left()
    assert len(created) == 0
    assert viewport.cursor().shape() == QtCore.Qt.CursorShape.OpenHandCursor
    viewport.close()


def test_camera_viewport_pan_click_keeps_auto_scale_until_dragged():
    _app()
    viewport = CameraViewport()
    viewport.resize(400, 200)
    viewport.set_source_shape((100, 200))
    viewport.set_interaction_mode("pan")
    viewport.show()

    QtTest.QTest.mouseClick(
        viewport, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(200, 100)
    )

    assert viewport.is_auto_scale()
    viewport.close()


def test_camera_viewport_render_target_never_exceeds_source_resolution():
    _app()
    viewport = CameraViewport()
    viewport.resize(800, 600)
    viewport.set_source_shape((1080, 1920))
    viewport.zoom_at(viewport.content_rect().center(), 1000.0)

    assert viewport.view_scale() <= viewport.MAX_VIEW_SCALE
    assert viewport.render_target_size() == (1920, 1080)
    viewport.close()


def test_camera_viewport_manual_resize_preserves_source_center():
    app = _app()
    viewport = CameraViewport()
    viewport.resize(800, 600)
    viewport.set_source_shape((400, 800))
    viewport.zoom_at(QtCore.QPointF(520, 300), 2.0)
    viewport.show()
    before = viewport.view_to_source(QtCore.QPointF(400, 300))

    viewport.resize(1000, 700)
    app.processEvents()

    after = viewport.view_to_source(QtCore.QPointF(500, 350))
    assert abs(after.x() - before.x()) < 0.01
    assert abs(after.y() - before.y()) < 0.01
    viewport.close()
