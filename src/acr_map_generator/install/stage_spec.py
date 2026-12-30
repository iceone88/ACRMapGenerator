"""A stage's spec for the builder (gen-ir-spec.ps1's arguments): its ACR id and menu row, the sky of its own place,
the weather of its region, its road's look, from its Stage IR."""

from __future__ import annotations

import functools
import json
import math
import re
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING

from .. import logo_style, menu_pictures, weather
from . import folders

if TYPE_CHECKING:
    from ..core.stage import Stage

# A stage as Install and 7 · Menu read it, once per answer to the page (read_stage): its Stage, or None without a stage
# file or when it does not load, with that error.
Read = tuple["Stage | None", "str | None"]

# --- names ---


def _pascal(text: str) -> str:
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return "".join(w[:1].upper() + w[1:] for w in re.split(r"[^A-Za-z0-9]+", t) if w)


def acr_id(location_id: str, stage_id: str) -> str:
    """The stage's ACR row and package name: AcrMg (folders.ROW_PREFIX), then the location's and the stage's names in
    PascalCase, a stage named like a special stage in capitals ("perafort", "perafort_ss1" -> AcrMgPerafortSS1)."""
    rest = stage_id[len(location_id) + 1 :] if stage_id.startswith(location_id + "_") else stage_id
    tail = rest.upper() if re.fullmatch(r"[A-Za-z]{1,4}\d+", rest) else _pascal(rest)
    return folders.ROW_PREFIX + _pascal(location_id) + tail


def location_row(location: dict) -> str:
    """The location's row in the game's menu tables: AcrMg and its menu name in PascalCase ("Corsica" ->
    AcrMgCorsica); "" when the name has no letter or digit to keep, so gen-ir-spec.ps1 stops rather than every such
    project sharing one row."""
    name = _pascal(menu_name(location))
    return folders.ROW_PREFIX + name if name else ""


def menu_name(location: dict) -> str:
    """The location's name in the game's menu: up to the first comma, as gen-ir-spec.ps1 takes it."""
    return (location.get("name") or location.get("id") or "").split(",")[0].strip()


def read_stage(stage_id: str) -> Read:
    """The stage, read from its files, for the helpers below that take it (each takes what it needs of it): (stage,
    None); (None, None) without a stage file; (None, the error) when it does not load, shown on its row."""
    from ..core.stage import load_stage, stage_exists

    try:
        return (load_stage(stage_id), None) if stage_exists(stage_id) else (None, None)
    except Exception as e:  # noqa: BLE001 - a stage file that does not load (or two of one id): shown, the others still are
        return None, str(e)


def spec_options(location: dict, stage_ids: list[str] | None = None, read: dict[str, Read] | None = None) -> dict:
    """The spec options for a project, from its location: the menu row from its name, its country (the legal time
    of the sky's sun, sky_time_zone) and the game region whose weather its stages draw from (weather.region: its
    [location] weather, else by its climate). With its stages (stage_ids, all of the project's): the location's info
    box (credits.menu_text, from the project file and every stage's Stage IR), the same text in every stage's spec,
    since the menu takes a location's text from one of them. read: the stages already read by the caller (read_stage)."""
    out = {
        "location_row": location_row(location),
        "country": (location.get("country") or "").upper(),
        "weather": weather.region(location),
        "logo_style": logo_style.install_style(location),  # the generated logo's, or an own logo's frame
        "logo_own": logo_style.own_used(location),  # an own logo.png used ([location] logo_own)
        # an own logo.png put in the plate ([location] logo_frame), with its ACRMG band (logo_tag)
        **{f"logo_{k}": v for k, v in logo_style.frame_options(location).items()},  # and zoomed and moved in it
        "plate_border": logo_style.plate_border(
            location
        ),  # the door's rally plate banner's border ([location] plate_border)
        **{f"{p}_options": logo_style.part_args(location, p) for p in logo_style.PARTS},  # own images of the plates
        "edge_posts": bool(location.get("edge_posts")),  # the project file's [install] edge_posts
        "tile": menu_pictures.tile_placement(location),  # the location's own tile's crop, with its file below
    }
    if location.get("id"):
        from ..core.stage import is_project, project_dir

        project = project_dir(location["id"])
        hit = menu_pictures.found("tile", project) if is_project(project) else None
        out["tile_png"] = str(hit[0]) if hit else None  # the location's own tile (local/ first); None: the template's
    if stage_ids is not None and location.get("id"):
        from ..core import credits
        from ..core.stage import project_dir

        attributions: list[str] = []
        for sid in stage_ids:
            st, _ = read[sid] if read and sid in read else read_stage(sid)  # one that does not load: left out
            ir = ir_folder(st) if st is not None else None
            head = ir_head(ir) if ir is not None else None
            attributions += (head or {}).get("attribution") or []
        out["description"] = credits.menu_text(project_dir(location["id"]), attributions)
    return out


