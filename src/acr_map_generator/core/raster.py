"""Small raster helper: load a single-band GeoTIFF and sample it bilinearly at world coordinates."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np
import rasterio
from scipy.spatial import Delaunay, QhullError


class Ground(Protocol):
    """The ground the export stands things on and draws the terrain mesh over: a Raster, a LayeredRaster (the fine
    corridor over the base DTM) or terrain_mesh.HeldGround (with the ditches' lips held down)."""

    def sample(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Height (m) at world coordinates; NaN where there is none."""
        ...

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) of the area it covers (the base DTM's)."""
        ...

    @property
    def res(self) -> float:
        """Its cell size (m; the base DTM's)."""
        ...


class Raster:
    def __init__(self, path: Path):
        with rasterio.open(path) as src:
            self.z = src.read(1).astype(np.float64)
            self.nodata = src.nodata
            t = src.transform
            if t.b != 0 or t.d != 0:
                raise ValueError("rotated rasters are not supported")
            self.x0, self.y0 = t.c, t.f  # top-left corner
            self.dx, self.dy = t.a, t.e  # dy is negative (north-up)
            self.crs = src.crs
        if self.nodata is not None:
            self.z[self.z == self.nodata] = np.nan

    @property
    def res(self) -> float:
        return abs(self.dx)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) of its cells' outer edges."""
        h, w = self.z.shape
        return self.x0, self.y0 + h * self.dy, self.x0 + w * self.dx, self.y0

    def sample(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Bilinear sample at world coordinates; NaN outside the raster or next to nodata."""
        col = (np.asarray(x, dtype=np.float64) - self.x0) / self.dx - 0.5
        row = (np.asarray(y, dtype=np.float64) - self.y0) / self.dy - 0.5
        h, w = self.z.shape
        c0 = np.floor(col).astype(np.int64)
        r0 = np.floor(row).astype(np.int64)
        inside = (c0 >= 0) & (r0 >= 0) & (c0 < w - 1) & (r0 < h - 1)
        c0c = np.clip(c0, 0, w - 2)
        r0c = np.clip(r0, 0, h - 2)
        fc, fr = col - c0c, row - r0c
        z = self.z
        v = (
            z[r0c, c0c] * (1 - fc) * (1 - fr)
            + z[r0c, c0c + 1] * fc * (1 - fr)
            + z[r0c + 1, c0c] * (1 - fc) * fr
            + z[r0c + 1, c0c + 1] * fc * fr
        )
        return np.where(inside, v, np.nan)


CHUNK = 20_000  # points LayeredRaster.sample takes at a time
_CACHE: dict[tuple[str, float], Raster] = {}
_CACHE_MAX = 400  # rasters kept (a stage's terrain is ~100 tiles of 1–3 MB)


def open_raster(path: Path) -> Raster:
    """A Raster, read once per file version (path and modification time) and shared: callers must not change z."""
    path = Path(path)
    key = (str(path.resolve()), path.stat().st_mtime)
    r = _CACHE.get(key)
    if r is None:
        if len(_CACHE) >= _CACHE_MAX:
            _CACHE.clear()
        r = _CACHE[key] = Raster(path)
    return r


class LayeredRaster:
    """A base raster with finer overlay tiles on top: sample() takes the overlay value where one
    covers the point and the base value elsewhere. bounds and res are the base's."""

    def __init__(self, base: Raster, overlays: list[Raster]):
        self.base = base
        self.overlays = overlays
        self._overlay_bounds = [
            (o.x0 + o.res, o.y0 + o.z.shape[0] * o.dy + o.res, o.x0 + o.z.shape[1] * o.dx - o.res, o.y0 - o.res)
            for o in overlays
        ]

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return self.base.bounds

    @property
    def res(self) -> float:
        return self.base.res

    def sample(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64)
        if x.size > CHUNK and x.shape == y.shape:
            # points come in order (along the road, over a grid): few overlays meet each part, the others are skipped
            fx, fy = x.ravel(), y.ravel()
            parts = [self.sample(fx[i : i + CHUNK], fy[i : i + CHUNK]) for i in range(0, x.size, CHUNK)]
            return np.concatenate(parts).reshape(x.shape)
        v = self.base.sample(x, y)
        if not v.size:
            return v
        west, east, south, north = np.nanmin(x), np.nanmax(x), np.nanmin(y), np.nanmax(y)
        for o, (x0, y0, x1, y1) in zip(self.overlays, self._overlay_bounds):
            if x0 > east or x1 < west or y0 > north or y1 < south:  # none of the points on it
                continue
            k = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
            if k.any():
                f = o.sample(x[k], y[k])
                ok = ~np.isnan(f)
                vk = v[k]
                vk[ok] = f[ok]
                v[k] = vk
        return v


def load_terrain(area) -> Raster | LayeredRaster:
    """Terrain for an area: the base DTM layer, plus the fine corridor tiles if they were fetched."""
    import json

    from . import manifest

    base_path = manifest.layer_path(area, "terrain")
    if base_path is None:
        raise FileNotFoundError(f"no terrain layer for {area.name!r}")
    base = open_raster(base_path)
    fine_index = manifest.layer_path(area, "terrain_fine")
    if fine_index is None:
        return base
    tiles = json.loads(fine_index.read_text(encoding="utf-8"))["tiles"]
    return LayeredRaster(base, [open_raster(fine_index.parent / t["file"]) for t in tiles])


class TiledRaster:
    """Tiles without a base: sample() is NaN where no tile covers the point."""

    def __init__(self, tiles: list[Raster]):
        self.tiles = tiles

    def sample(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64)
        v = np.full(np.broadcast(x, y).shape, np.nan)
        x, y = np.broadcast_to(x, v.shape), np.broadcast_to(y, v.shape)
        for o in self.tiles:
            x0, x1 = o.x0, o.x0 + o.z.shape[1] * o.dx
            y1, y0 = o.y0, o.y0 + o.z.shape[0] * o.dy
            k = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1) & np.isnan(v)
            if k.any():
                v[k] = o.sample(x[k], y[k])
        return v


def load_tiles(area, kind: str) -> TiledRaster | None:
    """A tiled layer (index.json with "tiles": [{"file": ...}]) such as the canopy, or None when not fetched."""
    import json

    from . import manifest

    index = manifest.layer_path(area, kind)
    if index is None or not index.exists():
        return None
    tiles = json.loads(index.read_text(encoding="utf-8"))["tiles"]
    return TiledRaster([open_raster(index.parent / t["file"]) for t in tiles])


class PointCloudSurface:
    """A measured road-surface sampler built from classified ground, road-surface and bridge-deck XYZ points.

    LAS classes 11 (road surface) and 17 (bridge deck) take priority over generic ground classes 2 and 8 when
    observations share the same plan position. Each 256 m point-cloud tile is triangulated locally. Heights inside a valid triangle are linearly interpolated
    from its three measured vertices (a TIN); triangles with edges longer than 2 m or height jumps over 1 m are
    rejected. Unsupported locations return NaN so the caller can use the source DTM rather than inventing relief.
    """

    TILE = 256.0
    MAX_EDGE = 2.0  # m: do not bridge large holes in the classified ground returns
    MAX_DZ = 1.0  # m: reject triangles that jump between distinct vertical surfaces (e.g. bridge and ground below)
    DUPLICATE_Z_TOLERANCE = 0.10  # m: coincident XY returns farther apart than this are ambiguous, not averaged
    CACHE_TINS = 2

    def __init__(self, files: dict[tuple[int, int], Path]):
        self.files = dict(files)
        self._cache: dict[tuple[int, int], tuple[Delaunay, np.ndarray, np.ndarray] | None] = {}

    def _tin(self, ix: int, iy: int):
        key = (ix, iy)
        if key in self._cache:
            value = self._cache.pop(key)
            self._cache[key] = value
            return value

        pad = self.MAX_EDGE
        x0, y0 = ix * self.TILE - pad, iy * self.TILE - pad
        x1, y1 = (ix + 1) * self.TILE + pad, (iy + 1) * self.TILE + pad
        parts = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                path = self.files.get((ix + dx, iy + dy))
                if path is None or not path.exists():
                    continue
                try:
                    with np.load(path) as data:
                        px = np.asarray(data["x"], dtype=np.float64)
                        py = np.asarray(data["y"], dtype=np.float64)
                        pz = np.asarray(data["z"], dtype=np.float64)
                        pc = (
                            np.asarray(data["classification"], dtype=np.uint8)
                            if "classification" in data
                            else np.full(len(px), 2, np.uint8)
                        )
                except (OSError, ValueError, KeyError):
                    continue
                keep = (px >= x0) & (px <= x1) & (py >= y0) & (py <= y1) & np.isfinite(pz)
                if keep.any():
                    parts.append((px[keep], py[keep], pz[keep], pc[keep]))

        result = None
        if parts:
            x = np.concatenate([p[0] for p in parts])
            y = np.concatenate([p[1] for p in parts])
            z = np.concatenate([p[2] for p in parts])
            classification = np.concatenate([p[3] for p in parts])
            xy = np.column_stack([x, y])
            # At coincident plan positions prefer the explicit road/bridge classes over generic ground. Conflicting
            # elevations within the winning class are ambiguous (often multiple vertical surfaces), so discard them
            # instead of averaging them into a height that was never measured.
            unique, inverse = np.unique(xy, axis=0, return_inverse=True)
            if len(unique) >= 3:
                priority = np.select(
                    [classification == 8, classification == 2, classification == 11, classification == 17],
                    [0, 1, 2, 3],
                    default=-1,
                )
                best_priority = np.full(len(unique), -1, dtype=np.int8)
                np.maximum.at(best_priority, inverse, priority)
                winning = priority == best_priority[inverse]
                winning_inverse, winning_z = inverse[winning], z[winning]
                count = np.bincount(winning_inverse, minlength=len(unique))
                total = np.bincount(winning_inverse, weights=winning_z, minlength=len(unique))
                z_min = np.full(len(unique), np.inf)
                z_max = np.full(len(unique), -np.inf)
                np.minimum.at(z_min, winning_inverse, winning_z)
                np.maximum.at(z_max, winning_inverse, winning_z)
                consistent = (count > 0) & ((z_max - z_min) <= self.DUPLICATE_Z_TOLERANCE)
                unique = unique[consistent]
                uz = (total[consistent] / np.maximum(count[consistent], 1))
                if len(unique) >= 3:
                    try:
                        tri = Delaunay(unique)
                        v = unique[tri.simplices]
                        a = np.linalg.norm(v[:, 0] - v[:, 1], axis=1)
                        b = np.linalg.norm(v[:, 1] - v[:, 2], axis=1)
                        c = np.linalg.norm(v[:, 2] - v[:, 0], axis=1)
                        dz = np.abs(uz[tri.simplices])
                        max_dz = np.maximum.reduce(
                            [np.abs(dz[:, 0] - dz[:, 1]), np.abs(dz[:, 1] - dz[:, 2]), np.abs(dz[:, 2] - dz[:, 0])]
                        )
                        supported = (np.maximum(np.maximum(a, b), c) <= self.MAX_EDGE) & (max_dz <= self.MAX_DZ)
                        result = (tri, uz, supported)
                    except QhullError:
                        result = None

        self._cache[key] = result
        while len(self._cache) > self.CACHE_TINS:
            self._cache.pop(next(iter(self._cache)))
        return result

    def sample(self, x, y) -> np.ndarray:
        """Piecewise-planar interpolation of measured XYZ; NaN where samples do not support a local triangle."""
        x, y = np.broadcast_arrays(np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64))
        shape = x.shape
        xf, yf = x.ravel(), y.ravel()
        out = np.full(len(xf), np.nan, dtype=np.float64)
        finite = np.isfinite(xf) & np.isfinite(yf)
        if not finite.any():
            return out.reshape(shape)
        keys = np.column_stack([np.floor(xf[finite] / self.TILE), np.floor(yf[finite] / self.TILE)]).astype(np.int64)
        indices = np.flatnonzero(finite)
        for key in np.unique(keys, axis=0):
            ix, iy = int(key[0]), int(key[1])
            in_tile = (keys[:, 0] == ix) & (keys[:, 1] == iy)
            target_indices = indices[in_tile]
            tin = self._tin(ix, iy)
            if tin is None:
                continue
            tri, z, supported = tin
            q = np.column_stack([xf[target_indices], yf[target_indices]])
            simplex = tri.find_simplex(q)
            inside = simplex >= 0
            if not inside.any():
                continue
            target = target_indices[inside]
            si = simplex[inside]
            ok = supported[si]
            if not ok.any():
                continue
            target, si, q = target[ok], si[ok], q[inside][ok]
            transform = tri.transform[si]
            bary = np.einsum("nij,nj->ni", transform[:, :2, :], q - transform[:, 2, :])
            weights = np.column_stack([bary, 1.0 - bary.sum(axis=1)])
            out[target] = np.einsum("ni,ni->n", weights, z[tri.simplices[si]])
        return out.reshape(shape)


def load_pointcloud_surface(area) -> PointCloudSurface | None:
    """Load measured classified ground, road-surface and bridge-deck XYZ files, if this area has any."""
    import json

    from . import manifest

    index = manifest.layer_path(area, "pointcloud")
    if index is None or not index.exists():
        return None
    try:
        meta = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    files = {}
    for tile in meta.get("tiles", []):
        name = tile.get("points_file")
        if name:
            path = index.parent / name
            if path.is_file():
                files[(int(tile["ix"]), int(tile["iy"]))] = path
    return PointCloudSurface(files) if files else None
