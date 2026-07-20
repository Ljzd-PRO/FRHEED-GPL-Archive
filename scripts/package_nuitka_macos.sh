#!/usr/bin/env bash
# Build one architecture-specific FRHEED.app bundle with Nuitka.

set -euo pipefail

PYTHON_BIN="${FRHEED_PYTHON:-}"
TARGET_ARCH=""
OUTPUT_DIR=""
JOBS=""
SHOW_SCONS=0
USE_CLANG=0
LOW_MEMORY=0
FORCE=0
DRY_RUN=0
EXPECTED_VERSION=""
APP_NAME="FRHEED"
BUNDLE_ID="com.frheed.app"
MINIMUM_MACOS="13.0"
CAMERA_USAGE_DESCRIPTION="FRHEED needs camera access to capture images from USB and supported industrial cameras."
REQUIREMENTS_BASENAME="requirements-macos.txt"

usage() {
    cat <<'EOF'
Usage: package_nuitka_macos.sh [options]

Build one architecture-specific FRHEED.app bundle. The application version is
always read from modules/version.py.

Options:
  --python PATH                 Python executable to use.
  --arch ARCH                   Target architecture: arm64 or x86_64.
  --output-dir DIR              Output directory. Default: dist_nuitka_macos/ARCH
  --jobs N                      Nuitka job count. Default: min(cpu, 8)
  --show-scons                  Pass --show-scons to Nuitka.
  --clang                       Pass --clang to Nuitka.
  --low-memory                  Pass --low-memory to Nuitka.
  --force                       Ignore a stale build lock.
  --dry-run                     Validate and print the Nuitka command only.
  --expected-version VERSION    Fail unless modules/version.py matches VERSION.
  --bundle-id ID                Bundle identifier. Default: com.frheed.app
  --camera-usage TEXT           NSCameraUsageDescription string.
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

cpu_count() {
    local count
    count="$(sysctl -n hw.ncpu 2>/dev/null || echo 1)"
    if [[ -z "$count" || "$count" -lt 1 ]]; then
        count=1
    fi
    if [[ "$count" -gt 8 ]]; then
        count=8
    fi
    echo "$count"
}

JOBS="$(cpu_count)"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --python)
            [[ $# -ge 2 ]] || die "--python requires a value"
            PYTHON_BIN="$2"
            shift 2
            ;;
        --arch)
            [[ $# -ge 2 ]] || die "--arch requires a value"
            TARGET_ARCH="$2"
            shift 2
            ;;
        --output-dir)
            [[ $# -ge 2 ]] || die "--output-dir requires a value"
            OUTPUT_DIR="$2"
            shift 2
            ;;
        --jobs)
            [[ $# -ge 2 ]] || die "--jobs requires a value"
            JOBS="$2"
            shift 2
            ;;
        --show-scons)
            SHOW_SCONS=1
            shift
            ;;
        --clang)
            USE_CLANG=1
            shift
            ;;
        --low-memory)
            LOW_MEMORY=1
            shift
            ;;
        --force)
            FORCE=1
            shift
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        --expected-version|--app-version)
            [[ $# -ge 2 ]] || die "$1 requires a value"
            EXPECTED_VERSION="$2"
            shift 2
            ;;
        --bundle-id)
            [[ $# -ge 2 ]] || die "--bundle-id requires a value"
            BUNDLE_ID="$2"
            shift 2
            ;;
        --camera-usage)
            [[ $# -ge 2 ]] || die "--camera-usage requires a value"
            CAMERA_USAGE_DESCRIPTION="$2"
            shift 2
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

[[ "$(uname -s)" == "Darwin" ]] || die "This script can only run on macOS"
[[ -z "$TARGET_ARCH" || "$TARGET_ARCH" == "arm64" || "$TARGET_ARCH" == "x86_64" ]] || \
    die "--arch must be arm64 or x86_64"
[[ "$JOBS" =~ ^[0-9]+$ ]] || die "--jobs must be an integer"
[[ "$JOBS" -ge 1 ]] || die "--jobs must be >= 1"
for command_name in codesign ditto file install_name_tool lipo otool plutil xattr; do
    have_cmd "$command_name" || die "Required macOS tool is unavailable: $command_name"
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$PROJECT_ROOT"
REQUIREMENTS_FILE="$PROJECT_ROOT/$REQUIREMENTS_BASENAME"
METADATA_HELPER="$SCRIPT_DIR/macos_release_metadata.py"
[[ -f "$REQUIREMENTS_FILE" ]] || die "Missing $REQUIREMENTS_BASENAME"
[[ -f "$METADATA_HELPER" ]] || die "Missing scripts/macos_release_metadata.py"

resolve_python() {
    local requested="${1:-}"
    local -a candidates=()
    local candidate resolved candidate_arch

    if [[ -n "$requested" ]]; then
        candidates+=("$requested")
    else
        [[ -n "${FRHEED_PYTHON:-}" ]] && candidates+=("${FRHEED_PYTHON}")
        if [[ "$TARGET_ARCH" == "x86_64" ]]; then
            candidates+=("$PROJECT_ROOT/.venv-rosetta-py313/bin/python")
        elif [[ "$TARGET_ARCH" == "arm64" ]]; then
            candidates+=("$PROJECT_ROOT/.venv/bin/python")
        else
            candidates+=(
                "$PROJECT_ROOT/.venv/bin/python"
                "$PROJECT_ROOT/.venv-rosetta-py313/bin/python"
            )
        fi
        [[ -n "${VIRTUAL_ENV:-}" ]] && candidates+=("${VIRTUAL_ENV}/bin/python")
        [[ -n "${CONDA_PREFIX:-}" ]] && candidates+=("${CONDA_PREFIX}/bin/python")
        have_cmd python3 && candidates+=("python3")
        have_cmd python && candidates+=("python")
    fi

    for candidate in "${candidates[@]}"; do
        [[ -n "$candidate" ]] || continue
        if [[ "$candidate" == */* ]]; then
            [[ -x "$candidate" ]] || continue
        elif ! have_cmd "$candidate"; then
            continue
        fi
        resolved="$("$candidate" -c 'import sys; print(sys.executable)' 2>/dev/null || true)"
        [[ -n "$resolved" ]] || continue
        candidate_arch="$("$resolved" -c 'import platform; print(platform.machine())' 2>/dev/null || true)"
        if [[ -n "$TARGET_ARCH" && "$candidate_arch" != "$TARGET_ARCH" ]]; then
            continue
        fi
        if "$resolved" - <<'PY' >/dev/null 2>&1
import ctypes
import nuitka
import qfluentwidgets
import superqt
from PIL import Image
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

PYTHON_BIN="$(resolve_python "$PYTHON_BIN")" || \
    die "No suitable Python found for ${TARGET_ARCH:-the macOS build}. Install dependencies from $REQUIREMENTS_BASENAME."

PY_ARCH="$("$PYTHON_BIN" -c 'import platform; print(platform.machine())')"
if [[ -z "$TARGET_ARCH" ]]; then
    TARGET_ARCH="$PY_ARCH"
fi
[[ "$PY_ARCH" == "$TARGET_ARCH" ]] || \
    die "Python architecture $PY_ARCH does not match requested architecture $TARGET_ARCH"

if [[ -z "$OUTPUT_DIR" ]]; then
    OUTPUT_DIR="dist_nuitka_macos/$TARGET_ARCH"
fi
if [[ "$OUTPUT_DIR" != /* ]]; then
    OUTPUT_DIR="$PROJECT_ROOT/$OUTPUT_DIR"
fi

VERSION_JSON="$("$PYTHON_BIN" "$METADATA_HELPER" version --version-file "$PROJECT_ROOT/modules/version.py")"
VERSION_LINES="$("$PYTHON_BIN" - "$VERSION_JSON" <<'PY'
import json
import sys
info = json.loads(sys.argv[1])
print(info["app_version"])
print(info["short_version"])
print(info["bundle_version"])
PY
)"
APP_VERSION="$(printf '%s\n' "$VERSION_LINES" | sed -n '1p')"
SHORT_VERSION="$(printf '%s\n' "$VERSION_LINES" | sed -n '2p')"
BUNDLE_VERSION="$(printf '%s\n' "$VERSION_LINES" | sed -n '3p')"
if [[ -n "$EXPECTED_VERSION" && "$EXPECTED_VERSION" != "$APP_VERSION" ]]; then
    die "Expected version $EXPECTED_VERSION, but modules/version.py contains $APP_VERSION"
fi

check_platform_requirements() {
    local requirements_file="$1"
    local check_output
    if ! check_output="$("$PYTHON_BIN" - "$requirements_file" <<'PY'
from __future__ import annotations

import importlib.metadata as metadata
import sys
from pathlib import Path

from packaging.requirements import Requirement

requirements_path = Path(sys.argv[1])
problems = []
for line_number, raw_line in enumerate(requirements_path.read_text(encoding="utf-8").splitlines(), 1):
    line = raw_line.strip()
    if not line or line.startswith(("#", "-")):
        continue
    try:
        requirement = Requirement(line)
    except Exception as exc:
        problems.append(f"line {line_number}: invalid requirement: {exc}")
        continue
    if requirement.marker is not None and not requirement.marker.evaluate():
        continue
    try:
        actual_version = metadata.version(requirement.name)
    except metadata.PackageNotFoundError:
        problems.append(f"line {line_number}: {requirement.name} is not installed")
        continue
    if requirement.specifier and not requirement.specifier.contains(actual_version, prereleases=True):
        problems.append(
            f"line {line_number}: {requirement.name} requires {requirement.specifier}, found {actual_version}"
        )

if problems:
    print("\n".join(problems))
    raise SystemExit(1)
PY
)"; then
        echo "$check_output" >&2
        die "Python environment does not match $REQUIREMENTS_BASENAME. Run: uv pip install --python $PYTHON_BIN -r $REQUIREMENTS_BASENAME"
    fi
}

check_platform_requirements "$REQUIREMENTS_FILE"

PYTHON_VERSION="$("$PYTHON_BIN" -c 'import sys; print(sys.version.split()[0])')"
QT_VERSION="$("$PYTHON_BIN" -c 'from PyQt6 import QtCore; print(QtCore.QT_VERSION_STR)')"
NUITKA_VERSION="$("$PYTHON_BIN" -m nuitka --version | sed -n '1p')"
QT_CORE_EXTENSION="$("$PYTHON_BIN" -c 'from PyQt6 import QtCore; print(QtCore.__file__)')"
QT_ARCHES="$(lipo -archs "$QT_CORE_EXTENSION" 2>/dev/null || true)"
[[ " $QT_ARCHES " == *" $TARGET_ARCH "* ]] || \
    die "PyQt6 QtCore does not contain $TARGET_ARCH: $QT_CORE_EXTENSION ($QT_ARCHES)"
QT_CORE_FRAMEWORK="$("$PYTHON_BIN" - <<'PY'
from pathlib import Path
import PyQt6

print(Path(PyQt6.__file__).resolve().parent / "Qt6" / "lib" / "QtCore.framework")
PY
)"
QT_CORE_FRAMEWORK_BINARY="$QT_CORE_FRAMEWORK/Versions/A/QtCore"
[[ -f "$QT_CORE_FRAMEWORK_BINARY" ]] || \
    die "PyQt6 QtCore.framework is incomplete: $QT_CORE_FRAMEWORK"
QT_FRAMEWORK_ARCHES="$(lipo -archs "$QT_CORE_FRAMEWORK_BINARY" 2>/dev/null || true)"
[[ " $QT_FRAMEWORK_ARCHES " == *" $TARGET_ARCH "* ]] || \
    die "PyQt6 QtCore.framework does not contain $TARGET_ARCH: $QT_FRAMEWORK_ARCHES"

[[ -f "$PROJECT_ROOT/resources/resources.rcc" ]] || die "Missing resources/resources.rcc"
if [[ "$PROJECT_ROOT/resources/resources.qrc" -nt "$PROJECT_ROOT/resources/resources.rcc" ]]; then
    die "resources/resources.rcc is stale. Regenerate it before creating a release."
fi
ICON_PATH="$PROJECT_ROOT/icons/updated FRHEED icon.icns"
[[ -f "$ICON_PATH" ]] || die "Missing macOS application icon: $ICON_PATH"
SIMULATION_IMAGE="$PROJECT_ROOT/rheed_spots.png"
[[ -f "$SIMULATION_IMAGE" ]] || die "Missing simulation image: $SIMULATION_IMAGE"

mkdir -p "$OUTPUT_DIR"
LOCK_PATH="$OUTPUT_DIR/package_nuitka.lock"
REPORT_PATH="$OUTPUT_DIR/FRHEED-$TARGET_ARCH-nuitka-report.xml"
if [[ -f "$LOCK_PATH" && "$FORCE" -ne 1 && "$DRY_RUN" -ne 1 ]]; then
    LOCK_PID="$(head -n 1 "$LOCK_PATH" 2>/dev/null || true)"
    if [[ -n "$LOCK_PID" ]] && kill -0 "$LOCK_PID" 2>/dev/null; then
        die "Packaging lock exists for PID $LOCK_PID. Stop it or rerun with --force."
    fi
    rm -f "$LOCK_PATH"
fi
if [[ "$DRY_RUN" -ne 1 ]]; then
    echo "$$" > "$LOCK_PATH"
    trap 'rm -f "$LOCK_PATH"' EXIT
fi

declare -a CAMERA_PACKAGES=()
if "$PYTHON_BIN" -c 'import importlib.util; raise SystemExit(0 if importlib.util.find_spec("pypylon") else 1)' >/dev/null 2>&1; then
    CAMERA_PACKAGES+=("--include-package=pypylon")
fi
if "$PYTHON_BIN" -c 'import importlib.util; raise SystemExit(0 if importlib.util.find_spec("freetype") else 1)' >/dev/null 2>&1; then
    CAMERA_PACKAGES+=("--include-package=freetype")
fi

if [[ "$TARGET_ARCH" == "x86_64" ]]; then
    "$PYTHON_BIN" - <<'PY' >/dev/null 2>&1 || \
        die "The x86_64 release requires a working HikRobot compatibility bridge and Python dependencies"
from modules.hikrobot_compat import get_backend_status
status = get_backend_status(force_refresh=True)
if not status.available:
    raise SystemExit(f"{status.reason} {status.detail}")
import boxx
import process_raw
import pidng
PY
    [[ -d /Library/MVS_SDK/Samples/Python/MvImport ]] || \
        die "HikRobot support requires /Library/MVS_SDK/Samples/Python/MvImport"
    [[ -f /Library/MVS_SDK/lib/libMvCameraControl.dylib ]] || \
        die "HikRobot support requires /Library/MVS_SDK/lib/libMvCameraControl.dylib"
    MVS_ARCHES="$(lipo -archs /Library/MVS_SDK/lib/libMvCameraControl.dylib 2>/dev/null || true)"
    [[ " $MVS_ARCHES " == *" x86_64 "* ]] || die "MVS SDK does not contain x86_64"
    CAMERA_PACKAGES+=(
        "--include-package=hik_camera"
        "--include-package-data=hik_camera"
        "--include-package=boxx"
        "--include-package=process_raw"
        "--include-package=pidng"
    )
else
    CAMERA_PACKAGES+=(
        "--nofollow-import-to=hik_camera"
        "--nofollow-import-to=boxx"
        "--nofollow-import-to=process_raw"
        "--nofollow-import-to=pidng"
        "--nofollow-import-to=MvImport"
    )
fi

ARGS=(
    -m nuitka
    --mode=app
    --assume-yes-for-downloads
    --enable-plugin=pyqt6
    --disable-plugin=options-nanny
    --jobs="$JOBS"
    --output-dir="$OUTPUT_DIR"
    --remove-output
    --report="$REPORT_PATH"
    --include-package=modules
    --include-package=qfluentwidgets
    --include-package=qframelesswindow
    --include-package=superqt
    --include-package=qtpy
    --include-module=modules.ui.system_notifications
    --include-module=modules.ui.native_notifications
    --include-module=objc
    --include-package=Foundation
    --include-package=UserNotifications
    --include-distribution-metadata=PyQt6-Fluent-Widgets
    --include-distribution-metadata=PyQt6-Frameless-Window
    --include-distribution-metadata=superqt
    --include-distribution-metadata=QtPy
    --include-module=ctypes
    --include-module=xml.parsers.expat
    --include-module=pyexpat
    --include-module=vispy.app.backends._pyqt6
    --include-package-data=vispy
    --include-package-data=qfluentwidgets
    --nofollow-import-to=*.tests
    --nofollow-import-to=*.test
    --nofollow-import-to=*.examples
    --nofollow-import-to=matplotlib.backends.backend_gtk*
    --nofollow-import-to=matplotlib.backends.backend_macosx
    --nofollow-import-to=matplotlib.backends.backend_tk*
    --noinclude-pytest-mode=nofollow
    --noinclude-unittest-mode=nofollow
    --noinclude-IPython-mode=nofollow
    --noinclude-dask-mode=nofollow
    --noinclude-numba-mode=nofollow
    --noinclude-setuptools-mode=nofollow
    --noinclude-data-files=*/tests/*
    --noinclude-data-files=*/test/*
    --noinclude-data-files=*/examples/*
    --include-data-dir=icons=icons
    --include-data-dir=resources=resources
    --macos-target-arch="$TARGET_ARCH"
    --macos-app-name="$APP_NAME"
    --macos-app-version="$SHORT_VERSION"
    --macos-signed-app-name="$BUNDLE_ID"
    --macos-app-protected-resource="NSCameraUsageDescription:$CAMERA_USAGE_DESCRIPTION"
    --macos-app-icon="$ICON_PATH"
)

[[ -f "$PROJECT_ROOT/resources_rc.py" ]] && ARGS+=("--include-module=resources_rc")
[[ "$SHOW_SCONS" -eq 1 ]] && ARGS+=("--show-scons")
[[ "$USE_CLANG" -eq 1 ]] && ARGS+=("--clang")
[[ "$LOW_MEMORY" -eq 1 ]] && ARGS+=("--low-memory")
ARGS+=("${CAMERA_PACKAGES[@]}")
ARGS+=(FRHEED.py)

repair_qtcore_framework() {
    local app_bundle="$1"
    local macos_dir="$app_bundle/Contents/MacOS"
    local frameworks_dir="$app_bundle/Contents/Frameworks"
    local target_framework="$frameworks_dir/QtCore.framework"
    local target_version="$target_framework/Versions/A"
    local source_resources="$QT_CORE_FRAMEWORK/Resources"
    local old_reference="@executable_path/QtCore"
    local new_reference="@executable_path/../Frameworks/QtCore.framework/Versions/A/QtCore"
    local candidate description install_output
    local rewritten=0
    local remaining=0

    [[ -f "$macos_dir/QtCore" ]] || die "Nuitka output is missing the flattened QtCore library"
    if [[ ! -d "$source_resources" ]]; then
        source_resources="$QT_CORE_FRAMEWORK/Versions/A/Resources"
    fi
    [[ -f "$source_resources/Info.plist" ]] || \
        die "PyQt6 QtCore.framework is missing Resources/Info.plist"

    rm -rf "$target_framework"
    mkdir -p "$target_version/Resources"
    ditto "$QT_CORE_FRAMEWORK_BINARY" "$target_version/QtCore"
    ditto "$source_resources" "$target_version/Resources"
    ln -s A "$target_framework/Versions/Current"
    ln -s Versions/Current/QtCore "$target_framework/QtCore"
    ln -s Versions/Current/Resources "$target_framework/Resources"

    while IFS= read -r -d '' candidate; do
        description="$(file -b "$candidate" 2>/dev/null || true)"
        [[ "$description" == *"Mach-O"* ]] || continue
        if otool -L "$candidate" 2>/dev/null \
            | awk -v reference="$old_reference" '$1 == reference { found=1 } END { exit !found }'; then
            if ! install_output="$(install_name_tool -change \
                "$old_reference" "$new_reference" "$candidate" 2>&1)"; then
                [[ -z "$install_output" ]] || echo "$install_output" >&2
                die "Could not repair the QtCore dependency in $candidate"
            fi
            rewritten=$((rewritten + 1))
        fi
    done < <(find "$app_bundle" -type f -print0)

    [[ "$rewritten" -gt 0 ]] || die "No flattened QtCore dependencies were found in the Nuitka app"
    rm -f "$macos_dir/QtCore"
    while IFS= read -r -d '' candidate; do
        [[ "$(file -b "$candidate" 2>/dev/null || true)" == *"Mach-O"* ]] || continue
        if otool -L "$candidate" 2>/dev/null \
            | awk -v reference="$old_reference" '$1 == reference { found=1 } END { exit !found }'; then
            remaining=1
            break
        fi
    done < <(find "$app_bundle" -type f -print0)
    [[ "$remaining" -eq 0 ]] || die "A flattened QtCore dependency remains after framework repair"
    echo "Repaired QtCore.framework and rewrote $rewritten Mach-O dependencies."
}

install_app_resources() {
    local app_bundle="$1"
    local resources_dir="$app_bundle/Contents/Resources"
    local target_image="$resources_dir/rheed_spots.png"

    mkdir -p "$resources_dir"
    ditto "$SIMULATION_IMAGE" "$target_image"
    [[ -f "$target_image" ]] || die "Could not install simulation image in app resources"
    cmp -s "$SIMULATION_IMAGE" "$target_image" || \
        die "Packaged simulation image does not match the source asset"
}

assert_no_bundled_config() {
    local app_bundle="$1"
    local bundled_config
    bundled_config="$(find "$app_bundle" -type f \
        \( -iname 'config.ini' -o -iname 'config_default.ini' \) \
        -print -quit)"
    [[ -z "$bundled_config" ]] || \
        die "Application bundle contains a user or developer configuration file: $bundled_config"
}

echo "Using Python:      $PYTHON_BIN"
echo "Target arch:       $TARGET_ARCH"
echo "Application:       $APP_NAME $APP_VERSION"
echo "Bundle versions:   $SHORT_VERSION ($BUNDLE_VERSION)"
echo "Bundle identifier: $BUNDLE_ID"
echo "Python/Nuitka:     $PYTHON_VERSION / $NUITKA_VERSION"
echo "Qt version:        $QT_VERSION"
echo "Output dir:        $OUTPUT_DIR"
echo "Jobs:              $JOBS"

if [[ "$DRY_RUN" -eq 1 ]]; then
    declare -a VALIDATION_ARGS=()
    for ((index = 0; index < ${#ARGS[@]} - 1; index++)); do
        VALIDATION_ARGS+=("${ARGS[$index]}")
    done
    "$PYTHON_BIN" "${VALIDATION_ARGS[@]}" --version >/dev/null
    echo "Dry run command:"
    printf ' %q' "$PYTHON_BIN" "${ARGS[@]}"
    echo
    exit 0
fi

"$PYTHON_BIN" "${ARGS[@]}"

APP_BUNDLE="$OUTPUT_DIR/$APP_NAME.app"
if [[ ! -d "$APP_BUNDLE" ]]; then
    APP_BUNDLE="$(find "$OUTPUT_DIR" -maxdepth 2 -type d -name '*.app' -print | head -n 1)"
fi
[[ -n "$APP_BUNDLE" && -d "$APP_BUNDLE" ]] || die "Nuitka did not create an application bundle"

# Nuitka 4.1 flattens QtCore.framework, which crashes PyQt6 6.11 during
# macOS permission-plugin initialization. Restore the framework metadata and
# point every bundled Qt binary at the standard framework location.
repair_qtcore_framework "$APP_BUNDLE"
install_app_resources "$APP_BUNDLE"
assert_no_bundled_config "$APP_BUNDLE"

"$PYTHON_BIN" "$METADATA_HELPER" finalize-app \
    --app "$APP_BUNDLE" \
    --version "$APP_VERSION" \
    --bundle-id "$BUNDLE_ID" \
    --minimum-macos "$MINIMUM_MACOS" \
    --camera-usage "$CAMERA_USAGE_DESCRIPTION" >/dev/null

xattr -cr "$APP_BUNDLE"
codesign --force --sign - --timestamp=none "$APP_BUNDLE/Contents/Frameworks/QtCore.framework"
codesign --force --deep --sign - --timestamp=none "$APP_BUNDLE"
codesign --verify --deep --strict --verbose=2 "$APP_BUNDLE"
plutil -lint "$APP_BUNDLE/Contents/Info.plist" >/dev/null

EXECUTABLE_NAME="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$APP_BUNDLE/Contents/Info.plist")"
EXECUTABLE_PATH="$APP_BUNDLE/Contents/MacOS/$EXECUTABLE_NAME"
[[ -x "$EXECUTABLE_PATH" ]] || die "Missing application executable: $EXECUTABLE_PATH"
EXECUTABLE_ARCHES="$(lipo -archs "$EXECUTABLE_PATH" 2>/dev/null || true)"
[[ " $EXECUTABLE_ARCHES " == *" $TARGET_ARCH "* ]] || \
    die "Application executable does not contain $TARGET_ARCH: $EXECUTABLE_ARCHES"

echo "Application bundle: $APP_BUNDLE"
echo "FRHEED_APP_BUNDLE=$APP_BUNDLE"
