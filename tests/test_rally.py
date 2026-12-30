"""The rally day ([rally]): the stage file's table, the rules that place it, its Stage IR objects, the app's edits."""

import json
import re
import tomllib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from acr_map_generator.core import rally
from acr_map_generator.core.rally import GROUPS, KINDS, RallyConfig, RallyObject
from acr_map_generator.core.stage import StageError
from acr_map_generator.export import rally_objects as ro
from acr_map_generator.export import rally_view
from acr_map_generator.export.rally import Track, Where, place

HALF = 3.0


class Ground:
    """Flat at 100 m, a bank 2.5 m high on the north side between 4 and 40 m from the road."""

    def sample(self, e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        return np.where((n > HALF + 4) & (n < HALF + 40), 102.5, 100.0)


def road(length=5000.0) -> Track:
    """A straight road to the east."""
    s = np.arange(0, length + 1, 2.0)
    cl = np.column_stack([s, np.zeros(len(s)), np.full(len(s), 100.0)])
    half = np.full(len(s), HALF)
    return Track(cl, (half, half), np.zeros(len(s)), Ground())


def rules(where=None, length=5000.0, **cfg):
    t = road(length)
    w = where or Where(100.0, length - 300, length - 100, 0.0, length)
    objs, notes = place(t, w, RallyConfig(**cfg))
    return t, objs, notes


def of(objs, *kinds):
    return [o for o in objs if o["kind"] in kinds]


def test_the_table_is_written_read_back_and_dropped():
    text = 'name = "x"\n\n[route]\nsurface = "Gravel"\n'
    objs = [
        {"kind": "bale_right", "at": [1.25, 41.5], "heading": 271.04},
        {"kind": "tape", "line": [[1.25, 41.5], [1.2500001, 41.6]]},
    ]
    new = rally.set_text(text, {"max_spectators": 20, "objects": objs})
    cfg = rally.read(new)
    assert (cfg.max_spectators, cfg.seed, len(cfg.objects)) == (20, 1, 2)
    assert cfg.objects[0].heading == 271.0 and cfg.objects[1].line[1] == (1.2500001, 41.6)
    assert tomllib.loads(new)["route"] == {"surface": "Gravel"}
    assert "seed" not in tomllib.loads(new)["rally"]  # only what is not the default
    assert rally.read(rally.set_text(new, {"objects": []})).objects == []  # none is not "by the rules"
    assert "rally" not in tomllib.loads(rally.set_text(new, {"max_spectators": None, "objects": None}))
    assert rally.set_text(text, {"max_spectators": 150}) == text


@pytest.mark.parametrize("bad", [
    {"max_spectators": 5000},
    {"nope": 1},
    {"objects": [{"kind": "tank", "at": [1, 41]}]},
    {"objects": [{"kind": "cone"}]},
    {"objects": [{"kind": "cone", "at": [1, 141]}]},
    {"objects": [{"kind": "tape", "line": [[1, 41]]}]},
    {"objects": [{"kind": "crowd_barrier", "at": [1, 41]}]},
    {"objects": [{"kind": "cone", "at": [1, 41], "color": "red"}]},
    {"objects": [{"kind": "cone", "at": [1, 41], "model": "suv"}]},
    {"objects": [{"kind": "parked_car", "at": [1, 41], "model": "tractor"}]},
    {"objects": [{"kind": "parked_car", "at": [1, 41], "model": "sedan", "color": "yellow"}]},
    {"objects": [{"kind": "tape", "line": [[1, 41], [1, 42]], "color": "blue"}]},
])  # fmt: skip
def test_what_does_not_read_is_refused(bad):
    with pytest.raises(StageError):
        rally.set_text("", bad)


def test_every_kind_has_a_group_and_a_piece():
    assert sorted(k for g in GROUPS.values() for k in g) == sorted(KINDS)
    several = {f"{k}_{m}_{c}" for k, v in rally.MODELS.items() for m, cs in v.items() for c in cs if cs}
    several |= {f"ambulance_{m}" for m in rally.MODELS["ambulance"]}
    several |= {f"house_{m}" for m in rally.MODELS["house"]} | {f"boulder_{c}" for c in ro.BOULDERS}
    several |= {f"arch_{m}_{w}" for m in rally.MODELS["arch"] for w in ro.ARCH_WIDTHS} | {"fallen_branch"}
    assert set(ro.HOUSE_MODELS) == set(rally.MODELS["house"]) and set(ro.ARCH_LOOKS) == set(rally.MODELS["arch"])
    assert all(ro.HOUSES[h].tris <= 10000 for h in ro.HOUSE_MODELS.values())  # the builder's max_game_mesh_triangles
    assert set(KINDS) - {"tape", "spectator"} - set(rally.MODELS) | several == set(ro.PIECES)


def test_props_picker_separates_the_game_assets_by_what_they_are():
    """The UI groups existing, measured game meshes without changing the Stage IR's rally groups."""
    source = (Path(__file__).parents[1] / "src" / "acr_map_generator" / "gui" / "web" / "rally_kinds.js").read_text(
        encoding="utf-8"
    )
    block = re.search(r"const RALLY_CATEGORIES = \{(.*?)\n\};", source, re.S)
    assert block

    def category(name):
        match = re.search(rf"(?m)^  {name}: \{{[^\n]*kinds: \[([^\]]*)\]", block[1])
        assert match, f"Props picker category {name!r} is missing"
        return set(re.findall(r'"([^"]+)"', match[1]))

    assert category("barriers") == {"plastic_barrier"}
    assert category("bales") == {"hay_bale", "hay_bale_standing", "straw_bale", "straw_bale_standing"}
    assert category("branches") == {"fallen_branch"}
    assert category("chicane") == {"bale_left", "bale_right", "chevron_left", "chevron_right", "cone"}
    assert category("tapes") == {"tape"}
    assert category("crowd_barriers") == {"crowd_barrier"}
    assert "no_public" in category("control")
    assert rally.MODELS["fallen_branch"] == {"2m": (), "3m": ()}

    # All are existing game meshes already wired through rally_objects and Stage IR.
    assert ro.PIECES["plastic_barrier"].mesh.endswith("/PlasticBarrierA/SM_PlasticBarrierAFix")
    assert ro.PIECES["hay_bale"].mesh == ro.PIECES["hay_bale_standing"].mesh == ro.WRAPPED
    assert ro.PIECES["straw_bale"].mesh.endswith("/SM_RoundHayBaleRlCay")
    assert ro.PIECES["straw_bale_standing"].mesh.endswith("/SM_RoundHayBaleClosedRlCay")
    assert ro.PIECES["fallen_branch"].mesh == ro.BRANCH
    assert {"crowd_barrier", "tape"} <= set(rally.KINDS)
    # The visual picker is reorganised only: variants still treat bales as part of the existing chicane group.
    assert set(rally.GROUPS["chicane"]) >= category("bales") | category("chicane")


def test_all_build_safe_game_buildings_are_selectable_and_reach_stage_ir():
    from acr_map_generator.export.game_assets import HOUSES

    eligible = {name for name, mesh in HOUSES.items() if mesh.tris <= 10000 and not name.startswith("SpaSav")}
    assert eligible <= set(rally.MODELS["house"])
    assert eligible <= set(ro.HOUSE_MODELS)
    assert all(f"house_{name}" in ro.PIECES for name in eligible)
    for name in ("SweVarBarnB", "FraSavBldCabinB", "MonBolHouseD", "ItaLivGeneric02", "GreLouBldShedA"):
        assert name in eligible
        assert RallyObject(kind="house", at=(2.0, 48.0), model=name).model == name

    objects, _ = ro.build(
        [{"kind": "house", "xy": (150.0, 12.0), "heading": 180.0, "model": "SweVarBarnB"}],
        road(),
        (0.0, 0.0),
    )
    assert objects is not None
    assert len(objects["instances"]) == 1
    assert objects["instances"][0]["template"] == ro.PREFIX + "house_SweVarBarnB"


def test_the_scenery_put_by_hand_stands_on_the_ground_and_an_arch_across_the_road():
    s = np.arange(0, 201.0)
    cl = np.column_stack([s, np.zeros_like(s), np.full(len(s), 100.0)])
    track = ro.Track(cl, (np.full(len(s), 3.0), np.full(len(s), 4.0)), np.zeros(len(s)), None)
    stand = lambda q: np.where(q[:, 1] > 12, 97.0, 100.0)  # noqa: E731 - three metres lower north of y = 12
    objs = [
        {"kind": "arch", "xy": (50.0, 2.0), "heading": 270.0, "model": "sweden"},
        {"kind": "house", "xy": (100.0, 10.0), "heading": 180.0, "model": "se_house"},
        {"kind": "boulder", "xy": (120.0, 6.0), "heading": 0.0, "model": "3m"},
        {"kind": "fallen_branch", "xy": (140.0, 6.0), "heading": 0.0, "model": "2m"},
    ]
    obj, meshes = ro.build(objs, track, (0.0, 0.0), stand=stand)
    arch, house, boulder, branch = (obj["instances"][k] for k in range(4))
    # 7 m of road: the 8 m gantry, across its middle (half a metre south of the line), wherever on it it was put
    assert arch["template"] == ro.PREFIX + "arch_sweden_8"
    assert arch["transform"]["position"] == [50.0, 100.0, 0.5]
    shapes = obj["templates"][arch["template"]]["bodies"][0]["shapes"]
    assert [sh["transform"]["position"][0] for sh in shapes] == [-4.5, 4.5]  # its legs, beside the road
    # the house's foundation (1.2 m) reaches under the lower ground at its north side
    assert house["transform"]["position"][1] == pytest.approx(97.0 + 1.2 - ro.HOUSE_SINK, abs=0.15)
    assert boulder["transform"]["position"][1] < 100.0
    k = ro.PIECES[boulder["template"].removeprefix(ro.PREFIX)].size[1] * 2
    assert boulder["transform"]["scale"][0] * k == pytest.approx(3.0, abs=0.01)
    assert branch["transform"]["scale"][0] * 2 * ro.BRANCH_HALF == pytest.approx(2.0, abs=0.01)
    assert obj["templates"][branch["template"]]["decor"]
    assert set(obj["templates"]) <= set(meshes)


def test_each_drive_has_the_signs_points_vehicles_course_marking_and_chicanes_of_its_own():
    assert rally.DRIVE_KINDS == (
        *GROUPS["signs"], *GROUPS["points"], *GROUPS["vehicles"], *GROUPS["course"], *GROUPS["chicane"]
    )  # fmt: skip
    shared = set(KINDS) - set(rally.DRIVE_KINDS)  # what every drive has, once
    assert shared == {
        "tape",
        "crowd_barrier",
        "no_public",
        "plastic_barrier",
        "parked_car",
        "crew_van",
        "recovery_tractor",
        "spectator",
        *GROUPS["scenery"],
    }
    assert not set(rally.GROUPED) & set(rally.DRIVE_KINDS)  # a group of spectators and its tape: shared


def test_start_finish_and_stop_with_their_warnings():
    t, objs, notes = rules(max_spectators=0)
    at = {k: t.locate([o["xy"] for o in of(objs, k)])[0] for k in GROUPS["signs"] if k != "canopy_tent"}
    assert all(len(v) == 2 for v in at.values())  # one on each side
    for kind, m in {
        "time_control": 75, "start": 100, "zone_end": 125, "finish_warning": 4600, "finish": 4700,
        "stop_3": 4750, "stop_2": 4800, "stop_1": 4850, "stop": 4900,
    }.items():  # fmt: skip
        assert at[kind] == pytest.approx([m, m], abs=3), kind
    assert all(o["heading"] == pytest.approx(270) for o in of(objs, "start"))  # facing cars that go east
    assert not notes


def test_nothing_by_the_rules_stands_on_the_road():
    side = (np.array([[2000.0, 3.0], [2000.0, 120.0]]), 2.5)
    w = Where(
        100.0, 4700.0, 4900.0, 0.0, 5000.0, [side], [{"kind": "guardrail", "side": "left", "from_m": 900, "to_m": 1100}]
    )
    t, objs, _ = rules(w, max_spectators=200)
    assert t.locate([o["xy"] for o in objs if "xy" in o])[2].min() > 0.4
    assert min(t.locate(o["line"])[2].min() for o in of(objs, "tape")) > 0.4
    # the side road: closed by a tape across it, with a no-public sign
    across = [
        o
        for o in of(objs, "tape")
        if np.ptp(np.asarray(o["line"])[:, 1]) < 1 and abs(np.mean(o["line"], axis=0)[0] - 2000) < 3
    ]
    assert across and np.ptp(np.asarray(across[0]["line"])[:, 0]) > 5
    assert any(abs(o["xy"][0] - 2000) < 8 for o in of(objs, "no_public"))
    assert not of(objs, *(k for g in rally.BY_HAND for k in GROUPS[g]))  # what is placed by hand only


def test_a_sign_stands_before_a_crowd_barrier_set_further_out():
    def edge(**own):
        run = {"kind": "crowd_barrier_line", "side": "right", "from_m": 0, "to_m": 300, **own}
        t, objs, _ = rules(Where(100.0, 4700.0, 4900.0, 0.0, 5000.0, runs=[run]), max_spectators=0)
        m, lat, off = t.locate([o["xy"] for o in of(objs, "start")])
        return float(off[lat < 0][0])

    assert (edge(), edge(offset_m=4.0)) == (
        pytest.approx(1.75),
        pytest.approx(1.0),
    )  # behind it; between it and the road


def test_vehicles_and_a_bends_tape_keep_off_the_side_of_a_fence_set_further_out():
    def right(t, kind, **fence):
        length = float(t.s[-1])
        runs = [{"kind": "wire_fence", "side": "right", "from_m": 0, "to_m": length, **fence}] if fence else []
        w = Where(100.0, length - 300, length - 100, 0.0, length, runs=runs)
        return len(of(place(t, w, RallyConfig(max_spectators=0))[0], kind))

    # the bank is on the left: a vehicle goes to the right or nowhere
    assert right(road(), "ambulance") and not right(road(), "ambulance", offset_m=10.0)
    left_bend = bent(-120.0)  # its outside is the right
    assert right(left_bend, "tape") > right(left_bend, "tape", offset_m=2.5)


def bent(degrees: float, straight=600.0, radius=14.0) -> Track:
    """A road to the east that turns by so many degrees (to the right) after a straight, then goes on straight."""
    s = np.arange(0, 1400, 2.0)
    turned = np.clip((s - straight) / radius, 0, np.radians(abs(degrees))) * np.sign(degrees)
    way = np.pi / 2 + turned  # clockwise from north
    xy = np.cumsum(np.column_stack([np.sin(way), np.cos(way)]) * 2.0, axis=0)
    half = np.full(len(s), HALF)
    flat = SimpleNamespace(sample=lambda e, n: np.full(np.shape(e), 100.0))
    return Track(np.column_stack([xy, np.full(len(s), 100.0)]), (half, half), np.zeros(len(s)), flat)


def marking(t: Track, side_roads=()):
    """(kind, model, color, m, side) of the course marking by the rules."""
    w = Where(50.0, 1300.0, None, 0.0, t.s[-1], [(np.asarray(r, float), 2.5) for r in side_roads])
    assert not of(place(t, w, RallyConfig(max_spectators=0))[0], *GROUPS["course"])  # only when asked for
    objs, _ = place(t, w, RallyConfig(max_spectators=0), course=True)
    out = []
    for o in of(objs, "junction_arrow", "distance_sign"):
        m, lat, edge = t.locate([o["xy"]])
        assert edge[0] > 0.3  # beside the road
        assert abs((o["heading"] - t.heading(m[0]) - 180 + 180) % 360 - 180) < 1  # facing the drivers
        out.append((o["kind"], o["model"], o["color"], float(m[0]), "left" if lat[0] > 0 else "right"))
    return out


@pytest.mark.parametrize("degrees, way, outside", [(90, "right", "left"), (-90, "left", "right")])
def test_a_junction_has_an_arrow_the_way_the_stage_goes_and_one_before_it(degrees, way, outside):
    t = bent(degrees)
    x, y = t.point(610.0, outside, 0.0)[0]
    got = [g for g in marking(t, [[[x, y], [x + 100, y]]]) if g[0] == "junction_arrow"]
    assert [(g[1], g[2], g[4]) for g in got] == [(way, "orange", outside), (way, "yellow", outside)]
    assert 570 < got[0][3] < 612 and got[0][3] - got[1][3] == pytest.approx(95, abs=25)


def test_a_junction_the_stage_goes_straight_through():
    side = [[700.0, -3.0], [700.0, -100.0]]
    got = marking(bent(0), [side, [[710.0, 3.0], [710.0, 100.0]], [[780.0, -3.0], [780.0, -100.0]]])
    # two side roads together are one junction; the next one is too near for a yellow arrow of its own
    assert [g[1] for g in got] == ["straight"] * 3 and [g[2] for g in got] == ["orange", "yellow", "orange"]


@pytest.mark.parametrize("degrees, straight, boards", [
    (90, 600, True), (-90, 600, True), (60, 600, False), (90, 90, False), (150, 600, True),
])  # fmt: skip
def test_distance_boards_before_a_sharp_bend_after_a_straight(degrees, straight, boards):
    t = bent(degrees, straight)
    got = marking(t)
    assert [g[1] for g in got] == (["150", "100", "50"] if boards else [])
    if boards:
        middle = straight + np.radians(abs(degrees)) * 14 / 2
        assert [middle - g[3] for g in got] == pytest.approx([150, 100, 50], abs=12)
        assert {g[4] for g in got} == {"left" if degrees > 0 else "right"}  # on its outside


def test_signs_stand_level_with_the_road_or_just_off_its_edge():
    w = Where(100.0, 4700.0, 4900.0, 0.0, 5000.0)
    w.runs = [{"kind": "ditch", "side": "right", "from_m": 4000, "to_m": 5000}]

    class Sloping(Ground):
        def sample(self, e, n):  # beside the road 1 m down on the left, but level from 300 to 305 m along
            e, n = np.asarray(e, float), np.asarray(n, float)
            return np.where((n > HALF) & ~((e > 85) & (e < 92)), 99.0, 100.0)

    t = road()
    t.ground = Sloping()
    objs, notes = place(t, w, RallyConfig(max_spectators=0))
    assert not notes

    def edges(kind):  # (left, right): m beyond the road's edge
        at = [o["xy"] for o in of(objs, kind)]
        return [float(t.locate(sorted(at, key=lambda p: sg * p[1])[0])[2][0]) for sg in (-1, 1)]

    assert edges("start") == pytest.approx([1.0, 1.0])  # left: 8 m before, where the ground is level
    assert edges("zone_end") == pytest.approx([0.45, 1.0])  # none near: just off the asphalt (#271)
    assert edges("finish") == pytest.approx([0.45, 0.45])  # a ditch on the other side
    assert all(t.locate(o["xy"])[2][0] > 0 for o in of(objs, "radio_point")[:1])  # one side will do: the level one

    # on a bridge there is no room off the road: on the asphalt, at its edge
    w.structures = [{"from_m": 4660.0, "to_m": 4740.0}]
    objs, notes = place(t, w, RallyConfig(max_spectators=0))
    assert not notes
    assert edges("finish") == pytest.approx([-0.45, -0.45])


def test_radio_points_at_least_every_two_kilometres():
    t, objs, _ = rules(max_spectators=0)
    m = np.sort(np.unique(np.round(t.locate([o["xy"] for o in of(objs, "radio_point")])[0])))
    assert np.diff(np.r_[100, m, 4900]).max() <= 2000 + 30


def test_spectators_stand_where_they_see_the_road():
    """Not in a wood, nor in a clearing with trees between it and the road."""
    x, y = np.meshgrid(np.arange(0.0, 2500.0, 4.0), np.r_[np.arange(-60.0, -11.0, 4.0), np.arange(12.0, 61.0, 4.0)])
    wood = np.column_stack([x.ravel(), y.ravel()])  # along the first half, on both sides
    row = np.column_stack([np.arange(2500.0, 3500.0, 2.0), np.full(500, 12.0)])  # then one row on the left
    trees = np.vstack([wood, row])
    _, objs, _ = rules(Where(100.0, 4700.0, 4900.0, 0.0, 5000.0, trees=trees), max_spectators=200)
    at = np.array([o["xy"] for o in of(objs, "spectator")])
    assert len(at) > 50
    assert at[:, 0].min() > 2490  # none in the wood
    beside = at[(at[:, 0] > 2510) & (at[:, 0] < 3490)]
    assert len(beside) and (beside[:, 1] < 0).all()  # the row is in the way on the left


def test_spectators_stand_high_or_far_behind_a_tape():
    t, objs, _ = rules(max_spectators=120, seed=3)
    people = np.array([o["xy"] for o in of(objs, "spectator")])
    assert 40 < len(people) <= 120
    edge, up = t.locate(people)[2], t.height(people) - 100
    need = np.where(up >= 2, 3.0, np.where(up >= 1, 10.0, 25.0))
    assert (edge >= need - 0.01).all()
    tapes = np.vstack([o["line"] for o in of(objs, "tape")])
    d = np.hypot(*(people[:, None] - tapes).transpose(2, 0, 1)).min(1)
    assert d.max() < 8
    again = rules(max_spectators=120, seed=3)[1]
    assert json.dumps([o["xy"] for o in of(again, "spectator")]) == json.dumps([tuple(p) for p in people.tolist()])
    other = np.array([o["xy"] for o in of(rules(max_spectators=120, seed=4)[1], "spectator")])
    assert other.shape != people.shape or not np.allclose(other, people)
    assert not of(rules(max_spectators=0)[1], "spectator")


def test_nobody_and_nothing_stands_in_a_building():
    """#275: buildings beside the road, turned every way: no spectator within a metre of their walls, no vehicle or
    sign in one; the spectators still find places between them."""
    rng = np.random.default_rng(7)
    n = 160
    at = np.arange(n) * 30.0 + 120
    side = np.where(np.arange(n) % 2, 1.0, -1.0)
    off = HALF + rng.uniform(5, 25, n)
    houses = np.column_stack([at, side * off, rng.uniform(6, 16, n), rng.uniform(5, 10, n), rng.uniform(0, np.pi, n)])
    # side roads to the north and south with a house on the corner of each mouth, where its tape and barriers go
    sides = [(np.array([[x, k * HALF], [x, k * 60.0]]), 2.0) for x, k in ((1015.0, 1), (2015.0, -1), (3015.0, 1))]
    corners = [(x + 3.5, k * (HALF + 4.0), 5.0, 6.0, 0.0) for x, k in ((1015.0, 1), (2015.0, -1), (3015.0, 1))]
    houses = np.vstack([houses, corners])
    w = Where(100.0, 4700.0, 4900.0, 0.0, 5000.0, side_roads=sides, buildings=houses)
    t, objs, _ = rules(w, max_spectators=300, seed=2)

    def inside(xy, margin):
        d = np.asarray(xy, float)[:, None] - houses[:, :2]
        c, s = np.cos(houses[:, 4]), np.sin(houses[:, 4])
        u, v = d[..., 0] * c + d[..., 1] * s, -d[..., 0] * s + d[..., 1] * c
        return ((np.abs(u) <= houses[:, 2] / 2 + margin) & (np.abs(v) <= houses[:, 3] / 2 + margin)).any(1)

    people = np.array([o["xy"] for o in of(objs, "spectator")])
    assert len(people) > 40 and not inside(people, 0.99).any()
    things = [o["xy"] for o in objs if o["kind"] not in ("spectator", "tape")]
    assert not inside(things, 0.0).any()
    tapes = of(objs, "tape")
    assert len(tapes) > 3
    for o in tapes:  # its poles: each point, and every 4 m between them
        line = np.asarray(o["line"], float)
        seg = np.hypot(*np.diff(line, axis=0).T)
        poles = np.vstack([np.linspace(a, b, int(np.ceil(d / 0.5)) + 1) for a, b, d in zip(line, line[1:], seg)])
        assert not inside(poles, 0.29).any()
    bare = Where(100.0, 4700.0, 4900.0, 0.0, 5000.0)
    alone = np.array([o["xy"] for o in of(rules(bare, max_spectators=300, seed=2)[1], "spectator")])
    assert inside(alone, 0.99).any()  # without the check some would be in one


def test_objects_the_builder_reads():
    t = road(400.0)
    objs = [
        {"kind": "bale_left", "xy": (100.0, 0.0), "heading": 270.0},
        {"kind": "bale_right", "xy": (110.0, -2.0), "heading": 270.0},
        {"kind": "cone", "xy": (120.0, 1.0), "heading": 0.0},
        {"kind": "ambulance", "xy": (130.0, -12.0), "heading": 90.0},
        {"kind": "spectator", "xy": (140.0, 12.0), "heading": 180.0},
        {"kind": "tape", "line": np.array([[150.0, -5.0], [160.0, -5.0]])},
    ]
    block, meshes = ro.build(objs, t, (50.0, 10.0), "spain")
    tpl, inst = block["templates"], {i["id"]: i for i in block["instances"]}
    assert set(tpl) == set(meshes) and {i["template"] for i in inst.values()} == set(tpl)
    assert all(v["on_road"] for v in tpl.values())
    # solid: the bales and the vehicle; decor: the cone, the person, the tape and its poles
    solid = {k for k, v in tpl.items() if any(b["shapes"] for b in v["bodies"])}
    assert solid == {"acrmg_rally_bale_left", "acrmg_rally_bale_right", "acrmg_rally_ambulance_spain"}
    assert all(v.get("decor") for k, v in tpl.items() if k not in solid)
    # x east, y up, z south of the origin
    bale = next(i for i in inst.values() if i["template"] == "acrmg_rally_bale_left")
    assert bale["transform"]["position"] == [50.0, 100.0, 10.0]
    assert tpl["acrmg_rally_bale_right"]["acr_render"]["transform"]["rotation"] == [0.0, 0.0, 1.0, 0.0]
    assert tpl["acrmg_rally_ambulance_spain"]["acr_render"]["materials"][2].endswith("MI_VanAmbulanceSpain")
    person = next(v for k, v in tpl.items() if "person" in k)
    assert len(person["acr_render"]["materials"]) == 4 and person["acr_render"]["materials"][3] is None
    strip = next(v["acr_strip"] for v in tpl.values() if "acr_strip" in v)
    line = np.array(strip["line"])
    assert strip["texture"] == ro.TAPE_TEXTURE[None] and np.ptp(line[:, 0]) == pytest.approx(10)
    poles = [i for i in inst.values() if i["template"] in ("acrmg_rally_stake", "acrmg_rally_pole")]
    assert len(poles) == 4  # 10 m, one at most every 4 m
    assert line[:, 1].max() == pytest.approx(ro.TAPE_TOP) and line[:, 1].min() < ro.TAPE_TOP  # it hangs a little
    # the game's own tape, tied from pole to pole: the car breaks it and knocks them over
    key, tape = next((k, v["acr_tape"]) for k, v in tpl.items() if "acr_tape" in v)
    at = np.array(inst["rally_" + key.removeprefix(ro.PREFIX)]["transform"]["position"])
    assert tape["poles"] == [i["id"] for i in poles] and all(tpl[i["template"]]["knock_over"] for i in poles)
    feet = np.array([i["transform"]["position"] for i in poles])
    assert np.allclose(at + tape["ties"] - feet, [0, ro.TAPE_TOP - ro.TAPE_H / 2, 0], atol=2e-3)
    assert ro.build([], t, (0, 0)) == (None, {})


def test_course_marking_as_the_game_has_it():
    def one(kind, xy=(50.0, -12.0), **more):
        return {"kind": kind, "xy": xy, "heading": 270.0, **more}

    objs = [
        *(one("junction_arrow", model=w) for w in ("left", "right", "straight")),
        one("distance_sign", model="100", color="yellow"),
        one("distance_sign", (60.0, 0.0), model="100"),  # on the road
        one("jump_measure", model="60"),
        one("corner_cut"),
    ]
    block, meshes = ro.build(objs, road(400.0), (0.0, 0.0))
    tpl = block["templates"]
    assert set(tpl) == set(meshes) and all(t["knock_over"] and t["decor"] for t in tpl.values())
    mesh = {k.removeprefix(ro.PREFIX): t["acr_render"]["mesh"].split("SM_")[-1] for k, t in tpl.items()}
    assert mesh["distance_sign_100_yellow"] == "DistanceSign100" and mesh["jump_measure_60_white"] == "JumpMeasure26"
    assert mesh["distance_sign_100_white_foot"] == "DistanceSign100B"
    assert sum(i["template"] == "acrmg_rally_arrow_pole" for i in block["instances"]) == 3
    # the arrow's tip, at the mesh's -x, turned: seen from its front (+z) to the left (-x), the right, up
    for way, tip in (("left", [-1, 0]), ("right", [1, 0]), ("straight", [0, 1])):
        _, _, z, w = tpl[f"acrmg_rally_junction_arrow_{way}_orange"]["acr_render"]["transform"]["rotation"]
        assert [-(1 - 2 * z * z), -2 * z * w] == pytest.approx(tip, abs=1e-6)


def test_a_group_of_spectators_keeps_its_number():
    at = {"at": [1.0, 41.0], "heading": 10.0}
    tape = {"kind": "tape", "line": [[1.0, 41.0], [1.0001, 41.0]]}
    objs = [{"kind": "spectator", **at, "group": 2}, {**tape, "color": "red", "group": 2}, {"kind": "spectator", **at}]
    text = rally.set_text("", {"objects": objs})
    assert text.count("group = 2") == 2
    assert [o.group for o in rally.read(text).objects] == [2, 2, None]
    assert [o.get("group") for o in rally_view.clean(objs)] == [2, 2, None]
    with pytest.raises(StageError, match="cone in a group"):
        rally.set_text("", {"objects": [{"kind": "cone", **at, "group": 1}]})


def test_the_rules_put_spectators_in_groups():
    """Each group's people and the tape in front of them have one number, none another's."""
    t, objs, _ = rules(max_spectators=120, seed=3)
    people, tapes = of(objs, "spectator"), [o for o in of(objs, "tape") if "group" in o]
    groups = {o["group"] for o in people}
    assert groups == set(range(1, len(groups) + 1)) and len(groups) > 8
    assert len(tapes) == len({o["group"] for o in tapes}) and {o["group"] for o in tapes} <= groups
    for o in tapes:
        own = np.array([p["xy"] for p in people if p["group"] == o["group"]])
        near = np.hypot(*(own[:, None] - np.asarray(o["line"])[:, :2]).transpose(2, 0, 1)).min(axis=1)
        assert 2 <= len(own) <= 15 and near.max() < 8
        assert np.ptp(own[:, 0]) < 15


def test_the_tape_placed_again_keeps_the_groups(monkeypatch):
    def person(lon, **g):
        return {"kind": "spectator", "at": [lon, 41.0], "heading": 0.0, **g}

    def tape(lon, **g):
        return {"kind": "tape", "line": [[lon, 41.0], [lon + 1e-5, 41.0]], **g}

    new = [
        person(1.1, group=1),
        tape(1.1, group=1),
        tape(1.2, group=2),
        tape(1.3, group=3),
        tape(1.4, group=4),
        tape(1.9),
    ]
    monkeypatch.setattr(rally_view, "generate", lambda stage, course=False: (new, []))
    monkeypatch.setattr(rally_view, "unfound", lambda stage: False)
    # 1.1: a group with its tape; 1.2: one without; 1.3: people in no group; 1.4: nobody
    mine = [person(1.1, group=7), tape(1.1, group=7), person(1.2, group=8), person(1.3), tape(1.8)]
    stage = SimpleNamespace(config=SimpleNamespace(rally=RallyConfig(objects=mine)))
    got = [x for x in rally_view.replaced(stage, ["tape"])[0] if x["kind"] == "tape"]
    assert sorted((x["line"][0][0], x.get("group")) for x in got) == [(1.1, 7), (1.2, 8), (1.3, None), (1.9, None)]
    got = rally_view.replaced(stage, ["spectator"])[0]  # all the groups there were go
    assert [x["group"] for x in got if "group" in x] == [1, 1]


def test_parked_vehicles_keep_their_model_and_color():
    at = {"at": [1.5, 41.0], "heading": 10.0}
    objs = [{"kind": "parked_car", **at, "model": "suv", "color": "yellow"}, {"kind": "recovery_tractor", **at}]
    text = rally.set_text("", {"objects": objs})
    assert 'model = "suv", color = "yellow"' in text
    assert [(o.model, o.color) for o in rally.read(text).objects] == [("suv", "yellow"), (None, None)]
    # every model in every colour: its body painted, and solid
    vehicles = {k: rally.MODELS[k] for k in GROUPS["parked"]}
    every = [
        {"kind": k, "model": m, "color": c, "xy": (20.0 + 8 * i, -12.0), "heading": 90.0}
        for i, (k, m, c) in enumerate((k, m, c) for k, v in vehicles.items() for m, cs in v.items() for c in cs)
    ]
    block, meshes = ro.build(every, road(400.0), (0.0, 0.0))
    tpl = block["templates"]
    assert len(tpl) == len(every) and set(tpl) == set(meshes)
    for o in every:
        t = tpl[f"acrmg_rally_{o['kind']}_{o['model']}_{o['color']}"]
        assert "Main" in "".join(m or "" for m in t["acr_render"]["materials"]) and t["bodies"][0]["shapes"]
    assert block["rally"] == {k: sum(o["kind"] == k for o in every) for k in vehicles}
    # without: the first model in its first colour
    block, _ = ro.build([{"kind": "parked_car", "xy": (50.0, -12.0), "heading": 0.0}], road(400.0), (0.0, 0.0))
    assert set(block["templates"]) == {"acrmg_rally_parked_car_hatchback_white"}


def test_crowd_barriers_stand_end_to_end_along_their_line():
    line = [[100.0, 0.0], [100.1, 0.0], [105.0, 0.0], [105.0, 4.0]]  # across the road too; a point too near is dropped
    block, meshes = ro.build(
        [{"kind": "crowd_barrier", "line": np.array(line)}], road(400.0), (0.0, 0.0),
        stand=lambda xy: 50 + 0.1 * np.asarray(xy)[:, 0],
    )  # fmt: skip
    tpl = block["templates"]["acrmg_rally_crowd_barrier"]
    assert set(block["templates"]) == set(meshes) and block["rally"] == {"crowd_barrier": 1}
    assert tpl["on_road"] and "decor" not in tpl and any(b["shapes"] for b in tpl["bodies"])  # solid
    assert tpl["acr_render"]["mesh"].endswith("SM_CrowdBarrier")
    ends = []
    for i in block["instances"]:
        at, (x, y, z, w), scale = (i["transform"][k] for k in ("position", "rotation", "scale"))
        along = np.array([1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)])
        ends.append((np.array(at), np.array(at) + along * ro.BARRIER.seg * (scale or [1.0])[0]))
    assert len(ends) == 4  # 5 m: two of 2.5 m; 4 m: two
    assert np.allclose(ends[0][0], [100, 60, 0]) and np.allclose(
        ends[-1][1], [105, 60.47, -4], atol=0.01
    )  # the lower foot's
    assert all(np.allclose(a[1], b[0], atol=0.01) for a, b in zip(ends, ends[1:]))  # each where the last one ends
    short = [{"kind": "crowd_barrier", "line": np.array([[1.0, 0.0], [1.1, 0.0]])}]
    assert ro.build(short, road(400.0), (0.0, 0.0)) == (None, {})


