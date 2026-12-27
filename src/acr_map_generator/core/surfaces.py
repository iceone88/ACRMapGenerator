"""Road surfaces: the one table of what a stage file may use and what it becomes.

Every surface is one of Assetto Corsa Rally's registered physical materials (`PM_Surface<name>`, listed in the game's
`DA_PhysMaterialsMappingCommon`), named as the game names it. Only the ones a road can be made of are offered: not
`Kerb`, `Metal` or `Special`. See the wiki page "Surfaces" for which stock stages use which and each material's
settings (game version 0.7). Not all of them suit a road: the game's `Concrete` is a kerb (surface type ST_KERB,
double tyre wear), `Cobblestones` has the snow surface type and little else set, and the grasses and `Sand` have
`bIsValidTrack = False`.

For each surface:
- `category`: the game's menu category (Tarmac / Gravel / Snow);
- `call`: the co-driver's pacenote token for driving onto it (the stock Greece stage calls its fine gravel
  `OnGravel`, so both gravels use it);
- `code`: the IR surface code, the name of the collision mesh's material in collision.glb. The three surfaces the
  first stages used keep their DR2-style codes, which the builder's configs also use; the others use the surface name.
- the terrain mesh's material for a road stretch is `road_<name>`.
"""

from __future__ import annotations

from dataclasses import dataclass

PHYSICAL_MATERIALS = "/Game/Data/Gameplay/PhysicalMaterials/"


@dataclass(frozen=True)
class SurfaceInfo:
    name: str
    category: str  # Tarmac, Gravel or Snow
    call: str  # pacenote token
    code: str  # IR surface code (collision mesh material)

    @property
    def material(self) -> str:
        return f"PM_Surface{self.name}"

    @property
    def mesh_material(self) -> str:
        return f"road_{self.name}"


_TABLE = [
    # name              category  call            code
    ("TarmacSmooth", "Tarmac", "OnAsphalt", "TSD+"),
    ("Concrete", "Tarmac", "OnConcrete", "Concrete"),
    ("Cobblestones", "Tarmac", "OnAsphalt", "Cobblestones"),
    ("GravelHard", "Gravel", "OnGravel", "GD0+"),
    ("GravelFine", "Gravel", "OnGravel", "GM0+"),
    ("Sand", "Gravel", "OnGravel", "Sand"),
    ("Rock", "Gravel", "OnGravel", "Rock"),
    ("Grass", "Gravel", "OnGravel", "Grass"),
    ("GrassGreece", "Gravel", "OnGravel", "GrassGreece"),
    ("GrassWales", "Gravel", "OnGravel", "GrassWales"),
    ("GrassFinland", "Gravel", "OnGravel", "GrassFinland"),
    ("SnowSweden", "Snow", "OnSnow", "SnowSweden"),
    ("DeepSnowSweden", "Snow", "OnSnow", "DeepSnowSweden"),
    ("SnowBankSweden", "Snow", "OnSnow", "SnowBankSweden"),
    ("DeepSnowLivigno", "Snow", "OnSnow", "DeepSnowLivigno"),
    ("IceLivigno", "Snow", "OnIce", "IceLivigno"),
]
SURFACES: dict[str, SurfaceInfo] = {n: SurfaceInfo(n, cat, call, code) for n, cat, call, code in _TABLE}
SURFACE_NAMES: tuple[str, ...] = tuple(SURFACES)

