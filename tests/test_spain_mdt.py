"""Spain's 5 m terrain (sources/terrain/spain_mdt.py), against answers made here in the server's format."""

import numpy as np
import pytest
import rasterio

from acr_map_generator.core import registry
from acr_map_generator.core.area import Area
from acr_map_generator.sources.terrain import spain_mdt as es

X, Y = 286_900.0, 4_079_800.0  # EPSG:25830, Zahara de la Sierra


def area(lon, lat, crs):
    return Area("e", "e", lon - 0.02, lat - 0.02, lon + 0.02, lat + 0.02, crs, 1.0)


@pytest.mark.parametrize(
    ("lon", "lat", "crs", "provider"),
    [
        (-5.39, 36.84, "EPSG:25830", "es_ign_mdt05"),
        (-15.6, 27.95, "EPSG:4083", "es_ign_mdt05"),  # Gran Canaria
        (2.9, 39.75, "EPSG:25831", "es_ign_mdt05"),  # Mallorca
        (2.25, 41.95, "EPSG:25831", "icgc_met"),  # Catalonia has its own, finer
        (-8.0, 39.5, "EPSG:25829", "copernicus_dem30"),  # Portugal
    ],
)
def test_where_it_is_used(lon, lat, crs, provider):
    assert registry.select("terrain", area(lon, lat, crs)).info.id == provider


def ground(x, y):
    return 400 + 0.01 * (x - X) + 0.02 * (y - Y)


def wcs(asked):
    """A stand-in for the WCS: the plane `ground`, 0 (outside Spain) east of X + 300."""

    def get(params):
        asked.append(params)
        x0, y0, x1, y1 = (float(v) for v in params["bbox"].split(","))
        w, h = params["width"], params["height"]
        cell = (x1 - x0) / w
        assert cell == (y1 - y0) / h and x0 % cell == 0 and y1 % cell == 0 and cell % 5 == 0
        x, y = np.meshgrid(x0 + (np.arange(w) + 0.5) * cell, y1 - (np.arange(h) + 0.5) * cell)
        a = np.where(x > X + 300, 0, ground(x, y))
        head = f"ncols        {w}\nnrows        {h}\nxllcorner    {x0}\nyllcorner    {y0}\ncellsize     {cell}\n"
        return (head + "\n".join(" " + " ".join(f"{v:.3f}" for v in row) for row in a)).encode()

    return get


@pytest.mark.parametrize("res", [1.0, 5.0, 12.0, 25.0])
def test_the_terrain_over_a_window(tmp_path, monkeypatch, res):
    asked = []
    monkeypatch.setattr(es, "get", wcs(asked))
    monkeypatch.setattr(es, "WINDOW", 60)  # in several requests
    bbox = (X - 300, Y - 300, X + 600, Y + 300)
    f = registry.get("terrain", "es_ign_mdt05").fetch_bbox(bbox, res, tmp_path / "t.tif", "EPSG:25830")
    with rasterio.open(f) as src:
        a, t = src.read(1), src.transform
        assert src.shape == (600 / res, 900 / res) and src.nodata == es.warp.NODATA
    x, y = np.meshgrid(t.c + (np.arange(a.shape[1]) + 0.5) * t.a, t.f + (np.arange(a.shape[0]) + 0.5) * t.e)
    inside, outside = x < X + 300 - 2 * max(res, 5), x > X + 300 + 2 * max(res, 5)
    assert np.abs(a - ground(x, y))[inside].max() < 0.03  # (warped to an eighth of a cell)
    assert (a[outside] == es.warp.NODATA).all()
    assert {p["coverage"] for p in asked} == {"Elevacion25830_5"} and len(asked) > 1 or res > 5


def test_the_canaries_have_a_model_of_their_own():
    assert es.model_at((440_000, 3_090_000, 440_500, 3_090_500), "EPSG:4083") == es.CANARIES
    assert es.model_at((X, Y, X + 1, Y + 1), "EPSG:25830") == es.MAINLAND


def test_an_error_in_place_of_a_grid_is_said(tmp_path, monkeypatch):
    monkeypatch.setattr(es, "get", lambda params: b"<ServiceExceptionReport>no</ServiceExceptionReport>")
    with pytest.raises(RuntimeError, match="sent no grid"):
        registry.get("terrain", "es_ign_mdt05").fetch_bbox(
            (X, Y, X + 100, Y + 100), 5.0, tmp_path / "t.tif", "EPSG:25830"
        )
