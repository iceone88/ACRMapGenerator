"""CNIG elevation of Spain, 50 cm: the terrain model MDT50cm of the 3rd LiDAR coverage (2022-2025), GeoTIFF per 1:5000 sheet.

The CNIG's site gives its files only to a person, who puts them in the folder of sources/cnig.py: the provider covers a stage
once a sheet there is in it, known by its cells and place, not by its name. Ground no sheet has is taken from the 5 m model (spain_mdt.py), and so is a coarse grid (the vista).

Licence: CC BY 4.0. https://pnoa.ign.es/pnoa-lidar/productos-a-descarga
"""

from __future__ import annotations

import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform_bounds

from ...core import warp
from ...core.area import Area
from ...core.registry import SourceInfo, register
from ..cnig import files
from .spain_mdt import SpainMdt

CELL = 0.75  # m: a file of coarser cells is another model (2, 5, 25 m)
COARSE = SpainMdt.info.res  # m: from here on the 5 m model is as good


@lru_cache(maxsize=4096)
def _extent(path: str, size: int, changed: int) -> tuple[str, tuple[float, float, float, float]] | None:
    try:
        with rasterio.open(path) as src:
            sheet = src.crs and src.crs.is_projected and src.count == 1 and src.res[0] <= CELL
            return (src.crs.to_string(), tuple(src.bounds)) if sheet else None
    except rasterio.errors.RasterioIOError:
        return None  # not whole, or something else


def boxes(
    bbox: tuple[float, float, float, float], crs: str, there: Path | None
) -> list[tuple[Path, tuple[float, float, float, float]]]:
    """The sheets of a project (there: a path in it) that touch a bbox in `crs`, each with its own bbox there."""
    out = []
    for f in files(there):
        if f.suffix.lower() not in (".tif", ".tiff"):
            continue
        st = f.stat()
        if (got := _extent(str(f), st.st_size, st.st_mtime_ns)) is None:
            continue
        b = got[1] if got[0] == crs else transform_bounds(got[0], crs, *got[1])
        if b[0] < bbox[2] and bbox[0] < b[2] and b[1] < bbox[3] and bbox[1] < b[3]:
            out.append((f, b))
    return out


def sheets(bbox: tuple[float, float, float, float], crs: str, there: Path | None) -> list[Path]:
    return [f for f, _ in boxes(bbox, crs, there)]


class SpainMdt50:
    info = SourceInfo(
        id="es_cnig_mdt50",
        kind="terrain",
        title="CNIG MDT50cm (Spain, 50 cm, 2022-2025)",
        res=0.5,
        coverage="Spain, where its sheets are in the project's _cache/terrain/",
        licence="CC BY 4.0",
        attribution="Obra derivada de MDT50cm-cob3 2022-2025 y MDT05 CC-BY 4.0 scne.es",
        url="https://pnoa.ign.es/pnoa-lidar/productos-a-descarga",
        country="ES",
        by_hand=True,
        envelope=SpainMdt.info.envelope,
    )
    coarse = SpainMdt()

    def covers(self, area: Area) -> bool:
        return self.info.covers(area) and bool(self.state(area))

    def state(self, area: Area) -> list[str]:
        """The sheets a stage there is built from: one added makes its steps out of date (pipeline)."""
        return [f.name for f in sheets(area.projected_bbox(), area.crs, area.root)]

    def fetch(self, area: Area, out_dir: Path) -> Path:
        out = out_dir / f"{self.info.id}.tif"
        return self.fetch_bbox(area.projected_bbox(), area.resolution, out, area.crs, quiet=False)

    def fetch_bbox(
        self, bbox: tuple[float, float, float, float], res: float, out: Path, crs: str, quiet: bool = True
    ) -> Path:
        found = [] if res >= COARSE else sheets(bbox, crs, out)
        if not quiet:
            print(f"CNIG MDT50cm at {res} m in {crs}: {len(found)} sheets")
        if found:
            try:
                warp.write_grid(found, bbox, res, crs, out)
            except RuntimeError:  # they touch the bbox with their empty corners only
                found = []
        if not found:
            return self.coarse.fetch_bbox(bbox, res, out, crs)
        with rasterio.open(out) as src:
            a = src.read(1)
        empty = a == warp.NODATA
        if not empty.any():
            return out
        if not quiet:
            print(f"  {empty.mean():.0%} of it is on no sheet: the 5 m model there")
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            try:
                fill = self.coarse.fetch_bbox(bbox, res, Path(tmp) / "fill.tif", crs)
            except RuntimeError as e:
                if str(e).startswith("no data"):  # the sea
                    return out
                raise
            with rasterio.open(fill) as src:
                a = np.where(empty, src.read(1), a)
        return warp._write(out, a, bbox, res, crs)


register(SpainMdt50())
register(SpainMdt50.coarse)  # after it: select() takes the first that covers a stage
