"""A stage file's [planting]: the trees planted by hand on the app's map (3 · Props, Trees).

They are built as they are, where the app's map shows them: with [scenery] off too (a country without a LiDAR point
cloud), at any distance from the road and beside a building. The generic conifer/broadleaf kinds use the stage's
palette; a named game-tree family uses its own registered game meshes.
"""

from __future__ import annotations

import json
import tomllib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_TREES = 10000
MIN_HEIGHT, MAX_HEIGHT = 2.0, 40.0  # m
# a crown's radius per m of height: what an ordinary one has (the mesh is picked by both)
CROWN = {
    "conifer": 0.2,
    "broadleaf": 0.35,
    "olive": 0.35,
    "cypress": 0.12,
    "blackmaple": 0.35,
    "blackpine": 0.2,
    "cypress_wild": 0.12,
    "larch": 0.2,
    "silverbirch": 0.35,
    "spruce": 0.2,
    "spruce_monte_carlo": 0.2,
    "spruce_sweden": 0.2,
    "spruce_wales": 0.2,
    "aleppo_pine": 0.2,
    "fig": 0.35,
    "smoketree": 0.35,
}
# the low ones, all driven through (no collider): kind -> (least, most) of its `height`, which is a bush's height and,
# for the others, the width of the patch painted (m)
LOW = {
    "bush": (0.5, 5.0),
    "grass": (0.5, 8.0),
    "dry_grass": (0.5, 8.0),
    "tall_grass": (0.5, 8.0),
    "gravel": (0.5, 8.0),
    "stones": (0.5, 8.0),
}


class PlantedTree(BaseModel):
    """One tree, or one bush or patch of grass, gravel or stones (LOW): its place (lon, lat), kind and height."""

    model_config = ConfigDict(extra="forbid")

    at: tuple[float, float]
    kind: Literal[
        "conifer", "broadleaf", "olive", "cypress",
        "blackmaple", "blackpine", "cypress_wild", "larch", "silverbirch",
        "spruce", "spruce_monte_carlo", "spruce_sweden", "spruce_wales",
        "aleppo_pine", "fig", "smoketree",
        "bush", "grass", "dry_grass", "tall_grass", "gravel", "stones",
    ]  # fmt: skip
    height: float = Field(ge=min(v[0] for v in LOW.values()), le=MAX_HEIGHT)
    # Optional exact game mesh selected in Props. None preserves the old palette/random behaviour.
    mesh: str | None = None

    @model_validator(mode="after")
    def _size(self):
        lo, hi = LOW.get(self.kind, (MIN_HEIGHT, MAX_HEIGHT))
        if not lo <= self.height <= hi:
            raise ValueError(f"a {self.kind}'s height is {lo} to {hi} m, not {self.height}")
        if self.mesh:
            # Import lazily: export.scenery imports this module for planted()/planted_low().
            from ..export.scenery import GROUND_COVER, HAND_COVER, HAND_TREES, PALETTES, SHRUBS, stones

            if self.kind in CROWN:
                allowed = set(
                    HAND_TREES.get(
                        self.kind,
                        {name for palette in PALETTES.values() for name in palette.get(self.kind, [])},
                    )
                )
            elif self.kind == "bush":
                allowed = set(SHRUBS)
            elif self.kind == "gravel":
                allowed = set(HAND_COVER["gravel"][1])
            elif self.kind == "stones":
                allowed = set(stones())
            else:
                allowed = set(GROUND_COVER)
            if self.mesh not in allowed:
                raise ValueError(f"{self.kind} mesh {self.mesh!r} is not available for this kind")
        return self

    @field_validator("at")
    @classmethod
    def _lonlat(cls, v):
        if not (-180 <= v[0] <= 180 and -90 <= v[1] <= 90):
            raise ValueError(f"{v[0]}, {v[1]} is not a lon, lat")
        return v


class PlantingConfig(BaseModel):
    """[planting]: the trees planted by hand; none unless the app (or the file's author) puts them."""

    model_config = ConfigDict(extra="forbid")

    trees: list[PlantedTree] = Field(default_factory=list, max_length=MAX_TREES)


def clean(trees) -> list[dict]:
    """Trees as the map sends them, only the stage file's keys."""
    return [
        {k: t[k] for k in ("at", "kind", "height", "mesh") if k in t and t[k] is not None}
        for t in json.loads(json.dumps(trees or []))
    ]


def set_text(text: str, trees: list[dict]) -> str:
    """Stage-file text with these trees planted ([]: the table goes), checked as the build checks them."""
    from ..process.route_import import replace_blocks
    from .stage import StageError

    try:
        cfg = PlantingConfig(trees=trees)
    except ValueError as e:
        raise StageError(f"[planting]: {e}") from None
    if not cfg.trees and "planting" not in tomllib.loads(text):
        return text
    block = ""
    if cfg.trees:
        rows = "".join(
            f'  {{ at = [{t.at[0]:.7f}, {t.at[1]:.7f}], kind = "{t.kind}", height = {t.height:.1f}'
            + (f', mesh = "{t.mesh}"' if t.mesh else "")
            + " },\n"
            for t in cfg.trees
        )
        block = f"[planting]  # trees planted by hand (3 · Props; docs/stage-format.md)\ntrees = [\n{rows}]\n\n"
    return replace_blocks(text, {"planting": block})


def _placed(stage, kinds) -> list[tuple]:
    """(x, y (working CRS), its PlantedTree) of those planted by hand of these kinds."""
    from pyproj import Transformer

    trees = [t for t in stage.config.planting.trees if t.kind in kinds]
    if not trees:
        return []
    tr = Transformer.from_crs("EPSG:4326", stage.area.crs, always_xy=True)
    x, y = tr.transform([t.at[0] for t in trees], [t.at[1] for t in trees])
    return list(zip(x, y, trees))


def planted(stage) -> list[dict]:
    """The trees planted by hand as process/scenery.py's: {x, y (working CRS), height, crown_r, kind, planted}."""
    return [
        {"x": round(a, 2), "y": round(b, 2), "height": t.height, "crown_r": round(CROWN[t.kind] * t.height, 2),
         "kind": t.kind, "planted": True, **({"mesh": t.mesh} if t.mesh else {})}
        for a, b, t in _placed(stage, CROWN)
    ]  # fmt: skip


def planted_low(stage) -> list[dict]:
    """The bushes and patches placed by hand (LOW): {x, y (working CRS), size (their `height`), kind}."""
    return [
        {"x": round(a, 2), "y": round(b, 2), "size": t.height, "kind": t.kind, **({"mesh": t.mesh} if t.mesh else {})}
        for a, b, t in _placed(stage, LOW)
    ]
