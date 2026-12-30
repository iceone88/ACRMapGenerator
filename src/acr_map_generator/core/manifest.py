"""<stage>/build/manifest.json: which provider produced each layer, with licence and attribution.

Downstream steps locate their inputs through the manifest rather than hard-coded file names,
and attribution for derived content is generated from it.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from .area import Area
from .registry import Provider

# Credit for the tool, written into every export next to the data attribution, and into each stage's CREDITS.md
# (core/credits.py). The code licence does not cover output; the terms of use of the official builds (TERMS.md)
# require a distributed stage to keep it.
TOOL_CREDIT = "Made with ACR Map Generator"
TOOL_URL = "https://github.com/icq4ever/ACRMapGenerator"


def tool_generator() -> dict[str, str]:
    """The files the app writes (route KMLs) name it: {generator: "ACR Map Generator <version>", generator_url}."""
    from importlib import metadata

    try:
        version = metadata.version("acr-map-generator")
    except metadata.PackageNotFoundError:  # a source tree that is not installed
        version = ""
    return {"generator": f"ACR Map Generator {version}".strip(), "generator_url": TOOL_URL}


def _path(area: Area) -> Path:
    return area.data_dir / "manifest.json"


def _write(path: Path, m: dict) -> None:
    """Write the manifest atomically: readers never see a half-written file."""
    from .files import write_atomic

    write_atomic(path, json.dumps(m, indent=2, ensure_ascii=False))


def load(area: Area) -> dict:
    p = _path(area)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"area": area.name, "layers": {}}


def save(area: Area, m: dict) -> None:
    _write(_path(area), m)


def made_by(area: Area, layer: str) -> str | None:
    """The id of the provider that made a layer, or None (not made, or not by a provider)."""
    return (load(area)["layers"].get(layer) or {}).get("provider")


def drop_other_source(
    area: Area, layer: str, provider_id: str, files: list[Path], state: list[str] | None = None
) -> None:
    """Remove old tiles when the provider changed, or when the user's own source files changed."""
    made = made_by(area, layer)
    before = (load(area)["layers"].get(layer) or {}).get("files") if state is not None else None
    if made and (made != provider_id or before != state):
        for f in files:
            f.unlink(missing_ok=True)


def dated(attribution: str, when: datetime) -> str:
    """An attribution with "{date}" (a licence that asks for the data's date, e.g. Estonia's) filled in as
    dd.mm.yyyy: the day the data was fetched."""
    return attribution.replace("{date}", when.strftime("%d.%m.%Y"))


def record(area: Area, provider: Provider, file: Path, kind: str | None = None, extra: dict | None = None) -> None:
    """kind defaults to the provider's kind; pass e.g. "terrain_fine" for a second layer of that kind."""
    m = load(area)
    info = provider.info
    now = datetime.now(UTC)
    m["layers"][kind or info.kind] = {
        "provider": info.id,
        "title": info.title,
        "file": file.relative_to(area.data_dir).as_posix(),
        "licence": info.licence,
        "attribution": dated(info.attribution, now),
        "url": info.url,
        "crs": area.crs,
        "bbox_wgs84": [area.west, area.south, area.east, area.north],
        "fetched_at": now.isoformat(timespec="seconds"),
        **(extra or {}),
    }
    _write(_path(area), m)


def record_derived(
    area: Area,
    kind: str,
    file: Path,
    *,
    inputs: list[str],
    osm_derived: bool,
    stats: dict | None = None,
) -> None:
    """Record a layer computed from other layers (no provider).

    osm_derived marks geometry that is a Derivative Database under ODbL. Such layers are never exported
    (see docs/licensing.md).
    """
    m = load(area)
    m["layers"][kind] = {
        "derived": True,
        "file": Path(os.path.relpath(file, area.data_dir)).as_posix(),  # out/ too: "../../out/..."
        "inputs": inputs,
        "osm_derived": osm_derived,
        "crs": area.crs,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        **({"stats": stats} if stats else {}),
    }
    _write(_path(area), m)


def layer_path(area: Area, kind: str) -> Path | None:
    layer = load(area)["layers"].get(kind)
    if not layer:
        return None
    p = area.data_dir / layer["file"]
    return p if p.exists() else None


def attributions(area: Area) -> list[str]:
    return sorted({a for layer in load(area)["layers"].values() if (a := layer.get("attribution"))})
