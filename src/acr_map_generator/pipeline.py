"""Stage build pipeline: one ordered list of steps, each skipped when its fingerprint is unchanged.

    build("corsica_ss8")            # everything that is out of date
    build(stage_id, targets=["centreline"])            # up to a step (and what it depends on)
    build(stage_id, only=["stage_ir"])                 # just this step, rerun
    status(stage_id)                                   # per step: ok / stale / missing, and why

A step's fingerprint hashes its parameters (from the stage file and the module constants that shape its
output), the fingerprints of the steps it depends on, and, for processing steps, the source of the modules
that compute it. Download steps leave the code out, so editing code never triggers a re-download.
Fingerprints are stored in <stage>/build/manifest.json under "steps".

This module is the programmatic entry point (CLI and a future web API both call it). Progress is reported
through an optional on_event(dict) callback; results are plain dicts.
"""

from __future__ import annotations

import ast
import hashlib
import json
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .core import manifest, registry
from .core import rally as rally_mod
from .core.stage import Stage, ir_dir, load_stage
from .job import Cancelled

PKG = Path(__file__).resolve().parent
Event = Callable[[dict], None]


@dataclass(frozen=True)
class Step:
    name: str
    deps: tuple[str, ...]
    params: Callable[[Stage], dict]  # what shapes the output (besides deps and code)
    run: Callable[[Stage], object]
    outputs: Callable[[Stage], list[Path | None]]  # must all exist for the step to count as done
    # Source files (relative to the package) whose changes invalidate the step. "{kind}": the module of the provider
    # selected for that kind, e.g. "{pointcloud}" -> "sources/pointcloud/ign_lidarhd_copc.py".
    code: tuple[str, ...] = ()
    doc: str = ""
    optional: Callable[[Stage], bool] = field(default=lambda st: True)  # False: step does not apply to this stage
    # (manifest layer, data kind) of a step that downloads through a provider other than its own kind's fetch():
    # when the provider selected now is not the one that made the layer (a country's own data added, or pinned in
    # the stage file), the step is stale, though nothing in its parameters changed.
    source: tuple[str, str] | None = None


def _layer(kind: str) -> Callable[[Stage], list[Path | None]]:
    return lambda st: [manifest.layer_path(st.area, kind)]


def _surface_out(st: Stage) -> list[Path | None]:
    """The surface step's index, or None (built again) when it has no surface names: made by the code before the road
    cells were labelled with their surface (an app still running that code can record it as up to date)."""
    p = manifest.layer_path(st.area, "surface")
    try:
        return [p if p is None or "surfaces" in json.loads(p.read_text(encoding="utf-8")) else None]
    except (OSError, ValueError):
        return [p]


def _fetch(kind: str) -> Callable[[Stage], Path]:
    def run(st: Stage) -> Path:
        p = registry.select(kind, st.area)
        if note := registry.passed_over(kind, st.area):
            print(f"  {note}")
        out = p.fetch(st.area, st.area.kind_dir(kind))
        manifest.record(st.area, p, out)
        return out

    return run


def _area_params(kind: str) -> Callable[[Stage], dict]:
    def params(st: Stage) -> dict:
        a = st.area
        provider = registry.select(kind, a)
        out = {
            "bbox": [round(v, 7) for v in (a.west, a.south, a.east, a.north)],
            "crs": a.crs,
            "res": a.resolution,
            "provider": provider.info.id,
        }
        if getattr(provider, "params", None):  # what the provider fetches (e.g. the OSM road classes)
            out["provider_params"] = provider.params
        out.update(_files_there(st, kind))
        return out

    return params


def _route(st: Stage):
    from .process.route import build_route

    return build_route(st)


def _reach(st: Stage):
    from .process.route import build_reach

    return build_reach(st)


def _terrain(st: Stage) -> Path:
    from .process.shafts import fill_shafts

    _by_hand(st)
    out = _fetch("terrain")(st)
    fill_shafts(st, tiles_too=False)  # the corridor's are fetched later
    return out


