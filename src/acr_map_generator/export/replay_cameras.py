"""The replay's TV cameras beside the road, placed so the car stays in sight: <Stage IR>/replay/cameras.json, read by the
builder (builder/docs/stage-ir.md, "replay cameras"; what it does not find there it places by the ground alone).

Each camera films one stretch of the road, from where the one before hands over to where the next one takes it. Where the
cameras stand and where they hand over is chosen together, over the whole road:

1. Sight: the Stage IR as built on a grid of CELL m near the road: the top of what stands on the ground (collision.glb, then
   the houses, walls, rocks and bushes of `objects`, each as large as its mesh in render/objects.glb) and the trees' crowns
   with the air below them. A camera sees the car where the straight line between them meets neither.
2. Places: on both sides of the road every STEP m, at the OUT_M distances and OVER_ROAD_M heights, clear of every part of
   the road and, as far as there is a choice, of what stands there.
3. Set by hand ([replay], core/replay.py): a camera put somewhere stands there and is used once, for any length of road up to
   LONGEST_M; near a place turned off (OFF_M of road) none of 2 is tried.
4. The choice: the stretches and cameras with the least cost over the road (dynamic programming over its STEP m points):
   the metres of road the camera in use does not see, then how usual the camera is. The usual is that of the game's own
   stages (1250 cameras measured): a camera per 150 m of road, 6 m from the centre line, 2 m up, 40 % into its stretch.

A stage's variants ([[variants]], export/variants.py) have cameras of their own, <Stage IR>/variants/<name>/replay/cameras.json:
each drives another part of the road, or from its other end, so it needs other stretches and, seen from there, other places;
and its own set by hand ([[variants]] replay: taken from the full stage's when it is made, then its own; without, the
full stage's).

Distances along the road are on the Stage IR's gates[].distance scale."""

from __future__ import annotations

import json
import struct
from concurrent.futures import ThreadPoolExecutor
from functools import cached_property
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from ..core.replay import FRAME_DEFAULT_M, ReplayConfig
from .mesh_ground import MeshGround

SCHEMA = "replay_cameras/1"
FILE = "replay/cameras.json"  # in the Stage IR's folder

CAR_M = 1.0  # the point of the car that is looked for, over the road
STEP = 10.0  # m of road between the places tried, and between the hand-overs tried
USUAL_M, SHORTEST_M, LONGEST_M = 150.0, 70.0, 260.0  # m of road per camera
USUAL_PLACE, PLACE_FROM, PLACE_TO = 0.4, 0.15, 0.75  # where in its stretch a camera stands, as a part of it
FROM_CENTRE_M, CLEAR_M = 6.0, 2.0  # from the centre line; beyond the edge of any part of the road, at least
OUT_M = (0.0, -1.5, 2.0, 4.5, 8.0)  # further out than that (nearer: where CLEAR_M leaves room)
OVER_ROAD_M, OVER_GROUND_M = (2.0, 3.5, 5.0), 1.5  # the lens over the road, and over the ground it stands on at least
GROUND_TO = 12.0  # m over the road: no camera stands on ground higher than this
# what a camera costs besides the metres it does not see, in the same metres
LENGTH_COST = 20.0  # 100 m of road more or less than USUAL_M (by the square)
PLACE_COST = 20.0  # the whole stretch away from USUAL_PLACE
OUT_COST, HEIGHT_COST = 0.5, 1.0  # per metre further out or nearer, and higher
DROP_COST, DROP_M = 1.0, 5.0  # per metre the ground is below the road (the camera is in the air there), to DROP_M
BLOCKED_COST = 150.0  # in a tree or a wall: only where the road has no other place for long

CELL = 1.0  # m: the grid of what stands beside the road
BAND_M = 60.0  # m from the road the grid reaches; beyond it nothing is seen
TILE = 64  # cells along a side of the blocks the grid is kept in
ROOM_M = 0.5  # nothing nearer above or below a camera than this
LOW_M = 0.6  # what is lower than this hides nothing (grass, small stones)
CHUNK = 1_000_000  # points looked up in the grid at a time
GAP_M = 10.0  # m of road out of sight that are worth a line
OFF_M = 75.0  # m of road before and after a place turned off without a camera


def _glb(path: Path) -> tuple[dict, memoryview]:
    """A .glb's JSON and its binary chunk."""
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20 : 20 + n]), memoryview(data)[28 + n :]


