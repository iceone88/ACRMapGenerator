"""What is installed: per stage its ACR id, its Stage IR, and whether it is installed as it is now or out of date (by
its Stage IR's content, not its dates: ir_record, ir_changed; and the builder's, builder_content)."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from pathlib import Path

from .. import logo_style, menu_pictures, weather
from .. import native_terrain_texturing as ntt
from . import folders, stage_spec


def state_problem(work: Path | None = None) -> str | None:
    """Why the install record (state.json) cannot be read, or None (read, or none yet). read_state then gives {} and
    every stage shows as not installed, and the install script stops on it: the Install step lists it as missing."""
    if work is None and folders.work_dir() is None:
        return None
    p = folders.state_path(work)
    if not p.is_file():
        return None
    try:
        json.loads(p.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError) as e:
        return f"{p} cannot be read ({e}): delete it, then install again (the app takes the stages as not installed)"
    return None


def read_state(work: Path | None = None) -> dict:
    if work is None and folders.work_dir() is None:
        return {}  # nothing installed by the app on this PC yet
    p = folders.state_path(work)
    try:
        return json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else {}
    except ValueError:
        return {}


def ir_files(ir: Path) -> dict[str, list[int]]:
    """{file in the Stage IR folder (posix, relative): [size, mtime_ns]}: compared first, so the content is read only
    when a file was written again."""
    out = {}
    for f in sorted(ir.rglob("*")):
        if f.is_file():
            st = f.stat()
            out[f.relative_to(ir).as_posix()] = [st.st_size, st.st_mtime_ns]
    return out


def ir_content(ir: Path, files: dict[str, list[int]] | None = None) -> str:
    """SHA-256 of every file of the Stage IR folder (its path, size and bytes): stage_ir writes the same bytes for the
    same stage (Perafort SS4 written twice: its 93 files the same), so a stage built again unchanged has the same.
    Perafort SS7's 301 MB in 1.2 s."""
    h = hashlib.sha256()
    for rel, (size, _) in (files if files is not None else ir_files(ir)).items():
        h.update(f"{rel}\0{size}\0".encode())
        with open(ir / rel, "rb") as f:
            h.update(hashlib.file_digest(f, "sha256").digest())
    return h.hexdigest()


# What of the builder makes a stage's container (below folders.BUILDER): the same Stage IR and spec built with another of
# these may come out different. Not its docs, launcher or the DR2 tools.
BUILDER_SOURCES = (
    "config/*.toml",
    "mods/additive/build.ps1",
    "mods/common/vanilla.ps1",
    "mods/stage/build.ps1",
    "scripts/gen-ir-spec.ps1",
    "scripts/native-ground-lib.ps1",
    "tools/Directory.Build.props",
    "tools/acr-additive/*.cs*",
    "tools/acr-ref/*.cs*",
)
BUILDER_OTHER = ("config/launcher.toml", "config/stages.toml", "config/track-names.toml")  # DR2's stages


