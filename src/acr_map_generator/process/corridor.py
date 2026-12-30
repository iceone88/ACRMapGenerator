"""Fine terrain corridor: fetch a higher-resolution DTM only around the stage route.

A full stage area at 0.5 m would be ~200 M cells. The corridor is a set of TILE-sized tiles (on a
global grid in the projected CRS) that intersect the centreline buffered by BUFFER metres. Each tile
is fetched with a small overlap so bilinear sampling never falls back to the base DTM at tile edges.
core.raster.load_terrain() layers these tiles over the base DTM.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..core import manifest, registry
from ..core.files import read_line
from ..core.stage import Stage

FINE_RES = 0.5  # m
TILE = 256.0  # m
BUFFER = 60.0  # m either side of the centreline
OVERLAP = 2.0  # m fetched beyond each tile edge


def route_tiles(line: np.ndarray, buffer: float, tile: float) -> list[tuple[int, int]]:
    """Grid tiles (ix, iy) of `tile` m touched by the line buffered by `buffer` m."""
    seg = np.hypot(*np.diff(line, axis=0).T)
    s = np.r_[0, np.cumsum(seg)]
    t = np.arange(0, s[-1], 10.0)
    pts = np.column_stack([np.interp(t, s, line[:, 0]), np.interp(t, s, line[:, 1])])
    ring = np.array([[dx, dy] for dx in (-buffer, 0, buffer) for dy in (-buffer, 0, buffer)])
    cloud = (pts[:, None, :] + ring[None, :, :]).reshape(-1, 2)
    return sorted({(int(k[0]), int(k[1])) for k in np.floor(cloud / tile)})


def coarse_note(info: registry.SourceInfo, res: float) -> str | None:
    """A warning when the terrain provider's own model is coarser than the corridor's grid: the corridor is then that
    model interpolated, no finer (e.g. Copernicus DEM's 30 m at 0.5 m). None: as fine, or not stated."""
    if info.res > res:
        return f"{info.title} is a {info.res:g} m model: the corridor at {res:g} m interpolates it and adds no detail"
    return None


def tile_fits(f: Path, res: float, size_m: float) -> bool:
    """Whether a tile fetched before is still the one asked for: there, at res metres a cell and size_m across. A tile
    from before a change of the cell size or the overlap is fetched again, not taken by its name."""
    if not f.exists():
        return False
    import rasterio

    try:
        with rasterio.open(f) as r:
            a = abs(r.transform.a)
            return abs(a - res) < 1e-6 and abs(r.width * a - size_m) <= a and abs(r.height * a - size_m) <= a
    except rasterio.errors.RasterioIOError:  # cut short (a fetch stopped half way): fetched again
        return False


def kept_tiles(out_dir: Path, prefix: str, current: list[dict]) -> list[dict]:
    """The tiles fetched around an earlier line (`<prefix><ix>_<iy>.tif` in out_dir) that the line now does not
    reach: listed apart in the index ("kept"), for the map only; the build reads "tiles"."""
    now = {t["file"] for t in current}
    out = []
    for f in sorted(out_dir.glob(f"{prefix}*.tif")):
        if f.name in now:
            continue
        try:
            ix, iy = (int(v) for v in f.stem[len(prefix) :].split("_"))
        except ValueError:
            continue
        out.append({"file": f.name, "ix": ix, "iy": iy})
    return out


def fetch_corridor(stage: Stage, res: float = FINE_RES) -> Path:
    area = stage.area
    # The reach (the line the data is fetched around), not the centreline: the centreline is within a few metres of
    # it (well inside BUFFER), and using the reach lets the centreline be computed once, on the fine terrain.
    cl_path = manifest.layer_path(area, "reach")
    if cl_path is None:
        raise FileNotFoundError(f"needs the route guide first; run: build {stage.name}")
    cl = read_line(cl_path)[:, :2]

    provider = registry.select("terrain", area)
    if not hasattr(provider, "fetch_bbox"):
        raise NotImplementedError(f"terrain provider {provider.info.id!r} cannot fetch a bbox")

    from .junctions import SIDE_BUFFER, side_road_lines

    keys = set(route_tiles(cl, BUFFER, TILE))
    for line in side_road_lines(stage):  # and around the side roads (they are measured on it too)
        keys |= set(route_tiles(line, SIDE_BUFFER, TILE))
    keys = sorted(keys)

    out_dir = area.kind_dir("terrain_fine")
    state = getattr(provider, "state", None)
    files = state(area) if state else None
    manifest.drop_other_source(area, "terrain_fine", provider.info.id, list(out_dir.glob("*tile_*.tif")), files)
    tiles = []
    if note := registry.passed_over("terrain", area):
        print(f"  {note}")
    if note := coarse_note(provider.info, res):
        print(f"  warning: {note}")
    print(f"  {len(keys)} tiles of {TILE:.0f} m at {res} m ({len(keys) * (TILE / res) ** 2 / 1e6:.0f} M cells)")
    for n, (ix, iy) in enumerate(keys, 1):
        f = out_dir / f"tile_{ix}_{iy}.tif"
        if not tile_fits(f, res, TILE + 2 * OVERLAP):
            bbox = (ix * TILE - OVERLAP, iy * TILE - OVERLAP, (ix + 1) * TILE + OVERLAP, (iy + 1) * TILE + OVERLAP)
            provider.fetch_bbox(bbox, res, f, area.crs)
        tiles.append({"file": f.name, "ix": ix, "iy": iy})
        if n % 10 == 0 or n == len(keys):
            print(f"  {n}/{len(keys)}")

    index = out_dir / "index.json"
    index.write_text(
        json.dumps(
            {
                "res": res,
                "tile_m": TILE,
                "overlap_m": OVERLAP,
                "buffer_m": BUFFER,
                "tiles": tiles,
                "kept": kept_tiles(out_dir, "tile_", tiles),
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    extra = {"resolution_m": res, "tiles": len(tiles), **({} if files is None else {"files": files})}
    manifest.record(area, provider, index, kind="terrain_fine", extra=extra)
    return index
