from __future__ import annotations

import importlib
import importlib.util
import ctypes
import ipaddress
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
from ctypes import POINTER, byref, cast, memset, sizeof
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from types import MethodType
from typing import Any

MACOS_ARCH_REASON = (
    "当前 HikRobot macOS 支持依赖 x86_64 MVS SDK，请使用 Rosetta x86_64 Python/.app"
)
APP_NAME = "FRHEED"
HIKROBOT_TRANSPORT_POE = "poe"
HIKROBOT_TRANSPORT_USB = "usb"
HIKROBOT_CAMERA_SETTING_NODES = {
    "exposure": "ExposureTime",
    "gain": "Gain",
    "gamma": "Gamma",
    "blacklevel": "BlackLevel",
}
SDK_PATH_ENV = "MVCAM_SDK_PATH"
REAL_SDK_PATH_ENV = "FRHEED_HIK_REAL_SDK_PATH"
DYLIB_PATH_ENV = "FRHEED_HIK_MVCC_DLL"
BRIDGE_DIR_ENV = "FRHEED_HIKROBOT_BRIDGE_DIR"
REQUIRED_MVIMPORT_MODULES = (
    "MvCameraControl_class",
    "CameraParams_const",
    "CameraParams_header",
    "MvCameraControl_header",
    "MvErrorDefine_const",
    "PixelType_const",
    "PixelType_header",
)
WINDOWS_REQUIRED_MVIMPORT_MODULES = (
    "MvCameraControl_class",
    "CameraParams_const",
    "CameraParams_header",
    "MvErrorDefine_const",
    "PixelType_header",
)

_STATUS_CACHE: HikRobotBackendStatus | None = None
_MVS_STATUS_CACHE: HikRobotBackendStatus | None = None
_HIK_CAMERA_CLASS: type | None = None


@dataclass(frozen=True)
class HikRobotBackendStatus:
    available: bool
    reason: str = ""
    detail: str = ""
    sdk_root: str = ""
    mvimport_dir: str = ""
    dylib_path: str = ""
    python_arch: str = ""

    def to_dict(self) -> dict[str, str | bool]:
        return {
            "available": self.available,
            "reason": self.reason,
            "detail": self.detail,
            "sdk_root": self.sdk_root,
            "mvimport_dir": self.mvimport_dir,
            "dylib_path": self.dylib_path,
            "python_arch": self.python_arch,
        }


@dataclass(frozen=True)
class HikRobotDevice:
    serial: str
    ip: str
    model: str
    user_name: str
    host_ip: str
    transport: str = HIKROBOT_TRANSPORT_POE
    raw_info: Any = field(default=None, repr=False, compare=False)

    def to_dict(self) -> dict[str, str]:
        return {
            "serial": self.serial,
            "ip": self.ip,
            "model": self.model,
            "user_name": self.user_name,
            "host_ip": self.host_ip,
            "transport": self.transport,
        }


@dataclass(frozen=True)
class HikRobotFloatSetting:
    node_name: str
    value: float = 0.0
    minimum: float = 0.0
    maximum: float = 0.0
    available: bool = False
    error: str = ""


class HikRobotSdkError(RuntimeError):
    pass


def _python_arch() -> str:
    return platform.machine() or ""


def _default_sdk_root() -> Path:
    if sys.platform.startswith("win"):
        return Path(r"C:\Program Files (x86)\MVS")
    if sys.platform == "darwin":
        return Path("/Library/MVS_SDK")
    return Path("/opt/MVS")


def _windows_common_mvs_root() -> Path:
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    return Path(program_files_x86) / "Common Files" / "MVS"


def _path_dll_candidates(filename: str) -> list[Path]:
    candidates = []
    for value in os.environ.get("PATH", "").split(os.pathsep):
        if not value:
            continue
        path = Path(value) / filename
        if not any(_path_eq(path, existing) for existing in candidates):
            candidates.append(path)
    return candidates


def _bridge_base_dir() -> Path:
    override = os.environ.get(BRIDGE_DIR_ENV)
    if override:
        return Path(os.path.expanduser(override)).resolve()

    home = Path.home()
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", home / ".cache"))
    return base / APP_NAME / "hikrobot_mvs_bridge_v2"


def _path_eq(left: Path, right: Path) -> bool:
    try:
        return left.resolve() == right.resolve()
    except OSError:
        return left.expanduser().absolute() == right.expanduser().absolute()


def _is_bridge_root(path: Path) -> bool:
    return _path_eq(path, _bridge_base_dir())


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def _remove_existing(path: Path) -> None:
    if path.is_symlink() or _safe_is_file(path):
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _decode_char_array(value: Any) -> str:
    try:
        raw = bytes(value)
    except Exception:
        return ""
    return raw.split(b"\x00", 1)[0].decode("utf-8", errors="ignore").strip()


def _int_to_ip(value: int) -> str:
    if not value:
        return ""
    return ".".join(
        str((value >> shift) & 0xFF)
        for shift in (24, 16, 8, 0)
    )


def _format_hik_sdk_error(hik_module: Any, ret: int) -> str:
    code = ret & 0xFFFFFFFF
    for name in dir(hik_module):
        if not name.startswith("MV_E_"):
            continue
        value = getattr(hik_module, name)
        if isinstance(value, int) and (value & 0xFFFFFFFF) == code:
            return f"{name} ({code:#010x})"
    return f"{code:#010x}"


def _raise_hik_sdk_error(hik_module: Any, action: str, ret: int) -> None:
    if ret:
        code = ret & 0xFFFFFFFF
        detail = ""
        if code == 0x80000203:
            detail = " Close MVS or any other program using this camera, then retry."
        elif code == 0x80000221:
            detail = " Check for a duplicate camera IP and verify the selected host adapter."
        raise HikRobotSdkError(
            f"HikRobot SDK {action} failed: {_format_hik_sdk_error(hik_module, ret)}."
            f"{detail}"
        )


def _hik_module_from_camera(cam: Any):
    hik = getattr(cam, "_hik", None)
    if hik is not None:
        return hik
    return importlib.import_module("MvCameraControl_class")


def _with_camera_lock(cam: Any, callback):
    lock = getattr(cam, "lock", None)
    if lock is None:
        return callback()
    with lock:
        return callback()


def _try_hikrobot_prewrite_call(cam: Any, method_name: str, *args) -> None:
    method = getattr(cam, method_name, None)
    if method is None:
        return

    def _call():
        return method(*args)

    try:
        _with_camera_lock(cam, _call)
    except Exception:
        pass


