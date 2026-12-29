"""Numbers the app and the builder (builder/: C# acr-ref and its PowerShell scripts) each write down for the same
thing: read from the builder's source, so that changing one side alone fails here instead of in the game."""

import re
import tomllib
from pathlib import Path

from acr_map_generator.core.placement import MIN_AFTER_STOP_M
from acr_map_generator.export.stage_ir import HOST_FIT
from acr_map_generator.install import sky_date

BUILDER = Path(__file__).parents[1] / "builder"
STAGE_BUILD = (BUILDER / "tools" / "acr-ref" / "StageBuild.cs").read_text(encoding="utf-8")
VISUALS_CONFIG = tomllib.loads((BUILDER / "config" / "visuals.toml").read_text(encoding="utf-8"))
GAME_GATES = (BUILDER / "tools" / "acr-ref" / "Visuals.GameGates.cs").read_text(encoding="utf-8")


def _one(pattern: str, text: str) -> re.Match:
    found = list(re.finditer(pattern, text))
    assert len(found) == 1, f"{pattern!r}: {len(found)} matches in the builder's source (expected one)"
    return found[0]


def test_start_and_finish_use_the_stock_rally_gantry_at_banner_height():
    """The stock ACR gantry is the start/finish banner; scale only its vertical axis to 2.5 m."""
    markers = VISUALS_CONFIG["markers"]
    assert markers["gate_game_height_m"] == 2.5
    assert markers["gate_height_m"] == markers["gate_game_height_m"]
    _one(r"const double NativeHeightM = 4\\.0;", GAME_GATES)
    _one(r"public static double GameGateHeightM\\(Toml cfg\\)", GAME_GATES)
    _one(r"double zScale = GameGateHeightScale\\(cfg\\), height = GameGateHeightM\\(cfg\\);", GAME_GATES)
    _one(r"0, 0, zScale, 0,", GAME_GATES)
    _one(r'\["height_m"\] = Math.Round\(gate.M\[10\] \* NativeHeightM, 2\)', GAME_GATES)


def test_the_oodle_library_expected_is_the_one_of_the_cue4parse_used():
    """OodleFile's SHA-256 is of the library that one CUE4Parse version downloads: with another version, take the new
    file's hash too (OodleFile.Sha256 and CueVersion)."""
    tools = BUILDER / "tools"
    cue = _one(r'CueVersion = "([^"]+)"', (tools / "acr-ref" / "OodleFile.cs").read_text(encoding="utf-8")).group(1)
    for project in (tools / "acr-ref" / "AcrRef.csproj", tools / "acr-additive" / "AcrAdditive.csproj"):
        used = _one(r'Include="CUE4Parse" Version="([^"]+)"', project.read_text(encoding="utf-8")).group(1)
        assert used == cue, project.name


def test_the_host_fit_is_the_builders_safe_region_less_its_slack():
    """HOST_FIT (fit_host sections) is Hafren South's safe XZ region less the minimum slack on each side, as the
    builder places a route (StageBuild.SafeMin/Max, slack < 30 m refused)."""
    m = _one(r"SafeMinX = (-?\d+), SafeMaxX = (-?\d+), SafeMinZ = (-?\d+), SafeMaxZ = (-?\d+);", STAGE_BUILD)
    min_x, max_x, min_z, max_z = (float(v) for v in m.groups())
    slack = float(_one(r"if \(best\.slack < (\d+)\) throw", STAGE_BUILD).group(1))
    assert HOST_FIT == (max_x - min_x - 2 * slack, max_z - min_z - 2 * slack)


def test_the_road_after_the_stop_is_what_the_builder_keeps_before_the_road_end():
    """The builder keeps the stop zone's actors (EndSequenceTrigger, PostRaceCamera) this far before the end of the
    road (UE cm); the app asks for at least that much road after the stop."""
    cm = float(_one(r"maxS = newLine\.Length - (\d+);", STAGE_BUILD).group(1))
    assert MIN_AFTER_STOP_M == cm / 100


def test_the_sky_date_is_the_builders():
    """The app shows the sky's time zone on the date the builder gives the sky (gen-ir-spec.ps1): a summer day of
    the stage's hemisphere."""
    text = (BUILDER / "scripts" / "gen-ir-spec.ps1").read_text(encoding="utf-8")
    m = _one(r"Year = (\d+); Month = \$\(if \(\$lat -lt 0\) \{ (\d+) \} else \{ (\d+) \}\); Day = (\d+)", text)
    year, south, north, day = (int(v) for v in m.groups())
    assert sky_date(45.0) == (year, north, day)
    assert sky_date(-33.0) == (year, south, day)


def test_the_difficulty_bands_and_the_location_rule_are_the_builders():
    """The menu's difficulty bands (DT_TracksDifficultiesRanges) and the location's value (the mean of its stages'
    rounded half up) in the app's preview are MenuDifficulty.cs's."""
    from acr_map_generator.export import difficulty

    text = (BUILDER / "tools" / "acr-additive" / "MenuDifficulty.cs").read_text(encoding="utf-8")
    m = _one(r'Bands = \[\("Easy", (\d+), (\d+)\), \("Medium", (\d+), (\d+)\), \("Hard", (\d+), (\d+)\)\];', text)
    lo = [int(v) for v in m.groups()]
    assert difficulty.BANDS == (("Easy", lo[0], lo[1]), ("Medium", lo[2], lo[3]), ("Hard", lo[4], lo[5]))
    _one(r"\(int\)Math\.Floor\(levels\.Average\(\) \+ 0\.5\)", text)
    assert difficulty.location_level([8, 6, 9, 6]) == 7 and difficulty.location_level([5, 6]) == 6


def test_gen_ir_spec_reads_the_difficulty_the_app_writes():
    """gen-ir-spec.ps1 passes each row's Stage IR difficulty.level (export/difficulty.py; a variant's from its own file)
    as its DifficultyLevel."""
    text = (BUILDER / "scripts" / "gen-ir-spec.ps1").read_text(encoding="utf-8")
    _one(r"\$d = \$irOf\[.*\]\.difficulty", text)
    _one(r"\$level = \[int\]\$d\.level", text)
    _one(r"\$row\.DifficultyLevel = \$level", text)


def test_gen_ir_spec_reads_the_road_width_the_app_writes():
    """gen-ir-spec.ps1 passes the Stage IR's difficulty.width_m (export/difficulty.py) as the variant's RoadWidth, the
    menu's AverageRoadWidness (MenuRoadWidth.cs)."""
    text = (BUILDER / "scripts" / "gen-ir-spec.ps1").read_text(encoding="utf-8")
    _one(r"\$width = \[math\]::Round\(\[double\]\$d\.width_m, 1\)", text)
    _one(r"\$row\.RoadWidth = \$width", text)
    additive = BUILDER / "tools" / "acr-additive"
    _one(r'"AverageRoadWidness"\);', (additive / "MenuRoadWidth.cs").read_text(encoding="utf-8"))
    _one(r"MenuRoadWidth\.Apply\(", (additive / "Registry.cs").read_text(encoding="utf-8"))
