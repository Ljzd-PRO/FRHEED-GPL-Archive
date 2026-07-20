from __future__ import annotations

import csv
import datetime as _dt
import json
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from loguru import logger


SUPPORTED_FORMATS = {"tiff", "npy"}
_SENTINEL = object()
MANIFEST_METADATA_FIELDS = [
    "source_frame_id",
    "camera_frame_id",
    "camera_timestamp_raw",
    "camera_timestamp_seconds",
    "camera_type",
    "camera_serial",
    "camera_model",
    "transport",
    "pixel_format",
    "exposure_us",
    "gain",
    "average_brightness",
    "lost_packet",
    "width",
    "height",
]


def _json_safe(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


@dataclass(frozen=True)
class RawFramePacket:
    frame_index: int
    timestamp_wall: float
    timestamp_monotonic: float
    frame: np.ndarray
    metadata: dict[str, Any]

    @property
    def dtype(self) -> str:
        return str(self.frame.dtype)

    @property
    def shape(self) -> tuple[int, ...]:
        return tuple(int(dim) for dim in self.frame.shape)


class RawSequenceRecorder:
    """Write capture-loop frames to a TIFF/NPY sequence on a background thread."""

    def __init__(
            self,
            output_dir: str | Path,
            *,
            sequence_format: str,
            metadata: dict[str, Any] | None = None,
            queue_size: int = 256,
            queue_policy: str = "block"):
        sequence_format = sequence_format.lower().strip()
        if sequence_format not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported raw sequence format: {sequence_format}")

        self.output_dir = Path(output_dir)
        self.frames_dir = self.output_dir / "frames"
        self.sequence_format = sequence_format
        self.metadata = dict(metadata or {})
        self.queue_size = int(queue_size)
        self.queue_policy = queue_policy
        self._queue: queue.Queue[RawFramePacket | object] = queue.Queue(maxsize=self.queue_size)
        self._thread: threading.Thread | None = None
        self._manifest_file = None
        self._manifest_writer = None
        self._lock = threading.Lock()
        self._accepting = False
        self._started_at_wall = None
        self._stopped_at_wall = None
        self._next_frame_index = 0
        self._frames_written = 0
        self._write_failures = 0
        self._errors: list[str] = []

    @property
    def is_running(self) -> bool:
        return self._accepting

    @property
    def frames_submitted(self) -> int:
        with self._lock:
            return self._next_frame_index

    @property
    def frames_written(self) -> int:
        with self._lock:
            return self._frames_written

    @property
    def write_failures(self) -> int:
        with self._lock:
            return self._write_failures

    def start(self) -> None:
        if self._thread is not None:
            return
        self.output_dir.mkdir(parents=True, exist_ok=False)
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        self._started_at_wall = time.time()
        self._manifest_file = open(
            self.output_dir / "manifest.csv",
            "w",
            newline="",
            encoding="utf-8",
        )
        self._manifest_writer = csv.DictWriter(
            self._manifest_file,
            fieldnames=[
                "frame_index",
                "filename",
                "timestamp_wall",
                "timestamp_monotonic",
                "dtype",
                "shape",
            ] + MANIFEST_METADATA_FIELDS,
        )
        self._manifest_writer.writeheader()
        self._accepting = True
        self._thread = threading.Thread(
            target=self._writer_loop,
            name="FRHEEDRawSequenceWriter",
            daemon=True,
        )
        self._thread.start()
        self._write_summary()

    def submit(
            self,
            frame: Any,
            *,
            timestamp_wall: float | None = None,
            timestamp_monotonic: float | None = None) -> bool:
        frame_metadata: dict[str, Any] = {}
        frame_source = getattr(frame, "frame", frame)
        if hasattr(frame, "analysis_metadata"):
            try:
                frame_metadata = dict(frame.analysis_metadata())
            except Exception:
                logger.opt(exception=True).debug("Failed to read raw frame metadata.")
        elif hasattr(frame, "metadata"):
            try:
                frame_metadata = dict(getattr(frame, "metadata") or {})
            except Exception:
                logger.opt(exception=True).debug("Failed to read raw frame metadata.")

        if timestamp_wall is None:
            timestamp_wall = getattr(frame, "timestamp_wall", None)
        if timestamp_wall is None:
            timestamp_wall = time.time()
        if timestamp_monotonic is None:
            timestamp_monotonic = getattr(frame, "timestamp_monotonic", None)
        if timestamp_monotonic is None:
            timestamp_monotonic = time.perf_counter()

        with self._lock:
            if not self._accepting:
                return False
            frame_index = self._next_frame_index
            self._next_frame_index += 1

        frame_array = np.asarray(frame_source)
        if not frame_array.flags["C_CONTIGUOUS"]:
            frame_array = np.ascontiguousarray(frame_array)

        packet = RawFramePacket(
            frame_index=frame_index,
            timestamp_wall=timestamp_wall,
            timestamp_monotonic=timestamp_monotonic,
            frame=frame_array,
            metadata=frame_metadata,
        )
        while True:
            with self._lock:
                accepting = self._accepting
            if not accepting:
                return False
            try:
                self._queue.put(packet, timeout=0.1)
                return True
            except queue.Full:
                continue

    def stop(self, *, drain: bool = True, timeout: float | None = None) -> dict[str, Any]:
        with self._lock:
            if self._thread is None:
                return self.summary()
            self._accepting = False

        self._put_sentinel()
        if drain:
            self._queue.join()

        self._thread.join(timeout=timeout)
        if self._thread.is_alive():
            logger.warning("Raw sequence writer did not stop within timeout.")
        else:
            self._thread = None

        self._stopped_at_wall = time.time()
        self._close_manifest()
        self._write_summary()
        return self.summary()

    def summary(self) -> dict[str, Any]:
        with self._lock:
            data = {
                "format": self.sequence_format,
                "directory": str(self.output_dir),
                "frames_submitted": self._next_frame_index,
                "frames_written": self._frames_written,
                "write_failures": self._write_failures,
                "queue_size": self.queue_size,
                "queue_policy": self.queue_policy,
                "started_at_wall": self._started_at_wall,
                "stopped_at_wall": self._stopped_at_wall,
                "errors": list(self._errors),
            }
        data.update({key: _json_safe(value) for key, value in self.metadata.items()})
        return data

    def _put_sentinel(self) -> None:
        while True:
            try:
                self._queue.put(_SENTINEL, timeout=0.1)
                return
            except queue.Full:
                continue

    def _writer_loop(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is _SENTINEL:
                    return
                self._write_packet(item)
            finally:
                self._queue.task_done()

    def _write_packet(self, packet: RawFramePacket) -> None:
        filename = self._frame_filename(packet.frame_index)
        path = self.frames_dir / filename
        try:
            if self.sequence_format == "npy":
                np.save(path, packet.frame)
            else:
                ok, encoded = cv2.imencode(".tif", packet.frame)
                if not ok:
                    raise RuntimeError(f"cv2.imencode returned False for {path}")
                encoded.tofile(str(path))
            self._write_manifest_row(packet, Path("frames") / filename)
            with self._lock:
                self._frames_written += 1
        except Exception as exc:
            message = f"Frame {packet.frame_index} write failed: {type(exc).__name__}: {exc}"
            logger.warning(message)
            with self._lock:
                self._write_failures += 1
                self._errors.append(message)

    def _write_manifest_row(self, packet: RawFramePacket, relative_path: Path) -> None:
        if self._manifest_writer is None:
            return
        metadata = dict(self.metadata)
        metadata.update(packet.metadata)
        if "height" not in metadata and packet.frame.ndim >= 1:
            metadata["height"] = int(packet.frame.shape[0])
        if "width" not in metadata and packet.frame.ndim >= 2:
            metadata["width"] = int(packet.frame.shape[1])

        row = {
            "frame_index": packet.frame_index,
            "filename": str(relative_path).replace("\\", "/"),
            "timestamp_wall": f"{packet.timestamp_wall:.9f}",
            "timestamp_monotonic": f"{packet.timestamp_monotonic:.9f}",
            "dtype": packet.dtype,
            "shape": "x".join(str(dim) for dim in packet.shape),
        }
        for key in MANIFEST_METADATA_FIELDS:
            row[key] = _json_safe(metadata.get(key, ""))
        self._manifest_writer.writerow(row)
        self._manifest_file.flush()

    def _frame_filename(self, frame_index: int) -> str:
        extension = "npy" if self.sequence_format == "npy" else "tif"
        return f"frame_{frame_index:06d}.{extension}"

    def _close_manifest(self) -> None:
        if self._manifest_file is None:
            return
        try:
            self._manifest_file.flush()
            self._manifest_file.close()
        finally:
            self._manifest_file = None
            self._manifest_writer = None

    def _write_summary(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        summary = self.summary()
        for key in ("started_at_wall", "stopped_at_wall"):
            if summary.get(key):
                summary[f"{key}_iso"] = _dt.datetime.fromtimestamp(
                    summary[key],
                ).isoformat(timespec="seconds")
        with open(self.output_dir / "summary.json", "w", encoding="utf-8") as file:
            json.dump(summary, file, ensure_ascii=False, indent=2, default=_json_safe)
