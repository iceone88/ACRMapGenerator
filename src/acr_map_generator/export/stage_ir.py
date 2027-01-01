"""Stage IR v2 export, the input format of acr-extrastages' ACR stage builder (acr-ref stage-build).

Spec: acr-extrastages docs/stage-ir.md (MIT/Apache). The builder reads (StageBuild.Ir.Load): id, name, length_m,
total_distance_m, centreline, gates (one per centreline point: distance, crossing, left, right), timing
(type, gate, distance), optional triggers, and collision {bounds, triangles, meshes[gltf_material, acr_asset_path]}.

Frame: the IR frame is right-handed, +Y up, metres, i.e. glTF's convention. Our stage frame maps to it as
x = X (east), y = Z (up), z = Y (south). The gate `right` point lies at cross(forward, +Y), as the spec requires.

Physics ground (collision.glb) is the same road-adaptive terrain mesh as the stage package, so it carries the
planar road deck, measured width and bridge fill. It is cropped to triangles whose centroid lies within CORRIDOR m
of the exported centreline, with one primitive per surface code. A section of the stage (from_m..to_m) can be
exported on its own. It gets a run-up and a run-out on the real road beyond the start and finish.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from functools import partial
from importlib.metadata import version
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree

from ..core import credits, ir_level, manifest
from ..core.curve import arc_length
from ..core.files import read_feature
from ..core.placement import TimingPlan, place_timing
from ..core.raster import load_pointcloud_surface, load_terrain
from ..core.section import RUN_OUT, RUN_UP, default_finish, kept_road
from ..core.stage import Stage, ir_dir
from ..core.surfaces import SURFACES, code_materials, look_style, mesh_codes
from ..process.scenery import rock_at as rock_at_of
from . import difficulty, menu_images
from .banks import BankGround, bank_rows
from .gltf import write_glb
from .ground_bake import write_ground_bake
from .land_cover import write_land_cover
from .pacenotes import make_pacenotes, road_grip
from .pacenotes import summary as pacenote_summary
from .terrain_mesh import ZONES_LIGHT, ZONES_LONG, Frame, build_tiles, least_triangles
from .vista import build_vista

SCHEMA, VERSION = "acrxs/stage-ir", 2
CORRIDOR = 250.0  # m, as in the DR2 exporter
GATE_STEP = 10.0  # m between gates (DR2 gates are ~10-15 m apart)
MAX_GRADE = 0.20  # audit threshold for the longitudinal grade between gates
# Collision triangles (the builder draws the collision ground as the visible mesh too) above which the terrain is
# built with ZONES_LONG: a long stage (Perafort SS7) only, the others keep ZONES_LIGHT.
TERRAIN_BUDGET = 3_000_000
SURELY_OVER = 1.01  # times the budget: least_triangles() above it settles ZONES_LONG (points at one place count twice)
STOP_BOX_WHL = (4.0, 10.0)  # stop-zone trigger height and length (m); its width is the road's + 2 m
# Where the start goes. A start placemark is used as it is (a warning when the road there is not plain). Without
# one, the start is moved forward to the first point where START_PLAIN m either side of the line are straight,
# nearly level and wide enough. First in-game test: a start on a 20° bend on a 4.3 m wide road never triggered the
# countdown; later starts without these conditions worked, so since 2026-11-29 the rule only warns for a placemark.
START_PLAIN = 30.0  # m before and after the line that must be plain
START_MAX_SAG = 0.75  # m max off the straight chord across the plain stretch (60 m chord: radius > ~600 m)
START_MAX_GRADE = 0.05
START_MIN_WIDTH = 4.5  # m (5.0 until 2026-11-29: Maurines' only straight, level spot in its first km is 4.7 m)
START_SEARCH = 1000.0  # m searched forward from the requested start
PM = "/Game/Data/Gameplay/PhysicalMaterials/"
# Mesh material -> IR surface code -> ACR physical material. Codes and materials as in acr-extrastages
# config/surface-map.toml (the builder accepts only materials registered in DA_PhysMaterialsMappingCommon).
ROAD_LINE_STEP = 1.0  # m
DEFAULT_SURFACES = mesh_codes()  # terrain-mesh material -> IR surface code (core/surfaces.py)
CODE_TO_PM = code_materials()  # IR surface code -> ACR physical material


def _source(area, what: str, kinds: tuple[str, ...]) -> str:
    """The IR "source" text, e.g. "acr-map-generator vista (<provider> at <res> m + ...)", from the manifest layers."""
    layers = manifest.load(area)["layers"]
    parts = []
    for k in kinds:
        layer = layers.get(k) or {}
        if "title" in layer:
            res = layer.get("resolution_m")
            parts.append(layer["title"] + (f" at {res:g} m" if res else ""))
    parts = list(dict.fromkeys(parts))
    return f"acr-map-generator {what}" + (f" ({' + '.join(parts)})" if parts else "")


def _to_ir(v: np.ndarray) -> np.ndarray:
    """Stage frame (X east, Y south, Z up) -> IR (x east, y up, z south)."""
    return v[..., [0, 2, 1]]


def _pacenote_edits(stage: Stage, frame, edits: list | None = None) -> list[dict]:
    """The stage file's pacenote edits (or the given ones) with their point in the plan frame (stage X, -Y)."""
    from pyproj import Transformer

    edits = stage.config.pacenotes.edits if edits is None else edits
    if not edits:
        return []
    t = Transformer.from_crs("EPSG:4326", stage.area.crs, always_xy=True)
    out = []
    for e in edits:
        x, y = frame.to_stage(*t.transform(*e.at))
        out.append({**e.model_dump(exclude={"at"}), "xy": (float(x), -float(y))})
    return out


def _rock_split(materials: dict, positions: np.ndarray, to_proj, at) -> dict:
    """A terrain tile's materials with the plain terrain's triangles whose centroid is on bare rock moved to
    "ground_rock" (the road, verge and ditches stay as they are). positions: the tile's (n, 3) stage frame; to_proj:
    stage (X, Y) -> working CRS (E, N); at: (E, N) -> bool, process.scenery.rock_lookup's answer."""
    tri = materials.get("terrain")
    if tri is None or len(tri) == 0:
        return materials
    cen = positions[tri].mean(axis=1)
    on = np.asarray(at(*to_proj(cen[:, 0], cen[:, 1])), dtype=bool)
    if not on.any():
        return materials
    out = dict(materials)
    out["terrain"] = tri[~on]
    rock = tri[on]
    out["ground_rock"] = np.vstack([out["ground_rock"], rock]) if "ground_rock" in out else rock
    return out


# What an export does, in order, as its counter names it (_say_part); one with nothing to do for a stage is passed over
PARTS = (
    "road and pacenotes",
    "roadside",
    "terrain mesh",
    "distant ground",
    "roadside objects",
    "scenery",
    "loose stones",
    "rally day",
    "ground colour and land cover",
    "stage file",
)


