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
# =============================================================================
#
# This module is used for detecting and connecting to different cameras.
#
# =============================================================================

import sys
#import PySpin
import cv2
import time
from qfluentwidgets import FluentIcon

from . import utils, build, i18n
from . import hikrobot_compat
from . import frame_pipeline
from .qt_compat import QtWidgets, QtCore
from .ui.components import ComboBox, LineEdit, ListWidget, PrimaryPushButton, PushButton
from .ui.dialogs import add_dialog_actions
from loguru import logger

import numpy as np

global grab_result_g

try:
    from pypylon import pylon
    PYPYLON_IMPORT_ERROR = None
except Exception:
    pylon = None
    PYPYLON_IMPORT_ERROR = sys.exc_info()[1]

def is_usb_connected(cam):
    return cam is not None and cam.isOpened()

def open_usb_camera(index=0):
    if sys.platform.startswith('win'):
        return cv2.VideoCapture(index, cv2.CAP_DSHOW)
    return cv2.VideoCapture(index)

def is_basler_connected(cam):
    try:
        return cam is not None and cam.IsOpen()
    except Exception as exc:
        logger.debug("Basler IsOpen check failed: {}: {}", type(exc).__name__, exc)
        return False

def list_basler_devices():
    if pylon is None:
        logger.debug(
            "pypylon unavailable; skipping Basler discovery. Reason: {}",
            PYPYLON_IMPORT_ERROR,
        )
        return []
    try:
        return pylon.TlFactory.GetInstance().EnumerateDevices()
    except Exception as exc:
        logger.debug("Failed to enumerate Basler devices: {}: {}", type(exc).__name__, exc)
        return []

def normalize_camera_type(camera_type):
    if camera_type == 'HikRobot':
        return 'HikRobotPoE'
    return camera_type

def _safe_value(value):
    try:
        if hasattr(value, "GetValue"):
            return value.GetValue()
        return value
    except Exception:
        return None

def _safe_method_value(obj, method_name):
    try:
        method = getattr(obj, method_name)
    except Exception:
        return None

def _safe_attr_value(obj, attr_name):
    try:
        return getattr(obj, attr_name)
    except Exception:
        return None
    try:
        return method()
    except Exception:
        return None

def _clean_metadata(metadata):
    return {key: value for key, value in metadata.items() if value is not None}

def _camera_frame_from_array(
        frame,
        *,
        camera_type: str,
        camera_serial: str = "",
        pixel_format: str = "",
        metadata: dict | None = None):
    frame_array = np.asarray(frame)
    frame_metadata = dict(metadata or {})
    if not pixel_format:
        pixel_format = str(frame_metadata.get("pixel_format", "") or "")
    if frame_array.ndim >= 1:
        frame_metadata.setdefault("height", int(frame_array.shape[0]))
    if frame_array.ndim >= 2:
        frame_metadata.setdefault("width", int(frame_array.shape[1]))
    frame_metadata.setdefault("dtype", str(frame_array.dtype))
    return frame_pipeline.CameraFrame(
        frame_id=-1,
        frame=frame_array,
        camera_frame_id=frame_metadata.get("camera_frame_id"),
        camera_timestamp_raw=frame_metadata.get("camera_timestamp_raw"),
        camera_timestamp_seconds=frame_metadata.get("camera_timestamp_seconds"),
        camera_type=camera_type,
        camera_serial=camera_serial,
        pixel_format=pixel_format,
        metadata=_clean_metadata(frame_metadata),
    )

def _basler_device_metadata(cam):
    device_info = _safe_method_value(cam, "GetDeviceInfo")
    serial = ""
    model = ""
    if device_info is not None:
        serial = _safe_method_value(device_info, "GetSerialNumber") or ""
        model = _safe_method_value(device_info, "GetModelName") or ""
    return serial, model

def _basler_result_value(grab_result, *names):
    for name in names:
        value = _safe_method_value(grab_result, name)
        if value is not None:
            return value
        try:
            value = getattr(grab_result, name)
        except Exception:
            continue
        value = _safe_value(value)
        if value is not None:
            return value
    return None

def _basler_metadata(cam, grab_result, frame):
    serial, model = _basler_device_metadata(cam)
    exposure = _safe_value(_safe_attr_value(cam, "ExposureTime"))
    gain = _safe_value(_safe_attr_value(cam, "Gain"))
    pixel_format = _basler_result_value(
        grab_result,
        "PixelType",
        "PixelTypeValue",
        "GetPixelType",
    )
    metadata = {
        "camera_model": model,
        "transport": "basler",
        "camera_frame_id": _basler_result_value(grab_result, "BlockID", "GetBlockID"),
        "camera_timestamp_raw": _basler_result_value(grab_result, "TimeStamp", "GetTimeStamp"),
        "pixel_format": "" if pixel_format is None else str(pixel_format),
        "exposure_us": exposure,
        "gain": gain,
        "width": _basler_result_value(grab_result, "Width", "GetWidth") or frame.shape[1],
        "height": _basler_result_value(grab_result, "Height", "GetHeight") or frame.shape[0],
    }
    return serial, metadata


def list_hikrobot_devices(force_refresh=False, host_ip=None):
    status = hikrobot_compat.get_backend_status()
    if not status.available:
        logger.debug("HikRobot PoE backend unavailable: {} {}", status.reason, status.detail)
        return []
    try:
        return hikrobot_compat.enumerate_hikrobot_poe_devices(
            force_refresh=force_refresh,
            host_ip=host_ip,
        )
    except Exception as exc:
        logger.debug("Failed to enumerate HikRobot PoE devices: {}: {}", type(exc).__name__, exc)
        return []


def list_hikrobot_usb_devices(force_refresh=False):
    status = hikrobot_compat.get_mvs_backend_status()
    if not status.available:
        logger.debug("HikRobot USB backend unavailable: {} {}", status.reason, status.detail)
        return []
    try:
        return hikrobot_compat.enumerate_hikrobot_usb_devices(force_refresh=force_refresh)
    except Exception as exc:
        logger.debug("Failed to enumerate HikRobot USB devices: {}: {}", type(exc).__name__, exc)
        return []


def get_hikrobot_backend_status():
    return hikrobot_compat.get_backend_status()


def get_hikrobot_usb_backend_status():
    return hikrobot_compat.get_mvs_backend_status()


def _remember_hikrobot_selection(configfile, config, device):
    if device is None:
        return
    default = config['Default']
    default['camera_type'] = 'HikRobotPoE'
    default['hikrobot_serial'] = device.serial or ''
    default['hikrobot_ip'] = device.ip or ''
    default['hikrobot_host_ip'] = device.host_ip or ''
    utils.writeConfig(configfile, config)


