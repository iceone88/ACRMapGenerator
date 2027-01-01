"""Trees and buildings found in the point cloud (process/scenery.py) as Stage IR objects ([scenery]).

- **Trees** are drawn with the game's own tree meshes (the builder's `acr_render` with the mesh's own materials, at
  LOD TREE_LOD), at most MAX_TREES (the builder copying them) or CAPS_BY_REFERENCE's (placing them by reference), the
  nearest the road, one template per mesh: the one of the tree's kind (PALETTES) whose height and crown are nearest to
  the tree found, scaled (uniformly) to its height, turned at random about the vertical; a trunk collider
  (PM_WallWoodTreeTrunks).
- **Buildings** are boxes (the oriented rectangles of their footprint, as high as found), from below the ground to the
  roof: one unit template scaled per piece; a concrete collider. Drawn as the roadside walls are (render/objects.glb).
  One of at least two storeys (FACADE_MIN_H m high) and FACADE_DEPTH m deep, a block of flats rather than
  a shed, is drawn with façades instead (export/facades.py: windows, balconies and a ground floor, in one of
  FACADE_COLOURS plasters picked by its place, every piece of a split building alike).

What is placed: whatever reaches within [scenery] max_distance_m of the road's edge, and nothing whose plan footprint
comes closer than [scenery] clearance_m (at least SCENERY_CLEARANCE_M = 0.30 m) to it: a tree's footprint is its
mesh's bounding box (plan, symmetric about the trunk) at its scale and turn; a tree too close is turned (another of
YAWS), then made smaller (down to MIN_SHRINK of its size), else left out; a building piece too close loses the strip
facing the road, else is left out (a side under BLD_MIN_SIDE m); one with a side over BLD_MAX_SIDE m (a factory
shed, a warehouse) is placed as equal boxes side by side, none longer (the builder takes a longer object for a
misplaced one). The road's edge: the built centre line and its widths (as the roadside), measured as the scenery step
does (process/scenery.py EdgeDistance).
"""

from __future__ import annotations

import json
import re
import zlib
from collections import Counter
from pathlib import Path

import numpy as np

from ..core import paths
from ..core.land_cover import TREE_KIND
from ..core.planting import planted, planted_low
from ..core.raster import Ground
from ..core.stage import SCENERY_CLEARANCE_M, Stage, on_snow
from ..process.scenery import EDGE_STEP, SHRUB_MIN_H, EdgeDistance, town_lookup
from .facades import FACADE_COLOURS, facade_field, facade_template
from .game_assets import HOUSE_STYLES, HOUSES, MORE_PALETTES, MORE_TREES, SNOWY_TREES, CoverMesh, TreeMesh
from .ir_objects import box, collider, game_mesh, template, yaw_quat, yaw_quats
from .land_cover import class_lookup

TREE_LOD = 0  # LOD1 has the same triangles with fading "Transition" materials and impostor cards, which fade or turn
# wrongly in the builder's one mesh for the whole stage
SAFETY = 0.05  # m on top of the clearance (the edge measured every EDGE_STEP m, the box sampled every BOX_STEP m)
BOX_STEP = 0.25
YAWS = 8  # turns tried for a tree too close to the road
MIN_SHRINK = 0.6  # a tree made smaller than this (of its height) to clear the road is left out instead
MIN_TREE_H = 2.0  # m
# A low tree's kind where only the trees' shapes tell it (low_as_forest): in the palettes whose forests are of conifers
LOW_AS_FOREST = ("boreal",)
SHAPE_MIN_H = 8.0  # m: process/scenery.py calls no lower tree a conifer by its shape
LOW_REACH = 25.0  # m
LOW_CONIFERS = 0.8  # of the tall trees' share of conifers: birches and rowans come up under spruces and pines too
LOW_SALT = 71
WOOD_EDGE = 5.0  # m from a wood on the land use map within which a tree is one of it (as_mapped)
HOUSE_GAP = 1.0  # m: no tree's crown (its mesh's plan box, as placed) nearer a building than this: left out
BLD_MIN_SIDE = 2.0  # m
BLD_MAX_SIDE = 40.0  # m: longer sides are split (the builder's checks allow 80 m in plan, diagonal)
BLD_SINK = 0.3  # m a building reaches below the lowest ground under it
# A box gets façades when it is FACADE_MIN_H m high (two storeys) or more, its footprint's shorter side (depth) within
# FACADE_DEPTH m (wider: a shed, a warehouse; narrower: a wall, a tank's frame), its height at most FACADE_SLENDER times
# its depth (taller: a tower, a silo), and where the land cover says a town (process/scenery.town_lookup) at most
# FACADE_MAX_H_TOWN m high; where no land cover map says either, at most FACADE_MAX_H m (six storeys)
FACADE_MIN_H = 5.0  # m
FACADE_DEPTH = (6.0, 25.0)  # m
FACADE_SLENDER = 2.5
FACADE_MAX_H = 19.0  # m
FACADE_MAX_H_TOWN = 30.0  # m
TREE_SINK = 0.1  # m
SCALE_RANGE = (0.5, 1.8)  # of a mesh's own size
TRUNK = (0.22, 3.0)  # m: collider radius and height at scale 1
# trees at most (the nearest the road kept) when the builder copies them: each adds 0.1-1.4 MB to the visuals export
# (one mesh, no culling; 2 GB package limit) and its draw cost. Placed by reference: CAPS_BY_REFERENCE
MAX_TREES = 800

TREES_DIR = "/Game/Foliage/Trees"
# the game's tree meshes: species folder, height, half the plan extent along the mesh's x and y (m; LOD0 bounds,
# acr-ref mesh bounds; symmetric about the trunk, so true whichever way the builder turns the mesh's frame)
MESHES = {
    "AleppoPine01": ("AleppoPine", 10.1, 3.5, 4.1),
    "AleppoPine02": ("AleppoPine", 15.9, 5.2, 5.6),
    "AleppoPine03": ("AleppoPine", 7.3, 3.0, 3.0),
    "AleppoPine04": ("AleppoPine", 14.1, 4.9, 5.3),
    "AleppoPine05": ("AleppoPine", 9.0, 6.3, 6.0),
    "AleppoPine06": ("AleppoPine", 8.8, 6.5, 6.5),
    "AleppoPine07": ("AleppoPine", 3.3, 1.5, 1.6),
    "AleppoPine08": ("AleppoPine", 2.9, 1.0, 0.9),
    "AleppoPine09": ("AleppoPine", 6.6, 4.0, 2.7),
    "AleppoPine10": ("AleppoPine", 4.4, 2.6, 2.9),
    "AleppoPine11": ("AleppoPine", 13.2, 3.1, 3.3),
    "AleppoPine14": ("AleppoPine", 10.4, 3.1, 2.9),
    "AleppoPine15": ("AleppoPine", 13.2, 3.5, 3.7),
    "Boxthorn01": ("Boxthorn", 3.5, 2.0, 1.9),
    "Boxthorn02": ("Boxthorn", 5.4, 2.8, 2.5),
    "Boxthorn03": ("Boxthorn", 4.2, 4.2, 4.3),
    "Cypress01": ("Cypress", 4.8, 0.8, 0.8),
    "Cypress02": ("Cypress", 7.7, 0.8, 0.8),
    "Cypress03": ("Cypress", 5.3, 2.0, 2.0),
    "Cypress04": ("Cypress", 6.1, 2.3, 2.5),
    "Fig01": ("Fig", 8.9, 5.1, 4.6),
    "Fig02": ("Fig", 8.5, 4.6, 4.6),
    "Olivetree01": ("Olivetree", 12.4, 7.9, 8.2),
    "Olivetree02": ("Olivetree", 12.2, 7.5, 9.3),
    "Olivetree03": ("Olivetree", 9.7, 5.4, 4.8),
    "Smoketree01": ("Smoketree", 7.3, 3.5, 3.3),
    "Smoketree04": ("Smoketree", 7.3, 3.4, 3.3),
    "Smoketree06": ("Smoketree", 10.3, 4.2, 4.3),
}
_PINES = [k for k in MESHES if k.startswith("AleppoPine")]
_BROAD = ["Smoketree01", "Smoketree04", "Smoketree06", "Fig01", "Fig02"]
_SHRUBBY = ["Boxthorn01", "Boxthorn02", "Boxthorn03"]
# tree kind (process/scenery.py: the land cover's, or its shape's) -> the meshes it is drawn with: the Mediterranean
# palette here, the temperate and boreal ones with the game's own trees of those regions (game_assets.MORE_PALETTES).
PALETTES = {
    "mediterranean": {
        "conifer": _PINES,
        "broadleaf": _BROAD + _SHRUBBY,
        "olive": ["Olivetree01", "Olivetree02", "Olivetree03"],
        "orchard": ["Fig01", "Fig02", "Olivetree03"],
        "garden": ["Cypress01", "Cypress02", "Cypress03", "Cypress04", "Fig01", "Smoketree01"],
    },
    **MORE_PALETTES,  # temperate and boreal: the game's own trees of those regions (game_assets.MORE_TREES)
}
# LOD0 triangles of MESHES (acr-ref mesh-uv): with MORE_TREES', HOUSES', GROUND_COVER's and STONES' for the size estimate
MESH_TRIS = {
    "AleppoPine01": 5164, "AleppoPine02": 8266, "AleppoPine03": 4004, "AleppoPine04": 5676, "AleppoPine05": 4781,
    "AleppoPine06": 4789, "AleppoPine07": 1121, "AleppoPine08": 602, "AleppoPine09": 2412, "AleppoPine10": 2916,
    "AleppoPine11": 5163, "AleppoPine14": 3844, "AleppoPine15": 5565, "Boxthorn01": 3222, "Boxthorn02": 2026,
    "Boxthorn03": 4838, "Cypress01": 2386, "Cypress02": 3994, "Cypress03": 2652, "Cypress04": 3356, "Fig01": 5332,
    "Fig02": 5751, "Olivetree01": 6693, "Olivetree02": 7107, "Olivetree03": 6580, "Smoketree01": 5425,
    "Smoketree04": 3477, "Smoketree06": 5389,
}  # fmt: skip
MESH_TRIS.update({n: v.tris for n, v in MORE_TREES.items()})
HAND_TREES = {
    "olive": ["Olivetree01", "Olivetree02", "Olivetree03"],
    "cypress": ["Cypress01", "Cypress02", "Cypress03", "Cypress04"],
    "blackmaple": [
        "Blackmaple01",
        "Blackmaple02",
        "Blackmaple03",
        "Blackmaple06",
        "BlackmapleMonteCarlo01",
        "BlackmapleMonteCarlo02",
        "BlackmapleMonteCarlo03",
    ],
    "blackpine": [
        "Blackpine01",
        "Blackpine02",
        "Blackpine03",
        "Blackpine04",
        "Blackpine05",
        "Blackpine06",
        "Blackpine07",
        "Blackpine08",
        "Blackpine09",
        "Blackpine10",
        "BlackpineMonteCarlo01",
        "BlackpineMonteCarlo02",
        "BlackpineMonteCarlo03",
        "BlackpineMonteCarlo04",
        "BlackpineMonteCarlo05",
        "BlackpineMonteCarlo06",
        "BlackpineMonteCarlo07",
        "BlackpineMonteCarlo08",
        "BlackpineMonteCarlo09",
        "BlackpineMonteCarlo11",
        "BlackpineMonteCarlo12",
    ],
    "cypress_wild": ["CypressWildMonteCarlo04", "CypressWildMonteCarlo05"],
    "larch": ["Larch01", "Larch02", "Larch03", "Larch04", "Larch05", "Larch06", "LarchWales01"],
    "silverbirch": [
        "Silverbirch01",
        "Silverbirch02",
        "Silverbirch03",
        "Silverbirch04",
        "Silverbirch06",
        "Silverbirch08",
        "Silverbirch11",
        "Silverbirch12",
        "Silverbirch13",
        "Silverbirch14",
        "SilverbirchWales08",
    ],
    "spruce": ["Spruce01", "Spruce02", "Spruce04", "Spruce05", "Spruce06", "Spruce07", "Spruce08"],
    "spruce_monte_carlo": [
        "SpruceMonteCarlo01",
        "SpruceMonteCarlo02",
        "SpruceMonteCarlo03",
        "SpruceMonteCarlo04",
        "SpruceMonteCarlo05",
        "SpruceMonteCarlo06",
        "SpruceMonteCarlo07",
        "SpruceMonteCarlo08",
    ],
    "spruce_sweden": [
        "SpruceSweden01",
        "SpruceSweden02",
        "SpruceSweden04",
        "SpruceSweden06",
        "SpruceSweden07",
        "SpruceSweden08",
        "SpruceSweden09",
    ],
    "spruce_wales": [
        "SpruceWales01",
        "SpruceWales02",
        "SpruceWales03",
        "SpruceWales04",
        "SpruceWales05",
        "SpruceWales06",
        "SpruceWales07",
        "SpruceWales08",
        "SpruceWales09",
    ],
    "aleppo_pine": [
        "AleppoPine01",
        "AleppoPine02",
        "AleppoPine03",
        "AleppoPine04",
        "AleppoPine05",
        "AleppoPine06",
        "AleppoPine07",
        "AleppoPine08",
        "AleppoPine09",
        "AleppoPine10",
        "AleppoPine11",
        "AleppoPine14",
        "AleppoPine15",
    ],
    "fig": ["Fig01", "Fig02"],
    "smoketree": ["Smoketree01", "Smoketree04", "Smoketree06"],
}
# every tree mesh: name -> TreeMesh (package, height, half extents x and y, triangles)
TREE_MESHES = {n: TreeMesh(f"{TREES_DIR}/{f}/SM_{n}", h, hx, hy, MESH_TRIS[n]) for n, (f, h, hx, hy) in MESHES.items()}
TREE_MESHES.update(MORE_TREES)
# bytes the builder writes into the stage's visuals per drawn triangle of a game mesh (vertices with normals, tangents,
# UV0..UV3 and colours, and indices): about 1.1 MB for a 5,000-triangle tree, 21 KB for a 110-triangle grass clump
BYTES_PER_TRIANGLE = 210
COUNTRY_PALETTE = {"ES": "mediterranean", "PT": "mediterranean", "GR": "mediterranean", "IT": "mediterranean",
                   "HR": "mediterranean", "FR": "temperate", "GB": "temperate", "DE": "temperate",
                   "EE": "boreal", "FI": "boreal", "SE": "boreal", "NO": "boreal", "LV": "boreal"}  # fmt: skip
DEFAULT_PALETTE = "mediterranean"  # palette = "auto" in a country COUNTRY_PALETTE does not list: a guess, shown as one
BUILDING_TEMPLATE = "acrmg_building"  # a box: a footprint no game house fits
HOUSE_SCALE = (0.75, 1.3)  # a game house stretched at most this much along each side (and its height) to fit
HOUSE_LOD = 0

