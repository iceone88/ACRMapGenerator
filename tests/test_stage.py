import numpy as np
import pytest
from pyproj import Transformer

from acr_map_generator.core.area import Area
from acr_map_generator.core.placement import PlacementError, place_timing
from acr_map_generator.core.stage import TEMPLATE, Stage, StageError, parse_stage
from acr_map_generator.core.surfaces import SURFACES, code_materials, mesh_codes

VALID = """
schema = "acrmg/stage"
version = 1

[location]
id = "corsica"
name = "Corsica"
country = "FR"

[stage]
name = "A – B"

[route]
roads = ["D 1"]
surface = "TarmacSmooth"

[export.stage_ir]
id = "test_stage"
"""


def test_valid_minimal_stage():
    cfg = parse_stage(VALID)
    assert cfg.route.surface == "TarmacSmooth"
    assert cfg.location.surface is None
    assert cfg.timing.start is None and cfg.timing.splits == []
    assert cfg.terrain.crs is None  # set at load from the terrain provider at the start of the line
    assert [v.name for v in cfg.export.stage_ir.variants] == ["full"]
    assert cfg.export.stage_ir.variant_id(cfg.export.stage_ir.variants[0]) == "test_stage"


def test_accept_coarse_adds_a_5m_fallback_to_terrain_section():
    from acr_map_generator.core.stage import accept_coarse

    original = VALID + '\n[terrain]\ncrs = "EPSG:25830"\n'
    coarse = accept_coarse(original)
    assert "[terrain]\ncoarse = true" in coarse
    assert accept_coarse(coarse) == coarse
    assert parse_stage(coarse).terrain.coarse is True


def test_template_rejected_until_filled():
    with pytest.raises(StageError, match="TODO"):
        parse_stage(TEMPLATE.read_text(encoding="utf-8"))


def test_deprecated_format_named():
    old = VALID.replace('schema = "acrmg/stage"', 'schema = "acr-map-generator/stage"')
    with pytest.raises(StageError, match="deprecated stage format"):
        parse_stage(old)


def test_unknown_key_rejected():
    with pytest.raises(StageError, match="stage.colour"):
        parse_stage(VALID.replace('name = "A – B"', 'name = "A – B"\ncolour = "red"'))


def test_surface_names_are_acr_materials():
    with pytest.raises(StageError, match="route.surface"):
        parse_stage(VALID.replace('surface = "TarmacSmooth"', 'surface = "asphalt"'))


def test_links():
    links = '[[links]]\ntitle = "x"\nurl = "https://example.org/a"\n\n'
    text = VALID.replace("[export.stage_ir]", links + "[export.stage_ir]")
    assert parse_stage(text).links[0].url == "https://example.org/a"
    with pytest.raises(StageError, match="links.0.url"):
        parse_stage(text.replace("https://example.org/a", "example.org"))


def test_bad_country_rejected():
    with pytest.raises(StageError, match="location.country"):
        parse_stage(VALID.replace('"FR"', '"France"'))


def test_waypoints_and_hand_drawn_stretches_are_gone():
    # the line (the stage's route file) is the road: no waypoints, no hand-drawn stretches in the stage file
    for extra in (
        "[[route.waypoints]]\nlat = 42.0\nlon = 9.0\n",
        "[[centreline.manual]]\npoints = [[9.0, 42.0], [9.0, 42.01]]\n",
    ):
        with pytest.raises(StageError, match="Extra inputs"):
            parse_stage(VALID.replace("[export.stage_ir]", extra + "\n[export.stage_ir]"))


def test_one_split_rejected():
    text = VALID + "\n[timing]\nsplits = [{ lat = 42.0, lon = 9.0 }]\n"
    with pytest.raises(StageError, match="timing.splits"):
        parse_stage(text)


# A straight 3 km centreline due north from (42.0, 9.0) in Lambert-93, and points on it at given metres
T = Transformer.from_crs("EPSG:4326", "EPSG:2154", always_xy=True)
INV = Transformer.from_crs("EPSG:2154", "EPSG:4326", always_xy=True)
X0, Y0 = T.transform(9.0, 42.0)
CL = np.column_stack([np.full(301, X0), Y0 + np.arange(301) * 10.0])
S = np.arange(301) * 10.0


def _at(m: float, off: float = 0.0) -> str:
    lon, lat = INV.transform(X0 + off, Y0 + m)
    return f"{{ lat = {lat:.7f}, lon = {lon:.7f} }}"


