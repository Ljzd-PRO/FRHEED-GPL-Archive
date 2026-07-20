import queue
from types import SimpleNamespace

import numpy as np

from modules import frame_pipeline, guifuncs


class CheckedButton:
    def isChecked(self):
        return True


def test_enqueue_plot_frame_uses_raw_camera_frame_metadata(monkeypatch):
    raw = np.array([[1000, 2000], [3000, 4000]], dtype=np.uint16)
    packet = frame_pipeline.CameraFrame(
        frame_id=9,
        frame=raw,
        timestamp_wall=10.0,
        timestamp_monotonic=101.5,
        camera_frame_id=77,
        camera_timestamp_raw=123456,
        camera_type="HikRobotUSB",
        camera_serial="USB123",
        pixel_format="0x1080001",
        metadata={"gain": 1.5},
    )
    owner = SimpleNamespace(
        plotting=True,
        liveplotButton=CheckedButton(),
        plot_roi_cache_dirty=False,
        plot_roi_cache_shape=(2, 2),
        plot_roi_cache=[
            {
                "color": "#ffffff",
                "bounds": (0, 0, 2, 2),
                "size": 4,
                "plotnum": 0,
            }
        ],
        plot_mode="sum",
        plot_offset=0,
        plot_shm_slots=2,
        plot_task_queue=None,
        plot_frame_counter=0,
        plot_latest_frame_id=-1,
        plotstart_monotonic=100.0,
    )

    def fake_start_plot_process(target, *args, **kwargs):
        target.plot_task_queue = queue.Queue()

    monkeypatch.setattr(guifuncs, "startPlotProcess", fake_start_plot_process)

    try:
        guifuncs.enqueuePlotFrame(owner, packet)

        assert owner.plot_shm_array.dtype == np.uint16
        assert np.array_equal(owner.plot_shm_array[0], raw)
        payload = owner.plot_task_queue.get_nowait()
        assert payload["frame_id"] == 9
        assert payload["source_frame_id"] == 9
        assert payload["camera_frame_id"] == 77
        assert payload["camera_timestamp_raw"] == 123456
        assert payload["camera_type"] == "HikRobotUSB"
        assert payload["camera_serial"] == "USB123"
        assert payload["pixel_format"] == "0x1080001"
        assert payload["metadata"]["gain"] == 1.5
        assert payload["plot_time"] == 1.5
    finally:
        guifuncs.teardownPlotSharedMemory(owner)
