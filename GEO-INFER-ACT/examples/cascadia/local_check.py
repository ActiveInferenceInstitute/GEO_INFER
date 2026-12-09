#!/usr/bin/env python3
# How to run: uv run python GEO-INFER-ACT/examples/cascadia/local_check.py
"""One-command local check of the Cascadia river-homing example ("Homeward").

Runs the example from its committed, digest-checked fixtures, compares the
reference run with the events documented in ``docs/cascadia_river_homing.md``,
and re-validates the retained 2026-10-12 seed-study edition. No network, no
GNN checkout and no Lean toolchain is needed.

Stages:

0. ``preflight``: the Python version, the third-party packages, the exact
   pymdp version, the retained archive and a writable output directory. A
   missing dependency stops here with the one command that installs it, not
   with an import traceback;
1. ``homing``: ``cascadia_homing.run`` (compile, GNN source, pymdp closed loop,
   analysis, figures) with the configured process seed 7;
2. ``reference_events``: the fish enters Rowdy Creek at step 23 and reaches home
   at step 26, the Lean-proved lower bound is 13 steps, the prior light cone has
   no violation, and pymdp's identity gap stays below 1e-5;
3. ``figures``: the context map, typed network, belief snapshots, free-energy
   trace, EFE decomposition, light cone and belief GIF exist and are non-empty
   (the MP4 needs ``ffmpeg`` and is reported as optional);
4. ``retained_study``: ``validate_study`` re-hashes the retained archive and
   rechecks its ordered grid and summaries. This is custody and summary
   consistency, not a fresh replay or a native proof.

The exit status is 0 only when every stage passes. A JSON report is written to
``OUTPUT/local_check.json``.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import importlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
from typing import Any
import zipfile

EXAMPLE_DIR = Path(__file__).resolve().parent
RETAINED_ARCHIVE = EXAMPLE_DIR / "data" / "cascadia_seed_study_20261012.zip"
RETAINED_EDITION = "cascadia_seed_study_20261012_final"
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


def figure_problems(figures: Path) -> list[str]:
    """Required figure files that are missing or empty."""
    return [
        f"missing or empty figure {name}"
        for name in REQUIRED_FIGURES
        if not (figures / name).is_file() or (figures / name).stat().st_size == 0
    ]


def extract_retained(destination: Path) -> Path:
    """Unpack the retained archive into a new directory; return the edition path."""
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    with zipfile.ZipFile(RETAINED_ARCHIVE) as archive:
        archive.extractall(destination)
    return destination / RETAINED_EDITION


def run_check(output: Path, *, figures: bool = True) -> dict[str, Any]:
    """Run every stage into ``output``; return the report."""
    stages: list[dict[str, Any]] = []
    state: dict[str, Any] = {}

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

    def figure_files() -> list[str]:
        folder = output / "homing" / "figures"
        state["optional"] = [
            name for name in OPTIONAL_FIGURES if (folder / name).is_file()
        ]
        return figure_problems(folder)

    def retained_study() -> list[str]:
        import validate_study

        edition = extract_retained(output / "retained")
        return list(validate_study.validate_study(edition))

    stage("preflight", preflight)
    if stages[-1]["passed"]:
        stage("homing", homing)
        if stages[-1]["passed"]:
            stage("reference_events", reference_events)
            if figures:
                stage("figures", figure_files)
        stage("retained_study", retained_study)
    report = {
        "schema_version": "geo-infer-act/cascadia-local-check/1",
        "passed": all(item["passed"] for item in stages),
        "output": str(output),
        "optional_files_present": state.get("optional", []),
        "stages": stages,
    }
    try:
        (output / "local_check.json").write_text(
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
    where = (
        f"report at {report['output']}/local_check.json"
        if report.get("report_written")
        else "report not written"
    )
    lines.append(f"{'PASSED' if report['passed'] else 'FAILED'}: {where}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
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
    args = parser.parse_args(argv)
    report = run_check(args.output, figures=not args.no_figures)
    print(render(report))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
