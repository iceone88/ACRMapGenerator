"""The ground's look in the game: the game's own tiling textures instead of the aerial imagery.

A stage file's [native_ground] (the app's 2 · Terrain, Ground look): off by default. On, 8 · Install builds the stage
with the builder's native ground (builder/config/native-ground.toml, tools/acr-ref/NativeGround.cs; gen-ir-spec.ps1
-NativeGround): each terrain triangle drawn with one of the game's own ground textures by its surface code (the verge),
its slope (dirt on banks, rock on the steepest faces) or the default (grass), several textures of a class mixed in
patches, box-projected UVs every few metres (no stretching on banks and cuttings). The aerial imagery stays what it is
for the rest (the build's ground bake: the menu's top-down view, the app's 3D view); the game's ground no longer
shows it.

With `land_cover` the default class is parted by the land cover map the build puts in the Stage IR (export/land_cover.py,
where a country's map is read): fields, meadows, forest floor, yards, each in its own textures (LAND_COVER).

Only the look changes: heights, triangles and each triangle's surface code (what the car drives on) stay as the
Stage IR has them, so nothing here needs the stage built again (only installed again; a stage built before its land
cover map was there needs a Build for that).

Every texture below is a Texture2D of the game that is not a virtual texture (acr-ref tex-scan: DXT1 sRGB, "VT
False"), so the builder's materials can use it; textures of one choice have about the same mean colour (acr-ref
tex-mean), so their patches do not show as blotches.
"""

from __future__ import annotations

import json
import tomllib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_W = "/Game/Environments/WalesShared/TerrainTextures/"
_MC = "/Game/Environments/MonteCarloShared/TerrainTextures/"
_GR = "/Game/Environments/GreeceShared/TerrainTextures/"
_AL = "/Game/Environments/AlsaceShared/TerrainTextures/"

# class -> choice -> (the game textures, what it looks like); the first choice is the default (the builder's own,
# builder/config/native-ground.toml)
CHOICES: dict[str, dict[str, tuple[tuple[str, ...], str]]] = {
    "grass": {
        "green": ((_W + "T_TallGrass_00_BC", _MC + "T_Uncut_Grass_B"), "Green grass (Wales, Monte Carlo)"),
        "dry": ((_GR + "T_GrassDried_01_BC", _W + "T_LowGrass_00_BC"), "Dry grass (Greece, Wales)"),
        "lush": ((_AL + "T_AlsaceGreenGrass1_C", _AL + "T_AlsaceGreenGrass2_C"), "Lush dark grass (Alsace)"),
        "mossy": ((_W + "T_MossyGround_00_BC",), "Mossy ground (Wales)"),
    },
    "dirt": {
        "soil": (
            (_GR + "T_TrampledSoil_BC", _MC + "T_Stones_On_Soil_B"),
            "Brown soil and stones (Greece, Monte Carlo)",
        ),
        "light": ((_MC + "T_Dirt_Ground_B",), "Light dirt (Monte Carlo)"),
        "mud": ((_AL + "T_DryMudGroundVbigfc2lw_C",), "Dry mud (Alsace)"),
    },
    "rock": {
        "warm": (("/Game/Props/MonteCarloProps/MonBolRockfaces/T_Rock_Surface_rmshykp0_2K_D",), "Warm grey rock"),
        "lichen": (
            ("/Game/Environments/RallyShared/TileableMaterialsTextures/T_LichenedRockVclkdculw_B",),
            "Grey-brown rock with lichen",
        ),
    },
    "verge": {
        "gravel": ((_W + "T_GravelOnSoil_00_BC",), "Gravel on soil (Wales)"),
        "pebbles": ((_GR + "T_PebblesSoilGrit_BC",), "Pebbles and grit (Greece)"),
    },
}
CLASSES: tuple[str, ...] = tuple(CHOICES)

