"""A route file being turned into stage files: what the CLI's import-route and the GUI share.

    s = Session("lozere.kml")              # the file: one location, one stage per folder
    s.stages                               # [FileStage(label="SS1 Maurines", stage_id="lozere_ss1", marks=7), ...]
    s.preview("SS1 Maurines")              # JSON-ready: route, placemarks, surfaces (and OSM's), warnings, errors
    s.write("SS1 Maurines")                # lozere/ss1/ss1.toml (stage id lozere_ss1)

Each stage is analysed once per set of options; the OSM roads are fetched once per stage. Nothing is written until
`write` (the check views under <stage>/build/import/ included).
"""

from __future__ import annotations

import json
import math
import threading
import time
import tomllib
from dataclasses import replace
from pathlib import Path

import numpy as np
from pyproj import Transformer

from .core import stage as stage_mod
from .core.kml_edit import StageEdit, StageInfo, document_description, line_colors, read_author, save_kml
from .core.stage import ROADSIDE_KIND_TOGGLE, StageError, stage_exists, stage_file_for
from .core.trace import (
    Mark,
    Trace,
    TraceError,
    TraceLine,
    classify,
    distance_m,
    pick_trace,
    read_trace,
    stage_code,
    stage_entries,
)
from .process.route_import import (
    DEFAULT_SURFACE,
    START_SURFACE_M,
    FilePlan,
    FileStage,
    ImportResult,
    RouteAnalysis,
    RouteImportError,
    SurfacePlan,
    analyse_route,
    default_crs,
    import_route,
    load_stage,
    place_marks,
    plan_file,
    route_segments,
    stage_id_for,
    stage_roads,
    stage_text,
)


def _quiet(*_args, **_kw) -> None:
    pass