# --- the sky: the sun of the stage's own place (the builder's gen-ir-spec.ps1 writes the spec's Sky) ---

SKY_DAY = 15  # the builder's sky date: 15 July 2025, 15 January south of the equator (gen-ir-spec.ps1)


@functools.lru_cache(maxsize=64)
def _ir_head(path: str, mtime: float) -> dict:
    """What install needs of a Stage IR's stage.json (read once per version of the file): its name, length, location,
    menu surface, start and data credit."""
    from ..core.stage import CATEGORY

    d = json.loads(Path(path).read_text(encoding="utf-8"))
    loc = d.get("location") or {}
    gravel: dict[str, float] = {}  # metres of each gravel surface: the longest one picks the road's look (auto)
    kinds: dict[str, float] = {}  # metres of each surface kind (Tarmac, Gravel, Snow): one road look each
    # metres of each (kind, style) the stretches have: a Stage IR with a look per stretch (its segments' "style")
    styles: dict[tuple[str, str | None], float] = {}
    per_stretch = False
    for seg in d.get("surface_segments") or []:
        name = str(seg.get("surface") or "")
        metres = float(seg.get("to", 0)) - float(seg.get("from", 0))
        if name.startswith("Gravel"):
            gravel[name] = gravel.get(name, 0.0) + metres
        if CATEGORY.get(name):
            kinds[CATEGORY[name]] = kinds.get(CATEGORY[name], 0.0) + metres
            key = (CATEGORY[name], seg.get("style") or None)
            styles[key] = styles.get(key, 0.0) + metres
        per_stretch |= "style" in seg
    return {
        "gravel": max(gravel, key=gravel.get) if gravel else "",
        "styles": styles if per_stretch else None,
        "kinds": kinds,
        "name": d.get("name") or "",
        "length_m": d.get("length_m"),
        "location": loc.get("name") or "",
        "country": loc.get("country") or "",
        "surface": loc.get("surface") or "",
        "start_geo": (d.get("coordinates") or {}).get("start_geo"),
        "attribution": [str(a) for a in (d.get("sources") or {}).get("attribution") or [] if a],  # the info box
        # the road's narrowest width 30 m either side of the start line (export/stage_ir.py start_check): the narrowest
        # start of the stage and its variants, and which variant's it is ("": the full stage's)
        **_narrowest_start(Path(path).parent, d),
    }


def _start_width(d: dict) -> float | None:
    return ((d.get("validation") or {}).get("start_line") or {}).get("width_m")