# Ground cover ([scenery] ground_cover): decoration the car drives through (no collider; the builder draws it as
# "decor"), from process/scenery.py's samples (cover.json): grass clumps within COVER_BAND m of the road's edge, bushes
# as far as the trees, stones on bare rock. Each kept clear of the road like the rest.
# name -> (package, half extent along x, across, top (m), LOD0 triangles): acr-ref mesh-uv, the half extents and tops
# to 2 decimals from the game's own components (CacheMeshExtendedBounds, Greece and Monte Carlo stages) where the game
# places them; an off-centre mesh's half extent is its farthest side from the origin
GROUND_COVER = {
    "Drygrass04": ("/Game/Foliage/GroundCover/DryGrass04/SM_Drygrass04", 1.24, 0.97, 0.89, 78),
    "Drygrass07": ("/Game/Foliage/GroundCover/DryGrass07/SM_Drygrass07", 0.4, 0.69, 1.71, 45),
    "HighGrass_01": ("/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01", 0.8, 1.1, 1.4, 27),
    "FieldGrass_01": ("/Game/Foliage/GroundCover/Greece/FieldGrass/SM_FieldGrass_01", 0.39, 0.39, 0.28, 88),
    "FieldGrass_02": ("/Game/Foliage/GroundCover/Greece/FieldGrass/SM_FieldGrass_02", 0.09, 0.05, 0.3, 4),
    "DryStrawGrass_01": ("/Game/Foliage/GroundCover/Greece/DryStrawGrass/SM_DryStrawGrass_01", 0.41, 0.42, 0.3, 44),
    "WildGrass05": ("/Game/Foliage/GroundCover/WildGrass/SM_WildGrass05", 0.47, 0.51, 0.29, 110),  # dry tint
    "WildGrass01": ("/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01", 0.4, 0.5, 0.3, 110),  # green
    "WildGrass02": ("/Game/Foliage/GroundCover/WildGrass/SM_WildGrass02", 0.5, 0.5, 0.3, 110),  # green
    # green; with the material the game draws it with at its own roadsides, whose colour is its own (RVT_COLOUR)
    "Ribwort_01": (
        "/Game/Foliage/GroundCover/Ribwort/SM_Ribwort_01",
        0.51,
        0.49,
        0.16,
        102,
        "/Game/Foliage/GroundCover/Ribwort/MI_Ribwort_Var01",
    ),  # fmt: skip
    "GrassClump_01": ("/Game/Foliage/GroundCover/Greece/GrassClump/SM_GrassClump_01", 0.26, 0.42, 0.14, 56),  # olive
    "GrassTall_01": ("/Game/Foliage/GroundCover/Greece/GrassTall/SM_GrassTall_01", 0.35, 0.36, 0.31, 97),  # olive
    "WildGrass03": ("/Game/Foliage/GroundCover/WildGrass/SM_WildGrass03", 0.38, 0.35, 0.14, 61),  # dry, flattened
    # about 30 tufts in one mesh, for the fields (FIELDS)
    "Drygrass03": ("/Game/Foliage/GroundCover/DryGrass03/SM_Drygrass03", 1.61, 1.55, 0.97, 170),
    "GreengrassExtendedLong_01": (
        "/Game/Foliage/GroundCover/GreenGrassLongExtended01/SM_Greengrass_Extended_long_01",
        3.15,
        3.34,
        0.82,
        240,
    ),
    # low plants (LOW_MIX), all under half a metre
    "Starwort_01": ("/Game/Foliage/GroundCover/Greece/Starwort/SM_Starwort_01", 0.54, 0.54, 0.52, 171),
    "Flowerplant01": ("/Game/Foliage/GroundCover/FlowerPlant01/SM_Flowerplant01", 0.5, 0.54, 0.39, 40),
    "Drygrass05": ("/Game/Foliage/GroundCover/DryGrass05/SM_Drygrass05", 0.77, 0.8, 0.33, 80),
    "Willow_01": ("/Game/Foliage/GroundCover/Willow/SM_Willow_01", 0.46, 0.45, 0.5, 54),
    "WillowFlower_01": ("/Game/Foliage/GroundCover/WillowFlower/SM_WillowFlower_01", 0.4, 0.4, 0.4, 360),
    "WillowFlower_02": ("/Game/Foliage/GroundCover/WillowFlower/SM_WillowFlower_02", 0.4, 0.4, 0.5, 458),
    "BareBushSweden_02": ("/Game/Foliage/GroundCover/Sweden/BareBushSweden/SM_BareBushSweden_02", 0.1, 0.1, 0.1, 16),
    # flat (top under FLAT_TOP): laid on the ground's slope
    "Sorrel_01": ("/Game/Foliage/GroundCover/Sorrel/SM_Sorrel_01", 0.5, 0.6, 0.05, 60),
    "BroomCreeper01": ("/Game/Foliage/GroundCover/BroomCreeper/SM_BroomCreeper01", 0.87, 0.35, 0.05, 9),
    "BroomCreeper02": ("/Game/Foliage/GroundCover/BroomCreeper/SM_BroomCreeper02", 0.91, 0.3, 0.05, 9),
    "BroomCreeper04": ("/Game/Foliage/GroundCover/BroomCreeper/SM_BroomCreeper04", 0.9, 0.2, 0.05, 9),
    "Dead_Leaves_01": ("/Game/Foliage/GroundCover/DeadLeaves/SM_Dead_Leaves_01", 0.2, 0.24, 0.05, 124),
    "Dead_Leaves_02": ("/Game/Foliage/GroundCover/DeadLeaves/SM_Dead_Leaves_02", 0.44, 0.22, 0.05, 176),
    "PlantDebri_01": ("/Game/Foliage/GroundCover/Greece/PlantDebri/SM_PlantDebri_01", 0.18, 0.21, 0.05, 32),
    "PlantDebri_02": ("/Game/Foliage/GroundCover/Greece/PlantDebri/SM_PlantDebri_02", 0.14, 0.1, 0.05, 8),
    "BranchDebri_01": ("/Game/Foliage/GroundCover/Greece/BranchDebri/SM_BranchDebri_01", 0.06, 0.14, 0.05, 5),
    "BranchDebri_03": ("/Game/Foliage/GroundCover/Greece/BranchDebri/SM_BranchDebri_03", 0.17, 0.08, 0.05, 4),
    "SpruceDebriSweden_01": (
        "/Game/Foliage/GroundCover/Sweden/SpruceDebriSweden/SM_SpruceDebriSweden_01",
        0.2,
        0.2,
        0.05,
        20,
    ),  # fmt: skip
    "SpruceDebriSweden_02": (
        "/Game/Foliage/GroundCover/Sweden/SpruceDebriSweden/SM_SpruceDebriSweden_02",
        0.2,
        0.2,
        0.05,
        30,
    ),  # fmt: skip
}
GROUND_COVER = {n: CoverMesh(*v) for n, v in GROUND_COVER.items()}

# The grass in zones by its distance beyond the road's edge, as the game's own stages lay theirs out (their PCG grass
# types, measured on Loutraki, Elatia, Bollene, Munster, Hafren South): a dense band of small plants along the edge (to
# EDGE_M: the roadside band, ROADSIDE_MIX), clumps and debris near the road (to NEAR_M), the taller grasses beyond (to
# [scenery] cover_band_m), and past the band one big grass scaled up, sparse, out to max_distance_m (FAR_GRASS).
# palette -> zone -> (mesh, weight): summer-dry grass in the south, green elsewhere (looks from each material's base
# texture and colour-variation tint). None of RVT_COLOUR without a material of its own.
GRASS_MIX = {
    "mediterranean": {
        "near": (("DryStrawGrass_01", 0.35), ("Drygrass05", 0.2), ("PlantDebri_02", 0.15), ("FieldGrass_02", 0.15),
                 ("BranchDebri_03", 0.1), ("WildGrass03", 0.05)),
        "mid": (("WildGrass05", 0.25), ("DryStrawGrass_01", 0.25), ("Drygrass04", 0.15), ("GrassTall_01", 0.15),
                ("FieldGrass_02", 0.1), ("HighGrass_01", 0.05), ("Drygrass07", 0.05)),
    },
    "temperate": {
        "near": (("WildGrass02", 0.4), ("Willow_01", 0.2), ("GrassTall_01", 0.2), ("Sorrel_01", 0.2)),
        "mid": (("WildGrass02", 0.5), ("GrassTall_01", 0.25), ("Willow_01", 0.25)),
    },
    "boreal": {
        "near": (("WildGrass02", 0.5), ("BareBushSweden_02", 0.25), ("GrassTall_01", 0.25)),
        "mid": (("WildGrass02", 0.55), ("GrassTall_01", 0.25), ("BareBushSweden_02", 0.2)),
    },
}  # fmt: skip
# meshes whose material takes its colour from the stage's runtime virtual texture (static switch UseRVTBaseColor on:
# MI_GrassClump01, MI_FieldGrass01, MI_WildGrass01, MI_Ribwort): our stages have none, so they are drawn near black
# (Perafort SS1: the short clumps along the edge). Kept out of the mixes, unless drawn with another material
# (CoverMesh.material).
RVT_COLOUR = frozenset({"GrassClump_01", "FieldGrass_01", "WildGrass01", "Ribwort_01"})
FAR_GRASS = {
    "mediterranean": ("WildGrass05", 5.3, 7.7),
    "temperate": ("WildGrass02", 5.3, 6.9),
    "boreal": ("WildGrass02", 5.3, 6.9),
}  # palette -> (mesh, scale from, to): the game's "Far" grass types
EDGE_M = 2.5
NEAR_M = 6.0
# The roadside band: the plants out to EDGE_M, laid out along the road's edge rather than on the point cloud's 1 m
# samples, which are kept beyond it and say here where the ground is open (a sample within ROADSIDE_REACH m: no
# building, rock or side road). Plants per m² at grass_density dense, up to each distance from the edge (m), on tarmac
# and on any other road, as the game's own: Saverne and Munster (temperate tarmac), Hafren (gravel), Sisteron and
# Elatia (dry, their litter counted in), moved 0.4 m towards the road, as theirs are counted from the clean asphalt and
# the worn strip is road to the eye. Boreal was not measured: the temperate figures.
_GREEN = {"tarmac": ((0.6, 0.3), (1.1, 3.0), (1.6, 2.7), (EDGE_M, 2.4)),
          "loose": ((0.6, 0.05), (1.1, 0.85), (1.6, 1.6), (EDGE_M, 1.55))}  # fmt: skip
