"""The loose stones on a gravel road and along an asphalt one, as the game lays them on its own.

On gravel: patches of a dozen stones, flat on the road, dense along its sides and few in the middle, where the cars sweep
them away, up to its edge.

Where they stand and how many there are was measured on the game's Greek stages (Loutraki, Elatia): per patch mesh a
square grid over the land, each place of it taken with the chance its distance from the road's edge gives (LOOKS), turned
any way, its origin on the surface and square to it. The meshes, their materials and the grids are the game's.

Along Alsace's asphalt (RIMS; measured on Munster): single stones, half in the ground, nearly all within a hand's breadth of
the line where the asphalt ends and few on it, on both sides for stretches of hundreds of metres and none between them. The
game's asphalt wears off into loose stones over a strip of 2 m that begins 0.4 m before that line, ours the same
(the builder's road_edge), so the line is the road's edge here. Monte Carlo's roads have none.

On Wales' gravel (STREWN; measured on Hafren South and North): single stones too, half in the ground, in loose clumps: many along
both sides, a ridge of them in the middle and few in the two tracks between.

On the dirt roads, which the game has none of: fewer of Loutraki's patches on the light and the stony dirt, fewer of Wales'
single stones on the dark and the red one (DIRT_STONES).

They are decor (nothing to collide with) of their own kind, "on_surface": the builder leaves other decor out that
reaches into the road, but a template so marked only when it stands higher than a car drives over."""

from __future__ import annotations

from itertools import product
from typing import NamedTuple

import numpy as np

from ..core.surfaces import SURFACES
from ..process.scenery import EdgeDistance
from .game_assets import STONES
from .ir_objects import box, game_mesh, template, yaw_quats
from .scenery import BYTES_PER_INSTANCE, _tilt, _unit

GRAVEL = ("GravelFine", "GravelHard")  # the surfaces stones lie on
ASPHALT = "TarmacSmooth"  # ... and along
PITCH = {"PebblesMerge_02": 0.2695, "PebblesMerge_00": 0.2455}  # m: each mesh's grid
IN = (
    0.0,
    0.1,
    0.25,
    0.5,
    0.75,
    1.0,
    1.25,
    1.5,
    1.75,
    2.0,
    2.25,
)  # m in from the road's edge: where each density starts
OUT = (0.0, 0.1, 0.25, 0.5, 0.75, 1.0)  # m beyond it
REACH = 1.0  # m beyond the edge a patch's origin is looked for: it lies up to 0.45 m beside its stones
# m beyond the edge: the middle of a patch (its stones, not its origin), and a single stone, lies there at most, fewer from
# the first. The game's stones go on over 2 m of gravel verge; here grass begins at the edge, and pale stones look
# strewn on it
PATCH_END, SINGLE_END = (-0.1, 0.1), (0.3, 0.6)
HALF_WIDTH = 2.5  # m: half the road the densities were measured on (Look.squeeze)
STEEP = 0.7  # m per m: no patch on a bank steeper than this, nor over an upright step
DROP = 0.6  # m: ... nor where the ground is this far off the road's height (beside a bridge)
SLOPE_STEP = 0.12  # m either way of a patch the surface's slope is taken over: about its half
FLOAT = 0.05  # m: a patch with a part of it higher than this over the ground is left out: at a drop beside the road
RAMP, SPILL, AT_CHANGE = 3.0, 1.5, 0.35  # at a change to a road without stones: fewer over the last RAMP m, down to
# AT_CHANGE, and carried on to it for SPILL m
NOISE_M, NOISE = 10.0, 0.35  # along each side: more and fewer by NOISE every 10 m
BARE_M, BARE_RAMP = (
    80.0,
    10.0,
)  # m: the pieces of road swept clean (Look.bare of them), fewer towards them over the ramp
MAX_PEBBLES = 200_000  # patches at most, thinned evenly past that
SIDE = 20.0  # m of road at a time
MOUTH_MOST = (
    40.0  # m along the road: longer than this, gravel beyond the edge is no mouth but a road wider than its gates
)


