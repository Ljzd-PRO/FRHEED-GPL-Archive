import csv
import json

import cv2
import numpy as np

from modules import frame_pipeline
from modules.raw_sequence_recorder import RawSequenceRecorder


def test_npy_raw_sequence_writes_exact_frames_and_metadata(tmp_path):
    frame = np.arange(12, dtype=np.uint16).reshape(3, 4)
    output_dir = tmp_path / "raw-npy"
    recorder = RawSequenceRecorder(
        output_dir,
        sequence_format="npy",
        metadata={"camera_type": "HikRobotUSB", "camera_serial": "ABC123"},
    )

    recorder.start()
    assert recorder.submit(frame, timestamp_wall=1.25, timestamp_monotonic=2.5)
    summary = recorder.stop()

    saved = np.load(output_dir / "frames" / "frame_000000.npy")
    assert np.array_equal(saved, frame)
    assert summary["frames_written"] == 1
    assert summary["write_failures"] == 0
    assert summary["camera_type"] == "HikRobotUSB"
    assert summary["camera_serial"] == "ABC123"

    with open(output_dir / "manifest.csv", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert rows[0]["filename"] == "frames/frame_000000.npy"
    assert rows[0]["dtype"] == "uint16"
    assert rows[0]["shape"] == "3x4"
    assert rows[0]["camera_type"] == "HikRobotUSB"
    assert rows[0]["camera_serial"] == "ABC123"


def test_raw_sequence_manifest_writes_camera_frame_metadata(tmp_path):
    frame = np.arange(4, dtype=np.uint16).reshape(2, 2)
    camera_frame = frame_pipeline.CameraFrame(
        frame_id=7,
        frame=frame,
        timestamp_wall=11.0,
        timestamp_monotonic=22.0,
        camera_frame_id=33,
        camera_timestamp_raw=44,
        camera_type="HikRobotPoE",
        camera_serial="POE123",
        pixel_format="0x1080001",
        metadata={
            "camera_model": "MV-CS",
            "transport": "poe",
            "exposure_us": 5000.0,
            "gain": 1.5,
            "average_brightness": 88,
            "lost_packet": 0,
        },
    )
    output_dir = tmp_path / "raw-camera-frame"
    recorder = RawSequenceRecorder(output_dir, sequence_format="npy")

    recorder.start()
    assert recorder.submit(camera_frame)
    recorder.stop()

    with open(output_dir / "manifest.csv", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    row = rows[0]
    assert row["source_frame_id"] == "7"
    assert row["camera_frame_id"] == "33"
    assert row["camera_timestamp_raw"] == "44"
    assert row["camera_type"] == "HikRobotPoE"
    assert row["camera_serial"] == "POE123"
    assert row["camera_model"] == "MV-CS"
    assert row["transport"] == "poe"
    assert row["pixel_format"] == "0x1080001"
    assert row["exposure_us"] == "5000.0"
    assert row["gain"] == "1.5"
    assert row["average_brightness"] == "88"
    assert row["lost_packet"] == "0"
    assert row["width"] == "2"
    assert row["height"] == "2"


def test_tiff_raw_sequence_writes_readable_tiff(tmp_path):
    frame = np.arange(16, dtype=np.uint8).reshape(4, 4)
    output_dir = tmp_path / "raw-tiff"
    recorder = RawSequenceRecorder(output_dir, sequence_format="tiff")

    recorder.start()
    assert recorder.submit(frame)
    summary = recorder.stop()

    path = output_dir / "frames" / "frame_000000.tif"
    saved = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    assert saved is not None
    assert saved.shape == frame.shape
    assert saved.dtype == frame.dtype
    assert summary["frames_written"] == 1


def test_raw_sequence_stop_drains_queue_and_writes_summary(tmp_path):
    output_dir = tmp_path / "raw-drain"
    recorder = RawSequenceRecorder(output_dir, sequence_format="npy", queue_size=2)

    recorder.start()
    for index in range(5):
        frame = np.full((2, 2), index, dtype=np.uint8)
        assert recorder.submit(frame)
    summary = recorder.stop()

    files = sorted((output_dir / "frames").glob("*.npy"))
    assert len(files) == 5
    assert summary["frames_submitted"] == 5
    assert summary["frames_written"] == 5

    with open(output_dir / "summary.json", encoding="utf-8") as file:
        saved_summary = json.load(file)
    assert saved_summary["frames_written"] == 5
    assert saved_summary["queue_policy"] == "block"
