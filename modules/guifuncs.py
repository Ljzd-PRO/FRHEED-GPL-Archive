# -*- coding: utf-8 -*-
'''
FRHEED

This is a real-time RHEED (Reflection High Energy Electron Diffraction)
analysis program designed for use with USB or FLIR GigE cameras.

Author: Elliot Young
        elliot.young1996@gmail.com
        
    Formerly:
        Materials Department
        University of California, Santa Barbara
        Chris Palmstrøm Research Group
        ecyoung@ucsb.edu

Originally created October 2018.

Github: https://github.com/ecyoung3/FRHEED

'''

import sys
import os
import io
import configparser
import numpy as np
from numpy.linalg import norm
import queue
import time
import datetime
from pathlib import Path
import cv2
import multiprocessing as mp
from multiprocessing import shared_memory
os.environ.setdefault('QT_DRIVER', 'PyQt6')
from PIL import Image
from . import fastplot_compat as pg
from scipy import signal
from loguru import logger
from qfluentwidgets import FluentIcon, InfoBar, InfoBarPosition

from . import (
    cameras,
    utils,
    addtab,
    i18n,
    mpl_compat,
    mp_analysis,
    hikrobot_compat,
    frame_pipeline,
    raw_sequence_recorder,
)
from .qt_compat import (
    QApplication,
    QColor,
    QCursor,
    QDialog,
    QEventLoop,
    QIcon,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QPoint,
    QRect,
    QSize,
    QSizePolicy,
    QPushButton,
    QTimer,
    Qt,
    QtCore,
    QtGui,
    QtWidgets,
    QVBoxLayout,
    pyqtSlot,
)
from .ui.scientific_icons import ScientificIcon, scientific_icon
from .ui.system_notifications import NotificationResult

# =============================================================================
# THREADED FUNCTIONS
# =============================================================================

def isQtDeletedError(error):
    return isinstance(error, RuntimeError) and 'wrapped C/C++ object' in str(error)

def safeQtCall(callback, *args, **kwargs):
    try:
        callback(*args, **kwargs)
        return True
    except RuntimeError as error:
        if isQtDeletedError(error):
            logger.info("Qt object deleted during safeQtCall.")
            return False
        logger.exception("Qt call failed in safeQtCall.")
        raise

def safeSignalEmit(signal, *args):
    return safeQtCall(signal.emit, *args)


def formatPlotMetric(value, unit, decimals=2):
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return f'-- {unit}'
    if not np.isfinite(numeric):
        return f'-- {unit}'

    decimals = max(0, int(decimals))
    magnitude = abs(numeric)
    fixed_resolution = 10.0 ** (-decimals)
    if magnitude >= 1e6 or (0 < magnitude < fixed_resolution):
        significant_digits = max(3, min(6, decimals + 1))
        text = f'{numeric:.{significant_digits}g}'
    else:
        text = f'{numeric:.{decimals}f}'
    return f'{text} {unit}'


def _display_max_fps(self):
    try:
        value = float(self.config['Default'].get('display_max_fps', 0))
    except Exception:
        value = 0.0
    return max(value, 0.0)


def _fps_sample_size(self):
    try:
        return max(1, int(getattr(self, 'fps_sample_size', 30)))
    except Exception:
        return 30


def _format_fps_value(value):
    try:
        fps = float(value)
    except (TypeError, ValueError):
        return None
    if fps <= 0:
        return None
    return f'{fps:.2f}'


def updateStatusFpsText(self):
    parts = []

    capture_fps = _format_fps_value(getattr(self, 'capturefps', None))
    if capture_fps is not None:
        parts.append(i18n.tr('Capture FPS: {value}', value=capture_fps))

    display_fps = _format_fps_value(getattr(self, 'displayfps', None))
    if display_fps is not None:
        parts.append(i18n.tr('Display FPS: {value}', value=display_fps))

    if getattr(self, 'plotting', False):
        data_fps = _format_fps_value(getattr(self, 'analysisfps', None))
        if data_fps is not None:
            parts.append(i18n.tr('Data FPS: {value}', value=data_fps))

    if getattr(self, 'recording', False):
        video_fps = _format_fps_value(getattr(self, 'recordfps', None))
        if video_fps is None:
            video_fps = _format_fps_value(getattr(self, 'video_writer_fps', None))
        if video_fps is not None:
            parts.append(i18n.tr('Video FPS: {value}', value=video_fps))

    try:
        self.fpsstatus.setText(' | '.join(parts) if parts else 'FPS: ')
    except Exception:
        pass


def resetStatusFps(self, *, reset_analysis=True, reset_video=True):
    reset_display = reset_analysis and reset_video
    if reset_display:
        self.capture_fps_count = 0
        self.capture_fps_start = None
        self.capturefps = None
        self.display_fps_count = 0
        self.display_fps_start = None
        self.displayfps = None
    if reset_analysis:
        self.plot_fps_count = 0
        self.plot_fps_start = None
        self.analysisfps = None
    if reset_video:
        self.video_fps_count = 0
        self.video_fps_start = None
        self.recordfps = None
    if reset_analysis and reset_video:
        self.realfps = None
    updateStatusFpsText(self)


def _update_sampled_fps(
        self,
        *,
        count_attr,
        start_attr,
        fps_attr,
        status_prefix,
        update_status=True):
    now = time.time()
    count = int(getattr(self, count_attr, 0) or 0)
    start = getattr(self, start_attr, None)
    if start is None:
        start = now
        count = 0

    count += 1
    sample_size = _fps_sample_size(self)
    fps = getattr(self, fps_attr, None)
    if count >= sample_size:
        elapsed = now - start
        if elapsed > 0:
            fps = count / elapsed
            setattr(self, fps_attr, fps)
            self.realfps = fps
            if update_status:
                updateStatusFpsText(self)
        start = now
        count = 0

    setattr(self, count_attr, count)
    setattr(self, start_attr, start)
    return fps


def noteCaptureFps(self, fps):
    try:
        fps = float(fps)
    except (TypeError, ValueError):
        return
    if fps <= 0:
        return
    self.capturefps = fps
    updateStatusFpsText(self)


def noteDisplayFrame(self):
    return _update_sampled_fps(
        self,
        count_attr='display_fps_count',
        start_attr='display_fps_start',
        fps_attr='displayfps',
        status_prefix='Display FPS',
        update_status=True,
    )


def notePlotDataFrame(self):
    return _update_sampled_fps(
        self,
        count_attr='plot_fps_count',
        start_attr='plot_fps_start',
        fps_attr='analysisfps',
        status_prefix='Data FPS',
        update_status=True,
    )


def noteVideoFrameWritten(self):
    return _update_sampled_fps(
        self,
        count_attr='video_fps_count',
        start_attr='video_fps_start',
        fps_attr='recordfps',
        status_prefix='Video FPS',
        update_status=True,
    )


def chooseVideoWriterFps(self):
    for attr_name in ('capturefps', 'analysisfps', 'displayfps'):
        try:
            fps = float(getattr(self, attr_name, 0) or 0)
        except (TypeError, ValueError):
            continue
        if fps > 0:
            return max(1, int(round(fps)))

    return 30


def videoWriterProfiles():
    """Return portable writer candidates in preferred quality order."""
    definitions = (
        ('.mp4', 'mp4v', 'CAP_FFMPEG'),
        ('.mp4', 'avc1', 'CAP_FFMPEG'),
        ('.mp4', 'mp4v', 'CAP_ANY'),
        ('.mp4', 'avc1', 'CAP_ANY'),
        ('.avi', 'MJPG', 'CAP_FFMPEG'),
        ('.avi', 'MJPG', 'CAP_OPENCV_MJPEG'),
        ('.avi', 'MJPG', 'CAP_ANY'),
    )
    profiles = []
    seen = set()
    for extension, codec, backend_name in definitions:
        backend = getattr(cv2, backend_name, None)
        if backend is None:
            continue
        key = (extension, codec, int(backend))
        if key in seen:
            continue
        seen.add(key)
        profiles.append((extension, codec, int(backend)))
    return profiles


def _availableVideoPath(directory, stem, extension):
    candidate = directory / f'{stem}{extension}'
    index = 1
    while candidate.exists():
        candidate = directory / f'{stem}-{index}{extension}'
        index += 1
    return candidate


def createVideoWriter(directory, stem, fps, frame_size):
    """Open the first supported OpenCV video writer and return its details."""
    output_dir = Path(directory).expanduser()
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        logger.exception('Could not prepare video output directory {}.', output_dir)
        return None, None, None, None

    paths = {}
    attempts = []
    for extension, codec, backend in videoWriterProfiles():
        filepath = paths.setdefault(
            extension,
            _availableVideoPath(output_dir, stem, extension),
        )
        writer = None
        try:
            writer = cv2.VideoWriter(
                str(filepath),
                backend,
                cv2.VideoWriter_fourcc(*codec),
                float(fps),
                tuple(int(value) for value in frame_size),
                True,
            )
            opened = bool(writer.isOpened())
        except Exception as error:
            opened = False
            attempts.append(f'{codec}/{backend}: {type(error).__name__}: {error}')
        else:
            attempts.append(f'{codec}/{backend}: {"opened" if opened else "unavailable"}')

        if opened:
            try:
                backend_name = writer.getBackendName()
            except Exception:
                backend_name = str(backend)
            logger.info(
                'Video writer opened with codec {} and backend {} at {}.',
                codec,
                backend_name,
                filepath,
            )
            return writer, str(filepath), codec, backend_name

        if writer is not None:
            try:
                writer.release()
            except Exception:
                logger.debug('Failed to release unavailable video writer candidate.')
        try:
            if filepath.exists() and filepath.stat().st_size == 0:
                filepath.unlink()
        except OSError:
            logger.debug('Could not remove failed video writer artifact {}.', filepath)

    logger.error(
        'No supported video writer could be opened in {}. Attempts: {}',
        output_dir,
        '; '.join(attempts),
    )
    return None, None, None, None


def currentCameraSerial(self):
    try:
        device = getattr(getattr(self, 'cam', None), 'frheed_device', None)
        serial = getattr(device, 'serial', '') if device is not None else ''
        if serial:
            return str(serial)
        if getattr(self, 'camtype', '') == 'Basler' and getattr(self, 'cam', None) is not None:
            return str(self.cam.GetDeviceInfo().GetSerialNumber())
    except Exception:
        logger.debug("Failed to read camera serial for raw sequence metadata.")
    return ''


def updateRawSequenceActions(self):
    recording = bool(getattr(self, 'raw_recording', False))
    for name in ('menuStartTiffRawSequence', 'menuStartNpyRawSequence'):
        action = getattr(self, name, None)
        if action is not None:
            action.setEnabled(not recording)
    stop_action = getattr(self, 'menuStopRawSequence', None)
    if stop_action is not None:
        stop_action.setEnabled(recording)


def _raw_sequence_metadata(self, sequence_format):
    return {
        "format": sequence_format,
        "camera_type": getattr(self, 'camtype', '') or '',
        "camera_serial": currentCameraSerial(self),
        "basepath": getattr(self, 'basepath', '') or '',
        "activepath": getattr(self, 'activepath', '') or '',
        "user": getattr(self, 'user', '') or '',
        "sample": getattr(self, 'sample', '') or '',
    }


def _next_raw_sequence_dir(self, sequence_format):
    num = str(getattr(self, 'raw_sequence_number', 0)).zfill(2)
    timestamp = time.strftime("%Y-%m-%d %I_%M_%S %p")
    sample = getattr(self, 'sample', '') or 'FRHEED'
    dirname = f'{sample} raw {sequence_format.lower()} {num} {timestamp}'
    return os.path.join(getattr(self, 'activepath', ''), dirname)


def recordRawSequence(self, sequence_format):
    if getattr(self, 'raw_recording', False):
        i18n.set_text(self.mainstatus, 'Raw sequence recording is already running.')
        return
    if not getattr(self, 'running', False) or displayImageForCapture(self) is None:
        i18n.set_text(self.mainstatus, 'Raw sequence recording requires a live camera frame.')
        logger.info('Raw sequence recording requested before a live frame was available.')
        return

    sequence_format = sequence_format.lower().strip()
    try:
        os.makedirs(getattr(self, 'activepath', ''), exist_ok=True)
        output_dir = _next_raw_sequence_dir(self, sequence_format)
        recorder = raw_sequence_recorder.RawSequenceRecorder(
            output_dir,
            sequence_format=sequence_format,
            metadata=_raw_sequence_metadata(self, sequence_format),
            queue_size=int(getattr(self, 'raw_sequence_queue_size', 256)),
            queue_policy='block',
        )
        recorder.start()
    except Exception as exc:
        logger.exception('Failed to start raw sequence recording.')
        i18n.set_text(
            self.mainstatus,
            'Failed to start raw {format} sequence.',
            format=sequence_format.upper(),
        )
        QtWidgets.QMessageBox.warning(
            self,
            i18n.tr('Raw Sequence Recording'),
            i18n.tr(
                'Failed to start raw {format} sequence:\n{error_type}: {error}',
                format=sequence_format.upper(),
                error_type=type(exc).__name__,
                error=exc,
            ),
        )
        return

    self.raw_recorder = recorder
    self.raw_recording = True
    self.raw_sequence_name = os.path.basename(output_dir)
    updateRawSequenceActions(self)
    i18n.set_text(
        self.mainstatus,
        'Recording raw {format} sequence to {name}',
        format=sequence_format.upper(),
        name=self.raw_sequence_name,
    )
    logger.success('Raw {} sequence recording started: {}', sequence_format.upper(), output_dir)


def stopRawSequence(self, quiet=False):
    recorder = getattr(self, 'raw_recorder', None)
    if recorder is None:
        if not quiet:
            i18n.set_text(self.mainstatus, 'No raw sequence recording is active.')
        updateRawSequenceActions(self)
        return None

    self.raw_recording = False
    self.raw_recorder = None
    try:
        summary = recorder.stop(drain=True, timeout=30.0)
    except Exception:
        logger.exception('Failed to stop raw sequence recording.')
        summary = None
    self.raw_sequence_number = getattr(self, 'raw_sequence_number', 0) + 1
    updateRawSequenceActions(self)

    if summary:
        if not quiet:
            i18n.set_text(
                self.mainstatus,
                'Raw sequence saved: {frames} frames ({format})',
                frames=summary.get('frames_written', 0),
                format=summary.get('format', '').upper(),
            )
        logger.success(
            'Raw sequence recording stopped: {} frames written to {}.',
            summary.get('frames_written', 0),
            summary.get('directory', ''),
        )
    elif not quiet:
        i18n.set_text(self.mainstatus, 'Raw sequence recording stopped with errors.')
    return summary


def _fallback_render_config(self, frame):
    gray = frame_pipeline.ensure_grayscale(frame)
    height, width = gray.shape
    scale = min(1.0, 960.0 / max(width, 1), 540.0 / max(height, 1))
    target_w = max(320, int(width * scale))
    target_h = max(240, int(height * scale))
    return frame_pipeline.RenderConfig(
        source_shape=(height, width),
        target_size=(target_w, target_h),
        cmap=getattr(self, 'cmap', mpl_compat.get_cmap('gist_gray')),
        cmap_name=getattr(getattr(self, 'cmap', None), 'name', 'gist_gray'),
        inverted=bool(getattr(self, 'inverted', False)),
        background=getattr(self, 'background', None) if getattr(self, 'backgroundset', False) else None,
        recording=False,
        recsize=None,
        display_max_fps=_display_max_fps(self),
    )


def startFramePipeline(self):
    old_buffer = getattr(self, 'frame_buffer', None)
    if old_buffer is not None:
        old_buffer.close()
    self.frame_buffer = frame_pipeline.LatestFrameBuffer()
    self.frame_render_config = frame_pipeline.AtomicValue()
    self.frame_source_shape = None
    self.frame_simulation_enabled = False
    self.frame_render_size = None
    self.frame_workers = []
    self.frame_pipeline_token = object()
    resetStatusFps(self)
    updateFrameRenderConfig(self)

    timer = getattr(self, 'frame_config_timer', None)
    if timer is None:
        timer = QTimer()
        timer.setInterval(33)
        self.frame_config_timer = timer
    try:
        timer.timeout.disconnect()
    except TypeError:
        pass
    timer.timeout.connect(lambda: updateFrameRenderConfig(self))
    if not timer.isActive():
        timer.start()
    return self.frame_pipeline_token


