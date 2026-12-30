"""The Terrain step's trees and buildings from the LiDAR ([scenery]): Session.scenery / set_scenery and the app's API."""

import json

import numpy as np
import pytest
from test_session import _files, _saved

from acr_map_generator.core.stage import SCENERY_CLEARANCE_M, SCENERY_DISTANCES, StageError
from acr_map_generator.gui.api import Api
from acr_map_generator.process import route_import
from acr_map_generator.session import Session


def _session(tmp_path, monkeypatch):
    kml, roads = _files(tmp_path)
    monkeypatch.setattr(route_import, "write_views", lambda a: [tmp_path / "route.png", tmp_path / "route.html"])
    return Session(kml, roads_file=roads)


def test_scenery_choices_before_and_after_the_stage_file(tmp_path, monkeypatch):
    s = _session(tmp_path, monkeypatch)
    sc = s.scenery("SS1 Test")
    assert sc["config"] == {
        "enabled": False,
        "trees": True,
        "buildings": True,
        "max_distance_m": 60.0,
        "far_trees_m": 100.0,
        "clearance_m": SCENERY_CLEARANCE_M,
        "palette": "auto",
        "ground_cover": True,
        "cover_band_m": 12.0,
        "grass_density": "normal",
        "tree_exclusions": [],
        "fill_green_fields": True,
        "fill_ripe_fields": True,
        "fields_to_road": True,
        "fields_smaller_by_road": True,
    }
    assert sc["distances"] == list(SCENERY_DISTANCES) and sc["clearance_min"] == SCENERY_CLEARANCE_M
    assert sc["file"] is False
    assert sc["support"]["ok"] is False and "Fetch" in sc["support"]["notes"][0]  # no stage file: nothing to check
    # no stage file yet: kept (checked now), then written with it
    sc = s.set_scenery("SS1 Test", {"enabled": True, "max_distance_m": 30})
    assert sc["config"]["enabled"] and sc["config"]["max_distance_m"] == 30.0 and sc["file"] is False
    with pytest.raises(StageError, match="clearance"):
        s.set_scenery("SS1 Test", {"clearance_m": 0.2})  # the rule: never under 0.30 m
    assert s.scenery("SS1 Test")["config"]["clearance_m"] == SCENERY_CLEARANCE_M  # the refused one not kept
    res = s.write("SS1 Test")
    raw = _saved(res)
    assert raw["scenery"]["enabled"] is True and raw["scenery"]["max_distance_m"] == 30.0
    # with a stage file: in its Terrain draft, the stage file on Save, the others kept
    sc = s.set_scenery("SS1 Test", {"clearance_m": 0.5, "trees": False})
    assert sc["file"] is True
    raw = _saved(res)
    assert raw["scenery"] == {
        "enabled": True,
        "trees": False,
        "buildings": True,
        "max_distance_m": 30.0,
        "far_trees_m": 100.0,
        "clearance_m": 0.5,
        "palette": "auto",
        "ground_cover": True,
        "cover_band_m": 12.0,
        "grass_density": "normal",
        "tree_exclusions": [],
        "fill_green_fields": True,
        "fill_ripe_fields": True,
        "fields_to_road": True,
        "fields_smaller_by_road": True,
    }
    assert set(sc["support"]) >= {"ok", "trees", "buildings", "pointcloud", "pointcloud_title", "notes"}
    with pytest.raises(StageError, match="clearance"):
        s.set_scenery("SS1 Test", {"clearance_m": 0.29})
    with pytest.raises(StageError, match="unknown"):
        s.set_scenery("SS1 Test", {"forest": True})
    assert _saved(res)["scenery"]["clearance_m"] == 0.5
    # the stage file written again from the route: the choices stay
    s.write("SS1 Test")
    assert _saved(res)["scenery"]["clearance_m"] == 0.5


def test_scenery_through_the_api(tmp_path, monkeypatch):
    s = _session(tmp_path, monkeypatch)
    api = Api()  # no window: the session alone
    api._session = s
    assert api.scenery("SS1 Test")["config"]["enabled"] is False
    assert "error" in api.set_scenery("SS1 Test", {"clearance_m": 0.1})  # shown in the page
    assert api.scenery_view("SS1 Test") == {"trees": [], "buildings": [], "stats": None}  # no stage file, no build
    s.write("SS1 Test")
    view = api.scenery_view("SS1 Test")
    assert "error" not in view and view["trees"] == [] and view["buildings"] == []  # not built


def test_the_map_shows_the_kinds_the_stage_is_built_with(tmp_path, monkeypatch):
    s = _session(tmp_path, monkeypatch)
    s.set_scenery("SS1 Test", {"palette": "boreal"})
    res = s.write("SS1 Test")
    d = res.stage_path.parent / "build" / "scenery"
    d.mkdir(parents=True)
    x, y = 500000.0, 4600000.0
    tall = [(x + 5 * i, y, 15.0, "conifer") for i in range(20)]
    low = [(x + 5 * i + 2, y, 4.0, "broadleaf") for i in range(20)]
    keys = ("x", "y", "height", "kind")
    (d / "trees.json").write_text(json.dumps({"trees": [dict(zip(keys, t)) for t in tall + low]}), encoding="utf-8")
    (d / "buildings.json").write_text('{"buildings": []}', encoding="utf-8")
    (d / "index.json").write_text('{"landcover": null}', encoding="utf-8")
    kinds = [t[3] for t in s.scenery_view("SS1 Test")["trees"]]
    assert kinds[:20] == ["conifer"] * 20 and 10 <= kinds[20:].count("conifer") < 20  # low_as_forest


