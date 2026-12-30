"""Spain's files downloaded by hand (sources/cnig.py): what a stage needs, the site's search links, and the 50 cm terrain
read from the folder (sources/terrain/spain_mdt50.py). No network."""

import json
from urllib.parse import parse_qsl, urlsplit

import numpy as np
import pytest
import rasterio
from pyproj import Transformer
from rasterio.transform import from_origin

from acr_map_generator.core import manifest, registry
from acr_map_generator.core.area import Area
from acr_map_generator.sources import cnig
from acr_map_generator.sources.terrain import spain_mdt50 as es

CRS = "EPSG:25830"
E, N = 288_000.0, 4_076_000.0  # near Zahara de la Sierra
BACK = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)


@pytest.fixture(autouse=True)
def folder(tmp_path):
    d = cnig.folder(tmp_path / "z", cnig.TERRAIN)
    d.mkdir(parents=True)
    return d


@pytest.fixture
def build(tmp_path):
    d = tmp_path / "z" / "ss1" / "build"
    d.mkdir(parents=True)
    return d


def raster(f, x, y, w, h, value, cell=0.5, crs=CRS):
    a = np.full((round(h / cell), round(w / cell)), value, np.float32)
    with rasterio.open(
        f, "w", driver="GTiff", width=a.shape[1], height=a.shape[0], count=1, dtype="float32", crs=crs,
        transform=from_origin(x, y, cell, cell), nodata=-32767,
    ) as dst:  # fmt: skip
        dst.write(a, 1)
    return f


def area(root):
    (w, s), (e, n) = BACK.transform(E + 200, N - 400), BACK.transform(E + 400, N - 200)
    return Area("z", "z", w, s, e, n, CRS, 1.0, root=root)


def line():
    return [BACK.transform(E + x, N - 500) for x in (200, 1800)]


def coarse(monkeypatch, value=100.0):
    def fetch_bbox(bbox, res, out, crs, quiet=True):
        return raster(out, bbox[0], bbox[3], bbox[2] - bbox[0], bbox[3] - bbox[1], value, res)

    monkeypatch.setattr(es.SpainMdt50.coarse, "fetch_bbox", fetch_bbox)


def test_a_sheet_in_the_folder_is_used_before_the_5_m_model(folder, build):
    assert registry.select("terrain", area(build)).info.id == "es_ign_mdt05"
    raster(folder / "mdt25.tif", E, N, 1000, 1000, 1.0, cell=25)  # another model
    raster(folder / "far.tif", E + 9000, N, 1000, 1000, 1.0)
    (folder / "cut.tif").write_bytes(b"II*")
    assert registry.select("terrain", area(build)).info.id == "es_ign_mdt05"
    raster(folder / "any name.tif", E, N, 1000, 1000, 700.25)
    p = registry.select("terrain", area(build))
    assert p.info.id == "es_cnig_mdt50"
    assert p.state(area(build)) == ["any name.tif"]


def test_ground_on_no_sheet_is_from_the_5_m_model(folder, build, monkeypatch):
    coarse(monkeypatch)
    raster(folder / "a.tif", E, N, 100, 100, 700.25)
    out = es.SpainMdt50().fetch_bbox((E + 50, N - 50, E + 150, N), 0.5, build / "o.tif", CRS)
    with rasterio.open(out) as src:
        a = src.read(1)
    assert a.shape == (100, 200)
    assert (a[:, :99] == 700.25).all() and (a[:, 101:] == 100).all()
    out = es.SpainMdt50().fetch_bbox((E, N - 100, E + 100, N), 25.0, build / "v.tif", CRS)  # the vista
    with rasterio.open(out) as src:
        assert (src.read(1) == 100).all()


def test_what_a_stage_needs(folder):
    need = cnig.needs(line(), 60, 95, folder)
    assert need["terrain"]["share"] == 0 and need["points"]["share"] == 0
    assert [m["name"] for m in need["points"]["missing"]] == ["288-4076-H30", "289-4076-H30"]
    assert sum(m["road"] for m in need["points"]["missing"]) == pytest.approx(1)
    points = cnig.needs([BACK.transform(E + x, N - 500) for x in (900, 1800)], 60, 95, folder)["points"]
    assert points["missing"][0]["name"] == "289-4076-H30"  # the most road first
    assert points["places"][0] == pytest.approx(BACK.transform(289_500, 4_075_500))
    raster(folder / "a.tif", E, N, 1000, 1000, 1.0)
    (folder / "PNOA_2024_AND_288-4076_H30_NPC02.laz").write_bytes(b"")
    need = cnig.needs(line(), 60, 95, folder)
    assert need["terrain"]["share"] == pytest.approx(740 / 1600, abs=0.03)  # up to 60 m from the sheet's edge
    assert need["points"]["share"] == 0.5 and [m["name"] for m in need["points"]["missing"]] == ["289-4076-H30"]
    raster(folder / "b.tif", E + 1000, N, 1000, 1000, 1.0)
    need = cnig.needs(line(), 60, 95, folder)
    assert need["terrain"] == {"share": 1.0, "files": (1, 1), "places": []}