class Patch(NamedTuple):
    """One mesh on one look's road: patches per m² in from the edge (by IN) and beyond it (by OUT), and the size it is
    drawn at by the metres in (from, middle size), give or take `vary` of it."""

    inside: tuple[float, ...]
    beyond: tuple[float, ...]
    size: tuple[tuple[float, ...], tuple[float, ...]]
    vary: float


class Look(NamedTuple):
    """bare: the share of the road swept clean on both sides. squeeze: on a road narrower than HALF_WIDTH either side the rows
    lie closer together, as on Loutraki's; else they keep their metres from the edge and the middle ones are missing."""

    material: str
    patches: dict[str, Patch]
    bare: float
    squeeze: bool


_SIZE_AT = (0.25, 0.75, 1.5, 2.25)
LOOKS = {  # the builder's road style ([textured.<style>]) -> its stones
    "gravel_fine": Look(
        "/Game/Props/Rocks/MI_GreLouGravelScatter",
        {
            "PebblesMerge_02": Patch((0.41, 0.70, 2.47, 2.91, 2.09, 1.39, 1.00, 0.61, 0.36, 0.26, 0.12),
                                     (0.31, 0.27, 0.56, 0.65, 0.44, 0.27), (_SIZE_AT, (1.72, 1.71, 1.34, 0.97)), 0.16),
            "PebblesMerge_00": Patch((0.49, 0.85, 0.75, 0.17, 0, 0, 0, 0, 0, 0, 0),
                                     (0.48, 0.63, 0.51, 0.18, 0.02, 0), ((0.0,), (1.22,)), 0.18),
        },
        bare=0.10,
        squeeze=True,
    ),
    "gravel_elatia": Look(
        "/Game/Props/Rocks/MI_GreElaGravelScatter",
        {
            "PebblesMerge_02": Patch((3.98, 5.27, 4.69, 3.06, 2.51, 2.01, 1.52, 1.19, 0.97, 0.71, 0.35),
                                     (3.10, 2.39, 1.76, 2.18, 2.83, 2.18), (_SIZE_AT, (1.32, 1.16, 0.86, 0.72)), 0.25),
            "PebblesMerge_00": Patch((0.65, 0.49, 0.09, 0, 0, 0, 0, 0, 0, 0, 0),
                                     (0.83, 1.07, 0.84, 0.65, 0.30, 0.01), ((0.0,), (1.09,)), 0.12),
        },
        bare=0.05,
        squeeze=False,
    ),
}  # fmt: skip


class Rim(NamedTuple):
    """Single stones along a look's asphalt: how many per m² from each distance from the edge (at, m; negative: on the road) to the
    next, on the whole road; of which meshes (its share, its size across and its height, each from, to)."""

    material: str
    at: tuple[float, ...]
    per_m2: tuple[float, ...]
    meshes: dict[str, tuple[float, tuple[float, float], tuple[float, float] | None]]


_ALSACE = Rim(
    "/Game/Props/Rocks/MI_AlsaceGravelScatter",
    (-1.4, -1.0, -0.7, -0.5, -0.4, -0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.1, 1.6),
    (0.10, 0.20, 0.44, 0.73, 0.87, 1.71, 6.28, 26.19, 33.74, 14.88, 3.90, 2.17, 1.45, 1.05, 0.72, 0.51, 0.36),
    {
        "Stones_and_Pebbles_Pack_001": (0.60, (0.2, 0.8), None),
        "Stones_and_Pebbles_Pack_004": (0.25, (0.4, 1.2), None),
        "Stones_and_Pebbles_Pack_006": (0.15, (0.5, 1.5), (0.5, 1.0)),
    },
)
RIMS = {"tarmac_alsace": _ALSACE, "tarmac_alsace_dark": _ALSACE}


class Strewn(NamedTuple):
    """Single stones on a look's whole road: how many per m² in from the edge (by IN) and just beyond it, and in the ridge in the
    middle (by RIDGE_AT, from the road's middle line); the more of the two counts. meshes: as Rim's. bare: as Look's."""

    material: str
    inside: tuple[float, ...]
    beyond: float
    ridge: tuple[float, ...]
    meshes: dict[str, tuple[float, tuple[float, float], tuple[float, float] | None]]
    bare: float