def _narrowest_start(ir: Path, d: dict) -> dict:
    """The narrowest start of a Stage IR and its variants (export/variants.py: each its own start): {start_width_m,
    start_width_of: the variant's label, "" for the full stage}."""
    best = {"start_width_m": _start_width(d), "start_width_of": ""}
    for v in d.get("variants") or []:
        try:
            w = _start_width(json.loads((ir / v["file"]).read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if w is not None and (best["start_width_m"] is None or w < best["start_width_m"]):
            best = {"start_width_m": w, "start_width_of": str(v.get("label") or v.get("name") or "")}
    return best


def start_min_width() -> float:
    """The road's width the start needs (export/stage_ir.py START_MIN_WIDTH): Wales' stages average 4.5 m
    (DT_TracksVariants AverageRoadWidness), and a start narrower than that did not start in the game (#90)."""
    from ..export.stage_ir import START_MIN_WIDTH  # numpy, scipy: only when asked

    return START_MIN_WIDTH


def ir_head(ir: Path) -> dict | None:
    """The Stage IR's name, length, location, menu surface, start and data credit; None when it cannot be read."""
    f = Path(ir) / "stage.json"
    try:
        return _ir_head(str(f), f.stat().st_mtime)
    except (OSError, ValueError):
        return None


# --- the road's look: config/visuals.toml [textured.<style>] (core.stage.ROAD_LOOKS) ---


def road_look(st: Stage) -> dict[str, str]:
    """The stage file's [install] road_look: {surface kind: look} (core.stage.ROAD_LOOKS; a kind left out: auto). A
    copy: the row that shows it is not the stage's."""
    return dict(st.config.install.road_look)


def marshals(st: Stage) -> bool:
    """The stage file's [rally] marshals, with the rally day on (core.rally.marshals_on): the builder puts the game's
    own marshals at the start and the stop zone (gen-ir-spec.ps1 -Marshals, a prototype). Read at the install: it is not
    in the Stage IR."""
    from ..core.rally import marshals_on

    return marshals_on(st.config.rally)


def crowd(st: Stage) -> str | None:
    """The season for the stage's living spectators, or None for no placed spectators / still figures."""
    from ..core.rally import living_crowd_on
    from ..core.stage import on_snow

    if not living_crowd_on(st.config.rally):
        return None
    if on_snow(st):
        return "winter"
    return "summer" if weather.region(st.config.location.model_dump()) == "Greece" else "autumn"


def set_road_look(stage_id: str, kind: str, look: str) -> None:
    """Keep the road's look for one surface kind (Tarmac, Gravel, Snow) in the stage file's [install] (auto: the kind
    goes), as 2 · Terrain writes it; the other kinds' stay."""
    from ..core.stage import edit_stage_file, merge_looks, set_look, stage_file_for

    try:
        merge_looks({}, {kind: look})
    except Exception as e:  # noqa: BLE001 - a StageError: said as a ValueError, as before
        raise ValueError(f"road look: {e}") from None
    # through the app's one stage-file lock: Terrain writes the same file (its road look, the roadside, the scenery)
    edit_stage_file(stage_file_for(stage_id), lambda text: set_look(text, {"road_look": {kind: look}}))


def road_style(ir: Path, look: dict[str, str] | str | None = None) -> str | None:
    """The builder's road style for a stage (gen-ir-spec.ps1 -VisualStyle): the road's main look. A Stage IR with a
    look per stretch (its segments' "style"): the style most of the IR's surface (its menu category) is drawn with;
    the other stretches are drawn with their own (the builder reads them from the IR). An older one: the look chosen
    for its surface (look: {kind: look}, core.stage.ROAD_LOOKS). Without either, by its surface (a gravel stage mostly
    GravelFine: gravel_fine); None: by the menu surface (the builder's own: Monte Carlo's asphalt, Hafren's gravel)."""
    from ..core.stage import ROAD_LOOKS, road_looks_of

    head = ir_head(ir) or {}
    surface = head.get("surface")
    if head.get("styles") is not None:
        mine = {st: m for (kind, st), m in head["styles"].items() if kind == surface}
        style = max(mine, key=mine.get) if mine else None
        if style:
            return style
    else:
        looks = road_looks_of(look) if not isinstance(look, dict) else look
        chosen = ROAD_LOOKS.get(looks.get(surface, "auto"), {}).get(surface)
        if chosen:
            return chosen[0]
    return "gravel_fine" if surface == "Gravel" and head.get("gravel") == "GravelFine" else None


def looks_used(ir: Path) -> list[dict]:
    """The looks a Stage IR's road is drawn with, most of the road first: [{kind, style, look, text, km}] (style, look
    None: the kind's own; text: what it looks like, core/surfaces.py ROAD_LOOKS); [] for an IR from before the looks per
    stretch."""
    from ..core.surfaces import ROAD_AUTO, ROAD_LOOKS

    styles = (ir_head(ir) or {}).get("styles")
    if not styles:
        return []
    look = {by[k][0]: key for key, by in ROAD_LOOKS.items() for k in by}
    text = {by[k][0]: by[k][1] for by in ROAD_LOOKS.values() for k in by}
    out = [
        {
            "kind": kind,
            "style": st,
            "look": look.get(st),
            "text": text.get(st, st) if st else f"{kind}: its own ({ROAD_AUTO[kind]})",
            "km": m / 1000,
        }
        for (kind, st), m in styles.items()
    ]
    return sorted(out, key=lambda x: -x["km"])


# a surface kind's road style when its look is auto and it is not the stage's main kind (the builder's own for a
# stage of that kind; snow: Hafren's gravel, as a snow stage gets)
AUTO_STYLE = {"Tarmac": "tarmac", "Gravel": "gravel_hard", "Snow": "gravel_hard"}


def road_styles(ir: Path, look: dict[str, str] | str | None = None) -> str | None:
    """The road's look per surface kind for a mixed road (gen-ir-spec.ps1 -VisualStyles, "Gravel=gravel_elatia"): each
    kind the Stage IR has besides its main one (its menu surface: those stretches keep road_style's), in the look chosen
    for it or the builder's own for that kind (Loutraki's gravel where the stretches are mostly GravelFine). None for a
    road of one kind: the whole road in road_style's look, as before. A Stage IR with a look per stretch: each kind's own
    look, for its stretches without one (the others are drawn with theirs)."""
    from ..core.stage import ROAD_LOOKS, road_looks_of

    head = ir_head(ir) or {}
    if head.get("styles") is not None:
        looks = {}
    else:
        looks = road_looks_of(look) if not isinstance(look, dict) else look
    out = []
    for kind in sorted(head.get("kinds") or {}):
        if kind == head.get("surface"):
            continue
        style = ROAD_LOOKS.get(looks.get(kind, "auto"), {}).get(kind)
        if style:
            out.append(f"{kind}={style[0]}")
        elif kind == "Gravel" and head.get("gravel") == "GravelFine":
            out.append("Gravel=gravel_fine")
        else:
            out.append(f"{kind}={AUTO_STYLE[kind]}")
    return ",".join(out) or None


def start_geo(ir: Path) -> tuple[float, float] | None:
    """The Stage IR's start (lat, lon), None when it has none."""
    geo = (ir_head(ir) or {}).get("start_geo")
    try:
        return float(geo["lat"]), float(geo["lon"])
    except (KeyError, TypeError, ValueError):
        return None


def _deg(text: str, width: int) -> float:
    """A zone.tab coordinate part: +DDMM[SS] (latitude, width 2) or +DDDMM[SS] (longitude, width 3)."""
    d = text[1:]
    v = int(d[:width]) + int(d[width : width + 2]) / 60 + int(d[width + 2 :] or 0) / 3600
    return -v if text[0] == "-" else v


@functools.cache
def _zones() -> list[tuple[str, float, float, str]]:
    """tzdata's zone.tab: (country, lat, lon, zone) of each zone's main place."""
    from importlib.resources import files

    out = []
    for line in (files("tzdata") / "zoneinfo" / "zone.tab").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            cc, coord, zone = line.split("\t")[:3]
            lat, lon = re.fullmatch(r"([+-]\d+)([+-]\d+)", coord).groups()
            out.append((cc, _deg(lat, 2), _deg(lon, 3), zone))
    return out


def sky_time_zone(lat: float, lon: float, country: str | None = None) -> float:
    """The UTC offset (hours) in force at a place on the sky's date, summer time included: the legal time of the
    nearest zone of its country (tzdata's zone.tab; any country's when it lists none), so the game's fixed 15:59 is
    four in the afternoon by the local clock."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    zones = _zones()
    mine = [z for z in zones if z[0] == (country or "").upper()] or zones
    k = math.cos(math.radians(lat))
    zone = min(mine, key=lambda z: (z[1] - lat) ** 2 + ((z[2] - lon) * k) ** 2)[3]
    return datetime(*sky_date(lat), 16, tzinfo=ZoneInfo(zone)).utcoffset().total_seconds() / 3600


def sky_date(lat: float) -> tuple[int, int, int]:
    """The sky's date (year, month, day): a summer day of the hemisphere."""
    return 2025, (7 if lat >= 0 else 1), SKY_DAY


def stage_sky(ir: Path, country: str | None = None) -> dict | None:
    """The sky the builder gives a stage, for the app to show: its start, the date and the UTC offset; None when the
    Stage IR has no start (the host's sky)."""
    geo = start_geo(ir)
    if geo is None:
        return None
    y, m, d = sky_date(geo[0])
    return {"lat": geo[0], "lon": geo[1], "date": f"{y}-{m:02d}-{d:02d}", "utc_offset": sky_time_zone(*geo, country)}


def ir_folder(st: Stage) -> Path | None:
    """The stage's Stage IR (its first variant, the full stage unless the stage file says otherwise), None when not
    built yet."""
    from ..builds.view_cache import ir_paths

    for p in ir_paths(st):
        if p.is_file():
            return p.parent
    return None


def renamed(st: Stage, built: str) -> str | None:
    """The name the Stage IR was built with (built: its `name`) when the stage file's name has changed since, else
    None. The game would show the built one, a stage the project no longer has, so the stage is built again first. A
    part of the stage is built as "<name> (<from>-<to> km)" (export/stage_ir.py)."""
    name = stage_name(st)
    if not name or built == name or built.startswith(f"{name} ("):
        return None
    return built


def stage_name(st: Stage) -> str:
    """The stage file's menu name ([stage] name)."""
    return st.config.stage.name


def spec_args(
    ir: Path,
    acr: str,
    options: dict,
    time_zone: float | None = None,
    style: str | None = None,
    out_dir: Path | None = None,
    styles: str | None = None,
    native: str | None = None,
    marshals: bool = False,
    crowd: str | None = None,
    art: tuple[Path | None, dict] | None = None,
) -> list[str]:
    """gen-ir-spec.ps1's arguments for a stage; time_zone: the legal time of its sky (sky_time_zone); style: its road
    look (road_style); out_dir: where the spec is written (specs_dir); styles: the other surface kinds' looks
    (road_styles); native: its ground in the game's own textures (native_terrain_texturing.stage_value); marshals: the
    game's marshals at the start and the stop zone (marshals); art: the stage's own art and its placement
    (menu_pictures.for_stage). The location's tile is in options (spec_options' tile_png and tile)."""
    args = [
        "-Ir",
        str(ir),
        "-Id",
        acr,
        "-ContentRoot",
        folders.CONTENT_ROOT,
        "-OutDir",
        str(out_dir or folders.specs_dir()),
    ]
    if options.get("location_row"):
        args += ["-LocationRow", options["location_row"]]
    if options.get("description"):
        args.append(
            f"-Description:{options['description']}"
        )  # one argument: a text starting with "-" is not a parameter
    if time_zone is not None:
        args.append(f"-SkyTimeZone:{time_zone:g}")  # one argument: a negative value is not read as a parameter
    if style:
        args += ["-VisualStyle", style]
    if styles:
        args += ["-VisualStyles", styles]
    if native:
        args += ["-NativeGround", native]
    if options.get("weather"):
        args += ["-Weather", options["weather"]]
    if options.get("logo_style"):
        args += ["-LogoStyle", options["logo_style"]]
    if not options.get("logo_own", True):
        args.append("-NoOwnLogo")  # a style picked over the own logo.png
    if options.get("logo_frame", True):  # used only with an own logo
        args += ["-LogoFrame"] + ([] if options.get("logo_tag", True) else ["-LogoNoTag"])
        if options.get("logo_text"):
            args += ["-LogoText", "-LogoTextColour", options.get("logo_text_colour") or "white"]
            if options.get("logo_text_y"):
                args.append(f"-LogoTextOffsetY:{float(options['logo_text_y'])!r}")
        if options.get("logo_background"):
            args += ["-LogoBackground", options["logo_background"]]
        moves = (
            ("logo_zoom", "-LogoZoom", 1),
            ("logo_x", "-LogoOffsetX", 0),
            ("logo_y", "-LogoOffsetY", 0),
            ("logo_rotate", "-LogoRotate", 0),
        )
        for key, arg, default in moves:
            if options.get(key, default) != default:  # one argument: a negative value is not read as a parameter
                args.append(f"{arg}:{float(options[key])!r}")
    if not options.get("plate_border", True):
        args.append("-PlateNoBorder")
    for part, arg in (("plate", "-PlateOptions"),):
        if options.get(f"{part}_options"):  # used only with the project's <part>.png, in the Stage IR's menu/
            args += [arg, options[f"{part}_options"]]
    if "tile_png" in options:  # the project's own tile, or none: the template's even if the Stage IR has a copy
        args += menu_pictures.args(
            "tile", Path(options["tile_png"]) if options["tile_png"] else None, options.get("tile") or {}
        )
    if art is not None:
        args += menu_pictures.args("art", art[0], art[1])
    if options.get("edge_posts"):
        args.append("-EdgePosts")
    if marshals:
        args.append("-Marshals")
    if crowd:
        args += ["-Crowd", crowd]
    args.append("-ReplayCameras")  # always: without it the replay's cameras stay beside the host level's road (#2)
    return args