def _say_part(ir_id: str, nth: int, of: int, part: str) -> None:
    """The part begun, as a counter the app reads (builds/build_job.PROGRESS), over all the IRs exported together
    (this one is the nth from 0, of `of`): it never goes back."""
    print(f"  {ir_id}: {part}, part {nth * len(PARTS) + PARTS.index(part) + 1}/{of * len(PARTS)}", flush=True)


def export_variant(stage: Stage, variant, nth: int = 0, of: int = 1) -> Path:
    """Export one [[export.stage_ir.variants]] entry, the nth (from 0) of the `of` exported together."""
    irc = stage.config.export.stage_ir
    a, b = variant.from_m, variant.to_m
    if variant.fit_host:
        a, b = longest_fitting_section(stage)
        print(f"  {variant.name}: longest section fitting Hafren's safe region {a:.0f}-{b:.0f} m")
    return export_stage_ir(stage, a, b, irc.variant_id(variant), nth, of)


def export_all(stage: Stage) -> list[Path]:
    irc = stage.config.export.stage_ir
    if irc is None:
        raise ValueError(f"{stage.name}: no [export.stage_ir] section")
    return [export_variant(stage, v, i, len(irc.variants)) for i, v in enumerate(irc.variants)]


@dataclass
class _Road:
    """The built centre line as the export reads it: projected E, N and the deck's height per vertex, each side's
    half width (left, right), their mean (the start's checks), crossfall, the z correction, metres along it."""

    feat: dict
    cl: np.ndarray
    hl: np.ndarray
    hr: np.ndarray
    hw: np.ndarray
    cf: np.ndarray
    zcorr: np.ndarray
    s: np.ndarray

    @property
    def props(self) -> dict:
        return self.feat["properties"]


def _read_road(stage: Stage) -> _Road:
    cl_path = manifest.layer_path(stage.area, "centreline")
    if cl_path is None:
        raise FileNotFoundError(f"needs a centreline; run: build {stage.name}")
    feat = read_feature(cl_path)
    props = feat["properties"]
    cl = np.array(feat["geometry"]["coordinates"])  # projected E, N, Z (road deck height)
    n = len(cl)
    from ..process.centreline import stage_edges

    hl, hr = stage_edges(stage, feat)  # as measured, or drawn by hand
    hw = (hl + hr) / 2  # the road's width / 2, for the start's checks
    cf = np.array(props.get("crossfall", np.zeros(n)))
    zcorr = np.array(props.get("z_correction_m", np.zeros(n)))
    return _Road(feat, cl, hl, hr, hw, cf, zcorr, arc_length(cl))


@dataclass
class _Section:
    """The exported part of the line (stage metres): run-up s0, start, the splits, finish, run-out s1; the start
    asked for (before place_start moved it) and the [timing] plan (its stop zone)."""

    plan: TimingPlan
    requested: float
    start: float
    splits: list[float]
    finish: float
    s0: float
    s1: float


def _section(stage: Stage, road: _Road, from_m: float | None, to_m: float | None) -> _Section:
    s, full = road.s, from_m is None and to_m is None
    # [timing] applies to the whole stage; sections (from_m / to_m, fit_host) use the defaults
    plan = place_timing(stage, road.cl[:, :2], s) if full else TimingPlan(None, [], None, None)
    requested = plan.start if plan.start is not None else (0.0 if from_m is None else float(from_m))
    if plan.finish is not None:
        finish = plan.finish
    elif full:
        finish = default_finish(float(s[-1]), requested)
    else:
        finish = float(s[-1]) if to_m is None else float(to_m)
    if not 0 <= requested < finish <= s[-1]:
        raise ValueError(f"section {requested:.0f}..{finish:.0f} m outside the stage (0..{s[-1]:.0f} m)")
    start, note = place_start(s, road.cl, road.hw, requested, given=plan.start is not None)
    if note:
        print(f"  {note}")
    s0, s1 = kept_road(float(s[-1]), start, finish, plan.start is not None, plan.stop)
    # no splits given: two, at 1/3 and 2/3 (three sectors); given: as many as there are (a sector more than splits)
    splits = [start + (finish - start) * k / 3 for k in (1, 2)]
    if plan.splits:
        if start < plan.splits[0] and plan.splits[-1] < finish:
            splits = plan.splits
        else:
            print(
                "  WARNING: [timing] splits are not between the (moved) start and the finish; using 1/3 and 2/3 of the way"
            )
    return _Section(plan, requested, start, splits, finish, s0, s1)


@dataclass
class _Gates:
    """The gates in the stage frame and the IR's: distances d (stage metres; gd from the first gate), the centre
    line there (c3, stage frame), crossing / left / right / forward (IR frame), the grade between them."""

    d: np.ndarray
    gd: np.ndarray
    c3: np.ndarray
    crossing: np.ndarray
    left: np.ndarray
    right: np.ndarray
    f3: np.ndarray
    gr: np.ndarray

    def at(self, dist: float) -> int:
        return int(np.argmin(np.abs(self.d - dist)))


def _gates(road: _Road, sec: _Section, st: np.ndarray) -> _Gates:
    """Gates every GATE_STEP m, plus the timing points exactly; st: the line's vertices in the stage frame."""
    s = road.s
    keys = [sec.start, *sec.splits, sec.finish]
    d = np.arange(sec.s0, sec.s1, GATE_STEP)
    d = d[np.min(np.abs(d[:, None] - np.array(keys)[None, :]), axis=1) > GATE_STEP / 3]
    d = np.unique(np.r_[d, keys, sec.s1])

    def at(dist: np.ndarray, a: np.ndarray) -> np.ndarray:
        return np.interp(dist, s, a)

    c3 = np.column_stack([at(d, st[:, 0]), at(d, st[:, 1]), at(d, st[:, 2])])
    fwd = np.gradient(c3[:, :2], axis=0)
    fwd /= np.linalg.norm(fwd, axis=1, keepdims=True)
    left2 = np.column_stack([fwd[:, 1], -fwd[:, 0]])  # left of travel in the stage frame (Y south)
    a, b, k = at(d, road.hl), at(d, road.hr), at(d, road.cf)
    lp = np.column_stack([c3[:, :2] + left2 * a[:, None], c3[:, 2] + k * a])
    rp = np.column_stack([c3[:, :2] - left2 * b[:, None], c3[:, 2] - k * b])
    crossing, left, right = _to_ir(c3), _to_ir(lp), _to_ir(rp)
    f3 = _to_ir(np.column_stack([fwd, np.zeros(len(fwd))]))
    # handedness check required by the spec: right = cross(forward, +Y)
    rc = np.cross(f3, [0.0, 1.0, 0.0])
    rdir = right - crossing
    rdir /= np.linalg.norm(rdir, axis=1, keepdims=True)
    if np.median((rc * rdir).sum(axis=1)) < 0.99:
        raise AssertionError("gate right side does not match cross(forward, +Y)")
    zz = crossing[:, 1]  # IR y = up
    gr = np.abs(np.diff(zz)) / np.maximum(np.diff(d), 1e-6)
    return _Gates(d, d - sec.s0, c3, crossing, left, right, f3, gr)


