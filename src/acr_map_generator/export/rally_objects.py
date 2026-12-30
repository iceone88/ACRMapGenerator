"""The rally day's objects ([rally]): from the stage file's list, or by the rules (rally.py), to the Stage IR's `objects`
and the app's map.

Each piece is one of the game's own meshes, drawn where it is by the builder (acr_render). As in the game's own stages,
bales, crowd barriers and vehicles are solid (a collider), and signs, cones, plastic barriers and the tape's poles are loose props the
car knocks over (`knock_over`, by the builder), with a tape between the poles that breaks (`acr_tape`). People are decor.
`on_road` on a template lets it stand on the road (the builder otherwise leaves out what reaches into it): a chicane is
placed there by hand. The tape is the game's own, stretched by the builder from pole to pole; a build that cannot place
it draws a band along a line instead (`acr_strip`) with the generator's texture (TAPE_TEXTURE). The barbed wire
([roadside] barbed_wire) is the game's barbed wire tape the same way, on branches or wooden posts; drawn as a band, one
wire (BARBED_TEXTURE). The safety netting ([roadside] safety_net) is the game's orange netting the same way, on the
tape's wooden stakes; drawn as a band of netting (NET_TEXTURE).

Measured with the game's files (acr-ref mesh-uv): the signs' front is the mesh's +Y, the vehicles' nose +X. A template's
frame is x = mesh X, y = mesh Z, z = mesh Y; unturned, its z points south.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from ..core.rally import DRIVE_KINDS, GROUPS, LINES, MODELS, livery_of
from .game_assets import HOUSES
from .ir_objects import box, collider, game_mesh, quad_mesh, quads, quat, template, unique_ids, yaw_quat
from .rally import TENT_LEG, TENT_SCALE, SideRoads, Track, Where, drive_place, in_buildings, place
from .roadside import (
    BARBED_GAP,
    BARBED_WIRE,
    LINE_PROPS,
    NET_GAP,
    ROCK_SINK,
    ROCKS,
    SAFETY_NET,
    WALL_WALL,
    feet_height,
    line_prop_mesh,
    piece_transform,
    tape_lines,
)

PROPS = "/Game/Props/RallyProps/"
SIGNS = PROPS + "Signs/"
CARS = "/Game/Props/NonDrivableVehicles/"
CROWD = "/Game/Data/Crowd/CrowdMeshes/"
PREFIX = "acrmg_rally_"
# the chicane pieces whose arrows point one way, and the one pointing the other way: copied to a reversed variant
TURNED = {
    "bale_left": "bale_right",
    "bale_right": "bale_left",
    "chevron_left": "chevron_right",
    "chevron_right": "chevron_left",
}
FAR_SIGN = (
    30.0  # m: a drive's own start or finish sign further than this from its start or finish was placed for another
)
# a tape's texture where it is drawn as a band (write_tape), by its color; None: red and white
TAPE_TEXTURE = {
    None: "render/rally_tape.dds", "red": "render/rally_tape_red.dds", "green": "render/rally_tape_green.dds",
}  # fmt: skip
TAPE_RGB = {"red": (196, 22, 28), "green": (44, 110, 44), "white": (232, 232, 228)}

HAY, BODY = "PM_WallHayBale", "PM_WallBasic"
WRAPPED = "/Game/Props/WalesProps/WalHafHaybaleA/SM_WalHafHaybaleA1"
STRAW = "/Game/Props/Misc/RoundHayBaleRlCay/"
BARRIER = LINE_PROPS["crowd_barrier_line"]


@dataclass(frozen=True)
class Piece:
    """A kind's game mesh and, in the template's frame, its extent (x0, x1, y0, y1, z0, z1: the preview's box and the
    collider's); front: the mesh axis that looks where `heading` says; solid: (shape class, wall material)."""

    mesh: str
    size: tuple[float, float, float, float, float, float]
    look: str  # the preview's material
    front: str = "y"
    lod: int = 0
    solid: tuple[str, str] | None = None
    tilt: bool = False  # lies on the ground's slope (the others stand upright)
    loose: bool = False  # the car knocks it over
    round: bool = False  # the collider is a cylinder
    materials: tuple[str | None, ...] = ()  # in place of the mesh's own, by its slots (None: its own)
    place: tuple | None = None  # the mesh's (position, rotation, scale) in the template's frame, when it is not as made
    mass: float | None = None  # kg, when loose: in place of what the game makes of its size
    shapes: tuple = ()  # colliders ((kind, dims, centre), solid's class and wall) in place of the one over its size
    material: str | None = None  # the whole mesh in this one


def _sign(name: str, half: float = 0.38, top: float = 0.73, look: str = "rally_sign", bottom: float = 0.0) -> Piece:
    # one on feet lies on the ground as it is, one on a stick driven into it (bottom) stands upright
    return Piece(SIGNS + name, (-half, half, bottom, top, -0.04, 0.04), look, tilt=bottom == 0, loose=True)


PIECES: dict[str, Piece] = {
    "start": _sign("SM_RaceStart"),
    "time_control": _sign("SM_RaceTimePreControl"),
    "zone_end": _sign("SM_RaceControlZoneEnd"),
    "finish_warning": _sign("SM_RacePreFlyingFinish"),
    "finish": _sign("SM_RaceFlyingFinish"),
    "stop_3": _sign("SM_LevelCrossingSign3A", 0.15, 1.25, bottom=-0.25),
    "stop_2": _sign("SM_LevelCrossingSign2A", 0.15, 1.25, bottom=-0.25),
    "stop_1": _sign("SM_LevelCrossingSign1A", 0.15, 1.25, bottom=-0.25),
    "stop": _sign("SM_RaceStopControl"),
    "radio_warning": _sign("SM_RaceRadioWarningA", 0.3, 0.8),
    "radio_point": _sign("SM_RaceRadioPointA", 0.3, 0.8),
    "medical_warning": _sign("SM_RaceMedicWarningA", 0.3, 0.8),
    "medical_point": _sign("SM_RaceMedicA", 0.3, 0.8),
    "no_public": _sign("SM_NopublicSign", 0.25, 1.8, bottom=-0.25),
    "plastic_barrier": Piece(
        PROPS + "PlasticBarrierA/SM_PlasticBarrierAFix", (-0.76, 0.76, 0.0, 0.81, -0.27, 0.27), "rally_white",
        tilt=True, loose=True,
    ),
    # Wales' wrapped (silage) bale, dark grey, and the straw one of Alsace's fields, each lying on its side or standing
    # on end. The game has the straw one both ways; the wrapped one only lying, so it is stood up here: turned 90°
    # about x (its length, z -0.98..0.83, then up from the ground) and its middle brought back over the place
    "hay_bale": Piece(
        WRAPPED, (-0.75, 0.75, 0.0, 1.5, -0.92, 0.83), "rally_wrapped", solid=("sHaybail", HAY), tilt=True,
    ),
    "hay_bale_standing": Piece(
        WRAPPED, (-0.76, 0.76, 0.0, 1.81, -0.76, 0.76), "rally_wrapped", solid=("sHaybail", HAY), tilt=True, round=True,
        place=((0.0, 0.83, -0.75), (0.7071068, 0.0, 0.0, 0.7071068), 1.0),
    ),
    "straw_bale": Piece(
        STRAW + "SM_RoundHayBaleRlCay", (-0.79, 0.81, 0.0, 1.42, -0.62, 0.7), "rally_hay", solid=("sHaybail", HAY),
        tilt=True,
    ),
    "straw_bale_standing": Piece(
        STRAW + "SM_RoundHayBaleClosedRlCay", (-0.77, 0.77, 0.0, 1.2, -0.77, 0.77), "rally_hay",
        solid=("sHaybail", HAY), tilt=True, round=True,
    ),
    # the white canopy tent of a control (BC_CanopyTent: the game's stages have it fixed, its legs metal poles and its
    # roof cloth): what the car hits is its legs, tube at its corners; the roof is above any car. The game's 3 m tent
    # drawn TENT_SCALE times as big, so the desk and marshals the builder stands at the STOP are under it, between its
    # legs (rally.py tents)
    "canopy_tent": Piece(
        PROPS + "CanopyTent/SM_CanopyTent3mt",
        tuple(round(v * TENT_SCALE, 3) for v in (-1.6, 1.6, 0.0, 2.99, -1.6, 1.6)),
        "rally_white",
        solid=("sMetalHollowSmall", "PM_WallMetalPole"),
        place=((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), TENT_SCALE),
        shapes=tuple(
            ("cylinder", {"radius": round(0.045 * TENT_SCALE, 3), "height": round(2.33 * TENT_SCALE, 3)},
             (x, round(1.165 * TENT_SCALE, 3), z))
            for x in (-TENT_LEG, TENT_LEG) for z in (-TENT_LEG, TENT_LEG)
        ),
    ),
    "intervention_car": Piece(
        CARS + "SuvA/SM_SuvA", (-2.55, 2.55, 0.0, 1.88, -1.19, 1.19), "rally_red", "x", 2, ("sMetalCar", BODY), True
    ),
    "service_car": Piece(
        CARS + "SecurityCarA/SM_SecurityCarA", (-2.56, 2.56, 0.0, 1.78, -1.11, 1.11), "rally_white", "x", 2,
        ("sMetalCar", BODY), True,
    ),
    # the game's bale has its chevrons pointing left; upside down (no mirror: the letters of none) they point right
    "bale_left": Piece(
        PROPS + "ChicaneBaleA/SM_ChicaneBaleA", (-0.8, 0.8, 0.0, 1.2, -0.8, 0.8), "rally_red", solid=("sHaybail", HAY),
        tilt=True, round=True,
    ),
    "bale_right": Piece(
        PROPS + "ChicaneBaleA/SM_ChicaneBaleA", (-0.8, 0.8, 0.0, 1.2, -0.8, 0.8), "rally_red", solid=("sHaybail", HAY),
        tilt=True, round=True,
    ),
    "chevron_left": _sign("SM_ChicaneSignLeftB", 0.45, 1.0, "rally_red", -0.25),
    "chevron_right": _sign("SM_ChicaneSignRightB", 0.45, 1.0, "rally_red", -0.25),
    "cone": Piece(PROPS + "TrafficConeA/SM_TrafficConeA2", (-0.12, 0.12, 0.0, 0.71, -0.12, 0.12), "rally_cone", tilt=True, loose=True),
    # the one beside the road too (roadside.py): a piece runs along x from 0 to BARRIER.seg
    "crowd_barrier": Piece(
        BARRIER.mesh, (0.0, BARRIER.seg, 0.0, BARRIER.height, -BARRIER.thick / 2, BARRIER.thick / 2), "barrier_metal",
        "x", solid=(BARRIER.shape_class, BARRIER.wall),
    ),
}  # fmt: skip


def _vehicles() -> dict[str, Piece]:
    """The pieces of core.rally.MODELS, by name(): the game's parked vehicles, painted with its own materials."""
    # model: mesh, extent, LOD, the body's slot (of three) and its material's stem, color -> what is after it
    cars = {
        "hatchback": ("HatchbackA/SM_HatchbackA", (-2.19, 2.22, 0.0, 1.46, -0.99, 0.99), 1, 2, "MI_HatchbackAMain",
                      {"white": "White1", "black": "BlackMetal", "blue": "BlueMetal", "red": "RedMetal"}),
        "sedan": ("SedanB/SM_SedanB", (-2.37, 2.38, 0.0, 1.47, -1.03, 1.03), 2, 0, "MI_SedanBMain",
                  {"white": "White1", "gray": "Gray2", "black": "Black", "blue": "Blue", "beige": "Cappuccino"}),
        "estate": ("StationWagonA/SM_StationWagon", (-2.34, 2.39, 0.0, 1.47, -1.03, 1.03), 2, 0,
                   "MI_StationWagonAMain",
                   {"white": "White", "gray": "Gray", "black": "Black", "blue": "Blue", "red": "Red"}),
        "mpv": ("MpvA/SM_MpvA", (-2.56, 2.45, 0.0, 1.94, -1.12, 1.12), 2, 0, "MI_MpvAMain",
                {"white": "White", "black": "Black", "blue": "Blue", "beige": "Cream", "red": "Red"}),
        "suv": ("SuvA/SM_SuvA", (-2.55, 2.55, 0.0, 1.88, -1.19, 1.19), 2, 0, "MI_SuvAMain",
                {"white": "1", "gray": "4", "blue": "2", "red": "", "beige": "3", "brown": "5", "yellow": "9"}),
        "motorhome": ("MotorhomeA/SM_MotorhomeA", (-3.46, 3.47, 0.0, 3.1, -1.26, 1.26), 2, 0, "MI_MotorhomeAMain",
                      {"white": "", "beige": "1", "gray": "4", "blue": "5"}),
        **{m: (f"VanA/SM_Van{m.title()}", (-3.12, 2.96, 0.0, 2.7, -1.24, 1.24), 2, 2, "MI_VanAMain",
               {"white": "02", "gray": "01", "black": "03", "blue": "05", "red": "06"}) for m in ("cargo", "passenger")},
        "tractor": ("TractorA/SM_TractorA", (-2.78, 2.66, 0.0, 3.45, -1.36, 1.36), 2, 0, "MI_TractorAMain",
                    {"green": "Green", "red": "Red", "blue": "Blue2"}),
    }  # fmt: skip
    out = {}
    for kind in GROUPS["parked"]:
        for model, colors in MODELS[kind].items():
            mesh, size, lod, slot, stem, paint = cars[model]
            folder = CARS + mesh.split("/")[0] + "/"
            for c in colors:
                own: list[str | None] = [None, None, None]
                own[slot] = f"{folder}{stem}{paint[c]}"
                if model == "mpv":  # its own has every light on, the indicators too
                    own[1] = f"{folder}MI_MpvAMiscAllLightsOff"
                out[f"{kind}_{model}_{c}"] = Piece(
                    CARS + mesh, size, f"rally_paint_{c}", "x", lod, ("sMetalCar", BODY), True, materials=tuple(own)
                )
    return out


PIECES |= _vehicles()


def _ambulances() -> tuple[dict[str, Piece], dict[str, Piece]]:
    """The game's ambulance (BC_Ambulance) in each livery, by name(): the van, and the lights and boards on it."""
    a, vans, lights = CARS + "Ambulance/", {}, {}
    for v in MODELS["ambulance"]:
        its = v.title().replace("_", "")  # monte_carlo: MonteCarlo
        vans[f"ambulance_{v}"] = Piece(
            CARS + "VanA/SM_VanCrew", (-3.12, 2.94, 0.0, 2.7, -1.24, 1.24), "rally_white", "x", 1, ("sMetalCar", BODY),
            True, materials=(None, None, f"{a}MI_VanAmbulance{its}"),
        )  # fmt: skip
        lights[f"ambulance_{v}_lights"] = Piece(
            a + "SM_AmbulanceAccessories01", (-2.86, 3.04, 2.4, 2.71, -1.08, 1.08), "rally_blue", "x",
            materials=(f"{a}MI_AmbulanceAccessoriesGlass{its}", f"{a}MI_VanAmbulanceAccessories{its}"),
        )  # fmt: skip
    return vans, lights


_vans, LIGHTS = _ambulances()
PIECES |= _vans


def _boards() -> tuple[dict[str, Piece], dict[str, Piece]]:
    """The course marking's pieces of core.rally.MODELS, by name(), and the distance boards on a rubber foot (a road)."""
    out, footed = {}, {}
    # the game's own junction sign (BC_JunctionDirectionSign): the arrow, made pointing left, on its pole at ARROW_H,
    # turned about its face to point another way
    turned = {
        "left": ((0.0, 0.0, 0.0, 1.0), (-0.46, 0.07, 0.9, 1.14)),
        "right": ((0.0, 0.0, 1.0, 0.0), (-0.07, 0.46, 0.9, 1.14)),
        "straight": ((0.0, 0.0, -0.7071068, 0.7071068), (-0.12, 0.12, 0.95, 1.48)),
    }
    for way, (rot, box_) in turned.items():
        for c, m in (("orange", "Orange1"), ("yellow", "Yellow")):
            out[f"junction_arrow_{way}_{c}"] = Piece(
                SIGNS + "SM_JunctionDirectionArrowA", (*box_, -0.03, 0.02), f"rally_paint_{c}", loose=True,
                materials=(f"{SIGNS}MI_JunctionDirectionA{m}",), place=((0.0, ARROW_H, 0.007), rot, 1.19),
            )  # fmt: skip
    for n in MODELS["distance_sign"]:
        for c in ("white", "yellow"):
            own, look = (f"{SIGNS}MI_DistanceSigns{c.title()}",), f"rally_paint_{c}"
            key, mesh = f"distance_sign_{n}_{c}", f"{SIGNS}SM_DistanceSign{n}"
            out[key] = Piece(mesh, (-0.24, 0.24, 0.0, 0.7, -0.015, 0.015), look, loose=True, materials=own)
            footed[key + FOOT] = Piece(
                mesh + "B", (-0.24, 0.24, 0.0, 0.77, -0.17, 0.17), look, tilt=True, loose=True, materials=own
            )
    for n in MODELS["jump_measure"]:  # the meshes of 40, 50 and 60 are not named by what they read
        mesh = {"40": "06", "50": "11", "60": "26"}.get(n, f"{int(n):02d}")
        out[f"jump_measure_{n}_white"] = Piece(
            f"{SIGNS}SM_JumpMeasure{mesh}", (-0.18, 0.18, 0.0, 0.6, -0.015, 0.015), "rally_paint_white", loose=True
        )
    return out, footed


FOOT = "_foot"
ARROW_H = 1.022  # m: where the junction arrow hangs on its pole
_stuck, _footed = _boards()
PIECES |= _stuck
# as big as the game has it where it stands (BC_CornerCutting_Cone)
PIECES["corner_cut"] = Piece(
    PROPS + "CornerCuttingA/SM_CornerCuttingA", (-0.14, 0.14, 0.0, 1.93, -0.14, 0.14), "rally_red", tilt=True,
    loose=True, place=((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), 1.4),
)  # fmt: skip


# --- the scenery put by hand (core.rally.GROUPS["scenery"]) ---

# MODELS["house"] -> the game's house (game_assets.HOUSES), each within the builder's max_game_mesh_triangles
HOUSE_MODELS = {
    "se_house": "SweVarResidentialA", "se_house_large": "SweVarResidentialB", "se_cottage": "SweVarCottageA",
    "se_cabin": "SweVarCabinD", "se_barn": "SweVarBarnA", "se_barn_long": "SweVarBarnD",
    "se_garage": "SweVarGarageB", "se_shed": "SweVarCabinH", "fr_house": "FraSavBldResidentialF",
    "fr_cabin": "FraSavBldCabinA", "mc_house": "MonBolHouseB", "mc_farm": "MonBolHouseC", "mc_cabin": "MonBolCabinB",
    "it_cabin": "ItaLivCabinA", "gr_shed": "GreLouBldShedB", "wales_stable": "WalComStable",
}  # fmt: skip
# Keep the compact legacy aliases above for existing stage files, and expose every other measured, build-safe
# whole-building mesh by its exact game asset name. Background-only and over-budget meshes stay out.
HOUSE_MODELS.update(
    {name: name for name, mesh in HOUSES.items() if mesh.tris <= 10000 and not name.startswith("SpaSav")}
)
HOUSE_SINK = 0.1  # m a house's foundation reaches below the lowest ground under its corners
GANTRIES = PROPS + "Gantries/"
# MODELS["arch"] -> the gantry's material (MI_RallyGantry...), as the builder's start and finish gates have them
ARCH_LOOKS = {
    "acr": "Acr", "sweden": "Sweden", "sweden_crest": "SwedenTheCrest", "wales": "Wales", "alsace": "Alsace",
    "monte_carlo": "MonteCarlo", "greece": "Greece",
}  # fmt: skip
ARCH_WIDTHS = (6, 7, 8, 9)  # m clear between the legs: SM_RallyGantry<w>m
# m: each leg outside the clear width (1 wide, 0.5 deep, as Visuals.GameGates.cs measured), the legs' and the
# whole's height (the beam is 4 m up)
ARCH_LEG, ARCH_DEPTH, ARCH_LEG_H, ARCH_H = 1.0, 0.5, 4.0, 5.0
ARCH_MARGIN = 0.5  # m between the road's edge and a leg
ARCH_SNAP = 3.0  # m beside the road: an arch put this near stands across its middle
ARCH_SINK = 1.5  # m its feet go below the road's middle at most, to the ground under the lower leg
ARCH_LOD = 2  # its last, for the builder's triangle limit
BOULDERS = "abcdef"  # the game's six (roadside.ROCKS), in turn by where one stands
ROCK_SIZE = 0.9  # of a boulder's bounds: its collider


def _scenery() -> dict[str, Piece]:
    """The scenery's pieces: a house per model, a gantry per look and width, the six boulders, the fallen branch."""
    out = {}
    for model, house in HOUSE_MODELS.items():
        m = HOUSES[house]
        out[f"house_{model}"] = Piece(
            m.path, (-m.ex / 2, m.ex / 2, 0.0, m.top, -m.ey / 2, m.ey / 2), "rally_house",
            solid=("sConcrete", "PM_WallConcrete"), place=((-m.cx, 0.0, -m.cy), (0.0, 0.0, 0.0, 1.0), 1.0),
        )  # fmt: skip
    for look, mat in ARCH_LOOKS.items():
        for w in ARCH_WIDTHS:
            half, x = w / 2 + ARCH_LEG, w / 2 + ARCH_LEG / 2
            dims = {"width": ARCH_LEG, "height": ARCH_LEG_H, "length": ARCH_DEPTH}
            out[f"arch_{look}_{w}"] = Piece(
                f"{GANTRIES}SM_RallyGantry{w}m", (-half, half, 0.0, ARCH_H, -ARCH_DEPTH / 2, ARCH_DEPTH / 2),
                "rally_red", lod=ARCH_LOD, solid=("sMetalCar", BODY), material=f"{GANTRIES}MI_RallyGantry{mat}",
                shapes=tuple(("box", dims, (s * x, ARCH_LEG_H / 2, 0.0)) for s in (-1, 1)),
            )  # fmt: skip
    for letter, r in zip(BOULDERS, ROCKS.values(), strict=True):
        k = ROCK_SIZE
        dims = {"width": round(r.ex * k, 3), "height": round((r.top - r.z0) * k, 3), "length": round(r.ey * k, 3)}
        out[f"boulder_{letter}"] = Piece(
            r.path, (-r.ex / 2, r.ex / 2, r.z0, r.top, -r.ey / 2, r.ey / 2), "rally_rock",
            solid=("sStoneRough", WALL_WALL), place=((-r.cx, 0.0, -r.cy), (0.0, 0.0, 0.0, 1.0), 1.0),
            shapes=(("box", dims, (0.0, (r.z0 + r.top) / 2, 0.0)),),
        )  # fmt: skip
    # the branch lying across x (its mesh stands, centred on its middle): drawn only, driven through
    out["fallen_branch"] = Piece(
        BRANCH, (-BRANCH_HALF, BRANCH_HALF, 0.0, 0.12, -0.06, 0.06), "rally_wood", tilt=True,
        place=((0.0, 0.05, 0.0), (0.0, 0.0, 0.7071068, 0.7071068), 1.0),
    )  # fmt: skip
    return out


def _arch_at(track: Track, xy: np.ndarray) -> tuple[np.ndarray, int, float]:
    """A gantry put at xy (E, N): where it stands (across the middle of the road, when put on or near it), its width and
    how much it is stretched across a road wider than the widest."""
    m, _, edge = track.locate(xy[None])
    hl, hr = (float(np.interp(m[0], track.s, h)) for h in (track.hl, track.hr))
    need = hl + hr + 2 * ARCH_MARGIN
    w = next((w for w in ARCH_WIDTHS if w >= need), ARCH_WIDTHS[-1])
    if edge[0] < ARCH_SNAP:
        c, left = (np.array([np.interp(m[0], track.s, a[:, k]) for k in (0, 1)]) for a in (track.cl, track.left))
        xy = c + left * (hl - hr) / 2
    return xy, w, max(1.0, need / w)


def name(o: dict) -> str:
    """An object's piece: its kind, with its model and colour where it has several (the first when not given)."""
    models = MODELS.get(o["kind"])
    if not models:
        return o["kind"]
    model = o.get("model") or next(iter(models))
    color = o.get("color") or next(iter(models[model]), None)
    return f"{o['kind']}_{model}" + (f"_{color}" if color else "")


BALE_FLIP = 1.13  # m up once upside down: what was 0.09 m in the ground is again

# the tape's poles: the red and white tube on its black foot (tarmac, a side road), the wooden stake (soft ground; not the one
# with a striped top, whose tape material cannot be instanced: a component for each of some hundreds)
POLES = {
    "pole": Piece(
        PROPS + "TapePlasticPoleA/SM_PlasticTapePoleA", (-0.03, 0.03, 0.0, 1.03, -0.03, 0.03), "rally_red", loose=True
    ),
    "stake": Piece(
        PROPS + "WoodenNarrowBeam/SM_WoodenNarrowBeamShort",
        (-0.03, 0.03, 0.0, 1.0, -0.03, 0.03),
        "rally_wood",
        loose=True,
    ),
}
# the other pieces that go with one: the distance boards' on a foot, the junction arrow's pole
POLES |= _footed
POLES["arrow_pole"] = Piece(
    SIGNS + "SM_JunctionDirectionPoleB", (-0.02, 0.02, -0.17, 1.05, -0.01, 0.01), "rally_wood", loose=True,
    place=((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), 0.7),
)  # fmt: skip
STAKE_LIFT = 0.5  # m: the stake's mesh is centred on its middle
TAPE_TOP, TAPE_H, TAPE_SAG = 0.97, 0.08, 0.05  # m: its upper edge at a pole, its height, how much it hangs between two
POLE_GAP = 4.0  # m between two poles at most
SHORT = 0.5  # m: no crowd barrier shorter than this
# the game's tapes, by color: red and white stripes, and (its Stripes switch off) all red, all green
TAPE_GAME = {
    None: PROPS + "SafetyNetting/M_NarrowTapes_Inst1",
    "red": PROPS + "SafetyNetting/M_NarrowTapes_Inst",
    "green": PROPS + "SafetyNetting/M_NarrowTapes_Green",
}
TAPE_TENSION = 0.65  # of the game's (0.5 to 0.8): how tight it is between two poles
TAPE_REPEAT = 0.4  # m of tape per repeat of its texture: a red and a white stripe

# the barbed wire's poles, as the game's own stages have them: Munster's crooked branches (the mesh centred on its middle,
# 1.06482 m long, scaled 1.0 to 1.5, 150 kg), Sisteron's wooden posts (1.129 m, its base at 0, the Sisteron wood)
BRANCH = "/Game/Props/Nature/OldTreeBranchWgquchfs/SM_OldTreeBranchWgquchfs_Rotated"
BRANCH_HALF, BRANCH_KG, BRANCH_SCALES = 0.53241, 150, (1.1, 1.3, 1.5)
FENCE_POLES = "/Game/Props/Fences/SmallFencesPoles/"
POST_TIE = 1.1285  # m: where the wire is tied on a post (the branch's: its top)
for _s in BRANCH_SCALES:
    POLES[f"barbed_branch_{round(_s * 100)}"] = Piece(
        BRANCH, (-0.06, 0.06, 0.0, round(2 * BRANCH_HALF * _s, 3), -0.06, 0.06), "rally_wood", loose=True,
        place=((0.0, round(BRANCH_HALF * _s, 5), 0.0), (0.0, 0.0, 0.0, 1.0), _s), mass=BRANCH_KG,
    )  # fmt: skip
POLES["barbed_post"] = Piece(
    FENCE_POLES + "SM_SmallFencesPole4", (-0.05, 0.05, 0.0, 1.129, -0.05, 0.05), "rally_wood", loose=True,
    materials=(FENCE_POLES + "MI_WoodenFenceXfrobaziySisteron",),
)  # fmt: skip
BARBED_LEAN = {"branch": 8.0, "post": 5.0}  # degrees a pole leans at most, any way
PIECES |= _scenery()  # (after BRANCH, which it uses)
# the game's barbed wire tape (its height, rows and material its class's own), as tight as the game's stages have it
BARBED_CLASS = "/Game/Data/Environments/Common/BC_LargeTapeActorBarbedWireFence"
BARBED_TENSION = 0.6
BARBED_ROWS = (0.12, 0.40, 0.66)  # m below the tie: its three wires (the game's texture: 15, 50 and 83 % of its 0.8 m)
BARBED_SAG = 0.03  # m a wire hangs between two poles in the preview
# drawn as a band where the game's cannot be placed: one wire, its texture made here (write_barbed)
BARBED_TEXTURE, BARBED_H, BARBED_REPEAT = "render/barbed_wire.dds", 0.02, 0.5
# the game's safety netting (BC_LargeTapeActor: its 0.8 m height, three rows, orange material the class's own) on the
# tape's wooden stake, tied where the game's stages tie it on that stake (0.5 m above its middle), as tight as theirs
NET_CLASS = "/Game/Data/Environments/Common/BC_LargeTapeActor"
NET_TENSION = 0.6
NET_TIE = STAKE_LIFT + 0.5  # m above the ground, the stake standing
NET_LEAN = 3.0  # degrees a stake leans at most, any way
NET_H, NET_SAG = 0.8, 0.08  # m: the netting's height below the tie, how much it hangs between two stakes in the preview
# drawn as a band where the game's cannot be placed: orange netting, its texture made here (write_net)
NET_TEXTURE, NET_REPEAT = "render/safety_net.dds", 0.5
NET_RGB = (232, 92, 16)

# the game's spectators: mesh folder -> (material name's stem, its hands-in-pockets set); by their clothes
_SUMMER = ("Amit_Summer", "Carla_Summer", "Isabelle_Summer", "James_Summer", "Nathan_Summer", "Rin_Summer")
_AUTUMN = ("Christine_Autumn", "Corey_Autumn", "Janet_Autumn", "Paige_Autumn", "Ryo_Autumn", "Simon_Autumn")
_WINTER = ("Carla_Winter", "Corey_Winter", "Isabelle_Winter", "Otto_Winter", "Philip_Winter", "Tori_Winter")
_POCKETS_2 = ("Carla_Summer", "Carla_Winter", "Corey_Autumn")
PERSON = (-0.25, 0.25, 0.0, 1.75, -0.15, 0.15)
POSES = ("standing", "standing", "pockets", "talking")  # standing twice: half of them

# What a spectator wears: the 12 pairs in DA_CrowdClothesCustomizations, in linear RGB (not sRGB).
CLOTHES = (
    (0x0F3313, 0x11131F),  # green
    (0x0A0A0A, 0x1B2538),  # black
    (0x0D101A, 0x36260F),  # navy, brown trousers
    (0x36414C, 0x131620),  # grey
    (0x868683, 0x2A3B45),  # white, blue trousers
    (0x6E0905, 0x0F1A26),  # red
    (0x7E2A00, 0x201F0F),  # orange
    (0x3F4026, 0x794524),  # olive
    (0x88827C, 0x0B1F1B),  # white, green trousers
    (0x691B1C, 0x1E1A26),  # brick red
    (0x6B3215, 0x332C30),  # copper
    (0x1E261F, 0x25202E),  # dark green
)
SKINS = 4


def _dress(clothes: int, skin: int) -> list[int]:
    """Per-instance material inputs: animation frame, shirt+skin, trousers (32-bit patterns)."""
    shirt, trousers = CLOTHES[clothes]
    return [0, shirt << 8 | skin, trousers << 8]


HOLDS = (("phone", 0.24), ("camera", 0.05), ("flag", 0.015), ("flag_long_pole", 0.01), ("smoke", 0.01))


def _living(rng: np.random.Generator, clothes: int, skin: int) -> dict:
    """Data consumed by the game's living crowd builder when enabled for this stage."""
    out = {"who": int(rng.integers(24)), "clothes": clothes, "skin": skin}
    at = rng.random() - np.cumsum([share for _, share in HOLDS])
    return out | ({"holds": HOLDS[int(np.argmax(at < 0))][0]} if (at < 0).any() else {})



def _crowd(name: str, pose: str) -> dict:
    """acr_render of a person in a pose. The mesh's own material draws the bind pose (arms out); the pose is in the
    game's baked animation materials, one per LOD slot of the mesh."""
    act = {"standing": "DA_StandingAnimations", "talking": "DA_TalkingAnimations",
           "pockets": f"DA_HandsPocket0{2 if name in _POCKETS_2 else 1}_Animations"}[pose]  # fmt: skip
    g = game_mesh(f"{CROWD}{name}/SM_{name}_Generated")
    g["materials"] = [f"{CROWD}{name}/{act}/LOD{k}/MI_{name}_Generated_AnimLOD{k}" for k in range(3)] + [None]
    return g


def _template(key: str, p: Piece, game: dict) -> dict:
    x0, x1, y0, y1, z0, z1 = p.size
    shapes = []
    if p.solid and p.shapes:
        for k, (kind, dims, c) in enumerate(p.shapes):
            shapes.append(collider(f"{key}_{k}", kind, dims, list(c), *p.solid))
    elif p.solid:
        c = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        kind = "cylinder" if p.round else "box"
        dims = (
            {"radius": (x1 - x0) / 2, "height": y1 - y0}
            if p.round
            else {"width": round(x1 - x0, 3), "height": round(y1 - y0, 3), "length": round(z1 - z0, 3)}
        )
        shapes.append(collider(key, kind, dims, [round(v, 3) for v in c], *p.solid))
    loose = {"knock_over": True, **({"mass_kg": p.mass} if p.mass else {})} if p.loose else {}
    return {"on_road": True, **loose, **template(key, "acr-map-generator rally day", shapes, game, decor=not p.solid)}


def templates(kinds, people) -> dict[str, dict]:
    """The templates of these kinds (and POLES' names), and of these people ((name, pose))."""
    out = {}
    for k in sorted(kinds):
        p = PIECES.get(k) or POLES.get(k) or LIGHTS[k]
        g = game_mesh(p.mesh, p.lod)
        if p.place:
            at, rot, k_ = p.place
            g["transform"] |= {"position": list(at), "rotation": list(rot), "scale": [k_, k_, k_]}
        if p.materials:
            g["materials"] = list(p.materials)
        if p.material:
            g["material"] = p.material
        if k == "bale_right":
            g["transform"]["position"], g["transform"]["rotation"] = [0.0, BALE_FLIP, 0.0], [0.0, 0.0, 1.0, 0.0]
        if k == "crowd_barrier":
            g["transform"]["position"] = [BARRIER.shift, 0.0, 0.0]
        if k == "stake":
            g["transform"]["position"] = [0.0, STAKE_LIFT, 0.0]
        out[PREFIX + k] = _template(PREFIX + k, p, g)
    for name, pose in sorted(people):
        key = f"{PREFIX}person_{name}_{pose}"
        out[key] = _template(key, Piece("", PERSON, "rally_person"), _crowd(name, pose))
    return out


# --- where they are, in the Stage IR's frame ---


def _turn(heading: float, front: str) -> float:
    """The template's turn (rad, east towards north) that points its front at a heading: unturned, a sign's front (z)
    looks south, a vehicle's (x) east."""
    return float(np.radians((180.0 if front == "y" else 90.0) - heading))


def _lying(yaw: float, g_e: float, g_n: float) -> list[float]:
    """The rotation turned `yaw` about the vertical and laid on ground rising g_e, g_n per m to the east, north."""
    up = np.array([-g_e, 1.0, g_n])  # IR: x east, y up, z south
    up /= np.linalg.norm(up)
    x = np.array([np.cos(yaw), 0.0, -np.sin(yaw)])
    x -= up * (x @ up)
    x /= np.linalg.norm(x)
    return np.round(quat(np.column_stack([x, up, np.cross(x, up)])), 6).tolist()


def _poles(line: np.ndarray) -> np.ndarray:
    """Where a tape's poles go (n, 2): at each of the line's points and every POLE_GAP m at most between them."""
    pts = [line[:1]]
    for a, b in zip(line[:-1], line[1:]):
        n = max(1, int(np.ceil(np.hypot(*(b - a)) / POLE_GAP)))
        pts.append(a + (b - a) * (np.arange(1, n + 1) / n)[:, None])
    return np.vstack(pts)


def _spaced(line: np.ndarray, gap: float) -> np.ndarray:
    """Points along a line (n, 2) evenly apart, `gap` m at most, from its first point to its last: the barbed wire's
    poles (its points are a gap apart along the road, a little more beyond the edge of a bend)."""
    d = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
    t = np.linspace(0.0, d[-1], max(1, int(np.ceil(d[-1] / gap))) + 1)
    return np.column_stack([np.interp(t, d, line[:, 0]), np.interp(t, d, line[:, 1])])


def _joints(line: np.ndarray) -> np.ndarray:
    """Where crowd barriers along a line meet (n, 2): at each of its points, and between two as many whole pieces as
    come nearest to their length (each then drawn a little longer or shorter). Points closer than SHORT m to the last
    are left out; fewer than two: no barrier."""
    pts = [line[0]]
    for b in line[1:]:
        a = pts[-1]
        length = np.hypot(*(b - a))
        if length < SHORT:
            continue
        n = max(1, round(length / BARRIER.seg))
        pts.extend(a + (b - a) * (np.arange(1, n + 1) / n)[:, None])
    return np.array(pts)


def _edge(poles: np.ndarray) -> np.ndarray:
    """The tape's upper edge (m, 3) between its poles (n, 3: E, N, height), hanging a little."""
    return _hung(poles + [0, 0, TAPE_TOP], TAPE_SAG)


def _hung(top: np.ndarray, sag: float) -> np.ndarray:
    """A line (m, 3) through these points (n, 3: E, N, height) that hangs `sag` m between two."""
    u = np.linspace(0, 1, 5)[:-1]
    edge = (top[:-1, None] + (top[1:] - top[:-1])[:, None] * u[None, :, None]).reshape(-1, 3)
    edge[:, 2] -= np.tile(sag * 4 * u * (1 - u), len(top) - 1)
    return np.vstack([edge, top[-1:]])


def _tape(key: str, poles: np.ndarray, ids: list[str], color: str | None = None) -> tuple[dict, tuple]:
    """The template of the tape between these poles (n, 3: E, N, height; their instances' ids), in metres from the first
    one, and its preview mesh."""

    def local(p: np.ndarray) -> np.ndarray:
        d = p - poles[0]
        return np.round(np.column_stack([d[:, 0], d[:, 2], 0.0 - d[:, 1]]), 3)

    line, ties = local(_edge(poles)), local(poles + [0, 0, TAPE_TOP - TAPE_H / 2])
    return {
        "on_road": True,
        "acr_strip": {
            "texture": TAPE_TEXTURE[color],
            "height_m": TAPE_H,
            "repeat_m": TAPE_REPEAT,
            "line": line.tolist(),
        },
        "acr_tape": {"poles": ids, "ties": ties.tolist(), "material": TAPE_GAME[color], "tension": TAPE_TENSION},
        **template(key, "acr-map-generator rally day", [], None, decor=True),
    }, (*_ribbon(line), f"rally_tape_{color}" if color else "rally_tape")


def _leant(rng, lean: float) -> np.ndarray:
    """A pole's rotation (IR frame): turned any way about the vertical, then leant up to `lean` degrees any way."""
    yaw, by, way = rng.uniform(0, 2 * np.pi), np.radians(rng.uniform(0, lean)), rng.uniform(0, 2 * np.pi)
    x = np.array([np.cos(yaw), 0.0, -np.sin(yaw)])
    turn = np.column_stack([x, [0.0, 1.0, 0.0], np.cross(x, [0.0, 1.0, 0.0])])
    a = np.array([np.cos(way), 0.0, np.sin(way)])  # about a level axis
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return (np.eye(3) + np.sin(by) * k + (1 - np.cos(by)) * k @ k) @ turn


def _barbed(key: str, ties: np.ndarray, at: np.ndarray, ids: list[str]) -> tuple[dict, tuple]:
    """The template of the barbed wire tied at these points (n, 3: E, N, height; its poles' instances' ids), in metres
    from `at` (the first pole's foot), and its preview mesh: its three wires."""

    def local(p: np.ndarray) -> np.ndarray:
        d = p - at
        return np.round(np.column_stack([d[:, 0], d[:, 2], 0.0 - d[:, 1]]), 3)

    wires = [local(_hung(ties - [0, 0, h], BARBED_SAG)) for h in BARBED_ROWS]
    return {
        "on_road": True,
        "acr_strip": {
            "texture": BARBED_TEXTURE,
            "height_m": BARBED_H,
            "repeat_m": BARBED_REPEAT,
            "line": (wires[0] + [0.0, BARBED_H / 2, 0.0]).tolist(),
        },
        "acr_tape": {"poles": ids, "ties": local(ties).tolist(), "class": BARBED_CLASS, "tension": BARBED_TENSION},
        **template(key, "acr-map-generator rally day", [], None, decor=True),
    }, (*_ribbon(*wires, h=0.01), "rally_wire")


def _net(key: str, ties: np.ndarray, at: np.ndarray, ids: list[str]) -> tuple[dict, tuple]:
    """The template of the safety netting tied at these points (n, 3: E, N, height; its stakes' instances' ids), in
    metres from `at` (the first stake's foot), and its preview mesh: a band NET_H m high hanging from the ties."""

    def local(p: np.ndarray) -> np.ndarray:
        d = p - at
        return np.round(np.column_stack([d[:, 0], d[:, 2], 0.0 - d[:, 1]]), 3)

    top = local(_hung(ties, NET_SAG))
    return {
        "on_road": True,
        "acr_strip": {"texture": NET_TEXTURE, "height_m": NET_H, "repeat_m": NET_REPEAT, "line": top.tolist()},
        "acr_tape": {"poles": ids, "ties": local(ties).tolist(), "class": NET_CLASS, "tension": NET_TENSION},
        **template(key, "acr-map-generator rally day", [], None, decor=True),
    }, (*_ribbon(top, h=NET_H), "rally_net")


def build(objects: list[dict], track: Track, origin, livery: str = "spain", winter: bool = False, seed: int = 1,
          side_roads=(), stand=None) -> tuple[dict | None, dict]:  # fmt: skip
    """The IR `objects` block (None: nothing) and the preview meshes {template: (positions, normals, triangles,
    material)} of the rally day's objects (E, N: rally.place's, or the stage file's). stand(points) -> heights: the
    ground as built (None: the track's). livery: an ambulance's without a model."""
    if not objects:
        return None, {}
    stand = stand or track.height
    ox, oy = origin
    rng = np.random.default_rng([seed, 0xC0A7])
    dress = np.random.default_rng([seed, 0xC107])  # independent: does not change who or their pose
    living = np.random.default_rng([seed, 0xC207D])  # independent of placement and clothing
    who = _WINTER if winter else _SUMMER + _AUTUMN
    points = [(i, o) for i, o in enumerate(objects) if o["kind"] not in (*LINES, BARBED_WIRE, SAFETY_NET)]
    instances: list[dict] = []
    used: set[str] = set()
    people: set[tuple[str, str]] = set()
    strips: dict[str, dict] = {}
    meshes: dict[str, tuple] = {}

    def add(i: str, tpl: str, e: float, n: float, z: float, rot, scale=None, **extra) -> None:
        instances.append({
            "id": f"rally_{i}", "template": PREFIX + tpl, "kind": "basic", "tag": None,
            "transform": {"position": [round(float(e - ox), 3), round(float(z), 3), round(float(oy - n), 3)],
                          "rotation": rot, "scale": scale, "matrix": None},
            **extra,
        })  # fmt: skip

    tapes = {i: _poles(np.asarray(o["line"], float)[:, :2]) for i, o in enumerate(objects) if o["kind"] == "tape"}
    p = np.vstack([np.empty((0, 2)), *tapes.values()])  # every tape's poles
    xy = np.array([o["xy"] for _, o in points], float).reshape(-1, 2)

    def soft(q: np.ndarray) -> np.ndarray:  # a stake goes into the ground: not on the road nor at a side road's mouth
        return (track.locate(q)[2] > 0.3) & ~SideRoads(side_roads).near(q, 2.0)

    names = [
        name({"model": livery, **{k: v for k, v in o.items() if v}} if o["kind"] == "ambulance" else o)
        for _, o in points
    ]
    if hard := [j for j, (_, o) in enumerate(points) if o["kind"] == "distance_sign"]:
        for j, stuck in zip(hard, soft(xy[hard])):
            names[j] += "" if stuck else FOOT
    piece_of = {**POLES, **PIECES}
    scales: list[list[float] | None] = [None] * len(points)
    for j, (_, o) in enumerate(points):  # the scenery whose piece or size is not its name's
        if o["kind"] == "arch":
            xy[j], w, sx = _arch_at(track, xy[j])
            names[j], scales[j] = f"{names[j]}_{w}", [round(sx, 4), 1.0, 1.0] if sx > 1 else None
        elif o["kind"] in ("boulder", "fallen_branch"):
            size = float(names[j].rsplit("_", 1)[1].removesuffix("m"))
            if o["kind"] == "boulder":
                names[j] = f"boulder_{BOULDERS[int(abs(xy[j]).sum() * 10) % len(BOULDERS)]}"
                k = size / PIECES[names[j]].size[1] / 2
            else:
                names[j], k = "fallen_branch", size / (2 * BRANCH_HALF)
            scales[j] = [round(float(k), 4)] * 3
    lie = np.array([getattr(piece_of.get(k), "tilt", False) for k in names], bool)
    # the ground under each, and about what lies on it (its slope): as far out as the piece reaches, 0.3 to 1.2 m
    far = np.array([np.clip(piece_of[k].size[1], 0.3, 1.2) if t else 0.0 for k, t in zip(names, lie)], float)
    about = xy[lie] + far[lie, None] * np.array([[1, 0], [-1, 0], [0, 1], [0, -1]], float)[:, None]
    z, around, foot = np.split(stand(np.vstack([xy, about.reshape(-1, 2), p])), np.cumsum([len(xy), 4 * lie.sum()]))
    around, grade = around.reshape(4, -1), np.zeros((len(xy), 2))
    grade[lie] = ((around[[0, 2]] - around[[1, 3]]) / (2 * far[lie])).T.clip(-0.35, 0.35)
    for (i, o), piece, (e, n), h, t, g, sc in zip(points, names, xy, z, lie, grade, scales, strict=True):
        kind = o["kind"]
        if kind == "spectator":
            person, pose = who[rng.integers(len(who))], POSES[rng.integers(len(POSES))]
            people.add((person, pose))
            clothes, skin = int(dress.integers(len(CLOTHES))), int(dress.integers(SKINS))
            add(
                f"{kind}_{i}",
                f"person_{person}_{pose}",
                e,
                n,
                h,
                yaw_quat(_turn(o["heading"], "y")),
                custom_data=_dress(clothes, skin),
                crowd=_living(living, clothes, skin),
            )
            continue
        used.add(piece)
        yaw = _turn(o["heading"], piece_of[piece].front)
        rot = _lying(yaw, *g) if t else yaw_quat(yaw)
        if kind in ("house", "arch"):
            h = _footing(stand, piece_of[piece], kind, np.array([e, n]), yaw, sc, float(h))
        elif kind == "boulder":
            h -= ROCK_SINK * piece_of[piece].size[3] * sc[0]
        add(f"{kind}_{i}", piece, e, n, h, rot, sc)
        if kind == "ambulance":
            used.add(piece + "_lights")
            add(f"{kind}_{i}_lights", piece + "_lights", e, n, h, rot)
        if kind == "junction_arrow":
            used.add("arrow_pole")
            add(f"{kind}_{i}_pole", "arrow_pole", e, n, h, rot)

    if tapes:
        ends = np.cumsum([len(q) for q in tapes.values()])[:-1]
        stood = zip(tapes, np.split(np.column_stack([p, foot]), ends), np.split(soft(p), ends))
    else:
        stood = ()
    for i, poles, in_ground in stood:
        for k, ((e, n, h), stake) in enumerate(zip(poles, in_ground)):
            used.add(w := "stake" if stake else "pole")
            add(f"tape_{i}_{k}", w, e, n, h, [0.0, 0.0, 0.0, 1.0])
        key = f"{PREFIX}tape_{i}"  # a template of its own
        strips[key], meshes[key] = _tape(
            key, poles, [f"rally_tape_{i}_{k}" for k in range(len(poles))], objects[i].get("color")
        )
        add(f"tape_{i}", f"tape_{i}", *poles[0], [0.0, 0.0, 0.0, 1.0])

    for i, o in enumerate(objects):  # each pole turned and leant its own way, a branch as big as it comes
        if o["kind"] != BARBED_WIRE:
            continue
        kind = o.get("poles") or "branch"
        at = _spaced(np.asarray(o["line"], float)[:, :2], BARBED_GAP[kind])
        at = np.column_stack([at, stand(at)])
        pick = np.random.default_rng([seed, 0xBA4B, o.get("run", i)])
        ties = []
        for k, (e, n, h) in enumerate(at):
            r = _leant(pick, BARBED_LEAN[kind])
            if kind == "branch":
                sc = BRANCH_SCALES[pick.integers(len(BRANCH_SCALES))]
                tpl, up = f"barbed_branch_{round(sc * 100)}", 2 * BRANCH_HALF * sc
            else:
                tpl, up = "barbed_post", POST_TIE
            used.add(tpl)
            add(f"barbed_{i}_{k}", tpl, e, n, h, np.round(quat(r), 6).tolist())
            v = r @ [0.0, up, 0.0]  # IR: x east, y up, z south
            ties.append([e + v[0], n - v[2], h + v[1]])
        key = f"{PREFIX}barbed_{i}"  # a template of its own
        ids = [f"rally_barbed_{i}_{k}" for k in range(len(at))]
        strips[key], meshes[key] = _barbed(key, np.array(ties), at[0], ids)
        add(f"barbed_{i}", f"barbed_{i}", *at[0], [0.0, 0.0, 0.0, 1.0])

    for i, o in enumerate(objects):  # each stake turned and leant its own way
        if o["kind"] != SAFETY_NET:
            continue
        at = _spaced(np.asarray(o["line"], float)[:, :2], NET_GAP)
        at = np.column_stack([at, stand(at)])
        pick = np.random.default_rng([seed, 0x5AFE, o.get("run", i)])
        ties = []
        for k, (e, n, h) in enumerate(at):
            r = _leant(pick, NET_LEAN)
            used.add("stake")
            add(f"net_{i}_{k}", "stake", e, n, h, np.round(quat(r), 6).tolist())
            v = r @ [0.0, NET_TIE, 0.0]  # IR: x east, y up, z south
            ties.append([e + v[0], n - v[2], h + v[1]])
        key = f"{PREFIX}net_{i}"  # a template of its own
        ids = [f"rally_net_{i}_{k}" for k in range(len(at))]
        strips[key], meshes[key] = _net(key, np.array(ties), at[0], ids)
        add(f"net_{i}", f"net_{i}", *at[0], [0.0, 0.0, 0.0, 1.0])

    for i, o in enumerate(objects):
        if o["kind"] != "crowd_barrier":
            continue
        at = _joints(np.asarray(o["line"], float)[:, :2])
        if len(at) < 2:  # too short for one piece
            continue
        t = np.gradient(at, axis=0)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        z = feet_height(stand, at, np.column_stack([-t[:, 1], t[:, 0]]), BARRIER.feet)
        feet = np.column_stack([at[:, 0] - ox, z, oy - at[:, 1]])
        for k, (a, b) in enumerate(zip(feet, feet[1:])):
            used.add("crowd_barrier")
            across = np.cross(b - a, [0.0, 1.0, 0.0])  # the same both ways: either side may face the road
            instances.append({
                "id": f"rally_crowd_barrier_{i}_{k}", "template": PREFIX + "crowd_barrier", "kind": "basic", "tag": None,
                "transform": piece_transform(a, b, across, BARRIER.seg),
            })  # fmt: skip

    if not instances:  # a crowd barrier too short for one piece
        return None, {}
    tpls = {**templates(used, people), **strips}
    for key in tpls:
        if key not in meshes:
            meshes[key] = _stand_in(key)
    unique_ids(instances)
    return {
        "sources": {"producer": "acr-map-generator rally day (by rules, or placed by hand)"},
        "corridor_m": None,
        "instances_total": len(instances),
        "instances_in_corridor": len(instances),
        "render": {
            "file": "render/objects.glb",
            "materials": None,
            "prototypes": len(meshes),
            "triangles": int(sum(len(m[2]) for m in meshes.values())),
        },
        "templates": tpls,
        "instances": instances,
        "rally": _tally(Counter(o["kind"] for o in objects)),
    }, meshes


def _tally(counts: Counter) -> dict[str, int]:
    """How many of each kind, in the order of the groups (the IR `objects` block's `rally`)."""
    return {k: counts[k] for g in GROUPS.values() for k in g if counts[k]} | {
        k: counts[k] for k in (BARBED_WIRE, SAFETY_NET) if counts[k]
    }


def _ribbon(*lines: np.ndarray, h: float = TAPE_H):
    """The tape as drawn (each line: an upper edge, h m high), seen from both sides."""
    ns, qs = [], []
    for line in lines:
        a, b, d = line[:-1], line[1:], np.diff(line, axis=0)
        n = (
            np.column_stack([-d[:, 2], np.zeros(len(d)), d[:, 0]])
            / np.maximum(np.hypot(d[:, 0], d[:, 2]), 1e-9)[:, None]
        )
        down = np.array([0.0, -h, 0.0])
        ns.append(np.stack([n, -n], axis=1).reshape(-1, 3))
        qs.append(np.repeat(np.stack([a, b, b + down, a + down], axis=1), 2, axis=0))
    return quad_mesh(np.vstack(ns), np.vstack(qs))


def _footing(stand, p: Piece, kind: str, at: np.ndarray, yaw: float, scale, z: float) -> float:
    """The height a house or a gantry stands at, from the ground under its corners or legs (z: at its middle)."""
    x0, x1, y0, y1, z0, z1 = p.size
    sx = scale[0] if scale else 1.0
    u = np.array([np.cos(yaw), np.sin(yaw)])  # its x in E, N
    v = np.array([np.sin(yaw), -np.cos(yaw)])  # its z
    if kind == "arch":
        legs = stand(at + np.array([s * (x1 - ARCH_LEG / 2) * sx * u for s in (-1, 1)]))
        return float(np.clip(np.nanmin(np.r_[legs, z]), z - ARCH_SINK, z))
    corners = stand(at + np.array([a * u + b * v for a in (x0, x1) for b in (z0, z1)]))
    depth = -next(m.z0 for m in HOUSES.values() if m.path == p.mesh)
    return float(min(z, np.nanmin(np.r_[corners, z]) + depth - HOUSE_SINK))


def _stand_in(key: str):
    """A preview's box for a piece the builder draws with the game's mesh."""
    kind = key.removeprefix(PREFIX)
    if kind.startswith("person_"):
        return (*box(*PERSON), "rally_person")
    if kind in LIGHTS:
        return (*box(-0.2, 0.4, 2.7, 2.85, -0.7, 0.7), "rally_blue")
    if kind == "crowd_barrier":
        mesh, look = line_prop_mesh("crowd_barrier_line", BARRIER.seg)
        return (*mesh, look)
    p = PIECES.get(kind) or POLES[kind]
    x0, x1, y0, y1, z0, z1 = p.size
    if kind.startswith("arch_"):  # two legs and the beam
        a, b = x0 + ARCH_LEG, x1 - ARCH_LEG
        parts = (box(x0, a, 0, y1, z0, z1), box(b, x1, 0, y1, z0, z1), box(a, b, ARCH_LEG_H, y1, z0, z1, True))
        return (*_joined(*parts), p.look)
    if kind.startswith("house_"):  # walls and a gable roof along x
        eaves = 0.65 * y1
        roof = [
            ((0.0, (z1 - z0) / 2, y1 - eaves), [(x0, eaves, z1), (x1, eaves, z1), (x1, y1, 0), (x0, y1, 0)]),
            ((0.0, (z1 - z0) / 2, eaves - y1), [(x1, eaves, z0), (x0, eaves, z0), (x0, y1, 0), (x1, y1, 0)]),
            ((1.0, 0.0, 0.0), [(x1, eaves, z1), (x1, eaves, z0), (x1, y1, 0), (x1, y1, 0)]),
            ((-1.0, 0.0, 0.0), [(x0, eaves, z0), (x0, eaves, z1), (x0, y1, 0), (x0, y1, 0)]),
        ]
        roof = [(np.asarray(n) / np.linalg.norm(n), q) for n, q in roof]
        return (*_joined(box(x0, x1, y0, eaves, z0, z1), quads(roof)), p.look)
    return (*box(*p.size), p.look)


def _joined(*meshes):
    """Meshes (positions, normals, triangles) as one."""
    at = np.cumsum([0, *(len(m[0]) for m in meshes[:-1])])
    return (
        np.vstack([m[0] for m in meshes]),
        np.vstack([m[1] for m in meshes]),
        np.vstack([m[2] + k for m, k in zip(meshes, at, strict=True)]).astype(meshes[0][2].dtype),
    )


def write_tape(ir_dir: Path) -> int:
    """The tapes' textures (TAPE_TEXTURE) in the Stage IR folder: red and white stripes at a slant, one repeat wide, and
    the plain ones; their bytes."""
    from .dds import write_bc1_dds

    w, h = 128, 128  # square: mip_chain's
    x, y = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
    red = (x + y * TAPE_H / TAPE_REPEAT) % 1.0 < 0.5
    size = 0
    for color, name in TAPE_TEXTURE.items():
        a, b = (color, color) if color else ("red", "white")
        img = np.where(red[..., None], np.array(TAPE_RGB[a]), np.array(TAPE_RGB[b])).astype(np.uint8)
        path = Path(ir_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        size += write_bc1_dds(path, img)
    return size


def write_barbed(ir_dir: Path) -> int:
    """The barbed wire's texture (BARBED_TEXTURE) in the Stage IR folder: a twisted steel wire lit from above, one
    repeat wide, with a barb every quarter of it; its bytes."""
    from .dds import write_bc1_dds

    w, h = 128, 128  # square: mip_chain's
    x, y = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
    shade = 0.55 + 0.45 * np.sin(np.pi * y) - 0.12 * ((x * 32 + y * 2) % 1.0 < 0.3)  # round, its two strands twisted
    barb = np.abs((x * 4 + 0.5) % 1.0 - 0.5) < 0.04
    img = np.where(barb, 0.35, shade)[..., None] * np.array([150.0, 154.0, 158.0])
    path = Path(ir_dir) / BARBED_TEXTURE
    path.parent.mkdir(parents=True, exist_ok=True)
    return write_bc1_dds(path, img.clip(0, 255).astype(np.uint8))


def write_net(ir_dir: Path) -> int:
    """The safety netting's texture (NET_TEXTURE) in the Stage IR folder: orange cords in a diamond mesh, one repeat
    wide, the holes dark (the band has no see-through); its bytes."""
    from .dds import write_bc1_dds

    w, h = 128, 128  # square: mip_chain's
    x, y = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
    k = NET_H / NET_REPEAT  # the band's height over its repeat: the holes square on it
    cord = (np.abs((x * 8 + y * 8 * k) % 1.0 - 0.5) > 0.36) | (np.abs((x * 8 - y * 8 * k) % 1.0 - 0.5) > 0.36)
    edge = (y < 0.03) | (y > 0.97)  # its cords along the top and the bottom
    img = np.where((cord | edge)[..., None], np.array(NET_RGB, float), np.array(NET_RGB, float) * 0.22)
    path = Path(ir_dir) / NET_TEXTURE
    path.parent.mkdir(parents=True, exist_ok=True)
    return write_bc1_dds(path, img.clip(0, 255).astype(np.uint8))


# --- a stage's own ---


def side_roads_of(stage) -> list[tuple[np.ndarray, float]]:
    """The kept side roads (working CRS) and about half their width: their surface tells a road from a track."""
    from ..core import manifest

    path = manifest.layer_path(stage.area, "junctions")
    if path is None or not path.exists():
        return []
    out = []
    for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
        p, c = f["properties"], f["geometry"]["coordinates"]
        if p.get("enabled", True) and len(c) > 1:
            out.append((np.array(c, float)[:, :2], 2.75 if "Tarmac" in str(p.get("acr_surface")) else 2.0))
    return out


def _standing(stage) -> np.ndarray | None:
    """E, N of the trees and buildings the stage draws ([scenery], and those planted by hand), or None."""
    from ..core.planting import planted

    out = [(t["x"], t["y"]) for t in planted(stage)]
    for name in ("trees", "buildings") if stage.config.scenery.enabled else ():
        f = stage.area.data_dir / "scenery" / f"{name}.json"
        if f.exists():
            rows = json.loads(f.read_text(encoding="utf-8"))[name]
            for t in rows:
                r = 0.0 if name == "trees" else min(t["length"], t["width"]) / 2
                out.append((t["x"], t["y"]))
                if r > 3:  # a building: its corners too
                    c, s = np.cos(t["angle"]) * t["length"] / 2, np.sin(t["angle"]) * t["length"] / 2
                    out += [(t["x"] + c, t["y"] + s), (t["x"] - c, t["y"] - s)]
    return np.array(out, float) if out else None


def _buildings(stage) -> np.ndarray | None:
    """The footprints of the buildings the stage draws ([scenery]): E, N, length, width, angle; or None."""
    f = stage.area.data_dir / "scenery" / "buildings.json"
    if not stage.config.scenery.enabled or not f.exists():
        return None
    rows = json.loads(f.read_text(encoding="utf-8"))["buildings"]
    return np.array([(b["x"], b["y"], b["length"], b["width"], b["angle"]) for b in rows], float) if rows else None


def where_of(stage, road, sec, runs, side_roads) -> Where:
    """What the rules go by (road, sec: stage_ir's; runs: the roadside's as built)."""
    return Where(
        sec.start, sec.finish, sec.plan.stop, sec.s0, sec.s1, side_roads, runs, road.props.get("structures", []),
        _standing(stage), _buildings(stage),
    )  # fmt: skip


def placed(stage, objects) -> list[dict]:
    """Objects of the stage file (core.rally.RallyObject: [rally] objects, a variant's rally; None: none) in the working
    CRS."""
    from pyproj import Transformer

    objs = objects or []
    if not objs:
        return []
    t = Transformer.from_crs("EPSG:4326", stage.area.crs, always_xy=True)
    ll = np.array([p for o in objs for p in (o.line or [o.at])], float)
    xy = np.column_stack(t.transform(ll[:, 0], ll[:, 1]))
    out, i = [], 0
    for o in objs:
        n = len(o.line or [0])
        q = xy[i : i + n]
        i += n
        out.append(
            {"kind": o.kind, "line": q, "color": o.color}
            if o.line
            else {"kind": o.kind, "xy": tuple(q[0]), "heading": o.heading, "model": o.model, "color": o.color}
        )
    return out


def lonlat(stage, objects: list[dict]) -> list[dict]:
    """Objects in the working CRS as the stage file has them."""
    from pyproj import Transformer

    if not objects:
        return []
    t = Transformer.from_crs(stage.area.crs, "EPSG:4326", always_xy=True)
    xy = np.vstack([np.atleast_2d(o["line"] if o["kind"] in LINES else o["xy"]) for o in objects])
    ll = np.round(np.column_stack(t.transform(xy[:, 0], xy[:, 1])), 7)
    out, i = [], 0
    for o in objects:
        n = len(o["line"]) if o["kind"] in LINES else 1
        q = ll[i : i + n].tolist()
        i += n
        out.append(
            (
                {"kind": o["kind"], "line": q}
                if o["kind"] in LINES
                else {"kind": o["kind"], "at": q[0], "heading": round(o["heading"], 1) % 360}
            )
            | {k: o[k] for k in ("model", "color", "group") if o.get(k)}
        )
    return out


def stage_objects(
    stage, road, sec, ground, origin, mesh=None, drives=()
) -> tuple[dict | None, dict, list[str], dict[str, list[dict]]]:
    """The IR's rally day of a stage being exported, with the tapes, barbed wire and safety netting along the road
    ([roadside] tape_line, barbed_wire, safety_net; they are there without [rally] too): (objects block, preview meshes,
    notes, each drive's own objects: drive_objects). ground: the land for the rules; mesh (mesh_ground.MeshGround): the
    one built, which everything stands on. drives: the variants placed (export/variants.py): with them, the objects of
    the kinds each drive has of its own (core.rally.DRIVE_KINDS) are each drive's (drive_objects), not in the block."""
    from ..core.stage import CATEGORY

    cfg = stage.config.rally
    track = Track(road.cl, (road.hl, road.hr), road.cf, ground)
    roads, notes = side_roads_of(stage), []
    objs = placed(stage, cfg.objects) if cfg.enabled else []
    xy = np.array([o["line"][0] if o["kind"] in LINES else o["xy"] for o in objs], float).reshape(-1, 2)
    if len(objs):  # beside the part of the road that is built only
        m, _, edge = track.locate(xy)
        keep = (m >= sec.s0) & (m <= sec.s1) & (edge < 200)
        if not keep.all():
            notes.append(f"{int((~keep).sum())} objects left out: not beside the road that is built")
            objs = [o for o, k in zip(objs, keep) if k]
        # placed before the buildings were found, or by hand
        inside = int(in_buildings(_buildings(stage), [o["xy"] for o in objs if o["kind"] == "spectator"]).sum())
        if inside:
            notes.append(f"{inside} spectators stand in a building: By rules (3 · Props, Spectators) places them again")
    own = [o for o in objs if o["kind"] in DRIVE_KINDS] if drives else []  # the full stage's own
    if drives:
        objs = [o for o in objs if o["kind"] not in DRIVE_KINDS]
    objs = [*objs, *tape_lines(stage, road.cl, (road.hl, road.hr), road.s, sec.s0, sec.s1)]
    winter = CATEGORY.get(stage.config.route.surface) == "Snow"  # the spectators' clothes
    livery = livery_of(stage.config.location.country)

    def stand(xy):
        z = track.height(xy)
        on = z if mesh is None else mesh.height(xy, z)
        return np.where(np.isnan(on), z, on)

    obj, meshes = build(objs, track, origin, livery, winter, cfg.seed, roads, stand)
    mine: dict[str, list[dict]] = {}
    if drives and cfg.enabled:
        lists, said = drive_lists(stage, own, track, sec, drives, ground)
        obj, mine, more = drive_objects(obj, lists, origin, livery, winter, cfg.seed, roads, stand)
        meshes |= more
        notes += said
    return obj, meshes, notes, mine


def drive_lists(stage, full: list[dict], track: Track, sec, drives, ground) -> tuple[dict, list[str]]:
    """Each drive's own objects (E, N) as placed (3 · Props), with the road it is driven along: {drive: (objects,
    track)}, and the notes. full: the full stage's own ("full"), beside its road (track, sec); a variant's are its
    [[variants]] rally (drives: export/variants.Drive), those beside the part of the road it is built with. Notes: a
    variant with none placed yet (while the full stage has some), its own left out, and a start or finish sign
    further than FAR_SIGN from that drive's start or finish (placed before its points were moved, or it was turned)."""
    out, notes = {"full": (full, track)}, _far("the full stage", full, track, sec)
    for d in drives:
        v = d.variant
        t = Track(d.road.cl, (d.road.hl, d.road.hr), d.road.cf, ground)
        objs = placed(stage, v.rally)
        notes += _far(v.name, objs, t, d.sec)
        if objs:
            m, _, edge = t.locate(np.array([o["xy"] for o in objs], float))
            keep = (m >= d.sec.s0) & (m <= d.sec.s1) & (edge < 200)
            if not keep.all():
                notes.append(f"{v.name}: {int((~keep).sum())} of its own objects left out: not beside its road")
                objs = [o for o, k in zip(objs, keep) if k]
        elif v.rally is None and full:
            notes.append(
                f"{v.name}: none of its own signs, points or vehicles placed yet (3 · Props: choose it, By rules)"
            )
        out[v.name] = (objs, t)
    return out, notes


def _far(name: str, objs: list[dict], track: Track, sec) -> list[str]:
    """Notes on a drive's start and finish signs that all stand further than FAR_SIGN from its start, its finish."""
    out = []
    for kind, at in (("start", sec.start), ("finish", sec.finish)):
        xy = [o["xy"] for o in objs if o["kind"] == kind]
        if xy:
            far = float(np.min(np.abs(track.locate(np.array(xy, float))[0] - at)))
            if far > FAR_SIGN:
                out.append(
                    f"{name}: its {kind} signs stand {far:.0f} m from its {kind} (3 · Props: choose it, By rules)"
                )
    return out


def shared_places(objs: list[dict]) -> np.ndarray:
    """Where the rally day's objects (rally.place's, or the stage file's) that every drive shares stand (n, 2), E, N:
    each one's place, a tape's poles and the joints of a crowd barrier's pieces; not the drives' own (DRIVE_KINDS)."""
    out = [np.empty((0, 2))]
    for o in objs:
        if o["kind"] == "tape":
            out.append(_poles(np.asarray(o["line"], float)[:, :2]))
        elif o["kind"] == "crowd_barrier":
            out.append(_joints(np.asarray(o["line"], float)[:, :2]).reshape(-1, 2))
        elif o["kind"] not in (*DRIVE_KINDS, BARBED_WIRE, SAFETY_NET) and "xy" in o:
            out.append(np.asarray(o["xy"], float)[None, :2])
    return np.vstack(out)


def drive_where(where: Where, drive) -> Where:
    """What the rules go by along one drive (export/variants.Drive), from the full stage's: its timed and built part, and
    the roadside and the bridges as they come in its direction (reversed: from the other end, the sides swapped)."""
    from .variants import reversed_runs

    sec, length = drive.sec, float(drive.road.s[-1])
    turn = (lambda rs: reversed_runs(rs, length)) if drive.variant.reverse else list
    return replace(
        where, start=sec.start, finish=sec.finish, stop=sec.plan.stop, s0=sec.s0, s1=sec.s1, runs=turn(where.runs),
        structures=turn(where.structures),
    )  # fmt: skip


def drive_objects(
    block: dict | None, lists: dict, origin, livery: str = "spain", winter: bool = False, seed: int = 1,
    side_roads=(), stand=None,
) -> tuple[dict | None, dict[str, list[dict]], dict]:  # fmt: skip
    """Each drive's own objects of a stage with variants, as placed: (the IR `objects` block with their templates
    added, {drive: its instances}, the preview meshes of the templates added). block: what every drive shares
    (build; None: nothing); lists: drive_lists's; the rest as build's. None placed for any drive: the block as it is
    and no drive's; else every drive has its list, [] for one with none. The full stage's ids are build's
    (rally_<kind>_<i>), a variant's rally_<its name>_<kind>_<i>; the block's `rally` counts the full stage's own too."""
    if not any(objs for objs, _ in lists.values()):
        return block, {}, {}
    out = block or {
        "sources": {"producer": "acr-map-generator rally day (by rules, or placed by hand)"}, "corridor_m": None,
        "instances_total": 0, "instances_in_corridor": 0,
        "render": {"file": "render/objects.glb", "materials": None, "prototypes": 0, "triangles": 0},
        "templates": {}, "instances": [], "rally": {},
    }  # fmt: skip  # the templates' place: a drive's are read from the main file's objects
    out = {**out, "templates": dict(out["templates"]), "render": dict(out["render"])}
    own, meshes = {}, {}
    for name, (objs, track) in lists.items():
        b, m = build(objs, track, origin, livery, winter, seed, side_roads, stand)
        own[name] = [] if b is None else b["instances"]
        if name != "full":
            for i in own[name]:
                i["id"] = f"rally_{name}_{i['id'].removeprefix('rally_')}"
        for k, v in (b["templates"] if b else {}).items():
            if k not in out["templates"]:
                out["templates"][k] = v
                meshes[k] = m[k]
                out["render"]["prototypes"] += 1
                out["render"]["triangles"] += len(m[k][2])
    out["rally"] = _tally(Counter(out["rally"]) + Counter(o["kind"] for o in lists["full"][0]))
    unique_ids(
        [*out["instances"], *(i for v in own.values() for i in v)]
    )  # a variant's name could make one id another's
    return out, own, meshes


def generate(stage, seed: int | None = None, course: bool = False) -> tuple[list[dict], list[str]]:
    """What the rules place for the stage now (course: the course marking too), as stage-file objects, and the notes:
    for the app (the terrain model's ground, without the ditches the build shapes)."""
    from ..core.raster import load_terrain
    from .stage_ir import _read_road, _section

    road = _read_road(stage)
    sec = _section(stage, road, None, None)
    cfg = stage.config.rally if seed is None else stage.config.rally.model_copy(update={"seed": seed})
    dtm, roads = load_terrain(stage.area), side_roads_of(stage)
    track = Track(road.cl, (road.hl, road.hr), road.cf, dtm)
    objs, notes = place(
        track, where_of(stage, road, sec, _runs(stage, road, dtm, roads, sec.start), roads), cfg, course
    )
    return lonlat(stage, objs), notes


def generate_drive(stage, name: str, kinds, course: bool = False) -> tuple[list[dict], list[str]]:
    """What the rules place of these kinds (some of core.rally.DRIVE_KINDS) along the variant `name`, as it is driven
    (course: the course marking too), as stage-file objects, and the notes: for the app, as generate. Its signs keep
    clear of what every drive shares (the stage file's objects of the other kinds). StageError: no such variant;
    PlacementError: its points do not fit on the road, as at the build."""
    from ..core.rally import DRIVE_KINDS
    from ..core.raster import load_terrain
    from ..core.stage import StageError
    from .stage_ir import _read_road, _section
    from .variants import place_variant

    v = next((v for v in stage.config.variants if v.name == name), None)
    if v is None:
        raise StageError(f"[[variants]]: no variant {name!r} (removed?)")
    road = _read_road(stage)
    sec = _section(stage, road, None, None)
    d = place_variant(stage, road, sec, v)
    cfg = stage.config.rally
    dtm, roads = load_terrain(stage.area), side_roads_of(stage)
    where = drive_where(where_of(stage, road, sec, _runs(stage, road, dtm, roads, sec.start), roads), d)
    track = Track(d.road.cl, (d.road.hl, d.road.hr), d.road.cf, dtm)
    shared = [o for o in placed(stage, cfg.objects) if o["kind"] not in DRIVE_KINDS]
    objs, notes = drive_place(track, where, cfg, kinds, shared_places(shared), course)
    return lonlat(stage, objs), notes


def copied_drive(stage, name: str, kinds) -> tuple[list[dict], list[str]]:
    """The full stage's objects of these kinds (the chicane's: no rule places them) as the variant `name` gets them
    when they are copied to it, as stage-file objects, and the notes: those beside the part of the road it is built
    with; for a reversed one turned round, a chicane bale or board pointing left made one pointing right and the other
    way round, so their arrows still point the way through. StageError, PlacementError: as generate_drive."""
    from ..core.raster import load_terrain
    from ..core.stage import StageError
    from .stage_ir import _read_road, _section
    from .variants import place_variant

    v = next((v for v in stage.config.variants if v.name == name), None)
    if v is None:
        raise StageError(f"[[variants]]: no variant {name!r} (removed?)")
    objs = [o for o in placed(stage, stage.config.rally.objects) if o["kind"] in kinds]
    if not objs:
        return [], ["the full stage has none to copy"]
    road = _read_road(stage)
    d = place_variant(stage, road, _section(stage, road, None, None), v)
    track = Track(d.road.cl, (d.road.hl, d.road.hr), d.road.cf, load_terrain(stage.area))
    m, _, edge = track.locate(np.array([o["xy"] for o in objs], float))
    keep = (m >= d.sec.s0) & (m <= d.sec.s1) & (edge < 200)
    out = [o for o, k in zip(objs, keep) if k]
    if v.reverse:
        out = [o | {"kind": TURNED.get(o["kind"], o["kind"]), "heading": (o["heading"] + 180.0) % 360.0} for o in out]
    left = len(objs) - len(out)
    return lonlat(stage, out), [
        f"{left} of the full stage's not copied: not beside this variant's road"
    ] if left else []


def _runs(stage, road, dtm, roads, start: float) -> list[dict]:
    """The roadside's runs as the build has them: the placed ones, else the rules'."""
    from .roadside import dug_runs, plan_roadside, runs_in_metres

    rs = stage.config.roadside
    if not rs.built:
        return []
    if rs.runs is not None:
        return dug_runs(runs_in_metres(stage, road.cl, road.s)[0], start)
    from ..process.scenery import rock_at

    return plan_roadside(
        dtm, road.cl, (road.hl, road.hr), road.cf, rs, road.props.get("structures", []), [r for r, _ in roads],
        stage.name, rock_at=rock_at(stage), start_m=start,
    ).runs  # fmt: skip