def stopFramePipeline(self):
    buffer = getattr(self, 'frame_buffer', None)
    if buffer is not None:
        buffer.close()
    timer = getattr(self, 'frame_config_timer', None)
    if timer is not None and timer.isActive():
        timer.stop()
    self.frame_pipeline_token = None


def positionStreamToggleButton(self):
    button = getattr(self, 'streamToggleButton', None)
    viewport = getattr(self, 'cameraViewport', None)
    if viewport is not None:
        viewport.position_overlay_button()
        return
    frame = getattr(self, 'parentFrame', None)
    if button is None or frame is None:
        return
    margin = 8
    button.adjustSize()
    width = max(118, button.width())
    height = max(30, button.height())
    button.setFixedSize(width, height)
    x = margin
    y = max(margin, int(frame.height()) - height - margin)
    button.move(x, y)
    button.raise_()


def updateStreamToggleButton(self):
    button = getattr(self, 'streamToggleButton', None)
    if button is None:
        return
    paused = bool(getattr(self, 'camera_stream_paused', False))
    if paused:
        i18n.set_text(button, 'Resume')
        if hasattr(button, 'setIcon'):
            button.setIcon(FluentIcon.PLAY.icon())
        i18n.set_tooltip(button, 'Reconnect the selected camera and resume live preview.')
    else:
        i18n.set_text(button, 'Pause')
        if hasattr(button, 'setIcon'):
            button.setIcon(FluentIcon.PAUSE.icon())
        i18n.set_tooltip(button, 'Stop the live stream and release the current camera for other software.')
    positionStreamToggleButton(self)


def _set_status_text(self, text):
    text = i18n.tr(text)
    status = getattr(self, 'camerastatus', None)
    if status is not None:
        status.setText(text)
    mainstatus = getattr(self, 'mainstatus', None)
    if mainstatus is not None:
        mainstatus.setText(text)


def _disconnectCameraForStreamPause(self, camtype, cam):
    normalized = cameras.normalize_camera_type(camtype)
    if cam is None:
        return
    if normalized == 'Basler':
        cameras.Basler().disconnect(cam)
    elif normalized == 'HikRobotPoE':
        cameras.HikRobot().disconnect(cam)
    elif normalized == 'HikRobotUSB':
        cameras.HikRobotUSB().disconnect(cam)
    elif normalized == 'USB':
        cameras.USB().disconnect(cam)


def _connectPausedCamera(self, camtype):
    normalized = cameras.normalize_camera_type(camtype)
    if normalized == 'Basler':
        cam = cameras.Basler().connectCam()
        return normalized, cam if cameras.is_basler_connected(cam) else None
    if normalized == 'USB':
        cam = cameras.USB().connectCam()
        return normalized, cam if cameras.is_usb_connected(cam) else None
    if normalized == 'HikRobotPoE':
        _configfile, config = utils.getConfig()
        cam = cameras.HikRobot().connectPreferredCam(config)
        return normalized, cam if cameras.is_hikrobot_connected(cam) else None
    if normalized == 'HikRobotUSB':
        _configfile, config = utils.getConfig()
        cam = cameras.HikRobotUSB().connectPreferredCam(config)
        return normalized, cam if cameras.is_hikrobot_connected(cam) else None
    if normalized == 'Simulation':
        return normalized, None
    return None, None


def _selectResumedCamera(self, camtype, cam):
    normalized = cameras.normalize_camera_type(camtype)
    if normalized == 'Basler':
        cameras.Basler().select(cam, self)
    elif normalized == 'USB':
        cameras.USB().select(cam, self)
    elif normalized == 'HikRobotPoE':
        cameras.HikRobot().select(cam, self)
    elif normalized == 'HikRobotUSB':
        cameras.HikRobotUSB().select(cam, self)


def _restorePausedPlotState(self):
    if not getattr(self, 'paused_stream_was_plotting', False):
        return
    live_button = getattr(self, 'liveplotButton', None)
    if live_button is not None and not live_button.isChecked():
        return
    self.plotting = True
    self.plot_roi_cache_dirty = True
    self.plot_process_pending = True
    refreshPlotRoiCache(self)
    startPlotTimer(self)
    updateRoiEditingLock(self)


def pauseCameraStream(self):
    if getattr(self, 'recording', False):
        _set_status_text(self, 'Stop video recording before pausing the camera stream.')
        return False
    if getattr(self, 'raw_recording', False):
        _set_status_text(self, 'Stop raw sequence recording before pausing the camera stream.')
        return False
    if getattr(self, 'camera_stream_paused', False):
        return True
    if not getattr(self, 'running', False):
        _set_status_text(self, 'No active camera stream to pause.')
        return False

    paused_type = cameras.normalize_camera_type(getattr(self, 'camtype', None))
    if paused_type is None and getattr(self, 'frame_simulation_enabled', False):
        paused_type = 'Simulation'
    self.paused_camtype = paused_type
    self.paused_stream_was_plotting = bool(getattr(self, 'plotting', False))

    if self.paused_stream_was_plotting:
        self.plotting = False
        stopPlotTimer(self)
        stopPlotProcess(self)
        updateRoiEditingLock(self)

    self.running = False
    stopFramePipeline(self)
    app = QApplication.instance()
    end_time = time.time() + 0.2
    while time.time() < end_time:
        if app is not None:
            app.processEvents()
        time.sleep(0.01)

    try:
        _disconnectCameraForStreamPause(self, paused_type, getattr(self, 'cam', None))
    except Exception:
        logger.exception("Failed to disconnect camera while pausing stream.")
        _set_status_text(self, 'Failed to pause camera stream.')
        return False

    self.cam = None
    self.camtype = None
    self.camera_stream_paused = True
    _set_status_text(self, 'Camera stream paused')
    showOperationNotice(
        self,
        'Camera stream paused',
        'The camera has been released for use by other applications.',
        level='success',
    )
    updateStreamToggleButton(self)
    return True


def resumeCameraStream(self):
    if not getattr(self, 'camera_stream_paused', False):
        if not getattr(self, 'running', False):
            try:
                self.frame_thread()
            except Exception:
                logger.exception("Failed to start camera stream.")
                return False
        return True

    target_type = getattr(self, 'paused_camtype', None)
    if target_type == 'Simulation':
        was_plotting = bool(getattr(self, 'paused_stream_was_plotting', False))
        self.camera_stream_paused = False
        self.paused_camtype = None
        self.frame_thread()
        self.paused_stream_was_plotting = was_plotting
        _restorePausedPlotState(self)
        self.paused_stream_was_plotting = False
        updateStreamToggleButton(self)
        _set_status_text(self, 'Camera stream resumed')
        showOperationNotice(
            self,
            'Camera stream resumed',
            'The camera stream is connected to FRHEED again.',
            level='success',
        )
        return True

    was_plotting = bool(getattr(self, 'paused_stream_was_plotting', False))
    camtype, cam = _connectPausedCamera(self, target_type)
    if camtype is None or cam is None:
        _set_status_text(
            self,
            i18n.tr(
                'Failed to resume {camera_type} stream.',
                camera_type=target_type or 'camera',
            ),
        )
        updateStreamToggleButton(self)
        return False

    self.camera_stream_paused = False
    self.paused_camtype = None
    self.camtype = camtype
    self.cam = cam
    _selectResumedCamera(self, camtype, cam)
    self.paused_stream_was_plotting = was_plotting
    _restorePausedPlotState(self)
    self.paused_stream_was_plotting = False
    updateStreamToggleButton(self)
    _set_status_text(self, 'Camera stream resumed')
    showOperationNotice(
        self,
        'Camera stream resumed',
        'The camera stream is connected to FRHEED again.',
        level='success',
    )
    return True


def toggleCameraStream(self):
    if getattr(self, 'camera_stream_paused', False):
        return resumeCameraStream(self)
    return pauseCameraStream(self)


def _pipeline_active(self, pipeline_token):
    if getattr(self, 'closing', False) or not getattr(self, 'running', False):
        return False
    if pipeline_token is None:
        return True
    return getattr(self, 'frame_pipeline_token', None) is pipeline_token


def updateFrameRenderConfig(self):
    if getattr(self, 'closing', False) or not getattr(self, 'running', False):
        timer = getattr(self, 'frame_config_timer', None)
        if timer is not None and timer.isActive():
            timer.stop()
        return

    try:
        self.frame_simulation_enabled = self.enableSimulationButton.isChecked()
    except Exception:
        self.frame_simulation_enabled = False

    frame_shape = getattr(self, 'frame_source_shape', None)
    if frame_shape is None:
        return

    height, width = int(frame_shape[0]), int(frame_shape[1])
    if height <= 0 or width <= 0:
        return

    self.img_height, self.img_width = height, width
    scroll_area = self.parentScrollArea
    scroll_area.setWidgetResizable(True)
    scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    viewport = getattr(self, 'cameraViewport', None)
    if viewport is not None:
        viewport.set_source_shape((height, width))
        render_size = viewport.render_target_size()
    else:
        available = scroll_area.viewport().size()
        scale = min(
            float(max(1, available.width())) / float(width),
            float(max(1, available.height())) / float(height),
            1.0,
        )
        render_size = (max(1, int(scale * width)), max(1, int(scale * height)))

    if render_size is None:
        return
    scaled_w, scaled_h = render_size
    self.scaled_w, self.scaled_h = scaled_w, scaled_h

    if getattr(self, 'frame_render_size', None) != render_size:
        self.frame_render_size = render_size
        syncPreviewRoisFromSource(self)
        positionStreamToggleButton(self)

    config_store = getattr(self, 'frame_render_config', None)
    if config_store is None:
        return

    cmap = getattr(self, 'cmap', mpl_compat.get_cmap('gist_gray'))
    config_store.set(frame_pipeline.RenderConfig(
        source_shape=(height, width),
        target_size=(scaled_w, scaled_h),
        cmap=cmap,
        cmap_name=getattr(cmap, 'name', 'gist_gray'),
        inverted=bool(getattr(self, 'inverted', False)),
        background=getattr(self, 'background', None) if getattr(self, 'backgroundset', False) else None,
        recording=False,
        recsize=None,
        display_max_fps=_display_max_fps(self),
    ))

    positionStreamToggleButton(self)


def captureLoop(
        self,
        recframe=None,
        plotframe=None,
        capturestats=None,
        pipeline_token=None,
        **kwargs):
    buffer = getattr(self, 'frame_buffer', None)
    if buffer is None:
        return

    capture_count = 0
    capture_start = time.perf_counter()
    sample_size = _fps_sample_size(self)

    while _pipeline_active(self, pipeline_token):
        try:
            if getattr(self, 'frame_simulation_enabled', False):
                img = simulateRHEED(self)
                frame_packet = frame_pipeline.CameraFrame(
                    frame_id=-1,
                    frame=img,
                    camera_type="Simulation",
                    metadata={"transport": "simulation"},
                )
            else:
                frame_packet = cameras.grabFrame(self)
        except Exception:
            if getattr(self, 'closing', False):
                break
            logger.exception("Failed to grab camera frame.")
            time.sleep(0.05)
            continue

        if frame_packet is None:
            if getattr(self, 'cam', None) is None and not getattr(self, 'frame_simulation_enabled', False):
                safeQtCall(self.camerastatus.setText, i18n.tr('No camera detected'))
                self.running = False
                break
            time.sleep(0.01)
            continue

        frame = np.asarray(frame_packet.frame).copy()
        frame_packet = frame_packet.with_updates(frame=frame)
        try:
            gray = frame_pipeline.ensure_grayscale(frame)
            self.frame_source_shape = gray.shape[:2]
        except Exception:
            logger.exception("Unsupported camera frame shape.")
            time.sleep(0.05)
            continue
        published_packet = buffer.publish(frame_packet)
        frame = published_packet.frame

        raw_recorder = getattr(self, 'raw_recorder', None)
        if getattr(self, 'raw_recording', False) and raw_recorder is not None:
            try:
                raw_recorder.submit(published_packet)
            except Exception:
                logger.exception("Failed to submit raw sequence frame.")

        capture_count += 1
        if capture_count >= sample_size:
            now = time.perf_counter()
            elapsed = now - capture_start
            if elapsed > 0 and capturestats is not None:
                safeSignalEmit(capturestats, capture_count / elapsed)
            capture_start = now
            capture_count = 0

        config_store = getattr(self, 'frame_render_config', None)
        config = config_store.get() if config_store is not None else None
        if config is None:
            config = _fallback_render_config(self, frame)

        if getattr(self, 'recording', False) and recframe is not None:
            rec_config = frame_pipeline.RenderConfig(
                source_shape=config.source_shape,
                target_size=config.target_size,
                cmap=config.cmap,
                cmap_name=config.cmap_name,
                inverted=config.inverted,
                background=config.background,
                recording=True,
                recsize=getattr(self, 'recsize', None),
                display_max_fps=config.display_max_fps,
                interpolation=config.interpolation,
            )
            try:
                video_frame = frame_pipeline.render_video_frame(frame, rec_config)
            except Exception:
                logger.exception("Failed to prepare capture video frame.")
                video_frame = None
            if video_frame is not None and not safeSignalEmit(recframe, video_frame):
                break

        if getattr(self, 'plotting', False) and plotframe is not None:
            if not safeSignalEmit(plotframe, published_packet):
                break


def displayLoop(self, renderframe, recframe, pipeline_token=None, **kwargs):
    buffer = getattr(self, 'frame_buffer', None)
    config_store = getattr(self, 'frame_render_config', None)
    if buffer is None or config_store is None:
        return

    last_seen_id = -1
    last_render_time = 0.0
    while _pipeline_active(self, pipeline_token):
        config = config_store.get()
        max_fps = config.display_max_fps if config is not None else _display_max_fps(self)
        if max_fps > 0:
            min_interval = 1.0 / max_fps
            wait_time = min_interval - (time.perf_counter() - last_render_time)
            while wait_time > 0 and _pipeline_active(self, pipeline_token):
                time.sleep(min(wait_time, 0.05))
                wait_time = min_interval - (time.perf_counter() - last_render_time)

        packet, dropped_count = buffer.wait_for_new(last_seen_id, timeout=0.1)
        if packet is None:
            continue

        config = config_store.get()
        if config is None:
            config = _fallback_render_config(self, packet.frame)

        try:
            result = frame_pipeline.render_frame(
                packet,
                config,
                dropped_count=dropped_count,
                include_video=False,
            )
        except Exception:
            if getattr(self, 'closing', False):
                break
            logger.exception("Failed to render camera frame.")
            last_seen_id = packet.frame_id
            continue

        last_seen_id = packet.frame_id
        last_render_time = time.perf_counter()
        if not safeSignalEmit(renderframe, result):
            break


def applyRenderResult(self, result):
    if getattr(self, 'closing', False) or not getattr(self, 'running', False):
        return

    self.img = result.processed_frame
    self.scaled_img = result.scaled_frame
    self.cimg = result.cimg
    self.qim = result.qimage
    self.droppedframes = result.dropped_count
    self.latest_render_timing = result.timing

    i18n.set_text(
        self.droppedframestatus,
        'Skipped preview frames: {count} ',
        count=self.droppedframes,
    )

    viewport = getattr(self, 'cameraViewport', None)
    if viewport is not None:
        viewport.set_frame(
            self.qim,
            source_shape=getattr(self, 'frame_source_shape', None),
            frame_id=getattr(result, 'frame_id', -1),
        )
        self.pim = None
    else:
        self.pim = QPixmap.fromImage(self.qim)
        self.cameraCanvas.setPixmap(self.pim)
    noteDisplayFrame(self)


def liveStream(self, **kwargs):
    # Legacy entrypoint retained for older callers; frame_thread starts the
    # split capture/display loops directly.
    displayLoop(self, **kwargs)

# =============================================================================
# FUNCTIONS FOR IMAGE PROCESSING AND CAMERA SETTINGS
# =============================================================================
            
def changeColormap(self, cmap):
    sending_button = self.sender()
    self.cmap = mpl_compat.get_cmap(cmap)
    updateColormapSelection(self, cmap)
    i18n.set_text(
        self.colormapstatus,
        'Current colormap: {name}',
        name=sending_button.text(),
    )
    return self.cmap


