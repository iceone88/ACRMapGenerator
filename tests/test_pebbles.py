"""The loose stones on a gravel road and along an asphalt one (export/pebbles.py): as many as the game's, where it has
them, flat on the ground."""

import json

import numpy as np
import pytest

from acr_map_generator.export import pebbles as pb
from acr_map_generator.export.mesh_ground import MeshGround
from acr_map_generator.process.scenery import EdgeDistance

ORIGIN = (0.0, 0.0)
LENGTH, HALF, CHANGE, RISE, FALL = 1200.0, 2.5, 600.0, 0.1, 0.04  # the road: east, climbing, falling to the north


TURN = np.array([[np.cos(0.5), np.sin(0.5)], [-np.sin(0.5), np.cos(0.5)]])  # ... turned off the stones' grid: road
# coordinates (along, to the left) @ TURN = E, N


def _height(x, y):
    return 100 + RISE * np.asarray(x) - FALL * np.asarray(y)


def _quads(x0, x1, y0, y1, sunk=0.0):
    """A flat patch of the mesh, IR frame (x east, y up, z south)."""
    c = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float)
    e, n = (c @ TURN).T
    return np.column_stack([e, _height(*c.T) - sunk, -n]), np.array([[0, 1, 2], [0, 2, 3]])


def _mesh(*parts):
    pos, tri, n = [], [], 0
    for p in parts:
        q, t = _quads(*p)
        pos.append(q)
        tri.append(t + n)
        n += len(q)
    return np.vstack(pos), np.vstack(tri)


def _build(surfaces=("TarmacSmooth", "GravelFine"), styles=(None, None), menu="Tarmac", side_road=None, sunk=0.0, **kw):
    x = np.arange(0.0, LENGTH + 1)
    cl = np.column_stack([np.column_stack([x, 0 * x]) @ TURN, _height(x, 0)])
    hw = (np.full(len(x), HALF), np.full(len(x), HALF))
    at = [0.0, CHANGE, LENGTH]
    runs = [{"from_m": a, "to_m": b, "surface": s, "style": st} for a, b, s, st in zip(at, at[1:], surfaces, styles)]
    gravel = [(r["from_m"], r["to_m"], -HALF, HALF) for r in runs if r["surface"] in pb.GRAVEL]
    road = [(r["from_m"], r["to_m"], -HALF, HALF) for r in runs] + ([side_road] if side_road else [])
    land = [(0, LENGTH, HALF, 20), (0, LENGTH, -20, -HALF, sunk)]

    def ground(parts):
        pos, tri = _mesh(*parts)
        return MeshGround(pos, {"a": tri}, ORIGIN)

    obj, meshes = pb.build_objects(
        runs, menu, cl, hw, ORIGIN, ground(road[: len(runs)] + land), ground(gravel + ([side_road] if side_road else [])) if gravel else None,
        ground(road), **kw,
    )  # fmt: skip
    if obj is None:
        return None, None, None, meshes
    p = np.array([i["transform"]["position"] for i in obj["instances"]])
    q = np.column_stack([p[:, 0], -p[:, 2]])
    return obj, q @ TURN.T, EdgeDistance(cl, hw)(q), meshes


def test_as_many_as_the_games_by_the_distance_from_the_edge():
    for style in pb.LOOKS:
        obj, q, d, _ = _build(("GravelFine",) * 2, (style,) * 2, "Gravel")
        mesh = np.array([i["template"] for i in obj["instances"]])
        for name, patch in pb.LOOKS[style].patches.items():
            mine = mesh == pb.template_name(style, name)
            for lo, hi, n in zip(pb.IN[3:], pb.IN[4:], patch.inside[3:]):  # nearer the edge some would lie past it
                got = (mine & (-d >= lo) & (-d < hi)).sum() / (2 * (hi - lo) * LENGTH)
                assert got == pytest.approx(n, rel=0.15, abs=0.12)
            near = (mine & (d > -0.5)).sum() / LENGTH / 2
            full = sum(n * (hi - lo) for lo, hi, n in zip(pb.IN[:3], pb.IN[1:4], patch.inside))
            assert 0.4 * full < near < 1.3 * full