def _remember_hikrobot_usb_selection(configfile, config, device):
    if device is None:
        return
    default = config['Default']
    default['camera_type'] = 'HikRobotUSB'
    default['hikrobot_usb_serial'] = device.serial or ''
    utils.writeConfig(configfile, config)


def _find_preferred_hikrobot_device(config, devices):
    default = config['Default']
    return hikrobot_compat.pick_remembered_hikrobot_device(
        devices,
        serial=default.get('hikrobot_serial', ''),
        ip=default.get('hikrobot_ip', ''),
    )


def _find_preferred_hikrobot_usb_device(config, devices):
    default = config['Default']
    serial = default.get('hikrobot_usb_serial', '').strip()
    if not serial:
        return None
    return hikrobot_compat.pick_remembered_hikrobot_device(
        devices,
        serial=serial,
    )


def _manual_hikrobot_device_from_config(config):
    default = config['Default']
    ip = default.get('hikrobot_ip', '').strip()
    host_ip = default.get('hikrobot_host_ip', '').strip()
    if not ip:
        return None
    try:
        return hikrobot_compat.make_manual_hikrobot_device(ip, host_ip)
    except ValueError as exc:
        logger.warning("Invalid remembered HikRobot IP configuration: {}", exc)
        return None


def _hikrobot_settings_from_config(config, camera_type, section='Default'):
    values = {}
    if not config.has_section(section):
        return values
    for setting_name in hikrobot_compat.HIKROBOT_CAMERA_SETTING_NODES:
        key = hikrobot_compat.hikrobot_config_key(camera_type, setting_name)
        raw_value = config[section].get(key, '').strip()
        if not raw_value:
            continue
        try:
            values[setting_name] = float(raw_value)
        except ValueError:
            logger.warning("Invalid HikRobot setting {}={} in [{}].", key, raw_value, section)
    return values


def _apply_default_hikrobot_settings(cam, camera_type):
    if not is_hikrobot_connected(cam):
        return
    try:
        _, config = utils.getConfig()
        values = _hikrobot_settings_from_config(config, camera_type)
        if not values:
            return
        results = hikrobot_compat.apply_hikrobot_camera_settings(cam, values)
    except Exception as exc:
        logger.warning(
            "Failed to apply default {} camera settings: {}: {}",
            camera_type,
            type(exc).__name__,
            exc,
        )
        return
    for setting_name, ok in results.items():
        if not ok:
            logger.warning("Failed to apply default {} setting {}.", camera_type, setting_name)


def autoConnect():
    configfile, config = utils.getConfig()
    preferred = normalize_camera_type(config['Default'].get('camera_type', ''))
    camera_types = ['Basler', 'HikRobotPoE', 'HikRobotUSB', 'USB']
    if preferred in camera_types:
        camera_types.remove(preferred)
        camera_types.insert(0, preferred)

    for camera_type in camera_types:
        if camera_type == 'Basler':
            cam = Basler().connectCam()
            if is_basler_connected(cam):
                return camera_type, cam
        elif camera_type == 'USB':
            cam = USB().connectCam()
            if is_usb_connected(cam):
                return camera_type, cam
        elif camera_type == 'HikRobotPoE':
            devices = list_hikrobot_devices()
            preferred_device = _find_preferred_hikrobot_device(config, devices)

            if preferred_device is not None:
                cam = HikRobot().connectCam(preferred_device)
                if is_hikrobot_connected(cam):
                    _remember_hikrobot_selection(configfile, config, preferred_device)
                    return camera_type, cam
                logger.warning(
                    "Failed to auto-connect remembered HikRobot PoE camera {}.",
                    preferred_device.ip or preferred_device.serial,
                )
                continue

            manual_device = _manual_hikrobot_device_from_config(config)
            if manual_device is not None:
                cam = HikRobot().connectCam(manual_device)
                if is_hikrobot_connected(cam):
                    _remember_hikrobot_selection(configfile, config, manual_device)
                    return camera_type, cam
                logger.warning(
                    "Failed to auto-connect remembered HikRobot IP {}.",
                    manual_device.ip,
                )
                if preferred == 'HikRobotPoE':
                    return None, None

            if len(devices) == 1:
                cam = HikRobot().connectCam(devices[0])
                if is_hikrobot_connected(cam):
                    _remember_hikrobot_selection(configfile, config, devices[0])
                    return camera_type, cam
                continue

            if preferred == 'HikRobotPoE' and len(devices) > 1:
                logger.info(
                    "Multiple HikRobot PoE cameras detected without remembered selection. Waiting for manual choice."
                )
                return None, None

            if len(devices) > 1:
                logger.info("Multiple HikRobot PoE cameras detected. Skipping auto-connect for HikRobotPoE.")
        elif camera_type == 'HikRobotUSB':
            devices = list_hikrobot_usb_devices()
            preferred_device = _find_preferred_hikrobot_usb_device(config, devices)

            if preferred_device is not None:
                cam = HikRobotUSB().connectCam(preferred_device)
                if is_hikrobot_connected(cam):
                    _remember_hikrobot_usb_selection(configfile, config, preferred_device)
                    return camera_type, cam
                logger.warning(
                    "Failed to auto-connect remembered HikRobot USB camera {}.",
                    preferred_device.serial,
                )
                continue

            if len(devices) == 1:
                cam = HikRobotUSB().connectCam(devices[0])
                if is_hikrobot_connected(cam):
                    _remember_hikrobot_usb_selection(configfile, config, devices[0])
                    return camera_type, cam
                continue

            if preferred == 'HikRobotUSB' and len(devices) > 1:
                logger.info(
                    "Multiple HikRobot USB cameras detected without remembered selection. Waiting for manual choice."
                )
                return None, None

            if len(devices) > 1:
                logger.info("Multiple HikRobot USB cameras detected. Skipping auto-connect for HikRobotUSB.")

    return None, None

def start_stream_if_idle(parent):
    if hasattr(parent, 'frame_thread') and not getattr(parent, 'running', False):
        parent.frame_thread()

def clear_stream_pause_state(parent):
    if parent is None:
        return
    parent.camera_stream_paused = False
    parent.paused_camtype = None
    parent.paused_stream_was_plotting = False
    button = getattr(parent, 'streamToggleButton', None)
    if button is not None:
        i18n.set_text(button, 'Pause')
        i18n.set_tooltip(
            button,
            'Stop the live stream and release the current camera for other software.',
        )

def stop_stream_for_camera_switch(parent, wait_seconds=0.2):
    if parent is None:
        return
    if getattr(parent, 'running', False):
        parent.running = False
        frame_buffer = getattr(parent, 'frame_buffer', None)
        if frame_buffer is not None:
            try:
                frame_buffer.close()
            except Exception:
                logger.debug("Failed to close frame buffer during camera switch.")
        app = QtWidgets.QApplication.instance()
        end_time = time.time() + wait_seconds
        while time.time() < end_time:
            if app is not None:
                app.processEvents()
            time.sleep(0.01)