def _corridor(st: Stage):
    from .process.corridor import fetch_corridor
    from .process.shafts import fill_shafts

    _by_hand(st)
    out = fetch_corridor(st)
    fill_shafts(st)
    return out


def _by_hand(st: Stage) -> None:
    """Stop a Spain fetch/build where CNIG's 50 cm terrain is missing, unless the user explicitly accepted 5 m."""
    from .core.stage import StageError
    from .process.corridor import BUFFER
    from .sources import cnig

    lacks = cnig.lacks([tuple(p[:2]) for p in st.line], BUFFER, st.area.sources, st.area.root)
    if lacks is None:
        return
    share = f"{max(1, round(lacks * 100))}% of the road"
    if st.config.terrain.coarse:
        print(f"  warning: using Spain's 5 m terrain on {share} of the road where 50 cm files are missing")
        return
    folder = cnig.folder(st.area.root.parent.parent, cnig.TERRAIN)
    raise StageError(
        f"Spain's 50 cm terrain is missing on {share}. Download the CNIG MDT50 sheets and put them in "
        f"{folder}. In Fetch, open 'Files to download' to see the exact sheets, or explicitly choose the 5 m fallback."
    )


def _files_there(st: Stage, kind: str) -> dict:
    """Manual source files that alter the output without changing the provider id."""
    try:
        provider = registry.select(kind, st.area)
    except LookupError:
        return {}
    state = getattr(provider, "state", None)
    return {"files": state(st.area)} if state else {}


def _corridor_params(st: Stage) -> dict:
    from .process import corridor as c
    from .process.junctions import SIDE_BUFFER

    return {
        "res": c.FINE_RES,
        "tile": c.TILE,
        "buffer": c.BUFFER,
        "overlap": c.OVERLAP,
        "side_buffer": SIDE_BUFFER,
        **_files_there(st, "terrain"),
    }


def _canopy(st: Stage):
    from .process.canopy import fetch_canopy

    return fetch_canopy(st)


def _canopy_params(st: Stage) -> dict:
    from .process import canopy as c
    from .process.junctions import SIDE_BUFFER

    return {
        "res": c.RES,
        "tile": c.TILE,
        "buffer": c.BUFFER,
        "provider": _provider(st, "canopy"),
        "side_buffer": SIDE_BUFFER,
    }


def _side_candidates(st: Stage):
    from .process.junctions import build_side_candidates

    return build_side_candidates(st)


def _side_candidates_params(st: Stage) -> dict:
    from .process import junctions as j

    return {"max_m": j.MAX_REACH_M, "off": j.OFF_BY_DEFAULT, "junctions": st.config.junctions.model_dump()}


def _junctions(st: Stage):
    from .process.junctions import build_junctions

    return build_junctions(st)


def _junctions_params(st: Stage) -> dict:
    from .process import junctions as j

    return {
        k: getattr(j, k)
        for k in ("STUB_M", "MAX_REACH_M", "REACH_STEP", "TREES_ACROSS", "TREES_SHARE", "EYE_M", "TARGET_M")
    }


def _pointcloud(st: Stage):
    from .process.pointcloud import fetch_pointcloud

    return fetch_pointcloud(st)


def _pointcloud_params(st: Stage) -> dict:
    from .process import pointcloud as pc

    try:
        density = registry.select("pointcloud", st.area).info.density
    except LookupError:
        density = 0.0
    return {
        "res": pc.cell_size(density),
        "tile": pc.TILE,
        "band": pc.BAND,
        "provider": _provider(st, "pointcloud"),
        **_files_there(st, "pointcloud"),
    }


def _surface(st: Stage):
    from .process.surface import build_surface

    return build_surface(st)


