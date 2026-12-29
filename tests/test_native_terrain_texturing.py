"""The ground's look in the game (native_terrain_texturing.py): [native_ground] in the stage file, what 8 · Install
passes to the builder (gen-ir-spec.ps1 -NativeGround) and when an installed stage is out of date. No PowerShell,
builder or game."""

import json
import os
import time
import tomllib
from pathlib import Path

import pytest
from conftest import fake_stage

from acr_map_generator import install
from acr_map_generator import native_terrain_texturing as ng
from acr_map_generator.core import stage as stage_mod

BUILDER_CONFIG = Path(__file__).resolve().parents[1] / "builder" / "config" / "native-ground.toml"
STAGE = (  # a stage file that loads: each edit is checked
    'schema = "acrmg/stage"\nversion = 1\n\n[location]\nid = "x"\nname = "X"\ncountry = "ES"\n\n'
    '[stage]\nname = "T"\n\n[route]\nsurface = "GravelHard"\n\n[terrain]\nresolution = 1.0\n'
)


@pytest.fixture
def stage_file(tmp_path, monkeypatch):
    f = tmp_path / "ss1.toml"
    f.write_text(STAGE, encoding="utf-8")
    monkeypatch.setattr(stage_mod, "stage_file_for", lambda stage_id, location_id=None: f)
    monkeypatch.setattr(stage_mod, "stage_exists", lambda stage_id: True)
    monkeypatch.setattr(stage_mod, "terrain_draft_path", lambda stage_id: tmp_path / "ss1.terrain.~draft.toml")
    return f


def test_off_by_default_and_without_a_table():
    assert ng.read(STAGE) == ng.DEFAULTS
    assert ng.DEFAULTS["enabled"] is False
    assert stage_mod.StageConfig.model_validate(tomllib.loads(STAGE)).native_ground is None
    assert ng.stage_value.__module__ == ng.__name__  # what 8 · Install reads


def test_the_choices_wait_for_save_like_the_steps_others(stage_file):
    got = ng.set_settings("ss1", {"enabled": True})
    assert got["config"]["enabled"] is True and got["file"] is True
    assert stage_file.read_text(encoding="utf-8") == STAGE  # in the Terrain draft until Save
    assert stage_mod.save_terrain("ss1")
    assert tomllib.loads(stage_file.read_text(encoding="utf-8"))["native_ground"] == {
        "enabled": True,
        "land_cover": True,
    }
    ng.set_settings("ss1", {"grass": "dry", "tile_scale": 1.5, "seed": 7, "land_cover": False})
    assert ng.settings("ss1")["config"]["grass"] == "dry"  # shown as the draft has it
    stage_mod.save_terrain("ss1")
    table = tomllib.loads(stage_file.read_text(encoding="utf-8"))["native_ground"]
    assert table == {"enabled": True, "grass": "dry", "tile_scale": 1.5, "seed": 7}  # only what is not the default
    assert (
        stage_mod.StageConfig.model_validate(  # the stage file's schema takes it
            tomllib.loads(stage_file.read_text(encoding="utf-8"))
        ).native_ground.grass
        == "dry"
    )
    ng.set_settings("ss1", {"grass": None, "tile_scale": None, "seed": None})  # None: back to the default
    ng.set_settings("ss1", {"enabled": False})
    stage_mod.save_terrain("ss1")
    table = tomllib.loads(stage_file.read_text(encoding="utf-8"))["native_ground"]
    assert table == {"enabled": False}  # off with every default: the table stays, the stage was set up once


@pytest.mark.parametrize(
    "change",
    [
        {"grass": "purple"},  # not a choice
        {"verge": "green"},  # another class's choice
        {"rock_slope_deg": 30},  # not steeper than dirt's 35
        {"tile_scale": 0},
        {"colour": "red"},  # not a key
    ],
)
def test_refused_as_the_build_would(stage_file, change):
    with pytest.raises(ValueError):
        ng.set_settings("ss1", change)
    assert stage_file.read_text(encoding="utf-8") == STAGE


