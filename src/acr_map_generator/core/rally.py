"""A stage file's [rally]: what a rally day puts along the stage (the app's 3 · Props, Rally day).

Control signs (start, flying finish, STOP and their warnings), radio and medical points, red and white tape, no-public
signs, barriers, the ambulance, spectators; and, by hand only, chicane bales with chevrons, cones, wrapped and straw bales and lines
of crowd barriers, anywhere on the map. export/rally.py places them by its rules (the ones of the FIA and RFEDA safety guides the game has the pieces
for) and makes the Stage IR's objects of them.

`objects`: where they go, as placed by the rules once and edited since (the app writes them on the first change made by
hand); the build uses them as they are. Without `objects` there are none: the rules place nothing until asked to.
"""

from __future__ import annotations

import tomllib
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

# The measured game house catalog validates exact mesh names selected in the Props editor.
from ..export.game_assets import HOUSES as GAME_HOUSES

# the kinds by group: what the app lists, places by the rules and clears together
Kind = Literal[
    "start", "time_control", "zone_end", "finish_warning", "finish", "stop_3", "stop_2", "stop_1", "stop", "canopy_tent",
    "radio_warning", "radio_point", "medical_warning", "medical_point",
    "tape", "crowd_barrier",
    "no_public",
    "junction_arrow", "distance_sign", "jump_measure", "corner_cut",
    "plastic_barrier", "hay_bale", "hay_bale_standing", "straw_bale", "straw_bale_standing",
    "ambulance", "intervention_car", "service_car",
    "parked_car", "crew_van", "recovery_tractor",
    "bale_left", "bale_right", "chevron_left", "chevron_right", "cone",
    "spectator",
    "house", "arch", "boulder", "fallen_branch",
]  # fmt: skip
GROUPS: dict[str, tuple[str, ...]] = {
    # the control signs, and the canopy tent near the STOP that comes with them
    "signs": (
        "start",
        "time_control",
        "zone_end",
        "finish_warning",
        "finish",
        "stop_3",
        "stop_2",
        "stop_1",
        "stop",
        "canopy_tent",
    ),  # fmt: skip
    "points": ("radio_warning", "radio_point", "medical_warning", "medical_point"),
    "tape": ("tape",),
    "crowd_barriers": ("crowd_barrier",),
    "no_public": ("no_public",),
    "course": ("junction_arrow", "distance_sign", "jump_measure", "corner_cut"),
    "barriers": ("plastic_barrier",),
    "vehicles": ("ambulance", "intervention_car", "service_car"),
    "parked": ("parked_car", "crew_van", "recovery_tractor"),
    "chicane": (
        "bale_left",
        "bale_right",
        "chevron_left",
        "chevron_right",
        "cone",
        "hay_bale",
        "hay_bale_standing",
        "straw_bale",
        "straw_bale_standing",
    ),
    "public": ("spectator",),
    "scenery": ("house", "arch", "boulder", "fallen_branch"),  # by hand only
}
# with variants ([[variants]]), the groups each drive has of its own: the full stage's in `objects`, a variant's in its
# [[variants]] rally, placed in 3 · Props with that drive chosen and seen only when it is driven. The other groups
# (the tape, the barriers, the parked vehicles, the spectators) stand once, in `objects`, for every drive. No rule
# places a chicane: a variant's are the full stage's copied to it (3 · Props, Copy), turned round for a reversed one
DRIVE_GROUPS = ("signs", "points", "vehicles", "course", "chicane")
DRIVE_KINDS: tuple[str, ...] = tuple(k for g in DRIVE_GROUPS for k in GROUPS[g])
BY_HAND = ("chicane", "crowd_barriers", "parked", "scenery")  # groups with no rule
HAND_KINDS = (
    "jump_measure",
    "corner_cut",
    "service_car",
)  # kinds with no rule in a group that has them: placing it keeps these
# the kinds there are several of: kind -> model (a board's number, an arrow's way) -> the colours the game has it in. Without a model or a
# color: the first; an ambulance without a model: LIVERY's
MODELS: dict[str, dict[str, tuple[str, ...]]] = {
    "parked_car": {
        "hatchback": ("white", "black", "blue", "red"),
        "sedan": ("white", "gray", "black", "blue", "beige"),
        "estate": ("white", "gray", "black", "blue", "red"),
        "mpv": ("white", "black", "blue", "beige", "red"),
        "suv": ("white", "gray", "blue", "red", "beige", "brown", "yellow"),
        "motorhome": ("white", "beige", "gray", "blue"),
    },
    "crew_van": {v: ("white", "gray", "black", "blue", "red") for v in ("cargo", "passenger")},
    "ambulance": {  # its livery, painted one way
        v: () for v in ("france", "monte_carlo", "greece", "spain", "wales", "finland", "sweden", "japan")
    },
    "recovery_tractor": {"tractor": ("green", "red", "blue")},
    "junction_arrow": {v: ("orange", "yellow") for v in ("left", "right", "straight")},  # as the drivers see it
    "distance_sign": {v: ("white", "yellow") for v in ("50", "100", "150", "200")},
    "jump_measure": {v: ("white",) for v in ("5", "10", "15", "20", "25", "30", "40", "50", "60")},
    # the game's houses (export/rally_objects.py HOUSE_MODELS), in their own colours
    "house": {
        v: ()
        for v in (
            "se_house",
            "se_house_large",
            "se_cottage",
            "se_cabin",
            "se_barn",
            "se_barn_long",
            "se_garage",
            "se_shed",
            "fr_house",
            "fr_cabin",
            "mc_house",
            "mc_farm",
            "mc_cabin",
            "it_cabin",
            "gr_shed",
            "wales_stable",
        )
    },  # fmt: skip
    # the gantry over the road, in one of the game's looks; its width follows the road's
    "arch": {v: () for v in ("acr", "sweden", "sweden_crest", "wales", "alsace", "monte_carlo", "greece")},
    "boulder": {v: () for v in ("1m", "2m", "3m")},  # across
    "fallen_branch": {v: () for v in ("2m", "3m")},  # long
}
# Add measured, build-safe game house meshes without replacing the legacy aliases used by old stages.
MODELS["house"].update(
    {name: () for name, mesh in GAME_HOUSES.items() if mesh.tris <= 10000 and not name.startswith("SpaSav")}
)
# the countries whose ambulance the game has, and the nearest in looks for others
OWN_LIVERY = {
    "FR": "france", "MC": "monte_carlo", "GR": "greece", "ES": "spain", "GB": "wales", "FI": "finland", "SE": "sweden",
    "JP": "japan",
}  # fmt: skip
LIVERY = OWN_LIVERY | {
    "IE": "wales", "NO": "sweden", "DK": "sweden", "EE": "finland", "LV": "finland", "CY": "greece", "PT": "spain",
    "AD": "spain", "BE": "france", "LU": "france", "CH": "france", "IT": "monte_carlo",
}  # fmt: skip
TAPE_COLORS = ("red", "green")  # a tape's, all over
LINES = ("tape", "crowd_barrier")  # the kinds with a line, the others have a place
KINDS: tuple[str, ...] = get_args(Kind)
MAX_OBJECTS = 5000  # in one stage file
MAX_SPECTATORS = 1000


