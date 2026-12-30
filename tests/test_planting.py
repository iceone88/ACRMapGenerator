"""[planting]: the trees planted by hand, from the stage file to the Stage IR's objects (offline)."""

import tomllib
from types import SimpleNamespace

import numpy as np
import pytest

from acr_map_generator.core import planting
from acr_map_generator.core.planting import PlantingConfig
from acr_map_generator.core.stage import SceneryConfig, StageError
from acr_map_generator.export import scenery as ex

TREES = [
    {"at": [1.0, 41.0], "kind": "conifer", "height": 14.0},
    {"at": [1.001, 41.0], "kind": "broadleaf", "height": 9.5},
    {"at": [1.002, 41.0], "kind": "shrub", "height": 0.8},
]


def test_the_stage_files_table():
    text = planting.set_text("[scenery]\nenabled = true\n", planting.clean([TREES[0] | {"x": 1}, *TREES[1:]]))
    assert tomllib.loads(text) == {"scenery": {"enabled": True}, "planting": {"trees": TREES}}
    gone = planting.set_text(text, [])
    assert "planting" not in tomllib.loads(gone) and planting.set_text(gone, []) == gone
    for bad in ({"kind": "palm"}, {"height": 1.0}, {"height": 80.0}, {"at": [1.0, 141.0]}):
        with pytest.raises(StageError, match="planting"):
            planting.set_text("", [TREES[0] | bad])
    for high in (0.4, 3.1):  # a shrub's own range
        with pytest.raises(StageError, match="shrub is 0.5 to 3 m"):
            planting.set_text("", [TREES[2] | {"height": high}])


def test_the_map_knows_each_kind_and_its_heights():
    """rally_kinds.js TREES has the kinds of the stage file, each as high as it may be there."""
    import re
    from pathlib import Path

    js = (Path(planting.__file__).parents[1] / "gui/web/rally_kinds.js").read_text(encoding="utf-8")
    found = re.findall(r'  tree_\w+: \{ name: .*?kind: "(\w+)", .*?high: \[([\d.]+), ([\d.]+)\] \}', js)
    assert (
        {k: (float(a), float(b)) for k, a, b in found}
        == planting.HEIGHTS
        == {k: planting.HEIGHTS[k] for k in planting.CROWN}
    )


class _Flat:
    """Level ground up to 300 m along."""

    def sample(self, x, y):
        x = np.asarray(x, float)
        return np.where(x < 300, 5.0, np.nan)


@pytest.mark.parametrize("enabled", [False, True])
def test_planted_trees_are_built_where_they_are(monkeypatch, enabled):
    """With [scenery] off too, at the road's edge, beyond max_distance_m and beside a house; none off the terrain."""
    s = np.arange(0, 401, 2.0)
    cl = np.column_stack([s, np.zeros(len(s)), np.zeros(len(s))])
    hw = (np.full(len(s), 3.0), np.full(len(s), 3.0))
    at = [(50.0, 3.2), (100.0, 90.0), (150.0, 14.0), (350.0, 10.0)]
    by_hand = [{"x": x, "y": y, "height": 9.0, "crown_r": 1.8, "kind": "conifer", "planted": True} for x, y in at]
    found = [{"x": 200.0, "y": 20.0, "ground": 5.0, "height": 9.0, "crown_r": 2.0, "kind": "conifer"}]
    house = {"x": 150.0, "y": 14.0, "length": 10.0, "width": 7.0, "angle": 0.0, "height": 6.0, "ground": 5.0}
    monkeypatch.setattr(ex, "planted", lambda st: by_hand)
    monkeypatch.setattr(ex, "load", lambda st: (found, [house]))
    monkeypatch.setattr(ex, "load_cover", lambda st: {})
    monkeypatch.setattr(ex, "town_lookup", lambda st: None)
    monkeypatch.setattr(ex, "_road_areas", lambda st: None)
    monkeypatch.setattr(ex, "by_reference", lambda: True)
    monkeypatch.setattr(ex, "class_lookup", lambda area: None)
    cfg = SimpleNamespace(
        scenery=SceneryConfig(enabled=enabled, trees=False, max_distance_m=30),  # those found: not asked for
        location=SimpleNamespace(country="FR"),
        planting=PlantingConfig(),
    )
    obj, _, placed = ex.build_objects(SimpleNamespace(config=cfg, area=None), _Flat(), cl, hw, (0.0, 0.0), 0.0, 400.0)
    assert [(t["x"], t["y"]) for t in placed["trees"]] == at[:3]
    assert len(placed["buildings"]) == enabled and placed["found"] == enabled
    trees = [i for i in obj["instances"] if "tree" in i["id"]]
    assert len(trees) == 3 and all(abs(i["transform"]["position"][1] - 5.0) < 0.5 for i in trees)