def test_manually_painted_ground_areas_round_trip_through_the_terrain_draft(stage_file):
    areas = [
        {"kind": "meadow", "polygon": [[26.0, 58.0], [26.001, 58.0], [26.001, 58.001], [26.0, 58.001]]},
        {"kind": "wetland", "polygon": [[26.002, 58.002], [26.003, 58.002], [26.003, 58.003], [26.002, 58.003]]},
    ]
    got = ng.set_settings("ss1", {"cover_patches": areas})
    assert got["config"]["enabled"] and got["config"]["land_cover"]
    assert [p.model_dump() if hasattr(p, "model_dump") else p for p in got["config"]["cover_patches"]] == areas
    assert stage_file.read_text(encoding="utf-8") == STAGE  # saved with the Terrain draft, not the stage yet
    assert stage_mod.save_terrain("ss1")
    table = tomllib.loads(stage_file.read_text(encoding="utf-8"))["native_ground"]
    assert table["cover_patches"] == areas
    saved = stage_mod.StageConfig.model_validate(tomllib.loads(stage_file.read_text(encoding="utf-8")))
    assert [p.model_dump() for p in saved.native_ground.cover_patches] == areas


def test_ground_cover_patch_validation_rejects_bad_coordinates():
    from acr_map_generator.native_terrain_texturing import GroundCoverPatch

    with pytest.raises(ValueError, match="three distinct"):
        GroundCoverPatch(kind="meadow", polygon=[[26.0, 58.0], [26.0, 58.0], [26.0, 58.0]])
    with pytest.raises(ValueError, match="WGS84"):
        GroundCoverPatch(kind="wetland", polygon=[[200.0, 58.0], [26.001, 58.0], [26.0, 58.001]])


def test_a_stage_without_a_file_cannot_be_set(monkeypatch):
    monkeypatch.setattr(stage_mod, "stage_exists", lambda stage_id: False)
    assert ng.settings("ss1")["file"] is False
    with pytest.raises(ValueError):
        ng.set_settings("ss1", {"enabled": True})


def test_the_builder_gets_nothing_while_it_is_off():
    assert ng.builder_value(None) is None
    assert ng.builder_value(ng.NativeGroundConfig()) is None


def test_the_builder_value_names_the_textures_and_numbers():
    v = ng.builder_value({"enabled": True, "grass": "dry", "rock_slope_deg": 60, "seed": 3})
    parts = dict(p.split("=", 1) for p in v.split(";"))
    assert parts["class_grass"] == "|".join(ng.CHOICES["grass"]["dry"][0])
    assert parts["slope_rock_deg"] == "60" and parts["slope_dirt_deg"] == "35" and parts["seed"] == "3"
    assert set(parts) == {"seed", "tile_scale", "patch_m", "slope_dirt_deg", "slope_rock_deg"} | {
        f"class_{c}" for c in ng.CLASSES
    }
    assert not any(c in v for c in '"#[] ')  # what native-ground-lib.ps1 takes in a value


def test_the_builder_value_uses_the_builder_configs_keys():
    """Every key passed is one builder/config/native-ground.toml has (its [stage] goes over [native_ground]), and the
    stage's defaults are the builder's own."""
    cfg = tomllib.loads(BUILDER_CONFIG.read_text(encoding="utf-8"))["native_ground"]
    parts = dict(p.split("=", 1) for p in ng.builder_value({"enabled": True}).split(";"))
    assert set(parts) <= set(cfg)
    for c in ng.CLASSES:
        assert tuple(cfg[f"class_{c}"]) == ng.CHOICES[c][next(iter(ng.CHOICES[c]))][0]
    assert (
        cfg["slope_dirt_deg"] == ng.DEFAULTS["dirt_slope_deg"]
        and cfg["slope_rock_deg"] == ng.DEFAULTS["rock_slope_deg"]
    )
    assert cfg["seed"] == ng.DEFAULTS["seed"] and cfg["patch_m"] == ng.DEFAULTS["patch_m"]
    assert cfg["tile_scale"] == ng.DEFAULTS["tile_scale"]


