from types import SimpleNamespace

from modules import utils


def test_open_output_directory_uses_active_sample_path(tmp_path, monkeypatch):
    target = tmp_path / "user" / "sample"
    opened = []
    monkeypatch.setattr(utils, "openPath", lambda path: opened.append(path))

    assert utils.openOutputDirectory(SimpleNamespace(activepath=str(target)))
    assert target.is_dir()
    assert opened == [str(target)]
