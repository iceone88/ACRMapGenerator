"""Running the builder: the install, uninstall, check and fix jobs, each a list of steps (the builder's scripts)
run one after the other in the background."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from .. import menu_pictures
from .. import native_terrain_texturing as ntt
from ..core.files import console_text
from ..job import Cancelled, Job
from . import folders, needs, stage_spec, status

ANSI = re.compile(chr(27) + r"\[[0-9;?]*[A-Za-z]")  # PowerShell's colours in its output (ESC [ ... m)
# PowerShell's error for a script stopped by `throw` (its ConciseView): "Exception: <script>:<line>", the line of code,
# a line of ~ under it, then the message on lines of "     | ...".
PS_ERROR = re.compile(r"^(?:[A-Za-z.]*Exception|Write-Error|[A-Za-z]*Error): ")
PS_LINE = re.compile(r"^\s*(?:Line|\d+)?\s*\|(?: (.*))?$")
# a step's exit codes that are an answer, not a failure (the job's exit_code has it): the check's "out of date", and Test
# play's when the game's files are not the ones the session was checked with (scripts/play-session.ps1)
OUT_OF_DATE, NOT_CHECKED = 3, (4, 5)
ANSWERS = {("check", "check"): (OUT_OF_DATE,), ("play", "prepare"): NOT_CHECKED}


def failure_reasons(lines: list[str]) -> list[str]:
    """Why a builder step failed, from its output: the checks' FAIL lines (acr-ref stage-build and stage-check: "FAIL
    replay cameras: ..."), without "FAIL ", as the builder wrote them; without any, the message of the PowerShell
    error that stopped the script ("...acr-ref.exe failed (5)", "missing ..."). Empty when the output has neither."""
    fails = [ln.strip()[5:] for ln in lines if ln.strip().startswith("FAIL ")]
    if fails:
        return list(dict.fromkeys(fails))  # once each: stage-check may say one twice
    message: list[str] = []
    state = None  # None, "code" (the error's head and code), "message" (after the ~ line)
    for ln in lines:
        if PS_ERROR.match(ln.strip()):
            state, message = "code", []
            continue
        m = PS_LINE.match(ln) if state else None
        if m is None:
            state = None
            continue
        text = (m.group(1) or "").strip()
        if state == "code" and text.startswith("~"):
            state = "message"
        elif state == "message" and text:
            message.append(text)
    return [" ".join(message)] if message else []


def environment(game: Path, work: Path, usmap_file: Path | None) -> dict:
    env = {
        **os.environ,
        "ACR_GAME_DIR": str(game),
        "ACRXS_WORK": str(work),
        "ACRXS_PREFIX": folders.PREFIX,
        "ACRXS_CONTENT_ROOT": folders.CONTENT_ROOT,
    }
    if usmap_file:
        env["ACR_USMAP"] = str(usmap_file)
    return env


def pwsh(script: str, *args: str) -> list[str]:
    return [
        "pwsh",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(folders.BUILDER / script),
        *args,
    ]


def pwsh_call(script: str, *args: str, stages: list[Path] | None = None) -> list[str]:
    """The script run through -Command, for a list (-Stages a, b) that -File cannot pass: each value in single quotes."""

    def q(v: str) -> str:
        return "'" + str(v).replace("'", "''") + "'"

    line = "& " + q(folders.BUILDER / script) + "".join(f" {a}" if a.startswith("-") else f" {q(a)}" for a in args)
    if stages is not None:
        line += " -Stages " + ", ".join(q(f) for f in stages)
    return ["pwsh", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", line]


def lost_ir(work: Path, keep: set[str]) -> str | None:
    """Why the install step would fail, None when it would not: it builds the menu tables from every spec installed
    with its container, and one whose Stage IR is gone (lost_stages) stops it. `keep`: the ACR ids (lowercase) whose
    spec is written again before then. Checked before the builds, which take minutes."""
    lost = status.lost_stages(work, keep)
    if not lost:
        return None
    return (
        "the install also takes the stages already installed, and the Stage IR of "
        + "; ".join(f"{s['id']} (its Stage IR was in {s['ir']})" for s in lost)
        + " is gone: install it again from its project where it is now, or take it out of the game (8 · Install, "
        "Take out of the game)"
    )


def _decode(raw: bytes) -> str:
    """A line of the builder's output: UTF-8, else the console's code page; without colour codes."""
    return ANSI.sub("", console_text(raw))


class InstallJob(Job):
    """Runs the builder's steps one after the other in a background thread: (stage, step name, command line or a
    Python callable; a callable that returns a command line has it run, made when the step starts). A failed step
    ends the job. Cancel stops the step running (the install step itself, once started, is let finish: it replaces
    the files in ~mods)."""

    thread_name = "acrmg-install"

    def __init__(
        self,
        kind: str,
        steps: list[tuple[str | None, str, list[str] | Callable[[], None]]],
        *,
        env: dict,
        cwd: Path,
        log: Callable[[str], None] | None = None,
    ):
        super().__init__(log)
        self.kind = kind  # install, uninstall, check, mappings, extract, play
        self.plan = steps
        self.env = env
        self.cwd = cwd
        self._proc: subprocess.Popen | None = None
        self.steps: list[dict] = [{"stage": s, "step": n, "status": "waiting"} for s, n, _ in steps]
        self.error: str | None = None
        self.exit_code: int | None = None  # the last command's
        self.reasons: list[str] = []  # why the failed step failed (failure_reasons), the builder's own words
        self.failed_stage: str | None = None  # the stage whose step failed; None: a step for them all (or none failed)
        self.failed_step: str | None = None
        self._output: list[str] = []  # the running command's lines, for failure_reasons

    def cancel(self) -> None:
        super().cancel()
        with self._lock:
            proc, step = self._proc, self.step
        if proc and proc.poll() is None and step != "install":  # pwsh, and the dotnet / retoc it started
            if needs._run(["taskkill", "/T", "/F", "/PID", str(proc.pid)]) is None:  # no taskkill (CI on Linux)
                proc.kill()

    def _more(self) -> dict:
        return {
            "kind": self.kind,
            "steps": [dict(s) for s in self.steps],
            "error": self.error,
            "exit_code": self.exit_code,
            "reasons": list(self.reasons),
            "failed_stage": self.failed_stage,
            "failed_step": self.failed_step,
        }

    def _command(self, args: list[str]) -> int:
        proc = subprocess.Popen(
            args,
            cwd=self.cwd,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=needs.NO_WINDOW,
        )
        with self._lock:
            self._proc = proc
        self._output = []
        try:
            for raw in iter(proc.stdout.readline, b""):
                line = _decode(raw).rstrip()
                if line.strip():
                    self.log(f"  {line}")
                    self._output.append(line)
            return proc.wait()
        finally:
            proc.stdout.close()
            with self._lock:
                self._proc = None

    def _run(self) -> None:
        state = "done"
        try:
            for i, (stage, name, what) in enumerate(self.plan):
                if self._cancel.is_set():
                    raise Cancelled()
                with self._lock:
                    self.stage, self.step = stage, name
                    self.steps[i]["status"] = "running"
                self.log(f"{stage + ': ' if stage else ''}{name}")
                t0 = time.time()
                command = what() if callable(what) else what
                if command is None:
                    code = 0
                else:
                    code = self._command(command)
                    with self._lock:
                        self.exit_code = code
                if self._cancel.is_set() and code != 0:
                    raise Cancelled()
                ok = code == 0 or code in ANSWERS.get((self.kind, name), ())
                with self._lock:
                    self.steps[i]["status"] = "done" if ok else "failed"
                if not ok:
                    why = failure_reasons(self._output)
                    with self._lock:
                        self.reasons = why
                    raise RuntimeError(
                        f"{stage + ': ' if stage else ''}{name} failed (exit code {code})"
                        + (": " + "; ".join(why) if why else "")
                    )
                self.log(f"{stage + ': ' if stage else ''}{name} done in {time.time() - t0:.0f} s")
        except Cancelled:
            state = "cancelled"
            self.log("stopped")
            with self._lock:
                for s in self.steps:
                    if s["status"] == "running":
                        s["status"] = "cancelled"
        except Exception as e:  # noqa: BLE001 - shown in the app
            state = "failed"
            with self._lock:
                self.error = str(e)
                self.failed_stage, self.failed_step = self.stage, self.step
                if not self.reasons:  # a step of the app's own (keep spec, credits): its exception says why
                    self.reasons = [str(e)]
                for s in self.steps:
                    if s["status"] == "running":
                        s["status"] = "failed"
            self.log(f"FAILED: {e}")
        finally:
            with self._lock:
                self.state, self.step = state, None
                self.finished = time.time()


def _setup() -> tuple[Path, Path, Path | None]:
    game, work = folders.game_dir(), folders.work_dir()
    if game is None:
        raise RuntimeError("Assetto Corsa Rally not found: choose its folder in Settings")
    problem = folders.work_problem(work, game)
    if problem:
        raise RuntimeError(problem)
    found, _ = needs.usmap(game, work)
    return game, work, found


def clash(stages: list[tuple[str, Path, str]], work: Path | None = None) -> str | None:
    """Why these stages (stage id, its Stage IR, its ACR id) cannot be installed as named, None when they can: a spec
    and a container are named by the ACR id in lowercase, so two stages whose ids differ only in case ("perafort_ss1":
    PerafortSS1, "perafort_ss_1": PerafortSs1) would take each other's place. Checked among these stages and against
    the specs there are, whose Stage IR is in another stage's folder (<project>/<stage>/stage_ir/<IR id>/) still
    there."""
    seen: dict[str, str] = {}
    for sid, ir, acr in stages:
        key = acr.lower()
        if key in seen:
            return f"{seen[key]} and {sid} get the same ACR id ({acr.lower()}): rename one of them"
        seen[key] = sid
        try:
            spec = json.loads((folders.specs_dir(work) / f"{key}.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        other = Path(spec.get("IrDir") or ".").resolve().parent.parent
        if other.is_dir() and other != Path(ir).resolve().parent.parent:
            return (
                f"{sid}: its ACR id ({acr.lower()}) is taken by the stage in {other}: rename one, or uninstall that one"
            )
    return None


def keep_spec(spec: Path, work: Path, log: Callable[[str], None]) -> Callable[[], None]:
    """The step after a stage's build: its spec (in pending_dir) goes to specs_dir, in place of the one before, and the
    content of the Stage IR it was built from (status.ir_record) becomes the installed one."""

    def keep() -> None:
        folders.specs_dir(work).mkdir(parents=True, exist_ok=True)
        os.replace(spec, folders.specs_dir(work) / spec.name)
        log(f"  {spec.name}: in {folders.specs_dir(work)}")
        record = folders.content_dir(work) / f"{spec.stem}.pending.json"
        if record.is_file():
            os.replace(record, folders.content_dir(work) / f"{spec.stem}.json")

    return keep


def write_credits(sid: str, acr: str, work: Path) -> Callable[[], None]:
    """The stage's CREDITS.md written beside its container (folders.credits_file), from the project as it is now
    (who made it, the design's licence) and the data its build used: the install links it into ~mods."""

    def write() -> None:
        from ..core import credits
        from ..core.stage import load_stage

        files = folders.container(acr, Path()).name.replace(".utoc", ".*")
        credits.write(load_stage(sid), folders.credits_file(acr, folders.dist_dir(work)), files)

    return write


def _recorded(ir: Path, acr: str, work: Path, command: list[str]) -> Callable[[], list[str]]:
    """The build step: the Stage IR's content recorded as it starts (status.ir_record), then the build's command line."""

    def start() -> list[str]:
        status.ir_record(ir, acr, work)
        return command

    return start


OLD_NAMED = "stages installed before their names started with AcrMg: take them out first (asked when the app starts)"


def remove_ids(work: Path, ids: set[str], log: Callable[[str], None]) -> None:
    """These stages' files of the app's own (ACR ids, lowercase): their spec, the record of what they were built from
    and their container with its credits. Only zz_acrmg_s_<id>_P.* in dist: the install then takes them out of ~mods."""
    for a in sorted(ids):
        for f in [
            folders.specs_dir(work) / f"{a}.json",
            folders.content_dir(work) / f"{a}.json",
            folders.content_dir(work) / f"{a}.pending.json",
            *folders.dist_dir(work).glob(f"{folders.PREFIX}_s_{a}_P.*"),
        ]:
            if f.is_file():
                f.unlink()
                log(f"  removed {f}")


def install_job(stages: list[tuple[str, Path, str]], options: dict, log: Callable[[str], None]) -> InstallJob:
    """Spec and container of each stage (stage id, its Stage IR, its ACR id), then the install of every spec there is.
    The spec is written to pending_dir and goes to specs_dir once its container is built (keep_spec). Raises when
    something it needs is missing, and while stages built before the AcrMg prefix are there (status.old_named): the
    install would put them in the game again."""
    missing = needs.ready(needs.requirements())
    if missing:
        raise RuntimeError(missing)
    game, work, found = _setup()
    old = status.old_named(work)
    if old:
        raise RuntimeError(f"{OLD_NAMED}: {', '.join(old)}")
    taken = clash(stages, work)
    if taken:
        raise RuntimeError(taken)
    gone = lost_ir(work, {acr.lower() for _, _, acr in stages})
    if gone:
        raise RuntimeError(gone)
    steps: list = []
    for i, (sid, ir, acr) in enumerate(stages):
        st, error = stage_spec.read_stage(sid)  # once: what the spec takes of the stage file
        if st is None:
            raise RuntimeError(f"{sid}: {error or 'no stage file'}")
        sky = stage_spec.stage_sky(ir, options.get("country"))
        tz = sky["utc_offset"] if sky else None
        looks = stage_spec.road_look(st)
        style = stage_spec.road_style(ir, looks)
        spec = folders.pending_dir(work) / f"{acr.lower()}.json"
        args = stage_spec.spec_args(
            ir,
            acr,
            options,
            tz,
            style,
            out_dir=folders.pending_dir(work),
            styles=stage_spec.road_styles(ir, looks),
            native=ntt.stage_value(st),
            marshals=stage_spec.marshals(st),
            crowd=stage_spec.crowd(st),
            art=menu_pictures.for_stage(st),
        )
        steps.append((sid, "spec", pwsh("scripts/gen-ir-spec.ps1", *args)))
        build = ["-Stages", str(spec), "-Prefix", folders.PREFIX, "-SkipRegistry"]
        if i:
            build.append("-SkipToolBuild")  # acr-ref and acr-additive: built by the first stage's
        steps.append((sid, "build", _recorded(ir, acr, work, pwsh("mods/additive/build.ps1", *build))))
        steps.append((sid, "keep spec", keep_spec(spec, work, log)))
        steps.append((sid, "credits", write_credits(sid, acr, work)))

    def install_all() -> list[str]:  # when the builds are done: a stage installed for the first time has its spec now
        return pwsh_call(
            "scripts/install-ir-stages.ps1", "-Prefix", folders.PREFIX, stages=status.installed_with(work, log)
        )

    steps.append((None, "install", install_all))
    return InstallJob("install", steps, env=environment(game, work, found), cwd=folders.BUILDER, log=log)


def uninstall_job(acr_ids: list[str], log: Callable[[str], None]) -> InstallJob:
    """Take these stages out: the other stages are installed again (none left: the registry goes too), then these
    stages' specs and containers go. In that order, so a failed install leaves them listed, to take out again."""
    if needs.game_running():
        raise RuntimeError("Assetto Corsa Rally is running: close it first")
    game, work, found = _setup()
    drop = {a.lower() for a in acr_ids}
    gone = lost_ir(work, drop)
    if gone:
        raise RuntimeError(gone)

    def remove() -> None:
        remove_ids(work, drop, log)

    rest = [f for f in status.installed_with(work, log) if f.stem.lower() not in drop]
    steps = [
        (
            None,
            "install" if rest else "uninstall",
            pwsh_call("scripts/install-ir-stages.ps1", "-Prefix", folders.PREFIX, stages=rest)
            if rest
            else pwsh("scripts/install-ir-stages.ps1", "-Prefix", folders.PREFIX, "-Uninstall"),
        ),
        (None, "remove", remove),
    ]
    return InstallJob("uninstall", steps, env=environment(game, work, found), cwd=folders.BUILDER, log=log)


def check_job(log: Callable[[str], None]) -> InstallJob:
    """install-ir-stages.ps1 -Check: whether the other stage mods the install stacked on changed since (exit code 3)."""
    if not status.read_state().get("ids"):
        raise RuntimeError("nothing installed from the app yet: nothing to check")
    game, work, found = _setup()
    steps = [(None, "check", pwsh("scripts/install-ir-stages.ps1", "-Prefix", folders.PREFIX, "-Check"))]
    return InstallJob("check", steps, env=environment(game, work, found), cwd=folders.BUILDER, log=log)


def fix_job(what: str, log: Callable[[str], None]) -> InstallJob:
    """A missing piece the app can make: "mappings" (acr-mappings dump: starts the game, reads its types, closes it;
    then validate, which reads the game's own files with them) or "extract" (mods/stage/build.ps1 -ExtractOnly: the
    host level and texture templates from the game's paks). Refused while a row it needs first is missing
    (needs.FIX_AFTER)."""
    game, work, found = _setup()
    first = needs.blocked(needs.requirements(), what)
    if first is not None:
        raise RuntimeError(f"{first['title']} is needed first: {first['detail']}")
    if what == "mappings":
        tool = work / "bin" / "bin" / "acr-mappings.exe"
        if needs.game_running():
            raise RuntimeError("Assetto Corsa Rally is running: close it first (reading the mappings starts it)")
        if needs.dotnet_sdk() is None:
            raise RuntimeError("the .NET SDK 10 was not found: install it first (the mappings are checked with it)")
        where = ["--game", str(game), "--cache-dir", str(work / "mappings")]
        additive = work / "bin" / "acr-additive"  # where mods/additive/build.ps1 builds it too
        project = folders.BUILDER / "tools" / "acr-additive" / "AcrAdditive.csproj"
        steps = [
            # first, so that the game is not started for nothing when it does not build
            (
                None,
                "check tool",
                ["dotnet", "build", str(project), "-c", "Release", "-o", str(additive), "--nologo", "-v", "q"],
            ),
            # any game build: the one acr-mappings was verified on is older than the game soon after each update, and
            # validate tells whether the mappings are good. --force: those that failed it are not taken from the cache.
            (None, "mappings", [str(tool), "dump", *where, "--allow-build-mismatch", "--force"]),
            (None, "validate", [str(tool), "validate", *where, "--tool", str(additive / "acr-additive.exe")]),
        ]
    elif what == "extract":
        steps = [(None, "extract", pwsh("mods/stage/build.ps1", "-ExtractOnly"))]
    else:
        raise ValueError(f"nothing to do for {what!r}")
    return InstallJob(what, steps, env=environment(game, work, found), cwd=folders.BUILDER, log=log)
