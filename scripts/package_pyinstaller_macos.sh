#!/usr/bin/env bash
# macOS PyInstaller packaging helper for FRHEED using PyQt6.

if [ -z "${BASH_VERSION:-}" ]; then
    if command -v bash >/dev/null 2>&1; then
        exec bash "$0" "$@"
    fi
    echo "Error: this script requires bash, but bash was not found in PATH." >&2
    exit 1
fi

set -euo pipefail

PYTHON_BIN="${FRHEED_PYTHON:-}"
OUTPUT_DIR="dist_pyinstaller_macos"
WORK_DIR="build_pyinstaller_macos"
SPEC_DIR="build_pyinstaller_macos"
APP_NAME="FRHEED"
CAMERA_USAGE_DESCRIPTION="FRHEED needs camera access to capture images from USB and supported industrial cameras."
DRY_RUN=0
CLEAN=0
INCLUDE_MVIMPORT=0
REQUIREMENTS_BASENAME="requirements-macos.txt"

usage() {
    cat <<'EOF'
Usage: package_pyinstaller_macos.sh [options]

Before packaging, install macOS dependencies with:
  python -m pip install -r requirements-macos.txt

Options:
  --python PATH                 Python executable to use.
  --output-dir DIR              Output directory. Default: dist_pyinstaller_macos
  --work-dir DIR                Work directory. Default: build_pyinstaller_macos
  --spec-dir DIR                Spec output directory. Default: build_pyinstaller_macos
  --app-name NAME               App name. Default: FRHEED
  --camera-usage TEXT           NSCameraUsageDescription string.
  --include-mvimport            Force-include the Windows-only MvImport package.
  --clean                       Remove previous build/output directories first.
  --dry-run                     Print the final PyInstaller command without running it.
  -h, --help                    Show this help text.
EOF
}

die() {
    echo "Error: $*" >&2
    exit 1
}

