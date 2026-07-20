# FRHEED

FRHEED 是一款用于**反射式高能电子衍射（Reflection High Energy Electron Diffraction，RHEED）实时采集与分析**的桌面软件。项目基于 Python 3.13 与 PyQt6，支持普通 USB 摄像头、Basler 工业相机、HikRobot PoE/GigE 工业相机和 HikRobot USB3 Vision 工业相机。

> 本项目的 UI 与兼容层以 **PyQt6** 为标准，请勿改用 PySide6。不同 Qt 绑定版本的 Fluent Widgets 共用 `qfluentwidgets` 命名空间，混装可能导致导入和运行异常。

<p align="center">
  <img src="icons/updated%20FRHEED%20icon%20png.png" alt="FRHEED" width="128">
</p>

## 核心功能

- 实时预览相机画面，并支持自动缩放、手动画面缩放、暂停和恢复相机流。
- 在原始相机帧坐标中创建、移动和缩放 ROI，预览窗口尺寸变化不会导致分析区域漂移。
- 实时绘制 ROI 强度曲线、历史数据和 FFT 频谱，支持 X/Y 轴独立缩放与自动范围。
- 支持保存当前帧、录制视频以及 TIFF/NPY 原始帧序列。
- 使用统一 `CameraFrame` 管线保存相机帧号、时间戳、像素格式、曝光、增益、丢包等工业相机元数据。
- Camera Settings 页面可读写 HikRobot PoE/USB 相机的 Exposure、Gain、Gamma 和 Black Level GenICam 节点。
- 支持实验标注、样品信息、色图、计时器、笔记、模拟 RHEED 与 Profile。
- 支持英文、简体中文和繁体中文运行时切换。
- 首次运行提供交互式使用引导，也可随时从顶部“引导”菜单重新进入。
- 提供实时日志窗口；错误和未捕获异常会写入日志并弹窗提示。

## 界面技术栈

界面完全由 Python 代码构建，运行时不再依赖 Qt Designer `.ui` 文件：