def is_hikrobot_connected(cam):
    if cam is None:
        return False
    if hasattr(cam, 'is_open'):
        return bool(getattr(cam, 'is_open'))
    try:
        return bool(cam.MV_CC_IsDeviceConnected())
    except Exception:
        return True
      
class USB:
    def __init__(self):
        super().__init__()
            
    def connectCam(self):
        configfile, config = utils.getConfig()
        try:
            cam = open_usb_camera(0)
            video_resolution = (1080,720)
            cam.set(cv2.CAP_PROP_FRAME_WIDTH, video_resolution[0])
            cam.set(cv2.CAP_PROP_FRAME_HEIGHT, video_resolution[1])
        except Exception as exc:
            logger.warning("No USB cameras found: {}: {}", type(exc).__name__, exc)
            cam = None
        try:
            exposure = int(config['Default']['usb_exposure'])
        except Exception as exc:
            logger.warning("Invalid USB exposure in config: {}: {}", type(exc).__name__, exc)
            QtWidgets.QMessageBox.warning(
                None,
                i18n.tr('Error'),
                i18n.tr('Config option not found or has invalid value.'))
        if cam is not None and not cam.isOpened():
            logger.warning("No USB cameras found (device not opened).")
            cam.release()
            cam = None
        try:
            if cam is not None:
                if -13 <= exposure <= -1:
                    cam.set(cv2.CAP_PROP_EXPOSURE, exposure)
                else:
                    exposure = -5
                    cam.set(cv2.CAP_PROP_EXPOSURE, exposure)
        except Exception as exc:
            logger.warning("Failed to set USB camera exposure: {}: {}", type(exc).__name__, exc)
            QtWidgets.QMessageBox.warning(
                None,
                i18n.tr('Error'),
                i18n.tr('Failed to set USB camera exposure.'))
        return cam
     
    def stream(self, cam, parent):
        img = None
        if cam is not None and cam.isOpened():
            grabbed, img = cam.read()
            if grabbed:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        else:
            logger.warning("No USB cameras connected.")
        return img

    def streamFrame(self, cam, parent):
        img = self.stream(cam, parent)
        if img is None:
            return None
        return _camera_frame_from_array(
            img,
            camera_type="USB",
            metadata={"transport": "generic_usb"},
        )
        
    def select(self, cam, parent):
        parent.cam = cam
        parent.camtype = 'USB'
        clear_stream_pause_state(parent)
        build.camsettings(parent)
        start_stream_if_idle(parent)
        configfile, config = utils.getConfig()
        config['Default']['camera_type'] = 'USB'
        # No need to write this to config
        # with open(configfile, 'w') as c:
        #     config.write(c)
        #     logger.success("Updated config file camera_type=USB.")

    def disconnect(self, cam=None):
        if cam is None:
            try:
                cam = open_usb_camera(0)
                video_resolution = (1080,720)
                cam.set(cv2.CAP_PROP_FRAME_WIDTH, video_resolution[0])
                cam.set(cv2.CAP_PROP_FRAME_HEIGHT, video_resolution[1])
            except Exception as exc:
                logger.warning("Failed to open USB camera for disconnect: {}: {}", type(exc).__name__, exc)
                cam = None
        if not is_usb_connected(cam):
            logger.info("No USB cameras connected that need releasing.")
        else:
            cam.release()
            logger.success("Released USB camera.")


class Basler:
    def __init__(self):
        super().__init__()
        
            
    def connectCam(self):
        #configfile, config = utils.getConfig()
        #print(1)
        # 
        # if connect:
        #     self.disconnect()

        if pylon is None:
            logger.warning(
                "pypylon unavailable. Basler camera unavailable. Reason: {}",
                PYPYLON_IMPORT_ERROR,
            )
            return None

        try:
            cam = pylon.InstantCamera(pylon.TlFactory.GetInstance().CreateFirstDevice())
        except Exception as exc:
            logger.warning("No Basler cameras found: {}: {}", type(exc).__name__, exc)
            cam = None

        if cam is None:
            return None
        
        if cam is not None:        
            try:
                cam.Open()
            except Exception as exc:
                logger.warning("Failed to open Basler camera: {}: {}", type(exc).__name__, exc)
                return None
        if is_basler_connected(cam):
            logger.success("Basler camera opened.")
        else:
            logger.warning("Basler camera not available after open.")
            return None
        
        try:
            exposure_time = 88000 # 曝光时间设置为 88 ms
            cam.ExposureTime =exposure_time
            
            # 获取当前的曝光时间
            exposure_time = int(cam.ExposureTime.GetValue())/1000

            # 输出曝光时间
            logger.info("Basler exposure set to {} ms.", exposure_time)
        except Exception as exc:
            logger.warning("Failed to set Basler exposure: {}: {}", type(exc).__name__, exc)
            # QtWidgets.QMessageBox.warning(
            #     None, 
            #     'Error', 
            #     'Config option not found or has invalid value.')
        # connect = 1
        return cam
 
    
    def stream(self,cam,parent):
        global grab_result_g
        global flag
        img = None

        if not is_basler_connected(cam):
            logger.warning("No Basler cameras connected.")
            return None

        try:
            grab_result = cam.GrabOne(100)  # 0.5秒超时时间
        except Exception as exc:
            logger.debug(
                "Basler GrabOne failed ({}: {}). Using cached grab result if available.",
                type(exc).__name__,
                exc,
            )
            grab_result = globals().get('grab_result_g')
            if grab_result is None:
                return None
        # 检查图像采集是否成功
        
        grab_result_g = grab_result
        
        if grab_result.GrabSucceeded():
            # 获取图像数据
            img = grab_result.Array
            #print(img)
            #np.shape(img)
            #print(np.shape(img))
            #img1 = img[260:820,100:900]  #裁剪画面
            #print(np.shape(img1))
        return img

    def streamFrame(self, cam, parent):
        global grab_result_g

        if not is_basler_connected(cam):
            logger.warning("No Basler cameras connected.")
            return None

        try:
            grab_result = cam.GrabOne(100)
        except Exception as exc:
            logger.debug(
                "Basler GrabOne failed ({}: {}). Using cached grab result if available.",
                type(exc).__name__,
                exc,
            )
            grab_result = globals().get('grab_result_g')
            if grab_result is None:
                return None

        grab_result_g = grab_result
        if not grab_result.GrabSucceeded():
            return None

        frame = np.asarray(grab_result.Array)
        serial, metadata = _basler_metadata(cam, grab_result, frame)
        return _camera_frame_from_array(
            frame,
            camera_type="Basler",
            camera_serial=serial,
            pixel_format=metadata.get("pixel_format", ""),
            metadata=metadata,
        )
        
    def select(self,cam,parent):
        parent.cam = cam # 注意相机不能继承
        parent.camtype = 'Basler'
        clear_stream_pause_state(parent)
        build.camsettings(parent)
        start_stream_if_idle(parent)
        
    def disconnect(self, cam=None):
        if not is_basler_connected(cam):
            logger.info("No Basler cameras connected that need releasing.")
            return
        # 停止图像采集
        try:
            if cam.IsGrabbing():
                cam.StopGrabbing()
        except Exception as exc:
            logger.debug("Failed to stop Basler grabbing: {}: {}", type(exc).__name__, exc)
        
        # 释放结果
        try:
            cam.RetrieveResult(5000)  # 先获取一次结果，并进行释放
        except Exception as exc:
            logger.debug("No pending Basler grab result to release: {}: {}", type(exc).__name__, exc)
        
        # 关闭相机
        try:
            cam.Close()
        except Exception as exc:
            logger.debug("Failed to close Basler camera: {}: {}", type(exc).__name__, exc)
        
        logger.success("Basler camera released.")


