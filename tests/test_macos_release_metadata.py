import plistlib

import pytest
from PIL import Image

from scripts import macos_release_metadata as release_metadata


def test_parse_app_version_maps_to_macos_bundle_versions():
    result = release_metadata.parse_app_version("2026.07.14.0017")

    assert result.app_version == "2026.07.14.0017"
    assert result.short_version == "2026.7.14"
    assert result.bundle_version == "202607140017"


@pytest.mark.parametrize(
    "value",
    ("2026.7.14.17", "2026.13.14.0017", "2026.07.00.0017", "1.0.0"),
)
def test_parse_app_version_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        release_metadata.parse_app_version(value)


def test_finalize_app_bundle_writes_metadata_and_localizations(tmp_path):
    app_path = tmp_path / "FRHEED.app"
    contents_path = app_path / "Contents"
    resources_path = contents_path / "Resources"
    resources_path.mkdir(parents=True)
    (resources_path / "FRHEED.icns").write_bytes(b"icns")
    with (contents_path / "Info.plist").open("wb") as stream:
        plistlib.dump({"CFBundleExecutable": "FRHEED"}, stream)

    release_metadata.finalize_app_bundle(
        app_path,
        "2026.07.14.0017",
        "com.frheed.app",
        "13.0",
        "Camera access is required.",
    )

    with (contents_path / "Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    assert info["CFBundleShortVersionString"] == "2026.7.14"
    assert info["CFBundleVersion"] == "202607140017"
    assert info["CFBundleGetInfoString"] == "FRHEED 2026.07.14.0017"
    assert info["CFBundleIdentifier"] == "com.frheed.app"
    assert info["CFBundleIconFile"] == "FRHEED.icns"
    assert info["CFBundleLocalizations"] == ["en", "zh-Hans", "zh-Hant"]
    assert info["LSMinimumSystemVersion"] == "13.0"
    for locale in release_metadata.LOCALIZATIONS:
        strings_path = resources_path / f"{locale}.lproj" / "InfoPlist.strings"
        assert strings_path.is_file()
        assert "NSCameraUsageDescription" in strings_path.read_text(encoding="utf-8")


def test_release_artwork_and_guides_include_architecture_details(tmp_path):
    background_path = tmp_path / "background.png"
    retina_background_path = tmp_path / "background@2x.png"
    x86_guide_path = tmp_path / "x86-guide.txt"
    arm_guide_path = tmp_path / "arm-guide.txt"

    release_metadata.create_dmg_background(
        background_path,
        "2026.07.14.0017",
        "x86_64",
    )
    release_metadata.create_dmg_background(
        retina_background_path,
        "2026.07.14.0017",
        "x86_64",
        scale=2,
    )
    release_metadata.write_installation_guide(
        x86_guide_path,
        "2026.07.14.0017",
        "x86_64",
    )
    release_metadata.write_installation_guide(
        arm_guide_path,
        "2026.07.14.0017",
        "arm64",
    )

    with Image.open(background_path) as background:
        assert background.size == release_metadata.DMG_BACKGROUND_SIZE
        assert background.getpixel((400, 225)) != background.getpixel((0, 0))
        assert min(background.getpixel((100, 200))) > 180
        assert max(background.getpixel((100, 450))) < 80
    with Image.open(retina_background_path) as retina_background:
        assert retina_background.size == tuple(
            dimension * 2 for dimension in release_metadata.DMG_BACKGROUND_SIZE
        )
        assert retina_background.getpixel((800, 450)) != retina_background.getpixel((0, 0))
    assert "HikRobot MVS SDK" in x86_guide_path.read_text(encoding="utf-8")
    assert "不支持 HikRobot" in arm_guide_path.read_text(encoding="utf-8")


def test_release_artwork_rejects_unknown_scale(tmp_path):
    with pytest.raises(ValueError, match="background scale"):
        release_metadata.create_dmg_background(
            tmp_path / "background.png",
            "2026.07.14.0017",
            "arm64",
            scale=3,
        )