def _surface_params(st: Stage) -> dict:
    from .process import surface as s

    return {
        # the road cells are labelled with the stage file's surfaces: a surface tag moved or removed labels them again
        "route_surface": st.config.route.surface,
        "route_surfaces": [x.model_dump() for x in st.config.route.surfaces],
        **{
            k: getattr(s, k)
            for k in (
                "SEED_M",
                "REF_SIGMA",
                "K_SPREAD",
                "MIN_SPREAD",
                "MAX_MAIN_M",
                "MAX_SIDE_M",
                "CLOSE_M",
                "OPEN_M",
                "FALLBACK_M",
                "FEW_POINTS",
                "LEVEL_SLOPE",
                "LEVEL_DZ",
                "LEVEL_FALL",
            )
        },
    }


def _vista(st: Stage):
    from .process.vista import fetch_vista

    return fetch_vista(st)


def _vista_params(st: Stage) -> dict:
    from .process import vista as v

    return {"margin": v.MARGIN, "res": v.RES}


def _imagery(st: Stage):
    from .process.imagery import fetch_imagery

    return fetch_imagery(st)


def _imagery_params(st: Stage) -> dict:
    from dataclasses import asdict

    from .process import imagery as im

    try:
        res = registry.select("imagery", st.area).info.res
    except LookupError:
        res = 0.0
    out = {
        "tiers": [asdict(t) for t in im.tiers_for(res)],
        "slack": im.FETCH_SLACK,
        "provider": _provider(st, "imagery"),
    }
    if fb := im.fallback(st.area):  # fetched from Sentinel-2 instead: the steps after it are told apart from the
        out["fallback_from"] = fb["failed"]  # national imagery's, so they are made again once it comes
    return out


def _landuse(st: Stage):
    from .process.landuse import fetch_landuse

    return fetch_landuse(st)


def _landuse_params(st: Stage) -> dict:
    from .process import landuse as lu

    out = {
        "provider": _provider(st, "landuse"),
        "params": registry.select("landuse", st.area).params,
        "band": lu.BAND,
        "tile": lu.TILE,
        "square": lu.SQUARE,
    }
    if down := lu.failed(st.area):  # the squares its server did not give: once they come, ground_classes runs again
        out["missing"] = down["missing"]
    return out


def _ground_classes(st: Stage):
    from .process.ground_classes import build_ground_classes

    return build_ground_classes(st)


def _provider(st: Stage, kind: str) -> str | None:
    try:
        return registry.select(kind, st.area).info.id
    except LookupError:
        return None


def _centreline(st: Stage):
    from .process.centreline import extract_centreline

    return extract_centreline(st)


def _scenery(st: Stage):
    from .process.scenery import build_scenery

    return build_scenery(st)


def _scenery_params(st: Stage) -> dict:
    from .process import scenery as sc

    consts = {k: getattr(sc, k) for k in dir(sc) if k.isupper() and isinstance(getattr(sc, k), (int, float, tuple))}
    from .core.road_edges import read_edges

    # the road's edges as drawn by hand narrow or widen the road the cover is sampled beside (export/roadside's
    # process/centreline.centreline_inputs). The far trees: how far the point cloud is read (SceneryConfig.far_m)
    cfg = st.config.scenery
    return {"max_distance_m": cfg.max_distance_m, "cover_band_m": cfg.cover_band_m, "far_trees_m": cfg.far_m,
            "edges": read_edges(st.path), "res": sc._cell(st), **consts,
            "provider": _provider(st, "pointcloud"), "landcover": _provider(st, "landcover"), **_files_there(st, "pointcloud")}  # fmt: skip


def _by_reference() -> bool:
    from .export.scenery import by_reference

    return by_reference()


def _package(st: Stage):
    from .export.package import write_package

    return write_package(st)


def _package_outputs(st: Stage) -> list[Path | None]:
    pkg = st.config.export.package
    return [st.area.data_dir / "package" / pkg.id / "stage.json"] if pkg else []


def _menu_fingerprint(st: Stage) -> dict:
    from .export.menu_images import fingerprint

    return fingerprint(st)


def _stage_ir(st: Stage):
    from .export.stage_ir import export_all

    return export_all(st)