class HikRobot:
    def __init__(self):
        super().__init__()

    def connectCam(self, device=None):
        status = hikrobot_compat.get_backend_status()
        if not status.available:
            logger.warning("HikRobot PoE camera unavailable. {}", status.reason)
            if status.detail:
                logger.warning("HikRobot detail: {}", status.detail)
            return None

        target = device
        if target is None:
            devices = list_hikrobot_devices()
            if not devices:
                logger.warning("No HikRobot PoE cameras found.")
                return None
            target = devices[0]

        try:
            cam = hikrobot_compat.open_hikrobot_poe_camera(target)
        except Exception as exc:
            label = hikrobot_compat.format_hikrobot_device_label(target)
            logger.warning(
                "Failed to open HikRobot PoE camera {}: {}: {}",
                label,
                type(exc).__name__,
                exc,
            )
            return None

        logger.success(
            "HikRobot PoE camera opened at {}.",
            target.ip or hikrobot_compat.format_hikrobot_device_label(target),
        )
        _apply_default_hikrobot_settings(cam, 'HikRobotPoE')
        return cam

    def connectPreferredCam(self, config):
        devices = list_hikrobot_devices()
        preferred = _find_preferred_hikrobot_device(config, devices)
        if preferred is not None:
            return self.connectCam(preferred)
        manual_device = _manual_hikrobot_device_from_config(config)
        if manual_device is not None:
            return self.connectCam(manual_device)
        if len(devices) == 1:
            return self.connectCam(devices[0])
        if not devices:
            logger.warning("No HikRobot PoE cameras found.")
        return None

    def stream(self, cam, parent):
        if not is_hikrobot_connected(cam):
            logger.warning("No HikRobot PoE cameras connected.")
            return None

        try:
            img = cam.robust_get_frame()
        except Exception as exc:
            logger.debug("HikRobot PoE robust_get_frame failed: {}: {}", type(exc).__name__, exc)
            return None

        if img is None:
            return None

        img = np.asarray(img)
        if img.ndim == 3:
            if img.shape[2] == 3:
                img = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
            elif img.shape[2] == 4:
                img = cv2.cvtColor(img, cv2.COLOR_RGBA2GRAY)
            else:
                img = img[..., 0]

        return img

    def streamFrame(self, cam, parent):
        if not is_hikrobot_connected(cam):
            logger.warning("No HikRobot PoE cameras connected.")
            return None

        try:
            if hasattr(cam, "robust_get_camera_frame"):
                return cam.robust_get_camera_frame()
            img = cam.robust_get_frame()
        except Exception as exc:
            logger.debug("HikRobot PoE frame grab failed: {}: {}", type(exc).__name__, exc)
            return None

        if img is None:
            return None

        device = getattr(cam, "frheed_device", None)
        metadata = {
            "camera_model": getattr(device, "model", ""),
            "transport": getattr(device, "transport", hikrobot_compat.HIKROBOT_TRANSPORT_POE),
            "camera_ip": getattr(device, "ip", ""),
            "host_ip": getattr(device, "host_ip", ""),
        }
        return _camera_frame_from_array(
            img,
            camera_type="HikRobotPoE",
            camera_serial=getattr(device, "serial", ""),
            metadata=metadata,
        )

    def select(self, cam, parent):
        parent.cam = cam
        parent.camtype = 'HikRobotPoE'
        clear_stream_pause_state(parent)
        build.camsettings(parent)
        start_stream_if_idle(parent)
        configfile, config = utils.getConfig()
        device = getattr(cam, 'frheed_device', None)
        _remember_hikrobot_selection(configfile, config, device)

    def disconnect(self, cam=None):
        if not is_hikrobot_connected(cam):
            logger.info("No HikRobot PoE cameras connected that need releasing.")
            return
        try:
            hikrobot_compat.close_hikrobot_poe_camera(cam)
        except Exception as exc:
            logger.debug(
                "Failed to close HikRobot PoE camera: {}: {}",
                type(exc).__name__,
                exc,
            )
        logger.success("HikRobot PoE camera released.")


