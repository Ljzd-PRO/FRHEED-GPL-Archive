#!/usr/bin/env bash
# Build architecture-specific FRHEED applications and polished macOS DMGs.

set -euo pipefail

RELEASE_ARCH="all"
PYTHON_ARM64=""
PYTHON_X86_64=""
OUTPUT_ROOT="dist_release_macos"
JOBS=""
SYNC_DEPS=0
ALLOW_DIRTY=0
SIMPLE_DMG=0
FORCE=0
DRY_RUN=0
BUNDLE_ID="com.frheed.app"
MINIMUM_MACOS="13.0"
APP_NAME="FRHEED"
BUILD_SUCCEEDED=0
ACTIVE_MOUNT=""
WORK_ROOT=""

usage() {
    cat <<'EOF'
Usage: release_nuitka_macos.sh [options]

Build final FRHEED macOS DMG artifacts with Nuitka.

Options:
  --arch ARCH                   all, arm64, or x86_64. Default: all
  --python-arm64 PATH           arm64 Python. Default: .venv/bin/python
  --python-x86_64 PATH          x86_64 Python. Default: .venv-rosetta-py313/bin/python
  --output-dir DIR              Release root. Default: dist_release_macos
  --jobs N                      Nuitka job count forwarded to app builds.
  --sync-deps                   Install requirements into selected environments with uv.
  --allow-dirty                 Allow releases from a dirty Git worktree.
  --simple-dmg                  Skip Finder background and icon positioning.
  --force                       Replace existing artifacts for the current version.
  --dry-run                     Validate and print both Nuitka build commands.
  --bundle-id ID                Bundle identifier. Default: com.frheed.app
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
        --arch)
            [[ $# -ge 2 ]] || die "--arch requires a value"
            RELEASE_ARCH="$2"
            shift 2
            ;;
        --python-arm64)
            [[ $# -ge 2 ]] || die "--python-arm64 requires a value"
            PYTHON_ARM64="$2"
            shift 2
            ;;
        --python-x86_64)
            [[ $# -ge 2 ]] || die "--python-x86_64 requires a value"
            PYTHON_X86_64="$2"
            shift 2
            ;;
        --output-dir)
            [[ $# -ge 2 ]] || die "--output-dir requires a value"
            OUTPUT_ROOT="$2"
            shift 2
            ;;
        --jobs)
            [[ $# -ge 2 ]] || die "--jobs requires a value"
            JOBS="$2"
            shift 2
            ;;
        --sync-deps)
            SYNC_DEPS=1
            shift
            ;;
        --allow-dirty)
            ALLOW_DIRTY=1
            shift
            ;;
        --simple-dmg)
            SIMPLE_DMG=1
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
        --bundle-id)
            [[ $# -ge 2 ]] || die "--bundle-id requires a value"
            BUNDLE_ID="$2"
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
[[ "$RELEASE_ARCH" == "all" || "$RELEASE_ARCH" == "arm64" || "$RELEASE_ARCH" == "x86_64" ]] || \
    die "--arch must be all, arm64, or x86_64"
if [[ -n "$JOBS" ]]; then
    [[ "$JOBS" =~ ^[0-9]+$ && "$JOBS" -ge 1 ]] || die "--jobs must be a positive integer"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PACKAGE_SCRIPT="$SCRIPT_DIR/package_nuitka_macos.sh"
METADATA_HELPER="$SCRIPT_DIR/macos_release_metadata.py"
REQUIREMENTS_FILE="$PROJECT_ROOT/requirements-macos.txt"
ICON_PATH="$PROJECT_ROOT/icons/updated FRHEED icon.icns"
cd "$PROJECT_ROOT"

[[ -f "$PACKAGE_SCRIPT" ]] || die "Missing scripts/package_nuitka_macos.sh"
[[ -f "$METADATA_HELPER" ]] || die "Missing scripts/macos_release_metadata.py"
[[ -f "$REQUIREMENTS_FILE" ]] || die "Missing requirements-macos.txt"
[[ -f "$ICON_PATH" ]] || die "Missing macOS icon: $ICON_PATH"
for command_name in hdiutil codesign lipo file otool plutil ditto shasum xattr; do
    have_cmd "$command_name" || die "Required macOS command not found: $command_name"
done
if [[ "$SIMPLE_DMG" -ne 1 ]]; then
    have_cmd osascript || die "Polished DMG creation requires osascript"
    have_cmd SetFile || die "Polished DMG creation requires SetFile"
    have_cmd tiffutil || die "Retina DMG artwork requires tiffutil"
fi

if [[ -z "$PYTHON_ARM64" ]]; then
    PYTHON_ARM64="$PROJECT_ROOT/.venv/bin/python"
fi
if [[ -z "$PYTHON_X86_64" ]]; then
    PYTHON_X86_64="$PROJECT_ROOT/.venv-rosetta-py313/bin/python"
fi

declare -a ARCHES=()
if [[ "$RELEASE_ARCH" == "all" ]]; then
    ARCHES=(arm64 x86_64)
else
    ARCHES=("$RELEASE_ARCH")
fi

python_for_arch() {
    if [[ "$1" == "arm64" ]]; then
        echo "$PYTHON_ARM64"
    else
        echo "$PYTHON_X86_64"
    fi
}

for arch in "${ARCHES[@]}"; do
    python_bin="$(python_for_arch "$arch")"
    [[ -x "$python_bin" ]] || die "Python for $arch is not executable: $python_bin"
    actual_arch="$("$python_bin" -c 'import platform; print(platform.machine())')"
    [[ "$actual_arch" == "$arch" ]] || \
        die "Python for $arch reports architecture $actual_arch: $python_bin"
done

VERSION_PYTHON="$(python_for_arch "${ARCHES[0]}")"
VERSION_JSON="$("$VERSION_PYTHON" "$METADATA_HELPER" version --version-file "$PROJECT_ROOT/modules/version.py")"
VERSION_LINES="$("$VERSION_PYTHON" - "$VERSION_JSON" <<'PY'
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

GIT_COMMIT="$(git rev-parse HEAD 2>/dev/null || echo unknown)"
if [[ -n "$(git status --porcelain --untracked-files=normal 2>/dev/null || true)" ]]; then
    GIT_DIRTY=true
else
    GIT_DIRTY=false
fi
if [[ "$GIT_DIRTY" == true && "$ALLOW_DIRTY" -ne 1 ]]; then
    die "Git worktree is dirty. Commit the release changes or pass --allow-dirty."
fi

if [[ "$OUTPUT_ROOT" != /* ]]; then
    OUTPUT_ROOT="$PROJECT_ROOT/$OUTPUT_ROOT"
fi
VERSION_DIR="$OUTPUT_ROOT/$APP_VERSION"
WORK_ROOT="$OUTPUT_ROOT/.work-$APP_VERSION-$$"
if [[ -e "$VERSION_DIR" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
        echo "Dry run: existing release directory will not be modified: $VERSION_DIR"
    elif [[ "$FORCE" -eq 1 ]]; then
        rm -rf "$VERSION_DIR"
    else
        die "Release directory already exists: $VERSION_DIR. Use --force to replace it."
    fi
fi

cleanup() {
    local exit_code=$?
    trap - EXIT INT TERM
    if [[ -n "$ACTIVE_MOUNT" && -d "$ACTIVE_MOUNT" ]]; then
        hdiutil detach "$ACTIVE_MOUNT" -quiet -force >/dev/null 2>&1 || true
    fi
    if [[ "$BUILD_SUCCEEDED" -eq 1 ]]; then
        rm -rf "$WORK_ROOT"
    elif [[ -n "$WORK_ROOT" && -d "$WORK_ROOT" ]]; then
        echo "Release work directory retained for diagnostics: $WORK_ROOT" >&2
    fi
    exit "$exit_code"
}
trap cleanup EXIT INT TERM

if [[ "$DRY_RUN" -ne 1 ]]; then
    mkdir -p "$VERSION_DIR" "$WORK_ROOT/apps" "$WORK_ROOT/dmg" "$WORK_ROOT/stage"
fi

if [[ "$SYNC_DEPS" -eq 1 ]]; then
    have_cmd uv || die "--sync-deps requires uv"
    for arch in "${ARCHES[@]}"; do
        python_bin="$(python_for_arch "$arch")"
        echo "Synchronizing $arch dependencies: $python_bin"
        if [[ "$DRY_RUN" -eq 1 ]]; then
            printf ' %q' uv pip install --python "$python_bin" -r "$REQUIREMENTS_FILE"
            echo
        else
            uv pip install --python "$python_bin" -r "$REQUIREMENTS_FILE"
        fi
    done
fi

verify_macho_architecture() {
    local app_path="$1"
    local target_arch="$2"
    local candidate description arches
    local invalid_arch=0
    local invalid_dependency=0
    local invalid_qtcore=0
    while IFS= read -r -d '' candidate; do
        description="$(file -b "$candidate" 2>/dev/null || true)"
        [[ "$description" == *"Mach-O"* ]] || continue
        arches="$(lipo -archs "$candidate" 2>/dev/null || true)"
        if [[ " $arches " != *" $target_arch "* ]]; then
            echo "Architecture mismatch: $candidate ($arches)" >&2
            invalid_arch=1
        fi
        # Universal binaries repeat their file-name header per architecture;
        # actual dependency entries are the indented lines only.
        if otool -L "$candidate" 2>/dev/null \
            | awk '/^[[:space:]]/ { print }' \
            | grep -F "$PROJECT_ROOT" >/dev/null 2>&1; then
            echo "Local project path in Mach-O dependency: $candidate" >&2
            invalid_dependency=1
        fi
        if otool -L "$candidate" 2>/dev/null \
            | awk '$1 == "@executable_path/QtCore" { found=1 } END { exit !found }'; then
            echo "Flattened QtCore dependency remains: $candidate" >&2
            invalid_qtcore=1
        fi
    done < <(find "$app_path" -type f -print0)
    [[ "$invalid_arch" -eq 0 ]] || die "$app_path contains Mach-O files without $target_arch"
    [[ "$invalid_dependency" -eq 0 ]] || die "$app_path contains local build paths in Mach-O dependencies"
    [[ "$invalid_qtcore" -eq 0 ]] || die "$app_path contains unsupported flattened QtCore dependencies"
}

verify_app_metadata() {
    local app_path="$1"
    local target_arch="$2"
    "$VERSION_PYTHON" - "$app_path" "$APP_VERSION" "$SHORT_VERSION" "$BUNDLE_VERSION" "$BUNDLE_ID" "$MINIMUM_MACOS" "$PROJECT_ROOT" <<'PY'
import plistlib
import sys
from pathlib import Path

app_path = Path(sys.argv[1])
plist_path = app_path / "Contents" / "Info.plist"
with plist_path.open("rb") as stream:
    info = plistlib.load(stream)
expected = {
    "CFBundleName": "FRHEED",
    "CFBundleDisplayName": "FRHEED",
    "CFBundleIdentifier": sys.argv[5],
    "CFBundleShortVersionString": sys.argv[3],
    "CFBundleVersion": sys.argv[4],
    "CFBundleGetInfoString": f"FRHEED {sys.argv[2]}",
    "LSMinimumSystemVersion": sys.argv[6],
}
for key, value in expected.items():
    if info.get(key) != value:
        raise SystemExit(f"{plist_path}: {key} expected {value!r}, found {info.get(key)!r}")
if info.get("CFBundleLocalizations") != ["en", "zh-Hans", "zh-Hant"]:
    raise SystemExit(f"{plist_path}: invalid CFBundleLocalizations")
if not info.get("NSCameraUsageDescription"):
    raise SystemExit(f"{plist_path}: missing NSCameraUsageDescription")
simulation_image = app_path / "Contents" / "Resources" / "rheed_spots.png"
if not simulation_image.is_file():
    raise SystemExit(f"Application is missing simulation image: {simulation_image}")
bundled_configs = [
    path for path in app_path.rglob("*")
    if path.is_file() and path.name.lower() in {"config.ini", "config_default.ini"}
]
if bundled_configs:
    raise SystemExit(f"Application contains a user or developer config: {bundled_configs[0]}")

framework = app_path / "Contents" / "Frameworks" / "QtCore.framework"
framework_binary = framework / "Versions" / "A" / "QtCore"
framework_info = framework / "Versions" / "A" / "Resources" / "Info.plist"
if not framework_binary.is_file() or not framework_info.is_file():
    raise SystemExit(f"Restored QtCore.framework is incomplete: {framework}")
if (app_path / "Contents" / "MacOS" / "QtCore").exists():
    raise SystemExit("Unsupported flattened QtCore library remains in Contents/MacOS")

needles = [
    sys.argv[7].encode(),
    b"/.venv/",
    b".venv-rosetta-py313",
]

def contains_any_path(candidate: Path) -> bool:
    overlap = max(map(len, needles)) - 1
    tail = b""
    with candidate.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            data = tail + chunk
            if any(needle in data for needle in needles):
                return True
            tail = data[-overlap:] if overlap else b""
    return False

for candidate in app_path.rglob("*"):
    if candidate.is_file() and not candidate.is_symlink() and contains_any_path(candidate):
        raise SystemExit(f"Local project or virtual-environment path found in application: {candidate}")
PY
    codesign --verify --deep --strict --verbose=2 "$app_path"
    verify_macho_architecture "$app_path" "$target_arch"

}

create_dmg() {
    local arch="$1"
    local python_bin="$2"
    local app_path="$3"
    local final_dmg="$4"
    local stage_dir="$WORK_ROOT/stage/$arch"
    local rw_dmg="$WORK_ROOT/dmg/FRHEED-$arch-rw.dmg"
    local attach_plist="$WORK_ROOT/dmg/FRHEED-$arch-attach.plist"
    local mount_dir=""
    local finder_volume_name=""
    local volume_name
    if [[ "$arch" == "arm64" ]]; then
        volume_name="FRHEED $SHORT_VERSION ARM64"
    else
        volume_name="FRHEED $SHORT_VERSION X86"
    fi

    rm -rf "$stage_dir" "$rw_dmg" "$attach_plist"
    mkdir -p "$stage_dir"
    local staged_app="$stage_dir/$APP_NAME.app"
    local staged_resources="$staged_app/Contents/Resources"
    local background_name="FRHEED-dmg-background.tiff"
    local background_1x="$WORK_ROOT/dmg/FRHEED-$arch-background.png"
    local background_2x="$WORK_ROOT/dmg/FRHEED-$arch-background@2x.png"
    local guide_name="FRHEED Installation Guide.txt"

    ditto "$app_path" "$staged_app"
    ln -s /Applications "$stage_dir/Applications"
    mkdir -p "$staged_resources"
    "$python_bin" "$METADATA_HELPER" guide \
        --output "$staged_resources/$guide_name" \
        --version "$APP_VERSION" \
        --arch "$arch"

    if [[ "$SIMPLE_DMG" -eq 1 ]]; then
        codesign --force --deep --sign - --timestamp=none "$staged_app"
        codesign --verify --deep --strict --verbose=2 "$staged_app"
        hdiutil create -quiet -ov -format UDZO -fs HFS+ \
            -volname "$volume_name" -srcfolder "$stage_dir" "$final_dmg"
        hdiutil verify "$final_dmg" >/dev/null
        return 0
    fi

    "$python_bin" "$METADATA_HELPER" background \
        --output "$background_1x" \
        --version "$APP_VERSION" \
        --arch "$arch" \
        --scale 1
    "$python_bin" "$METADATA_HELPER" background \
        --output "$background_2x" \
        --version "$APP_VERSION" \
        --arch "$arch" \
        --scale 2
    tiffutil -cathidpicheck "$background_1x" "$background_2x" \
        -out "$staged_resources/$background_name" >/dev/null
    codesign --force --deep --sign - --timestamp=none "$staged_app"
    codesign --verify --deep --strict --verbose=2 "$staged_app"

    hdiutil create -quiet -ov -format UDRW -fs HFS+ \
        -volname "$volume_name" -srcfolder "$stage_dir" "$rw_dmg"
    hdiutil attach "$rw_dmg" -plist -readwrite -noverify -noautoopen > "$attach_plist"
    mount_dir="$("$VERSION_PYTHON" - "$attach_plist" <<'PY'
import plistlib
import sys

with open(sys.argv[1], "rb") as stream:
    info = plistlib.load(stream)
for entity in info.get("system-entities", []):
    mount_point = entity.get("mount-point")
    if mount_point:
        print(mount_point)
        break
else:
    raise SystemExit("hdiutil did not report a mount point")
PY
)"
    [[ -n "$mount_dir" && -d "$mount_dir" ]] || die "DMG did not mount successfully: $rw_dmg"
    finder_volume_name="$(basename "$mount_dir")"
    ACTIVE_MOUNT="$mount_dir"
    if ! osascript <<APPLESCRIPT
tell application "Finder"
    with timeout of 600 seconds
        tell disk "$finder_volume_name"
            open
            set current view of container window to icon view
            set toolbar visible of container window to false
            set statusbar visible of container window to false
            set bounds of container window to {120, 120, 920, 620}
            set viewOptions to the icon view options of container window
            set arrangement of viewOptions to not arranged
            set icon size of viewOptions to 112
            set text size of viewOptions to 13
            set shows icon preview of viewOptions to false
            set background picture of viewOptions to file "$APP_NAME.app:Contents:Resources:$background_name"
            set position of item "$APP_NAME.app" of container window to {195, 235}
            set position of item "Applications" of container window to {605, 235}
            update without registering applications
            delay 3
            close container window
        end tell
    end timeout
end tell
APPLESCRIPT
    then
        hdiutil detach "$mount_dir" -quiet -force >/dev/null 2>&1 || true
        ACTIVE_MOUNT=""
        die "Finder could not create the polished DMG layout. Use --simple-dmg only for a plain fallback."
    fi

    # Finder writes this runtime journal while arranging a writable image. It is
    # not part of the product and becomes visible for users who show hidden files.
    rm -rf "$mount_dir/.fseventsd"
    sync
    hdiutil detach "$mount_dir" -quiet
    ACTIVE_MOUNT=""
    hdiutil convert "$rw_dmg" -quiet -format UDZO -imagekey zlib-level=9 -o "$final_dmg"
    hdiutil verify "$final_dmg" >/dev/null

    local verify_plist="$WORK_ROOT/dmg/FRHEED-$arch-verify.plist"
    hdiutil attach "$final_dmg" -plist -readonly -nobrowse -noautoopen > "$verify_plist"
    mount_dir="$("$VERSION_PYTHON" - "$verify_plist" <<'PY'
import plistlib
import sys

with open(sys.argv[1], "rb") as stream:
    info = plistlib.load(stream)
for entity in info.get("system-entities", []):
    mount_point = entity.get("mount-point")
    if mount_point:
        print(mount_point)
        break
else:
    raise SystemExit("hdiutil did not report a verification mount point")
PY
)"
    [[ -n "$mount_dir" && -d "$mount_dir" ]] || die "Final DMG did not mount: $final_dmg"
    ACTIVE_MOUNT="$mount_dir"
    [[ -d "$mount_dir/$APP_NAME.app" ]] || die "Final DMG is missing $APP_NAME.app"
    [[ -L "$mount_dir/Applications" ]] || die "Final DMG is missing the Applications shortcut"
    [[ "$(readlink "$mount_dir/Applications")" == "/Applications" ]] || \
        die "Final DMG Applications shortcut has the wrong target"
    [[ -f "$mount_dir/$APP_NAME.app/Contents/Resources/$background_name" ]] || \
        die "Final DMG is missing its Finder background"
    [[ -f "$mount_dir/$APP_NAME.app/Contents/Resources/$guide_name" ]] || \
        die "Final DMG is missing its embedded installation guide"
    [[ -f "$mount_dir/$APP_NAME.app/Contents/Resources/rheed_spots.png" ]] || \
        die "Final DMG application is missing its simulation image"
    [[ ! -e "$mount_dir/.background" ]] || die "Final DMG leaks a root .background folder"
    [[ ! -e "$mount_dir/.fseventsd" ]] || die "Final DMG leaks a root .fseventsd folder"
    [[ ! -e "$mount_dir/$guide_name" ]] || die "Final DMG leaks a root installation guide icon"
    "$python_bin" - "$mount_dir/$APP_NAME.app/Contents/Resources/$background_name" <<'PY'
import sys
from PIL import Image

with Image.open(sys.argv[1]) as image:
    sizes = []
    for frame_index in range(getattr(image, "n_frames", 1)):
        image.seek(frame_index)
        sizes.append(image.size)
    if sizes != [(800, 500), (1600, 1000)]:
        raise SystemExit(f"Unexpected DMG background representations: {sizes}")
PY
    codesign --verify --deep --strict --verbose=2 "$mount_dir/$APP_NAME.app"
    hdiutil detach "$mount_dir" -quiet
    ACTIVE_MOUNT=""
}

ARTIFACT_RECORDS="$WORK_ROOT/artifacts.tsv"
if [[ "$DRY_RUN" -ne 1 ]]; then
    : > "$ARTIFACT_RECORDS"
fi

for arch in "${ARCHES[@]}"; do
    python_bin="$(python_for_arch "$arch")"
    app_output="$WORK_ROOT/apps/$arch"
    declare -a build_command=(
        bash "$PACKAGE_SCRIPT"
        --python "$python_bin"
        --arch "$arch"
        --output-dir "$app_output"
        --expected-version "$APP_VERSION"
        --bundle-id "$BUNDLE_ID"
    )
    [[ -n "$JOBS" ]] && build_command+=(--jobs "$JOBS")
    [[ "$FORCE" -eq 1 ]] && build_command+=(--force)
    [[ "$DRY_RUN" -eq 1 ]] && build_command+=(--dry-run)

    echo "Building FRHEED $APP_VERSION for $arch"
    "${build_command[@]}"
    if [[ "$DRY_RUN" -eq 1 ]]; then
        continue
    fi

    app_path="$app_output/$APP_NAME.app"
    if [[ ! -d "$app_path" ]]; then
        app_path="$(find "$app_output" -maxdepth 2 -type d -name '*.app' -print | head -n 1)"
    fi
    [[ -n "$app_path" && -d "$app_path" ]] || die "Missing $arch application bundle"
    verify_app_metadata "$app_path" "$arch"

    if [[ "$arch" == "arm64" ]]; then
        dmg_name="FRHEED-$APP_VERSION-macOS-arm64.dmg"
        feature_set="Generic USB, Basler; HikRobot unavailable"
    else
        dmg_name="FRHEED-$APP_VERSION-macOS-x86_64-HikRobot.dmg"
        feature_set="Generic USB, Basler, HikRobot PoE/USB; MVS SDK required"
    fi
    final_dmg="$VERSION_DIR/$dmg_name"
    create_dmg "$arch" "$python_bin" "$app_path" "$final_dmg"
    checksum="$(shasum -a 256 "$final_dmg" | awk '{print $1}')"
    python_version="$("$python_bin" -c 'import sys; print(sys.version.split()[0])')"
    nuitka_version="$("$python_bin" -m nuitka --version | sed -n '1p')"
    qt_version="$("$python_bin" -c 'from PyQt6 import QtCore; print(QtCore.QT_VERSION_STR)')"
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$arch" "$dmg_name" "$checksum" "$python_version" "$nuitka_version" "$qt_version" "$feature_set" \
        >> "$ARTIFACT_RECORDS"
done

if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "Dry run complete. Planned release directory: $VERSION_DIR"
    BUILD_SUCCEEDED=1
    exit 0
fi

(cd "$VERSION_DIR" && LC_ALL=C shasum -a 256 ./*.dmg > SHA256SUMS.txt)
"$VERSION_PYTHON" - "$VERSION_DIR/build-manifest.json" "$ARTIFACT_RECORDS" \
    "$APP_VERSION" "$SHORT_VERSION" "$BUNDLE_VERSION" "$BUNDLE_ID" "$MINIMUM_MACOS" \
    "$GIT_COMMIT" "$GIT_DIRTY" "$SIMPLE_DMG" <<'PY'
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

output = Path(sys.argv[1])
records = Path(sys.argv[2])
artifacts = []
for line in records.read_text(encoding="utf-8").splitlines():
    arch, filename, sha256, python_version, nuitka_version, qt_version, features = line.split("\t", 6)
    artifacts.append(
        {
            "architecture": arch,
            "filename": filename,
            "sha256": sha256,
            "python_version": python_version,
            "nuitka_version": nuitka_version,
            "qt_version": qt_version,
            "features": features,
            "hikrobot_mvs_sdk_required": arch == "x86_64",
        }
    )

manifest = {
    "application": "FRHEED",
    "app_version": sys.argv[3],
    "bundle_short_version": sys.argv[4],
    "bundle_version": sys.argv[5],
    "bundle_identifier": sys.argv[6],
    "minimum_macos": sys.argv[7],
    "git_commit": sys.argv[8],
    "git_dirty": sys.argv[9].lower() == "true",
    "built_at_utc": datetime.now(timezone.utc).isoformat(),
    "signing": "ad-hoc (no Developer ID, no notarization)",
    "dmg_layout": "simple" if sys.argv[10] == "1" else "finder",
    "artifacts": artifacts,
}
output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY

echo "Release artifacts:"
find "$VERSION_DIR" -maxdepth 1 -type f -print | LC_ALL=C sort
BUILD_SUCCEEDED=1
