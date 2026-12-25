"""Centre line: the stage's line (its route file, as drawn and refined in the app) through every vertex as drawn; its
heights, width and crossfall from the LiDAR terrain.

The line (the route step's: a smooth curve through the drawn vertices, core/curve.py) is resampled every STEP metres; it
is not moved. The road edges are measured from it in the DTM and the imagery, then kept consistent along the road: the
road's width and where its middle lies from the line change slowly, and both edges move together (_consistent).

The terrain search for the road bed is kept beside it as a suggestion (shown in the app), never applied by itself: at
every STEP metres a cross-section of the DTM is taken perpendicular to the line (±HALF metres), each candidate centre
offset is scored by how much a road-wide window around it looks like a road bed (nearly level across, planar; the
point cloud's road strip and the canopy weigh in), and Viterbi picks the cheapest smooth sequence of offsets. Where the
terrain shows no clear road bed under the line (low confidence) the share of such samples is reported for review.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from pyproj import Transformer

from ..core import manifest
from ..core.curve import arc_length, left_normals
from ..core.files import read_feature, read_line
from ..core.raster import Raster, load_terrain, load_tiles
from ..core.stage import Stage
from .canopy import covered_along
from .road_image import image_edges

STEP = 2.0  # m between cross-sections
HALF = 12.0  # m search half-width either side of the guide
D_OFF = 0.5  # m offset resolution
WINDOW = 4.0  # m road-bed window (narrower than the road so it fits inside)
OUT_SIGMA = 3.0  # m smoothing of the LiDAR suggestion
K_RMS = 5.0  # weight of window planarity residual (1/m) vs cross slope (m/m)
PRIOR = 0.15  # cost at |offset| = HALF, quadratic: keeps ambiguous spots near the guide
SMOOTH = 0.04  # transition cost per (m of offset change)^2 between consecutive sections
MAX_SHIFT = 1.5  # m max offset change between consecutive sections
LOW_CONF_SLOPE = 0.12  # best window cross slope above this = no clear road bed
# Bridges/culverts: the DTM is bare earth, so the road drops into the gap below every bridge.
MAX_GRADE = 0.25  # longitudinal grade no road here exceeds; steeper steps are structures
STRUCT_MERGE = 60.0  # m: steep steps closer than this belong to one structure
STRUCT_PAD = 2.0  # m added on both ends of a detected structure
# Smoothed route-elevation reference for gates and route-level calculations only. The physical road mesh uses the
# unsmoothed DTM / classified LiDAR surface, not this centreline profile.
ROAD_Z_SIGMA = 3.0  # m Gaussian sigma of the route-elevation reference (not the exported physical road surface)
CROSS_OFFS = (-2.0, -1.0, 1.0, 2.0)  # m to the left of travel (negative = right): DTM samples for the crossfall
MAX_CROSSFALL = 0.10  # camber/superelevation never exceeds this
CROSS_SIGMA = 8.0  # m smoothing of the crossfall along the road
# Road width: per side, the first lateral offset where the DTM leaves the road plane
EDGE_SEARCH = 8.0  # m searched on each side
EDGE_STEP = 0.25  # m lateral sampling
EDGE_DEV = 0.10  # m off the road reference surface = cut slope, ditch or drop-off
EDGE_INNER = 1.0  # m: edges are searched beyond this offset
HALF_MIN, HALF_MAX = 2.0, 4.5  # m per side (4-9 m road)
# Road under trees: few laser pulses reach the ground there, so the terrain model is interpolated and its flattest
# strip may be anywhere. Where the canopy model shows trees over the road, the search stays near the line.
COVERED_HALF = 4.0  # m: search half-width under trees
COVERED_PRIOR = 1.0  # cost at |offset| = COVERED_HALF under trees (vs PRIOR at HALF in the open)
# Road seen in the point cloud (open road only): a strip WINDOW wide whose ground intensity differs in the same
# direction from both sides (asphalt darker than grass on both sides, gravel lighter). A field edge differs from one
# side only and does not count. The bonus is the smaller of the two side contrasts, capped.
INT_SIDE = (1.5, 4.5)  # m beyond the window's edges: the sides
INT_MIN_SHARE = 0.5  # share of cells with ground points needed in the window and in each side
INT_CAP = 0.3  # relative contrast that earns the full bonus
K_INT = 0.3  # the full bonus, in cost units (a flat window costs ~0.05, PRIOR at HALF is 0.15)
HALF_DEFAULT = 2.75  # m per side when no edge is found on either side
# Road edges from the aerial imagery (process/road_image.py), each side on its own: used where the edge shows
# clearly (IMG_CONTRAST), the road is not under trees, and on most of IMG_WINDOW m around; elsewhere the DTM's edge.
IMG_CONTRAST = 80.0  # colour difference across the edge (RGB distance; gravel between fields: 150-230)
# ... or a fainter edge that keeps its place along the road (a grassy track's wheel ruts: 40-65, steady within
# 0.4 m), where noise jumps about by a metre or more
IMG_CONTRAST_STEADY, IMG_STEADY_SD = 40.0, 0.4
IMG_WINDOW = 21.0  # m along the road: the median of the image's edges, and the share that must show
IMG_HALF_MIN = 1.0  # m per side (the DTM's own floor is HALF_MIN)
MIN_WIDTH = 3.0  # m: the road is widened evenly to this
WIDTH_WINDOW = 21.0  # m along the road for the low-percentile filter
WIDTH_PCT = 25  # percentile: a road is only as wide as its narrow spots (a median spills over them)
WIDTH_SIGMA = 4.0  # m smoothing after the percentile filter
# Tuned on SS8 against "road edge more than 20 cm off the DTM": fixed 6 m = 22% of samples, median
# filter = 27%, this = ~2%.
# A consistent road (_consistent): each side measured on its own let the edges move apart (one in, the other out: an S
# in a straight road) and the width change by over 1 m in 10 m on 10-15 % of Perafort SS1-SS4, mostly where an edge
# switched between the imagery and the terrain (9-19 times per km, up to 2.4 m at once). The width and the middle are
# kept apart instead: the width is the median of WIDTH_LONG m and narrows or widens by at most WIDTH_SLOPE m per m
# (keeping the narrow spots), the middle is smoothed over CENTRE_SIGMA m; an edge moves from the image's to the
# terrain's over IMG_WINDOW m.
WIDTH_LONG = 61.0  # m along the road: the median of the width
WIDTH_SLOPE = 0.025  # m of width per m along the road (0.5 m in 20 m)
CENTRE_SIGMA = 15.0  # m: smoothing of the road's middle (from the line)


def _bridge_profile(s: np.ndarray, z: np.ndarray) -> tuple[np.ndarray, list[dict]]:
    """Replace spans where the profile is steeper than MAX_GRADE by a straight line across."""
    grade = np.abs(np.diff(z) / np.maximum(np.diff(s), 1e-6))
    steep = np.where(grade > MAX_GRADE)[0]
    zf = z.copy()
    spans: list[dict] = []
    if len(steep) == 0:
        return zf, spans
    groups = np.split(steep, np.where(np.diff(s[steep]) > STRUCT_MERGE)[0] + 1)
    for g in groups:
        a = np.searchsorted(s, s[g[0]] - STRUCT_PAD, side="right") - 1
        b = np.searchsorted(s, s[g[-1] + 1] + STRUCT_PAD, side="left")
        a, b = max(a, 0), min(b, len(s) - 1)
        line = np.interp(s[a : b + 1], [s[a], s[b]], [z[a], z[b]])
        depth = float((line - z[a : b + 1]).max())
        zf[a : b + 1] = line
        spans.append({"from_m": round(float(s[a]), 1), "to_m": round(float(s[b]), 1), "depth_m": round(depth, 2)})
    return zf, spans


def _resample(xy: np.ndarray, step: float) -> np.ndarray:
    s = arc_length(xy)
    t = np.linspace(0, s[-1], max(2, int(round(s[-1] / step)) + 1))
    return np.column_stack([np.interp(t, s, xy[:, 0]), np.interp(t, s, xy[:, 1])])


def _smooth(a: np.ndarray, sigma_samples: float) -> np.ndarray:
    """Gaussian smoothing along axis 0 with edge padding (endpoints stay put)."""
    if sigma_samples <= 0:
        return a
    r = int(np.ceil(3 * sigma_samples))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma_samples) ** 2)
    k /= k.sum()
    pad = np.pad(a, [(r, r)] + [(0, 0)] * (a.ndim - 1), mode="edge")
    if a.ndim == 1:
        return np.convolve(pad, k, mode="valid")
    return np.column_stack([np.convolve(pad[:, j], k, mode="valid") for j in range(a.shape[1])])


def _window_costs(z: np.ndarray, offs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per cross-section and centre offset: (cost, |cross slope|) of a WINDOW-wide linear fit."""
    n, m = z.shape
    half_w = int(round(WINDOW / 2 / D_OFF))
    cost = np.full((n, m), np.inf)
    slope = np.full((n, m), np.inf)
    u = np.arange(-half_w, half_w + 1) * D_OFF
    uu = (u**2).sum()
    for j in range(half_w, m - half_w):
        w = z[:, j - half_w : j + half_w + 1]
        mean = w.mean(axis=1, keepdims=True)
        b = ((w - mean) * u).sum(axis=1) / uu  # least-squares slope across the window
        resid = w - mean - b[:, None] * u
        rms = np.sqrt((resid**2).mean(axis=1))
        slope[:, j] = np.abs(b)
        cost[:, j] = np.abs(b) + K_RMS * rms
    cost[~np.isfinite(cost)] = np.inf  # NaN windows (nodata) are never chosen
    cost += PRIOR * (offs / HALF) ** 2
    return cost, slope