class HikRobotUSB:
    def __init__(self):
        super().__init__()

    def connectCam(self, device=None):
        status = hikrobot_compat.get_mvs_backend_status()
        if not status.available:
            logger.warning("HikRobot USB camera unavailable. {}", status.reason)
            if status.detail:
                logger.warning("HikRobot USB detail: {}", status.detail)
            return None

        target = device
        if target is None:
            devices = list_hikrobot_usb_devices()
            if not devices:
                logger.warning("No HikRobot USB cameras found.")
                return None
            target = devices[0]

        try:
            cam = hikrobot_compat.open_hikrobot_usb_camera(target)
        except Exception as exc:
            label = hikrobot_compat.format_hikrobot_device_label(target)
            logger.warning(
                "Failed to open HikRobot USB camera {}: {}: {}",
                label,
                type(exc).__name__,
                exc,
            )
            return None

        logger.success(
            "HikRobot USB camera opened: {}.",
            hikrobot_compat.format_hikrobot_device_label(target),
        )
        _apply_default_hikrobot_settings(cam, 'HikRobotUSB')
        return cam

    def connectPreferredCam(self, config):
        devices = list_hikrobot_usb_devices()
        preferred = _find_preferred_hikrobot_usb_device(config, devices)
        if preferred is not None:
            return self.connectCam(preferred)
        if len(devices) == 1:
            return self.connectCam(devices[0])
        if not devices:
            logger.warning("No HikRobot USB cameras found.")
        return None

    def stream(self, cam, parent):
        if not is_hikrobot_connected(cam):
            logger.warning("No HikRobot USB cameras connected.")
            return None

        try:
            img = cam.robust_get_frame()
        except Exception as exc:
            logger.debug("HikRobot USB robust_get_frame failed: {}: {}", type(exc).__name__, exc)
            return None

        if img is None:
            return None

        img = np.asarray(img)
        if img.ndim == 3:
            if img.shape[2] == 3:
                img = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
            elif img.shape[2] == 4:
                img = cv2.cvtColor(img, cv2.COLOR_RGBA2GRAY)
            else:
                img = img[..., 0]

        return img

    def streamFrame(self, cam, parent):
        if not is_hikrobot_connected(cam):
            logger.warning("No HikRobot USB cameras connected.")
            return None

        try:
            if hasattr(cam, "robust_get_camera_frame"):
                return cam.robust_get_camera_frame()
            img = cam.robust_get_frame()
        except Exception as exc:
            logger.debug("HikRobot USB frame grab failed: {}: {}", type(exc).__name__, exc)
            return None

        if img is None:
            return None

        device = getattr(cam, "frheed_device", None)
        metadata = {
            "camera_model": getattr(device, "model", ""),
            "transport": getattr(device, "transport", hikrobot_compat.HIKROBOT_TRANSPORT_USB),
        }
        return _camera_frame_from_array(
            img,
            camera_type="HikRobotUSB",
            camera_serial=getattr(device, "serial", ""),
            metadata=metadata,
        )

    def select(self, cam, parent):
        parent.cam = cam
        parent.camtype = 'HikRobotUSB'
        clear_stream_pause_state(parent)
        build.camsettings(parent)
        start_stream_if_idle(parent)
        configfile, config = utils.getConfig()
        device = getattr(cam, 'frheed_device', None)
        _remember_hikrobot_usb_selection(configfile, config, device)

    def disconnect(self, cam=None):
        if not is_hikrobot_connected(cam):
            logger.info("No HikRobot USB cameras connected that need releasing.")
            return
        try:
            cam.__exit__(None, None, None)
        except Exception as exc:
            logger.debug(
                "Failed to close HikRobot USB camera via context manager: {}: {}",
                type(exc).__name__,
                exc,
            )
        logger.success("HikRobot USB camera released.")