def _read(gltf: dict, blob: memoryview, accessor: int) -> np.ndarray:
    a = gltf["accessors"][accessor]
    at = gltf["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)
    vec = 3 if a["type"] == "VEC3" else 1
    out = np.frombuffer(blob, np.float32 if a["componentType"] == 5126 else np.uint32, a["count"] * vec, at)
    return out.reshape(-1, vec)


class _Road:
    """The Stage IR's road by distance: its centre line (road_line: x, y, z, width, evenly spaced) and its measured edges
    (the gates'), which are not always half its width from the line."""

    def __init__(self, ir: dict):
        self.line, self.length = np.array(ir["road_line"], float), ir["total_distance_m"]
        self.s = np.linspace(0, self.length, len(self.line))
        self.tree = cKDTree(self.line[:, [0, 2]])
        at = [g["distance"] for g in ir["gates"]]
        self.edges = {
            side: np.column_stack([np.interp(self.s, at, [g[name][k] for g in ir["gates"]]) for k in (0, 2)])
            for side, name in ((1, "right"), (-1, "left"))
        }
        self.edge_tree = cKDTree(np.vstack(list(self.edges.values())))
        # the road as the builder measures it (RoadCorridor): the gates' centre line, from it to each side as far as the
        # gate's edge is from its centre point (more than abreast where the gate is skewed), in between from one to the next
        gates = ir["gates"]
        centre = ir.get("centreline") or self.at(np.array(at, float))[:, :3].tolist()
        self._at = np.array(at, float)
        self._c = np.array(centre, float)[:, [0, 2]]
        self._width = {
            side: np.linalg.norm(np.array([g[name] for g in gates], float)[:, [0, 2]] - self._c, axis=1)
            for side, name in ((1, "right"), (-1, "left"))
        }
        ahead = np.diff(self._c, axis=0)
        to_left = np.array([g["left"] for g in gates], float)[:-1][:, [0, 2]] - self._c[:-1]
        self._left = np.sign(ahead[:, 0] * to_left[:, 1] - ahead[:, 1] * to_left[:, 0])
        self._ctree = cKDTree(self._c)

    def at(self, s) -> np.ndarray:
        """x, y, z, width at s."""
        return np.column_stack([np.interp(s, self.s, c) for c in self.line.T])

    def right(self, s) -> np.ndarray:
        """Unit vectors to the right of the road (x, z) at s."""
        d = self.at(np.minimum(s + 1, self.length))[:, [0, 2]] - self.at(np.maximum(s - 1, 0))[:, [0, 2]]
        d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        return np.column_stack([-d[:, 1], d[:, 0]])

    def clear(self, xz: np.ndarray) -> np.ndarray:
        """m from each place to the nearest edge of any part of the road: by the measured edges, the road line's width
        and the builder's measure (its check holds the cameras to CLEAR_M by that one)."""
        d, k = self.tree.query(xz)
        return np.minimum(np.minimum(self.edge_tree.query(xz)[0], d - self.line[k, 3] / 2), self._corridor(xz))

    def _corridor(self, xz: np.ndarray, near: int = 8) -> np.ndarray:
        """m from each place to the road's edge as the builder measures it (RoadCorridor.Query), over the segments of the
        `near` nearest gates: those of a road within some metres, the only clearances looked at."""
        xz = np.atleast_2d(np.asarray(xz, float))
        n = len(self._c)
        if n < 2 or not len(xz):
            return np.full(len(xz), np.inf)
        _, k = self._ctree.query(xz, k=min(near, n))
        k = k.reshape(len(xz), -1)
        seg = np.clip(np.concatenate([k - 1, k], axis=1), 0, n - 2)
        a, b = self._c[seg], self._c[seg + 1]
        e = b - a
        u = np.clip(((xz[:, None] - a) * e).sum(2) / np.maximum((e * e).sum(2), 1e-12), 0, 1)
        v = xz[:, None] - (a + u[..., None] * e)
        left = np.sign(e[..., 0] * v[..., 1] - e[..., 1] * v[..., 0]) == self._left[seg]
        w = {side: lw[seg] + u * (lw[seg + 1] - lw[seg]) for side, lw in self._width.items()}
        return (np.linalg.norm(v, axis=2) - np.where(left, w[-1], w[1])).min(1)

    def half(self, s: np.ndarray, side: np.ndarray) -> np.ndarray:
        """m from the centre line to the road's edge on that side (1: right) at s: the edge's, or the builder's where it
        has the road wider (a skewed gate)."""
        out = np.empty(len(s))
        for k, e in self.edges.items():
            far = np.linalg.norm(e - self.line[:, [0, 2]], axis=1)
            out[side == k] = np.maximum(
                np.interp(s[side == k], self.s, far), np.interp(s[side == k], self._at, self._width[k])
            )
        return out


class Sight:
    """What stands between two places near the road, on a grid of CELL m kept in blocks of TILE x TILE cells, those near the
    road only: block 0 is everywhere else. pos, prims: the ground's mesh (MeshGround)."""

    def __init__(self, road: _Road, pos: np.ndarray, prims: dict[str, np.ndarray]):
        side = CELL * TILE
        xz = road.line[:, [0, 2]]
        self.lo = np.floor(xz.min(0) - BAND_M) - side  # a ring of blocks 0 all round
        size = ((xz.max(0) + BAND_M - self.lo) // side).astype(int) + 2
        self.last = size * TILE - 1
        ij = np.indices(size).reshape(2, -1).T
        near = road.tree.query(self.lo + (ij + 0.5) * side, distance_upper_bound=BAND_M + side * np.sqrt(0.5))[0]
        ij = ij[np.isfinite(near)]
        self.block = np.zeros(size, np.int64)  # where each block starts in the flat arrays
        self.block[tuple(ij.T)] = np.arange(1, len(ij) + 1) * TILE**2
        cells = (np.indices((TILE, TILE)).reshape(2, -1).T + 0.5) * CELL
        at = (self.lo + ij[:, None] * side + cells).reshape(-1, 2)
        d, k = road.tree.query(at, distance_upper_bound=BAND_M)
        band = np.flatnonzero(np.isfinite(d))
        h = MeshGround(pos, prims, (0.0, 0.0)).height(at[band] * [1, -1], road.line[k[band], 1])
        # beyond the band, and where there is no ground: nothing is seen through it
        self.ground = np.full((len(ij) + 1) * TILE**2, np.inf, np.float32)
        self.ground[band + TILE**2] = np.where(np.isfinite(h), h, np.inf)
        self.top = self.ground.copy()
        self.crown_lo, self.crown_hi = np.full_like(self.top, np.inf), np.full_like(self.top, -np.inf)

    def cell(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        """The grid's cell at each place: its index in the flat arrays."""
        i = np.clip((x - self.lo[0]) / CELL, 0, self.last[0]).astype(np.int64)
        j = np.clip((z - self.lo[1]) / CELL, 0, self.last[1]).astype(np.int64)
        return self.block[i // TILE, j // TILE] + i % TILE * TILE + j % TILE

    def add(self, shape: np.ndarray, at: np.ndarray, turn: np.ndarray, scale: np.ndarray) -> None:
        """Objects of one shape (its mesh's vertices): their places (n, 3), quaternions (n, 4) and scales (n, 3). A shape
        that is widest above its foot (a tree) is a cone there, with air below; the others are boxes from the ground up."""
        lo, hi = shape.min(0), shape.max(0)
        r = np.hypot(shape[:, 0], shape[:, 2])
        base = shape[r > 0.6 * r.max(), 1].min()  # the lowest of its wide part
        crown = base - lo[1] > LOW_M
        # its top, as points near enough for every cell under the largest
        n = np.ceil((hi - lo) * scale.max(0) / (0.7 * CELL)).astype(int) + 1
        x, z = (g.ravel() for g in np.meshgrid(*(np.linspace(lo[c], hi[c], n[c]) for c in (0, 2)), indexing="ij"))
        out = np.hypot(x, z) / r.max()
        points = np.column_stack([x, hi[1] - (hi[1] - base) * out if crown else np.full(len(x), hi[1]), z])
        if crown:
            points = points[out <= 1]
        matrix = Rotation.from_quat(turn).as_matrix() * scale[:, None]
        n = max(1, CHUNK // len(points))
        for k in range(0, len(at), n):
            w = points @ matrix[k : k + n].transpose(0, 2, 1) + at[k : k + n, None]
            cell, high = self.cell(w[..., 0], w[..., 2]).ravel(), w[..., 1].ravel().astype(np.float32)
            if crown:
                foot = (at[k : k + n, 1] + base * scale[k : k + n, 1]).astype(np.float32)
                np.minimum.at(self.crown_lo, cell, np.repeat(foot, len(points)))
                np.maximum.at(self.crown_hi, cell, high)
            else:
                np.maximum.at(self.top, cell, high)

    def _hit(self, x: np.ndarray, y: np.ndarray, z: np.ndarray, room: float = 0.0) -> np.ndarray:
        """Whether something stands at each place, or within `room` m above or below it."""
        c = self.cell(x, z)
        return (y < self.top[c] + room) | ((y > self.crown_lo[c] - room) & (y < self.crown_hi[c] + room))

    def free(self, p: np.ndarray) -> np.ndarray:
        """Whether a camera at each place (n, 3) is in the open: nothing there nor in the cells round it."""
        around = np.array([(dx, 0, dz) for dx in (-CELL, 0, CELL) for dz in (-CELL, 0, CELL)])
        return ~self._hit(*(p[:, None] + around).transpose(2, 0, 1), room=ROOM_M).any(1)

    def sees(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Whether nothing stands on the straight line from each a to each b (n, 3)."""
        steps = np.maximum(np.ceil(np.hypot(*(b - a)[:, [0, 2]].T) / CELL).astype(int), 1)
        out = np.ones(len(a), bool)
        # every eighth place along the lines first: most of those that are blocked are found so
        for every, start in ((8, 4), (1, 0)):
            left = np.flatnonzero(out)
            n = (steps[left] - start + every - 1) // every  # places looked up on each line
            part = np.cumsum(n) // CHUNK  # so many lines at a time
            for q in np.split(np.arange(len(left)), np.flatnonzero(np.diff(part)) + 1):
                k, m = left[q], n[q]
                j = np.repeat(np.arange(len(k)), m)
                nth = start + every * (np.arange(len(j)) - np.repeat(np.cumsum(m) - m, m))
                t = (nth + 0.5) / steps[k][j]
                hit = self._hit(*(a[k, c][j] + (b[k, c] - a[k, c])[j] * t for c in range(3)))
                out[k[j[hit]]] = False
        return out


def _scene(folder: Path, ir: dict, road: _Road) -> Sight:
    """The Stage IR's ground and objects near the road: the shared ones and, with variants, the full stage's own
    (drive_objects), which its variants' cameras see by as they did when those were shared."""
    gltf, blob = _glb(folder / ir["collision"]["file"])
    prims = gltf["meshes"][0]["primitives"]
    pos = _read(gltf, blob, prims[0]["attributes"]["POSITION"])
    sight = Sight(road, pos, {str(i): _read(gltf, blob, p["indices"]) for i, p in enumerate(prims)})
    objects = ir.get("objects")
    if not objects or not (objects["instances"] or (ir.get("drive_objects") or {}).get("instances")):
        return sight
    gltf, blob = _glb(folder / objects["render"]["file"])
    shapes = {m["name"]: np.vstack([_read(gltf, blob, p["attributes"]["POSITION"]) for p in m["primitives"]])
              for m in gltf["meshes"]}  # fmt: skip
    by: dict[str, list[dict]] = {}
    for x in [*objects["instances"], *(ir.get("drive_objects") or {}).get("instances", [])]:
        by.setdefault(x["template"], []).append(x["transform"])
    for name, placed in by.items():
        shape = shapes.get(name)
        if shape is None or "acr_strip" in objects["templates"][name]:  # a tape: thin, its box is not
            continue
        at = np.array([t["position"] for t in placed], float)
        scale = np.array([t["scale"] or (1, 1, 1) for t in placed], float)
        near = (np.ptp(shape[:, 1]) * scale[:, 1] > LOW_M) & (road.tree.query(at[:, [0, 2]])[0] < BAND_M)
        if near.any():
            turn = np.array([t["rotation"] for t in placed], float)
            sight.add(shape, at[near], turn[near], scale[near])
    return sight


def _places(road: _Road, sight: Sight) -> dict[str, np.ndarray]:
    """Where a camera can stand: pos (n, 3), its point of the road (nth STEP), side (1: right) and cost."""
    points = np.arange(max(1, round(road.length / STEP)))
    nth, side, out, high = (g.ravel() for g in np.meshgrid(points, (1, -1), OUT_M, OVER_ROAD_M, indexing="ij"))
    s = (nth + 0.5) * road.length / len(points)
    c = road.at(s)
    edge = road.half(s, side) + CLEAR_M + 0.05  # (a bend's edge is nearer than the one abreast)
    off = np.maximum(np.maximum(FROM_CENTRE_M, edge) + out, edge)
    xz = c[:, [0, 2]] + road.right(s) * (side * off)[:, None]
    ground = sight.ground[sight.cell(xz[:, 0], xz[:, 1])] - c[:, 1]
    ok = (ground <= GROUND_TO) & (road.clear(xz) >= CLEAR_M)
    over = np.maximum(high, np.where(ok, ground, 0) + OVER_GROUND_M)
    # each place once: no nearer place where the road leaves no room for one, one height where the ground sets it
    ok &= ((out >= 0) | (edge < FROM_CENTRE_M)) & ((over == high) | (high == OVER_ROAD_M[0]))
    pos = np.column_stack([xz[:, 0], c[:, 1] + over, xz[:, 1]])
    pos, nth, side, out, over, ground = (v[ok] for v in (pos, nth, side, out, over, ground))
    cost = OUT_COST * np.abs(out) + HEIGHT_COST * (over - OVER_ROAD_M[0]) + DROP_COST * np.clip(-ground, 0, DROP_M)
    free = sight.free(pos)
    return {"pos": pos, "nth": nth, "side": side, "free": free, "cost": cost + np.where(free, 0, BLOCKED_COST)}


class Cameras:
    """The cameras of a road. What a place sees is kept, so placing them again with others set by hand takes a moment."""

    def __init__(self, road: _Road, sight: Sight):
        self.road, self.sight = road, sight
        self.points = max(1, round(road.length / STEP))
        self.step = road.length / self.points
        self.longest = max(1, round(LONGEST_M / self.step))  # points of road a camera films at most
        self._seen: np.ndarray | None = None
        self._best: tuple[np.ndarray, np.ndarray] | None = None

    @cached_property
    def places(self) -> dict[str, np.ndarray]:
        return _places(self.road, self.sight)

    @cached_property
    def _car(self) -> np.ndarray:
        """The car at each point of the road."""
        return self.road.at((np.arange(self.points) + 0.5) * self.step)[:, :3] + [0, CAR_M, 0]

    def _unseen(self, pos: np.ndarray, nth: np.ndarray, look: np.ndarray, reach: int) -> np.ndarray:
        """(n, 2 reach + 2): the metres of road each place does not see, summed up from its point nth - reach on. `look`
        (n, 2 reach + 1): the points looked at (the others count as not seen)."""
        to = nth[:, None] + np.arange(-reach, reach + 1)
        on = (to >= 0) & (to < self.points)
        look = on & look
        seen = np.zeros(on.shape, bool)
        seen[look] = self.sight.sees(pos[np.nonzero(look)[0]], self._car[to[look]])
        return np.pad(np.cumsum(on & ~seen, axis=1), ((0, 0), (1, 0))) * self.step

    @staticmethod
    def _near(longest: int) -> np.ndarray:
        """(2 longest + 1): the points round a place that its stretches of up to `longest` points have."""
        d = np.arange(-longest, longest + 1)
        return (d >= -longest * PLACE_TO - 1) & (d <= longest * (1 - PLACE_FROM) + 1)

    def _tried(self, longest: int | None = None, wide: np.ndarray | None = None) -> np.ndarray:
        """_unseen of the places tried, for stretches up to `longest` points (self.longest: kept). Further than that only
        the `wide` ones look (those by a stretch of road with no place left): the others see what they saw."""
        p, base = self.places, self._seen
        if base is None:
            look = p["free"][:, None] & self._near(self.longest)  # in a tree: none
            base = self._seen = self._unseen(p["pos"], p["nth"], look, self.longest)
        if longest is None or longest == self.longest:
            return base
        to = p["nth"][:, None] + np.arange(-longest, longest + 1)
        on = (to >= 0) & (to < self.points)
        seen = np.zeros(on.shape, bool)
        d = longest - self.longest
        seen[:, d : d + 2 * self.longest + 1] = np.diff(base, axis=1) == 0  # (off the road: not counted either way)
        look = on & wide[:, None] & p["free"][:, None] & self._near(longest)
        seen[wide] = False
        seen[look] = self.sight.sees(p["pos"][np.nonzero(look)[0]], self._car[to[look]])
        return np.pad(np.cumsum(on & ~seen, axis=1), ((0, 0), (1, 0))) * self.step

    def _stretch(self, a: int, longest: int, nth: np.ndarray, unseen: np.ndarray, cost: np.ndarray) -> np.ndarray:
        """(places, stretches): the cost of each place (nth, its point; unseen, _unseen's; cost, its own) filming the road
        from point a to a + 1 .. a + longest (inf: not in it)."""
        ends = np.arange(a + 1, min(a + longest, self.points) + 1)
        place = (nth[:, None] + 0.5 - a) / (ends - a)
        first = nth[:, None] - longest
        # (clipped: only for places that are not in the stretch, left out by the caller)
        to, since = (np.clip(x - first, 0, unseen.shape[1] - 1) for x in (ends, a))
        c = np.take_along_axis(unseen, to, 1) - np.take_along_axis(unseen, since, 1) + cost[:, None]
        return (
            c + PLACE_COST * np.abs(place - USUAL_PLACE) + LENGTH_COST * (((ends - a) * self.step - USUAL_M) / 100) ** 2
        )

    def _tried_best(self, longest: int, use: np.ndarray, has: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(points, longest), per point a of the road and stretch from it to a + 1 .. a + longest: the least cost of the
        places tried in it (inf: none can film it) and which place. Kept for all the places up to self.longest; with some
        left out (`use`: those turned off), only the stretches they are in are looked at again. Longer: only the places
        by a stretch of road with none (has: the points with a place) film more road."""
        nth, n = self.places["nth"], self.points
        if longest > self.longest:
            e = np.r_[0, np.cumsum(~has)]
            wide = e[np.minimum(nth + longest + 1, n)] > e[np.maximum(nth - longest, 0)]
            unseen = self._tried(longest, wide if wide.any() else np.ones(len(nth), bool))
            return self._best_of(longest, range(n), use, unseen)
        if self._best is None:
            self._best = self._best_of(longest, range(n), np.ones(len(nth), bool), self._tried())
        if use.all():
            return self._best
        a = np.unique(nth[~use][:, None] - np.arange(longest))
        return self._best_of(longest, a[(a >= 0) & (a < n)], use, self._tried(), self._best)

    def _best_of(
        self, longest: int, rows, use: np.ndarray, unseen: np.ndarray, was: tuple | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        p = self.places
        nth = p["nth"]
        by = np.searchsorted(nth, np.arange(self.points + 1))
        shape = (self.points, longest)
        cost, which = (np.full(shape, np.inf), np.zeros(shape, int)) if was is None else (was[0].copy(), was[1].copy())
        shortest = max(1, round(SHORTEST_M / self.step))
        for a in rows:
            k = np.arange(by[a], by[min(a + longest, self.points)])
            k = k[use[k]]
            cost[a] = np.inf
            if not len(k):
                continue
            c = self._stretch(a, longest, nth[k], unseen[k], p["cost"][k])
            ends = np.arange(a + 1, a + 1 + c.shape[1])
            place = (nth[k, None] + 0.5 - a) / (ends - a)
            usual = (
                (place >= PLACE_FROM)
                & (place <= PLACE_TO)
                & ((ends - a >= shortest) | ((a == 0) & (ends == self.points)))
            )
            c[~usual] = np.inf
            i = c.argmin(0)
            cost[a, : c.shape[1]], which[a, : c.shape[1]] = c[i, np.arange(c.shape[1])], k[i]
        return cost, which

    def _fixed(self, fixed: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[int]]:
        """The cameras set by hand (n, 3: x, over the road, z) that can stand where they are: which ones, in the order of the
        road; where each is along it (m) and at (x, y, z); and those that cannot: in the road's way or far from it."""
        d, k = self.road.tree.query(fixed[:, [0, 2]])
        ok = (d < BAND_M) & (self.road.clear(fixed[:, [0, 2]]) >= CLEAR_M - 0.01)
        order = np.flatnonzero(ok)[np.argsort(k[ok], kind="stable")][: self.points]
        return order, self.road.s[k[order]], np.setdiff1d(np.arange(len(fixed)), order).tolist()

    def place(
        self,
        fixed: np.ndarray | None = None,
        off: np.ndarray | None = None,
        frame_widths: np.ndarray | None = None,
    ) -> dict:
        """The cameras with how much of the road they see. frame_widths (n): the frame width for each fixed camera.
        off (n, 2): the places turned off (x, z)."""
        road, p = self.road, self.places
        fixed = np.zeros((0, 3)) if fixed is None else fixed
        frame_widths = (
            np.full(len(fixed), FRAME_DEFAULT_M)
            if frame_widths is None
            else np.asarray(frame_widths, dtype=float)
        )
        if frame_widths.shape != (len(fixed),):
            raise ValueError("each manually set replay camera needs one frame width")
        order, at, left_out = self._fixed(fixed)
        use = np.ones(len(p["nth"]), bool)
        if off is not None and len(off):
            d, k = road.tree.query(off)
            for s in road.s[k[d < BAND_M]]:
                use &= np.abs((p["nth"] + 0.5) * self.step - s) > OFF_M
        # each has a point of the road of its own
        nth = np.minimum((at / self.step).astype(int), self.points - 1)
        rank = np.arange(len(nth))
        nth = np.maximum.accumulate(nth - rank) + rank if len(nth) else nth
        nth = np.minimum(nth, self.points - len(nth) + rank)
        on = road.at(at)
        pos = fixed[order] + np.column_stack([np.zeros(len(at)), on[:, 1], np.zeros(len(at))])
        ground = self.sight.ground[self.sight.cell(pos[:, 0], pos[:, 2])]
        pos[:, 1] = np.maximum(pos[:, 1], np.where(np.isfinite(ground), ground + ROOM_M, -np.inf))  # not under it
        side = np.sign(((pos[:, [0, 2]] - on[:, [0, 2]]) * road.right(at)).sum(1))

        longest, chosen = self.longest, []
        has = np.zeros(self.points, bool)
        has[np.r_[p["nth"][use], nth].astype(int)] = True
        while (use.any() or len(nth)) and not chosen:
            own = self._unseen(pos, nth, np.ones((len(nth), 2 * longest + 1), bool), longest)
            chosen = self._choose(self._tried_best(longest, use, has), nth, own, longest)
            if longest >= self.points:
                break
            longest = min(2 * longest, self.points)  # long without a place: the cameras there film more road
        cameras = []
        for a, _b, k in chosen:
            if k >= 0:
                at_m, where, right = (p["nth"][k] + 0.5) * self.step, p["pos"][k], p["side"][k] > 0
                frame_width_m = FRAME_DEFAULT_M
            else:
                j = -k - 1
                at_m, where, right = np.clip(at[j], nth[j] * self.step, (nth[j] + 1) * self.step), pos[j], side[j] > 0
                frame_width_m = float(frame_widths[order[j]])
            cameras.append({
                "from_m": round(a * self.step, 2),
                "at_m": round(float(at_m), 2),
                "side": "right" if right else "left",
                "position": where.round(3).tolist(),
                "frame_width_m": round(frame_width_m, 1),
                **({} if k >= 0 else {"fixed": int(order[-k - 1])}),
            })  # fmt: skip
        return self._checked(cameras) | {"left_out": left_out}

    def _choose(self, tried: tuple, nth: np.ndarray, own: np.ndarray, longest: int) -> list[tuple[int, int, int]]:
        """The stretches [(from, to, place)] (in points of the road) with the least cost, none longer than `longest`: a place
        tried (_tried_best's; its index) where no camera set by hand stands (nth, in the order of the road: their points;
        own: their _unseen), else that one (-1 - its index), for any length of road."""
        points = self.points
        best_tried, which = tried
        count = np.searchsorted(nth, np.arange(points + 1))  # set by hand before each point
        best = np.full(points + 1, np.inf)
        via_a, via_k = np.zeros(points + 1, int), np.zeros(points + 1, int)
        best[0] = 0
        zero = np.zeros(len(nth))
        for a in range(points):
            if not np.isfinite(best[a]):
                continue
            ends = np.arange(a + 1, min(a + longest, points) + 1)
            n = len(ends)
            cost = np.where(count[ends] == count[a], best_tried[a, :n], np.inf)
            k = which[a, :n].copy()
            j = np.arange(count[a], count[ends[-1]])  # set by hand in reach: each films the stretches it is alone in
            if len(j):
                c = self._stretch(a, longest, nth[j], own[j], zero[j])
                c[(nth[j, None] >= ends) | (count[ends] - count[a] != 1)] = np.inf
                i = c.argmin(0)
                mine = np.isfinite(c[i, np.arange(n)])
                cost[mine], k[mine] = c[i, np.arange(n)][mine], -1 - j[i][mine]
            total = best[a] + cost
            up = total < best[ends]
            best[ends[up]], via_a[ends[up]], via_k[ends[up]] = total[up], a, k[up]
        if not np.isfinite(best[points]):
            return []
        out, b = [], points
        while b > 0:
            a = int(via_a[b])
            out.append((a, b, int(via_k[b])))
            b = a
        return out[::-1]

    def _checked(self, cameras: list[dict]) -> dict:
        """The file's content: the cameras, each with the part of its stretch it sees, and the road out of sight."""
        n = max(1, round(self.road.length))
        m = self.road.length / n  # about a metre
        out = {
            "schema": SCHEMA,
            "length_m": round(self.road.length, 3),
            "coverage": 0.0,
            "gaps": [],
            "cameras": cameras,
        }
        if not cameras:
            return out
        s = (np.arange(n) + 0.5) * m
        used = np.searchsorted([c["from_m"] for c in cameras], s, side="right") - 1
        car = self.road.at(s)[:, :3] + [0, CAR_M, 0]
        seen = self.sight.sees(np.array([c["position"] for c in cameras])[used], car)
        out["coverage"] = round(float(seen.mean()), 4)
        for i, c in enumerate(cameras):
            c["seen"] = round(float(seen[used == i].mean()), 3)
        edge = np.flatnonzero(np.diff(np.r_[True, seen, True].astype(int)))
        out["gaps"] = [[round(a * m, 1), round(b * m, 1)] for a, b in zip(edge[::2], edge[1::2], strict=True)]
        return out


class Placer:
    """A Stage IR's cameras: what there is in it, read once (the ground and the objects when they are first needed)."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.ir = json.loads((folder / "stage.json").read_text(encoding="utf-8"))
        self.road = _Road(self.ir)

    @cached_property
    def cameras(self) -> Cameras:
        return Cameras(self.road, _scene(self.folder, self.ir, self.road))

    def _transformer(self, to_ir: bool):
        from pyproj import Transformer

        crs = (self.ir["coordinates"]["origin"]["crs"], "EPSG:4326")
        return Transformer.from_crs(*(crs[::-1] if to_ir else crs), always_xy=True)

    @cached_property
    def _to_ir(self):
        return self._transformer(True)

    @cached_property
    def _to_lonlat(self):
        return self._transformer(False)

    def xz(self, lonlat: list) -> np.ndarray:
        """Places (lon, lat) in the IR's frame (x, z)."""
        o, p = self.ir["coordinates"]["origin"], np.array(lonlat, float).reshape(-1, 2)
        x, y = self._to_ir.transform(p[:, 0], p[:, 1])
        return np.column_stack([np.asarray(x) - o["easting"], o["northing"] - np.asarray(y)])

    def lonlat(self, xz: np.ndarray) -> list:
        """Places in the IR's frame (x, z) as [lon, lat], as the stage file has them."""
        o = self.ir["coordinates"]["origin"]
        lon, lat = self._to_lonlat.transform(o["easting"] + xz[:, 0], o["northing"] - xz[:, 1])
        return np.column_stack([np.round(lon, 7), np.round(lat, 7)]).tolist()

    def by_hand(
        self, hand: ReplayConfig
    ) -> tuple[np.ndarray | None, np.ndarray | None, np.ndarray | None]:
        """Those set by hand as Cameras.place takes them: (fixed, off, frame_widths)."""
        fixed = off = frame_widths = None
        if hand.cameras:
            xz = self.xz([c.at for c in hand.cameras])
            fixed = np.column_stack([xz[:, 0], [c.over_road for c in hand.cameras], xz[:, 1]])
            frame_widths = np.array([c.frame_width_m for c in hand.cameras], dtype=float)
        if hand.off:
            off = self.xz(hand.off)
        return fixed, off, frame_widths

    def place(self, hand: ReplayConfig) -> dict:
        """The cameras with those set by hand, and by which of them (`by_hand`: as [replay] has them)."""
        return self.cameras.place(*self.by_hand(hand)) | {"by_hand": hand.model_dump(mode="json")}

    def placed(self, hand: ReplayConfig) -> dict:
        """place(), from the folder's file when it is the one for these."""
        try:
            out = json.loads((self.folder / FILE).read_text(encoding="utf-8"))
            if out.get("schema") == SCHEMA and out.get("by_hand") == hand.model_dump(mode="json"):
                return out
        except (OSError, ValueError):
            pass
        return self.place(hand)


def built_hand(folder: Path) -> dict | None:
    """The cameras set by hand the Stage IR in `folder` has its cameras placed with ([replay] as the last build read
    it), or None: no cameras written there yet."""
    try:
        out = json.loads((folder / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return out.get("by_hand") if out.get("schema") == SCHEMA else None


def built_cameras(folder: Path) -> list[dict]:
    """The cameras the last build placed in the Stage IR in `folder` (its file: {from_m, at_m, side, position, ...}),
    none before."""
    try:
        out = json.loads((folder / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return out.get("cameras") or [] if out.get("schema") == SCHEMA else []


def write(folder: Path, hand: ReplayConfig | None = None) -> dict:
    """Places the cameras of the Stage IR in `folder` and writes them into it."""
    return _save(folder, Placer(folder).place(hand or ReplayConfig()))


def _save(folder: Path, out: dict) -> dict:
    path = folder / FILE
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out), encoding="utf-8")
    return out


class VariantPlacer(Placer):
    """A variant's cameras (export/variants.py: variants/<name>/stage.json beside the full stage's, p): along its own
    road, the full stage's resampled from its ends (its file has the gates' points only), among what the full stage's
    see (its sight, only read)."""

    def __init__(self, p: Placer, file: str):
        self.folder = (p.folder / file).parent
        self.ir = json.loads((p.folder / file).read_text(encoding="utf-8"))
        a, b = self.ir["variant"]["road_m"]
        self.ir["road_line"] = p.road.at(np.linspace(a, b, max(2, round(abs(b - a)) + 1))).tolist()
        self.road = _Road(self.ir)
        self._full = p

    @cached_property
    def cameras(self) -> Cameras:
        return Cameras(self.road, self._full.cameras.sight)


def write_variants(p: Placer, hand: ReplayConfig, own: dict[str, ReplayConfig | None] | None = None) -> dict[str, dict]:
    """The cameras of the Stage IR's variants, each placed along its own road among what the full stage's (p) see, and
    written beside its stage.json: with its own set by hand (own, by name), or those of the full stage (hand) beside its
    road for one without."""
    p.cameras.sight  # noqa: B018 (read once here: the variants are placed at the same time, and only read it)

    def write_one(v: dict) -> dict:
        mine = (own or {}).get(v["name"])
        mine = hand if mine is None else mine
        vp = VariantPlacer(p, v["file"])
        return _save(vp.folder, vp.place(mine))

    listed = p.ir.get("variants") or []
    with ThreadPoolExecutor(max(1, len(listed))) as pool:
        return dict(zip([v["name"] for v in listed], pool.map(write_one, listed)))


def _said(what: str, r: dict) -> str:
    gaps = [b - a for a, b in r["gaps"] if b - a >= GAP_M]
    return f"  {what}: {len(r['cameras'])}, the car in sight on {r['coverage']:.0%} of the road" + (
        f"; {len(gaps)} stretches without, {sum(gaps):.0f} m in all" if gaps else ""
    )


def write_all(stage) -> list[Path]:
    """The cameras of each of the stage's Stage IRs, and of the variants of its level (pipeline step replay_cameras)."""
    from ..core.stage import ir_dir

    irc, out = stage.config.export.stage_ir, []
    for v in irc.variants:
        folder = ir_dir(stage, irc.variant_id(v))
        p = Placer(folder)
        r = _save(folder, p.place(stage.config.replay))
        print(_said("replay cameras", r))
        own = {v.name: v.replay for v in stage.config.variants}
        for name, x in write_variants(p, stage.config.replay, own).items():
            print(_said(f"replay cameras of {name}", x))
        out += [(folder / v["file"]).parent / FILE for v in p.ir.get("variants") or []]
        if r["left_out"]:
            print(
                f"  ! {len(r['left_out'])} cameras set by hand left out: nearer than {CLEAR_M:g} m to the road's edge, or far from it"
            )
        out.append(folder / FILE)
    return out