def updateColormapSelection(self, cmap):
    cards = getattr(self, 'colormapCardByKey', {})
    for key, card in cards.items():
        card.setSelected(key == cmap)
    
def setBackground(self):
    if self.img is not None and not self.backgroundset:
        self.backgroundset = True
        self.background = self.img.copy()
        self.clearbgButton.setEnabled(True)
        i18n.set_text(self.clearbgButton, 'Clear Background')
        self.backgroundButton.setEnabled(False)
        i18n.set_text(self.backgroundButton, 'Background Set')
        
def clearBackground(self):
    self.background = None
    self.backgroundset = False
    self.clearbgButton.setEnabled(False)
    i18n.set_text(self.clearbgButton, 'No Background Set')
    self.backgroundButton.setEnabled(True)
    i18n.set_text(self.backgroundButton, 'Set Background')

def invertImage(self):
    self.inverted = not self.inverted
    if self.inverted:
        i18n.set_text(self.invertButton, 'Un-Invert Image')
    else:
        i18n.set_text(self.invertButton, 'Invert Image')


def setCameraAutoScale(self, enabled=None):
    viewport = getattr(self, 'cameraViewport', None)
    if viewport is None:
        return
    if enabled is None:
        enabled = self.autoscaleCheckbox.isChecked()
    viewport.set_auto_scale(bool(enabled))
    syncCameraAutoScaleButton(self, viewport.is_auto_scale())


def syncCameraAutoScaleButton(self, enabled):
    button = getattr(self, 'autoscaleCheckbox', None)
    if button is None:
        return
    blocked = button.blockSignals(True)
    button.setChecked(bool(enabled))
    button.blockSignals(blocked)


def setViewportPanMode(self, enabled=None):
    viewport = getattr(self, 'cameraViewport', None)
    button = getattr(self, 'panViewportButton', None)
    if viewport is None or button is None:
        return
    if enabled is None:
        enabled = button.isChecked()
    enabled = bool(enabled)
    if enabled:
        move_button = getattr(self, 'moveshapesButton', None)
        if move_button is not None:
            blocked = move_button.blockSignals(True)
            move_button.setChecked(False)
            move_button.blockSignals(blocked)
        viewport.set_interaction_mode('pan')
        i18n.set_text(self.mainstatus, 'Image pan mode enabled')
    else:
        viewport.set_interaction_mode('roi_draw')
        i18n.set_text(self.mainstatus, 'ROI draw mode enabled')


def syncViewportInteractionButtons(self, mode):
    pan_button = getattr(self, 'panViewportButton', None)
    move_button = getattr(self, 'moveshapesButton', None)
    if pan_button is not None:
        blocked = pan_button.blockSignals(True)
        pan_button.setChecked(mode == 'pan')
        pan_button.blockSignals(blocked)
    if move_button is not None:
        blocked = move_button.blockSignals(True)
        move_button.setChecked(mode == 'roi_move')
        move_button.blockSignals(blocked)


def _normalized_rect(rect):
    if rect is None:
        return None
    try:
        return rect.normalized()
    except Exception:
        return None


def _rect_bounds(rect):
    rect = _normalized_rect(rect)
    if rect is None:
        return None
    x1, y1, x2, y2 = rect.getCoords()
    return x1, y1, x2, y2


def _source_shape(self):
    frame_shape = getattr(self, 'frame_source_shape', None)
    if frame_shape is None:
        return None
    try:
        height, width = int(frame_shape[0]), int(frame_shape[1])
    except Exception:
        return None
    if height <= 0 or width <= 0:
        return None
    return height, width


def _preview_size(self):
    size = getattr(self, 'frame_render_size', None)
    if size is not None:
        try:
            width, height = int(size[0]), int(size[1])
            if width > 0 and height > 0:
                return width, height
        except Exception:
            pass
    try:
        widget = getattr(self, 'cameraViewport', self.drawCanvas)
        width, height = int(widget.width()), int(widget.height())
    except Exception:
        return None
    if width <= 0 or height <= 0:
        return None
    return width, height


def _rect_from_bounds(xmin, ymin, xmax, ymax):
    return QRect(QPoint(int(xmin), int(ymin)), QPoint(int(xmax), int(ymax))).normalized()


def clampSourceRect(self, rect):
    bounds = _rect_bounds(rect)
    source_shape = _source_shape(self)
    if bounds is None or source_shape is None:
        return _normalized_rect(rect)

    height, width = source_shape
    x1, y1, x2, y2 = bounds
    xmin, xmax = sorted((int(round(x1)), int(round(x2))))
    ymin, ymax = sorted((int(round(y1)), int(round(y2))))
    xmin = max(0, min(xmin, width))
    xmax = max(0, min(xmax, width))
    ymin = max(0, min(ymin, height))
    ymax = max(0, min(ymax, height))
    if xmin >= xmax or ymin >= ymax:
        return None
    return _rect_from_bounds(xmin, ymin, xmax, ymax)


def previewToSourceRect(self, rect):
    bounds = _rect_bounds(rect)
    source_shape = _source_shape(self)
    preview_size = _preview_size(self)
    if bounds is None or source_shape is None or preview_size is None:
        return None

    viewport = getattr(self, 'cameraViewport', None)
    if viewport is not None and hasattr(viewport, 'view_to_source'):
        viewport.set_source_shape(source_shape)
        mapped = viewport.view_to_source(QtCore.QRectF(rect))
        return clampSourceRect(self, mapped.toAlignedRect())

    source_h, source_w = source_shape
    preview_w, preview_h = preview_size
    x1, y1, x2, y2 = bounds
    source_rect = _rect_from_bounds(
        round(x1 * source_w / preview_w),
        round(y1 * source_h / preview_h),
        round(x2 * source_w / preview_w),
        round(y2 * source_h / preview_h),
    )
    return clampSourceRect(self, source_rect)


def sourceToPreviewRect(self, rect):
    bounds = _rect_bounds(rect)
    source_shape = _source_shape(self)
    preview_size = _preview_size(self)
    if bounds is None or source_shape is None or preview_size is None:
        return _normalized_rect(rect)

    viewport = getattr(self, 'cameraViewport', None)
    if viewport is not None and hasattr(viewport, 'source_to_view'):
        viewport.set_source_shape(source_shape)
        return viewport.source_to_view(QtCore.QRectF(rect)).toAlignedRect()

    source_h, source_w = source_shape
    preview_w, preview_h = preview_size
    x1, y1, x2, y2 = bounds
    return _rect_from_bounds(
        round(x1 * preview_w / source_w),
        round(y1 * preview_h / source_h),
        round(x2 * preview_w / source_w),
        round(y2 * preview_h / source_h),
    )


def syncSourceRoiFromPreview(self, color):
    shape = self.shapes.get(color)
    if shape is None:
        return None
    source_rect = previewToSourceRect(self, shape.get('rect'))
    shape['source_rect'] = source_rect
    if source_rect is not None:
        shape['top left'] = source_rect.topLeft()
        shape['bottom right'] = source_rect.bottomRight()
    self.plot_roi_cache_dirty = True
    positionStreamToggleButton(self)
    return source_rect


def _ensure_source_rect(self, shape):
    source_rect = shape.get('source_rect')
    if source_rect is not None:
        source_rect = clampSourceRect(self, source_rect)
        shape['source_rect'] = source_rect
        return source_rect

    preview_rect = shape.get('rect')
    if preview_rect is None:
        tl = shape.get('top left')
        br = shape.get('bottom right')
        if None not in [tl, br]:
            preview_rect = QRect(tl, br)
            shape['rect'] = preview_rect.normalized()
    source_rect = previewToSourceRect(self, preview_rect)
    shape['source_rect'] = source_rect
    if source_rect is not None:
        shape['top left'] = source_rect.topLeft()
        shape['bottom right'] = source_rect.bottomRight()
    return source_rect


def syncPreviewRoisFromSource(self):
    if not hasattr(self, 'shapes'):
        return
    changed = False
    for shape in self.shapes.values():
        source_rect = _ensure_source_rect(self, shape)
        if source_rect is None:
            continue
        preview_rect = sourceToPreviewRect(self, source_rect)
        if preview_rect is not None:
            shape['rect'] = preview_rect.normalized()
            changed = True
    if changed:
        drawShapes(self, force=True)


def syncViewportRois(self):
    viewport = getattr(self, 'cameraViewport', None)
    if viewport is None or not hasattr(self, 'shapes'):
        return
    overlays = {}
    for color, shape in self.shapes.items():
        source_rect = shape.get('source_rect')
        if source_rect is None:
            source_rect = _ensure_source_rect(self, shape)
        overlays[color] = {
            'color': shape.get('color', (255, 255, 255)),
            'source_rect': source_rect,
            'active': color == self.activecolor,
            'visible': self.visibleshapes,
        }
    viewport.set_active_roi(self.activecolor)
    viewport.set_rois_visible(self.visibleshapes)
    viewport.set_rois(overlays)


def showOperationNotice(
        self,
        title,
        content,
        *,
        level='info',
        duration=2800,
        **format_values,
):
    """Show operation feedback using the notifier appropriate to this runtime."""
    if (
            level in ('info', 'success')
            and getattr(self, '_guided_tour_suppress_notices', False)
    ):
        return None
    if level not in ('info', 'success', 'warning', 'error', 'critical'):
        raise ValueError(f'Unsupported operation notice level: {level}')

    translated_title = i18n.tr(title, **format_values)
    translated_content = i18n.tr(content, **format_values)

    # Source runs retain the lightweight in-window feedback used by developers.
    if not utils.isFrozenApp():
        return showInAppOperationNotice(
            self,
            translated_title,
            translated_content,
            level=level,
            duration=duration,
        )

    mainstatus = getattr(self, 'mainstatus', None)
    if mainstatus is not None:
        mainstatus.setText(translated_content)
    logger.info(
        "Operation notification [{}]: {} - {}",
        level,
        translated_title,
        translated_content,
    )

    controller = getattr(self, 'systemNotificationController', None)
    if controller is None:
        app = QApplication.instance()
        controller = getattr(app, 'frheedSystemNotificationController', None)
    if controller is None:
        result = NotificationResult.UNSUPPORTED
    else:
        try:
            result = controller.notify(
                translated_title,
                translated_content,
                level=level,
                key=str(title),
                timeout_ms=duration,
            )
        except RuntimeError:
            logger.debug('Could not show operation notification during shutdown.')
            result = NotificationResult.FAILED

    if result in (NotificationResult.SHOWN, NotificationResult.SUPPRESSED):
        return result
    return showInAppOperationNotice(
        self,
        translated_title,
        translated_content,
        level=level,
        duration=duration,
    )


def showInAppOperationNotice(
        self,
        title,
        content,
        *,
        level='info',
        duration=2800,
):
    """Show a translated operation message inside the main window."""
    if not isinstance(self, QtWidgets.QWidget):
        return None
    factories = {
        'info': InfoBar.info,
        'success': InfoBar.success,
        'warning': InfoBar.warning,
        'error': InfoBar.error,
        'critical': InfoBar.error,
    }
    if level not in factories:
        raise ValueError(f'Unsupported operation notice level: {level}')
    try:
        notice = factories[level](
            title=title,
            content=content,
            isClosable=True,
            duration=duration,
            position=InfoBarPosition.TOP,
            parent=self,
        )
        self._last_operation_info_bar = notice
        return notice
    except RuntimeError:
        logger.debug('Could not show in-app notification during shutdown.')
        return None


def isRoiEditingLocked(self):
    fft_button = getattr(self, 'fftButton', None)
    fft_running = bool(fft_button is not None and fft_button.isChecked())
    return bool(getattr(self, 'plotting', False) or fft_running)


def notifyRoiEditingLocked(self, operation='edit'):
    message = 'Stop ROI Plot and FFT before adding or adjusting ROI frames.'
    mainstatus = getattr(self, 'mainstatus', None)
    if mainstatus is not None:
        i18n.set_text(mainstatus, message)

    now = time.monotonic()
    if now - float(getattr(self, '_roi_edit_lock_notice_time', 0.0)) < 1.5:
        return
    self._roi_edit_lock_notice_time = now
    showOperationNotice(
        self,
        'ROI editing locked',
        message,
        level='warning',
        duration=3500,
    )


def updateRoiEditingLock(self):
    locked = isRoiEditingLocked(self)
    viewport = getattr(self, 'cameraViewport', None)
    if viewport is not None:
        viewport.set_roi_edit_locked(locked)
    if locked:
        move_button = getattr(self, 'moveshapesButton', None)
        if move_button is not None and move_button.isChecked():
            previous = move_button.blockSignals(True)
            move_button.setChecked(False)
            move_button.blockSignals(previous)
        viewport_mode = (
            viewport.interaction_mode()
            if viewport is not None and hasattr(viewport, 'interaction_mode')
            else 'roi_draw'
        )
        if viewport is not None and viewport_mode != 'pan':
            viewport.set_roi_mode('draw')
    return locked


def guardRoiEditing(self, operation='edit'):
    if not isRoiEditingLocked(self):
        return False
    updateRoiEditingLock(self)
    notifyRoiEditingLocked(self, operation)
    return True


def setSourceRoi(self, color, rect):
    if color not in self.shapes or guardRoiEditing(self, 'adjust'):
        return
    source_rect = clampSourceRect(self, QtCore.QRectF(rect).toAlignedRect())
    if source_rect is None:
        return
    shape = self.shapes[color]
    shape['source_rect'] = source_rect
    shape['top left'] = source_rect.topLeft()
    shape['bottom right'] = source_rect.bottomRight()
    shape['rect'] = sourceToPreviewRect(self, source_rect)
    self.plot_roi_cache_dirty = True
    self.liveplotButton.setEnabled(True)
    syncViewportRois(self)


def selectSourceRoi(self, color):
    if color not in self.shapes:
        return
    self.activecolor = color
    self.colorindex = list(self.shapes).index(color)
    self.rectButton.setIcon(QIcon(f':/icons/icons/{color} rect.png'))
    syncViewportRois(self)


def deleteSourceRoi(self, color):
    if color not in self.shapes or guardRoiEditing(self, 'delete'):
        return
    shape = self.shapes[color]
    shape['top left'] = None
    shape['bottom right'] = None
    shape['rect'] = None
    shape['source_rect'] = None
    self.plot_roi_cache_dirty = True
    if not any(value.get('source_rect') is not None for value in self.shapes.values()):
        self.liveplotButton.setEnabled(False)
    syncViewportRois(self)


def _block_widget_signals(widget, callback):
    previous_state = widget.blockSignals(True)
    try:
        callback()
    finally:
        widget.blockSignals(previous_state)


def _is_hikrobot_camera_type(camtype):
    return hikrobot_compat.is_hikrobot_camera_type(camtype)


def _is_hikrobot_setting_available(self, setting_name):
    setting = getattr(self, 'hikrobot_setting_states', {}).get(setting_name)
    return bool(setting is not None and setting.available)


def _format_hikrobot_float(value):
    return f"{float(value):.6f}".rstrip('0').rstrip('.')


def _hikrobot_status_text(camtype):
    if camtype == 'HikRobotUSB':
        return 'Connected to HikRobot USB camera'
    return 'Connected to HikRobot PoE camera'


def _set_hikrobot_slider(slider, label, setting):
    if setting is None or not setting.available:
        slider.setEnabled(False)
        label.setText('N/A')
        return

    minimum = float(setting.minimum)
    maximum = float(setting.maximum)
    if maximum < minimum:
        maximum = minimum
    value = float(setting.value)
    value = min(max(value, minimum), maximum)

    def _update():
        slider.setRange(minimum, maximum)
        slider.setValue(value)
        slider.setEnabled(True)

    _block_widget_signals(slider, _update)
    label.setText("{:.2f}".format(value))


