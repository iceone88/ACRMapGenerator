"""Scenery fallbacks and adaptive tree detection where classified LiDAR is absent.

A canopy-height model gives measured vegetation height but not species; land-use forest
classes give a weaker, explicitly inferred fallback. Tree instances retain the same
world-coordinate format consumed by export/scenery.py.
"""


from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

TILE = 256.0
OVERLAP = 2.0
CANOPY_RES = 1.0
TREE_MIN_H = 3.0
CANOPY_WINDOWS = ((8.0, 3.0), (18.0, 5.0), (80.0, 7.0))  # (height ceiling m, peak window m)
LANDUSE_CELL = 6.0
LANDUSE_DENSITY = {"forest": 0.62, "forest_conifer": 0.82, "scrub": 0.24}


def _rand01(x: np.ndarray, y: np.ndarray, salt: float = 0.0) -> np.ndarray:
    v = np.sin(x * 12.9898 + y * 78.233 + salt * 37.719) * 43758.5453
    return v - np.floor(v)


def _canopy_tiles(stage, ci, out_dir: Path) -> list[tuple[int, int, Path]]:
    """Fetch a canopy-height model to the scenery radius, independently of the centreline's narrower CHM band."""
    from ..core import registry
    from .corridor import route_tiles, tile_fits

    try:
        provider = registry.select("canopy", stage.area)
    except (LookupError, ValueError):
        return []
    # This provider is derived from LiDAR and is only fetched by process/canopy.py, which needs the point cloud.
    if provider.info.id == "pointcloud_chm" or not hasattr(provider, "fetch_bbox"):
        return []

    cfg = stage.config.scenery
    half_width = float(np.max(ci["hw"][0] if isinstance(ci["hw"], tuple) else ci["hw"]))
    radius = max(cfg.max_distance_m, cfg.far_m) + half_width + OVERLAP
    keys = route_tiles(ci["cl"][:, :2], radius, TILE)
    dest = out_dir / "adaptive_canopy" / provider.info.id
    dest.mkdir(parents=True, exist_ok=True)
    found = []
    for ix, iy in keys:
        path = dest / f"tile_{ix}_{iy}.tif"
        if not tile_fits(path, CANOPY_RES, TILE + 2 * OVERLAP):
            x0, y0 = ix * TILE - OVERLAP, iy * TILE - OVERLAP
            box = (x0, y0, x0 + TILE + 2 * OVERLAP, y0 + TILE + 2 * OVERLAP)
            try:
                provider.fetch_bbox(box, CANOPY_RES, path, stage.area.crs)
            except Exception as exc:  # an optional scenery source must not break the route build
                print(f"  scenery canopy {ix},{iy}: {exc}")
                continue
        if path.exists():
            found.append((ix, iy, path))
    return found


def _trees_from_canopy(stage, ci, out_dir: Path) -> list[list]:
    """Segment individual crowns from CHM peaks, using shorter separation for shorter trees in dense stands."""
    from scipy import ndimage as ndi

    from ..core.raster import load_terrain, open_raster

    tiles = _canopy_tiles(stage, ci, out_dir)
    if not tiles:
        return []
    terrain = load_terrain(stage.area)
    candidates = []
    for ix, iy, path in tiles:
        raster = open_raster(path)
        chm = np.asarray(raster.z, dtype=np.float32)
        res = abs(float(raster.dx))
        valid = np.isfinite(chm) & (chm >= TREE_MIN_H)
        if not valid.any() or res <= 0:
            continue
        smooth = ndi.gaussian_filter(np.where(valid, chm, 0.0), sigma=max(0.55, 0.75 / res))
        peaks = np.zeros(valid.shape, dtype=bool)
        lower = TREE_MIN_H
        for ceiling, window_m in CANOPY_WINDOWS:
            window = max(3, int(round(window_m / res)) | 1)
            band = valid & (smooth >= lower) & (smooth < ceiling)
            local_max = ndi.maximum_filter(smooth, size=window, mode="nearest")
            peaks |= band & (smooth >= local_max - 1e-4)
            lower = ceiling
        # Include the uppermost band without a finite upper bound.
        if not peaks.any():
            continue
        markers, count = ndi.label(peaks)
        if not count:
            continue
        image = (np.clip(80.0 - smooth, 0.0, 80.0) * 1000).astype(np.uint16)
        watershed = ndi.watershed_ift(image, markers.astype(np.int32))
        watershed[~valid] = 0
        areas = np.bincount(watershed[valid].ravel(), minlength=count + 1) * res * res
        positions = ndi.maximum_position(smooth, markers, np.arange(1, count + 1))
        x0, y0 = float(raster.x0), float(raster.y0)
        for label, pos in enumerate(positions, 1):
            area = float(areas[label]) if label < len(areas) else 0.0
            if area < 1.0:
                continue
            r, c = int(pos[0]), int(pos[1])
            x = x0 + (c + 0.5) * raster.dx
            y = y0 + (r + 0.5) * raster.dy
            # Only the tile's non-overlap core owns this tree; neighbouring tiles cannot duplicate it.
            if not (ix * TILE <= x < (ix + 1) * TILE and iy * TILE <= y < (iy + 1) * TILE):
                continue
            h = float(chm[r, c])
            crown_r = min(float(np.sqrt(area / np.pi)), 1.0 + 0.45 * h)
            kind = "conifer" if h >= 10.0 and crown_r < 0.30 * h else "broadleaf"
            candidates.append((x, y, h, crown_r, kind))
    if not candidates:
        return []
    xy = np.asarray([[p[0], p[1]] for p in candidates], dtype=float)
    ground = np.asarray(terrain.sample(xy[:, 0], xy[:, 1]), dtype=float)
    out = []
    for (x, y, h, radius, kind), z in zip(candidates, ground):
        if np.isfinite(z):
            out.append([float(x), float(y), float(z), float(h), float(radius), kind])
    return out