def livery_of(country: str | None) -> str:
    """The ambulance's livery in a country (ISO 3166-1 alpha-2) where the stage file picks none."""
    return LIVERY.get(country or "", "spain")


GROUPED = ("spectator", "tape")  # what a group has (gui/web/rally_groups.js)


class RallyObject(BaseModel):
    """One object: a point (`at`, lon lat) facing `heading` (degrees clockwise from north: the side a sign is read
    from, a vehicle's nose, a person's face), or, of LINES, one along `line` (lon, lat points): a tape, its poles put where needed, or crowd barriers end to end."""

    model_config = ConfigDict(extra="forbid")

    kind: Kind
    at: tuple[float, float] | None = None
    heading: float = Field(default=0.0, ge=0.0, lt=360.0)
    line: list[tuple[float, float]] | None = None
    color: str | None = None  # a tape all of this (None: red and white); one of MODELS painted so
    model: str | None = None  # of MODELS
    # spectators and their tape with the same number: moved, turned and removed together on the map. Not for the build
    group: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _where(self) -> RallyObject:
        if self.kind in LINES:
            if self.at is not None or self.line is None or not 2 <= len(self.line) <= 500:
                raise ValueError(f"{self.kind} has a line of 2 to 500 points, and no at")
        elif self.at is None or self.line is not None:
            raise ValueError(f"{self.kind} has an at (lon, lat), and no line")
        if self.group is not None and self.kind not in GROUPED:
            raise ValueError(f"{self.kind} in a group: only {', '.join(GROUPED)}")
        models = MODELS.get(self.kind, {})
        if self.model is not None and self.model not in models:
            raise ValueError(f"{self.kind} model {self.model!r}: {', '.join(models) or 'it has none'}")
        colors = TAPE_COLORS if self.kind == "tape" else models[self.model or next(iter(models))] if models else ()
        if self.color is not None and self.color not in colors:
            raise ValueError(f"{self.kind} color {self.color!r}: {', '.join(colors) or 'it has none'}")
        for lon, lat in self.line or [self.at]:
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                raise ValueError(f"{self.kind}: {lon}, {lat} is not a lon, lat")
        return self