def _prepare_hikrobot_float_setting_write(cam: Any, node_name: str) -> None:
    if node_name == "ExposureTime":
        _try_hikrobot_prewrite_call(cam, "MV_CC_SetEnumValueByString", "ExposureAuto", "Off")
    elif node_name == "Gain":
        _try_hikrobot_prewrite_call(cam, "MV_CC_SetEnumValueByString", "GainAuto", "Off")
    elif node_name == "Gamma":
        _try_hikrobot_prewrite_call(cam, "MV_CC_SetBoolValue", "GammaEnable", True)


def normalize_hikrobot_camera_type(camera_type: str) -> str:
    if camera_type == "HikRobot":
        return "HikRobotPoE"
    return camera_type or ""


def is_hikrobot_camera_type(camera_type: str) -> bool:
    return normalize_hikrobot_camera_type(camera_type) in (
        "HikRobotPoE",
        "HikRobotUSB",
    )


def hikrobot_config_prefix(camera_type: str) -> str:
    normalized = normalize_hikrobot_camera_type(camera_type)
    if normalized == "HikRobotUSB":
        return "hikrobot_usb"
    if normalized == "HikRobotPoE":
        return "hikrobot_poe"
    raise ValueError(f"Unsupported HikRobot camera type: {camera_type}")


def hikrobot_config_key(camera_type: str, setting_name: str) -> str:
    if setting_name not in HIKROBOT_CAMERA_SETTING_NODES:
        raise ValueError(f"Unsupported HikRobot setting: {setting_name}")
    return f"{hikrobot_config_prefix(camera_type)}_{setting_name}"


def get_hikrobot_float_setting(cam: Any, node_name: str) -> HikRobotFloatSetting:
    hik = _hik_module_from_camera(cam)
    st_value = hik.MVCC_FLOATVALUE()
    memset(byref(st_value), 0, sizeof(hik.MVCC_FLOATVALUE))

    def _read():
        return cam.MV_CC_GetFloatValue(node_name, st_value)

    try:
        ret = _with_camera_lock(cam, _read)
    except Exception as exc:
        return HikRobotFloatSetting(
            node_name=node_name,
            available=False,
            error=f"{type(exc).__name__}: {exc}",
        )

    if ret:
        return HikRobotFloatSetting(
            node_name=node_name,
            available=False,
            error=_format_hik_sdk_error(hik, ret),
        )

    return HikRobotFloatSetting(
        node_name=node_name,
        value=float(st_value.fCurValue),
        minimum=float(st_value.fMin),
        maximum=float(st_value.fMax),
        available=True,
    )


def set_hikrobot_float_setting(cam: Any, node_name: str, value: float) -> bool:
    setting = get_hikrobot_float_setting(cam, node_name)
    if not setting.available:
        return False

    value = float(value)
    if setting.minimum <= setting.maximum:
        value = min(max(value, setting.minimum), setting.maximum)

    _prepare_hikrobot_float_setting_write(cam, node_name)

    def _write():
        return cam.MV_CC_SetFloatValue(node_name, value)

    try:
        ret = _with_camera_lock(cam, _write)
    except Exception:
        return False
    return ret == 0


def read_hikrobot_camera_settings(cam: Any) -> dict[str, HikRobotFloatSetting]:
    return {
        name: get_hikrobot_float_setting(cam, node_name)
        for name, node_name in HIKROBOT_CAMERA_SETTING_NODES.items()
    }


def apply_hikrobot_camera_settings(cam: Any, values: dict[str, float]) -> dict[str, bool]:
    results = {}
    for name, node_name in HIKROBOT_CAMERA_SETTING_NODES.items():
        if name in values:
            value = values[name]
        elif node_name in values:
            value = values[node_name]
        else:
            continue
        results[name] = set_hikrobot_float_setting(cam, node_name, value)
    return results


def _compatible_pyc(path: Path) -> bool:
    try:
        return _safe_is_file(path) and path.read_bytes()[:4] == importlib.util.MAGIC_NUMBER
    except OSError:
        return False


def _compatible_pyc_for_module(mvimport_dir: Path, module_name: str) -> Path | None:
    cache_tag = sys.implementation.cache_tag
    candidates = [
        mvimport_dir / f"{module_name}.pyc",
    ]
    if cache_tag:
        candidates.append(mvimport_dir / "__pycache__" / f"{module_name}.{cache_tag}.pyc")

    for candidate in candidates:
        if _compatible_pyc(candidate):
            return candidate
    return None


def _has_importable_mvimport_module(mvimport_dir: Path, module_name: str) -> bool:
    if _safe_is_file(mvimport_dir / f"{module_name}.py"):
        return True
    return _compatible_pyc_for_module(mvimport_dir, module_name) is not None


def _missing_mvimport_modules(mvimport_dir: Path) -> list[str]:
    required_modules = (
        WINDOWS_REQUIRED_MVIMPORT_MODULES
        if sys.platform.startswith("win")
        else REQUIRED_MVIMPORT_MODULES
    )
    return [
        module_name
        for module_name in required_modules
        if not _has_importable_mvimport_module(mvimport_dir, module_name)
    ]


def _mvimport_dir_is_usable(mvimport_dir: Path) -> bool:
    return _has_importable_mvimport_module(mvimport_dir, "MvCameraControl_class")


def _sdk_root_candidates() -> list[Path]:
    candidates = []
    for value in (
        os.environ.get(REAL_SDK_PATH_ENV),
        os.environ.get(SDK_PATH_ENV),
        str(_default_sdk_root()),
    ):
        if not value:
            continue
        path = Path(os.path.expanduser(value))
        if _is_bridge_root(path):
            continue
        if not any(_path_eq(path, existing) for existing in candidates):
            candidates.append(path)
    return candidates