# The app's Regional style: one choice for the four classes, after the regions of the game's own stages. Nothing of it is
# in the stage file, only the classes' keys: a stage with another mix of them has no style ("custom").
STYLES: dict[str, dict[str, str]] = {
    "wales": {"grass": "green", "dirt": "soil", "rock": "warm", "verge": "gravel"},  # every class's default
    "alsace": {"grass": "lush", "dirt": "mud", "rock": "warm", "verge": "gravel"},
    "monte_carlo": {"grass": "green", "dirt": "light", "rock": "warm", "verge": "gravel"},
    "greece": {"grass": "dry", "dirt": "soil", "rock": "warm", "verge": "pebbles"},
    "boreal": {"grass": "green", "dirt": "light", "rock": "lichen", "verge": "gravel"},
}
# the region nearest in looks to a country (ISO 3166-1 alpha-2); any other: wales, the defaults
COUNTRY_STYLE = {
    **dict.fromkeys(("FR", "DE", "BE", "LU", "NL", "CH", "AT", "CZ", "PL", "SI"), "alsace"),
    **dict.fromkeys(("MC", "IT"), "monte_carlo"),
    **dict.fromkeys(("GR", "CY", "ES", "AD", "PT", "HR"), "greece"),
    **dict.fromkeys(("EE", "FI", "SE", "NO", "LV"), "boreal"),
}

# The land cover map's classes (core/land_cover.CLASSES): the game's textures and the metres of one repeat, as the
# builder's config/native-ground.toml has them. Forest is leaves and earth, the needles under conifers their own class.
LAND_COVER: dict[str, tuple[tuple[str, ...], float]] = {
    "soil": ((_GR + "T_TrampledSoil_BC",), 4),
    "straw": ((_AL + "T_AlsaceDriedGrass2_C",), 3),
    "crop": ((_AL + "T_AlsaceGreenGrass1_C",), 3),
    "meadow": ((_W + "T_TallGrass_00_BC", _MC + "T_Uncut_Grass_B"), 3),
    "forest": ((_AL + "T_AlsaceForest1_C",), 3),
    "forest_conifer": ((_MC + "T_Pine_Needles_B",), 3),
    "scrub": ((_AL + "T_AlsaceDriedGrass1_C",), 3),
    "yard": ((_AL + "T_AlsaceGreenGrass2_C",), 3),
    "wetland": ((_W + "T_MossyGround_00_BC",), 4),
}
# where a regional style has others, from the region's own stages
LAND_COVER_STYLES: dict[str, dict[str, tuple[tuple[str, ...], float]]] = {
    "monte_carlo": {"forest": ((_MC + "T_Pine_Needles_B",), 3)},
    "greece": {
        "soil": (("/Game/Environments/GreeceShared/GravelTextures/T_SoilAndGravel_00_BC",), 3),  # pale, stony
        "meadow": ((_GR + "T_GrassDried_01_BC",), 4),
        "forest": ((_GR + "T_PineNeedles_BC",), 2),
        "forest_conifer": ((_GR + "T_PineNeedles_BC",), 2),
    },
    # Estonia and other boreal stages: moss-green ground beneath trees and along scrub/hedges.
    "boreal": {
        "forest": ((_W + "T_MossyGround_00_BC",), 4),
        "forest_conifer": ((_W + "T_MossyGround_00_BC",), 4),
        "scrub": ((_W + "T_MossyGround_00_BC",), 4),
    },
}

TILE_SCALES = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)  # the app's Texture size choices (x the builder's metres per repeat)


