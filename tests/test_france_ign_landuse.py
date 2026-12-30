"""France's land cover (sources/landuse/france_ign.py): its sorts of land, which lies on top, its area, its requests. No
network."""

import pytest
import requests

from acr_map_generator.core import land_cover, registry
from acr_map_generator.core.area import Area
from acr_map_generator.process import ground_classes as gc
from acr_map_generator.sources.landuse import france_ign as fr

LA_FAUGE = ((704_000, 6_416_000, 708_000, 6_420_000), "EPSG:2154")


def _provider():
    return registry.get("landuse", "ign_bdtopo_rpg")


def _land(layer, kind=""):
    return {"layer": layer, "type": kind}


CROP, WOOD, BOG = "parcelles_graphiques", "zone_de_vegetation", "bcae"
WATER, ROCK = "surface_hydrographique", "occupation_du_sol"


class _Reply:
    status_code = 200

    def __init__(self, features):
        self.features = features

    def raise_for_status(self):
        pass

    def json(self):
        return {"features": self.features, "numberMatched": len(self.features)}


def test_classes():
    p = _provider()
    known = {*land_cover.CLASSES, land_cover.FIELD, land_cover.VINEYARD, land_cover.CLEAR}
    assert {c for x in p.layers for c in x.classes.values()} <= known
    assert len(fr.CROPS) == 144  # every code of the 2025 edition, each once
    for kind, name in {
        "PPH": "meadow", "PTR": "meadow", "SPH": "meadow", "SPL": "scrub", "BTH": "field", "MIS": "field",
        "VRC": "vineyard", "CAE": "forest", "SNE": "",
    }.items():  # fmt: skip
        assert p.classify(_land(CROP, kind)) == name, kind
    assert p.classify(_land(CROP, "ZZZ")) is None  # a code of a later edition: warned of
    assert p.classify(_land(WOOD, "Forêt fermée de conifères")) == "forest_conifer"
    assert p.classify(_land(WOOD, "Haie")) == ""
    assert p.classify(_land("cimetiere")) == "yard"
    assert p.classify(_land(WATER, "Lagune")) == p.classify(_land(ROCK, "Rocher, éboulis")) == land_cover.CLEAR
    assert p.classify(_land(WATER, "Marais")) == "wetland" and p.classify(_land(ROCK, "Forêt")) == ""
    assert p.classify(_land("gone", "x")) is None


def test_which_lies_on_top():
    """A pasture's parcel goes over the trees in it, a mountain one over whole forests: the woods are drawn on it. A
    ploughed or sown one in a wood is a wood felled since."""
    p = _provider()

    def at(*lands):  # each covers the whole tile
        box = [[0, 0], [256, 0], [256, 256], [0, 256], [0, 0]]
        shapes = [
            {"class": p.classify(x), "level": p.level(x), "bounds": (0, 0, 256, 256)}
            | {"geometry": {"type": "Polygon", "coordinates": [box]}}
            for x in lands
        ]
        return land_cover.CLASSES[gc._tile(shapes, 0, 0)[100, 100]]

    wood, meadow, rough = _land(WOOD, "Forêt fermée mixte"), _land(CROP, "PPH"), _land(CROP, "SPL")
    sown, grove = _land(CROP, "PTR"), _land(WOOD, "Bois")
    assert at(sown, wood) == "meadow" and at(sown, grove) == "forest"
    assert p.level(_land(CROP, "BTH")) == p.level(_land(CROP, "VRC")) == p.level(sown) > p.level(wood)
    bog, grass = _land(BOG, "tourbière"), _land("formation_vegetale", "Formation herbacée")
    assert at(wood, meadow) == at(meadow, wood) == "forest"
    assert at(rough, wood) == "forest"  # on one level scrub would lie over forest (ground_classes.ORDER)
    assert at(_land(WOOD, "Lande ligneuse"), meadow) == "scrub"
    assert at(bog, meadow) == "wetland" and at(bog, wood) == "forest"
    assert at(grass, rough) == "scrub"
    assert p.level(_land(WOOD, "Vigne")) < p.level(meadow) < p.level(bog) < p.level(wood)
    # water over all of them; a marsh is a wetland; rock only over the summer pastures and the mountains' grass
    pond, scree, summer = _land(WATER, "Retenue"), _land(ROCK, "Rocher, éboulis"), _land(CROP, "SPH")
    assert {at(pond, x) for x in (bog, summer, wood, grove, sown)} == {""}
    assert at(_land(WATER, "Marais"), meadow) == "wetland" and at(_land(WATER, "Marais"), wood) == "forest"
    assert at(summer, scree) == at(grass, scree) == ""
    assert at(meadow, scree) == "meadow" and at(wood, scree) == "forest" and at(rough, scree) == "scrub"


