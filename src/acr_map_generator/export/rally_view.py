"""The rally day in the app (3 · Props): what is on the map, and the rules placing some of it again."""

from __future__ import annotations

import json

import numpy as np

from ..core import manifest
from ..core.rally import (
    DRIVE_GROUPS,
    DRIVE_KINDS,
    GROUPS,
    HAND_KINDS,
    KINDS,
    MAX_SPECTATORS,
    MODELS,
    OWN_LIVERY,
    SETTINGS,
    RallyConfig,
    livery_of,
)
from .rally_objects import copied_drive, generate, generate_drive

NEAR_PUBLIC = 4.0  # m: a tape this near a spectator is the one in front of them
TAPE_SIGN = 1.5  # m: not one with a no-public sign or a barrier this near, which closes a side road or a bend


def view(stage, drive: str | None = None) -> dict:
    """The stage's rally day for the map: its settings, `placed` (the stage file lists the objects) or not (there are
    none: the rules place nothing until asked to), `waits` (unfound), the objects {kind, at: [lon, lat], heading} or {kind (core.rally.LINES), line:
    [[lon, lat], ...]}, and the rules' notes (what had no room; place_rally's). `drives`: the variants ({name, title,
    reverse}), each with its own of the `drive_groups`. drive: one of them, its own items as the objects (`placed`:
    its list is there), those every drive shares as `shared` (to be seen, not edited), and the full stage's and the
    other variants' own as `others` (seen faded); StageError: no such variant."""
    cfg, country = stage.config.rally, stage.config.location.country
    path = manifest.layer_path(stage.area, "centreline")
    out = {
        "built": path is not None and path.exists(),
        "config": {k: getattr(cfg, k) for k in SETTINGS},
        "groups": {k: list(v) for k, v in GROUPS.items()},
        "models": {k: {m: list(c) for m, c in v.items()} for k, v in MODELS.items()},
        "house_sizes": {n: [m.ex, m.ey] for n, m in __import__("acr_map_generator.export.game_assets", fromlist=["HOUSES"]).HOUSES.items()},
        # the ambulance's without a model; own: the country's, so there is nothing to choose
        "livery": {"model": livery_of(country), "own": country in OWN_LIVERY},
        "most_spectators": MAX_SPECTATORS,
        "placed": cfg.objects is not None,
        "waits": unfound(stage),
        "objects": [],
        "notes": [],
        "drives": [{"name": v.name, "title": v.title, "reverse": v.reverse} for v in stage.config.variants],
        "drive_groups": list(DRIVE_GROUPS),
        "drive": drive or None,
        "shared": [],
        "others": [],
    }
    objs = cfg.objects
    if drive:
        out["shared"] = [o.model_dump(exclude_none=True) for o in objs or () if o.kind not in DRIVE_KINDS]
        own = [o for o in objs or () if o.kind in DRIVE_KINDS]
        own += [o for v in stage.config.variants if v.name != drive for o in v.rally or ()]
        out["others"] = [o.model_dump(exclude_none=True) for o in own]
        objs = variant(stage, drive).rally
        out["placed"] = objs is not None
    if objs is not None:
        out["objects"] = [o.model_dump(exclude_none=True) for o in objs]
    return out


def unfound(stage) -> bool:
    """Whether the stage is to have trees and buildings ([scenery]) that no Fetch or Build has found yet: the rules
    would put spectators into them."""
    from ..pipeline import BY_NAME

    step = BY_NAME["scenery"]
    return step.optional(stage) and not all(f.exists() for f in step.outputs(stage))


def variant(stage, name: str):
    """The stage's variant of that name (core.stage.StageVariant). StageError: it has none (removed meanwhile)."""
    from ..core.stage import StageError

    v = next((v for v in stage.config.variants if v.name == name), None)
    if v is None:
        raise StageError(f"[[variants]]: no variant {name!r} (removed?)")
    return v