RIDGE_AT = (0.0, 0.2, 0.4, 0.6, 0.8)  # m from the road's middle: where each density of the ridge starts
STREWN = {
    "gravel_hard": Strewn(
        "/Game/Props/Rocks/MI_WalesGravelScatter",
        (5.4, 4.1, 2.45, 1.18, 0.75, 0.5, 0.4, 0.4, 0.4, 0.4, 0.4),
        6.5,
        (4.8, 3.5, 1.6, 0.7, 0.0),
        {
            "Stones_and_Pebbles_Pack_001": (0.63, (0.5, 1.3), None),
            "Stones_and_Pebbles_Pack_000": (0.22, (0.6, 1.6), None),
            "Stones_and_Pebbles_Pack_003": (0.15, (0.5, 2.0), None),
        },
        bare=0.10,
    ),
}


def _fewer(look, share: float, material: str | None = None):
    """A look (Look or Strewn) with that share of another's stones, in another material if given."""
    if isinstance(look, Strewn):
        out = look._replace(inside=tuple(share * n for n in look.inside), beyond=share * look.beyond,
                            ridge=tuple(share * n for n in look.ridge))  # fmt: skip
    else:
        out = look._replace(patches={
            name: p._replace(inside=tuple(share * n for n in p.inside), beyond=tuple(share * n for n in p.beyond))
            for name, p in look.patches.items()
        })  # fmt: skip
    return out._replace(material=material) if material else out


# dirt roads, which the game has none of. The two lighter soils: some of Loutraki's patches, pale as they are. The dark and
# the red one: Loutraki's pale patches look strewn on them, so Wales' single stones, half in the ground, fewer than on its
# gravel: its grey ones on the dark forest road (as on Hafren's dark gravel), the same stones in Alsace's warmer, less grey
# material on the red clay. The builder lays the game's stone materials as they are (no tinted copies), so each soil takes
# the set whose colour sits best on it
DIRT_STONES = 0.4  # of Wales' on the dark and the red dirt
LOOKS["gravel_dirt"] = _fewer(LOOKS["gravel_fine"], 0.15)
LOOKS["gravel_dirt_stony"] = _fewer(LOOKS["gravel_fine"], 0.5)
STREWN["gravel_dirt_dark"] = _fewer(STREWN["gravel_hard"], DIRT_STONES)
STREWN["gravel_dirt_red"] = _fewer(STREWN["gravel_hard"], DIRT_STONES, _ALSACE.material)

# the smooth gravel looks (core/surfaces.py): none
SMOOTH = ("gravel_smooth", "gravel_smooth_light", "gravel_smooth_dark")
# the grey gravels: as the stony dirt's, and on the dark one Wales' grey stones
LOOKS["gravel_light"] = LOOKS["gravel_dirt_stony"]
STREWN["gravel_dark"] = _fewer(STREWN["gravel_hard"], DIRT_STONES)
STREWN_HALF = (
    2.05  # m: half the road those densities were measured on: on a wider one its sides and tracks are wider too
)
STREWN_WIDE = (0.7, 1.4)  # ... within these
STREWN_END = (0.0, 0.3)  # m beyond the edge: fewer from the first, none past the second (the grass: PATCH_END)
CLUMP_M, CLUMP = 0.75, 5  # they lie in clumps about this far apart; the higher the power, the denser (_clumps)
CELL = 0.115  # m: the grid the single stones are strewn on, one at most in each place of it
RUN_M, RUN_FROM, RUN_FULL = 140.0, 0.45, 0.53  # they come and go along the road over about RUN_M (_runs)
RUN_MEAN = 0.52  # of the road has them, on the whole (the game: 54 %)
MOUTH = 0.6  # m beyond the edge: where that is road, a side road opens there, and no stones lie across it


def template_name(style: str, mesh: str) -> str:
    return f"acrmg_{mesh.lower()}_{style}"


