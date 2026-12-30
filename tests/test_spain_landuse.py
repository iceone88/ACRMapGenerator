"""Spain's land cover (sources/landuse/spain_siose.py) and the two kinds of server it is read from: a WFS that gives GML
only (gml_wfs.py) and an OGC API - Features (ogc_api.py). No network."""

import json
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest
import requests

from acr_map_generator.core import credits, land_cover, manifest, registry
from acr_map_generator.core.area import Area
from acr_map_generator.process import ground_classes as gc
from acr_map_generator.sources.landuse import outlines
from acr_map_generator.sources.landuse import spain_siose as es

HERE = ((738_000, 4_459_000, 738_500, 4_459_500), "EPSG:25830")
SIOSE, CROP = "LandCoverUnit", "cultivo_declarado"
RING = "-21000.0 4903700.0 -20900.0 4903700.0 -20900.0 4903800.0 -21000.0 4903700.0"
HEAD = (
    '<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0" xmlns:gml="http://www.opengis.net/gml/3.2" '
    'xmlns:lcv="http://inspire.ec.europa.eu/schemas/lcv/4.0" xmlns:xlink="http://www.w3.org/1999/xlink" '
    'xmlns:base="http://inspire.ec.europa.eu/schemas/base/3.3" numberMatched="{n}" numberReturned="{n}">'
)


def _provider():
    return registry.get("landuse", "es_siose_sigpac")


def _href(code):
    return f'xlink:href="https://registro.idee.es/codelist/CODIIGEValue/{code}"'


def _unit(own, code, parts=(), rings=(RING,)):
    """One of SIOSE's outlines as the service writes it: rings[0] around, the others holes."""
    holes = "".join(
        f"<gml:interior><gml:LinearRing><gml:posList>{r}</gml:posList></gml:LinearRing></gml:interior>"
        for r in rings[1:]
    )
    mosaic = "".join(
        f"<lcv:LandCoverValue><lcv:class {_href(c)}/><lcv:coveredPercentage>{n}</lcv:coveredPercentage>"
        "</lcv:LandCoverValue>"
        for c, n in parts
    )
    return (
        f'<wfs:member><lcv:LandCoverUnit gml:id="LCV_{own}"><lcv:inspireId><base:Identifier>'
        f"<base:localId>{own}</base:localId></base:Identifier></lcv:inspireId>"
        "<lcv:geometry><!--inlined--><gml:Surface><gml:patches><gml:PolygonPatch>"
        f"<gml:exterior><gml:LinearRing><gml:posList>{rings[0]}</gml:posList></gml:LinearRing></gml:exterior>{holes}"
        "</gml:PolygonPatch></gml:patches></gml:Surface></lcv:geometry><lcv:landCoverObservation>"
        f"<lcv:LandCoverObservation><lcv:class {_href(code)}/><lcv:mosaic>{mosaic}</lcv:mosaic>"
        "</lcv:LandCoverObservation></lcv:landCoverObservation></lcv:LandCoverUnit></wfs:member>"
    )


def _gml(*units):
    return HEAD.format(n=len(units)) + "".join(units) + "</wfs:FeatureCollection>"


def _parcel(n, crop):
    ring = [[-0.19, 40.26], [-0.18, 40.26], [-0.18, 40.27], [-0.19, 40.26]]
    return {
        "id": n,
        "properties": {"dn_oid": n, "parc_producto": crop, "exp_num": "101204000620"},
        "geometry": {"type": "Polygon", "coordinates": [ring]},
    }


class _Reply:
    def __init__(self, body, status=200):
        self.content, self.status_code = (body if isinstance(body, str) else json.dumps(body)).encode(), status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return json.loads(self.content)


@pytest.fixture
def server(monkeypatch):
    """The two services: `units` and `parcels` are what they have, `fails` how often the WFS says 503 first."""

    class Server:
        units, parcels, fails, asked, waits = [_unit("a", "311")], [_parcel(1, 101)], 0, [], []

        def get(self, url, params, headers, timeout):
            self.asked.append((url, params))
            if "sigpac" in url:
                at, n = params["offset"], min(params["limit"], 250)  # the server's own most
                more = at + n < len(self.parcels)
                return _Reply({"features": self.parcels[at : at + n], "links": [{"rel": "next"}] if more else []})
            if self.fails:
                self.fails -= 1
                return _Reply("<html/>", 503)
            at = params["STARTINDEX"]
            return _Reply(_gml(*self.units[at : at + params["COUNT"]]))

    s = Server()
    s.asked, s.waits = [], []
    monkeypatch.setattr(requests, "get", s.get)
    monkeypatch.setattr(outlines.time, "sleep", s.waits.append)
    return s