def test_land_cover_is_on_for_a_stage_set_up_now_only(stage_file):
    assert ng.DEFAULTS["land_cover"] is False
    got = ng.set_settings("ss1", {"enabled": True, "style": "alsace"})  # as the app's list does it
    assert got["config"]["land_cover"] is True
    assert ng.set_settings("ss1", {"land_cover": False})["config"]["land_cover"] is False
    ng.set_settings("ss1", {"enabled": False})
    assert ng.set_settings("ss1", {"enabled": True})["config"]["land_cover"] is False  # set up already: as it was
    stage_mod.terrain_draft_path("ss1").unlink()
    stage_file.write_text(STAGE + "\n[native_ground]\nenabled = false\n", encoding="utf-8")  # from an earlier version
    assert ng.set_settings("ss1", {"enabled": True})["config"]["land_cover"] is False
    stage_mod.terrain_draft_path("ss1").unlink()
    stage_file.write_text(STAGE, encoding="utf-8")
    assert ng.set_settings("ss1", {"enabled": True, "land_cover": False})["config"]["land_cover"] is False
    stage_mod.terrain_draft_path("ss1").unlink()
    assert ng.set_settings("ss1", {"seed": 4})["config"]["land_cover"] is False  # not turned on


def test_the_builder_gets_the_land_covers_textures_only_with_it():
    off = ng.builder_value({"enabled": True, "seed": 3})
    assert "land_cover" not in off and "class_straw" not in off  # a stage installed before stays up to date
    assert ng.builder_value({"enabled": False, "land_cover": True}) is None
    on = ng.builder_value({"enabled": True, "seed": 3, "land_cover": True})
    assert on.startswith(off + ";land_cover=1;")
    parts = dict(p.split("=", 1) for p in on.split(";"))
    for name, (textures, _) in ng.LAND_COVER.items():
        assert parts[f"class_{name}"] == "|".join(textures)
    assert not [k for k in parts if k.startswith("tile_") and k != "tile_scale"]  # the builder's own
    assert not any(c in on for c in '"#[] ')
    assert ng.spec_matches({"NativeGround": ng.spec_entry(on)}, on)
    assert not ng.spec_matches({"NativeGround": ng.spec_entry(off)}, on)


def test_the_ground_is_mixed_unless_switched_off(stage_file):
    on = ng.builder_value({"enabled": True})
    assert ng.DEFAULTS["mixed"] is True and "ground_blend" not in on  # the builder's own default
    assert ng.set_settings("ss1", {"enabled": True, "mixed": False})["config"]["mixed"] is False
    assert "ground_blend=0" in ng.builder_value({"enabled": True, "mixed": False}).split(";")
    assert ng.set_settings("ss1", {"mixed": None})["config"]["mixed"] is True


def test_the_land_cover_follows_the_region():
    greece = ng.STYLES["greece"]
    on = {**ng.DEFAULTS, **greece, "enabled": True, "land_cover": True}
    parts = dict(p.split("=", 1) for p in ng.builder_value(on).split(";"))
    assert parts["class_meadow"].endswith("T_GrassDried_01_BC") and parts["tile_meadow_m"] == "4"
    assert parts["class_crop"] == ng.LAND_COVER["crop"][0][0] and "tile_crop_m" not in parts
    assert ng.nearest_style({**greece, "rock": "lichen"}) == "greece"  # a mix keeps its region's
    assert all(ng.nearest_style(by) == s for s, by in ng.STYLES.items())
    for s, by in ng.LAND_COVER_STYLES.items():
        assert s in ng.STYLES and set(by) <= set(ng.LAND_COVER)


