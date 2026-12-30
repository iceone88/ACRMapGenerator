"""[scenery]: trees and buildings found in a point cloud's grids, and the rules they are placed by (offline)."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from acr_map_generator.core.planting import PlantingConfig
from acr_map_generator.core.stage import SceneryConfig
from acr_map_generator.export import scenery as ex
from acr_map_generator.process import scenery as sc

RES = 0.5


def _canvas(n=120):
    """A flat field (ground at 100 m) with one round tree (8 m, crown 3 m) and one flat-roofed building (6 m, 10 x 6
    m), as the grids a tile's points make: highest return, ground sum, counts."""
    yy, xx = np.mgrid[0:n, 0:n] * RES
    ground = np.full((n, n), 100.0, np.float32)
    top = ground.copy()
    cnt = np.zeros((5, n, n), np.uint16)
    cnt[0] = 10
    cnt[1] = 4
    r = np.hypot(xx - 15, yy - 15)
    crown = r < 3
    top[crown] = 100 + 8 - 1.5 * r[crown] ** 2 / 9  # dome: 8 m at the trunk
    cnt[3][crown] = 6
    bld = (np.abs(xx - 40) < 5) & (np.abs(yy - 40) < 3)
    top[bld] = 106.0
    cnt[4][bld] = 6
    cnt[1][bld] = 0
    gsum = ground * cnt[1]
    return top, gsum.astype(np.float32), cnt


def test_detect_tile_finds_the_tree_and_the_building():
    top, gsum, cnt = _canvas()
    found, masks = sc.detect_tile(top, gsum, cnt, RES)
    assert len(found["trees"]) == 1
    r, c, h, cr, kind, gz = found["trees"][0]
    assert abs(r * RES - 15) <= 1 and abs(c * RES - 15) <= 1
    assert 7 <= h <= 8.1 and 1.5 <= cr <= 4 and gz == pytest.approx(100, abs=0.2)
    assert len(found["buildings"]) == 1
    (rr, cc), bh, bg = found["buildings"][0]
    assert len(rr) * RES * RES == pytest.approx(60, rel=0.25)
    assert bh == pytest.approx(6, abs=0.3)


def test_building_without_its_class_found_by_its_flat_roof():
    top, gsum, cnt = _canvas()
    cnt[4] = 0  # a point cloud without building points (class 6)
    cnt[2][(top > 105.9) & (cnt[3] == 0)] = 1  # ... some low vegetation on the roof (a few points)
    found, _ = sc.detect_tile(top, gsum, cnt, RES)
    assert len(found["buildings"]) == 1


def test_rectangles_split_an_l_shaped_footprint():
    yy, xx = np.mgrid[0:40, 0:40] * RES
    m = ((xx < 20) & (yy < 4)) | ((xx < 4) & (yy < 20))
    pts = np.column_stack([xx[m], yy[m]]) + RES / 2
    rects = sc.rectangles(pts, RES)
    assert len(rects) >= 2
    assert sum(L * W for _, L, W, _ in rects) < 1.4 * m.sum() * RES * RES


def _road(n=401, hw=3.0):
    x = np.linspace(0, 400, n)
    cl = np.column_stack([x, np.zeros(n), np.zeros(n)])
    return cl, (np.full(n, hw), np.full(n, hw))


def test_edge_distance_both_sides():
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    d, along = edge(np.array([[100.0, 5.0], [200.0, -10.0], [50.0, 1.0]]), with_along=True)
    assert d == pytest.approx([2.0, 7.0, -2.0], abs=0.02)
    assert along == pytest.approx([100, 200, 50], abs=0.3)
    d2, along2, side = edge(np.array([[100.0, 5.0], [200.0, -10.0], [50.0, 1.0]]), with_along=True, with_side=True)
    assert side.tolist() == [1.0, -1.0, 1.0] and (d2 == d).all() and (along2 == along).all()  # the step's: +1 left
    assert ex.EdgeDistance(cl, 3.0)(np.array([[100.0, 5.0]])) == pytest.approx([2.0], abs=0.02)  # one width for both


@pytest.mark.parametrize("y", [3.4, 4.0, 5.0, 6.0, 9.0, -5.0])
def test_a_tree_never_closer_than_the_clearance(y):
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    need = 0.30 + ex.SAFETY
    fit = ex.fit_tree(edge, (100.0, y), 3.5, 4.1, 1.0, 0.3, need)
    if fit is None:
        return  # too close to be drawn smaller than MIN_SHRINK: left out
    s, yaw = fit
    ring = ex._box_ring(np.array([100.0, y]), 3.5 * s, 4.1 * s, yaw, 0.05)
    assert edge(ring).min() >= 0.30
    assert s >= ex.MIN_SHRINK


def test_trees_fitted_together_as_one_by_one():
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    ys = np.array([3.4, 4.0, 5.0, 6.0, 9.0, 20.0, -5.0, -4.2])  # left out, made smaller, turned, as drawn
    n = len(ys)
    c = np.column_stack([np.linspace(60, 200, n), ys])
    hx, hy, scale, yaw = np.full(n, 3.5), np.linspace(1.0, 4.1, n), np.linspace(0.8, 1.2, n), np.linspace(0, 3, n)
    s, y, ok = ex.fit_trees(edge, c, hx, hy, scale, yaw, np.full(n, 0.35))
    for i in range(n):
        one = ex.fit_tree(edge, c[i], hx[i], hy[i], scale[i], yaw[i], 0.35)
        assert (one is None) == (not ok[i])
        if one is not None:
            assert one == pytest.approx((s[i], y[i]), abs=1e-12)
    assert 0 < ok.sum() < n


def test_a_building_loses_the_strip_facing_the_road():
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    b = {"x": 100.0, "y": 7.0, "length": 12.0, "width": 8.0, "angle": 0.0, "height": 6.0, "ground": 0.0}
    got = ex.fit_building(edge, b, 0.30 + ex.SAFETY)
    assert got is not None and got["width"] < 8.0
    ring = ex._box_ring(np.array([got["x"], got["y"]]), got["length"] / 2, got["width"] / 2, got["angle"], 0.05)
    assert edge(ring).min() >= 0.30
    on_road = {**b, "y": 3.0}
    assert ex.fit_building(edge, on_road, 0.35) is None


def test_a_long_building_split_into_equal_pieces_that_tile_it():
    a = 0.7
    b = {"x": 10.0, "y": 20.0, "length": 141.0, "width": 33.0, "angle": a, "height": 19.0, "ground": 5.0}
    assert ex.split_building({**b, "length": 30.0}) == [{**b, "length": 30.0}]
    got = ex.split_building(b)
    assert len(got) == 4 and all(p["length"] == pytest.approx(35.25) and p["width"] == 33.0 for p in got)
    assert all(np.hypot(p["length"], p["width"]) < 80 for p in got)
    u = np.array([np.cos(a), np.sin(a)])
    along = sorted(float((np.array([p["x"], p["y"]]) - [10.0, 20.0]) @ u) for p in got)
    assert along == pytest.approx([-52.875, -17.625, 17.625, 52.875])
    assert all(p["height"] == 19.0 and p["angle"] == a for p in got)


def _stage(**cfg):
    cfg = {"fill_green_fields": False, "fill_ripe_fields": False, **cfg}  # they need a land use map
    return SimpleNamespace(
        config=SimpleNamespace(
            scenery=SceneryConfig(enabled=True, **cfg),
            location=SimpleNamespace(country="ES"),
            route=SimpleNamespace(surface="GravelHard"),
            planting=PlantingConfig(),
        )
    )


def _forest(kind, x0=0.0):
    """A wood of tall trees of one kind every 5 m, 100 m square, with 400 low ones among them."""
    tall = [_tree(x0 + 5 * i, 5 * j, 15.0) | {"kind": kind} for i in range(21) for j in range(21)]
    low = [_tree(x0 + 5 * i + 2, 5 * j + 2, 4.0) | {"kind": "broadleaf"} for i in range(20) for j in range(20)]
    return tall, low


def test_low_trees_are_of_the_forest_around_them():
    (pines, under), (birches, under_b) = _forest("conifer"), _forest("broadleaf", 1000.0)
    alone = [_tree(500.0, 50.0, 4.0) | {"kind": "broadleaf"}]
    trees = [*pines, *under, *birches, *under_b, *alone]
    got = ex.low_as_forest(trees)
    changed = [i for i, (a, b) in enumerate(zip(trees, got)) if a != b]
    low = range(len(pines), len(pines) + len(under))
    assert set(changed) <= set(low)  # no tall tree, none among birches, none on its own
    assert 0.7 < len(changed) / len(under) < 0.9  # LOW_CONIFERS: some birches stay
    assert all(got[i] == {**trees[i], "kind": "conifer"} for i in changed)
    assert trees[changed[0]]["kind"] == "broadleaf"  # the list given is left alone
    back = ex.low_as_forest(trees[::-1])[::-1]
    assert back == got  # by the tree's place, not its turn in the list
    assert ex.low_as_forest([]) == [] and ex.low_as_forest(under) == under