def _start_check(road: _Road, sec: _Section, g: _Gates) -> dict:
    """The start line's grade (over three gates each way) and width."""
    d, zz = g.d, g.crossing[:, 1]
    i0 = int(np.argmin(np.abs(d - sec.start)))
    return {
        "grade": round(
            float(
                abs(zz[min(i0 + 3, len(zz) - 1)] - zz[max(i0 - 3, 0)])
                / max(d[min(i0 + 3, len(d) - 1)] - d[max(i0 - 3, 0)], 1e-6)
            ),
            4,
        ),
        "width_m": round(float(2 * np.interp(sec.start, road.s, road.hw)), 2),
    }


def _gate_list(g: _Gates) -> list[dict]:
    return [
        {
            "id": i,
            "distance": round(float(g.gd[i]), 3),
            "crossing": g.crossing[i].round(3).tolist(),
            "left": g.left[i].round(3).tolist(),
            "right": g.right[i].round(3).tolist(),
            "width": round(float(np.linalg.norm(g.right[i] - g.left[i])), 3),
        }
        for i in range(len(g.d))
    ]


def _timing(sec: _Section, g: _Gates) -> list[dict]:
    timing = []
    for typ, dist in (("start", sec.start), *(("time", d) for d in sec.splits), ("finish", sec.finish)):
        i = g.at(dist)
        timing.append(
            {
                "type": typ,
                "split_id": len(timing),
                "gate": i,
                "distance": round(float(g.gd[i]), 3),
                "distance_from_start": round(float(g.d[i] - sec.start), 3),
                "position": g.crossing[i].round(3).tolist(),
                "forward": g.f3[i].round(5).tolist(),
                "left": g.left[i].round(3).tolist(),
                "right": g.right[i].round(3).tolist(),
            }
        )
    return timing


def _triggers(road: _Road, sec: _Section, g: _Gates, st: np.ndarray) -> list[dict]:
    """The stop zone: the builder places ACR's EndSequenceTrigger (and the post-race camera) here."""
    stop = sec.plan.stop
    if stop is None:
        return []
    s = road.s
    p_stop = _to_ir(
        np.array([np.interp(stop, s, st[:, 0]), np.interp(stop, s, st[:, 1]), np.interp(stop, s, st[:, 2])])
    )
    return [
        {
            "type": "VehicleBox",
            "name": "EndSequenceTriggerBox",
            "position": p_stop.round(3).tolist(),
            "forward": g.f3[g.at(stop)].round(5).tolist(),
            "size_whl": [round(float(2 * np.interp(stop, s, road.hw)) + 2.0, 2), *STOP_BOX_WHL],
            "distance": round(stop - sec.s0, 3),
            "distance_from_finish": round(stop - sec.finish, 3),
        }
    ]


def start_line(stage: Stage) -> float | None:
    """The start line of the whole stage as a build places it, m along the centre line; None while it cannot be placed."""
    try:
        return _section(stage, _read_road(stage), None, None).start
    except ValueError:
        return None


def _roadside_and_ground(stage: Stage, road: _Road, dtm, rock_at, surface: np.ndarray, start: float):
    """The procedural roadside ([roadside]: ditches shape the verge in the mesh; guardrails, parapets, walls and
    rockfaces become objects), or None; and the ground beside the road as the mesh draws it: smooth along the road
    (banks.BankGround), the ditches' lips held down (terrain_mesh.HeldGround). The mesh, the roadside objects and the
    scenery all stand on it. surface: the road's per centreline vertex; start: the start line (no ditch round it)."""
    cl, s = road.cl, road.s
    rs_plan = None
    if stage.config.roadside.built:  # turned on, or runs placed (built whatever kind is ticked)
        from ..process.junctions import side_road_lines
        from .roadside import plan_roadside, runs_in_metres

        placed = None  # by the rules, unless the stage file lists where they go (the app's Terrain step)
        if stage.config.roadside.runs is not None:
            placed, skipped = runs_in_metres(stage, cl, s)
            print(f"  roadside: {len(placed)} runs placed in the stage file")
            for note in skipped:
                print(f"  WARNING: roadside run left out, its end is off the road now: {note}")
        rs_plan = plan_roadside(
            dtm,
            cl,
            (road.hl, road.hr),
            road.cf,
            stage.config.roadside,
            road.props.get("structures", []),
            side_road_lines(stage),
            seed=stage.name,
            runs=placed,
            rock_at=rock_at,
            tarmac=np.array([SURFACES[x].category == "Tarmac" for x in surface]),
            start_m=start,
        )
        print(f"  roadside (m): {rs_plan.summary() or 'nothing placed'}")
    ground = BankGround(dtm, cl, (road.hl, road.hr))
    if rs_plan is not None:
        from .terrain_mesh import DITCH_RISE, HeldGround

        hold, grade = rs_plan.lip_hold()
        held = HeldGround(ground, cl, (road.hl, road.hr), road.cf, hold, grade, rs_plan.lip_slope())
        if held.held:
            ground = held
            step = float(np.median(np.diff(rs_plan.s)))
            low = [(h > 0) & (rs_plan.lip_rise[k] > DITCH_RISE) for h, k in zip(hold, ("left", "right"))]
            m = sum(float(x.sum()) for x in low) * step
            m_g = sum(float((x & (g > 0)).sum()) for x, g in zip(low, grade)) * step
            print(f"  ditch lips held down: {m:.0f} m ({m_g:.0f} m with the ground behind graded)")
    return rs_plan, ground


def _drawn_at(s: np.ndarray, runs: list[dict], menu_surface: str) -> np.ndarray:
    """The builder's style the road is drawn in per centreline vertex (at s), as for the loose stones (export/pebbles.py
    drawn_styles; None: another surface, or the builder's own asphalt). runs: the road's stretches, {from_m, to_m, surface,
    look}; before the first and past the last, theirs."""
    from .pebbles import drawn_styles

    if not runs:
        return np.full(len(s), None, dtype=object)
    drawn = drawn_styles([{**r, "style": look_style(r["surface"], r.get("look"))} for r in runs], menu_surface)
    at = np.searchsorted([r["to_m"] for r in runs], s, side="right").clip(0, len(runs) - 1)
    return np.array(drawn, dtype=object)[at]