def test_every_land_cover_class_has_a_texture_in_every_style():
    from acr_map_generator.core import land_cover

    for style in ng.STYLES:
        by = ng.land_cover_textures(style)
        assert list(by) == list(land_cover.CLASSES[1:])
        for textures, tile in by.values():
            assert textures and all(t.startswith("/Game/") and "." not in t for t in textures) and 1 <= tile <= 5


def test_the_land_cover_classes_are_the_builder_configs():
    """Names, textures and metres as builder/config/native-ground.toml has them. The builder's part of #360 comes on a
    branch of its own: until its land_cover key is in that file there is nothing to compare, and the test skips."""
    cfg = tomllib.loads(BUILDER_CONFIG.read_text(encoding="utf-8"))["native_ground"]
    if "land_cover" not in cfg:
        pytest.skip("the builder's config has no land cover classes yet")
    assert cfg["land_cover"] is False
    for k, (textures, tile) in ng.LAND_COVER.items():
        assert (tuple(cfg[f"class_{k}"]), cfg[f"tile_{k}_m"]) == (textures, tile)


def test_the_builder_has_a_look_for_every_texture_it_mixes():
    """[ground_look.<texture>] in builder/config/native-ground.toml: without one a texture is drawn in its plain colour,
    beside others graded as the game's. Rock and the verge are not mixed."""
    looks = tomllib.loads(BUILDER_CONFIG.read_text(encoding="utf-8"))["ground_look"]
    used = {t for c in ("grass", "dirt") for textures, _ in ng.CHOICES[c].values() for t in textures}
    used |= {t for style in ng.STYLES for textures, _ in ng.land_cover_textures(style).values() for t in textures}
    assert {t.rsplit("/", 1)[1] for t in used} <= set(looks)
    for look in looks.values():
        assert set(look) == {"tile_m", "saturation", "tint", "specular", "normal", "mean"}
        assert 1 <= look["tile_m"] <= 5 and len(look["tint"]) == len(look["mean"]) == 3


def test_where_the_land_cover_map_stands(example_location, monkeypatch):
    from acr_map_generator.core import registry

    folder = example_location("ss1")
    assert ng.settings("x_t")["land_cover_map"] == "build"  # France's serves it
    monkeypatch.setitem(registry._REGISTRY, "landuse", {})
    assert ng.settings("x_t")["land_cover_map"] == "none"  # no source
    assert ng.settings("not_there")["land_cover_map"] == "none"
    monkeypatch.setattr(registry, "select", lambda kind, area: None)  # one that serves it
    assert ng.settings("x_t")["land_cover_map"] == "build"
    ir = folder / "stage_ir" / stage_mod.load_stage("x_t").config.export.stage_ir.id
    (ir / "render" / "land_cover").mkdir(parents=True)
    (ir / "stage.json").write_text("{}", encoding="utf-8")
    assert ng.settings("x_t")["land_cover_map"] == "build"  # built, without the map
    (ir / "render" / "land_cover" / "manifest.json").write_text("{}", encoding="utf-8")
    assert ng.settings("x_t")["land_cover_map"] == "ready"


def test_every_texture_is_a_game_package_path():
    for by in ng.CHOICES.values():
        for textures, text in by.values():
            assert textures and text
            assert all(t.startswith("/Game/") and "." not in t for t in textures)


def test_a_spec_matches_the_value_it_was_made_from():
    v = ng.builder_value({"enabled": True, "verge": "pebbles"})
    spec = {
        "NativeGround": json.loads(json.dumps(ng.spec_entry(v)))
    }  # as gen-ir-spec.ps1 writes it (numbers as floats)
    assert ng.spec_matches(spec, v)
    assert not ng.spec_matches(spec, ng.builder_value({"enabled": True}))  # another verge
    assert not ng.spec_matches(spec, None)  # turned off since
    assert not ng.spec_matches({}, v)  # turned on since
    assert ng.spec_matches({}, None) and ng.spec_matches({"NativeGround": {"Enabled": False}}, None)
    assert ng.spec_matches(
        {"NativeGround": {"Enabled": True, "seed": 1.0, "class_grass": ["a"]}}, "seed=1;class_grass=a"
    )