have_cmd() {
    command -v "$1" >/dev/null 2>&1
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --python)
            [[ $# -ge 2 ]] || die "--python requires a value"
            PYTHON_BIN="$2"
            shift 2
            ;;
        --output-dir)
            [[ $# -ge 2 ]] || die "--output-dir requires a value"
            OUTPUT_DIR="$2"
            shift 2
            ;;
        --work-dir)
            [[ $# -ge 2 ]] || die "--work-dir requires a value"
            WORK_DIR="$2"
            shift 2
            ;;
        --spec-dir)
            [[ $# -ge 2 ]] || die "--spec-dir requires a value"
            SPEC_DIR="$2"
            shift 2
            ;;
        --app-name)
            [[ $# -ge 2 ]] || die "--app-name requires a value"
            APP_NAME="$2"
            shift 2
            ;;
        --camera-usage)
            [[ $# -ge 2 ]] || die "--camera-usage requires a value"
            CAMERA_USAGE_DESCRIPTION="$2"
            shift 2
            ;;
        --include-mvimport)
            INCLUDE_MVIMPORT=1
            shift
            ;;
        --clean)
            CLEAN=1
            shift
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            die "Unknown argument: $1"
            ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$PROJECT_ROOT"
REQUIREMENTS_FILE="$PROJECT_ROOT/$REQUIREMENTS_BASENAME"
[[ -f "$REQUIREMENTS_FILE" ]] || die "Missing $REQUIREMENTS_BASENAME. Restore the macOS requirements file first."

check_platform_requirements() {
    local requirements_file="$1"
    local check_output
    if ! check_output="$("$PYTHON_BIN" - "$requirements_file" <<'PY'
from __future__ import annotations

import importlib.metadata as metadata
import re
import sys
from pathlib import Path

requirements_path = Path(sys.argv[1])
problems = []
for line_number, raw_line in enumerate(requirements_path.read_text(encoding="utf-8").splitlines(), 1):
    line = raw_line.strip()
    if not line or line.startswith("#") or line.startswith("-"):
        continue
    match = re.match(r"^([A-Za-z0-9_.-]+)==([^;#\s]+)", line)
    if not match:
        continue
    package_name, expected_version = match.groups()
    try:
        actual_version = metadata.version(package_name)
    except metadata.PackageNotFoundError:
        problems.append(f"line {line_number}: {package_name}=={expected_version} is not installed")
    else:
        if actual_version != expected_version:
            problems.append(
                f"line {line_number}: {package_name} expected {expected_version}, found {actual_version}"
            )

if problems:
    print("\n".join(problems))
    raise SystemExit(1)
PY
)"; then
        echo "$check_output" >&2
        die "Python environment does not match $REQUIREMENTS_BASENAME. Run: $PYTHON_BIN -m pip install -r $REQUIREMENTS_BASENAME"
    fi
}

resolve_python() {
    local requested="${1:-}"
    local -a candidates=()
    local candidate

    if [[ -n "$requested" ]]; then
        candidates+=("$requested")
    else
        [[ -n "${FRHEED_PYTHON:-}" ]] && candidates+=("${FRHEED_PYTHON}")
        [[ -n "${VIRTUAL_ENV:-}" ]] && candidates+=("${VIRTUAL_ENV}/bin/python")
        [[ -n "${CONDA_PREFIX:-}" ]] && candidates+=("${CONDA_PREFIX}/bin/python")
        candidates+=(
            "$PROJECT_ROOT/.venv/bin/python"
            "$PROJECT_ROOT/venv/bin/python"
            "$PROJECT_ROOT/env/bin/python"
        )
        if have_cmd python3; then
            candidates+=("python3")
        fi
        if have_cmd python; then
            candidates+=("python")
        fi
    fi

    local seen=""
    for candidate in "${candidates[@]}"; do
        [[ -n "$candidate" ]] || continue
        if [[ "$candidate" == /* || "$candidate" == ./* || "$candidate" == ../* || "$candidate" == ~* ]]; then
            candidate="$(eval printf '%s' "$candidate")"
            [[ -x "$candidate" ]] || continue
        elif ! have_cmd "$candidate"; then
            continue
        fi
        local resolved
        resolved="$("$candidate" -c 'import sys; print(sys.executable)' 2>/dev/null || true)"
        [[ -n "$resolved" ]] || continue
        if [[ ":$seen:" == *":$resolved:"* ]]; then
            continue
        fi
        seen="${seen}:$resolved"
        if "$resolved" - <<'PY' >/dev/null 2>&1
import PyInstaller  # noqa: F401
import qfluentwidgets  # noqa: F401
import superqt  # noqa: F401
from PyQt6 import QtCore
from modules.ui.dependencies import validate_ui_dependencies
validate_ui_dependencies()
PY
        then
            echo "$resolved"
            return 0
        fi
    done

    return 1
}

PYTHON_BIN="$(resolve_python "$PYTHON_BIN")" || die "No suitable Python found. Need a Python that can import PyInstaller and PyQt6.QtCore. Install macOS dependencies with: python -m pip install -r $REQUIREMENTS_BASENAME"

PY_INFO="$("$PYTHON_BIN" - <<'PY'
import json
import sys
from PyQt6 import QtCore
import PyInstaller
print(json.dumps({
    "python": sys.executable,
    "version": sys.version.split()[0],
    "qt": QtCore.QT_VERSION_STR,
    "pyinstaller": PyInstaller.__version__,
}, ensure_ascii=False))
PY
)"

PY_ARCH="$("$PYTHON_BIN" - <<'PY'
import platform
print(platform.machine())
PY
)"
check_platform_requirements "$REQUIREMENTS_FILE"

add_data_arg() {
    local path="$1"
    local dest="$2"
    PYI_ARGS+=("--add-data" "${path}:${dest}")
}

if [[ "$CLEAN" -eq 1 ]]; then
    rm -rf "$PROJECT_ROOT/$OUTPUT_DIR" "$PROJECT_ROOT/$WORK_DIR" "$PROJECT_ROOT/$SPEC_DIR"
fi

mkdir -p "$PROJECT_ROOT/$OUTPUT_DIR" "$PROJECT_ROOT/$WORK_DIR" "$PROJECT_ROOT/$SPEC_DIR"

ICON_PATH="$PROJECT_ROOT/icons/updated FRHEED icon.icns"
if [[ ! -f "$ICON_PATH" ]]; then
    ICON_PATH=""
fi

PYI_ARGS=(
    -m PyInstaller
    --noconfirm
    --windowed
    --name "$APP_NAME"
    --distpath "$OUTPUT_DIR"
    --workpath "$WORK_DIR"
    --specpath "$SPEC_DIR"
    --hidden-import PyQt6
    --hidden-import PyQt6.QtCore
    --hidden-import PyQt6.QtGui
    --hidden-import PyQt6.QtWidgets
    --hidden-import qfluentwidgets
    --hidden-import qframelesswindow
    --hidden-import superqt
    --hidden-import qtpy
    --copy-metadata PyQt6-Fluent-Widgets
    --copy-metadata PyQt6-Frameless-Window
    --copy-metadata superqt
    --copy-metadata QtPy
    --hidden-import vispy.app.backends._pyqt6
    --hidden-import qimage2ndarray
    --hidden-import modules.ui.system_notifications
    --hidden-import modules.ui.native_notifications
    --hidden-import objc
    --hidden-import Foundation
    --hidden-import UserNotifications
    --hidden-import pyexpat
    --hidden-import xml.parsers.expat
    --collect-data vispy
    --collect-data qfluentwidgets
    --exclude-module PySide6
    --exclude-module PySide6.QtCore
    --exclude-module PySide6.QtGui
    --exclude-module PySide6.QtWidgets
    --exclude-module PySide6.QtOpenGL
    --exclude-module PySide6.QtOpenGLWidgets
    --exclude-module PySide6.QtTest
    --exclude-module shiboken6
    --osx-bundle-identifier com.frheed.app
    --osx-entitlements-file "$PROJECT_ROOT/scripts/pyinstaller_macos.entitlements"
)

add_data_arg "$PROJECT_ROOT/icons" "icons"
add_data_arg "$PROJECT_ROOT/resources" "resources"

if [[ -f "$PROJECT_ROOT/resources_rc.py" ]]; then
    add_data_arg "$PROJECT_ROOT/resources_rc.py" "."
fi

if [[ "$INCLUDE_MVIMPORT" -eq 1 && -d "$PROJECT_ROOT/MvImport" ]]; then
    add_data_arg "$PROJECT_ROOT/MvImport" "MvImport"
fi

if [[ -n "$ICON_PATH" ]]; then
    PYI_ARGS+=(--icon "$ICON_PATH")
fi

if "$PYTHON_BIN" -c 'import importlib.util; raise SystemExit(0 if importlib.util.find_spec("hik_camera") else 1)' >/dev/null 2>&1; then
    if [[ "$PY_ARCH" != "x86_64" ]]; then
        die "hik_camera is installed, but macOS HikRobot support requires an x86_64 Python runtime under Rosetta. Current architecture: $PY_ARCH"
    fi
    [[ -d /Library/MVS_SDK/Samples/Python/MvImport ]] || die "HikRobot support requires /Library/MVS_SDK/Samples/Python/MvImport"
    [[ -f /Library/MVS_SDK/lib/libMvCameraControl.dylib ]] || die "HikRobot support requires /Library/MVS_SDK/lib/libMvCameraControl.dylib"
    PYI_ARGS+=(
        --hidden-import hik_camera
        --hidden-import hik_camera.hik_camera
        --collect-data hik_camera
        --hidden-import boxx
        --hidden-import process_raw
        --hidden-import modules.hikrobot_compat
    )
fi

PYI_ARGS+=(FRHEED.py)

echo "Using Python: $PYTHON_BIN"
echo "Requirements: $REQUIREMENTS_BASENAME"
echo "Python info:  $PY_INFO"
echo "Python arch:  $PY_ARCH"
echo "Output dir:   $OUTPUT_DIR"
echo "Work dir:     $WORK_DIR"
echo "Spec dir:     $SPEC_DIR"

if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "Dry run command:"
    printf ' %q' "$PYTHON_BIN" "${PYI_ARGS[@]}"
    echo
    exit 0
fi

"$PYTHON_BIN" "${PYI_ARGS[@]}"

APP_BUNDLE="$OUTPUT_DIR/$APP_NAME.app"
INFO_PLIST="$APP_BUNDLE/Contents/Info.plist"
if [[ -f "$INFO_PLIST" ]]; then
    if find "$APP_BUNDLE" -type f \( -iname 'config.ini' -o -iname 'config_default.ini' \) -print -quit | grep -q .; then
        die "Application bundle contains a user or developer configuration file"
    fi
    SIMULATION_IMAGE="$PROJECT_ROOT/rheed_spots.png"
    APP_RESOURCES="$APP_BUNDLE/Contents/Resources"
    [[ -f "$SIMULATION_IMAGE" ]] || die "Missing simulation image: $SIMULATION_IMAGE"
    mkdir -p "$APP_RESOURCES"
    ditto "$SIMULATION_IMAGE" "$APP_RESOURCES/rheed_spots.png"
    cmp -s "$SIMULATION_IMAGE" "$APP_RESOURCES/rheed_spots.png" || \
        die "Packaged simulation image does not match the source asset"
    "$PYTHON_BIN" - "$INFO_PLIST" "$CAMERA_USAGE_DESCRIPTION" <<'PY'
import plistlib
import sys
from pathlib import Path

path = Path(sys.argv[1])
with path.open("rb") as stream:
    info = plistlib.load(stream)
info["NSCameraUsageDescription"] = sys.argv[2]
with path.open("wb") as stream:
    plistlib.dump(info, stream, sort_keys=False)
PY
    codesign --force --deep --sign - "$APP_BUNDLE"
fi