class GroundCoverPatch(BaseModel):
    """A manually painted ground-texture polygon in WGS84: meadow grass or mossy forest floor."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["meadow", "wetland"]
    polygon: list[tuple[float, float]] = Field(min_length=3, max_length=256)

    @field_validator("polygon")
    @classmethod
    def _wgs84_polygon(cls, points):
        if len({(round(lon, 8), round(lat, 8)) for lon, lat in points}) < 3:
            raise ValueError("a ground-cover area needs at least three distinct points")
        if any(not (-180 <= lon <= 180 and -90 <= lat <= 90) for lon, lat in points):
            raise ValueError("ground-cover points must be [longitude, latitude] in WGS84")
        return points


class NativeGroundConfig(BaseModel):
    """[native_ground]: the game's own ground textures instead of the aerial imagery (off by default)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    grass: str = "green"  # the default class: open ground (CHOICES["grass"])
    dirt: str = "soil"  # banks at least dirt_slope_deg steep
    rock: str = "warm"  # faces at least rock_slope_deg steep
    verge: str = "gravel"  # the strip beside the road the generator makes (code DB0+)
    land_cover: bool = False  # open ground by the stage's land cover map, where it has one (LAND_COVER)
    tile_scale: float = Field(1.0, ge=0.25, le=4.0)  # every texture's repeat times this (bigger: larger texture)
    dirt_slope_deg: float = Field(35.0, ge=10.0, le=89.0)
    rock_slope_deg: float = Field(55.0, ge=10.0, le=89.0)
    patch_m: float = Field(20.0, ge=5.0, le=200.0)  # a class's textures mixed in patches about this wide
    seed: int = Field(1, ge=0, le=999_999)  # which texture goes where
    mixed: bool = True  # the textures run into each other (the builder's ground_blend); off: hard lines, cheaper
    cover_patches: list[GroundCoverPatch] = Field(default_factory=list, max_length=500)

    @field_validator(*CLASSES)
    @classmethod
    def _choice(cls, v: str, info) -> str:
        if v not in CHOICES[info.field_name]:
            raise ValueError(f"{info.field_name} {v!r}: one of {', '.join(CHOICES[info.field_name])}")
        return v

    @model_validator(mode="after")
    def _slopes(self) -> NativeGroundConfig:
        if self.rock_slope_deg <= self.dirt_slope_deg:
            raise ValueError(
                f"rock_slope_deg ({self.rock_slope_deg:g}) must be steeper than dirt_slope_deg ({self.dirt_slope_deg:g})"
            )
        return self


DEFAULTS = NativeGroundConfig().model_dump()


# --- the stage file ---


def read(text: str) -> dict:
    """A stage file's [native_ground], every key filled with its default."""
    from .core.stage import StageError

    try:
        return NativeGroundConfig(**(tomllib.loads(text).get("native_ground") or {})).model_dump()
    except ValueError as e:
        raise StageError(f"[native_ground]: {e}") from None


def block(cfg: dict) -> str:
    """The [native_ground] table's text: enabled and the keys that are not their default. It stays once it is there, off
    with every default too: a stage without it was never set up, and gets its country's style when turned on."""
    keys = {k: v for k, v in cfg.items() if k != "cover_patches" and (k == "enabled" or v != DEFAULTS[k])}

    def lit(v) -> str:
        return ("true" if v else "false") if isinstance(v, bool) else json.dumps(v) if isinstance(v, str) else repr(v)

    head = (
        "[native_ground]  # the ground in the game's own textures, not the aerial imagery: 2 · Terrain's Ground look;"
        " Install (8) uses it (docs/stage-format.md)\n"
    )
    body = "".join(f"{k} = {lit(v)}\n" for k, v in keys.items())
    patches = cfg.get("cover_patches") or []
    if patches:
        body += "cover_patches = [\n"
        for patch in patches:
            points = ", ".join(f"[{lon:.7f}, {lat:.7f}]" for lon, lat in patch["polygon"])
            body += f"  {{ kind = {json.dumps(patch['kind'])}, polygon = [{points}] }},\n"
        body += "]\n"
    return head + body + "\n"


def set_text(text: str, change: dict) -> str:
    """Stage-file text with some [native_ground] keys set (None: back to its default), checked as the build checks them."""
    from .core.stage import StageError
    from .process.route_import import replace_blocks

    bad = set(change) - set(DEFAULTS)
    if bad:
        raise StageError(f"[native_ground]: {', '.join(sorted(bad))} not one of {', '.join(DEFAULTS)}")
    cur = read(text)
    for k, v in change.items():
        cur[k] = DEFAULTS[k] if v is None else v
    if cur.get("cover_patches"):
        cur["enabled"] = True
        cur["land_cover"] = True
    try:
        cfg = NativeGroundConfig(**cur).model_dump()
    except ValueError as e:
        raise StageError(f"[native_ground]: {e}") from None
    if cfg == DEFAULTS and "native_ground" not in tomllib.loads(text):
        return text
    return replace_blocks(text, {"native_ground": block(cfg)})