def test_install_passes_it_to_the_spec():
    args = install.spec_args(Path("ir"), "AcrMgPerafortSS1", {}, out_dir=Path("specs"), native="seed=1;tile_scale=1")
    assert args[args.index("-NativeGround") + 1] == "seed=1;tile_scale=1"
    assert "-NativeGround" not in install.spec_args(Path("ir"), "AcrMgPerafortSS1", {}, out_dir=Path("specs"))


@pytest.fixture
def builder(tmp_path, monkeypatch):
    game, work = tmp_path / "game", tmp_path / "work"
    install.mods_dir(game).mkdir(parents=True)
    install.dist_dir(work).mkdir(parents=True)
    install.specs_dir(work).mkdir(parents=True)
    monkeypatch.setattr(install.folders, "game_dir", lambda: game)
    monkeypatch.setattr(install.folders, "work_dir", lambda: work)
    monkeypatch.setattr(install.stage_spec, "read_stage", lambda sid: (fake_stage(sid), None))
    monkeypatch.setattr(install.stage_spec, "ir_folder", lambda st: tmp_path / "ir" / st.name)
    monkeypatch.setattr(install.stage_spec, "road_look", lambda st: {})
    return tmp_path


def _installed(root: Path, native: dict | None) -> None:
    now = time.time()
    ir = root / "ir" / "perafort_ss1"
    ir.mkdir(parents=True)
    (ir / "stage.json").write_text("{}", encoding="utf-8")
    os.utime(ir / "stage.json", (now - 100, now - 100))
    work, mods = root / "work", install.mods_dir(root / "game")
    spec = {"Id": "AcrMgPerafortSS1", "IrDir": str(ir), "Location": {"Row": "AcrMgPerafort"}, "Sky": {"Latitude": 41.3}}
    if native:
        spec["NativeGround"] = native
    f = install.specs_dir(work) / "acrmgperafortss1.json"
    f.write_text(json.dumps(spec), encoding="utf-8")
    os.utime(f, (now - 60, now - 60))
    for folder in (install.dist_dir(work), mods):
        c = install.container("AcrMgPerafortSS1", folder)
        c.write_bytes(b"")
        os.utime(c, (now - 50, now - 50))
    install.state_path(work).parent.mkdir(parents=True, exist_ok=True)
    install.state_path(work).write_text(json.dumps({"ids": ["AcrMgPerafortSS1"]}), encoding="utf-8")


@pytest.mark.parametrize(
    ("installed", "now", "why"),
    [
        (None, None, None),
        (None, {"enabled": True}, "the ground's look changed"),  # turned on since
        ({"enabled": True}, None, "the ground's look changed"),  # turned off since
        ({"enabled": True}, {"enabled": True}, None),
        ({"enabled": True}, {"enabled": True, "seed": 2}, "the ground's look changed"),
        ({"enabled": True}, {"enabled": True, "land_cover": True}, "the ground's look changed"),
        ({"enabled": True, "land_cover": True}, {"enabled": True, "land_cover": True}, None),
    ],
)
def test_a_stage_installed_with_another_ground_is_out_of_date(builder, monkeypatch, installed, now, why):
    _installed(builder, ng.spec_entry(ng.builder_value(installed)) if installed else None)
    monkeypatch.setattr(ng, "stage_value", lambda st: ng.builder_value(now))
    row = install.stage_states([("SS1", "perafort_ss1")], "perafort", {"location_row": "AcrMgPerafort"})["SS1"]
    assert (why in row.get("why", [])) if why else "the ground's look changed" not in row.get("why", [])


def test_the_sliders_take_the_whole_range_the_stage_file_does():
    from acr_map_generator import native_terrain_texturing as ng

    # the model's own bounds (its Fields): a value set by hand in the stage file is never clamped by the slider
    ranges = ng.settings("no_such_stage")["ranges"]
    assert ranges == {"dirt_slope_deg": [10.0, 89.0], "rock_slope_deg": [10.0, 89.0], "patch_m": [5.0, 200.0]}