def test_everything_stands_on_the_ground_as_built():
    """The heights are the collision mesh's: in a ditch the terrain model does not have, on the road over another one."""
    from acr_map_generator.export.mesh_ground import MeshGround

    def sheet(x0, x1, z0, z1, y0, y1):  # two triangles, y0 at z0 to y1 at z1
        return [[x0, y0, z0], [x1, y0, z0], [x1, y1, z1], [x0, y1, z1]]

    pos = np.array(
        sheet(0, 400, -3, 3, 100, 100) + sheet(0, 400, 3, 9, 100, 98.8) + sheet(0, 400, -3, 9, 60, 60), float
    )
    prims = {
        "road": np.array([[0, 1, 2], [0, 2, 3]]),
        "bank": np.array([[4, 5, 6], [4, 6, 7], [8, 9, 10], [8, 10, 11]]),
    }
    mesh = MeshGround(pos, prims, (1000.0, 500.0))  # z south of north 500, x east of 1000
    z = mesh.height([[1100, 500], [1100, 494], [1100, 494], [1100, 600]], [101, 101, 62, 100])
    assert np.allclose(z, [100, 99.4, 60, np.nan], equal_nan=True)

    t = road(400.0)
    objs = [
        {"kind": k, "xy": (100.0, -6.0), "heading": 0.0} for k in ("radio_point", "no_public", "hay_bale", "spectator")
    ]
    objs += [{"kind": "tape", "line": np.array([[150.0, -6.0], [160.0, -6.0]])}]
    stand = lambda xy: MeshGround(pos, prims, (0.0, 0.0)).height(xy, 100.0)  # noqa: E731
    block, _ = ro.build(objs, t, (0.0, 0.0), stand=stand)
    assert {i["transform"]["position"][1] for i in block["instances"]} == {99.4}
    rot = {i["template"].removeprefix(ro.PREFIX): i["transform"]["rotation"] for i in block["instances"]}
    # what has a flat foot lies on the slope (1 in 5), what is driven into the ground stands upright
    tilt = {
        k: 2 * np.degrees(np.arcsin(np.hypot(rot[k][0], rot[k][2]))) for k in ("radio_point", "hay_bale", "no_public")
    }
    assert tilt == pytest.approx({"radio_point": 11.31, "hay_bale": 11.31, "no_public": 0.0}, abs=0.01)