ROADSIDE_PER_M2 = {
    "mediterranean": {"tarmac": ((0.6, 0.1), (1.1, 0.65), (1.6, 1.0), (EDGE_M, 2.1)),
                      "loose": ((0.6, 0.03), (1.1, 0.25), (1.6, 0.6), (EDGE_M, 1.7))},
    "temperate": _GREEN,
    "boreal": _GREEN,
}  # fmt: skip
ROADSIDE_KEEP = {"sparse": 0.3, "normal": 0.6, "dense": 1.0}  # of them, by [scenery] grass_density
ROADSIDE_STEP = 0.5  # m: the band's lattice along and across the road, each point jittered half of it either way
ROADSIDE_REACH = 0.9  # m
# palette -> (up to this distance from the edge, (mesh, weight))
ROADSIDE_MIX = {
    "mediterranean": ((1.6, (("Drygrass05", 0.75), ("PlantDebri_02", 0.25))),
                      (EDGE_M, (("WildGrass03", 0.6), ("Drygrass05", 0.25), ("PlantDebri_02", 0.15)))),
    "temperate": ((EDGE_M, (("Ribwort_01", 0.45), ("WildGrass02", 0.35), ("Sorrel_01", 0.2))),),
    "boreal": ((EDGE_M, (("Sorrel_01", 0.6), ("WildGrass02", 0.4))),),
}  # fmt: skip
# The game's plants are smaller the nearer the road: their scale by the distance from the edge (m), each a little
# smaller or larger (ROADSIDE_VARY). The rest of the mix (ROADSIDE_OWN) keeps its COVER_SCALE
ROADSIDE_SCALE = ((0.6, 0.9, 1.35, 2.1, 3.0), (0.78, 0.88, 1.03, 1.18, 1.25))
ROADSIDE_VARY = (0.85, 1.15)
ROADSIDE_OWN = frozenset({"WildGrass03", "PlantDebri_02"})
# mesh -> (scale from, to): the game's own (10th-90th percentile of its instances in those stages); GRASS_SCALE for the
# rest. Much of the game's ground cover is a small mesh scaled up 2-6 times
COVER_SCALE = {
    "Drygrass04": (0.8, 1.3), "Drygrass05": (0.7, 1.3), "HighGrass_01": (1.0, 1.8), "FieldGrass_01": (1.9, 3.4),
    "FieldGrass_02": (3.5, 5.9), "DryStrawGrass_01": (1.1, 2.8), "WildGrass05": (2.4, 4.5), "WildGrass01": (3.9, 6.0),
    "WildGrass02": (2.0, 4.0), "WildGrass03": (2.8, 3.6), "Ribwort_01": (1.1, 2.0), "GrassClump_01": (0.8, 1.4),
    "GrassTall_01": (1.3, 3.3), "Starwort_01": (0.7, 1.4), "Flowerplant01": (1.3, 2.8), "Willow_01": (1.1, 1.9),
    "Sorrel_01": (0.8, 1.3), "PlantDebri_01": (2.1, 3.6), "PlantDebri_02": (2.1, 3.6), "BranchDebri_01": (3.0, 5.4),
    "BranchDebri_03": (3.0, 5.4), "Dead_Leaves_01": (1.0, 1.9), "Dead_Leaves_02": (1.0, 1.9),
    "SpruceDebriSweden_01": (6.0, 9.5), "SpruceDebriSweden_02": (6.0, 9.5), "BareBushSweden_02": (5.1, 8.4),
}  # fmt: skip
# The fields filled ([scenery] fill_green_fields, fill_ripe_fields): kind -> (the classes of the ground it fills,
# core/land_cover.py; the patch, a mesh of many tufts; the m between patches, close enough that they overlap; the single
# clump drawn where no patch lies). Out to max_distance_m, FIELD_REACH at most: the game fades the grass out 100-150 m
# from the car.
FIELDS = {
    "green": (("crop", "meadow"), "GreengrassExtendedLong_01", 4.4, "GrassTall_01"),
    "ripe": (("straw",), "Drygrass03", 2.2, "Drygrass04"),
}
FIELD_REACH = 100.0
FIELD_SCALE = (0.85, 1.2)
FIELD_JITTER = 0.4  # of the step: how far apart a patch may be put from its place on the lattice
FIELD_ROUND = 0.7  # of a patch's half side: how far round its middle the ground is looked at, and its slope taken
FIELD_STEP = 1.2  # m between the single clumps, FIELD_KEEP of them drawn
FIELD_KEEP = 0.7
FIELD_ROUGH = 0.2  # m: a patch is flat; where the ground under it bends more than this from a plane, single clumps
FIELD_VERGE = 1.0  # m beyond the roadside band (EDGE_M) the verge's own grass keeps in a ripe field
SHRUBS = ("Boxthorn01", "Boxthorn02", "Boxthorn03")  # bushes: the game's boxthorn (MESHES), scaled to their height
# a shrub planted by hand (core/planting.py): one of these, true to the height asked for (Boxthorn02 looks like a small
# tree when shrunk). From PLANTED_SOLID_H m up it has a trunk collider, as a tree; a lower one is driven through
PLANTED_SHRUBS = ("Boxthorn01", "Boxthorn03")
PLANTED_SOLID_H = 1.2
GRASS_SCALE = (0.8, 1.25)
SHRUB_SCALE = (0.2, 1.0)
MIN_FIT = 0.5  # a clump too close to the road is made smaller to clear it, down to this of its smallest scale
# [scenery] grass_density: share of the 1 m samples drawn beyond the roadside band (GRASS_KEEP), and of the far samples
# (process/scenery.py's FAR_SAMPLE of them) past the grass's own band (FAR_KEEP)
GRASS_KEEP = {"sparse": 0.2, "normal": 0.45, "dense": 1.0}
FAR_KEEP = {"sparse": 0.15, "normal": 0.3, "dense": 0.5}
DITCH_KEEP = 0.2  # m beyond a concrete ditch (the whole verge, VERGE m) kept bare as well
WALL_KEEP = 0.35  # m before a wall or a parapet, and behind it, without plants
# Low plants among the grass: herbs, flowers and creepers on open ground; where the sample's canopy height is FLOOR_CHM
# or more (under a crown: the forest floor) mostly the litter of leaves and twigs. Drawn on LOW_KEEP of the grass
# samples beyond the roadside band ([scenery] grass_density), LOW_STEP m from the sample in a direction of its own
# (beside its clump, if any), under the grass's cap after the clumps. Every plant stands square to the ground, as the
# game's do, up to TILT_MAX; a flat one (top under FLAT_TOP) FLAT_LIFT m above it, the others GRASS_SINK m in it.
# palette -> {"open" | "floor": (mesh, weight)}
LOW_MIX = {
    "mediterranean": {
        "open": (("Starwort_01", 0.2), ("Drygrass05", 0.2), ("Flowerplant01", 0.15), ("Sorrel_01", 0.1),
                 ("Willow_01", 0.1), ("WillowFlower_01", 0.1), ("BroomCreeper01", 0.05), ("BroomCreeper02", 0.05),
                 ("BroomCreeper04", 0.05)),
        "floor": (("Dead_Leaves_01", 0.2), ("Dead_Leaves_02", 0.2), ("PlantDebri_01", 0.2), ("Starwort_01", 0.15),
                  ("Sorrel_01", 0.15), ("BranchDebri_01", 0.1)),
    },
    "temperate": {
        "open": (("Starwort_01", 0.2), ("Sorrel_01", 0.2), ("Flowerplant01", 0.15), ("WillowFlower_01", 0.15),
                 ("WillowFlower_02", 0.1), ("Willow_01", 0.1), ("WildGrass03", 0.1)),
        "floor": (("Dead_Leaves_01", 0.25), ("Dead_Leaves_02", 0.2), ("PlantDebri_01", 0.15), ("Sorrel_01", 0.2),
                  ("Starwort_01", 0.2)),
    },
    "boreal": {
        "open": (("Sorrel_01", 0.25), ("WillowFlower_01", 0.2), ("Willow_01", 0.2), ("WildGrass03", 0.2),
                 ("BareBushSweden_02", 0.15)),
        "floor": (("PlantDebri_01", 0.3), ("BranchDebri_01", 0.3), ("Dead_Leaves_01", 0.2),
                  ("Sorrel_01", 0.2)),
    },
}  # fmt: skip
# the boreal forest floor's twigs on a stage of snow: the Swedish ones, with snow painted on them (as SNOWY_TREES)
SNOWY_LOW = {"PlantDebri_01": "SpruceDebriSweden_01", "BranchDebri_01": "SpruceDebriSweden_02"}
LOW_KEEP = {"sparse": 0.1, "normal": 0.25, "dense": 0.4}
LOW_STEP = 0.5
FLOOR_CHM = 2.0
FLAT_TOP = 0.1
FLAT_LIFT = 0.02
GRASS_SINK = 0.02
TILT_MAX = np.radians(50)
TILT_STEP = 0.25  # m either way of a plant the ground's slope is taken over
MAX_GRASS = 9000  # clumps at most, the nearest the road kept (about 30-110 triangles each)
MAX_SHRUBS = 120  # bushes at most (2,000-4,800 triangles, ~0.9 MB of visuals export each); with the grass
# within the builder's [objects] max_decor_bytes (400 MB)
MAX_STONES = 1500
# The builder's config, read for [objects] game_mesh_by_reference (by_reference)
BUILDER_VISUALS = paths.INSTALL_DIR / "builder" / "config" / "visuals.toml"
# Placed by reference, an instance costs the installed stage BYTES_PER_INSTANCE (its component's matrix and cluster
# tree: 130-240 bytes measured, Perafort SS1) instead of its triangles, and the game draws it with the mesh's own
# LODs and impostors: the caps are then for the game's draw cost and the colliders (a trunk per tree), not bytes. The
# grass fades out by 150 m (the builder's [objects] cover_cull_m), so its draw cost is the clumps that near the car,
# not the stage's: enough for every sample a long stage keeps (Perafort SS4, 6 km: 135,000 at grass_density normal).
# Past it they are thinned evenly, not from the far end: the roadside's plants alone are that many on a 20 km stage.
# The trees' cap holds the far ones too ([scenery] far_trees_m: no collider, kept after the near ones)
# The distant trees (DISTANT_M) have a cap of their own ("distant_trees"; the game's own stages have 100,000-120,000
# trees); the trees' cap is the others, and the trunk colliders (the nearest that many within reach).
CAPS_BY_REFERENCE = {"trees": 30000, "distant_trees": 100000, "grass": 400000, "shrub": 3000, "stone": 5000}
BYTES_PER_INSTANCE = 200
# Placed by reference, the trees more than DISTANT_M m from the road's edge are counted apart, with a cap of their own:
# the game draws them with their own LODs as the screen size says, their impostor (7-8 triangles) from about 33-57 m
# (SM_AleppoPine01's LOD2 from a screen size of 0.29, at 90-60 degrees of horizontal view), so they cost the game far
# less than the near ones, which the trees' cap keeps.
DISTANT_M = 30.0  # m


def by_reference(path: Path = BUILDER_VISUALS) -> bool:
    """Whether the builder places the game's meshes by reference ([objects] game_mesh_by_reference = true in its
    config/visuals.toml) rather than copying their triangles into the stage's visuals; False when it cannot be read.
    Read line by line: the builder's TOML is its own (Windows paths with single backslashes), not tomllib's."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    table = None
    for line in lines:
        if m := re.match(r"\s*\[([^\]]+)\]", line):
            table = m.group(1).strip()
        elif table == "objects" and (m := re.match(r"\s*game_mesh_by_reference\s*=\s*(\w+)", line)):
            return m.group(1) == "true"
    return False


def caps(by_ref: bool) -> dict[str, int]:
    """How many trees, grass clumps, bushes and stones at most (the nearest the road kept): CAPS_BY_REFERENCE when the
    builder places them by reference, else MAX_TREES, MAX_GRASS, MAX_SHRUBS, MAX_STONES."""
    if by_ref:
        return dict(CAPS_BY_REFERENCE)
    return {"trees": MAX_TREES, "distant_trees": 0, "grass": MAX_GRASS, "shrub": MAX_SHRUBS, "stone": MAX_STONES}


def tree_template(name: str) -> str:
    return f"acrmg_tree_{name.lower()}"


def conifer_templates() -> dict[str, bool]:
    """Each tree template of the IR -> whether it is a conifer (one of a palette's conifers)."""
    conifers = {n for p in PALETTES.values() for n in p["conifer"]}
    return {tree_template(n): n in conifers for n in TREE_MESHES}


def auto_palette(country: str | None) -> tuple[str, bool]:
    """The palette "auto" draws with in a country, and whether it is the country's (False: DEFAULT_PALETTE, a guess)."""
    known = COUNTRY_PALETTE.get((country or "").upper())
    return (known, True) if known else (DEFAULT_PALETTE, False)


def palette_name(stage: Stage) -> str:
    p = stage.config.scenery.palette
    return auto_palette(stage.config.location.country)[0] if p == "auto" else p


def palette(stage: Stage) -> dict[str, list[str]]:
    """Tree kind -> the meshes it is drawn with: the palette's; the boreal one's spruces snowy on a stage of snow."""
    name = palette_name(stage)
    kinds = PALETTES[name]
    if name != "boreal" or not on_snow(stage):
        return kinds
    return {k: [SNOWY_TREES.get(n, n) for n in names] for k, names in kinds.items()}


def low_mix(stage: Stage) -> dict[str, tuple]:
    """LOW_MIX's part for the stage's palette; the boreal one's twigs snowy on a stage of snow."""
    name = palette_name(stage)
    parts = LOW_MIX.get(name, LOW_MIX["mediterranean"])
    if name != "boreal" or not on_snow(stage):
        return parts
    return {k: tuple((SNOWY_LOW.get(n, n), w) for n, w in mix) for k, mix in parts.items()}


def decor_template(name: str) -> str:
    return f"acrmg_decor_{name.lower()}"


def house_template(name: str) -> str:
    return f"acrmg_house_{name.lower()}"


def pick_house(style: str, length: float, width: float, height: float, rng) -> dict | None:
    """The game house a footprint (length >= width, m; its height, m) is drawn with: of the style's, the nearest in
    plan and height, one of the best three at random, and how it is turned and stretched to fit inside the footprint
    (HOUSE_SCALE; a house that would have to shrink more is not one): {"name", "across" (its x across the footprint's
    length), "sx", "sy" (along the footprint's length and width), "sh"}; None when none fits."""
    prefixes = HOUSE_STYLES.get(style, HOUSE_STYLES["mediterranean"])
    cand = []
    for n, m in HOUSES.items():
        if not n.startswith(prefixes):
            continue
        ex, ey, top = m.ex, m.ey, m.top
        for across, (a, b) in ((False, (ex, ey)), (True, (ey, ex))):
            sx, sy = length / a, width / b
            if min(sx, sy) < HOUSE_SCALE[0]:
                continue  # bigger than the footprint even shrunk
            score = abs(np.log(sx)) + abs(np.log(sy)) + 0.3 * abs(np.log(max(height, 2.5) / top))
            cand.append((score, n, across, sx, sy))
    if not cand:
        return None
    cand.sort()
    best = cand[: min(3, len(cand))]
    score, n, across, sx, sy = best[int(rng.integers(len(best)))]
    if score > 1.2:  # nothing like it (a long shed, a warehouse block): a box of its own size instead
        return None
    top = HOUSES[n].top
    down = lambda v: float(np.floor(v * 1e4) / 1e4)  # noqa: E731 - rounded down: never wider than the footprint
    return {
        "name": n,
        "across": across,
        "sx": down(min(sx, HOUSE_SCALE[1])),
        "sy": down(min(sy, HOUSE_SCALE[1])),
        "sh": round(float(np.clip(max(height, 2.5) / top, *HOUSE_SCALE)), 4),
    }


def _box_ring(c, hx: float, hy: float, yaw: float, step: float = BOX_STEP) -> np.ndarray:
    """Points around a plan rectangle (centre c, half sides hx along the yawed x, hy across) every `step` m."""
    u = np.array([np.cos(yaw), np.sin(yaw)])
    v = np.array([-u[1], u[0]])
    out = []
    for (a, b), (e, f) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
        p0 = c + a * hx * u + b * hy * v
        p1 = c + e * hx * u + f * hy * v
        n = max(2, int(np.ceil(np.hypot(*(p1 - p0)) / step)) + 1)
        out.append(p0 + np.linspace(0, 1, n)[:-1, None] * (p1 - p0))
    return np.vstack(out)


def _ring_clearance(edge: EdgeDistance, c: np.ndarray, hx: np.ndarray, hy: np.ndarray, yaw: np.ndarray,
                    step: float = BOX_STEP) -> np.ndarray:  # fmt: skip
    """The least distance to the road's edge of each plan rectangle's ring (as edge(_box_ring(...)).min() one by one,
    the same points): c (n, 2), hx, hy, yaw (n,). One edge query for them all."""
    if len(c) == 0:
        return np.zeros(0)
    pts, start = _ring_points(c, hx, hy, yaw, step)
    return np.minimum.reduceat(edge(pts), start)


def _on_other_road(on_road, c: np.ndarray, hx: np.ndarray, hy: np.ndarray, yaw: np.ndarray, margin: float):
    """Which plan rectangles (as _ring_clearance's), grown by margin, touch road beyond the route's: on_road(points)
    -> bool, the road found as an area (side roads, junction corners, widenings; drawn as road in the mesh). Their
    centre and their ring every 0.5 m, as fine as that raster."""
    if len(c) == 0:
        return np.zeros(0, bool)
    pts, start = _ring_points(c, hx + margin, hy + margin, yaw, 0.5)
    return np.logical_or.reduceat(on_road(pts), start) | on_road(c)


def _ring_points(c: np.ndarray, hx: np.ndarray, hy: np.ndarray, yaw: np.ndarray, step: float):
    """The points of each rectangle's ring (as _box_ring's), all in one array, and where each ring starts."""
    u = np.column_stack([np.cos(yaw), np.sin(yaw)])
    v = np.column_stack([-u[:, 1], u[:, 0]])
    corners = (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1)))
    p0s, d0s, ks = [], [], []
    for (a, b), (e, f) in corners:
        p0 = c + (a * hx)[:, None] * u + (b * hy)[:, None] * v
        p1 = c + (e * hx)[:, None] * u + (f * hy)[:, None] * v
        k = np.maximum(2, np.ceil(np.hypot(*(p1 - p0).T) / step).astype(int) + 1)
        p0s.append(p0), d0s.append(p1 - p0), ks.append(k)
    k = np.stack(ks, axis=1)  # (n, 4) points per side + 1
    counts = (k - 1).sum(axis=1)  # points per ring
    start = np.r_[0, np.cumsum(counts)[:-1]]
    pts = np.empty((int(counts.sum()), 2))
    at = start.copy()
    for side in range(4):
        for kk in np.unique(k[:, side]):
            sel = np.flatnonzero(k[:, side] == kk)
            t = np.linspace(0, 1, kk)[:-1]
            seg = p0s[side][sel][:, None, :] + t[None, :, None] * d0s[side][sel][:, None, :]
            idx = at[sel][:, None] + np.arange(kk - 1)[None, :]
            pts[idx.ravel()] = seg.reshape(-1, 2)
        at += k[:, side] - 1
    return pts, start


def _tilt(ge: np.ndarray, gn: np.ndarray, q: np.ndarray, most: float = TILT_MAX) -> np.ndarray:
    """Turns q ((n, 4) x, y, z, w) on to the slope: up turned to the ground's normal, for its rise ge east and gn north
    (m per m; at most `most` from the vertical). IR: x east, y up, z south, so the normal is (-ge, 1, gn)."""
    n = np.column_stack([-ge, np.ones_like(ge), gn])
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    cos_most = np.cos(most)
    steep = n[:, 1] < cos_most  # past `most`: the same direction, `most` from the vertical
    if steep.any():
        side = n[steep][:, [0, 2]] / np.linalg.norm(n[steep][:, [0, 2]], axis=1, keepdims=True) * np.sin(most)
        n[steep] = np.column_stack([side[:, 0], np.full(len(side), cos_most), side[:, 1]])
    # the shortest turn from up (0, 1, 0) to n: axis up x n = (n_z, 0, -n_x), w 1 + n_y
    t = np.column_stack([n[:, 2], np.zeros(len(n)), -n[:, 0], 1.0 + n[:, 1]])
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    ax, ay, az, aw = t.T
    bx, by, bz, bw = np.asarray(q, float).T
    out = np.column_stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                           aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz])  # fmt: skip
    return np.round(out, 6) + 0.0


