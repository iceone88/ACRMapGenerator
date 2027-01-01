"""The replay's cameras (export/replay_cameras.py): beside the road, in road order, where they see the car; on synthetic
Stage IRs. No network."""

from __future__ import annotations

import json
import tomllib
from types import SimpleNamespace

import numpy as np
import pytest
from pyproj import Transformer

from acr_map_generator import pipeline
from acr_map_generator.builds import replay as replay_builds
from acr_map_generator.core.replay import ReplayConfig, checked, set_text
from acr_map_generator.core.stage import StageError
from acr_map_generator.export import replay_cameras as rc
from acr_map_generator.export.gltf import write_glb, write_glb_meshes
from acr_map_generator.export.scenery import _cylinder_cone, _unit_box

ORIGIN = {"crs": "EPSG:32631", "easting": 500000.0, "northing": 4900000.0}


def _lonlat(x, z):
    """A place of the IR's frame on the map."""
    to = Transformer.from_crs(ORIGIN["crs"], "EPSG:4326", always_xy=True)
    return [float(v) for v in to.transform(ORIGIN["easting"] + x, ORIGIN["northing"] - z)]


def _hand(cameras=(), off=()):
    """[replay] with cameras (x, z, over the road) and places turned off (x, z)."""
    return checked(
        {
            "cameras": [{"at": _lonlat(x, z), "over_road": y} for x, z, y in cameras],
            "off": [_lonlat(*p) for p in off],
        }
    )


def _ground(x0, x1, z0, z1, y=100.0):
    pos = np.array([[x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1]], np.float32)
    return pos, np.array([[0, 2, 1], [0, 3, 2]], np.uint32)