def test_spectators_wear_the_games_clothes():
    """Spectator materials receive the game's clothing and skin custom data."""
    objs = [{"kind": "spectator", "xy": (20.0 + i, -12.0), "heading": 0.0} for i in range(300)]
    objs += [{"kind": "hay_bale", "xy": (10.0, -12.0), "heading": 0.0}]
    build = lambda seed: ro.build(objs, road(400.0), (0.0, 0.0), seed=seed)[0]["instances"]  # noqa: E731
    *people, bale = build(1)
    assert "custom_data" not in bale
    worn = [p["custom_data"] for p in people]
    assert {(shirt >> 8, trousers >> 8) for _, shirt, trousers in worn} == set(ro.CLOTHES)
    assert {shirt & 0xFF for _, shirt, _ in worn} == {0, 1, 2, 3}
    assert all(frame == 0 and trousers & 0xFF == 0 for frame, _, trousers in worn)
    assert ro._dress(5, 2) == [0, 0x6E090502, 0x0F1A2600]
    assert build(1)[:-1] == people and [p["custom_data"] for p in build(2)[:-1]] != worn
    values = np.array([v for row in worn for v in row[1:]], np.uint32).view(np.float32)
    assert np.isfinite(values).all()
    assert (np.abs(values) >= np.finfo(np.float32).tiny).all()