def _middles(obj):
    """How far to the left of the road's middle the middle of each patch's plan lies, as drawn."""
    out = []
    for i in obj["instances"]:
        t = i["transform"]
        stone = next(s for n, s in pb.STONES.items() if f"_{n.lower()}_" in i["template"])
        x, y, z, w = t["rotation"]
        v = np.array([stone.cx, 0.0, stone.cy]) * t["scale"][0]  # in the mesh's frame
        u = np.array([x, y, z])
        e, _, south = np.array(t["position"]) + v + 2 * np.cross(u, np.cross(u, v) + w * v)
        out.append((np.array([e, -south]) @ TURN.T)[1])
    return np.array(out)


def test_the_stones_end_where_the_grass_begins():
    over = np.abs(_middles(_build(("GravelFine",) * 2, ("gravel_fine", "gravel_elatia"), "Gravel")[0])) - HALF
    assert over.max() < pb.PATCH_END[1] + 0.02 and (over > -0.3).sum() > 100


def test_every_dirt_road_has_stones_that_suit_it():
    def built(style):
        return _build(("GravelFine",) * 2, (style,) * 2, "Gravel")

    def n(style):
        return built(style)[0]["instances_total"]

    fine, stony, light, wales = n("gravel_fine"), n("gravel_dirt_stony"), n("gravel_dirt"), n("gravel_hard")
    assert 0.4 * fine < stony < 0.6 * fine and 0.1 * fine < light < 0.2 * fine  # Loutraki's pale patches
    # the dark and the red one: fewer of Wales' single stones, grey on the dark soil, Alsace's warmer ones on the red
    for style, material in (
        ("gravel_dirt_dark", pb.STREWN["gravel_hard"].material),
        ("gravel_dirt_red", pb._ALSACE.material),
    ):
        obj, q, d, _ = built(style)
        assert (pb.DIRT_STONES - 0.1) * wales < obj["instances_total"] < (pb.DIRT_STONES + 0.1) * wales, style
        assert {m for t in obj["templates"].values() for m in t["acr_render"]["materials"]} == {material}, style
        c = np.abs(q[:, 1])
        sides, tracks = (
            ((c >= lo) & (c < hi)).sum() / (2 * (hi - lo) * LENGTH) for lo, hi in ((HALF - 0.25, HALF), (0.9, 1.3))
        )
        assert tracks < 0.5 < sides, style  # along the sides, few in the wheel tracks
        assert d.max() <= pb.STREWN_END[1]


def test_the_app_offers_the_stones_amount_on_every_gravel_look():
    """terrain.js shows Loose stones on every gravel stretch: each of its looks has stones here."""
    from pathlib import Path

    from acr_map_generator.core.surfaces import ROAD_LOOKS

    gravel = {look: by["Gravel"][0] for look, by in ROAD_LOOKS.items() if "Gravel" in by}
    assert all(style in (*pb.LOOKS, *pb.STREWN, *pb.SMOOTH) for style in gravel.values())
    js = Path(pb.__file__).parents[1] / "gui" / "web" / "terrain.js"
    assert "NO_STONES" not in js.read_text(encoding="utf-8")


def test_on_the_gravel_and_a_few_over_the_change():
    _, q, _, _ = _build()
    assert q[:, 0].min() >= CHANGE - pb.SPILL
    m = CHANGE + np.array([-2.0, -1.0, 0.0, 1.0, 10.0])
    s = pb._strength(m, [(CHANGE, LENGTH, "gravel_fine", True, False)], "gravel_fine")
    assert s[0] == 0 and (np.diff(s) > 0).all() and s[2] == pb.AT_CHANGE and s[-1] == 1


def test_flat_on_the_surface():
    obj, q, _, _ = _build()
    p = np.array([i["transform"]["position"] for i in obj["instances"]])
    assert np.abs(p[:, 1] - _height(*q.T)).max() < 0.002
    x, y, z, w = np.array([i["transform"]["rotation"] for i in obj["instances"]]).T
    up = np.column_stack([2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)])
    e, n = np.array([RISE, -FALL]) @ TURN  # its rise to the east and the north
    normal = np.array([-e, 1.0, n])
    assert np.degrees(np.arccos(np.clip(up @ normal / np.linalg.norm(normal), -1, 1))).max() < 0.2