def _stage(extra: str) -> Stage:
    cfg = parse_stage(VALID.replace("[export.stage_ir]", extra + "\n[export.stage_ir]"))
    return Stage("t", cfg, Area("t", "t", 8.99, 41.99, 9.02, 42.04, "EPSG:2154", 1.0), TEMPLATE)


def _change(m: float, surface: str) -> str:
    lon, lat = INV.transform(X0 + 3.0, Y0 + m)
    return f'[[route.surfaces]]\nsurface = "{surface}"\nlat = {lat:.7f}\nlon = {lon:.7f}\n'


def test_surface_changes_from_here_on():
    st = _stage(_change(1000, "GravelFine") + _change(2000, "TarmacSmooth"))
    runs = st.surface_runs(0.0, 3000.0, CL, S)
    assert [r["surface"] for r in runs] == ["TarmacSmooth", "GravelFine", "TarmacSmooth"]
    edges = [r["to_m"] for r in runs[:-1]]  # runs are sampled every metre
    assert edges == [pytest.approx(1000, abs=1.01), pytest.approx(2000, abs=1.01)]
    menu = st.menu_surface(runs)
    assert menu["category"] == "Tarmac" and menu["mix_pct"] == {"Tarmac": 67, "Gravel": 33}
    # Concrete counts as tarmac in the menu and has its own road material
    st = _stage(_change(1000, "Concrete"))
    runs = st.surface_runs(0.0, 3000.0, CL, S)
    assert [r["surface"] for r in runs] == ["TarmacSmooth", "Concrete"]
    assert st.menu_surface(runs)["mix_pct"] == {"Tarmac": 100}
    st = _stage(_change(1000, "SnowSweden"))
    runs = st.surface_runs(0.0, 3000.0, CL, S)
    assert st.menu_surface(runs)["mix_pct"] == {"Snow": 67, "Tarmac": 33}


def test_surface_table_is_consistent():
    codes, pms = mesh_codes(), code_materials()
    for name, s in SURFACES.items():
        assert codes[s.mesh_material] == s.code and pms[s.code] == f"PM_Surface{name}"
    # the first stages' codes stay (the builder's configs use them)
    assert (SURFACES["TarmacSmooth"].code, SURFACES["GravelHard"].code, SURFACES["GravelFine"].code) == (
        "TSD+",
        "GD0+",
        "GM0+",
    )
    assert codes["verge"] == "DB0+" and pms["GRS+"] == "PM_SurfaceGrass"
    assert len(set(codes.values())) == len(codes)  # one code per mesh material
    assert {s.call for s in SURFACES.values()} <= {"OnAsphalt", "OnConcrete", "OnGravel", "OnSnow", "OnIce"}


def test_surface_change_off_the_road_rejected():
    lon, lat = INV.transform(X0 + 80.0, Y0 + 500)
    st = _stage(f'[[route.surfaces]]\nsurface = "GravelHard"\nlat = {lat:.7f}\nlon = {lon:.7f}\n')
    with pytest.raises(PlacementError, match="further than 30 m"):
        st.surface_at([0.0], CL, S)


def test_timing_placed_and_checked():
    st = _stage(
        f"[timing]\nstart = {_at(150)}\nsplits = [{_at(1000)}, {_at(2000, 5)}]\nfinish = {_at(2800)}\nstop = {_at(2900)}\n"
    )
    plan = place_timing(st, CL, S)
    assert plan.start == pytest.approx(150, abs=0.5) and plan.stop == pytest.approx(2900, abs=0.5)
    assert [round(x) for x in plan.splits] == [1000, 2000]

    # more than two splits, as the game's own stages have (#209): each placed, in order
    many = ", ".join(_at(m) for m in (600, 1200, 1800, 2400))
    plan = place_timing(_stage(f"[timing]\nstart = {_at(150)}\nsplits = [{many}]\nfinish = {_at(2800)}\n"), CL, S)
    assert [round(x) for x in plan.splits] == [600, 1200, 1800, 2400]

    with pytest.raises(PlacementError, match="out of order"):
        place_timing(_stage(f"[timing]\nstart = {_at(2000)}\nfinish = {_at(1000)}\n"), CL, S)
    with pytest.raises(PlacementError, match="before the start"):
        place_timing(_stage(f"[timing]\nstart = {_at(40)}\n"), CL, S)
    with pytest.raises(PlacementError, match="after the stop"):
        place_timing(_stage(f"[timing]\nstop = {_at(2995)}\n"), CL, S)


