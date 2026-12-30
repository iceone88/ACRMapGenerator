"""Spain's PNOA-LiDAR tiles (sources/pointcloud/spain_pnoa.py): their names, and the stage read from the folder
the user puts them in."""

import numpy as np
import pytest
from test_laz import _write_laz

from acr_map_generator.core import registry
from acr_map_generator.core.area import Area
from acr_map_generator.sources import cnig
from acr_map_generator.sources.pointcloud import spain_pnoa as es

NAME = "PNOA_2023_VAL_738-4461_H30_NPC02.laz"


@pytest.fixture(autouse=True)
def folder(tmp_path):
    d = cnig.folder(tmp_path, cnig.POINTS)
    d.mkdir(parents=True)
    return d


def area(project):
    return Area("p", "p", -0.198, 40.259, -0.190, 40.264, "EPSG:25830", 1.0, root=project / "ss1" / "build")


def test_a_name_gives_the_north_west_corner():
    t = es.parse(NAME)
    assert t.box == (738_000, 4_460_000, 739_000, 4_461_000)  # as the points of the real file lie
    assert (t.year, t.zone, t.npc, t.file) == (2023, 30, 2, NAME)
    assert es.parse("PNOA-2023-VAL-738-4461-H30-NPC02.laz") == t  # as the site lists it
    assert es.parse("PNOA_2023_VAL_738-4461_H30_NPC02.laz.part") is None


def test_the_squares_near_a_road():
    pts = np.array([(738_100.0, 4_460_500.0), (738_900.0, 4_460_500.0)])
    assert es.squares(pts, 50, 30) == {(30, 738, 4461)}
    assert es.squares(pts, 150, 30) == {(30, 737, 4461), (30, 738, 4461), (30, 739, 4461)}


def test_a_stage_there_uses_the_folders_tiles(folder, tmp_path):
    with pytest.raises(LookupError):
        registry.select("pointcloud", area(tmp_path))
    (folder / "PNOA_2023_VAL_738-4461_H31_NPC02.laz").write_bytes(b"")  # the same numbers in another zone
    with pytest.raises(LookupError):
        registry.select("pointcloud", area(tmp_path))
    rng = np.random.default_rng(1)
    x, y = 738_000 + rng.uniform(0, 1000, 5000), 4_460_000 + rng.uniform(0, 1000, 5000)
    _write_laz(folder / NAME, x, y, np.full(5000, 600.0), 500, 2, 0x11)
    (folder / NAME.replace("NPC02", "NPC01").replace("2023", "2024")).write_bytes(b"")  # not gone over
    p = registry.select("pointcloud", area(tmp_path))
    assert p.info.id == "es_pnoa_laz_h30"
    assert p.state(area(tmp_path)) == [NAME]
    (tile,) = p.tiles((738_100, 4_460_100, 738_900, 4_460_900), folder)
    pts = np.array([(738_500.0, 4_460_500.0)])
    got, cost = p.read_near(tile["url"], pts, 100, tmp_path)
    assert len(got.x) == int((np.hypot(x - 738_500, y - 4_460_500) <= 100).sum()) == pytest.approx(157, abs=40)
    assert cost["requests"] == 0
    assert not len(p.read_near(tile["url"], pts + 5000, 100, tmp_path)[0].x)