def _terrain_tiles(
    stage: Stage,
    road: _Road,
    ground,
    frame: Frame,
    st: np.ndarray,
    surface,
    rs_plan,
    zones,
    drawn=None,
    lidar_surface=None,
    **coarser,
):
    """The road-adaptive terrain mesh's tiles: the road found as an area (side roads, junction corners) is road in the
    mesh too; painted lines on the tarmac ([road_lines]); the roadside's ditches, verge looks and edge strips. drawn: the
    road's style per centreline vertex (_drawn_at), which a gravel ditch beside a dirt road takes the soil of.
    coarser: build_tiles' coarser and too_many."""
    from ..process.surface import SurfaceLabels

    labels = SurfaceLabels(stage.area)
    extra = (lambda x, y: labels.name_at(*frame.to_proj(x, y))) if labels.ok else None
    paint = None
    if stage.config.road_lines.enabled:  # edge lines, a centre line where the road is wide enough
        from ..process.junctions import side_road_lines
        from .road_lines import plan_lines
        from .road_lines import summary as lines_summary

        paint = plan_lines(road.cl, (road.hl, road.hr), surface, stage.config.road_lines, side_road_lines(stage))
        print(f"  road lines: {lines_summary(paint, road.cl)}")
    banks = bank_rows(ground, road.cl, (road.hl, road.hr))
    ds = np.gradient(road.s)
    print(f"  banks meshed along the road: {ds[banks[0]].sum():.0f} m left, {ds[banks[1]].sum():.0f} m right")
    return build_tiles(
        ground,
        frame,
        st[:, :2],
        (road.hl, road.hr),
        surface,
        road.zcorr,
        verbose=False,
        zones=zones,
        extra_road=extra,
        verge_mid=rs_plan.verge_mid() if rs_plan is not None else None,
        verge_look=rs_plan.verge_look(drawn) if rs_plan is not None else None,
        verge_open=(rs_plan.excluded["left"], rs_plan.excluded["right"]) if rs_plan is not None else None,
        edge_strip=rs_plan.edge_strip_widths() if rs_plan is not None else None,
        road_lines=paint,
        banks=banks,
        lidar_surface=lidar_surface,
        **coarser,
    )


def _collision(tiles, tree: cKDTree, frame: Frame, rock_at, surfaces: dict) -> tuple[np.ndarray, dict]:
    """The terrain mesh cropped to triangles within CORRIDOR m of the exported line, one primitive per surface code
    (IR frame); terrain on bare rock as rock."""
    verts, prims, offset = [], {}, 0
    rock_n, rock_m2 = 0, 0.0
    for t in tiles:
        keep_v = np.zeros(len(t.positions), dtype=bool)
        sel = {}
        materials = t.materials if rock_at is None else _rock_split(t.materials, t.positions, frame.to_proj, rock_at)
        for mat, tri in materials.items():
            if len(tri) == 0:
                continue
            cen = t.positions[tri].mean(axis=1)
            dist, _ = tree.query(cen[:, :2], distance_upper_bound=CORRIDOR + GATE_STEP)
            tri = tri[dist <= CORRIDOR]
            sel[mat] = tri
            keep_v[tri.ravel()] = True
        if not keep_v.any():
            continue
        remap = np.full(len(t.positions), -1, dtype=np.int64)
        remap[keep_v] = np.arange(keep_v.sum()) + offset
        verts.append(t.positions[keep_v])
        offset += int(keep_v.sum())
        for mat, tri in sel.items():
            code = surfaces.get(mat)
            if code is None:
                raise KeyError(f"no surface code for mesh material {mat!r}")
            prims.setdefault(code, []).append(remap[tri])
        if "ground_rock" in sel and len(sel["ground_rock"]):
            p = t.positions[sel["ground_rock"]]
            rock_n += len(p)
            rock_m2 += float(0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum())
    if rock_at is not None:
        print(f"  rock ground: {rock_n:,} terrain triangles on bare rock, {rock_m2 / 1e4:.2f} ha")
    pos = _to_ir(np.vstack(verts))
    prims = {code: np.vstack(v) for code, v in prims.items()}
    prims = {code: v for code, v in prims.items() if len(v)}  # e.g. a gravel stretch outside this section
    unknown = sorted(set(prims) - set(CODE_TO_PM))
    if unknown:
        raise KeyError(f"surface codes without an ACR material: {unknown}")
    return pos, prims


def _vista(area, out: Path, frame: Frame, st: np.ndarray, tree: cKDTree, c3: np.ndarray) -> list[dict]:
    """The distant scenery ring (render/vista.glb), when the terrain_vista layer is there: its render entry. Coarsest
    under the drawn corridor (CORRIDOR m around the gates c3), which the builder leaves out."""
    if manifest.layer_path(area, "terrain_vista") is None:
        return []
    vpts, vtri = build_vista(area, frame, st[:, :2], cover_xy=c3[:, :2], cover_m=CORRIDOR)
    (out / "render").mkdir()
    vpos = _to_ir(vpts)
    write_glb(out / "render" / "vista.glb", vpos, None, None, {"vista": vtri}, mesh_name="vista")
    vd, _ = tree.query(vpts[:, :2])
    print(f"  vista: {len(vtri):,} triangles, {np.ptp(vpts[:, 0]) / 1000:.1f} x {np.ptp(vpts[:, 1]) / 1000:.1f} km")
    return [
        {
            "file": "render/vista.glb",
            "kind": "vista",
            "materials": None,
            "source": _source(area, "vista", ("terrain_vista", "terrain")),
            "nodes": 1,
            "corridor_m": None,
            "triangles": int(len(vtri)),
            "winding_matches_normals": None,
            "bounds": {"min": vpos.min(axis=0).round(3).tolist(), "max": vpos.max(axis=0).round(3).tolist()},
            "nearest_vertex_to_route_m": round(float(vd.min()), 2),
        }
    ]