def drawn_styles(runs: list[dict], menu_surface: str) -> list[str | None]:
    """The builder's style each stretch of gravel or asphalt is drawn in (None: another surface, or the builder's own
    asphalt, Monte Carlo's): its own, else as install/stage_spec.py's road_style and road_styles choose for the stage. runs: {from_m, to_m, surface, style}."""

    def most(key, kind="Gravel") -> dict:
        out: dict = {}
        for r in runs:
            if SURFACES[r["surface"]].category == kind:
                out[r[key]] = out.get(r[key], 0.0) + r["to_m"] - r["from_m"]
        return out

    styles, kinds = most("style"), {k: v for k, v in most("surface").items() if k in GRAVEL}
    auto = "gravel_fine" if kinds and max(kinds, key=kinds.get) == "GravelFine" else "gravel_hard"
    if menu_surface == "Gravel" and styles:  # the stage's own kind: what most of it is drawn in
        auto = max(styles, key=styles.get) or auto  # no look on most of it: the kind's own
    asphalt = most("style", "Tarmac") if menu_surface == "Tarmac" else {}
    of = {**dict.fromkeys(GRAVEL, auto), ASPHALT: max(asphalt, key=asphalt.get) if asphalt else None}
    return [(r["style"] or of[r["surface"]]) if r["surface"] in of else None for r in runs]


def _strength(m: np.ndarray, spans: list[tuple[float, float, str, bool, bool]], style: str) -> np.ndarray:
    """How many of a look's stones lie m metres along the road, of 1: its stretches (from, to, style, whether a road
    without stones is before it, and after it), fewer towards such a road and a few carried on to it."""
    out = np.zeros(len(m))
    for a, b, st, before, after in spans:
        if st != style:
            continue
        here = np.where((m >= a) & (m < b), 1.0, 0.0)
        for change, at, past in ((before, m - a, m < a), (after, b - m, m >= b)):
            if change:
                ramp = np.interp(at, [-SPILL, 0.0, RAMP], [0.0, AT_CHANGE, 1.0])
                here = np.where(past, np.maximum(here, ramp), here * ramp)
        out = np.maximum(out, here)
    return out


def _along(m: np.ndarray, side: np.ndarray) -> np.ndarray:
    """More and fewer stones along each side of the road, about 1 on the whole."""
    k = np.floor(m / NOISE_M)

    def knot(i):
        return 1 + NOISE * (2 * _unit(i, side, 29) - 1)

    t = m / NOISE_M - k
    return knot(k) * (1 - t) + knot(k + 1) * t


def _swept(m: np.ndarray, share: float) -> np.ndarray:
    """How many stones lie m metres along the road where a share of it is swept clean: 0 there, a little over 1 elsewhere (1 on
    the whole)."""
    k = np.floor(m / BARE_M)

    def bare(i):
        return _unit(i, 0 * i, 23) < share

    into = np.minimum(
        np.where(bare(k - 1), BARE_M, m - k * BARE_M), np.where(bare(k + 1), BARE_M, (k + 1) * BARE_M - m)
    )
    left = np.where(bare(k), 1 - np.minimum(into / BARE_RAMP, 1), 1.0)
    return left / (1 - share * (1 - BARE_RAMP / BARE_M * (1 - share)))


def _runs(m: np.ndarray) -> np.ndarray:
    """Whether single stones lie along the road there, 0 to 1: long stretches with, long ones without, on both sides alike."""
    k = np.floor(m / RUN_M)
    t = m / RUN_M - k
    t = t * t * (3 - 2 * t)
    v = _unit(k, 0 * k, 53) * (1 - t) + _unit(k + 1, 0 * k, 53) * t
    return np.interp(v, [RUN_FROM, RUN_FULL], [0.0, 1.0])


def _grid(edge: EdgeDistance, a: float, b: float, pitch: float, reach: float, jitter: int | None = None):
    """The places of a square grid over the land along the road from a to b, up to reach m beyond its edge, a piece of
    the road at a time: E, N (moved about in their own square by jitter, a salt), the grid's own (a number to draw by), the
    distance beyond the edge, metres along and the side."""
    half = float(max(edge.hl.max(), edge.hr.max())) + reach
    cuts = np.linspace(a, b, max(1, int(np.ceil((b - a) / SIDE))) + 1)
    for lo, hi in zip(cuts, cuts[1:]):
        p = edge.p[(edge.t >= lo - 1) & (edge.t <= hi + 1)]
        if not len(p):
            continue
        (i0, j0), (i1, j1) = np.floor((p.min(0) - half) / pitch), np.ceil((p.max(0) + half) / pitch)
        i, j = (v.ravel() for v in np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1), indexing="ij"))
        q = g = np.column_stack([i, j]) * pitch
        if jitter is not None:
            by = [_unit(g[:, 0], g[:, 1], n + jitter) for n in (61, 67)]
            q = g + (np.column_stack(by) - 0.5) * pitch
        d, m, side = edge(q, with_along=True, with_side=True)
        near = (d <= reach) & (m >= lo) & (m < hi) & (m > edge.t[0]) & (m < edge.t[-1])
        yield q[near], g[near], d[near], m[near], side[near]