def test_the_sheets_are_counted(folder, monkeypatch):
    # the stage and the file (0592 8-4) they were found with: beside the edge of the next sheet, which is not needed
    road = [(-0.1896, 40.2649), (-0.1881, 40.2573)]
    need = cnig.needs(road, 60, 95, folder)["terrain"]
    assert need["files"] == (0, 1)
    assert need["places"] == [pytest.approx((-0.2083, 40.2604), abs=1e-3)]  # its middle
    box = (735540.0, 4459130.0, 739270.0, 4461670.0)
    monkeypatch.setattr(es, "boxes", lambda *a: [(folder / "a.tif", box)])
    assert cnig.needs(road, 60, 95, folder)["terrain"] == {"share": 1.0, "files": (1, 1), "places": []}
    need = cnig.needs([road[0], (-0.16, 40.26)], 60, 95, folder)["terrain"]  # on into the next
    assert need["files"] == (1, 2) and 0 < need["share"] < 1 and len(need["places"]) == 1
    need = cnig.needs([(-16.60, 28.20), (-16.58, 28.20)], 60, 95, folder)["terrain"]  # the Canaries
    assert need["files"] is None and need["places"]


def test_a_file_still_being_copied_is_not_there(folder, monkeypatch):
    f = folder / "PNOA_2024_AND_288-4076_H30_NPC02.laz"
    f.write_bytes(b"")
    assert cnig.files(folder) == [f]

    def locked(self, *a, **k):
        raise PermissionError(13, "in use")

    monkeypatch.setattr(type(f), "open", locked)
    assert cnig.files(folder) == []


def test_nothing_is_needed_where_the_app_has_it(folder):
    assert cnig.needs([(2.10, 42.00), (2.12, 42.01)], 60, 95, folder) is None  # Catalonia
    assert cnig.needs([(9.15, 42.15), (9.16, 42.16)], 60, 95, folder) is None  # Corsica


def test_the_search_links():
    places = [(-13.38765 - k / 100, 36.81234) for k in range(17)]
    links = cnig.links(cnig.TERRAIN, places)
    assert len(links) == 3 and max(map(len, links)) < 2000
    assert all(u.startswith("https://centrodedescargas.cnig.es/CentroDescargas/") for u in links)
    fields = [dict(parse_qsl(urlsplit(u).query)) for u in links]
    assert [f["codSerie"] for f in fields] == ["MDT01"] * 3
    feats = [json.loads(f["coordenadas"])["features"] for f in fields]
    assert [len(x) for x in feats] == [8, 8, 1]
    assert np.mean(feats[0][0]["geometry"]["coordinates"][0][:3], axis=0) == pytest.approx(places[0], abs=1e-4)


def test_kept_tiles_go_when_the_sheets_change(tmp_path):
    a = Area("z", "z", -5.4, 36.8, -5.3, 36.9, CRS, 1.0, root=tmp_path / "s")
    p, f = es.SpainMdt50(), a.data_dir / "tile_1_1.tif"
    f.write_bytes(b"")
    manifest.record(a, p, f, kind="terrain_fine", extra={"files": ["a.tif"]})
    manifest.drop_other_source(a, "terrain_fine", p.info.id, [f], ["a.tif"])
    assert f.exists()
    manifest.drop_other_source(a, "terrain_fine", p.info.id, [f], ["a.tif", "b.tif"])
    assert not f.exists()


def test_the_whole_road_must_have_the_50_cm_terrain(folder):
    assert cnig.lacks(line(), 60, {}, folder) == 1
    raster(folder / "a.tif", E, N, 1000, 1000, 1.0)
    assert 0 < cnig.lacks(line(), 60, {}, folder) < 1
    assert cnig.lacks(line(), 60, {"terrain": "copernicus_dem30"}, folder) is None  # the stage file's own choice
    raster(folder / "b.tif", E + 1000, N, 1000, 1000, 1.0)
    assert cnig.lacks(line(), 60, {}, folder) is None
    assert cnig.lacks([(9.15, 42.15), (9.16, 42.16)], 60, {}, folder) is None  # Corsica


def test_a_fetch_stops_without_it_and_says_where_the_files_go(folder, build, capsys):
    from types import SimpleNamespace

    from acr_map_generator import pipeline
    from acr_map_generator.core.stage import StageError

    terrain = SimpleNamespace(coarse=False)
    st = SimpleNamespace(name="z", line=line(), area=area(build), config=SimpleNamespace(terrain=terrain))
    for step in (pipeline._terrain, pipeline._corridor):
        with pytest.raises(StageError, match="100% of the road has no 50 cm terrain") as e:
            step(st)
        assert str(folder) in str(e.value)
    terrain.coarse = True
    pipeline._by_hand(st)
    assert "WARNING: 100% of the road has no 50 cm terrain" in capsys.readouterr().out


def test_the_5_m_terrain_accepted_is_kept_in_the_stage_file():
    import tomllib

    from acr_map_generator.core.stage import accept_coarse

    text = '[stage]\nname = "Z"\n\n# the ground\n[terrain]\ncrs = "EPSG:25830"  # Spain\n\n[[links]]\ntitle = "t"\n'
    new = accept_coarse(text)
    assert tomllib.loads(new) == tomllib.loads(text) | {"terrain": {"crs": "EPSG:25830", "coarse": True}}
    assert "# the ground" in new and accept_coarse(new) == new
    assert tomllib.loads(accept_coarse('[stage]\nname = "Z"\n'))["terrain"] == {"coarse": True}


def test_each_project_has_its_own_files(folder, build, tmp_path):
    raster(folder / "a.tif", E, N, 1000, 1000, 1.0)
    assert es.SpainMdt50().covers(area(build))
    assert not es.SpainMdt50().covers(area(tmp_path / "other" / "ss1" / "build"))
    assert not es.SpainMdt50().covers(area(None))  # a view
    lidar = cnig.folder(tmp_path / "z", cnig.POINTS)
    assert (folder.name, lidar.name) == ("terrain", "lidar")  # by what they are, as every country's
    for path in (build, build / "terrain" / "x.tif", lidar, folder):
        assert cnig.project_of(path) == tmp_path / "z"
