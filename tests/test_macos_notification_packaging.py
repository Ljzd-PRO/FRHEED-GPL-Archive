from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_macos_builds_include_system_notifications_and_bundle_identity():
    nuitka = (PROJECT_ROOT / "scripts" / "package_nuitka_macos.sh").read_text(
        encoding="utf-8"
    )
    pyinstaller = (
        PROJECT_ROOT / "scripts" / "package_pyinstaller_macos.sh"
    ).read_text(encoding="utf-8")

    assert "--include-module=modules.ui.system_notifications" in nuitka
    assert "--include-module=modules.ui.native_notifications" in nuitka
    assert "--include-package=UserNotifications" in nuitka
    assert "--hidden-import modules.ui.system_notifications" in pyinstaller
    assert "--hidden-import modules.ui.native_notifications" in pyinstaller
    assert "--hidden-import UserNotifications" in pyinstaller
    assert 'BUNDLE_ID="com.frheed.app"' in nuitka
    assert "--osx-bundle-identifier com.frheed.app" in pyinstaller


def test_macos_requirements_include_native_notification_bridge():
    requirements = (PROJECT_ROOT / "requirements-macos.txt").read_text(
        encoding="utf-8"
    )

    assert "pyobjc-core==12.2.1" in requirements
    assert "pyobjc-framework-Cocoa==12.2.1" in requirements
    assert "pyobjc-framework-UserNotifications==12.2.1" in requirements


def test_macos_builds_never_bundle_developer_config():
    nuitka = (PROJECT_ROOT / "scripts" / "package_nuitka_macos.sh").read_text(
        encoding="utf-8"
    )
    release = (PROJECT_ROOT / "scripts" / "release_nuitka_macos.sh").read_text(
        encoding="utf-8"
    )
    pyinstaller = (
        PROJECT_ROOT / "scripts" / "package_pyinstaller_macos.sh"
    ).read_text(encoding="utf-8")

    assert 'add_data_arg "$PROJECT_ROOT/config.ini" "."' not in pyinstaller
    assert "assert_no_bundled_config \"$APP_BUNDLE\"" in nuitka
    assert 'path.name.lower() in {"config.ini", "config_default.ini"}' in release
    assert "Application bundle contains a user or developer configuration file" in pyinstaller