def _ir(folder, line, objects=(), right=3.0, skew=0.0):
    """A Stage IR with flat ground at 100 m: line (x, z) of the road, 6 m wide (`right`: m of them right of the line),
    objects [(template, x, z, scale, yaw)]. skew: m every other gate's right edge point is ahead of its centre point."""
    folder.mkdir(parents=True, exist_ok=True)
    line = np.asarray(line, float)
    length = float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum())
    pos, tri = _ground(*(line[:, 0].min() - 80, line[:, 0].max() + 80), *(line[:, 1].min() - 80, line[:, 1].max() + 80))
    write_glb(folder / "collision.glb", pos, None, None, {"GRS+": tri})
    (folder / "render").mkdir(exist_ok=True)
    write_glb_meshes(
        folder / "render/objects.glb",
        {"box": (*_unit_box()[:3], "m"), "tree": (*_cylinder_cone(0.2, 3.0, 3.0, 12.0), "m")},
    )
    placed = [
        {
            "template": t,
            "transform": {
                "position": [x, 100.0, z],
                "rotation": [0.0, np.sin(yaw / 2), 0.0, np.cos(yaw / 2)],
                "scale": scale,
            },
        }
        for t, x, z, scale, yaw in objects
    ]
    ahead = np.gradient(line, axis=0)
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    to_right = np.column_stack([-ahead[:, 1], ahead[:, 0]])
    every_other = (np.arange(len(line)) // 10 % 2 == 0)[:, None]
    edge = {"right": line + right * to_right + skew * every_other * ahead, "left": line - (6 - right) * to_right}
    s = np.linspace(0, length, len(line))
    gates = [*range(0, len(line) - 1, 10), len(line) - 1]
    ir = {
        "coordinates": {"origin": ORIGIN},
        "total_distance_m": length,
        "gates": [{"distance": s[i], **{k: [e[i, 0], 100.0, e[i, 1]] for k, e in edge.items()}} for i in gates],
        "centreline": [[line[i, 0], 100.0, line[i, 1]] for i in gates],
        "road_line": [[x, 100.0, z, 6.0] for x, z in line],
        "collision": {"file": "collision.glb"},
        "objects": {
            "render": {"file": "render/objects.glb"},
            "templates": {"box": {}, "tree": {}},
            "instances": placed,
        }
        if placed
        else None,
    }
    (folder / "stage.json").write_text(json.dumps(ir), encoding="utf-8")
    return folder


def _straight(length):
    return np.column_stack([np.arange(length + 1.0), np.zeros(int(length) + 1)])


def _in_order(r):
    start = [c["from_m"] for c in r["cameras"]] + [r["length_m"]]
    assert start[0] == 0 and all(a < b for a, b in zip(start, start[1:], strict=False))
    assert all(a <= c["at_m"] <= b for c, a, b in zip(r["cameras"], start, start[1:], strict=False))
    return np.diff(start)


def test_an_open_road_has_the_usual_cameras(tmp_path):
    r = rc.write(_ir(tmp_path / "ir", _straight(1500)))
    assert json.loads((tmp_path / "ir" / rc.FILE).read_text(encoding="utf-8")) == r
    assert r["schema"] == rc.SCHEMA and len(r["cameras"]) == 10  # one per 150 m
    assert np.allclose(_in_order(r), 150, atol=10)
    assert r["coverage"] == 1 and r["gaps"] == []
    for c in r["cameras"]:
        assert c["frame_width_m"] == 8.0
        x, y, z = c["position"]
        assert abs(z) == pytest.approx(rc.FROM_CENTRE_M) and y == pytest.approx(100 + rc.OVER_ROAD_M[0])
        assert x == pytest.approx(c["at_m"], abs=0.1)
        assert c["side"] == ("right" if z > 0 else "left")  # driving to the east (+x), the right is south (+z)


def test_the_cameras_stand_on_the_side_that_sees_the_car(tmp_path):
    # a wall 3 m high along the left, 4 m from the centre line: behind it nothing is seen
    r = rc.write(_ir(tmp_path, _straight(600), [("box", 300, -4, [600, 3, 0.4], 0.0)]))
    _in_order(r)
    assert {c["side"] for c in r["cameras"]} == {"right"} and r["coverage"] == 1


def test_no_camera_stands_in_a_hedge(tmp_path):
    # hedges on both sides, 7 to 11 m from the centre line
    walls = [("box", 150, z, [300, 8, 4], 0.0) for z in (-9, 9)]
    r = rc.write(_ir(tmp_path, _straight(300), walls))
    _in_order(r)
    for c in r["cameras"]:
        assert not 6.5 < abs(c["position"][2]) < 11.5
    assert r["coverage"] == 1


def test_a_camera_is_clear_of_the_edge_as_measured(tmp_path):
    # the line is not in the middle: 5 m of road on its right
    r = rc.write(_ir(tmp_path, _straight(600), [("box", 300, -8, [600, 9, 4], 0.0)], right=5.0))
    assert {c["side"] for c in r["cameras"]} == {"right"}
    assert min(c["position"][2] for c in r["cameras"]) >= 5 + rc.CLEAR_M


def _corridor_clearance(ir, xz):
    """m from xz to the road's edge as the builder's check measures it (builder/tools/acr-ref/Respawn.cs, RoadCorridor)."""
    c = np.array(ir["centreline"])[:, [0, 2]]
    edges = {k: np.array([g[k] for g in ir["gates"]])[:, [0, 2]] for k in ("left", "right")}
    lw, rw = (np.linalg.norm(edges[k] - c, axis=1) for k in ("left", "right"))
    best = np.inf
    for i in range(len(c) - 1):
        a, e = c[i], c[i + 1] - c[i]
        u = np.clip(np.dot(xz - a, e) / np.dot(e, e), 0, 1)
        v = xz - (a + u * e)
        to_left = edges["left"][i] - a
        left = np.sign(e[0] * v[1] - e[1] * v[0]) == np.sign(e[0] * to_left[1] - e[1] * to_left[0])
        w = lw[i] + u * (lw[i + 1] - lw[i]) if left else rw[i] + u * (rw[i + 1] - rw[i])
        best = min(best, np.linalg.norm(v) - w)
    return best


def test_a_camera_is_clear_of_the_edge_as_the_builder_measures_it(tmp_path):
    # every other gate's right edge point 8 m ahead of its centre point: the builder has the road 8.5 m wide on the right
    # there (from the centre point to the edge point) and 5.8 m between two gates, where the edge points are 5 m away;
    # its check fails a camera nearer than CLEAR_M to that road (Vissi SS1: 1.8 m, its install stopped)
    folder = _ir(tmp_path, _straight(600), [("box", 300, -8, [600, 9, 4], 0.0)], skew=8.0)
    r = rc.write(folder)
    ir = json.loads((folder / "stage.json").read_text(encoding="utf-8"))
    assert {c["side"] for c in r["cameras"]} == {"right"}
    for c in r["cameras"]:
        assert _corridor_clearance(ir, np.array(c["position"])[[0, 2]]) >= rc.CLEAR_M - 0.01


def test_under_a_crown_is_in_sight_through_it_is_not(tmp_path):
    folder = _ir(tmp_path, _straight(200), [("tree", 100, 20, None, 0.0)])
    ir = json.loads((folder / "stage.json").read_text(encoding="utf-8"))
    sight = rc._scene(folder, ir, rc._Road(ir))
    a = np.array([[100.0, 101.5, 30], [100, 105, 30], [100, 105, 30], [100, 120, 30]])
    b = np.array([[100.0, 101.0, 0], [100, 105, 10], [120, 105, 10], [100, 118, 10]])
    assert sight.sees(a, b).tolist() == [True, False, True, True]  # below, through, beside, over the crown
    assert sight.free(np.array([[100.0, 105, 20], [100, 105, 10], [100, 100.2, 10]])).tolist() == [False, True, False]


def test_a_turned_object_hides_where_it_stands(tmp_path):
    folder = _ir(tmp_path, _straight(200), [("box", 100, 20, [20, 5, 1], np.pi / 2)])  # along z, not x
    ir = json.loads((folder / "stage.json").read_text(encoding="utf-8"))
    sight = rc._scene(folder, ir, rc._Road(ir))
    a, b = np.array([[90.0, 102, 15], [92, 102, 5]]), np.array([[110.0, 102, 15], [108, 102, 5]])
    assert sight.sees(a, b).tolist() == [False, True]


def test_a_hairpins_cameras_are_clear_of_both_its_legs(tmp_path):
    turn = np.linspace(-np.pi / 2, np.pi / 2, 40)[1:-1]
    legs = np.arange(0, 301.0)
    line = np.vstack([
        np.column_stack([legs, np.full(301, -12.0)]),
        np.column_stack([300 + 12 * np.cos(turn), 12 * np.sin(turn)]),
        np.column_stack([legs[::-1], np.full(301, 12.0)]),
    ])  # fmt: skip
    r = rc.write(_ir(tmp_path, line))
    _in_order(r)
    at = np.array([c["position"] for c in r["cameras"]])[:, [0, 2]]
    assert np.linalg.norm(at[:, None] - line[None], axis=2).min() >= 3 + rc.CLEAR_M - 0.05


def test_a_road_out_of_sight_is_said_and_the_rest_keeps_its_cameras(tmp_path):
    # a house over 100 m of the road: no camera sees in
    r = rc.write(_ir(tmp_path / "a", _straight(600), [("box", 300, 0, [100, 6, 30], 0.0)]))
    _in_order(r)
    assert r["coverage"] < 0.95 and len(r["gaps"]) == 1
    a, b = r["gaps"][0]
    assert 230 <= a < b <= 370
    # 400 m with houses to the road's edge on both sides, longer than any stretch: the road before and after is filmed
    walls = [("box", 600, z, [400, 9, 26], 0.0) for z in (-16.2, 16.2)]
    r = rc.write(_ir(tmp_path / "b", _straight(1200), walls))
    _in_order(r)
    assert r["coverage"] > 0.6
    assert all(350 <= a < b <= 850 for a, b in r["gaps"])


def test_beside_a_drop_a_camera_stands_in_the_air_not_down_there(tmp_path):
    folder = _ir(tmp_path, _straight(300))
    pos, tri = _ground(-80, 380, -80, 80, y=60.0)  # 40 m below the road, on both sides of it
    deck, over = _ground(-80, 380, -4, 4)
    write_glb(folder / "collision.glb", np.vstack([pos, deck]), None, None, {"GRS+": np.vstack([tri, over + 4])})
    r = rc.write(folder)
    assert r["coverage"] == 1 and {c["position"][1] for c in r["cameras"]} == {102.0}


def test_a_road_shorter_than_a_stretch_has_one_camera(tmp_path):
    r = rc.write(_ir(tmp_path, _straight(50)))
    assert len(r["cameras"]) == 1 and r["cameras"][0]["from_m"] == 0


def test_a_camera_set_by_hand_stands_there_and_the_others_go_round_it(tmp_path):
    folder = _ir(tmp_path, _straight(1500))
    r = rc.write(folder, _hand([(700, -14, 4.0), (740, 20, 1.0)]))  # 40 m apart: closer than any placed by itself
    _in_order(r)
    by_hand = [c for c in r["cameras"] if "fixed" in c]
    assert [(c["fixed"], c["side"]) for c in by_hand] == [(0, "left"), (1, "right")]
    assert np.allclose([c["position"] for c in by_hand], [[700, 104, -14], [740, 101, 20]], atol=0.02)
    assert [c["at_m"] for c in by_hand] == pytest.approx([700, 740], abs=0.5)
    assert r["coverage"] == 1 and len(r["cameras"]) in (10, 11, 12) and r["left_out"] == []


def test_frame_width_is_saved_only_for_the_selected_camera(tmp_path):
    folder = _ir(tmp_path, _straight(1500))
    hand = checked(
        {
            "cameras": [{"at": _lonlat(700, -14), "over_road": 4.0, "frame_width_m": 16.0}],
            "off": [],
        }
    )
    r = rc.write(folder, hand)
    (camera,) = [c for c in r["cameras"] if "fixed" in c]
    assert camera["frame_width_m"] == 16.0
    assert all(c["frame_width_m"] == 8.0 for c in r["cameras"] if "fixed" not in c)
    assert r["by_hand"]["cameras"][0]["frame_width_m"] == 16.0


def test_near_a_place_turned_off_no_camera_is_placed(tmp_path):
    folder = _ir(tmp_path, _straight(1500))
    gone = rc.write(folder)["cameras"][4]
    r = rc.write(folder, _hand(off=[gone["position"][::2]]))
    _in_order(r)
    assert min(abs(c["at_m"] - gone["at_m"]) for c in r["cameras"]) >= rc.OFF_M
    assert r["coverage"] == 1  # those before and after film its road


def test_several_turned_off_in_a_row_leave_their_road_to_the_cameras_round_them(tmp_path):
    # no place left for 550 m, more than two cameras film: those beside the hole film more road
    off = [(x, 8) for x in range(500, 901, 100)]
    r = rc.write(_ir(tmp_path, _straight(1500)), _hand(off=off))
    stretches = _in_order(r)
    assert min(abs(c["at_m"] - x) for c in r["cameras"] for x, _ in off) >= rc.OFF_M
    assert stretches.max() > rc.LONGEST_M and r["coverage"] == 1


def test_a_road_with_one_camera_left_is_filmed_by_it(tmp_path):
    # every place turned off but for one set by hand: longer than LONGEST_M, it films it all the same
    off = [(x, 8) for x in range(0, 1501, 100)]
    r = rc.write(_ir(tmp_path, _straight(1500)), _hand([(600, 10, 3.0)], off))
    assert [(c["from_m"], c["fixed"]) for c in r["cameras"]] == [(0, 0)]
    none = rc.write(_ir(tmp_path, _straight(1500)), _hand(off=off))
    assert none["cameras"] == [] and none["coverage"] == 0


def test_several_set_by_hand_at_one_place_each_have_their_road(tmp_path):
    r = rc.write(_ir(tmp_path, _straight(300)), _hand([(299, 8, 2.0), (299, -8, 2.0), (299, 12, 2.0)]))
    assert (_in_order(r) >= rc.STEP * 0.9).all()
    assert sorted(c["fixed"] for c in r["cameras"] if "fixed" in c) == [0, 1, 2]


def test_one_in_the_roads_way_or_far_from_it_is_left_out(tmp_path, capsys):
    folder = _ir(tmp_path, _straight(600))
    alone = rc.write(folder)
    r = rc.write(folder, _hand([(300, 1, 2.0), (300, 70, 2.0)]))  # on the road; further than BAND_M
    assert r["left_out"] == [0, 1]
    assert r["cameras"] == alone["cameras"]


def test_the_app_sees_what_the_build_will_place(tmp_path, monkeypatch):
    folder = _ir(tmp_path, _straight(600))
    hand = _hand([(200, 9, 3.0)], [(450, 8)])
    st = SimpleNamespace(config=SimpleNamespace(replay=ReplayConfig()))
    monkeypatch.setattr(replay_builds.view_cache, "ir_paths", lambda _: [folder / "stage.json"])
    v = replay_builds.replay_view(st, hand)
    assert v["in_build"] is False  # not built with these yet
    built = rc.write(folder, hand)
    assert [c["position"] for c in v["cameras"]] == [c["position"] for c in built["cameras"]]
    (c,) = [c for c in v["cameras"] if "fixed" in c]
    assert c["at"] == pytest.approx(_lonlat(200, 9), abs=1e-6) and c["over_road"] == 3.0
    assert v["cameras"][-1]["to_m"] == v["length_m"] == pytest.approx(600)
    assert v["line"]["lonlat"][0] == pytest.approx(_lonlat(0, 0), abs=1e-6)
    assert v["by_hand"] == built["by_hand"]
    # the file is of these: it is read, nothing is placed again
    monkeypatch.setattr(rc.Placer, "place", lambda *_: pytest.fail("placed again"))
    assert replay_builds.replay_view(st, hand) == v | {"in_build": True}
    monkeypatch.setattr(replay_builds.view_cache, "ir_paths", lambda _: [tmp_path / "none/stage.json"])
    assert replay_builds.replay_view(st) == {"built": False}


def test_the_app_says_whether_the_cameras_set_by_hand_are_saved_and_built(tmp_path, monkeypatch):
    """A camera set by hand in 5 · Cameras: not saved (the Terrain draft has it), then saved (the stage file), then in
    the build (the Stage IR's cameras placed with it): the panel says which, so that no change is left out unseen."""
    from test_session import _files, _saved

    from acr_map_generator.process import route_import
    from acr_map_generator.session import Session

    kml, roads = _files(tmp_path)
    monkeypatch.setattr(route_import, "write_views", lambda a: [tmp_path / "route.png", tmp_path / "route.html"])
    s = Session(kml, roads_file=roads)
    res = s.write("SS1 Test")
    folder = _ir(tmp_path / "ir", _straight(600))
    monkeypatch.setattr(replay_builds.view_cache, "ir_paths", lambda _: [folder / "stage.json"])
    rc.write(folder)  # the last build: none set by hand
    state = lambda v: (v["saved"], v["in_build"])  # noqa: E731
    assert state(s.replay_view("SS1 Test")) == (True, True)
    hand = {"cameras": [{"at": _lonlat(200, 9), "over_road": 3.0}], "off": [_lonlat(450, 8)]}
    assert state(s.set_replay("SS1 Test", hand)) == (False, False)
    assert state(s.replay_view("SS1 Test")) == (False, False)  # asked again: the draft is still there
    _saved(res)  # Save
    assert state(s.replay_view("SS1 Test")) == (True, False)
    rc.write(folder, checked(hand))  # Build (replay_cameras)
    assert state(s.replay_view("SS1 Test")) == (True, True)
    assert state(s.set_replay("SS1 Test", {"cameras": [], "off": []})) == (False, False)  # all placed again


def test_a_variants_cameras_are_its_own_in_the_app(tmp_path, monkeypatch):
    """5 · Cameras with a variant picked (#537): its changes go into its own entry, the full stage's stay; a new one
    starts with its own (here none: the full stage's road is not measured)."""
    import tomllib as toml

    from test_session import _files

    from acr_map_generator.core import stage as stage_mod
    from acr_map_generator.process import route_import
    from acr_map_generator.session import Session

    kml, roads = _files(tmp_path)
    monkeypatch.setattr(route_import, "write_views", lambda a: [tmp_path / "route.png", tmp_path / "route.html"])
    s = Session(kml, roads_file=roads)
    s.write("SS1 Test")
    folder = _ir(tmp_path / "ir", _straight(600))
    monkeypatch.setattr(replay_builds.view_cache, "ir_paths", lambda _: [folder / "stage.json"])
    rc.write(folder)
    s.set_variants("SS1 Test", [{"label": "", "reverse": True}])
    sid = s.stage("SS1 Test").stage_id
    (v,) = toml.loads(stage_mod.terrain_text(sid))["variants"]
    assert v["name"] == "reverse" and v["replay"] == {}  # its own from the start
    hand = {"cameras": [{"at": _lonlat(200, 9), "over_road": 3.0}], "off": []}
    out = s.set_replay("SS1 Test", hand, "reverse")
    assert out["by_hand"] == checked(hand).model_dump(mode="json") and out["drive"] == "reverse"
    assert out["drive_built"] is False  # its own file not built here
    cfg = toml.loads(stage_mod.terrain_text(sid))
    assert ReplayConfig(**cfg["variants"][0]["replay"]) == checked(hand) and "replay" not in cfg
    assert s.replay_view("SS1 Test")["by_hand"] == ReplayConfig().model_dump(mode="json")  # the full stage's as it was
    assert "no variant" in s.replay_view("SS1 Test", "gone")["error"]
    with pytest.raises(StageError, match="no variant 'gone'"):
        s.set_replay("SS1 Test", hand, "gone")


def test_a_new_variant_takes_the_full_stages_cameras_beside_its_road(tmp_path, monkeypatch):
    """#537: those the last build placed and those set by hand now, and the places turned off, beside its road; the
    build's only when it was built with those set by hand now (one turned off since stays off)."""
    from acr_map_generator.core.stage import StageVariant
    from acr_map_generator.export import stage_ir, variants

    folder = _ir(tmp_path, _straight(1500))
    hand = _hand([(900, 7, 2.0), (100, 7, 2.0)], [(1200, 8)])  # the second camera is outside its road
    built = rc.write(folder, hand)
    # its road: metres 400 to 1300 of the full stage's (E, N, height) in the stage's CRS
    x = np.arange(400.0, 1301.0, 10.0)
    cl = np.column_stack([ORIGIN["easting"] + x, np.full_like(x, ORIGIN["northing"]), np.full_like(x, 100.0)])
    drive = SimpleNamespace(
        road=SimpleNamespace(cl=cl, hl=np.full(len(x), 3.0), hr=np.full(len(x), 3.0), cf=np.zeros(len(x))),
        sec=SimpleNamespace(s0=0.0, s1=900.0),
    )
    monkeypatch.setattr(stage_ir, "_read_road", lambda st: None)
    monkeypatch.setattr(stage_ir, "_section", lambda *a: None)
    monkeypatch.setattr(variants, "place_variant", lambda *a: drive)
    monkeypatch.setattr(replay_builds.view_cache, "ir_paths", lambda _: [folder / "stage.json"])
    st = SimpleNamespace(
        config=SimpleNamespace(variants=[StageVariant(name="part", reverse=True)], replay=hand),
        area=SimpleNamespace(crs=ORIGIN["crs"]),
    )
    got = replay_builds.copied(st, "part")
    xs = [
        Transformer.from_crs("EPSG:4326", ORIGIN["crs"], always_xy=True).transform(*c.at)[0] - ORIGIN["easting"]
        for c in got.cameras
    ]
    placed = [c for c in built["cameras"] if "fixed" not in c and 400 <= c["position"][0] <= 1300]
    assert len(got.cameras) >= len(placed) + 1  # the build's beside it, and the one set by hand there
    assert all(400 - rc.BAND_M <= x <= 1300 + rc.BAND_M for x in xs)  # none far from its road (not the one at 100)
    assert any(c.at == hand.cameras[0].at and c.over_road == 2.0 for c in got.cameras)
    assert got.off == hand.off
    # one turned off since the build: the build's are not taken, those set by hand now are
    st.config.replay = _hand([(900, 7, 2.0)], [(1200, 8), (700, 8)])
    got = replay_builds.copied(st, "part")
    assert [c.at for c in got.cameras] == [st.config.replay.cameras[0].at] and len(got.off) == 2
    # no Stage IR: those set by hand still
    monkeypatch.setattr(replay_builds.view_cache, "ir_paths", lambda _: [tmp_path / "none/stage.json"])
    assert len(replay_builds.copied(st, "part").cameras) == 1
    assert replay_builds.copied(st, "gone") == ReplayConfig()


def test_the_stage_files_table():
    text = '[stage]\nid = "a"\n\n[terrain]\nresolution = 1.0\n'
    assert set_text(text, ReplayConfig()) == text
    hand = checked(
        {
            "cameras": [{"at": [3.123456789, 44.5], "over_road": 2.004, "frame_width_m": 14.64}],
            "off": [[3.2, 44.6]],
        }
    )
    out = set_text(text, hand)
    assert ReplayConfig(**tomllib.loads(out)["replay"]) == hand
    assert "frame_width_m = 14.6" in out
    assert hand.cameras[0].at == (3.1234568, 44.5) and hand.cameras[0].over_road == 2.0
    assert hand.cameras[0].frame_width_m == 14.6
    default = checked({"cameras": [{"at": [3.1, 44.5], "over_road": 2.0}]})
    assert default.cameras[0].frame_width_m == 8.0
    assert "frame_width_m" not in set_text(text, default)
    assert "replay" not in tomllib.loads(set_text(out, ReplayConfig()))
    for wrong in (
        {"at": [200, 44], "over_road": 2},
        {"at": [3, 44], "over_road": 0},
        {"at": [3, 44], "over_road": 2, "x": 1},
        {"at": [3, 44], "over_road": 2, "frame_width_m": 7.9},
        {"at": [3, 44], "over_road": 2, "frame_width_m": 20.1},
    ):
        with pytest.raises(StageError, match="replay"):
            checked({"cameras": [wrong]})


def test_a_variants_own_cameras_are_the_replay_steps_alone():
    """A camera changed on a variant builds its cameras again, not the Stage IR; a stage without keeps its
    fingerprints."""
    from acr_map_generator.core.stage import StageVariant

    v = StageVariant(name="back", reverse=True)
    st = SimpleNamespace(config=SimpleNamespace(replay=ReplayConfig(), variants=[v]))
    before = pipeline._replay_params(st)
    assert before == ReplayConfig().model_dump()  # as before variants had their own
    v.replay = _hand([(700, 7, 2)])
    assert pipeline._replay_params(st)["variants"] == {"back": v.replay.model_dump()}
    assert v.model_dump(exclude={"replay"}) == StageVariant(name="back", reverse=True).model_dump(exclude={"replay"})


def test_the_step_comes_after_the_stage_ir_and_its_file_goes_with_it():
    names = [s.name for s in pipeline.STEPS]
    assert names.index("replay_cameras") > names.index("stage_ir")
    assert pipeline.BY_NAME["replay_cameras"].deps == ("stage_ir",)


def test_each_variant_has_cameras_of_its_own_along_its_road(tmp_path):
    # the full stage 1500 m to the east; "back" drives its metres 1300 to 400 the other way
    line = _straight(1500)
    _ir(tmp_path, line, [("box", 850, -4, [900, 3, 0.4], 0.0)])  # a wall along the north side there
    back = _ir(tmp_path / "variants/back", line[1300:399:-1]) / "stage.json"
    ir = json.loads(back.read_text(encoding="utf-8"))
    del ir["road_line"], ir["collision"]  # what a variant's file does not have
    back.write_text(json.dumps(ir | {"variant": {"name": "back", "road_m": [1300.0, 400.0]}}), encoding="utf-8")
    full = tmp_path / "stage.json"
    ir = json.loads(full.read_text(encoding="utf-8"))
    full.write_text(
        json.dumps(ir | {"variants": [{"name": "back", "file": "variants/back/stage.json"}]}), encoding="utf-8"
    )

    hand = _hand([(900, 7, 2), (1450, 7, 2)])  # the second is past where "back" starts
    r = rc.write_variants(rc.Placer(tmp_path), hand)["back"]
    assert json.loads((tmp_path / "variants/back" / rc.FILE).read_text(encoding="utf-8")) == r
    assert r["length_m"] == pytest.approx(900) and r["coverage"] == 1 and r["left_out"] == [1]
    _in_order(r)
    for c in r["cameras"]:
        assert c["position"][0] == pytest.approx(1300 - c["at_m"], abs=0.2)  # from its own start, to the west
        assert c["position"][2] > 0 and c["side"] == "left"  # south of the wall, which is on its left
    assert [c["at_m"] for c in r["cameras"] if "fixed" in c] == pytest.approx([400], abs=6)
    # its own set by hand (#537): those alone, not the full stage's
    own = rc.write_variants(rc.Placer(tmp_path), hand, {"back": _hand([(700, 7, 2)])})["back"]
    assert own["left_out"] == [] and [c["at_m"] for c in own["cameras"] if "fixed" in c] == pytest.approx([600], abs=6)
    assert rc.write_variants(rc.Placer(tmp_path), hand, {"back": None})["back"]["left_out"] == [1]  # none: the full's


def test_the_builder_reads_this_format():
    from acr_map_generator.install import folders

    text = (folders.BUILDER / "tools/acr-ref/ReplayCameras.cs").read_text(encoding="utf-8")
    assert f'Schema = "{rc.SCHEMA}"' in text
    assert "Path.Combine(ir.DriveDir, " + ", ".join(f'"{p}"' for p in rc.FILE.split("/")) + ")" in text
    assert '["frame_width_m"]' in text and "cam.FrameWidthM" in text


def test_the_full_stages_own_objects_hide_too(tmp_path):
    # with variants, the full stage's own rally day items (a tent, an ambulance) are in drive_objects, not objects
    folder = _ir(tmp_path, _straight(200), [("box", 100, 20, [20, 5, 1], np.pi / 2)])
    path = folder / "stage.json"
    ir = json.loads(path.read_text(encoding="utf-8"))
    ir["drive_objects"] = {"instances": ir["objects"]["instances"]}
    ir["objects"]["instances"] = []
    path.write_text(json.dumps(ir), encoding="utf-8")
    sight = rc._scene(folder, ir, rc._Road(ir))
    a, b = np.array([[90.0, 102, 15], [92, 102, 5]]), np.array([[110.0, 102, 15], [108, 102, 5]])
    assert sight.sees(a, b).tolist() == [False, True]
