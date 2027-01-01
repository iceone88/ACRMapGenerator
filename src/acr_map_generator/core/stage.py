"""Stage definitions: <project>/<stage>/<stage>.toml, schema "acrmg/stage" version 1 (docs/stage-format.md).

A project is one location, a folder named after its id (core/paths.py says where projects are):

    la_fauge/
      la_fauge.acrmg          the project file: the menu location ([location]: id, name, country), [author],
                              app_version (the app that saved it last)
      .manifest.json          records the app keeps for the whole project
      _cache/                 what the stages share and the app can make again (project_cache):
        lidar/                  the point cloud files the stages downloaded, and near/ (the points kept by the road)
        draw/                   OSM roads fetched for drawing lines (Route)
        terrain/                terrain files the user downloaded (Spain, sources/cnig.py; its point cloud is in lidar/)
      ss2/                    a stage: stage id "<location>_<stage folder>", la_fauge_ss2
        ss2.toml              the stage file; files that belong to it start with its name (ss2.pacenotes.json)
        ss2.route.geojson     its route as drawn and refined in the app: line, marks, side roads (core/route_store.py)
        build/                what the build fetches and computes (manifest.json, terrain/, imagery/, ...)
        stage_ir/<IR id>/     the Stage IR, for the builder
 A stage is a route (its line, in its route file: from where the road begins to where it ends; the build uses it as
the road's centre line),
timing points and surface changes on it, and export settings. The names follow ACR's tables (location, stage, three
sectors, stop zone; surfaces named as ACR's physical materials). Start a new one with `acr-map-generator new <id>`
(copies locations/_template.toml) and check it with `acr-map-generator validate <id>`. The models below are the single
source of truth for the format; the same models can back a web API later.

A stage's fetch area (core.area.Area) is the envelope of the line the data was fetched around plus a margin. That
line is the stage's line when it was last fetched for, kept while the line stays within REACH_M of it (so refining the
line fetches nothing again), else the line as it is now (Stage.reach).
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import pickle
import re
import threading
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from pyproj import Transformer

from ..native_terrain_texturing import NativeGroundConfig
from . import paths
from .area import Area
from .curve import arc_length
from .files import read_line
from .planting import PlantingConfig
from .rally import DRIVE_KINDS, MAX_OBJECTS, RallyConfig, RallyObject
from .replay import ReplayConfig
from .surfaces import (  # noqa: F401  ROAD_AUTO: re-exported (the app reads it from here)
    CATEGORIES,
    LOOK_SURFACES,
    ROAD_AUTO,
    ROAD_LOOKS,
    SURFACE_NAMES,
    SURFACES,
    looks_for,
)

PROJECTS_DIR = paths.projects_dir()  # where projects are made (core/paths.py); remembered ones may be elsewhere
TEMPLATE = paths.INSTALL_DIR / "locations" / "_template.toml"
PROJECT_SUFFIX = ".acrmg"  # the project file: <location>.acrmg
BUILD_DIR = "build"  # in a stage folder: what the build fetches and computes
IR_DIR = "stage_ir"  # in a stage folder: the Stage IRs
SCHEMA, VERSION = "acrmg/stage", 1
OLD_SCHEMA = "acr-map-generator/stage"  # deprecated format (until 2026-11)
STAGE_ID = re.compile(r"^[a-z0-9][a-z0-9_]*$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Road surfaces, named as ACR's physical materials (PM_Surface<name>); the table is core/surfaces.py
Surface = Literal[SURFACE_NAMES]
# ACR's menu surface categories (DT_TracksLocations SurfaceTypesData)
Category = Literal["Gravel", "Tarmac", "Snow"]
CATEGORY = {name: s.category for name, s in SURFACES.items()}


class Point(_Strict):
    """A point on the route (WGS84), placed on the road centreline at build time (core/placement.py)."""

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    note: str = ""


def _check_look(surface: str, look: str | None) -> None:
    """A stretch's look must be one its surface takes (core/surfaces.py looks_for)."""
    if look is not None and look not in looks_for(surface):
        mine = looks_for(surface)
        raise ValueError(
            f"look {look!r} for {surface}: "
            + (f"one of {', '.join(mine)}" if mine else "it takes none (not a road surface)")
        )


class SurfaceChange(Point):
    """The road surface from this point on, until the next change, and how it looks (None: its kind's own)."""

    surface: Surface
    look: str | None = None  # core/surfaces.py ROAD_LOOKS, one of its surface's kind

    @model_validator(mode="after")
    def _look_fits(self) -> SurfaceChange:
        _check_look(self.surface, self.look)
        return self


class Link(_Strict):
    """A reference page about the real stage (organiser, results, a map). Shown with the stage, never fetched."""

    title: str
    url: str = Field(pattern=r"^https?://\S+$")


class LocationInfo(_Strict):
    """The menu location the stage is listed under (ACR DT_TracksLocations)."""

    id: str = Field(pattern=r"^[a-z0-9_]+$")  # row id; its project folder holds its logo and tile
    name: str  # menu name, e.g. "Lozère"
    country: str = Field(pattern=r"^[A-Z]{2}$")  # ISO 3166-1 alpha-2
    surface: Category | None = None  # menu category; default: the longer of Gravel / Tarmac along the route
    weather: str = "auto"  # the game region whose weather the stages draw from (weather.py); auto: by the climate
    logo_style: str = "charcoal-gold"  # the generated menu logo's style (logo_style.py)
    # an own logo.png (logo_style.py): put in the plate, with its ACRMG band, its size (1: covering the plate) and centre
    # moved by a share of the plate's inside, over a colour (None: the style's plate colour)
    logo_frame: bool = True
    logo_tag: bool = True
    logo_zoom: float = Field(default=1.0, ge=0.1, le=8.0)
    logo_x: float = 0.0
    logo_y: float = 0.0
    logo_rotate: float = Field(default=0.0, ge=-180.0, le=180.0)  # degrees, clockwise
    logo_text: bool = False  # "RALLY" and the location's name written over it, as on the generated logo
    logo_text_colour: Literal["white", "black"] = "white"
    logo_text_y: float = Field(default=0.0, ge=-150.0, le=150.0)  # the text moved down, pixels of the 800x352 plate
    logo_background: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    logo_own: bool = True  # an own logo.png used; false: a style picked over it, the image kept
    logo_frame_style: str | None = None  # the frame the own logo is put in (default: logo_style)
    plate_border: bool = True  # the door's rally plate banner with its border in the style's rim colour (logo_style.py)
    # an own plate.png as the door's wide banner (logo_style.py PARTS): as the own logo's keys, and the style of its frame
    plate_tag: bool = True
    plate_style: str | None = None
    plate_zoom: float = Field(default=1.0, ge=0.1, le=8.0)
    plate_x: float = 0.0
    plate_y: float = 0.0
    plate_rotate: float = Field(default=0.0, ge=-180.0, le=180.0)
    plate_text: bool = False
    plate_text_colour: Literal["white", "black"] = "white"
    plate_text_y: float = Field(default=0.0, ge=-150.0, le=150.0)
    plate_background: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    # an own tile.png, the main menu's portrait card (menu_pictures.py): its crop made smaller by tile_zoom and centred on
    # tile_x, tile_y (shares of the image's width and height)
    tile_zoom: float = Field(default=1.0, ge=1.0, le=8.0)
    tile_x: float = Field(default=0.5, ge=0.0, le=1.0)
    tile_y: float = Field(default=0.5, ge=0.0, le=1.0)


class StageInfo(_Strict):
    """The stage (ACR DT_Tracks / DT_TracksVariants)."""

    name: str  # menu name: places only, no event trademarks
    title: str = ""  # internal name, may mention the event


class Event(_Strict):
    """The real event the stage was run in (optional)."""

    name: str = ""
    year: int | None = Field(default=None, ge=1900, le=2100)
    code: str = ""  # stage code, e.g. "SS1"
    date: _dt.date | None = None


class Source(_Strict):
    """Where the route came from. Written by import-route."""

    file: str = ""  # file name only, never a local path
    line: str = ""
    imported: _dt.date | None = None
    note: str = ""
    author: str = ""  # who made the route file: a name or nickname (its KML author)
    author_email: str = ""  # optional
    author_url: str = ""  # optional: a website, a GitHub page, ...


class RouteConfig(_Strict):
    roads: list[str] = []  # road refs the route follows (OSM `ref`), preferred by the router
    length_km: float | None = Field(default=None, gt=0)  # published timed length (start to finish), checked
    surface: Surface  # surface at the line start
    look: str | None = None  # its look (core/surfaces.py ROAD_LOOKS), None: its kind's own
    surfaces: list[SurfaceChange] = []  # surface changes along the route, "from here on"
    # road edges from the aerial imagery where it shows (off: the terrain's only, where the imagery does not help)
    edges_from_imagery: bool = True

    @model_validator(mode="after")
    def _look_fits(self) -> RouteConfig:
        _check_look(self.surface, self.look)
        return self


def _two_splits(v: list) -> list:
    if len(v) == 1:
        raise ValueError("give no splits, or two or more, not one (the build cannot make a stage of two sectors yet)")
    return v


class Timing(_Strict):
    """Timing points (ACR RaceSector0..N and the stop zone). Missing ones default as in docs/stage-format.md."""

    start: Point | None = None  # start line; the road before it is the run-up
    splits: list[Point] = []  # none (1/3 and 2/3 of the stage), or two or more (one sector more than splits)
    finish: Point | None = None  # flying finish
    stop: Point | None = None  # stop control: the stop zone

    _two_splits = field_validator("splits")(_two_splits)