def test_the_living_crowd_is_the_installs_and_goes_by_the_season(example_location, monkeypatch):
    from acr_map_generator import pipeline, weather
    from acr_map_generator.core import stage as stage_mod
    from acr_map_generator.install import stage_spec

    stages = example_location()
    original = (stages / "t.toml").read_text(encoding="utf-8")
    one = '\\n[[rally.objects]]\\nkind = "spectator"\\nat = [1.2, 41.2]\\n'

    def load(extra):
        (stages / "t.toml").write_text(original + extra, encoding="utf-8")
        return stage_mod.load_stage("x_t")

    assert stage_spec.crowd(load("")) is None
    params = pipeline.BY_NAME["stage_ir"].params
    active = load('\\n[rally]\\nradio_every_m = 2000.0\\n' + one)
    fingerprint = params(active)
    still = load('\\n[rally]\\nliving_crowd = false\\n' + one)
    assert stage_spec.crowd(still) is None and params(still) == fingerprint
    assert stage_spec.crowd(load('\\n[rally]\\nenabled = false\\n' + one)) is None
    st = load(one)
    monkeypatch.setattr(weather, "region", lambda location: "Greece")
    assert stage_spec.crowd(st) == "summer"
    monkeypatch.setattr(weather, "region", lambda location: "Alsace")
    assert stage_spec.crowd(st) == "autumn"
    monkeypatch.setattr(stage_mod, "on_snow", lambda st: True)
    assert stage_spec.crowd(st) == "winter"
    args = stage_spec.spec_args(Path("ir"), "X", {}, out_dir=Path("o"), crowd="winter")
    assert args[args.index("-Crowd") + 1] == "winter"
    assert "-Crowd" not in stage_spec.spec_args(Path("ir"), "X", {}, out_dir=Path("o"))


