#!/usr/bin/env python3
# How to run: uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py
"""One-command local check of the Cascadia river-homing example ("Homeward").

Runs the example from its committed, digest-checked fixtures, compares the
reference run with the events documented in ``docs/cascadia_river_homing.md``,
re-validates the retained 2026-10-12 seed-study edition, and builds an offline
results dashboard from the run. No network, no GNN checkout and no Lean
toolchain is needed.

Stages, in order:

0. ``preflight``: the Python version, the third-party packages, the exact
   pymdp version, the retained archive and a writable output directory. A
   missing dependency stops here with the one command that installs it, not
   with an import traceback;
1. ``homing``: ``cascadia_homing.run`` (compile, GNN source, pymdp closed loop,
   analysis, figures) with the configured process seed 7;
2. ``reference_events``: the fish enters Rowdy Creek at step 23 and reaches home
   at step 26, the Lean-proved lower bound is 13 steps, the prior light cone has
   no violation, and pymdp's identity gap stays below 1e-5;
3. ``gnn_provenance``: the committed GNN export record names the revision
   pinned in ``.github/gnn-pair.json`` and came from a clean GNN checkout;
4. ``figures``: the context map, typed network, belief snapshots, free-energy
   trace, EFE decomposition, light cone and belief GIF exist and are non-empty
   (the MP4 needs ``ffmpeg`` and is reported as optional);
5. ``retained_study``: ``validate_study`` re-hashes the retained archive and
   rechecks its ordered grid and summaries. This is custody and summary
   consistency, not a fresh replay or a native proof;
6. ``dashboard``: ``homeward_dashboard.build_dashboard`` writes
   ``OUTPUT/dashboard.html`` from ``OUTPUT/homing`` and the stage records so
   far. It runs after any earlier stage failed, as long as the run files exist:
   the dashboard of a failing run shows the failure. If ``homing`` wrote no run
   files the stage fails with a message naming the missing file.

If ``preflight`` fails nothing else runs. Otherwise a failed stage never stops
``retained_study`` or ``dashboard``; only ``reference_events``,
``gnn_provenance`` and ``figures`` are skipped, and only when ``homing`` itself
failed, because they read its output.

Options:

``--output DIR``     where outputs go (default: a directory in the system temp)
``--no-figures``     skip figure generation and its check
``--serve``          after the stages, serve ``OUTPUT`` over HTTP and block
                     until Ctrl-C or SIGTERM. The server binds ``127.0.0.1``
                     only; there is deliberately no option to change that.
                     It prints ``dashboard URL: http://127.0.0.1:PORT/dashboard.html``
                     and then a line starting ``READY`` that names the server's
                     process id, which is also written to ``OUTPUT/server.pid``
``--serve-only``     serve the ``OUTPUT/dashboard.html`` of an earlier run and
                     run no stage; exit status 2 if there is no such file
``--port N``         TCP port for the server (default 8765; 0 lets the system
                     pick a free one); a busy port is reported before any
                     stage runs
``--open``           also ask the default browser to open the URL; implies
                     ``--serve`` unless ``--serve-only`` is given. A machine
                     without a browser is not an error
``--json``           print one JSON object as the last line of standard output:
                     ``passed``, ``exit_code``, ``output``, ``dashboard`` (path
                     or null), ``dashboard_url`` (null unless serving),
                     ``server``, ``stages`` and ``next_steps``. With a server
                     the object is printed after the READY line, before the
                     process blocks

Exit status:

0  every stage passed (with a server: after it was stopped);
1  a stage failed. ``OUTPUT/local_check.json`` and, when the run files exist,
   ``OUTPUT/dashboard.html`` are still written;
2  the environment is not ready (``preflight`` failed; nothing else ran) or
   the arguments are unusable: an unknown option, a port that is busy or out of
   range, ``--serve-only`` with no dashboard.

``OUTPUT/local_check.json`` holds the stage records, the dashboard path and a
``next_steps`` list. Nothing outside ``OUTPUT`` is written.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterator, Mapping, Sequence
import contextlib
import errno
import functools
import http.server
import importlib
import importlib.metadata
import importlib.util
import json
import logging
import os
from pathlib import Path
import shlex
import shutil
import signal
import sys
import tempfile
import threading
import time
from typing import Any
import webbrowser
import zipfile

LOGGER = logging.getLogger(__name__)

SCRIPT = Path(__file__).resolve()
EXAMPLE_DIR = SCRIPT.parent
RETAINED_ARCHIVE = EXAMPLE_DIR / "data" / "cascadia_seed_study_20261012.zip"
RETAINED_EDITION = "cascadia_seed_study_20261012_final"
RETAINED_MARKER = ".extracted-by-local-check"
REPORT_SCHEMA = "geo-infer-act/cascadia-local-check/1"
EXPECTED_EVENTS = {
    "entered_natal_step": 23,
    "reached_home_step": 26,
    "home_lower_bound_steps": 13,
}
IDENTITY_GAP_LIMIT = 1e-5
REQUIRED_FIGURES = (
    "cascadia_context.png",
    "smith_river_network.png",
    "belief_snapshots.png",
    "free_energy_trace.png",
    "efe_decomposition.png",
    "light_cone.png",
    "belief_animation.gif",
)
OPTIONAL_FIGURES = ("belief_animation.mp4",)
MINIMUM_PYTHON = (3, 11)
INSTALL_COMMAND = "uv sync --package geo-infer-act --extra examples --extra gnn"
# Import name -> distribution, for every third-party package the run imports.
REQUIRED_IMPORTS = (
    ("numpy", "numpy"),
    ("yaml", "pyyaml"),
    ("h3", "h3"),
    ("matplotlib", "matplotlib"),
    ("pydantic", "pydantic (extra: examples)"),
    ("pymdp", "inferactively-pymdp"),
    ("geo_infer_time", "geo-infer-time (extra: gnn)"),
    ("geo_infer_act", "geo-infer-act"),
)

# Exit statuses, documented in the module docstring.
EXIT_PASSED = 0
EXIT_STAGE_FAILED = 1
EXIT_NOT_READY = 2

DASHBOARD_NAME = "dashboard.html"
# A name only the dashboard's own template carries; a served page must contain it.
DASHBOARD_MARKER = "homeward-dashboard-schema"
MANIFEST_NAME = "run_manifest.json"
REPORT_NAME = "local_check.json"
PID_FILE_NAME = "server.pid"
LOOPBACK_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
READY_PREFIX = "READY"
# Why a stage failed and what to do about it, shown under "next steps".
STAGE_HINTS = {
    "homing": (
        "the example did not run; read the error above (a stale-fixtures error "
        "means the model or the committed fixtures changed)"
    ),
    "reference_events": (
        "the run differs from the documented reference events; report the table "
        "and never edit data/ to make it pass"
    ),
    "gnn_provenance": (
        "the committed GNN export record does not match .github/gnn-pair.json; "
        "refresh the fixtures from a clean GNN checkout at the pinned tag, or "
        "bump the pin first (docs/cascadia_river_homing.md)"
    ),
    "figures": "a required figure is missing or empty; rerun and check free disk space",
    "retained_study": (
        "the retained 2026-10-12 archive failed validation; re-clone the repository"
    ),
    "dashboard": (
        "the dashboard was not built; the problem above names the run file it needs"
    ),
}


def default_output() -> Path:
    """A new directory under the system temporary root; nothing tracked is written."""
    return Path(tempfile.gettempdir()) / "cascadia_local_check"


def preflight_problems(
    *,
    python_version: tuple[int, ...] = tuple(sys.version_info[:3]),
    find_spec: Callable[[str], Any] = importlib.util.find_spec,
    archive: Path = RETAINED_ARCHIVE,
    config: Path = EXAMPLE_DIR / "cascadia_homing.yaml",
) -> list[str]:
    """Why the run cannot start on this machine; empty when it can.

    Checks only what an install or checkout can get wrong, so that the failure
    names the fix. The pymdp version check imports ``geo_infer_act`` and runs
    only after every package is present.
    """
    problems: list[str] = []
    if python_version[:2] < MINIMUM_PYTHON:
        found = ".".join(map(str, python_version))
        problems.append(
            f"Python {found} is too old; this example needs "
            f"{'.'.join(map(str, MINIMUM_PYTHON))} or newer"
        )
    missing = []
    for module, distribution in REQUIRED_IMPORTS:
        try:
            present = find_spec(module) is not None
        except (ImportError, ValueError):
            present = False
        if not present:
            missing.append(f"missing Python package {module!r} ({distribution})")
    problems.extend(missing)
    if missing:
        problems.append(
            f"install it with `{INSTALL_COMMAND}` and run with `uv run --no-sync`"
        )
    else:
        try:
            adapter = importlib.import_module("geo_infer_act.utils.pymdp_adapter")
            adapter.validate_pymdp_version()
        except importlib.metadata.PackageNotFoundError:
            problems.append("inferactively-pymdp is not installed as a distribution")
        except (ImportError, RuntimeError) as error:
            problems.append(f"{error}; reinstall with `{INSTALL_COMMAND}`")
    if not config.is_file():
        problems.append(f"missing example config {config.name}; is the clone complete?")
    if not zipfile.is_zipfile(archive):
        problems.append(
            f"retained archive {archive.name} is missing or not a zip file; "
            "re-clone the repository"
        )
    return problems


def output_problems(output: Path) -> list[str]:
    """Why ``output`` cannot be created and written; empty when it can."""
    try:
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=output):
            pass
    except OSError as error:
        return [f"cannot write to the output directory {output}: {error}"]
    return []


def reference_event_problems(
    summary: dict[str, Any], fixtures_fresh: bool
) -> list[str]:
    """Differences between a run summary and the documented reference run."""
    problems: list[str] = []
    if not fixtures_fresh:
        problems.append("committed fixtures are stale against the compiled model")
    for key, expected in EXPECTED_EVENTS.items():
        if summary.get(key) != expected:
            problems.append(f"{key} is {summary.get(key)!r}, expected {expected}")
    if summary.get("prior_light_cone_violations") != []:
        problems.append(
            f"light-cone violations: {summary.get('prior_light_cone_violations')!r}"
        )
    gap = summary.get("max_pymdp_identity_gap")
    if not isinstance(gap, (int, float)) or not 0 <= gap < IDENTITY_GAP_LIMIT:
        problems.append(f"pymdp identity gap {gap!r} is not below {IDENTITY_GAP_LIMIT}")
    return problems


def gnn_provenance_problems(
    export_record: Mapping[str, Any] | None, pin_path: Path | None = None
) -> list[str]:
    """Why a GNN export record does not match the repository's GNN pin.

    The ``gnn_provenance`` stage calls this with the committed export record.
    It delegates to ``cascadia_homing.gnn_pin_problems`` (imported here, after
    preflight) so there is one definition of "matches the pin". ``pin_path``
    defaults to ``.github/gnn-pair.json`` under the repository root.
    """
    import cascadia_homing

    return cascadia_homing.gnn_pin_problems(export_record, pin_path)


def figure_problems(figures: Path) -> list[str]:
    """Required figure files that are missing or empty."""
    return [
        f"missing or empty figure {name}"
        for name in REQUIRED_FIGURES
        if not (figures / name).is_file() or (figures / name).stat().st_size == 0
    ]


def extract_retained(destination: Path) -> Path:
    """Unpack the retained archive into a new directory; return the edition path.

    An earlier extraction is replaced, but only a directory this check made (it
    holds the marker, or holds nothing besides the edition): a ``retained/``
    folder that belongs to someone else is never deleted.
    """
    if destination.exists():
        names = {entry.name for entry in destination.iterdir()}
        if names and not names <= {RETAINED_EDITION, RETAINED_MARKER}:
            raise ValueError(
                f"{destination} already exists and was not made by this check; "
                "move it away or choose another --output"
            )
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    (destination / RETAINED_MARKER).write_text("", encoding="utf-8")
    with zipfile.ZipFile(RETAINED_ARCHIVE) as archive:
        archive.extractall(destination)
    return destination / RETAINED_EDITION


def clear_previous_run(output: Path) -> None:
    """Remove what an earlier run left that a new run could be mistaken for.

    ``cascadia_homing.run`` writes the run manifest last and the dashboard needs
    it, so a failed run leaves no loadable run directory, and a failed dashboard
    build leaves no dashboard from an older run. Figures go too: a run without
    figures must not show an earlier run's pictures.
    """
    with contextlib.suppress(OSError):  # an unwritable output is a preflight problem
        (output / DASHBOARD_NAME).unlink(missing_ok=True)
        (output / "homing" / MANIFEST_NAME).unlink(missing_ok=True)
        shutil.rmtree(output / "homing" / "figures", ignore_errors=True)


def build_dashboard_page(output: Path, stages: Sequence[Mapping[str, Any]]) -> Path:
    """Write ``OUTPUT/dashboard.html`` from ``OUTPUT/homing`` and the stage records."""
    import homeward_dashboard

    return homeward_dashboard.build_dashboard(
        output / "homing", output / DASHBOARD_NAME, checks=stages
    )


def exit_status(stages: Sequence[Mapping[str, Any]]) -> int:
    """0 when every stage passed, 2 when ``preflight`` failed, else 1."""
    if all(item["passed"] for item in stages):
        return EXIT_PASSED
    if stages and stages[0]["stage"] == "preflight" and not stages[0]["passed"]:
        return EXIT_NOT_READY
    return EXIT_STAGE_FAILED


def serve_command(output: Path) -> str:
    """A copy-paste command that serves ``output`` with the interpreter now running."""
    return shlex.join(
        [sys.executable, str(SCRIPT), "--output", str(output), "--serve-only"]
    )


def next_steps(stages: Sequence[Mapping[str, Any]], output: Path) -> list[str]:
    """What to do after this run, as sentences with exact commands and paths."""
    failed = [item["stage"] for item in stages if not item["passed"]]
    steps: list[str] = []
    if failed[:1] == ["preflight"]:
        steps.append(
            f"fix the preflight problems above (install with `{INSTALL_COMMAND}`), "
            "then run this check again; nothing else ran"
        )
        return steps
    steps.extend(
        f"{name}: {STAGE_HINTS[name]}" for name in failed if name in STAGE_HINTS
    )
    if "dashboard" not in failed:
        page = output / DASHBOARD_NAME
        steps.append(
            f"open {page} in a browser (the page needs no network), or serve it on "
            f"127.0.0.1 with `{serve_command(output)}`"
        )
    steps.append(
        f"read the run's numbers in {output / 'homing' / 'summary.json'}"
        if not failed
        else f"the stage records are in {output / REPORT_NAME}; report them as they are"
    )
    return steps


def run_check(output: Path, *, figures: bool = True) -> dict[str, Any]:
    """Run every stage into ``output``; return the report."""
    stages: list[dict[str, Any]] = []
    state: dict[str, Any] = {}
    clear_previous_run(output)

    def stage(name: str, body: Callable[[], list[str]]) -> None:
        started = time.perf_counter()
        try:
            problems = body()
        except Exception as error:  # report the failure and keep going
            problems = [f"{type(error).__name__}: {error}"]
        stages.append(
            {
                "stage": name,
                "passed": not problems,
                "problems": problems,
                "seconds": round(time.perf_counter() - started, 2),
            }
        )

    def preflight() -> list[str]:
        return [*preflight_problems(), *output_problems(output)]

    def homing() -> list[str]:
        import cascadia_homing

        state["manifest"] = cascadia_homing.run(
            cascadia_homing.DEFAULT_CONFIG, output / "homing", figures=figures
        )
        return []

    def reference_events() -> list[str]:
        manifest = state["manifest"]
        return reference_event_problems(
            manifest["summary"], bool(manifest["fixtures_fresh"])
        )

    def gnn_provenance() -> list[str]:
        return gnn_provenance_problems(state["manifest"].get("gnn_export"))

    def figure_files() -> list[str]:
        folder = output / "homing" / "figures"
        state["optional"] = [
            name for name in OPTIONAL_FIGURES if (folder / name).is_file()
        ]
        state["optional_missing"] = [
            name for name in OPTIONAL_FIGURES if name not in state["optional"]
        ]
        return figure_problems(folder)

    def retained_study() -> list[str]:
        import validate_study

        edition = extract_retained(output / "retained")
        return list(validate_study.validate_study(edition))

    def dashboard() -> list[str]:
        try:
            state["dashboard"] = build_dashboard_page(
                output, [dict(item) for item in stages]
            )
        except (OSError, ValueError, KeyError) as error:
            return [f"dashboard not built: {type(error).__name__}: {error}"]
        return []

    stage("preflight", preflight)
    if stages[-1]["passed"]:
        stage("homing", homing)
        if stages[-1]["passed"]:
            stage("reference_events", reference_events)
            stage("gnn_provenance", gnn_provenance)
            if figures:
                stage("figures", figure_files)
        stage("retained_study", retained_study)
        stage("dashboard", dashboard)
    report = {
        "schema_version": REPORT_SCHEMA,
        "passed": all(item["passed"] for item in stages),
        "exit_code": exit_status(stages),
        "output": str(output),
        "dashboard": str(state["dashboard"]) if "dashboard" in state else None,
        "optional_files_present": state.get("optional", []),
        "optional_files_missing": state.get("optional_missing", []),
        "stages": stages,
        "next_steps": next_steps(stages, output),
    }
    try:
        (output / REPORT_NAME).write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        report["report_written"] = True
    except OSError:
        report["report_written"] = False
    return report


def render(report: dict[str, Any]) -> str:
    """A short human-readable table of the report."""
    lines = [
        f"{'PASS' if item['passed'] else 'FAIL'}  {item['stage']:<18} {item['seconds']:>7.2f}s"
        for item in report["stages"]
    ]
    for item in report["stages"]:
        lines.extend(f"      - {problem}" for problem in item["problems"])
    lines.extend(
        f"note: optional {name} was not made (it needs ffmpeg on PATH); "
        "nothing else depends on it"
        for name in report.get("optional_files_missing", [])
    )
    if report.get("dashboard"):
        lines.append(f"dashboard at {report['dashboard']}")
    where = (
        f"report at {report['output']}/{REPORT_NAME}"
        if report.get("report_written")
        else "report not written"
    )
    lines.append(f"{'PASSED' if report['passed'] else 'FAILED'}: {where}")
    if report.get("next_steps"):
        lines.append("next steps:")
        lines.extend(f"  - {step}" for step in report["next_steps"])
    return "\n".join(lines)


class ServeError(RuntimeError):
    """The dashboard cannot be served; the message says why and what to change."""


class DashboardHandler(http.server.SimpleHTTPRequestHandler):
    """Serves the files of one directory, read only, to the loopback name it listens on.

    It refuses a ``Host`` header other than this server's own address (421, so a
    web page on another name cannot read the run through DNS rebinding), a path
    that resolves, through symlinks or not, outside the directory (404), a
    directory listing (404) and a path with a NUL byte (400). ``/`` answers with
    a redirect to the dashboard. Only GET and HEAD exist; every other method is
    answered 501 by the base class.
    """

    def send_head(self) -> Any:
        port = self.server.server_port  # type: ignore[attr-defined]
        host = self.headers.get("Host")
        allowed = {f"{LOOPBACK_HOST}:{port}", f"localhost:{port}"}
        if host is not None and host.lower() not in allowed:
            self.send_error(421, "Misdirected Request")
            return None
        if self.path.split("?", 1)[0].split("#", 1)[0] == "/":
            self.send_response(302)
            self.send_header("Location", f"/{DASHBOARD_NAME}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        try:
            root = Path(self.directory).resolve()
            target = Path(self.translate_path(self.path)).resolve()
        except (OSError, ValueError):
            self.send_error(400, "Bad request path")
            return None
        if (root != target and root not in target.parents) or target.is_dir():
            self.send_error(404, "File not found")
            return None
        return super().send_head()


def bind_server(output: Path, port: int) -> http.server.ThreadingHTTPServer:
    """Reserve ``port`` on the loopback interface for a server of ``output``.

    The socket is bound and listens at once, so a busy port fails here, before
    any stage runs, and no second process can take the port while the stages
    run. A connection made before :func:`serve` starts waits in the backlog. The
    host is a constant: this function has no way to bind another interface.
    """
    handler = functools.partial(DashboardHandler, directory=str(output))
    server = http.server.ThreadingHTTPServer(
        (LOOPBACK_HOST, port), handler, bind_and_activate=False
    )
    try:
        server.server_bind()
        server.server_activate()
    except OSError as error:
        server.server_close()
        if error.errno == errno.EADDRINUSE:
            raise ServeError(
                f"port {port} on {LOOPBACK_HOST} is already in use; stop the program "
                "using it, or pass --port with a free port (--port 0 lets the "
                "system choose one)"
            ) from error
        raise ServeError(
            f"cannot bind {LOOPBACK_HOST}:{port}: {error.strerror or error}"
        ) from error
    return server


def served_url(server: http.server.HTTPServer) -> str:
    """The exact address of the dashboard on a bound server."""
    return f"http://{LOOPBACK_HOST}:{server.server_port}/{DASHBOARD_NAME}"


def open_in_browser(url: str) -> bool:
    """Ask the default browser to open ``url``; ``False`` when it cannot. Never raises."""
    try:
        return bool(webbrowser.open(url))
    except Exception as error:  # a missing browser must never fail the run
        LOGGER.info("could not open a browser: %s", error)
        return False


def _open_and_report(url: str) -> None:
    opened = open_in_browser(url)
    print(
        f"opened {url} in the default browser"
        if opened
        else f"no browser could be opened here; open {url} yourself",
        flush=True,
    )


def _shutdown_when_set(server: http.server.HTTPServer, stop: threading.Event) -> None:
    stop.wait()
    server.shutdown()


def serve(
    server: http.server.ThreadingHTTPServer,
    *,
    announce: Callable[[], None] | None = None,
    open_url: str | None = None,
    stop: threading.Event | None = None,
) -> None:
    """Serve a bound ``server`` until KeyboardInterrupt, or until ``stop`` is set.

    ``announce`` runs once the server is listening. The browser is asked from
    a daemon thread so that a launcher that never returns cannot block serving.
    """
    try:
        if announce is not None:
            announce()
        if open_url is not None:
            threading.Thread(
                target=_open_and_report, args=(open_url,), daemon=True
            ).start()
        if stop is not None:
            threading.Thread(
                target=_shutdown_when_set, args=(server, stop), daemon=True
            ).start()
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


@contextlib.contextmanager
def signals_as_interrupt() -> Iterator[None]:
    """Treat SIGINT and SIGTERM as one clean stop while serving.

    ``kill PID`` and Ctrl-C then end the server the same way, even when the
    process was started with SIGINT ignored, as shells do for background jobs.
    Only the main thread can install handlers; elsewhere this does nothing.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def interrupt(signum: int, frame: Any) -> None:
        raise KeyboardInterrupt

    previous = {
        number: signal.signal(number, interrupt)
        for number in (signal.SIGINT, signal.SIGTERM)
    }
    try:
        yield
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