def _objects(
    stage: Stage,
    out: Path,
    road: _Road,
    sec: _Section,
    dtm,
    ground,
    rs_plan,
    origin,
    mesh,
    runs,
    menu_surface: str,
    drives=(),
    say_part=lambda part: None,
) -> tuple[dict | None, dict[str, list[dict]]]:
    """The IR's objects: the roadside's (guardrails, parapets, walls, rockfaces) and the scenery's (trees, buildings,
    ground cover found in the point cloud), the loose stones of its gravel (runs: the road's stretches; menu_surface:
    the stage's kind), the rally day's, which stands on the collision mesh (mesh: its positions and primitives); their
    prototypes written once to render/objects.glb. And with variants (drives), each drive's own rally day items as
    placed (3 · Props), out of the objects: {drive: instances} (rally_objects.drive_objects), {} without. say_part: told
    the part begun (PARTS)."""
    cl, hw = road.cl, (road.hl, road.hr)
    objects, proto, glb, own = None, None, None, {}
    if rs_plan is not None:
        say_part("roadside objects")
        from .mesh_ground import MeshGround
        from .roadside import build_objects, write_preview

        objects, proto, lines = build_objects(
            rs_plan, dtm, cl, hw, road.cf, origin, sec.s0, sec.s1, ground, MeshGround(*mesh, origin)
        )
        if objects is not None:
            glb = proto  # template space is already y-up
            print(
                f"  roadside objects: {objects['instances_total']} pieces ({', '.join(sorted(objects['templates']))})"
            )
        if objects is not None and any("acr_texture" in t for t in objects["templates"].values()):
            from .concrete_blocks import TEXTURE, write_texture

            print(f"  concrete blocks: texture {TEXTURE} ({write_texture(out) / 1024:.0f} KB)")
        write_preview(out / "roadside.geojson", stage.area.crs, rs_plan, lines, cl, hw)
    if stage.config.scenery.enabled or stage.config.planting.trees:
        say_part("scenery")
        from .mesh_ground import MeshGround
        from .scenery import build_objects as scenery_objects
        from .scenery import merge

        paved = np.array([SURFACES[v].category == "Tarmac" for v in stage.surface_at(road.s, cl[:, :2], road.s)])
        codes = {**DEFAULT_SURFACES, **stage.config.export.stage_ir.surfaces}
        codes = {codes[v.mesh_material] for v in SURFACES.values()}
        sc_obj, sc_proto, sc_placed = scenery_objects(
            stage, ground, cl, hw, origin, sec.s0, sec.s1, rs_plan, MeshGround(*mesh, origin),
            lambda m: ~paved[np.clip(np.searchsorted(road.s, m, side="right") - 1, 0, len(paved) - 1)],
            MeshGround(mesh[0], {k: v for k, v in mesh[1].items() if k in codes}, origin),
        )  # fmt: skip
        if sc_placed is None or (stage.config.scenery.enabled and not sc_placed["found"]):
            print(
                "  WARNING: [scenery] is on but nothing was found (build the scenery step: it needs a LiDAR point cloud)"
            )
        if sc_placed is not None:
            print(f"  scenery: {len(sc_placed['trees'])} trees ({sum(bool(t.get('planted')) for t in sc_placed['trees'])} by hand), {len(sc_placed['buildings'])} building pieces "
                  f"(left out: {sc_placed['left_out']})")  # fmt: skip
            if any(t.get("far") for t in sc_placed["trees"]):
                print(
                    f"  far trees: {sum(bool(t.get('far')) for t in sc_placed['trees'])} of them, past max_distance_m"
                )
            if sc_placed.get("grass_zones"):
                print(f"  grass by zone: {sc_placed['grass_zones']}")
            if "fields" in sc_placed:
                print(f"  fields filled: {sc_placed['fields']}")
        if sc_obj is not None:
            objects = merge(objects, sc_obj)
            glb = {**(proto if rs_plan is not None and proto else {}), **sc_proto}
            if any("acr_facade" in t for t in sc_obj["templates"].values()):  # the façades' atlas (export/facades.py)
                from .facades import write_atlas

                (out / "render").mkdir(exist_ok=True)
                kb = write_atlas(out) / 1024
                print(
                    f"  facades: {sc_obj['scenery']['facades']} building pieces, atlas render/facades.dds ({kb:.0f} KB)"
                )
    say_part("loose stones")
    pe_obj, pe_mesh = _pebbles(stage, road, rs_plan, origin, mesh, runs, menu_surface)
    if pe_obj is not None:
        from .scenery import merge

        pe = pe_obj["pebbles"]
        print(f"  loose stones: {', '.join(f'{n:,} on {st}' for st, n in pe['patches'].items())}"
              + (f" (thinned to {pe['share']:.0%})" if pe["share"] < 1 else ""))  # fmt: skip
        objects = merge(objects, pe_obj)
        glb = {**(glb or {}), **pe_mesh}
        est = (objects.get("scenery") or {}).get("mod_bytes")
        if est:  # with the rest of what lies on the ground (the app's size estimate)
            for k in ("ground_cover", "total"):
                est[k] += pe["mod_bytes"]
    # tape, barbed wire or safety netting along the road
    along = any(r.kind in ("tape_line", "barbed_wire", "safety_net") for r in stage.config.roadside.runs or ())
    if stage.config.rally.enabled or along:  # the rally day: signs, tape, spectators
        say_part("rally day")
        from .mesh_ground import MeshGround
        from .rally_objects import stage_objects, write_barbed, write_net, write_tape
        from .scenery import merge

        ra_obj, ra_mesh, notes, own = stage_objects(stage, road, sec, ground, origin, MeshGround(*mesh, origin), drives)
        for n in notes:
            print(f"  WARNING: rally day: {n}")
        if ra_obj is not None:
            said = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in ra_obj["rally"].items())
            print(f"  rally day: {said}")
            if own:
                print(f"  each drive's own items: {', '.join(f'{k} {len(v)}' for k, v in own.items())}")
            objects = merge(objects, ra_obj)
            glb = {**(glb or {}), **ra_mesh}
            if "tape" in ra_obj["rally"]:
                (out / "render").mkdir(exist_ok=True)
                write_tape(out)
            if "barbed_wire" in ra_obj["rally"]:
                (out / "render").mkdir(exist_ok=True)
                write_barbed(out)
            if "safety_net" in ra_obj["rally"]:
                (out / "render").mkdir(exist_ok=True)
                write_net(out)
    if glb is not None:
        from .gltf import write_glb_meshes

        (out / "render").mkdir(exist_ok=True)
        write_glb_meshes(out / "render" / "objects.glb", glb)
    return objects, own


def drive_block(own: dict[str, list[dict]]) -> dict:
    """The main stage.json's `drive_objects` from each drive's own rally day items (_objects): the full stage's, as
    each variant's file has its own; none without variants, or with none placed for any drive (no key, the file as it
    was)."""
    return {"drive_objects": {"instances": own.get("full", [])}} if own else {}


def road_line(s: np.ndarray, st: np.ndarray, width: np.ndarray, s0: float, s1: float) -> list[list[float]]:
    """The road's centre line from s0 to s1 every ROAD_LINE_STEP m, [x, y, z, width] (m, the IR's frame): a smooth curve through
    the built one's vertices (st, at s). The builder lays the road's picture along it: along the gates, 10 m apart, a
    hairpin would be a corner."""
    at = np.linspace(s0, s1, max(2, round((s1 - s0) / ROAD_LINE_STEP) + 1))
    new = np.r_[True, np.diff(s) > 1e-6]
    xyz = CubicSpline(s[new], st[new])(at) if new.sum() > 2 else np.column_stack([np.interp(at, s, c) for c in st.T])
    return np.column_stack([xyz[:, 0], xyz[:, 2], xyz[:, 1], np.interp(at, s, width)]).round(3).tolist()