def test_none_in_the_air_where_the_ground_drops_beside_the_road():
    obj, q, _, _ = _build(sunk=0.4)
    up = np.array([i["transform"]["position"][1] for i in obj["instances"]]) - _height(*q.T) > -0.1
    left = _middles(obj)[up]  # those on the road; the others lie on the ground below
    assert left.min() > -HALF + 0.1 and left.max() > HALF - 0.05  # a patch is 0.2 m or more across
    assert (left < -HALF + 0.5).any()


def test_the_same_every_time_and_only_decor_that_may_lie_on_the_road():
    a, b = _build()[0], _build()[0]
    assert json.dumps(a) == json.dumps(b)
    assert len({i["id"] for i in a["instances"]}) == a["instances_total"] == sum(a["pebbles"]["patches"].values())
    for t in a["templates"].values():
        assert t["decor"] and t["on_surface"] and "on_road" not in t and not t["bodies"][0]["shapes"]
        assert t["acr_render"]["materials"] == [pb.LOOKS["gravel_fine"].material]


def test_none_without_gravel():
    assert _build(("TarmacSmooth",) * 2)[0] is None


def test_single_stones_on_wales_gravel():
    obj, q, d, _ = _build(("GravelHard",) * 2, ("gravel_hard",) * 2, "Gravel")
    look, c = pb.STREWN["gravel_hard"], np.abs(q[:, 1])
    assert (d <= 0).sum() / (2 * HALF * LENGTH) == pytest.approx(2.3, abs=0.3)  # as Hafren South and North

    def per_m2(lo, hi):
        return ((c >= lo) & (c < hi)).sum() / (2 * (hi - lo) * LENGTH)

    assert per_m2(0, 0.2) == pytest.approx(look.ridge[0], rel=0.15)
    assert per_m2(0.9, 1.3) < 1 < 4 < per_m2(HALF - 0.25, HALF)  # few in the tracks, many along the sides
    assert d.max() <= pb.STREWN_END[1]
    mesh = np.array([i["template"] for i in obj["instances"]])
    for name, (share, *_) in look.meshes.items():
        assert (mesh == pb.template_name("gravel_hard", name)).mean() == pytest.approx(share, abs=0.03)
    for t in obj["templates"].values():
        assert t["decor"] and t["on_surface"] and t["acr_render"]["materials"] == [look.material]


def test_the_builders_own_gravel_is_wales():
    own, wales = (_build(("TarmacSmooth", "GravelHard"), (None, st))[0] for st in (None, "gravel_hard"))
    assert own["instances"] == wales["instances"]


def test_wales_stones_lie_in_clumps():
    x = np.random.default_rng(1).random((200_000, 2)) * 1000
    n = pb._clumps(x)
    assert n.mean() == pytest.approx(1, abs=0.03) and (n**2).mean() == pytest.approx(2, abs=0.25)


def test_off_ditches_and_walls():
    _, q, d, _ = _build(keep_out=lambda m, side: np.where(side > 0, 1.7, 0.0))
    assert not ((q[:, 1] > 0) & (d > 0.002)).any() and ((q[:, 1] < 0) & (d > 0.002)).any()
    _, q, d, _ = _build(walled=lambda d, m, side: side < 0)
    assert not ((q[:, 1] < 0) & (d > 0.002)).any() and ((q[:, 1] < 0) & (d <= 0)).any()


ASPHALT = {"surfaces": ("TarmacSmooth",) * 2, "styles": ("tarmac_alsace_dark",) * 2}


def test_single_stones_along_alsaces_asphalt():
    obj, q, d, _ = _build(**ASPHALT)
    rim = pb.RIMS["tarmac_alsace_dark"]
    mesh = np.array([i["template"] for i in obj["instances"]])
    m = np.arange(0, LENGTH, 0.5)
    there = pb._runs(m).mean() / pb.RUN_MEAN  # on this stretch
    for lo, hi, n in zip(rim.at, rim.at[1:], rim.per_m2):
        if lo >= pb.SINGLE_END[0]:
            break
        got = ((d > lo) & (d <= hi)).sum() / (2 * (hi - lo) * LENGTH)
        assert got == pytest.approx(n * there, rel=0.2, abs=0.1)
    assert d.min() >= rim.at[0] - 0.01 and d.max() <= pb.SINGLE_END[1] + 0.01
    for name, (share, across, high) in rim.meshes.items():
        mine = mesh == pb.template_name("tarmac_alsace_dark", name)
        assert mine.mean() == pytest.approx(share, abs=0.03)
        s = np.array([i["transform"]["scale"] for i, on in zip(obj["instances"], mine) if on])
        assert (s[:, 0] == s[:, 2]).all() and s[:, 0].min() >= across[0] and s[:, 0].max() <= across[1]
        assert s[:, 1].min() >= (high or across)[0] and s[:, 1].max() <= (high or across)[1]
    assert all(t["decor"] and t["on_surface"] for t in obj["templates"].values())