- [PyQt6-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets)：窗口外壳、按钮、输入控件与通知。
- [SuperQt](https://github.com/pyapp-kit/superqt)：科学数值滑块、颜色与长文本控件。
- [VisPy](https://vispy.org/)：LiveData、OldData 和 FFT 图表。
- `CameraViewport`：相机画面、原始坐标 ROI 与暂停/恢复控件。

当前只维护现代深色主题，并保留原生 `QMainWindow` 标题栏，以减少 Windows 和 macOS 的平台差异。语言设置保存在 `config.ini` 的 `[Default]` 段：

```ini
language = zh_CN
```

可选值为 `en_US`、`zh_CN` 和 `zh_TW`。

> `PyQt6-Fluent-Widgets` 对 GPLv3 非商业项目开放；商业发布前请确认其商业授权要求。

## 环境要求

| 项目 | 要求 |
|---|---|
| Python | 3.13.x，当前验证版本为 3.13.13 |
| Qt | PyQt6 / Qt 6.11.0 |
| macOS | Apple Silicon 原生 arm64，或 HikRobot 所需的 Rosetta x86_64 |
| Windows | Windows 10 1809 及以上或 Windows 11，AMD64 |
| 包管理器 | 推荐使用 [uv](https://docs.astral.sh/uv/) |

检查 Python 和 Qt：

```bash
python -c "import sys, platform; print(sys.version); print(platform.machine())"
python -c "from PyQt6 import QtCore; print(QtCore.QT_VERSION_STR)"
```

`uv` 创建的虚拟环境不一定包含 `pip`，应优先使用 `uv pip install`，而不是 `python -m pip install`。

## 快速开始

### macOS 原生 arm64

适用于普通 USB、Basler，以及不需要 HikRobot MVS SDK 的场景：

```bash
cd /Users/ljzd/Documents/FRHEED
uv python install 3.13.13
uv venv --python 3.13.13 .venv
source .venv/bin/activate
uv pip install --python .venv/bin/python -r requirements-macos.txt
python FRHEED.py
```

### macOS Rosetta x86_64

当前 HikRobot macOS MVS SDK 只提供 x86_64 动态库，因此 Apple Silicon Mac 必须使用 Rosetta Python 才能连接 HikRobot PoE/USB 工业相机：

```bash
cd /Users/ljzd/Documents/FRHEED
arch -x86_64 uv python install 3.13.13
arch -x86_64 uv venv --python 3.13.13 .venv-rosetta-py313
source .venv-rosetta-py313/bin/activate
uv pip install --python .venv-rosetta-py313/bin/python -r requirements-macos.txt
python -c "import platform; print(platform.machine())"
python FRHEED.py
```

架构检查必须输出：

```text
x86_64
```

如果终端本身未以 Rosetta 运行，可显式启动：

```bash
arch -x86_64 /bin/zsh
source .venv-rosetta-py313/bin/activate
python FRHEED.py
```

### Windows

在 PowerShell 中执行：

```powershell
cd C:\Users\Administrator\Downloads\FRHEED
uv python install 3.13.13
uv venv --python 3.13.13 .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements-windows.txt
.\.venv\Scripts\python.exe .\FRHEED.py
```

确认使用的是 64 位 Python：

```powershell
.\.venv\Scripts\python.exe -c "import platform; print(platform.architecture()); print(platform.machine())"
```

预期结果包含 `64bit` 和 `AMD64`。

## 相机后端

FRHEED 提供四种独立的相机来源：

| 界面名称 | 配置值 | 连接方式 | 运行依赖 |
|---|---|---|---|
| Generic USB Camera | `USB` | OpenCV/UVC | OpenCV |
| Basler Camera | `Basler` | pylon SDK | `pypylon` 与 pylon Runtime |
| HikRobot PoE Camera | `HikRobotPoE` | MVS SDK GigE/PoE，可按网卡枚举或手动 IP | `hik-camera==0.2.15` 与 MVS SDK |
| HikRobot USB Camera | `HikRobotUSB` | MVS SDK USB3 Vision，按序列号选择 | MVS SDK Python wrapper/runtime |

历史配置值 `camera_type = HikRobot` 会自动按 `HikRobotPoE` 处理。

HikRobot 相机记忆配置示例：

```ini
[Default]
camera_type = HikRobotPoE
hikrobot_serial =
hikrobot_ip = 10.16.50.63
hikrobot_host_ip = 169.254.108.116
hikrobot_usb_serial =
```

PoE 相机优先按序列号重连，IP 作为回退；如果枚举不到已保存的 IP，仍会尝试手动 IP 直连。USB3 Vision 相机仅按序列号记忆，不使用 IP。

当发现多台同类型 HikRobot 相机但没有记忆匹配时，FRHEED 不会随机连接，而是等待用户手动选择。

## HikRobot MVS SDK

### macOS

默认 SDK 根目录：

```text
/Library/MVS_SDK
```

关键文件：

```text
/Library/MVS_SDK/Samples/Python/MvImport/MvCameraControl_class.py
/Library/MVS_SDK/lib/libMvCameraControl.dylib
```

检查文件与架构：

```bash
test -f /Library/MVS_SDK/Samples/Python/MvImport/MvCameraControl_class.py
test -f /Library/MVS_SDK/lib/libMvCameraControl.dylib
file /Library/MVS_SDK/lib/libMvCameraControl.dylib
```

适配层会在用户应用数据目录中创建 MVS Python wrapper bridge，不会修改 `site-packages`。原生 arm64 Python 检测到 x86_64 SDK 时会安全降级并显示明确错误，不会阻止其他相机后端启动。

### Windows

常见 MVS 安装位置：

```text
C:\Program Files (x86)\MVS\Development\Samples\Python\MvImport\MvCameraControl_class.py
C:\Program Files (x86)\Common Files\MVS\Runtime\Win64_x64\MvCameraControl.dll
```

PowerShell 检查：

```powershell
Test-Path 'C:\Program Files (x86)\MVS\Development\Samples\Python\MvImport\MvCameraControl_class.py'
Test-Path 'C:\Program Files (x86)\Common Files\MVS\Runtime\Win64_x64\MvCameraControl.dll'
```

如果 SDK 安装在其他位置，可在当前进程中指定：

```powershell
$env:MVCAM_SDK_PATH = 'D:\MVS'
.\.venv\Scripts\python.exe .\FRHEED.py
```

验证后端状态和设备枚举：

```bash
python -c "from modules.hikrobot_compat import get_backend_status; print(get_backend_status())"
python -c "from modules.hikrobot_compat import enumerate_hikrobot_poe_devices; print(enumerate_hikrobot_poe_devices())"
python -c "from modules.hikrobot_compat import enumerate_hikrobot_usb_devices; print(enumerate_hikrobot_usb_devices())"
```

## PiDNG 预编译轮子

`hik-camera==0.2.15` 通过 `process_raw` 间接依赖 `pidng>=4.0.9`。PyPI 上部分平台只有源码包，会触发本地 C 扩展构建并导致 Windows 安装失败。

项目的平台依赖文件已经直接引用 [Ljzd-PRO/PiDNG v4.0.9](https://github.com/Ljzd-PRO/PiDNG/releases/tag/v4.0.9) 的预编译轮子：

```text
macOS Rosetta x86_64 / CPython 3.13:
https://github.com/Ljzd-PRO/PiDNG/releases/download/v4.0.9/pidng-4.0.9-cp313-cp313-macosx_10_13_x86_64.whl

Windows AMD64 / CPython 3.13:
https://github.com/Ljzd-PRO/PiDNG/releases/download/v4.0.9/pidng-4.0.9-cp313-cp313-win_amd64.whl
```

如需更换 Python 或架构，轮子标签必须同时匹配 Python ABI、操作系统和 CPU 架构。`requirements-windows.txt` 中保留了 `--only-binary pidng`，用于阻止 uv 在轮子不匹配时静默退回源码构建。

## 数据、配置与日志目录

程序不会把运行时配置写入安装目录，因此 Windows 安装在 `Program Files` 后无需管理员权限即可首次启动。

### macOS

```text
配置：~/Library/Application Support/FRHEED/config.ini
日志：~/Library/Logs/FRHEED/
默认数据：~/Documents/FRHEED/
MVS bridge：~/Library/Application Support/FRHEED/hikrobot_mvs_bridge_v2/
```

### Windows

```text
配置：%APPDATA%\FRHEED\config.ini
日志：%LOCALAPPDATA%\FRHEED\logs\
默认数据：%USERPROFILE%\Documents\FRHEED\
```

可通过环境变量覆盖：

| 环境变量 | 用途 |
|---|---|
| `FRHEED_DATA_DIR` | 数据、截图与录像根目录 |
| `FRHEED_LOG_DIR` | 日志目录 |
| `FRHEED_CONFIG_DIR` | 配置目录 |
| `FRHEED_CONFIG_FILE` | 配置文件完整路径 |
| `MVCAM_SDK_PATH` | HikRobot MVS SDK 根目录 |
| `FRHEED_HIKROBOT_BRIDGE_DIR` | MVS wrapper bridge 目录 |

界面状态栏中的“日志”入口可打开实时日志窗口，支持级别颜色高亮和复制。启动阶段发生异常时，程序会同时写日志并弹窗显示错误摘要。

## 构建发布包

### macOS 双架构 DMG

先准备 arm64 和 Rosetta x86_64 两套虚拟环境，然后执行：

```bash
bash scripts/release_nuitka_macos.sh \
  --arch all \
  --python-arm64 .venv/bin/python \
  --python-x86_64 .venv-rosetta-py313/bin/python
```

默认输出：

```text
dist_release_macos/<version>/FRHEED-<version>-macOS-arm64.dmg
dist_release_macos/<version>/FRHEED-<version>-macOS-x86_64-HikRobot.dmg
dist_release_macos/<version>/SHA256SUMS.txt
dist_release_macos/<version>/build-manifest.json
```

只构建一个架构：

```bash
bash scripts/release_nuitka_macos.sh --arch arm64 --python-arm64 .venv/bin/python
bash scripts/release_nuitka_macos.sh --arch x86_64 --python-x86_64 .venv-rosetta-py313/bin/python
```

构建脚本会生成带清晰背景、应用图标和 Applications 快捷方式的 DMG。当前默认采用 ad-hoc 签名，未使用 Apple Developer ID，也未公证；首次打开时可能需要在 Finder 中按住 Control 点击应用并选择“打开”。

### Windows 安装包

在 PowerShell 中执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package_windows_installer.ps1 `
  -Python .\.venv\Scripts\python.exe `
  -InstallInnoSetup
```

默认输出：

```text
dist_windows_release\installer\FRHEED-Setup-v<version>-win-x64.exe
dist_windows_release\installer\FRHEED-Setup-v<version>-win-x64.exe.sha256
dist_windows_release\installer\release-manifest.json
```

安装包不会内置 HikRobot MVS Runtime。需要使用 HikRobot PoE/USB 相机的目标电脑必须单独安装位数匹配的官方 MVS SDK/Runtime。当前 Windows 安装包也未进行商业代码签名，SmartScreen 可能显示未知发布者提示。

## Qt 资源

项目保留 `resources_rc.py` 作为 Qt 资源模块。重新生成资源时使用当前虚拟环境中的 PyQt6 工具：

```bash
pyqt6-rcc resources.qrc -o resources_rc.py
```

不要使用 PySide6 的 `pyside6-rcc` 生成替代文件。

## 常见问题

### `ModuleNotFoundError: No module named 'PyQt6'`

说明依赖尚未安装到当前 uv 环境，或终端使用了错误的 Python：

```bash
python -c "import sys; print(sys.executable)"
uv pip install --python "$(python -c 'import sys; print(sys.executable)')" -r requirements-macos.txt
```

Windows：

```powershell
uv pip install --python .\.venv\Scripts\python.exe -r requirements-windows.txt
```

### Windows 导入 `QtCore` 时出现 `DLL load failed`

先确认 Python 为 AMD64，并排查 `PATH` 中是否存在其他 Qt 运行库。随后重新同步锁定依赖：

```powershell
.\.venv\Scripts\python.exe -c "import sys, platform; print(sys.executable); print(platform.architecture()); print(platform.machine())"
uv pip install --python .\.venv\Scripts\python.exe --reinstall -r requirements-windows.txt
```

当前要求中的 PyQt6、PyQt6-Qt6 和 PyQt6-sip 必须来自同一套兼容版本。

### `python -m pip` 提示 `No module named pip`

这是 uv 环境的正常情况，直接改用：

```bash
uv pip install --python .venv/bin/python -r requirements-macos.txt
```

或 Windows：

```powershell
uv pip install --python .\.venv\Scripts\python.exe -r requirements-windows.txt
```

### Windows 安装 `pidng==4.0.9` 时构建失败

不要直接安装 PyPI 源码包。确认使用 `requirements-windows.txt`，并确保 Python 为 CPython 3.13 AMD64。该文件会选用项目维护的 `cp313-win_amd64` 预编译轮子。

### 找不到 `MvCameraControl_class.py`

说明 MVS SDK Python wrapper 未安装、SDK 路径错误或 bridge 已过期。先检查上文列出的平台默认路径，再按需设置 `MVCAM_SDK_PATH`。删除用户数据目录中的 `hikrobot_mvs_bridge_v2` 后重启可强制重建 bridge。

### 找不到 `MvCameraControl.dll` 或 `libMvCameraControl.dylib`

Python wrapper 已找到，但厂商运行库不可用。Windows 应安装 Win64 MVS Runtime 并检查 `PATH`；macOS 应检查 `/Library/MVS_SDK/lib`，同时确认 Python 与动态库均为 x86_64。

### macOS 提示必须使用 Rosetta x86_64

当前官方 MVS 动态库不能载入 arm64 Python。退出当前环境并使用 `.venv-rosetta-py313` 启动；普通 USB 和 Basler 不受该限制。

### HikRobot 打开相机返回 `MV_E_RESOURCE (0x80000006)`

通常表示相机被 MVS.app、其他 FRHEED/Python 进程或其他采集软件占用。关闭占用进程，断开并重新连接相机后再试。PoE 相机还应确认本机网卡与相机 IP 位于可路由的同一网段。

### Nuitka 出现 `IMPORT_HARD_CTYPES`

必须使用项目提供的平台构建脚本。脚本会自动选择当前 Python、同步平台 requirements，并包含 ctypes、Qt、Fluent Widgets、VisPy 与相机后端所需模块；不要复用其他 Python 环境中生成的旧构建缓存。

### Windows 安装后首次运行提示安装目录无写入权限

新版会将配置和日志写入用户目录，不应再写入 `C:\Program Files\FRHEED`。如果仍出现该错误，请确认运行的是最新安装包，并删除安装目录中旧版遗留的 `config.ini` 后重新启动。

## 快速验证

安装依赖后建议依次执行：

```bash
python -c "from PyQt6 import QtCore; print(QtCore.QT_VERSION_STR)"
python -c "from modules.version import display_version; print(display_version())"
python -m pytest
python FRHEED.py
```

没有物理相机时可在软件中启用 Simulation，验证相机预览、ROI、LiveData、FFT、历史数据、暂停/恢复和交互式引导。

## 主要目录

```text
FRHEED.py                         程序入口
modules/cameras.py                相机选择、连接与统一采集接口
modules/hikrobot_compat.py        HikRobot PoE/USB MVS 兼容层
modules/frame_pipeline.py         CameraFrame 与实时帧缓冲
modules/raw_sequence_recorder.py  原始帧和 manifest 记录
modules/ui/modern_main.py          现代主界面
modules/ui/camera_viewport.py      相机画面和 ROI
modules/ui/guided_tour.py          首次运行交互式引导
modules/ui/log_viewer.py           实时日志窗口
requirements-macos.txt            macOS 运行与构建依赖
requirements-windows.txt          Windows 运行与构建依赖
scripts/                           Nuitka、DMG 与安装包脚本
tests/                             自动化测试
```

## 许可证

FRHEED 按 GPLv3 许可发布。第三方相机 SDK、Qt/Fluent 组件及其运行库各自适用对应厂商或上游项目的许可证；发布安装包前请分别确认其再分发条款。
