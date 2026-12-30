"""What the GUI page calls (window.pywebview.api.<name> in web/*.js). Every call returns plain data; errors
come back as {"error": message} so the page can show them."""

from __future__ import annotations

import base64
import json
import os
import time
import traceback
from pathlib import Path

from .. import logo_style, weather
from ..core.stage import ADVANCED_RANGES, load_stage, stage_exists
from ..core.surfaces import ROAD_AUTO, ROAD_LOOKS, SURFACES, looks_for
from ..session import Session

PROJECT_FILES = ("ACR Map Generator projects (*.acrmg)",)
ROUTE_FILES = ("Route files (*.kml;*.kmz;*.gpx;*.geojson)",)  # imported as a new project
IMAGE_FILES = ("Images (*.png;*.jpg;*.jpeg;*.svg;*.bmp;*.gif;*.tif;*.tiff)",)  # the location's own logo
PICTURE_FILES = (
    "Images (*.png;*.jpg;*.jpeg;*.webp;*.svg;*.bmp;*.gif;*.tif;*.tiff)",
)  # a menu picture (Pillow reads them)
# national servers (imagery, land use) that failed a stage's Fetch: provider id -> (when asked, whether it answered);
# asked again after ANSWERS_S, and after a Fetch (Api._kept_answers)
_answers: dict[str, tuple[float, bool]] = {}
ANSWERS_S = 600.0
OPENS = {".acrmg", ".kml", ".kmz", ".gpx", ".geojson"}  # a project, or a route file (the app started with one)

# the map's surface colours, close to what the surface looks like (the lines get a casing that contrasts with
# them, so pale ones such as snow still read on a pale map)
GUI_COLORS = {
    "TarmacSmooth": "#45484d",  # dark grey
    "Concrete": "#b4b7bb",  # light grey
    "Cobblestones": "#7d7266",  # grey-brown stone
    "GravelFine": "#6b4423",  # dark brown
    "GravelHard": "#c2955a",  # light brown
    "Rock": "#8a8a8a",
    "Sand": "#e2c48a",
    "Grass": "#5f9e3a",
    "GrassGreece": "#8aa04a",
    "GrassWales": "#4f8f3a",
    "GrassFinland": "#5d8f4f",
    "SnowSweden": "#eef2f6",  # very light grey
    "DeepSnowSweden": "#d3dde7",
    "SnowBankSweden": "#c3d0dc",
    "DeepSnowLivigno": "#d3dde7",
    "IceLivigno": "#a9d9f2",  # pale blue
}
GUI_CATEGORY_COLORS = {"Tarmac": "#45484d", "Gravel": "#a0703a", "Snow": "#e6ecf2"}


def gui_color(name: str) -> str:
    if name in GUI_COLORS:
        return GUI_COLORS[name]
    s = SURFACES.get(name)
    return GUI_CATEGORY_COLORS.get(s.category, "#2e7dff") if s else "#2e7dff"


def _safe(fn):
    def call(self, *args):
        try:
            return fn(self, *args)
        except Exception as e:  # shown in the page; the traceback to the console and, short, to the app's Log
            traceback.print_exc()
            msg = e.args[0] if isinstance(e, KeyError) and e.args else str(e)
            self._errors.extend(error_lines(fn.__name__, e))
            return {"error": msg or type(e).__name__}

    call.__name__ = fn.__name__
    call.__doc__ = fn.__doc__
    return call


def error_lines(call: str, e: BaseException, frames: int = 4) -> list[str]:
    """An error of a call from the page, for the app's Log (what a bug report pastes): the call, the last frames as
    file name, line and function (no folders: the user's name stays out of a report), the error's type and message."""
    tb = traceback.extract_tb(e.__traceback__)[-frames:]
    where = [f"  at {Path(f.filename).name}:{f.lineno} {f.name}" for f in tb]
    return [f"error in {call}: {type(e).__name__}: {e}", *where]


def _app_info() -> dict:
    """Name, version, summary, author (no email), repository and licence, from the package's metadata."""
    from importlib import metadata

    try:
        md = metadata.metadata("acr-map-generator")
        version = metadata.version("acr-map-generator")
    except metadata.PackageNotFoundError:  # running from a source tree that is not installed
        return {"name": "ACR Map Generator", "version": "", "repository": REPOSITORY}
    urls = dict(u.split(", ", 1) for u in md.get_all("Project-URL") or [] if ", " in u)
    author = md.get("Author") or (md.get("Author-email") or "").split("<")[0].strip()
    return {
        "name": "ACR Map Generator",
        "version": version,
        "summary": md.get("Summary", ""),
        "author": author,
        "repository": urls.get("Repository", REPOSITORY),
        "license": md.get("License-Expression") or md.get("License", ""),
    }


REPOSITORY = "https://github.com/icq4ever/ACRMapGenerator"


def _open_path(path: Path, folder: bool = False) -> dict:
    """A file the app wrote opened with the system's app for it, or with folder its folder shown (the file selected
    on Windows)."""
    import subprocess
    import sys

    if sys.platform == "win32":
        if folder:
            # one command line, the path in quotes after the comma: explorer does not read "/select,<path>" quoted
            # as a whole (what a list argument with a space in it becomes), and opens Documents instead
            subprocess.Popen(f'explorer /select,"{path}"')
        else:
            os.startfile(path)  # noqa: S606 - a file the app wrote, opened by the user's choice
    else:
        subprocess.Popen(["xdg-open", str(path.parent if folder else path)])
    return {"path": str(path)}


LOCALES = Path(__file__).parent / "web" / "locales"  # the app's text, a folder per language (gui/web/i18n.js)
LANGUAGE_SETTING = "language"  # settings.json: the code of the app's language (English when not set)


def languages() -> list[str]:
    """The codes of the languages the app's text is in: a folder each in gui/web/locales, with its app.json."""
    return sorted(p.parent.name for p in LOCALES.glob("*/app.json"))


def _language() -> str:
    """The app's language as chosen in Settings; English when none is chosen or the app no longer has it."""
    from ..core import paths

    code = paths.load_settings().get(LANGUAGE_SETTING)
    return code if code in languages() else "en"


WELCOME_SETTING = "welcome_seen"  # settings.json: the app's version whose welcome card was shown (Api.welcome)
THEME_SETTING = "theme"  # settings.json: the app's colours, one of THEMES (the system's when not set)
THEMES = ("system", "light", "dark")


def _theme() -> str:
    """The app's colours as chosen in Settings; the system's when none is chosen."""
    from ..core import paths

    theme = paths.load_settings().get(THEME_SETTING)
    return theme if theme in THEMES else "system"


