"""The rally day along the stage ([rally], core/rally.py): where its objects go by the rules, from the FIA Rally Safety
Guidelines, the RFEDA's CERH book and CERA's safety pages, as far as the game has the pieces (rally_objects.py makes
the Stage IR's objects of them).

Everything here is in the working CRS (E, N): an object is {"kind", "xy": (E, N), "heading"} (degrees clockwise from
north, where its front looks: the side a sign is read from, a vehicle's nose, a person's face), a tape {"kind": "tape",
"line": (n, 2)}. By the rules only the signs with no room beside the road stand on it; what is placed by hand
(chicanes, cones, hay bales) goes anywhere.

The rules:

- **Signs along the road** (control, radio, medical) stand on ground level with the road beside them, the nearest
  place to where they belong; with a ditch or a slope there, just beyond the edge, and on the asphalt at its edge only where
  there is no room off it (a bridge, a wall). The car knocks them over.
- **Control signs**, on both sides of the road, facing the drivers: the start, the end of the control 25 m after it, the
  clock before it; the flying finish with its warning 100 m before; the STOP with its three boards before it (three,
  two, one stripe: 150, 100, 50 m, closer together where the stop is close to the finish).
- **Radio points** at the start, at the finish and at least every radio_every_m between them; a **medical point** at the
  start and, on a stage of 15 km or more, one on the way; each on the way warned 100 m before.
- **Ambulance** and intervention car by the medical point at the start, an ambulance at each other one: on ground as
  level as there is, about 10 m from the edge and never within 5 m, at the mouth of a side road when one is near.
- **Side roads** closed with red and white tape 3 m from the stage, across the whole mouth, barriers behind it and a
  no-public sign at each end, for those who come along the side road.
- **The outside of tight bends** taped off where there is room, with no-public signs behind the tape.
- **Course marking**, only when asked for (place's `course`: the app's By rules), as the game's own stages have it (measured on Bollene, both ways): at a junction an orange arrow
  the way the stage goes, a yellow one the same way 100 m before it, on the outside of the turn; before a sharp bend
  after a straight stretch the boards 150, 100 and 50 m, on its outside. Beside the road only. Jump measures and
  corner cut poles are by hand: the game has them on one stage or two.
- **Spectators** in groups behind a tape, at random (the seed), up to max_spectators: 25 m from the edge at the road's
  level, 10 m when 1 m above it, 3 m when 2 m above; never below the road, outside a bend, within 100 m after a crest, in
  a side road or among the trees; nobody and nothing in a building, nor within a metre of its walls, and no tape
  through one.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.spatial import cKDTree

from ..core.curve import arc_length, left_normals, resample
from .roadside import LINE_KINDS, along, curvature, side_road_mouths

SIDES = {"left": 1.0, "right": -1.0}

GROUP = (4, 15)  # spectators in a group
APART = 0.6  # m between two of a group at least

# m beyond the road's edge to the middle of the piece
SIGN_OFF = 1.0  # a control sign 0.76 m wide: 0.6 m clear of the road
POINT_OFF = 1.15  # radio and medical signs (0.6 m wide): 0.8 m clear
RAIL_EXTRA = 0.75  # further out where a guardrail, parapet or fence stands in between
CLEAR_LINE = 1.8  # m beyond the edge: a fence or crowd barrier set further out than this has the signs before it
SIGN_GAP = 2.5  # m between two of those signs at least
REACH = 24.0  # m a sign may move along the road to a free place (not on a bridge, a side road's mouth or in a wall)
LEVEL = 0.15  # m its ground may be above or below the road's edge
LEVEL_REACH = 10.0  # m it moves along the road to find such ground
EDGE_OFF = 0.45  # m beyond the edge: the middle of a sign with no level ground near, just off the asphalt
ON_ROAD = 0.45  # m inside the edge: the middle of a sign with no room off it (a bridge, a wall), on the asphalt
FOOT = 0.4  # m around its middle: the ground a sign needs

ZONE_END = 25.0  # m after the start: the end of the control zone
CLOCK = 25.0  # m before the start: the clock
WARNING = 100.0  # m before the flying finish, a radio or medical point
STRIPES = 50.0  # m between the STOP's three boards
DEFAULT_STOP = 130.0  # m after the finish: the STOP when the stage file gives none
MEDICAL_STAGE = 15000.0  # m: a stage this long has a medical point on the way, one per as many metres

TAPE_OFF = 3.0  # m from the stage's edge: a side road's tape
TAPE_OUT = 1.0  # m beyond each edge of the side road it closes
BARRIER_GAP = 1.2  # m behind the tape: the barriers
TIGHT = 1 / 45.0  # 1/m: a bend this tight has its outside taped off
BEND = 1 / 120.0  # 1/m: no spectators outside a bend this tight
BEND_OFF, BEND_AFTER = 2.5, 15.0  # m beyond the edge: that tape; m it goes on past the bend
BEND_LEVEL = 0.8  # m above or below the edge at most: ground somebody could stand on
CREST, CREST_SPAN, CREST_AFTER = 0.06, 20.0, 100.0  # grade lost over 2 x span m; m after it without spectators

ARROW_AHEAD = 100.0  # m before a junction: its yellow arrow
JUNCTION = 25.0  # m: side roads this near each other are one junction
THROUGH = (-15.0, 25.0)  # m about a junction: the stage's turn there
TURNS = 30.0  # degrees: less is straight on
BOARDS = (150, 100, 50)  # m before a sharp bend
# (degrees turned within 2 x SHARP_HALF m at least, m straight before it at least)
SHARP = ((110.0, 60.0), (80.0, 120.0))
SHARP_HALF, SHARP_GAP = 20.0, 60.0  # m; m between two such bends
STRAIGHT = 1 / 57.0  # 1/m: the mean curvature over 20 m of a stretch that counts as straight

CAR_OFF = (6.0, 14.0)  # m beyond the edge where an ambulance may stand (its middle)
CAR_LEVEL = 0.5  # m its footprint may rise or fall
CAR_FOOT = (3.0, 1.3, 4.6, 4.5)  # m: half its length and width, its footprint clear of the edge and of a tree trunk
# the canopy tent of a control over the STOP's desk: the builder stands the game's desk and its marshals on the right
# edge of the road from the STOP to 6 m after it (builder Marshals.cs, as Hafren's); the tent's middle TENT_AT m after
# the STOP and TENT_EDGE m beyond the right edge, its legs on the road's side at the edge, square with the road, the
# desk under its roof. None at the start: the game has its own start there, and the service park beside it with its
# tents
TENT_SCALE = 1.3  # the game's 3 m tent drawn this much bigger: 4.2 m square, 3.9 m high, its eave at 3 m
TENT_HALF = round(1.6 * TENT_SCALE, 3)  # m: half its side
TENT_LEG = round(1.535 * TENT_SCALE, 3)  # m from its middle to a leg's, along and across
# its legs 0.4 m before the STOP and 3.6 m after it, the road's side ones at the edge: the desk (0.5 m after the STOP)
# and a marshal (1.9 m) between them, the next marshal (4.2 m) clear
TENT_AT, TENT_EDGE = 1.6, TENT_LEG
TENT_CLEAR = 3.0  # m a spectator stands from its middle at least
# m clear of a building's walls, as [scenery] draws it (#275): a spectator, a vehicle's footprint, a sign beside the road
PERSON_CLEAR, CAR_CLEAR, SIGN_CLEAR = 1.0, 0.5, 0.5
TAPE_CLEAR, TAPE_MIN = 0.3, 2.0  # m: a tape stops this far from a wall; a piece of it shorter than this is dropped

GROUP = (4, 15)  # spectators in a group
STEEP = 0.5  # m per m: the steepest ground they stand on
GROUP_GAP = 50.0  # m along the road between groups
WOOD = (10.0, 1)  # a group's place has at most this many trees (2nd) this near (m)
VIEW = 1.5  # m: no tree this near its line of sight to the road
SAFE = ((2.0, 3.0), (1.0, 10.0), (-0.3, 25.0))  # (m above the road, m from its edge at least), the first that fits


class Track:
    """The stage's road for the rules: the centre line (E, N, deck height), each side's half width, the crossfall; where
    a point lies against it, and the height there (the road's deck, else the ground)."""

    def __init__(self, cl: np.ndarray, hw, crossfall: np.ndarray, ground):
        self.cl, self.cf, self.ground = np.asarray(cl, float), np.asarray(crossfall, float), ground
        self.hl, self.hr = (np.asarray(h, float) for h in hw)
        self.s = arc_length(self.cl)
        self.left = left_normals(self.cl)
        self.tree = cKDTree(self.cl[:, :2])

    def locate(self, xy) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Per point: metres along the line, metres left of it (negative: right), metres beyond the edge (negative: on
        the road), against the nearest stretch of the road."""
        m, lat, d = along(self.cl, self.s, xy, self.tree)
        half = np.where(lat >= 0, np.interp(m, self.s, self.hl), np.interp(m, self.s, self.hr))
        return m, lat, d - half

    def height(self, xy) -> np.ndarray:
        """The height a thing stands at: the deck on the road, the ground beside it (the deck's edge where the terrain
        model has none)."""
        p = np.atleast_2d(np.asarray(xy, float))[:, :2]
        m, lat, edge = self.locate(p)
        deck = self.deck(m) + np.interp(m, self.s, self.cf) * (lat - np.sign(lat) * np.maximum(edge, 0))
        z = np.asarray(self.ground.sample(p[:, 0], p[:, 1]), float)
        return np.where((edge <= 0.1) | np.isnan(z), deck, z)

    def deck(self, m) -> np.ndarray:
        return np.interp(m, self.s, self.cl[:, 2])

    def edge(self, m, side: str) -> np.ndarray:
        """The height of a side's edge of the road at m metres along."""
        half = np.interp(m, self.s, self.hl if side == "left" else self.hr)
        return self.deck(m) + np.interp(m, self.s, self.cf) * SIDES[side] * half

    def point(self, m, side: str, off) -> np.ndarray:
        """Points `off` m beyond a side's edge at m metres along."""
        m = np.atleast_1d(np.asarray(m, float))
        n = np.column_stack([np.interp(m, self.s, self.left[:, k]) for k in (0, 1)])
        n /= np.maximum(np.hypot(n[:, 0], n[:, 1]), 1e-9)[:, None]
        half = np.interp(m, self.s, self.hl if side == "left" else self.hr)
        c = np.column_stack([np.interp(m, self.s, self.cl[:, k]) for k in (0, 1)])
        return c + n * (SIDES[side] * (half + off))[:, None]

    def heading(self, m):
        """The way of travel at m, one or many (degrees clockwise from north)."""
        n = [np.interp(m, self.s, self.left[:, k]) for k in (0, 1)]
        return np.degrees(np.arctan2(n[1], -n[0])) % 360  # forward = (n_y, -n_x)


def bearing(v) -> np.ndarray:
    """Direction (E, N) -> degrees clockwise from north."""
    v = np.asarray(v, float)
    return np.degrees(np.arctan2(v[..., 0], v[..., 1])) % 360


class SideRoads:
    """The side roads [(line E, N; its half width)], for what keeps clear of them."""

    def __init__(self, roads):
        pts = [resample(line, 1.0)[1] for line, _ in roads]
        self.tree = cKDTree(np.vstack(pts)) if pts else None
        self.half = np.repeat([h for _, h in roads], [len(p) for p in pts]) if pts else None

    def near(self, xy, margin: float) -> np.ndarray:
        """The points on a side road or within `margin` m of its edge."""
        p = np.atleast_2d(xy)
        if self.tree is None:
            return np.zeros(len(p), bool)
        d, j = self.tree.query(p)
        return d < self.half[j] + margin


@dataclass
class Where:
    """What the rules go by: the timed part (m along the line), the built part, and what is beside the road already."""

    start: float
    finish: float
    stop: float | None
    s0: float
    s1: float
    side_roads: list[tuple[np.ndarray, float]] = field(default_factory=list)  # (line E, N; its half width)
    runs: list[dict] = field(default_factory=list)  # the roadside's {kind, side, from_m, to_m}
    structures: list[dict] = field(default_factory=list)  # bridges {from_m, to_m}
    trees: np.ndarray | None = None  # E, N of the trees and buildings (a building: its middle)
    buildings: np.ndarray | None = None  # (n, 5): E, N, length, width, angle (rad, of the length from east) of each


def _mask_runs(mask: np.ndarray) -> list[tuple[int, int]]:
    d = np.diff(np.r_[False, mask, False].astype(int))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1))