def style_of(cfg: dict) -> str:
    """The regional style a [native_ground]'s textures make, "custom" for any other mix."""
    return next((s for s, by in STYLES.items() if all(cfg[c] == by[c] for c in CLASSES)), "custom")


def nearest_style(cfg: dict) -> str:
    """The regional style most of a [native_ground]'s textures are of (the first of those level): a mix of one's own
    keeps its region's land cover."""
    return max(STYLES, key=lambda s: sum(cfg[c] == STYLES[s][c] for c in CLASSES))


def land_cover_textures(style: str) -> dict[str, tuple[tuple[str, ...], float]]:
    """A regional style's textures and metres per repeat, per class of the land cover map."""
    return LAND_COVER | LAND_COVER_STYLES.get(style, {})


def style_for(country: str | None) -> str:
    """The regional style a stage in a country starts with."""
    return COUNTRY_STYLE.get(country or "", "wales")


def _loaded(stage_id: str):
    """The stage (core.stage.Stage), read once for all the Ground look asks of it; None when it does not load."""
    from .core.stage import StageError, load_stage

    try:
        return load_stage(stage_id)
    except (FileNotFoundError, StageError):
        return None


def _country(st) -> str | None:
    """The stage's country (st: its core.stage.Stage; None when it does not load)."""
    return st.config.location.country if st is not None else None


def land_cover_map(st) -> str:
    """Where a stage's land cover map stands (st: its core.stage.Stage): "none" (no source serves the stage), "build"
    (one does, but its Stage IR holds no map yet: Fetch and Build) or "ready"."""
    from .builds.view_cache import ir_paths
    from .core import registry

    try:
        registry.select("landuse", st.area)
    except LookupError:
        return "none"
    ir = next((p.parent for p in ir_paths(st) if p.is_file()), None)  # the one Install takes
    return "ready" if ir and (ir / "render" / "land_cover" / "manifest.json").is_file() else "build"


SLIDERS = ("dirt_slope_deg", "rock_slope_deg", "patch_m")  # the app's sliders: their range is the model's


def _bounds(key: str) -> list[float]:
    """[least, most] a [native_ground] key takes (its Field's ge/le)."""
    meta = NativeGroundConfig.model_fields[key].metadata
    return [next(m.ge for m in meta if hasattr(m, "ge")), next(m.le for m in meta if hasattr(m, "le"))]


def settings(stage_id: str) -> dict:
    """The Terrain step's Ground look: the stage's [native_ground] (`config`, every key), the choices per class
    (`choices`: {class: {choice: text}}), the texture sizes (`tile_scales`), the sliders' ranges (`ranges`: {key:
    [least, most]}, the stage file's own), the regional styles (`styles`: names; `style`: the one the stage's textures
    make, or "custom"; `style_here`: its country's); `land_cover_map`: whether `land_cover` has a map to go by
    (land_cover_map); `file`: it has a stage file (without one nothing can be set yet)."""
    from .core.stage import stage_exists, terrain_text

    has = stage_exists(stage_id)
    config = read(terrain_text(stage_id)) if has else dict(DEFAULTS)
    st = _loaded(stage_id) if has else None  # once: its country and its land cover map
    return {
        "config": config,
        "defaults": dict(DEFAULTS),
        "choices": {c: {k: text for k, (_, text) in by.items()} for c, by in CHOICES.items()},
        "tile_scales": list(TILE_SCALES),
        "ranges": {k: _bounds(k) for k in SLIDERS},
        "styles": list(STYLES),
        "style": style_of(config),
        "style_here": style_for(_country(st)),
        "land_cover_map": land_cover_map(st) if st is not None else "none",
        "file": has,
    }