def setupHikRobotCameraSettings(self, status_text=None):
    self.hikrobot_setting_states = {}
    if self.cam is None:
        self.changeExposure.setEnabled(False)
        for slider in (self.gainSlider, self.gammaSlider, self.blacklevelSlider):
            slider.setEnabled(False)
        return

    try:
        settings = hikrobot_compat.read_hikrobot_camera_settings(self.cam)
    except Exception as exc:
        logger.warning("Failed to read HikRobot camera settings: {}: {}", type(exc).__name__, exc)
        settings = {}

    self.hikrobot_setting_states = settings

    exposure = settings.get('exposure')
    if exposure is not None and exposure.available:
        minimum_ms = exposure.minimum / 1000
        maximum_ms = exposure.maximum / 1000
        if maximum_ms < minimum_ms:
            maximum_ms = minimum_ms
        value_ms = min(max(exposure.value / 1000, minimum_ms), maximum_ms)

        def _update_exposure():
            self.changeExposure.setRange(minimum_ms, maximum_ms)
            self.changeExposure.setSuffix(' ms')
            self.changeExposure.setSingleStep(0.5)
            self.changeExposure.setDecimals(3)
            self.changeExposure.setValue(value_ms)
            self.changeExposure.setEnabled(True)

        _block_widget_signals(self.changeExposure, _update_exposure)
    else:
        self.changeExposure.setEnabled(False)

    _set_hikrobot_slider(self.gainSlider, self.gainValue_Label, settings.get('gain'))
    _set_hikrobot_slider(self.gammaSlider, self.gammaValue_Label, settings.get('gamma'))
    _set_hikrobot_slider(
        self.blacklevelSlider,
        self.blacklevelValue_Label,
        settings.get('blacklevel'),
    )

    i18n.set_text(
        self.camerastatus,
        status_text or _hikrobot_status_text(self.camtype),
    )
    self.serialstatus.setText('S/N: ')
    self.fpsstatus.setText('FPS: ')


def _set_hikrobot_setting_from_ui(self, setting_name, value):
    if not _is_hikrobot_camera_type(getattr(self, 'camtype', '')):
        return
    if self.cam is None or not _is_hikrobot_setting_available(self, setting_name):
        return
    node_name = hikrobot_compat.HIKROBOT_CAMERA_SETTING_NODES[setting_name]
    ok = hikrobot_compat.set_hikrobot_float_setting(self.cam, node_name, value)
    if not ok:
        logger.warning("Failed to set HikRobot {} to {}.", node_name, value)


def _store_hikrobot_settings_to_config(self, section):
    if not _is_hikrobot_camera_type(getattr(self, 'camtype', '')):
        return

    values = {
        'exposure': self.changeExposure.value() * 1000,
        'gain': self.gainSlider.value(),
        'gamma': self.gammaSlider.value(),
        'blacklevel': self.blacklevelSlider.value(),
    }
    for setting_name, value in values.items():
        key = hikrobot_compat.hikrobot_config_key(self.camtype, setting_name)
        if _is_hikrobot_setting_available(self, setting_name):
            self.config[section][key] = _format_hikrobot_float(value)
        else:
            self.config[section][key] = ''


def _hikrobot_values_from_config(self, section):
    values = {}
    if not _is_hikrobot_camera_type(getattr(self, 'camtype', '')):
        return values
    for setting_name in hikrobot_compat.HIKROBOT_CAMERA_SETTING_NODES:
        key = hikrobot_compat.hikrobot_config_key(self.camtype, setting_name)
        raw_value = self.config[section].get(key, '').strip()
        if not raw_value:
            continue
        try:
            values[setting_name] = float(raw_value)
        except ValueError:
            logger.warning("Invalid HikRobot setting {}={} in [{}].", key, raw_value, section)
    return values


def _apply_hikrobot_profile_settings(self, section):
    values = _hikrobot_values_from_config(self, section)
    if values and self.cam is not None:
        results = hikrobot_compat.apply_hikrobot_camera_settings(self.cam, values)
        for setting_name, ok in results.items():
            if not ok:
                logger.warning("Failed to apply HikRobot profile setting {}.", setting_name)
    setupHikRobotCameraSettings(self)


def setExposure(self):
    if self.camtype == 'FLIR':
        expotime = self.changeExposure.value()
        exposure = float(expotime * 1000)
        try:
            self.cam.ExposureTime.SetValue(exposure)
        except Exception:
            logger.exception("Failed to set FLIR exposure.")
    elif self.camtype == 'USB':
        expo = self.changeExposure.value()
        self.cam.set(cv2.CAP_PROP_EXPOSURE, expo)
    elif _is_hikrobot_camera_type(self.camtype):
        _set_hikrobot_setting_from_ui(
            self,
            'exposure',
            self.changeExposure.value() * 1000,
        )

def setGamma(self):
    if self.camtype == 'FLIR':
        self.scaled_gamma = round(float(self.gammaSlider.value()), 2)
        self.gammaValue_Label.setText("{:.2f}".format(self.scaled_gamma))
        self.cam.Gamma.SetValue(self.scaled_gamma)
    elif _is_hikrobot_camera_type(self.camtype):
        self.scaled_gamma = round(float(self.gammaSlider.value()), 2)
        self.gammaValue_Label.setText("{:.2f}".format(self.scaled_gamma))
        _set_hikrobot_setting_from_ui(self, 'gamma', self.scaled_gamma)
        
def setBlackLevel(self):
    if self.camtype == 'FLIR':
        self.scaled_blacklevel = round(float(self.blacklevelSlider.value()), 2)
        self.blacklevelValue_Label.setText("{:.2f}".format(self.scaled_blacklevel))
        self.cam.BlackLevel.SetValue(self.scaled_blacklevel)
    elif _is_hikrobot_camera_type(self.camtype):
        self.scaled_blacklevel = round(float(self.blacklevelSlider.value()), 2)
        self.blacklevelValue_Label.setText("{:.2f}".format(self.scaled_blacklevel))
        _set_hikrobot_setting_from_ui(self, 'blacklevel', self.scaled_blacklevel)

def setGain(self):
    if self.camtype == 'FLIR':
        self.scaled_gain = round(float(self.gainSlider.value()), 2)
        self.gainValue_Label.setText("{:.2f}".format(self.scaled_gain))
        self.cam.Gain.SetValue(self.scaled_gain)
    elif _is_hikrobot_camera_type(self.camtype):
        self.scaled_gain = round(float(self.gainSlider.value()), 2)
        self.gainValue_Label.setText("{:.2f}".format(self.scaled_gain))
        _set_hikrobot_setting_from_ui(self, 'gain', self.scaled_gain)

def setDefaultConditions(self):
    if self.camtype == 'FLIR':
        self.config['Default']['flir_gamma'] = str(self.scaled_gamma)
        self.config['Default']['flir_blacklevel'] = str(self.scaled_blacklevel)
        self.config['Default']['flir_gain'] = str(self.scaled_gain)
        expotime = self.changeExposure.value()
        self.config['Default']['flir_exposure'] = str(int(expotime*1000))
    if self.camtype == 'USB':
        self.config['Default']['usb_exposure'] = str(self.changeExposure.value())
    if _is_hikrobot_camera_type(self.camtype):
        _store_hikrobot_settings_to_config(self, 'Default')
    
    # Save config changes to the correct path
    with open(self.configfile, 'w') as cfg:
        self.config.write(cfg)
        
    logger.success('Default camera settings updated.')

def setImageProfile(self):
    # Get the button which triggered this function
    sending_button = self.sender()
    b = sending_button.objectName()
    
    # Get the profile number (1, 2, or 3) and action ('save' or 'load')
    num = b[-1]
    profile = f'Profile {num}'
    action = b[:4]
    
    # Get the stored profile names
    name1 = self.config['Profile 1']['profile_name']
    name2 = self.config['Profile 2']['profile_name']
    name3 = self.config['Profile 3']['profile_name']
    
    # Saving profiles
    if action == 'save':
        # I could probably write a function to handle this but didn't bother
        if profile == 'Profile 1':
            if self.editProfile1Name.text() == '':
                QMessageBox.warning(self, 
                    i18n.tr('Warning'),
                    i18n.tr('Please enter a profile name before saving.'))
            elif self.editProfile1Name.text() in (name2, name3):
                QMessageBox.warning(self, 
                    i18n.tr('Warning'),
                    i18n.tr('A profile with that name already exists.\nPlease choose a unique name.'))
                self.editProfile1Name.setText(name1)
                return
            else:
                self.config[profile]['profile_name'] = self.editProfile1Name.text()
        if profile == 'Profile 2':
            if self.editProfile1Name.text() == '':
                QMessageBox.warning(self, 
                    i18n.tr('Warning'),
                    i18n.tr('Please enter a profile name before saving.'))
            elif self.editProfile2Name.text() in (name1, name3):
                QMessageBox.warning(self, 
                    i18n.tr('Warning'),
                    i18n.tr('A profile with that name already exists.\nPlease choose a unique name.'))
                self.editProfile2Name.setText(name2)
                return
            else:
                self.config[profile]['profile_name'] = self.editProfile2Name.text()
        if profile == 'Profile 3':
            if self.editProfile1Name.text() == '':
                QMessageBox.warning(self, 
                    i18n.tr('Warning'),
                    i18n.tr('Please enter a profile name before saving.'))
            elif self.editProfile3Name.text() in (name1, name2):
                QMessageBox.warning(self, 
                    i18n.tr('Warning'),
                    i18n.tr('A profile with that name already exists.\nPlease choose a unique name.'))
                self.editProfile3Name.setText(name3)
                return
            else:
                self.config[profile]['profile_name'] = self.editProfile3Name.text()
                
        # Caution the user to make sure they want to overwrite a saved profile
        reply = QMessageBox.question(self,
                     i18n.tr('Caution'),
                     i18n.tr('Are you sure you wish to overwrite the current profile?'),
                     QMessageBox.Yes, QMessageBox.No)
        
        # Exit if the user doesn't want to override an existing profile
        if reply == QMessageBox.No:
            return
        
        # Store camera settings to profile in config file
        if self.inverted:
            self.config[profile]['inverted'] = 'True'
        if not self.inverted:
            self.config[profile]['inverted'] = 'False'  
        if self.camtype == 'FLIR':
            self.config[profile]['flir_exposure'] = str(1000*int(self.changeExposure.value()))
            self.config[profile]['flir_gamma'] = str(self.scaled_gamma)
            self.config[profile]['flir_blacklevel'] = str(self.scaled_blacklevel)
            self.config[profile]['flir_gain'] = str(self.scaled_gain)
        if self.camtype == 'USB':
            self.config[profile]['usb_exposure'] = str(int(self.changeExposure.value()))
        if _is_hikrobot_camera_type(self.camtype):
            _store_hikrobot_settings_to_config(self, profile)
        self.config[profile]['colormap'] = self.cmap.name
        
        # Update the high exposure default in the config file
        with open(self.configfile, 'w') as cfg:
            self.config.write(cfg)
       
    # Loading profiles
    if action == 'load':
        # Update line edit text with loaded profile name
        if profile == 'Profile 1':
            self.editProfile1Name.setText(name1)
        if profile == 'Profile 2':
            self.editProfile2Name.setText(name2)
        if profile == 'Profile 3':
            self.editProfile3Name.setText(name3)
            
        # Apply loaded profile camera settings
        if self.config[profile]['inverted'] == 'True':
            self.inverted = True
            i18n.set_text(self.invertButton, 'Un-Invert Image')
        if self.config[profile]['inverted'] == 'False':
            self.inverted = False
            i18n.set_text(self.invertButton, 'Invert Image')
        if self.camtype == 'FLIR':
            exposure = int(self.config[profile]['flir_exposure'])
            self.changeExposure.setValue(exposure/1000)
            self.cam.ExposureTime.SetValue(exposure)
            scaled_gamma = float(self.config[profile]['flir_gamma'])
            self.gammaSlider.setValue(scaled_gamma)
            self.cam.Gamma.SetValue(scaled_gamma)
            scaled_blacklevel = float(self.config[profile]['flir_blacklevel'])
            self.blacklevelSlider.setValue(scaled_blacklevel)
            self.cam.BlackLevel.SetValue(scaled_blacklevel)
            scaled_gain = float(self.config[profile]['flir_gain'])
            self.gainSlider.setValue(scaled_gain)
            self.cam.Gain.SetValue(scaled_gain)
        if self.camtype == 'USB':
            exposure = int(self.config[profile]['usb_exposure'])
            self.cam.set(cv2.CAP_PROP_EXPOSURE, exposure)
            self.changeExposure.setValue(exposure)
        if _is_hikrobot_camera_type(self.camtype):
            _apply_hikrobot_profile_settings(self, profile)
            
        # matplotlib is dumb and doesn't remember custom colormap names
        colormap = self.config[profile]['colormap']
        if colormap != 'my_color_map':
            self.cmap = mpl_compat.get_cmap(colormap)
        else:
            self.cmap = mpl_compat.get_cmap('frheed_green')

# =============================================================================
# FUNCTIONS FOR CAPTURING IMAGES AND VIDEO & CHANGING ANNOTATION
# =============================================================================

def displayImageForCapture(self):
    if getattr(self, 'cimg', None) is not None:
        return self.cimg
    scaled_img = getattr(self, 'scaled_img', None)
    if scaled_img is None:
        return None
    scaled_img = np.asarray(scaled_img)
    if scaled_img.ndim == 2:
        return cv2.cvtColor(scaled_img, cv2.COLOR_GRAY2RGB)
    if scaled_img.ndim == 3:
        if scaled_img.shape[2] == 3:
            return scaled_img
        if scaled_img.shape[2] == 4:
            return cv2.cvtColor(scaled_img, cv2.COLOR_RGBA2RGB)
    return None
 
def captureImage(self, **kwargs):
    capture_img = displayImageForCapture(self)
    if self.running and capture_img is not None:
        # Generate filename for image to be saved as
        num = str(self.img_number).zfill(2) # format 0 as 00
        timestamp = time.strftime("%Y-%m-%d %I_%M_%S %p")
        filename = f'{self.sample} {num} {timestamp}.png'
        
        # Set save path
        filepath = os.path.join(self.activepath, filename)
        
        # Get the camera image and convert it to a PIL image
        i = capture_img
        im = Image.fromarray(capture_img)

        # Render metadata at the source-image width so capture output is not
        # affected by the current window geometry or display scale.
        annotation_image = self.annotationFrame.render_image(i.shape[1])
        annotation_buffer = QtCore.QBuffer()
        annotation_buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
        if not annotation_image.save(annotation_buffer, 'PNG'):
            annotation_buffer.close()
            raise RuntimeError('Failed to render capture annotation metadata.')
        annotation_bytes = bytes(annotation_buffer.data())
        annotation_buffer.close()
        a = Image.open(io.BytesIO(annotation_bytes)).convert('RGB')
        ah = a.height
        
        # Get dimensions for stitched image
        w = i.shape[1]
        h = i.shape[0] + ah
        
        # Create image template to paste the camera image and annotation into
        ima = Image.new('RGB', (w, h))
        
        # Stitch the image together
        ima.paste(im, (0, 0))
        ima.paste(a, (0, i.shape[0]))
        
        # Save the image
        ima.save(filepath)

        a.close()
        
        # Increment the image number
        self.img_number += 1
        
        # Set statusbar text to show that an image was captured
        i18n.set_text(self.mainstatus, 'Image saved as {filename}', filename=filename)
        return filename

    return None

def updateRecordingButton(self):
    button = getattr(self, 'recordButton', None)
    if button is None:
        return
    recording = bool(getattr(self, 'recording', False))
    previous = button.blockSignals(True)
    try:
        button.setChecked(recording)
    finally:
        button.blockSignals(previous)
    if hasattr(button, 'setCommandText'):
        button.setCommandText(
            'Stop' if recording else 'Record Video',
            compact_text='Stop' if recording else 'Record',
        )
    button.setIcon(scientific_icon(
        ScientificIcon.STOP if recording else ScientificIcon.RECORD,
        active_color='#E06470' if recording else '#22B8C8',
    ))
    tooltip = (
        'Stop video recording and finish the current video file'
        if recording
        else 'Start or stop video recording in the active sample directory'
    )
    if hasattr(button, 'setDetailedToolTip'):
        button.setDetailedToolTip(tooltip)
    else:
        button.setToolTip(i18n.tr(tooltip))


