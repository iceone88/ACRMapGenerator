"""The land cover map of the Stage IR (export/land_cover.py), on a grid small enough to read by hand. No network."""

import gzip
import json

import numpy as np
from test_land_cover import Fake, _box, stage, use  # noqa: F401 - stage and use are fixtures

from acr_map_generator import pipeline
from acr_map_generator.core import land_cover, manifest, registry
from acr_map_generator.export import land_cover as lc
from acr_map_generator.process import ground_classes as gc
from acr_map_generator.process import landuse

OX, OY = 1200.0, 900.0  # the IR's origin


def _quad(x0, y0, x1, y1, first=0):
    """A rectangle of the CRS as two triangles of a mesh in the IR's frame (x east, y up, z south)."""
    pos = np.array([[x - OX, 60.0, OY - y] for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])
    return pos, np.array([[0, 1, 2], [0, 2, 3]]) + first


GROUND, _ = _quad(880.4, 840.3, 1320.2, 1160.7)
ROAD = _quad(1000.0, 850.0, 1006.0, 1150.0, 4)
SIDE = _quad(1006.0, 950.0, 1040.0, 953.0, 8)
POS, TRI = np.vstack([GROUND, ROAD[0], SIDE[0]]), np.vstack([ROAD[1], SIDE[1]])


def _area(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [_box(x0, y0, x1, y1)]}


LAND = {
    "field": ("field", _area(900, 900, 1100, 1100)),  # no photo: crop
    "wood": ("forest", _area(1100, 900, 1300, 1100)),
    "small": ("yard", _area(950, 950, 955, 955)),  # 25 m2
    "big": ("yard", _area(950, 1050, 956, 1056)),  # 36 m2
    "sliver": ("wetland", _area(1006, 1000, 1012, 1006)),  # 36 m2, 24 of them past the road's 2 m
}


def _made(st, land, use):  # noqa: F811
    p = use(land)
    landuse.fetch_landuse(st)
    gc.build_ground_classes(st)
    return p


