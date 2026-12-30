"""The outlines of fields, meadows, forest, yards and wetland around the route, from the provider of kind "landuse" that
serves the stage (a national topographic map). process/ground_classes.py makes the ground's classes from them.

Fetched by squares of SQUARE m along the route, each kept in <stage>/build/landuse/<provider>/ as the source has it: a
line moved asks for the new squares only. index.json lists them.

The classes are an extra: a server that does not answer never stops a Fetch or a build. What came is used, the squares
that did not are named in the index and the manifest (`missing`), and the next Fetch tries them again (a build leaves
them: it would wait for the server each time).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import requests

from ..core import manifest, registry
from ..core.files import read_line, write_atomic
from ..core.stage import Stage
from .imagery import Tier, squares_near

BAND = 280.0  # m either side of the route the classes are made for (the imagery's low tier)
TILE = 256.0  # m: the ground_classes tiles that meet the band are filled whole
SQUARE = 4000.0  # m
AGAIN = timedelta(days=1)  # how long the app does not offer a Fetch that failed though the server answered before it


def tiles_near(line, size: float, band: float) -> list[tuple[int, int]]:
    """The squares (i, j) of a grid of `size` m within `band` m of the line."""
    return sorted(squares_near(line, Tier("", 1.0, round(size), 0, band), band))


def failed(area) -> dict | None:
    """Where the provider's server failed at the last Fetch: {"failed": its id, "missing": squares not there}; else None.
    "again": True for a day where it had answered the small question (answers) and then failed all the same: its answer
    says nothing then, and a Fetch offered for it would end the same way each time."""
    layer = manifest.load(area)["layers"].get("landuse") or {}
    if not layer.get("missing"):
        return None
    again = layer.get("again") and datetime.now(UTC) - datetime.fromisoformat(layer["fetched_at"]) < AGAIN
    return {"failed": layer.get("provider"), "missing": layer["missing"], **({"again": True} if again else {})}


def _bbox(q, size: float = SQUARE) -> tuple[float, float, float, float]:
    i, j = q
    return (i * size, j * size, (i + 1) * size, (j + 1) * size)


def answers(provider_id: str, area) -> bool:
    """Whether the server that failed the stage's last Fetch gives now what was asked for, tried small in the first
    square not there (the app asks in the background)."""
    down = failed(area)
    provider = registry.get("landuse", provider_id)
    square = float(getattr(provider, "square", SQUARE))
    return bool(down) and provider.answers(_bbox(down["missing"][0], square), area.crs)


def _kept(path: Path, params: dict) -> list[dict] | None:
    """A square fetched before, or None: not there, not whole, or asked for with other params (layers)."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d["features"] if d.get("params") == params else None


def fetch_landuse(stage: Stage) -> Path:
    area = stage.area
    route = manifest.layer_path(area, "reach")
    if route is None:
        raise FileNotFoundError(f"needs the route guide first; run: build {stage.name}")
    line = read_line(route)[:, :2]
    provider = registry.select("landuse", area)
    out_dir = area.kind_dir("landuse") / provider.info.id
    out_dir.mkdir(parents=True, exist_ok=True)
    square = float(getattr(provider, "square", SQUARE))
    squares = tiles_near(line, square, BAND + TILE * 2**0.5)
    params = json.loads(json.dumps(provider.params))
    files = {q: f"sq_{q[0]}_{q[1]}.json" for q in squares}
    counts = {}
    for q, f in files.items():
        kept = _kept(out_dir / f, params)
        if kept is not None:
            counts[q] = len(kept)
    todo = [q for q in squares if q not in counts]
    print(
        f"  landuse: {len(squares)} squares of {square / 1000:g} km ({len(todo)} to download) from {provider.info.id}"
    )
    why = None
    asked = bool(todo and failed(area))  # it failed last time: a small question first
    if asked and not provider.answers(_bbox(todo[0], square), area.crs):
        asked, why = False, "it still does not answer as it should"
    came = 0
    for n, (i, j) in enumerate(todo, 1):
        if why:  # not asked again after a failure: each request could wait as long again
            break
        try:
            features = provider.features(_bbox((i, j), square), area.crs)
        except (requests.RequestException, ValueError, KeyError) as e:
            # its text holds the whole request; the provider's note says which part failed
            why = ", ".join([type(e).__name__, *getattr(e, "__notes__", [])])
            break
        write_atomic(out_dir / files[i, j], json.dumps({"params": params, "features": features}, ensure_ascii=False))
        counts[i, j] = len(features)
        came += 1
        print(f"    {n}/{len(todo)}")
    missing = [list(q) for q in squares if q not in counts]
    if missing:
        print(
            f"  landuse: WARNING: {provider.info.id} failed ({why}): {len(missing)} of {len(squares)} squares "
            "without fields, meadows and forest. The rest goes on; the next Fetch asks for them again."
        )
    index = {
        "provider": provider.info.id,
        "crs": area.crs,
        "square_m": square,
        "squares": [{"i": i, "j": j, "file": files[i, j], "features": n} for (i, j), n in sorted(counts.items())],
        "missing": missing,
    }
    path = out_dir / "index.json"
    write_atomic(path, json.dumps(index, indent=1))
    extra: dict = {"missing": missing} if missing else {}
    if missing and asked and not came:
        extra["again"] = True
    if not any(counts.values()):  # nothing of the source's in the stage: no credit (core/credits.py)
        extra["attribution"] = ""
    manifest.record(area, provider, path, extra=extra)
    return path


def load_features(index: Path) -> list[dict]:
    """The features of every square, each once (one that reaches into two squares came with both)."""
    out: dict[str, dict] = {}
    for q in json.loads(index.read_text(encoding="utf-8"))["squares"]:
        for f in json.loads((index.parent / q["file"]).read_text(encoding="utf-8"))["features"]:
            out.setdefault(f["id"], f)
    return list(out.values())