def recordVideo(self):
    # Prevent the recorder from being started and stopped too quickly
    try:
        if self.recstart is not None:
            rectime = time.time() - self.recstart
        else:
            rectime = None
        if rectime is not None and rectime < 0.5:
            updateRecordingButton(self)
            return
    except Exception:
        logger.info('Video record timer not initialized yet.')

    if not self.recording:
        if not self.running or displayImageForCapture(self) is None:
            i18n.set_text(self.mainstatus, 'Video recording requires a live camera frame.')
            logger.info('Recording requested before a live frame was available.')
            updateRecordingButton(self)
            return

        num = str(self.vid_number).zfill(2) # format 0 as 00
        # A 24-hour timestamp is locale independent and keeps OpenCV paths
        # portable across macOS, Windows and Linux.
        timestamp = time.strftime("%Y-%m-%d %H_%M_%S")
        filename_stem = f'{self.sample} {num} {timestamp}'
        
        # Make sure the frame size stays constant throughout recording
        # Making the recording larger would require a dedicated thread
        self.recsize = (800, 600)
        
        fps = chooseVideoWriterFps(self)
        self.video_writer_fps = fps
        self.video_writer_codec = None
        self.video_writer_backend = None
        writer, filepath, codec, backend = createVideoWriter(
            self.activepath,
            filename_stem,
            fps,
            self.recsize,
        )
        self.writer = writer
        if self.writer is None:
            self.writer = None
            self.vidname = None
            self.recstart = None
            i18n.set_text(self.mainstatus, 'Failed to start video recording.')
            logger.error(
                'Failed to open video writer in {} for {}.',
                self.activepath,
                filename_stem,
            )
            updateRecordingButton(self)
            return

        self.vidname = os.path.basename(filepath)
        self.video_writer_codec = codec
        self.video_writer_backend = backend
        self.recstart = time.time()
        self.recording = True
        resetStatusFps(self, reset_analysis=False, reset_video=True)
        updateStatusFpsText(self)
        i18n.set_text(
            self.mainstatus,
            'Recording video to {filename} @ {fps} FPS',
            filename=self.vidname,
            fps=fps,
        )
        showOperationNotice(
            self,
            'Video recording started',
            'Recording video to {filename} @ {fps} FPS',
            level='info',
            filename=self.vidname,
            fps=fps,
        )
        updateRecordingButton(self)
        return

    self.recording = False
    saved_name = self.vidname or 'video file'
    i18n.set_text(self.mainstatus, 'Video saved as {filename}', filename=saved_name)
    writer = self.writer
    self.writer = None
    self.recstart = time.time()
    self.vidname = None
    self.vid_number += 1
    showOperationNotice(
        self,
        'Video recording stopped',
        'Video saved as {filename}',
        level='success',
        filename=saved_name,
    )
    updateRecordingButton(self)
    if writer is None:
        logger.info('Recording stopped without an initialized video writer.')
        return
    
    try:
        if writer.isOpened():
            writer.release()
            logger.success('Released video writer.')
    except Exception:
        logger.exception('Failed to release video writer.')
    finally:
        try:
            if hasattr(writer, 'release'):
                writer.release()
        except Exception:
            pass

def annotationSampleText(self):
    self.annotationFrame.set_values(sample=self.setSampleName.text())

def annotationOrientationText(self):
    self.annotationFrame.set_values(orientation=self.setOrientation.text())

def annotationLayerText(self):
    self.annotationFrame.set_values(growth_layer=self.setGrowthLayer.text())

def annotationMiscText(self):
    self.annotationFrame.set_values(notes=self.setMisc.text())


def syncAnnotationPreview(self):
    self.annotationFrame.set_values(
        sample=self.setSampleName.text(),
        orientation=self.setOrientation.text(),
        growth_layer=self.setGrowthLayer.text(),
        notes=self.setMisc.text(),
    )

def annotationColor(self):
    sending_button = self.sender()
    button_name = sending_button.objectName()
    if button_name == 'annobgcolorButton':
        c = QtWidgets.QColorDialog()
        if c.exec_() == QtWidgets.QDialog.Accepted:
            self.bgc = c.currentColor().name()
            self.annotationFrame.set_colors(self.bgc, self.txtc)
    if button_name == 'annotextcolorButton':
        c = QtWidgets.QColorDialog()
        if c.exec_() == QtWidgets.QDialog.Accepted:
            self.txtc = c.currentColor().name()
            self.annotationFrame.set_colors(self.bgc, self.txtc)


def setAnnotationColor(self, *, background=None, text=None):
    if background is not None:
        self.bgc = QColor(background).name()
    if text is not None:
        self.txtc = QColor(text).name()
    bg = getattr(self, 'bgc', '#111A24')
    fg = getattr(self, 'txtc', '#EAF1F7')
    self.annotationFrame.set_colors(bg, fg)

# =============================================================================
# FUNCTIONS FOR PLOTTING          
# =============================================================================

def togglePlot(self):
    self.plotting = not self.plotting
    if self.plotting:
        resetStatusFps(self, reset_analysis=True, reset_video=False)
        clearFFTData(self)
        try:
            self.livePlotAxes.enableAutoRange()
        except Exception:
            logger.info('Live plot auto-range unavailable during toggle.')
        self.plotstart = time.time()
        self.plotstart_monotonic = time.perf_counter()
        self.plot_roi_cache_dirty = True
        self.plot_process_pending = True
        refreshPlotRoiCache(self)
        startPlotTimer(self)
    else:
        self.plot_analysis_active = False
        if not getattr(self, 'recording', False):
            resetStatusFps(self, reset_analysis=True, reset_video=False)
        stopPlotTimer(self)
        stopPlotProcess(self)
        practice = getattr(self, '_guided_tour_practice_active', False)
        if not practice:
            dataset_key = storeData(self, self.shapes)
            if dataset_key is not None:
                plotStoredData(self, dataset_key)
        # Keep guided-tour samples in memory for the optional FFT step. The
        # controller restores the pre-tour buffers without creating OldData.
        for col in self.shapes.keys():
            self.shapes[col]['plot'].setData(self.shapes[col]['time'],
                                             self.shapes[col]['data'])
            if not practice:
                self.shapes[col]['time'].clear()
                self.shapes[col]['data'].clear()
    updateRoiEditingLock(self)
    showOperationNotice(
        self,
        'ROI plot started' if self.plotting else 'ROI plot stopped',
        (
            'ROI intensity data collection and plotting are running.'
            if self.plotting
            else 'ROI intensity data collection and plotting have stopped.'
        ),
        level='info',
    )

def startPlotTimer(self):
    try:
        self.plot_timer.timeout.disconnect()
    except TypeError:
        logger.info('Plot timer had no previous timeout connection.')
    self.plot_timer.timeout.connect(lambda: updatePlots(self))
    if not self.plot_timer.isActive():
        self.plot_timer.start()

def stopPlotTimer(self):
    if hasattr(self, 'plot_timer') and self.plot_timer.isActive():
        self.plot_timer.stop()

def startPlotResultTimer(self):
    if not hasattr(self, 'plot_result_timer'):
        self.plot_result_timer = QTimer()
        self.plot_result_timer.setInterval(10)
    try:
        self.plot_result_timer.timeout.disconnect()
    except TypeError:
        logger.info('Plot result timer had no previous timeout connection.')
    self.plot_result_timer.timeout.connect(lambda: drainPlotResults(self))
    if not self.plot_result_timer.isActive():
        self.plot_result_timer.start()

def stopPlotResultTimer(self):
    if hasattr(self, 'plot_result_timer') and self.plot_result_timer.isActive():
        self.plot_result_timer.stop()

def startPlotProcess(self, rois=None):
    if getattr(self, 'plot_shm', None) is None or getattr(self, 'plot_shm_ids', None) is None:
        self.plot_process_pending = True
        return

    proc = getattr(self, 'plot_process', None)
    if proc is not None and proc.is_alive():
        startPlotResultTimer(self)
        return

    ctx = getattr(self, 'plot_process_ctx', None) or mp.get_context('spawn')
    self.plot_process_ctx = ctx

    if getattr(self, 'plot_task_queue', None) is None:
        self.plot_task_queue = ctx.Queue(maxsize=8)
    if getattr(self, 'plot_result_queue', None) is None:
        self.plot_result_queue = ctx.Queue()
    if getattr(self, 'plot_stop_event', None) is None:
        self.plot_stop_event = ctx.Event()

    self.plot_process = ctx.Process(
        target=mp_analysis.livedata_loop,
        args=(
            self.plot_task_queue,
            self.plot_result_queue,
            self.plot_stop_event,
            self.plot_shm.name,
            self.plot_shm_shape,
            self.plot_shm_dtype,
            self.plot_shm_slots,
            self.plot_shm_ids.name,
        ),
        name='FRHEEDLiveDataProcess',
    )
    self.plot_process.daemon = True
    self.plot_process.start()
    self.plot_analysis_active = True
    self.plot_process_pending = False
    startPlotResultTimer(self)

def stopPlotProcess(self):
    stopPlotResultTimer(self)

    stop_event = getattr(self, 'plot_stop_event', None)
    if stop_event is not None:
        stop_event.set()

    q = getattr(self, 'plot_task_queue', None)
    if q is not None:
        try:
            q.put_nowait(None)
        except Exception:
            logger.exception('Failed to send plot stop signal to worker queue.')

    proc = getattr(self, 'plot_process', None)
    if proc is not None:
        proc.join(timeout=1.5)
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=1.5)

    clearPlotFrameQueue(self)
    clearPlotResultQueue(self)

    for q in (getattr(self, 'plot_task_queue', None), getattr(self, 'plot_result_queue', None)):
        if q is not None:
            try:
                q.close()
                q.join_thread()
            except Exception:
                logger.exception('Failed to close plot queues.')

    self.plot_process = None
    self.plot_process_ctx = None
    self.plot_task_queue = None
    self.plot_result_queue = None
    self.plot_stop_event = None
    self.plot_analysis_active = False
    self.plot_process_pending = False
    teardownPlotSharedMemory(self)

def ensurePlotSharedMemory(self, frame):
    if frame is None:
        return False

    shape = tuple(frame.shape)
    dtype = np.dtype(frame.dtype)

    if (getattr(self, 'plot_shm', None) is not None
            and getattr(self, 'plot_shm_shape', None) == shape
            and getattr(self, 'plot_shm_dtype', None) == dtype.str):
        return True

    stopPlotProcess(self)

    slots = max(2, int(getattr(self, 'plot_shm_slots', 4)))
    self.plot_shm_slots = slots
    buf_size = int(np.prod((slots,) + shape)) * dtype.itemsize
    self.plot_shm = shared_memory.SharedMemory(create=True, size=buf_size)
    self.plot_shm_shape = shape
    self.plot_shm_dtype = dtype.str
    self.plot_shm_array = np.ndarray((slots,) + shape, dtype=dtype, buffer=self.plot_shm.buf)

    ids_size = slots * np.dtype(np.int64).itemsize
    self.plot_shm_ids = shared_memory.SharedMemory(create=True, size=ids_size)
    self.plot_shm_id_array = np.ndarray((slots,), dtype=np.int64, buffer=self.plot_shm_ids.buf)
    self.plot_shm_id_array[:] = -1
    self.plot_frame_counter = 0

    return True

def teardownPlotSharedMemory(self):
    shm = getattr(self, 'plot_shm', None)
    ids = getattr(self, 'plot_shm_ids', None)

    for block in (shm, ids):
        if block is None:
            continue
        try:
            block.close()
        except Exception:
            logger.info('Plot shared memory block already closed.')
        try:
            block.unlink()
        except Exception:
            logger.info('Plot shared memory block already unlinked.')

    self.plot_shm = None
    self.plot_shm_ids = None
    self.plot_shm_array = None
    self.plot_shm_id_array = None
    self.plot_shm_shape = None
    self.plot_shm_dtype = None

def clearPlotResultQueue(self):
    q = getattr(self, 'plot_result_queue', None)
    if q is None:
        return
    while True:
        try:
            q.get_nowait()
        except queue.Empty:
            break

def drainPlotResults(self, max_items: int = 50):
    q = getattr(self, 'plot_result_queue', None)
    if q is None:
        return
    for _ in range(max_items):
        try:
            payload = q.get_nowait()
        except queue.Empty:
            break
        if payload is None:
            continue
        frame_id = payload.get('frame_id')
        latest_frame_id = getattr(self, 'plot_latest_frame_id', -1)
        stale_cutoff = latest_frame_id - max(1, int(getattr(self, 'plot_shm_slots', 4)))
        if frame_id is not None and latest_frame_id >= 0 and int(frame_id) < stale_cutoff:
            continue
        self.append_plot_points(payload)

def updateFFTButtonIcon(self):
    button = getattr(self, 'fftButton', None)
    if button is None:
        return

    button.setIcon(scientific_icon(ScientificIcon.FFT_SPECTRUM))
    button.setIconSize(QSize(18, 18))

def toggleFFT(self):
    updateFFTButtonIcon(self)
    if self.fftButton.isChecked():
        startFFTProcess(self)
        startFFTTimer(self)
        scheduleFFT(self)
    else:
        stopFFTTimer(self)
        stopFFTProcess(self)
    updateFFTButtonIcon(self)
    updateRoiEditingLock(self)
    active = self.fftButton.isChecked()
    showOperationNotice(
        self,
        'FFT started' if active else 'FFT stopped',
        (
            'The live FFT spectrum is running.'
            if active
            else 'The live FFT spectrum has stopped.'
        ),
        level='info',
    )

def startFFTResultTimer(self):
    if not hasattr(self, 'fft_result_timer'):
        self.fft_result_timer = QTimer()
        self.fft_result_timer.setInterval(30)
    try:
        self.fft_result_timer.timeout.disconnect()
    except TypeError:
        logger.info('FFT result timer had no previous timeout connection.')
    self.fft_result_timer.timeout.connect(lambda: drainFFTResults(self))
    if not self.fft_result_timer.isActive():
        self.fft_result_timer.start()

def stopFFTResultTimer(self):
    if hasattr(self, 'fft_result_timer') and self.fft_result_timer.isActive():
        self.fft_result_timer.stop()

def startFFTProcess(self):
    proc = getattr(self, 'fft_process', None)
    if proc is not None and proc.is_alive():
        startFFTResultTimer(self)
        return

    ctx = mp.get_context('spawn')
    stopFFTProcess(self)
    self.fft_task_queue = ctx.Queue(maxsize=1)
    self.fft_result_queue = ctx.Queue()
    self.fft_stop_event = ctx.Event()
    self.fft_process = ctx.Process(
        target=mp_analysis.fft_loop,
        args=(self.fft_task_queue, self.fft_result_queue, self.fft_stop_event),
        name='FRHEEDFFTProcess',
    )
    self.fft_process.daemon = True
    self.fft_process.start()
    startFFTResultTimer(self)

def stopFFTProcess(self):
    stopFFTResultTimer(self)

    stop_event = getattr(self, 'fft_stop_event', None)
    if stop_event is not None:
        stop_event.set()

    q = getattr(self, 'fft_task_queue', None)
    if q is not None:
        try:
            q.put_nowait(None)
        except Exception:
            logger.exception('Failed to send FFT stop signal to worker queue.')

    proc = getattr(self, 'fft_process', None)
    if proc is not None:
        proc.join(timeout=1.5)
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=1.5)

    clearFFTTaskQueue(self)
    clearFFTResultQueue(self)

    for q in (getattr(self, 'fft_task_queue', None), getattr(self, 'fft_result_queue', None)):
        if q is not None:
            try:
                q.close()
                q.join_thread()
            except Exception:
                logger.exception('Failed to close FFT queues.')

    self.fft_process = None
    self.fft_task_queue = None
    self.fft_result_queue = None
    self.fft_stop_event = None
    self.fft_job_pending = False
    self.fft_pending_job_id = None

def clearFFTTaskQueue(self):
    q = getattr(self, 'fft_task_queue', None)
    if q is None:
        return
    while True:
        try:
            q.get_nowait()
        except queue.Empty:
            break

def clearFFTResultQueue(self):
    q = getattr(self, 'fft_result_queue', None)
    if q is None:
        return
    while True:
        try:
            q.get_nowait()
        except queue.Empty:
            break

