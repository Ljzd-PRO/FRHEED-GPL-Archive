from modules import build


def test_simulation_image_falls_back_when_packaged_asset_is_missing(monkeypatch, tmp_path):
    missing_image = tmp_path / "missing-rheed-spots.png"
    monkeypatch.setattr(build.utils, "getAppResourcePath", lambda *_: str(missing_image))

    image = build._load_simulation_image()

    assert image.shape == (480, 640)
    assert image.dtype.name == "uint8"
    assert int(image.max()) > int(image.min())


def test_simulation_image_loads_packaged_asset(monkeypatch, tmp_path):
    image_path = tmp_path / "rheed_spots.png"
    source = build._fallback_rheed_image()
    build.Image.fromarray(source).save(image_path)
    monkeypatch.setattr(build.utils, "getAppResourcePath", lambda *_: str(image_path))

    loaded = build._load_simulation_image()

    assert loaded.shape == source.shape
    assert loaded.dtype == source.dtype
    assert (loaded == source).all()