def _strip_mean(v: np.ndarray, a: int, b: int) -> tuple[np.ndarray, np.ndarray]:
    """Per cross-section and column j: mean and share of valid cells of v[:, j + a : j + b + 1] (NaN = no data)."""
    n, m = v.shape
    ok = np.isfinite(v)
    cs = np.concatenate([np.zeros((n, 1)), np.cumsum(np.where(ok, v, 0.0), axis=1)], axis=1)
    cn = np.concatenate([np.zeros((n, 1)), np.cumsum(ok, axis=1)], axis=1)
    j = np.arange(m)
    lo, hi = np.clip(j + a, 0, m), np.clip(j + b + 1, 0, m)
    width = b - a + 1
    total, count = cs[:, hi] - cs[:, lo], cn[:, hi] - cn[:, lo]
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(count > 0, total / count, np.nan)
    return mean, count / width


def _intensity_bonus(inten: np.ndarray) -> np.ndarray:
    """Per cross-section and offset: 0..1, how clearly a road-wide strip there stands out from both sides."""
    hw = int(round(WINDOW / 2 / D_OFF))
    s0, s1 = (int(round(x / D_OFF)) for x in INT_SIDE)
    win, wok = _strip_mean(inten, -hw, hw)
    left, lok = _strip_mean(inten, hw + s0, hw + s1)
    right, rok = _strip_mean(inten, -hw - s1, -hw - s0)
    with np.errstate(invalid="ignore", divide="ignore"):
        dark = np.minimum(left - win, right - win) / win  # road darker than both sides
        light = np.minimum(win - left, win - right) / np.minimum(left, right)  # road lighter than both
    c = np.fmax(dark, light)
    ok = (wok >= INT_MIN_SHARE) & (lok >= INT_MIN_SHARE) & (rok >= INT_MIN_SHARE) & np.isfinite(c)
    return np.where(ok, np.clip(c / INT_CAP, 0, 1), 0.0)