def test_a_regional_style_sets_the_four_textures(stage_file):
    got = ng.set_settings("ss1", {"enabled": True, "style": "alsace", "seed": 4})
    assert got["style"] == "alsace" and {c: got["config"][c] for c in ng.CLASSES} == ng.STYLES["alsace"]
    assert got["config"]["seed"] == 4
    assert ng.set_settings("ss1", {"grass": "mossy"})["style"] == "custom"
    got = ng.set_settings("ss1", {"style": "wales"})  # every class its default
    assert got["style"] == "wales" and got["config"]["seed"] == 4
    with pytest.raises(ValueError):
        ng.set_settings("ss1", {"style": "custom"})


def test_the_first_time_on_takes_the_countrys_style(stage_file, monkeypatch):
    monkeypatch.setattr(ng, "_country", lambda st: "ES")
    assert ng.settings("ss1")["style_here"] == "greece"
    assert ng.set_settings("ss1", {"enabled": True})["style"] == "greece"
    ng.set_settings("ss1", {"style": "alsace"})
    ng.set_settings("ss1", {"enabled": False})
    assert ng.set_settings("ss1", {"enabled": True})["style"] == "alsace"  # set up already: as it was
    ng.set_settings("ss1", {"style": "wales"})  # every class's default
    ng.set_settings("ss1", {"enabled": False})
    assert ng.set_settings("ss1", {"enabled": True})["style"] == "wales"


def test_estonia_starts_with_the_boreal_style_and_mossy_forest_floor(stage_file, monkeypatch):
    monkeypatch.setattr(ng, "_country", lambda st: "EE")
    assert ng.settings("ss1")["style_here"] == "boreal"
    got = ng.set_settings("ss1", {"enabled": True})
    assert got["style"] == "boreal"
    assert got["config"]["grass"] == "green" and got["config"]["rock"] == "lichen"
    textures = ng.land_cover_textures("boreal")
    moss = ("/Game/Environments/WalesShared/TerrainTextures/T_MossyGround_00_BC",)
    assert textures["forest"][0] == moss
    assert textures["forest_conifer"][0] == moss
    assert textures["scrub"][0] == moss


def test_a_stage_set_up_before_the_styles_keeps_its_look(stage_file, monkeypatch):
    monkeypatch.setattr(ng, "_country", lambda st: "ES")
    stage_file.write_text(STAGE + "\n[native_ground]\nenabled = true\n", encoding="utf-8")
    ng.set_settings("ss1", {"enabled": False})
    assert ng.set_settings("ss1", {"enabled": True})["style"] == "wales"


def test_off_without_a_table_writes_none(stage_file):
    ng.set_settings("ss1", {"enabled": False})
    assert "native_ground" not in tomllib.loads(stage_mod.terrain_text("ss1"))


def test_the_styles_are_choices_and_the_defaults_have_one():
    for by in ng.STYLES.values():
        assert set(by) == set(ng.CLASSES)
        ng.NativeGroundConfig(**by)
    assert len({tuple(by.items()) for by in ng.STYLES.values()}) == len(ng.STYLES)
    assert ng.style_of(ng.DEFAULTS) == "wales" == ng.style_for(None) == ng.style_for("US")
    assert set(ng.COUNTRY_STYLE.values()) <= set(ng.STYLES)


def test_the_ground_look_reads_the_stage_once(example_location, monkeypatch):
    """2 · Terrain (#552): its country and its land cover map from the one stage read."""
    example_location("ss1")
    reads, real = [], stage_mod.parse_stage_file
    monkeypatch.setattr(stage_mod, "parse_stage_file", lambda text, path: reads.append(path.name) or real(text, path))
    ng.settings("x_t")
    assert len(reads) == 1