# Collision materials besides the road (export/terrain_mesh.py): IR code and ACR physical material
# (the lined ditches of export/roadside.py drive as the verge; their own codes let the builder draw them with their
# lining's texture: [textured] ground_looks in its visuals.toml)
OTHER_MESH_MATERIALS = {
    "verge": ("DB0+", "PM_SurfaceGravelHard"),
    "terrain": ("GRS+", "PM_SurfaceGrass"),
    "ditch_concrete": ("DitchConcrete", "PM_SurfaceGravelHard"),
    "ditch_gravel": ("DitchGravel", "PM_SurfaceGravelHard"),
    # ... beside a dirt road (DIRT_DITCHES): drawn in that road's soil (the builder's ground_look_DitchDirt*), drives as gravel
    "ditch_dirt": ("DitchDirt", "PM_SurfaceGravelHard"),
    "ditch_dirt_stony": ("DitchDirtStony", "PM_SurfaceGravelHard"),
    "ditch_dirt_dark": ("DitchDirtDark", "PM_SurfaceGravelHard"),
    "ditch_dirt_red": ("DitchDirtRed", "PM_SurfaceGravelHard"),
    # an unlined ditch dug in the soil: drawn as bare soil (the builder's ground_look_DitchEarth), drives as the ground
    # beside it (grass: soft)
    "ditch_earth": ("DitchEarth", "PM_SurfaceGrass"),
    # a concrete-lined ditch that drives as what it is: hard and smooth ([roadside] ditch_concrete_hard), drawn as the
    # concrete lining (the builder's ground_look_DitchConcreteHard)
    "ditch_concrete_hard": ("DitchConcreteHard", "PM_SurfaceTarmacSmooth"),
    # bare rock the scenery step found in the point cloud (process/scenery.py rock_lookup; export/stage_ir.py moves the
    # terrain's triangles on it here): drawn by the builder with a rock texture ([textured] ground_look_GroundRock in its
    # visuals.toml), drives as rock
    "ground_rock": ("GroundRock", "PM_SurfaceRock"),
    # the strip of gravel and dirt at the road's edge ([roadside] edge_strip_m: export/terrain_mesh.py verge_edge),
    # drawn as gravel (the builder's ground_look_VergeEdge)
    "verge_edge": ("VergeEdge", "PM_SurfaceGravelHard"),
    # the painted lines on a tarmac road ([road_lines]: export/road_lines.py), drawn as paint (ground_look_RoadLine)
    "road_line": ("RoadLine", "PM_SurfaceTarmacSmooth"),
}


# A gravel-lined ditch beside a dirt road (the builder's style of its stretch -> the ditch's terrain mesh material,
# export/roadside.py Plan.verge_look): the soil of the road, not Wales' grey gravel, which stands out beside it
DIRT_DITCHES = {
    "gravel_dirt": "ditch_dirt",
    "gravel_dirt_stony": "ditch_dirt_stony",
    "gravel_dirt_dark": "ditch_dirt_dark",
    "gravel_dirt_red": "ditch_dirt_red",
}


def mesh_codes() -> dict[str, str]:
    """Terrain-mesh material -> IR surface code (the default of [export.stage_ir] surfaces)."""
    out = {s.mesh_material: s.code for s in SURFACES.values()}
    out.update({m: code for m, (code, _) in OTHER_MESH_MATERIALS.items()})
    return out


def code_materials() -> dict[str, str]:
    """IR surface code -> ACR physical material, for every code the generator writes (plus ROK+ for overrides)."""
    out = {s.code: s.material for s in SURFACES.values()}
    out.update({code: pm for code, pm in OTHER_MESH_MATERIALS.values()})
    out.setdefault("ROK+", "PM_SurfaceRock")
    return out


