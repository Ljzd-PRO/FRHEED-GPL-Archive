# -*- coding: utf-8 -*-
"""Runtime Qt resource registration for PyQt6.

PyQt6 no longer ships pyrcc6, so this module registers the binary .rcc file
generated from resources/resources.qrc when imported.
"""

import os
import sys

from PyQt6.QtCore import QResource


def _app_root():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _resource_path():
    return os.path.join(_app_root(), "resources", "resources.rcc")


def qInitResources():
    path = _resource_path()
    if os.path.exists(path):
        return QResource.registerResource(path)
    return False


def qCleanupResources():
    path = _resource_path()
    if os.path.exists(path):
        return QResource.unregisterResource(path)
    return False


REGISTERED = qInitResources()
