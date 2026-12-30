"""Road evidence from the LiDAR point cloud: ground-return intensity along the whole route.

Asphalt reflects the laser much less than grass or a ploughed field, so in open country the road shows as a band of
distinct intensity where the terrain alone (a flat field next to a flat road) is ambiguous (issue #17). Under trees
few pulses reach the ground (about 0.2 ground points per m2 against 26 in the open): those stretches are read too, for
reference in the app only. The centre line search uses the intensity where the road is open (canopy step). The kept
side roads at junctions (junctions step) are read too, to measure them.

Output: 0.5 m tiles of mean ground-return intensity, plus compressed XYZ samples of classified ground, road-surface
and bridge-deck returns: <stage>/build/pointcloud/int_*.tif, surface_*.npz and index.json. The NPZ samples feed the
physical road TIN; they are not resampled into synthetic relief. The raw responses are cached in the project's <project>/_cache/lidar/
(core.stage.pointcloud_cache), shared by its stages, so a rebuild or a nearby stage downloads nothing. Earlier intensity
tiles are kept as old_int_*.tif for the map only; the build reads the current entries in index.json.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from scipy.spatial import cKDTree

from ..core import manifest, registry
from ..core.curve import left_normals, resample
from ..core.files import read_line
from ..core.laz import GROUND_CLASSES
from ..core.stage import Stage, pointcloud_cache
from .canopy import covered_along
from .corridor import kept_tiles, route_tiles
from .junctions import side_road_points

RES = 0.5  # m: the grid where the point cloud is dense (DENSE points/m² or more, as IGN LiDAR HD)
SPARSE_RES = 1.0  # m: the grid where it is sparser, so a cell holds about as many ground points
DENSE = 8.0  # points/m²
TILE = 256.0  # m
BAND = 20.0  # m either side of the route guide
STEP = 2.0  # m between route samples
# LAS 1.4's explicit road-surface and bridge-deck classes are useful physical road observations too. Keep them out of
# the intensity raster (whose meaning remains ground return) but preserve their XYZ for the surface TIN.
SURFACE_CLASSES = (*GROUND_CLASSES, 11, 17)


def _route_samples(stage: Stage) -> tuple[np.ndarray, np.ndarray]:
    """The OSM route guide every STEP m and its left normals."""
    guide = manifest.layer_path(stage.area, "reach")
    if guide is None:
        raise FileNotFoundError(f"needs the route guide first; run: build {stage.name}")
    line = read_line(guide)[:, :2]
    pts = resample(line, STEP)[1]
    return pts, left_normals(pts)


def _keep_old(f: Path, old: Path) -> None:
    """Before tile f is written for the line now: what it holds goes into `old` (over what that held before)."""
    if not f.exists():
        return
    with rasterio.open(f) as r:
        v, profile = r.read(1), r.profile
    if old.exists():
        with rasterio.open(old) as r:
            v = np.where(np.isnan(v), r.read(1), v)
    with rasterio.open(old, "w", **profile) as dst:
        dst.write(v, 1)


def cell_size(density: float) -> float:
    """The grid's cell for a point cloud of `density` points/m² (the provider's; 0: unknown, taken as dense): the
    surface and centre line steps judge by the share of cells with ground points, tuned at RES on dense data."""
    return SPARSE_RES if 0 < density < DENSE else RES


def _copy_newer(src: Path, folder: Path) -> None:
    """src into folder, unless the copy there is as new."""
    dst = folder / src.name
    if src.exists() and (not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime):
        shutil.copy2(src, dst)


SCENERY_SLACK = 20.0  # m: the road's half width and how far the built centre line may lie from the reach (route.py)
# What the scenery step (process/scenery.py) reads around its band; here, so the files it needs are fetched with the rest
# without this step's code taking in the scenery's (the scenery's code= has this module).
PAD = 10.0  # m of the neighbouring tiles around a tile while it is read (crowns and buildings across its edge)
MARGIN = 5.0  # m beyond max_distance_m that is read too, so the objects at the limit are whole


def scenery_band(cfg) -> float:
    """The scenery step's point-cloud band, including far trees and the margins used by its reader."""
    far = cfg.far_trees_m if cfg.trees else 0.0
    return SCENERY_SLACK + max(cfg.max_distance_m, far) + MARGIN + PAD