def test_spectators_say_who_they_are_in_the_living_crowd():
    objs = [{"kind": "spectator", "xy": (20.0 + i, -12.0), "heading": 0.0} for i in range(400)]
    objs += [{"kind": "hay_bale", "xy": (10.0, -12.0), "heading": 0.0}]
    *people, bale = ro.build(objs, road(500.0), (0.0, 0.0), seed=1)[0]["instances"]
    assert "crowd" not in bale
    crowd = [p["crowd"] for p in people]
    assert {c["who"] for c in crowd} == set(range(24))
    assert [ro._dress(c["clothes"], c["skin"]) for c in crowd] == [p["custom_data"] for p in people]
    held = [c.get("holds") for c in crowd]
    assert {h for h in held if h} <= {h for h, _ in ro.HOLDS}
    assert 0.17 < held.count("phone") / 400 < 0.31
    assert 0.58 < held.count(None) / 400 < 0.77


def test_an_ambulance_has_the_countrys_livery_or_the_one_chosen():
    assert (rally.livery_of("FR"), rally.livery_of("MC"), rally.livery_of("KR")) == ("france", "monte_carlo", "spain")
    assert set(rally.LIVERY.values()) == set(rally.MODELS["ambulance"])
    one = {"kind": "ambulance", "xy": (100.0, -12.0), "heading": 90.0, "color": None}
    block, _ = ro.build([{**one, "model": None}, {**one, "model": "monte_carlo"}], road(400.0), (0.0, 0.0), "japan")
    tpl = {k.removeprefix(ro.PREFIX): v["acr_render"]["materials"] for k, v in block["templates"].items()}
    assert sorted(tpl) == [f"ambulance_{c}{x}" for c in ("japan", "monte_carlo") for x in ("", "_lights")]
    assert tpl["ambulance_monte_carlo"][2].endswith("MI_VanAmbulanceMonteCarlo")
    assert [m.rsplit("/")[-1] for m in tpl["ambulance_japan_lights"]] == [
        "MI_AmbulanceAccessoriesGlassJapan",
        "MI_VanAmbulanceAccessoriesJapan",
    ]
    assert len(block["instances"]) == 4


