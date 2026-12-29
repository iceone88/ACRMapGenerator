"""The land cover map of the Stage IR (render/land_cover/, schema land_cover/1): what the ground beside the road is, a class
per cell (core/land_cover.CLASSES), from the ground_classes step (process/ground_classes.py). With [native_ground]
land_cover the builder draws each class in its own game texture (builder/docs/stage-ir.md, "land_cover").

One grid over the collision mesh, in the IR's frame as the ground bake: x = easting - origin, z = origin - northing,
so the first row is the north edge (min_z). Two things are changed on the way: the cells beside the drawn road have no
class, so a field does not start on the verge (the builder has nothing else that keeps it off there), and an area too
small to be drawn goes to what is around it.

No folder where there is no map: no source serves the stage, its server did not answer, or nothing of it is near.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from affine import Affine

import numpy as np
from scipy import ndimage as ndi

from ..core import manifest, registry
from ..core.area import Area

SCHEMA = "land_cover/1"
ROAD_M = 2.0  # m from the drawn road (side roads too) without a class
MIN_M2 = 30.0  # an area smaller than this goes to its surroundings
SAMPLE_M = 0.5  # m between the points that stand for a road triangle: the distance to it is out by under 2 cm


def _road_points(pos: np.ndarray, tri: np.ndarray) -> np.ndarray:
    """(x, z) points on the road's triangles, their corners and edges too, SAMPLE_M apart or closer."""
    p = pos[tri][:, :, [0, 2]]
    side = np.linalg.norm(p - np.roll(p, 1, axis=1), axis=2).max(axis=1)
    parts = np.maximum(np.ceil(side / SAMPLE_M).astype(int), 1)
    out = []
    for n in np.unique(parts):  # the triangles cut alike together
        i, j = (a.ravel() for a in np.mgrid[0 : n + 1, 0 : n + 1])
        keep = i + j <= n
        w = np.column_stack([n - i - j, i, j])[keep] / n
        out.append(np.einsum("kc,tcd->tkd", w, p[parts == n]).reshape(-1, 2))
    return np.vstack(out) if out else np.zeros((0, 2))


def _near(points: np.ndarray, shape: tuple[int, int], cell: float, reach: float) -> np.ndarray:
    """The cells whose middle lies within `reach` m of a point; points: (x, z) from the grid's corner."""
    out = np.zeros(shape, dtype=bool)
    col, row = np.floor(points / cell).astype(int).T
    r = int(np.ceil(reach / cell)) + 1
    for dr in range(-r, r + 1):
        for dc in range(-r, r + 1):
            y, x = row + dr, col + dc
            at = (y >= 0) & (y < shape[0]) & (x >= 0) & (x < shape[1])
            at &= np.hypot((x + 0.5) * cell - points[:, 0], (y + 0.5) * cell - points[:, 1]) <= reach
            out[y[at], x[at]] = True
    return out


def _drop_small(grid: np.ndarray, cells: float) -> np.ndarray:
    """The grid with every area of one class (none is a class here too) under `cells` cells given to what is around it,
    each cell to the nearest."""
    small = np.zeros(grid.shape, dtype=bool)
    for c in np.unique(grid):
        areas, n = ndi.label(grid == c)
        few = np.bincount(areas.ravel(), minlength=n + 1) < cells
        few[0] = False  # the other classes
        small |= few[areas]
    out = np.pad(grid, 1)  # a rim, never taken from, so every cell has its four neighbours
    todo = np.flatnonzero(np.pad(small, 1))
    flat, done = out.ravel(), np.pad(~small, 1).ravel()  # flat: a view, the grid is filled through it
    wide = out.shape[1]
    while len(todo):  # a ring of cells at a time, from outside in
        value, found = np.zeros(len(todo), grid.dtype), np.zeros(len(todo), dtype=bool)
        for step in (-wide, wide, -1, 1):
            other = todo + step
            take = ~found & done[other]
            value[take] = flat[other[take]]
            found |= take
        if not found.any():  # nothing but small areas
            break
        flat[todo[found]] = value[found]
        done[todo[found]] = True
        todo = todo[~found]
    return out[1:-1, 1:-1]


def _read(index: Path, meta: dict, west: int, north: int, shape: tuple[int, int]) -> np.ndarray:
    """The ground_classes tiles on one grid: its corner at cell (west, north) of the CRS's own, 0 where no tile is."""
    import rasterio

    grid = np.zeros(shape, np.uint8)
    n = round(meta["tile_m"] / meta["cell_m"])
    for t in meta["tiles"]:
        col, row = t["ix"] * n - west, north - (t["iy"] + 1) * n
        c0, c1, r0, r1 = max(col, 0), min(col + n, shape[1]), max(row, 0), min(row + n, shape[0])
        if c0 >= c1 or r0 >= r1:
            continue
        with rasterio.open(index.parent / t["file"]) as d:
            grid[r0:r1, c0:c1] = d.read(1)[r0 - row : r1 - row, c0 - col : c1 - col]
    return grid


