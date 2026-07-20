import configparser
import sys

from modules import utils


def test_get_app_path_uses_macos_bundle_resources(monkeypatch, tmp_path):
    executable = tmp_path / "FRHEED.app" / "Contents" / "MacOS" / "FRHEED"
    resources = executable.parent.parent / "Resources"
    resources.mkdir(parents=True)
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.touch()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "executable", str(executable))

    assert utils.getAppPath() == str(resources)


def test_app_resource_path_prefers_macos_bundle_resources(monkeypatch, tmp_path):
    executable = tmp_path / "FRHEED.app" / "Contents" / "MacOS" / "FRHEED"
    resources = executable.parent.parent / "Resources"
    resources.mkdir(parents=True)
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.touch()
    expected = resources / "rheed_spots.png"
    expected.write_bytes(b"canonical")
    (executable.parent / "rheed_spots.png").write_bytes(b"legacy")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)

    assert utils.getAppResourcePath("rheed_spots.png") == str(expected)


def test_app_resource_path_supports_legacy_nuitka_macos_location(monkeypatch, tmp_path):
    executable = tmp_path / "FRHEED.app" / "Contents" / "MacOS" / "FRHEED"
    resources = executable.parent.parent / "Resources"
    resources.mkdir(parents=True)
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.touch()
    legacy_image = executable.parent / "rheed_spots.png"
    legacy_image.write_bytes(b"legacy")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)

    assert utils.getAppResourcePath("rheed_spots.png") == str(legacy_image)


def test_get_app_path_uses_pyinstaller_meipass(monkeypatch, tmp_path):
    executable = tmp_path / "FRHEED.exe"
    meipass = tmp_path / "_internal"
    meipass.mkdir()
    executable.touch()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass), raising=False)

    assert utils.getAppPath() == str(meipass)


def test_nuitka_build_migrates_install_config_to_user_directory(monkeypatch, tmp_path):
    install_dir = tmp_path / "Program Files" / "FRHEED"
    executable = install_dir / "FRHEED.exe"
    install_dir.mkdir(parents=True)
    executable.touch()
    bundled_config = install_dir / "config.ini"
    bundled_config.write_text(
        "[Default]\n"
        "language = zh_CN\n"
        "path = C:\\FRHEEDData\n"
        "user = operator\n"
        "sample = calibration\n",
        encoding="utf-8",
    )
    bundled_contents = bundled_config.read_text(encoding="utf-8")
    roaming = tmp_path / "Roaming"

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setitem(utils.__dict__, "__compiled__", object())
    monkeypatch.setenv("APPDATA", str(roaming))

    config_path, config = utils.getConfig()

    expected = roaming / "FRHEED" / "config.ini"
    assert utils.isFrozenApp()
    assert config_path == str(expected)
    assert expected.is_file()
    assert config["Default"]["language"] == "zh_CN"
    assert config["Default"]["user"] == "operator"
    assert bundled_config.read_text(encoding="utf-8") == bundled_contents


def test_nuitka_first_run_without_bundled_config_is_repeatable(monkeypatch, tmp_path):
    install_dir = tmp_path / "Program Files" / "FRHEED"
    executable = install_dir / "FRHEED.exe"
    install_dir.mkdir(parents=True)
    executable.touch()
    roaming = tmp_path / "Roaming"

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setitem(utils.__dict__, "__compiled__", object())
    monkeypatch.setenv("APPDATA", str(roaming))

    first_path, first_config = utils.getConfig()
    second_path, second_config = utils.getConfig()

    expected = roaming / "FRHEED" / "config.ini"
    assert first_path == second_path == str(expected)
    assert first_config.sections() == second_config.sections()
    assert second_config["Default"]["path"]
    assert not (install_dir / "config.ini").exists()


def test_invalid_user_config_is_backed_up_and_recreated(monkeypatch, tmp_path):
    config_path = tmp_path / "config.ini"
    config_path.write_text("not an ini file", encoding="utf-8")
    monkeypatch.setenv(utils.CONFIG_ENV, str(config_path))

    resolved_path, config = utils.getConfig()

    assert resolved_path == str(config_path)
    assert config_path.is_file()
    assert config["Default"]["language"] == "en_US"
    backups = list(tmp_path.glob("config.ini.invalid-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "not an ini file"


def test_write_config_replaces_file_without_leaving_temporary_files(tmp_path):
    config_path = tmp_path / "config.ini"
    config = configparser.ConfigParser()
    config["Default"] = {"language": "zh_TW"}

    utils.writeConfig(str(config_path), config)

    assert "language = zh_TW" in config_path.read_text(encoding="utf-8")
    assert not list(tmp_path.glob(".config.ini.*.tmp"))
