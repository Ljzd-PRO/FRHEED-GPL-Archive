#!/usr/bin/env python3
"""Generate deterministic metadata and artwork for macOS release bundles."""

from __future__ import annotations

import argparse
import ast
import json
import plistlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path


VERSION_PATTERN = re.compile(
    r"^(?P<year>\d{4})\.(?P<month>\d{2})\.(?P<day>\d{2})\.(?P<build>\d{4})$"
)
LOCALIZATIONS = ("en", "zh-Hans", "zh-Hant")
DMG_BACKGROUND_SIZE = (800, 500)
DMG_BACKGROUND_SCALES = (1, 2)


@dataclass(frozen=True)
class BundleVersionInfo:
    app_version: str
    short_version: str
    bundle_version: str


def parse_app_version(value: str) -> BundleVersionInfo:
    match = VERSION_PATTERN.fullmatch(value.strip())
    if match is None:
        raise ValueError(
            "FRHEED version must use YYYY.MM.DD.NNNN, for example 2026.07.14.0017"
        )

    parts = match.groupdict()
    month = int(parts["month"])
    day = int(parts["day"])
    if not 1 <= month <= 12:
        raise ValueError("FRHEED version month must be between 01 and 12")
    if not 1 <= day <= 31:
        raise ValueError("FRHEED version day must be between 01 and 31")

    return BundleVersionInfo(
        app_version=value.strip(),
        short_version=f'{parts["year"]}.{month}.{day}',
        bundle_version=(
            f'{parts["year"]}{parts["month"]}{parts["day"]}{parts["build"]}'
        ),
    )


def load_project_version(version_file: Path) -> str:
    tree = ast.parse(version_file.read_text(encoding="utf-8"), filename=str(version_file))
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if not any(isinstance(target, ast.Name) and target.id == "__version__" for target in targets):
            continue
        value = ast.literal_eval(node.value)
        if not isinstance(value, str):
            break
        parse_app_version(value)
        return value
    raise ValueError(f"Unable to find a valid __version__ in {version_file}")


