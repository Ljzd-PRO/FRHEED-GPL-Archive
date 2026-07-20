from pathlib import Path

from PIL import Image

from scripts import generate_macos_icon


def test_vector_icon_generates_complete_sharp_iconset(tmp_path):
    project_root = Path(__file__).resolve().parents[1]
    svg_path = project_root / "icons" / "frheed-macos-icon.svg"
    iconset_path = tmp_path / "FRHEED.iconset"
    master_path = tmp_path / "FRHEED.png"

    generate_macos_icon.generate_iconset(svg_path, iconset_path, master_path)

    assert {path.name for path in iconset_path.glob("*.png")} == set(
        generate_macos_icon.ICON_SIZES
    )
    with Image.open(master_path) as master:
        assert master.size == (1024, 1024)
        assert master.mode == "RGBA"
        assert master.getpixel((0, 0))[3] == 0
        assert master.getpixel((512, 512))[:3] == (0, 143, 5)

    for filename, expected_size in generate_macos_icon.ICON_SIZES.items():
        with Image.open(iconset_path / filename) as icon:
            assert icon.size == (expected_size, expected_size)