def _reader(out):
    """at(easting, northing): the class the builder finds there (builder/docs/stage-ir.md, land_cover)."""
    folder = out / "render" / "land_cover"
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    raw = gzip.decompress((folder / m["grid"]).read_bytes())
    assert len(raw) == m["width"] * m["height"]
    cells = np.frombuffer(raw, np.uint8).reshape(m["height"], m["width"])

    def at(e, n):
        col = int(np.clip((e - OX - m["min_x"]) // m["cell_m"], 0, m["width"] - 1))
        row = int(np.clip((OY - n - m["min_z"]) // m["cell_m"], 0, m["height"] - 1))
        return m["classes"][cells[row, col]]

    return m, at


def test_lidar_tree_crowns_are_painted_as_forest_floor_classes():
    grid = np.zeros((50, 50), dtype=np.uint8)
    classes = list(land_cover.CLASSES)
    trees = [
        {"x": 110.5, "y": 189.5, "crown_r": 3.0, "kind": "conifer"},
        {"x": 130.5, "y": 170.5, "crown_r": 2.0, "kind": "broadleaf"},
    ]
    written = lc._overlay_tree_floor(grid, classes, trees, "EPSG:3301", "EPSG:3301", 100, 200, 1.0)
    assert written > 0
    assert classes[grid[10, 10]] == "forest_conifer"
    assert classes[grid[29, 30]] == "forest"
    assert classes[grid[0, 0]] == ""


def test_the_map_lies_where_the_ground_does(stage, use, tmp_path):  # noqa: F811
    _made(stage, LAND, use)
    said = lc.write_land_cover(stage.area, tmp_path, OX, OY, POS, TRI)
    m, at = _reader(tmp_path)
    assert (m["schema"], m["cell_m"], m["classes"]) == ("land_cover/1", 1.0, list(land_cover.CLASSES))
    assert m["source"]["provider"] == "fake" and "{date}" not in m["source"]["attribution"]
    # the mesh's box on the CRS's whole metres
    assert (m["min_x"], m["min_z"]) == (880 - OX, OY - 1161) and (m["width"], m["height"]) == (441, 321)
    assert at(901, 901) == at(1099, 1099) == "crop" and at(1101, 901) == at(1299, 1099) == "forest"
    assert at(899, 1000) == at(1000, 1101) == at(1301, 1000) == at(1000, 899) == ""
    # the main road (E 1000 to 1006) and the side road (N 950 to 953): nothing within 2 m
    assert at(1003, 1000) == at(998.5, 1000) == at(1007.5, 930) == "" and at(997.5, 1000) == at(1008.5, 930) == "crop"
    assert at(1030, 948.5) == at(1030, 954.5) == "" and at(1030, 947.5) == at(1030, 955.5) == "crop"
    # small areas go to what is around them, here one that the road made small too
    assert at(952, 952) == "crop" and at(953, 1053) == "yard" and at(1010, 1003) == "crop"
    assert said["manifest"] == "render/land_cover/manifest.json" and said["area_m2"]["yard"] == 36
    assert set(said["area_m2"]) == {"crop", "forest", "yard"}


def test_tree_floor_option_can_write_only_tree_crowns(stage, use, tmp_path):  # noqa: F811
    _made(stage, LAND, use)
    folder = stage.area.data_dir / "scenery"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "trees.json").write_text(
        json.dumps(
            {
                "crs": stage.area.crs,
                "trees": [{"x": 1200.0, "y": 1000.0, "crown_r": 8.0, "kind": "conifer"}],
            }
        ),
        encoding="utf-8",
    )
    lc.write_land_cover(stage.area, tmp_path, OX, OY, POS, TRI, include_land_cover=False, tree_floor=True)
    _, at = _reader(tmp_path)
    assert at(1200, 1000) == "forest_conifer"
    assert at(925, 950) == ""  # the surrounding field map is not applied in tree-floor-only mode


def test_the_same_map_is_the_same_file(stage, use, tmp_path):  # noqa: F811
    _made(stage, LAND, use)
    for n in "ab":
        lc.write_land_cover(stage.area, tmp_path / n, OX, OY, POS, TRI)
    a, b = ((tmp_path / n / "render" / "land_cover" / "cover.u8.gz").read_bytes() for n in "ab")
    assert a == b and a[3:8] == bytes(5)  # gzip's flags (no file name) and time


def test_no_map_no_folder(stage, use, tmp_path, monkeypatch):  # noqa: F811
    def nothing():
        out = tmp_path / "ir"
        return lc.write_land_cover(stage.area, out, OX, OY, POS, TRI) is None and not out.exists()

    assert nothing()  # France: no source, no layer
    p = use(LAND)
    p.up = False
    landuse.fetch_landuse(stage)
    gc.build_ground_classes(stage)
    assert manifest.layer_path(stage.area, "ground_classes") and nothing()  # its server was down: no tiles
    p.up = True
    _made(stage, {"far": ("forest", _area(1500, 1000, 1600, 1100))}, use)
    for f in (stage.area.data_dir / "landuse").rglob("sq_*.json"):  # asked again
        f.unlink()
    landuse.fetch_landuse(stage)
    gc.build_ground_classes(stage)
    assert nothing()  # there is land, none of it under this section's ground
    for f in (stage.area.data_dir / "landuse").rglob("sq_*.json"):
        f.unlink()
    _made(stage, LAND, use)
    monkeypatch.delitem(registry._REGISTRY["landuse"], "fake")
    assert nothing()  # the source no longer serves the stage: what it left is not used


def test_a_long_thin_road_triangle_is_covered_all_over():
    pos = np.array([[0.0, 0, 0], [30.0, 0, 1.0], [30.0, 0, 9.0]])
    near = lc._near(lc._road_points(pos, np.array([[0, 1, 2]])) + 5, (20, 45), 1.0, 2.0)
    x, z = np.meshgrid(np.arange(45) + 0.5 - 5, np.arange(20) + 0.5 - 5)
    inside = (x > 0) & (x < 30) & (z > x / 30) & (z < 9 * x / 30)
    assert near[inside].all() and not near[:, 38:].any() and near[10, 36]


def test_small_areas_side_by_side_and_at_the_rim():
    g = np.full((12, 12), 5, np.uint8)
    g[0:2, 0:2], g[4:6, 4:6], g[4:6, 6:8] = 1, 2, 3  # in the corner; two beside each other
    g[8:12, 8:12] = 4
    out = lc._drop_small(g, 10)
    assert (out[:8] == 5).all() and (out[8:, 8:] == 4).all()
    alone = np.arange(9, dtype=np.uint8).reshape(3, 3)
    assert (lc._drop_small(alone, 10) == alone).all()  # nothing big enough to give them to


def test_the_stage_ir_waits_for_the_classes():
    assert "ground_classes" in pipeline.BY_NAME["stage_ir"].deps