def _openstep_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _write_info_plist_strings(path: Path, values: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(
        f'"{_openstep_string(key)}" = "{_openstep_string(value)}";\n'
        for key, value in values.items()
    )
    path.write_text(content, encoding="utf-8")


def _detect_bundle_icon(resources_dir: Path) -> str:
    icons = sorted(resources_dir.glob("*.icns"))
    if not icons:
        raise FileNotFoundError(f"No .icns icon found in {resources_dir}")
    return icons[0].name


def finalize_app_bundle(
    app_path: Path,
    version: str,
    bundle_id: str,
    minimum_macos: str,
    camera_usage: str,
) -> BundleVersionInfo:
    version_info = parse_app_version(version)
    contents_dir = app_path / "Contents"
    resources_dir = contents_dir / "Resources"
    plist_path = contents_dir / "Info.plist"
    if not plist_path.is_file():
        raise FileNotFoundError(f"Missing application Info.plist: {plist_path}")

    with plist_path.open("rb") as stream:
        info = plistlib.load(stream)

    info.update(
        {
            "CFBundleName": "FRHEED",
            "CFBundleDisplayName": "FRHEED",
            "CFBundleIdentifier": bundle_id,
            "CFBundleShortVersionString": version_info.short_version,
            "CFBundleVersion": version_info.bundle_version,
            "CFBundleGetInfoString": f"FRHEED {version_info.app_version}",
            "CFBundleIconFile": _detect_bundle_icon(resources_dir),
            "CFBundleDevelopmentRegion": "en",
            "CFBundleLocalizations": list(LOCALIZATIONS),
            "LSMinimumSystemVersion": minimum_macos,
            "NSCameraUsageDescription": camera_usage,
        }
    )
    with plist_path.open("wb") as stream:
        plistlib.dump(info, stream, fmt=plistlib.FMT_XML, sort_keys=True)

    localized_values = {
        "en": {
            "CFBundleDisplayName": "FRHEED",
            "NSCameraUsageDescription": camera_usage,
        },
        "zh-Hans": {
            "CFBundleDisplayName": "FRHEED",
            "NSCameraUsageDescription": "FRHEED 需要访问相机，以采集通用及受支持工业相机的图像。",
        },
        "zh-Hant": {
            "CFBundleDisplayName": "FRHEED",
            "NSCameraUsageDescription": "FRHEED 需要取用相機，以擷取一般及受支援工業相機的影像。",
        },
    }
    for locale, values in localized_values.items():
        _write_info_plist_strings(
            resources_dir / f"{locale}.lproj" / "InfoPlist.strings",
            values,
        )
    return version_info


def write_installation_guide(output: Path, version: str, arch: str) -> None:
    variant_en = (
        "Apple Silicon native edition. HikRobot cameras are not available in this build."
        if arch == "arm64"
        else "Intel/Rosetta edition with HikRobot support. Install Rosetta and HikRobot MVS SDK first."
    )
    variant_zh = (
        "Apple Silicon 原生版。本版本不支持 HikRobot 相机。"
        if arch == "arm64"
        else "Intel/Rosetta 完整版。使用 HikRobot 前请安装 Rosetta 与 HikRobot MVS SDK。"
    )
    variant_zh_hant = (
        "Apple Silicon 原生版。本版本不支援 HikRobot 相機。"
        if arch == "arm64"
        else "Intel/Rosetta 完整版。使用 HikRobot 前請安裝 Rosetta 與 HikRobot MVS SDK。"
    )
    text = f"""FRHEED {version} - macOS Installation Guide

[English]
1. Drag FRHEED.app to the Applications shortcut in this window.
2. This build is distributed without Developer ID signing or notarization. On first launch, Control-click FRHEED in Applications, choose Open, then confirm Open.
3. {variant_en}
4. Application data is stored in your user Library/Documents folders, not inside the application bundle.

[简体中文]
1. 将 FRHEED.app 拖入本窗口中的 Applications（应用程序）快捷方式。
2. 本版本未使用 Developer ID 签名或公证。首次启动时，请在“应用程序”中右键 FRHEED，选择“打开”，再确认“打开”。
3. {variant_zh}
4. 软件配置、日志和数据保存在用户目录中，不会写入应用程序包。

[繁體中文]
1. 將 FRHEED.app 拖入本視窗中的 Applications（應用程式）捷徑。
2. 本版本未使用 Developer ID 簽署或公證。首次啟動時，請在「應用程式」中按右鍵點選 FRHEED，選擇「打開」，再確認「打開」。
3. {variant_zh_hant}
4. 軟體設定、日誌與資料儲存在使用者目錄，不會寫入應用程式套件。
"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8")


def _font(size: int, cjk: bool = False):
    from PIL import ImageFont

    candidates = (
        [
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/STHeiti Medium.ttc",
        ]
        if cjk
        else [
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
        ]
    )
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def create_dmg_background(
    output: Path,
    version: str,
    arch: str,
    scale: int = 1,
) -> None:
    from PIL import Image, ImageDraw

    if scale not in DMG_BACKGROUND_SCALES:
        raise ValueError(f"DMG background scale must be one of {DMG_BACKGROUND_SCALES}")

    design_width, design_height = DMG_BACKGROUND_SIZE
    width, height = design_width * scale, design_height * scale

    def point(x: float, y: float) -> tuple[int, int]:
        return round(x * scale), round(y * scale)

    def bounds(*values: float) -> tuple[int, ...]:
        return tuple(round(value * scale) for value in values)

    image = Image.new("RGB", (width, height), "#08121B")
    pixels = image.load()
    for y in range(height):
        ratio = y / max(height - 1, 1)
        for x in range(width):
            design_x = x / scale
            design_y = y / scale
            glow = max(
                0.0,
                1.0
                - (
                    ((design_x - 410) / 620) ** 2
                    + ((design_y - 215) / 410) ** 2
                ),
            )
            pixels[x, y] = (
                int(8 + 8 * ratio + 4 * glow),
                int(18 + 13 * ratio + 13 * glow),
                int(27 + 20 * ratio + 20 * glow),
            )

    draw = ImageDraw.Draw(image)
    title_font = _font(32 * scale)
    subtitle_font = _font(15 * scale)
    action_font = _font(18 * scale)
    label_font = _font(11 * scale, cjk=True)
    hint_font = _font(14 * scale, cjk=True)
    small_font = _font(13 * scale, cjk=True)

    variant = (
        "APPLE SILICON  /  ARM64 NATIVE"
        if arch == "arm64"
        else "INTEL / ROSETTA  /  X86_64"
    )
    support = (
        "Generic USB + Basler  |  HikRobot: use Rosetta build"
        if arch == "arm64"
        else "Generic USB + Basler + HikRobot PoE/USB  |  MVS SDK required"
    )
    draw.rounded_rectangle(
        bounds(40, 31, 45, 78),
        radius=round(2.5 * scale),
        fill="#20C2D2",
    )
    draw.text(point(57, 27), "FRHEED", font=title_font, fill="#F2F7FA")
    draw.text(point(58, 69), version, font=subtitle_font, fill="#8FA7B8")
    badge_bounds = bounds(555, 31, 760, 68)
    draw.rounded_rectangle(
        badge_bounds,
        radius=18 * scale,
        fill="#102A37",
        outline="#255064",
        width=scale,
    )
    badge_box = draw.textbbox((0, 0), variant, font=label_font)
    badge_width = badge_box[2] - badge_box[0]
    badge_height = badge_box[3] - badge_box[1]
    draw.text(
        (
            badge_bounds[0] + (badge_bounds[2] - badge_bounds[0] - badge_width) / 2,
            badge_bounds[1]
            + (badge_bounds[3] - badge_bounds[1] - badge_height) / 2
            - scale,
        ),
        variant,
        font=label_font,
        fill="#7DE3ED",
    )

    draw.rounded_rectangle(
        bounds(40, 112, 760, 367),
        radius=30 * scale,
        fill="#E5EEF2",
        outline="#6D8A98",
        width=2 * scale,
    )
    draw.line(bounds(310, 228, 490, 228), fill="#087F8C", width=5 * scale)
    draw.polygon(
        (point(490, 228), point(468, 212), point(468, 244)),
        fill="#087F8C",
    )
    action_box = draw.textbbox((0, 0), "Drag to Applications", font=action_font)
    action_width = action_box[2] - action_box[0]
    draw.text(
        ((width - action_width) / 2, 301 * scale),
        "Drag to Applications",
        font=action_font,
        fill="#16303C",
    )

    draw.text(
        point(40, 397),
        "FIRST LAUNCH / 首次启动",
        font=label_font,
        fill="#20C2D2",
    )
    draw.text(
        point(230, 393),
        "右键 FRHEED → 打开   ·   Control-click FRHEED → Open",
        font=hint_font,
        fill="#D5E3EC",
    )
    draw.text(
        point(40, 440),
        "CAMERA SUPPORT / 相机支持",
        font=label_font,
        fill="#20C2D2",
    )
    draw.text(
        point(230, 436),
        support,
        font=small_font,
        fill="#AFC1CE",
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, format="PNG", optimize=True, dpi=(72 * scale, 72 * scale))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    version_parser = subparsers.add_parser("version", help="Read and map the project version")
    version_parser.add_argument("--version-file", type=Path, required=True)

    app_parser = subparsers.add_parser("finalize-app", help="Finalize application bundle metadata")
    app_parser.add_argument("--app", type=Path, required=True)
    app_parser.add_argument("--version", required=True)
    app_parser.add_argument("--bundle-id", required=True)
    app_parser.add_argument("--minimum-macos", default="13.0")
    app_parser.add_argument("--camera-usage", required=True)

    guide_parser = subparsers.add_parser("guide", help="Write the multilingual installation guide")
    guide_parser.add_argument("--output", type=Path, required=True)
    guide_parser.add_argument("--version", required=True)
    guide_parser.add_argument("--arch", choices=("arm64", "x86_64"), required=True)

    background_parser = subparsers.add_parser("background", help="Create a DMG background image")
    background_parser.add_argument("--output", type=Path, required=True)
    background_parser.add_argument("--version", required=True)
    background_parser.add_argument("--arch", choices=("arm64", "x86_64"), required=True)
    background_parser.add_argument(
        "--scale",
        type=int,
        choices=DMG_BACKGROUND_SCALES,
        default=1,
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    if args.command == "version":
        version = load_project_version(args.version_file)
        print(json.dumps(asdict(parse_app_version(version)), ensure_ascii=False))
    elif args.command == "finalize-app":
        result = finalize_app_bundle(
            args.app,
            args.version,
            args.bundle_id,
            args.minimum_macos,
            args.camera_usage,
        )
        print(json.dumps(asdict(result), ensure_ascii=False))
    elif args.command == "guide":
        write_installation_guide(args.output, args.version, args.arch)
    elif args.command == "background":
        create_dmg_background(args.output, args.version, args.arch, args.scale)


if __name__ == "__main__":
    main()