class PacenoteEdit(_Strict):
    """A change to the co-driver's call of the corner at a point (the app's Pacenotes step): its grade, its direction, don't
    cut, or no call at all. The point ([lon, lat], on the corner) finds the corner again after a new build."""

    at: tuple[float, float]
    severity: str | None = None  # a grade of core/pacenote_words.GRADES ("1".."6", "kink", "hairpin", "kinks", ...)
    direction: Literal["left", "right"] | None = None
    cut: Literal["dont_cut", "cut", "small_cut", "big_cut", "cut_in"] | None = None
    plus_minus: Literal["plus", "minus"] | None = None
    length: str | None = None  # the corner's length: core/pacenote_words.LENGTHS ("long")
    change: str | None = None  # how it changes: CHANGES ("tightens", "tighten2_late")
    # how the next corner follows this one: in the same call with "into" / "and", or a call of its own ("none");
    # not set: by the distance between them (export/pacenotes.py)
    link_next: Literal["into", "and", "none"] | None = None
    # the co-driver's words before the corner, in order ("caution, brake, right 4"), and after it ("right 4, over
    # crest"; a warning there is an early call for the corner after: "right 4, brake, into left 3"). Edits written
    # before words had a side: every word in extras, the warnings (PRE_WORDS) said before (moved to pre on reading)
    pre: list[str] = []
    extras: list[str] = []
    # no words at this corner, also where the app finds a crest or a jump (pre and extras empty alone say nothing: the
    # automatic words stay when only the grade is changed)
    no_words: bool = False
    delete: bool = False
    # a call where the detection found no corner: a corner (severity, and direction when the grade has a side), or
    # words alone with no corner (no severity, extras: "caution, jump", "keep middle", "over crest")
    add: bool = False

    @model_validator(mode="before")
    @classmethod
    def _earlier_forms(cls, v):
        """Edits written before: dont_cut = true, and cut words among the extras, become the cut; words dropped from
        the lists go."""
        if not isinstance(v, dict):
            return v
        from .pacenote_words import CHANGE_WORDS, DROPPED_WORDS, LENGTH_WORDS, MOVED_WORDS, PRE_WORDS

        v = dict(v)
        if v.pop("dont_cut", None) and not v.get("cut"):
            v["cut"] = "dont_cut"
        extras = []
        words = list(v.get("extras") or [])
        for w in words:
            if w in MOVED_WORDS:
                v.setdefault("cut", MOVED_WORDS[w])
            elif w in LENGTH_WORDS:
                v.setdefault("length", LENGTH_WORDS[w])
            elif w in CHANGE_WORDS:
                late = CHANGE_WORDS[w].startswith("tighten") and CHANGE_WORDS[w][-1].isdigit() and "Late" in words
                v.setdefault("change", CHANGE_WORDS[w] + ("_late" if late else ""))
            elif w == "Late" and any(x in CHANGE_WORDS for x in words if x.startswith("Tighten") and x[-1].isdigit()):
                continue  # went with "TightenN" into the change
            elif w not in DROPPED_WORDS:
                extras.append(w)
        if "extras" in v:
            v["extras"] = extras
        if "pre" not in v and any(w in PRE_WORDS for w in extras):  # before words had a side: as they were said
            v["pre"] = sorted((w for w in extras if w in PRE_WORDS), key=PRE_WORDS.index)
            v["extras"] = [w for w in extras if w not in PRE_WORDS]
        return v

    @field_validator("length", "change")
    @classmethod
    def _known_shape(cls, v, info):
        from .pacenote_words import CHANGES, LENGTHS

        known = LENGTHS if info.field_name == "length" else CHANGES
        if v is not None and v not in known:
            raise ValueError(f"not a corner {info.field_name}: {v!r} (one of {', '.join(known)})")
        return v

    @field_validator("severity")
    @classmethod
    def _known_grade(cls, v):
        from .pacenote_words import GRADES

        if v is not None and v not in GRADES:
            raise ValueError(f"not a grade: {v!r} (one of {', '.join(GRADES)})")
        return v

    @field_validator("pre", "extras")
    @classmethod
    def _known_words(cls, v):
        from .pacenote_words import ALL_WORDS

        unknown = [w for w in v if w not in ALL_WORDS]
        if unknown:
            raise ValueError(f"not words of the game's co-driver: {unknown} (see core/pacenote_words.py)")
        return v

    @model_validator(mode="after")
    def _added_is_whole(self) -> PacenoteEdit:
        from .pacenote_words import GRADES

        if self.add and self.severity is None and not self.extras and not self.pre:
            raise ValueError("an added call needs a corner (its severity) or words")
        if self.add and self.severity is not None and GRADES[self.severity][3] and self.direction is None:
            raise ValueError("an added corner needs its direction")
        return self

    @field_validator("at")
    @classmethod
    def _lon_lat(cls, v):
        lon, lat = v
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError(f"[{lon}, {lat}] is not [lon, lat]")
        return v


class PacenotesConfig(_Strict):
    edits: list[PacenoteEdit] = []
    # crests, jumps and the gentlest bends (6s, flats, kinks) among the automatic calls (export/pacenotes.py). Not set: yes when nothing is changed
    # by hand; calls edited before there were any stay as they were until they are generated again
    crests: bool | None = None

    @model_validator(mode="after")
    def _crests_of_before(self):
        if self.crests is None:
            self.crests = not self.edits
        return self


class SideRoad(_Strict):
    """A side road at a junction, from the route file's sideRoads folder: points [lon, lat] from the junction to
    where the road is taped off (either way round: the end nearer the route is the junction)."""

    name: str = ""
    surface: Surface | None = None  # its surface (the last word of its name in the route file); None: not given
    points: list[tuple[float, float]] = Field(min_length=2)

    @field_validator("points")
    @classmethod
    def _lon_lat(cls, v):
        for lon, lat in v:
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                raise ValueError(f"[{lon}, {lat}] is not [lon, lat]")
        return v


class JunctionsConfig(_Strict):
    """The side roads at the route's junctions. from_file: the route file has a sideRoads folder for this stage, and
    side_roads are its lines (the build uses only these; OSM only suggests). Otherwise the build finds them in OSM."""

    from_file: bool = False
    side_roads: list[SideRoad] = []


class TerrainConfig(_Strict):
    # Working CRS in metres. None: the country's official CRS at the start of the line (France: EPSG:2154), else
    # the terrain provider's, else UTM (core/crs.py).
    crs: str | None = Field(default=None, pattern=r"^EPSG:\d+$")
    resolution: float = Field(default=1.0, gt=0)  # base DTM cell size (m)
    margin: float = Field(default=1000.0, ge=0)  # m around the line for the fetch area
    sources: dict[str, str] = {}  # pin a provider per data kind, e.g. {terrain = "ign_lidarhd"}
    # the 5 m model accepted on the road where there is no 50 cm sheet (Spain, sources/cnig.py): else Fetch stops there
    coarse: bool = False


class PackageConfig(_Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9]+$")
    road_width: float = Field(default=6.0, gt=0)  # m; fallback when the width is not measured


class StageIrVariant(_Strict):
    name: str = Field(pattern=r"^[a-z0-9_]+$")
    id: str | None = Field(
        default=None, pattern=r"^[a-z0-9_]+$"
    )  # default: <stage_ir.id>_<name> ("full": <stage_ir.id>)
    from_m: float | None = Field(default=None, ge=0)
    to_m: float | None = Field(default=None, gt=0)
    fit_host: bool = False  # longest section that fits the host level (overrides from_m / to_m)