class Api:
    def __init__(self, initial_file: str | None = None):
        self._window = None  # set by app.py; underscore: not exposed to the page
        self._session: Session | None = None
        self._initial = initial_file
        self._job = None  # the running or last BuildJob
        self._may_close = False  # the page answered the close question: the window closes without asking again
        self._ask_natively = False  # the page did not answer it: the next close asks with the system's box
        self._install = None  # the running or last install.InstallJob (8 · Install)
        self._files = None  # the local file server (map overlays, 3D view, voices): _file_server()
        self._errors = []  # list[str]: errors since the Log last read them, a project open or not (error_lines)

    def _opts(self, opts: dict | None) -> dict:
        opts = opts or {}
        return {"gravel": opts.get("gravel") or "GravelHard"}

    @_safe
    def info(self) -> dict:
        return {
            "surfaces": [
                # looks: the looks a stretch of it can take (core/surfaces.py looks_for), [] for none
                {"name": s.name, "category": s.category, "color": gui_color(s.name), "looks": looks_for(s.name)}
                for s in SURFACES.values()
            ],
            # the looks: {look: {kind: (builder style, what it looks like)}}, and each kind's own (no look chosen)
            "road_looks": ROAD_LOOKS,
            "road_auto": ROAD_AUTO,
            "advanced_ranges": ADVANCED_RANGES,  # the Terrain step's sliders: {table: {key: [min, max, step]}}
            "gravels": [n for n in SURFACES if n.startswith("Gravel")],
            "initial_file": self._initial,
            "app": _app_info(),
            "theme": _theme(),  # light, dark or the system's (gui/web/theme.js)
            "language": _language(),  # the app's text in it (gui/web/i18n.js)
            "debug": os.environ.get("ACRMG_GUI_DEBUG") == "1",
        }

    def open_url(self, url: str) -> None:
        """A web link in the system browser (not in the app's window); http(s) only."""
        import webbrowser

        if str(url).startswith(("https://", "http://")):
            webbrowser.open(url)

    @_safe
    def choose_file(self) -> str | None:
        """A project file chosen to open, its path (the page then asks about the project open, and opens it with
        open_file); the dialog starts in the projects folder (Settings)."""
        import webview

        from ..core import stage as stage_mod

        start = stage_mod.PROJECTS_DIR if stage_mod.PROJECTS_DIR.is_dir() else Path.home()
        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, directory=str(start), file_types=PROJECT_FILES)
        return paths[0] if paths else None

    @_safe
    def choose_import(self) -> dict | None:
        """A route file chosen to import as a new project: its name, the project id and country it would get, and
        whether that project is there already (the page then asks for the name)."""
        import webview

        from ..core.stage import project_dirs
        from ..process.route_import import plan_file

        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=ROUTE_FILES)
        if not paths:
            return None
        plan = plan_file(paths[0])
        loc = plan.location
        return {
            "path": str(paths[0]),
            "file": Path(paths[0]).name,
            "name": loc.get("name") or Path(paths[0]).stem,
            "country": loc.get("country") or "",
            "stages": len(plan.stages),
            "exists": any(p.name == loc["id"] for p in project_dirs()),
        }

    @_safe
    def import_route(self, path: str, name: str, country: str) -> dict:
        """A route file imported as a new project named `name`: the project made, its stages written into it as
        their route files (<stage>/<stage>.route.geojson), then opened. The file itself is left as it is."""
        from ..core.stage import new_project

        folder = new_project(name, country)
        try:
            s = Session(path)
            s.edit_location(name=name.strip())  # the KML document's name is the location: the project's
            saved = s.save()
        except Exception:
            from ..core.migrate import _remove

            _remove(folder)  # no half-made project
            raise
        return self.open_file(str(saved))

    @_safe
    def open_file(self, path: str, ask_left: bool = True) -> dict:
        """Open a project (its folder or its .acrmg file), or a route file. A route file whose location is a project opens
        that project instead: the edits saved before are there (the file given is only read). A project outside the
        projects folder is remembered."""
        from ..core import paths
        from ..core import stage as stage_mod

        p = Path(path)
        if not p.is_dir() and (p.suffix.lower() not in OPENS or p.name.startswith(".")):
            return {
                "error": f"{p.name} is not a project (.acrmg) or a route file: Open takes a project, Import a route file"
            }
        if p.is_dir() or p.suffix.lower() == stage_mod.PROJECT_SUFFIX:
            folder = p if p.is_dir() else p.parent
            if not stage_mod.is_project(folder):
                return {"error": f"{folder} is not an ACR Map Generator project (no {folder.name}.acrmg in it)"}
            p = stage_mod.project_route_file(folder)
        if stage_mod.is_project(p.parent) and p.parent.parent.resolve() != stage_mod.PROJECTS_DIR.resolve():
            paths.remember_project(p.parent)
        path = str(p)
        s = Session(path)
        saved = s.save_path
        instead = None
        if saved.is_file() and saved.resolve() != Path(path).resolve():
            moved = s.caches_moved  # the first session moved them: the one kept says so (#266)
            s, instead = Session(saved), Path(path).name
            s.caches_moved = moved or s.caches_moved
        self._session = s
        info = self._file_info()
        if instead:
            info["opened_instead_of"] = instead
        # changes not saved left from a session that did not end as it should (a crash, the app stopped): closing
        # and leaving a project save or drop them, so the page asks whether to restore them (#542)
        # (ask_left=False: the project open reopened where it moved, its drafts this session's own)
        drafts = self._drafts() if ask_left else {}
        if drafts.get("pacenotes") or drafts.get("terrain") or drafts.get("menu"):
            info["left_unsaved"] = drafts
        return info

    @_safe
    def new_project(self, name: str, country: str) -> dict:
        """A new, empty project in the projects folder, opened: stages are then drawn with New stage."""
        from ..core.stage import new_project

        return self.open_file(str(new_project(name, country)))

    def welcome(self) -> dict | None:
        """The welcome card, once after the app is installed or updated: {version}; None once its version's card was
        shown (welcome_seen), or in a source tree that is not installed (no version)."""
        from ..core import paths

        version = paths.app_version()
        s = paths.load_settings()
        if not version or s.get(WELCOME_SETTING) == version:
            return None
        return {"version": version}

    @_safe
    def welcome_seen(self) -> dict:
        """The welcome card closed: not shown again until the next version (welcome)."""
        from ..core import paths

        s = paths.load_settings()
        s[WELCOME_SETTING] = paths.app_version()
        paths.save_settings(s)
        return {}

    def check_update(self) -> dict | None:
        """A newer release than the app, as the app starts (core/update.py): {current, latest, url, name}, or None."""
        from ..core import update

        return update.check()

    @_safe
    def set_check_updates(self, on: bool) -> dict:
        """Settings: ask GitHub for a newer release when the app starts, or not."""
        from ..core import update

        update.set_enabled(bool(on))
        return self.settings()

    @_safe
    def set_language(self, code: str) -> dict:
        """Settings: the language of the app's text (one the app has a folder for, gui/web/locales/<code>/), kept
        for the next start; the page changes to it at once itself (i18n.js setLanguage)."""
        from ..core import paths

        code = str(code)
        if code not in languages():
            raise ValueError(f"no such language: {code!r} (the app has {', '.join(languages())})")
        s = paths.load_settings()
        s[LANGUAGE_SETTING] = code
        paths.save_settings(s)
        return self.settings()

    @_safe
    def set_theme(self, theme: str) -> dict:
        """Settings: the app's colours (THEMES), kept for the next start; the page changes to them itself (theme.js)."""
        from ..core import paths

        if theme not in THEMES:
            raise ValueError(f"no such theme: {theme!r} ({', '.join(THEMES)})")
        s = paths.load_settings()
        s[THEME_SETTING] = theme
        paths.save_settings(s)
        return self.settings()

    def settings(self) -> dict:
        from ..core import paths, update
        from ..core import stage as stage_mod

        return {
            "check_updates": update.enabled(),
            "language": _language(),
            "theme": _theme(),
            "work_dir": str(stage_mod.PROJECTS_DIR.parent),
            "default_work_dir": str(paths.default_work_dir()),
            "projects_dir": str(stage_mod.PROJECTS_DIR),
            **self._install_settings(),
        }

    def _install_settings(self) -> dict:
        """The game's folder and the builder's work folder (8 · Install), as chosen and as found."""
        from .. import install
        from ..core import paths

        s = paths.load_settings()
        game = install.game_dir()
        work = install.work_dir()
        return {
            "acr_dir": str(game) if game else "",
            "acr_dir_chosen": bool(s.get("acr_dir")),
            "builder_work": str(work) if work else "",
            "builder_work_problem": install.work_problem(work, game) or "",
        }

    @_safe
    def choose_acr_dir(self) -> dict | None:
        """The Assetto Corsa Rally folder, chosen by the user (the folder with acr/ in it)."""
        import webview

        from .. import install

        game = install.game_dir()
        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=str(game or Path.home()))
        if not chosen:
            return None
        return self.set_acr_dir(chosen if isinstance(chosen, str) else chosen[0])

    @_safe
    def set_acr_dir(self, folder: str | None) -> dict:
        """The game's folder (None: found in the Steam libraries again)."""
        from ..codriver import BANK
        from ..core import paths

        s = paths.load_settings()
        if folder:
            if not (Path(folder) / BANK).exists():
                raise ValueError(f"{folder} is not an Assetto Corsa Rally folder (no {BANK.parts[0]}/Content in it)")
            s["acr_dir"] = str(Path(folder).resolve())
        else:
            s.pop("acr_dir", None)
        paths.save_settings(s)
        return self.settings()

    @_safe
    def choose_builder_work(self) -> dict | None:
        """The builder's work folder, chosen by the user: on the game's drive."""
        import webview

        from .. import install

        work, game = install.work_dir(), install.game_dir()
        start = work.parent if work else Path(Path(game).resolve().anchor) if game else Path.home()
        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=str(start))
        if not chosen:
            return None
        return self.set_builder_work(chosen if isinstance(chosen, str) else chosen[0])

    @_safe
    def set_builder_work(self, folder: str | None) -> dict:
        """The builder's work folder (None: none chosen). It must be on the game's drive (the builder hard-links the
        game's files) and outside the app's folder. What is in the old one (tools, mappings, builds) stays there."""
        from .. import install
        from ..core import paths

        if self._install and self._install.running:
            raise RuntimeError("an install is running: change the folder once it is done")
        s = paths.load_settings()
        if folder:
            work = Path(folder).resolve()
            problem = install.work_problem(work, install.game_dir())
            if problem:
                raise ValueError(problem)
            s["builder_work"] = str(work)
        else:
            s.pop("builder_work", None)
        paths.save_settings(s)
        return self.settings()

    @_safe
    def choose_work_dir(self) -> dict | None:
        """A new work folder chosen by the user: see set_work_dir."""
        import webview

        from ..core import stage as stage_mod

        start = stage_mod.PROJECTS_DIR.parent
        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=str(start))
        if not chosen:
            return None
        return self.set_work_dir(chosen if isinstance(chosen, str) else chosen[0])

    @_safe
    def set_work_dir(self, folder: str | None, mode: str | None = None) -> dict:
        """Change the work folder (None: the default), its projects going with it (core.relocate.change_work_dir):
        without a mode, when there are any, {"ask": ...} says what would go (the page asks). The project open went
        too: it is opened where it is now."""
        from ..core import relocate
        from ..core import stage as stage_mod

        open_project = stage_mod.project_dir(self._session.location["id"]) if self._session else None
        r = relocate.change_work_dir(folder, mode, busy=self._busy_with("change the work folder", capital=True))
        if "error" in r:
            return {"error": r["error"]}
        info = self.settings()
        if "ask" in r or not r:
            return {**info, **r}
        done = r.pop("done")
        info.update(r)
        for old, now in done:  # the project open went too: open it where it is now
            if open_project and old.resolve() == open_project.resolve():
                info["file"] = self.open_file(str(stage_mod.project_route_file(now)), False)
        return info

    def old_projects(self) -> dict | None:
        """Projects still where they went before 0.5.0 (the work folder itself), asked about once per work folder
        when the app opens: {"projects": names, "bytes", "folder": Projects/}. None when there are none, or the user
        said to leave them."""
        from ..core import paths, relocate
        from ..core import stage as stage_mod

        old = stage_mod.old_projects()
        if not old or paths.load_settings().get("old_projects_asked") == str(stage_mod.PROJECTS_DIR.parent):
            return None
        return {
            "projects": [p.name for p in old],
            "bytes": sum(relocate.size_of(p) for p in old),
            "folder": str(stage_mod.PROJECTS_DIR),
        }

    @_safe
    def move_old_projects(self, move: bool) -> dict:
        """The answer to old_projects. Move: into Projects/ (a name taken there: that one stays where it is).
        Leave: they stay and are still listed; not asked again."""
        from ..core import paths, relocate
        from ..core import stage as stage_mod

        done, notes = [], []
        if move:
            busy = self._busy_with("move the projects", capital=True)
            if busy:
                return {"error": busy}
            stage_mod.PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
            moved = relocate.transfer(stage_mod.old_projects(), stage_mod.PROJECTS_DIR, "move", log=print)
            done, notes = [p.name for _, p in moved.done], moved.skipped
            for was, now in moved.done:  # a file given on the command line, in a project that moved
                if self._initial and Path(self._initial).resolve().is_relative_to(was.resolve()):
                    self._initial = str(now / Path(self._initial).resolve().relative_to(was.resolve()))
        s = paths.load_settings()
        s["old_projects_asked"] = str(stage_mod.PROJECTS_DIR.parent)
        paths.save_settings(s)
        return {"moved": done, "notes": notes, "folder": str(stage_mod.PROJECTS_DIR), "initial_file": self._initial}

    def _unsaved_notes(self) -> list[str]:
        """The open project's stages with pacenote edits not saved yet (a draft)."""
        from ..core.stage import pacenotes_draft_path

        return [
            st.stage_id
            for st in self._session.stages
            if stage_exists(st.stage_id) and pacenotes_draft_path(st.stage_id).exists()
        ]

    def _unsaved_terrain(self) -> list[str]:
        """The open project's stages with Terrain edits not saved yet (a draft)."""
        from ..core.stage import terrain_draft_path

        return [
            st.stage_id
            for st in self._session.stages
            if stage_exists(st.stage_id) and terrain_draft_path(st.stage_id).exists()
        ]

    def _unsaved_menu(self) -> bool:
        """Whether the open project's 7 · Menu has changes not saved yet (its draft)."""
        from .. import menu_pictures
        from ..core import stage as stage_mod

        project = stage_mod.project_dir(self._session.location["id"])
        return stage_mod.is_project(project) and menu_pictures.has_draft(project)

    def _drafts(self) -> dict:
        """The open project's changes not saved that are kept in files until Save (#542): {"pacenotes", "terrain":
        the stage ids, "menu": 7 · Menu's}. Nothing when none is open."""
        if self._session is None:
            return {"pacenotes": [], "terrain": [], "menu": False}
        return {"pacenotes": self._unsaved_notes(), "terrain": self._unsaved_terrain(), "menu": self._unsaved_menu()}

    def close_app(self) -> None:
        """The page's answer to closing (app.confirm_close asks it): saved or dropped, the window closes now."""
        self._may_close = True
        if self._window is not None:
            self._window.destroy()

    @_safe
    def discard_unsaved(self) -> dict:
        """Drop the open project's changes not saved (#542): 1 · Route's (the project read again from its file),
        then each stage's pacenote and Terrain drafts and 7 · Menu's; the project shows again as last saved. Read
        again first: a rename not saved has the stages' ids, and the location's, changed already, their drafts still
        under the old ones."""
        from .. import menu_pictures
        from ..builds import discard_pacenote_draft
        from ..core import stage as stage_mod

        s = self._session
        if s is None:
            return {"file": None}
        if s.edited or s.location_edited or s.planned_moves():
            s = self._session = Session(s.trace_file, roads_file=s.roads_file)
        for st in s.stages:
            if stage_exists(st.stage_id):
                discard_pacenote_draft(st.stage_id)
                stage_mod.terrain_draft_path(st.stage_id).unlink(missing_ok=True)
        project = stage_mod.project_dir(s.location["id"])
        if stage_mod.is_project(project):
            menu_pictures.discard_draft(project)
        return {"file": self._file_info()}

    def _file_info(self) -> dict:
        from .. import menu_pictures
        from ..core import stage as stage_mod

        s = self._session
        project = stage_mod.project_dir(s.location["id"])
        # said once, in the answer that opens the project: the answers to edits and saves carry this info too (#266)
        notice = stage_mod.caches_moved_notice(s.caches_moved) if s.caches_moved else None
        s.caches_moved = []
        return {
            "warnings": stage_mod.project_warnings(project) if stage_mod.is_project(project) else [],
            "notice": notice,
            "project": str(project) if stage_mod.is_project(project) else None,
            "file": str(s.trace_file),
            "name": s.trace_file.name,
            "saved": s.trace_file.resolve() == s.save_path.resolve(),  # the project itself, not a route file
            "pacenotes_unsaved": self._unsaved_notes(),
            "terrain_unsaved": self._unsaved_terrain(),
            # 7 · Menu's picture changes not saved yet (menu_pictures.py, its draft in the project)
            "menu_unsaved": stage_mod.is_project(project) and menu_pictures.has_draft(project),
            "location": s.location,
            "location_edited": s.location_edited,
            "description": s.location_description,
            "author": s.author,
            "licence": stage_mod.read_project_licence(project) if stage_mod.is_project(project) else "",
            "licences": list(stage_mod.LICENCES),
            "weather": weather.info(self._weather_location()),
            "logo": logo_style.info(project if stage_mod.is_project(project) else None),
            "stages": [
                {
                    "label": st.label,
                    "stage_id": st.stage_id,
                    "marks": st.marks,
                    "exists": stage_exists(st.stage_id),
                }
                for st in s.stages
            ],
        }

    @_safe
    def outline(self, key: str) -> dict:
        return self._session.outline(key)

    @_safe
    def outlines(self) -> dict:
        """Every stage as drawn (line and placemarks): the file tree and the overview map, with no download."""
        return {"stages": [self._session.outline(st.label) for st in self._session.stages]}

    @_safe
    def set_marks(self, key: str, marks: list) -> dict:
        """The stage's placemarks as edited on the map: [{name, lon, lat}]."""
        self._session.set_marks(key, marks)
        return {"edited": self._session.edited}

    @_safe
    def set_line(self, key: str, coords: list) -> dict:
        """The stage's line as edited on the map: [[lon, lat], ...]."""
        self._session.set_line(key, coords)
        return {"edited": self._session.edited}

    @_safe
    def set_side_roads(self, key: str, roads: list) -> dict:
        """The stage's side roads as edited on the map: [{name, coords: [[lon, lat], ...]}], junction to tape."""
        self._session.set_side_roads(key, roads)
        return {"edited": self._session.edited}

    @_safe
    def restore_side_roads(self, key: str, roads: list, zones: list) -> dict:
        """The stage's side roads and zones put back as they were (undo)."""
        self._session.restore_side_roads(key, roads, zones)
        return {"edited": self._session.edited}

    @_safe
    def refill_side_roads(self, key: str) -> dict:
        """The stage's side roads replaced by OSM's (zones kept)."""
        n = self._session.refill_side_roads(key)
        return {"count": n, "edited": self._session.edited}

    @_safe
    def add_missing_side_roads(self, key: str) -> dict:
        """Add the side roads OSM has that the stage's list lacks; the others stay as they are."""
        n = self._session.add_missing_side_roads(key)
        return {"added": n, "edited": self._session.edited}

    @_safe
    def set_side_zones(self, key: str, zones: list) -> dict:
        """The stage's side-road zones: [{length_m, coords: [[lon, lat], ...]}]; its side roads follow."""
        self._session.set_side_zones(key, zones)
        return {"edited": self._session.edited}

    @_safe
    def set_side_road_length(self, key: str, index: int, length_m: float) -> dict:
        """One side road traced again to length_m (along OSM; a hand-drawn one is only cut)."""
        self._session.set_side_road_length(key, index, length_m)
        return {"edited": self._session.edited}

    @_safe
    def set_color(self, key: str, color: str) -> dict:
        """A stage's line colour ("#rrggbb"), written into the KML when saved."""
        self._session.set_color(key, color)
        return {"edited": self._session.edited}

    @_safe
    def set_place(self, key: str, place: str) -> dict:
        """A stage's place, its menu name (saved as its KML folder's description)."""
        self._session.set_place(key, place)
        return {"edited": self._session.edited}

    @_safe
    def looks(self) -> dict:
        """The Terrain step: per stage its road and roadside choices (Session.looks), and the road looks to choose from."""
        from ..core.stage import ROAD_AUTO, ROAD_LOOKS

        return {"stages": self._session.looks(), "road_looks": ROAD_LOOKS, "road_auto": ROAD_AUTO}

    @_safe
    def set_look(self, key: str, look: dict) -> dict:
        """Set a stage's road look per surface kind (road_look: {kind: look or "auto"}), roadside kinds (guardrails,
        parapets, ditches, walls, rockfaces), painted lines (road_lines) or advanced settings (advanced: {table: {key:
        value or None}}, None: its default): into its Terrain draft, the stage file on Save
        (the next build uses them), or with the file when the stage has none yet."""
        return {"stage": self._session.set_look(key, look)}

    @_safe
    def roadside_view(self, key: str) -> dict:
        """The Terrain step's map: the stage's built centre line and its placed guardrails, parapets, ditches, walls
        and rockfaces."""
        return self._session.roadside_view(key)

    @_safe
    def roadside_generate(self, key: str, kinds: list | None = None) -> dict:
        """Place the stage's roadside (guardrails, parapets, ditches, walls, rockfaces) by the rules: the run kinds
        given (Place by terrain), or the kinds turned on; into its Terrain draft (the stage file on Save)."""
        return self._session.roadside_generate(key, kinds)

    @_safe
    def set_roadside_runs(self, key: str, runs: list | None) -> dict:
        """The stage's roadside runs as moved, added or removed on the map, into its Terrain draft (the stage file on Save)."""
        return self._session.set_roadside_runs(key, runs)

    @_safe
    def rally_view(self, key: str, drive: str | None = None) -> dict:
        """The Props step's rally day: the stage's signs, tape, vehicles, chicanes and spectators (Session.rally_view);
        drive: a variant's own, with what every drive shares."""
        return self._session.rally_view(key, drive)

    @_safe
    def set_rally(self, key: str, change: dict, drive: str | None = None) -> dict:
        """The rally day as edited on the map (objects) or its settings, into the stage's Terrain draft; drive: a
        variant's own items."""
        return self._session.set_rally(key, change, drive)

    @_safe
    def place_rally(self, key: str, kinds: list, change: dict | None = None, drive: str | None = None) -> dict:
        """Some kinds of the rally day placed by the rules again, the others as they are on the map; drive: in a
        variant's own items, along it."""
        return self._session.place_rally(key, kinds, change, drive)

    @_safe
    def variants(self, key: str) -> dict:
        """The Route step's other ways to drive the stage: shorter, the other direction (Session.variants)."""
        return self._session.variants(key)

    @_safe
    def set_variants(self, key: str, variants: list) -> dict:
        """The stage's variants as edited in the app, into its draft (the stage file on Save)."""
        return self._session.set_variants(key, variants)

    @_safe
    def planting(self, key: str) -> dict:
        """The Props step's trees planted by hand (Session.planting)."""
        return self._session.planting(key)

    @_safe
    def set_planting(self, key: str, trees: list) -> dict:
        """The trees planted by hand as edited on the map, into the stage's Terrain draft."""
        return self._session.set_planting(key, trees)

    @_safe
    def replay_view(self, key: str, drive: str | None = None) -> dict:
        """The Cameras step's replay cameras (Session.replay_view), a variant's with drive; {"built": False} without a
        Stage IR."""
        if not stage_exists(self._session.stage(key).stage_id):
            return {"built": False}
        return self._session.replay_view(key, drive or None)

    @_safe
    def set_replay(self, key: str, hand: dict, drive: str | None = None) -> dict:
        """The cameras set by hand as edited on the map, into the stage's Terrain draft (Session.set_replay); a
        variant's own with drive."""
        return self._session.set_replay(key, hand, drive or None)

    @_safe
    def scenery(self, key: str) -> dict:
        """The Terrain step's trees and buildings from the LiDAR: the stage's [scenery] choices and whether its data
        can place them (Session.scenery)."""
        return self._session.scenery(key)

    @_safe
    def set_scenery(self, key: str, change: dict) -> dict:
        """Set some of the stage's [scenery] choices: into its Terrain draft (the stage file on Save), or with
        the file when the stage has none yet."""
        return self._session.set_scenery(key, change)

    @_safe
    def native_ground(self, key: str) -> dict:
        """The Terrain step's Ground look: the stage's [native_ground] (the game's own ground textures instead of the
        aerial imagery) and the choices (native_terrain_texturing.settings)."""
        from ..native_terrain_texturing import settings

        return settings(self._session.stage(key).stage_id)

    @_safe
    def set_native_ground(self, key: str, change: dict) -> dict:
        """Set some of the stage's [native_ground] keys (None: the default) into its Terrain draft (the stage file on
        Save); Install (8) uses them."""
        from ..native_terrain_texturing import set_settings

        return set_settings(self._session.stage(key).stage_id, change)

    @_safe
    def delete_scenery_data(self, key: str) -> dict:
        """Delete the point cloud downloaded for the stage (Session.delete_scenery_data); its scenery() after. Not
        while a build, a fetch or an install runs: the project's stages share it, and one may be reading it."""
        if (self._job and self._job.running) or (self._install and self._install.running):
            return {"error": "A build or an install is running: delete the point cloud once it is done"}
        return self._session.delete_scenery_data(key)

    @_safe
    def scenery_view(self, key: str) -> dict:
        """The trees and buildings the last build placed, for the Terrain step's map (process.scenery.scenery_view):
        {trees: [[lon, lat, height_m, kind]], buildings: [[[lon, lat], ...]], stats}; none before a build."""
        return self._session.scenery_view(key)

    @_safe
    def rename(self, key: str, name: str) -> dict:
        """A stage's new name (saved into the KML), e.g. "SS3 Maurines"."""
        self._session.rename(key, name)
        return {"edited": self._session.edited}

    # --- drawing a new stage ---

    @_safe
    def draw_snap(self, lonlat: list) -> dict:
        """The first point of a new line, on the nearest road when there is one."""
        return self._session.drawer().snap(lonlat)

    @_safe
    def draw_leg(self, a: list, b: list, follow_roads: bool = True) -> dict:
        """The way from a to b ([lon, lat]) along the roads, or straight."""
        return self._session.drawer().leg(a, b, follow_roads)

    @_safe
    def draw_roads(self, key: str) -> dict:
        """The roads around a stage's line, asked for as its points are about to be dragged (draw_through)."""
        self._session.drawer().roads_around(self._session.outline(key)["trace"])
        return {}

    @_safe
    def draw_through(
        self, points: list, moved: int | None = None, follow_roads: bool = True, ways: list | None = None
    ) -> dict:
        """The legs through a point of a line that was moved, put in or taken out and those beside it, which stay; `ways`:
        those legs as they were (their detours stay)."""
        return self._session.drawer().through(points, moved, follow_roads, ways)

    @_safe
    def add_stage(self, name: str, coords: list, place: str = "") -> dict:
        label = self._session.add_stage(name, coords, place)
        return {"label": label, "file": self._file_info()}

    @_safe
    def remove_stage(self, key: str) -> dict:
        self._session.remove_stage(key)
        return {"file": self._file_info()}

    @_safe
    def delete_stage(self, key: str) -> dict:
        """Delete a stage: a new one at once, one in the project on Save (keep_stage takes it back until then)."""
        self._session.delete_stage(key)
        return {"file": self._file_info()}

    @_safe
    def keep_stage(self, key: str) -> dict:
        self._session.keep_stage(key)
        return {"file": self._file_info()}

    @_safe
    def edit_location(self, name: str | None = None, description: str | None = None) -> dict:
        """The location's name and description (saved as the KML document's); the stage ids follow the name."""
        self._session.edit_location(name, description)
        return {"file": self._file_info()}

    @_safe
    def edit_author(self, name: str = "", email: str = "", url: str = "") -> dict:
        """The route file's author (email and url optional), saved into the KML and the stage files."""
        self._session.edit_author(name, email, url)
        return {"file": self._file_info()}

    def _weather_location(self) -> dict:
        """The open project's location with its [location] weather (weather.py), as its project file has it."""
        from ..core import stage as stage_mod

        loc = self._session.location
        project = stage_mod.project_dir(loc["id"])
        return {
            **loc,
            "weather": weather.read(project),
            **logo_style.location_keys(project),  # the logo's and the rally plates' keys, as written
            "edge_posts": stage_mod.read_edge_posts(project),
        }

    @_safe
    def set_weather(self, choice: str) -> dict:
        """The game region the project's stages draw their weather from ("auto": by the place's climate), written
        into its project file at once, as Install's road look is into the stage files; installed stages are out of
        date until installed again."""
        from ..core import stage as stage_mod

        if self._session is None:
            raise RuntimeError("open a project first")
        if self._install and self._install.running:
            raise RuntimeError("an install is running: change it once it is done")
        project = stage_mod.project_dir(self._session.location["id"])
        if not stage_mod.is_project(project):
            raise RuntimeError("save the project first (Ctrl+S): the weather is kept in its project file")
        weather.write(project, choice)
        return {"file": self._file_info()}

    @_safe
    def set_logo_style(self, choice: str) -> dict:
        """The style of the location's generated menu logo (logo_style.py), into 7 · Menu's draft: kept in the project
        file by the project's Save; installed stages are then out of date until installed again."""
        from ..core import stage as stage_mod

        if self._session is None:
            raise RuntimeError("open a project first")
        if self._install and self._install.running:
            raise RuntimeError("an install is running: change it once it is done")
        project = stage_mod.project_dir(self._session.location["id"])
        if not stage_mod.is_project(project):
            raise RuntimeError("save the project first (Ctrl+S): the logo's style is kept in its project file")
        logo_style.write(project, choice)
        if logo_style.own_logo(project, draft=True) is not None:
            logo_style.write_own_used(project, False)  # a style picked over the own image, which is kept
        return {"file": self._file_info()}

    @_safe
    def use_own_logo(self) -> dict:
        """The own logo.png used again, over the style picked."""
        logo_style.write_own_used(self._logo_project(), True)
        return {"file": self._file_info()}

    @_safe
    def set_frame_style(self, choice: str) -> dict:
        """The frame the own logo is put in (logo_style.write_frame_style), apart from the style tiles."""
        logo_style.write_frame_style(self._logo_project(), choice)
        return {"file": self._file_info()}

    @_safe
    def set_logo_frame(
        self,
        frame: bool,
        tag: bool,
        zoom: float = 1.0,
        x: float = 0.0,
        y: float = 0.0,
        background: str | None = None,
        rotate: float = 0.0,
        text: bool = False,
        text_colour: str = "white",
        text_y: float = 0.0,
    ) -> dict:
        """How the location's own logo is shown (logo_style.write_frame): put in the plate or fitted as it is, with or
        without the plate's ACRMG band, zoomed and moved in it, over a colour (None: the style's plate colour);
        installed stages are out of date until installed again."""
        logo_style.write_frame(
            self._logo_project(),
            bool(frame),
            bool(tag),
            float(zoom),
            float(x),
            float(y),
            background or None,
            float(rotate),
            bool(text),
            text_colour,
            float(text_y),
        )
        return {"file": self._file_info()}

    def _logo_project(self) -> Path:
        from ..core import stage as stage_mod

        if self._session is None:
            raise RuntimeError("open a project first")
        if self._install and self._install.running:
            raise RuntimeError("an install is running: change it once it is done")
        project = stage_mod.project_dir(self._session.location["id"])
        if not stage_mod.is_project(project):
            raise RuntimeError("save the project first (Ctrl+S): the logo is kept in its folder")
        return project

    @_safe
    def choose_own_logo(self) -> dict | None:
        """An image chosen as the location's own logo, into 7 · Menu's draft (saved: <project>/logo.png): the game
        shows it instead of the styles (Install again). None when the dialog is closed."""
        import webview

        project = self._logo_project()
        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=IMAGE_FILES)
        if not paths:
            return None
        src = Path(paths[0])
        if src.suffix.lower() == ".svg":  # the builder reads no SVG: the app draws it, then save_own_logo_png
            return {"svg": "data:image/svg+xml;base64," + base64.b64encode(src.read_bytes()).decode("ascii")}
        logo_style.save_own(project, src)
        logo_style.write_own_used(project, True)  # a new image is used
        return {"file": self._file_info()}

    @_safe
    def save_own_logo_png(self, data_url: str) -> dict:
        """A PNG the app drew of a chosen SVG (a data URL), into the draft as the project's logo.png."""
        logo_style.save_own_png(self._logo_project(), data_url)
        logo_style.write_own_used(self._logo_project(), True)
        return {"file": self._file_info()}

    @_safe
    def remove_own_logo(self) -> dict:
        """Take the project's own logo.png away: the chosen style is used again (Install again)."""
        logo_style.remove_own(self._logo_project())
        return {"file": self._file_info()}

    @_safe
    def save_logo_template(self, name: str, preview: str | None = None) -> dict:
        """The location's own logo and how it is shown kept as one of "my templates", for other locations
        (logo_style.save_template); every template."""
        from ..core import stage as stage_mod

        if self._session is None:
            raise RuntimeError("open a project first")
        project = stage_mod.project_dir(self._session.location["id"])
        tid = logo_style.save_template(project, name, preview)
        return {"id": tid, "templates": logo_style.list_templates()}

    @_safe
    def logo_templates(self) -> list[dict]:
        """The logo templates kept (logo_style.list_templates)."""
        return logo_style.list_templates()

    @_safe
    def apply_logo_template(self, tid: str) -> dict:
        """A logo template used for this location: its image becomes the project's logo.png, its style and options the
        project file's (Install again)."""
        logo_style.apply_template(self._logo_project(), tid)
        return {"file": self._file_info()}

    @_safe
    def delete_logo_template(self, tid: str) -> list[dict]:
        """A logo template taken away; every template left."""
        logo_style.delete_template(tid)
        return logo_style.list_templates()

    @_safe
    def own_logo_preview(self) -> dict:
        """The location's own logo as the builder makes the menu's logo of it, with the project's style and frame options
        (logo_style.own_preview)."""
        from ..core import stage as stage_mod
        from ..install import folders

        if self._session is None:
            raise RuntimeError("open a project first")
        project = stage_mod.project_dir(self._session.location["id"])
        own = logo_style.own_logo(project, draft=True)
        if own is None:
            return {"path": None, "preview": None}
        choice = logo_style.info(project)["frame_style"]  # the frame it is put in
        opts = logo_style.read_frame(project)
        from ..install import stage_spec

        name = stage_spec.menu_name(self._session.location)
        preview = logo_style.own_preview(folders.BUILDER, own, choice, **opts, name=name)
        return {"path": str(own), "key": logo_style.own_key(own, choice, opts), "preview": preview}

    @_safe
    def own_logo_layers(self) -> dict:
        """The own logo's image and the style's frame, band and mask, for moving and zooming it in the plate
        (logo_style.frame_layers)."""
        from ..core import stage as stage_mod
        from ..install import folders

        if self._session is None:
            raise RuntimeError("open a project first")
        project = stage_mod.project_dir(self._session.location["id"])
        own = logo_style.own_logo(project, draft=True)
        if own is None:
            return {"image": None}
        choice = logo_style.info(project)["frame_style"]
        from ..install import stage_spec

        layers = logo_style.frame_layers(folders.BUILDER, own, choice)
        name = stage_spec.menu_name(self._session.location).upper()
        colours = json.loads((folders.BUILDER / "assets" / "rally-plate" / "styles.json").read_text(encoding="utf-8"))
        return {"key": f"{own.stat().st_mtime}|{choice}|{name}", "name": name, "colours": colours, **layers}

    @_safe
    def set_plate_border(self, border: bool) -> dict:
        """The door's rally plate banner with or without its border (logo_style.write_plate_border); installed stages
        are out of date until installed again."""
        logo_style.write_plate_border(self._logo_project(), bool(border))
        return {"file": self._file_info()}

    @_safe
    def plate_previews(self) -> dict:
        """The car's rally plate banners with the location's menu name, its style, border and own images, drawn by the
        builder (logo_style.plate_previews): {key, round, wide}; key: the name and logo_style.plates_key. Kept until one
        of them changes."""
        from ..core import stage as stage_mod
        from ..install import folders, stage_spec

        if self._session is None:
            raise RuntimeError("open a project first")
        project = stage_mod.project_dir(self._session.location["id"])
        project = project if stage_mod.is_project(project) else None
        loc = logo_style.location_keys(project, draft=True) if project is not None else {}
        name = stage_spec.menu_name(self._session.location).upper()
        key = f"{name}|{logo_style.plates_key(project)}"
        cached = getattr(self, "_plate_previews", None)
        if not cached or cached[0] != key:
            style, border = logo_style.install_style(loc), logo_style.plate_border(loc)
            self._plate_previews = (key, logo_style.plate_previews(folders.BUILDER, name, style, border, project))
        return {"key": key, **self._plate_previews[1]}

    @_safe
    def choose_part_image(self, part: str) -> dict | None:
        """An image chosen as the door's wide banner on the car ("plate", logo_style.PARTS), into the
        draft as <project>/<part>.png (logo_style.save_part). An SVG comes back as a data URL to draw (save_part_png)."""
        import webview

        project = self._logo_project()
        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=IMAGE_FILES)
        if not paths:
            return None
        src = Path(paths[0])
        if src.suffix.lower() == ".svg":
            return {"svg": "data:image/svg+xml;base64," + base64.b64encode(src.read_bytes()).decode("ascii")}
        logo_style.save_part(project, part, src=src)
        return {"file": self._file_info()}

    @_safe
    def save_part_png(self, part: str, data_url: str) -> dict:
        """A PNG the app drew of a chosen SVG, into the draft as the project's <part>.png."""
        logo_style.save_part(self._logo_project(), part, data_url=data_url)
        return {"file": self._file_info()}

    @_safe
    def remove_part_image(self, part: str) -> dict:
        """Take a plate's own image away: the style's banner is used again (Install again)."""
        logo_style.remove_part(self._logo_project(), part)
        return {"file": self._file_info()}

    @_safe
    def set_part(  # noqa: PLR0913 - every way the image is shown
        self,
        part: str,
        frame: bool = True,
        tag: bool = True,
        zoom: float = 1.0,
        x: float = 0.0,
        y: float = 0.0,
        background: str | None = None,
        rotate: float = 0.0,
        text: bool = False,
        text_colour: str = "white",
        text_y: float = 0.0,
        style: str | None = None,
    ) -> dict:
        """How a plate's own image is shown (logo_style.write_part), as set_logo_frame, and the style of its frame."""
        logo_style.write_part(
            self._logo_project(), part, style or None, frame=bool(frame), tag=bool(tag), zoom=float(zoom), x=float(x),
            y=float(y), background=background or None, rotate=float(rotate), text=bool(text), text_colour=text_colour,
            text_y=float(text_y),
        )  # fmt: skip
        return {"file": self._file_info()}

    @_safe
    def part_layers(self, part: str) -> dict:
        """What a plate's own image is moved and zoomed in (logo_style.part_layers), with the location's menu name; as
        7 · Menu shows it, its draft over what is saved."""
        from ..core import stage as stage_mod
        from ..install import folders, stage_spec

        if self._session is None:
            raise RuntimeError("open a project first")
        project = stage_mod.project_dir(self._session.location["id"])
        f = logo_style.part_file(project, part, draft=True) if stage_mod.is_project(project) else None
        if f is None:
            return {"image": None}
        style = logo_style.part_options(logo_style.location_keys(project, draft=True), part)["style"]
        name = stage_spec.menu_name(self._session.location).upper()
        colours = json.loads((folders.BUILDER / "assets" / "rally-plate" / "styles.json").read_text(encoding="utf-8"))
        layers = logo_style.part_layers(folders.BUILDER, part, f, style)
        return {"key": f"{f.stat().st_mtime}|{style}|{name}", "name": name, "colours": colours, **layers}

    @_safe
    def logo_previews(self) -> dict:
        """Each logo style with the location's menu name, drawn by the builder as Install would (logo_style.previews):
        {name, previews: style -> PNG data URL}. Kept for the name until it changes."""
        from ..install import folders, stage_spec

        if self._session is None:
            raise RuntimeError("open a project first")
        name = stage_spec.menu_name(self._session.location).upper()
        cached = getattr(self, "_logo_previews", None)
        if not cached or cached[0] != name:
            self._logo_previews = (name, logo_style.previews(folders.BUILDER, name))
        return {"name": name, "previews": self._logo_previews[1]}

    @_safe
    def set_licence(self, licence: str) -> dict:
        """The licence of the project's stage design ("" for none; core.stage.LICENCES), written into its project file
        at once, as the weather: each stage's CREDITS.md names it (written by Build and Install)."""
        from ..core import stage as stage_mod

        if self._session is None:
            raise RuntimeError("open a project first")
        project = stage_mod.project_dir(self._session.location["id"])
        if not stage_mod.is_project(project):
            raise RuntimeError("save the project first (Ctrl+S): the licence is kept in its project file")
        stage_mod.set_project_licence(project, licence)
        return {"file": self._file_info()}

    @_safe
    def set_edge_posts(self, on: bool) -> dict:
        """The builder's white posts along both road edges (a check of the road's width) on or off for the project's
        stages, kept in its project file's [install] at once; installed stages are out of date until installed again.
        The install states again."""
        from ..core import stage as stage_mod

        if self._session is None:
            raise RuntimeError("open a project first")
        if self._install and self._install.running:
            raise RuntimeError("an install is running: change it once it is done")
        project = stage_mod.project_dir(self._session.location["id"])
        if not stage_mod.is_project(project):
            raise RuntimeError("save the project first (Ctrl+S): the edge posts are kept in its project file")
        stage_mod.set_edge_posts(project, bool(on))
        return self.install_states()

    @_safe
    def revert(self, key: str) -> dict:
        self._session.revert(key)
        return {"edited": self._session.edited}

    @_safe
    def save(self, overwrite: bool = False, move: bool = False) -> dict:
        """Everything not saved yet into the project (Session.save_all: the edits, the pacenote and the Terrain
        drafts). A renamed location or stage moves first: without `move`, that is reported (confirm_move) and nothing
        changes; not while a build runs. overwrite: replace a file saved there from before; without it, such a file is
        reported (confirm_overwrite)."""
        s = self._session
        if s.planned_moves() and self._job and self._job.running:
            return {"error": "A build is running: save when it is done (a rename moves files and data)."}
        out = s.save_all(overwrite, move)
        if "confirm_move" in out or "confirm_overwrite" in out:
            return out
        return {**out, "file": self._file_info()}

    @_safe
    def export_kml(self) -> dict | None:
        """The location's stages, all of them, as one KMZ (or KML) where the user chooses, to share: their lines, start,
        splits, finish and stop as they are now. The project stays as it is."""
        import webview

        s = self._session
        if not s.stages:
            return {"error": "No stage yet: draw one first."}
        chosen = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(Path.home()),
            save_filename=f"{s.location['id']}.kmz",  # with the markers' pictures in it
            file_types=("KMZ (*.kmz)", "KML (*.kml)"),
        )
        if not chosen:
            return None
        path = chosen if isinstance(chosen, str) else chosen[0]
        if not path.lower().endswith((".kmz", ".kml")):
            path += ".kmz"
        out = s.export_kml(path)
        return {"path": str(out), "stages": len(s.stages)}

    @_safe
    def pack_project(self) -> dict | None:
        """The project as saved, as one zip where the user chooses: its files without the downloads and the builds
        (core/pack.py), to send to someone (a bug report, a stage to build elsewhere), who made it with it."""
        import webview

        from ..core import stage as stage_mod

        s = self._session
        if not stage_mod.is_project(s.save_path.parent):
            return {"error": "Not a project yet: Save first (New project makes one)."}
        chosen = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(Path.home()),
            save_filename=f"{s.location['id']}.zip",
            file_types=("ZIP (*.zip)",),
        )
        if not chosen:
            return None
        path = chosen if isinstance(chosen, str) else chosen[0]
        if not path.lower().endswith(".zip"):
            path += ".zip"
        return s.pack(path)

    @_safe
    def preview(self, key: str, opts: dict | None = None) -> dict:
        return self._session.preview(key, **self._opts(opts))

    @_safe
    def stage_text(self, key: str, opts: dict | None = None) -> dict:
        return {"text": self._session.stage_text(key, **self._opts(opts))}

    # --- Build ---

    def _stage_by_id(self, stage_id: str):
        for st in self._session.stages:
            if st.stage_id == stage_id:
                return st
        raise KeyError(f"no stage {stage_id!r} in the open file")

    @_safe
    def build_states(self, opts: dict | None = None) -> dict:
        """Per stage of the open file: its stage file and how far it is built (Session.build_states), and the job."""
        return {
            "stages": self._session.build_states(**self._opts(opts)),
            "job": self._job.snapshot() if self._job else None,
        }

    @_safe
    def build(self, keys: list, opts: dict | None = None, force: bool = False, targets: list | None = None) -> dict:
        """Write each stage's file from the route, then build it (in the background; see build_status): every step, or
        what `targets` need (Pacenotes' 3D: ["replay_cameras"])."""
        return self._start_build(keys, opts, force=bool(force), targets=list(targets) if targets else None)

    @_safe
    def fetch(self, keys: list, opts: dict | None = None, coarse: bool = False) -> dict:
        """Fetch the stage's data. coarse: explicitly accept Spain's 5 m terrain where a 50 cm sheet is missing."""
        from .. import pipeline

        return self._start_build(keys, opts, targets=list(pipeline.FETCH_STEPS), coarse=bool(coarse))

    def _start_build(
        self, keys: list, opts: dict | None, *, force: bool = False, targets: list | None = None, coarse: bool = False
    ) -> dict:
        """A BuildJob for these stages, each stage's file written from the route first."""
        from ..builds import BuildJob
        from ..core.stage import accept_coarse, stage_file_for

        busy = self._busy_with("build")
        if busy:
            raise RuntimeError(busy)
        s = self._session
        by_id = {s.stage(k).stage_id: s.stage(k).label for k in keys}
        o = self._opts(opts)

        def prepare(stage_id: str) -> None:
            res = s.write(by_id[stage_id], **o)
            if coarse:
                f = stage_file_for(stage_id)
                f.write_text(accept_coarse(f.read_text(encoding="utf-8")), encoding="utf-8", newline="\\n")
            s.log.append(f"{stage_id}: stage file {'created' if res.created else 'updated'}")

        self._job = BuildJob(list(by_id), force=force, prepare=prepare, log=s.log.append, targets=targets).start()
        return self._job.snapshot()

    @_safe
    def fetch_states(self) -> dict:
        """Per stage of the open file, what its data covers for its line as it is now (saved or not): none, update or
        current, and the stretches of the line not covered (builds.fetch_view)."""
        from ..builds import fetch_view

        out = {}
        answers = self._kept_answers()
        for st in self._session.stages:
            line = [tuple(c) for c in self._session.outline(st.label)["trace"]]
            try:
                out[st.label] = fetch_view(st.stage_id, line, answers)
            except Exception as e:  # noqa: BLE001 - a stage file that does not load: fetching writes it again
                out[st.label] = {"state": "update", "missing": [], "todo": [], "error": str(e)}
                continue
            if out[st.label]["state"] == "current" and self._session.route_changed(st.label):
                # placemarks moved (a start, a surface) with the line still inside the data: the stage file is
                # written again by Fetch only, and the calls and the build read it
                out[st.label] = {**out[st.label], "state": "update", "todo": ["route"], "route_changed": True}
        return {"stages": out, "job": self._job.snapshot() if self._job else None}

    def _cnig_needs(self, key: str) -> dict | None:
        """The files a Spanish stage needs from CNIG, for its current road and scenery reach."""
        from ..core.stage import SceneryConfig
        from ..process import corridor, pointcloud
        from ..sources import cnig

        stage = self._session.stage(key)
        cfg = load_stage(stage.stage_id).config.scenery if stage_exists(stage.stage_id) else SceneryConfig()
        line = [tuple(c[:2]) for c in self._session.outline(key)["trace"]]
        return cnig.needs(line, corridor.BUFFER, pointcloud.scenery_band(cfg), self._cnig_folder(cnig.TERRAIN))

    def _cnig_folder(self, series: str) -> Path:
        from ..core.stage import project_dir
        from ..sources import cnig

        return cnig.folder(project_dir(self._session.location["id"]), series)

    @_safe
    def site_files(self, key: str) -> dict:
        """The manual CNIG downloads needed by a stage, or an empty object outside the Spain coverage."""
        from ..sources import cnig

        need = self._cnig_needs(key)
        if need is None:
            return {}
        stage = self._session.stage(key)
        terrain = load_stage(stage.stage_id).config.terrain if stage_exists(stage.stage_id) else None
        lacks = need["terrain"]["share"] < 1 and not (terrain and terrain.sources.get("terrain"))
        return {
            "must": lacks and not (terrain and terrain.coarse),
            "coarse": lacks and bool(terrain and terrain.coarse),
            **{
                kind: {
                    "folder": str(self._cnig_folder(series)),
                    "share": item["share"],
                    "files": item["files"],
                    "links": cnig.links(series, item["places"]),
                    "missing": item.get("missing", []),
                }
                for kind, series in (("terrain", cnig.TERRAIN), ("points", cnig.POINTS))
                for item in [need[kind]]
            },
        }

    @_safe
    def open_site_files(self, kind: str) -> dict:
        """Create and show the project folder where the user's CNIG files belong."""
        from ..core.stage import is_project, project_dir
        from ..sources import cnig

        if kind not in ("terrain", "points"):
            raise ValueError(f"unknown CNIG file kind: {kind}")
        project = project_dir(self._session.location["id"])
        if not is_project(project):
            raise RuntimeError("save the project first (Ctrl+S): CNIG files are kept in its project folder")
        folder = self._cnig_folder({"terrain": cnig.TERRAIN, "points": cnig.POINTS}[kind])
        folder.mkdir(parents=True, exist_ok=True)
        return _open_path(folder, folder=True)

    @_safe
    def search_place(self, text: str) -> dict:
        """Places for the map's search box: a position typed in, else names from OSM's Nominatim (gui/places.py)."""
        import requests

        from . import places

        try:
            return {"places": places.search(text)}
        except requests.RequestException as e:
            return {"error": f"The place search (OpenStreetMap Nominatim) did not answer: {type(e).__name__}"}

    @_safe
    def stage_names(self, key: str) -> dict:
        """Names for a stage's place from its line: the villages at its start and finish (gui/places.py)."""
        import requests

        from . import places

        try:
            return {"names": places.stage_names(self._session.outline(key)["trace"])}
        except requests.RequestException as e:
            return {"error": f"The place names (OpenStreetMap Nominatim) did not answer: {type(e).__name__}"}

    def warm_satellite(self) -> int:
        """Make the map's satellite tiles around the project's stages in the background (gui/satellite.py, warm):
        where the user works, the map then shows them at once. Returns the number of stages warmed (0: nothing new)."""
        from . import satellite

        boxes = []
        for st in self._session.stages if self._session else []:
            line = self._session.outline(st.label)["trace"]
            if line:
                lons, lats = [p[0] for p in line], [p[1] for p in line]
                boxes.append((min(lons), min(lats), max(lons), max(lats)))
        th = satellite.warm(boxes)
        return 0 if th is None else len(boxes)

    @_safe
    def imagery_check(self, keys: list) -> dict:
        """For the stages whose imagery came from Sentinel-2 because their national server failed: whether that server
        answers now (one tile, in the background; each server asked at most every ANSWERS_S seconds). Per stage label:
        {"failed": provider id, "title", "answers": bool}; then fetch_states counts the imagery to fetch again."""
        from ..process.imagery import answers, fallback

        return self._servers_answer(keys, fallback, answers)

    @_safe
    def landuse_check(self, keys: list) -> dict:
        """The same for the stages whose land use server failed at the last Fetch (process/landuse.py)."""
        from ..process.landuse import answers, failed

        def asked(area):  # not one that answers and fails all the same: its answer would say nothing
            down = failed(area)
            return None if down and down.get("again") else down

        return self._servers_answer(keys, asked, answers)

    def _kept_answers(self) -> dict[str, bool]:
        """What the servers answered (_answers), as far as it still tells: at most ANSWERS_S ago, and since the last
        Fetch ended (one that failed a moment after it answered is asked anew)."""
        j = self._job
        fetched = j.finished if j and j.snapshot().get("fetch") else None
        since = max(time.time() - ANSWERS_S, fetched or 0.0)
        return {k: ok for k, (at, ok) in list(_answers.items()) if at >= since}

    def _servers_answer(self, keys: list, failed, answers) -> dict:
        """Per stage label whose area `failed` names a provider for: {"failed": its id, "answers": bool}."""
        out = {}
        for k in keys:
            st = self._session.stage(k)
            if not stage_exists(st.stage_id):
                continue
            area = load_stage(st.stage_id).area
            fb = failed(area)
            if fb is None:
                continue
            pid = fb["failed"]
            ok = self._kept_answers().get(pid)
            if ok is None:
                at = time.time()
                ok = answers(pid, area)
                _answers[pid] = (at, ok)
            out[k] = {"failed": pid, "answers": ok}
        return out

    def build_status(self) -> dict | None:
        """The build's progress: stage, step, download progress [n, total], per-step results."""
        return self._job.snapshot() if self._job else None

    def build_cancel(self) -> None:
        """Stop the build before its next step."""
        if self._job:
            self._job.cancel()

    # --- Install (8): the ACR mod, built by the builder and installed in the game (install/) ---

    def _busy_with(self, doing: str, capital: bool = False) -> str | None:
        """What is running that `doing` must wait for (a build or a fetch, an install), None when nothing is."""
        if self._job and self._job.running:
            what = "a build or a fetch is running"
        elif self._install and self._install.running:
            what = "an install is running"
        else:
            return None
        return f"{what[0].upper() + what[1:] if capital else what}: {doing} once it is done"

    def _busy(self) -> None:
        busy = self._busy_with("install")
        if busy:
            raise RuntimeError(busy)

    @_safe
    def install_states(self) -> dict:
        """What the builder needs (each ok or not), the stages installed whose Stage IR is gone (install.lost_stages)
        and per stage of the open file whether it is installed in the game (install.stage_states)."""
        from .. import install

        out: dict = {
            "requirements": install.requirements(),
            "job": self._install.snapshot() if self._install else None,
            "lost": install.lost_stages(),
        }
        if self._session:
            loc = self._weather_location()
            ids = [st.stage_id for st in self._session.stages]
            read = {sid: install.read_stage(sid) for sid in ids}  # each stage once, for all that is asked of it
            options = install.spec_options(loc, ids, read)
            out["stages"] = install.stage_states(
                [(st.label, st.stage_id) for st in self._session.stages], loc["id"], options, read
            )
            out["location"] = install.menu_location(loc, options, out["stages"])
            out["edge_posts"] = options["edge_posts"]
        from ..core.stage import ROAD_AUTO, ROAD_LOOKS

        out["road_looks"], out["road_auto"] = ROAD_LOOKS, ROAD_AUTO  # Road look's choices per surface
        return out

    @_safe
    def menu_preview(self) -> dict:
        """What the game's menu will carry for the open project (7 · Menu, read only): the location, each stage and
        the pictures, each value its stage's own or the template's (install.menu_preview)."""
        from .. import install
        from ..install import menu_preview

        if not self._session:
            return {}
        loc = self._weather_location()
        ids = [st.stage_id for st in self._session.stages]
        read = {sid: install.read_stage(sid) for sid in ids}  # each stage once, for all that is asked of it
        options = install.spec_options(loc, ids, read)  # with the info box
        return menu_preview.preview([(st.label, st.stage_id) for st in self._session.stages], loc, options, read)

    # --- 7 · Menu: the location's tile and each stage's art (menu_pictures.py, #457), into the menu's draft until Save ---

    def _picture_target(self, kind: str, key: str | None) -> tuple[Path, str | None]:
        """The project (saved, no install running) and, for a stage's art, the stage's id."""
        from ..core.stage import stage_path

        project = self._logo_project()
        if kind == "tile":
            return project, None
        if kind != "art" or not key:
            raise ValueError(f"{kind!r}: tile, or art with its stage")
        sid = self._session.stage(key).stage_id
        if stage_path(sid) is None:
            raise RuntimeError("save the project first (Ctrl+S): the picture is kept beside the stage's file")
        return project, sid

    @_safe
    def menu_picture(self, kind: str, key: str | None = None) -> dict:
        """A menu picture as 7 · Menu shows it, the draft over what is saved (menu_pictures.shown): {image: {url, w, h,
        key} or None, origin ("local": put in local/ by hand, wins; "project"; "draft": chosen, not saved), placement,
        unsaved, slots}."""
        from .. import menu_pictures
        from ..core import stage as stage_mod

        if self._session is None:
            raise RuntimeError("open a project first")
        project = stage_mod.project_dir(self._session.location["id"])
        sid = self._session.stage(key).stage_id if kind == "art" else None
        if stage_mod.is_project(project):
            s = menu_pictures.shown(kind, project, sid)
        else:
            s = {"path": None, "origin": None, "placement": dict(menu_pictures.DEFAULT), "unsaved": False}
        return {
            "image": menu_pictures.preview(s["path"]) if s["path"] else None,
            "origin": s["origin"],
            "placement": s["placement"],
            "unsaved": s["unsaved"],
            "slots": menu_pictures.SLOTS[kind],
        }

    @_safe
    def choose_menu_picture(self, kind: str, key: str | None = None) -> dict | None:
        """An image chosen as the location's tile or a stage's art, into the menu's draft (menu_pictures.draft_choose),
        its placement the default; the project's Save keeps it. An SVG comes back as a data URL for the app to draw
        (save_menu_picture_png)."""
        import webview

        from .. import menu_pictures

        project, sid = self._picture_target(kind, key)
        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=PICTURE_FILES)
        if not paths:
            return None
        src = Path(paths[0])
        if src.suffix.lower() == ".svg":
            return {"svg": "data:image/svg+xml;base64," + base64.b64encode(src.read_bytes()).decode("ascii")}
        p = menu_pictures.draft_choose(project, kind, sid, src=src)
        return {"placement": p, "file": self._file_info()}

    @_safe
    def save_menu_picture_png(self, kind: str, key: str | None, data_url: str) -> dict:
        """A PNG the app drew of a chosen SVG, into the menu's draft."""
        from .. import menu_pictures

        project, sid = self._picture_target(kind, key)
        p = menu_pictures.draft_choose(project, kind, sid, data_url=data_url)
        return {"placement": p, "file": self._file_info()}

    @_safe
    def set_menu_picture(self, kind: str, key: str | None, zoom: float, x: float, y: float) -> dict:
        """Where a menu picture is cropped, its zoom and centre (menu_pictures.placement), into the menu's draft."""
        from .. import menu_pictures

        project, sid = self._picture_target(kind, key)
        p = menu_pictures.draft_place(project, kind, sid, {"zoom": zoom, "x": x, "y": y})
        return {"placement": p, "file": self._file_info()}

    @_safe
    def remove_menu_picture(self, kind: str, key: str | None = None) -> dict:
        """Take a menu picture away, into the menu's draft: once saved, the template's is used again."""
        from .. import menu_pictures

        project, sid = self._picture_target(kind, key)
        menu_pictures.draft_remove(project, kind, sid)
        return {"file": self._file_info()}

    @_safe
    def discard_menu_pictures(self) -> dict:
        """Drop 7 · Menu's picture changes not saved yet (menu_pictures.discard_draft)."""
        from .. import menu_pictures

        menu_pictures.discard_draft(self._logo_project())
        return {"file": self._file_info()}

    @_safe
    def open_credits(self, acr: str, folder: bool = False) -> dict:
        """An installed stage's CREDITS.md in ~mods (install.folders.credits_file): opened with the system's app for
        it, or with folder its folder shown, the file selected."""
        from ..install import folders

        game = folders.game_dir()
        path = folders.credits_file(str(acr), folders.mods_dir(game)) if game else None
        if path is None or not path.is_file():
            return {"error": "no CREDITS.md for this stage: install it again to write one"}
        return _open_path(path, folder)

    @_safe
    def open_ir_credits(self, stage_id: str, variant: str = "", folder: bool = False) -> dict:
        """The CREDITS.md in a stage's Stage IR (written by Build): opened, or its folder shown, as open_credits."""
        from ..builds.view_cache import ir_paths

        paths = [p.parent / "CREDITS.md" for p in ir_paths(load_stage(stage_id))]
        path = next((p for p in paths if p.parent.name == variant and p.is_file()), None) or next(
            (p for p in paths if p.is_file()), None
        )
        if path is None:
            return {"error": "no CREDITS.md in this stage's Stage IR: Build writes it (6 · Build, Update)"}
        return _open_path(path, folder)

    @_safe
    def video_credits(self, stage_id: str) -> dict:
        """The stage's credits as plain text for a video's description (core.credits.video_text), to copy: {text}."""
        from ..core import credits

        return {"text": credits.video_text(load_stage(stage_id))}

    @_safe
    def set_road_look(self, key: str, kind: str, look: str) -> dict:
        """The stage's road look for a surface kind (Tarmac, Gravel, Snow: auto or one of core.stage.ROAD_LOOKS), kept
        in its stage file's [install] (the same as the Terrain step's Road); the install states again."""
        from .. import install

        if self._session is None:
            raise RuntimeError("open a project first")
        if self._install and self._install.running:
            raise RuntimeError("an install is running: change it once it is done")
        install.set_road_look(self._session.stage(key).stage_id, kind, look)
        return self.install_states()

    @_safe
    def install_spec(self, key: str) -> dict:
        """The stage's spec, the file the builder makes its mod from (<work>/acr/specs-ir/<id>.json): its path and text,
        text None until the stage is installed (Install writes it)."""
        from .. import install

        if self._session is None:
            raise RuntimeError("open a project first")
        acr = install.acr_id(self._session.location["id"], self._session.stage(key).stage_id)
        work = install.work_dir()
        if work is None:
            return {"path": "", "text": None}
        f = install.specs_dir(work) / f"{acr.lower()}.json"
        return {"path": str(f), "text": f.read_text(encoding="utf-8-sig") if f.is_file() else None}

    @_safe
    def install(self, keys: list) -> dict:
        """Build these stages' containers from their Stage IRs and install them, with every other stage installed by
        the app (in the background; see install_status)."""
        from .. import install

        self._busy()
        if self._session is None:
            raise RuntimeError("open a project first")
        s = self._session
        loc = self._weather_location()
        todo = []
        ids = [st.stage_id for st in s.stages]
        read = {sid: install.read_stage(sid) for sid in ids}  # each stage once
        for k in keys:
            st = s.stage(k)
            stage, error = read[st.stage_id]
            if error:
                raise RuntimeError(f"{st.label}: {error}")
            ir = install.ir_folder(stage) if stage is not None else None
            if ir is None:
                raise RuntimeError(f"{st.label}: no Stage IR yet: build it first (6 · Build)")
            head = install.ir_head(ir)
            if head and (old := install.renamed(stage, head["name"])):
                raise RuntimeError(f"{st.label}: built as {old!r}, renamed since: build it again first (6 · Build)")
            todo.append((st.stage_id, ir, install.acr_id(loc["id"], st.stage_id)))
        options = install.spec_options(loc, ids, read)  # the info box: all the project's stages
        self._install = install.install_job(todo, options, log=s.log.append).start()
        return self._install.snapshot()

    @_safe
    def uninstall(self, keys: list) -> dict:
        """Take these stages out of the game (the others stay installed)."""
        from .. import install

        self._busy()
        if self._session is None:
            raise RuntimeError("open a project first")
        s = self._session
        ids = [install.acr_id(s.location["id"], s.stage(k).stage_id) for k in keys]
        self._install = install.uninstall_job(ids, log=s.log.append).start()
        return self._install.snapshot()

    @_safe
    def uninstall_lost(self, ids: list) -> dict:
        """Take these stages (ACR ids) out of the game: ones whose Stage IR is gone (install.lost_stages), so in no
        project that uninstall could take them from. All of them together: each one left stops the install."""
        from .. import install

        self._busy()
        lost = {s["id"] for s in install.lost_stages()}
        other = [i for i in ids if i not in lost]
        if other or not ids:
            raise RuntimeError(f"not a stage whose Stage IR is gone: {', '.join(other) or 'none given'}")
        self._install = install.uninstall_job(ids, log=self._log()).start()
        return self._install.snapshot()

    def old_named_stages(self) -> dict | None:
        """The stages the app installed before every id started with AcrMg (install.old_named), asked about when the
        app starts: {"ids": their ACR ids}. None when there are none: nothing is installed again until they are out."""
        from .. import install

        try:
            ids = install.old_named()
        except Exception:  # noqa: BLE001 - a work folder that cannot be read: the install says why
            return None
        return {"ids": ids} if ids else None

    @_safe
    def remove_old_named(self) -> dict:
        """Take every stage installed before the AcrMg prefix out of the game (install.old_named), in one uninstall:
        the other stages stay installed. Each project installs its own again under the new names."""
        from .. import install

        self._busy()
        ids = install.old_named()
        if not ids:
            raise RuntimeError("no stage installed before the AcrMg names")
        self._install = install.uninstall_job(ids, log=self._log()).start()
        return self._install.snapshot()

    @_safe
    def install_check(self) -> dict:
        """Whether the install is still current: the other stage mods it stacked on unchanged (exit code 3: not)."""
        from .. import install

        self._busy()
        self._install = install.check_job(log=self._log()).start()
        return self._install.snapshot()

    @_safe
    def install_fix(self, what: str) -> dict:
        """Make a missing piece the builder needs: "mappings" or "extract" (install.fix_job)."""
        from .. import install

        self._busy()
        self._install = install.fix_job(what, log=self._log()).start()
        return self._install.snapshot()

    def _log(self):
        return self._session.log.append if self._session else print

    def game_running(self) -> bool:
        """Whether the game is open: the page asks again and again while 8 · Install is shown."""
        from .. import install

        return install.game_running()

    def install_status(self) -> dict | None:
        return self._install.snapshot() if self._install else None

    def install_cancel(self) -> None:
        """Stop the install's step (the install into ~mods itself, once started, is let finish)."""
        if self._install:
            self._install.cancel()

    # --- Test play (8 · Install): the game opened straight at an installed stage (install/play.py) ---

    def _play_stage(self, key: str) -> tuple[Path | None, str, str]:
        """The open project's folder (None: a route file not saved as a project), the stage's id and its ACR id."""
        from .. import install
        from ..core import stage as stage_mod

        if self._session is None:
            raise RuntimeError("open a project first")
        loc, sid = self._session.location["id"], self._session.stage(key).stage_id
        project = stage_mod.project_dir(loc)
        return project if stage_mod.is_project(project) else None, sid, install.acr_id(loc, sid)

    @_safe
    def test_play_options(self, key: str) -> dict:
        """What the Test play dialog shows of an installed stage (install.play.options)."""
        from ..install import play

        return play.options(*self._play_stage(key))

    @_safe
    def test_play_cars(self) -> list:
        """The installed game's cars, read from it when they were not yet (install.play.read_cars)."""
        from ..install import play

        return play.read_cars()

    @_safe
    def test_play(self, key: str, choice: dict) -> dict:
        """Open the game at this stage's service park with the session chosen, kept for the next time (in the background;
        see install_status)."""
        from ..install import play

        self._busy()
        project, sid, acr = self._play_stage(key)
        self._install = play.play_job(sid, acr, play.write_choice(project, sid, choice), self._log()).start()
        return self._install.snapshot()

    @_safe
    def built_view(self, key: str, opts: dict | None = None) -> dict:
        """The built stage on the map: LiDAR centre line, width, grade, timing points, where the start goes."""
        from ..builds import built_view

        st = self._session.stage(key)
        if not stage_exists(st.stage_id):
            return {
                "stage_id": st.stage_id,
                "file": self._session.stage_file(st.stage_id),
                "built": False,
                "no_file": True,
            }
        # the start placemark as it is now: a start moved in the app is judged before the next build
        marks = self._session.outline(key)["marks"]
        sm = next((m for m in marks if m.get("timing") == "start"), None)
        v = built_view(st.stage_id, (sm["lon"], sm["lat"]) if sm else None)
        steps = {r["step"]: r["state"] for r in v.get("status") or []}
        # the placemarks changed since the stage file was written, or the line (saved) since the last build
        v["route_changed"] = self._session.route_changed(key, **self._opts(opts)) or steps.get("route") == "stale"
        v["file"] = self._session.stage_file(st.stage_id)
        return v

    @_safe
    def ir_view(self, key: str, variant: str | None = None, drive: str | None = None) -> dict:
        """The stage's Stage IR on the map: road edges from the gates, timing gates, end trigger, surfaces, steep
        steps, bridges, pacenote calls, and a summary. drive: one of its [[variants]] instead of the full stage."""
        from ..builds import ir_view

        st = self._session.stage(key)
        if not stage_exists(st.stage_id):
            return {"stage_id": st.stage_id, "exists": False}
        return ir_view(st.stage_id, variant, drive or None)

    @_safe
    def pacenote_view(self, key: str, variant: str | None = None) -> dict:
        """The co-driver's calls of a built stage, with the stage file's edits (Pacenotes); variant: one of its
        [[variants]] instead of the full stage."""
        from ..builds import pacenote_view

        st = self._session.stage(key)
        if not stage_exists(st.stage_id):
            return {"stage_id": st.stage_id, "built": False}
        return pacenote_view(st.stage_id, variant or None)

    @_safe
    def pacenote_guess(self, key: str, lonlat: list, variant: str | None = None) -> dict:
        """A new call's direction and grade from the bend of the road at a point (variant: as that variant drives it)."""
        from ..builds import pacenote_guess

        return pacenote_guess(self._session.stage(key).stage_id, tuple(lonlat), variant or None)

    @_safe
    def set_pacenote_edits(
        self,
        key: str,
        edits: list,
        versions: dict | None = None,
        crests: bool = True,
        memo: str | None = None,
        variant: str | None = None,
    ) -> dict:
        """The stage's pacenote edits, into its draft until Save (builds.change_pacenote_edits), with the
        list of versions (builds.pacenotes.pacenote_versions) and whether the automatic ones have crests; memo: the
        note before the stage (None: as it is). Returns the calls again. variant: these are that [[variants]] one's
        edits (versions and crests are the full stage's, and stay; the memo is the stage's, whichever is shown)."""
        from ..builds import change_pacenote_edits, pacenote_view
        from ..builds.pacenotes import KEEP, change_variant_pacenote_edits

        st = self._session.stage(key)
        if variant:
            change_variant_pacenote_edits(st.stage_id, variant, edits, KEEP if memo is None else memo)
            return pacenote_view(st.stage_id, variant)
        change_pacenote_edits(st.stage_id, edits, versions, crests, KEEP if memo is None else memo)
        return pacenote_view(st.stage_id)

    @_safe
    def backgrounds(self) -> dict:
        """The map's imagery backgrounds: the satellite one made by the app (gui/satellite.py; its tile URL template,
        zoom range) and the countries' own (imagery providers' map_layers, each with its provider's envelope and border),
        their tiles through the app's tile cache (gui/tile_cache.py), so each is asked of its server once."""
        from ..core import borders, registry
        from ..sources.imagery.sentinel2 import Sentinel2
        from . import satellite, tile_cache

        files = self._file_server()
        url = files.made_url(satellite.from_path, "image/jpeg") + "{z}/{x}/{y}.jpg"
        layers = registry.map_layers()
        seen: dict[str, int] = {}

        def cached_url(info, m) -> str:
            """The layer's tiles through the app's tile cache (gui/tile_cache.py): z/x/y, y from the top."""
            i = seen[info.id] = seen.get(info.id, -1) + 1
            name = tile_cache.key(info.id, i)
            return files.made_url(tile_cache.maker(name, m), "image/jpeg") + "{z}/{x}/{y}"

        return {
            "satellite": {
                "url": url,
                "min_zoom": satellite.MIN_ZOOM,
                "native_zoom": satellite.NATIVE_ZOOM,
                "attribution": Sentinel2.info.attribution,
            },
            "national": [
                {
                    "name": m.name,
                    "url": cached_url(info, m),
                    "attribution": m.attribution,
                    "max_native_zoom": m.max_native_zoom,
                    "sharpest": m.sharpest,
                    "scheme": "xyz",  # the cache asks the server in its own scheme (MapLayer.tile_url)
                    "layer": m.layer,
                    "envelope": list(info.envelope),
                    "border": info.border if borders.has(info.border) else None,
                }
                for info, m in layers
            ],
            # where servers are asked ahead whether they answer (reach_check): (west, south, east, north)
            "asked_first": sorted({p.info.envelope for p in registry.providers() if p.info.hosts and p.info.envelope}),
            # the borders the national ones are listed in (core/borders.py), GeoJSON MultiPolygons by key
            "borders": {k: borders.geometry(k) for k in sorted({i.border for i, _ in layers}) if borders.has(k)},
        }

    @_safe
    def reach_check(self, lon: float, lat: float) -> bool:
        """The map is zoomed in at a point: ask whether the servers of the country there answer from here
        (core/reach.py), so that a Fetch knows; the page does not wait for it. Whether anything was asked: then the Log
        has what was found."""
        from ..core import reach, registry

        ask: dict[tuple[str, ...], str] = {}  # sources of the same servers: asked once, told by the first one's title
        for i in registry.asked_first(lon, lat):
            if reach.known(i.hosts) is None:
                ask.setdefault(i.hosts, i.title)
        for hosts, title in ask.items():
            reach.answers(hosts, title)
        return bool(ask)

    def _file_server(self):
        """The local file server for the map's overlays and the 3D view, started when first needed."""
        from .files import FileServer

        if self._files is None:
            self._files = FileServer()
        return self._files

    def _tiles(self, key: str, view) -> dict:
        """A map view made of image tiles (builds' terrain, surface, canopy, point cloud views): each tile's file
        served locally, by URL."""
        st = self._session.stage(key)
        if not stage_exists(st.stage_id):
            return {"stage_id": st.stage_id, "exists": False}
        v = view(st.stage_id)
        if v.get("exists"):
            for t in v["tiles"]:
                t["url"] = self._file_server().file_url(t.pop("path"))
        return v

    @_safe
    def terrain_view(self, key: str) -> dict:
        """The LiDAR terrain along the route, shaded, as map overlays (served locally)."""
        from .. import builds

        return self._tiles(key, builds.terrain_view)

    @_safe
    def surface_view(self, key: str) -> dict:
        """The road surface found from the point cloud, as map overlays (served locally)."""
        from .. import builds

        return self._tiles(key, builds.surface_view)

    @_safe
    def road_edges(self, key: str) -> dict:
        """The road's edges along the selected stage's line, and the stretches drawn by hand."""
        from ..builds import road_edges_view

        st = self._session.stage(key)
        if not stage_exists(st.stage_id):
            return {"stage_id": st.stage_id, "built": False, "drawn": []}
        v = road_edges_view(st.stage_id)
        drawn = self._session.road_edges(key)
        if drawn is not None:  # edited, not saved yet
            v["drawn"] = [{k: [[c[1], c[0]] for c in x] if k != "side" else x for k, x in e.items()} for e in drawn]
        return v

    @_safe
    def set_road_edges(self, key: str, drawn: list) -> dict:
        """The road's edges drawn by hand ({side, coords, vertices: [[lat, lon], ...]}), an edit: Save writes them
        into the stage's route file, and Fetch and Build use them from there."""
        flip = lambda pts: [[c[1], c[0]] for c in pts or []]  # noqa: E731
        drawn = [{"side": e["side"], "coords": flip(e["coords"]), "vertices": flip(e.get("vertices"))} for e in drawn]
        self._session.set_road_edges(key, drawn)
        return {"edited": self._session.edited}

    @_safe
    def canopy_view(self, key: str) -> dict:
        """The canopy height (vegetation) along the route, as map overlays (served locally)."""
        from .. import builds

        return self._tiles(key, builds.canopy_view)

    @_safe
    def land_cover_view(self, key: str) -> dict:
        """What the ground beside the road is (field, meadow, forest, ...), as map overlays (served locally)."""
        from .. import builds

        return self._tiles(key, builds.land_cover_view)

    @_safe
    def pointcloud_view(self, key: str) -> dict:
        """The point cloud's ground intensity along the route, as map overlays (served locally)."""
        from .. import builds

        return self._tiles(key, builds.pointcloud_view)

    @_safe
    def scene3d(self, key: str, variant: str | None = None, drive: str | None = None) -> dict:
        """The 3D view of the stage's Stage IR: file URLs (served locally) and the lines to draw; drive: one of its
        [[variants]], its road on the full stage's level."""
        from ..builds import ir_scene

        st = self._session.stage(key)
        if not stage_exists(st.stage_id):
            return {"stage_id": st.stage_id, "exists": False}
        sc = ir_scene(st.stage_id, variant, drive or None)
        if not sc.get("exists"):
            return sc
        base = self._file_server().url(sc.pop("dir"))
        sc["collision"] = base + sc["collision"]
        sc["vista"] = base + sc["vista"] if sc["vista"] else None
        if sc.get("roadside"):
            sc["roadside"]["file"] = base + sc["roadside"]["file"]
        if sc["ground"]:
            sc["ground"]["url"] = self._file_server().file_url(sc["ground"].pop("path"))
        if (sc.get("native_ground") or {}).get("cover"):
            cover = sc["native_ground"]["cover"]
            cover["url"] = self._file_server().file_url(cover.pop("path"))
        return sc

    @_safe
    def codriver_voices(self) -> dict:
        """The game's co-driver voices extracted so far (acr-map-generator codriver-voice): each with the URL its
        clips are served under and their index {call: {position: [file, ...]}}."""
        from .. import codriver

        return {
            "voices": [
                {"voice": d.name, "url": self._file_server().url(d), "clips": codriver.clip_index(d)}
                for d in codriver.voices()
            ]
        }

    def speak(self, text: str, voice: str | None = None) -> dict:
        """The 3D drive's co-driver: text read aloud with the system's voice (one by name, if given)."""
        from .speech import speak

        return speak(text, voice)

    def voices(self) -> dict:
        """The system's voices for the co-driver, and the Piper voices that could be fetched (Linux)."""
        from .speech import piper_to_fetch, voices

        return {"voices": voices(), "fetch": piper_to_fetch()}

    @_safe
    def fetch_voices(self) -> dict:
        """Fetch the default Piper voices (about 60 MB each) into the app data folder; -> the voices then."""
        from .. import tts
        from .speech import voices

        fetched = tts.download()
        names = {v["id"]: v["name"] for v in tts.installed()}
        return {"voices": voices(), "fetched": [names.get(v, v) for v in fetched]}

    def stop_speaking(self) -> None:
        from .speech import stop

        stop()

    def page_error(self, message: str) -> None:
        """An error the page shows (a script's, or a call's it reports), printed to the console (where the GUI was
        started) and kept for the app's Log."""
        print(f"[page] {message}", flush=True)
        self._errors.append(f"[page] {message}")

    @_safe
    def log(self) -> dict:
        """Log lines since the last call (OSM download, matching, and the errors of calls and of the page, error_lines),
        and the OSM roads being downloaded now (the app says it waits for them, #220)."""
        from ..core import reach

        errors, self._errors[:] = list(self._errors), []
        errors += reach.take_lines()  # which countries' servers answered
        if not self._session:
            return {"lines": errors, "downloads": []}
        lines, self._session.log[:] = list(self._session.log), []
        return {"lines": lines + errors, "downloads": self._session.downloads()}
