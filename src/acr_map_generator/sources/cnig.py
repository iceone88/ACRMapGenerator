"""The CNIG's download centre (Spain): the finest data of the country, given to a person only (#63, discussion #547).
The app downloads nothing there. It says which files a stage needs and opens the site's search at them; the user
downloads them on the site and puts them in folder(), where the providers read them:
- the 50 cm terrain (terrain/spain_mdt50.py), which a stage must have all along its road (lacks): a road cannot be made
  from the 5 m model, wider than the road in a cell;
- the classified point cloud (pointcloud/spain_pnoa.py).
Both are of the 3rd LiDAR coverage (2022-2025)."""

from __future__ import annotations

import itertools
import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import quote, urlencode

import numpy as np
from pyproj import Transformer

from ..core import registry
from ..core.area import Area
from ..core.crs import stage_crs

SITE = "https://centrodedescargas.cnig.es/CentroDescargas/"
POINTS, TERRAIN = "LIDA3", "MDT01"  # the site's codes of "LiDAR - 3ª Cobertura" and "MDT50 cm - 3ª cobertura"
CACHE_DIR, BUILD_DIR = "_cache", "build"  # as core/stage.py names them
FOLDERS = {TERRAIN: "terrain", POINTS: "lidar"}  # in a project's _cache/, by what the files are
STEP = 25.0  # m between the points of the road looked at
SHEET = (2.5 / 60, 1.25 / 60)  # degrees (ETRS89): a 1:5000 sheet, 8 x 8 to one of the 1:50 000 map
CORNER = (-(3 + 51 / 60 + 15 / 3600), 40.0)  # one corner of them, as a real file has it (0592 8-4)
REACH = 50.0  # m a sheet's file goes on past the sheet at least (57 m in that one)
MOST = 8  # places to a link: Windows opens links of about 2000 characters at most


def folder(project: Path, kind: str) -> Path:
    """Where a project's files of a kind go, TERRAIN or POINTS: with what the app downloads itself elsewhere."""
    return project / CACHE_DIR / FOLDERS[kind]


def project_of(path: Path | None) -> Path | None:
    """The project a path is in: a stage's build folder or a file in it, or one in the project's _cache/. None:
    elsewhere (a view, the app cache)."""
    for p in (path, *path.parents) if path else ():
        if p.name == CACHE_DIR:
            return p.parent
        if p.name == BUILD_DIR:
            return p.parent.parent
    return None


def files(path: Path | None) -> list[Path]:
    """The files in both folders of the project a path is in, by name: one put in the other's folder is found too."""
    project = project_of(path)
    dirs = [folder(project, k) for k in FOLDERS] if project else []
    return sorted(
        (f for d in dirs if d.is_dir() for f in d.iterdir() if f.is_file() and _whole(f)), key=lambda f: f.name
    )


def _whole(f: Path) -> bool:
    """Not one still being copied there: Windows keeps it locked, at its full size, until it is done."""
    try:
        with f.open("rb"):
            return True
    except OSError:
        return False