def fetch_for_scenery(stage: Stage, provider, line: np.ndarray, cache: Path) -> int:
    """The files the scenery step will read (out to [scenery] max_distance_m, and to far_trees_m where the trees go on
    past it: wider than BAND), downloaded now with the rest of the data, so a build downloads nothing: for a provider
    that downloads whole files (its `download`), with [scenery] on. The number downloaded (a file the build needs and
    this misses is still downloaded by the build)."""
    cfg = stage.config.scenery
    get = getattr(provider, "download", None)
    if get is None or not cfg.enabled or len(line) < 2:
        return 0
    band = scenery_band(cfg)
    lo, hi = line.min(axis=0) - band, line.max(axis=0) + band
    return sum(bool(get(t["url"], line, band, cache)) for t in provider.tiles((lo[0], lo[1], hi[0], hi[1]), cache))


def fetch_pointcloud(stage: Stage) -> Path:
    area = stage.area
    provider = registry.select("pointcloud", area)
    res = cell_size(provider.info.density)
    pts, nrm = _route_samples(stage)
    open_ = ~covered_along(area, pts, nrm)
    # the whole route (under trees for reference: few ground points; in the open as road evidence) and the side roads
    side = side_road_points(stage, STEP)
    near = np.vstack([pts, side]) if len(side) else pts
    out_dir = area.kind_dir("pointcloud")
    cache = pointcloud_cache(area)
    print(
        f"  point cloud: {len(pts) * STEP / 1000:.2f} km of road, {open_.sum() * STEP / 1000:.2f} km of it open,"
        f" and {len(side) * STEP / 1000:.2f} km of side roads"
    )
    cost = {"tiles": 0, "chunks": 0, "cached": 0, "requests": 0, "bytes": 0}
    xs, ys, zs, classes, intensity_xs, intensity_ys, ints, sheets = [], [], [], [], [], [], [], []
    if len(near):
        lo, hi = near.min(axis=0) - BAND, near.max(axis=0) + BAND
        tiles = provider.tiles((lo[0], lo[1], hi[0], hi[1]), cache)
        for k, t in enumerate(tiles, 1):
            p, c = provider.read_near(t["url"], near, BAND, cache)
            for key in ("chunks", "cached", "requests", "bytes"):
                cost[key] += c.get(key, 0)
            cost["tiles"] += 1
            if c.get("sheet"):  # a provider that downloads whole files: the whole file's intensity, for the map
                _copy_newer(cache / c["sheet"]["file"], out_dir)  # beside the index (the map reads it from there)
                sheets.append(c["sheet"])
            ground = np.isin(p.classification, GROUND_CLASSES) & p.last_return
            if ground.any():
                d, _ = cKDTree(near).query(np.column_stack([p.x[ground], p.y[ground]]), distance_upper_bound=BAND)
                keep = np.isfinite(d)
                intensity_xs.append(p.x[ground][keep])
                intensity_ys.append(p.y[ground][keep])
                ints.append(p.intensity[ground][keep].astype(np.float32))
            surface = np.isin(p.classification, SURFACE_CLASSES) & p.last_return
            if surface.any():
                d, _ = cKDTree(near).query(np.column_stack([p.x[surface], p.y[surface]]), distance_upper_bound=BAND)
                keep = np.isfinite(d)
                xs.append(p.x[surface][keep])
                ys.append(p.y[surface][keep])
                zs.append(p.z[surface][keep].astype(np.float32))
                classes.append(p.classification[surface][keep].astype(np.uint8))
            print(
                f"  tile {t['name']} ({k}/{len(tiles)}): {c['requests']} requests, {c['bytes'] / 1e6:.1f} MB"
                f" ({c.get('cached', 0)}/{c['chunks']} chunks read before)"
            )
    fetched = fetch_for_scenery(stage, provider, pts, cache)
    if fetched:
        print(
            f"  {fetched} more point cloud file(s) downloaded for the scenery ([scenery] max_distance_m, far_trees_m)"
        )
    x = np.concatenate(xs) if xs else np.empty(0)
    y = np.concatenate(ys) if ys else np.empty(0)
    z = np.concatenate(zs) if zs else np.empty(0, np.float32)
    cls = np.concatenate(classes) if classes else np.empty(0, np.uint8)
    ix_points = np.concatenate(intensity_xs) if intensity_xs else np.empty(0)
    iy_points = np.concatenate(intensity_ys) if intensity_ys else np.empty(0)
    v = np.concatenate(ints) if ints else np.empty(0, np.float32)

    # Mean ground-return intensity and measured road-surface XYZ on the corridor's tile grid.
    keys = route_tiles(near, BAND, TILE) if len(near) > 1 else []
    n_px = int(round(TILE / res))
    files = []
    for ix, iy in keys:
        x0, y1 = ix * TILE, (iy + 1) * TILE
        col = np.floor((ix_points - x0) / res).astype(np.int64)
        row = np.floor((y1 - iy_points) / res).astype(np.int64)
        k_intensity = (col >= 0) & (col < n_px) & (row >= 0) & (row < n_px)
        col_surface = np.floor((x - x0) / res).astype(np.int64)
        row_surface = np.floor((y1 - y) / res).astype(np.int64)
        k_surface = (col_surface >= 0) & (col_surface < n_px) & (row_surface >= 0) & (row_surface < n_px)
        if not k_intensity.any() and not k_surface.any():
            continue
        idx = row[k_intensity] * n_px + col[k_intensity]
        total = np.bincount(idx, v[k_intensity], minlength=n_px * n_px)
        count = np.bincount(idx, minlength=n_px * n_px)
        img = np.where(count > 0, total / np.maximum(count, 1), np.nan).astype(np.float32).reshape(n_px, n_px)
        f = out_dir / f"int_{ix}_{iy}.tif"
        _keep_old(f, out_dir / f"old_int_{ix}_{iy}.tif")
        profile = {
            "driver": "GTiff",
            "width": n_px,
            "height": n_px,
            "count": 1,
            "dtype": "float32",
            "crs": area.crs,
            "transform": from_origin(x0, y1, res, res),
            "nodata": np.nan,
            "compress": "deflate",
        }
        with rasterio.open(f, "w", **profile) as dst:
            dst.write(img, 1)

        # Keep the measured ground XYZ samples as well as their intensity. The export builds a local TIN from
        # these actual returns; it does not add synthetic relief or flatten them onto a cross-section plane.
        point_file = None
        if k_surface.any():
            xp, yp = x[k_surface], y[k_surface]
            inside_tile = (xp >= x0) & (xp < x0 + TILE) & (yp >= y1 - TILE) & (yp < y1)
            if inside_tile.any():
                point_path = out_dir / f"surface_{ix}_{iy}.npz"
                tmp = point_path.with_suffix(".part")
                with tmp.open("wb") as stream:
                    np.savez_compressed(
                        stream,
                        # Absolute projected coordinates can be millions of metres. float32 loses decimetres there,
                        # so keep XY in float64; float32 remains ample for Z at road-surface elevations.
                        x=xp[inside_tile].astype(np.float64),
                        y=yp[inside_tile].astype(np.float64),
                        z=z[k_surface][inside_tile].astype(np.float32),
                        classification=cls[k_surface][inside_tile].astype(np.uint8),
                    )
                tmp.replace(point_path)
                point_file = point_path.name
        files.append({"file": f.name, "points_file": point_file, "ix": ix, "iy": iy})
    index = out_dir / "index.json"
    stats = {
        "res": res,
        "tile_m": TILE,
        "band_m": BAND,
        "route_km": round(float(len(pts) * STEP / 1000), 3),
        "open_km": round(float(open_.sum() * STEP / 1000), 3),
        "side_km": round(float(len(side) * STEP / 1000), 3),
        "ground_points": int(len(v)),
        "surface_points": int(len(z)),
        "intensity_p5_p95": [round(float(q), 1) for q in np.percentile(v, [5, 95])] if len(v) else None,
        **cost,
    }
    kept = kept_tiles(out_dir, "old_int_", []) + kept_tiles(out_dir, "int_", files)
    index.write_text(json.dumps({**stats, "tiles": files, "kept": kept, "sheets": sheets}, indent=1), encoding="utf-8")
    manifest.record(area, provider, index, extra=stats)
    print(f"  {len(v):,} ground points, {cost['requests']} requests, {cost['bytes'] / 1e6:.1f} MB")
    return index