def test_the_stones_along_asphalt_come_and_go():
    m = np.arange(0, 800_000, 1.0)
    r = pb._runs(m)
    assert r.mean() == pytest.approx(pb.RUN_MEAN, abs=0.02)
    assert (r == 0).mean() > 0.35 and (r == 1).mean() > 0.35
    assert 250 < len(m) / (np.diff((r > 0.5).astype(int)) != 0).sum() < 330  # m each, as the game's (290)


def test_a_share_of_the_gravel_is_swept_clean_on_both_sides():
    m = np.arange(0, 800_000, 1.0)
    for look in pb.LOOKS.values():
        swept = pb._swept(m, look.bare)
        assert swept.mean() == pytest.approx(1, abs=0.015)
        assert 0.5 * look.bare < (swept == 0).mean() < 1.1 * look.bare


def test_none_along_the_other_asphalts_nor_over_the_change_to_gravel():
    for style in (None, "tarmac_montecarlo", "tarmac_greece"):
        assert _build(("TarmacSmooth",) * 2, (style,) * 2)[0] is None
    obj, q, _, _ = _build(styles=("tarmac_alsace", None))
    single = np.array(["pack" in i["template"] for i in obj["instances"]])
    assert single.any() and q[single, 0].max() <= CHANGE + 0.1 and (~single).any()


def test_asphalts_stones_off_side_roads_ditches_and_walls():
    north = lambda q, lo, hi: ((q[:, 0] > lo) & (q[:, 0] < hi) & (q[:, 1] > 1.9)).sum()  # noqa: E731
    m = np.arange(0, LENGTH, 0.5)
    x = m[np.convolve(pb._runs(m), np.ones(40), "same").argmax()]  # in the thick of a run
    _, q, _, _ = _build(**ASPHALT)
    assert north(q, x - 2, x + 2) > 20
    _, q, _, _ = _build(**ASPHALT, side_road=(x - 2, x + 2, HALF, 20.0))
    assert north(q, x - 1.9, x + 1.9) == 0 and north(q, x + 3, x + 6) > 0  # none across its mouth either
    _, q, d, _ = _build(**ASPHALT, keep_out=lambda m, side: np.where(side > 0, 1.7, 0.0))
    assert not ((q[:, 1] > 0) & (d > -pb.MOUTH + 0.01)).any() and ((q[:, 1] < 0) & (d > 0)).any()
    _, q, d, _ = _build(**ASPHALT, walled=lambda d, m, side: side < 0)
    assert not ((q[:, 1] < 0) & (d > 0.002)).any() and ((q[:, 1] < 0) & (d <= 0)).any()


def test_gravels_stones_off_a_side_roads_mouth():
    north = lambda q, lo, hi: ((q[:, 0] > lo) & (q[:, 0] < hi) & (q[:, 1] > HALF - pb.MOUTH)).sum()  # noqa: E731
    _, q, _, _ = _build()
    x = max(np.arange(CHANGE + 20, LENGTH - 20, 10), key=lambda a: north(q, a - 3, a + 3))
    assert north(q, x - 3, x + 3) > 5
    _, q, _, _ = _build(side_road=(x - 3, x + 3, HALF, 20.0))
    assert north(q, x - 2.9, x + 2.9) == 0 and north(q, x - 12, x - 3) + north(q, x + 3, x + 12) > 0


