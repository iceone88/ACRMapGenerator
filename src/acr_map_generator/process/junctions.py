"""Junctions along the route: where an OSM road leaves it, and that side road's first STUB_M metres.

A rally closes the side roads with tape a little way in, so the stage needs each one's start, not the whole road.
A side road is an OSM way at a route node that the route does not take. It is followed from the junction until
STUB_M m, the end of the road or the route again; where it forks within STUB_M m it is cut there and each branch
goes on as a side road of its own, starting at the fork (so each piece has its own name and surface).

Output: <stage>/build/junctions/junctions.geojson, one LineString per side road (from the junction outward, working
CRS), with where it joins the route (m along the route guide (the stage's line)), which side, the angle to the direction of travel,
OSM's road class, surface and name, its length and why it stops. Paths and bridleways are found but off by default
(not roads for cars). OSM-derived (ODbL): used to measure and draw, never exported as is.

When the route file has a sideRoads folder for the stage ([junctions] from_file in the stage file), its lines are
the side roads instead, as drawn: from the end nearer the route (joined to it there) to the other end, the tape.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from ..core import manifest
from ..core.curve import arc_length, resample
from ..core.files import read_line
from ..core.stage import Stage
from .route import _key

STUB_M = 40.0  # m of each side road always kept (the tape is a little way in)
MAX_REACH_M = 200.0  # m at most, where the country is open and the road can be seen from the route
REACH_STEP = 2.0  # m between the samples along a side road that decide where it stops
TREES_ACROSS = 4.0  # m either side of the side road looked at for trees
TREES_SHARE = 0.5  # share of those samples over the canopy height (process/canopy.CANOPY_H): in the woods
EYE_M = 1.2  # m: a driver's eye at the junction
TARGET_M = 0.5  # m above the side road's ground that must be seen
OFF_BY_DEFAULT = ("path", "bridleway", "footway", "cycleway", "steps")  # found, but not roads for cars
DIR_M = 10.0  # m of road either way that give the directions at a junction
SNAP_M = 4.0  # m from the line: an OSM node this close is the route's


def find_side_roads(features: list[dict], guide: np.ndarray, stub_m=STUB_M) -> list[dict]:
    """The side roads along guide (the route's OSM nodes, working CRS): one dict per side road, see the module doc.
    Junctions are numbered in route order; a junction with two side roads (a crossroads) has two entries."""
    adj: dict[tuple, set] = defaultdict(set)
    tags: dict[tuple, dict] = {}
    for f in features:
        p = f["properties"]
        pts = [_key(*c[:2]) for c in f["geometry"]["coordinates"]]
        for a, b in zip(pts, pts[1:]):
            if a == b:
                continue
            adj[a].add(b)
            adj[b].add(a)
            tags[(a, b)] = tags[(b, a)] = p
    xy = np.asarray(guide, dtype=float)[:, :2]
    s = arc_length(xy)
    # the route's OSM nodes: those on the guide or within SNAP_M of it (a line moved by hand, or from a GPX, has its
    # vertices beside OSM's nodes, not on them), each at its distance along the guide
    from scipy.spatial import cKDTree

    at_m: dict[tuple, float] = {}
    nodes = list(adj)
    if nodes and len(xy) > 1:
        dense_s, dense = resample(xy, 0.5, s)
        d, k = cKDTree(dense).query(np.array(nodes, dtype=float))
        at_m = {nodes[i]: float(dense_s[k[i]]) for i in np.flatnonzero(d <= SNAP_M)}
    on_route = set(at_m)

    def along(m: float) -> np.ndarray:
        return np.array([np.interp(m, s, xy[:, 0]), np.interp(m, s, xy[:, 1])])

    out: list[dict] = []
    junction = 0
    for u in sorted(at_m, key=lambda n: (at_m[n], n)):
        m = at_m[u]
        starts = sorted(v for v in adj[u] if v not in on_route)
        if not starts:
            continue
        travel = along(min(m + DIR_M, s[-1])) - along(max(m - DIR_M, 0.0))
        length = stub_m(u) if callable(stub_m) else stub_m  # per junction (a zone), or one for all
        for v in starts:
            for line, stop, edge in _follow(adj, u, v, on_route, length):
                arr = np.array(line)
                seg = np.hypot(*np.diff(arr, axis=0).T)
                ls = np.r_[0, np.cumsum(seg)]
                angle = _angle(travel, arr, ls)
                p = tags[edge]  # the branch's own road (after the last fork)
                hw = p.get("highway", "")
                out.append(
                    {
                        "junction": junction,
                        "at": [float(u[0]), float(u[1])],  # the junction's point on the route
                        "m": round(m, 1),
                        "side": "left" if angle > 0 else "right",
                        "angle_deg": round(angle, 1),  # 0 = straight on, +90 = square to the left, ±180 = back
                        "highway": hw,
                        "surface": p.get("surface"),  # OSM's tag
                        "acr_surface": acr_surface(p),
                        "name": p.get("name"),
                        "osm_id": p.get("osm_id"),
                        "length_m": round(float(ls[-1]), 1),
                        "stop": stop,
                        "enabled": hw not in OFF_BY_DEFAULT,
                        "coords": arr.tolist(),
                    }
                )
        junction += 1
    return _merge_shared(out)


def _merge_shared(rows: list[dict]) -> list[dict]:
    """Side roads that meet (a triangle junction, two lanes into one road): the road they share is kept once, on
    the first; a later one from another junction stops where it joins it (stop "joins"). A side road that only
    leads back to the route over roads the others already cover is dropped."""
    owner: dict[tuple, int] = {}  # an edge (node pair, either way) -> the junction whose side road has it

    def edges(c):
        k = [_key(*p[:2]) for p in c]
        return [(a, b) if a <= b else (b, a) for a, b in zip(k, k[1:])]

    kept = []
    for r in sorted(rows, key=lambda r: r["stop"] == "route"):  # roads back to the route last
        es = edges(r["coords"])
        if r["stop"] == "route" and all(e in owner for e in es):
            continue  # covered by the others
        cut = next((i for i, e in enumerate(es) if owner.get(e, r["junction"]) != r["junction"]), None)
        if cut is not None:
            if cut == 0:
                continue
            r = {**r, "coords": r["coords"][: cut + 1], "stop": "joins"}
            c = np.array(r["coords"])
            r["length_m"] = round(float(np.hypot(*np.diff(c, axis=0).T).sum()), 1)
            es = es[:cut]
            if any(k["junction"] == r["junction"] and edges(k["coords"]) == es for k in kept):
                continue  # two branches that join the same road at the same place: one is enough
        for e in es:
            owner.setdefault(e, r["junction"])
        kept.append(r)
    kept.sort(key=lambda r: (r["m"], r["junction"]))
    return kept


def acr_surface(props: dict, gravel: str = "GravelHard") -> str:
    """The ACR surface of an OSM side road: tarmac when OSM says paved (surface tag, else the road type), else
    `gravel` (the same rule as the route's surfaces, core/surfaces.osm_paved)."""
    from ..core.surfaces import osm_paved

    paved, _ = osm_paved(props)
    return "TarmacSmooth" if paved is not False else gravel


def _angle(travel: np.ndarray, arr: np.ndarray, ls: np.ndarray) -> float:
    """Signed angle (deg) of a side road's first DIR_M m against the direction of travel (+ = to the left)."""
    t = min(DIR_M, ls[-1])
    out_dir = np.array([np.interp(t, ls, arr[:, 0]), np.interp(t, ls, arr[:, 1])]) - arr[0]
    cross = travel[0] * out_dir[1] - travel[1] * out_dir[0]
    return float(np.degrees(np.arctan2(cross, float(travel @ out_dir))))


def drawn_side_roads(lines: list[tuple], guide: np.ndarray, join_m: float = 30.0) -> list[dict]:
    """Side roads drawn in the route file (name, points in the working CRS[, ACR surface]), as find_side_roads
    returns them: each
    turned to start at the end nearer the route and joined to it there (the nearest point of the guide). A line
    whose end is on another side road (within BRANCH_M) is a branch of it: it starts there, at its junction. Lines
    that reach neither are left out. Junctions numbered in route order."""
    xy = np.asarray(guide, dtype=float)[:, :2]
    s = arc_length(xy)
    dense_s, dense = resample(xy, 0.5, s)

    def row(name, pts, surface, m, k0):
        travel = dense[min(k0 + int(10 / 0.5), len(dense) - 1)] - dense[max(k0 - int(10 / 0.5), 0)]
        ls = arc_length(pts)
        angle = _angle(travel, pts, ls)
        return {
            "m": round(m, 1),
            "side": "left" if angle > 0 else "right",
            "angle_deg": round(angle, 1),
            "highway": "drawn",
            "surface": None,
            "acr_surface": surface,  # None: not given in the route file
            "at": dense[k0].tolist(),
            "name": name or None,
            "osm_id": None,
            "length_m": round(float(ls[-1]), 1),
            "stop": "length",  # the drawn end is the tape
            "enabled": True,
            "coords": pts.tolist(),
            "_k": k0,
        }

    from scipy.spatial import cKDTree

    rows, rest = [], []
    arrays = [np.asarray(pts, dtype=float)[:, :2] for _, pts, *_ in lines]
    if not arrays:
        return []
    # both ends of every line against the guide at once: distance and index of the nearest dense point
    end_d, end_k = cKDTree(dense).query(np.array([[c[0], c[-1]] for c in arrays]).reshape(-1, 2))
    end_d, end_k = end_d.reshape(-1, 2), end_k.reshape(-1, 2)
    boxes = _boxes(arrays)

    def on_other(p: np.ndarray, me: int) -> bool:  # an end on another drawn side road: a branch of it
        near = [j for j in _near_boxes(boxes, p[None]) if j != me and len(arrays[j]) > 1]
        return bool(near) and bool((_seg_dist(p[None], *_segments([arrays[j] for j in near])[:2])[0] <= BRANCH_M).any())

    for n, (name, _pts, *more) in enumerate(lines):
        surface = more[0] if more else None
        pts = arrays[n]
        (d0, d1), (k0, k1) = end_d[n], (int(end_k[n, 0]), int(end_k[n, 1]))
        near_end = pts[0] if d0 <= d1 else pts[-1]
        if min(d0, d1) > join_m or (min(d0, d1) > BRANCH_M and on_other(near_end, n)):
            rest.append((name, pts, surface))
            continue
        if d1 < d0:
            pts, d0, k0 = pts[::-1], d1, k1
        if d0 > 0.25:
            pts = np.vstack([dense[k0], pts])
        rows.append(row(name, pts, surface, float(dense_s[k0]), k0))
    # branches: a line starting (or ending) on a side road already placed, joined to it there
    placed = [np.asarray(r["coords"], dtype=float) for r in rows]  # as placed (coords is their list)
    pboxes = _boxes(placed)
    while rest:
        left = []  # not by rest.remove: == on these tuples compares the point arrays (fails on two of one name)
        for item in rest:
            name, pts, surface = item
            ends = np.array([pts[0], pts[-1]])
            cand = _near_boxes(pboxes, ends)  # only these can be within BRANCH_M; in placement order
            a, b, own = _segments([placed[j] for j in cand])
            if not len(own):
                left.append(item)
                continue
            own = cand[own]
            d, q = _seg_dist(ends, a, b)
            j = d.argmin(axis=1)  # per end, its nearest segment (ties: the first side road placed)
            d0, d1 = d[0, j[0]], d[1, j[1]]
            e = 0 if d0 < d1 or (d0 == d1 and own[j[0]] <= own[j[1]]) else 1  # ties: the first road, then pts[0]
            if d[e, j[e]] > BRANCH_M:
                left.append(item)
                continue
            parent = rows[own[j[e]]]
            p2 = pts if e == 0 else pts[::-1]
            if d[e, j[e]] > 0.25:
                p2 = np.vstack([q[e, j[e]], p2])
            rows.append(row(name, p2, surface, parent["m"], parent["_k"]))
            placed.append(p2)
            pboxes = np.vstack([pboxes, _boxes([p2])])
        if len(left) == len(rest):
            break
        rest = left
    for name, _pts, _ in rest:
        print(f"  side road {name or '(no name)'}: neither on the route nor on another side road, left out")
    for r in rows:
        r.pop("_k", None)
    rows.sort(key=lambda r: r["m"])
    junction, last = -1, None
    for r in rows:
        if last is None or r["m"] - last > 1.0:
            junction += 1
        r["junction"] = junction
        last = r["m"]
    return rows


MAX_BRANCHES = 8  # side roads one junction road may fork into within its length (a dense lane network stops there)


BRANCH_M = 3.0  # m: a drawn side road starting this close to another one is a branch of it


def _segments(lines: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The segments of polylines (n, 2) in order: their starts, their ends and which line each is of."""
    a = [c[:-1] for c in lines if len(c) > 1]
    if not a:
        return np.empty((0, 2)), np.empty((0, 2)), np.empty(0, dtype=int)
    own = np.repeat(np.arange(len(lines)), [max(len(c) - 1, 0) for c in lines])
    return np.concatenate(a), np.concatenate([c[1:] for c in lines if len(c) > 1]), own


def _boxes(lines: list[np.ndarray]) -> np.ndarray:
    """Each polyline's extent (n, 4: x0, y0, x1, y1)."""
    if not lines:
        return np.empty((0, 4))
    return np.array([[*c.min(axis=0), *c.max(axis=0)] for c in lines])


def _near_boxes(boxes: np.ndarray, p: np.ndarray) -> np.ndarray:
    """The lines (in order) whose extent comes within BRANCH_M of any point p (P, 2): the only ones that can."""
    lo, hi = boxes[:, :2] - BRANCH_M, boxes[:, 2:] + BRANCH_M
    return np.flatnonzero(((p[:, None] >= lo) & (p[:, None] <= hi)).all(axis=2).any(axis=0))


def _seg_dist(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Distance from each point p (P, 2) to each segment a -> b (S, 2): (P, S), and the nearest points (P, S, 2)."""
    ab = b - a
    t = np.clip(((p[:, None] - a) * ab).sum(axis=2) / np.maximum((ab * ab).sum(axis=1), 1e-12), 0, 1)
    q = a + ab * t[..., None]
    return np.hypot(*np.moveaxis(q - p[:, None], 2, 0)), q


def _follow(adj, u, v, on_route: set, stub_m: float) -> list[tuple[list, str, tuple]]:
    """The road from u through v to stub_m m from the junction, cut where it forks: one piece from the junction to
    the first fork, then one per branch from that fork, and so on. Per piece its points, why it stops (length, end,
    route, fork, or branches when there are too many) and its first edge (its tags)."""
    out: list[tuple[list, str, tuple]] = []
    seen = {u}
    todo = [([u, v], float(np.hypot(v[0] - u[0], v[1] - u[1])), (u, v))]
    pieces = 1
    while todo:
        line, total, edge = todo.pop(0)
        seen.update(line)
        stop = "length"
        while total < stub_m:
            prev, cur = line[-2], line[-1]
            if cur in on_route:
                stop = "route"
                break
            nxt = sorted(w for w in adj[cur] if w != prev and w not in seen)
            if not nxt:
                stop = "end"
                break
            if len(nxt) > 1:
                if pieces + len(nxt) > MAX_BRANCHES:
                    stop = "branches"
                    break
                pieces += len(nxt)
                for w in nxt:  # each branch a piece of its own, from this fork
                    todo.append(([cur, w], total + float(np.hypot(w[0] - cur[0], w[1] - cur[1])), (cur, w)))
                stop = "fork"
                break
            line = line + [nxt[0]]
            seen.add(nxt[0])
            total += float(np.hypot(nxt[0][0] - cur[0], nxt[0][1] - cur[1]))
        if stop != "fork" and total > stub_m:  # cut the last segment at stub_m
            a_, b_ = np.array(line[-2]), np.array(line[-1])
            over = total - stub_m
            seg = float(np.hypot(*(b_ - a_)))
            line = line[:-1] + [tuple(b_ - (b_ - a_) * (over / seg))]
            stop = "length"
        out.append(([list(p) for p in line], stop, edge))
    return out


def _write(area, kind: str, side: list[dict], stats: dict, inputs: list[str]) -> Path:
    out = area.kind_dir(kind) / f"{kind}.geojson"
    fc = {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": area.crs}},
        "features": [
            {
                "type": "Feature",
                "properties": {k: v for k, v in r.items() if k != "coords"},
                "geometry": {"type": "LineString", "coordinates": r["coords"]},
            }
            for r in side
        ],
    }
    out.write_text(json.dumps(fc), encoding="utf-8")
    manifest.record_derived(area, kind, out, inputs=inputs, osm_derived=True, stats=stats)
    return out


def _read(area, kind: str) -> list[dict]:
    path = manifest.layer_path(area, kind)
    if path is None or not path.exists():
        return []
    return [
        {**f["properties"], "coords": f["geometry"]["coordinates"]}
        for f in json.loads(path.read_text("utf-8"))["features"]
    ]


def _guide(area) -> np.ndarray:
    guide_path = manifest.layer_path(area, "reach")
    if guide_path is None:
        raise FileNotFoundError("needs the route guide first")
    return read_line(guide_path)


def build_side_candidates(stage: Stage) -> Path:
    """The side roads that may be kept: the route file's (as drawn), else OSM's to MAX_REACH_M (the junctions step
    then keeps as much of them as can be seen)."""
    area = stage.area
    roads = manifest.layer_path(area, "roads")
    if roads is None:
        raise FileNotFoundError(f"needs the roads first; run: build {stage.name}")
    features = json.loads(roads.read_text(encoding="utf-8"))["features"]
    guide = _guide(area)
    jc = stage.config.junctions
    if jc.from_file:  # the route file's sideRoads folder: these and only these
        from pyproj import Transformer

        t = Transformer.from_crs("EPSG:4326", area.crs, always_xy=True)
        lines = [(sr.name, np.column_stack(t.transform(*np.array(sr.points).T)), sr.surface) for sr in jc.side_roads]
        side = drawn_side_roads(lines, guide)
    else:
        side = find_side_roads(features, guide, stub_m=MAX_REACH_M)
    stats = {"side_roads": len(side), "source": "file" if jc.from_file else "osm", "max_m": MAX_REACH_M}
    print(
        f"  {len(side)} side-road pieces to look at ({'route file' if jc.from_file else f'OSM, to {MAX_REACH_M:.0f} m'})"
    )
    return _write(area, "side_candidates", side, stats, ["roads", "route"])


def build_junctions(stage: Stage) -> Path:
    """The side roads kept: the route file's as drawn; OSM's cut where they go into the woods or out of sight of the
    route (at least STUB_M m each)."""
    area = stage.area
    side = _read(area, "side_candidates")
    from_file = stage.config.junctions.from_file
    if not from_file:
        from ..core.raster import load_terrain, load_tiles

        side = trim_by_view(side, load_tiles(area, "canopy"), load_terrain(area))
    n_j = len({r["junction"] for r in side})
    kinds: dict[str, int] = defaultdict(int)
    for r in side:
        kinds[r["highway"]] += 1
    stops: dict[str, int] = defaultdict(int)
    for r in side:
        stops[r["stop"]] += 1
    stats = {
        "junctions": n_j,
        "side_roads": len(side),
        "enabled": sum(r["enabled"] for r in side),
        "by_highway": dict(sorted(kinds.items(), key=lambda kv: -kv[1])),
        "stops": dict(stops),
        "stub_m": STUB_M,
        "max_m": MAX_REACH_M,
        "source": "file" if from_file else "osm",
    }
    print(
        f"  {n_j} junctions, {len(side)} side roads ({stats['enabled']} kept): "
        + ", ".join(f"{k} {v}" for k, v in stats["by_highway"].items())
        + ("" if from_file else f"; stops: {dict(stops)}")
    )
    return _write(area, "junctions", side, stats, ["side_candidates", "canopy", "terrain"])


def trim_by_view(rows: list[dict], canopy, dtm) -> list[dict]:
    """OSM side roads (pieces cut at forks, to MAX_REACH_M) cut where the country closes: from STUB_M m from the
    junction on, at the first point in the woods (trees over the canopy height on TREES_SHARE of the road's width
    and TREES_ACROSS m either side) or out of sight of a driver at the junction (the terrain in the way). A piece
    whose parent was cut goes. canopy None: by sight alone."""
    from .canopy import CANOPY_H

    def key(p) -> tuple:
        return (round(p[0], 2), round(p[1], 2))

    out: list[dict] = []
    reach_end: dict[tuple, float] = {}  # a kept piece's far end -> its reach from the junction
    cut_ends: set[tuple] = set()  # far ends of pieces cut short or dropped: nothing goes on from them
    todo = list(rows)
    for _ in range(MAX_BRANCHES + 2):  # parents before their branches
        later = []
        for r in todo:
            c = np.array(r["coords"], dtype=float)[:, :2]
            start = key(c[0])
            if start in cut_ends:
                cut_ends.add(key(c[-1]))
                continue
            is_root = np.hypot(*(c[0] - np.array(r.get("at", c[0])[:2]))) < 0.5
            if not is_root and start not in reach_end:
                later.append(r)
                continue
            offset = 0.0 if is_root else reach_end[start]
            ls = arc_length(c)
            t, pts = resample(c, REACH_STEP, ls)
            reach = offset + t
            look = reach > STUB_M
            bad = np.zeros(len(t), bool)
            why = np.array([""] * len(t), dtype=object)
            if look.any():
                if canopy is not None:
                    d = np.gradient(pts, axis=0)
                    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
                    nrm = np.column_stack([-d[:, 1], d[:, 0]])
                    across = np.arange(-TREES_ACROSS, TREES_ACROSS + 1e-9, 1.0)
                    h = canopy.sample(pts[:, 0:1] + nrm[:, 0:1] * across, pts[:, 1:2] + nrm[:, 1:2] * across)
                    trees = np.nanmean(np.where(np.isnan(h), 0.0, h > CANOPY_H), axis=1) >= TREES_SHARE
                    bad |= look & trees
                    why[look & trees] = "trees"
                eye = np.array(r.get("at", c[0])[:2], dtype=float)
                hidden = ~_seen(dtm, eye, pts)
                bad |= look & hidden & (why == "")
                why[look & hidden & (why == "")] = "hidden"
            if bad.any():
                k = int(np.argmax(bad))
                keep = max(float(t[k - 1]) if k > 0 else 0.0, 0.0)
                cut_ends.add(key(c[-1]))
                if keep <= 0.5:
                    continue  # nothing of it left
                j = int(np.searchsorted(ls, keep))
                end = c[j - 1] + (c[j] - c[j - 1]) * ((keep - ls[j - 1]) / max(ls[j] - ls[j - 1], 1e-9))
                c = np.vstack([c[:j], end])
                r = {**r, "coords": c.tolist(), "stop": str(why[k]), "length_m": round(keep, 1)}
            else:
                reach_end[key(c[-1])] = offset + float(ls[-1])
            out.append(r)
        if not later:
            break
        todo = later
    return out


def _seen(dtm, eye: np.ndarray, pts: np.ndarray, n: int = 24) -> np.ndarray:
    """For each point: can a driver at eye (EYE_M above the ground) see TARGET_M above the ground there, over the
    terrain (DTM: trees and buildings are not in it)?"""
    z_eye = float(dtm.sample(np.array([eye[0]]), np.array([eye[1]]))[0]) + EYE_M
    z_t = dtm.sample(pts[:, 0], pts[:, 1]) + TARGET_M
    f = np.linspace(0.05, 0.95, n)[None, :]
    xs = eye[0] + (pts[:, 0:1] - eye[0]) * f
    ys = eye[1] + (pts[:, 1:2] - eye[1]) * f
    ground = dtm.sample(xs, ys)
    sight = z_eye + (z_t[:, None] - z_eye) * f
    blocked = np.nan_to_num(ground - sight, nan=-1.0) > 0.0
    return ~blocked.any(axis=1) | np.isnan(z_t) | np.isnan(z_eye)


SIDE_BUFFER = 25.0  # m either side of a side road: the fine terrain and the canopy fetched around it too


def side_road_lines(stage: Stage, kind: str = "junctions") -> list[np.ndarray]:
    """The kept side roads (working CRS), from the junctions step (or the candidates: kind "side_candidates");
    empty when there is none."""
    path = manifest.layer_path(stage.area, kind)
    if path is None or not path.exists():
        return []
    return [
        np.array(f["geometry"]["coordinates"], dtype=float)[:, :2]
        for f in json.loads(path.read_text(encoding="utf-8"))["features"]
        if f["properties"].get("enabled", True) and len(f["geometry"]["coordinates"]) > 1
    ]


def side_road_points(stage: Stage, step: float) -> np.ndarray:
    """Points every step m along the kept side roads (working CRS), for the point cloud; empty when none."""
    path = manifest.layer_path(stage.area, "junctions")
    if path is None or not path.exists():
        return np.empty((0, 2))
    pts = []
    for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
        if not f["properties"].get("enabled", True):
            continue
        a = np.array(f["geometry"]["coordinates"], dtype=float)[:, :2]
        pts.append(resample(a, step)[1])
    return np.vstack(pts) if pts else np.empty((0, 2))
