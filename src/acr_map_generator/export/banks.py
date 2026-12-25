"""The banks beside the road: the cuts, fills and ditches just beyond the verge.

A bank runs along the road, so a square grid cuts it into steps wherever the road is not due north or east: the face
shows as jagged triangles, and the crest of the bank zigzags. Two things are done about it, both only near the road:

- BankGround: the terrain model is averaged along the road and across each bank from the verge outwards. The
  longitudinal filter removes route-direction noise and raster steps; the transverse filter softens short cross-bank
  irregularities without averaging through the road. The terrain mesh, roadside objects and scenery all sample it.
- bank_rows: where the ground beyond the verge is steep or has a ditch, the mesh gets rows along the road there
  (terrain_mesh.BANK_OFFS m beyond the road edge) in place of the grid (build_tiles, banks).
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.spatial import cKDTree

from ..core.curve import arc_length, left_normals, resample
from ..core.raster import Ground
from .terrain_mesh import BANK_OFFS, VERGE

BANK_STEEP = 0.45  # rise per m across the road, anywhere beyond the verge up to the last row, from which there are rows
BANK_PAD = 6.0  # m: the rows go on this far past each end of a steep stretch (and join stretches closer than twice it)
SMOOTH_SIGMA = 1.5  # m along the road
TRANSVERSE_SMOOTH_SIGMA = 1.5  # m across the bank, outwards from the road edge
# m beyond the road edge: all of the averaging up to the first, none from the second
SMOOTH_FULL, SMOOTH_NONE = 6.0, 9.0
STEP = 0.5  # m between the line's samples
KERNEL_STEP = 2  # line samples between the points averaged (1 m)


class BankGround:
    """The terrain model averaged along the road beside it: sample(e, n) as the raster's.

    cl: (n, 2+) E, N per centreline vertex; hw: (left, right) m to each edge. A point beside the road is smoothed
    longitudinally with SMOOTH_SIGMA and transversely with TRANSVERSE_SMOOTH_SIGMA. Transverse samples start at the
    corresponding road edge and extend outwards, so the filter never averages through the road to the opposite bank."""

    def __init__(self, dtm: Ground, cl: np.ndarray, hw):
        self.raw = dtm
        s = arc_length(cl)
        t, self._p = resample(cl, STEP, s)
        self._left = left_normals(self._p)
        self._hw = tuple(np.interp(t, s, np.broadcast_to(np.asarray(h, dtype=np.float64), (len(s),))) for h in hw)
        self._tree = cKDTree(self._p)
        self._reach = float(max(h.max() for h in self._hw)) + SMOOTH_NONE
        r = int(np.ceil(2.5 * SMOOTH_SIGMA / (STEP * KERNEL_STEP)))
        self._k = np.arange(-r, r + 1) * KERNEL_STEP
        self._g = np.exp(-0.5 * (self._k * STEP / SMOOTH_SIGMA) ** 2)

        # Pre-sample each bank cross-section from the road edge outwards, then smooth only across that section.
        # Nearest-edge padding prevents the filter from pulling in samples from the road surface or opposite bank.
        transverse_radius = 2.5 * TRANSVERSE_SMOOTH_SIGMA
        width_span = max(float(h.max() - h.min()) for h in self._hw)
        self._bank_offsets = (
            np.arange(int(np.ceil((SMOOTH_NONE + transverse_radius + width_span) / STEP)) + 1, dtype=np.float64) * STEP
        )
        transverse_sigma_samples = TRANSVERSE_SMOOTH_SIGMA / STEP
        self._bank_z = []
        for h, sign in zip(self._hw, (1.0, -1.0)):
            distance = h[:, None] + self._bank_offsets[None, :]
            e = self._p[:, 0:1] + sign * self._left[:, 0:1] * distance
            n = self._p[:, 1:2] + sign * self._left[:, 1:2] * distance
            raw_z = np.asarray(self.raw.sample(e, n), dtype=np.float64)
            valid = np.isfinite(raw_z)
            numerator = gaussian_filter1d(
                np.where(valid, raw_z, 0.0),
                sigma=transverse_sigma_samples,
                axis=1,
                mode="nearest",
                truncate=2.5,
            )
            denominator = gaussian_filter1d(
                valid.astype(np.float64),
                sigma=transverse_sigma_samples,
                axis=1,
                mode="nearest",
                truncate=2.5,
            )
            self._bank_z.append(np.where(denominator > 1e-12, numerator / np.maximum(denominator, 1e-12), np.nan))

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return self.raw.bounds

    @property
    def res(self) -> float:
        return self.raw.res

    def sample(self, x, y) -> np.ndarray:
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
        # Sample the transversely smoothed bank at the same local offset beside neighbouring line samples.
        # Fractional station interpolation retains the query's sub-STEP along-road position.
        jj = j[:, None] + self._k
        station = jj.astype(np.float64) + along[:, None] / STEP
        inside = (station >= 0.0) & (station <= len(self._p) - 1)
        station = np.clip(station, 0.0, len(self._p) - 1)
        i0 = np.floor(station).astype(np.intp)
        i1 = np.minimum(i0 + 1, len(self._p) - 1)
        fs = station - i0
        zz = np.full(station.shape, np.nan)
        for side, side_mask in enumerate((lat >= 0.0, lat < 0.0)):
            if not side_mask.any():
                continue
            h = self._hw[side]
            h0 = h[i0[side_mask]]
            h1 = h[i1[side_mask]]
            h_at = h0 * (1.0 - fs[side_mask]) + h1 * fs[side_mask]
            # Preserve the same absolute lateral position as the original along-road filter.
            beyond_at = np.maximum(0.0, np.abs(lat[side_mask, None]) - h_at)
            lateral = np.clip(beyond_at / STEP, 0.0, len(self._bank_offsets) - 1)
            l0 = np.floor(lateral).astype(np.intp)
            l1 = np.minimum(l0 + 1, len(self._bank_offsets) - 1)
            fl = lateral - l0
            grid = self._bank_z[side]
            z00 = grid[i0[side_mask], l0]
            z01 = grid[i0[side_mask], l1]
            z10 = grid[i1[side_mask], l0]
            z11 = grid[i1[side_mask], l1]
            z0 = z00 * (1.0 - fl) + z01 * fl
            z1 = z10 * (1.0 - fl) + z11 * fl
            zz[side_mask] = z0 * (1.0 - fs[side_mask]) + z1 * fs[side_mask]
        zz[~inside] = np.nan
        g = np.where(np.isfinite(zz), self._g, 0.0)
        mean = (g * np.nan_to_num(zz)).sum(axis=1) / np.maximum(g.sum(axis=1), 1e-12)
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