def test_docs_list_every_surface():
    # adding a surface to core/surfaces.py means documenting it where stage-file authors look
    from acr_map_generator.core.paths import INSTALL_DIR as PROJECT_ROOT
    from acr_map_generator.core.surfaces import SURFACE_NAMES

    for doc in ("docs/stage-format.md", "docs/route-import.md", "locations/_template.toml"):
        text = (PROJECT_ROOT / doc).read_text(encoding="utf-8")
        missing = [n for n in SURFACE_NAMES if f"`{n}`" not in text and n not in text]
        assert not missing, f"{doc} does not list {missing}"


def test_look_defaults_and_round_trip():
    from acr_map_generator.core.stage import LOOK_DEFAULTS, read_look, set_look

    assert read_look(VALID) == LOOK_DEFAULTS
    text = set_look(VALID, {"road_look": {"Tarmac": "alsace"}, "guardrails": True})
    cfg = parse_stage(text)
    assert cfg.install.road_look == {"Tarmac": "alsace"} and cfg.export.stage_ir.id == "test_stage"
    assert 'road_look = { Tarmac = "alsace" }' in text
    assert cfg.roadside.enabled and cfg.roadside.guardrails and not cfg.roadside.ditches
    assert read_look(text) == LOOK_DEFAULTS | {"road_look": {"Tarmac": "alsace"}, "guardrails": True}
    # again, another kind: one road_look line (both kinds), one [roadside] table
    text = set_look(text, {"road_look": {"Gravel": "greece"}, "ditches": True})
    assert text.count("road_look") == 1 and text.count("[roadside]") == 1
    want = {"Tarmac": "alsace", "Gravel": "greece"}
    assert read_look(text) == LOOK_DEFAULTS | {"road_look": want, "guardrails": True, "ditches": True}
    assert parse_stage(text).install.road_look == want
    # auto takes one kind out, the other stays
    text = set_look(text, {"road_look": {"Tarmac": "auto"}})
    assert read_look(text)["road_look"] == {"Gravel": "greece"}
    # back to the defaults: road_look gone, roadside off
    text = set_look(text, {"road_look": "auto", "guardrails": False, "ditches": False})
    assert "road_look" not in text and read_look(text) == LOOK_DEFAULTS
    assert not parse_stage(text).roadside.enabled


def test_look_keeps_other_roadside_keys():
    from acr_map_generator.core.stage import ADVANCED_DEFAULTS, read_look, set_look

    text = VALID + "\n[roadside]\nenabled = true\nwalls = false\nditch_depth_m = 0.3\n"
    want = {"road_look": {}, "guardrails": True, "parapets": True, "ditches": True, "walls": False, "rockfaces": True}
    assert read_look(text) == want | {"road_lines": True, "advanced": ADVANCED_DEFAULTS}  # a kind not written: on
    text = set_look(text, {"ditches": False})
    rs = parse_stage(text).roadside
    assert rs.enabled and rs.guardrails and not rs.ditches and not rs.walls and rs.ditch_depth_m == 0.3


