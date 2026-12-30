"""Spain, with Catalonia, the Balearics and the Canaries: the land cover map SIOSE AR and, over it, the crops farmers
declared in SIGPAC, as polygons.

SIOSE AR (IGN and the regions, reference year 2017) covers all of the country without gaps, by the parcels of the land
register, so its outlines are as fine as fields. Its class is a CODIIGE code. A combination (scrub with trees, crops with
scrub, ...) comes with the share of each part, and goes by them (sort). From the IGN's INSPIRE WFS, GML only; it fails
where it is asked for several things at once, so it is one layer, and asked again after a wait.

SIGPAC (FEGA) has each year's declared crop per field: what was sown since 2017, a wood felled, a vineyard planted. Its
other collection, the parcels themselves (recintos), does not say what a parcel is used for, and is not asked for. Of a
declaration only the parcel's number, the crop and the outline are kept: it holds the farmer's file number too.

Which lies on top, from the top: water; what is ploughed, sown or planted by the declaration; SIOSE's woods, scrub and
wetland (a pasture's parcel goes over the trees in it, as in France); declared pastures; the rest of SIOSE.

Licence: CC BY 4.0, both. SIOSE's credit has the wording the IGN asks for in work made from its data.
"""

from __future__ import annotations

from collections import Counter
from xml.etree import ElementTree

from ...core import borders
from ...core.land_cover import CLEAR, FIELD, VINEYARD
from ...core.registry import SourceInfo, register
from .gml_wfs import GmlWfs
from .ogc_api import OgcApi
from .outlines import LandUseMap, Layer

LCV = "{http://inspire.ec.europa.eu/schemas/lcv/4.0}"
HREF = "{http://www.w3.org/1999/xlink}href"

# CODIIGE's codes, all of them (IGN, "Estructura y consulta de la base de datos SIOSE" v3, table TC_SIOSE_CODIIGE)
COVER = {
    **dict.fromkeys(("111", "112", "113", "130", "140"), "yard"),  # towns, scattered houses, works, public buildings
    "114": "meadow",  # parks
    "121": "yard",  # farm buildings
    "122": "yard",  # forestry buildings
    "123": "",  # quarries
    "150": "yard",  # hamlets with their gardens
    "161": "",  # roads and railways
    "162": "yard",  # harbours
    "163": "",  # airports
    "171": "yard",  # supply, waste
    "172": "yard",
    "210": FIELD,
    "220": "",  # greenhouses
    # planted in rows, bare earth or grass between them: citrus, other fruit and nuts, vines, olives, others, mixed
    **dict.fromkeys(("231", "232", "233", "234", "235", "236"), VINEYARD),
    "240": "meadow",
    "250": FIELD,  # mixed crops
    "260": "scrub",  # crops with natural vegetation; by its parts where they say more
    "311": "forest",
    "312": "forest_conifer",
    "313": "forest",
    "320": "meadow",
    "330": "scrub",
    "340": "scrub",  # mixed vegetation; by its parts where they say more
    "351": "",  # beaches, dunes
    "352": CLEAR,  # rock
    "353": "",  # burnt
    "354": "",  # bare ground
    **dict.fromkeys(("411", "412", "413"), "wetland"),
    "414": "",  # salt pans
    **dict.fromkeys(("511", "512", "513", "514", "515", "516"), CLEAR),  # water, glaciers
}
WOODS = ("311", "312", "313")
MIXED = ("236", "250", "260", "340")

LAST_CROP = 1120  # the highest code in the list of December 2026 (sigpac-hubcloud.es/codigossigpac/cod_producto.json)


def _codes(text: str) -> tuple[str, ...]:
    """ "1 4-6" -> 1, 4, 5, 6"""
    out: list[str] = []
    for part in text.split():
        a, _, b = part.partition("-")
        out += map(str, range(int(a), int(b or a) + 1))
    return tuple(out)