def needs(line: list[tuple[float, float]], around: float, far: float, there: Path) -> dict | None:
    """What a stage's line (lon, lat) needs from the site: None where the app has the country's finest data by itself
    (outside Spain, Catalonia). Else {"terrain", "points"}, each {"share": of the road that has its files in the folder
    (0-1), "files": (there, needed), None where the sheets are not known (the Canaries), "places": [(lon, lat)] to search
    the missing ones at}, and for the points "missing": [{"name", "road":
    share of the road on that tile}], the one with the most of it first, as their places. around: m of terrain either side of the road; far: m of points; there: a path
    in the project (project_of)."""
    from .pointcloud import spain_pnoa
    from .terrain import spain_mdt, spain_mdt50

    if len(line) < 2:
        return None
    ll = np.asarray(line, float)[:, :2]
    crs = stage_crs(*ll[0], "ES")
    lo, hi = ll.min(axis=0), ll.max(axis=0)
    area = Area("needs", "", *lo, *hi, crs, 1.0)
    ours = {spain_mdt.SpainMdt.info.id, spain_mdt50.SpainMdt50.info.id}
    try:
        if registry.select("terrain", area).info.id not in ours:
            return None
    except LookupError:
        return None
    xy = np.column_stack(Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(ll[:, 0], ll[:, 1]))
    back = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
    at = np.arange(0, s[-1] + STEP, STEP).clip(max=s[-1])
    pts = np.column_stack([np.interp(at, s, xy[:, k]) for k in (0, 1)])

    # terrain: each point of the road and the corners of the square around it on a sheet
    boxes = [b for _, b in spain_mdt50.boxes((*(pts.min(axis=0) - around), *(pts.max(axis=0) + around)), crs, there)]
    corners = np.array([(0, 0), *itertools.product((-around, around), repeat=2)])
    square = pts[:, None] + corners  # points x 5 x 2
    on = np.zeros(square.shape[:2], bool)
    for b in boxes:
        on |= (square >= b[:2]).all(axis=2) & (square <= b[2:]).all(axis=2)
    out = {"terrain": {"share": float(on.all(axis=1).mean()), **_sheets(square, on, back)}}

    zone = int(crs[-2:])  # stage_crs: EPSG:258xx, the Canaries' too
    want, have = spain_pnoa.squares(pts, far, zone), spain_pnoa.have(there)
    road = Counter((zone, int(x // 1000), int(y // 1000) + 1) for x, y in pts)
    missing = sorted(want - have.keys(), key=lambda k: (-road[k], k))
    out["points"] = {
        "share": (len(want) - len(missing)) / len(want),  # 1 of 5 is 0.2: 1 - 4/5 is a hair less, shown as 19%
        "files": (len(want) - len(missing), len(want)),
        "places": _lonlat([((e + 0.5) * 1000, (n - 0.5) * 1000) for _, e, n in missing], back),
        "missing": [{"name": f"{e}-{n}-H{z}", "road": road[z, e, n] / len(pts)} for z, e, n in missing],
    }
    return out


def _sheets(square: np.ndarray, on: np.ndarray, back: Transformer) -> dict:
    """The terrain's "files" and "places" (needs). square: points of the road x (itself, the corners around it) x 2,
    on: which of them are on a file there."""
    if back.transform(*square[0, 0])[1] < 30:  # the Canaries: another grid. One place to 2 x 2 km
        asked = {(int(x // 2000), int(y // 2000)): (x, y) for x, y in square[~on]}
        return {"files": None, "places": _lonlat(asked.values(), back)}
    lon, lat = back.transform(square[..., 0], square[..., 1])
    at = (np.stack([lon, lat], axis=-1) - CORNER) / SHEET  # in sheets
    own = np.floor(at)
    reach = REACH / (111_320 * np.array([np.cos(np.radians(lat.mean())), 1])) / SHEET
    road = own[:, :1]  # the sheet the road is on has the ground beside it too, as far as its file goes on
    near = ((at >= road - reach) & (at <= road + 1 + reach)).all(axis=2, keepdims=True)
    sheet = np.where(near, road, own)
    want = {tuple(s) for s in sheet.reshape(-1, 2)}
    missing = sorted({tuple(s) for s in sheet[~on]})
    # searched at their middles: near an edge the site lists the neighbour too
    places = [(CORNER[0] + (i + 0.5) * SHEET[0], CORNER[1] + (j + 0.5) * SHEET[1]) for i, j in missing]
    return {"files": (len(want) - len(missing), len(want)), "places": places}


def lacks(line: list[tuple[float, float]], around: float, sources: dict[str, str], there: Path) -> float | None:
    """The share (0-1) of a stage's road without the 50 cm terrain it must have, or None: all of it is there, the app has
    the country's finest by itself, or the stage file names its own terrain ([terrain] sources)."""
    if sources.get("terrain") or (need := needs(line, around, around, there)) is None:
        return None
    share = need["terrain"]["share"]
    return 1 - share if share < 1 else None


def _lonlat(xy: Iterable[tuple[float, float]], back: Transformer) -> list[tuple[float, float]]:
    return [back.transform(x, y) for x, y in xy]


def links(series: str, places: Iterable[tuple[float, float]]) -> list[str]:
    """Links that open the site's search of a product at these places (lon, lat), MOST to a link."""
    places = list(places)
    return [_link(series, places[i : i + MOST]) for i in range(0, len(places), MOST)]


def _link(series: str, places: list[tuple[float, float]]) -> str:
    feats = []
    for lon, lat in places:
        d = 1e-4  # about 10 m: a small triangle, so that the neighbours are not listed
        ring = [[lon - d, lat - d], [lon + d, lat - d], [lon, lat + d], [lon - d, lat - d]]
        ring = [[round(x, 4), round(y, 4)] for x, y in ring]
        feats.append({"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [ring]}})
    fields = {
        "coordenadas": json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")),
        "codSerie": series,
        "unProducto": "true",
    }
    return f"{SITE}resultados-busqueda-shape?{urlencode(fields, quote_via=quote, safe=',:')}"