def _trees_from_landuse(stage, out_dir: Path) -> list[list]:
    """Infer conservative, deterministic tree locations from mapped forest/scrub classes when no CHM is available."""
    from ..core import manifest
    from ..core.land_cover import CLASSES
    from ..core.raster import load_terrain

    index = manifest.layer_path(stage.area, "ground_classes")
    if index is None or not index.exists():
        return []
    import rasterio

    terrain = load_terrain(stage.area)
    forest_id = CLASSES.index("forest")
    conifer_id = CLASSES.index("forest_conifer")
    scrub_id = CLASSES.index("scrub")
    step = LANDUSE_CELL
    candidates = []
    meta = json.loads(index.read_text(encoding="utf-8"))
    for tile in meta.get("tiles", []):
        path = index.parent / tile["file"]
        with rasterio.open(path) as src:
            classes = src.read(1)
            transform = src.transform
            x0, y1 = transform.c, transform.f
            dx, dy = transform.a, transform.e
            hgt, wid = classes.shape
            xs = np.arange(np.floor(x0 / step) * step + step / 2, x0 + wid * dx, step)
            ys = np.arange(np.floor((y1 + hgt * dy) / step) * step + step / 2, y1, step)
            if not len(xs) or not len(ys):
                continue
            xx, yy = np.meshgrid(xs, ys)
            # A small, repeatable jitter avoids a visibly regular plantation grid while retaining spacing.
            xx = xx + (_rand01(xx, yy, 1.0) - 0.5) * 1.4
            yy = yy + (_rand01(xx, yy, 2.0) - 0.5) * 1.4
            # A 6 m lattice does not divide 256 m tiles evenly. Assign each sample
            # to one global tile so points near tile borders are never duplicated.
            owner = (np.floor(xx / TILE).astype(int) == int(tile["ix"])) & (
                np.floor(yy / TILE).astype(int) == int(tile["iy"])
            )
            col = np.floor((xx - x0) / dx).astype(int)
            row = np.floor((yy - y1) / dy).astype(int)
            inside = owner & (row >= 0) & (row < hgt) & (col >= 0) & (col < wid)
            sampled = np.zeros(xx.shape, dtype=np.uint8)
            sampled[inside] = classes[row[inside], col[inside]]
            conifer = sampled == conifer_id
            broadleaf = sampled == forest_id
            scrub = sampled == scrub_id
            probability = np.where(
                conifer,
                LANDUSE_DENSITY["forest_conifer"],
                np.where(broadleaf, LANDUSE_DENSITY["forest"], np.where(scrub, LANDUSE_DENSITY["scrub"], 0.0)),
            )
            keep = inside & (probability > 0) & (_rand01(xx, yy, 3.0) < probability)
            if not keep.any():
                continue
            px, py = xx[keep], yy[keep]
            is_conifer = conifer[keep]
            is_scrub = scrub[keep]
            variation = _rand01(px, py, 4.0)
            heights = np.where(
                is_scrub, 3.5 + 3.0 * variation, np.where(is_conifer, 9.0 + 9.0 * variation, 7.0 + 8.0 * variation)
            )
            radii = np.clip(heights * np.where(is_scrub, 0.28, 0.22), 1.0, 4.0)
            kinds = np.where(is_conifer, "conifer", "broadleaf")
            candidates.extend(zip(px.tolist(), py.tolist(), heights.tolist(), radii.tolist(), kinds.tolist()))
    if not candidates:
        return []
    xy = np.asarray([[p[0], p[1]] for p in candidates], dtype=float)
    ground = np.asarray(terrain.sample(xy[:, 0], xy[:, 1]), dtype=float)
    out = []
    for (x, y, h, radius, kind), z in zip(candidates, ground):
        if np.isfinite(z):
            out.append([float(x), float(y), float(z), float(h), float(radius), str(kind)])
    return out


