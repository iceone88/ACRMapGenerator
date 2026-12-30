"""Provider registry.

Data is organised by *kind* (terrain, roads, ...). Each kind has one or more interchangeable
*providers*, typically one per national/regional open-data service. A provider declares what it
covers and how to fetch it into the area's data directory. Automatic selection tries national providers (those with
an envelope) before worldwide ones (no envelope: the fallback anywhere), each in registration order, so list the best
(highest-resolution) providers first.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from . import borders, reach
from .area import Area
from .crs import utm_crs

if TYPE_CHECKING:
    import numpy as np

    from .copc import Points

KINDS = ("terrain", "roads", "imagery", "canopy", "pointcloud", "landcover", "landuse")

USER_AGENT = "acr-map-generator/0.1"


TILE_SCHEMES = ("xyz", "tms", "nrw", "wms")
HALF = 20037508.342789244  # EPSG:3857 half extent (m)


@dataclass(frozen=True)
class MapLayer:
    """A background the app's map can show where the provider serves (its SourceInfo.envelope and border): web map
    tiles in EPSG:3857, the usual web map grid."""

    name: str  # in the layers menu, e.g. "IGN aerial (France)"
    # tile URL template with {z}, {x}, {y}; for "wms", the service's URL (GetMap asked for a tile's bbox)
    url: str
    attribution: str  # shown at the map's corner while the layer is on
    max_native_zoom: int = 19  # the last level the server has; closer, the tiles are enlarged
    # the country's sharpest imagery: what B shows there, laid over Sentinel-2 in "Aerial / satellite", and where it
    # has a tile the app makes no Sentinel-2 tile (gui/satellite.py)
    sharpest: bool = False
    # how a tile is asked for: "xyz" (y from the top), "tms" (y from the bottom), "nrw" (z counted from 5, two
    # digits: z 5 is "00"), "wms" (a GetMap of the tile's bbox, `layer`)
    scheme: str = "xyz"
    layer: str = ""  # wms: the layer

    def tile_url(self, z: int, x: int, y: int) -> str:
        """The URL of web map tile z/x/y (y from the top)."""
        if self.scheme == "tms":
            return self.url.format(z=z, x=x, y=2**z - 1 - y)
        if self.scheme == "nrw":
            return self.url.format(z=f"{z - 5:02d}", x=x, y=y)
        if self.scheme == "wms":
            size = 2 * HALF / 2**z
            bbox = f"{-HALF + x * size},{HALF - (y + 1) * size},{-HALF + (x + 1) * size},{HALF - y * size}"
            return self.wms_url(bbox, 256, 256)
        return self.url.format(z=z, x=x, y=y)

    def wms_url(self, bbox: str, width: int, height: int) -> str:
        """A GetMap of an EPSG:3857 bbox ("minx,miny,maxx,maxy")."""
        sep = "&" if "?" in self.url else "?"
        return (
            f"{self.url}{sep}SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0&LAYERS={self.layer}&STYLES=&CRS=EPSG:3857"
            f"&BBOX={bbox}&WIDTH={width}&HEIGHT={height}&FORMAT=image/jpeg"
        )


@dataclass(frozen=True)
class SourceInfo:
    id: str  # stable identifier used in area files and on the CLI, e.g. "ign_lidarhd"
    kind: str  # one of KINDS
    title: str
    coverage: str  # human-readable coverage description
    licence: str
    attribution: str  # text that must accompany derived content
    url: str = ""
    # Where the provider serves data. Empty / None: anywhere (e.g. OSM). These also give a new stage's country
    # (country_at) and, where the country has no entry in crs.NATIONAL_CRS, its working CRS (native_crs).
    country: str = ""  # ISO 3166-1 alpha-2, e.g. "FR"
    envelope: tuple[float, float, float, float] | None = None  # WGS84 (west, south, east, north)
    # Its border (core/borders.py) where it is not the country's: an ISO 3166-2 state, e.g. "CA-QC". Inside the
    # envelope, a point or a stage is served only inside the border (the envelope is a quick first check).
    region: str = ""
    crs: str = ""  # the only working CRS the provider serves, e.g. "EPSG:2154"; empty: any
    # Point cloud: points per m² (all returns; e.g. 10 for IGN LiDAR HD). It sets the grid the point cloud is read
    # into (process/pointcloud.cell_size). 0: unknown, taken as dense.
    density: float = 0.0
    # Point cloud: the fewest points per m² the scenery step finds trees and buildings in, measured along the road
    # (process/scenery). 0: the scenery's default (MIN_DENSITY, set on IGN LiDAR HD). A provider stating a density
    # near that default gives its own, checked on its data (#172).
    min_density: float = 0.0
    # Point cloud: the ASPRS classes the provider's points carry, as its documentation states them (e.g. (2, 3, 4, 5,
    # 6) for ground, vegetation and buildings). The scenery step needs 3-5 for trees and 6 for buildings
    # (process/scenery.data_support); () = not stated: checked on the points at build.
    classes: tuple[int, ...] = ()
    # Imagery: metres per pixel of the source's images (e.g. 0.2 for IGN BD ORTHO, 10 for Sentinel-2): it is not
    # fetched finer than that (process/imagery.tiers_for). 0: unknown, fetched as fine as the build asks.
    # Terrain: the cell size of the provider's own model (0.5 for IGN LiDAR HD, 30 for Copernicus DEM): a finer grid
    # is that model interpolated, and the fine corridor says so (process/corridor.coarse_note). 0: unknown.
    res: float = 0.0
    # Imagery: the provider's own backgrounds for the app's map (gui/api.backgrounds), listed while the map is over
    # its envelope.
    map_layers: tuple[MapLayer, ...] = ()
    # The servers it needs, where they do not answer from everywhere: select() then takes it only where they do
    # (core/reach.py). (): not asked, a server that does not answer fails the Fetch.
    hosts: tuple[str, ...] = ()
    by_hand: bool = False  # Data the user downloads from the provider's site into the project's _cache/ folder.

    @property
    def border(self) -> str:
        """The key of its border in core/borders.py: the region, else the country ("" for a worldwide one)."""
        return self.region or self.country

    def contains(self, lon: float, lat: float) -> bool:
        if self.envelope is None:
            return True
        w, s, e, n = self.envelope
        return w <= lon <= e and s <= lat <= n and borders.contains(self.border, lon, lat)

    def covers(self, area: Area) -> bool:
        """Envelope, border and CRS check, the usual `covers()` of a national provider: the area inside the envelope,
        its centre inside the border (a stage is in one country; Natural Earth's borders are about 1 km off, so a
        stage on a border may need its provider named in its stage file's [sources])."""
        if self.crs and area.crs != self.crs:
            return False
        if self.envelope is None:
            return True
        w, s, e, n = self.envelope
        inside = w <= area.west and area.east <= e and s <= area.south and area.north <= n
        return inside and borders.contains(self.border, (area.west + area.east) / 2, (area.south + area.north) / 2)


class Provider(Protocol):
    info: SourceInfo

    def covers(self, area: Area) -> bool:
        """Cheap check (no network) whether this provider can serve the area."""
        ...

    def fetch(self, area: Area, out_dir: Path) -> Path:
        """Download into out_dir (<stage>/build/<kind>/) and return the written file."""
        ...


# What each kind's providers offer besides fetch(), as the steps call it. Coordinates are in the stage's working CRS
# (`crs`); a provider whose data is in another CRS reprojects (core/warp.py for grids), or declares its CRS in
# SourceInfo.crs so that covers() only takes stages in it.


class GridProvider(Provider, Protocol):
    """terrain (heights above sea level, m) and canopy (height above the ground, m): a float32 GeoTIFF on a grid."""

    def fetch_bbox(
        self, bbox: tuple[float, float, float, float], res: float, out: Path, crs: str, quiet: bool = True
    ) -> Path:
        """Write `out`: the grid over bbox (minx, miny, maxx, maxy; a multiple of res) at res m in `crs`, nodata where
        the source has none. Corridor, vista and canopy steps call it tile by tile.

        Optional, for a canopy provider whose server is slow for each request: fetch_bboxes(boxes, res, crs), the files of
        several boxes [(bbox, out)] at once (process/canopy.py)."""
        ...


class PointCloudProvider(Provider, Protocol):
    """pointcloud: classified points (ASPRS classes, 2 = ground) read near a line only (process/pointcloud.py)."""

    def tiles(self, bbox: tuple[float, float, float, float], cache: Path) -> list[dict]:
        """The files over bbox: [{"name", "url", ...}]. Requests may be cached under cache/."""
        ...

    def read_near(self, tile_url: str, pts: np.ndarray, band: float, cache: Path) -> tuple[Points, dict]:
        """A file's points within about `band` m of pts (n x 2, the line sampled every few metres), and what it cost
        ({"chunks", "requests", "bytes", "cached"}). COPC files: core/copc.Reader.read_near. Whole files (LAZ):
        core/laz.near_kept, which keeps the points near the line for the next build.

        Optional, for a provider that downloads whole files: download(tile_url, pts, band, cache) -> bool, the file
        into the cache when pts come within `band` m of it, without reading it (process/pointcloud.fetch_for_scenery).
        """
        ...


class ImageryProvider(Provider, Protocol):
    """imagery: colour pictures, north up (process/imagery.py; the map's background, gui/satellite.py)."""

    def fetch_jpeg(self, bbox: tuple[float, float, float, float], px: int, crs: str) -> bytes:
        """A JPEG of bbox in `crs`, px x px."""
        ...


class LandUseProvider(Provider, Protocol):
    """landuse: the outlines of fields, forest, yards, ... (process/landuse.py). `params`: what is asked for (layers,
    the year); changed, the squares kept are fetched again."""

    params: dict

    def features(self, bbox: tuple[float, float, float, float], crs: str) -> list[dict]:
        """What lies in or reaches into bbox, as the source has it: {"id" (its own, the same from one bbox to the next),
        "layer", "type" (the source's word for the sort of land), "geometry" (GeoJSON in `crs`: areas; a line is not
        drawn)}. Raises requests' exceptions, or a ValueError, where the server does not answer as it should."""
        ...

    def classify(self, feature: dict) -> str | None:
        """Its class (core/land_cover.CLASSES), land_cover.FIELD for arable land and VINEYARD for vines (what is seen
        there is told by the aerial photo), CLEAR for no class whatever it lies on, "" for not drawn, or None for
        a sort of land the provider does not know."""
        ...

    def level(self, feature: dict) -> int:
        """Where outlines overlap, the higher level lies on top; on one level, ground_classes.ORDER says (0 for all: a
        map whose areas do not overlap)."""
        ...

    def answers(self, bbox: tuple[float, float, float, float], crs: str, timeout: float = 30.0) -> bool:
        """Whether the server gives now what `features` needs of it there, asked small: every layer, one object each (a
        slow server's first answer can take a while)."""
        ...


_REGISTRY: dict[str, dict[str, Provider]] = {k: {} for k in KINDS}
_loaded = False
_load_lock = threading.Lock()  # the app calls from several threads: one loads, the others wait


def register(provider: Provider) -> Provider:
    kind = provider.info.kind
    if kind not in _REGISTRY:
        raise ValueError(f"unknown kind {kind!r}; add it to KINDS")
    _REGISTRY[kind][provider.info.id] = provider
    return provider


def _load() -> None:
    global _loaded
    if _loaded:
        return
    with _load_lock:
        if not _loaded:
            from .. import sources  # noqa: F401  (imports register all providers)

            _loaded = True  # only once they are all registered (another thread would see none yet)


def providers(kind: str | None = None) -> list[Provider]:
    """The providers of a kind (or all), in the order select() tries them: those with an envelope (a national service)
    before those without (worldwide, e.g. Copernicus, Sentinel-2), each group in registration order."""
    _load()
    kinds = [kind] if kind else list(KINDS)
    return [p for k in kinds for p in sorted(_REGISTRY[k].values(), key=lambda p: p.info.envelope is None)]


def get(kind: str, provider_id: str) -> Provider:
    _load()
    try:
        return _REGISTRY[kind][provider_id]
    except KeyError:
        known = ", ".join(_REGISTRY.get(kind, {})) or "none"
        raise KeyError(f"no {kind} provider {provider_id!r} (known: {known})") from None


def select(kind: str, area: Area, provider_id: str | None = None) -> Provider:
    """Explicit id (CLI) > area [sources] entry > first registered provider that covers the area and whose servers
    answer (asked only of one that names them, SourceInfo.hosts; one named by the id or the area is taken as it is)."""
    provider_id = provider_id or area.sources.get(kind)
    if provider_id:
        p = get(kind, provider_id)
        if not p.covers(area):
            raise ValueError(f"{kind} provider {provider_id!r} does not cover area {area.name!r}")
        return p
    for p in providers(kind):
        if p.covers(area) and (not p.info.hosts or reach.answers(p.info.hosts, p.info.title)):
            return p
    raise LookupError(f"no {kind} provider covers area {area.name!r}")


def passed_over(kind: str, area: Area) -> str | None:
    """A line for the Fetch's log when select() passed over a provider here because its servers did not answer."""
    if area.sources.get(kind):
        return None
    for p in providers(kind):
        if p.covers(area):
            if p.info.hosts and reach.known(p.info.hosts) is False:
                return f"{p.info.title} not used: its servers do not answer from here ({', '.join(p.info.hosts)})"
            return None
    return None


def asked_first(lon: float, lat: float) -> list[SourceInfo]:
    """The providers at a point whose servers are asked before they are used (SourceInfo.hosts)."""
    return [p.info for p in providers() if p.info.hosts and p.info.contains(lon, lat)]


def map_layers() -> list[tuple[SourceInfo, MapLayer]]:
    """The national backgrounds for the app's map, with the provider each comes from (its envelope, country)."""
    return [(p.info, m) for p in providers("imagery") if p.info.envelope is not None for m in p.info.map_layers]


def native_crs(lon: float, lat: float) -> str:
    """The CRS of the first terrain provider at a point that needs one (IGN in France: Lambert-93), otherwise the
    UTM zone. A stage's working CRS comes from crs.stage_crs, which tries the country's official CRS first."""
    for p in providers("terrain"):
        if p.info.crs and p.info.contains(lon, lat):
            return p.info.crs
    return utm_crs(lon, lat)


def country_at(lon: float, lat: float) -> str | None:
    """ISO country of a point where a national provider covers it, else None (no geocoding, no network)."""
    for p in providers():
        if p.info.country and p.info.envelope is not None and p.info.contains(lon, lat):
            return p.info.country
    return None


def module_file(provider: Provider) -> str:
    """The provider's source file relative to the package, e.g. "sources/terrain/ign_lidarhd.py"."""
    mod = type(provider).__module__.split(".", 1)[1]
    return mod.replace(".", "/") + ".py"