class RallyConfig(BaseModel):
    """[rally]: the rally day along the stage (on by default; nothing on it until it is placed)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    radio_every_m: float = Field(default=2000.0, ge=500.0, le=10000.0)  # a radio point this often (RFEDA: 2 km)
    max_spectators: int = Field(default=150, ge=0, le=MAX_SPECTATORS)  # at most this many, in groups; 0: none
    seed: int = Field(default=1, ge=0, le=999_999)  # where the groups of spectators go: another seed, other places
    # prototype: the game's own marshals at the start and the stop zone (Hafren South's, moved to this road by the
    # builder: gen-ir-spec.ps1 -Marshals). Set at the install, not in the Stage IR: a change installs again, no build
    marshals: bool = False
    # Use the game's animated and audible crowd instead of still spectator meshes.
    living_crowd: bool = True
    objects: list[RallyObject] | None = Field(default=None, max_length=MAX_OBJECTS)


DEFAULTS = RallyConfig().model_dump()
SETTINGS = ("enabled", "radio_every_m", "max_spectators", "seed", "marshals", "living_crowd")  # the keys the app sets
INSTALL_ONLY = ("marshals", "living_crowd")  # read by Install, not the build: not in its fingerprint


def marshals_on(cfg: RallyConfig) -> bool:
    """Whether the stage gets the game's marshals at the start and the stop zone: asked for, with the rally day on."""
    return cfg.enabled and cfg.marshals


def living_crowd_on(cfg: RallyConfig) -> bool:
    """Whether placed spectators use the game's living crowd at install, with the rally day on."""
    return cfg.enabled and cfg.living_crowd and any(o.kind == "spectator" for o in cfg.objects or [])


def read(text: str) -> RallyConfig:
    """A stage file's [rally], every key filled with its default."""
    from .stage import StageError

    try:
        return RallyConfig(**(tomllib.loads(text).get("rally") or {}))
    except ValueError as e:
        raise StageError(f"[rally]: {e}") from None


def line(o: dict) -> str:
    """One object as the stage file writes it, an inline table on a line of its own in an array ([rally] objects,
    [[variants]] rally)."""

    def p(q) -> str:
        return f"[{q[0]:.7f}, {q[1]:.7f}]"

    color = "".join(f', {k} = "{o[k]}"' for k in ("model", "color") if o.get(k))
    color += f", group = {o['group']}" if o.get("group") else ""
    if o["kind"] in LINES:
        return f'  {{ kind = "{o["kind"]}", line = [{", ".join(p(q) for q in o["line"])}]{color} }},\n'
    return f'  {{ kind = "{o["kind"]}", at = {p(o["at"])}, heading = {round(o["heading"], 1) % 360:.1f}{color} }},\n'


def block(cfg: RallyConfig) -> str:
    """The [rally] table's text: the keys that are not their default ("" when every one is: the table goes)."""
    keys = {k: getattr(cfg, k) for k in SETTINGS if getattr(cfg, k) != DEFAULTS[k]}
    if not keys and cfg.objects is None:
        return ""
    out = "[rally]  # the rally day: signs, tape, spectators (3 · Props; docs/stage-format.md)\n"
    out += "".join(f"{k} = {str(v).lower() if isinstance(v, bool) else repr(v)}\n" for k, v in keys.items())
    if cfg.objects is not None:
        out += "# where they go: placed by the rules, then edited on the map; the build uses them as they are\n"
        objs = [o.model_dump() for o in cfg.objects]
        out += "objects = [\n" + "".join(map(line, objs)) + "]\n" if objs else "objects = []\n"
    return out + "\n"


def set_text(text: str, change: dict) -> str:
    """Stage-file text with some [rally] keys set (a setting given as None: back to its default; objects None:
    nothing placed), checked as the build checks them."""
    from ..process.route_import import replace_blocks
    from .stage import StageError

    bad = set(change) - set(DEFAULTS)
    if bad:
        raise StageError(f"[rally]: {', '.join(sorted(bad))} not one of {', '.join(DEFAULTS)}")
    cur = read(text).model_dump()
    for k, v in change.items():
        cur[k] = DEFAULTS[k] if v is None else v
    try:
        new = block(RallyConfig(**cur))
    except ValueError as e:
        raise StageError(f"[rally]: {e}") from None
    if not new and "rally" not in tomllib.loads(text):
        return text
    return replace_blocks(text, {"rally": new})