def _stage_ir_outputs(st: Stage) -> list[Path | None]:
    irc = st.config.export.stage_ir
    return [ir_dir(st, irc.variant_id(v)) / "stage.json" for v in irc.variants] if irc else []


def _replay_cameras(st: Stage):
    from .export.replay_cameras import write_all

    return write_all(st)


def _replay_cameras_outputs(st: Stage) -> list[Path | None]:
    from .export.replay_cameras import FILE

    return [stage.parent / FILE for stage in _stage_ir_outputs(st)]  # (the variants' are written with it)


def _stage_params(st: Stage) -> dict:
    """Stage-file content the exports depend on (not the route geometry, which the route step covers), and the road's
    edges drawn by hand (the route file's)."""
    from .core.road_edges import read_edges

    c = st.config
    return {
        "edges": read_edges(st.path),
        "location": c.location.model_dump(),
        "stage": c.stage.model_dump(),
        "surface": c.route.surface,
        "surfaces": [x.model_dump() for x in c.route.surfaces],
        "look": c.route.look,  # the road's look ([install] road_look folded in): each segment's look and style
        "timing": c.timing.model_dump(),
        "pacenotes": c.pacenotes.model_dump(),
        # only with some: a stage without variants keeps its fingerprint, so it is not built again for them
        # their own cameras set by hand are the replay_cameras step's alone
        **({"variants": [v.model_dump(exclude={"replay"}) for v in c.variants]} if c.variants else {}),
    }


def _replay_params(st: Stage) -> dict:
    """The cameras set by hand: [replay], and the variants' own when one has them (a stage without keeps its
    fingerprint)."""
    own = {v.name: v.replay.model_dump() for v in st.config.variants if v.replay is not None}
    return st.config.replay.model_dump() | ({"variants": own} if own else {})


def _code(*groups: tuple[str, ...]) -> tuple[str, ...]:
    """A step's code= from groups of modules, each once (tests/test_pipeline_code.py checks it holds what it runs)."""
    return tuple(dict.fromkeys(f for g in groups for f in g))


# modules the steps share, with what they import (the side roads, the trees over the road and the tile grid are
# read by one another)
ROUTE_CODE = ("process/route.py", "core/curve.py", "core/placement.py")
SIDE_CODE = _code(
    ("process/junctions.py", "process/canopy.py", "process/corridor.py", "core/surfaces.py", "core/raster.py"),
    ROUTE_CODE,
)
CENTRELINE_CODE = _code(
    ("process/centreline.py", "process/road_image.py", "process/imagery.py", "core/road_edges.py"), SIDE_CODE
)