def _find_sdk_layout(root: Path) -> tuple[Path | None, Path | None]:
    if sys.platform.startswith("win"):
        common_mvs = _windows_common_mvs_root()
        mvimport_candidates = (
            root / "Development" / "Samples" / "Python" / "MvImport",
            root / "Samples" / "Python" / "MvImport",
        )
        dylib_candidates = (
            root / "Runtime" / "Win64_x64" / "MvCameraControl.dll",
            common_mvs / "Runtime" / "Win64_x64" / "MvCameraControl.dll",
            root / "MvCameraControl.dll",
            *_path_dll_candidates("MvCameraControl.dll"),
        )
    elif sys.platform == "darwin":
        mvimport_candidates = (
            root / "Samples" / "64" / "Python" / "MvImport",
            root / "Samples" / "Python" / "MvImport",
        )
        dylib_candidates = (
            root / "lib" / "libMvCameraControl.dylib",
            root / "libMvCameraControl.dylib",
            Path("/usr/local/lib/libMvCameraControl.dylib"),
        )
    else:
        mvimport_candidates = (
            root / "Samples" / "64" / "Python" / "MvImport",
            root / "Samples" / "Python" / "MvImport",
        )
        dylib_candidates = (
            root / "lib" / "64" / "libMvCameraControl.so",
            root / "lib" / "libMvCameraControl.so",
            root / "lib64" / "libMvCameraControl.so",
        )

    mvimport_dir = next(
        (path for path in mvimport_candidates if path.is_dir() and _mvimport_dir_is_usable(path)),
        None,
    )
    dylib_path = next((path for path in dylib_candidates if path.exists()), None)
    return mvimport_dir, dylib_path


def _build_loader_patch(source_text: str) -> str:
    if (
        DYLIB_PATH_ENV in source_text
        and "MvCamCtrldll = ctypes.cdll.LoadLibrary(_resolve_mvcam_library())" in source_text
    ):
        return source_text

    replacement = '''
def _resolve_mvcam_library():
    candidates = []
    explicit = os.environ.get("%s")
    if explicit:
        candidates.append(explicit)
    sdk_root = os.environ.get("%s") or os.environ.get("%s")
    if sdk_root:
        if sys.platform.startswith("win"):
            program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\\Program Files (x86)")
            candidates.append(os.path.join(sdk_root, "Runtime", "Win64_x64", "MvCameraControl.dll"))
            candidates.append(os.path.join(sdk_root, "MvCameraControl.dll"))
            candidates.append(os.path.join(program_files_x86, "Common Files", "MVS", "Runtime", "Win64_x64", "MvCameraControl.dll"))
        elif sys.platform == "darwin":
            candidates.append(os.path.join(sdk_root, "lib", "libMvCameraControl.dylib"))
            candidates.append(os.path.join(sdk_root, "libMvCameraControl.dylib"))
        else:
            candidates.append(os.path.join(sdk_root, "lib", "64", "libMvCameraControl.so"))
            candidates.append(os.path.join(sdk_root, "lib", "libMvCameraControl.so"))
            candidates.append(os.path.join(sdk_root, "lib64", "libMvCameraControl.so"))
    if sys.platform == "darwin":
        candidates.append("/usr/local/lib/libMvCameraControl.dylib")
    elif sys.platform.startswith("win"):
        for path_entry in os.environ.get("PATH", "").split(os.pathsep):
            if path_entry:
                candidates.append(os.path.join(path_entry, "MvCameraControl.dll"))
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    raise OSError("libMvCameraControl not found in: %%s" %% candidates)


MvCamCtrldll = ctypes.cdll.LoadLibrary(_resolve_mvcam_library())
''' % (DYLIB_PATH_ENV, REAL_SDK_PATH_ENV, SDK_PATH_ENV)

    pattern = r"^MvCamCtrldll\s*=\s*ctypes\.(?:cdll|WinDLL)\.LoadLibrary\([^\n]+\)\s*$"
    patched, count = re.subn(pattern, replacement.strip(), source_text, count=1, flags=re.MULTILINE)
    if count:
        return patched
    return source_text


def _ensure_macos_bridge(source_mvimport_dir: Path, real_sdk_root: Path) -> tuple[Path, Path]:
    bridge_root = _bridge_base_dir()
    bridge_mvimport = bridge_root / "Samples" / "64" / "Python" / "MvImport"

    if bridge_mvimport.is_symlink() or bridge_mvimport.is_file():
        _remove_existing(bridge_mvimport)
    try:
        bridge_mvimport.mkdir(parents=True, exist_ok=True)
    except OSError:
        bridge_root = Path.cwd() / ".cache" / "hikrobot_mvs_bridge_v2"
        bridge_mvimport = bridge_root / "Samples" / "64" / "Python" / "MvImport"
        if bridge_mvimport.is_symlink() or bridge_mvimport.is_file():
            _remove_existing(bridge_mvimport)
        bridge_mvimport.mkdir(parents=True, exist_ok=True)

    for target_path in list(bridge_mvimport.iterdir()):
        if target_path.name == "__pycache__":
            _remove_existing(target_path)
            continue
        _remove_existing(target_path)

    for source_path in source_mvimport_dir.iterdir():
        if source_path.name == "__pycache__":
            continue
        if source_path.is_symlink() and not source_path.exists():
            continue
        target_path = bridge_mvimport / source_path.name
        if source_path.name == "MvCameraControl_class.py":
            if not _safe_is_file(source_path):
                continue
            patched_text = _build_loader_patch(source_path.read_text(encoding="utf-8"))
            if target_path.is_symlink() or target_path.is_dir():
                _remove_existing(target_path)
            _ensure_parent(target_path)
            target_path.write_text(patched_text, encoding="utf-8")
            continue

        if _safe_is_file(source_path):
            shutil.copy2(source_path, target_path)

    for module_name in REQUIRED_MVIMPORT_MODULES:
        if _has_importable_mvimport_module(bridge_mvimport, module_name):
            continue
        source_pyc = _compatible_pyc_for_module(source_mvimport_dir, module_name)
        if source_pyc is not None:
            shutil.copy2(source_pyc, bridge_mvimport / f"{module_name}.pyc")

    os.environ[REAL_SDK_PATH_ENV] = str(real_sdk_root)
    return bridge_root, bridge_mvimport


def _status_unavailable(reason: str, detail: str = "", sdk_root: Path | None = None) -> HikRobotBackendStatus:
    return HikRobotBackendStatus(
        available=False,
        reason=reason,
        detail=detail,
        sdk_root=str(sdk_root or ""),
        python_arch=_python_arch(),
    )