def _viterbi(cost: np.ndarray, offs: np.ndarray) -> np.ndarray:
    n, m = cost.shape
    dj = offs[None, :] - offs[:, None]
    trans = SMOOTH * dj**2
    trans[np.abs(dj) > MAX_SHIFT + 1e-9] = np.inf
    acc = cost[0].copy()
    back = np.zeros((n, m), dtype=np.int32)
    for i in range(1, n):
        tot = acc[:, None] + trans  # from (rows) -> to (cols)
        back[i] = tot.argmin(axis=0)
        acc = tot[back[i], np.arange(m)] + cost[i]
    path = np.empty(n, dtype=np.int32)
    path[-1] = int(acc.argmin())
    for i in range(n - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    return path


def _crossfall(dtm: Raster, xy: np.ndarray, structures: list[dict], s: np.ndarray) -> np.ndarray:
    """Robust crossfall (rise per metre to the left) from DTM samples inside the road, clamped and smoothed."""
    left = left_normals(xy)  # left of travel in (E, N)
    offs = np.array(CROSS_OFFS)
    z = dtm.sample(xy[:, 0:1] + left[:, 0:1] * offs, xy[:, 1:2] + left[:, 1:2] * offs)
    z0 = dtm.sample(xy[:, 0], xy[:, 1])[:, None]
    cf = np.nansum((z - z0) * offs, axis=1) / (offs**2).sum()
    for st in structures:  # DTM under a bridge says nothing about the deck
        cf[(s >= st["from_m"]) & (s <= st["to_m"])] = np.nan
    bad = ~np.isfinite(cf)
    if bad.all():
        return np.zeros(len(cf))
    cf[bad] = np.interp(s[bad], s[~bad], cf[~bad])
    return _smooth(np.clip(cf, -MAX_CROSSFALL, MAX_CROSSFALL), CROSS_SIGMA / STEP)


def _road_edges(dtm: Raster, xy: np.ndarray, structures: list[dict], s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Left/right distance (m) from xy to the road edges, measured from the DTM, filtered along the road.

    A centre-height + crossfall reference is extended sideways only to identify the road boundary. The final mesh
    does not use this plane for its physical surface. Walking outward, the edge is the first offset where the DTM
    departs from the reference by more than EDGE_DEV on
    two consecutive samples. A side without an edge (open ground) takes the other side's width.
    """
    from scipy.ndimage import percentile_filter

    left = left_normals(xy)
    offs = np.arange(-EDGE_SEARCH, EDGE_SEARCH + 1e-9, EDGE_STEP)
    z = dtm.sample(xy[:, 0:1] + left[:, 0:1] * offs, xy[:, 1:2] + left[:, 1:2] * offs)
    z0 = dtm.sample(xy[:, 0], xy[:, 1])
    cf = _crossfall(dtm, xy, structures, s)
    dev = np.abs(z - (z0[:, None] + cf[:, None] * offs))
    off_road = dev > EDGE_DEV
    off_road = off_road & np.roll(off_road, -1, axis=1) | np.isnan(dev)  # two in a row (or no data)

    def first_edge(cols: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        hit = off_road[:, cols]
        found = hit.any(axis=1)
        k = hit.argmax(axis=1)
        return np.where(found, np.abs(offs[cols][k]) - EDGE_STEP / 2, np.nan), found

    wl, fl = first_edge(np.where(offs > EDGE_INNER)[0])
    wr, fr = first_edge(np.where(offs < -EDGE_INNER)[0][::-1])
    wl = np.where(fl, wl, np.where(fr, wr, HALF_DEFAULT))  # open side mirrors the other side
    wr = np.where(fr, wr, np.where(fl, wl, HALF_DEFAULT))
    for st in structures:  # the DTM under a bridge says nothing about the deck width
        k = (s >= st["from_m"]) & (s <= st["to_m"])
        wl[k] = wr[k] = np.nan
    out = []
    for w in (wl, wr):
        bad = ~np.isfinite(w)
        if bad.all():
            w = np.full_like(w, HALF_DEFAULT)
        elif bad.any():
            w[bad] = np.interp(s[bad], s[~bad], w[~bad])
        w = percentile_filter(w, WIDTH_PCT, size=int(WIDTH_WINDOW / STEP) | 1, mode="nearest")
        out.append(_smooth(np.clip(w, HALF_MIN, HALF_MAX), WIDTH_SIGMA / STEP))
    return out[0], out[1]


def _nan_median(a: np.ndarray, size: int) -> np.ndarray:
    """Running median of a over size samples (odd), NaN ignored (NaN where the window has no value)."""
    import warnings

    from numpy.lib.stride_tricks import sliding_window_view

    r = size // 2
    win = sliding_window_view(np.pad(a, r, mode="edge"), size)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN windows
        return np.nanmedian(win, axis=1)


def _with_image(dtm_side: np.ndarray, img_side: np.ndarray, contrast: np.ndarray, hidden: np.ndarray):
    """One side's edge: the image's where it shows on most of IMG_WINDOW m around and is not hidden (trees, a bridge,
    a shadow's edge), else the DTM's, moving from one to the other over IMG_WINDOW m. The image's edge is the median of
    those that show. Returns (m from the line, from the image or not)."""
    from scipy.ndimage import uniform_filter1d

    size = int(IMG_WINDOW / STEP) | 1
    mean = uniform_filter1d(img_side, size, mode="nearest")
    sd = np.sqrt(np.maximum(uniform_filter1d(img_side**2, size, mode="nearest") - mean**2, 0))
    c = np.nan_to_num(contrast)
    ok = (c >= IMG_CONTRAST) | ((c >= IMG_CONTRAST_STEADY) & (sd <= IMG_STEADY_SD))
    ok &= ~hidden
    use = uniform_filter1d(ok.astype(float), size, mode="nearest") >= 0.5
    img = _nan_median(np.where(ok, img_side, np.nan), size)
    use &= np.isfinite(img)
    share = uniform_filter1d(use.astype(float), size, mode="nearest")  # 0..1: a ramp where the source changes
    w = share * np.nan_to_num(img) + (1 - share) * dtm_side
    return np.clip(_smooth(w, WIDTH_SIGMA / STEP), IMG_HALF_MIN, HALF_MAX), use


def _lipschitz_floor(w: np.ndarray, s: np.ndarray, slope: float) -> np.ndarray:
    """The highest curve under w that changes by at most slope per m along s: w where it is narrowest, and from there a
    ramp up to the rest. min over j of w_j + slope |s_i - s_j|, the j behind and the j ahead each a running minimum."""
    behind = np.minimum.accumulate(w - slope * s) + slope * s
    ahead = np.minimum.accumulate((w + slope * s)[::-1])[::-1] - slope * s
    return np.minimum(behind, ahead)


def _consistent(left: np.ndarray, right: np.ndarray, s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The edges as a road of slowly changing width around a slowly moving middle (see WIDTH_LONG): (left, right)."""
    from scipy.ndimage import median_filter

    step = float(np.median(np.diff(s))) if len(s) > 1 else STEP
    width = np.maximum(left + right, MIN_WIDTH)
    width = median_filter(width, size=int(WIDTH_LONG / step) | 1, mode="nearest")
    width = _smooth(_lipschitz_floor(width, s, WIDTH_SLOPE), WIDTH_SIGMA / step)
    half = width / 2
    mid = _smooth((left - right) / 2, CENTRE_SIGMA / step)  # the road's middle, m left of the line
    lo = np.maximum(half - IMG_HALF_MIN, 0)  # each edge at least IMG_HALF_MIN from the line, at most HALF_MAX
    hi = np.maximum(HALF_MAX - half, 0)
    mid = np.clip(mid, -np.minimum(lo, hi), np.minimum(lo, hi))
    return half + mid, half - mid


def edges(props: dict, n: int, default: float = 3.0) -> tuple[np.ndarray, np.ndarray]:
    """The road's edges along a centreline as measured (its GeoJSON properties, n vertices): m from the line to the
    left and to the right edge. A centreline from before they were kept gives its half width to both."""
    hw = np.asarray(props.get("half_width_m", np.full(n, default)), dtype=float)
    left = np.asarray(props.get("left_m", hw), dtype=float)
    right = np.asarray(props.get("right_m", hw), dtype=float)
    return left, right


def stage_edges(stage: Stage, feat: dict) -> tuple[np.ndarray, np.ndarray]:
    """The road's edges the exports use: as measured (edges), with the sides drawn by hand in the stage's route file
    in their place where they cross the line's cross-sections (core/road_edges.py). feat: the centreline feature. A
    centreline without them gives half the stage's [export.package] road_width to both sides (6 m without one), the
    same for every caller (the build, the package, Terrain's Generate)."""
    from ..core.road_edges import drawn_offsets, read_edges

    pkg = stage.config.export.package
    default = (pkg.road_width if pkg else 6.0) / 2
    xy = np.array(feat["geometry"]["coordinates"], dtype=float)[:, :2]
    left, right = (a.copy() for a in edges(feat["properties"], len(xy), default))
    drawn = read_edges(stage.path)
    if drawn:
        fwd = Transformer.from_crs("EPSG:4326", stage.area.crs, always_xy=True)
        nrm = left_normals(xy)
        for e in drawn:
            lon, lat = np.array(e["coords"]).T
            i, w = drawn_offsets(xy, nrm, np.column_stack(fwd.transform(lon, lat)), e["side"])
            (left if e["side"] == "left" else right)[i] = w
    return left, right


def _lidar_suggestion(stage: Stage, dtm, base: np.ndarray, nrm: np.ndarray) -> dict:
    """The road bed the terrain (and the point cloud's intensity) shows across the line, searched HALF m each way:
    advice only, never applied. Per sample: off (m left of the line), low (no clear road bed under the line itself),
    covered (canopy over the road: the search kept near the line), seen (the point cloud shows a road strip under the
    line); suggestion: the line it gives."""
    offs = np.arange(-HALF, HALF + 1e-9, D_OFF)
    px = base[:, 0:1] + nrm[:, 0:1] * offs[None, :]
    py = base[:, 1:2] + nrm[:, 1:2] * offs[None, :]
    z = dtm.sample(px, py)

    cost, slope = _window_costs(z, offs)
    covered = covered_along(stage.area, base, nrm, STEP)
    seen = np.zeros(len(base), dtype=bool)
    intensity = load_tiles(stage.area, "pointcloud")
    if intensity is not None:
        bonus = _intensity_bonus(intensity.sample(px, py))
        bonus[covered] = 0.0
        cost -= K_INT * bonus
        seen = bonus.max(axis=1) >= 0.5  # a clear strip somewhere across
    if covered.any():
        far = np.abs(offs) > COVERED_HALF + 1e-9
        covered &= np.isfinite(cost[:, ~far]).any(axis=1)  # keep a choice in every cross-section
        cost[np.ix_(covered, far)] = np.inf
        cost[covered] += COVERED_PRIOR * (offs / COVERED_HALF) ** 2
    path = _viterbi(cost, offs)
    off = offs[path]  # how far the LiDAR suggestion is from the line
    j0 = int(np.abs(offs).argmin())
    low = slope[:, j0] > LOW_CONF_SLOPE  # no clear road bed under the line itself
    if intensity is not None:
        seen = bonus[:, j0] >= 0.5  # the point cloud shows a road strip under the line itself
    suggestion = _smooth(base + nrm * off[:, None], OUT_SIGMA / STEP)
    return {"off": off, "low": low, "covered": covered, "seen": seen, "suggestion": suggestion}


def _edges(stage: Stage, dtm, xy: np.ndarray, covered: np.ndarray) -> dict:
    """The road's edges, both measured from the line (the line is not moved): each side as the DTM shows it, the
    imagery's edge where it is seen (not under trees, on a bridge or in a shadow), kept consistent along the road."""
    s0 = arc_length(xy)
    _, pre_structures = _bridge_profile(s0, dtm.sample(xy[:, 0], xy[:, 1]))
    left_m, right_m = _road_edges(dtm, xy, pre_structures, s0)  # each side as the DTM shows it
    img_l = img_r = np.zeros(len(xy), dtype=bool)
    # the imagery's edges unless the stage turns them off ([route] edges_from_imagery): its quality differs by region
    seen_img = image_edges(stage.area, xy, left_normals(xy)) if stage.config.route.edges_from_imagery else None
    if seen_img is not None:
        hidden = covered.copy()  # under trees the image shows the trees
        for b in pre_structures:  # on a bridge it shows the deck and what is under it: the DTM's edge is kept
            hidden |= (s0 >= b["from_m"]) & (s0 <= b["to_m"])
        shadows = (seen_img.left_shadow.mean() + seen_img.right_shadow.mean()) / 2
        print(f"  {shadows:.0%} of the image's edges are a shadow's: the terrain's kept there")
        left_m, img_l = _with_image(left_m, seen_img.left, seen_img.left_contrast, hidden | seen_img.left_shadow)
        right_m, img_r = _with_image(right_m, seen_img.right, seen_img.right_contrast, hidden | seen_img.right_shadow)
    left_m, right_m = _consistent(left_m, right_m, s0)
    src_l, src_r = img_l.astype(int), img_r.astype(int)  # where each edge comes from: 0 DTM, 1 imagery
    return {"left_m": left_m, "right_m": right_m, "src_l": src_l, "src_r": src_r,
            "from_image": ((src_l == 1).mean() + (src_r == 1).mean()) / 2}  # fmt: skip


def _profile(dtm, xy: np.ndarray) -> dict:
    """Reference profile for gates and structures, plus a correction only where a bridge/culvert hides the DTM.

    The smoothed centreline remains useful for route-level calculations, but it must not be copied onto every road
    vertex: doing so turns the physical road into a planar deck. The mesh gets its short-scale relief from the DTM or
    the classified LiDAR ground returns. Only detected structure spans receive a correction to bridge a bare-earth dip.
    """
    zc = dtm.sample(xy[:, 0], xy[:, 1])
    if np.isnan(zc).any():
        raise RuntimeError("centreline leaves the DTM coverage; enlarge the stage margin")
    seg = np.hypot(*np.diff(xy, axis=0).T)
    s_along = np.r_[0, np.cumsum(seg)]
    z_dtm = zc.copy()
    z_bridged, structures = _bridge_profile(s_along, z_dtm)
    zc = _smooth(z_bridged, ROAD_Z_SIGMA / STEP)
    structure_mask = np.zeros(len(s_along), dtype=bool)
    for structure in structures:
        structure_mask |= (s_along >= structure["from_m"]) & (s_along <= structure["to_m"])
    bridge_correction = np.where(structure_mask, zc - z_dtm, 0.0)
    crossfall = _crossfall(dtm, xy, structures, s_along)
    for st in structures:
        print(f"  structure {st['from_m']:.0f}-{st['to_m']:.0f} m: bridged {st['depth_m']:.1f} m dip")
    return {
        "z_dtm": z_dtm,
        "zc": zc,
        "bridge_correction": bridge_correction,
        "structures": structures,
        "crossfall": crossfall,
        "seg": seg,
    }


def extract_centreline(stage: Stage) -> Path:
    area = stage.area
    guide_path = manifest.layer_path(area, "route")
    dtm_path = manifest.layer_path(area, "terrain")
    if guide_path is None or dtm_path is None:
        raise FileNotFoundError(f"needs terrain + route; run: build {stage.name}")
    line = read_line(guide_path)
    dtm = load_terrain(area)  # base DTM + fine corridor tiles when fetched

    xy = _resample(line[:, :2], STEP)
    # The line is the road. The LiDAR search is kept as a suggestion only (a second feature in the file, shown in the
    # app), never applied by itself.
    lidar = _lidar_suggestion(stage, dtm, xy, left_normals(xy))
    off, low, covered, seen, suggestion = (lidar[k] for k in ("off", "low", "covered", "seen", "suggestion"))
    e = _edges(stage, dtm, xy, covered)
    left_m, right_m, src_l, src_r, from_image = e["left_m"], e["right_m"], e["src_l"], e["src_r"], e["from_image"]
    half_width = (left_m + right_m) / 2
    print(
        f"  road width median {np.median(half_width) * 2:.1f} m (p5 {np.percentile(half_width, 5) * 2:.1f}, "
        f"p95 {np.percentile(half_width, 95) * 2:.1f}), {from_image:.0%} of its edges from the imagery; "
        f"the LiDAR suggestion is {np.abs(off).mean():.2f} m from the line on average"
    )
    pr = _profile(dtm, xy)
    zc, structures, crossfall, seg = pr["zc"], pr["structures"], pr["crossfall"], pr["seg"]
    bridge_correction = pr["bridge_correction"]
    length = float(seg.sum())
    length_3d = float(np.sqrt(seg**2 + np.diff(zc) ** 2).sum())
    stats = {
        "length_m": round(length, 1),
        "length_3d_m": round(length_3d, 1),
        "samples": len(xy),
        "offset_mean_abs_m": round(float(np.abs(off).mean()), 2),
        "offset_p95_abs_m": round(float(np.percentile(np.abs(off), 95)), 2),
        "low_confidence_pct": round(float(low.mean() * 100), 1),
        "under_trees_pct": round(float(covered.mean() * 100), 1),
        "road_seen_pct": round(float(seen.mean() * 100), 1),
        "elevation_m": [round(float(zc.min()), 1), round(float(zc.max()), 1)],
        "start_elevation_m": round(float(zc[0]), 1),
        "finish_elevation_m": round(float(zc[-1]), 1),
        "structures": structures,  # bridged spans (bare-earth DTM dips under bridges/culverts)
        "edges_from_image_pct": round(float(from_image * 100), 1),
        "width_m": {
            "median": round(float(np.median(half_width) * 2), 2),
            "p5": round(float(np.percentile(half_width, 5) * 2), 2),
            "p95": round(float(np.percentile(half_width, 95) * 2), 2),
        },
    }
    print(
        f"  {length / 1000:.3f} km ({length_3d / 1000:.3f} km 3D), "
        f"LiDAR suggestion from the line mean {stats['offset_mean_abs_m']} m / p95 {stats['offset_p95_abs_m']} m, "
        f"low confidence {stats['low_confidence_pct']}%"
    )
    print(f"  elevation {zc[0]:.0f} m -> {zc[-1]:.0f} m (range {zc.min():.0f}..{zc.max():.0f} m)")
    print(
        f"  crossfall |median| {np.median(np.abs(crossfall)) * 100:.1f}%, p95 {np.percentile(np.abs(crossfall), 95) * 100:.1f}%"
    )

    out = area.kind_dir("centreline") / "centreline.geojson"
    coords = np.column_stack([xy, zc]).round(3)
    fc = {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": area.crs}},
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "role": "lidar_centreline",
                    **stats,
                    # per-vertex diagnostics, same order as the coordinates
                    "offset_m": off.round(2).tolist(),  # where the LiDAR suggestion is, left of the line
                    "z_correction_m": bridge_correction.round(
                        3
                    ).tolist(),  # bridge/culvert fill only; zero on ordinary road
                    # road surface rise per metre towards the LEFT of the driving direction:
                    # z(offset_left) = z_centre + crossfall * offset_left
                    "crossfall": crossfall.round(4).tolist(),
                    "low_confidence": low.astype(int).tolist(),
                    "under_trees": covered.astype(int).tolist(),  # canopy over the road: search kept near the line
                    "road_seen": seen.astype(int).tolist(),  # the point cloud shows a road strip under the line
                    "half_width_m": half_width.round(2).tolist(),  # mean of the two sides (older readers)
                    # the road's edges: m from the line to its left and to its right edge (driving direction)
                    "left_m": left_m.round(2).tolist(),
                    "right_m": right_m.round(2).tolist(),
                    # where each edge comes from: 0 the DTM, 1 the imagery (those drawn by hand: stage_edges)
                    "left_source": src_l.tolist(),
                    "right_source": src_r.tolist(),
                },
                "geometry": {"type": "LineString", "coordinates": coords.tolist()},
            },
            {
                "type": "Feature",
                "properties": {"role": "lidar_suggestion"},  # the road bed the terrain search finds: advice only
                "geometry": {"type": "LineString", "coordinates": suggestion.round(3).tolist()},
            },
        ],
    }
    out.write_text(json.dumps(fc), encoding="utf-8")
    manifest.record_derived(area, "centreline", out, inputs=["terrain", "route"], osm_derived=False, stats=stats)
    return out


def centreline_inputs(stage) -> dict | None:
    """The built centre line the roadside goes along (the IR export's): cl (E, N, deck height), hw (left, right):
    m to each side's edge as the export takes them (measured, or drawn by hand), crossfall, metres along it and its
    structures (bridges). None before the stage's centre line is built."""
    path = manifest.layer_path(stage.area, "centreline")
    if path is None or not path.exists():
        return None
    feat = read_feature(path)
    props = feat["properties"]
    cl = np.array(feat["geometry"]["coordinates"], dtype=float)
    n = len(cl)
    return {
        "cl": cl,
        "hw": stage_edges(stage, feat),
        "cf": np.array(props.get("crossfall", np.zeros(n)), dtype=float),
        "s": arc_length(cl),
        "structures": props.get("structures", []),
    }
