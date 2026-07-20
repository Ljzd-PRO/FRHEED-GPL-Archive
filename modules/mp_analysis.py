# -*- coding: utf-8 -*-
"""
Process-based analysis loops for LiveData intensity and FFT calculations.
"""

from __future__ import annotations

import time
import queue
from multiprocessing import shared_memory

import numpy as np
from loguru import logger


def _equalize_lengths(a, b):
    min_len = min(len(a), len(b))
    return a[:min_len], b[:min_len]


def _calculate_fft(x, y):
    if x is None or y is None:
        return None, None

    x, y = _equalize_lengths(x, y)
    if len(x) < 2 or len(y) < 2:
        return None, None

    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.size < 2 or y.size < 2:
        return None, None

    numsamples = len(x)
    samplespacing = (x[-1] - x[0]) / max(numsamples - 1, 1)
    if samplespacing <= 0:
        return None, None

    try:
        freq = np.fft.rfftfreq(numsamples, d=samplespacing)
    except Exception:
        logger.opt(exception=True).debug("FFT frequency calculation failed in worker process.")
        return None, None

    y = y - np.mean(y)
    window = np.hanning(numsamples)
    if len(y) != len(window):
        return None, None
    hann = y * window

    fftdata = np.fft.rfft(hann)
    denom = max((np.abs(hann) ** 2).sum(), 1e-12)
    psd = abs(fftdata) ** 2 / denom
    psd = (psd * 2) ** 0.5

    freq, psd = _equalize_lengths(freq, psd)
    return freq, psd


def livedata_loop(
    task_queue,
    result_queue,
    stop_event,
    shm_name,
    frame_shape,
    frame_dtype,
    slots,
    ids_shm_name,
):
    shm = shared_memory.SharedMemory(name=shm_name)
    ids_shm = shared_memory.SharedMemory(name=ids_shm_name)
    dtype = np.dtype(frame_dtype)
    shape = (int(slots),) + tuple(frame_shape)
    frame_buf = np.ndarray(shape, dtype=dtype, buffer=shm.buf)
    slot_ids = np.ndarray((int(slots),), dtype=np.int64, buffer=ids_shm.buf)

    try:
        while not stop_event.is_set():
            try:
                payload = task_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if payload is None:
                break

            if payload.get('type') != 'roi_tasks':
                continue

            slot = payload.get('slot')
            frame_id = payload.get('frame_id')
            tasks = payload.get('tasks', [])
            if slot is None or frame_id is None or not tasks:
                continue
            if slot_ids[int(slot)] != int(frame_id):
                continue

            frame_view = frame_buf[int(slot)]
            if frame_view.ndim == 3:
                frame_view = frame_view[..., 0]

            plot_time = payload.get('plot_time')
            plotstart = payload.get('plotstart')
            if plot_time is not None:
                t = float(plot_time)
            elif plotstart is not None:
                t = time.time() - plotstart
            else:
                t = time.time()

            points = {}
            for task in tasks:
                bounds = task.get('bounds')
                color = task.get('color')
                if bounds is None or color is None:
                    continue

                xmin, ymin, xmax, ymax = bounds
                if xmin >= xmax or ymin >= ymax:
                    continue

                cts = np.sum(frame_view[ymin:ymax, xmin:xmax])
                mode = task.get('mode', 'sum')
                if mode == 'average':
                    value = cts / max(int(task.get('roi_size', 1)), 1)
                else:
                    value = cts
                value += task.get('offset', 0) * int(task.get('plotnum', 0))
                points[color] = float(value)

            if slot_ids[int(slot)] != int(frame_id):
                continue

            if points:
                result = {
                    'frame_id': int(frame_id),
                    't': t,
                    'points': points,
                }
                for key in (
                        'source_frame_id',
                        'camera_frame_id',
                        'timestamp_wall',
                        'timestamp_monotonic',
                        'camera_timestamp_raw',
                        'camera_timestamp_seconds',
                        'camera_type',
                        'camera_serial',
                        'pixel_format',
                        'metadata'):
                    if key in payload:
                        result[key] = payload.get(key)
                result_queue.put(result)
    finally:
        try:
            shm.close()
        except Exception:
            logger.opt(exception=True).debug("Failed to close live data shared memory block.")
        try:
            ids_shm.close()
        except Exception:
            logger.opt(exception=True).debug("Failed to close live data id shared memory block.")


def fft_loop(task_queue, result_queue, stop_event):
    while not stop_event.is_set():
        try:
            payload = task_queue.get(timeout=0.1)
        except queue.Empty:
            continue

        if payload is None:
            break

        job_id = payload.get('job_id')
        items = payload.get('items', [])
        if not items:
            continue

        results = []
        for item in items:
            color = item.get('color')
            x = item.get('time')
            y = item.get('data')
            if color is None or x is None or y is None:
                continue

            freq, psd = _calculate_fft(x, y)
            if freq is None or psd is None:
                continue
            results.append({'color': color, 'freq': freq, 'psd': psd})

        result_queue.put({'job_id': job_id, 'results': results})