def test_advanced_settings():
    from acr_map_generator.core.stage import ADVANCED_DEFAULTS, read_advanced, set_look

    assert read_advanced(VALID) == ADVANCED_DEFAULTS
    assert ADVANCED_DEFAULTS["roadside"]["guardrail_bend_radius_m"] == 80.0
    assert ADVANCED_DEFAULTS["road_lines"]["centre"] == "auto"
    text = VALID + "\n[roadside]\nenabled = true\nwalls = false\n"
    change = {"roadside": {"guardrail_bend_radius_m": 120, "edge_strip_m": 0}, "road_lines": {"centre": "dashed"}}
    text = set_look(text, {"advanced": change})
    cfg = parse_stage(text)
    assert cfg.roadside.guardrail_bend_radius_m == 120 and cfg.roadside.edge_strip_m == 0
    assert cfg.roadside.enabled and not cfg.roadside.walls  # the table's other keys stay
    assert cfg.road_lines.centre == "dashed" and cfg.road_lines.enabled
    assert "guardrail_bend_radius_m = 120.0" in text  # as the build reads it
    adv = read_advanced(text)
    assert adv["roadside"] == ADVANCED_DEFAULTS["roadside"] | {"guardrail_bend_radius_m": 120.0, "edge_strip_m": 0.0}
    stones = set_look(VALID, {"advanced": {"roadside": {"loose_stones_pct": 150}}})
    assert parse_stage(stones).roadside.loose_stones_pct == 150 and not parse_stage(stones).roadside.built
    # None: back to the default, taken out of the file
    text = set_look(text, {"advanced": {"roadside": {"guardrail_bend_radius_m": None}}})
    assert "guardrail_bend_radius_m" not in text and "edge_strip_m = 0.0" in text
    road_lines_default = set_look(text, {"advanced": {"road_lines": {"centre": None}}})
    assert "[road_lines]" not in road_lines_default  # nothing left in it: the table goes
    # a table the file lacks is written only when a key is set
    assert "[road_lines]" not in set_look(VALID, {"advanced": {"road_lines": {"centre": None}}})
    # checked as the build checks them
    for bad in (
        {"roadside": {"edge_strip_m": 2}},
        {"roadside": {"loose_stones_pct": 250}},
        {"road_lines": {"centre": "zigzag"}},
        {"roadside": {"walls": False}},
        {"sea": {"x": 1}},
    ):
        with pytest.raises(StageError):
            set_look(text, {"advanced": bad})


def test_look_rejects_an_unknown_asphalt():
    from acr_map_generator.core.stage import set_look

    with pytest.raises(StageError):
        set_look(VALID, {"road_look": "moon"})
    with pytest.raises(StageError):  # a gravel look for tarmac
        set_look(VALID, {"road_look": {"Tarmac": "wales"}})
    with pytest.raises(StageError):  # not a surface kind
        set_look(VALID, {"road_look": {"Ice": "vargasen"}})
    with pytest.raises(StageError):  # read from the file: the same check
        parse_stage(VALID + '\n[install]\nroad_look = { Snow = "alsace" }\n')


def test_gravel_and_snow_looks():
    from typing import get_args

    from acr_map_generator.core.stage import ROAD_AUTO, ROAD_LOOKS, RoadLook, read_look, set_look

    assert {s for by in ROAD_LOOKS.values() for s in by} == {"Tarmac", "Gravel", "Snow"} == set(ROAD_AUTO)
    assert set(get_args(RoadLook)) == {"auto", *ROAD_LOOKS}
    text = set_look(VALID, {"road_look": {"Gravel": "wales", "Snow": "vargasen"}})
    assert read_look(text)["road_look"] == {"Gravel": "wales", "Snow": "vargasen"} and text.count("[install]") == 1
    assert parse_stage(text).install.road_look == {"Gravel": "wales", "Snow": "vargasen"}
    # one look, as written before the looks were per kind, meant the gravel's: its gravel only when it has one (#100)
    old = VALID + '\n[install]\nroad_look = "greece"\n'
    assert parse_stage(old).install.road_look == {"Gravel": "greece"}
    assert read_look(old)["road_look"] == {"Gravel": "greece"}
    assert parse_stage(VALID + '\n[install]\nroad_look = "alsace"\n').install.road_look == {"Tarmac": "alsace"}
    # [install]'s other keys stay; auto drops road_look only
    text = text.replace("road_look = {", "keep = true\nroad_look = {")
    text = set_look(text, {"road_look": "auto"})
    assert "road_look" not in text and "[install]" in text and "keep = true" in text


def test_every_look_has_a_builder_style():
    import tomllib
    from pathlib import Path

    from acr_map_generator.core.stage import ROAD_LOOKS

    text = (Path(__file__).parents[1] / "builder" / "config" / "visuals.toml").read_text(encoding="utf-8")
    textured = tomllib.loads(text[: text.index("[checks]")])["textured"]  # [checks] has regexes tomllib refuses
    for look, by in ROAD_LOOKS.items():
        for surface, (style, _text) in by.items():
            assert style in textured and style.startswith(surface.lower()), (look, surface)