def in_buildings(houses: np.ndarray | None, xy, margin: float = 0.0) -> np.ndarray:
    """Which points are inside one of the houses (Where.buildings) grown by margin m on every side."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    inside = np.zeros(len(xy), bool)
    if houses is None or not len(xy):
        return inside
    for e, n, length, width, a in houses:
        d = xy - (e, n)
        near = np.hypot(*d.T) <= np.hypot(length, width) / 2 + margin
        if not near.any():
            continue
        c, s = np.cos(a), np.sin(a)
        u, v = d[near] @ (c, s), d[near] @ (-s, c)
        inside[near] |= (np.abs(u) <= length / 2 + margin) & (np.abs(v) <= width / 2 + margin)
    return inside


class _Placer:
    def __init__(self, track: Track, where: Where, cfg):
        self.t, self.w, self.cfg = track, where, cfg
        self.out: list[dict] = []
        self.notes: list[str] = []
        self.signs: list[np.ndarray] = []  # where the control, radio and medical signs stand
        self.taken: list[tuple[np.ndarray, float]] = []  # (middle, radius) of the tents and vehicles placed
        t, s = track, track.s
        bridge = np.zeros(len(s), bool)
        for st in where.structures:
            bridge |= (s >= st["from_m"] - 2) & (s <= st["to_m"] + 2)
        self.bridge = bridge
        self.mouth = side_road_mouths(t.cl, (t.hl, t.hr), [line for line, _ in where.side_roads])
        self.rail = {k: np.zeros(len(s), bool) for k in SIDES}  # a sign stands behind it
        self.far = {k: np.zeros(len(s), bool) for k in SIDES}  # a fence with room for a sign between it and the road
        self.solid = {k: np.zeros(len(s), bool) for k in SIDES}  # nothing stands there
        self.ditch = {k: np.zeros(len(s), bool) for k in SIDES}  # (the terrain model does not have them)
        for r in where.runs:
            k = (s >= r["from_m"] - 1.5) & (s <= r["to_m"] + 1.5)
            if r["kind"] in LINE_KINDS and (r.get("offset_m") or 0) > CLEAR_LINE:
                self.far[r["side"]] |= k
            elif r["kind"] in ("guardrail", "parapet", *LINE_KINDS):
                self.rail[r["side"]] |= k
            elif r["kind"] in ("wall", "rockface"):
                self.solid[r["side"]] |= k
            elif r["kind"] == "ditch":
                self.ditch[r["side"]] |= k
        self.free = {k: ~(bridge | self.mouth[k] | self.solid[k]) for k in SIDES}
        self.kappa = curvature(t.cl[:, :2], s)
        self.turned = np.degrees(np.unwrap(np.radians(t.heading(s))))  # clockwise: more is to the right
        self.junctions: list[tuple[float, str]] = []  # (m, side) of the side roads closed
        self.in_side_road = SideRoads(where.side_roads).near
        self.tree = None if where.trees is None or not len(where.trees) else cKDTree(where.trees)
        b = where.buildings
        self.houses = None if b is None or not len(b) else np.asarray(b, float)

    def in_building(self, xy: np.ndarray, margin: float) -> np.ndarray:
        """Which points are inside a building's footprint grown by margin m on every side."""
        return in_buildings(self.houses, xy, margin)

    # --- helpers ---

    def put(self, kind: str, xy, heading: float, **which) -> None:
        """which: its model and color, of a kind there are several of; a spectator's group."""
        self.out.append({"kind": kind, "xy": (float(xy[0]), float(xy[1])), "heading": float(heading) % 360, **which})

    def level(self, m: np.ndarray, side: str, off) -> np.ndarray:
        """Whether a sign `off` m beyond the edge at m stands at the road's level: the ground about its foot within
        LEVEL of the road's edge, no ditch there."""
        t, m = self.t, np.atleast_1d(np.asarray(m, float))
        ok = ~self.ditch[side][np.searchsorted(t.s, m).clip(0, len(t.s) - 1)]
        z = t.edge(m, side)
        for d in (-FOOT, 0.0, FOOT):
            p = t.point(m, side, np.asarray(off) + d)
            ok &= np.abs(np.asarray(t.ground.sample(p[:, 0], p[:, 1]), float) - z) <= LEVEL  # nan: no ground
        return ok

    def spot(self, m: float, side: str, off: float, on_road=True, verge=None) -> tuple[float, np.ndarray] | None:
        """Where a sign that belongs at m goes on a side: (m, point). The nearest place (before rather than after) level
        with the road, `off` beyond the edge (behind a rail there is); without one near (LEVEL_REACH) the nearest
        free place just beyond the edge (EDGE_OFF, behind a rail), and with none of those (a bridge, a wall) on the road
        at its edge, if `on_road`; `verge` (as on_road when None): whether just beyond the edge will do. None: no room on the built road within REACH."""
        s = self.t.s
        near = np.flatnonzero((np.abs(s - m) <= REACH) & (s >= self.w.s0) & (s <= self.w.s1) & ~self.mouth[side])
        near = near[np.argsort(np.abs(s[near] - m) + 0.1 * (s[near] > m), kind="stable")]
        k = near[self.free[side][near] & (np.abs(s[near] - m) <= LEVEL_REACH)]
        out = off + RAIL_EXTRA * self.rail[side][k]
        p = self.t.point(s[k], side, out)
        # the same road coming back near is clear of it too
        ok = self.level(s[k], side, out) & (self.t.locate(p)[2] > off - 0.35) & self.apart(p)
        ok &= ~self.in_building(p, SIGN_CLEAR)
        if not ok.any():
            if not (on_road if verge is None else verge):
                return None
            k = near[self.free[side][near]]
            p = self.t.point(s[k], side, EDGE_OFF + RAIL_EXTRA * self.rail[side][k])
            ok = (self.t.locate(p)[2] > EDGE_OFF - 0.35) & self.apart(p) & ~self.in_building(p, SIGN_CLEAR)
            if not ok.any() and on_road:
                k = near
                p = self.t.point(s[k], side, -ON_ROAD)
                ok = self.apart(p)
        if not ok.any():
            return None
        i = int(np.argmax(ok))
        return float(s[k[i]]), p[i]

    def apart(self, p: np.ndarray) -> np.ndarray:
        """Where one sign does not hide another."""
        if not self.signs:
            return np.ones(len(p), bool)
        return np.min(np.hypot(*(p[:, None] - np.array(self.signs)).transpose(2, 0, 1)), axis=1) > SIGN_GAP

    def sign(self, kind: str, m: float, off: float = SIGN_OFF, sides=("left", "right"), one=False) -> float | None:
        """A sign facing the drivers at about m, on these sides (one: the first with level ground, else the first with
        room); where it stands (m), None: no room."""
        got = None
        found = [(side, self.spot(m, side, off, on_road=not one)) for side in sides]
        if one and all(f is None for _, f in found):
            found = [(side, self.spot(m, side, off)) for side in sides]
        for _, f in found:
            if f is not None:
                got = f[0]
                self.put(kind, f[1], self.t.heading(f[0]) + 180)
                self.signs.append(f[1])
                if one:
                    break
        if got is None:
            self.notes.append(f"no room for the {kind.replace('_', ' ')} sign at {m:.0f} m")
        return got

    # --- the rules ---

    def controls(self) -> None:
        w = self.w
        if w.start - CLOCK > w.s0 + 2:
            self.sign("time_control", w.start - CLOCK)
        self.sign("start", w.start)
        self.sign("zone_end", w.start + ZONE_END)
        if w.finish - WARNING > w.start + ZONE_END + 10:
            self.sign("finish_warning", w.finish - WARNING)
        self.sign("finish", w.finish)
        stop = self.stop_at()
        if stop is None:
            self.notes.append("no room for a STOP after the finish")
            return
        gap = min(STRIPES, (stop - w.finish) / 4)
        for k in (3, 2, 1):
            if gap >= 12:
                self.sign(f"stop_{k}", stop - k * gap)
        self.sign("stop", stop)
        if stop - w.finish < 100:
            self.notes.append(f"the STOP is only {stop - w.finish:.0f} m after the finish")

    def tents(self) -> None:
        """A canopy tent over the STOP's desk, on the right edge of the road."""
        stop = self.stop_at()
        if stop is None:
            return
        m = min(stop + TENT_AT, self.w.s1)
        xy = self.t.point(m, "right", TENT_EDGE)[0]
        if self.in_building(xy[None], TENT_HALF).any():
            self.notes.append(f"no room for the canopy tent at the STOP ({stop:.0f} m): a building")
            return
        self.put("canopy_tent", xy, self.t.heading(m))
        self.taken.append((xy, TENT_HALF * np.sqrt(2)))

    def stop_at(self) -> float | None:
        w = self.w
        stop = w.stop if w.stop is not None else min(w.finish + DEFAULT_STOP, w.s1 - 15)
        return stop if stop > w.finish + 20 else None

    def points(self) -> None:
        """Radio and medical points, the vehicles with them."""
        w, L = self.w, self.w.finish - self.w.start
        self.sign("radio_point", w.start + 8, POINT_OFF, ("right", "left"), one=True)
        self.ambulance(w.start + 40, "start", warn=False, car=True)
        n_med = int(L // MEDICAL_STAGE)
        med = [w.start + L * (k + 1) / (n_med + 1) for k in range(n_med)]
        n = int(np.ceil(L / self.cfg.radio_every_m))
        radio = [w.start + L * k / n for k in range(1, n)]
        for m in med:  # with a radio point: the nearest one goes there
            if radio:
                radio[int(np.argmin(np.abs(np.array(radio) - m)))] = m
        for m in radio:
            at = self.sign("radio_point", m, POINT_OFF, ("right", "left"), one=True)
            if at is not None:
                self.sign("radio_warning", at - WARNING, POINT_OFF, ("right", "left"), one=True)
        for k, m in enumerate(med):
            self.ambulance(m + 15, f"point {k + 1}", warn=True)
        self.sign("radio_point", min(w.finish + 12, w.s1), POINT_OFF, ("right", "left"), one=True)

    def ambulance(self, m: float, what: str, warn: bool, car: bool = False) -> None:
        """An ambulance after about m, its sign before it (warned 100 m before), and the intervention car near it."""
        at = self.parking(m, m + 250)
        if at is None:
            self.notes.append(f"no level ground for the ambulance ({what}, {m:.0f} m)")
            return
        pm, side, xy = at
        self.put("ambulance", xy, self.t.heading(pm))
        self.taken.append((xy, np.hypot(*CAR_FOOT[:2])))
        if self.sign("medical_point", pm - 12, POINT_OFF, (side,)) is not None and warn:
            self.sign("medical_warning", pm - 12 - WARNING, POINT_OFF, (side,))
        if car:
            b = self.parking(pm + 8, pm + 60, away_from=xy)
            if b is not None:
                self.put("intervention_car", b[2], self.t.heading(b[0]))
                self.taken.append((b[2], np.hypot(*CAR_FOOT[:2])))

    def parking(
        self, a: float, b: float, away_from=None, offs=CAR_OFF, foot=CAR_FOOT, aim: float = 10.0
    ) -> tuple[float, str, np.ndarray] | None:
        """The best place for a vehicle between a and b m along: level, off the road, clear of trees and of the tents
        and vehicles already placed; near a, and at a side road's mouth when there is one. offs: the range of its
        middle beyond the edge, aim the best of them; foot: half its length and width, how far its footprint stays
        off the road and from a tree."""
        t = self.t
        b = min(b, self.w.s1 - 10)
        if b <= a:
            return None
        ms = np.arange(a, b, 4.0)
        half_l, half_w, clear, trunk = foot
        offs = np.arange(offs[0], offs[1] + 0.1, 1.0)
        mm, oo = (x.ravel() for x in np.meshgrid(ms, offs, indexing="ij"))
        f = np.radians(t.heading(mm))
        fwd, out = np.column_stack([np.sin(f), np.cos(f)]), np.column_stack([np.cos(f), -np.sin(f)])
        j = np.searchsorted(t.s, mm).clip(0, len(t.s) - 1)
        deck = t.deck(mm)
        best = None
        for side in SIDES:
            p = t.point(mm, side, oo)
            foot = np.stack(
                [p + fwd * u + out * v for u in (-half_l, 0, half_l) for v in (-half_w, half_w)]
            )  # (6, n, 2)
            z = np.asarray(t.ground.sample(foot[..., 0].ravel(), foot[..., 1].ravel()), float).reshape(6, -1)
            rise = z.max(0) - z.min(0)  # nan: no terrain
            edge = t.locate(foot.reshape(-1, 2))[2].reshape(6, -1).min(0)
            ok = (rise <= CAR_LEVEL) & (edge >= clear) & (np.abs(z.mean(0) - deck) < 1.5) & ~self.bridge[j]
            ok &= ~self.solid[side][j] & ~self.rail[side][j] & ~self.far[side][j]
            if self.tree is not None:
                ok &= self.tree.query(p)[0] > trunk
            ok &= ~self.in_building(foot.reshape(-1, 2), CAR_CLEAR).reshape(6, -1).any(0)
            if away_from is not None:
                ok &= np.hypot(*(p - away_from).T) > 7.0
            for xy, r in self.taken:
                ok &= np.hypot(*(p - xy).T) > r + np.hypot(half_l, half_w)
            if not ok.any():
                continue
            cost = 6 * rise + 0.15 * np.abs(oo - aim) + 0.02 * (mm - a) - 2.0 * self.mouth[side][j]
            cost = np.where(ok, cost, np.inf)
            i = int(np.argmin(cost))
            if best is None or cost[i] < best[0]:
                best = cost[i], float(mm[i]), side, p[i]
        return None if best is None else best[1:]

    def side_roads(self) -> None:
        """Each side road closed: the tape across its mouth, barriers behind it, a no-public sign at each end."""
        t, done = self.t, []
        for line, half in self.w.side_roads:
            s, p = resample(line, 0.5)
            if len(p) < 4:
                continue
            m, _, e = t.locate(p[[0, -1]])
            if e[1] < e[0]:
                p, m, e = p[::-1], m[::-1], e[::-1]
            if e[0] > 6 or not (max(self.w.s0, 10) < m[0] < min(self.w.s1, t.s[-1] - 10)):
                continue  # the far part of another one, or the road itself going on past the stage's ends
            d = np.gradient(p, axis=0)
            d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)[:, None]
            across = np.column_stack([-d[:, 1], d[:, 0]])
            reach = half + TAPE_OUT
            ends = [p - across * reach, p, p + across * reach]
            near = np.min([t.locate(q)[2] for q in ends], axis=0)
            # all of it TAPE_OFF from the stage; a short one leaving at a narrow angle: as far as it goes
            k = int(np.argmax(near >= TAPE_OFF)) if (near >= TAPE_OFF).any() else int(np.argmax(near))
            if near[k] < 1.5 or any(np.hypot(*(p[k] - q)) < 4 for q in done):
                continue
            done.append(p[k])
            self.junctions.append((float(m[0]), "left" if t.locate(p[k])[1][0] > 0 else "right"))
            self.out.append({"kind": "tape", "line": np.array([ends[0][k], ends[2][k]])})
            far, back = float(bearing(d[k])), float(bearing(-d[k]))
            n = max(1, int(2 * half // 2))
            for x in (np.arange(n) - (n - 1) / 2) * 1.9:
                self.put("plastic_barrier", p[k] + d[k] * BARRIER_GAP + across[k] * x, back)
            for sg in (-1, 1):
                self.put("no_public", p[k] + d[k] * 0.6 + across[k] * (sg * (reach - 0.3)), far)

    def turn(self, a, b):
        """Degrees the stage turns between a and b m along, to the right."""
        return np.interp(b, self.t.s, self.turned) - np.interp(a, self.t.s, self.turned)

    def mark(self, m: float, side: str, kind: str, **which) -> bool:
        """Course marking facing the drivers at about m, beside the road: on this side, else on the other."""
        for at in (side, "left" if side == "right" else "right"):
            f = self.spot(m, at, SIGN_OFF, on_road=False, verge=True)
            if f is not None:
                self.put(kind, f[1], self.t.heading(f[0]) + 180, **which)
                self.signs.append(f[1])
                return True
        return False

    def course(self) -> None:
        self.arrows()
        self.boards()

    def arrows(self) -> None:
        """At each junction the way the stage goes: orange there, yellow ARROW_AHEAD before."""
        lo, hi = self.w.start + ZONE_END, self.stop_at() or self.w.finish
        junctions: list[list[tuple[float, str]]] = []
        for j in sorted(self.junctions):
            if junctions and j[0] - junctions[-1][-1][0] < JUNCTION:
                junctions[-1].append(j)
            elif lo < j[0] < hi:
                junctions.append([j])
        last = -np.inf
        for js in junctions:
            m, side = js[0]
            by = float(self.turn(m + THROUGH[0], js[-1][0] + THROUGH[1]))
            way = "straight" if abs(by) < TURNS else "right" if by > 0 else "left"
            if way != "straight":
                side = "left" if way == "right" else "right"  # the outside: straight ahead of who comes
            if not self.mark(m - 5, side, "junction_arrow", model=way, color="orange"):
                self.notes.append(f"no room for the junction arrow at {m:.0f} m")
            elif m - ARROW_AHEAD > max(lo, last + JUNCTION):  # not before the junction before this one
                self.mark(m - ARROW_AHEAD, side, "junction_arrow", model=way, color="yellow")
            last = js[-1][0]

    def sharp_bends(self) -> list[tuple[float, float]]:
        """(m, degrees to the right) of the bends SHARP, each with the straight stretch before it."""
        s = np.arange(0.0, self.t.s[-1], 1.0)
        if len(s) < 200:
            return []
        by = self.turn(s - SHARP_HALF, s + SHARP_HALF)
        bent = np.r_[0.0, np.cumsum(np.abs(np.interp(s, self.t.s, self.kappa)))]
        out, left = [], np.abs(by)
        while left.max() >= SHARP[-1][0]:
            j = int(left.argmax())
            left[max(0, j - int(SHARP_GAP)) : j + int(SHARP_GAP)] = 0
            e = j - int(SHARP_HALF) - 5  # where the bend begins
            a = e
            while a > 20 and (bent[a] - bent[a - 20]) / 20 < STRAIGHT:
                a -= 1
            if any(abs(by[j]) >= deg and e - a >= m for deg, m in SHARP):
                out.append((float(s[j]), float(by[j])))
        return sorted(out)

    def boards(self) -> None:
        """The distance to a sharp bend, where a car comes to it fast."""
        for m, by in self.sharp_bends():
            for n in BOARDS if m < self.w.finish else ():
                if m - n > self.w.start + ZONE_END:
                    self.mark(m - n, "left" if by > 0 else "right", "distance_sign", model=str(n), color="white")

    def bends(self) -> None:
        """The outside of tight bends: a tape where one could stand, no-public signs behind it; a sign on each side after
        a crest."""
        t, s = self.t, self.t.s
        for side, sg in SIDES.items():
            tight = np.zeros(len(s), bool)
            for a, b in _mask_runs(self.kappa * -sg > TIGHT):  # turning left: the outside is the right
                tight |= (s >= s[a]) & (s <= s[b] + BEND_AFTER)
            tight &= self.free[side] & ~self.rail[side] & ~self.far[side] & (s > self.w.s0 + 5) & (s < self.w.s1 - 5)
            p = t.point(s, side, BEND_OFF)
            idx = np.flatnonzero(tight)
            if not len(idx):
                continue
            z = np.asarray(t.ground.sample(p[idx, 0], p[idx, 1]), float)
            ok = np.abs(z - t.deck(s[idx])) < BEND_LEVEL
            ok &= (t.locate(p[idx])[2] > BEND_OFF - 0.5) & ~self.in_side_road(p[idx], 1.0)
            keep = np.zeros(len(s), bool)
            keep[idx[ok]] = True
            for a, b in _mask_runs(keep):
                if s[b] - s[a] < 12:
                    continue
                m = np.linspace(s[a], s[b], max(2, int(np.ceil((s[b] - s[a]) / 6)) + 1))
                self.out.append({"kind": "tape", "line": t.point(m, side, BEND_OFF)})
                for q in np.arange(s[a] + 5, s[b], 20.0):
                    out = t.heading(q) + (-90 if side == "left" else 90)
                    self.put("no_public", t.point(q, side, BEND_OFF + 0.5)[0], out)
        for a, _ in _mask_runs(self.after_crest()):
            for side in SIDES:
                f = self.spot(float(s[a]) + 25, side, 1.5, on_road=False)
                if f is not None and self.w.s0 + 5 < f[0] < self.w.s1 - 5:
                    self.put("no_public", f[1], self.t.heading(f[0]) + (-90 if side == "left" else 90))

    def after_crest(self) -> np.ndarray:
        """The samples within CREST_AFTER m after a crest the road goes over."""
        s, z = self.t.s, self.t.cl[:, 2]
        if s[-1] < 4 * CREST_SPAN:
            return np.zeros(len(s), bool)
        before = (z - np.interp(s - CREST_SPAN, s, z)) / CREST_SPAN
        after = (np.interp(s + CREST_SPAN, s, z) - z) / CREST_SPAN
        top = s[(before - after > CREST) & (s > CREST_SPAN) & (s < s[-1] - CREST_SPAN)]
        if not len(top):
            return np.zeros(len(s), bool)
        j = np.searchsorted(top, s, side="right") - 1
        return (j >= 0) & (s - top[np.maximum(j, 0)] <= CREST_AFTER)

    def may_stand(self, xy: np.ndarray, side_k: np.ndarray, m: np.ndarray) -> np.ndarray:
        """Where a spectator may stand: far enough from the edge for how high they are above the road there (SAFE), that
        stretch of the road the nearest one, not below it, outside a bend, after a crest, in a side road or a tree."""
        t = self.t
        at, lat, edge = t.locate(xy)
        j = np.searchsorted(t.s, at).clip(0, len(t.s) - 1)
        outside = self.kappa[j] * -side_k > BEND  # turning left: the outside is the right
        ok = (edge >= SAFE[0][1]) & (np.abs(at - m) < 12) & (np.sign(lat) == side_k) & ~outside & ~self.no_crowd[j]
        i = np.flatnonzero(ok)  # each check only where the ones before let one stand
        up = np.nan_to_num(np.asarray(t.ground.sample(xy[i, 0], xy[i, 1]), float), nan=-99.0) - t.deck(at[i])
        need = np.full(len(i), np.inf)
        for h, d in reversed(SAFE):
            need[up >= h] = d
        ok[i] = (edge[i] >= need) & ~self.in_side_road(xy[i], 5.0)
        i = np.flatnonzero(ok)  # not on a bank too steep to stand on
        for d in ([0.8, 0.0], [0.0, 0.8]):
            a, b = xy[i] + d, xy[i] - d
            rise = np.asarray(t.ground.sample(a[:, 0], a[:, 1])) - np.asarray(t.ground.sample(b[:, 0], b[:, 1]))
            ok[i] &= np.abs(rise) < STEEP * 1.6
        if self.tree is not None:
            i = np.flatnonzero(ok)
            ok[i] = self.tree.query(xy[i])[0] > 1.3
        i = np.flatnonzero(ok)  # not in a building (#275)
        ok[i] = ~self.in_building(xy[i], PERSON_CLEAR)
        return ok

    def sees_road(self, xy: np.ndarray, side_k: np.ndarray, m: np.ndarray) -> np.ndarray:
        """Where no tree or building stands within VIEW m of the straight line from a place to the road's edge at m."""
        t = self.t
        edge = np.where((side_k > 0)[:, None], t.point(m, "left", 0.0), t.point(m, "right", 0.0))
        out = np.ones(len(xy), bool)
        for f in np.linspace(0, 1, 33):  # under 1 m apart from the farthest place (32 m)
            i = np.flatnonzero(out)
            out[i] = self.tree.query(xy[i] + (edge[i] - xy[i]) * f)[0] > VIEW if len(i) else out[i]
        return out

    def out_of_buildings(self) -> None:
        """Last (#275): the tapes cut where they would run through a building, the barriers and no-public signs of
        side roads and bends that would stand in one left out."""
        if self.houses is None:
            return
        out = []
        for o in self.out:
            if o["kind"] == "tape":
                line = np.asarray(o["line"], float)
                pieces = _outside(line, lambda p: self.in_building(p, TAPE_CLEAR))
                out += [{**o, "line": p} for p in pieces]
            elif o["kind"] in ("plastic_barrier", "no_public") and self.in_building(o["xy"], TAPE_CLEAR)[0]:
                continue
            else:
                out.append(o)
        self.out = out

    def spectators(self, most: int) -> None:
        t, w = self.t, self.w
        if most <= 0:
            return
        rng = np.random.default_rng([self.cfg.seed, 0x5A11])
        self.no_crowd = self.after_crest() | self.bridge
        ms = np.arange(w.start + 30, (self.stop_at() or w.finish) - 5, 5.0)
        offs = np.array([3.5, 5, 7, 10.5, 13, 16, 20, 25.5, 28, 32])
        if not len(ms):
            return
        g = np.array(np.meshgrid([1.0, -1.0], ms, offs, indexing="ij")).reshape(3, -1)
        k, m, o = g
        p = np.where((k > 0)[:, None], t.point(m, "left", o), t.point(m, "right", o))
        ok = self.may_stand(p, k, m)
        if self.tree is not None:  # not in a wood, a small clearing in one neither: they see the road from there
            i = np.flatnonzero(ok)
            ok[i] = self.tree.query_ball_point(p[i], WOOD[0], return_length=True) <= WOOD[1]
            i = np.flatnonzero(ok)
            ok[i] = self.sees_road(p[i], k[i], m[i])
        if not ok.any():
            self.notes.append("no safe place for spectators")
            return
        k, m, o, p = k[ok], m[ok], o[ok], p[ok]
        near = np.abs(np.interp(m, t.s, self.kappa))
        weight = 1 + 60 * np.minimum(near, 0.05) + 1.5 * (o < 12)  # the inside of bends, and near the road
        # a place for each group: the best of random keys, GROUP_GAP apart on a side
        order = np.argsort(rng.random(len(m)) ** (1 / weight))[::-1]
        chosen: list[int] = []
        want = int(np.ceil(most / np.mean(GROUP) * 1.8)) + 2
        taken = {1.0: np.empty(0), -1.0: np.empty(0)}
        for i in order:
            if len(chosen) >= want:
                break
            if len(taken[k[i]]) and np.min(np.abs(taken[k[i]] - m[i])) < GROUP_GAP:
                continue
            taken[k[i]] = np.append(taken[k[i]], m[i])
            chosen.append(int(i))
        left = most
        cars = [x["xy"] for x in self.out if x["kind"] in ("ambulance", "intervention_car")]
        cars = cKDTree(cars) if cars else None
        tents = [x["xy"] for x in self.out if x["kind"] == "canopy_tent"]
        tents = cKDTree(tents) if tents else None
        group = 0  # the same number on a group's people and tape: one on the app's map
        for i in chosen:
            n = min(int(rng.integers(*GROUP)), left)
            if n < 1:
                break
            along, back = crowd(n, rng)
            at, deep = m[i] + along, o[i] + back
            side = "left" if k[i] > 0 else "right"
            q = t.point(at, side, deep)
            fine = self.may_stand(q, np.full(n, k[i]), at)
            if cars is not None:
                fine &= cars.query(q)[0] > 6
            if tents is not None:
                fine &= tents.query(q)[0] > TENT_CLEAR
            if fine.sum() < min(3, n):
                continue
            group += 1
            look = t.heading(at) + (90 if side == "left" else -90)
            for a, h in zip(q[fine], (look + rng.uniform(-30, 30, n))[fine]):
                self.put("spectator", a, h, group=group)
            left -= int(fine.sum())
            lo, hi = at[fine].min() - 1.2, at[fine].max() + 1.2
            off = deep[fine].min() - 1.0
            line = t.point(np.linspace(lo, hi, max(2, int(np.ceil((hi - lo) / 5)) + 1)), side, off)
            if off >= 2.0 and t.locate(line)[2].min() >= 1.5:
                self.out.append({"kind": "tape", "line": line, "group": group})


def crowd(n: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """How the n people of a group stand: m along the road from its middle, m behind its front one. In parties of one to
    four, each person at one of the free places beside their party, rather nearer the tape: no rows and no files."""
    wide = 1.5 + 0.5 * n
    at = np.empty((0, 2))
    while len(at) < n:
        middle = rng.uniform(-wide / 2, wide / 2)
        for _ in range(min(n - len(at), int(rng.integers(1, 5)))):
            spread, free = 0.8, np.empty((0, 2))
            while not len(free):
                tried = np.column_stack([middle + rng.normal(0, spread, 12), rng.uniform(0, 2.8, 12)])
                room = rng.uniform(APART, 1.0)
                free = tried[np.hypot(*(tried[:, None] - at).transpose(2, 0, 1)).min(1, initial=np.inf) >= room]
                spread += 0.2  # nothing free beside them: further along
            best = np.argmin(free[:, 1] + rng.uniform(0, 1.2, len(free)))
            at = np.vstack([at, free[best]])
    return at[:, 0] - (at[:, 0].min() + at[:, 0].max()) / 2, at[:, 1] - at[:, 1].min()


def _outside(line: np.ndarray, inside, step: float = 0.25) -> list[np.ndarray]:
    """The pieces of a line out of what `inside` (points -> bool) says, each its own vertices and the points where it
    meets a wall; pieces under TAPE_MIN m dropped."""
    s = np.r_[0.0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]
    if s[-1] <= 0:
        return []
    u = np.linspace(0, s[-1], max(2, int(np.ceil(s[-1] / step)) + 1))
    at = np.column_stack([np.interp(u, s, line[:, 0]), np.interp(u, s, line[:, 1])])
    out = []
    for a, b in _mask_runs(~inside(at)):
        lo, hi = u[a], u[b]
        if hi - lo < TAPE_MIN:
            continue
        mid = (s > lo) & (s < hi)
        out.append(np.vstack([at[a], line[mid], at[b]]))
    return out


def place(track: Track, where: Where, cfg, course: bool = False) -> tuple[list[dict], list[str]]:
    """Everything the rules place (see the module), and notes on what had no room. course: the course marking too."""
    p = _Placer(track, where, cfg)
    p.controls()
    p.tents()
    p.points()
    p.side_roads()
    p.bends()
    if course:
        p.course()
    p.spectators(cfg.max_spectators)
    p.out_of_buildings()
    return p.out, p.notes


def drive_place(track: Track, where: Where, cfg, kinds, taken=(), course: bool = False) -> tuple[list[dict], list[str]]:
    """What place() puts of these kinds (some of core.rally.DRIVE_KINDS) along one drive of a stage with variants
    (track, where: as it is driven; rally_objects.generate_drive), and the notes on what had no room. taken (E, N): where
    the rally day's objects every drive shares stand (the tape's poles, the no-public signs, the barriers, ...): a sign
    keeps SIGN_GAP from them, as from one placed before it, and a vehicle stays clear of them. course: the course
    marking too, at the junctions closed and before the sharp bends as they come along this drive."""
    p = _Placer(track, where, cfg)
    near = [np.asarray(q, float)[:2] for q in taken]
    p.signs += near
    p.taken += [(q, 1.0) for q in near]
    p.controls()
    p.tents()
    p.points()
    if course:
        p.side_roads()  # for the junctions it closes only: its tape, barriers and signs are every drive's
        p.course()
    return [o for o in p.out if o["kind"] in kinds], p.notes