def test_the_car_knocks_over_what_the_game_has_loose():
    loose = {k for k, p in ro.PIECES.items() if p.loose}
    assert loose == {
        *(k for k in GROUPS["signs"] if k != "canopy_tent"),
        *GROUPS["points"],
        "no_public",
        "chevron_left",
        "chevron_right",
        "cone",
        "plastic_barrier",
        "corner_cut",
        *(k for k in ro.PIECES if k.startswith(("junction_arrow_", "distance_sign_", "jump_measure_"))),
    }
    assert not any(ro.PIECES[k].solid for k in loose) and all(p.loose for p in ro.POLES.values())
    tpl = ro.templates({"start", "hay_bale"}, ())
    assert tpl["acrmg_rally_start"]["knock_over"] is True and "knock_over" not in tpl["acrmg_rally_hay_bale"]


def test_the_heading_is_where_a_sign_is_read_from_and_a_car_points():
    """The instance's rotation turns the template's front (a sign's z, a vehicle's x) to the heading."""
    t = road(400.0)
    for kind, front in (("start", [0, 0, 1]), ("intervention_car", [1, 0, 0])):
        for heading in (0.0, 90.0, 215.0):
            block, _ = ro.build([{"kind": kind, "xy": (100.0, -20.0), "heading": heading}], t, (0, 0))
            x, y, z, w = block["instances"][0]["transform"]["rotation"]
            q, v = np.array([x, y, z]), np.array(front, float)
            v = v + 2 * np.cross(q, np.cross(q, v) + w * v)
            turn = np.degrees(np.arctan2(v[0], -v[2])) - heading
            assert (turn + 180) % 360 - 180 == pytest.approx(0, abs=0.01)


def test_the_tape_texture_is_written(tmp_path):
    n = ro.write_tape(tmp_path)
    files = [tmp_path / f for f in ro.TAPE_TEXTURE.values()]
    assert all(f.read_bytes()[:4] == b"DDS " for f in files) and n == sum(f.stat().st_size for f in files)


def test_a_tape_keeps_its_color_from_the_file_to_the_games_material():
    line = [[1.5, 41.0], [1.6, 41.0]]
    objs = [{"kind": "tape", "line": line}, {"kind": "tape", "line": line, "color": "red"},
            {"kind": "tape", "line": line, "color": "green"}]  # fmt: skip
    text = rally.set_text("", {"objects": objs})
    assert [o.color for o in rally.read(text).objects] == [None, "red", "green"] and text.count("color = ") == 2
    built = [{**o, "line": np.array([[150.0, -5.0 - k], [160.0, -5.0 - k]])} for k, o in enumerate(objs)]
    block, meshes = ro.build(built, road(400.0), (0.0, 0.0))
    for k, c in enumerate((None, "red", "green")):
        tpl = block["templates"][f"acrmg_rally_tape_{k}"]
        assert tpl["acr_tape"]["material"] == ro.TAPE_GAME[c] and tpl["acr_strip"]["texture"] == ro.TAPE_TEXTURE[c]
    assert [meshes[f"acrmg_rally_tape_{k}"][-1] for k in range(3)] == [
        "rally_tape",
        "rally_tape_red",
        "rally_tape_green",
    ]


def test_placing_some_kinds_again_keeps_the_others(monkeypatch):
    def o(kind, lon):
        return {"kind": kind, "at": [lon, 41.0], "heading": 0.0}

    def tape(lon):
        return {"kind": "tape", "line": [[lon, 41.0], [lon + 1e-5, 41.0]]}

    new = [o("start", 1.5), o("spectator", 1.6), tape(1.6), tape(1.7)]
    monkeypatch.setattr(
        rally_view, "generate", lambda stage, course=False: (new + [o("distance_sign", 1.8)] * course, [])
    )
    mine = [o("bale_left", 1.1), o("spectator", 1.2), tape(1.2), tape(1.3), o("start", 1.4)]
    stage = SimpleNamespace(config=SimpleNamespace(rally=RallyConfig(objects=mine)))
    monkeypatch.setattr(rally_view, "unfound", lambda stage: False)
    got, _ = rally_view.replaced(stage, ["spectator"])  # with the tape in front of them, and no other
    places = sorted((x["kind"], round(x["at"][0] if "at" in x else x["line"][0][0], 1)) for x in got)
    assert places == [("bale_left", 1.1), ("spectator", 1.6), ("start", 1.4), ("tape", 1.3), ("tape", 1.6)]
    stage.config.rally = RallyConfig(objects=[o("spectator", 1.2), tape(1.2), o("no_public", 1.2)])
    got = [x["kind"] for x in rally_view.replaced(stage, ["spectator"])[0]]
    assert got == ["tape", "no_public", "spectator", "tape"]  # a tape with a sign closes a road: it stays
    mine = {"kind": "corner_cut", "at": [1.7, 41.0], "heading": 0.0}  # no rule: the group placed again keeps it
    stage.config.rally = RallyConfig(objects=[mine])
    assert [x["kind"] for x in rally_view.replaced(stage, GROUPS["course"])[0]] == ["corner_cut", "distance_sign"]
    security = {"kind": "service_car", "at": [1.7, 41.0], "heading": 0.0}  # nor the security car with the vehicles
    stage.config.rally = RallyConfig(objects=[security, o("ambulance", 1.75)])
    assert [x["kind"] for x in rally_view.replaced(stage, GROUPS["vehicles"])[0]] == ["service_car"]
    # the canopy tents come with the start and STOP signs: placed again by rules, the old ones (by hand too) go
    old = {"kind": "canopy_tent", "at": [1.9, 41.0], "heading": 0.0}
    tent = {"kind": "canopy_tent", "at": [1.95, 41.0], "heading": 0.0}
    monkeypatch.setattr(
        rally_view, "generate", lambda stage, course=False: (new + [o("distance_sign", 1.8)] * course + [tent], [])
    )
    stage.config.rally = RallyConfig(objects=[old])
    assert [x["at"][0] for x in rally_view.replaced(stage, GROUPS["signs"])[0] if x["kind"] == "canopy_tent"] == [1.95]
    stage.config.rally = RallyConfig()
    assert rally_view.replaced(stage, ["start"])[0] == new[:1]  # nothing placed yet: what was asked for only
    assert [x["kind"] for x in rally_view.replaced(stage, GROUPS["course"])[0]] == ["distance_sign"]
    assert len(rally_view.replaced(stage, ["spectator"])[0]) == 2  # with the tape in front of them
    with pytest.raises(ValueError):
        rally_view.replaced(stage, ["tank"])
    monkeypatch.setattr(rally_view, "unfound", lambda stage: True)  # they could end up in a wood or a house
    with pytest.raises(ValueError, match="Fetch"):
        rally_view.replaced(stage, ["spectator"])