def test_more_and_fewer_by_the_amount():
    for kw in (ASPHALT, {"surfaces": ("GravelHard",) * 2}, {"surfaces": ("GravelFine",) * 2}):
        n = {a: _build(**kw, amount=a)[0]["instances_total"] for a in (0.5, 1.0, 1.5, 2.0)}
        for a in (0.5, 1.5, 2.0):
            assert n[a] / n[1.0] == pytest.approx(a, rel=0.06)
        assert _build(**kw, amount=0.0)[0] is None
    obj = _build(amount=2.0, most=1000)[0]
    assert obj["instances_total"] <= 1000 and obj["pebbles"]["share"] < 0.5  # of the amount asked for


def test_gravel_wider_than_the_road_is_no_side_road():
    for style in ("gravel_hard", "gravel_fine"):
        kw = {"surfaces": ("GravelFine",) * 2, "styles": (style,) * 2}
        rim = lambda q: ((q[:, 1] > HALF - pb.MOUTH) & (q[:, 0] > 5) & (q[:, 0] < LENGTH - 5)).sum()  # noqa: E731
        full, wide = (rim(_build(**kw, side_road=r)[1]) for r in (None, (0, LENGTH, HALF, 8.0)))
        assert wide > 0.95 * full > 0


def test_thinned_evenly_past_the_most():
    obj, q, _, _ = _build(most=1000)
    assert 900 < obj["instances_total"] <= 1000 and obj["pebbles"]["share"] < 1
    h = np.histogram(q[:, 0], np.linspace(CHANGE, LENGTH, 5))[0]
    assert h.min() > 0.7 * h.max()


@pytest.mark.parametrize("menu", ["Tarmac", "Gravel"])
@pytest.mark.parametrize("gravel", ["GravelFine", "GravelHard"])
@pytest.mark.parametrize("styles", [(None, None), ("gravel_elatia", None), (None, "gravel_elatia"),
                                    ("gravel_fine", "gravel_elatia")])  # fmt: skip
def test_the_style_the_install_gives_the_stretch(tmp_path, menu, gravel, styles):
    """drawn_styles picks for the stretches without a look as install/stage_spec.py does."""
    from acr_map_generator.install import stage_spec

    runs = [{"from_m": 0, "to_m": 100, "surface": "TarmacSmooth", "style": None},
            {"from_m": 100, "to_m": 300, "surface": gravel, "style": styles[0]},
            {"from_m": 300, "to_m": 400, "surface": "GravelHard", "style": styles[1]}]  # fmt: skip
    segs = [{"from": r["from_m"], "to": r["to_m"], "surface": r["surface"], "style": r["style"]} for r in runs]
    (tmp_path / "stage.json").write_text(json.dumps({"location": {"surface": menu}, "surface_segments": segs}))
    main = stage_spec.road_style(tmp_path) or "gravel_hard"  # the builder's own for a gravel stage
    kinds = dict(x.split("=") for x in (stage_spec.road_styles(tmp_path) or "").split(",") if x)
    auto = main if menu == "Gravel" else kinds["Gravel"]
    got = pb.drawn_styles(runs, menu)
    assert got[0] is None  # Monte Carlo's
    assert got[1:] == [r["style"] or auto for r in runs[1:]]


@pytest.mark.parametrize("styles", [(None, None), ("tarmac_alsace", None), (None, "tarmac_alsace_dark"),
                                    ("tarmac_greece", "tarmac_alsace")])  # fmt: skip
@pytest.mark.parametrize("menu", ["Tarmac", "Gravel"])
def test_the_style_the_install_gives_the_asphalt(tmp_path, menu, styles):
    from acr_map_generator.install import stage_spec

    runs = [{"from_m": 0, "to_m": 300, "surface": "GravelHard", "style": None},
            {"from_m": 300, "to_m": 500, "surface": "TarmacSmooth", "style": styles[0]},
            {"from_m": 500, "to_m": 600, "surface": "TarmacSmooth", "style": styles[1]}]  # fmt: skip
    segs = [{"from": r["from_m"], "to": r["to_m"], "surface": r["surface"], "style": r["style"]} for r in runs]
    (tmp_path / "stage.json").write_text(json.dumps({"location": {"surface": menu}, "surface_segments": segs}))
    auto = stage_spec.road_style(tmp_path) if menu == "Tarmac" else None  # else the builder's own
    assert pb.drawn_styles(runs, menu)[1:] == [r["style"] or auto for r in runs[1:]]