def _kept(found: list[np.ndarray], columns: int, ok) -> np.ndarray:
    """Those of the places found (E, N, d, m, side, ...) where one may lie: all looked up on the ground at once, as each
    look-up goes through the whole mesh."""
    at = np.vstack(found) if found else np.zeros((0, columns))
    return at[ok(at[:, :2], *at[:, 2:5].T)] if len(at) else at


def _singles(
    edge: EdgeDistance, stretches, per_m2, end: float, meshes: dict, share: float, ok
) -> dict[str, np.ndarray]:
    """Single stones along the stretches (from, to), by mesh, as _places gives them: per_m2(q, d, m, side) of them, up to end m
    beyond the edge. A share over 1: two in each place of the grid, as one is all that fits where they are densest."""
    part = np.cumsum([s for s, *_ in meshes.values()])
    out = []
    layers = int(np.ceil(share))
    for (a, b), salt in product(stretches, range(0, 1000 * layers, 1000)):
        for q, g, d, m, side in _grid(edge, a, b, CELL, end, jitter=salt):
            take = _unit(g[:, 0], g[:, 1], 71 + salt) < per_m2(q, d, m, side) * CELL**2 * share / layers
            q, g, d, m, side = (v[take] for v in (q, g, d, m, side))
            which = np.searchsorted(part, _unit(g[:, 0], g[:, 1], 73 + salt) * part[-1], side="right")
            out.append(np.column_stack([q, d, m, side, which]))
    at = _kept(out, 6, ok)
    return {name: at[at[:, 5] == k, :4] for k, name in enumerate(meshes)}


def _rim(edge: EdgeDistance, spans, style: str, share: float, ok) -> dict[str, np.ndarray]:
    """The single stones along one look's asphalt, by mesh."""
    rim = RIMS[style]

    def per_m2(q, d, m, side):
        n = np.r_[0.0, rim.per_m2, 0.0][np.searchsorted(rim.at, d, side="right")] / RUN_MEAN
        return n * np.interp(d, SINGLE_END, [1.0, 0.0]) * _runs(m)

    return _singles(edge, [s[:2] for s in spans if s[2] == style], per_m2, SINGLE_END[1], rim.meshes, share, ok)


def _clumps(q: np.ndarray) -> np.ndarray:
    """More and fewer stones from one half metre to the next, 1 on the whole: where one lies there are twice as many beside it
    as elsewhere (the game's: 2.0 times within 0.15 m, 1.7 within 0.5, 1.0 past a metre)."""
    k = np.floor(q / CLUMP_M)
    t = q / CLUMP_M - k

    def knot(i, j):
        return (CLUMP + 1) * _unit(k[:, 0] + i, k[:, 1] + j, 83) ** CLUMP

    e, n = t.T
    return (knot(0, 0) * (1 - e) + knot(1, 0) * e) * (1 - n) + (knot(0, 1) * (1 - e) + knot(1, 1) * e) * n


def _on_road(edge: EdgeDistance, spans, style: str, share: float, ok) -> dict[str, np.ndarray]:
    """The single stones on one look's gravel, by mesh."""
    look = STREWN[style]

    def per_m2(q, d, m, side):
        n = np.searchsorted(edge.t, m).clip(0, len(edge.t) - 1)
        half = np.where(side > 0, edge.hl[n], edge.hr[n])
        into = np.maximum(-d, 0) * np.clip(STREWN_HALF / np.maximum(half, 0.1), *STREWN_WIDE)
        sides = np.array(look.inside)[np.searchsorted(IN, into, side="right") - 1]
        ridge = np.array(look.ridge)[np.searchsorted(RIDGE_AT, np.maximum(half + d, 0), side="right") - 1]
        out = np.where(d > 0, look.beyond, np.maximum(sides, ridge)) * np.interp(d, STREWN_END, [1.0, 0.0])
        return out * _clumps(q) * _strength(m, spans, style) * _along(m, side) * _swept(m, look.bare)

    stretches = [(a - SPILL * before, b + SPILL * after) for a, b, st, before, after in spans if st == style]
    return _singles(edge, stretches, per_m2, STREWN_END[1], look.meshes, share, ok)