def _pebbles(stage: Stage, road: _Road, rs_plan, origin, mesh, runs, menu_surface: str) -> tuple[dict | None, dict]:
    """The loose stones on the road's gravel and along its asphalt (export/pebbles.py): (None, {}) where the builder
    copies the game's meshes into the stage's own instead of placing them by reference (too many triangles)."""
    from .mesh_ground import MeshGround
    from .pebbles import build_objects, gravel_codes
    from .scenery import _ditch_keep_out, _walls, by_reference

    amount = stage.config.roadside.loose_stones_pct / 100
    if not amount or not by_reference():
        return None, {}
    codes = {**DEFAULT_SURFACES, **stage.config.export.stage_ir.surfaces}

    def part(want: set[str]):
        prims = {k: v for k, v in mesh[1].items() if k in want}
        return MeshGround(mesh[0], prims, origin) if prims else None

    runs = [{**r, "style": look_style(r["surface"], r.get("look"))} for r in runs]
    return build_objects(
        runs, menu_surface, road.cl, (road.hl, road.hr), origin, MeshGround(*mesh, origin), part(gravel_codes(codes)),
        part({codes[v.mesh_material] for v in SURFACES.values()}), _ditch_keep_out(rs_plan), _walls(rs_plan),
        amount=amount,
    )  # fmt: skip


def surface_segments(runs: list[dict], s0: float, start: float, finish: float, codes: dict[str, str]) -> list[dict]:
    """The road's surface per stretch, distances on the gates[].distance scale (s0: gate 0's), codes as in
    collision.meshes; runs: Stage.surface_runs."""
    return [
        {
            "from": round(r["from_m"] - s0, 1),
            "to": round(r["to_m"] - s0, 1),
            "surface": r["surface"],  # ACR physical material name (PM_Surface<surface>)
            # how the stretch looks: its look (core/surfaces.py ROAD_LOOKS) and the builder's style for it
            # ([textured.<style>] in its visuals.toml); None: its kind's own
            "look": r.get("look"),
            "style": look_style(r["surface"], r.get("look")),
            "code": codes[SURFACES[r["surface"]].mesh_material],
            "from_start_m": round(max(r["from_m"], start) - start, 1),
            "to_start_m": round(min(r["to_m"], finish) - start, 1),
        }
        for r in runs
    ]


def cut_runs(runs: list[dict], start: float, finish: float) -> list[dict]:
    """The runs from start to finish (m, as theirs), the first and last cut there."""
    return [
        {**r, "from_m": max(r["from_m"], start), "to_m": min(r["to_m"], finish)}
        for r in runs
        if r["to_m"] > start and r["from_m"] < finish
    ]


