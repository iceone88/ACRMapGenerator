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





def _overlay_tree_floor(
    grid: np.ndarray,
    classes: list[str],
    trees: list[dict],
    source_crs: str,
    target_crs: str,
    west: int,
    north: int,
    cell: float,
) -> int:
    """Paint detected tree crowns into the land-cover grid as forest-floor classes."""
    from pyproj import CRS, Transformer
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    names = {name: i for i, name in enumerate(classes)}
    broadleaf = names.get("forest")
    conifer = names.get("forest_conifer")
    if broadleaf is None and conifer is None:
        return 0
    transform = None
    if CRS.from_user_input(source_crs) != CRS.from_user_input(target_crs):
        transform = Transformer.from_crs(source_crs, target_crs, always_xy=True)
    shapes = []
    for tree in trees:
        try:
            x, y = float(tree["x"]), float(tree["y"])
            radius = min(max(float(tree.get("crown_r", 1.0)), 0.5), 15.0)
        except (KeyError, TypeError, ValueError):
            continue
        if transform is not None:
            x, y = transform.transform(x, y)
        kind = str(tree.get("kind", "")).lower()
        cls = conifer if any(word in kind for word in ("conifer", "pine", "spruce", "fir")) else broadleaf
        if cls is None:
            cls = conifer
        ring = [[x + radius * np.cos(a), y + radius * np.sin(a)] for a in np.linspace(0.0, 2.0 * np.pi, 25)]
        shapes.append(({"type": "Polygon", "coordinates": [ring]}, cls))
    if not shapes:
        return 0
    before = int(np.count_nonzero(grid))
    rasterize(
        shapes,
        out=grid,
        transform=from_origin(west * cell, north * cell, cell, cell),
        all_touched=True,
    )
    return int(np.count_nonzero(grid)) - before


def write_land_cover(
    area: Area,
    out: Path,
    ox: float,
    oy: float,
    pos: np.ndarray,
    road: np.ndarray,
    *,
    include_land_cover: bool = True,
    tree_floor: bool = False,
) -> dict | None:
    """Write the Stage IR's ground-class grid, optionally limiting it to detected tree crowns."""
    index = manifest.layer_path(area, "ground_classes")
    has_land_cover = include_land_cover and index is not None and index.is_file()
    if has_land_cover:
        try:
            registry.select("landuse", area)
        except LookupError:
            has_land_cover = False
    if not has_land_cover and not tree_floor:
        return None

    if has_land_cover:
        meta = json.loads(index.read_text(encoding="utf-8"))
        if not meta.get("tiles"):
            has_land_cover = False
    if has_land_cover:
        cell = float(meta["cell_m"])
        classes = list(meta["classes"])
    elif index is not None and index.is_file():
        meta = json.loads(index.read_text(encoding="utf-8"))
        cell = float(meta.get("cell_m", 1.0))
        classes = list(meta.get("classes") or ())
    else:
        from ..core.land_cover import CLASSES

        meta = {"classes": list(CLASSES)}
        cell = 1.0
        classes = list(CLASSES)
    if not classes:
        from ..core.land_cover import CLASSES

        classes = list(CLASSES)

    lo, hi = pos.min(axis=0), pos.max(axis=0)
    west, east = int(np.floor((ox + lo[0]) / cell)), int(np.ceil((ox + hi[0]) / cell))
    south, north = int(np.floor((oy - hi[2]) / cell)), int(np.ceil((oy - lo[2]) / cell))
    min_x, min_z = west * cell - ox, oy - north * cell
    shape = (north - south, east - west)
    if min(shape) <= 0:
        return None
    grid = _read(index, meta, west, north, shape) if has_land_cover else np.zeros(shape, np.uint8)
    if has_land_cover:
        beside = _near(_road_points(pos, road) - (min_x, min_z), grid.shape, cell, ROAD_M)
        grid[beside] = 0
        grid = _drop_small(grid, MIN_M2 / cell**2)
        grid[beside] = 0  # a short piece of road among the small areas

    tree_floor_cells = 0
    if tree_floor:
        trees_file = area.data_dir / "scenery" / "trees.json"
        try:
            tree_doc = json.loads(trees_file.read_text(encoding="utf-8"))
            trees = tree_doc.get("trees", [])
            if trees:
                tree_floor_cells = _overlay_tree_floor(
                    grid, classes, trees, tree_doc.get("crs", area.crs), area.crs, west, north, cell
                )
                if has_land_cover:
                    grid[beside] = 0
        except (OSError, ValueError, TypeError):
            pass
    if not grid.any():
        return None

    folder = out / "render" / "land_cover"
    folder.mkdir(parents=True, exist_ok=True)
    data = gzip.compress(grid.tobytes(), 9, mtime=0)
    (folder / "cover.u8.gz").write_bytes(data)
    source = {
        "provider": "LiDAR tree crowns",
        "title": "Detected LiDAR tree crowns",
        "attribution": "Tree crown footprints",
    }
    if has_land_cover:
        layer = manifest.load(area)["layers"]["landuse"]
        source = {"provider": layer["provider"], "title": layer["title"], "attribution": layer["attribution"]}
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
    if tree_floor_cells:
        print(f"  land cover: tree-floor mask {tree_floor_cells} cells")
    if by:
        print(
            f"  land cover: {', '.join(f'{k} {v / 10000:.1f} ha' for k, v in by.items())} ({len(data) / 1024:.0f} KB)"
        )
    return {"manifest": "render/land_cover/manifest.json", "source": source["provider"], "area_m2": by}