def test_area():
    def at(w, s, crs="EPSG:2154"):
        try:
            return registry.select("landuse", Area("t", "t", w, s, w + 0.05, s + 0.05, crs, 1.0)).info.id
        except LookupError:
            return None

    assert at(3.08, 44.86) == at(9.15, 42.15) == "ign_bdtopo_rpg"  # La Fauge, Corsica
    assert at(3.08, 44.86, "EPSG:32631") == "ign_bdtopo_rpg"  # a stage made in UTM
    assert at(55.5, -21.2, "EPSG:32740") is None  # Réunion
    assert (
        at(9.1, 41.0) is None and at(7.7, 45.7) is None and at(2.1, 41.6) == "es_siose_sigpac"
    )  # Sardinia, Aosta, Catalonia


def test_requests(monkeypatch):
    """The box in Lambert-93, easting first; a request without an answer is asked again; a stage in another CRS."""
    asked = []
    ring = [[706_000, 6_418_000], [706_100, 6_418_000], [706_100, 6_418_100], [706_000, 6_418_000]]
    area = {"type": "Polygon", "coordinates": [ring]}
    props = {
        "RPG.LATEST:parcelles_graphiques": {"code_cultu": "PPH"},
        "TOURBIERES_ZONES-HUMIDES.BCAE:bcae": {"type_zone": "tourbière"},
        "BDTOPO_V3:zone_de_vegetation": {"cleabs": "ZONEVEGE1", "nature": "Bois"},
        "BDTOPO_V3:surface_hydrographique": {"cleabs": "SURF_EAU1", "nature": "Mare"},
        "BDCARTO_V5:occupation_du_sol": {"nature": "Prairie"},  # its name for the object gone: the answer's own id
        "BDTOPO_V3:cimetiere": {"cleabs": "CIMETIER1", "nature": "Civil"},
        "LANDCOVER.FORESTINVENTORY.V2:formation_vegetale": {"id": "F1", "tfv_g11": "Lande"},
    }

    def own(typename):
        return typename.partition(":")[2] + ".5"

    def get(url, params, headers, timeout):
        assert url == "https://data.geopf.fr/wfs/ows"
        first = params["TYPENAMES"] not in [a["TYPENAMES"] for a in asked]
        asked.append(params)
        if first and params["TYPENAMES"].startswith("RPG"):
            raise requests.ReadTimeout
        return _Reply([{"id": own(params["TYPENAMES"]), "geometry": area, "properties": props[params["TYPENAMES"]]}])

    monkeypatch.setattr(requests, "get", get)
    p = _provider()
    got = {f["id"]: f for f in p.features(*LA_FAUGE)}
    assert sorted(got) == [
        "bcae.5", "cimetiere.CIMETIER1", "formation_vegetale.F1", "occupation_du_sol.5", "parcelles_graphiques.5",
        "surface_hydrographique.SURF_EAU1", "zone_de_vegetation.ZONEVEGE1",
    ]  # fmt: skip
    assert got["cimetiere.CIMETIER1"]["type"] == "" and got["bcae.5"]["layer"] == "bcae"
    assert len(asked) == 8
    assert {a["BBOX"] for a in asked} == {"704000.0,6416000.0,708000.0,6420000.0,EPSG:2154"}
    assert p.answers(*LA_FAUGE)

    far = p.features((506_000, 4_968_000, 510_000, 4_972_000), "EPSG:32631")
    x, y = far[0]["geometry"]["coordinates"][0][0]
    assert 500_000 < x < 515_000 and 4_960_000 < y < 4_975_000
    box = [float(v) for v in asked[-1]["BBOX"].split(",")[:4]]
    assert 700_000 < box[0] < box[2] < 715_000 and 6_410_000 < box[1] < box[3] < 6_425_000


def test_no_answer_at_all(monkeypatch):
    asked = []

    def get(url, params, headers, timeout):
        asked.append(timeout)
        raise requests.ReadTimeout

    monkeypatch.setattr(requests, "get", get)
    with pytest.raises(requests.ReadTimeout):
        _provider().features(*LA_FAUGE)
    assert (10, 20) in asked and (10, 60) in asked
    assert not _provider().answers(*LA_FAUGE)


def test_credit():
    info = _provider().info
    assert info.licence == "Etalab Licence Ouverte 2.0" and all(
        x in info.attribution for x in ("© IGN – ", "ASP/IGN – RPG", "Agriculture/IGN – BCAE", "{date}")
    )


@pytest.mark.parametrize(
    ("rgb", "seen", "want"),
    [
        ((80, 93, 82), 1.0, ("meadow", "photo")),  # Alsace: grass between the rows
        ((176, 168, 156), 1.0, ("soil", "photo")),  # Languedoc: bare earth
        ((120, 121, 111), 1.0, ("soil", "photo, not sure")),
        ((176, 168, 156), 0.2, ("meadow", "not seen")),
    ],
)
def test_vineyards_by_the_photo(rgb, seen, want):
    assert gc.vineyard_class({"rgb": rgb, "pixels": 10_000, "seen": seen}) == want