STEPS: list[Step] = [
    # no code= for the shafts filled in it: that would download it again, and the corridor step fills them too
    Step("terrain", (), _area_params("terrain"), _terrain, _layer("terrain"), doc="base DTM for the stage area"),
    Step("roads", (), _area_params("roads"), _fetch("roads"), _layer("roads"), doc="OSM roads for the stage area"),
    Step(
        "route",
        (),
        lambda st: {"line": [[round(c, 7) for c in p] for p in st.line], "length_km": st.config.route.length_km},
        _route,
        _layer("route"),
        code=ROUTE_CODE,
        doc="the stage's line (its route file): the road's centre line",
    ),
    Step(
        "reach",
        (),
        lambda st: {"reach": [[round(c, 2) for c in p] for p in st.reach]},
        _reach,
        _layer("reach"),
        doc="the line the data is fetched around (kept while the line stays within 10 m of it)",
    ),
    Step(
        "side_candidates",
        ("roads", "reach"),
        _side_candidates_params,
        _side_candidates,
        _layer("side_candidates"),
        code=SIDE_CODE,
        doc="side roads that may be kept (the route file's, or OSM's to 200 m)",
    ),
    Step(
        "canopy",
        ("reach", "side_candidates"),
        _canopy_params,
        _canopy,
        _layer("canopy"),
        source=("canopy", "canopy"),
        doc="canopy height along the route and the side roads (road under trees)",
        optional=lambda st: _provider(st, "canopy") is not None,
    ),
    Step(
        "junctions",
        ("terrain", "reach", "side_candidates", "canopy"),
        _junctions_params,
        _junctions,
        _layer("junctions"),
        code=SIDE_CODE,
        doc="the side roads kept: as far as they can be seen (into the woods or out of sight: cut)",
    ),
    Step(
        "corridor",
        ("reach", "junctions"),
        _corridor_params,
        _corridor,
        _layer("terrain_fine"),
        source=("terrain_fine", "terrain"),
        code=("process/shafts.py", "core/tiles.py", "core/raster.py"),
        doc="0.5 m DTM around the route and its side roads",
    ),
    Step(
        "pointcloud",
        ("reach", "canopy", "junctions"),
        _pointcloud_params,
        _pointcloud,
        _layer("pointcloud"),
        code=_code(("process/pointcloud.py", "core/laz.py", "{pointcloud}"), SIDE_CODE),
        doc="LiDAR ground intensity and measured XYZ samples along the route",
        optional=lambda st: _provider(st, "pointcloud") is not None,
    ),
    Step(
        "surface",
        ("terrain", "route", "junctions", "corridor", "pointcloud"),
        _surface_params,
        _surface,
        _surface_out,
        code=("process/surface.py", "core/curve.py", "core/raster.py"),
        doc="road surface as an area, grown from the line and the side roads over the point cloud (first cut)",
        optional=lambda st: _provider(st, "pointcloud") is not None,
    ),
    Step(
        "vista",
        ("reach",),
        _vista_params,
        _vista,
        _layer("terrain_vista"),
        doc="25 m DTM ~5 km around the route",
        source=("terrain_vista", "terrain"),
    ),
    Step(
        "imagery",
        ("reach",),
        _imagery_params,
        _imagery,
        _layer("imagery"),
        doc="aerial imagery tiles around the route (ground colour)",
        optional=lambda st: _provider(st, "imagery") is not None,
    ),
    Step(
        "landuse",
        ("reach",),
        _landuse_params,
        _landuse,
        _layer("landuse"),
        source=("landuse", "landuse"),
        doc="outlines of fields, meadows, forest, yards and wetland around the route (the country's topographic map)",
        optional=lambda st: _provider(st, "landuse") is not None,
    ),
    Step(
        "ground_classes",
        ("reach", "landuse", "imagery"),
        lambda st: {},
        _ground_classes,
        _layer("ground_classes"),
        code=(
            "process/ground_classes.py",
            "process/landuse.py",
            "process/imagery.py",
            "core/land_cover.py",
            "sources/landuse/wfs.py",
            "{landuse}",
        ),
        doc="what the ground beside the road is (field, meadow, forest, ...): the outlines, the fields by the photo",
        optional=lambda st: _provider(st, "landuse") is not None,
    ),
    Step(
        "centreline",
        ("terrain", "route", "corridor", "canopy", "pointcloud", "imagery"),
        lambda st: {"edges_from_imagery": st.config.route.edges_from_imagery},
        _centreline,
        _layer("centreline"),
        code=CENTRELINE_CODE,
        doc="the road's centre line (the stage's line): width, profile, LiDAR suggestion",
    ),
    Step(
        "scenery",
        ("centreline", "junctions"),  # reads the point cloud itself ({pointcloud}), not the pointcloud step's output
        _scenery_params,
        _scenery,
        lambda st: [
            st.area.data_dir / "scenery" / f for f in ("index.json", "trees.json", "buildings.json", "cover.json")
        ],
        code=_code(
            ("process/scenery.py", "{pointcloud}", "{landcover}", "core/laz.py", "process/pointcloud.py"),
            CENTRELINE_CODE,
        ),
        doc="trees and buildings beside the road, found in a classified LiDAR point cloud ([scenery])",
        optional=lambda st: st.config.scenery.enabled and _provider(st, "pointcloud") is not None,
    ),
    Step(
        "package",
        ("terrain", "corridor", "centreline"),
        lambda st: {
            **_stage_params(st),
            "links": [x.model_dump() for x in st.config.links],
            "package": st.config.export.package.model_dump(),
        },
        _package,
        _package_outputs,
        code=_code(
            (
                "export/package.py",
                "export/terrain_mesh.py",
                "export/road_outline.py",
                "export/gltf.py",
                "export/images.py",
                "core/raster.py",
                "core/laz.py",
                "process/pointcloud.py",
            ),
            CENTRELINE_CODE,
        ),
        doc="stage package (glb tiles, spline, metadata)",
        optional=lambda st: st.config.export.package is not None,
    ),
    Step(
        "stage_ir",
        ("terrain", "corridor", "vista", "imagery", "ground_classes", "centreline", "surface", "junctions", "scenery"),
        lambda st: {
            **_stage_params(st),
            "links": [x.model_dump() for x in st.config.links],
            "stage_ir": st.config.export.stage_ir.model_dump(),
            "menu_images": _menu_fingerprint(st),
            "roadside": st.config.roadside.model_dump(),
            "road_lines": st.config.road_lines.model_dump(),
            "scenery": st.config.scenery.model_dump(),
            **({"planting": st.config.planting.model_dump()} if st.config.planting.trees else {}),
            "rally": st.config.rally.model_dump(exclude=set(rally_mod.INSTALL_ONLY)),  # the marshals: the install's
            # the builder places the game's meshes by reference: the scenery's caps (export/scenery.caps)
            "game_mesh_by_reference": _by_reference(),
        },
        _stage_ir,
        _stage_ir_outputs,
        code=_code(
            (
                "export/stage_ir.py",
                "export/variants.py",
                "core/variants.py",
                "core/section.py",
                "export/pacenotes.py",
                "core/pacenote_words.py",
                "process/surface.py",
                "export/roadside.py",
                "core/planting.py",
                "core/rally.py",
                "export/rally.py",
                "export/rally_objects.py",
                "export/mesh_ground.py",
                "export/pebbles.py",
                "export/ir_objects.py",
                "export/road_lines.py",
                "export/scenery.py",
                "export/facades.py",
                "process/scenery.py",
                "process/pointcloud.py",
                "core/laz.py",
                "export/game_assets.py",
                "export/terrain_mesh.py",
                "export/road_outline.py",
                "export/banks.py",
                "export/gltf.py",
                "export/vista.py",
                "export/ground_bake.py",
                "export/land_cover.py",
                "export/menu_images.py",
                "export/difficulty.py",
                "core/raster.py",
                "core/image.py",
                "export/dds.py",
            ),
            CENTRELINE_CODE,
        ),
        doc="Stage IR v2 for the ACR builder",
        optional=lambda st: st.config.export.stage_ir is not None,
    ),
    Step(
        "replay_cameras",
        ("stage_ir",),  # in its folder, which that step makes anew: the two are always of the same stage
        _replay_params,
        _replay_cameras,
        _replay_cameras_outputs,
        code=("export/replay_cameras.py", "export/mesh_ground.py", "core/replay.py"),
        doc="the replay's cameras beside the road, where they see the car",
        optional=lambda st: st.config.export.stage_ir is not None,
    ),
]
BY_NAME = {s.name: s for s in STEPS}
# the app's Fetch (Route): the data a stage needs, fetched around its line, and the centre line measured on it (its
# LiDAR suggestion and the stretches to check, under a second), then the trees and buildings beside it where [scenery]
# is on (the rally day's rules keep clear of them); the build makes the rest (road surface, Stage IR)
FETCH_STEPS = (
    "terrain",
    "roads",
    "route",
    "reach",
    "side_candidates",
    "canopy",
    "junctions",
    "corridor",
    "pointcloud",
    "vista",
    "imagery",
    "landuse",
    "ground_classes",
    "centreline",
    "scenery",
)