def set_settings(stage_id: str, change: dict) -> dict:
    """Set some of a stage's [native_ground] keys into its Terrain draft (the stage file on Save, like the step's
    other choices); its settings() after. `style` sets the four classes' textures to a regional style's. Turned on for
    the first time (no [native_ground] yet), a stage gets its country's, and its land cover map; one set up before
    stays without the map until it is ticked. A stage without a stage file is refused: Fetch
    writes it first."""
    from .core.stage import StageError, edit_terrain, stage_exists, terrain_text

    if not stage_exists(stage_id):
        raise StageError("no stage file yet: fetch the stage first (1 · Route), then choose its ground")
    change = dict(change)
    style = change.pop("style", None)
    first = change.get("enabled") is True and "native_ground" not in tomllib.loads(terrain_text(stage_id))
    if first and style is None and change == {"enabled": True}:
        style = style_for(_country(_loaded(stage_id)))
    if style is not None:
        if style not in STYLES:
            raise StageError(f"regional style {style!r}: one of {', '.join(STYLES)}")
        change = STYLES[style] | change
    if first:
        change.setdefault("land_cover", True)
    edit_terrain(stage_id, lambda text: set_text(text, change))
    return settings(stage_id)


# --- the builder ---


def builder_value(cfg: NativeGroundConfig | dict | None) -> str | None:
    """gen-ir-spec.ps1's -NativeGround for a stage's [native_ground] ("key=value;...", the keys of the builder's
    config/native-ground.toml), or None when it is off (the builder's ground bake, as before). The land
    cover's keys are in it only while that is on."""
    if cfg is None:
        return None
    c = cfg if isinstance(cfg, NativeGroundConfig) else NativeGroundConfig(**cfg)
    if not c.enabled:
        return None
    parts = [
        f"seed={c.seed}",
        f"tile_scale={c.tile_scale:g}",
        f"patch_m={c.patch_m:g}",
        f"slope_dirt_deg={c.dirt_slope_deg:g}",
        f"slope_rock_deg={c.rock_slope_deg:g}",
    ]
    parts += [f"class_{k}=" + "|".join(CHOICES[k][getattr(c, k)][0]) for k in CLASSES]
    if not c.mixed:
        parts.append("ground_blend=0")
    if c.land_cover or c.cover_patches:
        parts.append("land_cover=1")
        for k, (textures, tile) in land_cover_textures(nearest_style(c.model_dump())).items():
            parts.append(f"class_{k}=" + "|".join(textures))
            if tile != LAND_COVER[k][1]:
                parts.append(f"tile_{k}_m={tile:g}")
    return ";".join(parts)


def stage_value(st) -> str | None:
    """builder_value of a stage's stage file ([native_ground]; st: its core.stage.Stage); None when it is off."""
    return builder_value(st.config.native_ground)


def spec_entry(value: str | None) -> dict | None:
    """The spec's NativeGround that gen-ir-spec.ps1 writes for a -NativeGround value (native-ground-lib.ps1
    ConvertTo-NativeGroundSpec): {"Enabled": True, key: number, string or list}; None for none."""
    if not value:
        return None
    out: dict = {"Enabled": True}
    if value in ("on", "1", "true"):
        return out
    for pair in value.split(";"):
        if not pair:
            continue
        key, _, raw = pair.partition("=")
        items = []
        for x in raw.split("|"):
            x = x.strip()
            if not x:
                continue
            try:
                items.append(float(x))
            except ValueError:
                items.append(x)
        out[key.strip()] = items if key.startswith(("class_", "codes_")) or len(items) > 1 else items[0]
    return out


def spec_matches(spec: dict, value: str | None) -> bool:
    """Whether a built spec's NativeGround is the one a stage's -NativeGround value makes (8 · Install: the ground's
    look changed since the stage was installed)."""
    have = spec.get("NativeGround") or None
    if have is not None and not have.get("Enabled"):
        have = None
    want = spec_entry(value)
    if have is None or want is None:
        return have is None and want is None

    def norm(d: dict) -> dict:
        return {
            k: (
                [float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else x for x in v]
                if isinstance(v, list)
                else float(v)
                if isinstance(v, (int, float)) and not isinstance(v, bool)
                else v
            )
            for k, v in d.items()
        }

    return norm(have) == norm(want)