class Session:
    def __init__(
        self,
        trace_file: str | Path,
        *,
        location: str | None = None,
        prefix: str | None = None,
        country: str | None = None,
        roads_file: str | Path | None = None,
    ):
        self.trace_file = Path(trace_file)
        self.roads_file = roads_file
        self._plan_args = {"location": location, "prefix": prefix, "country": country}
        self.plan: FilePlan = plan_file(self.trace_file, **self._plan_args)
        self._saved_location = self.plan.location["id"]  # the location's id as in the file (its folder's name)
        self._features: dict[str, list[dict]] = {}  # stage label -> OSM roads
        self._analyses: dict[tuple, RouteAnalysis] = {}
        self.log: list[str] = []
        self._file = None  # the parsed route file, for outlines
        self._edits: dict[str, list[Mark]] = {}  # stage label -> its placemarks as edited (GUI)
        self._lines: dict[str, list[tuple[float, float]]] = {}  # stage label -> its line as edited (GUI)
        self._colors: dict[str, str] = {}  # stage label -> its line colour as edited, "#rrggbb" (GUI)
        self._names: dict[str, str] = {}  # stage label -> its new name (GUI)
        self._places: dict[str, str] = {}  # stage label -> its place (menu name) as edited (GUI)
        # stage label -> road / roadside choices (GUI Terrain step) for a stage with no stage file yet: written with it
        self._looks: dict[str, dict] = {}
        self._scenery: dict[str, dict] = {}  # stage label -> its [scenery] choices (Terrain step) until it has a file
        self._location_name: str | None = None  # the location's new name (the KML document's), GUI
        self._location_description: str | None = None  # its new description (the KML document's), GUI
        self._author: dict | None = None  # the route file's author as edited: {name, email, url}, GUI
        self._new: dict[str, list[tuple[float, float]]] = {}  # new stages (GUI): label -> line as drawn
        self._deleted: set[str] = set()  # stages deleted (GUI): gone on Save
        # side roads (GUI): label -> [(name, [(lon, lat), ...]), ...], as edited or filled in from OSM (not saved yet)
        self._side: dict[str, list[tuple[str, list[tuple[float, float]]]]] = {}
        self._side_auto: set[str] = set()  # stages whose side roads were filled in from OSM, not edited since
        # side-road zones (GUI): label -> [(length m, ring [(lon, lat), ...]), ...], as edited
        self._zones: dict[str, list[tuple[float, list[tuple[float, float]]]]] = {}
        # the road's edges drawn (GUI): label -> [{side, coords, vertices: [[lon, lat], ...]}], not saved yet (Save
        # writes them into the stage's route file: core/road_edges.py)
        self._road_edges: dict[str, list[dict]] = {}
        self._drawer = None  # draws new lines along the roads (process/draw.py)
        self.caches_moved: list[str] = []  # the old cache folders moved into _cache/ as the project opened
        self._file_colors: dict[str, str] | None = None  # the line colours in the file
        self._lock = threading.Lock()  # the GUI calls from several threads
        # the OSM roads being downloaded (outside the lock: the edits go on meanwhile, #220): label -> {stage, since};
        # one download a stage at a time
        self._downloads: dict[str, dict] = {}
        self._download_locks: dict[str, threading.Lock] = {}
        if stage_mod.is_project(stage_mod.project_dir(self._saved_location)):
            from .core import paths

            paths.mark_opened(stage_mod.project_dir(self._saved_location))  # the project list: last opened first
            # an older project's caches into _cache/: the app says so once (Api._file_info)
            self.caches_moved = stage_mod.move_caches(stage_mod.project_dir(self._saved_location))

    @property
    def stages(self) -> list[FileStage]:
        """The file's stages; a renamed one has the stage id of its new name (its label stays the file's)."""
        names = getattr(self, "_names", {})
        out = [
            replace(st, stage_id=stage_id_for(self.location["id"], names[st.label])) if st.label in names else st
            for st in self.plan.stages
        ]
        for label in getattr(self, "_new", {}):
            out.append(FileStage(label, stage_id_for(self.location["id"], names.get(label, label)), 0))
        return out

    @property
    def location(self) -> dict[str, str]:
        return self.plan.location

    def latitude(self) -> float | None:
        """The latitude the first stage's line starts at; None in a project with no stage."""
        for st in self.stages:
            coords = self._lines.get(st.label) or self._trace(st.label).coords
            if coords:
                return round(coords[0][1], 4)
        return None

    def stage_file(self, stage_id: str) -> str:
        """The stage's file as shown: <location>/<stage>/<stage>.toml in the project's parent folder (where it is, or
        goes when written)."""
        try:
            path = stage_file_for(stage_id, self.location["id"])
        except StageError:
            return stage_id
        return path.relative_to(stage_mod.project_of(path).parent).as_posix()

    def stage(self, key: str) -> FileStage:
        """A stage by its label ("SS1 Maurines") or stage id ("lozere_ss1")."""
        for st in self.stages:
            if key in (st.label, st.stage_id):
                return st
        # "SS1 Maurines" for a folder saved as "SS1" (the place in its description): by the stage code, if one has it
        same = [st for st in self.stages if stage_code(st.label).casefold() == stage_code(key).casefold()]
        if len(same) == 1:
            return same[0]
        raise KeyError(f"no stage {key!r} in {self.trace_file.name}: {', '.join(s.label for s in self.stages)}")

    def analyse(
        self, key: str, *, surface: str | None = None, gravel: str = DEFAULT_SURFACE, reverse: bool = False
    ) -> RouteAnalysis:
        st = self.stage(key)
        k = (st.stage_id, surface, gravel, reverse)
        with self._lock:
            if k in self._analyses:
                return self._analyses[k]
            need = st.label not in self._features and not self.roads_file
            coords = self._lines.get(st.label, self._new.get(st.label))
            use_trace = self._trace(st.label) if st.label in self._new else None
        if need:  # the download, which can take minutes, without the lock: the edits go on meanwhile (#220)
            self._load_roads(st, coords, use_trace, reverse)
        with self._lock:
            return self._analyse(st, k, surface, gravel, reverse)

    def _load_roads(self, st: FileStage, coords, use_trace, reverse: bool) -> None:
        """A stage's OSM roads into the cache the analyses read (stage_roads: from <stage>/build/import/, else
        downloaded), outside the session's lock; downloads(): what is being downloaded meanwhile."""
        with self._lock:
            gate = self._download_locks.setdefault(st.label, threading.Lock())
        with gate:  # a second call for the same stage waits for the first one's roads
            with self._lock:
                if st.label in self._features:
                    return
                self._downloads[st.label] = {"stage": st.label, "since": time.time()}
            try:
                features = stage_roads(
                    st.stage_id,
                    self.trace_file,
                    pick=st.label,
                    reverse=reverse,
                    coords=coords,
                    use_trace=use_trace,
                    location_id=self.location["id"],
                    country=self.location.get("country"),
                    log=self.log.append,
                )
            finally:
                with self._lock:
                    self._downloads.pop(st.label, None)
            with self._lock:
                self._features.setdefault(st.label, features)

    def downloads(self) -> list[dict]:
        """The OSM roads being downloaded now: [{stage (its label), seconds}], for the app to say it waits."""
        with self._lock:
            now = time.time()
            return [{"stage": d["stage"], "seconds": round(now - d["since"])} for d in self._downloads.values()]

    def _analyse(self, st: FileStage, k: tuple, surface, gravel, reverse) -> RouteAnalysis:
        if k not in self._analyses:
            a = analyse_route(
                st.stage_id,
                self.trace_file,
                pick=st.label,
                reverse=reverse,
                surface=surface,
                gravel=gravel,
                roads_file=self.roads_file,
                features=self._features.get(st.label),
                marks=self._edits.get(st.label, [] if st.label in self._new else None),
                coords=self._lines.get(st.label, self._new.get(st.label)),
                use_trace=self._trace(st.label) if st.label in self._new else None,
                location_id=self.location["id"],
                country=self.location.get("country"),
                log=self.log.append,
            )
            self._features[st.label] = a.features
            self._analyses[k] = a
        return self._analyses[k]

    def outline(self, key: str) -> dict:
        """The stage as drawn in the file (line and placemarks), with no download: the file tree, the overview map,
        and what is shown while the roads load."""
        st = self.stage(key)
        tr = self._trace(st.label)
        marks = self._edits.get(st.label, tr.marks)
        coords = self._lines.get(st.label, tr.coords)
        length = sum(distance_m(a, b) for a, b in zip(coords, coords[1:]))
        return {
            "label": st.label,
            "stage_id": st.stage_id,
            "file": self.stage_file(st.stage_id),
            "exists": stage_exists(st.stage_id),
            "line": tr.name or tr.description,
            "length_km": round(length / 1000, 2),
            "trace": [[round(lon, 7), round(lat, 7)] for lon, lat in coords],
            "marks": [
                {"name": m.name, "timing": m.timing, "surface": m.surface, "look": m.look, "lon": m.lon, "lat": m.lat}
                for m in marks
            ],
            "edited": st.label in self.edited,
            "name": self._names.get(st.label, st.label),
            "place": self._places.get(st.label, tr.place),
            "color": self._colors.get(st.label) or self._colours_in_file().get(st.label),
            "in_folder": self._in_folder(st.label),  # placemark names need no stage code
            "code": self._code(st.label),
            "new": st.label in self._new,
            "deleted": st.label in self._deleted,
            "unknown": tr.unknown,  # placemarks with this stage's code but no known name
            "side_roads": self._side_json(st.label, tr),  # None until known (filled in from OSM by preview)
        }

    # --- side roads (GUI): the stage folder's sideRoads sub-folder ---

    def _zones_of(self, label: str, tr: Trace) -> list[tuple[float, list[tuple[float, float]]]]:
        if label in self._zones:
            return self._zones[label]
        return [(z.length_m, list(z.coords)) for z in tr.side_zones]

    def _side_json(self, label: str, tr: Trace) -> dict | None:
        if label in self._side:
            roads, source = self._side[label], "osm" if label in self._side_auto else "edited"
        elif tr.side_roads is not None:
            roads, source = [(sr.name, sr.coords) for sr in tr.side_roads], "file"
        else:
            return None
        from .core.trace import split_surface

        out = []
        for n, c in roads:
            name, surface = split_surface(n)
            out.append({"name": name, "surface": surface, "coords": [[round(x, 7), round(y, 7)] for x, y in c]})
        zones = [
            {"length_m": n, "coords": [[round(x, 7), round(y, 7)] for x, y in c]} for n, c in self._zones_of(label, tr)
        ]
        # source: file (the route file), osm (filled in, not saved), edited
        return {"source": source, "roads": out, "zones": zones}

    def _fill_side_roads(self, st: FileStage, a: RouteAnalysis) -> None:
        """A stage without a sideRoads folder (and not edited) gets its side roads from OSM: those a car can use,
        their first 40 m (process/junctions.py), as an edit not saved yet. Only for a stage in a folder of its own
        (the side roads go in it)."""
        if st.label in self._side or a.trace.side_roads is not None or not self._in_folder(st.label):
            return
        self._side[st.label] = self._osm_side_roads(st, a)
        self._side_auto.add(st.label)

    def _osm_side_roads(self, st: FileStage, a: RouteAnalysis) -> list[tuple[str, list[tuple[float, float]]]]:
        """The side roads OSM has (those a car can use, every branch, cut at forks): as far as the last build found
        them seen (open country, in sight of the route; process/junctions.trim_by_view), else STUB_M m; in a zone,
        to the zone's length."""
        from .process.junctions import STUB_M, find_side_roads

        zones = self._zones_of(st.label, a.trace)

        def zone_at(xy) -> float | None:
            return _zone_at(zones, a.inv.transform(*xy[:2])) if zones else None

        def as_road(r, coords_lonlat) -> tuple[str, list[tuple[float, float]]]:
            return (f"{r['name'] or r['highway']} {r['acr_surface']}", coords_lonlat)  # surface: the last word

        def ll(c) -> list[tuple[float, float]]:
            lon, lat = a.inv.transform(*np.array(c, dtype=float)[:, :2].T)
            return [(float(x), float(y)) for x, y in zip(lon, lat)]

        built = self._built_side_roads(st)
        found = find_side_roads(a.features, np.array(a.plan.path, dtype=float), stub_m=lambda u: zone_at(u) or STUB_M)
        roads = []
        for r in found:
            if r["enabled"] and (built is None or zone_at(r["at"])):
                roads.append(as_road(r, ll(r["coords"])))
        for r, coords in built or []:
            if r.get("enabled", True) and not zone_at(r["at"]):
                roads.append(as_road(r, coords))
        return roads

    def _built_side_roads(self, st: FileStage) -> list[tuple[dict, list[tuple[float, float]]]] | None:
        """The side roads the last build kept from OSM (seen as far as they go), lon / lat; None without one."""
        from .core import manifest
        from .core.stage import load_stage as load_stage_file

        try:
            area = load_stage_file(st.stage_id).area
        except Exception:  # noqa: BLE001 - no stage file yet, or one that does not load
            return None
        layer = manifest.load(area)["layers"].get("junctions") or {}
        path = manifest.layer_path(area, "junctions")
        if path is None or (layer.get("stats") or {}).get("source") != "osm":
            return None
        from pyproj import Transformer

        inv = Transformer.from_crs(area.crs, "EPSG:4326", always_xy=True)
        out = []
        for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
            p = f["properties"]
            if "at" not in p:
                return None  # a build from before side roads were cut by sight: not used
            c = np.array(f["geometry"]["coordinates"], dtype=float)[:, :2]
            lon, lat = inv.transform(c[:, 0], c[:, 1])
            out.append((p, [(float(x), float(y)) for x, y in zip(lon, lat)]))  # "at": the stage's CRS
        return out

    def refill_side_roads(self, key: str) -> int:
        """The stage's side roads replaced by OSM's (every branch, roads that meet drawn once, zone lengths; the
        zones stay). Edits to the side roads are lost. Returns how many there are now."""
        st = self.stage(key)
        a = self._analysis_of(st)
        with self._lock:
            roads = self._osm_side_roads(st, a)
            self._side[st.label] = roads
            self._side_auto.discard(st.label)
        return len(roads)

    def add_missing_side_roads(self, key: str) -> int:
        """Add the side roads OSM has that the stage's list lacks (a branch not followed before, one removed by
        mistake); the others stay as they are. Returns how many were added."""
        st = self.stage(key)
        a = self._analysis_of(st)
        with self._lock:
            roads = self._current_side(st, a)
            have = [np.column_stack(a.t.transform(*np.array(c, dtype=float).T)) for _, c in roads]
            added = 0
            for n, c in self._osm_side_roads(st, a):
                xy = np.column_stack(a.t.transform(*np.array(c, dtype=float).T))
                if not any(_same_branch(xy, h) for h in have):
                    roads.append((n, c))
                    have.append(xy)
                    added += 1
            self._side[st.label] = roads
            self._side_auto.discard(st.label)
        return added

    def _analysis_of(self, st: FileStage) -> RouteAnalysis:
        a = next((v for k, v in self._analyses.items() if k[0] == st.stage_id), None)
        if a is None:
            raise TraceError(f"{st.label}: match the roads first (select the stage)")
        return a

    def _current_side(self, st: FileStage, a: RouteAnalysis) -> list[tuple[str, list[tuple[float, float]]]]:
        if st.label in self._side:
            return list(self._side[st.label])
        return [(sr.name, list(sr.coords)) for sr in a.trace.side_roads or []]

    def set_side_zones(self, key: str, zones: list[dict]) -> None:
        """Replace a stage's side-road zones: [{length_m, coords: [[lon, lat], ...]}]. The side roads whose junction
        is in a zone are traced again along OSM to its length (hand-drawn ones are cut, never lengthened)."""
        st = self.stage(key)
        new = []
        for z in zones:
            ring = [(float(lon), float(lat)) for lon, lat in z["coords"]]
            length = float(z["length_m"])
            if len(ring) < 3 or not 1 <= length <= 2000:
                raise TraceError("a zone needs three points and a length of 1 to 2000 m")
            new.append((length, ring))
        a = self._analysis_of(st)
        with self._lock:
            roads = self._current_side(st, a)
            i = 0
            while i < len(roads):  # each junction's side roads once (with their branches), to its zone's length
                length = _zone_at(new, roads[i][1][0])
                root = not any(
                    distance_m(tuple(r[1][-1]), tuple(roads[i][1][0])) <= 1.0 for k, r in enumerate(roads) if k != i
                )  # a branch (starting at a fork) grows with its parent
                if length and root:
                    roads, i = _regrow(a, roads, i, length)
                else:
                    i += 1
            self._zones[st.label] = new
            self._side[st.label] = roads
            self._side_auto.discard(st.label)

    def set_side_road_length(self, key: str, index: int, length_m: float) -> None:
        """A side road traced again to length_m along OSM, with every branch it forks into on the way (they replace
        the side roads of the same junction going the same way); a hand-drawn road is only cut."""
        st = self.stage(key)
        if not 1 <= float(length_m) <= 2000:
            raise TraceError("a side road's length is 1 to 2000 m")
        a = self._analysis_of(st)
        with self._lock:
            roads, _ = _regrow(a, self._current_side(st, a), int(index), float(length_m))
            self._side[st.label] = roads
            self._side_auto.discard(st.label)

    def restore_side_roads(self, key: str, roads: list[dict], zones: list[dict]) -> None:
        """Put a stage's side roads and zones back exactly as given (undo): nothing traced again."""
        self.set_side_roads(key, roads)
        st = self.stage(key)
        with self._lock:
            self._zones[st.label] = [
                (float(z["length_m"]), [(float(x), float(y)) for x, y in z["coords"]]) for z in zones
            ]

    def set_side_roads(self, key: str, roads: list[dict]) -> None:
        """Replace a stage's side roads: [{name, surface, coords: [[lon, lat], ...]}], each from the junction to the
        tape; surface an ACR surface name or empty. Until saved, only this session sees them."""
        from .core.trace import SURFACE_WORDS

        st = self.stage(key)
        new = []
        for r in roads:
            coords = [(float(lon), float(lat)) for lon, lat in r["coords"]]
            if len(coords) < 2:
                raise TraceError("a side road needs at least two points")
            surface = str(r.get("surface") or "")
            if surface and surface.casefold() not in SURFACE_WORDS:
                raise TraceError(f"{surface!r} is not a surface name")
            name = " ".join(
                x for x in (str(r.get("name") or "").strip(), SURFACE_WORDS.get(surface.casefold(), "")) if x
            )
            new.append((name, coords))
        with self._lock:
            self._side[st.label] = new
            self._side_auto.discard(st.label)

    def _with_side_roads(self, label: str, a: RouteAnalysis) -> RouteAnalysis:
        """The analysis with the stage's side roads as the session has them (for the stage file's [junctions])."""
        if label not in self._side:
            return a
        side = [TraceLine(n, list(c), "") for n, c in self._side[label]]
        return replace(a, trace=replace(a.trace, side_roads=side))

    # --- editing the placemarks (GUI) ---

    def set_marks(self, key: str, marks: list[dict]) -> None:
        """Replace a stage's placemarks: [{name, lon, lat}], names as in a route file ("start", "split",
        "TarmacSmooth", "start GravelHard"; a leading stage code is allowed). Until saved, only this session sees
        them."""
        st = self.stage(key)
        code = self._code(st.label)
        new = []
        for m in marks:
            name = " ".join(str(m["name"]).split())
            words = name.split()
            plain = " ".join(words[1:]) if len(words) > 1 and words[0].casefold() == code.casefold() else name
            got = classify(plain)
            if got is None:
                raise TraceError(f"{name!r} is not a placemark name (start, split, finish, stop or a surface)")
            new.append(Mark(name, float(m["lon"]), float(m["lat"]), *got))
        with self._lock:
            self._edits[st.label] = new
            for k in [k for k in self._analyses if k[0] == st.stage_id]:
                del self._analyses[k]

    def set_road_edges(self, key: str, drawn: list[dict]) -> None:
        """The road's edges of a stage as drawn: [{side, coords, vertices: [[lon, lat], ...]}]."""
        st = self.stage(key)
        with self._lock:
            self._road_edges[st.label] = drawn

    def road_edges(self, key: str) -> list[dict] | None:
        """The road's edges of a stage as drawn and not saved yet (None: as in its file)."""
        return self._road_edges.get(self.stage(key).label)

    def set_line(self, key: str, coords: list) -> None:
        """Replace a stage's line: [[lon, lat], ...] in driving order."""
        st = self.stage(key)
        line = [(float(lon), float(lat)) for lon, lat in coords]
        if len(line) < 2:
            raise TraceError("the line needs at least two points")
        with self._lock:
            self._lines[st.label] = line
            for k in [k for k in self._analyses if k[0] == st.stage_id]:
                del self._analyses[k]

    def set_color(self, key: str, color: str) -> None:
        """A stage's line colour ("#rrggbb"), saved into the KML as the line's style."""
        from .core.kml_edit import _hex_to_kml

        st = self.stage(key)
        _hex_to_kml(color)  # checks it
        self._colors[st.label] = color.lower()

    # --- new stages (GUI): drawn on the map, written into the file as a new folder when saved ---

    def _trace(self, label: str) -> Trace:
        if label in self._new:
            return Trace(list(self._new[label]), "line", f"new stage {label!r}", label, [], [], [], "")
        return pick_trace(self._parsed(), pick=label)

    def _code(self, label: str) -> str:
        if label in self._new:
            return stage_code(label)
        return next(e.code for e in stage_entries(self._parsed()) if e.label == label)

    def _in_folder(self, label: str) -> bool:
        return label in self._new or next(e.alone for e in stage_entries(self._parsed()) if e.label == label)

    def _check_name(self, name: str, label: str | None = None) -> str:
        name = " ".join(str(name).split())
        if not name:
            raise TraceError("a stage needs a name")
        for other in self.stages:
            if other.label == label:
                continue
            if self._names.get(other.label, other.label).casefold() == name.casefold():
                raise TraceError(f"another stage is called {name!r}")
            if other.stage_id == stage_id_for(self.location["id"], name):
                raise TraceError(
                    f"{name!r} would share the stage file of {self._names.get(other.label, other.label)!r}"
                )
        return name

    def drawer(self):
        from .process.draw import Drawer

        if self._drawer is None:
            loc = self.location["id"]  # the roads go to the project's _cache/draw/, shared by its stages
            root = stage_mod.project_cache(stage_mod.project_dir(loc), stage_mod.DRAW)
            self._drawer = Drawer(f"{loc}_draw", log=self.log.append, root=root)
        return self._drawer

    def take_drawer(self, drawer) -> None:
        """The drawer of a line drawn before there was a project: its roads are kept, new ones go to the project's cache."""
        loc = self.location["id"]
        drawer.name = f"{loc}_draw"
        drawer.root = stage_mod.project_cache(stage_mod.project_dir(loc), stage_mod.DRAW)
        drawer.log = self.log.append
        self._drawer = drawer

    def add_stage(self, name: str, coords: list, place: str = "") -> str:
        """A new stage with a drawn line ([[lon, lat], ...]) and its place (menu name, the folder's description);
        returns its label (its name, e.g. "SS3")."""
        name = self._check_name(name)
        line = [(float(lon), float(lat)) for lon, lat in coords]
        if len(line) < 2:
            raise TraceError("the line needs at least two points")
        with self._lock:
            self._new[name] = line
            if " ".join(place.split()):
                self._places[name] = " ".join(place.split())
        return name

    def remove_stage(self, key: str) -> None:
        """Drop a new stage (one that is not in the file yet)."""
        st = self.stage(key)
        if st.label not in self._new:
            raise TraceError(f"{st.label!r} is in the file; edit it there or revert its edits")
        with self._lock:
            for d in (self._new, self._edits, self._lines, self._colors, self._names, self._places, self._features):
                d.pop(st.label, None)
            for k in [k for k in self._analyses if k[0] == st.stage_id]:
                del self._analyses[k]

    def delete_stage(self, key: str) -> None:
        """A stage deleted: a new one is dropped at once; one in the project is gone on Save (its folder into the
        recycle bin), until then keep_stage takes it back."""
        st = self.stage(key)
        if st.label in self._new:
            self.remove_stage(key)
            return
        with self._lock:
            self._deleted.add(st.label)

    def keep_stage(self, key: str) -> None:
        """A stage deleted but not saved yet: kept after all."""
        with self._lock:
            self._deleted.discard(self.stage(key).label)

    def edit_location(self, name: str | None = None, description: str | None = None) -> None:
        """The location is the route file: its name is the KML document's name (the location id, and so every stage
        file id, follow it), its description the document's description. Written into the file when saved."""
        if name is not None:
            name = " ".join(str(name).split())
            if not name:
                raise TraceError("the location needs a name")
        with self._lock:
            if name is not None and name != self.location.get("name"):
                self._location_name = name
                self.plan = plan_file(self.trace_file, **{**self._plan_args, "location": name})
                self._analyses.clear()  # the stage ids changed
            if description is not None and description.strip() != self.location_description:
                self._location_description = description.strip()

    @property
    def location_description(self) -> str:
        if self._location_description is not None:
            return self._location_description
        return document_description(self._parsed())

    @property
    def location_edited(self) -> bool:
        return self._location_name is not None or self._location_description is not None or self._author is not None

    @property
    def author(self) -> dict:
        """Who made the route file: {name, email, url} (email and url optional), from the KML or as edited."""
        return dict(self._author) if self._author is not None else read_author(self._parsed())

    def edit_author(self, name: str = "", email: str = "", url: str = "") -> None:
        """The route file's author, saved as the KML document's atom:author (and atom:link for the url); the
        stage files' [source] get it too."""
        author = {k: " ".join(str(v).split()) for k, v in (("name", name), ("email", email), ("url", url))}
        author = {k: v for k, v in author.items() if v}
        if (author.get("email") or author.get("url")) and not author.get("name"):
            raise TraceError("give the author's name (or nickname) too")
        if author.get("email") and "@" not in author["email"]:
            raise TraceError(f"{author['email']!r} is not an email address")
        with self._lock:
            self._author = None if author == read_author(self._parsed()) else author

    def set_place(self, key: str, place: str) -> None:
        """A stage's place, its menu name (e.g. "Maurines"): saved as its KML folder's description."""
        st = self.stage(key)
        place = " ".join(str(place).split())
        with self._lock:
            if place == self._trace(st.label).place:
                self._places.pop(st.label, None)
            else:
                self._places[st.label] = place

    def rename(self, key: str, name: str) -> None:
        """A stage's new name, e.g. "SS3 Maurines": its folder (or line) in the KML when saved, and its stage file id
        (<location>_<stage code>)."""
        st = self.stage(key)
        name = self._check_name(name, st.label)
        with self._lock:
            if name == st.label:
                self._names.pop(st.label, None)
            else:
                self._names[st.label] = name
            self._analyses.clear()  # stage ids may have changed

    def _colours_in_file(self) -> dict[str, str]:
        if self._file_colors is None:
            self._file_colors = line_colors(self._parsed())
        return self._file_colors

    def revert(self, key: str) -> None:
        """Back to the file's placemarks and line."""
        st = self.stage(key)
        with self._lock:
            self._edits.pop(st.label, None)
            self._lines.pop(st.label, None)
            self._colors.pop(st.label, None)
            self._names.pop(st.label, None)
            self._places.pop(st.label, None)
            self._side.pop(st.label, None)
            self._side_auto.discard(st.label)
            self._zones.pop(st.label, None)
            self._road_edges.pop(st.label, None)
            self._deleted.discard(st.label)
            for k in [k for k in self._analyses if k[0] == st.stage_id]:
                del self._analyses[k]

    @property
    def edited(self) -> list[str]:
        return list(
            dict.fromkeys(
                [
                    *self._new,
                    *self._edits,
                    *self._lines,
                    *self._colors,
                    *self._names,
                    *self._places,
                    *self._side,
                    *self._zones,
                    *self._road_edges,
                    *self._deleted,
                ]
            )
        )

    def _stage_edits(self) -> list[StageEdit]:
        edits = []
        for k in self.edited:
            if k in self._new:
                edits.append(
                    StageEdit(
                        k,
                        self._edits.get(k, []),
                        self._lines.get(k, self._new[k]),
                        self._colors.get(k),
                        self._names.get(k),
                        self._places.get(k),
                        new=True,
                        side_roads=self._side.get(k),
                        side_zones=self._zones.get(k),
                        road_edges=self._road_edges.get(k),
                    )
                )
            else:
                edits.append(
                    StageEdit(
                        k,
                        self._edits.get(k),
                        self._lines.get(k),
                        self._colors.get(k),
                        self._names.get(k),
                        self._places.get(k),
                        side_roads=self._side.get(k),
                        side_zones=self._zones.get(k),
                        deleted=k in self._deleted,
                        road_edges=self._road_edges.get(k),
                    )
                )
        return edits

    def save_kml(self, out: str | Path) -> Path:
        """The route with the edits written to `out` as a KML (.kml, or .kmz for a KMZ; see core/kml_edit.py). The
        session then works on `out`, with the edits saved."""
        out = save_kml(
            self._parsed(),
            self._stage_edits(),
            out,
            document=self._location_name,
            description=self._location_description,
            author=self._author,
        )
        self._reload(out)
        return out

    def export_kml(self, out: str | Path) -> Path:
        """The location's stages as they are now (edits not saved included) as one KML or KMZ to share
        (core/kml_edit.location_kml)."""
        from .core.kml_edit import location_kml
        from .core.route_store import project_stages

        with self._lock:
            found = project_stages(self._parsed(), self._stage_edits(), self.location["id"])
            infos = [self._stage_info(sid, st) for sid, st in found]
        name = self.location.get("name") or self.location["id"]
        return location_kml([st for _, st in found], out, name, self.location_description, self.author, infos)

    def _stage_info(self, stage_id: str, st: StageEdit) -> StageInfo:
        """A stage's timed length, surfaces and the build's own splits, with no download: the surfaces from its analysis when there is one
        (what the app shows), else from its placemarks and, where they do not say, its stage file."""
        crs = default_crs(*st.coords[0], self.location.get("country"))
        t = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        inv = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        path = [t.transform(lon, lat) for lon, lat in st.coords]
        on_line = place_marks(st.marks or [], path, t, inv)
        a = next((v for k, v in self._analyses.items() if k[0] == stage_id and not k[3]), None)
        if a:
            placed, total = a.placed, a.route_km * 1000
            start, changes = a.surfaces.start, [(c["s"], c["surface"]) for c in a.surfaces.changes]
        else:
            total = sum(math.dist(p, q) for p, q in zip(path, path[1:]))
            placed = on_line
            changes = [(p.s, p.mark.surface) for p in placed if p.mark.surface]
            start = changes[0][1] if changes and changes[0][0] <= START_SURFACE_M else None
            if start is None and stage_exists(stage_id):
                f = stage_file_for(stage_id)
                try:
                    route = stage_mod.parse_stage_file(f.read_text(encoding="utf-8"), f).route
                except (OSError, ValueError, StageError):
                    route = None  # a stage file that does not read: the surfaces are left out
                if route:
                    start = route.surface
                    if not changes:
                        marks = [Mark(c.surface, c.lon, c.lat, None, c.surface) for c in route.surfaces]
                        changes = [(p.s, p.mark.surface) for p in place_marks(marks, path, t, inv)]
        at = {p.mark.timing: p.s for p in placed if p.mark.timing in ("start", "finish")}
        timed = len(at) == 2 and at["start"] < at["finish"]
        lo, hi = (at["start"], at["finish"]) if timed else (0.0, total)
        metres: dict[str, float] = {}
        if start:
            runs = [(0.0, start), *changes, (total, "")]
            for (s0, surface), (s1, _) in zip(runs, runs[1:]):
                n = min(s1, hi) - max(s0, lo)
                if n > 0:
                    metres[surface] = metres.get(surface, 0.0) + n
        auto = []
        ends = {p.mark.timing: p.s for p in on_line if p.mark.timing in ("start", "finish")}
        if timed and sum(p.mark.timing == "split" for p in on_line) < 2:  # as the build does (export/stage_ir.py)
            s = np.r_[0.0, np.cumsum([math.dist(p, q) for p, q in zip(path, path[1:])])]
            xy = np.array(path)
            for k in (1, 2):
                at_s = ends["start"] + (ends["finish"] - ends["start"]) * k / 3
                auto.append(inv.transform(np.interp(at_s, s, xy[:, 0]), np.interp(at_s, s, xy[:, 1])))
        return StageInfo(hi - lo, timed, sorted(metres.items(), key=lambda x: -x[1]), auto)

    def pack(self, out: str | Path) -> dict:
        """The project as saved, as one zip to share without its downloads and builds (core/pack.py), who made it
        with it. Edits not saved are not in it."""
        from .core.pack import pack_project

        return pack_project(self.save_path.parent, Path(out))

    @property
    def save_path(self) -> Path:
        """Where Save writes: the project, <location>/<location>.acrmg, its stages' route files beside it
        (<stage>/<stage>.route.geojson, core/route_store.py). A route file opened from elsewhere is only read."""
        return stage_mod.location_file(stage_mod.project_dir(self.location["id"]))

    @property
    def pending_move(self) -> tuple[str, str] | None:
        """(old, new) location id when the location was renamed (its name, so its id) and its folder is still under
        the old id: Save moves it (apply_moves). None otherwise."""
        old, new = self._saved_location, self.location["id"]
        return (old, new) if old != new and stage_mod.project_dir(old).is_dir() else None

    def _stage_renames(self) -> list[tuple[str, str]]:
        """(old, new) stage id of each stage renamed in the app (its code: SS1 to SS4) whose stage file is in the
        location's folder already, both under the location's current id."""
        out = []
        for st in self.plan.stages:  # as in the file
            new = self.stage(st.label).stage_id
            if new != st.stage_id and stage_exists(st.stage_id):
                out.append((st.stage_id, new))
        return out

    def planned_moves(self) -> dict | None:
        """What Save moves first, or None: a renamed location (its folder; "from" and "to" differ) and renamed stages;
        "stages" pairs each stage id as on disk now with the one it becomes."""
        old_loc, new_loc = self._saved_location, self.location["id"]
        located = self.pending_move is not None
        pairs = []
        for st in self.plan.stages:
            stem = st.stage_id[len(new_loc) + 1 :]
            if not (stage_mod.project_dir(old_loc if located else new_loc) / stem / f"{stem}.toml").is_file():
                continue
            before, after = f"{old_loc if located else new_loc}_{stem}", self.stage(st.label).stage_id
            if before != after:
                pairs.append([before, after])
        if not located and not pairs:
            return None
        return {"from": old_loc if located else new_loc, "to": new_loc, "stages": pairs}

    def apply_moves(self) -> list[str]:
        """Do what planned_moves says: the renamed location's folder, stage ids and data to its new id
        (core.stage.move_location), then each renamed stage's files and data (core.stage.move_stage). The session
        follows (a route file it works on in that folder moves with it)."""
        done = []
        with self._lock:
            mv = self.pending_move
            if mv:
                old, new = mv
                src = stage_mod.project_dir(old)
                dst = src.parent / new
                done += stage_mod.move_location(old, new, self.location.get("name"))
                if self.trace_file.parent.resolve() == src.resolve():
                    name = self.trace_file.name
                    if name.lower().startswith(f"{old}{WORK_SUFFIX}"):
                        name = f"{new}{name[len(old) :]}"
                    self.trace_file = dst / name
                    self._file = None  # parsed again from where it is now
                self._saved_location = new
            from .process.route_import import set_stage_names

            labels = {self.stage(st.label).stage_id: st.label for st in self.plan.stages}
            for old_id, new_id in self._stage_renames():
                done += stage_mod.move_stage(old_id, new_id)
                label = labels[new_id]  # its names in the file follow the new one ([stage], [event] code)
                f = stage_mod.stage_path(new_id)
                text = set_stage_names(f.read_text(encoding="utf-8"), self._names[label], self._places.get(label))
                f.write_text(text, encoding="utf-8", newline="\n")
            self._analyses.clear()
        return done

    move_location = apply_moves  # the name it had

    def save(self) -> Path:
        """The edits written to save_path (a renamed location moved first: pending_move); the session then works on
        that file. The location's menu name and author in the project file follow the route file's."""
        if self.planned_moves():
            raise StageError("the location or a stage was renamed: move it first (apply_moves)")
        from .core import paths
        from .core.route_store import write_project
        from .process.route_import import replace_blocks, set_keys

        out = self.save_path
        project = out.parent
        project.mkdir(parents=True, exist_ok=True)
        author, description = self.author, self.location_description
        with self._lock:
            self._trash_deleted(project)
            write_project(project, self._parsed(), self._stage_edits(), self.location["id"])
            places = {
                e.label: (self._names.get(e.label, e.label), self._places.get(e.label, e.place))
                for e in stage_entries(self._parsed())
                if e.label not in self._deleted
            }
        self._places_into_stage_files(places)
        if not out.is_file():
            stage_mod.write_location(project, dict(self.location), author)
        name = self.location.get("name")
        if name and (stage_mod.read_location(project) or {}).get("name") != name:
            out.write_text(set_keys(out.read_text(encoding="utf-8"), "location", {"name": name}), encoding="utf-8")
        text = out.read_text(encoding="utf-8")
        if (tomllib.loads(text).get("location") or {}).get("id") != project.name:  # a folder copied or renamed by hand
            text = set_keys(text, "location", {"id": project.name})
            out.write_text(text, encoding="utf-8")
        old = tomllib.loads(text).get("project") or {}
        block = stage_mod.project_block(description, str(old.get("licence") or ""))  # the licence is kept as it is
        if description != old.get("description", ""):
            out.write_text(replace_blocks(text, {"project": block}).rstrip("\n") + "\n", encoding="utf-8")
        stage_mod.set_location_author(project, author)  # and its author
        stage_mod.stamp_app_version(project)
        paths.mark_opened(project)
        self._reload(out)
        return out

    def _places_into_stage_files(self, places: dict[str, tuple[str, str]]) -> None:
        """Each stage's place (the menu name) into its stage file's [stage] name and title too, which the menu shows;
        the route file has it already. Every Save, so a stage file left behind (an app before 0.8.0 changed only the
        route file) is put right as well; a file already right is not written. {label: (its name, its place)}"""
        from .process.route_import import set_stage_names

        for label, (name, place) in places.items():
            f = stage_mod.stage_path(self.stage(label).stage_id)
            if f is None or not f.is_file():
                continue
            text = f.read_text(encoding="utf-8")
            new = set_stage_names(text, name, place or None)
            if new != text:
                f.write_text(new, encoding="utf-8", newline="\n")

    def _trash_deleted(self, project: Path) -> None:
        """The deleted stages' folders (route file, stage file, pacenotes, build, Stage IRs) into the recycle bin,
        whole: restored from there, the stage is back when the project opens again."""
        if not self._deleted:
            return
        from send2trash import send2trash

        loc = self.location["id"]
        for st in self.plan.stages:
            if st.label not in self._deleted:
                continue
            folder = project / self.stage(st.label).stage_id[len(loc) + 1 :]
            if folder.is_dir():
                send2trash(str(folder))

    def _reload(self, path: Path) -> None:
        """Work on `path` (just written with the edits): edits cleared, the roads kept."""
        with self._lock:
            self.trace_file = Path(path)
            self._location_name = None  # now the file's own name and description
            self._location_description = None
            self._author = None
            self.plan = plan_file(self.trace_file, **self._plan_args)
            self._saved_location = self.plan.location["id"]
            self._file = None
            self._edits.clear()
            self._lines.clear()
            self._colors.clear()
            self._names.clear()
            self._places.clear()
            self._new.clear()
            self._deleted.clear()
            self._side.clear()
            self._side_auto.clear()
            self._zones.clear()
            self._road_edges.clear()
            self._file_colors = None
            self._analyses.clear()

    def _parsed(self):
        if self._file is None:
            self._file = read_trace(self.trace_file)
        return self._file

    def preview(self, key: str, **opts) -> dict:
        """One stage as plain data for a map view."""
        st = self.stage(key)
        a = self.analyse(key, **opts)
        with self._lock:
            self._fill_side_roads(st, a)

        def ll(x: float, y: float) -> list[float]:
            lon, lat = a.inv.transform(x, y)
            return [round(lon, 7), round(lat, 7)]

        return {
            "label": st.label,
            "stage_id": st.stage_id,
            "file": self.stage_file(st.stage_id),
            "location": self.location,
            "crs": a.crs,
            "route_km": round(a.route_km, 3),
            "roads": a.roads,
            "road_runs": a.runs,
            "trace": [[round(lon, 7), round(lat, 7)] for lon, lat in a.trace.coords],
            "route": [ll(x, y) for x, y in a.path],  # the line (the road), as the km and the marks are along it
            "marks": [
                {
                    "name": p.mark.name,
                    "timing": p.mark.timing,
                    "surface": p.mark.surface,
                    "look": p.mark.look,
                    "km": round(p.s / 1000, 3),
                    "off_m": round(p.off, 1),
                    "lon": round(p.lon, 7),
                    "lat": round(p.lat, 7),
                }
                for p in a.placed
            ],
            "surfaces": _surface_json(a.surfaces),
            "osm_surfaces": _surface_json(a.osm),
            "segments": [
                {"style": style, "coords": [ll(x, y) for x, y in xy]}
                for xy, style in route_segments(a.path, a.surfaces, a.placed)
            ],
            "warnings": [_note_json(w) for w in a.warnings],
            "errors": [_note_json(e) for e in a.errors],
            "side_roads": self._side_json(st.label, a.trace),
            "edited": st.label in self.edited,
        }

    def route_changed(self, key: str, **opts) -> bool | None:
        """The route or placemarks were edited since the stage file was written (None: cannot tell, e.g. the route
        has errors). [source] (the route file's name, the import date, the author) and comment lines are left out of
        the comparison: the build uses neither, and the file's name changes when the app saves into the project."""
        from .process.route_import import replace_blocks

        path = stage_mod.stage_path(self.stage(key).stage_id)
        if path is None:
            return None
        try:
            now = self.stage_text(key, check=False, **opts)  # compared only: the whole file is checked as it is written
        except Exception:  # noqa: BLE001 - an analysis error shows in Route
            return None

        def norm(text: str) -> str:
            kept = replace_blocks(text, {"source": ""}).splitlines()
            return "\n".join(ln for ln in kept if ln.strip() and not ln.lstrip().startswith("#"))

        return norm(now) != norm(path.read_text(encoding="utf-8"))

    def build_states(self, **opts) -> dict:
        """Per stage (label): its stage id, whether its stage file is there, how far it is built (none / stale / built,
        error when its stage file does not load), the steps a build would run, and route_changed."""
        from . import pipeline

        out = {}
        for st in self.stages:
            row = {"stage_id": st.stage_id, "file": stage_exists(st.stage_id)}
            if row["file"]:
                try:
                    # "waiting": a server failed and the stage goes without: nothing a build is needed for
                    rows = pipeline.status(st.stage_id)
                    steps = {r["step"]: "ok" if r.get("waiting") else r["state"] for r in rows}
                    built = [v for v in steps.values() if v != "n/a"]
                    row["state"] = (
                        "built"
                        if all(v == "ok" for v in built)
                        else "none"
                        if all(v == "missing" for v in built)
                        else "stale"
                    )
                    row["centreline"] = steps.get("centreline")
                    row["stage_ir"] = steps.get("stage_ir")  # the 3D view's terrain (Pacenotes builds it when missing)
                    row["todo"] = [k for k, v in steps.items() if v not in ("ok", "n/a")]  # what a build would run
                except Exception as e:  # noqa: BLE001 - a stage file that does not load
                    row["state"], row["error"] = "error", str(e)
            else:
                row["state"] = "none"
            row["route_changed"] = self.route_changed(st.label, **opts)
            out[st.label] = row
        return out

    def save_all(self, overwrite: bool = False, move: bool = False) -> dict:
        """Everything not saved yet: the edits into the project (save), the pacenote edits (over the named version in
        use, builds.save_pacenote_drafts) and the Terrain edits (each stage's draft into its stage file,
        core.stage.save_terrain), and 7 · Menu's picture changes (menu_pictures.save_draft). A renamed location or stage moves first; without `move`, {"confirm_move": plan} and
        nothing changes. A route file opened from elsewhere onto a project's stages: without `overwrite`,
        {"confirm_overwrite": path}. Else {"path": the project file written or None, "from": the route file it was
        opened from, "pacenotes", "terrain": the stages saved}."""
        from . import menu_pictures
        from .builds import save_pacenote_drafts
        from .core.route_store import stage_folders

        plan = self.planned_moves()
        if plan:
            if not move:
                return {"confirm_move": plan}
            self.apply_moves()
        out = self.save_path
        first = out.resolve() != self.trace_file.resolve()
        if stage_folders(out.parent) and first and not overwrite:
            return {"confirm_overwrite": str(out)}
        path = str(self.save()) if first or self.edited or self.location_edited else None
        notes = save_pacenote_drafts([st.stage_id for st in self.stages])
        terrain = [
            st.stage_id for st in self.stages if stage_exists(st.stage_id) and stage_mod.save_terrain(st.stage_id)
        ]
        project = stage_mod.project_dir(self.location["id"])
        menu = menu_pictures.save_draft(project) if stage_mod.is_project(project) else []  # 7 · Menu's pictures
        return {
            "path": path,
            "from": str(self.trace_file) if first else None,
            "pacenotes": notes,
            "terrain": terrain,
            "menu": menu,
        }

    def stage_text(self, key: str, check: bool = True, **opts) -> str:
        """The stage file as it would be written (no check views; raises on the analysis' errors). check=False: only
        the tables written are checked, not the whole file (route_import.stage_text), to compare it."""
        st = self.stage(key)
        a = self.analyse(key, **opts)
        if a.errors:
            raise RouteImportError(f"{a.desc}:\n  " + "\n  ".join(a.errors))
        with self._lock:
            self._fill_side_roads(st, a)
        a = self._with_side_roads(st.label, a)
        path, created, text = load_stage(st.stage_id, self.location["id"])
        return stage_text(
            a,
            text,
            created,
            self.location,
            path,
            self._names.get(st.label),
            self._places.get(st.label),
            self.author,
            check=check,
        )

    # --- road and roadside choices (GUI Terrain step): into the stage's Terrain draft, the stage file on Save (or with
    # the stage file when it is written, for a stage with none yet) ---

    def looks(self) -> dict[str, dict]:
        """Per stage: its road's look per surface kind (road_look: {kind: look}), which roadside kinds the build adds
        (guardrails, parapets, ditches, walls, rockfaces), painted lines (road_lines) and the advanced settings
        (advanced: {table: {key: value}}, stage_mod.ADVANCED),
        as its stage file has them (stage_mod.read_look) or as chosen before it had one; `file`: it has one;
        `surfaces`: its road's ACR categories as far as the stage file tells ([] without one); `placed`: how many of
        each kind the stage file places ([roadside] runs: {kind: n}), None when the build places them by the rules;
        `error`: why its stage file does not read (the defaults shown), else None."""
        return {st.label: self._look_row(st) for st in self.stages}

    def _look_row(self, st) -> dict:
        """looks()' row of one stage: its stage file (with the Terrain edits not saved yet) read and checked once."""
        row = dict(stage_mod.LOOK_DEFAULTS)
        has = stage_exists(st.stage_id)
        surfaces: list[str] = []
        placed = None
        error = None
        if has:
            f = stage_file_for(st.stage_id)
            try:  # one stage file that does not read leaves the others shown (it shows why)
                text = stage_mod.terrain_text(st.stage_id)  # with the Terrain edits not saved yet
                row |= stage_mod.read_look(text)
                try:
                    cfg = stage_mod.parse_stage_file(text, f)  # once: its surfaces and its runs
                except StageError:
                    cfg = None
                surfaces, placed = self._categories(cfg), self._placed(cfg)
            except (OSError, ValueError, StageError) as e:  # tomllib's error is a ValueError
                error = f"{f.name}: {e}"
        with self._lock:
            kept = dict(self._looks.get(st.label, {}))
        adv = kept.pop("advanced", None)  # only the ones changed: over the defaults
        row |= kept
        if adv:
            row["advanced"] = {t: row["advanced"][t] | adv.get(t, {}) for t in stage_mod.ADVANCED}
        return row | {"file": has, "surfaces": surfaces, "placed": placed, "error": error}

    @staticmethod
    def _placed(cfg) -> dict[str, int] | None:
        """How many of each roadside kind a stage file places ([roadside] runs: {kind: n}, every kind; cfg: the file
        as read, None when it does not load); None without runs (the build places them by the rules) or without cfg."""
        runs = cfg.roadside.runs if cfg is not None else None
        if runs is None:
            return None
        return {k: sum(r.kind == k for r in runs) for k in stage_mod.ROADSIDE_KINDS}

    @staticmethod
    def _categories(cfg) -> list[str]:
        """The ACR menu categories (Tarmac, Gravel, Snow) of a stage file's road surfaces (cfg: the file as read, None
        when it does not load): the project's location surface when it sets one, else the start surface's and its
        changes' (the build picks the longest); [] without cfg."""
        if cfg is None:
            return []
        if cfg.location.surface:
            return [cfg.location.surface]
        cats = [stage_mod.CATEGORY[cfg.route.surface]] + [stage_mod.CATEGORY[c.surface] for c in cfg.route.surfaces]
        return list(dict.fromkeys(cats))

    def set_look(self, key: str, look: dict) -> dict:
        """Set some of a stage's road and roadside choices (keys of stage_mod.LOOK_DEFAULTS). A stage with a stage file
        gets them in its Terrain draft (checked: the file must still load), the stage file on Save; one without keeps
        them until write()."""
        st = self.stage(key)
        look = {
            k: (v if k in ("road_look", "advanced") else bool(v))
            for k, v in look.items()
            if k in stage_mod.LOOK_DEFAULTS
        }
        if "road_look" in look:  # {kind: look or "auto"} (or one look for every kind it has): checked here
            stage_mod.merge_looks({}, look["road_look"])
        if "advanced" in look:  # {table: {key: value or None}}: checked here as the build checks them
            stage_mod.set_advanced("", stage_mod.merge_advanced({}, look["advanced"]))
        if stage_exists(st.stage_id):
            self._write_look(st.stage_id, look)
        else:
            with self._lock:
                kept = self._looks.get(st.label, {})
                if "road_look" in look:
                    look["road_look"] = stage_mod.merge_looks(kept.get("road_look", {}), look["road_look"])
                if "advanced" in look:
                    look["advanced"] = stage_mod.merge_advanced(kept.get("advanced", {}), look["advanced"])
                self._looks[st.label] = kept | look
        return self._look_row(st)  # this stage's only: the others did not change

    @staticmethod
    def _write_look(stage_id: str, look: dict) -> None:
        look = dict(look)
        road_look = look.pop("road_look", None)
        if road_look is not None:  # [install], as 8 · Install writes it: into the stage file itself
            path = stage_file_for(stage_id)
            stage_mod.edit_stage_file(path, lambda text: stage_mod.set_look(text, {"road_look": road_look}))
        if look:
            Session._edit_stage_file(stage_id, lambda text: stage_mod.set_look(text, look))

    @staticmethod
    def _edit_stage_file(stage_id: str, change) -> None:
        """A Terrain edit, change(text) -> text, checked, into the stage's Terrain draft: the stage file gets it on
        Save (stage_mod.edit_terrain, save_terrain)."""
        stage_mod.edit_terrain(stage_id, change)

    # --- placed roadside (GUI Terrain step): generated by the rules, then edited on the map ---
    def _roadside_stage(self, key: str):
        st = self.stage(key)
        if not stage_exists(st.stage_id):
            raise StageError(f"{key}: no stage file yet: Fetch the stage first (Route)")
        return stage_mod.load_stage_terrain(st.stage_id)  # with the Terrain edits not saved yet

    def roadside_view(self, key: str) -> dict:
        """The stage's built centre line and its placed roadside runs (export.roadside.roadside_view)."""
        from .export.roadside import roadside_view

        return roadside_view(self._roadside_stage(key))

    def roadside_generate(self, key: str, kinds: list[str] | None = None) -> dict:
        """Place the roadside by the rules now and write the runs into the stage file (the Terrain draft): the given
        run kinds (Place by terrain), or without them the kinds turned on. They replace the runs of those kinds; the
        other kinds' runs stay (placed by hand, or before), and the new ones keep clear of them. The view after."""
        from .export.roadside import generate_runs

        st = self._roadside_stage(key)
        rs = st.config.roadside
        if kinds is None:
            chosen = {kind for kind, toggle in ROADSIDE_KIND_TOGGLE.items() if getattr(rs, toggle)}
        else:
            chosen = set(kinds)
        kept = [r.model_dump(exclude_none=True) for r in rs.runs or () if r.kind not in chosen]
        runs = kept + generate_runs(st, kinds)
        self._edit_stage_file(st.name, lambda text: stage_mod.set_roadside_runs(text, runs))
        return self.roadside_view(key)

    def set_roadside_runs(self, key: str, runs: list[dict] | None) -> dict:
        """The stage's placed runs as edited on the map ({kind, side, start: [lon, lat], end: [lon, lat]}, a ditch's
        depth_m and finish, a fence's or barrier's offset_m, a tape's color, a barbed wire's poles when set; None: back to the rules at build), into the stage's Terrain draft (the stage file on
        Save); the view after."""
        st = self._roadside_stage(key)
        keys = ("kind", "side", "start", "end", "depth_m", "finish", "offset_m", "color", "poles")
        clean = None if runs is None else [{k: r[k] for k in keys if r.get(k) is not None} for r in runs]
        self._edit_stage_file(st.name, lambda text: stage_mod.set_roadside_runs(text, clean))
        return self.roadside_view(key)

    # --- the rally day (GUI Props step): [rally], placed by the rules, then edited on the map ---
    def rally_view(self, key: str, drive: str | None = None) -> dict:
        """The stage's rally day (export.rally_view.view): signs, tape, vehicles, chicanes, spectators; drive: a
        variant's, its own items to edit and those every drive shares to be seen."""
        from .export.rally_view import view

        return view(self._roadside_stage(key), drive or None)

    def rally_scene(self, key: str, drive: str | None = None) -> dict:
        """The stage's rally day as rally_view has it, for the 3D view: on the ground of the last build
        (builds.rally_scene)."""
        from .builds import rally_scene

        return rally_scene(self._roadside_stage(key), drive or None)

    def set_rally(self, key: str, change: dict, drive: str | None = None) -> dict:
        """Set some of the stage's [rally] keys (core.rally.SETTINGS, and objects: the whole list as edited on the map,
        None: nothing placed) into its Terrain draft; the view after. drive: a variant's own items (objects only: the
        settings are the stage's), into its [[variants]] rally."""
        from .core.rally import set_text
        from .core.variants import set_rally
        from .export.rally_view import clean

        st = self._roadside_stage(key)
        if "objects" in change:
            change = {**change, "objects": clean(change["objects"])}
        if drive:
            if set(change) != {"objects"}:
                raise StageError("a variant has its own rally day items only: the settings are the full stage's")
            self._edit_stage_file(st.name, lambda text: set_rally(text, drive, change["objects"]))
        else:
            self._edit_stage_file(st.name, lambda text: set_text(text, change))
        return self.rally_view(key, drive)

    def place_rally(self, key: str, kinds: list[str], change: dict | None = None, drive: str | None = None) -> dict:
        """Place these kinds by the rules now (after setting some keys: the spectators' number, the seed), the others
        as they are on the map; into the Terrain draft. The view after, with the rules' notes. drive: in a variant's
        own items, along it as it is driven (kinds of core.rally.DRIVE_KINDS only)."""
        from .core.rally import set_text
        from .core.variants import set_rally
        from .export.rally_view import replaced

        st = self._roadside_stage(key)
        if change:
            self._edit_stage_file(st.name, lambda text: set_text(text, change))
            st = self._roadside_stage(key)
        objects, notes = replaced(st, kinds, drive or None)
        if drive:
            self._edit_stage_file(st.name, lambda text: set_rally(text, drive, objects))
        else:
            self._edit_stage_file(st.name, lambda text: set_text(text, {"objects": objects}))
        return self.rally_view(key, drive) | {"notes": notes}

    # --- other ways to drive the stage (GUI Route step): [[variants]] ---
    def variants(self, key: str) -> dict:
        """The stage's variants on its line as it is now (core.variants.view): {"variants": [...], "full_m":
        the full stage's length, "most": how many it may have, "file": it has a stage file to keep them in}."""
        from .core.crs import stage_crs
        from .core.variants import view

        st = self.stage(key)
        if not stage_exists(st.stage_id):
            return {"variants": [], "most": stage_mod.MAX_VARIANTS, "file": False}
        cfg = stage_mod.parse_stage_file(stage_mod.terrain_text(st.stage_id), stage_file_for(st.stage_id))
        o = self.outline(key)
        crs = cfg.terrain.crs or stage_crs(*o["trace"][0], cfg.location.country)
        return view(cfg.variants, o["trace"], o["marks"], crs) | {"most": stage_mod.MAX_VARIANTS, "file": True}

    def set_variants(self, key: str, variants: list[dict]) -> dict:
        """The stage's variants, the whole list as edited in the app (core.variants.set_text), into its draft with the
        Terrain step's edits (the stage file on Save); as variants()."""
        from .builds.pacenotes import variant_edit_names
        from .builds.replay import copied
        from .core.rally import COPIED_KINDS
        from .core.replay import ReplayConfig
        from .core.variants import set_rally, set_replay, set_text

        st = self._roadside_stage(key)
        reserved = variant_edit_names(self.stage(key).stage_id)  # not given to a new variant
        had = {v.name for v in st.config.variants} | {v["name"] for v in variants if v.get("name")}
        self._edit_stage_file(st.name, lambda text: set_text(text, variants, reserved))
        # a new one: the full stage's cameras beside its road, its own from now on (#537)
        cfg = self._roadside_stage(key).config
        own = {v.name: v.rally for v in cfg.variants}
        for given, v in zip(variants, cfg.variants, strict=True):
            if v.name in had:
                continue
            # and the corner cut poles, those of the variant it is the other direction of or the full stage's: all of
            # them, as its start and finish are still to be moved (the build leaves out those not beside its road)
            of = own.get(given.get("turned_of"))
            objs = (cfg.rally.objects if of is None else of) or []
            poles = [o.model_dump(exclude_none=True) for o in objs if o.kind in COPIED_KINDS]
            if poles and v.rally is None:
                self._edit_stage_file(st.name, lambda text, n=v.name, p=poles: set_rally(text, n, p))
            if v.replay is None:
                try:
                    hand = copied(self._roadside_stage(key), v.name)
                except (StageError, OSError, ValueError) as e:  # its road not measured yet, or not placed: none
                    print(f"  {v.name}: the full stage's cameras not copied ({e})")
                    hand = ReplayConfig()
                self._edit_stage_file(st.name, lambda text, n=v.name, h=hand: set_replay(text, n, h))
        return self.variants(key)

    # --- trees planted by hand (GUI Props step): [planting] ---
    def planting(self, key: str) -> dict:
        """The stage's trees planted by hand: {"trees": [{at, kind, height}], "most": how many it may have}."""
        from .core.planting import MAX_TREES
        from .export.scenery import GROUND_COVER, HAND_COVER, HAND_TREES, PALETTES, SHRUBS, stones

        st = self._roadside_stage(key)
        return {
            "trees": [t.model_dump(exclude_none=True) for t in st.config.planting.trees],
            "most": MAX_TREES,
            # The edit menu consumes the same measured game-asset catalog as the builder.
            "tree_models": {kind: list(names) for kind, names in HAND_TREES.items()}
            | {
                kind: sorted({name for palette in PALETTES.values() for name in palette.get(kind, [])})
                for kind in ("broadleaf", "conifer")
            },
            "cover_models": list(GROUND_COVER),
            "shrub_models": list(SHRUBS),
            "stone_models": list(stones()),
            "gravel_models": list(HAND_COVER["gravel"][1]),
        }

    def set_planting(self, key: str, trees: list[dict]) -> dict:
        """The trees planted by hand, the whole list as on the map, into the stage's Terrain draft; as planting()."""
        from .core.planting import clean, set_text

        st = self._roadside_stage(key)
        self._edit_stage_file(st.name, lambda text: set_text(text, clean(trees)))
        return self.planting(key)

    # --- the replay's cameras (GUI Cameras step): [replay] ---
    def replay_view(self, key: str, drive: str | None = None) -> dict:
        """The stage's replay cameras as the next build places them (builds.replay.replay_view), a variant's with drive,
        and whether those set by hand are saved (`saved`: the stage file has them, not only its Terrain draft)."""
        from .builds import replay_view

        st = self._roadside_stage(key)
        if drive and not any(v.name == drive for v in st.config.variants):
            return {"built": True, "drive": drive, "error": f"no variant {drive!r} (removed?)"}
        return self._replay_saved(st, replay_view(st, drive=drive), drive)

    @staticmethod
    def _replay_saved(st, view: dict, drive: str | None = None) -> dict:
        from .core.replay import hand_of

        if view.get("built"):
            saved = hand_of(stage_mod.load_stage(st.name).config, drive).model_dump(mode="json")
            view["saved"] = view["by_hand"] == saved
        return view

    def set_replay(self, key: str, hand: dict, drive: str | None = None) -> dict:
        """The cameras set by hand, all of them as on the map ({cameras: [{at, over_road}], off: [[lon, lat]]}), into the
        stage's Terrain draft; the view after, without the road's line. One just put where none can stand (in the road's
        way, or far from it) is refused. drive: a variant's own ([[variants]] replay, core.variants.set_replay)."""
        from .builds import replay_view
        from .core import variants as core_variants
        from .core.replay import checked, hand_of, set_text
        from .export.replay_cameras import BAND_M, CLEAR_M

        st = self._roadside_stage(key)
        if drive and not any(v.name == drive for v in st.config.variants):
            raise StageError(f"[[variants]]: no variant {drive!r} (removed?)")
        before, new = hand_of(st.config, drive), checked(hand)
        view = replay_view(st, new, line=False, drive=drive)  # the page has the line
        if any(new.cameras[i] not in before.cameras for i in view.get("left_out", [])):
            raise StageError(
                f"No camera can stand there: at least {CLEAR_M:g} m from the road's edge, {BAND_M:g} m at most"
            )
        if drive:
            self._edit_stage_file(st.name, lambda text: core_variants.set_replay(text, drive, new))
        else:
            self._edit_stage_file(st.name, lambda text: set_text(text, new))
        return self._replay_saved(st, view, drive)

    # --- trees and buildings from the LiDAR (GUI Terrain step): [scenery], kept like the roadside choices ---
    def scenery(self, key: str) -> dict:
        """A stage's [scenery] choices (stage_mod.read_scenery, every key; or as chosen before it had a stage file),
        whether its data can place trees and buildings (`support`: process.scenery.data_support), the app's choices of
        max_distance_m (`distances`), far_trees_m's slider (`far_trees`: min, max, step), cover_band_m (`cover_bands`), grass_density (`grass_densities`) and palette
        (`palettes`; `auto_palette`: the one auto picks for the stage's country, `auto_palette_known`: False when the
        country has none and auto falls back to export.scenery.DEFAULT_PALETTE), the least clearance_m
        (`clearance_min`, the rule), whether a land use source covers it, whose fields can be filled (`fields`; None: no
        stage file read yet); `file`: it has one."""
        st = self.stage(key)
        has = stage_exists(st.stage_id)
        config = stage_mod.read_scenery(stage_mod.terrain_text(st.stage_id) if has else "")
        with self._lock:
            config |= self._scenery.get(st.label, {})
        stage, error = None, None  # read once: its data's support and its Stage IR
        if has:
            try:
                stage = stage_mod.load_stage(st.stage_id)
            except (StageError, OSError) as e:
                error = e
        support = self._scenery_support(stage, has, error)
        from .export.scenery import auto_palette  # the export's tables: loaded when the Terrain step asks

        auto, known = auto_palette(support.get("country"))
        return {
            "config": config,
            "support": {k: v for k, v in support.items() if k != "country"},
            "distances": list(stage_mod.SCENERY_DISTANCES),
            "far_trees": dict(zip(("min", "max", "step"), stage_mod.SCENERY_FAR_TREES)),
            "cover_bands": list(stage_mod.SCENERY_COVER_BANDS),
            "grass_densities": list(stage_mod.SCENERY_GRASS_DENSITIES),
            "palettes": list(stage_mod.SCENERY_PALETTES),
            "auto_palette": auto,
            "auto_palette_known": known,
            "fields": self._has_land_use(stage) if stage is not None else None,
            "clearance_min": stage_mod.SCENERY_CLEARANCE_M,
            "file": has,
            "data": self._scenery_data(st.stage_id, stage) if has else None,
        }

    @staticmethod
    def _has_land_use(stage) -> bool:
        """Whether a land use source covers the stage (its servers are not asked)."""
        from .core import registry

        named = stage.area.sources.get("landuse")
        return any(p.covers(stage.area) for p in registry.providers("landuse") if not named or p.info.id == named)

    @staticmethod
    def _scenery_data(stage_id: str, stage=None) -> dict:
        """What the trees and buildings cost, in bytes: on this computer, the point cloud downloaded for the stage's
        project (`lidar`: _lidar_dirs, shared by its stages, also read for the road's surface; downloaded again only
        when a step must read it again) and the scenery step's files (`scenery`); in the game, about how much the last Stage IR's
        trees, houses and ground cover add to the installed stage (`mod`: {trees, houses, ground_cover, total}, from
        export.scenery.mod_bytes; None before a build with them, or when the stage, as read by the caller, does not
        load)."""

        def size(d: Path) -> int:
            return sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) if d.is_dir() else 0

        stage_file = stage_file_for(stage_id)
        data_dir = stage_mod.build_dir(stage_file)
        mod = None
        from .install import ir_folder

        ir = ir_folder(stage) if stage is not None else None
        f = ir / "stage.json" if ir is not None else None
        if f is not None and f.is_file():
            key = (str(f), f.stat().st_mtime_ns)
            cached = Session._ir_scenery_cache.get(stage_id)
            if cached is None or cached[0] != key:
                try:
                    obj = json.loads(f.read_text(encoding="utf-8")).get("objects") or {}
                    est = (obj.get("scenery") or {}).get("mod_bytes")
                    if est is None and obj.get("instances"):  # a Stage IR built before it was written there
                        from .export.scenery import by_reference, mod_bytes_of

                        est = mod_bytes_of(obj["instances"], by_reference())
                    cached = (key, est)
                except (OSError, ValueError):
                    cached = (key, None)
                Session._ir_scenery_cache[stage_id] = cached
            mod = cached[1]
        lidar = sum(size(d) for d in Session._lidar_dirs(stage_file))
        return {"lidar": lidar, "scenery": size(data_dir / "scenery"), "mod": mod}

    @staticmethod
    def _lidar_dirs(stage_file: Path) -> list[Path]:
        """Where the point cloud of a stage's project is: the project's shared _cache/lidar/ (stage.pointcloud_cache) and
        the caches its stages kept before it (<build>/pointcloud/cache, moved into it at their next build)."""
        project = stage_file.parent.parent
        return [stage_mod.lidar_dir(project), *sorted(project.glob(f"*/{stage_mod.BUILD_DIR}/pointcloud/cache"))]

    _ir_scenery_cache: dict = {}  # stage id -> ((stage.json path, mtime), its objects.scenery.mod_bytes)

    def delete_scenery_data(self, key: str) -> dict:
        """Delete the point cloud downloaded for a stage's project (_lidar_dirs: shared by its stages): what was found
        in it stays (the trees, buildings and road surface built from it), so its stages build without it until a step
        must read the points again (its parameters, the line or the code changed), which downloads them again. The
        stage's scenery() after."""
        import shutil

        st = self.stage(key)
        if not stage_exists(st.stage_id):
            raise StageError("no stage file yet: nothing downloaded")
        for d in self._lidar_dirs(stage_file_for(st.stage_id)):
            if d.is_dir():
                shutil.rmtree(d)
        return self.scenery(key)

    @staticmethod
    def _scenery_support(stage, has: bool, error: Exception | None = None) -> dict:
        """process.scenery.data_support for the stage (as read by the caller); without a stage file, or one that does
        not load (error), not ok and why (in notes)."""
        out = {"ok": False, "trees": False, "buildings": False, "pointcloud": None, "pointcloud_title": None,
               "density": None, "classes": None, "landcover": None, "notes": [], "checked": None}  # fmt: skip
        if not has:
            return out | {"notes": ["no stage file yet: Fetch the stage first (Route), then its data is checked"]}
        from .process.scenery import data_support

        if stage is None:
            return out | {"notes": [f"the stage file does not load: {error}"]}
        return data_support(stage) | {"country": stage.config.location.country}

    def set_scenery(self, key: str, change: dict) -> dict:
        """Set some of a stage's [scenery] choices (enabled, trees, buildings, ground_cover, max_distance_m,
        clearance_m, palette, cover_band_m, grass_density, fill_green_fields, fill_ripe_fields,
        fields_to_road, fields_smaller_by_road),
        checked as the build checks them (e.g. a clearance under 0.30 m is refused). A stage with a stage file gets
        them in its Terrain draft (the stage file on Save); one without keeps them until write(). The stage's scenery() after."""
        st = self.stage(key)
        if stage_exists(st.stage_id):
            self._edit_stage_file(st.stage_id, lambda text: stage_mod.set_scenery(text, change))
        else:
            with self._lock:
                kept = self._scenery.get(st.label, {}) | dict(change)
                checked = stage_mod.read_scenery(stage_mod.set_scenery("", kept))  # refused now, not at write()
                self._scenery[st.label] = {k: checked[k] for k in kept}
        return self.scenery(key)

    def scenery_view(self, key: str) -> dict:
        """The trees and buildings the stage's last build placed (process.scenery.scenery_view): {trees: [[lon, lat,
        height_m, kind, left_out], ...], buildings: [[[lon, lat], ...], ...], stats}; none without a stage file or a build."""
        none = {"trees": [], "buildings": [], "stats": None}
        st = self.stage(key)
        try:
            from .process.scenery import scenery_view
        except ImportError:  # not there yet in this version
            return none
        if not stage_exists(st.stage_id):
            return none
        from .builds.scenery_shown import left_out
        from .export.scenery import load

        stage = stage_mod.load_stage(st.stage_id)
        view = scenery_view(stage)
        trees, buildings = load(stage)
        # the kinds the stage is built with (low_as_forest, as_mapped), and why a tree is not in the game ("": it is)
        for shown, t, why in zip(view["trees"], trees, left_out(stage, trees, buildings)):
            shown[3:] = [t["kind"], why]
        return view

    def write(self, key: str, *, dry_run: bool = False, log=_quiet, **opts) -> ImportResult:
        """Write the stage file, <location>/<stage>/<stage>.toml, from the analysis (and the check views)."""
        if not dry_run and self.planned_moves():
            raise StageError("the location or a stage was renamed: Save first, which moves its files and data")
        st = self.stage(key)
        a = self.analyse(key, **opts)
        with self._lock:
            self._fill_side_roads(st, a)
        a = self._with_side_roads(st.label, a)
        res = import_route(
            st.stage_id,
            self.trace_file,
            pick=st.label,
            location=self.location,
            analysis=a,
            title=self._names.get(st.label),
            place=self._places.get(st.label),
            author=self.author,
            dry_run=dry_run,
            log=log,
        )
        with self._lock:
            look = None if dry_run else self._looks.pop(st.label, None)
            scenery = None if dry_run else self._scenery.pop(st.label, None)
        f = stage_file_for(st.stage_id)
        if look:  # chosen in the Terrain step before the stage had a file: into it as it is written
            stage_mod.edit_stage_file(f, lambda text: stage_mod.set_look(text, look))
        if scenery:
            stage_mod.edit_stage_file(f, lambda text: stage_mod.set_scenery(text, scenery))
        return res


