#!/usr/bin/env python3
"""Render the approved FRHEED ICO design into a complete macOS iconset."""

from __future__ import annotations

import argparse
from pathlib import Path

from PyQt6 import QtCore, QtGui, QtSvg


ICON_SIZES = {
    "icon_16x16.png": 16,
    "icon_16x16@2x.png": 32,
    "icon_32x32.png": 32,
    "icon_32x32@2x.png": 64,
    "icon_128x128.png": 128,
    "icon_128x128@2x.png": 256,
    "icon_256x256.png": 256,
    "icon_256x256@2x.png": 512,
    "icon_512x512.png": 512,
    "icon_512x512@2x.png": 1024,
}


def render_svg(svg_path: Path, output_path: Path, size: int) -> None:
    renderer = QtSvg.QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise ValueError(f"Invalid SVG icon master: {svg_path}")

    image = QtGui.QImage(size, size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter, QtCore.QRectF(0, 0, size, size))
    painter.end()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(output_path), "PNG"):
        raise OSError(f"Unable to write icon image: {output_path}")


def generate_iconset(svg_path: Path, output_dir: Path, master_png: Path | None) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, size in ICON_SIZES.items():
        render_svg(svg_path, output_dir / filename, size)
    if master_png is not None:
        render_svg(svg_path, master_png, 1024)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--svg", type=Path, required=True)
    parser.add_argument("--iconset", type=Path, required=True)
    parser.add_argument("--master-png", type=Path)
    args = parser.parse_args()
    generate_iconset(args.svg, args.iconset, args.master_png)


if __name__ == "__main__":
    main()