def _resolve_mvs_backend_status(force_refresh: bool = False) -> HikRobotBackendStatus:
    global _MVS_STATUS_CACHE

    if _MVS_STATUS_CACHE is not None and not force_refresh:
        return _MVS_STATUS_CACHE

    sdk_root = None
    mvimport_dir = None
    dylib_path = None
    searched_roots = []
    for candidate in _sdk_root_candidates():
        searched_roots.append(str(candidate))
        candidate_mvimport_dir, candidate_dylib_path = _find_sdk_layout(candidate)
        if candidate_mvimport_dir is not None and candidate_dylib_path is not None:
            sdk_root = candidate
            mvimport_dir = candidate_mvimport_dir
            dylib_path = candidate_dylib_path
            break

    if sdk_root is None:
        sdk_root = _sdk_root_candidates()[0] if _sdk_root_candidates() else _default_sdk_root()

    if mvimport_dir is None:
        _MVS_STATUS_CACHE = _status_unavailable(
            "HikRobot MVS Python wrapper not found.",
            f"Expected MvCameraControl_class.py under one of: {', '.join(searched_roots) or sdk_root}.",
            sdk_root,
        )
        return _MVS_STATUS_CACHE

    missing_modules = _missing_mvimport_modules(mvimport_dir)
    if missing_modules:
        _MVS_STATUS_CACHE = _status_unavailable(
            "HikRobot MVS Python wrapper is incomplete.",
            (
                "Missing importable modules: {}. Reinstall or repair the MVS SDK Python "
                "samples for the current Python version."
            ).format(", ".join(missing_modules)),
            sdk_root,
        )
        return _MVS_STATUS_CACHE

    if sys.platform == "darwin" and _python_arch() != "x86_64":
        _MVS_STATUS_CACHE = _status_unavailable(
            MACOS_ARCH_REASON,
            f"Detected Python architecture: {_python_arch()}",
            sdk_root,
        )
        return _MVS_STATUS_CACHE

    if dylib_path is None:
        _MVS_STATUS_CACHE = _status_unavailable(
            "HikRobot MVS runtime library not found.",
            f"Expected libMvCameraControl under {sdk_root}.",
            sdk_root,
        )
        return _MVS_STATUS_CACHE

    env_sdk_root = sdk_root
    env_mvimport_dir = mvimport_dir
    if sys.platform == "darwin":
        env_sdk_root, env_mvimport_dir = _ensure_macos_bridge(mvimport_dir, sdk_root)
        missing_modules = _missing_mvimport_modules(env_mvimport_dir)
        if missing_modules:
            _MVS_STATUS_CACHE = _status_unavailable(
                "HikRobot MVS bridge is incomplete.",
                (
                    "Missing importable modules after bridge rebuild: {}. Reinstall or repair "
                    "the MVS SDK Python samples for the current Python version."
                ).format(", ".join(missing_modules)),
                sdk_root,
            )
            return _MVS_STATUS_CACHE

    os.environ[SDK_PATH_ENV] = str(env_sdk_root)
    os.environ[REAL_SDK_PATH_ENV] = str(sdk_root)
    os.environ[DYLIB_PATH_ENV] = str(dylib_path)

    _MVS_STATUS_CACHE = HikRobotBackendStatus(
        available=True,
        sdk_root=str(env_sdk_root),
        mvimport_dir=str(env_mvimport_dir),
        dylib_path=str(dylib_path),
        python_arch=_python_arch(),
    )
    return _MVS_STATUS_CACHE


def get_mvs_backend_status(force_refresh: bool = False) -> HikRobotBackendStatus:
    return _resolve_mvs_backend_status(force_refresh=force_refresh)


def get_backend_status(force_refresh: bool = False) -> HikRobotBackendStatus:
    global _STATUS_CACHE

    if _STATUS_CACHE is not None and not force_refresh:
        return _STATUS_CACHE

    if importlib.util.find_spec("hik_camera") is None:
        _STATUS_CACHE = _status_unavailable(
            "hik_camera is not installed.",
            "Install hik-camera==0.2.15 together with its dependencies.",
        )
        return _STATUS_CACHE

    mvs_status = _resolve_mvs_backend_status(force_refresh=force_refresh)
    _STATUS_CACHE = mvs_status
    return _STATUS_CACHE


def _import_hik_module(force_refresh: bool = False):
    status = _resolve_mvs_backend_status(force_refresh=force_refresh)
    if not status.available:
        raise RuntimeError(status.reason)

    mvimport_dir = status.mvimport_dir
    if mvimport_dir and mvimport_dir not in sys.path:
        sys.path.insert(0, mvimport_dir)

    importlib.invalidate_caches()
    return importlib.import_module("MvCameraControl_class")


def _import_hik_camera(force_refresh: bool = False):
    global _HIK_CAMERA_CLASS

    status = get_backend_status(force_refresh=force_refresh)
    if not status.available:
        raise RuntimeError(status.reason)

    if _HIK_CAMERA_CLASS is not None and not force_refresh:
        return _HIK_CAMERA_CLASS


    # Ensure MvImport directory is on sys.path so that bare imports like
    # "import MvCameraControl_class" inside hik_camera can resolve.
    mvimport_dir = status.mvimport_dir
    if mvimport_dir and mvimport_dir not in sys.path:
        sys.path.insert(0, mvimport_dir)

    importlib.invalidate_caches()
    module = importlib.import_module("hik_camera.hik_camera")
    _HIK_CAMERA_CLASS = module.HikCamera
    return _HIK_CAMERA_CLASS


def pick_remembered_hikrobot_device(
    devices: list[HikRobotDevice],
    serial: str = "",
    ip: str = "",
) -> HikRobotDevice | None:
    serial = (serial or "").strip()
    ip = (ip or "").strip()

    if serial:
        for device in devices:
            if device.serial == serial:
                return device

    if ip:
        for device in devices:
            if device.ip == ip:
                return device

    return None


def is_valid_ipv4_address(value: str) -> bool:
    try:
        ipaddress.IPv4Address((value or "").strip())
    except ValueError:
        return False
    return True


def _usable_local_ipv4_address(value: str) -> bool:
    try:
        address = ipaddress.IPv4Address((value or "").strip())
    except ValueError:
        return False
    return not address.is_loopback and not address.is_unspecified