def test_the_map_tells_the_trees_the_game_leaves_out(tmp_path, monkeypatch):
    from acr_map_generator.builds import scenery_shown
    from acr_map_generator.core import stage as stage_mod
    from acr_map_generator.process import centreline

    s = _session(tmp_path, monkeypatch)
    s.set_scenery("SS1 Test", {"enabled": True, "max_distance_m": 60})
    path = s.write("SS1 Test").stage_path
    st = stage_mod.load_stage(s.stage("SS1 Test").stage_id)
    x = np.arange(0.0, 401.0, 2.0)
    road = {"cl": np.column_stack([x, 0 * x, 0 * x]), "hw": (np.full(len(x), 2.0),) * 2, "s": x}
    monkeypatch.setattr(centreline, "centreline_inputs", lambda stage: road)
    tree = {"ground": 0.0, "height": 10.0, "crown_r": 3.0, "kind": "conifer"}
    at = {"": (100, 20), "road": (150, 1), "far": (200, 245), "building": (300, 30)}
    trees = [{"x": float(a), "y": float(b), **tree} for a, b in at.values()]
    house = {"x": 300.0, "y": 30.0, "length": 10.0, "width": 8.0, "angle": 0.0, "height": 6.0, "ground": 0.0}
    assert scenery_shown.left_out(st, trees, [house]) == list(at)
    assert scenery_shown.left_out(st, trees, []) == ["", "road", "far", ""]
    d = path.parent / "build" / "scenery"
    d.mkdir(parents=True)
    (d / "trees.json").write_text(json.dumps({"trees": trees}), encoding="utf-8")
    (d / "buildings.json").write_text(json.dumps({"buildings": [house]}), encoding="utf-8")
    (d / "index.json").write_text('{"landcover": null}', encoding="utf-8")
    assert [t[4] for t in s.scenery_view("SS1 Test")["trees"]] == list(at)
    monkeypatch.setattr(centreline, "centreline_inputs", lambda stage: None)  # no road yet: not known
    assert [t[4] for t in s.scenery_view("SS1 Test")["trees"]] == [""] * 4


def test_scenery_look_and_grass_choices(tmp_path, monkeypatch):
    s = _session(tmp_path, monkeypatch)
    sc = s.scenery("SS1 Test")
    assert sc["palettes"] == ["auto", "mediterranean", "temperate", "boreal"]
    assert sc["cover_bands"] == [6, 12, 25, 50] and sc["grass_densities"] == ["sparse", "normal", "dense"]
    assert sc["auto_palette"] in ("mediterranean", "temperate", "boreal") and "country" not in sc["support"]
    assert isinstance(sc["auto_palette_known"], bool)
    res = s.write("SS1 Test")
    sc = s.set_scenery("SS1 Test", {"palette": "boreal", "cover_band_m": 25, "grass_density": "dense"})
    assert (sc["config"]["palette"], sc["config"]["cover_band_m"], sc["config"]["grass_density"]) == (
        "boreal",
        25.0,
        "dense",
    )
    raw = _saved(res)["scenery"]
    assert raw["palette"] == "boreal" and raw["grass_density"] == "dense"
    with pytest.raises(StageError):
        s.set_scenery("SS1 Test", {"palette": "tropical"})
    with pytest.raises(StageError):
        s.set_scenery("SS1 Test", {"grass_density": "lush"})
    with pytest.raises(StageError):
        s.set_scenery("SS1 Test", {"cover_band_m": 80})


def test_scenery_data_sizes_and_delete(tmp_path, monkeypatch):
    s = _session(tmp_path, monkeypatch)
    assert s.scenery("SS1 Test")["data"] is None  # no stage file yet
    with pytest.raises(StageError):
        s.delete_scenery_data("SS1 Test")
    res = s.write("SS1 Test")
    build = res.stage_path.parent / "build"
    shared = res.stage_path.parent.parent / "_cache" / "lidar"  # the project's, shared by its stages
    shared.mkdir(parents=True)
    (shared / "tile.laz").write_bytes(b"x" * 5000)
    old = build / "pointcloud" / "cache"  # a stage's own, from before (moved in at its next build)
    old.mkdir(parents=True)
    (old / "other.laz").write_bytes(b"z" * 700)
    (build / "scenery").mkdir(parents=True)
    (build / "scenery" / "trees.json").write_bytes(b"y" * 300)
    data = s.scenery("SS1 Test")["data"]
    assert data == {"lidar": 5700, "scenery": 300, "mod": None}  # no Stage IR built
    data = s.delete_scenery_data("SS1 Test")["data"]
    assert data["lidar"] == 0 and data["scenery"] == 300  # what was found stays
    assert not shared.exists() and not old.exists()
    s.delete_scenery_data("SS1 Test")  # nothing left: no error


def test_the_scenery_reads_the_stage_once_and_shows_one_that_does_not_load(tmp_path, monkeypatch):
    """2 · Terrain (#552): its data's support and its Stage IR from the one stage read; a stage file that does not
    load is said in the notes, with the sizes still shown."""
    from acr_map_generator.core import stage as stage_mod

    s = _session(tmp_path, monkeypatch)
    res = s.write("SS1 Test")
    reads, real = [], stage_mod.parse_stage_file
    monkeypatch.setattr(stage_mod, "parse_stage_file", lambda text, path: reads.append(path.name) or real(text, path))
    s.scenery("SS1 Test")
    assert len(reads) == 1
    res.stage_path.write_text(res.stage_path.read_text(encoding="utf-8") + "\n[nonsense]\nx = 1\n", encoding="utf-8")
    sc = s.scenery("SS1 Test")
    assert "does not load" in sc["support"]["notes"][0] and sc["data"]["mod"] is None