WORK_SUFFIX = ".acrmg"  # the app's own copy of a route file: "<name>.acrmg.kml"


def work_path(path: str | Path, kmz: bool = False) -> Path:
    """The app's file for a route file: itself when it is one already, else "<name>.acrmg.kml" beside it (.kmz)."""
    path = Path(path)
    ext = ".kmz" if kmz else ".kml"
    if path.name.lower().endswith(WORK_SUFFIX + path.suffix.lower()) and path.suffix.lower() == ext:
        return path
    stem = path.stem[: -len(WORK_SUFFIX)] if path.stem.lower().endswith(WORK_SUFFIX) else path.stem
    return path.with_name(f"{stem}{WORK_SUFFIX}{ext}")


ROUTE_SUFFIXES = (".kml", ".kmz", ".gpx", ".geojson")  # not .json: a location folder's pacenote files are


def route_file_in(folder: str | Path) -> Path | None:
    """The route file to open for a folder (a project's, <location>/): the app's saved copy
    (<name>.acrmg.kml) when there is one, else the route file. None when there is none, or several to choose from."""
    files = sorted(p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in ROUTE_SUFFIXES)
    saved = [p for p in files if p.stem.lower().endswith(WORK_SUFFIX)]
    pick = saved or files
    return pick[0] if len(pick) == 1 else None


