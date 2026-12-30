"""A stage file's [planting]: the trees and shrubs planted by hand on the app's map (3 · Props, Trees and shrubs).

They are built as they are, where the app's map shows them: with [scenery] off too (a country without a LiDAR point
cloud), at any distance from the road and beside a building. export/scenery.py draws them with the stage's palette, as
the trees found in the point cloud; a shrub is the game's boxthorn in every country (#604).
"""

from __future__ import annotations

import json
import tomllib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_TREES = 10000
HEIGHTS = {
    "conifer": (2.0, 40.0),
    "broadleaf": (2.0, 40.0),
    "shrub": (0.5, 3.0),
}  # m; rally_kinds.js TREES has them too
# a crown's radius per m of height: what an ordinary one has (the mesh is picked by both)
CROWN = {"conifer": 0.2, "broadleaf": 0.35, "shrub": 0.55}


class PlantedTree(BaseModel):
    """One tree or shrub: its place (lon, lat), kind and height."""

    model_config = ConfigDict(extra="forbid")

    at: tuple[float, float]
    kind: Literal["conifer", "broadleaf", "shrub"]
    height: float

    @field_validator("at")
    @classmethod
    def _lonlat(cls, v):
        if not (-180 <= v[0] <= 180 and -90 <= v[1] <= 90):
            raise ValueError(f"{v[0]}, {v[1]} is not a lon, lat")
        return v

    @model_validator(mode="after")
    def _high(self):
        low, high = HEIGHTS[self.kind]
        if not low <= self.height <= high:
            raise ValueError(f"height {self.height}: a {self.kind} is {low:g} to {high:g} m high")
        return self


class PlantingConfig(BaseModel):
    """[planting]: the trees and shrubs planted by hand; none unless the app (or the file's author) puts them."""

    model_config = ConfigDict(extra="forbid")

    trees: list[PlantedTree] = Field(default_factory=list, max_length=MAX_TREES)


def clean(trees) -> list[dict]:
    """Trees as the map sends them, only the stage file's keys."""
    return [{k: t[k] for k in ("at", "kind", "height") if k in t} for t in json.loads(json.dumps(trees or []))]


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
            f'  {{ at = [{t.at[0]:.7f}, {t.at[1]:.7f}], kind = "{t.kind}", height = {t.height:.1f} }},\n'
            for t in cfg.trees
        )
        block = (
            f"[planting]  # trees and shrubs planted by hand (3 · Props; docs/stage-format.md)\ntrees = [\n{rows}]\n\n"
        )
    return replace_blocks(text, {"planting": block})


def planted(stage) -> list[dict]:
    """The trees and shrubs planted by hand as process/scenery.py's: {x, y (working CRS), height, crown_r, kind, planted}."""
    from pyproj import Transformer

    trees = stage.config.planting.trees
    if not trees:
        return []
    tr = Transformer.from_crs("EPSG:4326", stage.area.crs, always_xy=True)
    x, y = tr.transform([t.at[0] for t in trees], [t.at[1] for t in trees])
    return [
        {"x": round(a, 2), "y": round(b, 2), "height": t.height, "crown_r": round(CROWN[t.kind] * t.height, 2),
         "kind": t.kind, "planted": True}
        for a, b, t in zip(x, y, trees)
    ]  # fmt: skip
