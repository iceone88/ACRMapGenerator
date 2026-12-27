"""The 3D view's scene of a Stage IR: its ground texture, trees, buildings and roadside, as simple shapes."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..core import manifest
from ..core.planting import planted
from ..core.stage import load_stage, terrain_text
from . import view_cache

GROUND_PX = 8192  # the 3D view's ground texture, longer side


TREE_TEMPLATE = "acrmg_tree"  # the IR's scenery templates: trees, and the buildings (game houses, boxes, façades)
CONIFER_KINDS = frozenset(
    {
        "conifer",
        "cypress",
        "cypress_wild",
        "blackpine",
        "larch",
        "spruce",
        "spruce_monte_carlo",
        "spruce_sweden",
        "spruce_wales",
        "aleppo_pine",
    }
)


BUILDING_TEMPLATES = ("acrmg_house", "acrmg_building")


def ir_scenery(ir: dict, scenery_dir: Path, by_hand: list[dict] = ()) -> dict:
    """The trees and buildings a Stage IR places, as simple shapes for the 3D view, in IR coordinates: trees
    [[x, y, z, height, crown_r, conifer]] (y the ground under it), buildings [[x, y, z, length, width, angle, height]]
    (y its base, angle about y: the length along (cos, 0, -sin)). Both as the IR has them: a tree of the build's
    scenery/trees.json at an IR tree's place (the IR has the game's mesh, not the tree's measured height); a building
    piece from its IR instance (cut back from the road, split when long): a box's size is its scale, a game house's its
    mesh's extents (game_assets.HOUSES) times its scale. Trees only with the build's scenery.
    by_hand: the trees planted by hand (core.planting.planted)."""
    from ..export.game_assets import HOUSES
    from ..export.scenery import house_template

    o = ir["coordinates"]["origin"]
    e0, n0 = o["easting"], o["northing"]
    inst = ir.get("objects", {}).get("instances", [])
    out_t = []
    try:
        trees = json.loads((scenery_dir / "trees.json").read_text(encoding="utf-8"))["trees"]
    except (OSError, ValueError, KeyError):
        trees = []
    trees = [*trees, *by_hand]
    if trees:
        placed = {
            (round(i["transform"]["position"][0], 1), round(i["transform"]["position"][2], 1)): (
                i["transform"]["position"][1]
            )
            for i in inst
            if i["template"].startswith(TREE_TEMPLATE)
        }
        for t in trees:
            x, z = round(round(t["x"] - e0, 3), 1), round(round(n0 - t["y"], 3), 1)  # rounded as the IR's first
            if (x, z) in placed:
                out_t.append([x, round(placed[x, z], 2), z, t["height"], t["crown_r"], t["kind"] in CONIFER_KINDS])
    houses = {house_template(n): v for n, v in HOUSES.items()}
    out_b = []
    for i in inst:
        tpl = i["template"]
        if not tpl.startswith(BUILDING_TEMPLATES):
            continue
        tr = i["transform"]
        (x, y, z), (sx, sy, sz), q = tr["position"], tr["scale"], tr["rotation"]
        if tpl in houses:  # the game's house: its extents, as the IR's preview box of it
            m = houses[tpl]
            length, width, height = m.ex * sx, m.ey * sz, m.top * sy
        else:  # a box (or one with façades): the unit box scaled
            length, width, height = sx, sz, sy
        angle = 2 * float(np.arctan2(q[1], q[3]))  # a turn about y (export.ir_objects.yaw_quat)
        out_b.append([x, y, z, round(length, 2), round(width, 2), round(angle, 5), round(height, 2)])
    return {"trees": out_t, "buildings": out_b}


def ir_roadside(ir: dict, drive: dict | None = None) -> dict | None:
    """What stands beside the road in a Stage IR (guardrails, walls, rockfaces, fences, the rally day's), for the 3D
    view: the preview meshes' file (render/objects.glb, a node per template) and per template its pieces as
    [x, y, z, qx, qy, qz, qw, sx, sy, sz] (IR coordinates). None when the IR places none. With variants, the own rally day
    items of the drive shown are there too (`drive_objects`, #512): the full stage's, from the main stage.json, or
    those of the variant whose stage.json is `drive`."""
    from ..export import roadside as rs
    from ..export.rally_objects import PREFIX as RALLY

    kinds = (RALLY, rs.GUARD_TEMPLATE, rs.WALL_TEMPLATE, rs.PARAPET_TEMPLATE, rs.ROCK_TEMPLATE, rs.LINE_TEMPLATE)
    obj = ir.get("objects") or {}
    own = ((ir if drive is None else drive).get("drive_objects") or {}).get("instances", [])
    pieces: dict[str, list] = {}
    for i in [*obj.get("instances", []), *own]:
        if not i["template"].startswith(kinds):
            continue
        tr = i["transform"]
        sc = tr.get("scale") or [1.0, 1.0, 1.0]
        pieces.setdefault(i["template"], []).append(
            [round(float(v), 4) for v in (*tr["position"], *tr["rotation"], *sc)]
        )
    file = (obj.get("render") or {}).get("file")
    return {"file": file, "pieces": pieces} if pieces and file else None


def ir_scene(stage_id: str, variant: str | None = None, drive: str | None = None) -> dict:
    """What the 3D view loads for a Stage IR: its folder and files (collision.glb, render/vista.glb), one aerial
    texture for the ground (made from the imagery tiles and kept in <stage>/build/viewer/), and the centre line,
    gates, timing and steep stretches in IR coordinates (x east, y up, z south, metres from the origin).

    drive: one of the stage's [[variants]] (by name): the full stage's level (its terrain, scenery, what stands
    beside the road) with that variant's road, gates, timing and own rally items (its stage.json, export/variants.py);
    "exists": False with "drive" before Build made it."""
    from .map_views import drive_file, drive_steep

    st = load_stage(stage_id)
    paths = [p for p in view_cache.ir_paths(st) if p.exists()]
    if not paths:
        return {"stage_id": stage_id, "exists": False}
    path = next((p for p in paths if p.parent.name == variant), paths[0])
    j = json.loads(path.read_text(encoding="utf-8"))
    dj = None
    if drive:
        dp = drive_file(path, j, drive)
        if dp is None:
            return {"stage_id": stage_id, "exists": False, "drive": drive}
        dj = json.loads(dp.read_text(encoding="utf-8"))
    road = dj or j  # the road driven: the variant's, or the full stage's
    ir_dir = path.parent
    b = j["collision"]["bounds"]
    o = j["coordinates"]["origin"]
    # the ground texture covers the collision mesh: easting / northing of its corners
    area = [
        o["easting"] + b["min"][0],
        o["northing"] - b["max"][2],
        o["easting"] + b["max"][0],
        o["northing"] - b["min"][2],
    ]
    out = st.area.data_dir / "viewer" / f"{ir_dir.name}_ground.jpg"
    ground = _ground_texture(st, area, out, path)
    return {
        "stage_id": stage_id,
        "exists": True,
        "variant": ir_dir.name,
        "dir": str(ir_dir),
        "origin": {"crs": o["crs"], "easting": o["easting"], "northing": o["northing"]},
        "collision": "collision.glb",
        "vista": next((r["file"] for r in j.get("render", []) if r.get("kind") == "vista"), None),
        "ground": {"path": str(ground), "bounds_xz": [b["min"][0], b["min"][2], b["max"][0], b["max"][2]]}
        if ground
        else None,
        "centreline": road["centreline"],
        "gates": [[g["left"], g["right"], g["distance"]] for g in road["gates"]],
        "timing": [
            {"type": t["type"], "split_id": t.get("split_id"), "left": t["left"], "right": t["right"]}
            for t in road["timing"]
        ],
        "steep": [
            x["distance"]
            for x in (drive_steep(road["gates"])[0] if dj else j.get("validation", {}).get("steep_gate_steps", []))
        ],
        "length_m": road.get("length_m"),
        "name": road.get("name"),
        "drive": drive if dj else None,
        # the level's own gates: its Ground look's worn edges are on their scale, whichever road is driven
        "level_gates": [[g["left"], g["right"], g["distance"]] for g in j["gates"]] if dj else None,
        "scenery": ir_scenery(j, st.area.data_dir / "scenery", planted(st)),
        "roadside": ir_roadside(j, dj),
        "native_ground": _native_ground(stage_id, st, j, ir_dir),
    }


def _native_ground(stage_id: str, st, ir: dict, ir_dir: Path) -> dict | None:
    """The stage's Ground look for the 3D view (builds/ground_look.py), `enabled` when the stage has it on (the view
    starts in it then, else in the aerial imagery, and switches between the two). Read from
    the stage file with its Terrain draft (as the Terrain step shows it): Install takes it from the stage file, and the
    Stage IR needs no new build for it. `cover`: the land cover map's picture (path, bounds_xz), with land_cover and a
    map in the Stage IR, else None."""
    from ..native_terrain_texturing import read
    from . import ground_look

    cfg = read(terrain_text(stage_id))
    from ..install.stage_spec import road_style

    out = {"enabled": cfg["enabled"]} | ground_look.look(cfg) | ground_look.worn_edges(ir, road_style(ir_dir))
    colours = out.pop("cover")
    out["cover"] = ground_look.cover_image(ir_dir, colours, st.area.data_dir / "viewer") if cfg["land_cover"] else None
    return out


def _ground_texture(st, area: list[float], out: Path, ir_json: Path) -> Path | None:
    """One north-up JPEG of the imagery tiles over area (E0, N0, E1, N1): the coarse tier first, then the sharp
    tiles along the road. Remade when the Stage IR was built again."""
    from PIL import Image

    index = manifest.layer_path(st.area, "imagery")
    if index is None or not index.exists():
        return None
    viewer = view_cache.Viewer(st, "stage_ir")
    if viewer.current(out, ir_json):
        viewer.save()
        return out
    idx = json.loads(index.read_text(encoding="utf-8"))
    e0, n0, e1, n1 = area
    scale = GROUND_PX / max(e1 - e0, n1 - n0)  # px per metre
    img = Image.new("RGB", (round((e1 - e0) * scale), round((n1 - n0) * scale)), (96, 110, 80))
    order = {t["name"]: k for k, t in enumerate(idx["tiers"])}
    for t in sorted(idx["tiles"], key=lambda t: -order.get(t["tier"], 0)):  # the coarse tier (listed last) first
        te0, tn0, te1, tn1 = t["bounds"]
        # only the part of the tile over the area: a Sentinel-2 tile is 20 km across, scaled whole to the texture's
        # metres it would be tens of thousands of pixels wide (gigabytes)
        ce0, cn0, ce1, cn1 = max(te0, e0), max(tn0, n0), min(te1, e1), min(tn1, n1)
        x0, y0 = round((ce0 - e0) * scale), round((n1 - cn1) * scale)
        x1, y1 = round((ce1 - e0) * scale), round((n1 - cn0) * scale)
        if x1 - x0 < 1 or y1 - y0 < 1:
            continue
        with Image.open(index.parent / t["file"]) as tile:
            px_m = tile.width / (te1 - te0)  # tile pixels per metre
            box = ((ce0 - te0) * px_m, (tn1 - cn1) * px_m, (ce1 - te0) * px_m, (tn1 - cn0) * px_m)
            part = tile.convert("RGB").resize((x1 - x0, y1 - y0), Image.Resampling.BILINEAR, box=box)
            img.paste(part, (x0, y0))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=85)
    viewer.made(out)
    viewer.save()
    return out
