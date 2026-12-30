"""What the land use providers have in common, whatever server a country's outlines come from: the layers, the class of
each sort of land and which lies on top (Layer), the box each layer is asked by, several layers at once.

A country's module lists its layers and its licence and area (SourceInfo). How a server is asked is a Service: a GeoServer
WFS that gives JSON (wfs.py, one for all of a country's layers), a WFS that gives GML only (gml_wfs.py), an OGC API -
Features (ogc_api.py). A layer names its own service where a country's layers come from several."""

from __future__ import annotations

import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Protocol

import requests
from pyproj import Transformer

from ...core.area import Area
from ...core.registry import USER_AGENT, SourceInfo

WORKERS = 3  # layers asked for at once
Box = tuple[float, float, float, float]


class Service(Protocol):
    crs: str  # of the box it is asked by and of what it gives, easting (longitude) first

    def read(self, layer: Layer, box: Box) -> list[dict]:
        """All the layer has in the box: {"id", "layer", "type", "geometry"} each (LandUseProvider.features)."""
        ...

    def probe(self, layer: Layer, box: Box, timeout: float) -> None:
        """Asks for one object; raises where the server does not answer as it should. None there is an answer too."""
        ...


@dataclass(frozen=True)
class Layer:
    typename: str  # as the service calls it, with its workspace
    # the property that names an object, the same from one request to the next; "", or not there: the answer's own id
    id: str
    kind: str  # the property that says which sort of land it is ("" for a layer of one sort)
    # sort of land -> the class (core/land_cover.py); "": known, not drawn; CLEAR: no class, nor what it lies on. A sort
    # not listed is warned of
    classes: Mapping[str, str]
    # where outlines of two layers overlap, the one of the higher level lies on top (process/ground_classes.py)
    level: int = 0
    levels: Mapping[str, int] | None = None  # sorts of land on a level of their own
    # sorts of land that can be a wood all the same: the point cloud decides (LandUseProvider.may_be_wood)
    unsure: frozenset[str] = frozenset()
    service: Service | None = None  # where it is asked for; None: the provider's own

    @property
    def name(self) -> str:
        return self.typename.rpartition(":")[2]


class LandUseMap:
    info: SourceInfo
    layers: tuple[Layer, ...]

    @property
    def params(self) -> dict:
        return {"layers": sorted(x.name for x in self.layers)}  # what is fetched: another list fetches again

    def covers(self, area: Area) -> bool:
        return self.info.covers(area)

    def fetch(self, area: Area, out_dir: Path) -> Path:
        raise NotImplementedError("fetched along the route only: process/landuse.py")

    def features(self, bbox: Box, crs: str) -> list[dict]:
        out = []
        for service, got in self._each(self._read, bbox, crs):
            if crs != service.crs:
                from rasterio.warp import transform_geom

                for f in got:
                    f["geometry"] = transform_geom(service.crs, crs, f["geometry"])
            out += got
        return out

    def classify(self, feature: dict) -> str | None:
        layer = self._by_name(feature["layer"])
        return layer.classes.get(feature["type"]) if layer else None

    def level(self, feature: dict) -> int:
        layer = self._by_name(feature["layer"])
        return (layer.levels or {}).get(feature["type"], layer.level) if layer else 0

    def may_be_wood(self, feature: dict) -> bool:
        layer = self._by_name(feature["layer"])
        return layer is not None and feature["type"] in layer.unsure

    def answers(self, bbox: Box, crs: str, timeout: float = 30.0) -> bool:
        """Every layer is asked, for one object: a layer renamed, or failing alone, fails the whole Fetch."""
        try:
            self._each(self._probe, bbox, crs, timeout)
        except (requests.RequestException, ValueError, KeyError):
            return False
        return True

    def _service(self, layer: Layer) -> Service:
        if layer.service is None:
            raise ValueError(f"no service for layer {layer.name}")
        return layer.service

    def _by_name(self, name: str) -> Layer | None:
        return next((x for x in self.layers if x.name == name), None)

    def _read(self, layer: Layer, bbox: Box, crs: str) -> tuple[Service, list[dict]]:
        service = self._service(layer)
        return service, service.read(layer, box_in(service.crs, bbox, crs))

    def _probe(self, layer: Layer, bbox: Box, crs: str, timeout: float) -> None:
        service = self._service(layer)
        service.probe(layer, box_in(service.crs, bbox, crs), timeout)

    def _each(self, ask, *args) -> list:
        """ask(layer, *args) of every layer, WORKERS at once. The first that fails ends it, its layer noted: the layers not
        asked for yet are left, as each could wait as long again."""
        failed = Event()

        def one(layer: Layer):
            if failed.is_set():
                return None
            try:
                return ask(layer, *args)
            except Exception as e:
                failed.set()
                e.add_note(f"layer {layer.name}")
                raise

        with ThreadPoolExecutor(WORKERS) as pool:
            return list(pool.map(one, sorted(self.layers, key=lambda x: x.name)))


def box_in(to: str, bbox: Box, crs: str) -> Box:
    """A bbox in `crs` as one around it in `to`."""
    if crs == to:
        return bbox
    minx, miny, maxx, maxy = bbox
    t = Transformer.from_crs(crs, to, always_xy=True)
    xs, ys = t.transform([minx, minx, maxx, maxx], [miny, maxy, miny, maxy])
    return min(xs), min(ys), max(xs), max(ys)


def get(
    url: str,
    params: dict,
    timeouts: tuple[tuple[float, float] | float, ...],
    tries: int = 2,
    wait: float = 0.0,
) -> requests.Response:
    """The server's answer. Not answered in time, it is asked again with the next of `timeouts`; where the server says it
    failed, `tries` times in all, `wait` s apart (longer each time)."""

    def ask() -> requests.Response:
        for n, timeout in enumerate(timeouts, 1):
            try:
                return requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=timeout)
            except requests.Timeout:
                if n == len(timeouts):
                    raise
        raise ValueError("no timeouts")

    for n in range(1, tries + 1):
        r = ask()
        if r.status_code < 500 or n == tries:
            break
        time.sleep(wait * n)
    r.raise_for_status()
    return r
