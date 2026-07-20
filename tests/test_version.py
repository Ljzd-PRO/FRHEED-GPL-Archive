import re

from modules import version


def test_version_uses_date_and_revision_format():
    assert re.fullmatch(r"\d{4}\.\d{2}\.\d{2}\.\d{4}", version.__version__)
    assert version.display_version() == f"v{version.__version__}"
    assert version.display_title() == f"FRHEED v{version.__version__}"