def test_planted_shrubs_are_as_high_as_set(monkeypatch):
    """The game's boxthorn in any country, right beside the road, solid from PLANTED_SOLID_H up; the 3D view has both."""
    from acr_map_generator.builds import scene3d

    s = np.arange(0, 401, 2.0)
    cl = np.column_stack([s, np.zeros(len(s)), np.zeros(len(s))])
    hw = (np.full(len(s), 3.0), np.full(len(s), 3.0))
    high = [0.5, 1.1, 1.2, 1.5, 3.0]
    by_hand = [{"x": 20.0 + 10 * i, "y": 3.2, "height": h, "crown_r": 0.55 * h, "kind": "shrub", "planted": True}
               for i, h in enumerate(high)]  # fmt: skip
    monkeypatch.setattr(ex, "planted", lambda st: by_hand)
    monkeypatch.setattr(ex, "_road_areas", lambda st: None)
    monkeypatch.setattr(ex, "by_reference", lambda: True)
    cfg = SimpleNamespace(
        scenery=SceneryConfig(enabled=False),
        location=SimpleNamespace(country="EE"),
        planting=PlantingConfig(),
        route=SimpleNamespace(surface="GravelFine"),
    )
    obj, _, placed = ex.build_objects(SimpleNamespace(config=cfg, area=None), _Flat(), cl, hw, (0.0, 0.0), 0.0, 400.0)
    got = placed["trees"]
    assert [(t["x"], t["y"]) for t in got] == [(t["x"], t["y"]) for t in by_hand]
    assert {t["mesh"] for t in got} <= set(ex.PLANTED_SHRUBS)
    assert [t["scale"] * ex.TREE_MESHES[t["mesh"]].height for t in got] == pytest.approx(high, abs=0.01)
    solid = [bool(obj["templates"][i["template"]]["bodies"][0]["shapes"]) for i in obj["instances"]]
    assert solid == [False, False, True, True, True]
    ir = {"coordinates": {"origin": {"easting": 0.0, "northing": 0.0}}, "objects": obj}
    seen = scene3d.ir_scenery(ir, scene3d.Path("none"), by_hand)["trees"]
    assert [t[3] for t in seen] == high and not any(t[5] for t in seen)


def test_manual_planting_limit_is_10000():
    tree = TREES[0]
    assert len(PlantingConfig(trees=[tree] * 10000).trees) == 10000
    with pytest.raises(ValueError):
        PlantingConfig(trees=[tree] * 10001)

def test_selected_game_mesh_round_trips_without_touching_tree_exclusions():
    from acr_map_generator.export.scenery import HAND_TREES

    kind = "silverbirch"
    mesh = HAND_TREES[kind][0]
    tree = {"at": [1.0, 41.0], "kind": kind, "height": 10.0, "mesh": mesh}
    source = "[scenery]\ntree_exclusions = [[[2.0, 48.0], [2.001, 48.0], [2.001, 48.001]]]\n"
    text = planting.set_text(source, planting.clean([tree]))
    parsed = tomllib.loads(text)
    assert parsed["planting"]["trees"] == [tree]
    assert parsed["scenery"]["tree_exclusions"] == [[[2.0, 48.0], [2.001, 48.0], [2.001, 48.001]]]
    assert PlantingConfig(**parsed["planting"]).trees[0].mesh == mesh

    with pytest.raises(StageError, match="mesh"):
        planting.set_text("", [tree | {"mesh": "SpruceSweden07"}])


def test_hand_placed_cover_uses_the_selected_game_mesh(monkeypatch):
    monkeypatch.setattr(
        ex, "caps", lambda by_ref=False: {"trees": 800, "distant_trees": 0, "grass": 100, "shrub": 100, "stone": 100}
    )
    items = [{"x": 100.0, "y": 100.0, "size": 2.0, "kind": "grass", "mesh": "Dead_Leaves_01"}]
    placed, left = ex.hand_cover(items, lambda points: np.full(len(points), 100.0), by_ref=True)
    assert placed["grass"]
    assert {piece["mesh"] for piece in placed["grass"]} == {"Dead_Leaves_01"}
    assert left == {"on the road": 0, "over the limit": 0}


class _Flat:
    """Level ground up to 300 m along."""

    def sample(self, x, y):
        x = np.asarray(x, float)
        return np.where(x < 300, 5.0, np.nan)


@pytest.mark.parametrize("enabled", [False, True])

