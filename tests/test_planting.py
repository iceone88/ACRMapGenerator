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
]


def test_the_stage_files_table():
    text = planting.set_text("[scenery]\nenabled = true\n", planting.clean([TREES[0] | {"x": 1}, TREES[1]]))
    assert tomllib.loads(text) == {"scenery": {"enabled": True}, "planting": {"trees": TREES}}
    gone = planting.set_text(text, [])
    assert "planting" not in tomllib.loads(gone) and planting.set_text(gone, []) == gone
    for bad in ({"kind": "palm"}, {"height": 1.0}, {"height": 80.0}, {"at": [1.0, 141.0]}):
        with pytest.raises(StageError, match="planting"):
            planting.set_text("", [TREES[0] | bad])


def test_manual_trees_and_ground_patches_share_a_10000_item_cap():
    grass = {"at": [1.002, 41.0], "kind": "grass", "height": 2.0}
    mixed = [TREES[0], grass]
    planted = PlantingConfig(trees=mixed * 5000)
    assert len(planted.trees) == 10_000

    with pytest.raises(ValueError):
        PlantingConfig(trees=mixed * 5000 + [TREES[0]])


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
    cfg = SimpleNamespace(
        scenery=SceneryConfig(enabled=enabled, trees=False, max_distance_m=30),  # those found: not asked for
        location=SimpleNamespace(country="FR"),
        planting=PlantingConfig(),
    )
    obj, _, placed = ex.build_objects(SimpleNamespace(config=cfg), _Flat(), cl, hw, (0.0, 0.0), 0.0, 400.0)
    assert [(t["x"], t["y"]) for t in placed["trees"]] == at[:3]
    assert len(placed["buildings"]) == enabled and placed["found"] == enabled
    trees = [i for i in obj["instances"] if "tree" in i["id"]]
    assert len(trees) == 3 and all(abs(i["transform"]["position"][1] - 5.0) < 0.5 for i in trees)
