"""Catalonia: the ICGC's own LiDAR terrain model before Copernicus, only inside Catalonia (no network)."""

from acr_map_generator.core import registry
from acr_map_generator.core.area import Area
from acr_map_generator.core.crs import stage_crs
from acr_map_generator.sources.terrain import icgc_met


def test_catalonia_uses_its_own_lidar():
    osona = Area("c", "c", 2.20, 41.90, 2.26, 41.95, "EPSG:25831", 0.5)
    assert registry.select("terrain", osona).info.id == "icgc_met"
    assert registry.country_at(2.23, 41.92) == "ES"
    assert stage_crs(2.23, 41.92, "ES") == "EPSG:25831"  # the ICGC's own grid: read without reprojecting
    # in the envelope but outside Catalonia's border: Spain's 5 m MDT05
    fraga = Area("a", "a", 0.33, 41.50, 0.37, 41.54, "EPSG:25831", 1.0)
    vinaros = Area("v", "v", 0.45, 40.45, 0.49, 40.49, "EPSG:25831", 1.0)
    assert registry.select("terrain", fraga).info.id == "es_ign_mdt05"
    assert registry.select("terrain", vinaros).info.id == "es_ign_mdt05"


def test_the_file_read_follows_the_grid():
    assert icgc_met.file_for(0.5).endswith("-50cm-2021-2023.tif")
    assert icgc_met.file_for(0.25).endswith("-50cm-2021-2023.tif")  # finer than any: the finest
    assert icgc_met.file_for(1.0).endswith("-1m-2021-2023.tif")
    assert icgc_met.file_for(4.0).endswith("-1m-2021-2023.tif")
    assert icgc_met.file_for(20.0).endswith("-5m-2021-2023.tif")