def _rng(*v: float) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32(np.round(np.asarray(v, float), 2).tobytes()))


def _unit(x: np.ndarray, y: np.ndarray, salt: int) -> np.ndarray:
    """A number in [0, 1) for each plan point (cm) and salt: the same for a point wherever it is in the list, as
    _rng is, for many points at once (a splitmix64 hash)."""
    with np.errstate(over="ignore"):
        h = np.round(np.asarray(x, float) * 100).astype(np.int64).view(np.uint64) * np.uint64(0x9E3779B97F4A7C15)
        h ^= np.round(np.asarray(y, float) * 100).astype(np.int64).view(np.uint64) * np.uint64(0xC2B2AE3D27D4EB4F)
        h ^= np.uint64(salt * 0x165667B19E3779F9 & 0xFFFFFFFFFFFFFFFF)
        for sh, mul in ((30, 0xBF58476D1CE4E5B9), (27, 0x94D049BB133111EB)):
            h ^= h >> np.uint64(sh)
            h *= np.uint64(mul)
        h ^= h >> np.uint64(31)
    return (h >> np.uint64(11)).astype(np.float64) / float(1 << 53)


def pick_mesh(kinds: dict[str, list[str]], kind: str, height: float, crown_r: float, rng) -> str:
    """The mesh a tree is drawn with: of its kind's, the nearest in height (and less so in crown), one of the best
    three at random."""
    names = kinds.get(kind) or kinds["broadleaf"]
    score = []
    for n in names:
        m = TREE_MESHES[n]
        h, hx, hy = m.height, m.hx, m.hy
        sc = height / h
        r = max(hx, hy) * sc
        score.append(abs(np.log(sc)) + 0.5 * abs(np.log(max(r, 0.3) / max(crown_r, 0.3))))
    best = [names[i] for i in np.argsort(score)[:3]]
    return best[int(rng.integers(len(best)))]


def fit_tree(edge: EdgeDistance, xy, hx: float, hy: float, scale: float, yaw0: float, need: float):
    """(scale, yaw) for a tree whose (plan) box clears the road's edge by `need` m: the yaw tried first, then the
    other YAWS turns (the farthest from the road), then made smaller; None when it would be under MIN_SHRINK."""
    one = (np.array([v], float) for v in (hx, hy, scale, yaw0, need))
    s, yaw, ok = fit_trees(edge, np.asarray(xy, float)[None], *one)
    return (float(s[0]), float(yaw[0])) if ok[0] else None


def fit_trees(edge: EdgeDistance, c: np.ndarray, hx: np.ndarray, hy: np.ndarray, scale: np.ndarray, yaw0: np.ndarray,
              need: np.ndarray):  # fmt: skip
    """fit_tree for many trees (c (n, 2), the rest (n,)), each step one edge query for all the trees still trying:
    (scale, yaw, ok) arrays, ok False where fit_tree gives None."""
    s, yaw = scale.astype(float), yaw0.astype(float)
    ok = _ring_clearance(edge, c, hx * s, hy * s, yaw) >= need
    todo = np.flatnonzero(~ok)
    if len(todo):  # the other turns, the farthest from the road
        yaws = yaw0[todo, None] + np.arange(1, YAWS) * np.pi / YAWS
        r = YAWS - 1
        gaps = _ring_clearance(edge, np.repeat(c[todo], r, axis=0), np.repeat(hx[todo] * s[todo], r),
                               np.repeat(hy[todo] * s[todo], r), yaws.ravel()).reshape(-1, r)  # fmt: skip
        k = np.argmax(gaps, axis=1)
        yaw[todo] = yaws[np.arange(len(todo)), k]
        hit = gaps[np.arange(len(todo)), k] >= need[todo]
        ok[todo[hit]] = True
        todo = todo[~hit]
    if len(todo):  # made smaller about the trunk: its gap grows about linearly as it does
        centre = edge(c[todo])
        todo, centre = todo[centre > need[todo]], centre[centre > need[todo]]
        least = MIN_SHRINK * scale
        for _ in range(4):
            if not len(todo):
                break
            g = _ring_clearance(edge, c[todo], hx[todo] * s[todo], hy[todo] * s[todo], yaw[todo])
            hit = g >= need[todo]
            ok[todo[hit & (s[todo] >= least[todo])]] = True
            s[todo] *= np.where(hit, 1.0, np.maximum(0.0, (centre - need[todo]) / np.maximum(centre - g, 1e-6)) * 0.98)
            go = ~hit & (s[todo] >= least[todo])
            todo, centre = todo[go], centre[go]
        if len(todo):
            g = _ring_clearance(edge, c[todo], hx[todo] * s[todo], hy[todo] * s[todo], yaw[todo])
            ok[todo[(g >= need[todo]) & (s[todo] >= least[todo])]] = True
    return s, yaw, ok


def fit_building(edge: EdgeDistance, b: dict, need: float) -> dict | None:
    """A building piece (centre x, y, length, width, angle) with the strip facing the road taken off until it clears
    the road's edge by `need` m; None when a side would be under BLD_MIN_SIDE."""
    x, y, L, W, a = b["x"], b["y"], b["length"], b["width"], b["angle"]
    u = np.array([np.cos(a), np.sin(a)])
    v = np.array([-u[1], u[0]])
    for _ in range(8):
        c = np.array([x, y])
        ring = _box_ring(c, L / 2, W / 2, a)
        d = edge(ring)
        i = int(np.argmin(d))
        if d[i] >= need:
            return {**b, "x": x, "y": y, "length": L, "width": W}
        cut = need - float(d[i]) + 0.05
        q = ring[i] - c
        pu, pv = q @ u / (L / 2), q @ v / (W / 2)  # which side the closest point is on
        if abs(pu) >= abs(pv):
            L -= cut
            x, y = c + np.sign(pu) * -cut / 2 * u
        else:
            W -= cut
            x, y = c + np.sign(pv) * -cut / 2 * v
        if min(L, W) < BLD_MIN_SIDE:
            return None
    return None


def pick_facade(b: dict, height: float, town: int = -1) -> int | None:
    """The façade colour (export/facades.py) of a building (its whole footprint, before splitting; its height, m;
    town: 1 / 0 the land cover says a town / not, -1 no land cover there), picked by its place; None for a plain box:
    not a town's, or outside FACADE_MIN_H .. FACADE_MAX_H(_TOWN) m high, FACADE_DEPTH deep, FACADE_SLENDER."""
    depth = min(b["length"], b["width"])
    top = FACADE_MAX_H_TOWN if town == 1 else FACADE_MAX_H
    if town == 0 or not FACADE_MIN_H <= height <= top or not FACADE_DEPTH[0] <= depth <= FACADE_DEPTH[1]:
        return None
    if height > FACADE_SLENDER * depth:
        return None
    return int(_rng(b["y"], b["x"], height).integers(FACADE_COLOURS))


def split_building(b: dict, most: float = BLD_MAX_SIDE) -> list[dict]:
    """A building piece (centre x, y, length, width, angle) as equal pieces side by side, none with a side over `most`
    m; the piece itself when it has none."""
    nl, nw = max(1, int(np.ceil(b["length"] / most))), max(1, int(np.ceil(b["width"] / most)))
    if nl == nw == 1:
        return [b]
    a = b["angle"]
    u, v = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
    L, W = b["length"] / nl, b["width"] / nw
    out = []
    for i in range(nl):
        for j in range(nw):
            c = (
                np.array([b["x"], b["y"]])
                + ((i + 0.5) * L - b["length"] / 2) * u
                + ((j + 0.5) * W - b["width"] / 2) * v
            )
            out.append({**b, "x": float(c[0]), "y": float(c[1]), "length": L, "width": W})
    return out


def _cylinder_cone(r0: float, h0: float, r1: float, h1: float, sides: int = 8):
    """A trunk (cylinder r0 x h0) under a crown (cone r1 from h0 to h1): the render prototype of a tree template (the
    builder draws the game's mesh; this is for the previews)."""
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    ring = np.column_stack([np.cos(a), np.zeros(sides), np.sin(a)])
    pos = np.vstack([ring * r0, ring * r0 + [0, h0, 0], ring * r1 + [0, h0, 0], [[0, h1, 0]]])
    tri = []
    for i in range(sides):
        j = (i + 1) % sides
        tri += [(i, sides + j, j), (i, sides + i, sides + j)]  # trunk
        tri += [(2 * sides + i, 3 * sides, 2 * sides + j), (2 * sides + i, 2 * sides + j, 2 * sides)]  # cone, base
    tri = np.array(tri, dtype=np.uint32)
    nrm = pos - np.array([0, h0, 0])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    return pos.astype(np.float32), nrm.astype(np.float32), tri


def _unit_box():
    return box(-0.5, 0.5, 0.0, 1.0, -0.5, 0.5, bottom=False)


def _template(name, shape, game=None):
    return template(name, "acr-map-generator scenery", [shape], game)


def templates(used: set[str]) -> dict:
    out = {}
    for n, m in TREE_MESHES.items():
        path = m.path
        t = tree_template(n)
        if t in used:
            game = game_mesh(path, TREE_LOD)
            shape = collider(t, "cylinder", {"radius": TRUNK[0], "height": TRUNK[1]}, (0.0, TRUNK[1] / 2, 0.0),
                           "sSolidTreeLeafy", "PM_WallWoodTreeTrunks")  # fmt: skip
            out[t] = _template(t, shape, game)
    if BUILDING_TEMPLATE in used:
        shape = collider(BUILDING_TEMPLATE, "box", {"width": 1.0, "height": 1.0, "length": 1.0}, (0.0, 0.5, 0.0),
                       "sConcrete", "PM_WallConcrete")  # fmt: skip
        out[BUILDING_TEMPLATE] = _template(BUILDING_TEMPLATE, shape)
    for k in range(FACADE_COLOURS):  # the same box, drawn with façades (the builder's acr_facade)
        t = facade_template(k)
        if t in used:
            shape = collider(t, "box", {"width": 1.0, "height": 1.0, "length": 1.0}, (0.0, 0.5, 0.0), "sConcrete",
                           "PM_WallConcrete")  # fmt: skip
            out[t] = {"acr_facade": facade_field(k), **_template(t, shape)}
    for n, (path, ex, ey, _z0, top, cx, cy, _tris) in HOUSES.items():
        t = house_template(n)
        if t in used:
            # the mesh's plan centred on the template's origin (its x along x, its y across: the builder's z)
            game = game_mesh(path, HOUSE_LOD, (-cx, 0.0, -cy))
            shape = collider(t, "box", {"width": ex, "height": top, "length": ey}, (0.0, top / 2, 0.0), "sConcrete",
                           "PM_WallConcrete")  # fmt: skip
            out[t] = _template(t, shape, game)
    return out


def decor_templates(paths: dict) -> dict:
    """Templates of the ground cover: a game mesh with no collider ("decor": drawn, driven through; the builder's
    fork extension), with its own materials or the plant's (CoverMesh.material). paths: template -> (package, kind,
    name, top)."""
    out = {}
    for tpl, (path, kind, name, _top) in paths.items():
        off = [0.0, 0.0, 0.0]
        if kind == "stone":
            st = stones()[name]
            off = [-st.cx, 0.0, -st.cy]  # the stone's plan centred on the template's origin
        g = game_mesh(path, position=off)
        if kind == "grass" and GROUND_COVER[name].material:
            g["materials"] = [GROUND_COVER[name].material]
        out[tpl] = template(tpl, f"acr-map-generator scenery ({kind})", [], g, decor=True)
    return out


def load(stage: Stage) -> tuple[list[dict], list[dict]]:
    d = stage.area.data_dir / "scenery"
    try:
        trees = json.loads((d / "trees.json").read_text(encoding="utf-8"))["trees"]
        blds = json.loads((d / "buildings.json").read_text(encoding="utf-8"))["buildings"]
    except (OSError, ValueError, KeyError):
        return [], []
    try:
        by_shape = json.loads((d / "index.json").read_text(encoding="utf-8"))["landcover"] is None
    except (OSError, ValueError, KeyError):
        by_shape = False
    if by_shape:
        if palette_name(stage) in LOW_AS_FOREST:
            trees = low_as_forest(trees)
        trees = as_mapped(trees, class_lookup(stage.area))
    return trees, blds


def as_mapped(trees: list[dict], classes) -> list[dict]:
    """The trees with the kind of the wood they stand in where the land use map says it (land_cover.TREE_KIND): the shape
    hardly tells it, as in a dense wood a broadleaf is as narrow as a conifer. One beside a wood, within WOOD_EDGE m, is
    of it too: an outline runs a little inside the outer crowns. In a mixed wood and away from the woods, the kind stays.
    classes: land_cover.class_lookup's."""
    if not trees or classes is None:
        return trees
    xy = np.array([[t["x"], t["y"]] for t in trees], float)
    at = classes(xy)
    a = np.arange(8) * np.pi / 4
    for r in (WOOD_EDGE / 2, WOOD_EDGE):  # the nearer wood first
        for step in np.column_stack([np.cos(a), np.sin(a)]) * r:
            out = np.flatnonzero(~np.char.startswith(at.astype(str), "forest"))
            near = classes(xy[out] + step)
            wood = np.char.startswith(near.astype(str), "forest")
            at[out[wood]] = near[wood]
    return [{**t, "kind": TREE_KIND[c]} if c in TREE_KIND else t for t, c in zip(trees, at.tolist())]


def low_as_forest(trees: list[dict]) -> list[dict]:
    """The trees with each low one's kind (under SHAPE_MIN_H) from the forest around it: process/scenery.py tells a
    conifer by its shape from that height only and calls every lower one a broadleaf. A conifer as often as the tall
    trees within LOW_REACH m are, times LOW_CONIFERS; one with no tall tree there stays as it is."""
    from scipy.spatial import cKDTree

    if not trees:
        return trees
    xy = np.array([[t["x"], t["y"]] for t in trees])
    tall = np.array([t["height"] >= SHAPE_MIN_H for t in trees])
    if tall.all() or not tall.any():
        return trees
    conifer = np.array([t["kind"] == "conifer" for t in trees])[tall]
    low = np.flatnonzero(~tall)
    share = [conifer[i].mean() if i else 0.0 for i in cKDTree(xy[tall]).query_ball_point(xy[low], LOW_REACH)]
    turn = low[_unit(xy[low, 0], xy[low, 1], LOW_SALT) < np.array(share) * LOW_CONIFERS]
    out = list(trees)
    for i in turn:
        out[i] = {**trees[i], "kind": "conifer"}
    return out