class selectionDialog(QtWidgets.QDialog):  
    def __init__(self, parent):
        super(selectionDialog, self).__init__(parent)
        self.parent = parent
        
    def chooseCamera(self, system, quitting:bool=False):
        self.configfile, self.config = utils.getConfig()
        self.dialog = QtWidgets.QDialog(self.parent)
        self.dialog.setMinimumSize(460, 360)
        self.dialog.resize(480, 380)
        self.dialog.setWindowTitle('Select Camera')
        self.dialog.verticalLayout = QtWidgets.QVBoxLayout(self.dialog)
        self.dialog.verticalLayout.setContentsMargins(22, 18, 22, 18)
        self.dialog.verticalLayout.setSpacing(10)
        heading = QtWidgets.QLabel('Camera Source', self.dialog)
        heading_font = heading.font()
        heading_font.setPointSize(16)
        heading_font.setBold(True)
        heading.setFont(heading_font)
        heading.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Fixed,
        )
        self.dialog.verticalLayout.addWidget(heading)
        description = QtWidgets.QLabel(
            'Choose a camera backend. Industrial cameras continue to use their vendor SDK.',
            self.dialog,
        )
        description.setWordWrap(True)
        description.setProperty('uiRole', 'muted')
        description.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Fixed,
        )
        self.dialog.verticalLayout.addWidget(description)

        self.dialog.usbButton = PushButton(self.dialog)
        self.dialog.baslerButton = PushButton(self.dialog)
        self.dialog.hikrobotPoeButton = PushButton(self.dialog)
        self.dialog.hikrobotUsbButton = PushButton(self.dialog)
        source_buttons = (
            (self.dialog.usbButton, FluentIcon.CAMERA, 'Connect a standard UVC camera through OpenCV'),
            (self.dialog.baslerButton, FluentIcon.VIDEO, 'Connect a Basler industrial camera through pylon'),
            (self.dialog.hikrobotPoeButton, FluentIcon.GLOBE, 'Search or enter a HikRobot GigE camera IP'),
            (self.dialog.hikrobotUsbButton, FluentIcon.CONNECT, 'Connect a HikRobot USB3 Vision camera through MVS'),
        )
        for button, icon, tooltip in source_buttons:
            button.setIcon(icon.icon())
            button.setIconSize(QtCore.QSize(20, 20))
            button.setMinimumHeight(46)
            button.setToolTip(tooltip)
            button.setAccessibleName(tooltip)
        
        parent_cam = getattr(self.parent, 'cam', None)
        parent_camtype = normalize_camera_type(getattr(self.parent, 'camtype', None))

        usb_cam = None
        basler_cam = None
        hikrobot_poe_cam = None
        hikrobot_usb_cam = None

        usb_available = False
        basler_available = False
        hikrobot_poe_available = False
        hikrobot_usb_available = False

        if parent_camtype == 'USB' and is_usb_connected(parent_cam):
            usb_cam = parent_cam
            usb_available = True

        if parent_camtype == 'Basler' and is_basler_connected(parent_cam):
            basler_cam = parent_cam
            basler_available = True

        if parent_camtype == 'HikRobotPoE' and is_hikrobot_connected(parent_cam):
            hikrobot_poe_cam = parent_cam
            hikrobot_poe_available = True

        if parent_camtype == 'HikRobotUSB' and is_hikrobot_connected(parent_cam):
            hikrobot_usb_cam = parent_cam
            hikrobot_usb_available = True

        defer_usb_probe = (
            (
                parent_camtype == 'Basler'
                and is_basler_connected(parent_cam)
            )
            or (
                parent_camtype == 'HikRobotPoE'
                and is_hikrobot_connected(parent_cam)
            )
            or (
                parent_camtype == 'HikRobotUSB'
                and is_hikrobot_connected(parent_cam)
            )
        )

        if not usb_available and not defer_usb_probe:
            # Check for USB cameras
            usb_cam = USB().connectCam()
            usb_available = is_usb_connected(usb_cam)

        basler_devices = list_basler_devices()
        if basler_devices:
            basler_available = True

        hikrobot_poe_devices = list_hikrobot_devices()
        hikrobot_poe_status = get_hikrobot_backend_status()
        if hikrobot_poe_devices:
            hikrobot_poe_available = True

        hikrobot_usb_devices = list_hikrobot_usb_devices()
        hikrobot_usb_status = get_hikrobot_usb_backend_status()
        if hikrobot_usb_devices:
            hikrobot_usb_available = True

        if usb_available or defer_usb_probe:
            self.dialog.usbButton.setText('Generic USB Camera')
        else:
            self.dialog.usbButton.setText('No USB cameras detected')
            self.dialog.usbButton.setEnabled(False)

        if basler_available:
            self.dialog.baslerButton.setText('Generic Basler Camera')
        else:
            self.dialog.baslerButton.setText('No Basler cameras detected')
            self.dialog.baslerButton.setEnabled(False)    

        if hikrobot_poe_available or hikrobot_poe_status.available:
            self.dialog.hikrobotPoeButton.setText('HikRobot PoE Camera')
        else:
            if not hikrobot_poe_status.available:
                self.dialog.hikrobotPoeButton.setText('HikRobot PoE unavailable')
            else:
                self.dialog.hikrobotPoeButton.setText('No HikRobot PoE cameras detected')

        if hikrobot_usb_available or hikrobot_usb_status.available:
            self.dialog.hikrobotUsbButton.setText('HikRobot USB Camera')
        else:
            if not hikrobot_usb_status.available:
                self.dialog.hikrobotUsbButton.setText('HikRobot USB unavailable')
            else:
                self.dialog.hikrobotUsbButton.setText('No HikRobot USB cameras detected')

        current_buttons = {
            'USB': self.dialog.usbButton,
            'Basler': self.dialog.baslerButton,
            'HikRobotPoE': self.dialog.hikrobotPoeButton,
            'HikRobotUSB': self.dialog.hikrobotUsbButton,
        }
        current_button = current_buttons.get(parent_camtype)
        if current_button is not None:
            current_button.setText(
                i18n.tr('{name} (Current)', name=i18n.tr(current_button.text()))
            )

            
        # Add buttons to the layout
        self.dialog.verticalLayout.addWidget(self.dialog.usbButton)
        self.dialog.verticalLayout.addWidget(self.dialog.baslerButton)
        self.dialog.verticalLayout.addWidget(self.dialog.hikrobotPoeButton)
        self.dialog.verticalLayout.addWidget(self.dialog.hikrobotUsbButton)
        self.dialog.verticalLayout.addStretch(1)
        cancel_row = QtWidgets.QHBoxLayout()
        cancel_row.addStretch(1)
        cancel_button = PushButton(self.dialog)
        cancel_button.setText('Cancel')
        cancel_button.setAccessibleName('Cancel camera selection')
        cancel_button.clicked.connect(self.dialog.reject)
        cancel_row.addWidget(cancel_button)
        self.dialog.verticalLayout.addLayout(cancel_row)
        
        def _disconnect_usb(cam):
            if cam is None:
                return
            USB().disconnect(cam)

        def _disconnect_basler(cam):
            if cam is None:
                return
            Basler().disconnect(cam)

        def _disconnect_hikrobot_poe(cam):
            if cam is None:
                return
            HikRobot().disconnect(cam)

        def _disconnect_hikrobot_usb(cam):
            if cam is None:
                return
            HikRobotUSB().disconnect(cam)

        def _disconnect_current_camera(target_type):
            if parent_camtype == target_type:
                return
            if parent_cam is None:
                return
            stop_stream_for_camera_switch(self.parent)
            if parent_camtype == 'Basler' and is_basler_connected(parent_cam):
                _disconnect_basler(parent_cam)
            elif parent_camtype == 'USB' and is_usb_connected(parent_cam):
                _disconnect_usb(parent_cam)
            elif parent_camtype == 'HikRobotPoE' and is_hikrobot_connected(parent_cam):
                _disconnect_hikrobot_poe(parent_cam)
            elif parent_camtype == 'HikRobotUSB' and is_hikrobot_connected(parent_cam):
                _disconnect_hikrobot_usb(parent_cam)
            self.parent.cam = None
            self.parent.camtype = None

        def _select_usb():
            _disconnect_current_camera('USB')
            cam = usb_cam if is_usb_connected(usb_cam) else USB().connectCam()
            if not is_usb_connected(cam):
                QtWidgets.QMessageBox.warning(
                    self.dialog,
                    i18n.tr('Error'),
                    i18n.tr('USB camera not available. Please reconnect and try again.')
                )
                return
            USB().select(cam, self.parent)
            self.dialog.accept()

        def _select_basler():
            _disconnect_current_camera('Basler')
            cam = basler_cam if is_basler_connected(basler_cam) else Basler().connectCam()
            if not is_basler_connected(cam):
                QtWidgets.QMessageBox.warning(
                    self.dialog,
                    i18n.tr('Error'),
                    i18n.tr('Basler camera not available. Please reconnect and try again.')
                )
                return
            Basler().select(cam, self.parent)
            self.dialog.accept()

        def _select_hikrobot_poe():
            nonlocal hikrobot_poe_cam
            backend_status = get_hikrobot_backend_status()
            if not backend_status.available:
                message = backend_status.reason
                if backend_status.detail:
                    message = '{}\n\n{}'.format(message, backend_status.detail)
                QtWidgets.QMessageBox.warning(
                    self.dialog,
                    i18n.tr('Error'),
                    message,
                )
                return

            selected_device = self._choose_hikrobot_device(hikrobot_poe_devices)
            if selected_device is None:
                return

            reuse_current = (
                is_hikrobot_connected(hikrobot_poe_cam)
                and getattr(hikrobot_poe_cam, 'frheed_device', None) == selected_device
            )
            if not reuse_current:
                _disconnect_current_camera('HikRobotPoE')
                if parent_camtype == 'HikRobotPoE' and is_hikrobot_connected(hikrobot_poe_cam):
                    stop_stream_for_camera_switch(self.parent)
                    _disconnect_hikrobot_poe(hikrobot_poe_cam)
                    self.parent.cam = None
                    self.parent.camtype = None
                    hikrobot_poe_cam = None

            cam = hikrobot_poe_cam if reuse_current else HikRobot().connectCam(selected_device)
            if not is_hikrobot_connected(cam):
                message = i18n.tr(
                    'HikRobot PoE camera not available. Please reconnect and try again.'
                )
                if not backend_status.available:
                    message = backend_status.reason
                elif selected_device is not None:
                    message = i18n.tr(
                        'Failed to connect HikRobot PoE camera {ip} via host {host}.',
                        ip=selected_device.ip,
                        host=selected_device.host_ip or 'auto',
                    )
                QtWidgets.QMessageBox.warning(
                    self.dialog,
                    i18n.tr('Error'),
                    message
                )
                return
            HikRobot().select(cam, self.parent)
            self.dialog.accept()

        def _select_hikrobot_usb():
            nonlocal hikrobot_usb_cam
            backend_status = get_hikrobot_usb_backend_status()
            if not backend_status.available:
                message = backend_status.reason
                if backend_status.detail:
                    message = '{}\n\n{}'.format(message, backend_status.detail)
                QtWidgets.QMessageBox.warning(
                    self.dialog,
                    i18n.tr('Error'),
                    message,
                )
                return

            selected_device = self._choose_hikrobot_usb_device(hikrobot_usb_devices)
            if selected_device is None:
                return

            reuse_current = (
                is_hikrobot_connected(hikrobot_usb_cam)
                and getattr(hikrobot_usb_cam, 'frheed_device', None) == selected_device
            )
            if not reuse_current:
                _disconnect_current_camera('HikRobotUSB')
                if parent_camtype == 'HikRobotUSB' and is_hikrobot_connected(hikrobot_usb_cam):
                    stop_stream_for_camera_switch(self.parent)
                    _disconnect_hikrobot_usb(hikrobot_usb_cam)
                    self.parent.cam = None
                    self.parent.camtype = None
                    hikrobot_usb_cam = None

            cam = hikrobot_usb_cam if reuse_current else HikRobotUSB().connectCam(selected_device)
            if not is_hikrobot_connected(cam):
                message = i18n.tr(
                    'Failed to connect HikRobot USB camera {device}.',
                    device=selected_device.serial or hikrobot_compat.format_hikrobot_device_label(selected_device),
                )
                QtWidgets.QMessageBox.warning(
                    self.dialog,
                    i18n.tr('Error'),
                    message
                )
                return
            HikRobotUSB().select(cam, self.parent)
            self.dialog.accept()

        # Define what happens when the buttons are clicked
        self.dialog.usbButton.clicked.connect(_select_usb)
        #self.dialog.usbButton.clicked.connect(lambda: FLIR().disconnect(system))
        #self.dialog.flirButton.clicked.connect(lambda: FLIR().select(flir_cam, self.parent))
        self.dialog.baslerButton.clicked.connect(_select_basler)
        self.dialog.hikrobotPoeButton.clicked.connect(_select_hikrobot_poe)
        self.dialog.hikrobotUsbButton.clicked.connect(_select_hikrobot_usb)
        i18n.retranslate_widget_tree(self.dialog)
        d = self.dialog.exec_()
        if d == QtWidgets.QDialog.Rejected:
            if usb_cam is not None and usb_cam is not parent_cam:
                _disconnect_usb(usb_cam)
            if basler_cam is not None and basler_cam is not parent_cam:
                _disconnect_basler(basler_cam)
            if hikrobot_poe_cam is not None and hikrobot_poe_cam is not parent_cam:
                _disconnect_hikrobot_poe(hikrobot_poe_cam)
            if hikrobot_usb_cam is not None and hikrobot_usb_cam is not parent_cam:
                _disconnect_hikrobot_usb(hikrobot_usb_cam)
            if quitting:
                Basler().disconnect()
                USB().disconnect()
                HikRobot().disconnect()
                HikRobotUSB().disconnect()
                logger.info("Exiting...")
                sys.exit()
            else:
                self.dialog.close()
        if d == QtWidgets.QDialog.Accepted:
            self.dialog.close()

    def _choose_hikrobot_device(self, devices):
        dialog = QtWidgets.QDialog(self.dialog)
        dialog.setWindowTitle('HikRobot PoE Camera')
        dialog.setMinimumSize(540, 440)
        dialog.resize(620, 520)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        info_label = QtWidgets.QLabel(
            'Search HikRobot PoE cameras by adapter, or connect by camera IP:'
        )
        layout.addWidget(info_label)

        adapter_layout = QtWidgets.QHBoxLayout()
        adapter_label = QtWidgets.QLabel('Adapter:')
        adapter_combo = ComboBox(dialog)
        refresh_button = PushButton(dialog)
        refresh_button.setText('Search / Refresh')
        adapter_layout.addWidget(adapter_label)
        adapter_layout.addWidget(adapter_combo, 1)
        adapter_layout.addWidget(refresh_button)
        layout.addLayout(adapter_layout)

        list_widget = ListWidget(dialog)
        layout.addWidget(list_widget)

        manual_layout = QtWidgets.QHBoxLayout()
        manual_label = QtWidgets.QLabel('Camera IP:')
        manual_ip = LineEdit(dialog)
        manual_ip.setPlaceholderText('Example: 10.16.50.63')
        connect_ip_button = PushButton(dialog)
        connect_ip_button.setText('Connect by IP')
        connect_ip_button.setAccessibleName('Connect HikRobot camera by IP')
        manual_layout.addWidget(manual_label)
        manual_layout.addWidget(manual_ip, 1)
        manual_layout.addWidget(connect_ip_button)
        layout.addLayout(manual_layout)

        hint_label = QtWidgets.QLabel('', dialog)
        hint_label.setWordWrap(True)
        layout.addWidget(hint_label)

        config_default = self.config['Default']
        remembered_ip = config_default.get('hikrobot_ip', '').strip()
        remembered_host_ip = config_default.get('hikrobot_host_ip', '').strip()
        if remembered_ip:
            manual_ip.setText(remembered_ip)

        selected_device = {'value': None}
        current_devices = list(devices)

        def _selected_host_ip():
            data = adapter_combo.currentData()
            return (data or '').strip()

        def _filtered_devices():
            host_ip = _selected_host_ip()
            if not host_ip:
                return current_devices
            return [device for device in current_devices if device.host_ip == host_ip]

        def _device_text(device):
            label = hikrobot_compat.format_hikrobot_device_label(device)
            if device.host_ip:
                label = '{} (host: {})'.format(label, device.host_ip)
            return label

        def _populate_adapters(preferred_host_ip=''):
            adapter_combo.blockSignals(True)
            adapter_combo.clear()
            adapter_combo.addItem(i18n.tr('All adapters'), '')
            groups = hikrobot_compat.group_hikrobot_devices_by_host_ip(current_devices)
            for host_ip, group in groups.items():
                display_host = host_ip or i18n.tr('Unknown adapter')
                adapter_combo.addItem(
                    i18n.tr(
                        '{host} ({count} cameras)',
                        host=display_host,
                        count=len(group),
                    ),
                    host_ip,
                )
            for host_ip in hikrobot_compat.list_local_ipv4_addresses():
                if adapter_combo.findData(host_ip) >= 0:
                    continue
                adapter_combo.addItem(
                    i18n.tr('{host} (local adapter)', host=host_ip),
                    host_ip,
                )
            preferred_host_ip = (preferred_host_ip or remembered_host_ip or '').strip()
            if preferred_host_ip and adapter_combo.findData(preferred_host_ip) < 0:
                adapter_combo.addItem(
                    i18n.tr('{host} (remembered adapter)', host=preferred_host_ip),
                    preferred_host_ip,
                )
            if preferred_host_ip:
                index = adapter_combo.findData(preferred_host_ip)
                if index >= 0:
                    adapter_combo.setCurrentIndex(index)
            adapter_combo.blockSignals(False)

        def _populate_devices():
            list_widget.clear()
            filtered = _filtered_devices()
            for device in filtered:
                item = QtWidgets.QListWidgetItem(_device_text(device))
                item.setData(QtCore.Qt.ItemDataRole.UserRole, device)
                list_widget.addItem(item)
            if filtered:
                list_widget.setCurrentRow(0)
                hint_label.setText('')
            else:
                host_ip = _selected_host_ip()
                if host_ip:
                    hint_label.setText(i18n.tr(
                        'No HikRobot PoE cameras were found on adapter {host}. '
                        'Refresh or enter the camera IP manually.',
                        host=host_ip,
                    ))
                else:
                    hint_label.setText(i18n.tr(
                        'No HikRobot PoE cameras detected. Refresh or enter the camera IP manually.'
                    ))
            connect_selected_button.setEnabled(bool(filtered))

        def _refresh_devices():
            nonlocal current_devices
            host_ip = _selected_host_ip()
            current_devices = list_hikrobot_devices(force_refresh=True)
            _populate_adapters(host_ip)
            _populate_devices()

        def _connect_selected():
            current_item = list_widget.currentItem()
            if current_item is None:
                QtWidgets.QMessageBox.information(
                    dialog,
                    i18n.tr('HikRobot PoE Camera'),
                    i18n.tr(
                        'No HikRobot PoE cameras detected for the selected adapter. '
                        'Refresh or enter the camera IP manually.'
                    ),
                )
                return
            selected_device['value'] = current_item.data(QtCore.Qt.ItemDataRole.UserRole)
            dialog.accept()

        def _connect_manual_ip():
            ip = manual_ip.text().strip()
            if not hikrobot_compat.is_valid_ipv4_address(ip):
                QtWidgets.QMessageBox.warning(
                    dialog,
                    i18n.tr('Invalid IP'),
                    i18n.tr('Please enter a valid IPv4 camera address.'),
                )
                return
            host_ip = _selected_host_ip()
            try:
                selected_device['value'] = hikrobot_compat.make_manual_hikrobot_device(
                    ip,
                    host_ip,
                )
            except ValueError as exc:
                QtWidgets.QMessageBox.warning(dialog, i18n.tr('Invalid IP'), str(exc))
                return
            dialog.accept()

        _cancel_button, connect_selected_button = add_dialog_actions(
            layout,
            dialog,
            primary_text='Connect Selected',
            on_accept=_connect_selected,
            primary_enabled=False,
        )

        _populate_adapters(remembered_host_ip)
        _populate_devices()
        i18n.retranslate_widget_tree(dialog)

        adapter_combo.currentIndexChanged.connect(lambda _: _populate_devices())
        refresh_button.clicked.connect(_refresh_devices)
        connect_ip_button.clicked.connect(_connect_manual_ip)
        manual_ip.returnPressed.connect(_connect_manual_ip)
        list_widget.currentItemChanged.connect(
            lambda current, _previous: connect_selected_button.setEnabled(current is not None)
        )
        list_widget.itemDoubleClicked.connect(lambda _: _connect_selected())

        if dialog.exec_() != QtWidgets.QDialog.DialogCode.Accepted:
            return None

        return selected_device['value']

    def _choose_hikrobot_usb_device(self, devices):
        if len(devices) == 1:
            return devices[0]

        dialog = QtWidgets.QDialog(self.dialog)
        dialog.setWindowTitle('HikRobot USB Camera')
        dialog.setMinimumSize(500, 340)
        dialog.resize(560, 400)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        info_label = QtWidgets.QLabel(
            'Select a HikRobot USB3 Vision camera discovered by the MVS SDK:'
        )
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        list_widget = ListWidget(dialog)
        layout.addWidget(list_widget)

        refresh_button = PushButton(dialog)
        refresh_button.setText('Search / Refresh')
        layout.addWidget(refresh_button)

        hint_label = QtWidgets.QLabel('', dialog)
        hint_label.setWordWrap(True)
        layout.addWidget(hint_label)

        selected_device = {'value': None}
        current_devices = list(devices)

        def _populate_devices():
            list_widget.clear()
            for device in current_devices:
                item = QtWidgets.QListWidgetItem(
                    hikrobot_compat.format_hikrobot_device_label(device)
                )
                item.setData(QtCore.Qt.ItemDataRole.UserRole, device)
                list_widget.addItem(item)
            if current_devices:
                list_widget.setCurrentRow(0)
                hint_label.setText('')
            else:
                hint_label.setText(i18n.tr(
                    'No HikRobot USB cameras detected. Refresh after connecting the camera.'
                ))
            connect_selected_button.setEnabled(bool(current_devices))

        def _refresh_devices():
            nonlocal current_devices
            current_devices = list_hikrobot_usb_devices(force_refresh=True)
            _populate_devices()

        def _connect_selected():
            current_item = list_widget.currentItem()
            if current_item is None:
                QtWidgets.QMessageBox.information(
                    dialog,
                    i18n.tr('HikRobot USB Camera'),
                    i18n.tr('No HikRobot USB cameras detected. Refresh after connecting the camera.'),
                )
                return
            selected_device['value'] = current_item.data(QtCore.Qt.ItemDataRole.UserRole)
            dialog.accept()

        _cancel_button, connect_selected_button = add_dialog_actions(
            layout,
            dialog,
            primary_text='Connect Selected',
            on_accept=_connect_selected,
            primary_enabled=False,
        )

        _populate_devices()
        i18n.retranslate_widget_tree(dialog)
        refresh_button.clicked.connect(_refresh_devices)
        list_widget.currentItemChanged.connect(
            lambda current, _previous: connect_selected_button.setEnabled(current is not None)
        )
        list_widget.itemDoubleClicked.connect(lambda _: _connect_selected())

        if dialog.exec_() != QtWidgets.QDialog.DialogCode.Accepted:
            return None

        return selected_device['value']

# Code for grabbing frames from camera in threaded loop
def grabFrame(self):
    packet = None
    while self.running:
        if self.camtype == 'Basler':
            packet = Basler().streamFrame(self.cam, self)
        if normalize_camera_type(self.camtype) == 'HikRobotPoE':
            packet = HikRobot().streamFrame(self.cam, self)
        if self.camtype == 'HikRobotUSB':
            packet = HikRobotUSB().streamFrame(self.cam, self)
        if self.camtype == 'USB':   #el
            packet = USB().streamFrame(self.cam, self)
        return packet
    return packet

def grabImage(self):
    packet = grabFrame(self)
    if packet is None:
        return None
    return packet.frame