def test_every_code_has_a_class():
    p = _provider()
    known = {*land_cover.CLASSES, land_cover.FIELD, land_cover.VINEYARD, land_cover.CLEAR}
    assert {c for x in p.layers for c in x.classes.values()} <= known
    assert len(es.COVER) == 46  # CODIIGE's
    groups = (es.SOWN_GRASS, es.PASTURE, es.ROUGH, es.ROWS, es.WOOD, es.NOTHING)
    codes = [c for g in groups for c in g]
    twice = {c for c in codes if codes.count(c) > 1}
    assert not twice and all(int(c) <= es.LAST_CROP for c in codes)
    for code, name in {
        "5": "field", "20": "field", "350": "field", "62": "meadow", "60": "meadow", "65": "scrub", "101": "vineyard",
        "102": "vineyard", "104": "vineyard", "636": "forest", "330": "", "": "",
    }.items():  # fmt: skip
        assert p.classify({"layer": CROP, "type": code}) == name, code
    woods = [p.classify({"layer": SIOSE, "type": c}) for c in es.WOODS]
    assert woods == ["forest", "forest_conifer", "forest"]
    assert p.classify({"layer": CROP, "type": "1121"}) is None  # a code of a later list: warned of
    assert p.classify({"layer": SIOSE, "type": "999"}) is None


@pytest.mark.parametrize(
    ("code", "parts", "sort"),
    [
        ("311", [("311", 100)], "311"),
        ("340", [("330", 100)], "330"),
        ("340", [("330", 45), ("312", 44), ("311", 11)], "312"),  # trees on more than half of it
        ("340", [("330", 82), ("311", 12), ("312", 6)], "330"),
        ("260", [("340", 100)], "260"),  # a mix of a mix: as it is called
        ("340", [], "340"),
    ],
)
def test_a_mix_goes_by_its_parts(code, parts, sort):
    unit = ElementTree.fromstring(_gml(_unit("a", code, parts)))[0][0]
    assert es.sort(unit) == sort and es.COVER[sort] is not None


def test_what_lies_on_top():
    p = _provider()

    def at(*lands):  # each covers the whole tile
        box = [[0, 0], [256, 0], [256, 256], [0, 256], [0, 0]]
        shapes = []
        for layer, kind in lands:
            f = {"layer": layer, "type": kind}
            name = p.classify(f)
            name = {"field": "crop", "vineyard": "soil"}.get(name, name)
            if name:
                shapes.append({"class": name, "level": p.level(f), "bounds": (0, 0, 256, 256)}
                              | {"geometry": {"type": "Polygon", "coordinates": [box]}})  # fmt: skip
        return land_cover.CLASSES[gc._tile(shapes, 0, 0)[100, 100]]

    wood, scrub, field, lake = (SIOSE, "312"), (SIOSE, "330"), (SIOSE, "210"), (SIOSE, "513")
    assert at((CROP, "62"), wood) == "forest_conifer" and at((CROP, "66"), scrub) == "scrub"
    assert at((CROP, "62"), field) == "meadow"  # a field of 2017 laid down to grass
    assert at((CROP, "5"), wood) == "crop" and at((CROP, "101"), scrub) == "soil"  # cleared and planted since
    assert at((CROP, "5"), lake) == "" and at((CROP, "330"), field) == "crop"


def test_what_can_be_a_wood_all_the_same():
    """Scrub, mixtures, bare ground and a ravine; no lake, no declared crop, no olive grove."""
    p = _provider()

    def maybe(layer, *kinds):
        return {k for k in kinds if p.may_be_wood({"layer": layer, "type": k})}

    assert maybe(SIOSE, *es.COVER) == {"260", "330", "340", "354", "511"}
    assert maybe(CROP, *es.CROPS) == set()


