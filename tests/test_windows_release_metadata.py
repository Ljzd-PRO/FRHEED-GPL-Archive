import json
import re
import uuid
from pathlib import Path

from modules import version


PROJECT_ROOT = Path(__file__).resolve().parents[1]
METADATA_PATH = PROJECT_ROOT / "installer" / "windows" / "release-metadata.json"
NUITKA_BUILD_SCRIPT = PROJECT_ROOT / "scripts" / "package_nuitka_py313.ps1"
INNO_SCRIPT = PROJECT_ROOT / "installer" / "windows" / "FRHEED.iss"
APP_ENTRYPOINT = PROJECT_ROOT / "FRHEED.py"


def test_windows_release_version_can_be_encoded_as_file_version():
    parts = version.__version__.split(".")

    assert len(parts) == 4
    assert all(part.isdigit() for part in parts)
    assert all(0 <= int(part) <= 65535 for part in parts)
    numeric_version = ".".join(str(int(part)) for part in parts)
    assert re.fullmatch(r"(?:0|[1-9]\d{0,4})(?:\.(?:0|[1-9]\d{0,4})){3}", numeric_version)


def test_windows_release_metadata_is_complete_and_stable():
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))

    assert metadata["product_name"] == "FRHEED"
    assert metadata["publisher"] == "Ljzd-PRO"
    assert metadata["description"]
    assert re.fullmatch(
        r"[A-Za-z0-9.-]+(?:\.[A-Za-z0-9.-]+)+",
        metadata["app_user_model_id"],
    )
    assert str(uuid.UUID(metadata["app_id"])).upper() == metadata["app_id"]


def test_windows_build_does_not_bundle_developer_config():
    script = NUITKA_BUILD_SCRIPT.read_text(encoding="utf-8")
    release_script = (PROJECT_ROOT / "scripts" / "package_windows_installer.ps1").read_text(
        encoding="utf-8"
    )

    assert "--include-data-file=$ConfigPath=config.ini" not in script
    assert "Assert-NoBundledConfig -Root (Split-Path -Parent $ExecutablePath)" in script
    assert "Assert-NoBundledConfig -Root $StandaloneDir" in release_script


def test_windows_notification_identity_and_module_are_packaged():
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    build_script = NUITKA_BUILD_SCRIPT.read_text(encoding="utf-8")
    installer_script = INNO_SCRIPT.read_text(encoding="utf-8")
    entrypoint = APP_ENTRYPOINT.read_text(encoding="utf-8")

    assert "--include-module=modules.ui.system_notifications" in build_script
    assert "--include-module=modules.ui.native_notifications" in build_script
    assert "--include-module=winrt.windows.ui.notifications" in build_script
    assert 'AppUserModelID: "{#AppUserModelId}"' in installer_script
    assert metadata["app_user_model_id"] in entrypoint


def test_windows_requirements_include_lightweight_winrt_notifications():
    requirements = (PROJECT_ROOT / "requirements-windows.txt").read_text(
        encoding="utf-8"
    )

    assert "winrt-runtime==3.2.1" in requirements
    assert "winrt-Windows.Data.Xml.Dom==3.2.1" in requirements
    assert "winrt-Windows.UI.Notifications==3.2.1" in requirements