def write_pid_file(output: Path) -> Path | None:
    """Record this process's id in ``OUTPUT/server.pid``; ``None`` if it cannot."""
    path = output / PID_FILE_NAME
    try:
        path.write_text(f"{os.getpid()}\n", encoding="utf-8")
    except OSError as error:
        print(f"warning: cannot write {path}: {error}", file=sys.stderr, flush=True)
        return None
    return path


def remove_pid_file(path: Path | None) -> None:
    """Delete the pid file when it still names this process."""
    if path is None:
        return
    with contextlib.suppress(OSError):
        if path.read_text(encoding="utf-8").strip() == str(os.getpid()):
            path.unlink()


def saved_report(output: Path) -> dict[str, Any]:
    """The report an earlier run left in ``output``, for ``--serve-only``."""
    try:
        saved = json.loads((output / REPORT_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    code = saved.get("exit_code")
    return {
        "schema_version": REPORT_SCHEMA,
        "passed": saved.get("passed"),
        "exit_code": code if code in (EXIT_PASSED, EXIT_STAGE_FAILED) else EXIT_PASSED,
        "output": str(output),
        "dashboard": str(output / DASHBOARD_NAME),
        "stages": saved.get("stages", []),
        "next_steps": saved.get("next_steps", []),
    }


def json_payload(
    report: Mapping[str, Any], server: Mapping[str, Any] | None
) -> dict[str, Any]:
    """The object ``--json`` prints; ``server`` is ``None`` unless a server is running."""
    return {
        "schema_version": report["schema_version"],
        "passed": report["passed"],
        "exit_code": report["exit_code"],
        "output": report["output"],
        "dashboard": report["dashboard"],
        "dashboard_url": None if server is None else server["url"],
        "server": server,
        "stages": report["stages"],
        "next_steps": report["next_steps"],
    }


def finish(
    report: Mapping[str, Any],
    server: http.server.ThreadingHTTPServer | None,
    args: argparse.Namespace,
    *,
    stop: threading.Event | None = None,
) -> int:
    """Print the JSON line and serve when asked; return the exit status.

    A server runs until interrupted, or until ``stop`` is set (for callers that
    are not the main thread). The exit status is the report's, not the server's.
    """
    output = Path(report["output"])
    code = int(report["exit_code"])
    if server is not None and report["dashboard"] is None:
        print("not serving: no dashboard was built", file=sys.stderr, flush=True)
        server = None
    if server is None:
        if args.json:
            print(json.dumps(json_payload(report, None), allow_nan=False), flush=True)
        return code
    url = served_url(server)
    pid_file = write_pid_file(output)
    info = {
        "host": LOOPBACK_HOST,
        "port": server.server_port,
        "url": url,
        "pid": os.getpid(),
        "pid_file": None if pid_file is None else str(pid_file),
    }

    def announce() -> None:
        print(f"dashboard URL: {url}", flush=True)
        print(
            f"{READY_PREFIX} serving {output} on {LOOPBACK_HOST}:{info['port']} "
            f"(pid {info['pid']}); stop with Ctrl-C or `kill {info['pid']}`",
            flush=True,
        )
        if args.json:
            print(json.dumps(json_payload(report, info), allow_nan=False), flush=True)

    try:
        with signals_as_interrupt():
            serve(
                server,
                announce=announce,
                open_url=url if args.open else None,
                stop=stop,
            )
    finally:
        remove_pid_file(pid_file)
    print(f"STOPPED: server on {LOOPBACK_HOST}:{info['port']} closed", flush=True)
    return code


def port_number(text: str) -> int:
    """An ``argparse`` type for ``--port``: an integer from 0 to 65535."""
    try:
        port = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a port number") from None
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError(f"{port} is outside 0-65535")
    return port


def build_parser() -> argparse.ArgumentParser:
    """The command-line parser. There is no option to choose the server's host."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=default_output(),
        help="directory for outputs (default: system temp)",
    )
    parser.add_argument(
        "--no-figures", action="store_true", help="skip figure generation and its check"
    )
    serving = parser.add_mutually_exclusive_group()
    serving.add_argument(
        "--serve",
        action="store_true",
        help=f"after the stages, serve OUTPUT on {LOOPBACK_HOST} until interrupted",
    )
    serving.add_argument(
        "--serve-only",
        action="store_true",
        help="serve the dashboard of an earlier run in OUTPUT; run no stage",
    )
    parser.add_argument(
        "--port",
        type=port_number,
        default=None,
        help=f"server port (default {DEFAULT_PORT}; 0 lets the system choose)",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="also open the URL in the default browser (implies --serve)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print one JSON object as the last line of standard output",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    serving = args.serve or args.serve_only or args.open
    if args.port is not None and not serving:
        parser.error("--port needs --serve, --serve-only or --open")
    output: Path = args.output.resolve()
    server: http.server.ThreadingHTTPServer | None = None
    if serving:
        port = DEFAULT_PORT if args.port is None else args.port
        try:
            if args.serve_only and not (output / DASHBOARD_NAME).is_file():
                raise ServeError(
                    f"{output / DASHBOARD_NAME} does not exist; run this script "
                    f"with --output {shlex.quote(str(output))} first"
                )
            server = bind_server(output, port)
        except ServeError as error:
            print(f"error: {error}", file=sys.stderr, flush=True)
            return EXIT_NOT_READY
    try:
        if args.serve_only:
            report = saved_report(output)
        else:
            report = run_check(output, figures=not args.no_figures)
            print(render(report), flush=True)
        return finish(report, server, args)
    finally:
        if server is not None:
            server.server_close()


if __name__ == "__main__":
    raise SystemExit(main())