def export_stage_ir(
    stage: Stage,
    from_m: float | None = None,
    to_m: float | None = None,
    ir_id: str | None = None,
    nth: int = 0,
    of: int = 1,
) -> Path:
    area, info, loc = stage.area, stage.config.stage, stage.config.location
    irc = stage.config.export.stage_ir
    if irc is None:
        raise ValueError(f"{stage.name}: no [export.stage_ir] section")
    surfaces = {**DEFAULT_SURFACES, **irc.surfaces}
    road = _read_road(stage)
    cl, s, props = road.cl, road.s, road.props
    full = from_m is None and to_m is None
    sec = _section(stage, road, from_m, to_m)
    start, finish, s0, s1 = sec.start, sec.finish, sec.s0, sec.s1
    ir_id = ir_id or (irc.id if full else f"{irc.id}_{int(sec.requested)}_{int(finish)}")
    say_part = partial(_say_part, ir_id, nth, of)
    say_part("road and pacenotes")
    name = info.name + ("" if full else f" ({start / 1000:.1f}-{finish / 1000:.1f} km)")

    # Frame: integer origin at the bbox centre of the exported part, absolute elevation
    part = (s >= s0) & (s <= s1)
    ox = float(np.round((cl[part, 0].min() + cl[part, 0].max()) / 2))
    oy = float(np.round((cl[part, 1].min() + cl[part, 1].max()) / 2))
    frame = Frame(ox, oy)
    X, Y = frame.to_stage(cl[:, 0], cl[:, 1])
    st = np.column_stack([X, Y, cl[:, 2]])  # stage frame, all vertices

    g = _gates(road, sec, st)
    # the stage's other ways to drive it ([[variants]]), on the road built for this one: placed before the long work, so
    # a point that does not fit is said at once; a section (from_m / to_m) has none
    drives = []
    if full and stage.config.variants:
        from .variants import place_variants

        drives = place_variants(stage, road, sec)
    route_runs = stage.surface_runs(0.0, float(s[-1]), cl[:, :2], s)  # along the whole line
    # Pacenotes from the full-resolution centreline (plan = east, north)
    pacenotes = make_pacenotes(
        np.column_stack([st[:, 0], -st[:, 1]]),
        s,
        start,
        finish,
        s0,
        edits=_pacenote_edits(stage, frame),
        z=st[:, 2] if stage.config.pacenotes.crests else None,
        grip=road_grip(route_runs, s),
        gentle=stage.config.pacenotes.crests,
    )
    print(f"  pacenotes: {pacenote_summary(pacenotes)}")
    # Grade audit on the exported road: flag anything steeper than MAX_GRADE over 10 m
    steep = [{"distance": round(float(g.gd[i]), 1), "grade": round(float(g.gr[i]), 3)} for i in np.where(g.gr > MAX_GRADE)[0]]  # fmt: skip
    if steep:
        print(f"  WARNING: {len(steep)} gate steps steeper than {MAX_GRADE:.0%}: {steep[:5]}")
    start_check = _start_check(road, sec, g)

    say_part("roadside")
    # Physics ground: the terrain mesh, cropped to the corridor around the exported centreline
    dtm = load_terrain(area)
    lidar_surface = load_pointcloud_surface(area)
    rock_at = rock_at_of(stage)  # bare rock the scenery step found (None: none): drawn as rock, rockfaces on it
    surface = stage.surface_at(s, cl[:, :2], s)  # per centreline vertex (mixed stages)
    rs_plan, ground = _roadside_and_ground(stage, road, dtm, rock_at, surface, start)
    say_part("terrain mesh")
    runs = stage.surface_runs(s0, s1, cl[:, :2], s)
    menu_surface = stage.menu_surface(cut_runs(runs, start, finish))  # ACR menu category and mix over the timed length
    # the road's look per vertex: a gravel ditch beside dirt is drawn in its soil
    drawn = _drawn_at(s, runs, menu_surface["category"])
    tree = cKDTree(g.c3[:, :2])
    pos, prims = fit_terrain(
        lambda zones, **coarser: _collision(
            _terrain_tiles(stage, road, ground, frame, st, surface, rs_plan, zones, drawn, lidar_surface, **coarser),
            tree,
            frame,
            rock_at,
            surfaces,
        ),
        lambda points, holes: least_triangles(points, holes, tree, CORRIDOR),
    )
    tri_total = sum(len(v) for v in prims.values())

    out = ir_dir(stage, ir_id)  # <location>/<stage>/stage_ir/<IR id>/
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    write_glb(out / "collision.glb", pos, None, None, prims, mesh_name="collision")
    say_part("distant ground")
    render = _vista(area, out, frame, st, tree, g.c3)
    objects, own = _objects(
        stage, out, road, sec, dtm, ground, rs_plan, (ox, oy), (pos, prims), runs, menu_surface["category"], drives,
        say_part,
    )  # fmt: skip
    say_part("ground colour and land cover")
    # Ground colour from aerial imagery (optional: needs the imagery layer)
    ge, gn = frame.to_proj(g.c3[:, 0], g.c3[:, 1])
    ground_bake = write_ground_bake(area, out, ox, oy, np.column_stack([ge, gn]))
    # What the ground is, a class per cell (only where a country's map is read), clear of the drawn road and its lines
    road_codes = {surfaces[m] for m in (*(x.mesh_material for x in SURFACES.values()), "road_line")}
    drawn = [v for code, v in prims.items() if code in road_codes - {surfaces["terrain"]}]
    land_cover = write_land_cover(area, out, ox, oy, pos, np.vstack(drawn)) if drawn else None

    say_part("stage file")
    # Self-checks (same intent as the DR2 exporter's validation block)
    up = []
    for v in prims.values():
        a, b, c = pos[v[:, 0]], pos[v[:, 1]], pos[v[:, 2]]
        up.append(np.cross(b - a, c - a)[:, 1] > 0)
    ccw = float(np.concatenate(up).mean())

    lon, lat = Transformer.from_crs(area.crs, "EPSG:4326", always_xy=True).transform(
        np.interp(start, s, cl[:, 0]), np.interp(start, s, cl[:, 1])
    )
    meshes = [
        {
            "mesh": "collision",
            "gltf_material": code,
            "dr2_surface": None,
            "acr_physical_material": CODE_TO_PM[code],
            "acr_asset_path": PM + CODE_TO_PM[code],
            "triangles": int(len(v)),
        }
        for code, v in prims.items()
    ]
    structures = [x for x in props.get("structures", []) if x["to_m"] >= s0 and x["from_m"] <= s1]
    ir = {
        "schema": SCHEMA,
        "version": VERSION,
        "builder": ir_level.written(),  # extension: the builder's level it is made for (docs/acrmgpack.md)
        "id": ir_id,
        "name": name,
        "location": {
            "id": loc.id,
            "country": loc.country,
            "name": loc.name,  # as written: the menu shows the country by its flag (was "<name>, <country>")
            "surface": menu_surface["category"],  # extension: ACR menu category (Gravel / Tarmac / Snow)
            "archive": None,
            "route_index": None,
        },
        "length_m": round(finish - start, 3),
        "total_distance_m": round(s1 - s0, 3),
        "track_type": "point_to_point",
        "direction": "forwards",
        "coordinates": {
            "frame": f"{area.crs} metres, offset by origin, absolute elevation",
            "origin": {"crs": area.crs, "easting": ox, "northing": oy},
            "axes": "x = east, y = up, z = south (right-handed, +Y up, glTF convention)",
            "start_geo": {"lat": round(lat, 7), "lon": round(lon, 7)},
        },
        "centreline": g.crossing.round(3).tolist(),
        # extension: the same line, smooth and close (the builder's road UVs: RoadUv.cs)
        "road_line": road_line(s, st, road.hl + road.hr, s0, s1),
        "gates": _gate_list(g),
        "timing": _timing(sec, g),
        "pacenotes": pacenotes,
        "triggers": _triggers(road, sec, g, st),
        "respawn": {
            "method": "gates",
            "notes": "use gate crossing / left / right; gates every ~10 m",
            "median_gate_spacing_m": round(float(np.median(np.diff(g.d))), 2),  # GATE_STEP, the timing points between
            "resetlines": None,
        },
        "collision": {
            "file": "collision.glb",
            "source": _source(area, "terrain mesh", ("terrain", "terrain_fine")),
            "corridor_m": CORRIDOR,
            "triangles": tri_total,
            "bounds": {"min": pos.min(axis=0).round(3).tolist(), "max": pos.max(axis=0).round(3).tolist()},
            "meshes": meshes,
            "flags": None,
        },
        "surfaces": [
            {
                "code": m["gltf_material"],
                "acr_physical_material": m["acr_physical_material"],
                "triangles": m["triangles"],
                "dr2": None,
            }
            for m in meshes
        ],
        "objects": objects,  # roadside ([roadside]: guardrails, walls) and scenery ([scenery]: trees, buildings), or None
        **drive_block(own),  # extension, with variants only: the full stage's own rally day items (#512)
        "render": render,
        "ground_bake": ground_bake,  # render/ground_bake/manifest.json summary (aerial imagery), or None
        # extension: render/land_cover/manifest.json summary; no key without a map (the rest of the file as it was)
        **({"land_cover": land_cover} if land_cover else {}),
        "links": [x.model_dump() for x in stage.config.links],  # extension: reference pages about the real stage
        # extension: menu images copied to menu/ and where each came from ("local" ones are never released)
        "menu": menu_images.copy_to(stage, out),
        "structures": structures,  # extension: bridged spans on the road (stage metres), no deck/rail objects yet
        # extension: road surface per stretch, distances on the gates[].distance scale, codes as in collision.meshes
        "surface_mix": menu_surface["mix_pct"],  # extension: % of the timed length per ACR category
        "surface_segments": surface_segments(runs, s0, start, finish, surfaces),
        "validation": {
            "ground_height_at_gates": {
                "checked": len(g.d),
                "missing": 0,
                "max_abs_dy_m": 0.0,
                "mean_abs_dy_m": 0.0,
                "note": "gates and road deck come from the same profile",
            },
            "collision_ccw_from_above": round(ccw, 4),
            "max_grade": round(float(g.gr.max()), 4),
            "steep_gate_steps": steep,
            "start_line": start_check,
        },
        "sources": {
            "producer": f"acr-map-generator {version('acr-map-generator')}",
            "stage": stage.name,
            "attribution": manifest.attributions(area),
            "credit": manifest.TOOL_CREDIT,
            "url": manifest.TOOL_URL,
            "section_m": [start, finish],
            "requested_start_m": sec.requested,
        },
    }
    # extension: the menu's difficulty, estimated from the pacenotes, with its inputs (export/difficulty.py, #415)
    ir["difficulty"] = difficulty.of(ir)
    if drives:
        from .variants import write_variants

        ir["variants"] = write_variants(stage, out, ir, sec, route_runs, drives, frame, surfaces, own)
    (out / "stage.json").write_text(json.dumps(ir, ensure_ascii=False), encoding="utf-8")
    credits.write(stage, out / credits.FILE)  # who made it, the tool, the design's licence, the open data

    yspan = float(pos[:, 1].max() - pos[:, 1].min())
    ext = _rotated_extent(np.vstack([g.crossing, g.left, g.right])[:, [0, 2]])
    print(
        f"  {ir_id}: {(finish - start) / 1000:.2f} km, {len(g.d)} gates, {tri_total:,} collision triangles "
        f"({', '.join(f'{c} {len(v):,}' for c, v in prims.items())}), ccw {ccw:.3f}"
    )
    print(
        f"  max grade between gates {g.gr.max():.1%}; start line grade {start_check['grade']:.1%}, width {start_check['width_m']} m"
    )
    print(f"  route extent (best rotation) {ext[0]:.0f} x {ext[1]:.0f} m, collision Y span {yspan:.0f} m")
    manifest.record_derived(
        area,
        f"stage_ir:{ir_id}",
        out / "stage.json",
        inputs=["terrain", "centreline"],
        osm_derived=False,
        stats={
            "length_m": round(finish - start, 1),
            "gates": len(g.d),
            "triangles": tri_total,
            "extent_m": [round(ext[0]), round(ext[1])],
            "y_span_m": round(yspan),
        },
    )
    return out


