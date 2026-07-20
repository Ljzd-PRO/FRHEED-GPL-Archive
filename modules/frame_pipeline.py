from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field, replace
from typing import Any

import cv2
import numpy as np

from .qt_compat import QImage


def _qimage_format(name: str):
    if hasattr(QImage, name):
        return getattr(QImage, name)
    return getattr(QImage.Format, name)


QIMAGE_FORMAT_RGB888 = _qimage_format("Format_RGB888")
QIMAGE_FORMAT_GRAYSCALE8 = _qimage_format("Format_Grayscale8")


@dataclass(frozen=True, init=False)
class CameraFrame:
    frame_id: int
    frame: np.ndarray
    timestamp_wall: float
    timestamp_monotonic: float
    camera_frame_id: int | None
    camera_timestamp_raw: int | None
    camera_timestamp_seconds: float | None
    camera_type: str
    camera_serial: str
    pixel_format: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __init__(
            self,
            frame_id: int,
            frame: np.ndarray,
            timestamp_wall: float | None = None,
            timestamp_monotonic: float | None = None,
            camera_frame_id: int | None = None,
            camera_timestamp_raw: int | None = None,
            camera_timestamp_seconds: float | None = None,
            camera_type: str = "",
            camera_serial: str = "",
            pixel_format: str = "",
            metadata: dict[str, Any] | None = None,
            timestamp: float | None = None):
        if timestamp_wall is None:
            timestamp_wall = timestamp
        if timestamp_wall is None:
            timestamp_wall = time.time()
        if timestamp_monotonic is None:
            timestamp_monotonic = time.perf_counter()

        object.__setattr__(self, "frame_id", int(frame_id))
        object.__setattr__(self, "frame", np.asarray(frame))
        object.__setattr__(self, "timestamp_wall", float(timestamp_wall))
        object.__setattr__(self, "timestamp_monotonic", float(timestamp_monotonic))
        object.__setattr__(self, "camera_frame_id", camera_frame_id)
        object.__setattr__(self, "camera_timestamp_raw", camera_timestamp_raw)
        object.__setattr__(self, "camera_timestamp_seconds", camera_timestamp_seconds)
        object.__setattr__(self, "camera_type", camera_type or "")
        object.__setattr__(self, "camera_serial", camera_serial or "")
        object.__setattr__(self, "pixel_format", pixel_format or "")
        object.__setattr__(self, "metadata", dict(metadata or {}))

    @property
    def timestamp(self) -> float:
        return self.timestamp_wall

    def with_updates(self, **changes) -> "CameraFrame":
        return replace(self, **changes)

    def analysis_metadata(self) -> dict[str, Any]:
        data = dict(self.metadata)
        for key, value in {
            "source_frame_id": self.frame_id,
            "camera_frame_id": self.camera_frame_id,
            "timestamp_wall": self.timestamp_wall,
            "timestamp_monotonic": self.timestamp_monotonic,
            "camera_timestamp_raw": self.camera_timestamp_raw,
            "camera_timestamp_seconds": self.camera_timestamp_seconds,
            "camera_type": self.camera_type,
            "camera_serial": self.camera_serial,
            "pixel_format": self.pixel_format,
        }.items():
            if value is None or value == "":
                data.setdefault(key, value)
            else:
                data[key] = value
        return data


FramePacket = CameraFrame


@dataclass(frozen=True)
class RenderConfig:
    source_shape: tuple[int, int]
    target_size: tuple[int, int]
    cmap: Any
    cmap_name: str
    inverted: bool = False
    background: np.ndarray | None = None
    recording: bool = False
    recsize: tuple[int, int] | None = None
    display_max_fps: float = 0.0
    interpolation: int = cv2.INTER_CUBIC


@dataclass(frozen=True)
class RenderResult:
    frame_id: int
    timestamp: float
    processed_frame: np.ndarray
    scaled_frame: np.ndarray
    qimage: QImage
    cimg: np.ndarray | None
    video_frame: np.ndarray | None
    dropped_count: int
    timing: dict[str, float] = field(default_factory=dict)


class AtomicValue:
    def __init__(self, value=None):
        self._value = value
        self._lock = threading.Lock()

    def get(self):
        with self._lock:
            return self._value

    def set(self, value) -> None:
        with self._lock:
            self._value = value


class LatestFrameBuffer:
    def __init__(self):
        self._condition = threading.Condition()
        self._latest: CameraFrame | None = None
        self._next_frame_id = 0
        self._last_consumed_id = -1
        self._dropped_count = 0
        self._closed = False

    @property
    def dropped_count(self) -> int:
        with self._condition:
            return self._dropped_count

    def publish(self, frame: np.ndarray | CameraFrame, timestamp: float | None = None) -> CameraFrame:
        if isinstance(frame, CameraFrame):
            packet_source = frame
            packet_frame = np.asarray(packet_source.frame)
            timestamp_wall = packet_source.timestamp_wall if timestamp is None else timestamp
        else:
            packet_source = None
            packet_frame = np.asarray(frame)
            timestamp_wall = time.time() if timestamp is None else timestamp
        packet = None
        with self._condition:
            if self._latest is not None and self._latest.frame_id > self._last_consumed_id:
                self._dropped_count += 1
            if packet_source is None:
                packet = CameraFrame(
                    frame_id=self._next_frame_id,
                    frame=packet_frame,
                    timestamp_wall=timestamp_wall,
                )
            else:
                packet = packet_source.with_updates(
                    frame_id=self._next_frame_id,
                    frame=packet_frame,
                    timestamp_wall=timestamp_wall,
                )
            self._latest = packet
            self._next_frame_id += 1
            self._condition.notify_all()
        return packet

    def wait_for_new(
        self,
        last_seen_id: int = -1,
        timeout: float | None = None,
    ) -> tuple[CameraFrame | None, int]:
        with self._condition:
            if self._latest is None or self._latest.frame_id <= last_seen_id:
                self._condition.wait(timeout)
            if self._closed:
                return None, self._dropped_count
            if self._latest is None or self._latest.frame_id <= last_seen_id:
                return None, self._dropped_count
            self._last_consumed_id = self._latest.frame_id
            return self._latest, self._dropped_count

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify_all()