def replaced(stage, kinds, drive: str | None = None) -> tuple[list[dict], list[str]]:
    """The stage's objects with those of `kinds` as the rules place them now, the others as they are on the map, and
    the rules' notes. The spectators take the tape in front of them along. drive: a variant's own items instead (its
    rally), the kinds some of DRIVE_KINDS, placed along it as it is driven; the chicane's, which no rule places, the
    full stage's copied to it (rally_objects.copied_drive)."""
    kinds = set(kinds)
    if not kinds or not kinds <= set(KINDS):
        raise ValueError(f"rally kinds to place: some of {', '.join(KINDS)}")
    if drive and not kinds <= set(DRIVE_KINDS):
        raise ValueError("those stand once for every drive: place them with the full stage chosen")
    if unfound(stage):
        raise ValueError("the trees and buildings are not found yet: Save, then Fetch the stage")
    kinds -= set(HAND_KINDS)  # no rule would put them back
    if drive:
        old = [o.model_dump(exclude_none=True) for o in variant(stage, drive).rally or []]
        copy = kinds & set(GROUPS["chicane"])  # no rule: the full stage's copied, turned round for a reversed one
        rules = kinds - copy
        new, notes = (
            generate_drive(stage, drive, rules, course=bool(rules & set(GROUPS["course"]))) if rules else ([], [])
        )
        if copy:
            more, said = copied_drive(stage, drive, copy)
            new, notes = new + more, notes + said
        return [o for o in old if o["kind"] not in kinds] + new, notes
    new, notes = generate(stage, course=bool(kinds & set(GROUPS["course"])))  # only when asked for
    cfg: RallyConfig = stage.config.rally
    old = [o.model_dump(exclude_none=True) for o in cfg.objects or []]
    # a group's tape stays with its people while they stay, and goes with them
    people = "spectator" in kinds
    keep = [o for o in old if (not people if "group" in o else o["kind"] not in kinds)]
    add = [o for o in new if o["kind"] in kinds]
    if "tape" in kinds and not people:
        add = [o for o in add if "group" not in o] + _fronts([o for o in add if "group" in o], old)
    if people and "tape" not in kinds:
        theirs = _public_tapes(keep, [o for o in old if o["kind"] == "spectator"])
        keep = [o for i, o in enumerate(keep) if i not in theirs]
        fronts = _public_tapes(new, [o for o in add if o["kind"] == "spectator"])
        add += [o for i, o in enumerate(new) if i in fronts]
    return keep + add, notes


def _fronts(tapes: list[dict], old: list[dict]) -> list[dict]:
    """The rules' tapes in front of their groups, for the spectators on the map: those with someone behind them who has
    none, in that one's group."""
    people = [o for o in old if o["kind"] == "spectator"]
    have = {o["group"] for o in old if o["kind"] == "tape" and "group" in o}
    out = []
    for o in tapes:
        near = next((p for p in people if _public_tapes([o], [p])), None)
        group = near and near.get("group")
        if near and group not in have:
            out.append({k: v for k, v in o.items() if k != "group"} | ({"group": group} if group else {}))
    return out


def _public_tapes(objects: list[dict], people: list[dict]) -> set[int]:
    """The indices of the tapes in `objects` that stand in front of these spectators (rally.js publicTapes too)."""
    if not people:
        return set()
    at = np.array([p["at"] for p in people], float)
    k = np.array([111320 * np.cos(np.radians(at[0, 1])), 111320.0])
    signs = np.array([o["at"] for o in objects if o["kind"] in ("no_public", "plastic_barrier")], float).reshape(-1, 2)
    out = set()
    for i, o in enumerate(objects):
        if o["kind"] == "tape":
            if len(signs):
                gap = np.hypot(*((signs[:, None] - np.array(o["line"], float)) * k).transpose(2, 0, 1)).min()
                if gap < TAPE_SIGN:
                    continue
            mid = np.mean(o["line"], axis=0)
            ends = np.vstack([o["line"], mid])
            if np.hypot(*((at[:, None] - ends) * k).transpose(2, 0, 1)).min() < NEAR_PUBLIC:
                out.add(i)
    return out


def clean(objects) -> list[dict] | None:
    """Objects as the map sends them, only the stage file's keys."""
    if objects is None:
        return None
    keys = ("kind", "at", "heading", "line", "color", "model", "group")
    return [{k: o[k] for k in keys if o.get(k) is not None} for o in json.loads(json.dumps(objects))]