class StageIrConfig(_Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    surfaces: dict[str, str] = {}  # mesh material -> surface code overrides
    variants: list[StageIrVariant] = [StageIrVariant(name="full")]

    def variant_id(self, v: StageIrVariant) -> str:
        return v.id or (self.id if v.name == "full" else f"{self.id}_{v.name}")


ROADSIDE_KINDS = (
    "ditch",
    "guardrail",
    "parapet",
    "wall",
    "rockface",
    "wire_fence",
    "wooden_fence",
    "barbed_net",
    "crowd_barrier_line",
    "tape_line",
    "barbed_wire",
    "safety_net",
    "concrete_block",
)


TAPE_MOST = 3.0  # m beyond the road's edge: a tape_line at most (one set further out stands there)


class RoadsideRun(_Strict):
    """One placed stretch of a roadside kind on one side of the road (left / right of the line's direction), from one
    point of the line to another (lon, lat; projected onto the centre line at build)."""

    # wire_fence, wooden_fence, barbed_net, crowd_barrier_line: the game's pieces in a line, placed by hand only (export/roadside.py LINE_PROPS)
    # tape_line: the rally day's tape on its poles along the road, by hand only too; barbed_wire: the game's barbed wire
    # on branches or wooden posts, as the tape; safety_net: the game's orange safety netting on wooden stakes, as the tape
    # concrete_block: white concrete blocks spaced along the edge, by hand only too (export/concrete_blocks.py)
    kind: Literal[
        "ditch", "guardrail", "parapet", "wall", "rockface", "wire_fence", "wooden_fence", "barbed_net",
        "crowd_barrier_line", "tape_line", "barbed_wire", "safety_net", "concrete_block",
    ]  # fmt: skip
    side: Literal["left", "right"]
    start: tuple[float, float]
    end: tuple[float, float]
    # ditches only (set in the app's Terrain step): m below the road edge (None: sized by the terrain there, about
    # [roadside] ditch_depth_m) and lining (None: [roadside] ditch_finish)
    depth_m: float | None = Field(default=None, ge=0.05, le=1.0)
    finish: Literal["concrete", "gravel", "earth"] | None = None

    # the lines of the game's pieces only: m beyond the road's edge it stands (None: 1.8 m a fence, the tape, the barbed
    # wire or the safety netting, 1.5 m the crowd barrier); the tape 0 to TAPE_MOST, the others from 0.5
    offset_m: float | None = Field(default=None, ge=0.0, le=10.0)
    color: Literal["red", "green"] | None = None  # the tape only: all of it this (None: red and white)
    poles: Literal["branch", "post"] | None = None  # the barbed wire only: what it is strung on (None: branches)

    @model_validator(mode="after")
    def _how_far(self):
        if self.color is not None and self.kind != "tape_line":
            raise ValueError(f"{self.kind} has no color: only tape_line")
        if self.poles is not None and self.kind != "barbed_wire":
            raise ValueError(f"{self.kind} has no poles: only barbed_wire")
        if self.offset_m is not None:
            if self.kind == "tape_line":
                self.offset_m = min(self.offset_m, TAPE_MOST)
            elif self.offset_m < 0.5:
                raise ValueError(f"{self.kind}: offset_m is 0.5 m at least")
        return self

    @field_validator("kind", mode="before")
    @classmethod
    def _renamed(cls, v):
        """Stage files up to 0.8.0 say crowd_barrier; [rally] has that name now, for the one drawn anywhere."""
        return "crowd_barrier_line" if v == "crowd_barrier" else v


class RoadsideConfig(_Strict):
    """Procedural roadside (export/roadside.py): ditches carved into the ground, guardrails, stone parapets, retaining
    walls and rockfaces (the game's boulders) as objects, a gravel strip along the road's edge. Placed by rules on the
    LiDAR terrain beside the road, so they are plausible, not surveyed. Off unless enabled; each kind can be turned off
    on its own for the rules. `runs`: where they go, as placed by the rules once and edited since (the app's Terrain
    step: Auto-place, then moved, added, removed on the map); the build uses them as they are, every kind (the kinds
    choose what the rules place). Without `runs` the build places the kinds turned on by the rules itself."""

    enabled: bool = False
    ditches: bool = True  # on the cut side (the ground rises beside the road)
    guardrails: bool = True  # where the ground drops beside the road, and on bridges
    parapets: bool = True  # stone parapets instead of guardrails above the sea (guardrail_sea)
    walls: bool = True  # retaining walls at the foot of steep cuts
    rockfaces: bool = True  # the game's boulders instead of a wall where the steep cut is bare rock
    # below the road edge, about: bigger where the cut beside the road is higher or the road steeper, wandering a little
    ditch_depth_m: float = Field(default=0.12, ge=0.05, le=1.0)
    ditch_finish: Literal["concrete", "gravel", "earth"] = "concrete"  # the ditches' lining (a run can choose its own)
    # a concrete-lined ditch drives hard and smooth, as concrete (PM_SurfaceTarmacSmooth); off: as the verge (gravel)
    ditch_concrete_hard: bool = True
    guardrail_drop_m: float = Field(default=2.0, gt=0)  # how far the ground must fall within 6 m of the edge
    # the outside of a bend tighter than this radius (m; 0: no such rule) needs a smaller fall: guardrail_bend_drop_m
    guardrail_bend_radius_m: float = Field(default=80.0, ge=0)
    guardrail_bend_drop_m: float = Field(default=1.0, gt=0)
    guardrail_sea: bool = True  # above the sea (the ground beyond at sea level, the road 3 m higher or more)
    wall_min_slope_deg: float = Field(default=50.0, gt=0, lt=90)  # cut slope next to the road that gets a wall
    # such a cut gets boulders where it is bare rock (the scenery step's) or steeper than this
    rockface_min_slope_deg: float = Field(default=60.0, gt=0, le=90)
    # m of gravel and dirt along the road's edge on the verge (wandering a little; a lined ditch keeps its lining); 0: none
    edge_strip_m: float = Field(default=0.4, ge=0.0, le=0.5)
    # how many loose stones lie on gravel and along Alsace's asphalt (export/pebbles.py), % of the game's own stages'; 0:
    # none. As the painted lines, whether or not the roadside is enabled
    loose_stones_pct: int = Field(default=100, ge=0, le=200)
    runs: list[RoadsideRun] | None = None  # placed (Terrain: Generate, then edited); None: the rules at build

    @property
    def built(self) -> bool:
        """The build makes the roadside: turned on, or runs placed (placed runs are always built; a stage file from
        before 0.7.0 can have runs with every kind ticked off, written as enabled = false)."""
        return self.enabled or bool(self.runs)


class RoadLinesConfig(_Strict):
    """Painted lines on the road (export/road_lines.py), on its TarmacSmooth stretches only: a continuous white line
    along each edge (broken where a side road leaves) and, where the road is wide enough, a centre line: dashed, solid
    through tight bends (auto). Drawn by the builder in a paint texture; they drive as tarmac."""

    enabled: bool = True
    edges: bool = True  # along both edges, edge_inset_m in from them
    centre: Literal["auto", "dashed", "solid", "none"] = "auto"  # auto: dashed, solid through bends (solid_radius_m)
    centre_min_width_m: float = Field(default=5.0, gt=0)  # a centre line only where the road is this wide or wider
    solid_radius_m: float = Field(default=150.0, ge=0)  # auto: solid where the bend is tighter than this radius
    width_m: float = Field(default=0.12, ge=0.08, le=0.3)  # of each line
    edge_inset_m: float = Field(default=0.15, ge=0.0, le=0.5)  # the edge lines this far in from the edge
    dash_m: float = Field(default=3.5, gt=0)  # a dashed line: painted this long ...
    gap_m: float = Field(default=9.0, gt=0)  # ... then this long not


# The app's choices for [scenery] max_distance_m: metres from the road's edge out to which trees and buildings are
# placed (the nearer, the fewer objects for the game to draw)
SCENERY_DISTANCES: tuple[int, ...] = (15, 30, 60, 100, 150, 250)
# The app's slider for [scenery] far_trees_m (min, max, step; m): the farther, the more point cloud the scenery step
# reads (out to about 255 m at 240: several times the work of the near trees alone)
SCENERY_FAR_TREES: tuple[int, int, int] = (100, 240, 10)
SCENERY_CLEARANCE_M = 0.30  # the least room between the road's edge and any tree or building (the rule)
SCENERY_PALETTES: tuple[str, ...] = ("auto", "mediterranean", "temperate", "boreal")
# the app's choices for [scenery] cover_band_m (m beyond the road's edge the grass reaches; the verge's 4 m always)
SCENERY_COVER_BANDS: tuple[int, ...] = (6, 12, 25, 50)
SCENERY_GRASS_DENSITIES: tuple[str, ...] = ("sparse", "normal", "dense")


class SceneryConfig(_Strict):
    """Trees and buildings beside the road, detected in a classified LiDAR point cloud (process/scenery.py) and placed
    as objects in the Stage IR: trees as the game's own foliage meshes, buildings as boxes. Off unless enabled; built
    only where the data is good enough (process/scenery.data_support: a classified point cloud with vegetation and
    building classes); otherwise the build says why and places none."""

    enabled: bool = False
    trees: bool = True
    buildings: bool = True
    # m beyond the road's edge out to which objects are placed: fewer objects, less for the game to draw
    max_distance_m: float = Field(default=60.0, ge=5.0, le=250.0)
    # m beyond the road's edge out to which trees are placed past max_distance_m (the horizon; the game's own meshes
    # by reference, without a collider, after the near ones under the cap); 0: none. 240 at most: within the Stage
    # IR's terrain corridor (250 m from the centre line), so they stand on the ground the game draws. 100 by default:
    # the scenery step reads the point cloud this far, so farther costs build time (SCENERY_FAR_TREES)
    far_trees_m: float = Field(default=100.0, ge=0.0, le=240.0)
    # m: no tree (its crown) or building (its walls) nearer the road's edge than this; never under 0.30 m
    clearance_m: float = Field(default=SCENERY_CLEARANCE_M, ge=SCENERY_CLEARANCE_M, le=5.0)
    # the game's trees, grasses and houses to draw them with (export/scenery.PALETTES, HOUSE_STYLES, GRASS_MIX); auto:
    # by the stage's country
    palette: Literal["auto", "mediterranean", "temperate", "boreal"] = "auto"
    # grass clumps, bushes and stones beside the road (decoration, driven through) and bare rock on the ground
    ground_cover: bool = True
    cover_band_m: float = Field(default=12.0, ge=2.0, le=50.0)  # m beyond the road's edge the grass and stones reach
    # how many grass clumps where grass was found: sparse (about 1 per 5 m²), normal (1 per 2.2 m²), dense (1 per m²)
    grass_density: Literal["sparse", "normal", "dense"] = "normal"
    # WGS84 polygons: automatically detected LiDAR trees whose bases fall inside are omitted; manual planting is untouched.
    tree_exclusions: list[list[list[float]]] = Field(default_factory=list)

    @field_validator("tree_exclusions")
    @classmethod
    def _valid_tree_exclusions(cls, polygons):
        if len(polygons) > 2000:
            raise ValueError("at most 2000 tree exclusion areas")
        for polygon in polygons:
            if not 3 <= len(polygon) <= 256:
                raise ValueError("a tree exclusion area needs 3-256 points")
            for point in polygon:
                if len(point) != 2 or not (-180 <= point[0] <= 180) or not (-90 <= point[1] <= 90):
                    raise ValueError("tree exclusion points must be [longitude, latitude] in WGS84")
        return polygons

    # the fields filled out to max_distance_m with the game's wide patches of tall grass, where the land use map has them
    # (process/ground_classes.py): the green ones (crops, meadows), the ripe ones (cereal, by the aerial photo)
    fill_green_fields: bool = True
    fill_ripe_fields: bool = True
    # their grass right up to the road (clearance_m from its edge), not only beyond the verge's first 2.5 m
    fields_to_road: bool = True
    # there, the clumps smaller the nearer the road; false: as tall as in the field
    fields_smaller_by_road: bool = True

    @property
    def far_m(self) -> float:
        """m from the road's edge the scenery step reads the far trees out to: far_trees_m, or 0 (none) without trees
        or within max_distance_m."""
        return self.far_trees_m if self.trees and self.far_trees_m > self.max_distance_m else 0.0


class ExportConfig(_Strict):
    package: PackageConfig | None = None
    stage_ir: StageIrConfig | None = None


# The road's looks (core/surfaces.py ROAD_LOOKS): each surface stretch picks one ([route] look, [[route.surfaces]]
# look); [install] road_look (one per kind, for the whole stage) is only read, as the default of stretches without one.
RoadLook = Literal[
    "auto", "montecarlo", "alsace", "alsace_dark", "greece", "wales", "elatia", "dirt", "dirt_stony", "dirt_dark",
    "dirt_red", "vargasen",
]  # fmt: skip


def road_looks_of(value) -> dict[str, str]:
    """[install] road_look as {kind: look}, kinds in CATEGORIES order, "auto" left out. A table {Tarmac = "alsace",
    ...} as it is; one look (a string, as written before the looks per kind, when one meant the gravel's) for its
    gravel only when it has one ("greece": Loutraki's gravel, not Elatia's asphalt too), else for every kind it has. A
    look that is not one of that kind's (ROAD_LOOKS) is an error."""
    if value is None or value == "auto":
        return {}
    if isinstance(value, str):
        if value not in ROAD_LOOKS:
            raise ValueError(f"road_look {value!r}: auto or one of {', '.join(ROAD_LOOKS)}")
        kinds = ["Gravel"] if "Gravel" in ROAD_LOOKS[value] else list(ROAD_LOOKS[value])
        return {c: value for c in CATEGORIES if c in kinds}
    if not isinstance(value, dict):
        raise ValueError(f'road_look: a look per surface kind, e.g. {{ Tarmac = "alsace" }}, not {value!r}')
    out = {}
    for kind, look in value.items():
        if kind not in CATEGORIES:
            raise ValueError(f"road_look: {kind!r} is not a surface kind ({', '.join(CATEGORIES)})")
        if look == "auto":
            continue
        if kind not in ROAD_LOOKS.get(look, {}):
            mine = [k for k, by in ROAD_LOOKS.items() if kind in by]
            raise ValueError(f"road_look.{kind} {look!r}: auto or one of {', '.join(mine)}")
        out[kind] = look
    return {c: out[c] for c in CATEGORIES if c in out}


class InstallConfig(_Strict):
    """[install]: how the builder makes the stage's mod (the app's 8 · Install)."""

    # the road's look in the game per surface kind, { Tarmac = "alsace_dark", Gravel = "wales" } (ROAD_LOOKS; a kind
    # left out: the builder's own); the same values in 2 · Terrain and 8 · Install. The build draws each stretch of the
    # road with its surface kind's look (install.road_style, road_styles).
    road_look: dict[Category, RoadLook] = {}
    # where the stage's own art (<stage>.art.png) is cropped for the menu's backdrop, banner and lobby picture
    # (menu_pictures.py): { zoom = 1.5, x = 0.7, y = 0.3 }, the keys that are not the default (1, 0.5, 0.5)
    art: dict[Literal["zoom", "x", "y"], float] = {}

    @field_validator("road_look", mode="before")
    @classmethod
    def _looks(cls, v):
        return road_looks_of(v)


MAX_VARIANTS = (
    10  # besides the full stage: each has data layers of its own (builder Variants.cs), listed under one track
)


class StageVariant(_Strict):
    """Another way to drive the same stage, listed beside it in the game's menu (docs/stage-format.md `[[variants]]`): a
    part of it, the other direction, or both. It shares the stage's ground, road and scenery; its timing points, calls and
    menu images are its own. A point left out is the full stage's (in reverse: its finish is the start, its start the
    finish)."""

    name: str = Field(pattern=r"^[a-z0-9_]+$")  # its folder in the Stage IR
    label: str = ""  # its name in the menu; none: the stage's with `name`, e.g. "Maurines (Reverse)"
    reverse: bool = False  # driven from the route's end to its beginning
    start: Point | None = None
    # in the order they are driven; none (1/3 and 2/3), or two or more. One is kept (the app adds them one by one) and
    # left out by the build, as the full stage's one split placemark
    splits: list[Point] = []
    finish: Point | None = None
    stop: Point | None = None
    pacenotes: list[PacenoteEdit] = []  # its calls changed by hand (a forward one has the full stage's too)
    # its own rally day items (core.rally.DRIVE_KINDS: the control signs, the points, the vehicles, the course marking,
    # the chicanes),
    # as [rally] objects has the full stage's; None: none placed yet, []: all of them taken away (3 · Props)
    rally: list[RallyObject] | None = Field(default=None, max_length=MAX_OBJECTS)
    # its own replay cameras set by hand and places turned off (5 · Cameras), as [replay] has the full stage's: taken
    # from the full stage's beside its road when it is made (#537); None (a stage file from before): the full stage's
    replay: ReplayConfig | None = None

    @field_validator("rally")
    @classmethod
    def _own_kinds(cls, v: list[RallyObject] | None) -> list[RallyObject] | None:
        shared = sorted({o.kind for o in v or () if o.kind not in DRIVE_KINDS})
        if shared:
            raise ValueError(f"rally: {', '.join(shared)} stand once for every drive, in [rally] objects")
        return v

    @field_validator("name")
    @classmethod
    def _not_full(cls, v: str) -> str:
        if v == "full":
            raise ValueError("'full' is the stage itself: give the variant another name")
        return v

    @model_validator(mode="after")
    def _another_stage(self) -> StageVariant:
        if not self.reverse and self.start is None and self.finish is None:
            raise ValueError(f"variant {self.name!r} is the full stage: give it a start, a finish or reverse = true")
        return self

    @property
    def title(self) -> str:
        return self.label.strip() or self.name.replace("_", " ").capitalize()


class StageConfig(_Strict):
    schema_: Literal["acrmg/stage"] = Field(alias="schema")
    version: Literal[1]
    location: LocationInfo
    stage: StageInfo
    event: Event = Event()
    source: Source = Source()
    route: RouteConfig
    timing: Timing = Timing()
    variants: list[StageVariant] = []  # other ways to drive it: shorter, the other direction (the game's own variants)
    terrain: TerrainConfig = TerrainConfig()
    junctions: JunctionsConfig = JunctionsConfig()  # side roads at the junctions (route file's sideRoads folder)
    pacenotes: PacenotesConfig = PacenotesConfig()  # the co-driver's calls changed by hand (the app's Pacenotes step)
    links: list[Link] = []  # reference pages, carried into the exports
    notes: str = ""  # free text about the real stage; never used for geometry
    roadside: RoadsideConfig = RoadsideConfig()  # procedural ditches, guardrails and walls (off by default)
    road_lines: RoadLinesConfig = RoadLinesConfig()  # painted lines on the tarmac (on by default)
    scenery: SceneryConfig = SceneryConfig()  # trees and buildings from the LiDAR (off by default)
    export: ExportConfig = ExportConfig()
    install: InstallConfig = InstallConfig()  # how 8 · Install builds the mod (the road's look)
    # the ground in the game's own textures, not the aerial imagery (off by default; native_terrain_texturing.py)
    native_ground: NativeGroundConfig | None = None
    planting: PlantingConfig = PlantingConfig()  # trees and shrubs planted by hand (core/planting.py)
    replay: ReplayConfig = ReplayConfig()  # the replay's cameras set by hand (core/replay.py)
    rally: RallyConfig = RallyConfig()  # the rally day: signs, tape, spectators (on by default; core/rally.py)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _looks_from_road_look(self) -> StageConfig:
        """A stage file from before the looks per stretch: [install] road_look (one per kind) gives each stretch of
        that kind without a look of its own its look; the build then reads the stretches only."""
        looks = self.install.road_look
        if not looks:
            return self
        for x in [self.route, *self.route.surfaces]:
            if x.look is None and x.surface in LOOK_SURFACES:
                x.look = looks.get(CATEGORY[x.surface])
        return self

    @model_validator(mode="after")
    def _ids_unique(self) -> StageConfig:
        ir = self.export.stage_ir
        if ir:
            ids = [ir.variant_id(v) for v in ir.variants]
            if len(set(ids)) != len(ids):
                raise ValueError(f"duplicate stage_ir variant ids: {ids}")
        names = [v.name for v in self.variants]
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate variant names: {names}")
        if len(names) > MAX_VARIANTS:
            raise ValueError(f"{len(names)} variants: at most {MAX_VARIANTS} besides the full stage")
        return self

    @field_validator("schema_", mode="before")
    @classmethod
    def _schema(cls, v):
        if v == OLD_SCHEMA:
            raise ValueError(
                f"{OLD_SCHEMA} is the deprecated stage format; convert it to {SCHEMA} version {VERSION}"
                " (docs/stage-format.md, 'From the deprecated format')"
            )
        return v

    @field_validator("version", mode="before")
    @classmethod
    def _version(cls, v):
        if v != VERSION:
            raise ValueError(f"stage file version {v} is not supported (expected {VERSION})")
        return v


@dataclass(frozen=True)
class Stage:
    name: str  # stage id = file name
    config: StageConfig
    area: Area
    path: Path
    line: tuple[tuple[float, float], ...] = ()  # the road's centre line (lon, lat), from the route file
    reach: tuple[tuple[float, float], ...] = ()  # the line the data is fetched around, in the working CRS (x, y)

    # shortcuts used by the processing steps
    @property
    def title(self) -> str:
        return self.config.stage.title

    @property
    def roads(self) -> list[str]:
        return self.config.route.roads

    @property
    def length_km(self) -> float | None:
        return self.config.route.length_km

    @property
    def location_id(self) -> str:
        return self.config.location.id

    def surface_at(self, s_m, cl_xy, s_cl):
        """Surface (ACR material name) per distance s_m along a centreline (cl_xy: projected x, y per vertex;
        s_cl: metres along it): route.surface, then each route.surfaces change from where it lies on the line."""
        import numpy as np

        from .placement import place_points

        s_m = np.asarray(s_m, dtype=np.float64)
        out = np.full(s_m.shape, self.config.route.surface, dtype=object)
        marks = self.config.route.surfaces
        at = place_points(self, [(m.lon, m.lat) for m in marks], cl_xy, s_cl, what="route.surfaces")
        for a, m in sorted(zip(at, marks), key=lambda x: x[0]):
            out[s_m >= a] = m.surface
        return out

    def look_at(self, s_m, cl_xy, s_cl):
        """The look (core/surfaces.py ROAD_LOOKS, None: its kind's own) per distance s_m along a centreline, as
        surface_at: route.look, then each route.surfaces change's."""
        import numpy as np

        from .placement import place_points

        s_m = np.asarray(s_m, dtype=np.float64)
        out = np.full(s_m.shape, self.config.route.look, dtype=object)
        marks = self.config.route.surfaces
        at = place_points(self, [(m.lon, m.lat) for m in marks], cl_xy, s_cl, what="route.surfaces")
        for a, m in sorted(zip(at, marks), key=lambda x: x[0]):
            out[s_m >= a] = m.look
        return out

    def surface_runs(self, s0: float, s1: float, cl_xy, s_cl, step: float = 1.0) -> list[dict]:
        """Contiguous runs [{from_m, to_m, surface, look}] between s0 and s1 (m along the centreline): a change of
        surface or of look starts a run."""
        import numpy as np

        t = np.arange(s0, s1, step)
        lab = self.surface_at(t, cl_xy, s_cl)
        look = self.look_at(t, cl_xy, s_cl)
        runs, a = [], 0
        for i in range(1, len(t) + 1):
            if i == len(t) or lab[i] != lab[a] or look[i] != look[a]:
                runs.append(
                    {
                        "from_m": float(t[a]),
                        "to_m": float(t[i]) if i < len(t) else float(s1),
                        "surface": str(lab[a]),
                        "look": look[a],
                    }
                )
                a = i
        return runs

    def menu_surface(self, runs: list[dict]) -> dict:
        """ACR menu surface from surface runs: category (location.surface or the longest) and the mix in %."""
        total: dict[str, float] = {}
        for r in runs:
            c = CATEGORY[r["surface"]]
            total[c] = total.get(c, 0.0) + r["to_m"] - r["from_m"]
        length = sum(total.values()) or 1.0
        mix = {c: round(100 * m / length) for c, m in sorted(total.items(), key=lambda x: -x[1])}
        category = self.config.location.surface or (next(iter(mix)) if mix else "Gravel")
        return {"category": category, "mix_pct": mix}


def on_snow(stage: Stage) -> bool:
    """A winter stage: its road's own surface ([route] surface) is snow or ice. Its spectators wear winter clothes, its
    northern trees have snow on them."""
    return CATEGORY.get(stage.config.route.surface) == "Snow"


def _is_stage_file(p: Path) -> bool:
    """<project>/<stage>/<stage>.toml."""
    return (
        p.suffix == ".toml"
        and p.stem == p.parent.name
        and "." not in p.stem
        and not p.name.startswith(("_", "."))
        and is_project(p.parent.parent)
    )


def stage_id_of(path: Path) -> str:
    """The stage id of a stage file: "<location>_<stage>"."""
    return f"{path.parent.parent.name}_{path.stem}"


def project_of(stage_file: Path) -> Path:
    """The project (location) folder of a stage file."""
    return stage_file.parent.parent


def is_project(folder: Path) -> bool:
    return location_file(folder).is_file()


def old_projects() -> list[Path]:
    """Projects left where they went before 0.5.0: the work folder itself, Projects/'s parent. Still listed until
    they are moved."""
    if PROJECTS_DIR.name != "Projects":
        return []
    old = PROJECTS_DIR.parent
    return [p for p in sorted(old.iterdir()) if p.is_dir() and is_project(p)] if old.is_dir() else []


def project_dirs() -> list[Path]:
    """Every project: the folders in the projects folder that are one, and the remembered ones elsewhere."""
    found = []
    if PROJECTS_DIR.is_dir():
        found = [p for p in sorted(PROJECTS_DIR.iterdir()) if p.is_dir() and is_project(p)]
    names = {p.name for p in found}
    for p in old_projects() + paths.remembered_projects():
        if p.name not in names and is_project(p):
            found.append(p)
            names.add(p.name)
    return found


def recent_projects() -> list[Path]:
    """Every project, the last opened first (never opened ones after, by name)."""
    return sorted(project_dirs(), key=lambda p: (-paths.opened_at(p), p.name))


def project_dir(location_id: str) -> Path:
    """The project folder of a location: the one there is, else where a new one goes (in the projects folder)."""
    for p in project_dirs():
        if p.name == location_id:
            return p
    return PROJECTS_DIR / location_id


def stage_files() -> dict[str, Path]:
    """Every stage file of every project, by stage id. Two files with one id (a_b/c, a/b_c) are an error."""
    out: dict[str, Path] = {}
    for d in project_dirs():
        for s in sorted(p for p in d.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
            f = s / f"{s.name}.toml"
            if not (f.is_file() and _is_stage_file(f)):
                continue
            sid = stage_id_of(f)
            if sid in out:
                raise StageError(f"two stage files have the id {sid!r}: {out[sid]} and {f}")
            out[sid] = f
    return out


def stage_path(name: str) -> Path | None:
    """Path of a stage file for an id or path, or None if there is no such stage."""
    p = Path(name)
    if p.suffix:
        return p if p.is_file() and _is_stage_file(p) else None
    return stage_files().get(name)


def stage_exists(stage_id: str) -> bool:
    return stage_path(stage_id) is not None


def stage_file_for(stage_id: str, location_id: str | None = None) -> Path:
    """Where a stage's file is, or goes when it is new: <project>/<rest of the id>/<rest of the id>.toml. The location
    is `location_id`, else the longest project name the id starts with ("<location>_")."""
    found = stage_path(stage_id)
    if found is not None:
        return found
    if not STAGE_ID.match(stage_id):
        raise StageError(f"stage id {stage_id!r} must match {STAGE_ID.pattern}")
    if location_id is None:
        folders = [p.name for p in project_dirs()]
        prefixes = sorted((n for n in folders if stage_id.startswith(n + "_")), key=len, reverse=True)
        if not prefixes:
            raise StageError(
                f"stage id {stage_id!r}: no project for it (a stage id is <location>_<stage>; "
                "make the project or give the location)"
            )
        location_id = prefixes[0]
    rest = stage_id[len(location_id) + 1 :]
    if not stage_id.startswith(location_id + "_") or not rest:
        raise StageError(f"stage id {stage_id!r} must be <location>_<stage> for the location {location_id!r}")
    return project_dir(location_id) / rest / f"{rest}.toml"


def location_file(folder: Path) -> Path:
    """A project's file: <project>/<project folder name>.acrmg."""
    return folder / f"{folder.name}{PROJECT_SUFFIX}"


def read_location(folder: Path) -> dict | None:
    """The [location] of a project's file, or None without that file. Its id is the folder's name: a project folder
    copied or renamed by hand is a project of its own (its file's id is set to it on Save), never the one it came
    from."""
    path = location_file(folder)
    if not path.is_file():
        return None
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise StageError(f"{path}: TOML syntax: {e}") from None
    loc = raw.get("location")
    if not isinstance(loc, dict):
        raise StageError(f"{path}: needs a [location] table (id, name, country)")
    return {**loc, "id": folder.name}


def _q(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def author_text(author: dict | None) -> str:
    """The project file's [author] for {name, email, url} (email, url optional); "" without a name."""
    if not (author or {}).get("name"):
        return ""
    out = "# Who made the location's routes (the route file's author): a name or nickname, an email and a website.\n"
    out += "[author]\n" + f"name = {_q(author['name'])}\n"
    for key in ("email", "url"):
        if author.get(key):
            out += f"{key} = {_q(author[key])}\n"
    return out


def read_location_author(folder: Path) -> dict:
    """The [author] of a project's file: {name, email?, url?}, or {}."""
    path = location_file(folder)
    if not path.is_file():
        return {}
    a = tomllib.loads(path.read_text(encoding="utf-8")).get("author") or {}
    return {k: str(a[k]) for k in ("name", "email", "url") if a.get(k)}


def set_location_author(folder: Path, author: dict | None) -> bool:
    """The project file's [author] set to `author` (removed without a name); True when the file changed."""
    from ..process.route_import import replace_blocks

    path = location_file(folder)
    if not path.is_file() or read_location_author(folder) == {k: v for k, v in (author or {}).items() if v}:
        return False
    text = replace_blocks(path.read_text(encoding="utf-8"), {"author": author_text(author)}).rstrip("\n") + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return True


# The licence of a project's stage design (its routes, stage files, placements), in the project file's [project]
# licence: one of these (the app's choice), or none. A new project starts with DEFAULT_LICENCE, as examples/ are.
PERSONAL = "Personal use only"  # install and drive, not pass on: also of a pack while it is for supporters only
LICENCES = {
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC0 1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
    PERSONAL: "https://github.com/icq4ever/ACRMapGenerator/blob/main/docs/licensing.md#personal-use-only",
}
DEFAULT_LICENCE = "CC BY-SA 4.0"


def read_project_meta(folder: Path) -> dict:
    """The project file's [project] table ({description?, licence?}); {} without one."""
    path = location_file(folder)
    if not path.is_file():
        return {}
    p = tomllib.loads(path.read_text(encoding="utf-8")).get("project") or {}
    return {k: str(p[k]) for k in ("description", "licence") if p.get(k)}


def read_project_licence(folder: Path) -> str:
    """The licence of the project's stage design ("" when none is set)."""
    return read_project_meta(folder).get("licence", "")


def project_block(description: str = "", licence: str = "") -> str:
    """The project file's [project] table for these values ("" when both are empty)."""
    if not (description or licence):
        return ""
    out = "[project]\n"
    if description:
        out += f"description = {_q(description)}\n"
    if licence:
        out += f"licence = {_q(licence)}  # of the stage design: shown in each stage's CREDITS.md\n"
    return out


def set_project_licence(folder: Path, licence: str) -> bool:
    """The project file's [project] licence set ("" removes it); True when the file changed."""
    from ..process.route_import import replace_blocks

    licence = (licence or "").strip()
    if licence and licence not in LICENCES:
        raise StageError(f"unknown licence {licence!r}: one of {', '.join(LICENCES)}")
    path = location_file(folder)
    meta = read_project_meta(folder)
    if not path.is_file() or meta.get("licence", "") == licence:
        return False
    block = project_block(meta.get("description", ""), licence)
    text = replace_blocks(path.read_text(encoding="utf-8"), {"project": block}).rstrip("\n") + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return True


def read_edge_posts(folder: Path) -> bool:
    """The project file's [install] edge_posts: the builder's white posts along both road edges (a check of the road's
    width, not real posts), off without it."""
    path = location_file(folder)
    if not path.is_file():
        return False
    return bool((tomllib.loads(path.read_text(encoding="utf-8")).get("install") or {}).get("edge_posts"))


def set_edge_posts(folder: Path, on: bool) -> bool:
    """The project file's [install] edge_posts set (the table goes when off); True when the file changed."""
    from ..process.route_import import replace_blocks

    path = location_file(folder)
    if not path.is_file():
        raise StageError(f"{path}: no project file: save the project first")
    if read_edge_posts(folder) == bool(on):
        return False
    block = (
        "# Install (8): the builder's white posts along both road edges, a check of the road's width (default: off).\n"
        "[install]\nedge_posts = true\n"
        if on
        else ""
    )
    text = replace_blocks(path.read_text(encoding="utf-8"), {"install": block}).rstrip("\n") + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return True


def location_text(location: dict, author: dict | None = None) -> str:
    """A new project file: the [location] keys given, the rest as TODOs; [author] when given."""

    def q(key: str) -> str:
        return _q(location.get(key) or "TODO")

    return (
        (
            "# An ACR Map Generator project: one location (ACR DT_TracksLocations), the menu entry its stages are listed\n"
            "# under. Each folder <stage>/ with a <stage>.toml is one of its stages; logo.png and tile.png here are its\n"
            "# menu images (docs/menu-images.md).\n\n"
            'schema = "acrmg/project"\nversion = 1\n'
            f"app_version = {_q(paths.app_version())}  # the app that saved the project last\n\n"
            "[location]\n"
            f'id = {q("id")}  # lowercase id, e.g. "lozere"\n'
            f'name = {q("name")}  # menu name, e.g. "Lozère"\n'
            f'country = {q("country")}  # ISO 3166-1 alpha-2, e.g. "FR"\n'
            '# surface = "Gravel"  # menu category: Gravel, Tarmac or Snow (default: the longer one along each stage)\n'
        )
        + ("\n" + author_text(author) if author_text(author) else "")
        + "\n"
        + project_block(licence=DEFAULT_LICENCE)
    )


def project_app_version(folder: Path) -> str:
    """The app version that saved a project last ("" when its file has none)."""
    path = location_file(folder)
    if not path.is_file():
        return ""
    return str(tomllib.loads(path.read_text(encoding="utf-8")).get("app_version", ""))


def stamp_app_version(folder: Path) -> None:
    """Write this app's version into the project file (it saved the project last)."""
    path = location_file(folder)
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    line = f"app_version = {_q(paths.app_version())}"
    if re.search(r"(?m)^app_version = ", text):
        new = re.sub(r'(?m)^app_version = "[^"\n]*"', lambda m: line, text, count=1)
    elif re.search(r"(?m)^version = \d+[ \t]*$", text):
        new = re.sub(r"(?m)^(version = \d+)[ \t]*$", lambda m: f"{m.group(1)}\n{line}", text, count=1)
    else:
        new = f"{line}\n{text}"
    if new != text:
        path.write_text(new, encoding="utf-8", newline="\n")


def _version(v: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", v.split("+")[0])[:3])


def project_warnings(folder: Path) -> list[str]:
    """What to tell the user when a project opens: in a folder OneDrive syncs, or saved by a newer app."""
    out = []
    if paths.onedrive_root(folder):
        out.append(
            f"{folder} is in a folder OneDrive syncs: the builds are many large files (gigabytes), syncing them is "
            "slow and can lock files mid-build. A folder outside OneDrive is better (Settings: projects folder)."
        )
    saved, this = project_app_version(folder), paths.app_version()
    if saved and _version(saved) > _version(this):
        out.append(
            f"This project was saved by ACR Map Generator {saved}, newer than this one ({this}): settings this "
            "version does not know are ignored, and saving here can drop them."
        )
    return out


def project_route_file(folder: Path) -> Path:
    """What the app opens for a project: its project file (its route is in its stages' route files)."""
    return location_file(folder)


def new_project(name: str, country: str, parent: Path | None = None) -> Path:
    """A new, empty project <parent>/<id>/ (parent: the projects folder by default; one elsewhere is remembered):
    its project file. Returns the project folder."""
    from ..process.route_import import slug

    pid = slug(name)
    if not pid:
        raise StageError(f"{name!r}: a project name needs letters or digits")
    country = country.strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", country):
        raise StageError(f"{country!r}: the country is a two-letter ISO code, e.g. FR")
    folder = (parent or PROJECTS_DIR) / pid
    if folder.exists():
        raise StageError(f"{folder} is there already")
    if any(p.name == pid for p in project_dirs()):
        raise StageError(f"there is a project {pid!r} already ({project_dir(pid)})")
    folder.mkdir(parents=True)
    location_file(folder).write_text(
        location_text({"id": pid, "name": name.strip(), "country": country}), encoding="utf-8", newline="\n"
    )
    if folder.parent.resolve() != PROJECTS_DIR.resolve():
        paths.remember_project(folder)
    return folder


def write_location(folder: Path, location: dict, author: dict | None = None) -> Path | None:
    """A project file for a folder that has none yet; an existing one is kept as it is. Returns the new file."""
    path = location_file(folder)
    if path.exists():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(location_text(location, author), encoding="utf-8", newline="\n")
    return path


ROADSIDE_TOGGLES = ("guardrails", "parapets", "ditches", "walls", "rockfaces")  # [roadside] kinds the app turns on
# a run's kind -> the [roadside] toggle that has the rules place it
ROADSIDE_KIND_TOGGLE = {
    "guardrail": "guardrails",
    "parapet": "parapets",
    "ditch": "ditches",
    "wall": "walls",
    "rockface": "rockfaces",
}
# the Terrain step's advanced settings: the keys of [roadside] and [road_lines] it shows, with their defaults
ADVANCED_MODELS = {"roadside": RoadsideConfig, "road_lines": RoadLinesConfig}
ADVANCED = {
    "roadside": (
        "ditch_finish",
        "ditch_concrete_hard",
        "guardrail_bend_radius_m",
        "guardrail_bend_drop_m",
        "guardrail_sea",
        "rockface_min_slope_deg",
        "edge_strip_m",
        "loose_stones_pct",
    ),
    "road_lines": ("edges", "centre", "centre_min_width_m", "solid_radius_m"),
}
ADVANCED_DEFAULTS = {t: {k: ADVANCED_MODELS[t].model_fields[k].default for k in keys} for t, keys in ADVANCED.items()}
# the Terrain step's sliders among them: (min, max, step), within the model's bounds and around its default
ADVANCED_RANGES = {
    "roadside": {
        "guardrail_bend_radius_m": (0, 200, 10),
        "guardrail_bend_drop_m": (0.5, 5, 0.5),
        "rockface_min_slope_deg": (50, 90, 5),
        "edge_strip_m": (0, 0.5, 0.05),
        "loose_stones_pct": (0, 200, 10),
    },
    "road_lines": {"centre_min_width_m": (3, 8, 0.5), "solid_radius_m": (50, 400, 10)},
}
LOOK_DEFAULTS = {
    "road_look": {},
    **{k: False for k in ROADSIDE_TOGGLES},
    "road_lines": True,
    "advanced": ADVANCED_DEFAULTS,
}


def read_advanced(text: str) -> dict:
    """A stage file's advanced settings ({table: {key: value}}, ADVANCED): as it has them, else their defaults."""
    data = tomllib.loads(text)
    return {t: {k: (data.get(t) or {}).get(k, d) for k, d in ADVANCED_DEFAULTS[t].items()} for t in ADVANCED}


def _advanced_change(change: dict) -> dict:
    """An advanced-settings change ({table: {key: value or None}}) checked for its tables and keys."""
    if not isinstance(change, dict):
        raise StageError("advanced: {table: {key: value}}")
    for t, kv in change.items():
        if t not in ADVANCED or not isinstance(kv, dict):
            raise StageError(f"advanced: {t!r} is not one of {', '.join(ADVANCED)}")
        bad = set(kv) - set(ADVANCED[t])
        if bad:
            raise StageError(f"advanced [{t}]: {', '.join(sorted(bad))} not one of {', '.join(ADVANCED[t])}")
    return change


def merge_advanced(cur: dict, change: dict) -> dict:
    """Advanced settings kept before a stage has a file ({table: {key: value}}) after a change (None: the default)."""
    out = {t: dict((cur or {}).get(t) or {}) for t in ADVANCED}
    for t, kv in _advanced_change(change).items():
        for k, v in kv.items():
            if v is None:
                out[t].pop(k, None)
            else:
                out[t][k] = v
    return {t: kv for t, kv in out.items() if kv}


def set_advanced(text: str, change: dict) -> str:
    """Stage-file text with some advanced settings set ({table: {key: value}}; None takes a key out: its default).
    Checked as the build checks them; the tables' other keys (runs, the kinds, ...) stay. A table the file does not
    have is written only when a key is set."""
    from ..process.route_import import replace_blocks

    data = tomllib.loads(text)
    blocks = {}
    for t, kv in _advanced_change(change).items():
        tab = dict(data.get(t) or {})
        for k, v in kv.items():
            if v is None:
                tab.pop(k, None)
            else:
                tab[k] = v
        if not tab:  # nothing left: the table goes (every key its default)
            if t in data:
                blocks[t] = ""
            continue
        try:
            m = ADVANCED_MODELS[t](**tab)
        except ValueError as e:
            raise StageError(f"[{t}]: {e}") from None
        tab |= {k: getattr(m, k) for k in kv if k in tab}  # as the build reads them (80 -> 80.0)
        blocks[t] = roadside_block(tab) if t == "roadside" else road_lines_block(tab)
    return replace_blocks(text, blocks) if blocks else text


def read_look(text: str) -> dict:
    """A stage file's road and roadside choices (the app's Terrain step): road_look ([install]: {kind: look},
    road_looks_of), which roadside kinds are built ([roadside]: a kind counts only while the table is enabled) and
    whether the tarmac gets painted lines (road_lines: [road_lines] enabled) and the advanced settings (advanced:
    read_advanced)."""
    data = tomllib.loads(text)
    rs = data.get("roadside") or {}
    on = bool(rs.get("enabled", False))
    try:
        look = road_looks_of((data.get("install") or {}).get("road_look"))
    except ValueError as e:
        raise StageError(str(e)) from None
    lines = bool((data.get("road_lines") or {}).get("enabled", True))
    kinds = {k: on and bool(rs.get(k, True)) for k in ROADSIDE_TOGGLES}
    return {"road_look": look, "road_lines": lines} | kinds | {"advanced": read_advanced(text)}


def merge_looks(cur: dict[str, str], change) -> dict[str, str]:
    """road_look after a change: {kind: look} with "auto" taking a kind out (the others stay); a string sets that
    look for every kind it has."""
    if isinstance(change, str):
        if change != "auto" and change not in ROAD_LOOKS:
            raise StageError(f"road_look {change!r}: auto or one of {', '.join(ROAD_LOOKS)}")
        change = {c: change for c in CATEGORIES if change == "auto" or c in ROAD_LOOKS[change]}
    out = dict(cur)
    for kind, look in (change or {}).items():
        out[kind] = look
    try:
        return road_looks_of(out)
    except ValueError as e:
        raise StageError(str(e)) from None


def roadside_block(rs: dict) -> str:
    """The [roadside] table's text from its keys (as tomllib reads them); `runs`, when there, one run a line."""

    def lit(v) -> str:
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, str):
            return json.dumps(v)
        if isinstance(v, (list, tuple)):
            return "[" + ", ".join(lit(x) for x in v) + "]"
        return repr(v)

    block = "[roadside]  # the app's Terrain step: ditches, guardrails, walls placed by rules (docs/stage-format.md)\n"
    block += "".join(f"{k} = {lit(v)}\n" for k, v in rs.items() if k != "runs")
    runs = rs.get("runs")
    if runs is not None:
        block += (
            "# where they go: placed by the rules (Generate), then edited on the map; the build uses them as they are\n"
        )
        block += "runs = [\n" if runs else "runs = []\n"
        for r in runs:
            ends = ", ".join(f"{k} = [{r[k][0]:.7f}, {r[k][1]:.7f}]" for k in ("start", "end"))
            # a ditch's own depth and lining, a line's own distance from the road, when set
            extra = "".join(
                f", {k} = {lit(r[k])}"
                for k in ("depth_m", "finish", "offset_m", "color", "poles")
                if r.get(k) is not None
            )
            block += f'  {{ kind = "{r["kind"]}", side = "{r["side"]}", {ends}{extra} }},\n'
        block += "]\n" if runs else ""
    return block + "\n"


def road_lines_block(rl: dict) -> str:
    """The [road_lines] table's text from its keys (checked as the build checks them)."""
    try:
        RoadLinesConfig(**rl)
    except ValueError as e:
        raise StageError(f"[road_lines]: {e}") from None

    def lit(v) -> str:
        return ("true" if v else "false") if isinstance(v, bool) else json.dumps(v) if isinstance(v, str) else repr(v)

    head = "[road_lines]  # painted lines on the tarmac: edges, a centre line (docs/stage-format.md)\n"
    return head + "".join(f"{k} = {lit(v)}\n" for k, v in rl.items()) + "\n"


def set_roadside_runs(text: str, runs: list[dict] | None) -> str:
    """Stage-file text with [roadside] runs set (each {kind, side, start: [lon, lat], end: [lon, lat]}), or dropped
    (None: the build places them by the rules). The other keys stay; a stage without [roadside] gets it, enabled with
    every kind on; with runs placed it is enabled (they are built whatever kind is ticked)."""
    from ..process.route_import import replace_blocks

    rs = dict(tomllib.loads(text).get("roadside") or {"enabled": True})
    rs.pop("runs", None)
    if runs is not None:
        rs["runs"] = [RoadsideRun(**r).model_dump() for r in runs]
    if runs:
        rs["enabled"] = True
    else:
        rs["enabled"] = any(bool(rs.get(k, True)) for k in ROADSIDE_TOGGLES) and bool(rs.get("enabled", True))
    return replace_blocks(text, {"roadside": roadside_block(rs)})


def set_look(text: str, look: dict) -> str:
    """Stage-file text with the road and roadside choices set (keys of `look` as read_look gives them; the others
    stay). [roadside] is written whole, enabled while any kind is on or runs are placed, keeping its other keys;
    road_look ({kind: look}, merged: merge_looks) goes into [install] (the table goes when it has nothing else);
    advanced ({table: {key: value or None}}): set_advanced."""
    from ..process.route_import import replace_blocks

    if "advanced" in look:
        text = set_advanced(text, look["advanced"])
    data = tomllib.loads(text)
    cur = read_look(text)
    cur |= {k: v for k, v in look.items() if k in LOOK_DEFAULTS and k not in ("road_look", "advanced")}
    if "road_look" in look:
        cur["road_look"] = merge_looks(cur["road_look"], look["road_look"])
    blocks = {}
    if any(k in look for k in ROADSIDE_TOGGLES) or "roadside" in data:
        rs = dict(data.get("roadside") or {})
        kinds = {k: bool(cur[k]) for k in ROADSIDE_TOGGLES}
        rs.update(enabled=any(kinds.values()) or bool(rs.get("runs")), **kinds)
        blocks["roadside"] = roadside_block(rs)
    if "road_lines" in look:  # [road_lines] enabled, its other keys kept (written whole only when it changes)
        rl = dict(data.get("road_lines") or {})
        if bool(rl.get("enabled", True)) != bool(cur["road_lines"]) or "road_lines" in data:
            rl["enabled"] = bool(cur["road_lines"])
            blocks["road_lines"] = road_lines_block(rl)
    inst = {k: v for k, v in (data.get("install") or {}).items() if k != "road_look"}
    if cur["road_look"]:
        inst["road_look"] = cur["road_look"]
    blocks["install"] = install_block(inst)
    return replace_blocks(text, blocks)


def read_scenery(text: str) -> dict:
    """A stage file's [scenery] choices (the app's Terrain step), every key filled with its default."""
    try:
        return SceneryConfig(**(tomllib.loads(text).get("scenery") or {})).model_dump()
    except ValueError as e:
        raise StageError(f"[scenery]: {e}") from None


def set_scenery(text: str, change: dict) -> str:
    """Stage-file text with [scenery] keys changed (enabled, trees, buildings, max_distance_m, clearance_m; the others
    stay). Checked as the build checks them: e.g. a clearance under 0.30 m is refused."""
    from ..process.route_import import replace_blocks

    unknown = set(change) - set(SceneryConfig.model_fields)
    if unknown:
        raise StageError(f"[scenery]: unknown keys {sorted(unknown)}")
    cur = read_scenery(text) | change
    try:
        cur = SceneryConfig(**cur).model_dump()
    except ValueError as e:
        raise StageError(f"[scenery]: {e}") from None
    block = (
        "[scenery]  # trees and buildings from the LiDAR, placed beside the road (docs/stage-format.md)\n"
        + "".join(f"{k} = {('true' if v else 'false') if isinstance(v, bool) else repr(v)}\n" for k, v in cur.items())
        + "\n"
    )
    return replace_blocks(text, {"scenery": block})


def install_block(inst: dict) -> str:
    """The [install] table's text from its keys ("" when none: the table goes)."""
    if not inst:
        return ""
    head = (
        "# How 8 · Install builds the mod: the road's look in the game per surface kind\n"
        "# (2 · Terrain's and 8 · Install's Road look; docs/stage-format.md)\n"
    )

    def lit(v) -> str:
        if isinstance(v, dict):  # an inline table
            return "{ " + ", ".join(f"{k} = {lit(x)}" for k, x in v.items()) + " }" if v else "{}"
        return json.dumps(v)

    return head + "[install]\n" + "".join(f"{k} = {lit(v)}\n" for k, v in inst.items()) + "\n"


def _follow_stage_id(f: Path, old_id: str, new_id: str) -> list[str]:
    """After a stage's id changed (its file `f` already where it now is): a Stage IR id that was the stage id becomes
    the new one (its folders in <stage>/stage_ir/ renamed), and the stage id in its pacenote files and in 7 · Menu's
    draft (its art not saved yet) too. Its build folder moved with the stage folder. Returns what changed."""
    import json

    from .. import menu_pictures
    from ..process.route_import import set_keys

    text = f.read_text(encoding="utf-8")
    ir = tomllib.loads(text).get("export", {}).get("stage_ir", {}).get("id")
    if ir == old_id:  # the Stage IR id followed the stage id: it still does (a new stage in the game)
        f.write_text(set_keys(text, "export.stage_ir", {"id": new_id}), encoding="utf-8", newline="\n")
        irs = f.parent / IR_DIR
        for d in sorted(irs.glob(f"{old_id}*")) if irs.is_dir() else []:  # the IR and its variants
            if d.is_dir() and (d.name == old_id or d.name.startswith(old_id + "_")):
                d.rename(irs / (new_id + d.name[len(old_id) :]))
    for pn in sorted(f.parent.glob(f"{f.stem}.pacenotes*.json")):
        if json.loads(pn.read_text(encoding="utf-8")).get("stage") == old_id:
            text = pn.read_text(encoding="utf-8").replace(f'"stage": "{old_id}"', f'"stage": "{new_id}"')
            pn.write_text(text, encoding="utf-8", newline="\n")
    menu_pictures.draft_follow(project_of(f), old_id, new_id)
    return [f"{old_id} -> {new_id}"]


def move_stage(old_id: str, new_id: str) -> list[str]:
    """Rename a stage within its project (its code changed: SS1 to SS4): its folder <stage>/ and the files in it that
    belong to it (<stage>.toml, <stage>.pacenotes*.json, <stage>.art.png) take the new name, its build folder moves
    with it (nothing fetched again), and its Stage IR id and pacenote files follow (_follow_stage_id). Nothing moves
    when the new stage folder is there already."""
    src = stage_path(old_id)
    if src is None:
        raise StageError(f"no stage file for {old_id}")
    project = project_of(src)
    loc = project.name
    if not new_id.startswith(loc + "_") or len(new_id) == len(loc) + 1:
        raise StageError(f"{new_id!r} is not a stage of the location {loc!r}")
    stem = new_id[len(loc) + 1 :]
    folder = project / stem
    if folder.exists():
        raise StageError(f"{folder} is there already: the stage {old_id!r} cannot become {new_id!r}")
    side = [x for x in src.parent.iterdir() if x.is_file() and x.name.startswith(src.stem + ".")]
    for x in side:  # the stage file too
        x.rename(x.with_name(stem + x.name[len(src.stem) :]))
    src.parent.rename(folder)
    return [f"{src.stem}/ -> {stem}/"] + _follow_stage_id(folder / f"{stem}.toml", old_id, new_id)


def move_location(old: str, new: str, name: str | None = None) -> list[str]:
    """Rename a location: its project folder <old>/ becomes <new>/ (beside it), and with it every stage id
    (<old>_<stage> to <new>_<stage>), a Stage IR id that was the stage id, the stage id written in the pacenote files,
    the project file (<old>.acrmg, its id and name) and the app's saved route file (<old>.acrmg.kml). The stages'
    build folders move with it (nothing fetched again). Nothing moves when the new folder is there already. Returns
    what moved, one line each."""
    from ..process.route_import import set_keys

    src = project_dir(old)
    dst = src.parent / new
    if not src.is_dir():
        raise StageError(f"no project folder {src}")
    if dst.exists():
        raise StageError(f"{dst} is there already: the location {old!r} cannot become {new!r}")
    stages = sorted(f.stem for sid, f in stage_files().items() if project_of(f) == src)
    src_resolved = src.resolve()
    src.rename(dst)
    done = [f"{src} -> {dst}"]
    paths.moved_project(src_resolved, dst)
    for ext in (PROJECT_SUFFIX, ".acrmg.kml", ".acrmg.kmz"):
        if (dst / f"{old}{ext}").is_file():
            (dst / f"{old}{ext}").rename(dst / f"{new}{ext}")
    loc = location_file(dst)
    if loc.is_file():
        keys = {"id": new, **({"name": name} if name else {})}
        loc.write_text(set_keys(loc.read_text(encoding="utf-8"), "location", keys), encoding="utf-8", newline="\n")
    for s in stages:
        done += _follow_stage_id(dst / s / f"{s}.toml", f"{old}_{s}", f"{new}_{s}")
    return done


def ir_dir(stage: Stage, ir_id: str) -> Path:
    """Where a Stage IR goes: <project>/<stage>/stage_ir/<IR id>/."""
    return stage.path.parent / IR_DIR / ir_id


def build_dir(stage_file: Path) -> Path:
    """A stage's build folder: <project>/<stage>/build/."""
    return stage_file.parent / BUILD_DIR


CACHE_DIR = "_cache"  # in a project folder: what its stages share and the app can make again (not a stage: "_")
LIDAR = "lidar"  # <project>/_cache/lidar/: the point cloud files its stages downloaded, and near/, the points kept
DRAW = "draw"  # <project>/_cache/draw/: the OSM roads fetched for drawing lines (1 · Route)


def project_cache(project: Path, name: str) -> Path:
    """One of a project's caches: <project>/_cache/<name>/. Where an older app kept it, <project>/_<name>/, it is
    moved in the first time (a rename: instant, whatever its size; where both have it, merged as _move_into does),
    with its records in the download record (core/fetched.py), so nothing counts as never fetched. Every reader and
    writer of a cache gets its folder here, so none of them finds the old place first."""
    new = project / CACHE_DIR / name
    old = project / f"_{name}"
    if old.is_dir():
        from . import fetched

        new.parent.mkdir(parents=True, exist_ok=True)
        if new.exists():
            _move_into(old, new)
        else:
            os.replace(old, new)
        fetched.rename_prefix(project, old.name, f"{CACHE_DIR}/{name}")
    return new


def move_caches(project: Path) -> list[str]:
    """An older project's caches (_lidar/, _draw/) into _cache/, as the project opens in the app (so it can say
    so). A build or a fetch from the command line moves each as it first uses it (project_cache). Returns the old folders moved ("_lidar", ...):
    none for a project laid out already."""
    moved = [f"_{name}" for name in (LIDAR, DRAW) if (project / f"_{name}").is_dir()]
    for name in (LIDAR, DRAW):
        project_cache(project, name)
    return moved


def caches_moved_notice(moved: list[str]) -> str:
    """What the app says when a project's caches moved as it opened (move_caches)."""
    old = " and ".join(f"{m}/" for m in moved)
    return (
        f"This project's downloaded data ({old}) moved into its _cache/ folder, where ACR Map Generator keeps it from "
        "0.8.0 on: nothing is downloaded again. An app older than 0.8.0 opening this project would not find it and "
        "would download it again."
    )


def lidar_dir(project: Path) -> Path:
    """A project's shared point cloud downloads: <project>/_cache/lidar/."""
    return project_cache(project, LIDAR)


def pointcloud_cache(area: Area) -> Path:
    """Where the point cloud files are downloaded to and read from. For a stage (its area's root is its build folder),
    its project's _cache/lidar/, shared by the project's stages: stages that pass near each other read the same 1 km tiles,
    downloaded once. A stage's own cache from before (<build>/pointcloud/cache/) is moved in the first time. Any other
    area (a view): its own pointcloud/cache/."""
    root = area.root
    if root is None or root.name != BUILD_DIR:
        d = area.kind_dir("pointcloud") / "cache"
        d.mkdir(exist_ok=True)
        return d
    shared = lidar_dir(root.parent.parent)
    shared.mkdir(parents=True, exist_ok=True)
    _move_into(root / "pointcloud" / "cache", shared)
    return shared


def _move_into(old: Path, shared: Path) -> None:
    """Every file of `old` into `shared` (the same name; a folder into its namesake); where `shared` has the file
    already, the bigger of the two is kept (a download cut short is the smaller). `old` is removed after."""
    if not old.is_dir():
        return
    for f in old.iterdir():
        dst = shared / f.name
        if f.is_dir():
            dst.mkdir(exist_ok=True)
            _move_into(f, dst)
        elif f.suffix == ".part" and dst.with_suffix("").exists():  # what is left of a download the shared one has
            f.unlink()
        elif not dst.exists() or f.stat().st_size > dst.stat().st_size:
            os.replace(f, dst)
            part = dst.with_name(dst.name + ".part")
            if part.exists():  # the whole file is here now: what was left of another download of it goes
                part.unlink()
        else:
            f.unlink()
    try:
        old.rmdir()
    except OSError:
        pass


def _beside(stage_id: str, suffix: str) -> Path:
    f = stage_file_for(stage_id)
    return f.with_name(f"{f.stem}{suffix}")


def pacenotes_path(stage_id: str) -> Path:
    """The stage's pacenote edits, beside its stage file: <stage>.pacenotes.json, the ones in use (the app's
    Pacenotes step writes it). Named versions an earlier app kept beside it (<stage>.pacenotes.<name>.json) are
    left alone and not read."""
    return _beside(stage_id, ".pacenotes.json")


def pacenotes_draft_path(stage_id: str) -> Path:
    """The pacenote edits not saved yet (the app's Pacenotes step writes each change here; Save turns them into a named
    version and the ones in use): <stage>.pacenotes.~draft.json. The build does not read it."""
    return _beside(stage_id, ".pacenotes.~draft.json")


def read_pacenotes_file(path: Path) -> dict | None:
    """A pacenotes file (schema acrmg/pacenotes) as a dict, or None without that file."""
    import json

    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "acrmg/pacenotes":
        raise StageError(f"{path}: not a pacenotes file (schema acrmg/pacenotes)")
    return data


def read_pacenote_edits(stage_id: str) -> list[dict] | None:
    """The edits of the stage's <stage>.pacenotes.json, or None without that file."""
    data = read_pacenotes_file(pacenotes_path(stage_id))
    return None if data is None else data.get("edits", [])


def list_stages() -> list[str]:
    return sorted(stage_files())


class StageError(ValueError):
    pass


@lru_cache(maxsize=8)
def _toml_kept(text: str) -> bytes:
    return pickle.dumps(tomllib.loads(text))


def _toml(text: str) -> dict:
    """tomllib.loads, the last texts kept: an edit in the app reads the same stage file and draft several times over, and
    a copy of what was read takes a tenth of reading it. The caller's own: it may change it."""
    return pickle.loads(_toml_kept(text))


def parse_stage(text: str, source: str = "<string>", location: dict | None = None) -> StageConfig:
    """Parse and validate stage TOML text. `location`: the [location] of its project file, which the stage
    takes (a stage file of its own [location] must agree with it). Raises StageError with readable messages."""
    try:
        raw = _toml(text)
    except tomllib.TOMLDecodeError as e:
        raise StageError(f"{source}: TOML syntax: {e}") from None
    if location is not None:
        own = raw.get("location")
        if own is not None and own != location:
            raise StageError(f"{source}: its [location] differs from the project file's; keep one")
        raw["location"] = location
    todo = [k for k, v in _walk(raw) if isinstance(v, str) and "TODO" in v]
    if todo:
        raise StageError(f"{source}: fill in the TODO values: {', '.join(todo)}")
    try:
        return StageConfig.model_validate(raw)
    except ValidationError as e:
        lines = [f"{source}: {len(e.errors())} problem(s)"]
        for err in e.errors():
            loc = ".".join(str(x) for x in err["loc"])
            lines.append(f"  {loc}: {err['msg']}")
        raise StageError("\n".join(lines)) from None


def _walk(d, prefix=""):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from _walk(v, f"{prefix}{k}.")
    elif isinstance(d, list):
        for i, v in enumerate(d):
            yield from _walk(v, f"{prefix}{i}.")
    else:
        yield prefix.rstrip("."), d


_EDIT = threading.Lock()  # stage-file edits from the app (any step), one at a time


def edit_stage_file(path: Path, change) -> None:
    """The stage file rewritten by change(text) -> text, checked first: it must still load. One edit at a time, from
    whichever step of the app: two quick ones (two tick boxes, or Terrain's road look and Install's) would otherwise
    both read the file and the second undo the first."""
    with _EDIT:
        text = change(path.read_text(encoding="utf-8"))
        parse_stage_file(text, path)  # never leave a stage file that does not load
        path.write_text(text, encoding="utf-8", newline="\n")


# --- the Terrain step's choices not saved yet: a draft beside the stage file, into it on Save ---
TERRAIN_TABLES = (
    "roadside",
    "road_lines",
    "scenery",
    "native_ground",
    "planting",
    "rally",
    "variants",  # 1 · Route's: kept with them until Save
    "replay",
)  # the stage file's tables the Terrain step edits


def terrain_draft_path(stage_id: str) -> Path:
    """The Terrain step's edits not saved yet (roadside, painted lines, advanced settings, scenery):
    <stage>.terrain.~draft.toml, the stage file as edited. Save puts its TERRAIN_TABLES into the stage file; the build
    does not read it."""
    return _beside(stage_id, ".terrain.~draft.toml")


def _tables(text: str, names) -> dict[str, str]:
    """The text of each table family in `names` that `text` has ("roadside": [roadside] and [[roadside.runs]])."""
    from ..process.route_import import _blocks

    out: dict[str, str] = {}
    for name, lines in _blocks(text):
        fam = next((n for n in names if name == n or (name or "").startswith(n + ".")), None)
        if fam is not None:
            out[fam] = out.get(fam, "") + "".join(lines)
    return {k: v.strip("\n") + "\n\n" for k, v in out.items()}


def with_terrain(text: str, draft: str) -> str:
    """Stage-file text with the draft's TERRAIN_TABLES (one the draft has not: taken out)."""
    from ..process.route_import import replace_blocks

    new = _tables(draft, TERRAIN_TABLES)
    gone = {k: "" for k in _tables(text, TERRAIN_TABLES) if k not in new}
    return replace_blocks(text, new | gone) if new or gone else text


def accept_coarse(text: str) -> str:
    """Stage-file text with [terrain] coarse = true."""
    from ..process.route_import import _blocks

    line, out, done = "coarse = true             # 5 m terrain where the road has no 50 cm file\n", [], False
    for name, lines in _blocks(text):
        if name == "terrain":
            lines = [ln for ln in lines if not re.match(r"\s*coarse\s*=", ln)]
            at = next(i for i, ln in enumerate(lines) if ln.lstrip().startswith("[")) + 1
            if not lines[at - 1].endswith("\n"):
                lines[at - 1] += "\n"
            lines[at:at] = [line]
            done = True
        out.append("".join(lines))
    return "".join(out) if done else text.rstrip("\n") + "\n\n[terrain]\n" + line


def terrain_text(stage_id: str) -> str:
    """The stage file as the Terrain step shows it: with its draft's tables, when it has one."""
    text = stage_file_for(stage_id).read_text(encoding="utf-8")
    draft = terrain_draft_path(stage_id)
    return with_terrain(text, draft.read_text(encoding="utf-8")) if draft.is_file() else text


def edit_terrain(stage_id: str, change) -> None:
    """A Terrain step's edit, change(text) -> text, into the stage's draft (checked: it must load as a stage file);
    the stage file stays as it is until Save (save_terrain)."""
    path = stage_file_for(stage_id)
    with _EDIT:
        text = change(terrain_text(stage_id))
        parse_stage_file(text, path)
        terrain_draft_path(stage_id).write_text(text, encoding="utf-8", newline="\n")


def save_terrain(stage_id: str) -> bool:
    """The stage's Terrain draft into its stage file (its TERRAIN_TABLES only: the rest of the file is as it is now),
    the draft gone. False without a draft."""
    draft = terrain_draft_path(stage_id)
    if not draft.is_file():
        return False
    edit_stage_file(stage_file_for(stage_id), lambda text: with_terrain(text, draft.read_text(encoding="utf-8")))
    draft.unlink()
    return True


def load_stage_terrain(stage_id: str) -> Stage:
    """load_stage with the Terrain step's choices not saved yet (its draft's tables), for the step's own views."""
    return with_terrain_draft(load_stage(stage_id))


def with_terrain_draft(st: Stage) -> Stage:
    """A stage already read (load_stage) with the Terrain step's choices not saved yet (its draft's tables); itself
    without a draft."""
    from dataclasses import replace as _replace

    if not terrain_draft_path(st.name).is_file():
        return st
    cfg = parse_stage_file(terrain_text(st.name), st.path)
    update = {k: getattr(cfg, k) for k in TERRAIN_TABLES}
    return _replace(st, config=st.config.model_copy(update=update))


def parse_stage_file(text: str, path: Path) -> StageConfig:
    """parse_stage for the text of the stage file at `path`, with its project file's [location]."""
    return parse_stage(text, str(path), read_location(project_of(path)))


def load_stage(name: str) -> Stage:
    path = stage_path(name)
    if path is None:
        raise FileNotFoundError(f"no stage {name!r} in the projects")
    sid = stage_id_of(path)
    if not STAGE_ID.match(sid):
        raise StageError(f"stage id {sid!r} must match {STAGE_ID.pattern}")
    cfg = parse_stage_file(path.read_text(encoding="utf-8"), path)
    side_path = path.with_name(f"{path.stem}.pacenotes.json")
    side = read_pacenotes_file(side_path)  # the pacenote edits beside the stage file take the place of its own
    if side is not None:
        try:
            cfg = cfg.model_copy(
                update={
                    "pacenotes": PacenotesConfig.model_validate({k: side[k] for k in ("edits", "crests") if k in side})
                }
            )
        except ValidationError as e:
            raise StageError(f"{side_path}: {e}") from None
        # a variant's calls changed in the app ("variants": {name: edits}) take the place of its [[variants.pacenotes]]
        mine = side.get("variants") or {}
        if any(v.name in mine for v in cfg.variants):
            try:
                variants = [
                    v.model_copy(update={"pacenotes": [PacenoteEdit.model_validate(e) for e in mine[v.name]]})
                    if v.name in mine
                    else v
                    for v in cfg.variants
                ]
            except ValidationError as e:
                raise StageError(f"{side_path}: variants: {e}") from None
            cfg = cfg.model_copy(update={"variants": variants})
    from .route_store import read_line

    line = tuple(read_line(path.parent))
    t = cfg.terrain
    if t.crs is None:
        from .crs import stage_crs

        t = t.model_copy(update={"crs": stage_crs(*line[0], cfg.location.country)})
    # Envelope in the projected CRS (metres), expanded by the margin, then back to WGS84.
    fwd = Transformer.from_crs("EPSG:4326", t.crs, always_xy=True)
    inv = Transformer.from_crs(t.crs, "EPSG:4326", always_xy=True)
    reach = fetch_line(build_dir(path), [fwd.transform(lon, lat) for lon, lat in line])
    xs, ys = zip(*reach)
    x0, y0, x1, y1 = min(xs) - t.margin, min(ys) - t.margin, max(xs) + t.margin, max(ys) + t.margin
    lons, lats = zip(*(inv.transform(x, y) for x in (x0, x1) for y in (y0, y1)))
    area = Area(
        name=sid,
        title=cfg.stage.title,
        west=min(lons),
        south=min(lats),
        east=max(lons),
        north=max(lats),
        crs=t.crs,
        resolution=t.resolution,
        sources=dict(t.sources),
        root=build_dir(path),
    )
    return Stage(name=sid, config=cfg, area=area, path=path, line=line, reach=tuple(reach))


REACH_M = 10.0  # m: a line that stays this close to the one the data was fetched around fetches nothing again
REACH_FILE = ("reach", "reach.geojson")  # in the build folder: that line (the reach step writes it)


def fetch_line(build: Path, xy: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The line to fetch around (working CRS): the one fetched around before (build/reach/reach.geojson) while the
    line `xy` stays within REACH_M of it, else `xy`."""

    import numpy as np

    f = build.joinpath(*REACH_FILE)
    try:
        old = read_line(f)[:, :2]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return list(xy)
    if len(old) < 2 or _off(np.asarray(xy, dtype=float), old) > REACH_M:
        return list(xy)
    return [(float(x), float(y)) for x, y in old]


def _off(line, ref) -> float:
    """How far (m) the line strays from the polyline ref at most: each of its points, and points every metre between
    them, to the nearest point of ref sampled every half metre."""
    import numpy as np
    from scipy.spatial import cKDTree

    def dense(a, step):
        s = arc_length(a)
        t = np.union1d(s, np.arange(0, s[-1], step))
        return np.column_stack([np.interp(t, s, a[:, 0]), np.interp(t, s, a[:, 1])])

    return float(cKDTree(dense(ref, 0.5)).query(dense(line, 1.0))[0].max())


def new_stage(stage_id: str, location_id: str | None = None) -> Path:
    """Create <project>/<stage>/<stage>.toml from the template (and the project file, with TODOs, when the project
    is new)."""
    from ..native_terrain_texturing import start_text

    if stage_path(stage_id) is not None:
        raise FileExistsError(stage_path(stage_id))
    out = stage_file_for(stage_id, location_id)
    write_location(out.parent.parent, {"id": out.parent.parent.name})
    out.parent.mkdir(parents=True, exist_ok=True)
    text = TEMPLATE.read_text(encoding="utf-8").replace("{{stage_id}}", stage_id)
    text = start_text(text, (read_location(out.parent.parent) or {}).get("country"))
    out.write_text(text, encoding="utf-8", newline="\n")
    return out