def test_a_dirt_look_is_three_soils_on_elatias_road():
    """config/visuals.toml's dirt roads as the builder's RoadSoil.cs reads them, and their names in each language."""
    import json
    import tomllib
    from pathlib import Path

    from acr_map_generator.core.stage import ROAD_LOOKS

    root = Path(__file__).parents[1]
    text = (root / "builder" / "config" / "visuals.toml").read_text(encoding="utf-8")
    config = tomllib.loads(text[: text.index("[checks]")])
    textured, template = config["textured"], config["dr2_textures"]["soil_mic_template"]
    looks = {
        look: by["Gravel"][0]
        for look, by in ROAD_LOOKS.items()
        if "Gravel" in by and "soil_texture_1" in textured.get(by["Gravel"][0], {})
    }
    soils = {name for name, own in textured.items() if isinstance(own, dict) and "soil_texture_1" in own}
    assert set(looks.values()) == soils and len(soils) == 9
    layout = {k: v for k, v in textured["gravel_elatia"].items() if k.startswith("road")}
    assert layout["road"] == template
    sizes = {"Tile": 2, "AlbedoControls": 3, "Color": 3}
    known = {f"soil_texture_{i}" for i in (1, 2, 3)}
    known |= {f"soil_Layer{i}{part}" for i in (1, 2, 3) for part in (*sizes, "HeightContrast")}
    known |= {f"soil_RoadHeightBlend_{part}" for part in ("CenterMultiply", "CenterPower")}
    known |= {f"soil_RoadHeightBlend_Layer{i}HeightValue" for i in (1, 2, 3)}
    # what each look is named after: the soil in its wheel tracks, and red's loose soil (as tracks it shows ribs)
    tracks = {
        "gravel_dirt": "T_DirtGround_01_BC",
        "gravel_dirt_stony": "T_DirtGround_01_BC",
        "gravel_dirt_dark": "T_TrampledSoil_BC",
        "gravel_dirt_red": "T_TrampledSoil_BC",
        **dict.fromkeys(
            ("gravel_smooth", "gravel_smooth_light", "gravel_smooth_dark", "gravel_light", "gravel_dark"),
            "T_DirtGround_01_BC",
        ),
    }
    assert textured["gravel_dirt_stony"]["soil_texture_2"].endswith("/T_SoilAndGravel_01_BC")
    assert textured["gravel_dirt_red"]["soil_texture_2"].endswith("/T_DryMudGroundVbigfc2lw_C")
    for name in soils:
        own = textured[name]
        # its UVs and edge are that road's
        assert {k: v for k, v in own.items() if k.startswith("road")} == layout, name
        textures = [own[f"soil_texture_{i}"] for i in (1, 2, 3)]
        assert len(set(textures)) == 3, name
        assert textures[0].endswith("/" + tracks[name]), name
        assert {k for k in own if k.startswith("soil_")} <= known, name
        assert all(t.startswith("/Game/") and t.endswith(("_BC", "_B", "_C")) for t in textures), name
        for i in (1, 2, 3):
            for part, n in sizes.items():
                assert len(own[f"soil_Layer{i}{part}"]) == n, (name, i, part)
    for code in ("en", "ko"):
        web = root / "src" / "acr_map_generator" / "gui" / "web"
        names = json.loads((web / "locales" / code / "map.json").read_text(encoding="utf-8"))
        shown = {look: names[f"map.look.name.{look}"] for look in looks}
        assert len({s.split(":")[0] for s in shown.values()}) == 9
        if code == "en":
            assert shown == {look: ROAD_LOOKS[look]["Gravel"][1] for look in looks}


def test_no_look_draws_a_straight_line_beside_gravel():
    import tomllib
    from pathlib import Path

    def sat(x):
        return min(max(x, 0.0), 1.0)

    def ground(mix, u, height):  # the share of ground the strip's shader draws (builder: RoadEdges.cs)
        r, g, b, a = mix
        return sat(2 * sat(sat((height - 0.5) * b + 0.5) * a - 1 + 2 * sat((u - 0.5) * g + 0.5) * r) - 0.5)

    text = (Path(__file__).parents[1] / "builder" / "config" / "visuals.toml").read_text(encoding="utf-8")
    textured = tomllib.loads(text[: text.index("[checks]")])["textured"]
    styles = {name: {**textured, **own} for name, own in textured.items() if isinstance(own, dict)}
    blends = {name: style for name, style in styles.items() if style.get("road_edge_blend")}
    dirt = {name for name in styles if name.startswith("gravel_dirt")}
    assert {"gravel", "gravel_hard", "gravel_fine", "gravel_elatia"} | dirt <= set(blends) and len(dirt) == 4
    for name, style in blends.items():
        mix = style["road_edge_blend_mix"]
        for height in (0, 0.25, 0.5, 0.75, 1):
            assert ground(mix, 0, height) == 0 and ground(mix, 0.9, height) == 1, (name, height)
        assert style["road_edge_ragged_m"] > 0, name
    assert styles["ditch_gravel"]["road_edge_ragged_m"] > 0
    for name in ("dirt", "dirt_stony", "dirt_dark", "dirt_red"):  # beside a dirt road: worn into the bank as gravel's
        assert {k: v for k, v in styles[f"ditch_{name}"].items() if k != "road_edge_ground"} == {
            k: v for k, v in styles["ditch_gravel"].items() if k != "road_edge_ground"
        }, name
    assert ground([1, 1, 2, 3], 0, 0.75) > 0  # the game's own roadsides: grass at full on the inner line