def drainFFTResults(self, max_items: int = 20):
    q = getattr(self, 'fft_result_queue', None)
    if q is None:
        return
    updated = False
    for _ in range(max_items):
        try:
            payload = q.get_nowait()
        except queue.Empty:
            break
        if not payload:
            continue
        job_id = payload.get('job_id')
        if job_id is not None:
            job_id = int(job_id)
            if getattr(self, 'fft_pending_job_id', None) == job_id:
                self.fft_job_pending = False
                self.fft_pending_job_id = None
            latest_result_job_id = getattr(self, 'fft_latest_result_job_id', -1)
            if latest_result_job_id >= 0 and job_id < latest_result_job_id:
                continue
            self.fft_latest_result_job_id = job_id

        for item in payload.get('results', []):
            color = item.get('color')
            freq = item.get('freq')
            psd = item.get('psd')
            if color not in self.shapes or freq is None or psd is None:
                continue
            self.shapes[color]['fft_freq'] = np.asarray(freq, dtype=float)
            self.shapes[color]['fft_psd'] = np.asarray(psd, dtype=float)
            setFFTLineData(self, color)
            updated = True
    if updated and getattr(self, 'fft_plot_display_enabled', True):
        self.fftPlotAxes.update()

def startFFTTimer(self):
    if not hasattr(self, 'fft_timer'):
        self.fft_timer = QTimer()
        self.fft_timer.setInterval(200)
    try:
        self.fft_timer.timeout.disconnect()
    except TypeError:
        logger.info('FFT timer had no previous timeout connection.')
    self.fft_timer.timeout.connect(lambda: scheduleFFT(self))
    if not self.fft_timer.isActive():
        self.fft_timer.start()

def stopFFTTimer(self):
    if hasattr(self, 'fft_timer') and self.fft_timer.isActive():
        self.fft_timer.stop()

def setPlotDisplayLimit(self, value):
    self.plot_max_display_points = int(value)
    configureLivePlotDownsampling(self)
    if self.plotting and getattr(self, 'live_plot_display_enabled', True):
        updatePlots(self)

def clearLivePlotDisplay(self):
    for shape in self.shapes.values():
        shape['plot'].setData([], [])
        shape['filtered'].setData([], [])
    self.livePlotAxes.update()

def setLivePlotDisplayEnabled(self, enabled):
    self.live_plot_display_enabled = bool(enabled)
    if self.live_plot_display_enabled:
        if self.plotting:
            updatePlots(self)
    else:
        clearLivePlotDisplay(self)

def resetPlotAutoRange(self, plot=None):
    if plot is not None:
        plots = [plot]
    else:
        plots = [
            getattr(self, 'livePlotAxes', None),
            getattr(self, 'fftPlotAxes', None),
            ]

    for axes in plots:
        if axes is None:
            continue
        try:
            axes.enableAutoRange()
            axes.update()
        except Exception:
            logger.info('Auto-range unavailable for plot.')

def resetPlotAxisAutoRange(self, plot, axis):
    if plot is None:
        return
    try:
        plot.enableAutoRange(axis=axis)
        plot.update()
    except Exception:
        logger.info('{}-axis auto-range unavailable for plot.', str(axis).upper())

def setFFTDisplayLimit(self, value):
    self.fft_max_display_points = int(value)
    configureFFTDownsampling(self)
    if getattr(self, 'fft_plot_display_enabled', True):
        updateFFTDisplay(self)

def clearFFTDisplay(self):
    for shape in self.shapes.values():
        shape['fftline'].setData([], [])
    self.fftPlotAxes.update()

def clearFFTData(self):
    clearFFTTaskQueue(self)
    clearFFTResultQueue(self)
    for shape in self.shapes.values():
        shape['fft_freq'] = None
        shape['fft_psd'] = None
        shape['fftline'].setData([], [])
    self.fft_latest_job_id = -1
    self.fft_latest_result_job_id = -1
    self.fft_job_pending = False
    self.fft_pending_job_id = None
    self.fftPlotAxes.update()

def setFFTDisplayEnabled(self, enabled):
    self.fft_plot_display_enabled = bool(enabled)
    if self.fft_plot_display_enabled:
        updateFFTDisplay(self)
    else:
        clearFFTDisplay(self)

def setFFTLineData(self, color):
    if color not in self.shapes:
        return

    if not getattr(self, 'fft_plot_display_enabled', True):
        return

    freq = self.shapes[color].get('fft_freq')
    psd = self.shapes[color].get('fft_psd')
    line = self.shapes[color]['fftline']
    if freq is None or psd is None:
        line.setData([], [])
        return

    freq_arr, psd_arr = utils.equalizeDataLengths(freq, psd)
    freq_arr = np.asarray(freq_arr, dtype=float)
    psd_arr = np.asarray(psd_arr, dtype=float)
    was_empty = True
    try:
        was_empty = line._x.size == 0
    except AttributeError:
        logger.info('FFT line state missing _x array.')
    configurePlotDataItem(
        line,
        getattr(self, 'fft_max_display_points', 5000),
        self.fftPlotAxes,
    )

    line.setData(freq_arr, psd_arr)
    if line not in self.fftPlotAxes.listDataItems():
        self.fftPlotAxes.addItem(line)
    if was_empty and freq_arr.size and psd_arr.size:
        try:
            self.fftPlotAxes.enableAutoRange()
        except Exception:
            logger.info('FFT plot auto-range unavailable during update.')

def updateFFTDisplay(self):
    for color in self.shapes.keys():
        setFFTLineData(self, color)
    self.fftPlotAxes.update()

def clearPlotFrameQueue(self):
    q = getattr(self, 'plot_task_queue', None)
    if q is None:
        return
    while True:
        try:
            q.get_nowait()
        except queue.Empty:
            break

def _compact_rois(rois):
    compact = []
    for roi in rois:
        bounds = roi.get('bounds')
        color = roi.get('color')
        if bounds is None or color is None:
            continue
        compact.append({
            'color': color,
            'bounds': bounds,
            'size': roi.get('size', 0),
            'plotnum': roi.get('plotnum', 0),
        })
    return compact

def buildPlotTasks(self, rois):
    tasks = []

    for roi in rois:
        color = roi.get('color')
        bounds = roi.get('bounds')
        if color is None or bounds is None:
            continue

        tasks.append({
            'color': color,
            'bounds': bounds,
            'roi_size': max(1, int(roi.get('size', 1))),
            'mode': getattr(self, 'plot_mode', 'sum'),
            'offset': getattr(self, 'plot_offset', 0),
            'plotnum': int(roi.get('plotnum', 0)),
        })
    return tasks

def _plot_time_for_packet(self, packet):
    plotstart_monotonic = getattr(self, 'plotstart_monotonic', None)
    packet_time = getattr(packet, 'timestamp_monotonic', None)
    if plotstart_monotonic is not None and packet_time is not None:
        return (float(packet_time) - float(plotstart_monotonic)) * simulationTimeMultiplier(self)
    return getPlotElapsedTime(self)

def enqueuePlotFrame(self, frame):
    if not self.plotting or not self.liveplotButton.isChecked():
        return

    if isinstance(frame, frame_pipeline.CameraFrame):
        packet = frame
    else:
        packet = frame_pipeline.CameraFrame(frame_id=-1, frame=frame)

    try:
        analysis_frame = frame_pipeline.ensure_grayscale(packet.frame)
    except Exception:
        logger.exception("Failed to convert plot frame to grayscale.")
        return

    if not ensurePlotSharedMemory(self, analysis_frame):
        return

    frame_shape = analysis_frame.shape[:2]
    if (self.plot_roi_cache_dirty
            or self.plot_roi_cache_shape != frame_shape):
        rois = refreshPlotRoiCache(self, frame_shape)
    else:
        rois = self.plot_roi_cache
    rois = _compact_rois(rois)
    if not rois:
        stopPlotProcess(self)
        return

    startPlotProcess(self, rois)

    frame_view = analysis_frame
    if frame_view.dtype != self.plot_shm_array.dtype:
        frame_view = frame_view.astype(self.plot_shm_array.dtype, copy=False)
    if not frame_view.flags['C_CONTIGUOUS']:
        frame_view = np.ascontiguousarray(frame_view)

    slot = int(self.plot_frame_counter % self.plot_shm_slots)
    source_frame_id = getattr(packet, 'frame_id', -1)
    if source_frame_id is None or int(source_frame_id) < 0:
        source_frame_id = int(self.plot_frame_counter)
    frame_id = int(source_frame_id)
    self.plot_shm_array[slot] = frame_view
    self.plot_shm_id_array[slot] = frame_id
    self.plot_frame_counter += 1

    tasks = buildPlotTasks(self, rois)
    if not tasks:
        return

    self.plot_latest_frame_id = frame_id
    q = getattr(self, 'plot_task_queue', None)
    if q is None:
        return

    payload = {
        'type': 'roi_tasks',
        'slot': slot,
        'frame_id': frame_id,
        'source_frame_id': getattr(packet, 'frame_id', None),
        'camera_frame_id': getattr(packet, 'camera_frame_id', None),
        'timestamp_wall': getattr(packet, 'timestamp_wall', None),
        'timestamp_monotonic': getattr(packet, 'timestamp_monotonic', None),
        'camera_timestamp_raw': getattr(packet, 'camera_timestamp_raw', None),
        'camera_timestamp_seconds': getattr(packet, 'camera_timestamp_seconds', None),
        'camera_type': getattr(packet, 'camera_type', ''),
        'camera_serial': getattr(packet, 'camera_serial', ''),
        'pixel_format': getattr(packet, 'pixel_format', ''),
        'metadata': getattr(packet, 'metadata', {}),
        'plot_time': _plot_time_for_packet(self, packet),
        'plotstart': getattr(self, 'plotstart', None),
        'tasks': tasks,
    }
    try:
        q.put_nowait(payload)
    except queue.Full:
        # Queue is full; try once to drain old tasks then retry
        clearPlotFrameQueue(self)
        try:
            q.put_nowait(payload)
        except queue.Full:
            logger.info('Plot task queue full; dropping frame payload.')

def _shape_bounds(shape):
    rect = shape.get('source_rect') or shape.get('rect')
    if rect is not None:
        coords = rect.normalized().getCoords()
        return coords[0], coords[1], coords[2], coords[3]

    tl = shape.get('top left')
    br = shape.get('bottom right')
    if None in [tl, br]:
        return None
    return tl.x(), tl.y(), br.x(), br.y()

def refreshPlotRoiCache(self, frame_shape=None):
    rois = []
    plotnum = 0
    for col, shape in self.shapes.items():
        source_rect = _ensure_source_rect(self, shape)
        bounds = _rect_bounds(source_rect) if source_rect is not None else _shape_bounds(shape)
        if bounds is None:
            continue

        x1, y1, x2, y2 = bounds
        xmin, xmax = sorted((int(x1), int(x2)))
        ymin, ymax = sorted((int(y1), int(y2)))
        if frame_shape is not None:
            height, width = frame_shape[:2]
            xmin = max(0, min(xmin, width))
            xmax = max(0, min(xmax, width))
            ymin = max(0, min(ymin, height))
            ymax = max(0, min(ymax, height))
        if xmin >= xmax or ymin >= ymax:
            continue

        rois.append({
            'color': col,
            'slice': (slice(ymin, ymax), slice(xmin, xmax)),
            'bounds': (xmin, ymin, xmax, ymax),
            'size': (xmax - xmin) * (ymax - ymin),
            'plotnum': plotnum,
        })
        plotnum += 1

    self.plot_roi_cache = rois
    self.plot_roi_cache_shape = frame_shape[:2] if frame_shape is not None else None
    self.plot_roi_cache_dirty = False
    return rois

def _sum_from_integral(integral, bounds):
    xmin, ymin, xmax, ymax = bounds
    return (
        integral[ymax, xmax]
        - integral[ymin, xmax]
        - integral[ymax, xmin]
        + integral[ymin, xmin]
    )

def _should_use_integral(frame, rois):
    if len(rois) > 2:
        return True
    total_area = sum(roi['size'] for roi in rois)
    return total_area > frame.size * 0.05

def _plot_pixel_width(plot_widget):
    if plot_widget is None:
        return 1.0

    try:
        width = float(plot_widget.getViewBox().width())
    except Exception:
        width = 0.0

    if width <= 0:
        try:
            width = float(plot_widget.width())
        except Exception:
            width = 0.0

    return max(width, 1.0)

def configurePlotDataItem(item, max_display_points, plot_widget):
    if item is None:
        return

    try:
        item.setClipToView(True)
    except AttributeError:
        logger.info('PlotDataItem does not support clipToView.')

    try:
        item.setSkipFiniteCheck(True)
    except AttributeError:
        logger.info('PlotDataItem does not support skipFiniteCheck.')

    try:
        item.opts['antialias'] = False
    except AttributeError:
        logger.info('PlotDataItem opts missing antialias field.')

    if max_display_points is None or int(max_display_points) <= 0:
        item.setDownsampling(ds=1, auto=False, method='peak')
        return

    target_points = max(1.0, float(max_display_points))
    item.opts['autoDownsampleFactor'] = max(
        1.0,
        target_points / _plot_pixel_width(plot_widget),
    )
    item.setDownsampling(ds=1, auto=True, method='peak')

def configureLivePlotDownsampling(self):
    limit = getattr(self, 'plot_max_display_points', 5000)
    for shape in self.shapes.values():
        configurePlotDataItem(shape.get('plot'), limit, self.livePlotAxes)
        configurePlotDataItem(shape.get('filtered'), limit, self.livePlotAxes)

def configureFFTDownsampling(self):
    limit = getattr(self, 'fft_max_display_points', 5000)
    for shape in self.shapes.values():
        configurePlotDataItem(shape.get('fftline'), limit, self.fftPlotAxes)

def simulationTestModeEnabled(self):
    try:
        return (
            self.enableSimulationButton.isChecked()
            and self.simulationTestModeCheckbox.isChecked()
        )
    except AttributeError:
        logger.info('Simulation test mode controls are unavailable.')
        return False

def simulationTimeMultiplier(self):
    if not simulationTestModeEnabled(self):
        return 1.0
    try:
        return max(1.0, float(self.simulationTimeSpeedSpinbox.value()))
    except AttributeError:
        logger.info('Simulation time speed control unavailable; using 1.0x.')
        return 1.0

def getPlotElapsedTime(self):
    plotstart_monotonic = getattr(self, 'plotstart_monotonic', None)
    if plotstart_monotonic is not None:
        return (time.perf_counter() - plotstart_monotonic) * simulationTimeMultiplier(self)
    plotstart = getattr(self, 'plotstart', None)
    if plotstart is None:
        return 0.0
    elapsed = time.time() - plotstart
    return elapsed * simulationTimeMultiplier(self)

def getSimulationElapsedTime(self):
    origin = getattr(self, 'simulation_time_origin', None)
    if origin is None:
        origin = time.time()
        self.simulation_time_origin = origin
    elapsed = time.time() - origin
    return elapsed * simulationTimeMultiplier(self)

def calculateIntensities(
        self, 
        finished, 
        plotdata,
        mode: str = 'sum', 
        offset: int = 0,
        **kwargs):
    self.plot_analysis_active = True
    mode = getattr(self, 'plot_mode', mode)
    offset = getattr(self, 'plot_offset', offset)
    try:
        while self.plotting:
            if not self.liveplotButton.isChecked():
                time.sleep(0.01)
                continue

            q = getattr(self, 'plot_frame_queue', None)
            if q is None:
                time.sleep(0.01)
                continue

            try:
                frame_payload = q.get(timeout=0.05)
            except queue.Empty:
                continue

            if isinstance(frame_payload, frame_pipeline.CameraFrame):
                packet = frame_payload
                metadata = packet.analysis_metadata()
                frame = frame_pipeline.ensure_grayscale(packet.frame)
            else:
                packet = None
                metadata = {}
                frame = frame_pipeline.ensure_grayscale(frame_payload)

            frame_shape = frame.shape[:2]
            if (self.plot_roi_cache_dirty
                    or self.plot_roi_cache_shape != frame_shape):
                rois = refreshPlotRoiCache(self, frame_shape)
            else:
                rois = self.plot_roi_cache
            if not rois:
                continue

            t = _plot_time_for_packet(self, packet) if packet is not None else getPlotElapsedTime(self)
            points = {}
            integral = None
            if _should_use_integral(frame, rois):
                integral = cv2.integral(frame, sdepth=cv2.CV_64F)

            for roi in rois:
                if integral is not None:
                    cts = _sum_from_integral(integral, roi['bounds'])
                else:
                    cts = np.sum(frame[roi['slice']])

                if mode == 'average':
                    value = cts / max(roi['size'], 1)
                else:
                    value = cts
                points[roi['color']] = value + offset * roi['plotnum']

            if points:
                payload = {'t': t, 'points': points}
                payload.update(metadata)
                plotdata.emit(payload)
    finally:
        self.plot_analysis_active = False
    finished.emit()

