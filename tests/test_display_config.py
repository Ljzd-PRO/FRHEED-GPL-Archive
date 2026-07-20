import configparser
from types import SimpleNamespace

from modules import guifuncs


def _window_with_display_max_fps(value):
    config = configparser.ConfigParser()
    config["Default"] = {}
    if value is not None:
        config["Default"]["display_max_fps"] = value
    return SimpleNamespace(config=config)


def test_display_max_fps_zero_means_unlimited():
    assert guifuncs._display_max_fps(_window_with_display_max_fps("0")) == 0.0


def test_display_max_fps_invalid_defaults_to_unlimited():
    assert guifuncs._display_max_fps(_window_with_display_max_fps("invalid")) == 0.0


def test_display_max_fps_negative_clamps_to_unlimited():
    assert guifuncs._display_max_fps(_window_with_display_max_fps("-10")) == 0.0


def test_display_max_fps_positive_value_is_preserved():
    assert guifuncs._display_max_fps(_window_with_display_max_fps("30")) == 30.0