def test_roadside_runs_in_the_stage_file():
    from acr_map_generator.core.stage import read_look, set_look, set_roadside_runs

    runs = [
        {"kind": "guardrail", "side": "left", "start": [1.25, 41.19], "end": [1.26, 41.18]},
        {"kind": "ditch", "side": "right", "start": [1.25, 41.19], "end": [1.251, 41.189]},
        {
            "kind": "ditch",
            "side": "left",
            "start": [1.25, 41.19],
            "end": [1.251, 41.189],
            "depth_m": 0.25,
            "finish": "gravel",
        },
    ]
    far = {
        "kind": "crowd_barrier_line",
        "side": "left",
        "start": [1.25, 41.19],
        "end": [1.251, 41.189],
        "offset_m": 3.5,
    }
    own = parse_stage(set_roadside_runs(VALID, [far, far | {"offset_m": None}])).roadside.runs
    assert [r.offset_m for r in own] == [3.5, None]  # a fence's or crowd barrier's own distance from the road
    text = set_roadside_runs(VALID, runs)
    rs = parse_stage(text).roadside
    assert (
        rs.enabled and [r.kind for r in rs.runs] == ["guardrail", "ditch", "ditch"] and rs.runs[0].end == (1.26, 41.18)
    )
    # a ditch's own depth and lining, written only when set; the stage's lining by default concrete
    assert (rs.runs[1].depth_m, rs.runs[1].finish) == (None, None) and (rs.runs[2].depth_m, rs.runs[2].finish) == (
        0.25,
        "gravel",
    )
    assert 'depth_m = 0.25, finish = "gravel" }' in text and text.count("depth_m") == 1
    assert rs.ditch_finish == "concrete" and rs.ditch_depth_m == 0.12
    runs = runs[:2]
    text = set_roadside_runs(VALID, runs)
    rs = parse_stage(text).roadside
    # the kinds changed: the runs stay
    text = set_look(text, {"ditches": False})
    rs = parse_stage(text).roadside
    assert len(rs.runs) == 2 and not rs.ditches and read_look(text)["guardrails"]
    # every kind unticked: the runs placed are still built ([roadside] stays enabled); none left, it goes off
    none = {k: False for k in ("guardrails", "parapets", "ditches", "walls", "rockfaces")}
    text_off = set_look(text, none)
    assert parse_stage(text_off).roadside.enabled
    assert not parse_stage(set_roadside_runs(text_off, [])).roadside.enabled
    # none placed (all removed) is not the same as not placed (the rules)
    assert parse_stage(set_roadside_runs(text, [])).roadside.runs == []
    assert parse_stage(set_roadside_runs(text, None)).roadside.runs is None
    with pytest.raises(ValueError, match="kind"):
        set_roadside_runs(VALID, [{"kind": "hedge", "side": "left", "start": [1, 2], "end": [3, 4]}])


