"""Layers from a WFS 2.0 that gives GML only (the INSPIRE services of many countries): as Services of outlines.Layer.

What sort of land an object is lies deeper in such an answer than in one property, so the country's module gives a function
that reads it (`sort`); the layer's `kind` is not used. Its `id` is the name of the element that holds the object's own."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from xml.etree import ElementTree

from .outlines import Box, Layer, get

GML = "{http://www.opengis.net/gml/3.2}"
WFS = "{http://www.opengis.net/wfs/2.0}"


@dataclass(frozen=True)
class GmlWfs:
    url: str
    crs: str  # one the service offers with the easting first (a projected one)
    sort: Callable[[ElementTree.Element], str]
    page: int = 1000
    timeouts: tuple[tuple[float, float], ...] = ((10, 90),)

    def read(self, layer: Layer, box: Box) -> list[dict]:
        out, start = [], 0
        while True:
            got = self._get(layer, box, self.page, start, self.timeouts)
            start += len(got)
            for f in got:
                if geometry := outline(f):
                    own = next((e.text for e in f.iter() if e.text and _local(e.tag) == layer.id), None)
                    own = own or f.get(f"{GML}id")
                    out.append({"id": f"{layer.name}.{own}", "layer": layer.name, "type": self.sort(f)}
                               | {"geometry": geometry})  # fmt: skip
            # by what came: numberMatched is the page's own count on some servers
            if len(got) < self.page:
                return out

    def probe(self, layer: Layer, box: Box, timeout: float) -> None:
        self._get(layer, box, 1, 0, (timeout,))

    def _get(self, layer: Layer, box: Box, count: int, start: int, timeouts: tuple) -> list[ElementTree.Element]:
        crs = "http://www.opengis.net/def/crs/EPSG/0/" + self.crs.removeprefix("EPSG:")
        params = {
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": layer.typename,
            "SRSNAME": crs, "BBOX": ",".join(f"{v:.1f}" for v in box) + f",{crs}", "COUNT": count, "STARTINDEX": start,
        }  # fmt: skip
        r = get(self.url, params, timeouts, tries=4, wait=3)
        try:
            root = ElementTree.fromstring(r.content)
        except ElementTree.ParseError as e:
            raise ValueError(f"no XML: {e}") from e
        if root.tag != f"{WFS}FeatureCollection":  # an error told with 200
            raise ValueError(f"no features: {_local(root.tag)}")
        return [f for member in root.iter(f"{WFS}member") for f in member]


def _local(tag) -> str:
    return tag.rpartition("}")[2] if isinstance(tag, str) else ""


def outline(feature: ElementTree.Element) -> dict | None:
    """A feature's areas as GeoJSON: every polygon, or patch of a surface, in it. None: it has none."""
    polys = []
    for p in feature.iter():
        if p.tag not in (f"{GML}Polygon", f"{GML}PolygonPatch"):
            continue
        rings = [r for side in ("exterior", "interior") for e in p.findall(f"{GML}{side}") if (r := _ring(e))]
        if rings and p.find(f"{GML}exterior") is not None:
            polys.append(rings)
    if not polys:
        return None
    if len(polys) == 1:
        return {"type": "Polygon", "coordinates": polys[0]}
    return {"type": "MultiPolygon", "coordinates": polys}


def _ring(e: ElementTree.Element) -> list[list[float]]:
    out: list[list[float]] = []
    for pos in e.iter(f"{GML}posList"):  # one, or one per segment of a curve
        v = [float(x) for x in (pos.text or "").split()]
        d = int(pos.get("srsDimension") or 2)
        out += [v[i : i + 2] for i in range(0, len(v) - d + 1, d)]
    return out