def test_nothing_is_placed_until_asked_for(example_location, monkeypatch):
    """Without objects the stage has no rally items, shown or built, and the rules are not run."""
    from acr_map_generator.core import stage as stage_mod

    example_location()
    stage = stage_mod.load_stage("x_t")
    monkeypatch.setattr(rally_view, "generate", lambda *a, **k: pytest.fail("the rules ran"))
    assert stage.config.rally.enabled and stage.config.rally.objects is None
    v = rally_view.view(stage)
    assert (v["placed"], v["objects"]) == (False, [])
    assert ro.placed(stage, stage.config.rally.objects) == []


def test_the_rules_wait_for_the_trees_and_buildings(example_location, monkeypatch):
    from acr_map_generator import pipeline
    from acr_map_generator.core import stage as stage_mod

    example_location()
    stage = stage_mod.load_stage("x_t")
    monkeypatch.setattr(pipeline, "_provider", lambda st, kind: "x")
    assert not rally_view.unfound(stage)  # none wanted: nothing to wait for
    stage.config.scenery.enabled = True
    assert rally_view.unfound(stage)
    for f in pipeline.BY_NAME["scenery"].outputs(stage):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("{}", encoding="utf-8")
    assert not rally_view.unfound(stage)


def test_the_nearest_stretch_is_the_exact_one_beside_the_road():
    """roadside.along (by the nearest sample) against placement.project (every stretch of the line)."""
    from acr_map_generator.core.curve import arc_length
    from acr_map_generator.core.placement import project
    from acr_map_generator.export.roadside import along

    a = np.linspace(0, 3 * np.pi, 600)
    cl = np.column_stack([a * 60, 80 * np.sin(a)])
    s = arc_length(cl)
    rng = np.random.default_rng(3)
    xy = cl[rng.integers(0, len(cl), 400)] + rng.uniform(-25, 25, (400, 2))
    m, lat, d = along(cl, s, xy)
    want_m, want_d = project(xy, cl, s)
    assert np.allclose(d, want_d) and np.allclose(m, want_m)
    assert np.allclose(np.abs(lat), d)
    assert along(cl, s, [[60.0 * a[300], 500.0]])[1][0] > 0  # north of a line going east: left


def test_the_marshals_are_kept_and_go_with_the_rally_day():
    text = 'name = "x"\n'
    new = rally.set_text(text, {"marshals": True})
    assert tomllib.loads(new)["rally"] == {"marshals": True}
    assert rally.marshals_on(rally.read(new))
    assert not rally.marshals_on(rally.read(rally.set_text(new, {"enabled": False})))  # no rally day: none
    assert "rally" not in tomllib.loads(rally.set_text(new, {"marshals": None}))
    assert not rally.marshals_on(rally.read(text))  # off by default


def test_the_marshals_are_the_installs_not_the_builds(example_location):
    """[rally] marshals goes to the builder at the install: ticking it leaves the Stage IR as it is (no build), and the
    spec asks for them."""
    from acr_map_generator import pipeline
    from acr_map_generator.core import stage as stage_mod
    from acr_map_generator.install import stage_spec

    stages = example_location()
    step = pipeline.BY_NAME["stage_ir"]
    before = step.params(stage_mod.load_stage("x_t"))
    assert not stage_spec.marshals(stage_mod.load_stage("x_t"))
    text = (stages / "t.toml").read_text(encoding="utf-8")
    (stages / "t.toml").write_text(text + "\n[rally]\nmarshals = true\n", encoding="utf-8")
    assert step.params(stage_mod.load_stage("x_t")) == before
    assert stage_spec.marshals(stage_mod.load_stage("x_t"))
    assert "-Marshals" in stage_spec.spec_args(Path("ir"), "X", {}, out_dir=Path("o"), marshals=True)
    assert "-Marshals" not in stage_spec.spec_args(Path("ir"), "X", {}, out_dir=Path("o"))


def test_the_canopy_tent_stops_the_car_at_its_legs_only():
    """#448: the game's canopy tent (BC_CanopyTent) is fixed, its legs metal poles: a thin cylinder at each corner, 2.33 m
    high in the game's 3 m tent, drawn 1.3 times as big; nothing under its roof."""
    assert "canopy_tent" in GROUPS["signs"]  # it comes with the start and the STOP
    tpl = ro.templates({"canopy_tent"}, ())["acrmg_rally_canopy_tent"]
    legs = tpl["bodies"][0]["shapes"]
    assert len(legs) == 4 and len({c["id"] for c in legs}) == 4
    assert all(
        c["kind"] == "cylinder" and c["dimensions"]["height"] == pytest.approx(2.33 * 1.3, abs=0.01) for c in legs
    )
    assert tpl["acr_render"]["transform"]["scale"] == [1.3, 1.3, 1.3]
    assert all(c["acr_wall"] == "PM_WallMetalPole" for c in legs) and "knock_over" not in tpl
    corners = sorted((c["transform"]["position"][0], c["transform"]["position"][2]) for c in legs)
    assert corners == [(-1.996, -1.996), (-1.996, 1.996), (1.996, -1.996), (1.996, 1.996)]


def test_a_canopy_tent_stands_over_the_stop_desk_and_none_at_the_start():
    """The builder stands the game's desk on the right edge just after the STOP: the tent over it, its legs on the
    road's side at the edge, square with the road; spectators keep out of it."""
    t, objs, notes = rules(max_spectators=0)
    tents = of(objs, "canopy_tent")
    m, lat, off = t.locate([o["xy"] for o in tents])
    assert len(tents) == 1 and not notes
    assert m[0] == pytest.approx(4901.6, abs=0.5)  # the STOP at 4900; the game has its own start
    assert lat[0] < 0 and off[0] == pytest.approx(2.0, abs=0.1)  # right of the way of travel, its legs at the edge
    assert tents[0]["heading"] == pytest.approx(float(t.heading(m[0])), abs=1.0)
    _, crowd, _ = rules(max_spectators=400)
    people = np.array([o["xy"] for o in of(crowd, "spectator")])
    assert np.hypot(*(people - of(crowd, "canopy_tent")[0]["xy"]).T).min() > 3.0
    # clear of the vehicles placed after them
    cars = [o["xy"] for o in of(objs, "ambulance", "intervention_car")]
    assert all(np.hypot(*(np.subtract(c, o["xy"]))) > 5 for c in cars for o in tents)


def test_the_bales_lie_or_stand_wrapped_or_of_straw():
    """#448: hay_bale is Wales' wrapped (silage) bale, drawn dark; straw_bale the straw-coloured round bale of Alsace.
    Each lying or standing (_standing), by hand in the chicane group, solid hay on the ground's slope; standing ones a
    cylinder collider."""
    pieces = {k: ro.PIECES[k] for k in ("hay_bale", "hay_bale_standing", "straw_bale", "straw_bale_standing")}
    assert pieces["straw_bale"].mesh.endswith("RoundHayBaleRlCay/SM_RoundHayBaleRlCay")
    assert pieces["straw_bale_standing"].mesh.endswith("RoundHayBaleRlCay/SM_RoundHayBaleClosedRlCay")
    assert pieces["hay_bale"].mesh == pieces["hay_bale_standing"].mesh == ro.WRAPPED
    for k, p in pieces.items():
        assert p.solid == ("sHaybail", ro.HAY) and p.tilt and not p.loose and p.round == k.endswith("_standing")
        assert p.look == ("rally_wrapped" if k.startswith("hay") else "rally_hay")
    assert set(pieces) <= set(GROUPS["chicane"])
    tpl = ro.templates(set(pieces), ())
    assert not any("knock_over" in tpl[f"acrmg_rally_{k}"] for k in pieces)


def test_the_wrapped_bale_stood_up_is_on_the_ground_over_its_place():
    """The game has the wrapped bale only lying (its length along z): turned 90 degrees about x, it stands on the ground,
    its middle over the place, within its collider."""
    from scipy.spatial.transform import Rotation

    lo, hi = np.array([-0.76, -0.01, -0.98]), np.array([0.75, 1.5, 0.83])  # the mesh's bounds (meshdump, m)
    at, rot, k = ro.PIECES["hay_bale_standing"].place
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    got = Rotation.from_quat(rot).apply(corners * k) + at
    x0, x1, y0, y1, z0, z1 = ro.PIECES["hay_bale_standing"].size
    assert got[:, 1].min() == pytest.approx(0.0, abs=0.02) and got[:, 1].max() == pytest.approx(y1, abs=0.02)
    assert abs(got[:, 0].mean()) < 0.02 and abs(got[:, 2].mean()) < 0.05
    assert got[:, 0].min() >= x0 - 0.02 and got[:, 2].max() <= z1 + 0.02 and got[:, 2].min() >= z0 - 0.02