def start_check(s: np.ndarray, cl: np.ndarray, hw: np.ndarray, at: float) -> dict:
    """How plain the road is START_PLAIN m either side of `at`: sag off the chord (m), grade, narrowest width (m),
    and whether each passes."""
    a, b = max(0.0, at - START_PLAIN), min(float(s[-1]), at + START_PLAIN)
    k = (s >= a) & (s <= b)
    pa = np.array([np.interp(a, s, cl[:, 0]), np.interp(a, s, cl[:, 1])])
    pb = np.array([np.interp(b, s, cl[:, 0]), np.interp(b, s, cl[:, 1])])
    u = (pb - pa) / np.linalg.norm(pb - pa)
    sag = float(np.abs((cl[k, 0] - pa[0]) * u[1] - (cl[k, 1] - pa[1]) * u[0]).max())
    grade = float(abs(np.interp(b, s, cl[:, 2]) - np.interp(a, s, cl[:, 2])) / (b - a))
    width = float(2 * hw[k].min())
    return {
        "sag_m": sag,
        "grade": grade,
        "width_m": width,
        "straight": sag <= START_MAX_SAG,
        "level": grade < START_MAX_GRADE,
        "wide": width >= START_MIN_WIDTH,
    }


def fit_terrain(make, least, budget: int = TERRAIN_BUDGET):
    """The terrain with ZONES_LIGHT, or with ZONES_LONG when that exceeds `budget` triangles (said in the log).
    make(zones, coarser=, too_many=) -> (positions, primitives), the last two as build_tiles'; least(points, holes): at
    least how many triangles that mesh has, which settles most long stages before their mesh is made. Too close to the
    budget to tell, the mesh is made and counted, and made again when it is over."""
    told = 0

    def too_many(points, holes) -> bool:
        nonlocal told
        n = least(points, holes)
        told = n if n > SURELY_OVER * budget else 0
        return told > 0

    count = lambda prims: sum(len(v) for v in prims.values())  # noqa: E731
    pos, prims = make(ZONES_LIGHT, coarser=ZONES_LONG, too_many=too_many)
    over = f"over {told:,}" if told else f"{count(prims):,}"
    if not told:
        if count(prims) <= budget:
            return pos, prims
        pos, prims = make(ZONES_LONG)
    print(
        f"  terrain: {over} triangles 4 m apart from 60 to 200 m off the road, more than {budget:,}: "
        f"built 8 m apart there ({count(prims):,})"
    )
    return pos, prims


def place_start(s: np.ndarray, cl: np.ndarray, hw: np.ndarray, requested: float, given: bool) -> tuple[float, str]:
    """The start (m along the centreline) and a note: a start placemark stays where it is (warned about when the road
    there is not straight, level and wide); without one the first plain spot is taken, else the requested point."""
    if given:
        c = start_check(s, cl, hw, max(requested, RUN_UP))
        bad = [w for w, ok in (("straight", c["straight"]), ("level", c["level"]), ("wide", c["wide"])) if not ok]
        return requested, (f"WARNING: the start at {requested:.0f} m is not {', '.join(bad)}" if bad else "")
    try:
        start = _plain_start(s, cl, hw, requested)
    except ValueError:
        return (
            requested,
            f"WARNING: no straight, level, wide spot within {START_SEARCH:.0f} m; start at {requested:.0f} m",
        )
    note = f"start moved {requested:.0f} -> {start:.0f} m (straight, level, wide run-up)" if start != requested else ""
    return start, note


def _plain_start(s: np.ndarray, cl: np.ndarray, hw: np.ndarray, requested: float) -> float:
    """First start >= requested (and >= RUN_UP, so a run-up exists) with START_PLAIN m of plain road either side."""
    for st in np.arange(max(requested, RUN_UP), min(requested + START_SEARCH, s[-1] - START_PLAIN), 5.0):
        c = start_check(s, cl, hw, float(st))
        if c["straight"] and c["level"] and c["wide"]:
            return float(st)
    raise ValueError(f"no plain start within {START_SEARCH:.0f} m after {requested:.0f} m")


def _rotated_extent(xz: np.ndarray) -> tuple[float, float]:
    """Smallest-area rotated bounding box (1° steps) of 2D points, as (w, h) with w >= h."""
    best = (np.inf, 0.0, 0.0)
    c = xz - xz.mean(axis=0)
    for deg in range(180):
        r = np.radians(deg)
        rot = c @ np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]])
        w, h = np.ptp(rot[:, 0]), np.ptp(rot[:, 1])
        if w * h < best[0]:
            best = (w * h, max(w, h), min(w, h))
    return best[1], best[2]


# Hafren South's safe XZ region in acr-ref (StageBuild.SafeMin/Max) minus its 30 m minimum slack on each side
HOST_FIT = (802 - -1950 - 60, 2048 - -964 - 60)


def longest_fitting_section(
    stage: Stage, box: tuple[float, float] = HOST_FIT, step: float = 50.0
) -> tuple[float, float]:
    """Longest start..finish (m) whose gates incl. run-up/run-out fit box (w, h) at some rotation."""
    feat = read_feature(manifest.layer_path(stage.area, "centreline"))
    cl = np.array(feat["geometry"]["coordinates"])[:, :2]
    from ..process.centreline import stage_edges

    pad = float(np.max(np.maximum(*stage_edges(stage, feat))))
    s = arc_length(cl)
    W, H = box[0] - 2 * pad, box[1] - 2 * pad
    rots = [np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]]) for r in np.radians(np.arange(180))]

    def fits(a: float, b: float) -> bool:
        k = (s >= max(0.0, a - RUN_UP)) & (s <= min(s[-1], b + RUN_OUT))
        p = cl[k] - cl[k].mean(axis=0)
        for R in rots:
            q = p @ R
            w, h = np.ptp(q[:, 0]), np.ptp(q[:, 1])
            if (w <= W and h <= H) or (w <= H and h <= W):
                return True
        return False

    marks = np.arange(0.0, s[-1] + 1e-9, step)
    best, j = (0.0, 0.0), 0
    for i, a in enumerate(marks):
        j = max(j, i)
        while j + 1 < len(marks) and fits(a, marks[j + 1]):
            j += 1
        if marks[j] - a > best[1] - best[0]:
            best = (float(a), float(marks[j]))
    return best