def place(
    stage: Stage,
    trees: list[dict],
    blds: list[dict],
    edge: EdgeDistance,
    along: tuple[float, float],
    by_ref: bool = False,
    town=None,
) -> dict:
    """Which trees and buildings go in, where and how big (plan, working CRS): {"trees": [{x, y, ground, mesh,
    scale, yaw}], "buildings": [{x, y, length, width, angle, top, ground, house, facade}], "left_out": {reason: n}}.
    by_ref: the builder places them by reference (caps). town: process/scenery.town_lookup's answer, or None. A tree
    planted by hand ("planted": True) goes in as it is, wherever it stands along the stage."""
    cfg = stage.config.scenery
    need = max(cfg.clearance_m, SCENERY_CLEARANCE_M) + SAFETY
    kinds = palette(stage)
    style = palette_name(stage)
    out_t, out_b, left = [], [], {"too far": 0, "too close": 0, "outside the stage": 0}
    if not cfg.trees:
        trees = [t for t in trees if t.get("planted")]
    if trees:
        xy = np.array([[t["x"], t["y"]] for t in trees])
        d, m = edge(xy, with_along=True)
        rows = []  # (tree, mesh, scale, yaw, far) in the trees' order
        for t, dd, mm in zip(trees, d, m):
            if not along[0] <= mm <= along[1]:
                left["outside the stage"] += 1
                continue
            if t["height"] < MIN_TREE_H and t["kind"] != "shrub":
                continue
            rng = _rng(t["x"], t["y"])
            if t["kind"] == "shrub":  # planted by hand only (core/planting.py)
                name = PLANTED_SHRUBS[int(rng.integers(len(PLANTED_SHRUBS)))]
                rows.append((t, name, t["height"] / TREE_MESHES[name].height, float(rng.uniform(0, 2 * np.pi)), False))
                continue
            hand = t.get("planted") and t["kind"] in HAND_TREES
            name = t.get("mesh") or pick_mesh(HAND_TREES if hand else kinds, t["kind"], t["height"], t["crown_r"], rng)
            m = TREE_MESHES[name]
            mh, hx, hy = m.height, m.hx, m.hy
            scale = float(np.clip(t["height"] / mh, *SCALE_RANGE))
            yaw = float(rng.uniform(0, 2 * np.pi))
            if t.get("planted"):
                rows.append((t, name, scale, yaw, False))
                continue
            if dd - max(hx, hy) * scale * np.sqrt(2) > cfg.max_distance_m:  # wholly beyond the limit
                if by_ref and dd <= cfg.far_trees_m:  # a far tree: as found, no collider (build_objects)
                    rows.append((t, name, scale, yaw, True))
                else:
                    left["too far"] += 1
                continue
            rows.append((t, name, scale, yaw, False))
        # the near ones cleared of the road all at once (fit_trees: one edge query per step for them all)
        near = [i for i, r in enumerate(rows) if not r[4] and not r[0].get("planted")]
        fits = {}
        if near:
            ext = np.array([(TREE_MESHES[rows[i][1]].hx, TREE_MESHES[rows[i][1]].hy) for i in near])
            s, yaw, ok = fit_trees(edge, np.array([[rows[i][0]["x"], rows[i][0]["y"]] for i in near]), ext[:, 0],
                                   ext[:, 1], np.array([rows[i][2] for i in near]), np.array([rows[i][3] for i in near]),
                                   np.full(len(near), need))  # fmt: skip
            fits = {i: (float(a), float(b)) if k else None for i, a, b, k in zip(near, s, yaw, ok)}
        for i, (t, name, scale, yaw, far) in enumerate(rows):
            fit = (scale, yaw) if far or t.get("planted") else fits[i]
            if fit is None:
                left["too close"] += 1
                continue
            out_t.append({"x": t["x"], "y": t["y"], "ground": t["ground"], "mesh": name, "scale": round(fit[0], 4),
                          "yaw": round(fit[1], 4), "kind": t["kind"], **({"far": True} if far else {}),
                          **({"planted": True} if t.get("planted") else {}),
                          **({"collider": False} if t["kind"] == "shrub" and t["height"] < PLANTED_SOLID_H else {})})  # fmt: skip
    if out_t:
        out_t = _cap_trees(out_t, edge, caps(by_ref), left)
    if cfg.buildings and blds:
        bxy = np.array([[b["x"], b["y"]] for b in blds])
        _, m = edge(bxy, with_along=True)
        towns = town(bxy[:, 0], bxy[:, 1]) if town is not None else np.full(len(blds), -1, np.int8)
        for b, mm, town in zip(blds, m, towns):
            if not along[0] <= mm <= along[1]:
                left["outside the stage"] += 1
                continue
            near = float(edge(_box_ring(np.array([b["x"], b["y"]]), b["length"] / 2, b["width"] / 2, b["angle"])).min())
            if near > cfg.max_distance_m:
                left["too far"] += 1
                continue
            fb = fit_building(edge, b, need)
            if fb is None:
                left["too close"] += 1
                continue
            pieces = split_building(fb)
            facade = pick_facade(fb, b["height"], int(town))
            for p in pieces:  # a game house only for a whole building
                house = (
                    pick_house(style, p["length"], p["width"], b["height"], _rng(b["x"], b["y"]))
                    if len(pieces) == 1
                    else None
                )
                out_b.append({**p, "top": b["ground"] + b["height"], "house": house,
                              "facade": facade if house is None else None})  # fmt: skip
    if out_t and out_b:  # no tree's crown within HOUSE_GAP of a building
        near = _near_buildings(out_t, out_b, HOUSE_GAP) & np.array([not t.get("planted") for t in out_t])
        left["near a building"] = int(near.sum())
        out_t = [t for t, n in zip(out_t, near) if not n]
    return {"trees": out_t, "buildings": out_b, "left_out": left}


def _cap_trees(out_t: list[dict], edge: EdgeDistance, cap: dict[str, int], left: dict) -> list[dict]:
    """The trees placed (in their order) within the caps, the nearest the road's edge kept: with a cap for the distant
    ones (more than DISTANT_M m from the road's edge; "distant": True), up to cap["distant_trees"], the others up to
    cap["trees"]; the trunk colliders for the nearest cap["trees"] of those within reach (the others, and the far ones,
    "collider": False). Without a cap for the distant trees (copied into the visuals), the nearest cap["trees"] of all."""
    gap = edge(np.array([[t["x"], t["y"]] for t in out_t]))
    dist = gap > DISTANT_M if cap["distant_trees"] > 0 else np.zeros(len(out_t), bool)
    keep = np.zeros(len(out_t), bool)
    for sel, n, word in (
        (~dist, cap["trees"], "over the limit"),
        (dist, cap["distant_trees"], "distant over the limit"),
    ):
        idx = np.flatnonzero(sel)
        keep[idx[np.argsort(gap[idx], kind="stable")[:n]]] = True
        if len(idx) > n:
            left[word] = len(idx) - n
    reach = np.flatnonzero(keep & np.array([not t.get("far") for t in out_t]))
    solid = np.zeros(len(out_t), bool)
    solid[reach[np.argsort(gap[reach], kind="stable")[: cap["trees"]]]] = True
    out = []
    for i in np.flatnonzero(keep):
        t = out_t[i]
        if dist[i]:
            t = {**t, "distant": True}
        if not solid[i] and not t.get("far"):
            t = {**t, "collider": False}
        out.append(t)
    return out


def _near_buildings(trees: list[dict], blds: list[dict], gap: float) -> np.ndarray:
    """Per tree (placed: x, y, mesh, scale, yaw): whether its crown's plan box (its mesh's, scaled and turned) comes
    within gap m of a building's (placed: x, y, length, width, angle) rectangle, or holds it."""
    from scipy.spatial import cKDTree

    bc = np.array([[b["x"], b["y"]] for b in blds])
    bh = np.array([[b["length"] / 2, b["width"] / 2] for b in blds])
    ba = np.array([b["angle"] for b in blds])
    reach = np.hypot(bh[:, 0], bh[:, 1]).max()
    ext = np.array([(TREE_MESHES[t["mesh"]].hx, TREE_MESHES[t["mesh"]].hy) for t in trees]) * np.array(
        [[t["scale"]] for t in trees]
    )
    tc = np.array([[t["x"], t["y"]] for t in trees])
    cand = cKDTree(bc).query_ball_point(tc, np.hypot(ext[:, 0], ext[:, 1]) + reach + gap)
    out = np.zeros(len(trees), bool)
    for i, js in enumerate(cand):
        if not js:
            continue
        t = trees[i]
        ring = _box_ring(tc[i], ext[i, 0], ext[i, 1], t["yaw"], 0.5)
        cu, su = np.cos(t["yaw"]), np.sin(t["yaw"])
        for j in js:
            c, s = np.cos(ba[j]), np.sin(ba[j])
            rel = ring - bc[j]
            u, v = rel @ np.array([c, s]), rel @ np.array([-s, c])
            d = np.hypot(np.maximum(np.abs(u) - bh[j, 0], 0), np.maximum(np.abs(v) - bh[j, 1], 0)).min()
            r = bc[j] - tc[i]  # a building under the crown, ringed by it
            inside = abs(r @ np.array([cu, su])) <= ext[i, 0] and abs(r @ np.array([-su, cu])) <= ext[i, 1]
            if d < gap or inside:
                out[i] = True
                break
    return out


def mod_bytes(placed_counts: dict[str, dict[str, int]], by_ref: bool = False) -> dict[str, int]:
    """About how many bytes the trees, houses and ground cover add to the installed stage: {"trees", "houses",
    "ground_cover", "total"}, from how many of each mesh ({"trees" | "houses" | "ground_cover": {mesh name: n}}). The
    builder copies each instance's triangles into the stage's visuals (BYTES_PER_TRIANGLE), or with by_ref places it by
    reference (BYTES_PER_INSTANCE)."""
    if by_ref:
        out = {k: int(sum(v.values()) * BYTES_PER_INSTANCE) for k, v in placed_counts.items()}
        out["total"] = sum(out.values())
        return out
    st = stones()

    def tris(kind: str, name: str) -> int:
        if kind == "houses":
            return HOUSES[name].tris
        if name in GROUND_COVER:
            return GROUND_COVER[name].tris
        if name in st:
            return st[name].tris
        return MESH_TRIS.get(name, 4000)

    out = {k: int(sum(tris(k, n) * c for n, c in v.items()) * BYTES_PER_TRIANGLE) for k, v in placed_counts.items()}
    out["total"] = sum(out.values())
    return out


def mod_bytes_of(instances: list[dict], by_ref: bool = False) -> dict[str, int] | None:
    """mod_bytes from an IR objects block's instances (by their templates' names), for a Stage IR built before
    objects.scenery carried it; None when none of them is a tree, house or ground cover."""
    names = {tree_template(n): ("trees", n) for n in TREE_MESHES}
    names.update({house_template(n): ("houses", n) for n in HOUSES})
    for n in [*GROUND_COVER, *TREE_MESHES, *stones()]:
        names.setdefault(decor_template(n), ("ground_cover", n))
    counts: dict[str, Counter] = {"trees": Counter(), "houses": Counter(), "ground_cover": Counter()}
    for i in instances:
        if i.get("template") in names:
            kind, n = names[i["template"]]
            counts[kind][n] += 1
    return mod_bytes(counts, by_ref) if any(counts.values()) else None


def stones() -> dict:
    """The stones scattered on bare rock: game_assets.STONES (name -> package, extents, bottom, top, centre,
    triangles), with the size each is drawn at (STONE_SIZE); empty until measured."""
    from . import game_assets

    return {n: v for n, v in getattr(game_assets, "STONES", {}).items()
            if v.tris <= STONE_MAX_TRIS and v.top - v.z0 >= 0.08}  # not the flat slabs, nor 1,000 triangles a pebble  # fmt: skip


STONE_SIZE = (0.4, 1.2)  # m: a stone's plan size drawn (its mesh scaled to it)
STONE_MAX_TRIS = 1700


HAND_COVER = {
    "grass": ("grass", ("WildGrass02", "GrassTall_01", "Willow_01"), 2.5, None),
    "dry_grass": ("grass", ("DryStrawGrass_01", "Drygrass05", "Drygrass04"), 2.0, None),
    "tall_grass": ("grass", ("HighGrass_01", "Drygrass07"), 1.2, None),
    "gravel": ("gravel", ("PebblesMerge_00", "PebblesMerge_02"), 9.0, (1.4, 2.4)),
    "stones": ("stone", None, 0.6, (0.15, 0.6)),
}
GRAVEL_MATERIAL = "/Game/Props/Rocks/MI_GreLouGravelScatter"  # as on the game's Loutraki (export/pebbles.py)
GRAVEL_SINK = 0.005


def hand_cover(items: list[dict], edge: EdgeDistance, by_ref: bool = False) -> tuple[dict, dict]:
    """The bushes and patches placed by hand (core/planting.planted_low) as place_cover's pieces:
    ({"grass" | "shrub" | "stone" | "gravel": [{x, y, ground, mesh, yaw, scale}]}, {"on the road": n,
    "over the limit": n}). None of them but gravel on the road: the builder would leave it out. The same items give the
    same pieces at every build."""
    from ..core.planting import LOW
    from .game_assets import STONES

    out = {"grass": [], "shrub": [], "stone": [], "gravel": []}
    left = {"on the road": 0, "over the limit": 0}
    stone_meshes = stones()
    most = caps(by_ref)
    most = {"grass": most["grass"], "shrub": most["shrub"], "stone": most["stone"], "gravel": most["stone"]}
    for item in items:
        kind, size = item["kind"], float(item["size"])
        if kind not in LOW:
            continue
        rng = _rng(item["x"], item["y"])
        selected = item.get("mesh")
        if kind == "bush":
            key, names = "shrub", (selected,) if selected else SHRUBS
            x, y = np.array([item["x"]]), np.array([item["y"]])
        else:
            key, names, per_m2, scales = HAND_COVER[kind]
            names = (selected,) if selected else (names or tuple(stone_meshes))
            if not names:
                continue
            radius = size / 2
            n = max(1, int(round(per_m2 * np.pi * radius**2)))
            k = np.arange(n)
            r = radius * np.sqrt((k + rng.uniform(0.1, 0.9, n)) / n)  # evenly over the disc, not in rings
            a = k * 2.399963 + rng.uniform(0, 2 * np.pi) + rng.uniform(-0.4, 0.4, n)
            x, y = item["x"] + r * np.cos(a), item["y"] + r * np.sin(a)
        n = len(x)
        mesh = rng.integers(len(names), size=n)
        yaw = rng.uniform(0, 2 * np.pi, n)
        u = rng.uniform(0, 1, n)
        if key == "shrub":
            height = np.array([TREE_MESHES[names[i]].height for i in mesh])
            scale = np.clip(size / height, 0.1, SHRUB_SCALE[1])
            half = np.array([max(TREE_MESHES[names[i]].hx, TREE_MESHES[names[i]].hy) for i in mesh])
        elif key == "stone":
            ext = np.array([max(stone_meshes[names[i]].ex, stone_meshes[names[i]].ey) for i in mesh])
            scale = (scales[0] + u * (scales[1] - scales[0])) / np.maximum(ext, 1e-3)
            half = ext / 2
        else:
            table = STONES if key == "gravel" else GROUND_COVER
            rows = np.array([scales or COVER_SCALE.get(names[i], GRASS_SCALE) for i in mesh])
            scale = rows[:, 0] + u * (rows[:, 1] - rows[:, 0])
            half = (
                np.array([max(table[names[i]].ex, table[names[i]].ey) / 2 for i in mesh])
                if key == "gravel"
                else np.array([max(table[names[i]].hx, table[names[i]].hy) for i in mesh])
            )
        ok = np.ones(n, bool) if key == "gravel" else edge(np.column_stack([x, y])) >= half * scale
        left["on the road"] += int((~ok).sum())
        idx = np.flatnonzero(ok)
        room = max(most[key] - len(out[key]), 0)
        left["over the limit"] += max(0, len(idx) - room)
        out[key] += [{"x": float(x[i]), "y": float(y[i]), "ground": np.nan, "mesh": names[mesh[i]],
                      "yaw": round(float(yaw[i]), 4), "scale": round(float(scale[i]), 4)} for i in idx[:room]]  # fmt: skip
    return out, left


