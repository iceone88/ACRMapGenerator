"""IGN / CNIG elevation of Spain, 5 m: the terrain model MDT05 (the mainland, the Balearics, the Canaries).

Its WCS gives a window of the model, so only the area needed is downloaded; for a stage in another CRS it is warped
(core/warp.py). As ArcGrid: its GeoTIFF has whole metres only, and so has its 25 m model, so a coarse grid (the vista) is
taken from the 5 m one too. The server's cells have their edges at multiples of 5 m. The model itself lies a little east
of finer data: 0.5 to 0.6 m against the ICGC's at three places in Catalonia, 1.6 m against the LiDAR of two tiles north
of Valencia (2026-12-26). It differs from place to place, so it is not corrected here. The heights differ by 0.2 to 0.4 m
(median), more on steep ground. In Catalonia the ICGC's own model comes first (icgc_met.py).

The sea and the ground outside Spain come as 0.

Licence: CC BY 4.0. https://pnoa.ign.es/web/portal/pnoa-lidar/modelo-digital-del-terreno
"""

from __future__ import annotations

import math
import tempfile
import time
from pathlib import Path

import numpy as np
import rasterio
import requests
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from ...core import warp
from ...core.area import Area
from ...core.registry import USER_AGENT, SourceInfo

SERVICE = "https://servicios.idee.es/wcs-inspire/mdt"
MAINLAND = ("Elevacion25830_5", "EPSG:25830")  # with the Balearics: all of it in UTM 30
CANARIES = ("Elevacion4083_5", "EPSG:4083")
CANARIES_EAST = -12.0  # degrees: they are west of it, the mainland east
NATIVE = 5.0  # m
WINDOW = 1000  # cells a side asked for at once: 8 MB, about 4 s
TRIES = 3


def get(params: dict) -> bytes:
    """The answer's body, asked again where the server fails."""
    err = ""
    for n in range(TRIES):
        if n:
            time.sleep(2 * n)
        try:
            r = requests.get(SERVICE, params=params, headers={"User-Agent": USER_AGENT}, timeout=(10, 120))
        except (requests.ConnectionError, requests.Timeout) as e:
            err = f"{type(e).__name__}: {e}"
            continue
        if r.status_code < 500:
            r.raise_for_status()
            return r.content
        err = f"HTTP {r.status_code}"
    raise RuntimeError(f"servicios.idee.es failed after {TRIES} tries ({err})")


def _window(model: tuple[str, str], x0: float, y1: float, w: int, h: int, cell: float) -> np.ndarray:
    """w x h cells of a model from the corner (x0 west, y1 north), NODATA where it has none."""
    coverage, crs = model
    body = get(
        {
            "service": "WCS", "version": "1.0.0", "request": "GetCoverage", "coverage": coverage, "crs": crs,
            "bbox": f"{x0:.0f},{y1 - h * cell:.0f},{x0 + w * cell:.0f},{y1:.0f}", "width": w, "height": h,
            "format": "ArcGrid",
        }
    )  # fmt: skip
    try:
        with MemoryFile(body, ext=".asc") as mem, mem.open() as src:
            a = src.read(1).astype(np.float32)
    except rasterio.errors.RasterioIOError as e:
        raise RuntimeError(f"servicios.idee.es sent no grid for {coverage}: {body[:200]!r}") from e
    if a.shape != (h, w):
        raise RuntimeError(f"servicios.idee.es sent {a.shape[1]} x {a.shape[0]} cells of {coverage}, not {w} x {h}")
    a[~np.isfinite(a) | (a == 0) | (a < -100)] = warp.NODATA
    return a


def model_at(bbox: tuple[float, float, float, float], crs: str) -> tuple[str, str]:
    """The model that has the ground at a bbox in `crs`: (coverage, its CRS)."""
    lon, _ = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(
        (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    )
    return CANARIES if lon < CANARIES_EAST else MAINLAND


class SpainMdt:
    info = SourceInfo(
        id="es_ign_mdt05",
        kind="terrain",
        title="IGN MDT05 (Spain, 5 m)",
        res=NATIVE,
        coverage="Spain",
        licence="CC BY 4.0",
        attribution="Obra derivada de MDT05 CC-BY 4.0 scne.es",
        url="https://pnoa.ign.es/web/portal/pnoa-lidar/modelo-digital-del-terreno",
        country="ES",
        envelope=(-18.3, 27.5, 4.5, 43.9),
    )

    def covers(self, area: Area) -> bool:
        return self.info.covers(area)

    def fetch(self, area: Area, out_dir: Path) -> Path:
        out = out_dir / f"{self.info.id}.tif"
        return self.fetch_bbox(area.projected_bbox(), area.resolution, out, area.crs, quiet=False)

    def fetch_bbox(
        self, bbox: tuple[float, float, float, float], res: float, out: Path, crs: str, quiet: bool = True
    ) -> Path:
        """Asked for at the model's own cell, or for a coarser grid (the vista) at the most of its cells that fit in one,
        on whole cells around the bbox, then put on the stage's grid."""
        if not quiet:
            print(f"IGN MDT05 at {res} m in {crs}")
        model = model_at(bbox, crs)
        cell = NATIVE * max(1, math.floor(res / NATIVE))
        x0, y0, x1, y1 = bbox
        if crs != model[1]:
            x0, y0, x1, y1 = Transformer.from_crs(crs, model[1], always_xy=True).transform_bounds(*bbox)
        i0, j0 = math.floor(x0 / cell) - 2, math.floor(y0 / cell) - 2
        i1, j1 = math.ceil(x1 / cell) + 2, math.ceil(y1 / cell) + 2
        a = np.full((j1 - j0, i1 - i0), warp.NODATA, np.float32)
        for r in range(0, a.shape[0], WINDOW):
            for c in range(0, a.shape[1], WINDOW):
                h, w = min(WINDOW, a.shape[0] - r), min(WINDOW, a.shape[1] - c)
                a[r : r + h, c : c + w] = _window(model, (i0 + c) * cell, (j1 - r) * cell, w, h, cell)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            src = Path(tmp) / "src.tif"
            with rasterio.open(
                src, "w", driver="GTiff", width=a.shape[1], height=a.shape[0], count=1, dtype="float32", crs=model[1],
                transform=from_origin(i0 * cell, j1 * cell, cell, cell), nodata=warp.NODATA,
            ) as dst:  # fmt: skip
                dst.write(a, 1)
            return warp.write_grid([src], bbox, res, crs, out)


# registered by spain_mdt50.py, after its own: this one is for where no 50 cm sheet is in the folder