def builder_content() -> str:
    """SHA-256 of the builder's BUILDER_SOURCES (their paths and text, whatever their line ends: a clone's may be
    CRLF), about 100 small files: kept with each installed stage, so that one built with another builder is known."""
    h = hashlib.sha256()
    files = {f.relative_to(folders.BUILDER).as_posix(): f for g in BUILDER_SOURCES for f in folders.BUILDER.glob(g)}
    for rel in sorted(files.keys() - set(BUILDER_OTHER)):
        h.update(f"{rel}\0".encode() + files[rel].read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def builder_changed(acr: str, work: Path, now: str) -> bool:
    """Whether the installed container was built with another builder than now's (builder_content): one installed before
    the builder was recorded was, or may have been."""
    try:
        rec = json.loads((folders.content_dir(work) / f"{acr.lower()}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return rec.get("builder") != now


def _write_record(path: Path, ir: Path, files: dict[str, list[int]], content: str, builder: str | None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    rec = {"ir": str(ir.resolve()), "content": content, "builder": builder, "files": files}
    tmp.write_text(json.dumps(rec), encoding="utf-8")
    os.replace(tmp, path)


def ir_record(ir: Path, acr: str, work: Path) -> Path:
    """The Stage IR's content, and the builder's, as a container is built from them, in content_dir as <acr id>.pending.json (jobs.keep_spec
    makes it the installed one with the spec)."""
    files = ir_files(ir)
    out = folders.content_dir(work) / f"{acr.lower()}.pending.json"
    _write_record(out, ir, files, ir_content(ir, files), builder_content())
    return out


def ir_changed(ir: Path, acr: str, work: Path, installed_at: float) -> bool:
    """Whether the Stage IR is not the one the installed container was built from: its content (ir_record), read again
    only when a file's size or date changed (and those then recorded, so the next look reads nothing). Without a
    record (installed before it was kept), whether stage.json is newer than the container."""
    rec_path = folders.content_dir(work) / f"{acr.lower()}.json"
    try:
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rec = None
    if not rec or Path(rec.get("ir", "")) != ir.resolve():
        return (ir / "stage.json").stat().st_mtime > installed_at
    files = ir_files(ir)
    if files == rec.get("files"):
        return False
    content = ir_content(ir, files)
    if content != rec.get("content"):
        return True
    try:  # the same content written again: its new dates, so the next look reads nothing
        _write_record(rec_path, ir, files, content, rec.get("builder"))
    except OSError:
        pass
    return False


def installed_with(work: Path, log: Callable[[str], None]) -> list[Path]:
    """The specs to install: each one whose container is built. A spec without one (left from a build by hand, never
    built) is left out, said in the log."""
    out = []
    for f in sorted(folders.specs_dir(work).glob("*.json")):
        key = f.stem.lower()
        if folders.container(key, folders.dist_dir(work)).is_file():
            out.append(f)
        else:
            log(f"  {f.name}: no container built for it ({folders.dist_dir(work)}): left out of the install")
    return out


def old_named(work: Path | None = None) -> list[str]:
    """The ACR ids of the stages the app built before every id started with AcrMg (folders.ROW_PREFIX; 0.10.0 and
    before): specs in specs_dir of the app's own (their Level under /Game/AcrMg/, folders.CONTENT_ROOT) whose Id or
    location row does not (an old Id may start with AcrMg by chance: location "acr", stage "mg_x"). Their rows can clash with another stage tool's, and every install would put them in the game again beside the
    new ones, so they are taken out before anything is installed (#433). A spec that does not load, or that is not of
    the app's (written by hand with the builder), is not one."""
    work = work or folders.work_dir()
    if work is None or not folders.specs_dir(work).is_dir():
        return []
    old = []
    for f in sorted(folders.specs_dir(work).glob("*.json")):
        try:
            spec = json.loads(f.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        acr, level = str(spec.get("Id") or ""), str(spec.get("Level") or "")
        row = str((spec.get("Location") or {}).get("Row") or "")
        ours = acr and level.startswith(f"/Game/{folders.CONTENT_ROOT}/")
        if ours and not (acr.startswith(folders.ROW_PREFIX) and row.startswith(folders.ROW_PREFIX)):
            old.append(acr)
    return old


def lost_stages(work: Path | None = None, keep: set[str] = frozenset()) -> list[dict]:
    """The stages installed whose Stage IR is gone (the stage or its project deleted or moved): {id, ir}, its ACR id and
    where its Stage IR was. `keep`: the ACR ids (lowercase) not looked at."""
    work = work or folders.work_dir()
    if work is None:
        return []  # nothing installed by the app on this PC yet
    lost = []
    for f in installed_with(work, lambda line: None):
        if f.stem.lower() in keep:
            continue
        try:
            spec = json.loads(f.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        ir = Path(spec.get("IrDir") or "")
        if not (ir / "stage.json").is_file():
            lost.append({"id": spec.get("Id") or f.stem, "ir": str(ir)})
    return lost


def menu_location(location: dict, options: dict, rows: dict) -> dict:
    """The location the stages are listed under in the game's menu: its name (up to the first comma, as gen-ir-spec.ps1
    takes it), its row, its country and the surfaces of its stages (rows: stage_states')."""
    return {
        "name": stage_spec.menu_name(location),
        "row": options.get("location_row") or "",
        "country": options.get("country") or "",
        "surfaces": sorted({r["surface"] for r in rows.values() if r.get("surface")}),
        "weather": options.get("weather") or "",
        "logo_style": options.get("logo_style") or "",
    }


def _own_logo(location_id: str) -> Path | None:
    """The location's own logo.png (logo_style.own_logo), None without one or without a saved project."""
    from ..core import stage as stage_mod

    try:
        project = stage_mod.project_dir(location_id)
    except Exception:  # noqa: BLE001 - no project folder for this id: no own logo
        return None
    return logo_style.own_logo(project) if stage_mod.is_project(project) else None


def _part_files(location_id: str) -> dict[str, Path | None]:
    """The project's own images of the car's plates (logo_style.part_file), None each without one."""
    from ..core import stage as stage_mod

    try:
        project = stage_mod.project_dir(location_id)
    except Exception:  # noqa: BLE001 - no project folder for this id
        return dict.fromkeys(logo_style.PARTS)
    ok = stage_mod.is_project(project)
    return {p: logo_style.part_file(project, p) if ok else None for p in logo_style.PARTS}


def part_changed(loc: dict, part: str, own: Path | None, args: str) -> bool:
    """Whether the installed spec's Location.Plate shows another image than the project's own
    <part>.png (None: the style's banner), or shows it another way (args: spec_options' <part>_options)."""
    got = loc.get(part.capitalize()) or {}
    if own is None:
        return bool(got.get("Png"))
    if not got.get("Png"):
        return True
    have = {k: v for k, v in got.items() if k != "Png"}
    if have != logo_style.part_spec(args):
        return True
    try:
        return Path(got["Png"]).read_bytes() != own.read_bytes()
    except OSError:
        return True


def logo_changed(loc: dict, own: Path | None, options: dict | None = None) -> bool:
    """Whether the installed spec's Location shows another logo than the location's own logo.png (own, None: the
    generated plate): one put in or taken away since, another image (the spec's LogoPng is the Stage IR's copy), or
    shown another way (options: spec_options' logo_frame, logo_tag, logo_style, logo_zoom, logo_x, logo_y and
    logo_background)."""
    if loc.get("Logo"):  # a vanilla logo row, given by hand: not the app's
        return False
    png = loc.get("LogoPng")
    if own is None:
        return bool(png)
    if not png:
        return True
    if options is not None:
        frame = bool(options.get("logo_frame", True))
        if bool(loc.get("LogoFrame")) != frame:
            return True
        if frame:
            tag = loc.get("LogoTag", True) is not False
            if tag != bool(options.get("logo_tag", True)):
                return True
            if (loc.get("LogoStyle") or logo_style.DEFAULT) != (options.get("logo_style") or logo_style.DEFAULT):
                return True
            if (loc.get("LogoBackground") or "").lower() != (options.get("logo_background") or ""):
                return True
            text = bool(options.get("logo_text"))
            if bool(loc.get("LogoText")) != text or (
                text and loc.get("LogoTextColour", "white") != options.get("logo_text_colour", "white")
            ):
                return True
            if text and abs(float(loc.get("LogoTextOffsetY", 0)) - float(options.get("logo_text_y", 0))) > 1e-6:
                return True
            for spec, key, default in (
                ("LogoZoom", "logo_zoom", 1),
                ("LogoOffsetX", "logo_x", 0),
                ("LogoRotate", "logo_rotate", 0),
                ("LogoOffsetY", "logo_y", 0),
            ):
                if abs(float(loc.get(spec, default)) - float(options.get(key, default))) > 1e-6:
                    return True
    try:
        return Path(png).read_bytes() != own.read_bytes()
    except OSError:
        return True


def stage_states(
    stages: list[tuple[str, str]], location_id: str, options: dict, read: dict[str, stage_spec.Read] | None = None
) -> dict:
    """Per stage (label, stage id): its ACR id, its Stage IR and whether it is installed:
    - "no_ir": no Stage IR yet (6 · Build makes it);
    - "none": not installed;
    - "installed": installed from the Stage IR as it is, with these options;
    With "renamed" (the name the Stage IR was built with) when the stage's name changed since: Build again before it
    is installed (stage_spec.renamed).
    - "outdated": installed, but the Stage IR was built again since, the project's name changed, its spec has no sky
      of its own place (installed before the sky followed the stage), a new container was built and not installed
      (an install whose last step failed), the menu's info box changed (the project's description, its author or its
      stages' data credit), or the builder has changed since (an update of the app).
    read: the stages already read by the caller (stage_spec.read_stage); each is read once here otherwise."""
    work, game = folders.work_dir(), folders.game_dir()
    state = read_state(work) if work else {}
    ids = set(state.get("ids") or [])
    mods = folders.mods_dir(game) if game else None
    builder = builder_content()
    own_logo = _own_logo(location_id) if options.get("logo_own", True) else None  # a style picked over it
    part_files = _part_files(location_id)
    out = {}
    for label, sid in stages:
        acr = stage_spec.acr_id(location_id, sid)
        st, error = read[sid] if read and sid in read else stage_spec.read_stage(sid)  # once: the helpers take it
        ir = stage_spec.ir_folder(st) if st is not None else None
        row: dict = {"acr_id": acr}
        if ir is not None and (ir / "CREDITS.md").is_file():  # Build's; the installed copy (credits) comes first
            row["ir_credits"] = True
        if error:
            row["error"] = error
        head = stage_spec.ir_head(ir) if ir is not None else None
        if head:  # what the menu shows of it
            row["name"], row["surface"] = head["name"], head["surface"]
            if st is not None and (old := stage_spec.renamed(st, head["name"])):
                row["renamed"] = old  # the game would list a stage the project no longer has: Build again
                row["name"] = stage_spec.stage_name(st) or head["name"]
            if head["length_m"] is not None:
                row["length_km"] = round(head["length_m"] / 1000, 2)
            w = head.get("start_width_m")
            if w is not None and w < stage_spec.start_min_width():  # the game may not start it (#90)
                row["start_narrow_m"] = w
                if head.get("start_width_of"):  # a variant's start (export/variants.py)
                    row["start_narrow_of"] = head["start_width_of"]
        # its road's look per surface, the ground in the game's own textures ([native_ground], when on), the game's
        # marshals at the start and the stop zone ([rally] marshals; None: not known), its own art and its placement
        # (menu_pictures.for_stage; None: not known). Without a stage file: the defaults; one that does not load: none
        look: dict[str, str] = {}
        native = marshals = art = None
        crowd: str | bool | None = False  # False: unreadable stage; None: known to have no living crowd
        if st is not None:
            look, native = stage_spec.road_look(st), ntt.stage_value(st)
            marshals, art = stage_spec.marshals(st), menu_pictures.for_stage(st)
            crowd = stage_spec.crowd(st)
        elif not error:
            marshals, art, crowd = False, (None, dict(menu_pictures.DEFAULT)), None
        style = stage_spec.road_style(ir, look) if ir is not None else None
        styles = stage_spec.road_styles(ir, look) if ir is not None else None
        # road_look: the look of the IR's surface (an IR from before the looks per stretch), road_looks: every kind's;
        # looks: the IR's stretches' (Install's column)
        row["road_look"], row["road_looks"], row["road_style"] = look.get(row.get("surface"), "auto"), look, style
        row["looks"] = stage_spec.looks_used(ir) if ir is not None else []
        sky = stage_spec.stage_sky(ir, options.get("country")) if ir is not None else None
        if sky:
            row["sky"] = sky
        if options.get("weather"):
            row["weather"] = options["weather"]
        installed = mods is not None and acr in ids and folders.container(acr, mods).is_file()
        if installed:
            at = folders.container(acr, mods).stat().st_mtime
            row["installed_at"] = at
            if folders.credits_file(acr, mods).is_file():  # installed before the credits were written: none
                row["credits"] = True
            row["state"] = "installed"
            why = []
            if ir is not None and ir_changed(ir, acr, work, at):
                why.append("the Stage IR was built again")
            spec = folders.specs_dir(work) / f"{acr.lower()}.json"
            try:
                if spec.stat().st_mtime > at:  # its new container was built, then the install did not finish
                    why.append("built again, not installed yet")
                s = json.loads(spec.read_text(encoding="utf-8-sig"))
                if ir is not None and Path(s.get("IrDir", "")).resolve() != ir.resolve():
                    why.append("another Stage IR")
                loc = s.get("Location") or {}
                if options.get("location_row") and loc.get("Row") != options["location_row"]:
                    why.append("the location row changed")
                if options.get("description") and loc.get("Description") != options["description"]:
                    why.append("the menu's info box changed")
                if (s.get("VisualStyle") or None) != style or (s.get("VisualStyles") or None) != styles:
                    why.append("the road's look changed")
                if not error and not ntt.spec_matches(s, native):
                    why.append("the ground's look changed")
                if options.get("weather") and (s.get("Weather") or weather.TEMPLATE) != options["weather"]:
                    why.append("the weather changed")
                if (
                    loc.get("GenLogo")
                    and options.get("logo_style")
                    and (loc.get("LogoStyle") or logo_style.DEFAULT) != options["logo_style"]
                ):
                    why.append("the logo's style changed")
                if logo_changed(loc, own_logo, options):
                    why.append("the logo changed")
                if loc.get("Template") and not loc.get("Logo"):  # a location of the app's: the cars' rally plates
                    if not loc.get("Plates"):
                        why.append("the cars now carry the location's rally plates")
                    elif (loc.get("PlateBorder", True) is not False) != bool(options.get("plate_border", True)):
                        why.append("the door plate's border changed")
                    elif any(
                        part_changed(loc, p, part_files[p], options.get(f"{p}_options", "")) for p in logo_style.PARTS
                    ):
                        why.append("the rally plates' images changed")
                    elif (
                        options.get("logo_style")
                        and (loc.get("LogoStyle") or logo_style.DEFAULT) != options["logo_style"]
                        and "the logo's style changed" not in why
                    ):
                        why.append("the rally plates' style changed")
                if "EdgePosts" not in s:  # built before the edge posts were off by default: it has them
                    if not options.get("edge_posts"):
                        why.append("the edge posts are now off unless asked for")
                elif bool(s["EdgePosts"]) != bool(options.get("edge_posts")):
                    why.append("the edge posts changed")
                if marshals is not None and bool(s.get("Marshals")) != marshals:  # a spec without: none
                    why.append("the marshals changed")
                if crowd is not False and s.get("Crowd") != crowd:
                    why.append("the living crowd changed")
                if art is not None and menu_pictures.spec_changed(s.get("Menu") or {}, "art", *art):
                    why.append("the stage's menu picture changed")
                if "tile_png" in options and loc.get("Template") and not loc.get("Tile"):  # a location of the app's
                    tile = Path(options["tile_png"]) if options["tile_png"] else None
                    if menu_pictures.spec_changed(loc, "tile", tile, options.get("tile") or {}):
                        why.append("the location's tile changed")
                if "Sky" not in s:  # a country's sky section or the host's: before the sky followed the stage
                    why.append("the sky now follows the stage's place")
                if "ServicePark" not in s:  # built before the service park stood at the start of the road
                    why.append("a service park now stands at the start")
                if ir is not None and builder_changed(acr, work, builder):
                    why.append("the builder was updated")
            except (OSError, ValueError):
                why.append("its spec is gone")
            if why:
                row["state"], row["why"] = "outdated", why
        else:
            row["state"] = "none" if ir else "no_ir"
        out[label] = row
    return out
