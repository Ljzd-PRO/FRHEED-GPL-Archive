"""Fail-fast checks for the single supported Qt/Fluent binding combination."""

from __future__ import annotations

from importlib import metadata


REQUIRED_UI_DISTRIBUTIONS = {
    "PyQt6-Fluent-Widgets": "1.11.2",
    "PyQt6-Frameless-Window": "0.8.1",
    "superqt": "0.8.2",
    "QtPy": "2.4.3",
}

CONFLICTING_FLUENT_DISTRIBUTIONS = (
    "PyQt-Fluent-Widgets",
    "PySide2-Fluent-Widgets",
    "PySide6-Fluent-Widgets",
)


def _installed_version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def validate_ui_dependencies() -> None:
    problems = []
    for distribution, expected in REQUIRED_UI_DISTRIBUTIONS.items():
        installed = _installed_version(distribution)
        if installed is None:
            problems.append(f"{distribution}=={expected} is not installed")
        elif installed != expected:
            problems.append(f"{distribution} expected {expected}, found {installed}")

    conflicts = [name for name in CONFLICTING_FLUENT_DISTRIBUTIONS if _installed_version(name)]
    if conflicts:
        problems.append(
            "conflicting Fluent distributions share the qfluentwidgets namespace: "
            + ", ".join(conflicts)
        )

    if problems:
        raise RuntimeError("; ".join(problems))