def _zone_at(zones, lonlat) -> float | None:
    """The length of the (first) zone that holds lonlat, or None."""
    from matplotlib.path import Path as MplPath

    for length, ring in zones:
        if MplPath(np.array(ring)).contains_point(lonlat):
            return length
    return None


def _retrace(a: RouteAnalysis, coords, length_m: float):
    """A side road ([(lon, lat), ...] from its junction) to length_m: the OSM road it follows from its junction
    (same start node, same direction), traced that far; a road with no such OSM road is cut when longer, else kept
    (None)."""
    from .process.junctions import find_side_roads

    xy = np.column_stack(a.t.transform(*np.array(coords, dtype=float).T))
    d = xy[1] - xy[0]
    # the OSM side roads from the same junction the same way; of their branches, the one the road's end lies on
    best, best_d = None, 5.0
    for r in find_side_roads(a.features, np.array(a.plan.path, dtype=float), stub_m=max(length_m, 1.0)):
        c = np.array(r["coords"], dtype=float)
        e = c[1] - c[0]
        cos = float(d @ e) / max(float(np.linalg.norm(d) * np.linalg.norm(e)), 1e-9)
        if np.hypot(*(c[0] - xy[0])) > 3.0 or cos <= 0.9:
            continue
        far = (
            _to_polyline(xy[-1], c)
            if np.hypot(*np.diff(xy, axis=0).T).sum() <= np.hypot(*np.diff(c, axis=0).T).sum()
            else _to_polyline(c[-1], xy)
        )
        if far < best_d:
            best, best_d = c, far
    if best is not None:
        lon, lat = a.inv.transform(*best.T)
        return [(float(x), float(y)) for x, y in zip(lon, lat)]
    seg = np.hypot(*np.diff(xy, axis=0).T)
    if seg.sum() <= length_m:
        return None
    s = np.r_[0, np.cumsum(seg)]
    k = int(np.searchsorted(s, length_m))
    cut = xy[k - 1] + (xy[k] - xy[k - 1]) * ((length_m - s[k - 1]) / max(seg[k - 1], 1e-9))
    lon, lat = a.inv.transform(*np.vstack([xy[:k], cut]).T)
    return [(float(x), float(y)) for x, y in zip(lon, lat)]


