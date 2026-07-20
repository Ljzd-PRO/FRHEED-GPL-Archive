import numpy as np

from modules import frame_pipeline


class RaisingGrayCmap:
    name = "gist_gray"

    def __call__(self, *args, **kwargs):
        raise AssertionError("gist_gray fast path should not call colormap")


class FakeColorCmap:
    name = "hot"

    def __init__(self):
        self.calls = 0

    def __call__(self, gray, bytes=True):
        self.calls += 1
        alpha = np.full(gray.shape, 255, dtype=np.uint8)
        return np.dstack([gray, gray, gray, alpha])


def _packet(frame_id=0, frame=None):
    if frame is None:
        frame = np.arange(16, dtype=np.uint8).reshape(4, 4)
    return frame_pipeline.FramePacket(frame_id=frame_id, frame=frame, timestamp=1.0)


def test_latest_frame_buffer_keeps_latest_and_counts_drops():
    buffer = frame_pipeline.LatestFrameBuffer()

    buffer.publish(np.zeros((2, 2), dtype=np.uint8))
    buffer.publish(np.ones((2, 2), dtype=np.uint8))
    packet, dropped = buffer.wait_for_new(-1, timeout=0)

    assert packet.frame_id == 1
    assert dropped == 1

    buffer.publish(np.full((2, 2), 2, dtype=np.uint8))
    packet, dropped = buffer.wait_for_new(1, timeout=0)

    assert packet.frame_id == 2
    assert dropped == 1


def test_latest_frame_buffer_preserves_camera_frame_metadata():
    buffer = frame_pipeline.LatestFrameBuffer()
    source = frame_pipeline.CameraFrame(
        frame_id=-1,
        frame=np.zeros((2, 2), dtype=np.uint16),
        timestamp_wall=10.0,
        timestamp_monotonic=20.0,
        camera_frame_id=123,
        camera_timestamp_raw=456,
        camera_type="HikRobotUSB",
        camera_serial="ABC123",
        pixel_format="0x1080001",
        metadata={"gain": 2.5},
    )

    packet = buffer.publish(source)

    assert packet.frame_id == 0
    assert packet.timestamp == 10.0
    assert packet.timestamp_monotonic == 20.0
    assert packet.camera_frame_id == 123
    assert packet.camera_timestamp_raw == 456
    assert packet.camera_type == "HikRobotUSB"
    assert packet.camera_serial == "ABC123"
    assert packet.pixel_format == "0x1080001"
    assert packet.metadata["gain"] == 2.5


def test_gist_gray_render_does_not_call_colormap():
    config = frame_pipeline.RenderConfig(
        source_shape=(4, 4),
        target_size=(4, 4),
        cmap=RaisingGrayCmap(),
        cmap_name="gist_gray",
    )

    result = frame_pipeline.render_frame(_packet(), config)

    assert result.cimg is None
    assert result.scaled_frame.shape == (4, 4)
    assert result.qimage.width() == 4
    assert result.qimage.height() == 4


def test_color_colormap_render_outputs_rgb_cimg():
    cmap = FakeColorCmap()
    config = frame_pipeline.RenderConfig(
        source_shape=(4, 4),
        target_size=(2, 2),
        cmap=cmap,
        cmap_name="hot",
    )

    result = frame_pipeline.render_frame(_packet(), config)

    assert cmap.calls == 1
    assert result.cimg.shape == (2, 2, 3)
    assert result.qimage.width() == 2
    assert result.qimage.height() == 2


def test_gray_recording_frame_is_bgr():
    config = frame_pipeline.RenderConfig(
        source_shape=(4, 4),
        target_size=(4, 4),
        cmap=RaisingGrayCmap(),
        cmap_name="gist_gray",
        recording=True,
        recsize=(2, 2),
    )

    result = frame_pipeline.render_frame(_packet(), config)

    assert result.video_frame.shape == (2, 2, 3)
    assert result.video_frame.dtype == np.uint8


def test_render_frame_can_skip_video_generation():
    config = frame_pipeline.RenderConfig(
        source_shape=(4, 4),
        target_size=(4, 4),
        cmap=RaisingGrayCmap(),
        cmap_name="gist_gray",
        recording=True,
        recsize=(2, 2),
    )

    result = frame_pipeline.render_frame(_packet(), config, include_video=False)

    assert result.video_frame is None


def test_capture_side_plot_and_video_rendering_share_processing():
    frame = np.arange(16, dtype=np.uint8).reshape(4, 4)
    config = frame_pipeline.RenderConfig(
        source_shape=(4, 4),
        target_size=(2, 2),
        cmap=RaisingGrayCmap(),
        cmap_name="gist_gray",
        inverted=True,
        recording=True,
        recsize=(2, 2),
    )

    plot_frame = frame_pipeline.render_plot_frame(frame, config)
    video_frame = frame_pipeline.render_video_frame(frame, config)

    assert plot_frame.shape == (2, 2)
    assert video_frame.shape == (2, 2, 3)
    assert np.array_equal(video_frame[..., 0], plot_frame)
    assert np.array_equal(video_frame[..., 1], plot_frame)
    assert np.array_equal(video_frame[..., 2], plot_frame)