def updatePlots(
        self, 
        finished=None, 
        timespan: 
        float = None, 
        scrolling: bool = False,
        filtering: bool = None,
        window: int = None,
        **kwargs
        ):
    if not self.plotting:
        if finished is not None:
            finished.emit()
        return

    if timespan is None:
        timespan = getattr(self, 'plot_visible_timespan', 5.0)
    if filtering is None:
        filtering = getattr(self, 'plot_filtering', True)
    if window is None:
        window = getattr(self, 'plot_filter_window', 11)
    configureLivePlotDownsampling(self)

    numplots = sum(1 for col in self.shapes if self.shapes[col]['data'])
    self.fftButton.setEnabled(numplots > 0)
    updateFFTButtonIcon(self)

    if not getattr(self, 'live_plot_display_enabled', True):
        if finished is not None:
            finished.emit()
        return

    for col in self.shapes.keys():
        t = self.shapes[col]['time']
        data = self.shapes[col]['data']

        if not t or not data:
            self.shapes[col]['plot'].setData([], [])
            self.shapes[col]['filtered'].setData([], [])
            continue

        if not len(data) == len(t):
            min_l = min(len(data), len(t))
            t = t[:min_l]
            data = data[:min_l]

        t_arr = np.asarray(t, dtype=float)
        data_arr = np.asarray(data, dtype=float)
        x_axis_auto = True
        if hasattr(self.livePlotAxes, 'isAxisAuto'):
            x_axis_auto = self.livePlotAxes.isAxisAuto('x')
        if scrolling and x_axis_auto:
            if t_arr[-1] > timespan:
                pos = int(np.searchsorted(t_arr, t_arr[-1] - timespan, side='left'))
                self.livePlotAxes.setXRange(t_arr[pos], t_arr[-1], padding=0, manual=False)
            elif numplots <= 1:
                self.livePlotAxes.setXRange(0, max(t_arr[-1], 1e-3), padding=0, manual=False)

        if len(data_arr) > 2*window and filtering:
            filt = signal.savgol_filter(
                            x=data_arr,
                            window_length=window,
                            polyorder=3
                            )
            self.shapes[col]['filtered'].setData(
                                        t_arr[:-window],
                                        filt[:-window]
                                        )
        else:
            self.shapes[col]['filtered'].setData([], [])

        self.shapes[col]['plot'].setData(t_arr, data_arr)

    self.livePlotAxes.update()

    if finished is not None:
        finished.emit()
        
def activeSignalPlot(self):
    tabs = getattr(self, 'OscillationTabs', None)
    old_page = getattr(self, 'tabOldData', None)
    if tabs is not None and tabs.currentWidget() is old_page:
        old_tabs = getattr(self, 'oldDataTabs', None)
        page = old_tabs.currentWidget() if old_tabs is not None else None
        return getattr(page, 'plotAxes', None)
    return getattr(self, 'livePlotAxes', None)


def updateOldDataEmptyState(self):
    stack = getattr(self, 'oldDataStack', None)
    tabs = getattr(self, 'oldDataTabs', None)
    empty_page = getattr(self, 'oldDataEmptyPage', None)
    if stack is None or tabs is None or empty_page is None:
        return
    stack.setCurrentWidget(tabs if tabs.count() else empty_page)


def removeStoredDataTab(self, index):
    tabs = getattr(self, 'oldDataTabs', None)
    if tabs is None:
        return
    tabs.removeTab(index)
    updateOldDataEmptyState(self)
    sync = getattr(self, 'syncLivePlotAutoButtons', None)
    if callable(sync):
        sync()


def storeData(self, shapes: dict):
    dataset = {}
    for color, shape in shapes.items():
        t = shape.get('time', ())
        data = shape.get('data', ())
        count = min(len(t), len(data))
        if count <= 0:
            continue

        t_array = np.asarray(t[:count], dtype=float).copy()
        data_array = np.asarray(data[:count], dtype=float).copy()
        finite = np.isfinite(t_array) & np.isfinite(data_array)
        if not finite.any():
            continue
        t_array = np.ascontiguousarray(t_array[finite])
        data_array = np.ascontiguousarray(data_array[finite])
        t_array.setflags(write=False)
        data_array.setflags(write=False)
        dataset[color] = {'time': t_array, 'data': data_array}

    if not dataset:
        updateOldDataEmptyState(self)
        return None

    new_entry = str(len(self.stored_data) + 1)
    self.stored_data[new_entry] = dataset
    return new_entry


def plotStoredData(self, dataset_key=None):
    # Make sure there is actually stored data to plot
    dataset_list = [x for x in self.stored_data.keys()]
    if not dataset_list:
        updateOldDataEmptyState(self)
        return None

    dataset_key = str(dataset_key or dataset_list[-1])
    dataset = self.stored_data.get(dataset_key)
    if not dataset:
        updateOldDataEmptyState(self)
        return None
    
    # Make a new tab for plotting the data
    axes = addtab.addPlotTab(
        self,
        self.oldDataTabs,
        dataset_key=dataset_key,
    )
    updateOldDataEmptyState(self)
    register = getattr(self, 'registerLivePlotAxes', None)
    if callable(register):
        register(axes)
    
    # Enable cursor tracking for the new axes
    utils.sendCursorPos(self, axes)
    
    # Enable addition of vertical lines
    utils.sendClickPos(self, axes)
    
    # Format the axes
    utils.formatPlots(axes)
    
    # Add plot to the axes
    plots = utils.addPlots(axes)
    
    # Plot all stored lines in the dataset
    for color, series in dataset.items():
        plot = plots.get(color)
        if plot is None:
            continue
        t = series['time']
        data = series['data']
        if t.size and data.size:
            plot.setData(t, data)
    # Autoscale the plot to show all data
    axes.enableAutoRange()
    axes.update()
    sync = getattr(self, 'syncLivePlotAutoButtons', None)
    if callable(sync):
        sync()
    return axes

def scheduleFFT(self, rate: float = None):
    drainFFTResults(self)

    if rate is not None and rate > 0:
        wait = utils.rateLimiter(rate)
        if not wait:
            return

    fft_button = getattr(self, 'fftButton', None)
    if fft_button is not None and not fft_button.isChecked():
        return

    q = getattr(self, 'fft_task_queue', None)
    proc = getattr(self, 'fft_process', None)
    if q is None or proc is None or not proc.is_alive():
        startFFTProcess(self)
        q = getattr(self, 'fft_task_queue', None)
        if q is None:
            return

    if getattr(self, 'fft_job_pending', False):
        return

    items = []
    for col in self.shapes.keys():
        t = np.array(self.shapes[col]['time'], copy=True)
        data = np.array(self.shapes[col]['data'], copy=True)
        if t.size > 0 and data.size > 0:
            items.append({'color': col, 'time': t, 'data': data})

    if not items:
        return

    job_id = int(getattr(self, 'fft_job_counter', 0))
    try:
        q.put_nowait({'job_id': job_id, 'items': items})
    except queue.Full:
        logger.info('FFT task queue full; skipping FFT job {}.', job_id)
        return

    self.fft_job_counter = job_id + 1
    self.fft_latest_job_id = job_id
    self.fft_job_pending = True
    self.fft_pending_job_id = job_id

def liveFFT(self, finished, rate: float = None, **kwargs):
    scheduleFFT(self, rate=rate)
    finished.emit()
                
def calculateFFT(self, x, y, line):
    # Make sure data exists in the dictionary
    if not x or not y or line is None:
        return None, None
    
    # Equalize data lengths
    x, y = utils.equalizeDataLengths(x, y)
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.size < 2 or y.size < 2:
        return None, None
    
    # Create evenly-spaced list of sample points 
    numsamples = len(x)
    samplespacing = (x[-1] - x[0]) / max(numsamples - 1, 1)
    if samplespacing <= 0:
        return None, None
    
    # Generate array of frequencies
    try:
        freq = np.fft.rfftfreq(numsamples, d=samplespacing)
    except Exception:
        logger.exception('Failed to compute FFT frequency bins.')
        return None, None
    
    # Remove DC signal from the y-data
    y = y - np.mean(y)
    
    # Apply Hanning filter to smooth edge discontinuities
    window = np.hanning(numsamples)
    if len(y) != len(window):
        return None, None
    hann = y*window

    # Calculate real FFT
    fftdata = np.fft.rfft(hann)
    
    # Normalize FFT data
    psd = abs(fftdata)**2/(np.abs(hann)**2).sum()
    psd = (psd*2)**0.5
    
    # Sometimes the arrays can become different lengths and throw errors
    freq, psd = utils.equalizeDataLengths(freq, psd)
    
    if not getattr(self, 'fft_plot_display_enabled', True):
        return freq, psd

    configurePlotDataItem(
        line,
        getattr(self, 'fft_max_display_points', 5000),
        self.fftPlotAxes,
    )

    # Add the data to the provided line plot
    line.setData(
        np.asarray(freq, dtype=float),
        np.asarray(psd, dtype=float)
        )
    
    if line not in self.fftPlotAxes.listDataItems():
        self.fftPlotAxes.addItem(line)
    self.fftPlotAxes.update()
    
    return freq, psd

def findPeaks(
    self, 
    plot,
    data,
    plottype: str = 'FFT',
    filtering: bool = False,
    method: str = 'savitzky-golay',
    **kwargs):
    
    if filtering:
        logger.info("Peak filter path is not implemented in this build.")
    
    # Find peaks
        # peaks, props = signal.find_peaks(
        #                             x = data,
        #                             height = np.mean(psd),
        #                             prominence = 4
        #                             )

    # # Add lines for every peak
    # for peak in peaks:
    #     # Create a vertical, movable line at the click x position
    #     vline = pg.InfiniteLine()
    #     vline.setMovable(True)
    
    #     # Define the normal (non-hovered) line style
    #     normal = pg.mkPen((255, 241, 157), width=1.0)
    #     vline.setPen(normal)
        
    #     # Define the hovered line style
    #     hover = pg.mkPen((255, 241, 157), width=1.5)
    #     vline.setHoverPen(hover)
        
        # # Add the line to the plot at the peak position
        # vline.setPos(freq[peak])
        # self.fftPlotAxes.addItem(vline)

def filterData(
        self, 
        data, 
        window: int = 21, 
        method: str = 'savitzky-golay', 
        **kwargs):
    # Savitzky-Golay filter removes high-frequency noise
    if method == 'savitzky-golay':
        data = signal.savgol_filter(
                            x = data, 
                            window_length = 101, 
                            polyorder = 3
                            )
    # A mmedian 
    if method == 'butter':
        data = signal.medfilt(data)
        b, a = signal.butter(6, 0.1)
        data = signal.filtfilt(b, a, data)
        
    return data

def addVerticalLine(self, event, plot, **kwargs):
    # Accept the event so other slots don't connect to it
    if hasattr(event, 'accept'):
        event.accept()
    else:
        try:
            event.handled = True
        except Exception:
            logger.opt(exception=True).debug('Failed to mark event as handled.')
    
    # Transform the click position from pixels to plot coordinates
    if hasattr(plot, 'mapEventToView'):
        pos = plot.mapEventToView(event)
    else:
        pos = event.scenePos()
        pos = plot.plotItem.vb.mapSceneToView(pos)
    x = pos.x()
    
    # Get the number of current vlines in this plot
    name = plot.objectName()
    numlines = 0
    if not name in self.vlines:
        self.vlines[name] = {}
    else:
        numlines = len(self.vlines[name].keys())
        # Delete the lines by shift clicking
        if eventHasShiftModifier(event):
            for line in self.vlines[name].values():
                plot.removeItem(line)
            self.vlines[name] = {}
            # Get the frequency label for showing the results of calculation
            try:
                freqlabel = '{}FreqLabel'.format(name.strip('Axes'))
                freqlabel = self.findChild(QLabel, freqlabel)
                freqlabel.setText('')
            except Exception:
                logger.opt(exception=True).debug('Failed to clear frequency label for plot {}.', name)
                return
            return

    # Create a vertical, movable line at the click x position
    vline = pg.InfiniteLine(pos=x, angle=90)
    vline.setMovable(True)

    # Define the normal (non-hovered) line style
    normal = pg.mkPen((255, 241, 157), width=1.0)
    vline.setPen(normal)
    
    # Define the hovered line style
    hover = pg.mkPen((255, 241, 157), width=1.5)
    vline.setHoverPen(hover)
    
    # Add the line to the plot
    plot.addItem(vline)
    
    # Set the name of the line so it can be removed later
    numlines += 1
    vline.setName(str(numlines))
    
    # Remove the oldest line if there are already 2 lines on the plot
    if numlines > 2:
        lines = [line for line in self.vlines[name].keys()]
        plot.removeItem(self.vlines[name][lines[0]])
        self.vlines[name][lines[0]] = self.vlines[name][lines[1]]
        self.vlines[name][lines[1]] = vline
    else:
        self.vlines[name][str(numlines)] = vline
        if numlines == 1:
            return
     
    # Update the manually calculated frequency
    manualFreqCalc(self, plot)
    
    # Connect the vline moved signal to the manual frequency calculation slot
    vline.sigDragged.connect(lambda: manualFreqCalc(self, plot))

def manualFreqCalc(self, plot):
    # Calculate the frequency based on the number of peaks selected and the
    # distance between the two vertical lines
    plotname = plot.objectName()
    name = plotname.strip('Axes')
    
    # Get the spinbox object
    try:
        numpeaks = f'{name}NumPeaks'
        numpeaks = self.findChild(QtWidgets.QSpinBox, numpeaks)
    except Exception:
        logger.opt(exception=True).debug('Failed to locate peak count control for plot {}.', name)
        return
    
    # Get the frequency label for showing the results of calculation
    try:
        freqlabel = f'{name}FreqLabel'
        freqlabel = self.findChild(QLabel, freqlabel)
    except Exception:
        logger.opt(exception=True).debug('Failed to locate frequency label for plot {}.', name)
        return
    
    # Get the number of peaks between points
    peaks = numpeaks.value()
    
    # Exit if there are no vertical lines on the current plot
    if plotname not in self.vlines:
        return
    
    # Get the position of both lines
    values = [line.value() for line in self.vlines[plotname].values()]
    if len(values) < 2:
        return
    
    # Calculate the frequency and prevent divide by zero error
    freq = peaks/max((abs(values[0]-values[1])), 1e-3)
    freqlabel.setText(formatPlotMetric(freq, 'Hz', decimals=3))

def getCursorPos(self, event, plot, **kwargs):
    if hasattr(plot, 'mapEventToView'):
        pos = plot.mapEventToView(event)
    else:
        pos = plot.plotItem.vb.mapSceneToView(event)
    axesname = plot.objectName()
    name = axesname.strip('Axes')

    try:
        tequals_name = f'{name}TEqualsLabel'
        tequals = self.findChild(QLabel, tequals_name)
        tequals.setText('t  =  ')
    except Exception:
        logger.opt(exception=True).debug('Failed to update label {}.', tequals_name)
    
    try:
        tlabel_name = f'{name}TLabel'
        tlabel = self.findChild(QLabel, tlabel_name)
        tlabel.setText(formatPlotMetric(pos.x(), 's', decimals=2))
    except Exception:
        logger.opt(exception=True).debug('Failed to update label {}.', tlabel_name)
    
    try:
        flabel_name = f'{name}FLabel'
        flabel = self.findChild(QLabel, flabel_name)
        flabel.setText(formatPlotMetric(pos.x(), 'Hz', decimals=2))
    except Exception:
        logger.opt(exception=True).debug('Failed to update label {}.', flabel_name)
    
    return pos