def _regrow(a: RouteAnalysis, roads: list, i: int, length_m: float) -> tuple[list, int]:
    """roads with road i grown or cut to length_m (its own length) along OSM, with every branch it forks into on the
    way (OSM's side roads there, cut at the forks), in place of it, of the others from the same place going the same
    way and of their branches. Each new piece keeps the surface of the old piece in its place, else takes OSM's. A
    road with no OSM road under it is cut (never lengthened). Returns the roads and the index after the ones put in."""
    from .core.trace import split_surface
    from .process.junctions import find_side_roads

    def proj(road) -> np.ndarray:
        return np.column_stack(a.t.transform(*np.array(road[1], dtype=float).T))

    def length(xy: np.ndarray) -> float:
        return float(np.hypot(*np.diff(xy, axis=0).T).sum())

    def same_start(xy: np.ndarray, c: np.ndarray) -> bool:
        d, e = xy[1] - xy[0], c[1] - c[0]
        cos = float(d @ e) / max(float(np.linalg.norm(d) * np.linalg.norm(e)), 1e-9)
        return bool(np.hypot(*(c[0] - xy[0])) <= 3.0 and cos > 0.9)

    name, coords = roads[i]
    xy = proj(roads[i])
    # a branch starts at a fork: how far that is from the junction (its parents' lengths), the stub counts from there
    offset, start, guard = 0.0, xy[0], 0
    while guard < 20:
        parent = next((proj(r) for r in roads if np.hypot(*(proj(r)[-1] - start)) <= 1.0), None)
        if parent is None:
            break
        offset += length(parent)
        start, guard = parent[0], guard + 1
    rows = [
        r
        for r in find_side_roads(a.features, np.array(a.plan.path, dtype=float), stub_m=offset + length_m)
        if r["enabled"]
    ]
    found = [r for r in rows if same_start(xy, np.array(r["coords"], dtype=float))]
    found += _branches_of(
        [np.array(r["coords"], dtype=float) for r in found], rows, key=lambda r: np.array(r["coords"], dtype=float)
    )
    if not found:
        out = list(roads)
        out[i] = (name, _retrace(a, coords, length_m) or coords)
        return out, i + 1
    gone = [k for k, road in enumerate(roads) if k == i or same_start(xy, proj(road))]
    for road in _branches_of(
        [proj(roads[k]) for k in gone], [r for k, r in enumerate(roads) if k not in gone], key=proj
    ):
        gone.append(roads.index(road))
    old = [(proj(roads[k]), split_surface(roads[k][0])[1]) for k in gone]
    grown = []
    for r in found:
        c = np.array(r["coords"], dtype=float)
        kept = next((srf for oxy, srf in old if srf and same_start(oxy, c)), None)  # the surface set there before
        lon, lat = a.inv.transform(*c.T)
        grown.append((f"{r['name'] or r['highway']} {kept or r['acr_surface']}", list(zip(lon.tolist(), lat.tolist()))))
    keep = [(k, road) for k, road in enumerate(roads) if k not in gone]
    before = [road for k, road in keep if k < i]
    after = [road for k, road in keep if k > i]
    return before + grown + after, len(before) + len(grown)


