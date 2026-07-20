"""Application version metadata for FRHEED."""

__version__ = "2026.07.17.0008"


def display_version() -> str:
    return f"v{__version__}"


def display_title() -> str:
    return f"FRHEED {display_version()}"