def test_a_look_per_surface_stretch():
    """[route] look and [[route.surfaces]] look: one of its surface's kind (core/surfaces.py looks_for), none for a
    surface that takes no look; [install] road_look (before the looks per stretch) fills the stretches without one."""
    stretch = '\n[[route.surfaces]]\nsurface = "GravelHard"\nlook = "wales"\nlat = 42.1\nlon = 9.1\n'
    text = VALID.replace('surface = "TarmacSmooth"\n', 'surface = "TarmacSmooth"\nlook = "alsace_dark"\n') + stretch
    cfg = parse_stage(text)
    assert cfg.route.look == "alsace_dark" and cfg.route.surfaces[0].look == "wales"
    with pytest.raises(StageError, match="look 'wales' for TarmacSmooth"):
        parse_stage(VALID.replace('surface = "TarmacSmooth"\n', 'surface = "TarmacSmooth"\nlook = "wales"\n'))
    with pytest.raises(StageError, match="takes none"):
        parse_stage(VALID + '\n[[route.surfaces]]\nsurface = "Concrete"\nlook = "alsace"\nlat = 42.1\nlon = 9.1\n')
    # an older file: its road_look per kind becomes the look of each stretch of that kind without one
    old = VALID + '\n[[route.surfaces]]\nsurface = "GravelFine"\nlat = 42.1\nlon = 9.1\n'
    old += '\n[[route.surfaces]]\nsurface = "Concrete"\nlat = 42.2\nlon = 9.2\n'
    cfg = parse_stage(old + '\n[install]\nroad_look = { Tarmac = "alsace", Gravel = "elatia" }\n')
    assert [cfg.route.look, *(x.look for x in cfg.route.surfaces)] == ["alsace", "elatia", None]
    cfg = parse_stage(old + '\n[install]\nroad_look = "greece"\n')  # one look, as before the kinds: the gravel's
    assert [cfg.route.look, *(x.look for x in cfg.route.surfaces)] == [None, "greece", None]


def test_placed_runs_are_built_in_an_old_file_turned_off():
    # a stage file from before 0.7.0: runs placed, then every kind ticked off (written as enabled = false)
    from acr_map_generator.core.stage import set_roadside_runs

    runs = [{"kind": "guardrail", "side": "left", "start": [1.25, 41.19], "end": [1.26, 41.18]}]
    text = set_roadside_runs(VALID, runs).replace("enabled = true", "enabled = false", 1)
    rs = parse_stage(text).roadside
    assert not rs.enabled and rs.runs and rs.built
    assert not parse_stage(VALID).roadside.built  # no [roadside]: nothing


def test_the_roads_look_builds_the_exports_again():
    from acr_map_generator import pipeline
    from acr_map_generator.core.surfaces import ROAD_LOOKS

    st = _stage("")
    before = pipeline._stage_params(st)
    st.config.route.look = next(iter(ROAD_LOOKS))
    assert pipeline._stage_params(st) != before  # stage_ir and package are made again


def test_the_terrain_sliders_stay_within_what_the_stage_file_takes():
    """Each slider of the Terrain step's advanced settings (core.stage.ADVANCED_RANGES, given to the page) is one of
    its settings, lies within the model's bounds, and reaches its default."""
    import annotated_types as at

    from acr_map_generator.core.stage import ADVANCED, ADVANCED_MODELS, ADVANCED_RANGES

    for table, sliders in ADVANCED_RANGES.items():
        for key, (lo, hi, step) in sliders.items():
            assert key in ADVANCED[table], (table, key)
            field = ADVANCED_MODELS[table].model_fields[key]
            assert lo < hi and step > 0, (table, key)
            assert lo <= field.default <= hi, (table, key, field.default)
            for m in field.metadata:
                if isinstance(m, at.Ge):
                    assert lo >= m.ge, (table, key)
                elif isinstance(m, at.Gt):
                    assert lo > m.gt, (table, key)
                elif isinstance(m, at.Le):
                    assert hi <= m.le, (table, key)
                elif isinstance(m, at.Lt):
                    assert hi < m.lt, (table, key)


def test_a_gravel_ditch_beside_a_dirt_road_is_drawn_in_its_soil():
    """Each dirt look's gravel ditch (core/surfaces.py DIRT_DITCHES) has a lining in the builder: the soil of the road's
    loose middle and sides (its soil_texture_2), its edge worn into the bank in the same."""
    import tomllib
    from pathlib import Path

    from acr_map_generator.core.surfaces import DIRT_DITCHES, OTHER_MESH_MATERIALS

    text = (Path(__file__).parents[1] / "builder" / "config" / "visuals.toml").read_text(encoding="utf-8")
    textured = tomllib.loads(text[: text.index("[checks]")])["textured"]
    for style, mat in DIRT_DITCHES.items():
        code = OTHER_MESH_MATERIALS[mat][0]
        lining = textured[f"ground_look_{code}"]
        soil = textured[style]["soil_texture_2"]
        assert textured[f"ground_{lining}_texture"] == soil, style
        assert textured[f"ditch_{lining}"]["road_edge_ground"] == soil, style
        assert textured[f"ground_{lining}_tile_m"] > 0
        assert code not in textured["road_edge_open_codes"]  # a lining, not the ground beside it