def _cover_from_landuse(stage) -> dict[str, list[list[float]]]:
    """Make low vegetation and scrub samples from mapped ground classes, not a uniform roadside carpet."""
    from ..core import manifest
    from ..core.land_cover import CLASSES
    from ..core.raster import load_terrain

    index = manifest.layer_path(stage.area, "ground_classes")
    empty = {"grass": [], "shrub": [], "stone": [], "verge": []}
    if index is None or not index.exists():
        return empty
    import rasterio

    terrain = load_terrain(stage.area)
    meadow_id = CLASSES.index("meadow")
    forest_id = CLASSES.index("forest")
    conifer_id = CLASSES.index("forest_conifer")
    scrub_id = CLASSES.index("scrub")
    step = 2.5
    out = empty
    meta = json.loads(index.read_text(encoding="utf-8"))
    for tile in meta.get("tiles", []):
        path = index.parent / tile["file"]
        with rasterio.open(path) as src:
            classes = src.read(1)
            tr = src.transform
            x0, y1, dx, dy = tr.c, tr.f, tr.a, tr.e
            height, width = classes.shape
            xs = np.arange(x0 + step / 2, x0 + width * dx, step)
            ys = np.arange(y1 + height * dy + step / 2, y1, step)
            if not len(xs) or not len(ys):
                continue
            xx, yy = np.meshgrid(xs, ys)
            xx += (_rand01(xx, yy, 11.0) - 0.5) * 1.0
            yy += (_rand01(xx, yy, 12.0) - 0.5) * 1.0
            owner = (np.floor(xx / TILE).astype(int) == int(tile["ix"])) & (
                np.floor(yy / TILE).astype(int) == int(tile["iy"])
            )
            col = np.floor((xx - x0) / dx).astype(int)
            row = np.floor((yy - y1) / dy).astype(int)
            inside = owner & (row >= 0) & (row < height) & (col >= 0) & (col < width)
            sampled = np.zeros(xx.shape, dtype=np.uint8)
            sampled[inside] = classes[row[inside], col[inside]]
            meadow = sampled == meadow_id
            forest = (sampled == forest_id) | (sampled == conifer_id)
            scrub = sampled == scrub_id
            # The forest floor gets lighter grass/debris, while scrub also gets bushes.
            grass_mask = inside & (meadow | forest | scrub)
            shrub_mask = inside & scrub & (_rand01(xx, yy, 13.0) < 0.32)
            for kind, mask, obj_h in (("grass", grass_mask, 0.18), ("shrub", shrub_mask, 1.1)):
                if not mask.any():
                    continue
                px, py = xx[mask], yy[mask]
                ground = np.asarray(terrain.sample(px, py), dtype=float)
                good = np.isfinite(ground)
                out[kind].extend(
                    np.round(
                        np.column_stack([px[good], py[good], ground[good], np.full(good.sum(), obj_h)]), 2
                    ).tolist()
                )
    return out


def build_environment_scenery(stage, ci, out_dir: Path) -> Path:
    """Write the normal scenery outputs from non-LiDAR environment evidence."""
    from ..core.files import write_atomic
    from . import scenery as sc

    cfg = stage.config.scenery
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    trees = _trees_from_canopy(stage, ci, out_dir) if cfg.trees else []
    source = "canopy_height_model" if trees else None
    if cfg.trees and not trees:
        trees = _trees_from_landuse(stage, out_dir)
        source = "landuse_inferred" if trees else None

    edge = sc.EdgeDistance(ci["cl"], ci["hw"], ci["s"])
    out_trees, _ = sc._within_reach(edge, trees, [], cfg.max_distance_m, cfg.far_m)
    if not cfg.trees:
        out_trees = []
    cover = _cover_from_landuse(stage) if cfg.ground_cover else {"grass": [], "shrub": [], "stone": [], "verge": []}
    cover = sc._cover_within_reach(stage, edge, cover, [False] * len(cover["verge"]))
    write_atomic(out_dir / "trees.json", json.dumps({"crs": stage.area.crs, "trees": out_trees}))
    write_atomic(out_dir / "buildings.json", json.dumps({"crs": stage.area.crs, "buildings": []}))
    write_atomic(out_dir / "cover.json", json.dumps({"crs": stage.area.crs, **cover}))
    index = {
        "source": source or "no_usable_environment_data",
        "pointcloud": None,
        "landcover": None,
        "check": {
            "points": 0,
            "density": 0.0,
            "classes": {},
            "trees": bool(out_trees),
            "buildings": False,
            "notes": [
                "classified LiDAR unavailable; tree positions are inferred from "
                + (source or "no canopy/forest classification")
            ],
        },
        "support": {"trees": bool(out_trees), "buildings": False, "classes": None, "density": None},
        "trees": len(out_trees),
        "far_trees": sum(t["edge_m"] - t["crown_r"] > cfg.max_distance_m for t in out_trees),
        "far_trees_m": cfg.far_m,
        "trees_by_kind": {k: sum(t["kind"] == k for t in out_trees) for k in ("conifer", "broadleaf")},
        "tree_height_p10_p50_p90": (
            [round(float(v), 1) for v in np.percentile([t["height"] for t in out_trees], [10, 50, 90])]
            if out_trees
            else []
        ),
        "buildings": 0,
        "cover_samples": {k: len(v) for k, v in cover.items()},
        "seconds": round(time.time() - t0, 1),
    }
    write_atomic(out_dir / "index.json", json.dumps(index, indent=1))
    print(f"  scenery: {len(out_trees)} trees from {index['source']}; no classified LiDAR")
    return out_dir / "index.json"