def test_requests(server):
    """Each service in its own CRS, longitude first; what comes in the stage's; a farmer's file number is not kept."""
    p = _provider()
    server.units = [_unit("a", "311"), _unit("b", "340", [("330", 100)], (RING, RING))]
    got = {f["id"]: f for f in p.features(*HERE)}
    assert sorted(got) == ["LandCoverUnit.a", "LandCoverUnit.b", "cultivo_declarado.1"]
    assert got["LandCoverUnit.b"]["type"] == "330" and len(got["LandCoverUnit.b"]["geometry"]["coordinates"]) == 2
    assert got["cultivo_declarado.1"]["type"] == "101"
    assert "101204000620" not in json.dumps(got)
    for f in got.values():
        x, y = f["geometry"]["coordinates"][0][0]
        assert 730_000 < x < 745_000 and 4_450_000 < y < 4_470_000
    by = {("api" if "sigpac" in url else "wfs"): params for url, params in server.asked}
    w, s, e, n = map(float, by["api"]["bbox"].split(","))
    assert -0.3 < w < e < -0.1 and 40.2 < s < n < 40.3
    box = by["wfs"]["BBOX"].split(",")
    assert -30_000 < float(box[0]) < 0 and 4_880_000 < float(box[1]) < 4_920_000 and box[4].endswith("/3857")


def test_pages(server):
    """The WFS gives a page's own count as numberMatched: it is asked until a page is not full. The API gives fewer than
    asked for: its next page is asked for."""
    server.units = [_unit(f"u{n}", "311") for n in range(2300)]
    server.parcels = [_parcel(n, 5) for n in range(1, 601)]
    assert len({f["id"] for f in _provider().features(*HERE)}) == 2900
    assert [p["STARTINDEX"] for u, p in server.asked if "sigpac" not in u] == [0, 1000, 2000]
    assert [p["offset"] for u, p in server.asked if "sigpac" in u] == [0, 250, 500]


def test_a_busy_server_is_asked_again_after_a_wait(server):
    server.fails = 2
    assert len(_provider().features(*HERE)) == 2 and server.waits == [3, 6]
    server.fails = 9
    with pytest.raises(requests.HTTPError) as e:
        _provider().features(*HERE)
    assert e.value.__notes__ == ["layer LandCoverUnit"]
    server.fails = 9
    assert not _provider().answers(*HERE)


@pytest.mark.parametrize("body", ["<html><body>busy", "<ows:ExceptionReport xmlns:ows='x'/>"])
def test_an_error_told_with_200(monkeypatch, body):
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Reply(body))
    assert not _provider().answers(*HERE)
    with pytest.raises(ValueError):
        _provider().features(*HERE)


def test_area():
    def at(w, s, crs):
        try:
            return registry.select("landuse", Area("t", "t", w, s, w + 0.05, s + 0.05, crs, 1.0)).info.id
        except LookupError:
            return None

    for w, s, crs in (
        (-0.19, 40.26, "EPSG:25830"), (1.5, 41.9, "EPSG:25831"), (2.9, 39.7, "EPSG:25831"), (-16.55, 28.35, "EPSG:32628"),
        (-7.8, 42.6, "EPSG:25829"),
    ):  # fmt: skip
        assert at(w, s, crs) == "es_siose_sigpac"
    assert at(-8.2, 40.2, "EPSG:25829") is None  # Portugal
    assert at(3.08, 44.86, "EPSG:2154") == "ign_bdtopo_rpg"


def test_every_land_cover_source_is_credited():
    """Its licence and credit are in the module and in the three documents that list the open data."""
    registry.providers("landuse")
    root = Path(__file__).parents[1]
    docs = {f: (root / f).read_text(encoding="utf-8") for f in (
        "docs/licensing.md", "docs/data-sources.md", "THIRD_PARTY_NOTICES.md")}  # fmt: skip
    for p in registry.providers("landuse"):
        info = p.info
        assert info.licence and info.attribution and info.url, info.id
        names = re.findall(r"BD TOPO|RPG|ETAK|SIOSE AR|SIGPAC", info.title)
        assert names, f"{info.id}: name it here and in the documents"
        for f, text in docs.items():
            missing = [n for n in names if n not in text]
            assert not missing, f"{f} does not name {missing} ({info.id})"
    spain = _provider().info
    assert "Obra derivada de sioseAR 2016-2018 CC-BY 4.0 scne.es" in spain.attribution
    assert "FEGA" in spain.attribution
    assert "Obra derivada de sioseAR 2016-2018 CC-BY 4.0 scne.es" in docs["docs/licensing.md"]
    text = manifest.dated(spain.attribution, manifest.datetime(2026, 12, 26))
    assert credits.short_attribution(text) == (
        "Obra derivada de sioseAR 2016-2018 CC-BY 4.0 scne.es; SIGPAC CC-BY 4.0 FEGA"
    )