_AST_CACHE: dict[tuple[str, float], str] = {}


def _code_hash(files: tuple[str, ...]) -> str:
    """Hash of the modules' syntax trees: formatting and comments do not invalidate a step, code does. Each module's
    tree is hashed once per file version."""
    h = hashlib.sha256()
    for f in files:
        path = PKG / f
        key = (f, path.stat().st_mtime)
        if key not in _AST_CACHE:
            _AST_CACHE[key] = hashlib.sha256(ast.dump(ast.parse(path.read_text(encoding="utf-8"))).encode()).hexdigest()
        h.update(f.encode())
        h.update(_AST_CACHE[key].encode())
    return h.hexdigest()[:16]


def _code_files(st: Stage, step: Step) -> tuple[str, ...]:
    """step.code with each "{kind}" replaced by the selected provider's module (dropped when none covers the stage)."""
    out = []
    for f in step.code:
        if f.startswith("{") and f.endswith("}"):
            try:
                f = registry.module_file(registry.select(f[1:-1], st.area))
            except LookupError:
                continue
        out.append(f)
    return tuple(out)


def _fingerprint(st: Stage, step: Step, recorded: dict) -> str:
    deps = {d: (recorded.get(d) or {}).get("fingerprint") for d in step.deps if BY_NAME[d].optional(st)}
    blob = json.dumps(
        {"params": step.params(st), "deps": deps, "code": _code_hash(_code_files(st, step))},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def source_changed(st: Stage, layer: str, kind: str) -> tuple[str, str] | None:
    """(the provider that made the layer, the one selected now) when they differ, else None. A canopy made from the point
    cloud because the selected one's server failed is not asked for again: it serves as well, and the server is slow."""
    made = manifest.made_by(st.area, layer)
    try:
        now = registry.select(kind, st.area).info.id
    except LookupError:
        return None
    if layer == "canopy" and (manifest.load(st.area)["layers"].get(layer) or {}).get("fallback_from") == now:
        return None
    return (made, now) if made and made != now else None


# the imagery step's reason while its national provider's server failed: run again, it is tried first
FELL_BACK = "made from {made}: {failed} did not answer"


def _imagery_fallback(st: Stage) -> dict | None:
    from .process.imagery import fallback

    return fallback(st.area)


# the landuse step's while its provider's server failed: run again, the squares not there are asked for again. Nothing
# waits for them, so the app does not count it as something to fetch or build (status: "waiting"), and a build runs the
# step only where it is asked for by name (Fetch, --to landuse): each time, it could wait for the server
SERVER_FAILED = "{failed} failed at the last Fetch"


def _waiting(st: Stage, step: Step) -> str | None:
    """Why a step is out of date only because its server failed (landuse), else None."""
    if step.name != "landuse":
        return None
    from .process.landuse import failed

    down = failed(st.area)
    return SERVER_FAILED.format(**down) if down else None


def _state(st: Stage, step: Step, recorded: dict, fps: dict) -> tuple[str, str]:
    """('ok' | 'stale' | 'missing', reason)."""
    rec = recorded.get(step.name)
    outs = step.outputs(st)
    if rec is None or not outs or any(p is None or not Path(p).exists() for p in outs):
        if rec is None and outs and all(p is not None and Path(p).exists() for p in outs):
            return "stale", "outputs exist but were not built by the pipeline"
        return "missing", "never built" if rec is None else "outputs missing"
    if step.source and (changed := source_changed(st, *step.source)):
        return "stale", f"data source changed: {changed[0]} -> {changed[1]}"
    if step.name == "imagery" and (fb := _imagery_fallback(st)):
        return "stale", FELL_BACK.format(**fb)
    if rec.get("fingerprint") != fps[step.name]:
        stale_deps = [d for d in step.deps if d in fps and fps[d] != (recorded.get(d) or {}).get("fingerprint")]
        return "stale", f"inputs changed: {', '.join(stale_deps)}" if stale_deps else "parameters or code changed"
    if why := _waiting(st, step):
        return "stale", why
    return "ok", ""


def _resolve(stage: Stage | str) -> Stage:
    return stage if isinstance(stage, Stage) else load_stage(stage)


def _closure(targets: list[str] | None) -> list[str]:
    if not targets:
        return [s.name for s in STEPS]
    need: set[str] = set()

    def add(n: str) -> None:
        if n not in BY_NAME:
            raise KeyError(f"unknown step {n!r} (steps: {', '.join(BY_NAME)})")
        if n not in need:
            need.add(n)
            for d in BY_NAME[n].deps:
                add(d)

    for t in targets:
        add(t)
    return [s.name for s in STEPS if s.name in need]


def status(stage: Stage | str) -> list[dict]:
    """Per step: name, state (ok / stale / missing / n/a), reason, built_at, seconds; "waiting": True where it is out of
    date only because its server failed, and the stage goes without (landuse)."""
    st = _resolve(stage)
    recorded = manifest.load(st.area).get("steps", {})
    # fingerprints as they would be if every step were rebuilt in order from the recorded state
    fps: dict[str, str] = {}
    rows = []
    for step in STEPS:
        if not step.optional(st):
            rows.append({"step": step.name, "state": "n/a", "reason": "not configured", "doc": step.doc})
            continue
        fps[step.name] = _fingerprint(st, step, {**recorded, **{k: {"fingerprint": v} for k, v in fps.items()}})
        state, reason = _state(st, step, recorded, fps)
        rec = recorded.get(step.name) or {}
        rows.append(
            {
                "step": step.name,
                "state": state,
                "reason": reason,
                "doc": step.doc,
                "built_at": rec.get("built_at"),
                "seconds": rec.get("seconds"),
                **({"waiting": True} if reason and reason == _waiting(st, step) else {}),
            }
        )
    return rows


def build(
    stage: Stage | str,
    targets: list[str] | None = None,
    only: list[str] | None = None,
    force: bool = False,
    on_event: Event | None = None,
) -> list[dict]:
    """Run the out-of-date steps needed for targets (default: all), or exactly the `only` steps (always rerun,
    their inputs must exist). Stops at the first failure. A step that only waits for its server (status: "waiting") runs
    where targets name it."""
    st = _resolve(stage)
    emit = on_event or (lambda e: None)
    results = []
    names = [s.name for s in STEPS if s.name in set(only)] if only else _closure(targets)
    force = force or bool(only)
    for name in names:
        step = BY_NAME[name]
        if not step.optional(st):
            continue
        m = manifest.load(st.area)
        recorded = m.get("steps", {})
        fp = _fingerprint(st, step, recorded)
        state, reason = _state(st, step, recorded, {**{k: v.get("fingerprint") for k, v in recorded.items()}, name: fp})
        left = bool(reason) and reason == _waiting(st, step) and name not in (targets or [])
        if (state == "ok" or left) and not force:
            emit({"step": name, "event": "skip"})
            results.append({"step": name, "status": "skipped"})
            continue
        emit({"step": name, "event": "start", "reason": "forced" if force and state == "ok" else reason})
        t0 = time.perf_counter()
        try:
            out = step.run(st)
        except Cancelled:  # the user's, not the step's failure
            raise
        except Exception as e:  # noqa: BLE001 - report and stop
            emit(
                {
                    "step": name,
                    "event": "error",
                    "error": f"{type(e).__name__}: {e}",
                    "traceback": traceback.format_exc(),
                }
            )
            results.append({"step": name, "status": "failed", "error": f"{type(e).__name__}: {e}"})
            break
        secs = round(time.perf_counter() - t0, 1)
        m = manifest.load(st.area)  # the step itself wrote layers
        m.setdefault("steps", {})[name] = {
            # as the step left it: the imagery step's says whether it fell back (_imagery_params)
            "fingerprint": _fingerprint(st, step, recorded),
            "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "seconds": secs,
        }
        manifest.save(st.area, m)
        emit({"step": name, "event": "done", "seconds": secs, "output": str(out)})
        results.append({"step": name, "status": "built", "seconds": secs})
    return results
