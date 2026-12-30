"""PNOA-LiDAR, 3rd coverage: the classified point cloud of Spain (IGN/CNIG), LAZ per 1 x 1 km tile (40-90 MB).

The CNIG's site gives files only to a person, who puts them in the folder of sources/cnig.py: the provider covers a stage
once a tile there is in it.

A tile's name holds the year, the region, its north-west corner in km, the UTM zone and the state of its processing, e.g.
PNOA_2023_VAL_738-4461_H30_NPC02.laz (the site lists it with hyphens only): 738-739 km east, 4460-4461 km north. Near a
zone's edge the same ground is in both zones' tiles: those of the stage's own are used. A third of the points can be of
class 12 (overlap of the flights), with no other class: left out of what the build reads as ground, trees or buildings.

Licence: CC BY 4.0. https://pnoa.ign.es/web/portal/pnoa-lidar/tercera-cobertura
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ...core import borders, laz
from ...core.area import Area
from ...core.copc import Points
from ...core.registry import SourceInfo, register
from ..cnig import files

TILE = 1000.0  # m
CRS = {
    28: "EPSG:4083",
    29: "EPSG:25829",
    30: "EPSG:25830",
    31: "EPSG:25831",
}  # by UTM zone; 28: the Canaries (REGCAN95)
NAME = re.compile(r"PNOA[-_](\d{4})[-_]([A-Z]+)[-_](\d{3})[-_](\d{4})[-_]H(\d\d)[-_]NPC(\d\d)\.la[sz]", re.IGNORECASE)


@dataclass(frozen=True)
class Tile:
    """What a tile's name says."""

    year: int
    region: str
    km_e: int  # of its west side
    km_n: int  # of its north side
    zone: int
    npc: int  # 1: classified by machine, 2 and up: gone over again

    @property
    def square(self) -> tuple[int, int, int]:
        return self.zone, self.km_e, self.km_n

    @property
    def box(self) -> tuple[float, float, float, float]:
        return self.km_e * TILE, (self.km_n - 1) * TILE, (self.km_e + 1) * TILE, self.km_n * TILE

    @property
    def file(self) -> str:
        return f"PNOA_{self.year}_{self.region}_{self.km_e}-{self.km_n}_H{self.zone}_NPC{self.npc:02d}.laz"


def parse(name: str) -> Tile | None:
    """The tile of a file name, as the site lists it or as the file is called; None for another file."""
    m = NAME.fullmatch(name)
    return Tile(int(m[1]), m[2].upper(), *(int(m[i]) for i in (3, 4, 5, 6))) if m else None


def squares(pts: np.ndarray, band: float, zone: int) -> set[tuple[int, int, int]]:
    """The tiles (Tile.square) within `band` m of any of the points (n x 2, in the zone's CRS)."""
    out = set()
    near = math.ceil(band / TILE)
    for i, j in {(int(x // TILE), int(y // TILE)) for x, y in pts[:, :2]}:
        for a in range(i - near, i + near + 1):
            for b in range(j - near, j + near + 1):
                box = (a * TILE, b * TILE, (a + 1) * TILE, (b + 1) * TILE)
                if (zone, a, b + 1) not in out and _near(box, pts, band):
                    out.add((zone, a, b + 1))
    return out


def _near(box: tuple[float, float, float, float], pts: np.ndarray, band: float) -> bool:
    dx = np.maximum(np.maximum(box[0] - pts[:, 0], pts[:, 0] - box[2]), 0)
    dy = np.maximum(np.maximum(box[1] - pts[:, 1], pts[:, 1] - box[3]), 0)
    return bool((np.hypot(dx, dy) <= band).any())


def have(there: Path | None) -> dict[tuple[int, int, int], Path]:
    """A project's tiles (there: a path in it) by square: of several of one, the best gone over, then the newest."""
    best: dict[tuple[int, int, int], tuple[tuple[int, int], Path]] = {}
    for f in files(there):
        if t := parse(f.name):
            rank = (t.npc, t.year)
            if t.square not in best or rank > best[t.square][0]:
                best[t.square] = (rank, f)
    return {k: f for k, (_, f) in best.items()}


# --- the provider ---


class SpainPnoa:
    """The tiles of one UTM zone: one provider each, as a square's kilometres alone do not tell its zone."""

    def __init__(self, zone: int) -> None:
        self.zone = zone
        self.info = SourceInfo(
            id=f"es_pnoa_laz_h{zone}",
            kind="pointcloud",
            title=f"PNOA-LiDAR 3rd coverage (Spain, IGN/CNIG, LAZ per 1 km tile, UTM {zone})",
            coverage="Spain, where its tiles are in the project's _cache/lidar/",
            licence="CC BY 4.0",
            attribution="Obra derivada de LiDAR-PNOA-cob3 2022-2025 CC-BY 4.0 scne.es",
            url="https://pnoa.ign.es/web/portal/pnoa-lidar/tercera-cobertura",
            country="ES",
            by_hand=True,
            envelope=borders.bounds("ES"),
            crs=CRS[zone],
            density=5.0,  # as stated; without the overlap points 5.5 to 6.7 on four tiles north of Valencia
            min_density=4.0,  # the scenery's default holds: the thinnest of those tiles has 5.5
            classes=(2, 3, 4, 5, 6),
        )

    def covers(self, area: Area) -> bool:
        return self.info.covers(area) and bool(self._over(area.projected_bbox(), area.root))

    def state(self, area: Area) -> list[str]:
        """The files a stage there is built from: one added makes its steps out of date (pipeline)."""
        return [f.name for f in self._over(area.projected_bbox(), area.root)]

    def whole_files(self, area: Area) -> list[Path]:
        """The user's files over the stage (process/tree_cover.py)."""
        return self._over(area.projected_bbox(), area.root)

    def _over(self, bbox: tuple[float, float, float, float], there: Path | None) -> list[Path]:
        out = []
        for (zone, e, n), f in sorted(have(there).items()):
            x0, y0 = e * TILE, (n - 1) * TILE
            if zone == self.zone and x0 < bbox[2] and bbox[0] < x0 + TILE and y0 < bbox[3] and bbox[1] < y0 + TILE:
                out.append(f)
        return out

    def fetch(self, area: Area, out_dir: Path) -> Path:
        raise NotImplementedError("the point cloud is read along the road only: process/pointcloud.py")

    def tiles(self, bbox: tuple[float, float, float, float], cache: Path) -> list[dict]:
        """The project's files over a bbox (cache: its _cache/lidar/)."""
        return [{"name": f.name, "url": str(f)} for f in self._over(bbox, cache)]

    def read_near(self, tile_url: str, pts: np.ndarray, band: float, cache: Path) -> tuple[Points, dict]:
        f = Path(tile_url)
        cost = {"chunks": 1, "requests": 0, "bytes": 0, "cached": 1}
        if not _near(parse(f.name).box, pts, band):
            return Points.concat([]), {**cost, "chunks": 0, "cached": 0}
        return laz.near_kept(f, pts, band, cache / "near"), cost  # the points near the line kept for the next build


for _zone in CRS:
    register(SpainPnoa(_zone))