@pytest.mark.parametrize(
    "palette, landcover, changes",
    [("boreal", None, True), ("temperate", None, False), ("mediterranean", None, False), ("boreal", "a_map", False)],
)
def test_low_trees_only_by_shape_and_in_the_north(tmp_path, monkeypatch, palette, landcover, changes):
    monkeypatch.setattr(ex, "class_lookup", lambda area: None)  # no land use map
    tall, low = _forest("conifer")
    d = tmp_path / "scenery"
    d.mkdir()
    (d / "trees.json").write_text(json.dumps({"trees": tall + low}), encoding="utf-8")
    (d / "buildings.json").write_text(json.dumps({"buildings": []}), encoding="utf-8")
    st = _stage(palette=palette)
    st.area = SimpleNamespace(data_dir=tmp_path)
    assert ex.load(st)[0] == tall + low  # no index.json: as found
    (d / "index.json").write_text(json.dumps({"landcover": landcover}), encoding="utf-8")
    assert (ex.load(st)[0] != tall + low) is changes


def _woods(points):
    """Broadleaf up to x 100, conifers to 200, a mixed wood to 300, a meadow to 400; no class north of y 50."""
    x, y = np.asarray(points, float).T
    names = np.array(["forest_broadleaf", "forest_conifer", "forest", "meadow", ""])
    return names[np.where((y > 50) | (x < 0) | (x >= 400), 4, np.clip(x // 100, 0, 3).astype(int))]


@pytest.mark.parametrize(
    ("x", "y", "kinds"),  # of a tree that its shape makes a conifer, and of one it makes a broadleaf
    [
        (50, 20, ("broadleaf", "broadleaf")),
        (150, 20, ("conifer", "conifer")),
        (250, 20, ("conifer", "broadleaf")),  # mixed: by its shape
        (350, 20, ("conifer", "broadleaf")),  # in a field
        (50, 54, ("broadleaf", "broadleaf")),  # beside the wood, within WOOD_EDGE
        (150, 54, ("conifer", "conifer")),
        (150, 57, ("conifer", "broadleaf")),
        (201, 20, ("conifer", "broadleaf")),  # in the mixed wood, not beside the conifers
    ],
)
def test_trees_are_of_the_wood_the_map_says(x, y, kinds):
    trees = [_tree(x, y, 15.0) | {"kind": k} for k in ("conifer", "broadleaf")]
    got = ex.as_mapped(trees, _woods)
    assert tuple(t["kind"] for t in got) == kinds
    assert [t["kind"] for t in trees] == ["conifer", "broadleaf"]  # the list given is left alone
    assert ex.as_mapped(trees, None) == trees and ex.as_mapped([], _woods) == []


@pytest.mark.parametrize(("landcover", "mapped"), [(None, True), ("a_map", False)])
def test_the_wood_says_the_kind_only_where_the_shape_did(tmp_path, monkeypatch, landcover, mapped):
    d = tmp_path / "scenery"
    d.mkdir()
    trees = [_tree(50, 20, 15.0) | {"kind": k} for k in ("conifer", "olive")]
    (d / "trees.json").write_text(json.dumps({"trees": trees}), encoding="utf-8")
    (d / "buildings.json").write_text(json.dumps({"buildings": []}), encoding="utf-8")
    (d / "index.json").write_text(json.dumps({"landcover": landcover}), encoding="utf-8")
    monkeypatch.setattr(ex, "class_lookup", lambda area: _woods)
    st = _stage(palette="temperate")
    st.area = SimpleNamespace(data_dir=tmp_path)
    kinds = [t["kind"] for t in ex.load(st)[0]]
    assert kinds == (["broadleaf"] * 2 if mapped else ["conifer", "olive"])


def test_place_keeps_max_distance_and_clearance():
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    trees = [
        {"x": 100.0 + 10 * i, "y": y, "ground": 0.0, "height": 9.0, "crown_r": 3.0, "kind": "conifer"}
        for i, y in enumerate([3.2, 5.0, 8.0, 20.0, 28.0, 80.0, -12.0])
    ]
    blds = [
        {"x": 250.0, "y": 9.0, "length": 10.0, "width": 6.0, "angle": 0.1, "height": 6.0, "ground": 0.0},
        {"x": 300.0, "y": 90.0, "length": 10.0, "width": 6.0, "angle": 0.0, "height": 6.0, "ground": 0.0},
    ]
    out = ex.place(_stage(max_distance_m=30), trees, blds, edge, (0, 400))
    assert out["left_out"]["too far"] == 2  # the tree 80 m out, the building 90 m out
    for t in out["trees"]:
        _, _, hx, hy = ex.MESHES[t["mesh"]]
        ring = ex._box_ring(np.array([t["x"], t["y"]]), hx * t["scale"], hy * t["scale"], t["yaw"], 0.05)
        assert edge(ring).min() >= 0.30
        assert t["mesh"] in ex.PALETTES["mediterranean"]["conifer"]
    assert len(out["buildings"]) == 1
    wide = ex.place(_stage(max_distance_m=100), trees, blds, edge, (0, 400))
    assert len(wide["trees"]) > len(out["trees"]) and len(wide["buildings"]) == 2
    none = ex.place(_stage(max_distance_m=30, trees=False, buildings=False), trees, blds, edge, (0, 400))
    assert not none["trees"] and not none["buildings"]
    # placed by reference: the tree 80 m out is a far tree (far_trees_m), at its height; the building still too far
    far = ex.place(_stage(max_distance_m=30), trees, blds, edge, (0, 400), by_ref=True)
    assert [t["y"] for t in far["trees"] if t.get("far")] == [80.0] and far["left_out"]["too far"] == 1
    assert len(far["trees"]) == len(out["trees"]) + 1 and not any(t.get("far") for t in out["trees"])
    _, mh, _, _ = ex.MESHES[next(t for t in far["trees"] if t.get("far"))["mesh"]]
    assert next(t for t in far["trees"] if t.get("far"))["scale"] == pytest.approx(
        min(max(9.0 / mh, 0.5), 1.8), abs=1e-3
    )
    near_only = ex.place(_stage(max_distance_m=30, far_trees_m=0), trees, blds, edge, (0, 400), by_ref=True)
    assert near_only["left_out"]["too far"] == 2 and not any(t.get("far") for t in near_only["trees"])
    assert (
        ex.place(_stage(max_distance_m=30, far_trees_m=60), trees, blds, edge, (0, 400), by_ref=True)["left_out"][
            "too far"
        ]
        == 2
    )  # 80 m: past far_trees_m too


def _tree(x, y, h=9.0):
    return {"x": float(x), "y": float(y), "ground": 0.0, "height": h, "crown_r": 3.0, "kind": "conifer"}


def test_distant_trees_have_a_cap_of_their_own(monkeypatch):
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    near = [_tree(20 + 6 * i, 13 + (i % 3) * 5) for i in range(20)]  # 10-20 m from the edge
    far = [_tree(20 + 6 * i, 43 + (i % 4) * 20) for i in range(30)]  # 40-100 m
    st = _stage(max_distance_m=50, far_trees_m=110)
    out = ex.place(st, near + far, [], edge, (0, 400), by_ref=True)
    gap = edge(np.array([[t["x"], t["y"]] for t in out["trees"]]))
    assert [bool(t.get("distant")) for t in out["trees"]] == list(gap > ex.DISTANT_M)
    assert not any(t.get("collider") is False for t in out["trees"])  # within every cap
    assert all(
        "impostor" not in v.get("acr_render", {})
        for v in ex.templates({ex.tree_template(next(iter(ex.MESHES)))}).values()
    )
    copied = ex.place(st, near + far, [], edge, (0, 400))  # copied into the visuals: one cap for them all
    assert not any(t.get("distant") for t in copied["trees"])
    # the caps: the distant trees their own (the nearest kept), the trunk colliders the trees' (the nearest within reach)
    monkeypatch.setattr(ex, "CAPS_BY_REFERENCE", {**ex.CAPS_BY_REFERENCE, "trees": 5, "distant_trees": 12})
    few = ex.place(st, near + far, [], edge, (0, 400), by_ref=True)
    n_far = sum(bool(t.get("distant")) for t in out["trees"])
    assert sum(bool(t.get("distant")) for t in few["trees"]) == 12
    assert few["left_out"]["distant over the limit"] == n_far - 12
    assert sum(not t.get("distant") for t in few["trees"]) == 5 and few["left_out"]["over the limit"] == len(near) - 5
    solid = [t for t in few["trees"] if not t.get("far") and t.get("collider") is not False]
    assert len(solid) == 5 and all(not t.get("distant") for t in solid)  # the nearest five: the near ones


def test_mixes_leave_out_the_plants_coloured_by_the_ground():
    used = {m for mix in (ex.GRASS_MIX, ex.LOW_MIX) for zones in mix.values() for z in zones.values() for m, _ in z}
    used |= {m for m, *_ in ex.FAR_GRASS.values()}
    used |= {m for bands in ex.ROADSIDE_MIX.values() for _, mix in bands for m, _ in mix}
    assert used <= ex.GROUND_COVER.keys()
    assert not {m for m in used & ex.RVT_COLOUR if ex.GROUND_COVER[m].material is None}
    tpl = ex.decor_templates({"a": (ex.GROUND_COVER["Ribwort_01"].path, "grass", "Ribwort_01", 0.2),
                              "b": (ex.GROUND_COVER["WildGrass02"].path, "grass", "WildGrass02", 0.2)})  # fmt: skip
    assert tpl["a"]["acr_render"]["materials"] == [ex.GROUND_COVER["Ribwort_01"].material]
    assert not tpl["b"]["acr_render"].get("materials")
    for bands in ex.ROADSIDE_MIX.values():
        assert [to for to, _ in bands][-1] == ex.EDGE_M
        assert all(abs(sum(w for _, w in mix) - 1) < 1e-9 for _, mix in bands)
    for mix in (ex.GRASS_MIX, ex.LOW_MIX):
        for zones in mix.values():
            for z in zones.values():
                assert abs(sum(w for _, w in z) - 1) < 1e-9


def test_no_tree_within_a_metre_of_a_building():
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    bld = {"x": 200.0, "y": 25.0, "length": 12.0, "width": 8.0, "angle": 0.3, "height": 6.0, "ground": 0.0}
    trees = [
        {"x": 200.0 + dx, "y": 25.0 + dy, "ground": 0.0, "height": h, "crown_r": 3.0, "kind": "broadleaf"}
        for dx, dy, h in [(0, 0, 9), (9, 0, 6), (14, 4, 6), (0, 8, 5), (40, 0, 9), (-30, 5, 12)]
    ]
    out = ex.place(_stage(max_distance_m=60), trees, [bld], edge, (0, 400))
    assert len(out["buildings"]) == 1 and out["left_out"]["near a building"] >= 1
    b = out["buildings"][0]
    c, s = np.cos(b["angle"]), np.sin(b["angle"])
    for t in out["trees"]:
        _, _, hx, hy = ex.MESHES[t["mesh"]]
        ring = ex._box_ring(np.array([t["x"], t["y"]]), hx * t["scale"], hy * t["scale"], t["yaw"], 0.05)
        rel = ring - [b["x"], b["y"]]
        u, v = rel @ [c, s], rel @ [-s, c]
        d = np.hypot(np.maximum(np.abs(u) - b["length"] / 2, 0), np.maximum(np.abs(v) - b["width"] / 2, 0))
        assert d.min() >= ex.HOUSE_GAP - 0.05
    assert {t["x"] for t in out["trees"]} >= {240.0, 170.0}  # those well clear stay
    assert len(out["trees"]) + out["left_out"]["near a building"] == len(trees)


def test_clearance_under_30_cm_is_refused():
    with pytest.raises(ValueError):
        SceneryConfig(clearance_m=0.29)
    assert SceneryConfig(clearance_m=0.3).clearance_m == 0.3


def test_auto_palette_says_when_it_guesses():
    assert ex.auto_palette("EE") == ("boreal", True) and ex.auto_palette("fr") == ("temperate", True)
    assert ex.auto_palette("MX") == (ex.DEFAULT_PALETTE, False)  # no palette for the country: a guess, said so
    assert ex.auto_palette(None) == (ex.DEFAULT_PALETTE, False)
    assert ex.DEFAULT_PALETTE in ex.PALETTES and set(ex.COUNTRY_PALETTE.values()) <= set(ex.PALETTES)


def test_every_palette_mesh_is_known():
    for kinds in ex.PALETTES.values():
        for names in kinds.values():
            assert names and set(names) <= set(ex.TREE_MESHES)


def test_the_swedish_plants_with_snow_on_them_only_on_a_stage_of_snow():
    def drawn(surface, palette="boreal"):
        st = _stage(palette=palette)
        st.config.route.surface = surface
        names = [n for kind in ex.palette(st).values() for n in kind]
        return names + [n for mix in ex.low_mix(st).values() for n, _ in mix]

    snowy = {*ex.SNOWY_TREES.values(), *ex.SNOWY_LOW.values()}
    plain = {*ex.SNOWY_TREES, *ex.SNOWY_LOW}
    for surface in ("GravelHard", "GravelFine", "TarmacSmooth"):
        assert not snowy & set(drawn(surface)) and plain <= set(drawn(surface))
    for surface in ("SnowSweden", "IceLivigno"):
        assert snowy <= set(drawn(surface)) and not plain & set(drawn(surface))
        assert not snowy & set(drawn(surface, "temperate"))
    assert snowy <= {*ex.TREE_MESHES, *ex.GROUND_COVER}
    # the conifers of the others: those whose materials take the snow of the game's weather
    assert all("MonteCarlo" in n for n in ex.PALETTES["boreal"]["conifer"])


def test_merge_objects():
    a = {"sources": {"producer": "a"}, "corridor_m": None, "instances_total": 1, "instances_in_corridor": 1,
         "render": {"file": "render/objects.glb", "materials": None, "prototypes": 1, "triangles": 10},
         "templates": {"x": {}}, "instances": [{"id": "1"}], "runs": []}  # fmt: skip
    b = {**a, "sources": {"producer": "b"}, "templates": {"y": {}}, "instances": [{"id": "2"}], "corridor_m": 60}
    m = ex.merge(a, b)
    assert m["instances_total"] == 2 and set(m["templates"]) == {"x", "y"} and m["render"]["prototypes"] == 2
    assert ex.merge(None, b) is b and ex.merge(a, None) is a


def test_a_game_house_fits_inside_its_footprint():
    rng = np.random.default_rng(1)
    for L, W, H in [(15.0, 10.0, 9.0), (8.0, 4.0, 5.0), (30.0, 12.0, 10.0), (6.0, 6.0, 4.0)]:
        h = ex.pick_house("mediterranean", L, W, H, rng)
        assert h is not None
        _, mx, my, *_ = ex.HOUSES[h["name"]]
        a, b = (my, mx) if h["across"] else (mx, my)
        assert a * h["sx"] <= L + 1e-6 and b * h["sy"] <= W + 1e-6  # never wider than the footprint: clearance holds
        assert ex.HOUSE_SCALE[0] <= h["sh"] <= ex.HOUSE_SCALE[1]
    assert ex.pick_house("mediterranean", 120.0, 3.0, 5.0, rng) is None  # nothing like it: a box


def test_ground_cover_masks():
    top, gsum, cnt = _canvas()
    yy, xx = np.mgrid[0:120, 0:120] * RES
    field = (xx > 5) & (xx < 30) & (yy > 45) & (yy < 55)  # grass: low vegetation points at ground level
    cnt[2][field] = 2
    bush = np.hypot(xx - 50, yy - 15) < 1.5  # a bush 1.5 m high
    top[bush] = 101.5
    cnt[3][bush] = 3
    # a bare rock wall: ground rising 1.5 m per 0.5 m cell (72 degrees) over 6 x 4 m
    rock = (xx > 50) & (xx < 56) & (yy > 50) & (yy < 54)
    gz = np.where(rock, 100 + (xx - 50) * 3, 100.0).astype(np.float32)
    top[rock] = gz[rock]
    gsum = (gz * cnt[1]).astype(np.float32)
    _, m = sc.detect_tile(top, gsum, cnt, RES)
    assert m["grass"][field].mean() > 0.8 and not m["grass"][bush].any()
    assert m["shrub"][bush].mean() > 0.5
    assert m["rock"][rock].mean() > 0.4 and not m["rock"][field].any()
    assert m["open"].any() and not (m["open"] & m["grass"]).any()  # the verge's open ground: grass sampled once


def test_ground_cover_placed_clear_of_the_road():
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    rng = np.random.default_rng(2)
    pts = [[float(x), float(y), 0.0, 0.2] for x, y in zip(rng.uniform(10, 390, 4000), rng.uniform(-20, 20, 4000))]
    shrubs = [[100.0, 3.6, 0.0, 1.5], [120.0, 8.0, 0.0, 2.0]]
    out = ex.place_cover(_stage(max_distance_m=30), {"grass": pts, "shrub": shrubs, "stone": []}, edge, (0, 400))
    assert out["grass"] and len(out["grass"]) <= ex.MAX_GRASS
    for g in out["grass"]:
        _, hx, hy, *_ = ex.GROUND_COVER[g["mesh"]]
        ring = ex._box_ring(np.array([g["x"], g["y"]]), hx * g["scale"], hy * g["scale"], g["yaw"], 0.05)
        assert edge(ring).min() >= 0.30 - 0.03  # sampled at 0.5 m for the check, 0.05 here
        assert edge(np.array([[g["x"], g["y"]]]))[0] <= 30.0
    med = ex.LOW_MIX["mediterranean"]
    clumps = _grass_meshes("mediterranean")
    assert all(g["mesh"] in clumps | set(dict(med["open"])) for g in out["grass"])
    assert {"Starwort_01", "Flowerplant01"} <= {g["mesh"] for g in out["grass"]}  # low plants among them
    # under the trees' crowns (canopy height 2 m or more): the forest floor's
    floor = ex.place_cover(_stage(max_distance_m=30), {"grass": [[*p[:3], 12.0] for p in pts]}, edge, (0, 400))
    assert {g["mesh"] for g in floor["grass"]} - clumps <= set(dict(med["floor"]))
    assert all(n in ex.GROUND_COVER for mix in ex.LOW_MIX.values() for part in mix.values() for n, _ in part)
    assert all(n in ex.GROUND_COVER for p in ex.GRASS_MIX for n in _grass_meshes(p)) and set(ex.COVER_SCALE) <= set(
        ex.GROUND_COVER
    )
    off = ex.place_cover(_stage(max_distance_m=30, ground_cover=False), {"grass": pts}, edge, (0, 400))
    assert not off["grass"]
    # grass_density: fewer of the same samples, the dense all that fit
    n = {d: len(ex.place_cover(_stage(max_distance_m=30, grass_density=d), {"grass": pts}, edge, (0, 400))["grass"])
         for d in ("sparse", "normal", "dense")}  # fmt: skip
    assert n["sparse"] < n["normal"] < n["dense"] and n["normal"] == len(out["grass"])
    assert 0.3 < n["normal"] / n["dense"] < 0.6


def _grass_meshes(palette):
    band = {n for _, part in ex.ROADSIDE_MIX[palette] for n, _ in part}
    return band | {n for part in ex.GRASS_MIX[palette].values() for n, _ in part} | {ex.FAR_GRASS[palette][0]}


def test_grass_zones_and_scales():
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    rng = np.random.default_rng(4)
    pts = [[float(x), float(y), 0.0, 0.2] for x, y in zip(rng.uniform(10, 390, 20000), rng.uniform(-33, 33, 20000))]
    st = _stage(max_distance_m=30, cover_band_m=12)
    out = ex.place_cover(st, {"grass": pts}, edge, (0, 400), by_ref=True)
    assert all(out["zones"][z] > 0 for z in ("edge", "near", "mid", "far"))
    zones = ex.GRASS_MIX["mediterranean"]
    low = set(dict(ex.LOW_MIX["mediterranean"]["open"]))
    far, lo, hi = ex.FAR_GRASS["mediterranean"]
    shrunk = 0
    for g in out["grass"]:
        d = edge(np.array([[g["x"], g["y"]]]))[0]
        if d > 12:  # past the band: the far grass alone, scaled up
            assert g["mesh"] == far and lo <= g["scale"] <= hi
            continue
        a, b = ex.COVER_SCALE.get(g["mesh"], ex.GRASS_SCALE)
        if d <= ex.EDGE_M:  # the roadside band's own plants, smaller the nearer the road
            assert g["mesh"] in dict(next(mix for to, mix in ex.ROADSIDE_MIX["mediterranean"] if d <= to))
            if g["mesh"] not in ex.ROADSIDE_OWN:
                a, b = np.interp(d, *ex.ROADSIDE_SCALE) * np.array(ex.ROADSIDE_VARY)
        else:
            assert g["mesh"] in set(dict(zones["near" if d <= ex.NEAR_M else "mid"])) | low
        assert ex.MIN_FIT * a - 1e-3 <= g["scale"] <= b + 1e-3
        shrunk += g["scale"] < a - 1e-3
    assert shrunk > 0  # near the road, made smaller to clear it rather than left out
    # the game's: much of it scaled up (the near field grass 3.5-5.9 times)
    assert max(g["scale"] for g in out["grass"] if g["mesh"] == "FieldGrass_02") > 4
    # the edge band, denser than beyond
    per_m2 = {z: out["zones"][z] / (2 * w * 380) for z, w in (("edge", ex.EDGE_M), ("mid", 12 - ex.NEAR_M))}
    assert per_m2["edge"] > per_m2["mid"]
    # a concrete ditch on the left: nothing on its verge (VERGE m and DITCH_KEEP more), the right as before; a gravel
    # one: the verge; an earth one: grown over
    none = np.full(401, None, dtype=object)
    dug = {"left": np.full(401, 0.15), "right": np.zeros(401)}
    plan = lambda fin: SimpleNamespace(  # noqa: E731
        s=np.linspace(0, 400, 401), ditch_depth=dug, ditch_finish={"left": np.full(401, fin, object), "right": none}
    )
    keep_out = ex._ditch_keep_out(plan("concrete"))
    at = np.array([100.0, 100.0]), np.array([1, -1])
    assert keep_out(*at) == pytest.approx([1.7, 0.0]) and ex._ditch_keep_out(plan(None))(*at)[0] == pytest.approx(1.7)
    assert ex._ditch_keep_out(plan("gravel"))(*at) == pytest.approx([1.5, 0.0])
    assert ex._ditch_keep_out(plan("earth")) is None
    lined = ex.place_cover(st, {"grass": pts}, edge, (0, 400), by_ref=True, keep_out=keep_out)
    for g in lined["grass"]:
        _, hx, hy, *_ = ex.GROUND_COVER[g["mesh"]]
        ring = ex._box_ring(np.array([g["x"], g["y"]]), hx * g["scale"], hy * g["scale"], g["yaw"], 0.05)
        if g["y"] > 0:
            assert edge(ring).min() >= 1.7 - 0.03
    near_right = lambda o: sum(1 for g in o["grass"] if -3 - ex.EDGE_M < g["y"] < 0)  # noqa: E731
    assert near_right(lined) == near_right(out)
    # a side road 4 m wide crossing at x = 200 (road found as an area): nothing on it or within the clearance of it
    on_road = lambda p: np.abs(p[:, 0] - 200) <= 2.0  # noqa: E731
    side = ex.place_cover(st, {"grass": pts, "shrub": pts[::50]}, edge, (0, 400), by_ref=True, on_road=on_road)
    assert side["left_out"]["on a side road"] > 0
    for g in side["grass"] + side["shrub"]:
        hx, hy = ex.GROUND_COVER[g["mesh"]][1:3] if g["mesh"] in ex.GROUND_COVER else ex.TREE_MESHES[g["mesh"]][2:4]
        ring = ex._box_ring(np.array([g["x"], g["y"]]), hx * g["scale"], hy * g["scale"], g["yaw"], 0.05)
        assert np.abs(ring[:, 0] - 200).min() > 2.0 + 0.3 - 0.03
    assert sum(1 for g in side["grass"] if abs(g["x"] - 200) > 12) == sum(
        1 for g in out["grass"] if abs(g["x"] - 200) > 12
    )


def _lattice():
    """A grass sample every metre along the 400 m road, 12 m either side of its centre line."""
    gx, gy = np.meshgrid(np.arange(0.0, 401.0), np.arange(-12.0, 13.0))
    return np.column_stack([gx.ravel(), gy.ravel(), np.full(gx.size, 7.0), np.full(gx.size, 0.2)])


def test_the_roadside_band_is_as_dense_as_the_games():
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    grass = _lattice()
    for kind, loose in (("tarmac", None), ("loose", lambda m: np.ones(len(m), bool))):
        q = ex._roadside(grass, edge, "temperate", 1.0, loose)
        d = edge(q[:, :2])
        assert d.min() > 0 and d.max() <= ex.EDGE_M and (q[:, 2] == 7.0).all()
        lo = 0.0
        for to, n in ex.ROADSIDE_PER_M2["temperate"][kind]:
            got = ((d > lo) & (d <= to)).sum() / ((to - max(lo, 0.0)) * 2 * 400)
            assert got == pytest.approx(n, rel=0.15, abs=0.1)
            lo = to
    assert np.array_equal(
        q, ex._roadside(grass, edge, "temperate", 1.0, lambda m: np.ones(len(m), bool))
    )  # the same again
    assert len(ex._roadside(grass, edge, "temperate", 0.3)) < 0.4 * len(ex._roadside(grass, edge, "temperate", 1.0))
    # no sample near (a building, rock, a side road): nothing there
    gap = grass[np.abs(grass[:, 0] - 200) > 10]
    assert np.abs(ex._roadside(gap, edge, "temperate", 1.0)[:, 0] - 200).min() > 10 - ex.ROADSIDE_REACH
    # a bend: as dense on its inside as on its outside
    a = np.linspace(0, np.pi, 600)
    bend = ex.EdgeDistance(np.column_stack([20 * np.cos(a), 20 * np.sin(a)]), 3.0)
    gx, gy = np.meshgrid(np.arange(-40.0, 41.0), np.arange(-40.0, 41.0))
    q = ex._roadside(np.column_stack([gx.ravel(), gy.ravel(), 0 * gx.ravel(), 0 * gx.ravel()]), bend, "temperate", 1.0)
    r = np.hypot(q[:, 0], q[:, 1])
    inside, outside = (np.abs(r - c) < 0.7 for c in (15.2, 24.8))
    assert inside.sum() / 15.2 == pytest.approx(outside.sum() / 24.8, rel=0.2)


def test_no_grass_in_a_wall():
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    high = np.where(np.arange(401) < 200, 1.5, 0.0)
    plan = SimpleNamespace(s=np.arange(401.0), wall_height={"left": high, "right": 0 * high})
    walled = ex._walls(plan)
    out = ex.place_cover(_stage(max_distance_m=30, grass_density="dense"), {"grass": _lattice()}, edge, (0, 400),
                         by_ref=True, walled=walled)  # fmt: skip
    p = np.array([[g["x"], g["y"]] for g in out["grass"]])
    at = lambda x0, x1, y0, y1: ((p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)).sum()  # noqa: E731
    assert at(0, 199, 4.5, 5.2) == 0 and at(0, 199, 3.5, 4.1) > 0  # the wall's face is 1.5 m beyond the 3 m half width
    assert at(201, 400, 4.5, 5.2) > 0 and at(0, 199, -5.2, -4.5) > 0
    assert ex._walls(SimpleNamespace(s=plan.s, wall_height={"left": 0 * high})) is None


def test_grass_keeps_off_the_road_the_mesh_draws():
    """A side road in the mesh, 4 m wide at x = 200: nothing within the clearance of it; the route's own road in the
    mesh, a little wider than its measured edge, keeps nothing more away."""
    from acr_map_generator.export.mesh_ground import MeshGround

    def sheet(x0, x1, y0, y1):  # the mesh's z is south
        return [[x0, 0, -y0], [x1, 0, -y0], [x1, 0, -y1], [x0, 0, -y1]]

    pos = np.array(sheet(0, 400, -3.04, 3.04) + sheet(198, 202, 3, 30), float)
    roads = MeshGround(pos, {"TSD+": np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])}, (0.0, 0.0))
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    st = _stage(max_distance_m=30, grass_density="dense")
    alone = ex.place_cover(st, {"grass": _lattice()}, edge, (0, 400), by_ref=True)
    out = ex.place_cover(st, {"grass": _lattice()}, edge, (0, 400), by_ref=True, on_road=ex._drawn_roads(roads, edge))
    key = lambda o, far: {(g["x"], g["y"]) for g in o["grass"] if (abs(g["x"] - 200) > 12) == far}  # noqa: E731
    assert key(out, True) == key(alone, True) and len(key(out, False)) < len(key(alone, False))
    assert not any(abs(x - 200) < 2.3 and y > 3 for x, y in key(out, False))


def test_grass_over_the_limit_is_thinned_evenly(monkeypatch):
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    st = _stage(max_distance_m=30, grass_density="dense")
    every = ex.place_cover(st, {"grass": _lattice()}, edge, (0, 400), by_ref=True)
    most = sum(every["zones"].values()) // 2
    monkeypatch.setattr(ex, "CAPS_BY_REFERENCE", {**ex.CAPS_BY_REFERENCE, "grass": most})
    few = ex.place_cover(st, {"grass": _lattice()}, edge, (0, 400), by_ref=True)
    assert len(few["grass"]) == most and few["left_out"]["over the limit"] > 0
    for z in ("edge", "near", "mid"):
        assert few["zones"][z] / every["zones"][z] == pytest.approx(0.5, abs=0.08)


def test_far_samples_hash():
    xy = np.random.default_rng(5).uniform(-1e6, 1e6, (20000, 2))
    h = sc._hash01(xy)
    assert ((h >= 0) & (h < 1)).all() and np.array_equal(h, sc._hash01(xy))
    assert abs((h < sc.FAR_SAMPLE).mean() - sc.FAR_SAMPLE) < 0.02


def test_flat_plants_tilted_to_the_slope():
    def turn(q, v):  # v turned by q (x, y, z, w)
        u, w = np.asarray(q[:3]), q[3]
        return v + 2 * w * np.cross(u, v) + 2 * np.cross(u, np.cross(u, v))

    yaw = ex.yaw_quats(np.array([0.7, 0.7, 2.0]))
    q = ex._tilt(np.array([0.0, 0.2, 0.0]), np.array([0.0, 0.0, -0.3]), yaw)
    assert np.allclose(q[0], yaw[0])  # level: the turn alone
    up = np.array([0.0, 1.0, 0.0])
    n = np.array([-0.2, 1.0, 0.0])  # rising 0.2 m per m east: leaning west
    assert np.allclose(turn(q[1], up), n / np.linalg.norm(n), atol=1e-5)
    n = np.array([0.0, 1.0, -0.3])  # falling 0.3 m per m north: leaning north (IR -z)
    assert np.allclose(turn(q[2], up), n / np.linalg.norm(n), atol=1e-5)
    # the turn about its own up kept: its x across the slope where it was
    assert np.allclose(turn(q[1], np.array([0.0, 0.0, 1.0])) @ turn(yaw[1], np.array([0.0, 0.0, 1.0])), 1, atol=1e-2)
    steep = ex._tilt(np.array([5.0]), np.array([0.0]), yaw[:1])  # a wall: 50 degrees at most
    assert np.isclose(turn(steep[0], up)[1], np.cos(np.radians(50)), atol=1e-5)


def test_mod_bytes_estimate():
    n = {"trees": {"AleppoPine01": 10}, "houses": {}, "ground_cover": {"WildGrass01": 100}}
    est = ex.mod_bytes(n)
    assert est["trees"] == 10 * 5164 * ex.BYTES_PER_TRIANGLE and est["houses"] == 0
    assert (
        est["ground_cover"] == 100 * 110 * ex.BYTES_PER_TRIANGLE and est["total"] == est["trees"] + est["ground_cover"]
    )
    assert 0.8e6 < est["trees"] / 10 < 1.4e6  # about 1.1 MB a pine in the visuals, as the builder reports
    inst = [{"template": ex.tree_template("AleppoPine01")}] * 10 + [
        {"template": ex.decor_template("WildGrass01")}
    ] * 100
    assert ex.mod_bytes_of(inst + [{"template": "acrmg_guardrail"}]) == est
    assert ex.mod_bytes_of([{"template": "acrmg_guardrail"}]) is None
    assert all(n in ex.MESH_TRIS for n in ex.TREE_MESHES)  # every tree's size is known
    # placed by reference: a component's matrix per instance, whatever the mesh
    ref = ex.mod_bytes(n, by_ref=True)
    assert ref == {"trees": 10 * ex.BYTES_PER_INSTANCE, "houses": 0, "ground_cover": 100 * ex.BYTES_PER_INSTANCE,
                   "total": 110 * ex.BYTES_PER_INSTANCE}  # fmt: skip
    assert ex.mod_bytes_of(inst, by_ref=True) == ref


def test_by_reference_read_from_the_builder_config(tmp_path):
    f = tmp_path / "visuals.toml"
    text = [
        "[textured]",
        'road = "C:\\x"  # not strict TOML',
        "[objects]",
        "decor = true",
        "game_mesh_by_reference = true  # on",
        "[vista]",
        "game_mesh_by_reference = false",
    ]
    f.write_text("\n".join(text), encoding="utf-8")
    assert ex.by_reference(f)
    f.write_text("[objects]\ngame_mesh_by_reference = false\n", encoding="utf-8")
    assert not ex.by_reference(f)
    f.write_text("[other]\ngame_mesh_by_reference = true\n", encoding="utf-8")  # only [objects]' counts
    assert not ex.by_reference(f) and not ex.by_reference(tmp_path / "missing.toml")
    assert ex.by_reference(ex.BUILDER_VISUALS)  # the builder's default: on


def test_caps_by_reference():
    copied, ref = ex.caps(False), ex.caps(True)
    assert copied == {"trees": ex.MAX_TREES, "distant_trees": 0, "grass": ex.MAX_GRASS, "shrub": ex.MAX_SHRUBS,
                      "stone": ex.MAX_STONES}  # fmt: skip
    assert all(ref[k] > copied[k] for k in copied)
    cl, hw = _road()
    edge = ex.EdgeDistance(cl, hw)
    rng = np.random.default_rng(3)
    pts = [[float(x), float(y), 0.0, 0.2] for x, y in zip(rng.uniform(10, 390, 30000), rng.uniform(-20, 20, 30000))]
    st = _stage(max_distance_m=30, grass_density="dense")
    few = ex.place_cover(st, {"grass": pts}, edge, (0, 400))
    many = ex.place_cover(st, {"grass": pts}, edge, (0, 400), by_ref=True)
    assert len(few["grass"]) == ex.MAX_GRASS and few["left_out"]["over the limit"] > 0
    assert len(many["grass"]) > ex.MAX_GRASS and many["left_out"]["over the limit"] == 0


@pytest.mark.parametrize("classes", [(2, 3, 4, 5, 6), ()])
def test_the_last_builds_check_is_information(tmp_path, monkeypatch, classes):
    import json

    info = SimpleNamespace(id="pc", title="PC", density=20.0, classes=classes)

    def select(kind, area):
        if kind == "pointcloud":
            return SimpleNamespace(info=info)
        raise LookupError(kind)

    monkeypatch.setattr(sc, "registry", SimpleNamespace(select=select))
    idx = tmp_path / "index.json"
    monkeypatch.setattr(sc, "_scenery_index", lambda stage: idx)
    stage = SimpleNamespace(area=None)
    idx.write_text(json.dumps({"check": {"points": 5000, "trees": False, "buildings": True,
                                         "notes": ["no vegetation points here: no trees"]}}))  # fmt: skip
    out = sc.data_support(stage)
    assert out["ok"] and any(n.startswith("last build: no vegetation") for n in out["notes"])
    assert out["trees"] is bool(classes)  # stated classes: the box stays on; unstated: the points decide
    idx.write_text(json.dumps({"check": {"points": 0, "trees": False, "buildings": False, "notes": []}}))
    assert sc.data_support(stage)["trees"] and sc.data_support(stage)["ok"]  # nothing read: no lock either way


def test_a_provider_may_state_its_own_least_density():
    """Estonia's regular flights state 4 points/m²; along Vissi SS1's road 3.7 were measured, under the default 4,
    and no tree was placed (#207). Its provider states 3.0; the others keep the default."""
    from acr_map_generator.sources.pointcloud.estonia_maaruum import EstoniaPointCloud

    accs = {0: SimpleNamespace(cnt=np.ones((5, 10, 10)))}  # 100 cells of 1 m² seen
    hist = {2: 200, 5: 150, 6: 20}  # 370 points: 3.7 a m², vegetation 40 %
    assert not sc._data_check(hist, accs, 1.0)["trees"]  # the default: under 4, nothing placed
    check = sc._data_check(hist, accs, 1.0, 3.0)
    assert check["trees"] and check["buildings"] and check["notes"] == []
    assert sc.min_density(EstoniaPointCloud.info) == 3.0
    assert sc.min_density(SimpleNamespace(density=34.0)) == sc.MIN_DENSITY  # one that states none


def test_a_thin_point_cloud_provider_states_its_least_density():
    """A point cloud provider stating a density near the default least (MIN_DENSITY) must state its own min_density
    too: a road's edge may fall under what is stated (3.7 on Vissi, stated 4), and then no tree is placed and nothing
    says why (#207). Near: under 1.5 times the default. A provider stating no density is not checked."""
    from acr_map_generator.core import registry

    thin = [
        p.info.id
        for p in registry.providers("pointcloud")
        if 0 < p.info.density < 1.5 * sc.MIN_DENSITY and not p.info.min_density
    ]
    assert thin == [], f"state min_density in their SourceInfo (where it was measured): {thin}"


def test_key_points_are_ground_and_overlap_is_not_off_the_ground():
    """The ICGC's class 8 (model key points) is ground; 12 (overlap) and its own 75-77 are counted neither as ground
    nor as off it, so they do not thin the vegetation's share of what is off the ground."""
    acc = sc._Acc(0, 0, 1.0)
    cls = np.array([2, 8, 8, 5, 5, 12, 12, 12, 75, 1], np.uint8)
    z = np.array([100, 101, 101, 112, 110, 111, 100, 105, 108, 103], float)
    x, y = np.full(len(cls), 0.5), np.full(len(cls), sc.TILE - 0.5)  # all in the first cell
    acc.add(x, y, z, cls)
    every, ground, low, trees, bld = (int(acc.cnt[j, 0, 0]) for j in range(5))
    assert (every, ground, trees) == (6, 3, 2)  # 2, 8, 8, 5, 5, 1
    assert acc.gsum[0, 0] / ground == pytest.approx((100 + 101 + 101) / 3)
    assert acc.top[0, 0] == 112  # the surface: every return


def test_cover_vectorised_helpers_match_one_by_one():
    rng = np.random.default_rng(1)
    t = np.linspace(0, 4 * np.pi, 800)
    edge = sc.EdgeDistance(np.column_stack([t * 30, np.sin(t) * 40]), 3.5)
    n = 300
    c = np.column_stack([rng.uniform(0, 380, n), rng.uniform(-60, 60, n)])
    hx, hy, yaw = rng.uniform(0.05, 5, n), rng.uniform(0.05, 5, n), rng.uniform(-7, 14, n)
    for step in (0.25, 0.5):
        one = [edge(ex._box_ring(c[i], hx[i], hy[i], yaw[i], step)).min() for i in range(n)]
        assert np.array_equal(ex._ring_clearance(edge, c, hx, hy, yaw, step), one)
    yaws = np.r_[yaw, 0, np.pi, -np.pi, np.pi / 2, 2 * np.pi / 3]
    assert np.array_equal(ex.yaw_quats(yaws), [ex.yaw_quat(float(v)) for v in yaws])
    u = ex._unit(c[:, 0], c[:, 1], 5)
    assert ((u >= 0) & (u < 1)).all() and np.array_equal(u[::-1], ex._unit(c[::-1, 0], c[::-1, 1], 5))
    assert not np.array_equal(u, ex._unit(c[:, 0], c[:, 1], 6))


def test_gather_counts_the_near_tiles_and_leaves_noise_out():
    """A file whose points in the tiles wanted are all noise leaves them empty (no crash); the data check's counts
    come from the near tiles only, not the far ones read for the far trees."""
    pts = lambda xs, cls: SimpleNamespace(  # noqa: E731
        x=np.array(xs, float), y=np.full(len(xs), 10.0), z=np.full(len(xs), 100.0), classification=np.array(cls)
    )
    near, far = {(0, 0): sc._Acc(0, 0, 1.0)}, {(0, 0): sc._Acc(0, 0, 1.0), (1, 0): sc._Acc(1, 0, 1.0)}
    hist: dict[int, int] = {}
    sc.gather(pts([10.0, 20.0, 300.0], [7, 18, 7]), near, far, hist)  # noise only
    assert hist == {7: 1, 18: 1} and not near[(0, 0)].cnt.any() and not far[(1, 0)].cnt.any()
    sc.gather(pts([10.0, 300.0, 310.0, 900.0], [2, 2, 5, 2]), near, far, hist)  # one near, two far, one in no tile
    assert hist == {7: 1, 18: 1, 2: 1}
    assert near[(0, 0)].cnt[0].sum() == 1 and far[(0, 0)].cnt[0].sum() == 1 and far[(1, 0)].cnt[0].sum() == 2
    sc.gather(pts([], []), near, far, hist)


def test_gather_matches_the_points_put_in_one_by_one():
    """Points of several tiles in any order, some on a tile's edge, noise among them: each cell's highest point, ground
    sum and counts, and the counts by class, are those of the points taken one at a time."""
    rng = np.random.default_rng(3)
    n, t = 4000, sc.TILE
    x, y = rng.uniform(-t, 2 * t, n), rng.uniform(-t, t, n)
    x[:40], y[20:60] = 0.0, 0.0
    few = rng.random(n) < 0.7  # most of them in a few cells, so cells hold many
    x[few], y[few] = np.floor(x[few] / t) * t + rng.uniform(0, 6, few.sum()), np.floor(y[few] / t) * t + 3.0
    z = rng.uniform(100, 130, n)
    cls = rng.choice(np.array([1, 2, 3, 4, 5, 6, 7, 8, 12, 18, 75], np.uint8), n)
    near_keys, far_keys = [(-1, -1), (0, 0), (1, -1)], [(0, 0), (0, -1)]  # (-1, 0) and (1, 0) in neither
    near, far = {k: sc._Acc(*k, 2.0) for k in near_keys}, {k: sc._Acc(*k, 4.0) for k in far_keys}
    hist: dict[int, int] = {}
    sc.gather(SimpleNamespace(x=x, y=y, z=z, classification=cls), near, far, hist)

    tile = list(zip(np.floor(x / t).astype(int).tolist(), np.floor(y / t).astype(int).tolist()))
    in_near = [int(c) for k, c in zip(tile, cls) if k in near]
    assert hist == {c: in_near.count(c) for c in set(in_near)}
    for accs, res in ((near, 2.0), (far, 4.0)):
        for key, acc in accs.items():
            top, gsum, cnt = np.full(acc.top.shape, -np.inf), np.zeros(acc.top.shape), np.zeros(acc.cnt.shape, int)
            for i in range(n):
                c, r = int((x[i] - acc.x0) // res), int((acc.y1 - y[i]) // res)
                if tile[i] != key or cls[i] in (7, 18) or r >= acc.n:  # a point on the south edge is in no row
                    continue
                top[r, c] = max(top[r, c], np.float32(z[i]))
                gsum[r, c] += np.float32(z[i]) * (cls[i] in (2, 8))
                kinds = (cls[i] not in (12, 75), cls[i] in (2, 8), cls[i] == 3, cls[i] in (4, 5), cls[i] == 6)
                cnt[:, r, c] += np.array(kinds, int)
            assert np.array_equal(acc.top, top) and np.array_equal(acc.cnt, cnt) and cnt.any()
            assert np.array_equal(acc.gsum, gsum.astype(np.float32))


def test_the_far_trees_reach_makes_the_scenery_step_read_again(monkeypatch):
    from acr_map_generator import pipeline
    from acr_map_generator.core import road_edges

    monkeypatch.setattr(road_edges, "read_edges", lambda path: None)
    monkeypatch.setattr(sc, "_cell", lambda st: 0.5)
    monkeypatch.setattr(pipeline, "_provider", lambda st, kind: None)

    def params(**cfg):
        st = _stage(**cfg)
        st.path = None
        return pipeline._scenery_params(st)

    near = dict(trees=True, max_distance_m=60)
    assert params(**near, far_trees_m=100) != params(**near, far_trees_m=240)  # read farther: found again
    # no far trees either way (within the max. distance, or no trees): nothing to read again
    assert params(**near, far_trees_m=0) == params(**near, far_trees_m=50)
    assert params(trees=False, max_distance_m=60, far_trees_m=100) == params(
        trees=False, max_distance_m=60, far_trees_m=240
    )


class _Flat:
    """The ground at 0 m everywhere."""

    def sample(self, x, y):
        return np.zeros(np.broadcast(np.asarray(x), np.asarray(y)).shape)


@pytest.mark.parametrize("by_ref", [False, True])
def test_the_objects_block_holds_every_kind_with_its_template_and_preview(monkeypatch, tmp_path, by_ref):
    """export.scenery.build_objects end to end on a straight road: near and far trees, a building, grass, bushes and
    stones become instances, each of a template the block defines and the previews draw."""
    cl, hw = _road()
    rng = np.random.default_rng(3)
    trees = [{"x": 100.0 + 15 * i, "y": y, "ground": 0.0, "height": 10.0, "crown_r": 3.0, "kind": k}
             for i, (y, k) in enumerate([(12.0, "conifer"), (-15.0, "broadleaf"), (20.0, "conifer"), (80.0, "conifer")])]  # fmt: skip
    blds = [{"x": 250.0, "y": 14.0, "length": 10.0, "width": 7.0, "angle": 0.0, "height": 6.0, "ground": 0.0}]
    grass = [[float(x), float(y), 0.0, 0.2] for x, y in zip(rng.uniform(10, 390, 600), rng.uniform(-15, 15, 600))]
    cover = {"grass": grass, "shrub": [[120.0, 8.0, 0.0, 2.0]], "stone": [[150.0, -7.0, 0.0, 0.3]]}
    monkeypatch.setattr(ex, "load", lambda st: (trees, blds))
    monkeypatch.setattr(ex, "load_cover", lambda st: cover)
    monkeypatch.setattr(ex, "town_lookup", lambda st: None)
    monkeypatch.setattr(ex, "_road_areas", lambda st: None)
    monkeypatch.setattr(ex, "by_reference", lambda: by_ref)
    st = _stage(max_distance_m=30)
    obj, meshes, placed = ex.build_objects(st, _Flat(), cl, hw, (0.0, 0.0), 0.0, 400.0)
    assert obj is not None and placed["trees"] and placed["buildings"]
    used = {i["template"] for i in obj["instances"]}
    assert used <= obj["templates"].keys() and used <= meshes.keys()
    kinds = {i["template"].split("_")[1] for i in obj["instances"]}
    assert {"tree", "decor"} <= kinds  # trees with their collider; grass, bushes, stones (and far trees) without
    assert any(t.startswith(("acrmg_building", "acrmg_house", "acrmg_facade")) for t in used)
    assert any(t.get("far") for t in placed["trees"]) == by_ref  # the tree 80 m out only when placed by reference


def test_the_point_cloud_and_the_scenery_take_the_same_ground():
    from acr_map_generator.core import laz
    from acr_map_generator.process import pointcloud

    assert sc.GROUND_CLASSES is pointcloud.GROUND_CLASSES is laz.GROUND_CLASSES == (2, 8)  # 8: the ICGC's key points


def test_the_point_cloud_is_read_only_when_something_can_be_found_in_it():
    no = {"ok": False}
    assert not sc.needs_points(no, SceneryConfig(enabled=True, ground_cover=False))  # thin or unclassed, no cover
    assert sc.needs_points(no, SceneryConfig(enabled=True, ground_cover=True))  # the cover is in the ground points
    assert sc.needs_points({"ok": True}, SceneryConfig(enabled=True, ground_cover=False))


def test_far_trees_and_ground_cover_never_share_a_decor_template():
    # both are drawn as acrmg_decor_<mesh>: a tree mesh named as a cover mesh would make one template of the two, with
    # one of their packages and offsets (decor_templates keeps the last)
    trees = {ex.decor_template(n) for n in ex.TREE_MESHES}
    cover = {ex.decor_template(n) for n in ex.GROUND_COVER}
    assert not trees & cover


def _fields(classes, height=lambda x, y: np.zeros(np.shape(x)), room=10**6, to_road=False, smaller=True, **kw):
    cl, hw = _road()
    st = _stage(
        max_distance_m=60,
        fill_green_fields=True,
        fill_ripe_fields=True,
        fields_to_road=to_road,
        fields_smaller_by_road=smaller,
    )
    edge = ex.EdgeDistance(cl, hw)
    out = ex.place_fields(st, classes, edge, (0.0, 400.0), height, room, **kw)
    return out, np.array([(g["x"], g["y"]) for g in out["grass"]]).reshape(-1, 2), edge


def _halves(p):  # south of the road ripe, north of it green, a yard at the end of both
    p = np.asarray(p, float)
    return np.where(p[:, 0] > 300, "yard", np.where(p[:, 1] < 0, "straw", "crop"))


def test_fields_filled_each_with_its_grass_off_the_road_and_the_yard():
    out, p, edge = _fields(_halves)
    mesh = np.array([g["mesh"] for g in out["grass"]])
    green, ripe = "GreengrassExtendedLong_01", "Drygrass03"
    assert (p[np.isin(mesh, [green, "GrassTall_01"]), 1] > 0).all() and (
        p[np.isin(mesh, [ripe, "Drygrass04"]), 1] < 0
    ).all()
    m = (mesh == green).sum() * 4.4**2, (mesh == ripe).sum() * 2.2**2  # m² of the fields each fills, of about 300 x 57
    assert min(m) > 0.75 * 300 * 57
    assert p[:, 0].max() <= 300 and p[np.isin(mesh, [green, ripe]), 0].max() < 299.5  # a patch: all of it in the field
    for g in out["grass"]:
        c = ex.GROUND_COVER[g["mesh"]]
        box = ex._box_ring(np.array([g["x"], g["y"]]), c.hx * g["scale"], c.hy * g["scale"], g["yaw"], 0.5)
        assert edge(box).min() >= ex.EDGE_M - 1e-6
    # nothing bare in the middle of a field
    from scipy.spatial import cKDTree

    gx, gy = np.meshgrid(np.arange(20, 280, 1.0), np.arange(12, 50, 1.0))
    q = np.column_stack([gx.ravel(), gy.ravel()])
    assert cKDTree(p).query(q)[0].max() < 4.6 and cKDTree(p).query(q * (1, -1))[0].max() < 2.6
    assert _fields(_halves)[0] == out  # the same at every build


def test_fields_up_to_the_road():
    wall = lambda d, along, side: (np.asarray(d) < 1.0) & (np.asarray(along) < 100)  # noqa: E731
    off, p0, edge = _fields(_halves, walled=wall)
    out, p, _ = _fields(_halves, walled=wall, to_road=True)
    assert off == _fields(_halves)[0]  # the option off: as before, a wall in the verge no matter
    boxes = [
        ex._box_ring(np.array([g["x"], g["y"]]), c.hx * g["scale"], c.hy * g["scale"], g["yaw"], 0.5)
        for g in out["grass"]
        for c in [ex.GROUND_COVER[g["mesh"]]]
    ]
    gap = np.array([edge(b).min() for b in boxes])
    assert ex.SCENERY_CLEARANCE_M <= gap.min() < 0.6  # up to the clearance, never nearer
    before_wall = np.array([b[:, 0].max() < 99 for b in boxes])
    assert gap[before_wall].min() >= 1.0 - 1e-6
    # the strip filled, on both sides, where it was bare
    from scipy.spatial import cKDTree

    x = np.arange(120, 280, 0.5)
    for y in (4.5, -4.5):  # 1.5 m from the road's edge
        q = np.column_stack([x, np.full(len(x), y)])
        at = np.vstack([b for b, g in zip(boxes, gap) if g < ex.EDGE_M])
        assert (cKDTree(at).query(q)[0] < 1.5).mean() > 0.9
    assert (edge(p0) > ex.EDGE_M).all()


def test_fields_as_tall_beside_the_road_as_in_the_field():
    small, tall = (_fields(_halves, to_road=True, smaller=v)[0]["grass"] for v in (True, False))
    edge = ex.EdgeDistance(*_road())

    def beside(grass, mesh):  # (scale, its box's distance to the road) of the clumps in the verge
        c, out = ex.GROUND_COVER[mesh], []
        for g in grass:
            at = np.array([g["x"], g["y"]])
            if g["mesh"] == mesh and edge(at[None])[0] < ex.EDGE_M:
                out.append(
                    (g["scale"], edge(ex._box_ring(at, c.hx * g["scale"], c.hy * g["scale"], g["yaw"], 0.25)).min())
                )
        return np.array(out)

    for mesh in ("GrassTall_01", "Drygrass04"):
        lo = ex.COVER_SCALE.get(mesh, ex.GRASS_SCALE)[0]
        a, b = beside(small, mesh), beside(tall, mesh)
        assert a[:, 0].min() < lo <= b[:, 0].min() + 1e-4 and np.median(a[:, 0]) < np.median(b[:, 0])
        assert min(a[:, 1].min(), b[:, 1].min()) >= ex.SCENERY_CLEARANCE_M and len(b) > 0.5 * len(a)


def test_a_field_on_uneven_ground_gets_single_clumps_and_a_slope_patches():
    slope, _, _ = _fields(_halves, lambda x, y: 0.3 * np.asarray(y))
    rough, _, _ = _fields(_halves, lambda x, y: np.sin(np.asarray(x)) + np.sin(np.asarray(y)))
    patches = {v[1] for v in ex.FIELDS.values()}
    count = lambda out: sum(g["mesh"] in patches for g in out["grass"])  # noqa: E731
    assert count(slope) == count(_fields(_halves)[0]) and count(rough) < 0.05 * count(slope)
    assert len(rough["grass"]) > count(slope)


def test_fields_keep_off_buildings_and_side_roads_and_under_the_limit():
    b = {"x": 100.0, "y": 25.0, "length": 20.0, "width": 8.0, "angle": 0.5}
    _, p, _ = _fields(_halves, buildings=[b], on_road=lambda q: np.abs(q[:, 0] - 200) < 2)
    c, s = np.cos(0.5), np.sin(0.5)
    d = p - (100, 25)
    assert not ((np.abs(d[:, 0] * c + d[:, 1] * s) < 10.5) & (np.abs(d[:, 1] * c - d[:, 0] * s) < 4.5)).any()
    assert np.abs(p[:, 0] - 200).min() > 2.3
    out, p, _ = _fields(_halves, room=500)
    assert len(p) == 500 and out["over the limit"] > 0 and np.ptp(p[:, 0]) > 250
    assert _fields(_halves, room=-3)[0]["grass"] == []


def test_filled_fields_in_the_objects_block(monkeypatch):
    cl, hw = _road()
    x, y = np.meshgrid(np.arange(5, 395, 2.0), np.arange(-55, 56, 2.0))
    grass = np.column_stack([x.ravel(), y.ravel(), np.zeros(x.size), np.full(x.size, 0.2)]).tolist()
    monkeypatch.setattr(ex, "load", lambda st: ([], []))
    monkeypatch.setattr(ex, "load_cover", lambda st: {"grass": grass})
    monkeypatch.setattr(ex, "_road_areas", lambda st: None)
    monkeypatch.setattr(ex, "class_lookup", lambda area: _halves)

    def build(by_ref=True, **cfg):
        monkeypatch.setattr(ex, "by_reference", lambda: by_ref)
        st = _stage(max_distance_m=60, **cfg)
        st.area = None
        return ex.build_objects(st, _Flat(), cl, hw, (0.0, 0.0), 0.0, 400.0)

    plain, _, _ = build()
    assert plain["scenery"]["fields"] == {}
    obj, meshes, placed = build(fill_ripe_fields=True)
    assert set(placed["fields"]) == {"ripe"} and obj["scenery"]["fields"] == placed["fields"]
    assert {i["template"] for i in obj["instances"]} <= obj["templates"].keys() & meshes.keys()
    left = [c for c in placed["cover"]["grass"] if c["y"] < -(3 + ex.EDGE_M + ex.FIELD_VERGE) and c["x"] <= 300]
    assert left and {c["mesh"] for c in left} <= {"Drygrass03", "Drygrass04"}  # no green clump in the ripe field
    north = lambda pl: sum(c["y"] > 0 for c in pl["cover"]["grass"])  # noqa: E731
    assert north(placed) == north(build()[2])  # the other half as before
    assert build(by_ref=False, fill_ripe_fields=True)[2].get("fields") is None
    assert build(ground_cover=False, fill_ripe_fields=True)[2].get("fields") is None


def test_class_lookup_reads_the_tiles(tmp_path, monkeypatch):
    import json

    import rasterio
    from rasterio.transform import from_origin

    from acr_map_generator.export import land_cover as lc

    a = np.zeros((256, 256), np.uint8)
    a[0, 10] = 2  # the north-west corner's row
    with rasterio.open(tmp_path / "tile_2_-1.tif", "w", driver="GTiff", width=256, height=256, count=1, dtype="uint8",
                       transform=from_origin(512, 0, 1, 1)) as d:  # fmt: skip
        d.write(a, 1)
    (tmp_path / "index.json").write_text(json.dumps({"classes": ["", "soil", "straw"], "tile_m": 256, "cell_m": 1.0,
                                                     "tiles": [{"ix": 2, "iy": -1, "file": "tile_2_-1.tif"}]}))  # fmt: skip
    monkeypatch.setattr(lc, "_index", lambda area: tmp_path / "index.json")
    out = lc.class_lookup(None)(np.array([[522.5, -0.5], [523.5, -0.5], [522.5, -1.5], [5000.0, 5000.0]]))
    assert out.tolist() == ["straw", "", "", ""]


def test_every_point_cloud_file_counts_even_one_with_no_points_near_the_road(monkeypatch, tmp_path, capsys):
    """The app's bar goes by these lines: without the last file's, it would stand short of the end all through the
    search for trees and buildings."""
    from acr_map_generator.builds import BuildJob
    from acr_map_generator.core.copc import Points

    class Searching(Exception):
        """The files are read: the search begins."""

    def search(*a):
        raise Searching

    def read_near(url, line, band, cache):
        v = np.full(3 if url == "a" else 0, 10.0)
        k = v.astype(np.uint8)
        return Points(v, v, v, v.astype(np.uint16), k, k.astype(bool)), {}

    cloud = SimpleNamespace(info=SimpleNamespace(density=10.0), read_near=read_near,
                            tiles=lambda bbox, cache: [{"name": n, "url": n} for n in "ab"])  # fmt: skip
    line = np.column_stack([np.arange(0.0, 100.0, 2.0), np.zeros(50), np.zeros(50)])
    stage = SimpleNamespace(
        config=SimpleNamespace(scenery=SimpleNamespace(max_distance_m=20.0, far_m=0.0)),
        area=SimpleNamespace(kind_dir=lambda kind: tmp_path),
    )
    monkeypatch.setattr(sc, "data_support", lambda stage: {})
    monkeypatch.setattr(sc, "needs_points", lambda sup, cfg: True)
    monkeypatch.setattr(sc, "pointcloud_cache", lambda area: tmp_path)
    monkeypatch.setattr(sc, "_cell", lambda stage: 1.0)
    monkeypatch.setattr(sc, "_road", lambda stage: {"cl": line, "hw": 3.0, "s": line[:, 0]})
    monkeypatch.setattr(sc, "_data_check", search)
    monkeypatch.setattr(sc.registry, "select", lambda kind, area: cloud)
    with pytest.raises(Searching):
        sc.build_scenery(stage)
    job, seen = BuildJob(["a"]), []
    for text in capsys.readouterr().out.splitlines():
        job._line(text)
        seen.append(job.progress)
    assert seen[-2:] == [[1, 2], None]


def test_excluded_tree_polygons_remove_only_auto_detected_trees():
    from pyproj import Transformer

    transform = Transformer.from_crs("EPSG:4326", "EPSG:3301", always_xy=True)
    polygon_lonlat = [[2.0, 48.0], [2.001, 48.0], [2.001, 48.001], [2.0, 48.001]]
    lon, lat = zip(*polygon_lonlat)
    px, py = transform.transform(lon, lat)
    inside = {"x": float(np.mean(px)), "y": float(np.mean(py)), "kind": "conifer"}
    edge_x, edge_y = transform.transform(2.0, 48.0005)
    boundary = {"x": edge_x, "y": edge_y, "kind": "conifer"}
    outside_x, outside_y = transform.transform(2.01, 48.01)
    outside = {"x": outside_x, "y": outside_y, "kind": "broadleaf"}
    stage = SimpleNamespace(
        area=SimpleNamespace(crs="EPSG:3301"),
        config=SimpleNamespace(scenery=SceneryConfig(tree_exclusions=[polygon_lonlat])),
    )

    remaining, removed = ex._without_excluded_trees(stage, [inside, boundary, outside])
    assert remaining == [outside]
    assert removed == 2
