"""Layers from an OGC API - Features (GeoJSON): the collections of one server, as Services of outlines.Layer. The layer's
typename is the collection's name."""

from __future__ import annotations

from dataclasses import dataclass

from .outlines import Box, Layer, get


@dataclass(frozen=True)
class OgcApi:
    url: str  # .../collections is under it
    page: int = 1000  # objects per answer; a server that gives fewer at a time is followed to its next page
    timeouts: tuple[tuple[float, float], ...] = ((10, 60), (10, 60))
    crs: str = "OGC:CRS84"  # what the standard asks by and answers in when nothing else is said

    def read(self, layer: Layer, box: Box) -> list[dict]:
        out: list[dict] = []
        while True:
            d = self._get(layer, box, self.page, len(out), self.timeouts)
            got = d["features"]
            out += got
            if not got or not any(x.get("rel") == "next" for x in d.get("links", ())):
                break
        return [
            {
                "id": f"{layer.name}.{f['properties'].get(layer.id) or f['id']}",
                "layer": layer.name,
                "type": _text(f["properties"].get(layer.kind)),
                "geometry": f["geometry"],
            }
            for f in out
            if f.get("geometry")
        ]

    def probe(self, layer: Layer, box: Box, timeout: float) -> None:
        self._get(layer, box, 1, 0, (timeout,))["features"]

    def _get(self, layer: Layer, box: Box, limit: int, offset: int, timeouts: tuple) -> dict:
        params = {"f": "json", "bbox": ",".join(f"{v:.6f}" for v in box), "limit": limit, "offset": offset}
        return get(f"{self.url}/collections/{layer.typename}/items", params, timeouts, tries=3, wait=3).json()


def _text(v) -> str:
    return "" if v is None else str(v)  # a code 0 is one