def _size(patch: Patch, x, y, d) -> np.ndarray:
    return np.interp(-d, *patch.size) * (1 + patch.vary * (2 * _unit(x, y, 41) - 1))


def _yaw(x, y) -> np.ndarray:
    return 2 * np.pi * _unit(x, y, 43)


def _middle(stone, size: np.ndarray, yaw: np.ndarray) -> np.ndarray:
    """From a mesh's origin to the middle of its plan, as drawn at that size and turned by yaw (ir_objects.yaw_quats): E, N."""
    c, s = np.cos(yaw), np.sin(yaw)
    return np.column_stack([c * stone.cx + s * stone.cy, s * stone.cx - c * stone.cy]) * size[:, None]


def _places(edge: EdgeDistance, spans, style: str, name: str, patch: Patch, share: float, ok) -> np.ndarray:
    """The patches of one mesh on one look's road: (n, 4) E, N, the distance beyond the edge (negative: on the road),
    metres along. share: of the densities; ok(q, d, m, side) -> bool: where one may lie."""
    pitch, salt, look = PITCH[name], 31 + list(PITCH).index(name), LOOKS[style]
    out = []
    for a, b, st, before, after in spans:
        if st != style:
            continue
        a, b = a - SPILL * before, b + SPILL * after
        for q, _, d, m, side in _grid(edge, a, b, pitch, REACH):
            n = np.searchsorted(edge.t, m).clip(0, len(edge.t) - 1)
            wide = (
                HALF_WIDTH / np.minimum(np.where(side > 0, edge.hl[n], edge.hr[n]), HALF_WIDTH) if look.squeeze else 1.0
            )
            per_m2 = np.where(
                d <= 0,
                np.array(patch.inside, float)[np.searchsorted(IN, np.maximum(-d, 0) * wide, side="right") - 1],
                np.array(patch.beyond, float)[np.searchsorted(OUT, np.maximum(d, 0), side="right") - 1],
            )
            want = per_m2 * _strength(m, spans, style) * _along(m, side) * _swept(m, look.bare) * pitch**2 * share
            take = _unit(q[:, 0], q[:, 1], salt) < want
            out.append(np.column_stack([q, d, m, side])[take])
    at = _kept(out, 5, ok)[:, :4]
    x, y, d = at[:, :3].T
    middle = edge(at[:, :2] + _middle(STONES[name], _size(patch, x, y, d), _yaw(x, y)))
    return at[_unit(x, y, 79) < np.interp(middle, PATCH_END, [1.0, 0.0])]