# The road's looks: the game stage whose road (or which dirt) a stretch is drawn with, per surface kind (the ACR menu category: Tarmac,
# Gravel, Snow): the builder's style ([textured.<style>] in builder/config/visuals.toml) and what it looks like. Each
# surface stretch of a road surface (LOOK_SURFACES) picks one, as a word of its placemark's name ("GravelHard wales")
# and in the stage file ([route] look, [[route.surfaces]] look); none: its kind's own (ROAD_AUTO). The physics stays the
# surface's: a stretch can look like one stage and drive like another. The asphalts from light to dark (mean texel of
# each base texture): Alsace 137, 121, 105; Greece 98, 92, 82; Monte Carlo 86, 84, 78; Alsace dark 62, 61, 62.
ROAD_LOOKS: dict[str, dict[str, tuple[str, str]]] = {
    "montecarlo": {"Tarmac": ("tarmac_montecarlo", "Monte Carlo: mid grey, worn, cracks and tyre marks")},
    "alsace": {"Tarmac": ("tarmac_alsace", "Alsace: the lightest, brownish grey, smooth, no cracks")},
    "alsace_dark": {"Tarmac": ("tarmac_alsace_dark", "Alsace dark: the darkest, newer, cracks and tyre marks")},
    "greece": {
        "Tarmac": ("tarmac_greece", "Greece (Elatia): light warm grey, weathered, patches of soil and gravel"),
        "Gravel": ("gravel_fine", "Greece (Loutraki): light, loose gravel"),
    },
    "wales": {"Gravel": ("gravel_hard", "Wales (Hafren): dark, wet gravel")},
    "elatia": {"Gravel": ("gravel_elatia", "Greece (Elatia): light, dry gravel")},
    # dirt roads: none of the game's stages has one; the builder puts the game's soils on a gravel road (RoadSoil.cs)
    "dirt": {"Gravel": ("gravel_dirt", "Dirt: light, packed soil")},
    "dirt_stony": {"Gravel": ("gravel_dirt_stony", "Stony dirt: soil mixed with small stones")},
    "dirt_dark": {"Gravel": ("gravel_dirt_dark", "Dark dirt: brown forest road")},
    "dirt_red": {"Gravel": ("gravel_dirt_red", "Red dirt: red-brown clay")},
    # smooth and grey gravel, lighter or darker (fork extension): the game's soils on a gravel road, as the dirt's
    "smooth": {"Gravel": ("gravel_smooth", "Smooth gravel: compacted, no stones")},
    "smooth_light": {"Gravel": ("gravel_smooth_light", "Smooth gravel, light")},
    "smooth_dark": {"Gravel": ("gravel_smooth_dark", "Smooth gravel, dark")},
    "grey_light": {"Gravel": ("gravel_light", "Light grey gravel")},
    "grey_dark": {"Gravel": ("gravel_dark", "Dark grey gravel")},
    "vargasen": {"Snow": ("snow_vargasen", "Sweden (Vargåsen): packed snow and ice")},
}
ROAD_AUTO = {  # the builder's own road per surface kind (no look chosen)
    "Tarmac": "Monte Carlo",
    "Gravel": "Wales, or Greece (Loutraki) for a stage that is mostly GravelFine",
    "Snow": "Wales' gravel",
}
CATEGORIES: tuple[str, ...] = ("Tarmac", "Gravel", "Snow")
# the surfaces a road is made of, which take a look; the others (Concrete, Cobblestones, Rock, Sand, grass, deep snow,
# ice: short stretches) are drawn with their kind's look around them
LOOK_SURFACES: tuple[str, ...] = ("TarmacSmooth", "GravelHard", "GravelFine", "SnowSweden")


def looks_for(surface: str) -> list[str]:
    """The looks a stretch of this surface can take (ROAD_LOOKS of its kind); [] for one that takes none."""
    if surface not in LOOK_SURFACES:
        return []
    kind = SURFACES[surface].category
    return [k for k, by in ROAD_LOOKS.items() if kind in by]


def look_style(surface: str, look: str | None) -> str | None:
    """The builder's style for a stretch (its look's, for its surface's kind), None: its kind's own."""
    if not look or look not in looks_for(surface):
        return None
    return ROAD_LOOKS[look][SURFACES[surface].category][0]


# --- paved or not, from a way's OSM tags (the route's surfaces when it has no placemark, the side roads') ---

OSM_PAVED = {
    "asphalt", "paved", "concrete", "concrete:plates", "concrete:lanes", "paving_stones", "sett", "cobblestone",
    "unhewn_cobblestone", "chipseal", "bricks", "metal", "wood",
}  # fmt: skip
OSM_UNPAVED = {
    "unpaved", "gravel", "fine_gravel", "compacted", "dirt", "earth", "ground", "mud", "sand", "pebblestone", "rock",
    "grass", "woodchips", "shells",
}  # fmt: skip
OSM_UNPAVED_HIGHWAYS = {"track", "path", "bridleway", "footway"}


def osm_paved(props: dict) -> tuple[bool | None, str]:
    """(paved?, why) from a way's OSM tags: `surface` first, else the road type (tracks and paths unpaved unless
    `tracktype=grade1`, every other road paved). None when there is no way (a stretch followed as drawn)."""
    if not props:
        return None, "no OSM road"
    s = props.get("surface")
    if s in OSM_PAVED:
        return True, f"surface={s}"
    if s in OSM_UNPAVED:
        return False, f"surface={s}"
    hw = props.get("highway") or "road"
    if hw in OSM_UNPAVED_HIGHWAYS:
        if props.get("tracktype") == "grade1":
            return True, "tracktype=grade1"
        return False, f"highway={hw}"
    return True, f"highway={hw}"