# grass and fodder sown for a few years: lucerne, clover, ryegrass, fescue, vetch for hay, ...
SOWN_GRASS = _codes(
    "60 63 67-74 76-78 247 359 446 458 459 461 488-491 496 510-537 539-561 575-577 587 592 935 937 953 959 988"
)
PASTURE = _codes("62 64 66")  # permanent grass; bare or with trees
ROUGH = _codes("65")  # with bushes
# trees, bushes and vines in rows: olives, vines, almonds, citrus and other fruit, nuts, berries
ROWS = _codes(
    "101-113 120 122-125 149 192 201-218 221 226 278 292 333 343-349 351-354 356 363 391 430-438 481 485 494 495 501 "
    "506 586 603-608 613 712 778 824 843 866 867 905 907-915 918-924 939-944 947-949 955 965-982 992-995 1001 1002 "
    "1005 1008-1028 1033-1119 1120"
)
WOOD = _codes(
    "28 114-117 144-148 199 200 225 227-232 234 237 293-297 300 301 358 360-362 364-367 369-373 375-378 380-382 384 386 "
    "387 389 400 500 600 609-611 615 616 618-622 624 625 627-641 643-651 656-658 800 827-829 850 983 984"
)
# nothing said of the ground, or no crop: unknown, features of the landscape, mushrooms, land under other schemes
NOTHING = _codes("0 25 97 150 194 330 335 593-598 700 750")
CROPS = {
    **dict.fromkeys(
        _codes(f"1-{LAST_CROP}"), FIELD
    ),  # cereals, sunflower, pulses, vegetables, flowers, fallow, stubble
    **dict.fromkeys(SOWN_GRASS + PASTURE, "meadow"),
    **dict.fromkeys(ROUGH, "scrub"),
    **dict.fromkeys(ROWS, VINEYARD),
    **dict.fromkeys(WOOD, "forest"),
    **dict.fromkeys(NOTHING, ""),
    "": "",  # a parcel in a declaration without a crop
}


def sort(unit: ElementTree.Element) -> str:
    """The CODIIGE code of one of SIOSE's outlines. A combination is a wood where trees have half of it, of the kind that
    has the most; else what has the most of it, if that is no combination itself."""
    observed = unit.find(f"{LCV}landCoverObservation/{LCV}LandCoverObservation")
    if observed is None:
        return ""
    code = _code(observed.find(f"{LCV}class"))
    if code not in MIXED:
        return code
    parts: Counter[str] = Counter()
    for v in observed.iterfind(f"{LCV}mosaic/{LCV}LandCoverValue"):
        parts[_code(v.find(f"{LCV}class"))] += float(v.findtext(f"{LCV}coveredPercentage") or 0)
    woods = Counter({k: parts[k] for k in WOODS if parts[k]})
    if sum(woods.values()) >= 50:
        return woods.most_common(1)[0][0]
    most = parts.most_common(1)[0][0] if parts else code
    return code if most in (*MIXED, "") else most


def _code(cls: ElementTree.Element | None) -> str:
    return "" if cls is None else (cls.get(HREF) or "").rpartition("/")[2]


class SpainSiose(LandUseMap):
    info = SourceInfo(
        id="es_siose_sigpac",
        kind="landuse",
        title="SIOSE AR land cover (IGN) and declared crops (SIGPAC, FEGA)",
        coverage="Spain incl. Catalonia, the Balearics and the Canaries",
        licence="CC BY 4.0",
        attribution="Obra derivada de sioseAR 2016-2018 CC-BY 4.0 scne.es; SIGPAC {date} CC-BY 4.0 FEGA",
        url="https://www.siose.es/",
        country="ES",
        envelope=borders.bounds("ES"),
    )
    square = 1000.0  # its outlines are parcels, up to some 700 in 1 km²: a square along the road only
    layers = (
        Layer(
            "lcv:LandCoverUnit",
            "localId",
            "",
            COVER,
            level=0,
            levels={
                **dict.fromkeys((*WOODS, "330", "340", "260", "411", "412", "413"), 2),
                **{k: 4 for k, name in COVER.items() if name == CLEAR and k != "352"},
            },
            # scrub, mixed vegetation, crops gone wild, bare ground: pines stand on many of them. A watercourse (511) is the
            # land register's whole parcel: a dry ravine, 50 m wide, with a wood in it
            unsure=frozenset(("260", "330", "340", "354", "511")),
            # Web Mercator: one CRS for all of the country, which lies in four UTM zones
            service=GmlWfs("https://servicios.idee.es/wfs-inspire/ocupacion-suelo", "EPSG:3857", sort),
        ),
        Layer(
            "cultivo_declarado",
            "dn_oid",
            "parc_producto",
            CROPS,
            level=3,
            levels=dict.fromkeys((*PASTURE, *ROUGH), 1),
            service=OgcApi("https://sigpac-hubcloud.es/ogcapi"),
        ),
    )


register(SpainSiose())