def _branches_of(parents: list[np.ndarray], items: list, key) -> list:
    """The items (side roads, key: their points in the working CRS) that branch off the parents' far ends, and
    theirs, and so on."""
    ends = [p[-1] for p in parents]
    out, rest = [], list(items)
    grew = True
    while grew:
        grew = False
        for it in list(rest):
            xy = key(it)
            if any(np.hypot(*(xy[0] - e)) <= 1.0 for e in ends):
                out.append(it)
                rest.remove(it)
                ends.append(xy[-1])
                grew = True
    return out


def _same_branch(a: np.ndarray, b: np.ndarray, tol: float = 3.0) -> bool:
    """Two side roads (working CRS) from the same junction along the same road: same start, and the shorter one's
    end on the longer one."""
    if np.hypot(*(a[0] - b[0])) > tol:
        return False
    la, lb = np.hypot(*np.diff(a, axis=0).T).sum(), np.hypot(*np.diff(b, axis=0).T).sum()
    short, long_ = (a, b) if la <= lb else (b, a)
    return _to_polyline(short[-1], long_) <= tol and _to_polyline(short[len(short) // 2], long_) <= tol


def _to_polyline(p: np.ndarray, line: np.ndarray) -> float:
    """Distance from p to a polyline (working CRS, m)."""
    a, b = line[:-1], line[1:]
    ab = b - a
    t = np.clip(((p - a) * ab).sum(axis=1) / np.maximum((ab * ab).sum(axis=1), 1e-12), 0, 1)
    return float(np.hypot(*(a + ab * t[:, None] - p).T).min())


def _surface_json(sp: SurfacePlan) -> dict:
    return {
        "source": sp.source,
        "start": sp.start,
        "start_look": sp.start_look,
        "start_note": sp.start_note,
        "changes": [
            {
                "surface": c["surface"],
                "look": c.get("look"),
                "km": round(float(np.round(c["s"], 1)) / 1000, 3),
                "lon": round(c["lon"], 7),
                "lat": round(c["lat"], 7),
                "note": c["note"],
            }
            for c in sp.changes
        ],
    }


def _note_json(n: str) -> dict:
    """A message with the stretch of the route it is about, when known (km from the line start)."""
    span = getattr(n, "span", None)
    out = {"text": str(n)}
    if span:
        out["from_km"], out["to_km"] = round(span[0] / 1000, 3), round(span[1] / 1000, 3)
    return out
