# -*- coding: utf-8 -*-
"""Small compatibility helpers for Matplotlib colormap APIs."""

from matplotlib import cm
from loguru import logger

try:
    from matplotlib import colormaps
except ImportError:  # pragma: no cover - compatibility with older Matplotlib
    colormaps = None


def get_cmap(name):
    if colormaps is not None:
        return colormaps[name]
    return cm.get_cmap(name)


def register_cmap(name, cmap):
    if colormaps is not None:
        try:
            colormaps.register(cmap, name=name, force=True)
        except ValueError:
            logger.info("Colormap '{}' already registered via matplotlib.colormaps.", name)
        return

    try:
        cm.register_cmap(name=name, cmap=cmap)
    except ValueError:
        logger.info("Colormap '{}' already registered via matplotlib.cm.", name)