def list_local_ipv4_addresses() -> list[str]:
    addresses: set[str] = set()

    for host_name in {socket.gethostname(), socket.getfqdn()}:
        if not host_name:
            continue
        try:
            addresses.update(socket.gethostbyname_ex(host_name)[2])
        except OSError:
            pass
        try:
            for info in socket.getaddrinfo(host_name, None, socket.AF_INET):
                addresses.add(info[4][0])
        except OSError:
            pass

    if sys.platform.startswith("win"):
        try:
            result = subprocess.run(
                ["netsh", "interface", "ipv4", "show", "addresses"],
                capture_output=True,
                text=True,
                timeout=5,
                errors="ignore",
            )
        except (OSError, subprocess.SubprocessError):
            result = None
        if result is not None and result.returncode == 0:
            for line in result.stdout.splitlines():
                if "IP Address" not in line:
                    continue
                match = re.search(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", line)
                if match:
                    addresses.add(match.group(0))
    else:
        try:
            result = subprocess.run(
                ["ip", "-o", "-4", "addr", "show"],
                capture_output=True,
                text=True,
                timeout=5,
                errors="ignore",
            )
        except (OSError, subprocess.SubprocessError):
            result = None
        if result is not None and result.returncode == 0:
            addresses.update(re.findall(r"\binet\s+((?:\d{1,3}\.){3}\d{1,3})/", result.stdout))
        try:
            result = subprocess.run(
                ["ifconfig"],
                capture_output=True,
                text=True,
                timeout=5,
                errors="ignore",
            )
        except (OSError, subprocess.SubprocessError):
            result = None
        if result is not None and result.returncode == 0:
            addresses.update(re.findall(r"\binet\s+((?:\d{1,3}\.){3}\d{1,3})", result.stdout))

    return sorted(
        {address for address in addresses if _usable_local_ipv4_address(address)},
        key=lambda value: tuple(int(part) for part in value.split(".")),
    )


def make_manual_hikrobot_device(ip: str, host_ip: str = "") -> HikRobotDevice:
    ip = (ip or "").strip()
    host_ip = (host_ip or "").strip()
    if not is_valid_ipv4_address(ip):
        raise ValueError(f"Invalid HikRobot camera IPv4 address: {ip}")
    if host_ip and not is_valid_ipv4_address(host_ip):
        raise ValueError(f"Invalid HikRobot host IPv4 address: {host_ip}")
    return HikRobotDevice(
        serial="",
        ip=ip,
        model="",
        user_name="",
        host_ip=host_ip,
    )


def group_hikrobot_devices_by_host_ip(
    devices: list[HikRobotDevice],
) -> dict[str, list[HikRobotDevice]]:
    grouped: dict[str, list[HikRobotDevice]] = {}
    for device in devices:
        host_ip = (device.host_ip or "").strip()
        grouped.setdefault(host_ip, []).append(device)
    return {
        host_ip: sorted(group, key=lambda item: item.ip)
        for host_ip, group in sorted(grouped.items())
    }


def enumerate_hikrobot_poe_devices(
    force_refresh: bool = False,
    host_ip: str | None = None,
) -> list[HikRobotDevice]:
    HikCamera = _import_hik_camera(force_refresh=force_refresh)
    if hasattr(HikCamera, "ip_to_dev_info"):
        delattr(HikCamera, "ip_to_dev_info")

    hik = importlib.import_module("MvCameraControl_class")
    device_list = hik.MV_CC_DEVICE_INFO_LIST()
    ret = hik.MvCamera.MV_CC_EnumDevices(hik.MV_GIGE_DEVICE, device_list)
    _raise_hik_sdk_error(hik, "enumerate GigE devices", ret)

    ip_to_dev_info = {}
    for index in range(0, device_list.nDeviceNum):
        raw_info = cast(
            device_list.pDeviceInfo[index],
            POINTER(hik.MV_CC_DEVICE_INFO),
        ).contents
        if raw_info.nTLayerType != hik.MV_GIGE_DEVICE:
            continue
        ip = _int_to_ip(raw_info.SpecialInfo.stGigEInfo.nCurrentIp)
        ip_to_dev_info[ip] = raw_info
    HikCamera.ip_to_dev_info = {
        ip: ip_to_dev_info[ip]
        for ip in sorted(ip_to_dev_info)
    }

    devices = []
    for ip, raw_info in HikCamera.ip_to_dev_info.items():
        gig_info = raw_info.SpecialInfo.stGigEInfo
        devices.append(
            HikRobotDevice(
                serial=_decode_char_array(gig_info.chSerialNumber),
                ip=ip,
                model=_decode_char_array(gig_info.chModelName),
                user_name=_decode_char_array(gig_info.chUserDefinedName),
                host_ip=_int_to_ip(gig_info.nNetExport),
                transport=HIKROBOT_TRANSPORT_POE,
                raw_info=raw_info,
            )
        )
    host_ip = (host_ip or "").strip()
    if host_ip:
        devices = [device for device in devices if device.host_ip == host_ip]
    return devices


def enumerate_hikrobot_devices(
    force_refresh: bool = False,
    host_ip: str | None = None,
) -> list[HikRobotDevice]:
    return enumerate_hikrobot_poe_devices(
        force_refresh=force_refresh,
        host_ip=host_ip,
    )


def enumerate_hikrobot_usb_devices(force_refresh: bool = False) -> list[HikRobotDevice]:
    hik = _import_hik_module(force_refresh=force_refresh)
    device_list = hik.MV_CC_DEVICE_INFO_LIST()
    ret = hik.MvCamera.MV_CC_EnumDevices(hik.MV_USB_DEVICE, device_list)
    _raise_hik_sdk_error(hik, "enumerate USB devices", ret)

    devices = []
    for index in range(0, device_list.nDeviceNum):
        raw_info = cast(
            device_list.pDeviceInfo[index],
            POINTER(hik.MV_CC_DEVICE_INFO),
        ).contents
        if raw_info.nTLayerType != hik.MV_USB_DEVICE:
            continue
        usb_info = raw_info.SpecialInfo.stUsb3VInfo
        devices.append(
            HikRobotDevice(
                serial=_decode_char_array(usb_info.chSerialNumber),
                ip="",
                model=_decode_char_array(usb_info.chModelName),
                user_name=_decode_char_array(usb_info.chUserDefinedName),
                host_ip="",
                transport=HIKROBOT_TRANSPORT_USB,
                raw_info=raw_info,
            )
        )
    return sorted(devices, key=lambda device: (device.model, device.serial))


def _frame_buffer_to_array(data_buf: Any, frame_info: Any, payload_size: int):
    import numpy as np

    height = int(getattr(frame_info, "nHeight", 0) or 0)
    width = int(getattr(frame_info, "nWidth", 0) or 0)
    frame_len = int(getattr(frame_info, "nFrameLen", 0) or payload_size)
    if height <= 0 or width <= 0 or frame_len <= 0:
        raise HikRobotSdkError("HikRobot SDK returned an empty frame.")

    bit_depth = frame_len * 8 // height // width
    raw = np.frombuffer(data_buf, dtype=np.uint8, count=frame_len).copy()

    if bit_depth == 8:
        return raw.reshape(height, width)
    if bit_depth == 24:
        return raw.reshape(height, width, 3)
    if bit_depth == 16:
        raw16 = raw.reshape(height, width, 2)
        return raw16[..., 1].astype(np.uint16) * 256 + raw16[..., 0]
    if bit_depth == 12:
        bytes_mid = raw[1::3].astype(np.uint16)
        left = (raw[::3].astype(np.uint16) << 4) + ((bytes_mid & ~np.uint16(15)) >> 4)
        right = (raw[2::3].astype(np.uint16) << 4) + (bytes_mid & np.uint16(15))
        return np.concatenate([left[..., None], right[..., None]], 1).reshape(height, width)

    raise HikRobotSdkError(
        f"Unsupported HikRobot frame layout: {width}x{height}, {frame_len} bytes."
    )


def _safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except Exception:
        return None


def _safe_float(value: Any) -> float | None:
    try:
        return float(value)
    except Exception:
        return None


def _format_pixel_type(value: Any) -> str:
    pixel_type = _safe_int(value)
    if pixel_type is None:
        return str(value or "")
    return f"0x{pixel_type:x}"


def _hikrobot_frame_metadata(
        frame_info: Any,
        device: HikRobotDevice | None,
        payload_size: int) -> dict[str, Any]:
    timestamp_high = _safe_int(getattr(frame_info, "nDevTimeStampHigh", None)) or 0
    timestamp_low = _safe_int(getattr(frame_info, "nDevTimeStampLow", None)) or 0
    camera_timestamp_raw = None
    if timestamp_high or timestamp_low:
        camera_timestamp_raw = (timestamp_high << 32) | timestamp_low

    metadata = {
        "camera_model": getattr(device, "model", "") if device is not None else "",
        "transport": getattr(device, "transport", "") if device is not None else "",
        "camera_ip": getattr(device, "ip", "") if device is not None else "",
        "host_ip": getattr(device, "host_ip", "") if device is not None else "",
        "width": _safe_int(getattr(frame_info, "nWidth", None)),
        "height": _safe_int(getattr(frame_info, "nHeight", None)),
        "frame_len": _safe_int(getattr(frame_info, "nFrameLen", None)) or int(payload_size or 0),
        "pixel_format": _format_pixel_type(getattr(frame_info, "enPixelType", "")),
        "camera_frame_id": _safe_int(getattr(frame_info, "nFrameNum", None)),
        "camera_timestamp_raw": camera_timestamp_raw,
        "hikrobot_dev_timestamp_high": timestamp_high,
        "hikrobot_dev_timestamp_low": timestamp_low,
        "hikrobot_host_timestamp_raw": _safe_int(getattr(frame_info, "nHostTimeStamp", None)),
        "hikrobot_second_count": _safe_int(getattr(frame_info, "nSecondCount", None)),
        "hikrobot_cycle_count": _safe_int(getattr(frame_info, "nCycleCount", None)),
        "hikrobot_cycle_offset": _safe_int(getattr(frame_info, "nCycleOffset", None)),
        "exposure_us": _safe_float(getattr(frame_info, "fExposureTime", None)),
        "gain": _safe_float(getattr(frame_info, "fGain", None)),
        "average_brightness": _safe_int(getattr(frame_info, "nAverageBrightness", None)),
        "lost_packet": _safe_int(getattr(frame_info, "nLostPacket", None)),
        "offset_x": _safe_int(getattr(frame_info, "nOffsetX", None)),
        "offset_y": _safe_int(getattr(frame_info, "nOffsetY", None)),
        "chunk_width": _safe_int(getattr(frame_info, "nChunkWidth", None)),
        "chunk_height": _safe_int(getattr(frame_info, "nChunkHeight", None)),
        "frame_counter": _safe_int(getattr(frame_info, "nFrameCounter", None)),
        "trigger_index": _safe_int(getattr(frame_info, "nTriggerIndex", None)),
    }
    return {key: value for key, value in metadata.items() if value is not None}


def _camera_frame_from_hikrobot_buffer(
        data_buf: Any,
        frame_info: Any,
        payload_size: int,
        device: HikRobotDevice | None,
        camera_type: str):
    from . import frame_pipeline

    frame = _frame_buffer_to_array(data_buf, frame_info, payload_size)
    metadata = _hikrobot_frame_metadata(frame_info, device, payload_size)
    return frame_pipeline.CameraFrame(
        frame_id=-1,
        frame=frame,
        camera_frame_id=metadata.get("camera_frame_id"),
        camera_timestamp_raw=metadata.get("camera_timestamp_raw"),
        camera_timestamp_seconds=None,
        camera_type=camera_type,
        camera_serial=getattr(device, "serial", "") if device is not None else "",
        pixel_format=metadata.get("pixel_format", ""),
        metadata=metadata,
    )


class HikRobotUsbCamera:
    def __init__(self, hik_module: Any, device: HikRobotDevice):
        self._hik = hik_module
        self._cam = hik_module.MvCamera()
        self.lock = Lock()
        self.TIMEOUT_MS = 2000
        self.frheed_device = device
        self.nPayloadSize = 0
        self.data_buf = None
        self.stFrameInfo = None
        self.is_open = False
        self._created = False
        self.software_trigger = False

    def __getattr__(self, name: str):
        return getattr(self._cam, name)

    def open(self):
        raw_info = self.frheed_device.raw_info
        if raw_info is None:
            raise RuntimeError("Missing HikRobot USB raw device info.")

        opened = False
        grabbing = False
        try:
            _raise_hik_sdk_error(
                self._hik,
                "create USB device handle",
                self._cam.MV_CC_CreateHandle(raw_info),
            )
            self._created = True
            _raise_hik_sdk_error(
                self._hik,
                "open USB device",
                self._cam.MV_CC_OpenDevice(self._hik.MV_ACCESS_Exclusive, 0),
            )
            opened = True

            _raise_hik_sdk_error(
                self._hik,
                "set USB TriggerMode",
                self._cam.MV_CC_SetEnumValue("TriggerMode", self._hik.MV_TRIGGER_MODE_OFF),
            )
            self._cam.MV_CC_SetBoolValue("AcquisitionFrameRateEnable", False)

            st_param = self._hik.MVCC_INTVALUE()
            memset(byref(st_param), 0, sizeof(self._hik.MVCC_INTVALUE))
            _raise_hik_sdk_error(
                self._hik,
                "get USB PayloadSize",
                self._cam.MV_CC_GetIntValue("PayloadSize", st_param),
            )
            self.nPayloadSize = st_param.nCurValue
            self.data_buf = (ctypes.c_ubyte * self.nPayloadSize)()

            self.stFrameInfo = self._hik.MV_FRAME_OUT_INFO_EX()
            memset(byref(self.stFrameInfo), 0, sizeof(self.stFrameInfo))

            _raise_hik_sdk_error(
                self._hik,
                "start USB grabbing",
                self._cam.MV_CC_StartGrabbing(),
            )
            grabbing = True
            self.is_open = True
        except Exception:
            if grabbing:
                self._cam.MV_CC_StopGrabbing()
            if opened:
                self._cam.MV_CC_CloseDevice()
            if self._created:
                self._cam.MV_CC_DestroyHandle()
                self._created = False
            raise
        return self

    def _get_one_frame_to_buf(self):
        if self.data_buf is None or self.stFrameInfo is None:
            raise RuntimeError("HikRobot USB camera is not initialized.")
        with self.lock:
            if self.software_trigger:
                _raise_hik_sdk_error(
                    self._hik,
                    "trigger USB frame",
                    self._cam.MV_CC_SetCommandValue("TriggerSoftware"),
                )
            _raise_hik_sdk_error(
                self._hik,
                "get USB frame",
                self._cam.MV_CC_GetOneFrameTimeout(
                    byref(self.data_buf),
                    self.nPayloadSize,
                    self.stFrameInfo,
                    self.TIMEOUT_MS,
                ),
            )

    def get_frame(self):
        self._get_one_frame_to_buf()
        return _frame_buffer_to_array(
            self.data_buf,
            self.stFrameInfo,
            self.nPayloadSize,
        )

    def get_camera_frame(self):
        self._get_one_frame_to_buf()
        return _camera_frame_from_hikrobot_buffer(
            self.data_buf,
            self.stFrameInfo,
            self.nPayloadSize,
            self.frheed_device,
            "HikRobotUSB",
        )

    def robust_get_frame(self):
        try:
            return self.get_frame()
        except Exception:
            try:
                self._cam.MV_CC_ClearImageBuffer()
            except Exception:
                pass
            return self.get_frame()

    def robust_get_camera_frame(self):
        try:
            return self.get_camera_frame()
        except Exception:
            try:
                self._cam.MV_CC_ClearImageBuffer()
            except Exception:
                pass
            return self.get_camera_frame()

    def __enter__(self):
        return self.open()

    def __exit__(self, *args):
        try:
            self._cam.MV_CC_SetEnumValue("TriggerMode", self._hik.MV_TRIGGER_MODE_OFF)
        except Exception:
            pass
        try:
            self._cam.MV_CC_SetBoolValue("AcquisitionFrameRateEnable", True)
        except Exception:
            pass
        try:
            self._cam.MV_CC_StopGrabbing()
        except Exception:
            pass
        try:
            self._cam.MV_CC_CloseDevice()
        except Exception:
            pass
        if self._created:
            try:
                self._cam.MV_CC_DestroyHandle()
            except Exception:
                pass
            self._created = False
        self.is_open = False

    def __del__(self):
        try:
            self.__exit__(None, None, None)
        except Exception:
            pass


def _configure_hikrobot_continuous_grabbing(hik_module: Any, cam: Any, label: str) -> None:
    _raise_hik_sdk_error(
        hik_module,
        f"set {label} TriggerMode",
        cam.MV_CC_SetEnumValue("TriggerMode", hik_module.MV_TRIGGER_MODE_OFF),
    )
    _raise_hik_sdk_error(
        hik_module,
        f"set {label} AcquisitionFrameRateEnable",
        cam.MV_CC_SetBoolValue("AcquisitionFrameRateEnable", False),
    )


def _attach_continuous_hikrobot_poe_frame_getters(cam: Any, hik_module: Any) -> None:
    def _get_one_frame_to_buf(self):
        if self.data_buf is None or self.stFrameInfo is None:
            raise RuntimeError("HikRobot PoE camera is not initialized.")

        def _grab():
            return self.MV_CC_GetOneFrameTimeout(
                byref(self.data_buf),
                self.nPayloadSize,
                self.stFrameInfo,
                self.TIMEOUT_MS,
            )

        _raise_hik_sdk_error(
            hik_module,
            "get PoE frame",
            _with_camera_lock(self, _grab),
        )
        self.last_time_get_frame = time.time()

    def get_frame(self):
        self._get_one_frame_to_buf()
        return _frame_buffer_to_array(
            self.data_buf,
            self.stFrameInfo,
            self.nPayloadSize,
        )

    def get_camera_frame(self):
        self._get_one_frame_to_buf()
        return _camera_frame_from_hikrobot_buffer(
            self.data_buf,
            self.stFrameInfo,
            self.nPayloadSize,
            getattr(self, "frheed_device", None),
            "HikRobotPoE",
        )

    def get_frame_with_config(self):
        self._get_one_frame_to_buf()

    def robust_get_frame(self):
        try:
            return self.get_frame()
        except Exception:
            try:
                self.MV_CC_ClearImageBuffer()
            except Exception:
                pass
            return self.get_frame()

    def robust_get_camera_frame(self):
        try:
            return self.get_camera_frame()
        except Exception:
            try:
                self.MV_CC_ClearImageBuffer()
            except Exception:
                pass
            return self.get_camera_frame()

    cam._get_one_frame_to_buf = MethodType(_get_one_frame_to_buf, cam)
    cam.get_frame = MethodType(get_frame, cam)
    cam.get_camera_frame = MethodType(get_camera_frame, cam)
    cam.get_frame_with_config = MethodType(get_frame_with_config, cam)
    cam.robust_get_frame = MethodType(robust_get_frame, cam)
    cam.robust_get_camera_frame = MethodType(robust_get_camera_frame, cam)


def open_hikrobot_poe_camera(device: HikRobotDevice):
    if not device.ip:
        raise RuntimeError("Missing HikRobot camera IP address.")

    HikCamera = _import_hik_camera()
    hik = importlib.import_module("MvCameraControl_class")
    target = device
    if target.raw_info is None:
        try:
            candidates = enumerate_hikrobot_poe_devices(
                force_refresh=True,
                host_ip=target.host_ip or None,
            )
        except Exception:
            candidates = []
        for candidate in candidates:
            if candidate.ip == target.ip:
                target = candidate
                break

    cam = HikCamera(target.ip, host_ip=target.host_ip or None)
    handle_created = True
    if target.raw_info is not None:
        _raise_hik_sdk_error(hik, "destroy synthetic device handle", cam.MV_CC_DestroyHandle())
        handle_created = False
        try:
            ret = cam.MV_CC_CreateHandle(target.raw_info)
        except AssertionError as exc:
            raise HikRobotSdkError(
                "HikRobot SDK create enumerated device handle failed."
            ) from exc
        if ret is not None:
            _raise_hik_sdk_error(hik, "create enumerated device handle", ret)
        handle_created = True

    opened = False
    grabbing = False
    try:
        cam.TIMEOUT_MS = 2000
        _raise_hik_sdk_error(
            hik,
            "open device",
            cam.MV_CC_OpenDevice(hik.MV_ACCESS_Exclusive, 0),
        )
        opened = True

        # Keep camera ownership recovery short after an abnormal process exit.
        try:
            cam.MV_CC_SetIntValue("GevHeartbeatTimeout", 3000)
        except Exception:
            pass

        try:
            cam.setting()
        except AssertionError as exc:
            raise HikRobotSdkError("HikRobot SDK camera setup failed.") from exc

        if cam.setting_items is not None:
            setting_items = cam.setting_items
            if isinstance(setting_items, dict):
                setting_items = setting_items.values()
            for key, value in setting_items:
                cam.setitem(key, value)

        _configure_hikrobot_continuous_grabbing(hik, cam, "PoE")

        st_param = hik.MVCC_INTVALUE()
        memset(byref(st_param), 0, sizeof(hik.MVCC_INTVALUE))
        _raise_hik_sdk_error(
            hik,
            "get PayloadSize",
            cam.MV_CC_GetIntValue("PayloadSize", st_param),
        )
        cam.nPayloadSize = st_param.nCurValue
        cam.data_buf = (ctypes.c_ubyte * cam.nPayloadSize)()

        cam.stFrameInfo = hik.MV_FRAME_OUT_INFO_EX()
        memset(byref(cam.stFrameInfo), 0, sizeof(cam.stFrameInfo))

        _raise_hik_sdk_error(hik, "start grabbing", cam.MV_CC_StartGrabbing())
        grabbing = True
        cam.is_open = True
        _attach_continuous_hikrobot_poe_frame_getters(cam, hik)
    except Exception:
        if grabbing:
            cam.MV_CC_StopGrabbing()
        if opened:
            cam.MV_CC_CloseDevice()
        if handle_created:
            cam.MV_CC_DestroyHandle()
        raise

    setattr(cam, "_frheed_handle_created", handle_created)
    setattr(cam, "frheed_device", target)
    return cam


def close_hikrobot_poe_camera(cam: Any) -> None:
    if cam is None:
        return

    try:
        cam.MV_CC_SetEnumValue("TriggerMode", 0)
    except Exception:
        pass
    try:
        cam.MV_CC_SetBoolValue("AcquisitionFrameRateEnable", True)
    except Exception:
        pass
    try:
        cam.MV_CC_StopGrabbing()
    except Exception:
        pass
    try:
        cam.MV_CC_CloseDevice()
    except Exception:
        pass
    if getattr(cam, "_frheed_handle_created", True):
        try:
            cam.MV_CC_DestroyHandle()
        except Exception:
            pass
    setattr(cam, "_frheed_handle_created", False)
    setattr(cam, "is_open", False)


def open_hikrobot_usb_camera(device: HikRobotDevice):
    if device.transport != HIKROBOT_TRANSPORT_USB:
        raise RuntimeError("Expected a HikRobot USB device description.")

    target = device
    if target.raw_info is None and target.serial:
        for candidate in enumerate_hikrobot_usb_devices(force_refresh=True):
            if candidate.serial == target.serial:
                target = candidate
                break
    if target.raw_info is None:
        raise RuntimeError("Missing HikRobot USB raw device info.")

    hik = _import_hik_module()
    return HikRobotUsbCamera(hik, target).open()


def open_hikrobot_camera(device: HikRobotDevice):
    if device.transport == HIKROBOT_TRANSPORT_USB:
        return open_hikrobot_usb_camera(device)
    return open_hikrobot_poe_camera(device)


def format_hikrobot_device_label(device: HikRobotDevice) -> str:
    model = (device.model or "").strip()
    serial = (device.serial or "").strip()
    ip = (device.ip or "").strip()
    user_name = (device.user_name or "").strip()
    is_usb = device.transport == HIKROBOT_TRANSPORT_USB

    head = ""
    if model and serial:
        head = f"{model} [{serial}]"
    elif model:
        head = model
    elif serial:
        head = f"[{serial}]"
    elif user_name:
        head = user_name

    if is_usb:
        if head:
            return f"{head} (USB)"
        return "Unknown HikRobot USB camera"

    if head and ip:
        return f"{head} @ {ip}"
    if head:
        return head
    if ip:
        return ip
    return "Unknown HikRobot camera"


__all__ = [
    "APP_NAME",
    "DYLIB_PATH_ENV",
    "HikRobotBackendStatus",
    "HikRobotDevice",
    "HikRobotFloatSetting",
    "HIKROBOT_TRANSPORT_POE",
    "HIKROBOT_TRANSPORT_USB",
    "HIKROBOT_CAMERA_SETTING_NODES",
    "MACOS_ARCH_REASON",
    "REAL_SDK_PATH_ENV",
    "SDK_PATH_ENV",
    "apply_hikrobot_camera_settings",
    "close_hikrobot_poe_camera",
    "enumerate_hikrobot_devices",
    "enumerate_hikrobot_poe_devices",
    "enumerate_hikrobot_usb_devices",
    "format_hikrobot_device_label",
    "get_backend_status",
    "get_hikrobot_float_setting",
    "get_mvs_backend_status",
    "group_hikrobot_devices_by_host_ip",
    "hikrobot_config_key",
    "hikrobot_config_prefix",
    "is_valid_ipv4_address",
    "is_hikrobot_camera_type",
    "list_local_ipv4_addresses",
    "make_manual_hikrobot_device",
    "open_hikrobot_camera",
    "open_hikrobot_poe_camera",
    "open_hikrobot_usb_camera",
    "pick_remembered_hikrobot_device",
    "read_hikrobot_camera_settings",
    "set_hikrobot_float_setting",
]