def eventHasShiftModifier(event):
    modifiers = None
    if hasattr(event, 'modifiers'):
        modifiers = event.modifiers
        if callable(modifiers):
            try:
                modifiers = modifiers()
            except TypeError:
                logger.opt(exception=True).debug('Failed to read event modifiers callable.')

    if modifiers is None:
        return False

    shift_mask = getattr(Qt, 'ShiftModifier', 0)
    try:
        shift_mask = int(getattr(shift_mask, 'value', shift_mask))
    except (TypeError, ValueError):
        logger.opt(exception=True).debug('Failed to normalize shift modifier mask.')
        shift_mask = 0

    try:
        if isinstance(modifiers, Qt.KeyboardModifier):
            return bool(modifiers & Qt.ShiftModifier)
    except Exception:
        logger.opt(exception=True).debug('Failed to evaluate Qt keyboard modifiers.')

    if isinstance(modifiers, int):
        return bool(modifiers & shift_mask)

    if isinstance(modifiers, (list, tuple, set)):
        for mod in modifiers:
            try:
                if mod == Qt.ShiftModifier:
                    return True
                if isinstance(mod, int) and (mod & shift_mask):
                    return True
            except Exception:
                logger.opt(exception=True).debug('Failed to inspect modifier value.')
            if 'shift' in str(mod).lower():
                return True
        return False

    return 'shift' in str(modifiers).lower()
    
# =============================================================================
# FUNCTIONS FOR MODIFYING SHAPE OVERLAYS AND IMAGE SELECTION AREA
# =============================================================================

def cycleColors(self):
    # There are only 5 colors in the list so the index needs to be <= 4
    if self.colorindex < 4:
        self.colorindex += 1
    else:
        self.colorindex = 0
        
    # Cycle to the next color (red -> green -> blue -> orange -> purple -> red)
    self.activecolor = list(self.shapes.keys())[self.colorindex]
    
    # Update the button icon directly; Qt6 warns if qproperty-icon leaks into
    # internal tooltip widgets that do not expose an icon property.
    self.rectButton.setIcon(QIcon(f':/icons/icons/{self.activecolor} rect.png'))
    syncViewportRois(self)

def showShapes(self):
    self.visibleshapes = not self.visibleshapes
    viewport = getattr(self, 'cameraViewport', None)
    if viewport is not None:
        viewport.set_rois_visible(self.visibleshapes)
    syncViewportRois(self)
    positionStreamToggleButton(self)
    
def drawShapes(self, deleteshape: bool = False, force: bool = False):
    syncViewportRois(self)
    positionStreamToggleButton(self)
    
    # Enable the live plot button if there are shapes drawn
    numshapes = sum(1 for col in self.shapes if self.shapes[col]['rect'])
    if numshapes > 0:
        self.liveplotButton.setEnabled(True)
        
def highlightSide(self, pos: QPoint):
    # Get point coordinates
    pos = [pos.x(), pos.y()]

    corners = getCorners(self, self.activecolor)
    
    if corners is None:
        return
    
    # Calculate separation between cursor and each side to determine which side
    # is the nearest. List of coordinates is [[x1, y1], [x2, y2]]
    sides = {
        'left': [corners['top left'], corners['bottom left']],
        'right': [corners['top right'], corners['bottom right']],
        'bottom': [corners['bottom left'], corners['bottom right']],
        'top': [corners['top left'], corners['top right']]
        }
    
    sideseps = []
    for side, seg in sides.items():
        sideseps.append([utils.distFromSegment(pos, seg), side])
        
    # Calculate distance from each corner
    cornerseps = []
    for pt in corners.keys():
        diff = utils.pythagDist(corners[pt], pos)
        cornerseps.append([diff, pt])
        
    # Sort side separations to find the smallest
    sideseps = sorted(sideseps)
    
    # Sort corner separations to find the smallest
    cornerseps = sorted(cornerseps)
    cmin = cornerseps[0]
    
    # Sort all separations to find the smallest
    allseps = sorted(sideseps + cornerseps)
    allmin = allseps[0]
    
    # If the smallest corner separation is within the threshold (15px), use
    # that separation instead (for corner-resizing)
    if cmin[0] < 15:
        dist = cmin[0]
        where = cmin[1]
    else:
        dist = allmin[0]
        where = allmin[1]
    
    # 15px threshold separation for resizing the shapes
    if dist < 15 or self.movingside is not None:
        self.cursornearshape = True
        # Don't change the cursor if the shape is being drawn w/ left click
        if self.leftpressed:
            return
        
        # Don't change the cursor unless the cursor is close when it is clicked
        # (ignore events when the RMB is clicked far from shape and moved near)
        if self.rightpressed and not self.resizing:
            return
        
        # If currently resizing, don't look for another side to move
        if self.movingside is not None:
            resizeShape(self, pos, self.activecolor, self.movingside)
            return
        
        # Change the cursor to show resizing is available depending on which
        # side or corner is closest to the cursor (within 15px separation)
        if where in ['left', 'right']:
            self.app.setOverrideCursor(Qt.SizeHorCursor)
        elif where in ['top', 'bottom']:
            self.app.setOverrideCursor(Qt.SizeVerCursor)
        elif where in ['top left', 'bottom right']:
            self.app.setOverrideCursor(Qt.SizeFDiagCursor)
        elif where in ['top right', 'bottom left']:
            self.app.setOverrideCursor(Qt.SizeBDiagCursor)

        # Resize from wherever the cursor is closest to
        resizeShape(self, pos, self.activecolor, where)
      
    # If the mouse isn't close to the shape, make the cursor normal
    else:
        self.cursornearshape = False
        self.movingside = None
        self.app.restoreOverrideCursor()
 
def resizeShape(self, cursorpos, color, side):
    if not self.resizing or self.shapes[color]['rect'] is None:
        return
    
    self.movingside = side
    sides = side.split(' ')
    
    x, y = cursorpos[0], cursorpos[1]
    
    rect = self.shapes[color]['rect']

    for s in sides:
        if s == 'top':
            rect.setTop(y)
        elif s == 'bottom':
            rect.setBottom(y)
        elif s == 'left':
            rect.setLeft(x)
        elif s == 'right':
            rect.setRight(x)
        
    self.shapes[color]['rect'] = rect
    
def getCorners(self, color):
    # Get the rectangle to determine absolute corner coordinates for
    rect = self.shapes[color]['rect']
    if rect is None:
        return

    # This method is used to make sure the *actual* corners are retrieved
    # It can get confusing if there are negative dimensions in the rectangle
    # .normalized() could solve this but I'm doing it this way ¯\_(ツ)_/¯
    coords = list(rect.getCoords())
    xmin, xmax = sorted([coords[0], coords[2]])
    ymin, ymax = sorted([coords[1], coords[3]])

    corners = {
        'top left': [xmin, ymin],
        'top right': [xmax, ymin],
        'bottom right': [xmax, ymax],
        'bottom left': [xmin, ymax],
        }

    return corners
    
def moveShapes(self):
    viewport = getattr(self, 'cameraViewport', None)
    if viewport is None:
        return
    enabled = bool(getattr(self, 'moveshapesButton', None) and self.moveshapesButton.isChecked())
    if enabled and guardRoiEditing(self, 'move'):
        return
    if enabled:
        pan_button = getattr(self, 'panViewportButton', None)
        if pan_button is not None:
            blocked = pan_button.blockSignals(True)
            pan_button.setChecked(False)
            pan_button.blockSignals(blocked)
    viewport.set_interaction_mode('roi_move' if enabled else 'roi_draw')
    i18n.set_text(
        self.mainstatus,
        'ROI move mode enabled' if enabled else 'ROI draw mode enabled',
    )

# =============================================================================
# FUNCTIONS FOR NOTEPAD
# =============================================================================

def saveNotes(self):
    timestamp = time.strftime("%Y-%m-%d %I_%M_%S %p")
    filename = f'{self.sample} notes {timestamp}.txt'
    filepath = os.path.join(self.activepath, filename)
    with open(filepath, 'w+') as f:
        f.write(str(self.noteEntry.toPlainText()))
    i18n.set_text(self.mainstatus, 'Saved notes as {filename}', filename=filename)

def clearNotes(self):
    reply = QMessageBox.question(self,
                i18n.tr('Caution'),
                i18n.tr('Are you sure you want to clear the current notes?'),
                QMessageBox.Yes, QMessageBox.No)
    if reply == QMessageBox.Yes:
        self.noteEntry.clear()

# =============================================================================
# FUNCTIONS FOR STOPWATCH AND TIMER
# =============================================================================

def runStopwatch(self):
    clock = self.stopwatch['clock']
    if self.startstopwatchButton.isChecked():
        self.resetstopwatchButton.setEnabled(True)
        self.stopwatch['tstart'] = time.time()
        i18n.set_text(self.startstopwatchButton, 'Pause')
        clock.timeout.connect(lambda: updateStopwatch(self))
        clock.start(10)
    else:
        try:
            clock.timeout.disconnect()
        except Exception:
            logger.info('Stopwatch timer had no previous timeout connection.')
        clock.stop()
        self.stopwatch['tpause'] = (time.time() - self.stopwatch['tstart'] + 
                                    self.stopwatch['tpause'])
        self.stopwatch['paused'] = True
        i18n.set_text(self.startstopwatchButton, 'Resume')
        
def updateStopwatch(self):
    t = time.time() - self.stopwatch['tstart'] + self.stopwatch['tpause']
    tdisp = '{:.2f}'.format(t)
    self.stopwatchScreen.display(tdisp)

def clearStopwatch(self):
    clock = self.stopwatch['clock']
    try:
        clock.timeout.disconnect()
    except Exception:
        logger.info('Stopwatch timer had no previous timeout connection.')
    clock.stop()
    self.startstopwatchButton.setChecked(False)
    self.resetstopwatchButton.setEnabled(False)
    self.stopwatchScreen.display('       0.00')
    self.stopwatch['tstart'] = 0
    self.stopwatch['tpause'] = 0
    self.stopwatch['paused'] = False
    i18n.set_text(self.startstopwatchButton, 'Start')

def runTimer(self):
    clock = self.timer['clock']
    if self.starttimerButton.isChecked():
        self.resettimerButton.setEnabled(True)
        self.timer['tstart'] = time.time()
        self.timer['running'] = True
        i18n.set_text(self.starttimerButton, 'Pause')
        clock.timeout.connect(lambda: updateTimer(self))
        clock.start(1)
    else:
        try:
            clock.timeout.disconnect()
        except Exception:
            logger.info('Timer had no previous timeout connection.')
        clock.stop()
        self.timer['tpause'] = (time.time() - self.timer['tstart'] + 
                                    self.timer['tpause'])
        self.timer['paused'] = True
        if self.timer['remaining'] > 0:
            i18n.set_text(self.starttimerButton, 'Resume')
        else:
            self.starttimerButton.setEnabled(False)
    
def updateTimer(self):
    # Load time values from timer dictionary
    runtime = self.timer['runtime']
    tstart = self.timer['tstart']
    tpause = self.timer['tpause']
    
    # Calculate time to display
    elapsed = time.time() - tstart + tpause
    remaining = runtime - elapsed
    self.timer['remaining'] = remaining
    hrs, rem = divmod(abs(remaining), 3600)
    mins, secs = divmod(rem, 60)
    
    # Format the display time
    disptime = '{:0>2}:{:0>2}:{:05.2f}'.format(int(hrs), int(mins), secs)
    self.timerScreen.display(disptime)
    
    # If the time has expired, change the text color
    if remaining < 0:
        i18n.set_text(self.starttimerButton, "Time's Up")
        self.starttimerButton.setEnabled(False)
        self.timerScreen.setEnabled(False)
        self.alarm_thread()
            
def changeTime(self, resetting: bool = False):
    # Only change the display if the timer isn't active
    if self.timer['running'] and not resetting:
        return
    
    # Update the number of hours
    hrs = self.setHours.value()
    self.timer['hours'] = hrs
    hrs_txt = str(hrs).zfill(2)
    
    # Update the number of minutes
    mins = self.setMinutes.value()
    self.timer['minutes'] = mins
    mins_txt = str(mins).zfill(2)
    
    # Update the number of seconds
    secs = self.setSeconds.value()
    self.timer['seconds'] = secs
    secs_txt = str(secs).zfill(2)
    
    # Update the timer display
    disptime = f'{hrs_txt}:{mins_txt}:{secs_txt}.00'
    self.timerScreen.display(disptime)
    
    # Calculate the timer's runtime
    self.timer['runtime'] = hrs*60*60 + mins*60 + secs
    
    # Enable the start button if a time is set
    if self.timer['runtime'] > 0:
        self.starttimerButton.setEnabled(True)
    else:
        self.starttimerButton.setEnabled(False)
    
def resetTimer(self):
    clock = self.timer['clock']
    try:
        clock.timeout.disconnect()
    except Exception:
        logger.info('Timer had no previous timeout connection.')
    clock.stop()
    self.beeping = False
    self.timerScreen.setEnabled(True)
    self.starttimerButton.setChecked(False)
    self.resettimerButton.setEnabled(False)
    changeTime(self, resetting=True)
    self.timer['tstart'] = 0
    self.timer['tpause'] = 0
    self.timer['paused'] = False
    i18n.set_text(self.starttimerButton, 'Start')
    self.timer['remaining'] = self.timer['runtime']

# =============================================================================
# FUNCTIONS FOR UPDATING THE STATUSBAR
# =============================================================================

def showSerial(self):
    if self.camtype == 'FLIR':
        try:
            sn = self.cam.GetUniqueID()
            self.serialstatus.setText('SN: {}'.format(sn))
        except Exception:
            logger.exception('Failed to read FLIR serial number.')
    elif self.camtype in ('HikRobot', 'HikRobotPoE', 'HikRobotUSB'):
        try:
            device = getattr(self.cam, 'frheed_device', None)
            sn = getattr(device, 'serial', '') if device is not None else ''
            if sn:
                self.serialstatus.setText('SN: {}'.format(sn))
            else:
                self.serialstatus.setText('')
        except Exception:
            logger.exception('Failed to read HikRobot serial number.')
    else:
        self.serialstatus.setText('')
        
# =============================================================================
# SIMULATING RHEED IMAGE / OSCILLATIONS
# =============================================================================

def enableSimulation(self):
    if self.enableSimulationButton.isChecked():
        enabled = True
        i18n.set_text(self.enableSimulationButton, 'Disable RHEED Simulation')
        if not getattr(self, 'running', False):
            self.frame_thread()
    else:
        enabled = False
        i18n.set_text(self.enableSimulationButton, 'Enable RHEED Simulation')
        if getattr(self, 'cam', None) is None:
            self.running = False
            i18n.set_text(self.camerastatus, 'No camera detected')
        
    # Enable or disable all buttons, checkboxes, and spinboxes
    widgets = [self.intensityCheckbox, self.intensityFrequencySpinbox,
               self.intensityFrequencyLabel,
               self.intensityVarianceLabel, self.intensityVarianceSpinbox,
               self.spacingCheckbox, self.spacingFrequencySpinbox,
               self.spacingFrequencyLabel,
               self.spacingVarianceLabel, self.spacingVarianceSpinbox,
               self.simulatedShutterButton,
               self.simulationTestModeCheckbox,
               self.simulationTestMultiplierLabel,
               self.simulationTestMultiplierSpinbox,
               self.simulationTimeSpeedLabel,
               self.simulationTimeSpeedSpinbox]
    for widget in widgets:
        widget.setEnabled(enabled)

def simulationFrequencyMultiplier(self):
    try:
        if self.simulationTestModeCheckbox.isChecked():
            return self.simulationTestMultiplierSpinbox.value()
    except AttributeError:
        logger.info('Simulation frequency controls unavailable; using 1.0x.')
    return 1.0

def simulateRHEED(self):
    img = self.rheed_sample_img
    
    def changeBrightness(img, brightness):
        img = img.astype('float32')
        img += brightness
        img = np.clip(img, 0, 255)
        img = img.astype('uint8')
        return img
    
    sec = getSimulationElapsedTime(self)

    try:
        frequency = self.intensityFrequencySpinbox.value()
    except AttributeError:
        logger.info('Simulation intensity frequency control unavailable; using 1.0 Hz.')
        frequency = 1.0
    frequency *= simulationFrequencyMultiplier(self)

    amplitude = np.sin(2*np.pi*frequency*sec)

    img = changeBrightness(img, 10*amplitude)

    return img