def ensure_grayscale(frame: np.ndarray) -> np.ndarray:
    frame = np.asarray(frame)
    if frame.ndim == 2:
        return frame
    if frame.ndim == 3:
        if frame.shape[2] == 3:
            return cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
        if frame.shape[2] == 4:
            return cv2.cvtColor(frame, cv2.COLOR_RGBA2GRAY)
        return frame[..., 0]
    raise ValueError(f"Unsupported frame shape for rendering: {frame.shape}")


def _contiguous_uint8(frame: np.ndarray) -> np.ndarray:
    if frame.dtype != np.uint8:
        frame = np.clip(frame, 0, 255).astype(np.uint8)
    if not frame.flags["C_CONTIGUOUS"]:
        frame = np.ascontiguousarray(frame)
    return frame


def _gray_qimage(gray: np.ndarray) -> QImage:
    gray = _contiguous_uint8(gray)
    height, width = gray.shape
    return QImage(gray.data, width, height, width, QIMAGE_FORMAT_GRAYSCALE8)


def _rgb_qimage(rgb: np.ndarray) -> QImage:
    rgb = _contiguous_uint8(rgb)
    height, width = rgb.shape[:2]
    return QImage(rgb.data, width, height, 3 * width, QIMAGE_FORMAT_RGB888)


def _colormap_rgb(gray: np.ndarray, cmap) -> np.ndarray:
    return np.require(cmap(gray, bytes=True)[:, :, :-1], "uint8", "C").copy()


def _processed_frame(frame: np.ndarray, config: RenderConfig) -> np.ndarray:
    processed = ensure_grayscale(frame)
    if config.inverted:
        processed = np.invert(processed)
    if config.background is not None:
        background = ensure_grayscale(config.background)
        if background.shape == processed.shape:
            processed = cv2.subtract(processed, background)
    return processed


def _video_frame(processed_frame: np.ndarray, config: RenderConfig) -> np.ndarray | None:
    if not config.recording or config.recsize is None:
        return None
    vidframe = cv2.resize(
        processed_frame,
        dsize=config.recsize,
        interpolation=config.interpolation,
    )
    if config.cmap_name == "gist_gray":
        return cv2.cvtColor(_contiguous_uint8(vidframe), cv2.COLOR_GRAY2BGR)
    cim = _colormap_rgb(vidframe, config.cmap)
    return cim[..., ::-1].copy()


def render_plot_frame(frame: np.ndarray, config: RenderConfig) -> np.ndarray:
    processed = _processed_frame(frame, config)
    target_w, target_h = config.target_size
    scaled = cv2.resize(
        processed,
        dsize=(int(target_w), int(target_h)),
        interpolation=config.interpolation,
    )
    return _contiguous_uint8(scaled)


def render_video_frame(frame: np.ndarray, config: RenderConfig) -> np.ndarray | None:
    return _video_frame(_processed_frame(frame, config), config)


def render_frame(
    packet: FramePacket,
    config: RenderConfig,
    dropped_count: int = 0,
    include_video: bool = True,
) -> RenderResult:
    timing_start = time.perf_counter()
    processed = _processed_frame(packet.frame, config)

    preprocess_done = time.perf_counter()
    target_w, target_h = config.target_size
    scaled = cv2.resize(
        processed,
        dsize=(int(target_w), int(target_h)),
        interpolation=config.interpolation,
    )
    scaled = _contiguous_uint8(scaled)
    resize_done = time.perf_counter()

    if config.cmap_name == "gist_gray":
        cimg = None
        qimage = _gray_qimage(scaled)
    else:
        cimg = _colormap_rgb(scaled, config.cmap)
        qimage = _rgb_qimage(cimg)
    image_done = time.perf_counter()

    video = _video_frame(processed, config) if include_video else None
    video_done = time.perf_counter()

    return RenderResult(
        frame_id=packet.frame_id,
        timestamp=packet.timestamp,
        processed_frame=processed,
        scaled_frame=scaled,
        qimage=qimage,
        cimg=cimg,
        video_frame=video,
        dropped_count=dropped_count,
        timing={
            "preprocess_ms": (preprocess_done - timing_start) * 1000.0,
            "resize_ms": (resize_done - preprocess_done) * 1000.0,
            "qimage_ms": (image_done - resize_done) * 1000.0,
            "video_ms": (video_done - image_done) * 1000.0,
            "total_ms": (video_done - timing_start) * 1000.0,
        },
    )