# --- each drive's own (a stage with variants, #512) ---


def test_one_drive_gets_only_the_kinds_asked_for_clear_of_what_every_drive_shares():
    from acr_map_generator.core.rally import DRIVE_KINDS
    from acr_map_generator.export.rally import SIGN_GAP, drive_place

    t = road()
    w = Where(100.0, 4700.0, 4900.0, 0.0, 5000.0)
    cfg = RallyConfig(max_spectators=0)
    objs, _ = drive_place(t, w, cfg, DRIVE_KINDS)
    kinds = {o["kind"] for o in objs}
    assert {"start", "stop", "canopy_tent", "radio_point", "medical_point", "ambulance", "intervention_car"} <= kinds
    assert kinds <= set(DRIVE_KINDS) and not kinds & set(GROUPS["course"])  # the course marking only when asked for
    signs, _ = drive_place(t, w, cfg, GROUPS["signs"])
    assert {o["kind"] for o in signs} == set(GROUPS["signs"])
    # where the start, the ambulance and the intervention car would stand: taken by what every drive has
    there = [o["xy"] for o in objs if o["kind"] in ("start", "ambulance", "intervention_car")]
    again, _ = drive_place(t, w, cfg, DRIVE_KINDS, taken=there)
    for o in again:
        gap = np.min(np.hypot(*(np.asarray(there) - o["xy"]).T))
        assert gap > (SIGN_GAP if o["kind"] in ("start", "radio_point") else 1.0), o["kind"]
    assert {"start", "ambulance"} <= {o["kind"] for o in again}  # moved, not left out


def test_one_drive_has_its_course_marking_at_the_junctions_it_passes():
    from acr_map_generator.export.rally import drive_place

    t = bent(90)
    x, y = t.point(610.0, "left", 0.0)[0]
    w = Where(50.0, 1300.0, None, 0.0, t.s[-1], [(np.array([[x, y], [x + 100, y]]), 2.5)])
    got, _ = drive_place(t, w, RallyConfig(max_spectators=0), GROUPS["course"], course=True)
    arrows = [(o["model"], o["color"]) for o in got if o["kind"] == "junction_arrow"]
    assert arrows == [("right", "orange"), ("right", "yellow")]
    assert {o["kind"] for o in got} <= set(GROUPS["course"])  # not the tape, barriers or signs closing the road


def test_placing_a_variants_own_kinds_keeps_its_others(monkeypatch):
    from acr_map_generator.core.stage import StageVariant

    def o(kind, lon):
        return {"kind": kind, "at": [lon, 41.0], "heading": 0.0}

    asked = []

    def rules(stage, name, kinds, course=False):
        asked.append((name, set(kinds), course))
        return [o(k, 1.5) for k in sorted(kinds)], [f"{name}: a note"]

    monkeypatch.setattr(rally_view, "generate_drive", rules)
    monkeypatch.setattr(rally_view, "generate", lambda *a, **k: pytest.fail("the full stage's rules ran"))
    monkeypatch.setattr(rally_view, "unfound", lambda stage: False)
    mine = [o("start", 1.1), o("corner_cut", 1.2), o("ambulance", 1.3)]
    v = StageVariant(name="short", reverse=True, rally=mine)
    stage = SimpleNamespace(config=SimpleNamespace(rally=RallyConfig(objects=[o("bale_left", 1.0)]), variants=[v]))
    got, notes = rally_view.replaced(stage, GROUPS["course"], "short")
    assert [x["kind"] for x in got] == ["start", "corner_cut", "ambulance", "distance_sign", "junction_arrow"]
    assert asked[-1] == ("short", {"distance_sign", "junction_arrow"}, True) and notes == ["short: a note"]
    got, _ = rally_view.replaced(stage, ["start"], "short")
    assert [(x["kind"], x["at"][0]) for x in got] == [("corner_cut", 1.2), ("ambulance", 1.3), ("start", 1.5)]
    v.rally = None  # none placed yet: what was asked for only (no rule places a service car: by hand only)
    assert [x["kind"] for x in rally_view.replaced(stage, GROUPS["vehicles"], "short")[0]] == [
        "ambulance", "intervention_car",
    ]  # fmt: skip
    # its chicane: no rule, the full stage's copied (copied_drive), its own of those kinds replaced, the rest kept
    monkeypatch.setattr(rally_view, "copied_drive", lambda stage, name, kinds: ([o("bale_right", 1.9)], ["copied"]))
    v.rally = [RallyObject(**o("start", 1.1)), RallyObject(**o("cone", 1.2))]
    got, notes = rally_view.replaced(stage, GROUPS["chicane"], "short")
    assert [x["kind"] for x in got] == ["start", "bale_right"] and notes == ["copied"]
    with pytest.raises(ValueError, match="full stage chosen"):
        rally_view.replaced(stage, ["start", "spectator"], "short")
    with pytest.raises(StageError, match="no variant 'long'"):
        rally_view.replaced(stage, ["start"], "long")


def test_the_rules_place_a_variants_own_along_it_as_it_is_driven(example_location, monkeypatch):
    """export.rally_objects.generate_drive on the example stage driven from its end: the start where the full stage
    finishes, the signs facing who comes that way, clear of the shared objects."""
    from test_variants import _with_centreline

    from acr_map_generator.core import raster
    from acr_map_generator.core import stage as stage_mod
    from acr_map_generator.core.rally import DRIVE_KINDS

    folder = example_location()
    toml = folder / "t.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8") + '\n[[variants]]\nname = "reverse"\nreverse = true\n', encoding="utf-8"
    )
    _with_centreline(folder, monkeypatch)
    path = folder / "centreline.geojson"
    from acr_map_generator.core import manifest

    monkeypatch.setattr(manifest, "layer_path", lambda area, kind: path if kind == "centreline" else None)
    monkeypatch.setattr(raster, "load_terrain", lambda area: SimpleNamespace(sample=lambda e, n: np.zeros(np.shape(e))))
    stage = stage_mod.load_stage("x_t")
    full, _ = ro.generate(stage)
    back, _ = ro.generate_drive(stage, "reverse", DRIVE_KINDS)
    assert {o["kind"] for o in back} <= set(DRIVE_KINDS) and {"zone_end", "finish", "ambulance"} <= {
        o["kind"] for o in back
    }

    def first(objs, kind):
        return np.array(next(o["at"] for o in objs if o["kind"] == kind))

    k = np.array([111320 * np.cos(np.radians(first(full, "start")[1])), 111320.0])
    # it starts where the full stage ends (where the full stage has no room for its finish sign: nor this its start)
    assert np.hypot(*((first(back, "zone_end") - first(full, "finish_warning")) * k)) < 150
    assert np.hypot(*((first(back, "finish") - first(full, "start")) * k)) < 40
    assert np.hypot(*((first(back, "finish_warning") - first(full, "zone_end")) * k)) < 150
    with pytest.raises(StageError, match="no variant"):
        ro.generate_drive(stage, "long", DRIVE_KINDS)
    # the chicane, which no rule places: the full stage's copied to it, turned round and left for right
    at = [float(x) for x in first(full, "start")]
    far = [at[0] + 0.05, at[1] + 0.05]  # not beside the road
    chicane = [
        RallyObject(kind="bale_left", at=at, heading=10.0),
        RallyObject(kind="chevron_right", at=at, heading=350.0),
        RallyObject(kind="cone", at=at, heading=0.0),
        RallyObject(kind="hay_bale", at=far, heading=0.0),
        RallyObject(kind="start", at=at, heading=0.0),  # not asked for
    ]
    stage.config.rally = RallyConfig(objects=chicane)
    got, notes = ro.copied_drive(stage, "reverse", GROUPS["chicane"])
    assert [(o["kind"], o["heading"]) for o in got] == [("bale_right", 190.0), ("chevron_left", 170.0), ("cone", 180.0)]
    assert notes == ["1 of the full stage's not copied: not beside this variant's road"]
    stage.config.rally = RallyConfig(objects=[])
    assert ro.copied_drive(stage, "reverse", GROUPS["chicane"]) == ([], ["the full stage has none to copy"])