def load_cover(stage: Stage) -> dict:
    try:
        return json.loads((stage.area.data_dir / "scenery" / "cover.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def place_cover(
    stage: Stage,
    cover: dict,
    edge: EdgeDistance,
    along: tuple[float, float],
    by_ref: bool = False,
    keep_out=None,
    on_road=None,
    walled=None,
    loose=None,
) -> dict:
    """Grass clumps, low plants, bushes and stones (plan): {"grass" | "shrub" | "stone": [{x, y, ground, mesh, yaw,
    scale}], "zones": {zone: clumps}, "left_out": {reason: n}}. The grass by its zone (the roadside band: _roadside;
    GRASS_MIX, FAR_GRASS), each plant its mesh's scale (COVER_SCALE). Each one's plan box (its mesh's, turned and scaled) clears the road's edge by
    the clearance, and by keep_out(along, side) m where that is more (a ditch: _ditch_keep_out); a clump or low plant
    that does not is made smaller (down to MIN_FIT of its smallest scale), a bush turned or made smaller as a tree,
    else left out. on_road(points) -> bool: the road found as an area (side roads, junction corners, widenings),
    which the mesh draws as road too; a box that comes within the clearance of it is left out. walled(d, along, side)
    -> bool: where a wall or a rock face stands (_walls): no grass there. loose(along) -> bool: where the road is not
    tarmac (its roadside is barer). by_ref: the builder places them by reference (caps)."""
    cfg = stage.config.scenery
    clearance = max(cfg.clearance_m, SCENERY_CLEARANCE_M) + SAFETY
    style = palette_name(stage)
    zones = ("edge", "near", "mid", "far")
    out = {"grass": [], "shrub": [], "stone": [], "zones": dict.fromkeys(zones, 0),
           "left_out": {"too close": 0, "on a side road": 0, "over the limit": 0}}  # fmt: skip
    if not cfg.ground_cover or not cover:
        return out
    band = min(cfg.max_distance_m, cfg.cover_band_m)
    mixes = GRASS_MIX.get(style, GRASS_MIX["mediterranean"])
    far = FAR_GRASS.get(style, FAR_GRASS["mediterranean"])
    dens = cfg.grass_density if cfg.grass_density in GRASS_KEEP else "normal"
    stone_meshes = stones()
    grass = np.asarray(cover.get("grass", []), float).reshape(-1, 4)
    if len(grass):
        far_off = edge(grass[:, :2]) > EDGE_M
        band_pts = _roadside(grass, edge, style, ROADSIDE_KEEP[dens], loose)
        grass = grass[far_off]
        low = _low_points(grass, LOW_KEEP[dens])
        grass = np.vstack([band_pts, grass])
    else:
        low = grass
    for kind, pts in (("grass", grass), ("low", low), ("stone", cover.get("stone", [])),
                      ("shrub", cover.get("shrub", []))):  # fmt: skip
        if not len(pts) or (kind == "stone" and not stone_meshes):
            continue
        q = np.asarray(pts, float)
        d, m, side = edge(q[:, :2], with_along=True, with_side=True)
        need = np.full(len(q), clearance)
        if keep_out is not None:
            need = np.maximum(need, keep_out(m, side))
        lim = cfg.max_distance_m if kind in ("grass", "shrub") else band
        ok = (along[0] <= m) & (m <= along[1]) & (d <= lim) & (d >= need)
        if kind == "low":  # none moved into the roadside band: it has its own
            ok &= d > EDGE_M
        if walled is not None and kind in ("grass", "low"):
            ok &= ~walled(d, m, side)
        zone = np.select([d <= EDGE_M, d <= NEAR_M, d <= band], [0, 1, 2], 3)
        if kind == "grass":  # thinned: grass_density, per zone (the roadside band is already)
            keep = np.array([1.0, GRASS_KEEP[dens], GRASS_KEEP[dens], FAR_KEEP[dens]])[zone]
            ok &= _unit(q[:, 0], q[:, 1], 99) < keep
        q, d, need, zone = q[ok], d[ok], need[ok], zone[ok]
        x, y = q[:, 0], q[:, 1]
        salt = len(kind)
        yaw = _unit(x, y, salt) * 2 * np.pi
        u_mesh, u_scale = _unit(x, y, salt + 100), _unit(x, y, salt + 200)
        lo = None
        if kind in ("grass", "low"):
            if kind == "grass":
                parts = {z: mixes[z] for z in zones[1:3]} | {"far": ((far[0], 1.0),)}
                where = {z: zone == i for i, z in enumerate(zones) if i}
                nearest = 0.0
                for to, mix in ROADSIDE_MIX.get(style, ROADSIDE_MIX["mediterranean"]):
                    parts[to], where[to] = mix, (zone == 0) & (d > nearest) & (d <= to)
                    nearest = to
            else:
                parts = low_mix(stage)
                floor = q[:, 3] >= FLOOR_CHM
                where = {"open": ~floor, "floor": floor}
            mesh_names = list(dict.fromkeys(n for part in parts.values() for n, _ in part))
            mesh = np.zeros(len(q), int)
            for part, sel in where.items():
                pn, pw = [n for n, _ in parts[part]], np.array([v for _, v in parts[part]])
                pick = np.minimum(np.searchsorted(np.cumsum(pw) / pw.sum(), u_mesh[sel], side="right"), len(pn) - 1)
                mesh[sel] = np.array([mesh_names.index(n) for n in pn])[pick]
            ext = np.array([(GROUND_COVER[n].hx, GROUND_COVER[n].hy) for n in mesh_names])[mesh]
            rng = np.array([COVER_SCALE.get(n, GRASS_SCALE) for n in mesh_names])[mesh]
            if kind == "grass":
                rng[zone == 3] = far[1:]
                small = (zone == 0) & ~np.isin(np.array(mesh_names)[mesh], list(ROADSIDE_OWN))
                rng[small] = np.interp(d[small], *ROADSIDE_SCALE)[:, None] * ROADSIDE_VARY
            lo = rng[:, 0]
            s = lo + u_scale * (rng[:, 1] - lo)
        elif kind == "stone":
            mesh_names = list(stone_meshes)
            mesh = np.minimum((u_mesh * len(mesh_names)).astype(int), len(mesh_names) - 1)
            ext = np.array([stone_meshes[n][1:3] for n in mesh_names])[mesh] / 2
            s = (STONE_SIZE[0] + u_scale * (STONE_SIZE[1] - STONE_SIZE[0])) / np.maximum(ext.max(axis=1) * 2, 1e-3)
        else:
            mesh_names = list(SHRUBS)
            mesh = np.minimum((u_mesh * len(SHRUBS)).astype(int), len(SHRUBS) - 1)
            ext = np.array([(TREE_MESHES[n].hx, TREE_MESHES[n].hy) for n in SHRUBS])[mesh]
            mh = np.array([TREE_MESHES[n].height for n in SHRUBS])[mesh]
            s = np.clip(np.maximum(q[:, 3], SHRUB_MIN_H) / mh, *SHRUB_SCALE)
        # the box clears the road at the yaw drawn: one query for them all (a clump at 0.5 m, a bush as a tree)
        step = BOX_STEP if kind == "shrub" else 0.5
        clear = _ring_clearance(edge, q[:, :2], ext[:, 0] * s, ext[:, 1] * s, yaw, step)
        fine = clear >= need
        if lo is not None:  # a clump too close made smaller: its box's reach towards the road shrinks with it
            reach = (d - clear) / s
            t = ~fine & (reach > 1e-6)
            s2 = np.where(t, (d - need) / np.where(t, reach, 1.0) * 0.97, s)
            t &= s2 >= MIN_FIT * lo
            if t.any():
                c2 = _ring_clearance(edge, q[t, :2], ext[t, 0] * s2[t], ext[t, 1] * s2[t], yaw[t], step)
                fit = np.flatnonzero(t)[c2 >= need[t]]
                s[fit], fine[fit] = s2[fit], True
        elif kind == "shrub" and not fine.all():  # turned or made smaller, as a tree
            f = np.flatnonzero(~fine)
            s2, y2, ok2 = fit_trees(edge, q[f, :2], ext[f, 0], ext[f, 1], s[f], yaw[f], need[f])
            f = f[ok2]
            s[f], yaw[f], fine[f] = s2[ok2], y2[ok2], True
        out["left_out"]["too close"] += int((~fine).sum())
        if on_road is not None and fine.any():  # nor on a side road's asphalt (nor within the clearance of it)
            f = np.flatnonzero(fine)
            hit = _on_other_road(on_road, q[f, :2], ext[f, 0] * s[f], ext[f, 1] * s[f], yaw[f], clearance)
            fine[f[hit]] = False
            out["left_out"]["on a side road"] += int(hit.sum())
        idx = np.flatnonzero(fine)
        key = "grass" if kind == "low" else kind  # the low plants drawn as grass, under its cap after the clumps
        cap = caps(by_ref)[key] - len(out[key])
        out["left_out"]["over the limit"] += max(0, len(idx) - cap)
        if by_ref and key == "grass" and len(idx) > cap:  # thinned evenly: the same share of every zone
            idx = idx[np.argsort(_unit(x[idx], y[idx], 96), kind="stable")[: max(cap, 0)]]
        idx = idx[np.argsort(d[idx], kind="stable")[: max(cap, 0)]]
        if kind == "grass":
            for i, z in enumerate(zones):
                out["zones"][z] = int((zone[idx] == i).sum())
        out[key] += [{"x": float(q[i, 0]), "y": float(q[i, 1]), "ground": float(q[i, 2]),
                      "mesh": mesh_names[mesh[i]], "yaw": round(float(yaw[i]), 4), "scale": round(float(s[i]), 4)}
                     for i in idx]  # fmt: skip
    return out


def _roadside(grass: np.ndarray, edge: EdgeDistance, style: str, share: float, loose=None) -> np.ndarray:
    """The roadside band's plants ((n, 4) as the grass samples: x, y, ground, canopy height), out to EDGE_M from the
    road's edge: a lattice of ROADSIDE_STEP m along both sides, jittered, thinned to share of ROADSIDE_PER_M2, kept
    where a grass sample lies within ROADSIDE_REACH m (open ground), whose ground and canopy height they take.
    loose(along) -> bool: not tarmac."""
    from scipy.spatial import cKDTree

    k = max(1, round(ROADSIDE_STEP / EDGE_STEP))
    p, tan, t = edge.p[::k], edge.tan[::k], edge.t[::k]
    tan = tan / np.maximum(np.linalg.norm(tan, axis=1, keepdims=True), 1e-9)
    turn = np.gradient(np.unwrap(np.arctan2(tan[:, 1], tan[:, 0])), t) if len(t) > 2 else np.zeros(len(t))
    rows = np.arange(ROADSIDE_STEP / 2, EDGE_M, ROADSIDE_STEP)
    per_m2 = ROADSIDE_PER_M2.get(style, ROADSIDE_PER_M2["mediterranean"])
    out = []
    for side, half in ((1, edge.hl[::k]), (-1, edge.hr[::k])):
        i, r = (v.ravel() for v in np.meshgrid(np.arange(len(p)), rows, indexing="ij"))
        key = p[i] + (side * r)[:, None] * 7.0  # a number per lattice point, the same at every build of the line
        ju, jv = _unit(key[:, 0], key[:, 1], 7) - 0.5, _unit(key[:, 0], key[:, 1], 8) - 0.5
        off = half[i] + r + jv * ROADSIDE_STEP
        q = p[i] + tan[i] * (ju * ROADSIDE_STEP)[:, None]
        q = q + np.column_stack([-tan[i, 1], tan[i, 0]]) * (side * off)[:, None]
        # the lattice is wider on the outside of a bend and closer on the inside: its density made good
        room = np.clip(1 - side * turn[i] * off, 0.0, 2.0)
        d, m, s = edge(q, with_along=True, with_side=True)
        ok = (s == side) & (np.abs(m - t[i]) < 2.0 + off) & (d > 0) & (d <= EDGE_M)
        slack = np.zeros(len(q), bool) if loose is None else np.asarray(loose(m), bool)
        want = np.zeros(len(q))
        for kind, sel in (("tarmac", ~slack), ("loose", slack)):
            upto, n = np.array(per_m2[kind]).T
            want[sel] = n[np.minimum(np.searchsorted(upto, d[sel]), len(n) - 1)]
        ok &= _unit(key[:, 0], key[:, 1], 9) < want * share * room * ROADSIDE_STEP**2
        out.append(q[ok])
    q = np.vstack(out)
    if not len(q):
        return np.zeros((0, 4))
    far, j = cKDTree(grass[:, :2]).query(q)
    near = far <= ROADSIDE_REACH
    return np.column_stack([q[near], grass[j[near], 2:4]])


def _road_areas(stage: Stage):
    """on_road(points (n, 2) projected E, N) -> bool from the surface step's road labels (process/surface.py), as
    the mesh draws road beyond the route's band; None without them."""
    from ..process.surface import SurfaceLabels

    labels = SurfaceLabels(stage.area)
    if not labels.ok:
        return None
    return lambda p: labels.label_at(p[:, 0], p[:, 1]) > 0


def _drawn_roads(road_mesh, edge: EdgeDistance):
    """on_road(points) -> bool from the road as the mesh has it (side roads, junctions, widenings), the route's own
    road left out: its edge is measured (EdgeDistance). The road found as an area (_road_areas) reaches over the verge
    in places where the mesh draws ground, and would leave the roadside bare there."""

    def on_road(p):
        out = edge(p) > SAFETY
        out[out] = ~np.isnan(road_mesh.height(p[out], 0.0))
        return out

    return on_road


def _ditch_keep_out(plan):
    """keep_out for place_cover from the roadside plan (export/roadside.py Plan), by how far along the centre line and
    the side (+1 left): along a ditch lined with concrete the whole verge (VERGE m, the ditch and its lining) and
    DITCH_KEEP m more kept bare, along a gravel one the verge; an earth ditch is ground like the rest, and grown over
    as the game's are. None without ditches to keep out of."""
    if plan is None or not plan.ditch_depth:
        return None
    from .terrain_mesh import VERGE

    w = {}
    for k in ("left", "right"):
        dug = np.asarray(plan.ditch_depth[k]) > 0
        fin = getattr(plan, "ditch_finish", {}).get(k, np.full(len(dug), None, dtype=object))
        w[k] = np.where(dug, np.where(fin == "earth", 0.0, np.where(fin == "gravel", VERGE, VERGE + DITCH_KEEP)), 0.0)
    if not any(v.any() for v in w.values()):
        return None

    def keep_out(m, side):
        return np.where(np.asarray(side) > 0, np.interp(m, plan.s, w["left"]), np.interp(m, plan.s, w["right"]))

    return keep_out


def _walls(plan):
    """walled for place_cover from the roadside plan: where a retaining wall, a parapet, concrete blocks or a rock face stand, with
    WALL_KEEP m on either side (a rock face: all the roadside band behind its foot); None without any."""
    if plan is None:
        return None
    from .concrete_blocks import THICK
    from .roadside import PARAPET_FOOT, PARAPET_THICK, WALL_FOOT, WALL_THICK

    spans = []  # (from, to) m beyond the edge, whether it stands there per sample, per side
    for name, lo, hi in (("wall_height", WALL_FOOT, WALL_FOOT + WALL_THICK + WALL_KEEP),
                         ("parapet", PARAPET_FOOT, PARAPET_FOOT + PARAPET_THICK + WALL_KEEP),
                         ("blocks", PARAPET_FOOT, PARAPET_FOOT + THICK + WALL_KEEP),
                         ("rockface", WALL_FOOT, max(EDGE_M, WALL_FOOT + WALL_KEEP))):  # fmt: skip
        on = {k: np.asarray(v) > 0 for k, v in (getattr(plan, name, None) or {}).items()}
        if any(v.any() for v in on.values()):
            spans.append((lo - WALL_KEEP, hi, on))
    if not spans:
        return None

    def walled(d, m, side):
        i = np.clip(np.searchsorted(plan.s, m), 0, len(plan.s) - 1)
        out = np.zeros(len(d), bool)
        for lo, hi, on in spans:
            for k, sd in (("left", 1), ("right", -1)):
                if k in on:
                    out |= (side == sd) & on[k][i] & (d >= lo) & (d <= hi)
        return out

    return walled


def _lattice(edge: EdgeDistance, reach: float, step: float, salt: int) -> np.ndarray:
    """Plan points (n, 2) of a lattice of step m, jittered, over all the ground within reach m of the road's edge and
    some more; the same points at every build of the line (the lattice is the CRS's own)."""
    near = edge.p[:: max(1, round(10.0 / EDGE_STEP))]
    r = int(np.ceil((reach + 10.0 + float(max(edge.hl.max(), edge.hr.max()))) / step))
    k = np.arange(-r, r + 1)
    di, dj = (v.ravel() for v in np.meshgrid(k, k, indexing="ij"))
    round_ = np.hypot(di, dj) <= r + 1
    di, dj = di[round_], dj[round_]
    cells = np.zeros(0, np.int64)
    base = np.unique(np.floor(near / step).astype(np.int64), axis=0)
    lo = base.min(axis=0) - r
    wide = int(base[:, 1].max() - lo[1]) + r + 1
    for part in np.array_split(base, max(1, len(base) // 64)):  # by parts: a long stage's in one would be many millions
        i, j = part[:, :1] + di - lo[0], part[:, 1:] + dj - lo[1]
        cells = np.union1d(cells, (i * wide + j).ravel())
    p = (np.column_stack([cells // wide, cells % wide]) + lo + 0.5) * step
    return p + FIELD_JITTER * step * (
        np.column_stack([_unit(p[:, 0], p[:, 1], salt), _unit(p[:, 0], p[:, 1], salt + 1)]) - 0.5
    )


def _off_buildings(p: np.ndarray, blds: list[dict], room: np.ndarray) -> np.ndarray:
    """Which plan points are at least room m from every building's footprint (its box)."""
    from scipy.spatial import cKDTree

    out = np.ones(len(p), bool)
    if not len(p) or not blds:
        return out
    tree, most = cKDTree(p), float(room.max())
    for b in blds:
        i = np.array(tree.query_ball_point([b["x"], b["y"]], np.hypot(b["length"], b["width"]) / 2 + most), int)
        if len(i):
            c, s = np.cos(b["angle"]), np.sin(b["angle"])
            d = p[i] - (b["x"], b["y"])
            u, v = np.abs(d[:, 0] * c + d[:, 1] * s), np.abs(d[:, 1] * c - d[:, 0] * s)
            gap = np.hypot(np.maximum(u - b["length"] / 2, 0), np.maximum(v - b["width"] / 2, 0))
            out[i] &= gap >= room[i]
    return out


def _away(edge: EdgeDistance, p: np.ndarray, by: np.ndarray) -> np.ndarray:
    """The plan points, each moved by m (none under 0) straight away from the road."""
    e = 0.05
    out = np.column_stack([edge(p + step) - edge(p - step) for step in ((e, 0.0), (0.0, e))])
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)
    return p + out * np.maximum(by, 0.0)[:, None]


def fields_filled(stage: Stage) -> list[str]:
    """The kinds of FIELDS turned on."""
    cfg = stage.config.scenery
    return [k for k in FIELDS if cfg.enabled and cfg.ground_cover and getattr(cfg, f"fill_{k}_fields")]


def place_fields(
    stage: Stage,
    classes,
    edge: EdgeDistance,
    along: tuple[float, float],
    height,
    room: int,
    buildings: list[dict] = (),
    keep_out=None,
    on_road=None,
    walled=None,
) -> dict:
    """The fields' grass (plan): {"grass": [as place_cover's], "fields": {kind: plants}, "over the limit": n}, for the
    kinds of FIELDS turned on. classes(points) -> the ground's class (export/land_cover.class_lookup); height(x, y) ->
    the ground there as built (NaN: none). Patches where the ground is the field's under all of the patch and near enough
    a plane, single clumps on what they leave bare. All of it beyond the roadside band (EDGE_M), or up to the clearance
    from the road's edge with fields_to_road (among the band's own small plants), out of the lined ditches (keep_out)
    and the walls (walled, as place_cover's), off the side roads (on_road) and the buildings. room: how many plants at most, thinned evenly
    past that."""
    from scipy.spatial import cKDTree

    cfg = stage.config.scenery
    reach = min(cfg.max_distance_m, FIELD_REACH)
    clearance = max(cfg.clearance_m, SCENERY_CLEARANCE_M) + SAFETY
    nearest = clearance if cfg.fields_to_road else EDGE_M
    turn = np.arange(8) * np.pi / 4
    cos, sin = np.cos(turn), np.sin(turn)
    parts = []  # (kind, mesh, x y, yaw, scale, ground, distance), arrays but the first two
    for n, kind in enumerate(FIELDS):
        if kind not in fields_filled(stage):
            continue
        names, patch, step, single = FIELDS[kind]
        done = np.zeros((0, 2))
        for mesh, gap in ((patch, step), (single, FIELD_STEP)):
            m, salt = GROUND_COVER[mesh], 300 + 10 * n + 5 * (mesh == single)
            p = _lattice(edge, reach, gap, salt)
            if mesh == single and not cfg.fields_to_road:
                p = p[_unit(p[:, 0], p[:, 1], salt + 4) < FIELD_KEEP]
            p = p[np.isin(classes(p), names)]
            d, at, side = edge(p, with_along=True, with_side=True)
            if mesh == single and cfg.fields_to_road:  # beside the road, where they are small, all of them
                kept = (d < EDGE_M) | (_unit(p[:, 0], p[:, 1], salt + 4) < FIELD_KEEP)
                p, d, at, side = p[kept], d[kept], at[kept], side[kept]
            if mesh == single and len(done):  # where no patch lies; beside the road, where none reaches
                big = GROUND_COVER[patch]
                bare = cKDTree(done).query(p)[0] > np.where(d < EDGE_M, min(big.hx, big.hy), step)
                p, d, at, side = p[bare], d[bare], at[bare], side[bare]
            need = np.full(len(p), nearest)
            if keep_out is not None:
                need = np.maximum(need, keep_out(at, side))
            ok = (along[0] <= at) & (at <= along[1]) & (d <= reach) & (d > need)
            p, d, need, at, side = p[ok], d[ok], need[ok], at[ok], side[ok]
            lo, hi = FIELD_SCALE if mesh == patch else COVER_SCALE.get(mesh, GRASS_SCALE)
            s = lo + _unit(p[:, 0], p[:, 1], salt + 2) * (hi - lo)
            if mesh == single and cfg.fields_to_road:  # to clear the road whichever way turned:
                size = np.hypot(m.hx, m.hy)
                if cfg.fields_smaller_by_road:  # smaller the nearer it
                    s = np.where(d < EDGE_M, np.clip((d - need) / size, MIN_FIT * lo, s), s)
                else:  # their own size, moved away from it
                    p = _away(edge, p, np.where(d < EDGE_M, need + size * s - d, 0.0))
                    d, at, side = edge(p, with_along=True, with_side=True)
                    ok = np.isin(classes(p), names)
                    p, d, need, at, side, s = p[ok], d[ok], need[ok], at[ok], side[ok], s[ok]
            yaw = _unit(p[:, 0], p[:, 1], salt + 3) * 2 * np.pi
            z = height(p[:, 0], p[:, 1])
            ok = np.isfinite(z)
            if mesh == patch:
                r = FIELD_ROUND * max(m.hx, m.hy) * s[:, None]
                x, y = p[:, :1] + r * cos, p[:, 1:] + r * sin
                ok &= np.isin(classes(np.column_stack([x.ravel(), y.ravel()])), names).reshape(x.shape).all(axis=1)
                off = height(x.ravel(), y.ravel()).reshape(x.shape) - z[:, None]
                plane = (off * cos).mean(axis=1)[:, None] * 2 * cos + (off * sin).mean(axis=1)[:, None] * 2 * sin
                ok &= np.nan_to_num(np.abs(off - plane), nan=np.inf).max(axis=1, initial=0.0) <= FIELD_ROUGH
            hx, hy = m.hx * s, m.hy * s
            ok &= _off_buildings(p, buildings, np.maximum(hx, hy) + 0.5)
            f = np.flatnonzero(ok)
            f = f[_ring_clearance(edge, p[f], hx[f], hy[f], yaw[f], 0.5) >= need[f]]
            if on_road is not None and len(f):
                f = f[~_on_other_road(on_road, p[f], hx[f], hy[f], yaw[f], clearance)]
            if walled is not None and cfg.fields_to_road and len(f):
                pts, start = _ring_points(p[f], hx[f], hy[f], yaw[f], 0.5)
                hit = walled(*edge(pts, with_along=True, with_side=True))
                f = f[~(np.logical_or.reduceat(hit, start) | walled(d[f], at[f], side[f]))]
            if mesh == patch:
                done = p[f]
            parts.append((kind, mesh, p[f], yaw[f], s[f], z[f], d[f]))
    out = {"grass": [], "fields": {}, "over the limit": 0}
    if not parts:
        return out
    size = [len(v[2]) for v in parts]
    which = np.repeat(np.arange(len(parts)), size)
    p, yaw, s, z, d = (np.concatenate([v[i] for v in parts]) for i in range(2, 7))
    idx = np.arange(len(p))
    room = max(room, 0)
    if len(idx) > room:
        out["over the limit"] = len(idx) - room
        idx = np.argsort(_unit(p[:, 0], p[:, 1], 95), kind="stable")[:room]
    idx = idx[np.argsort(d[idx], kind="stable")]
    for i in idx.tolist():
        kind, mesh = parts[which[i]][:2]
        out["fields"][kind] = out["fields"].get(kind, 0) + 1
        out["grass"].append({"x": float(p[i, 0]), "y": float(p[i, 1]), "ground": float(z[i]), "mesh": mesh,
                             "yaw": round(float(yaw[i]), 4), "scale": round(float(s[i]), 4)})  # fmt: skip
    return out


def _in_filled_fields(grass: list[dict], classes, edge: EdgeDistance, kinds: list[str], reach: float, band: float):
    """Which of place_cover's clumps the fields' own grass stands for: in a ripe field all beyond the verge (they are
    green), in a green one those past cover_band_m (the sparse far ones)."""
    p = np.array([(c["x"], c["y"]) for c in grass]).reshape(-1, 2)
    d, name = edge(p), classes(p)
    out = np.zeros(len(p), bool)
    for kind in kinds:
        out |= np.isin(name, FIELDS[kind][0]) & (d > (EDGE_M + FIELD_VERGE if kind == "ripe" else band)) & (d <= reach)
    return out


def _low_points(grass: list, share: float) -> np.ndarray:
    """The low plants' points (LOW_MIX; (n, 4) as the grass samples): share of the grass samples, each moved LOW_STEP
    m in a direction of its own; the sample's ground and canopy height kept (the export reads the ground again)."""
    q = np.asarray(grass, float).reshape(-1, 4)
    q = q[_unit(q[:, 0], q[:, 1], 98) < share].copy()
    a = _unit(q[:, 0], q[:, 1], 97) * 2 * np.pi
    q[:, 0] += LOW_STEP * np.cos(a)
    q[:, 1] += LOW_STEP * np.sin(a)
    return q


def _without_excluded_trees(stage: Stage, trees: list[dict]) -> tuple[list[dict], int]:
    """Filter automatically detected tree bases against the stage's saved WGS84 exclusion polygons."""
    polygons = stage.config.scenery.tree_exclusions
    if not trees or not polygons:
        return trees, 0

    from pyproj import CRS, Transformer

    crs = CRS.from_user_input(stage.area.crs)
    project = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    edge_tolerance = 0.05 if not crs.is_geographic else 5e-7
    xy = np.array([[t["x"], t["y"]] for t in trees], dtype=float)
    excluded = np.zeros(len(trees), dtype=bool)
    for ring in polygons:
        lon, lat = zip(*ring)
        px, py = project.transform(lon, lat)
        poly = np.column_stack((px, py))
        inside = np.zeros(len(trees), dtype=bool)
        on_boundary = np.zeros(len(trees), dtype=bool)
        x, y = xy[:, 0], xy[:, 1]
        for i in range(len(poly)):
            x1, y1 = poly[i - 1]
            x2, y2 = poly[i]
            crosses = (y1 > y) != (y2 > y)
            x_at = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-30) + x1
            inside ^= crosses & (x < x_at)
            dx, dy = x2 - x1, y2 - y1
            u = np.clip(((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy + 1e-30), 0.0, 1.0)
            on_edge = (x - (x1 + u * dx)) ** 2 + (y - (y1 + u * dy)) ** 2 <= edge_tolerance**2
            on_boundary |= on_edge
        excluded |= inside | on_boundary
    if not excluded.any():
        return trees, 0
    return [tree for tree, omit in zip(trees, excluded) if not omit], int(excluded.sum())


def build_objects(stage: Stage, ground: Ground, cl: np.ndarray, hw, origin: tuple[float, float], s0: float, s1: float,
                  roadside=None, mesh=None, loose=None, road_mesh=None):  # fmt: skip
    """The IR `objects` block of the trees and buildings (None when there are none), the render prototypes
    (template -> (positions, normals, triangles, material)) and what was placed (plan; for the preview). roadside:
    the roadside plan (export/roadside.py), whose lined ditches and walls the ground cover keeps out of. mesh: the
    ground as it is built (mesh_ground.MeshGround), which the grass stands on, in the ditches too (None: ground).
    loose(along) -> bool: where the road is not tarmac (place_cover). road_mesh: mesh's road alone (a MeshGround too),
    which the ground cover keeps off; without it, off the road found in the imagery and the points (_road_areas)."""
    on = stage.config.scenery.enabled  # off: the trees planted by hand only
    trees, blds = load(stage) if on else ([], [])
    trees, excluded_trees = _without_excluded_trees(stage, trees)
    cover_pts = load_cover(stage) if on else {}
    by_ref = by_reference()
    filled = fields_filled(stage) if by_ref else []  # copied into the visuals, there is no room for them
    classes = class_lookup(stage.area) if filled else None
    found = bool(trees or blds or any(cover_pts.get(k) for k in ("grass", "shrub", "stone")) or classes)
    by_hand = planted(stage)
    low_by_hand = planted_low(stage)
    if not found and not by_hand and not low_by_hand:
        return None, {}, None
    if by_hand:  # on the ground as it is there; none beyond the terrain
        g = ground.sample(np.array([t["x"] for t in by_hand]), np.array([t["y"] for t in by_hand]))
        trees = trees + [{**t, "ground": float(z)} for t, z in zip(by_hand, g) if np.isfinite(z)]
    cfg = stage.config.scenery
    edge = EdgeDistance(cl, hw)
    along = (s0 - cfg.max_distance_m, s1 + cfg.max_distance_m)
    placed = place(stage, trees, blds, edge, along, by_ref, town_lookup(stage) if blds else None)
    if excluded_trees:
        placed["left_out"]["excluded by editor"] = excluded_trees
    placed["found"] = found
    on_road = _road_areas(stage) if road_mesh is None else _drawn_roads(road_mesh, edge)
    cover = place_cover(stage, cover_pts, edge, along, by_ref, _ditch_keep_out(roadside), on_road,
                        _walls(roadside), loose)  # fmt: skip

    def height_at(x, y, fallback):
        g = ground.sample(np.atleast_1d(x), np.atleast_1d(y))
        g = np.where(np.isnan(g), fallback, g)
        return g

    def built(x, y, near):
        """The ground as it is built, near where it is not."""
        if mesh is None:
            return height_at(x, y, near)
        z = mesh.height(np.column_stack([x, y]), near)
        return np.where(np.isnan(z), near, z)

    if classes is not None:
        band = min(cfg.max_distance_m, cfg.cover_band_m)
        gone = _in_filled_fields(cover["grass"], classes, edge, filled, min(cfg.max_distance_m, FIELD_REACH), band)
        cover["grass"] = [c for c, g in zip(cover["grass"], gone) if not g]
        fields = place_fields(stage, classes, edge, along, lambda x, y: built(x, y, ground.sample(x, y)),
                              caps(by_ref)["grass"] - len(cover["grass"]), placed["buildings"],
                              _ditch_keep_out(roadside), on_road, _walls(roadside))  # fmt: skip
        cover["grass"] += fields["grass"]
        cover["left_out"]["over the limit"] += fields["over the limit"]
        placed["fields"] = fields["fields"]
    placed["cover"] = {k: cover[k] for k in ("grass", "shrub", "stone")}
    placed["grass_zones"] = cover["zones"]
    if low_by_hand:
        on_ground = ground.sample(np.array([t["x"] for t in low_by_hand]), np.array([t["y"] for t in low_by_hand]))
        items = [t for t, z in zip(low_by_hand, on_ground) if np.isfinite(z)]
        by_hand_pieces, left = hand_cover(items, edge, by_ref)
        for k, pieces in by_hand_pieces.items():
            if pieces:
                z = ground.sample(np.array([p["x"] for p in pieces]), np.array([p["y"] for p in pieces]))
                placed["cover"][k] = placed["cover"].get(k, []) + [
                    {**p, "ground": float(h)} for p, h in zip(pieces, z) if np.isfinite(h)
                ]
        for k, v in left.items():
            placed["left_out"][f"by hand {k}"] = v
    cover = {**cover, "gravel": [], **placed["cover"]}
    for k, v in cover["left_out"].items():
        placed["left_out"][f"ground cover {k}"] = v
    ox, oy = origin
    instances, used, meshes = [], set(), {}

    decor_paths = {}
    ts = placed["trees"]
    if ts:  # the ground under them all and their turns at once
        tz = height_at(
            np.array([t["x"] for t in ts]), np.array([t["y"] for t in ts]), np.array([t["ground"] for t in ts])
        )
        tq = yaw_quats(np.array([t["yaw"] for t in ts])).tolist()
    for i, t in enumerate(ts):
        tpl, tid = tree_template(t["mesh"]), f"tree_{i}"
        # past max_distance_m or the colliders' cap, or a low shrub: no trunk (decor)
        if t.get("far") or t.get("collider") is False:
            tpl, tid = decor_template(t["mesh"]), f"far_tree_{i}"
            decor_paths[tpl] = (TREE_MESHES[t["mesh"]].path, "tree", t["mesh"], TREE_MESHES[t["mesh"]].height)
        used.add(tpl)
        z = float(tz[i]) - TREE_SINK
        instances.append({"id": tid, "template": tpl, "kind": "basic", "tag": None, "transform": {
            "position": [round(t["x"] - ox, 3), round(z, 3), round(oy - t["y"], 3)],
            "rotation": tq[i], "scale": [t["scale"]] * 3, "matrix": None}})  # fmt: skip
    for i, b in enumerate(placed["buildings"]):
        h = b.get("house")
        if h is not None:  # a game house: its origin on the ground, its foundation reaching under the lowest corner
            m = HOUSES[h["name"]]
            z0, top = m.z0, m.top
            ring = _box_ring(np.array([b["x"], b["y"]]), b["length"] / 2, b["width"] / 2, b["angle"], 1.0)
            g = height_at(np.r_[b["x"], ring[:, 0]], np.r_[b["y"], ring[:, 1]], b["ground"])
            base = min(float(g[0]), float(g.min()) - z0 * h["sh"] - BLD_SINK)
            tpl = house_template(h["name"])
            used.add(tpl)
            flip = np.pi * int(_rng(b["y"], b["x"]).integers(2))  # front or back to the road
            yaw = b["angle"] + flip + (np.pi / 2 if h["across"] else 0.0)
            sx, sz = (h["sy"], h["sx"]) if h["across"] else (h["sx"], h["sy"])
            instances.append({"id": f"house_{i}", "template": tpl, "kind": "basic", "tag": None,
                              "transform": {"position": [round(b["x"] - ox, 3), round(base, 3), round(oy - b["y"], 3)],
                                            "rotation": yaw_quat(yaw), "scale": [sx, h["sh"], sz], "matrix": None}})  # fmt: skip
            continue
        tpl = BUILDING_TEMPLATE if b.get("facade") is None else facade_template(b["facade"])
        used.add(tpl)
        ring = _box_ring(np.array([b["x"], b["y"]]), b["length"] / 2, b["width"] / 2, b["angle"], 1.0)
        base = float(np.min(height_at(ring[:, 0], ring[:, 1], b["ground"]))) - BLD_SINK
        tall = max(float(b["top"]) - base, 2.5)
        instances.append({"id": f"building_{i}", "template": tpl, "kind": "basic", "tag": None,
                          "transform": {"position": [round(b["x"] - ox, 3), round(base, 3), round(oy - b["y"], 3)],
                                        "rotation": yaw_quat(b["angle"]),
                                        "scale": [round(b["length"], 3), round(tall, 3), round(b["width"], 3)],
                                        "matrix": None}})  # fmt: skip
    sink = {"grass": GRASS_SINK, "shrub": 0.1, "stone": None, "gravel": GRAVEL_SINK}
    stone_meshes = stones()
    from .game_assets import STONES

    for kind in ("grass", "shrub", "stone", "gravel"):
        cs = cover[kind]
        if not cs:
            continue
        # the ground under them all and their turns at once (one by one: most of the export's time at 100,000 clumps)
        cx, cy = np.array([c["x"] for c in cs]), np.array([c["y"] for c in cs])
        zs = height_at(cx, cy, np.array([c["ground"] for c in cs]))
        quats = yaw_quats(np.array([c["yaw"] for c in cs]))
        flat = np.zeros(len(cs), bool)
        if kind in ("grass", "gravel"):  # on the ground as built, and square to it
            if kind == "grass":
                flat = np.array([GROUND_COVER[c["mesh"]].top < FLAT_TOP for c in cs])
                wide = {v[1]: FIELD_ROUND * max(GROUND_COVER[v[1]].hx, GROUND_COVER[v[1]].hy) for v in FIELDS.values()}
                h = np.array([wide[c["mesh"]] * c["scale"] if c["mesh"] in wide else TILT_STEP for c in cs])
            else:
                h = np.full(len(cs), TILT_STEP)
            zs = built(cx, cy, zs)
            ge = (built(cx + h, cy, zs) - built(cx - h, cy, zs)) / (2 * h)
            gn = (built(cx, cy + h, zs) - built(cx, cy - h, zs)) / (2 * h)
            quats = _tilt(ge, gn, quats)
        quats = quats.tolist()
        for i, c in enumerate(cs):
            if kind == "grass":
                path, top = GROUND_COVER[c["mesh"]].path, GROUND_COVER[c["mesh"]].top
            elif kind == "shrub":
                path, top = TREE_MESHES[c["mesh"]].path, TREE_MESHES[c["mesh"]].height
            elif kind == "gravel":
                path, top = STONES[c["mesh"]].path, STONES[c["mesh"]].top
            else:
                st = stone_meshes[c["mesh"]]
                path, top = st.path, st.top - st.z0
            tpl = decor_template(c["mesh"])
            decor_paths[tpl] = (path, kind, c["mesh"], top)
            used.add(tpl)
            z = float(zs[i])
            if kind == "stone":  # a third of it in the ground, whatever its origin
                st = stone_meshes[c["mesh"]]
                z -= (st.z0 + 0.3 * (st.top - st.z0)) * c["scale"]
            else:
                z += FLAT_LIFT if flat[i] else -sink[kind]
            instances.append({"id": f"{kind}_{i}", "template": tpl, "kind": "basic", "tag": None, "transform": {
                "position": [round(c["x"] - ox, 3), round(z, 3), round(oy - c["y"], 3)],
                "rotation": quats[i], "scale": [c["scale"]] * 3, "matrix": None}})  # fmt: skip
    for tpl, (_path, kind, name, top) in decor_paths.items():  # previews only: the builder draws the game's
        if kind == "tree":
            m = TREE_MESHES[name]
            h, hx, hy = m.height, m.hx, m.hy
            meshes[tpl] = (*_cylinder_cone(0.2, 0.3 * h, max(hx, hy) * 0.8, h), "tree_proxy")
            continue
        pos, nrm, tri = _unit_box()
        meshes[tpl] = (pos * np.array([0.6, max(top, 0.1), 0.6], np.float32), nrm, tri, "decor")
    for n in TREE_MESHES:
        if tree_template(n) in used:
            m = TREE_MESHES[n]
            h, hx, hy = m.height, m.hx, m.hy
            meshes[tree_template(n)] = (*_cylinder_cone(0.2, 0.3 * h, max(hx, hy) * 0.8, h), "tree_proxy")
    for tpl in [BUILDING_TEMPLATE, *(facade_template(k) for k in range(FACADE_COLOURS))]:
        if tpl in used:
            meshes[tpl] = (*_unit_box(), "building")
    for n, m in HOUSES.items():
        if house_template(n) in used:  # the builder draws the game's; this box is for the previews
            pos, nrm, tri = _unit_box()
            meshes[house_template(n)] = (pos * np.array([m.ex, m.top, m.ey], np.float32), nrm, tri, "building")
    if not instances:
        return None, {}, placed
    obj = {
        "sources": {"producer": "acr-map-generator scenery (trees and buildings found in the LiDAR point cloud)"},
        "corridor_m": cfg.max_distance_m,
        "instances_total": len(instances),
        "instances_in_corridor": len(instances),
        "render": {
            "file": "render/objects.glb",
            "materials": None,
            "prototypes": len(meshes),
            "triangles": int(sum(len(m[2]) for m in meshes.values())),
        },  # fmt: skip
        "templates": {**templates(used), **decor_templates(decor_paths)},
        "instances": instances,
        "scenery": {
            "trees": len(placed["trees"]),
            "far_trees": sum(bool(t.get("far")) for t in placed["trees"]),
            "distant_trees": sum(bool(t.get("distant")) for t in placed["trees"]),
            "tree_colliders": sum(not t.get("far") and t.get("collider") is not False for t in placed["trees"]),
            "buildings": len(placed["buildings"]),
            "game_houses": sum(b.get("house") is not None for b in placed["buildings"]),
            "facades": sum(b.get("facade") is not None for b in placed["buildings"]),
            "grass": len(cover["grass"]),
            "fields": placed.get("fields", {}),
            "shrubs": len(cover["shrub"]),
            "stones": len(cover["stone"]),
            "gravel": len(cover["gravel"]),
            "left_out": placed["left_out"],
            "mod_bytes": mod_bytes(
                {
                    "trees": Counter(t["mesh"] for t in placed["trees"]),
                    "houses": Counter(b["house"]["name"] for b in placed["buildings"] if b.get("house") is not None),
                    "ground_cover": Counter(c["mesh"] for k in ("grass", "shrub", "stone", "gravel") for c in cover[k]),
                },
                by_ref,
            ),
            "by_reference": by_ref,
            "clearance_m": cfg.clearance_m,
            "max_distance_m": cfg.max_distance_m,
        },  # fmt: skip
    }
    return obj, meshes, placed


def merge(a: dict | None, b: dict | None) -> dict | None:
    """Two IR `objects` blocks as one (the roadside's, the scenery's, the loose stones', the rally day's)."""
    if a is None or b is None:
        return a or b
    out = {**a}
    out["templates"] = {**a["templates"], **b["templates"]}
    out["instances"] = a["instances"] + b["instances"]
    out["instances_total"] = a["instances_total"] + b["instances_total"]
    out["instances_in_corridor"] = a["instances_in_corridor"] + b["instances_in_corridor"]
    out["sources"] = {"producer": f"{a['sources']['producer']}; {b['sources']['producer']}"}
    out["render"] = {**a["render"], "prototypes": a["render"]["prototypes"] + b["render"]["prototypes"],
                     "triangles": a["render"]["triangles"] + b["render"]["triangles"]}  # fmt: skip
    for k in ("runs", "scenery", "rally", "pebbles"):
        if k in b:
            out[k] = b[k]
    out["corridor_m"] = b.get("corridor_m") or a.get("corridor_m")
    return out
