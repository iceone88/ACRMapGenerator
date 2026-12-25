"""The banks beside the road: the cuts, fills and ditches just beyond the verge, smooth along the road.

A bank runs along the road, so a square grid cuts it into steps wherever the road is not due north or east: the face
shows as jagged triangles, and the crest of the bank zigzags. Two things are done about it, both only near the road:
- BankGround: the terrain model averaged along the road (never across it) from the verge outwards. What the averaging
takes away is the LiDAR's noise and the steps of its cells; the bank's own shape across the road stays as it is. The
terrain mesh, the roadside objects and the scenery all sample it, so they stand on the same ground.
- bank_rows: where the ground beyond the verge is steep or has a ditch, the mesh gets rows along the road there
(terrain_mesh.BANK_OFFS m beyond the road edge) in place of the grid (build_tiles, banks).
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.spatial import cKDTree

from ..core.curve import arc_length, left_normals, resample
from ..core.raster import Ground
from .terrain_mesh import BANK_OFFS, VERGE
BANK_STEEP = 0.45  # rise per m across the road, anywhere beyond the verge up to the last row, from which there are rows
BANK_PAD = 6.0  # m: the rows go on this far past each end of a steep stretch (and join stretches closer than twice it)
SMOOTH_SIGMA = 0.0  # disabled for the stock-terrain test; 0 means no environmental smoothing
# m beyond the road edge: all of the averaging up to the first, none from the second
SMOOTH_FULL, SMOOTH_NONE = 6.0, 9.0
STEP = 0.5  # m between the line's samples
KERNEL_STEP = 2  # line samples between the points averaged (1 m)

class BankGround:
    """The terrain model averaged along the road beside it: sample(e, n) as the raster's.

    cl: (n, 2+) E, N per centreline vertex; hw: (left, right) m to each edge. A point d m beside the line is averaged
    with the points d m beside it a little before and after (a Gaussian, SMOOTH_SIGMA), so round a bend it follows the
    bend. On the road itself too: nothing there takes its height from the terrain but the grid points under it."""
    def __init__(self, dtm: Ground, cl: np.ndarray, hw):
        self.raw = dtm
        s = arc_length(cl)
        t, self._p = resample(cl, STEP, s)
        self._left = left_normals(self._p)
        self._hw = tuple(np.interp(t, s, np.broadcast_to(np.asarray(h, dtype=np.float64), (len(s),))) for h in hw)
        self._tree = cKDTree(self._p)
        self._reach = float(max(h.max() for h in self._hw)) + SMOOTH_NONE
        if SMOOTH_SIGMA > 0.0:
            r = int(np.ceil(2.5 * SMOOTH_SIGMA / (STEP * KERNEL_STEP)))
            self._k = np.arange(-r, r + 1) * KERNEL_STEP
            self._g = np.exp(-0.5 * (self._k * STEP / SMOOTH_SIGMA) ** 2)
        else:
            # Identity kernel: avoid division by zero when smoothing is disabled.
            self._k = np.array([0], dtype=np.int64)
            self._g = np.array([1.0], dtype=np.float64)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return self.raw.bounds

    @property
    def res(self) -> float:
        return self.raw.res

    def sample(self, x, y) -> np.ndarray:
        # With sigma 0, delegate directly to the original terrain without averaging.
        if SMOOTH_SIGMA <= 0.0:
            return self.raw.sample(x, y)
        z = np.array(self.raw.sample(x, y), dtype=np.float64)
        shape = z.shape
        q = np.column_stack([np.broadcast_to(x, shape).ravel(), np.broadcast_to(y, shape).ravel()])
        z = z.ravel()
        d, j = self._tree.query(q, distance_upper_bound=self._reach)
        near = np.where(np.isfinite(d) & ~np.isnan(z))[0]
        if not len(near):
            return z.reshape(shape)
        q, j = q[near], j[near]
        rel = q - self._p[j]
        left = self._left[j]
        lat = (rel * left).sum(axis=1)  # m left of the line
        along = rel[:, 0] * left[:, 1] - rel[:, 1] * left[:, 0]  # m ahead of the sample
        beyond = np.abs(lat) - np.where(lat >= 0, self._hw[0][j], self._hw[1][j])
        w = np.clip((SMOOTH_NONE - beyond) / (SMOOTH_NONE - SMOOTH_FULL), 0.0, 1.0)
        # past the line's ends, and inside a bend tighter than the offset, "along the road" means nothing
        w = np.where(np.abs(along) > STEP, 0.0, w * w * (3 - 2 * w))
        m = w > 0
        if not m.any():
            return z.reshape(shape)
        near, j, lat, along, w = near[m], j[m], lat[m], along[m], w[m]
        # the same offset beside each neighbouring sample of the line, (points, samples); past an end: left out
        jj = j[:, None] + self._k
        inside = (jj >= 0) & (jj < len(self._p))
        jj = np.clip(jj, 0, len(self._p) - 1)
        nb = self._left[jj]
        pe = self._p[jj, 0] + nb[..., 0] * lat[:, None] + nb[..., 1] * along[:, None]
        pn = self._p[jj, 1] + nb[..., 1] * lat[:, None] - nb[..., 0] * along[:, None]
        zz = np.full(jj.shape, np.nan)
        zz[inside] = self.raw.sample(pe[inside], pn[inside])
        g = np.where(np.isnan(zz), 0.0, self._g)
        mean = (g * np.nan_to_num(zz)).sum(axis=1) / g.sum(axis=1)  # (the point itself is always there)
        z[near] += w * (mean - z[near])
        return z.reshape(shape)


def bank_rows(ground: Ground, cl: np.ndarray, hw) -> tuple[np.ndarray, np.ndarray]:
    """(left, right) bool per centreline vertex: the ground beyond the verge is steep there (BANK_STEEP, up or down), so
    the mesh takes rows along the road instead of the grid. cl, hw as BankGround."""
    s = arc_length(cl)
    t, p = resample(cl, 1.0, s)
    left = left_normals(p)
    offs = np.array((VERGE, *BANK_OFFS))
    size = 2 * int(round(BANK_PAD)) + 1
    out = []
    for h, sign in zip(hw, (1.0, -1.0)):
        o = np.interp(t, s, np.broadcast_to(np.asarray(h, dtype=np.float64), (len(s),)))[:, None] + offs
        z = ground.sample(p[:, 0:1] + sign * left[:, 0:1] * o, p[:, 1:2] + sign * left[:, 1:2] * o)
        rise = np.nan_to_num(np.abs(np.diff(z, axis=1)) / np.diff(offs))
        steep = maximum_filter1d((rise.max(axis=1) >= BANK_STEEP).astype(np.uint8), size, mode="constant")
        out.append(np.interp(s, t, steep) > 0.5)
    return out[0], out[1]