def write_land_cover(
    area: Area,
    out: Path,
    ox: float,
    oy: float,
    pos: np.ndarray,
    road: np.ndarray,
    patches: list | None = None,
) -> dict | None:
    """Write the terrain's land-cover grid, combining the automatic map with hand-painted WGS84 areas.

    Hand-painted areas can stand alone where no national land-cover provider exists. They are applied after
    small automatic regions are merged, so even a small brush area remains visible; the drawn road is always clear.
    """
    from pyproj import Transformer
    from rasterio.features import rasterize

    from ..core.land_cover import CLASSES

    patches = patches or []
    manual = bool(patches)
    layer = None
    index = None
    try:
        layer = registry.select("landuse", area)
        index = manifest.layer_path(area, "ground_classes")
    except LookupError:
        pass
    if index is not None:
        meta = json.loads(index.read_text(encoding="utf-8"))
        cell = float(meta["cell_m"])
        classes = list(meta["classes"])
        has_auto = bool(meta["tiles"])
        if not has_auto and not manual:
            return None
    else:
        if not manual:
            return None
        cell = 1.0
        classes = list(CLASSES)
        meta = {"tiles": [], "cell_m": cell}
        has_auto = False

    lo, hi = pos.min(axis=0), pos.max(axis=0)
    west, east = int(np.floor((ox + lo[0]) / cell)), int(np.ceil((ox + hi[0]) / cell))
    south, north = int(np.floor((oy - hi[2]) / cell)), int(np.ceil((oy - lo[2]) / cell))
    min_x, min_z = west * cell - ox, oy - north * cell
    shape = (north - south, east - west)
    if shape[0] < 1 or shape[1] < 1:
        return None

    grid = _read(index, meta, west, north, shape) if has_auto else np.zeros(shape, np.uint8)
    beside = _near(_road_points(pos, road) - (min_x, min_z), grid.shape, cell, ROAD_M)
    if has_auto:
        grid[beside] = 0
        grid = _drop_small(grid, MIN_M2 / cell**2)

    if manual:
        transform = Transformer.from_crs("EPSG:4326", area.crs, always_xy=True)
        shapes = []
        for patch in patches:
            kind = patch.kind if hasattr(patch, "kind") else patch["kind"]
            polygon = patch.polygon if hasattr(patch, "polygon") else patch["polygon"]
            if kind not in ("meadow", "wetland") or kind not in classes:
                raise ValueError(f"unsupported ground-cover patch kind: {kind!r}")
            lon, lat = zip(*polygon)
            easting, northing = transform.transform(lon, lat)
            ring = [[float(e - ox), float(oy - n)] for e, n in zip(easting, northing)]
            if ring[0] != ring[-1]:
                ring.append(ring[0])
            shapes.append(({"type": "Polygon", "coordinates": [ring]}, classes.index(kind)))
        if shapes:
            rasterize(
                shapes,
                out=grid,
                transform=Affine(cell, 0, min_x, 0, cell, min_z),
                all_touched=True,
            )

    # Neither automatic nor manually painted ground can cover the road mesh itself.
    grid[beside] = 0
    if not grid.any():
        return None

    folder = out / "render" / "land_cover"
    folder.mkdir(parents=True, exist_ok=True)
    data = gzip.compress(grid.tobytes(), 9, mtime=0)
    (folder / "cover.u8.gz").write_bytes(data)
    if layer is not None:
        layer_info = manifest.load(area)["layers"]["landuse"]
        source = {
            "provider": layer_info["provider"],
            "title": layer_info["title"],
            "attribution": layer_info["attribution"],
        }
    else:
        source = {"provider": "editor", "title": "Manually painted ground", "attribution": ""}
    m = {
        "schema": SCHEMA,
        "grid": "cover.u8.gz",
        "width": grid.shape[1],
        "height": grid.shape[0],
        "cell_m": cell,
        "min_x": min_x,
        "min_z": min_z,
        "classes": classes,
        "source": source,
    }
    (folder / "manifest.json").write_text(json.dumps(m, indent=1, ensure_ascii=False), encoding="utf-8")
    cells = np.bincount(grid.ravel(), minlength=len(classes))
    by = {name: round(int(n) * cell * cell) for name, n in zip(classes, cells) if name and n}
    print(f"  land cover: {', '.join(f'{k} {v / 10000:.1f} ha' for k, v in by.items())} ({len(data) / 1024:.0f} KB)")
    return {"manifest": "render/land_cover/manifest.json", "source": source["provider"], "area_m2": by}