def build_objects(runs: list[dict], menu_surface: str, cl: np.ndarray, hw, origin, ground, gravel, road, keep_out=None,
                  walled=None, most: int = MAX_PEBBLES, amount: float = 1.0) -> tuple[dict | None, dict]:  # fmt: skip
    """The IR `objects` block of the loose stones (None without any) and their render prototypes. runs: the road's
    stretches ({from_m, to_m, surface, style}) along cl (E, N, the road's height); hw: its half widths (left, right);
    ground, gravel, road: mesh_ground.MeshGround of the whole collision mesh, of its gravel and of all its road;
    keep_out, walled: the ditches and walls beside it (scenery._ditch_keep_out, _walls); amount: of the game's number of
    them ([roadside] loose_stones_pct)."""
    drawn = drawn_styles(runs, menu_surface)
    styles = [st if st in (*LOOKS, *STREWN) and gravel is not None else None for st in drawn]
    rims = [(r["from_m"], r["to_m"], st) for r, st in zip(runs, drawn) if st in RIMS]
    if not amount or (not any(styles) and not rims):
        return None, {}
    spans = []
    for k, (r, st) in enumerate(zip(runs, styles)):
        if st:
            spans.append((r["from_m"], r["to_m"], st, k > 0 and not styles[k - 1],
                          k + 1 < len(runs) and not styles[k + 1]))  # fmt: skip
    edge = EdgeDistance(cl, hw)
    along = np.r_[0.0, np.cumsum(np.hypot(*np.diff(np.asarray(cl, float)[:, :2], axis=0).T))]

    def deck(m):
        return np.interp(m, along, np.asarray(cl, float)[:, 2])

    def on_gravel(m):
        return np.any([(m >= a) & (m < b) for a, b, *_ in spans], axis=0)

    def wide(side: float) -> np.ndarray:
        """Where gravel goes on beyond the edge for more than MOUTH_MOST, per place of edge.t: the road's own (an area of the
        map's wider than the road driven), whose stones stay."""
        out = np.zeros(len(edge.t), bool)
        if gravel is None:
            return out
        left = np.column_stack([-edge.tan[:, 1], edge.tan[:, 0]])
        left /= np.maximum(np.linalg.norm(left, axis=1, keepdims=True), 1e-9)
        half = edge.hl if side > 0 else edge.hr
        p = edge.p + side * left * (half + MOUTH)[:, None]
        on = np.r_[False, ~np.isnan(gravel.height(p, deck(edge.t))), False]
        for a, b in np.flatnonzero(np.diff(on.astype(int))).reshape(-1, 2):
            out[a:b] = edge.t[b - 1] - edge.t[a] > MOUTH_MOST
        return out

    def mouth(q, d, m, z):
        """Whether a side road opens beside the road there, of those places within MOUTH of the edge or beyond it."""
        n = np.searchsorted(edge.t, m).clip(0, len(edge.t) - 1)
        away = q - edge.p[n]
        away /= np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1e-9)
        out = np.zeros(len(q), bool)
        for beyond in (MOUTH, 2 * MOUTH):  # there, and where the stone lies
            out |= ~np.isnan(road.height(q + away * np.maximum(beyond - d, 0)[:, None], z))
        return out

    def ok(q, d, m, side):
        """On the road: on its gravel (past a change, on any of it). Beside it: not on another road nor across its mouth
        (widened: the road's own gravel goes on there), in a lined ditch or at a wall."""
        z = deck(m)
        on = d <= 0
        out = np.zeros(len(q), bool)
        for sel, mesh in ((on & on_gravel(m), gravel), (on & ~on_gravel(m), road)):
            out[sel] = np.abs(mesh.height(q[sel], z[sel]) - z[sel]) < DROP
        out[~on] = True
        rim = d > -MOUTH
        n = np.searchsorted(edge.t, m).clip(0, len(edge.t) - 1)
        rim &= ~np.where(side > 0, widened[0][n], widened[1][n])
        out[rim] &= ~mouth(q[rim], d[rim], m[rim], z[rim])
        if keep_out is not None:
            out &= on | (d > keep_out(m, side)) | (keep_out(m, side) <= 0)
        if walled is not None:
            out &= on | ~np.asarray(walled(d, m, side), bool)
        return out

    def beside(q, d, m, side):
        """Along asphalt: on the ground or the road at the road's height, not across a side road's mouth, beside a lined ditch or
        at a wall."""
        z = deck(m)
        out = np.abs(ground.height(q, z) - z) < DROP
        rim = d > -MOUTH
        out[rim] &= ~mouth(q[rim], d[rim], m[rim], z[rim])
        if keep_out is not None:
            out &= ~rim | (keep_out(m, side) <= 0)
        if walled is not None:
            out &= (d <= 0) | ~np.asarray(walled(d, m, side), bool)
        return out

    widened = wide(1.0), wide(-1.0)
    found, share = {}, amount
    for _ in range(8):  # again, thinned, while there are too many
        for st in sorted({s[2] for s in spans} & set(LOOKS)):
            for name, patch in LOOKS[st].patches.items():
                found[st, name] = _places(edge, spans, st, name, patch, share, ok)
        for st in sorted({s[2] for s in spans} & set(STREWN)):
            found |= {(st, name): at for name, at in _on_road(edge, spans, st, share, ok).items()}
        for st in sorted({s[2] for s in rims}):
            found |= {(st, name): at for name, at in _rim(edge, rims, st, share, beside).items()}
        n = sum(len(v) for v in found.values())
        if n <= most:
            break
        share *= most / n * 0.99

    singles = {**RIMS, **STREWN}
    instances, templates, meshes, counts = [], {}, {}, {}
    for (st, name), at in found.items():
        x, y, d, m = at.T
        z = ground.height(at[:, :2], deck(m))
        h = SLOPE_STEP
        rise = [ground.height(at[:, :2] + s, z) for s in ((h, 0), (-h, 0), (0, h), (0, -h))]
        ge, gn = (rise[0] - rise[1]) / (2 * h), (rise[2] - rise[3]) / (2 * h)
        flat = np.hypot(ge, gn) <= STEEP  # NaN, off the mesh: not
        flat &= np.abs(z - deck(m)) < DROP
        tpl, stone = template_name(st, name), STONES[name]
        if st in LOOKS:  # its stones round its middle, against the ground under them
            size, yaw = _size(LOOKS[st].patches[name], x, y, d), _yaw(x, y)
            c, s = np.cos(yaw), np.sin(yaw)
            for u in np.arange(8) * np.pi / 4:
                a, b = stone.cx + 0.45 * stone.ex * np.cos(u), stone.cy + 0.45 * stone.ey * np.sin(u)
                off = np.column_stack([c * a + s * b, s * a - c * b]) * size[:, None]
                flat &= z + ge * off[:, 0] + gn * off[:, 1] - ground.height(at[:, :2] + off, z) < FLOAT
        x, y, d, z, ge, gn = (v[flat] for v in (x, y, d, z, ge, gn))
        if not len(x):
            continue
        if st in singles:
            _, across, high = singles[st].meshes[name]
            size = across[0] + (across[1] - across[0]) * _unit(x, y, 41)
            tall = size if high is None else high[0] + (high[1] - high[0]) * _unit(x, y, 47)
        else:
            patch = LOOKS[st].patches[name]
            size = tall = _size(patch, x, y, d)
        quats = _tilt(ge, gn, yaw_quats(_yaw(x, y))).tolist()
        pos = np.column_stack([x - origin[0], z, origin[1] - y]).round(3).tolist()
        n = len(instances)
        for i, (p, q, s, t) in enumerate(zip(pos, quats, size.round(3).tolist(), tall.round(3).tolist())):
            instances.append({"id": f"loose_{n + i}", "template": tpl, "kind": "basic", "tag": None, "transform": {
                "position": p, "rotation": q, "scale": [s, t, s], "matrix": None}})  # fmt: skip
        g = game_mesh(stone.path)
        g["materials"] = [(singles if st in singles else LOOKS)[st].material]
        templates[tpl] = {"on_surface": True, **template(tpl, "acr-map-generator loose stones", [], g, decor=True)}
        bp, bn, bt = box(-0.5, 0.5, 0.0, 1.0, -0.5, 0.5, bottom=False)  # previews only: the builder draws the game's
        meshes[tpl] = (bp * np.array([stone.ex, stone.top, stone.ey], np.float32), bn, bt, "decor")
        counts[st] = counts.get(st, 0) + len(x)
    if not instances:
        return None, {}
    return {
        "sources": {"producer": "acr-map-generator loose stones (on gravel and along asphalt, as the game lays them)"},
        "corridor_m": None,
        "instances_total": len(instances),
        "instances_in_corridor": len(instances),
        "render": {
            "file": "render/objects.glb",
            "materials": None,
            "prototypes": len(meshes),
            "triangles": int(sum(len(m[2]) for m in meshes.values())),
        },
        "templates": templates,
        "instances": instances,
        "pebbles": {
            "patches": counts,
            "share": round(share / amount, 3),
            "mod_bytes": len(instances) * BYTES_PER_INSTANCE,
        },
    }, meshes


def gravel_codes(codes: dict[str, str]) -> set[str]:
    """The collision mesh's codes of the gravel stones lie on. codes: mesh material -> Stage IR surface code."""
    return {codes[SURFACES[s].mesh_material] for s in GRAVEL}
