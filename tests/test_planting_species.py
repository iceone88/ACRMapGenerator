"""The manually selectable tree families must resolve to real game tree meshes."""

import pytest

from acr_map_generator.core.planting import CROWN, PlantedTree
from acr_map_generator.export.scenery import HAND_TREES, TREE_MESHES


@pytest.mark.parametrize("kind", sorted(HAND_TREES))
def test_selectable_tree_family_has_registered_meshes(kind):
    assert HAND_TREES[kind]
    assert set(HAND_TREES[kind]) <= set(TREE_MESHES)
    assert kind in CROWN
    PlantedTree(at=(3.0, 44.0), kind=kind, height=10.0)


def test_expected_game_tree_families_are_selectable():
    expected = {
        "olive",
        "cypress",
        "blackmaple",
        "blackpine",
        "cypress_wild",
        "larch",
        "silverbirch",
        "spruce",
        "spruce_monte_carlo",
        "spruce_sweden",
        "spruce_wales",
        "aleppo_pine",
        "fig",
        "smoketree",
    }
    assert expected <= set(HAND_TREES)
