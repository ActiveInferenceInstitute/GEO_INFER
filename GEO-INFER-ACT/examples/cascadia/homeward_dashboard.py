# /// script
# requires-python = ">=3.11"
# dependencies = ["h3>=4.5.0,<5"]
# ///
# How to run: uv run python GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py RUN_DIR --output dashboard.html
"""Results dashboard for a finished Cascadia ("Homeward") run.

``RUN_DIR`` is the directory ``cascadia_homing.run`` writes (``closed_loop.json``,
``diagnostics.json``, ``summary.json``, ``domain.json``, ``run_manifest.json``,
``smith_river_homing.gnn.md`` and ``figures/``). The page is one offline HTML
file: the template ``homeward_dashboard.html`` with the projected run embedded
as JSON. It needs no network, no script or style from elsewhere, and works from
``file://``.

The functions below are pure projections of the run files into JSON-safe
dictionaries. Historical comparisons use digest-bound archives. The page
labels :data:`REFERENCE_RUN` values as reference expectations. Non-finite numbers become ``null``. Two builds
from the same run directory are byte-identical: the page carries no clock,
and the dashboard file is left out of its own file listing.

The page re-derives what can be re-derived from the saved files (the prior
light cone, the home lower bound, file and source digests). It does not rerun
the model and does not check the Lean proof.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
from fractions import Fraction
import hashlib
import importlib.util
import json
import logging
import math
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any
from collections.abc import Mapping, Sequence
from urllib.parse import quote

import h3


def _adjacent(name: str) -> Any:
    """Load packaged siblings even under python -I or spec_from_file_location."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(name + ".py")
    )
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


evidence = _adjacent("homeward_evidence")
homeward_views = _adjacent("homeward_views")
LOGGER = logging.getLogger(__name__)

SCHEMA = "geo-infer-act/homeward-dashboard/1"
EXAMPLE_DIR = Path(__file__).resolve().parent
TEMPLATE_PATH = EXAMPLE_DIR / "homeward_dashboard.html"
PLACEHOLDER = "__HOMEWARD_DATA__"
DEFAULT_STUDY_SUMMARY = (
    EXAMPLE_DIR / "data" / "cascadia_seed_study_20261012_summary.json"
)

RUN_FILES = (
    "closed_loop.json",
    "diagnostics.json",
    "summary.json",
    "domain.json",
    "run_manifest.json",
    "smith_river_homing.gnn.md",
)
GNN_SOURCE_NAME = "smith_river_homing.gnn.md"
MANIFEST_NAME = "run_manifest.json"

# The documented reference run: process seed 7, agent seed 0, the configured 48
# steps. It mirrors ``local_check.EXPECTED_EVENTS`` and
# ``docs/cascadia_river_homing.md``; AGENTS.md says to change all of them
# together and only for a stated model change. The page shows these values as
# an expected-value comparison, never as run results.
REFERENCE_RUN: dict[str, Any] = {
    "process_seed": 7,
    "agent_seed": 0,
    "steps": 48,
    "step_seconds": 21600,
    "start": "2026-10-01T00:00:00+00:00",
    "state": "88281c3663fffff",
    "config_sha256": "fb812f509d86b0b3c8c7d7da981a2f1e2166255be142f31466a1f0c7bcc38c60",
    "artifact_canonical_sha256": "50810e9083d63492e51f923f7c36f2622160033e9d2d8dfafb08bee523fa870c",
    "events": {
        "entered_natal_step": 23,
        "reached_home_step": 26,
        "home_lower_bound_steps": 13,
    },
}
# The documented bound on pymdp's gap from the exact risk-plus-ambiguity identity.
IDENTITY_GAP_LIMIT = 1e-5
# Embed the run's PNG figures only while the finished page stays below this size.
EMBED_BUDGET_BYTES = 6_000_000
FILE_LIMIT = 500

LANDMARK_KEYS = (
    "sea",
    "outlet",
    "decoy_confluence",
    "natal_confluence",
    "home",
)
FIGURE_CAPTIONS = {
    "cascadia_context.png": "Regional context: the study window within the Cascadia watersheds.",
    "smith_river_network.png": "The typed H3 network with its habitat and odor fields.",
    "belief_snapshots.png": "The fish's belief and true position at selected steps.",
    "free_energy_trace.png": "Free energy and the chosen action at every step.",
    "efe_decomposition.png": "Risk, ambiguity and expected free energy for each action.",
    "light_cone.png": "Cells the prior may reach at each step, against the belief.",
}

# What each seed-study condition changes, in the words of
# ``geo_infer_act.models.river_homing_study.condition_parameters``. The
# ``parameter`` is the RiverHomingParameters field the condition replaces; a test
# recomputes it from that function, so the notes cannot drift from the code.
CONDITION_NOTES: dict[str, dict[str, str | None]] = {
    "reference": {
        "parameter": None,
        "changes": "Nothing",
        "summary": (
            "The model as specified: the habit prior E favours upstream, and "
            "the reported odor depends on the true odor."
        ),
    },
    "uniform_habit": {
        "parameter": "habit",
        "changes": "E, the habit prior over actions",
        "summary": (
            "All four actions get habit prior 1/4, so the fish has no built-in "
            "preference for swimming upstream. Cues, movement and preferences "
            "are unchanged."
        ),
    },
    "uninformative_odor": {
        "parameter": "odor_likelihood",
        "changes": "The odor likelihood inside A",
        "summary": (
            "Every true odor reports none, faint and strong with probability "
            "1/2, 1/4 and 1/4, so the odor reading says nothing about where "
            "the fish is. The habitat reading, movement and preferences are "
            "unchanged."
        ),
    },
}

MAP_UNITS_PER_DEGREE = 10_000.0
MAP_PADDING = 8.0


class DashboardError(ValueError):
    """The run files cannot be projected into a dashboard."""


class MissingRunFileError(FileNotFoundError):
    """A file the dashboard needs is absent; the message names it."""


# --------------------------------------------------------------------------- #
# Generic helpers
# --------------------------------------------------------------------------- #


def json_safe(value: Any) -> Any:
    """Return ``value`` with non-finite floats replaced by ``None``.

    Tuples become lists and mapping keys become strings, so the result always
    serialises with ``allow_nan=False``.
    """
    if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    raise DashboardError(f"Cannot serialise a {type(value).__name__} value")


def sha256_file(path: Path) -> str:
    """Return the lowercase SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    """Return the lowercase SHA-256 of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def strip_scheme(url: str) -> str:
    """Drop ``scheme://`` so the page carries no URL, only a readable source name."""
    return re.sub(r"^[A-Za-z][A-Za-z0-9+.-]*://", "", url)


def number(value: Any) -> float | None:
    """Return a finite float, or ``None`` for anything else."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def short(digest: str | None, length: int = 12) -> str | None:
    """Abbreviate a digest or revision for display."""
    return None if digest is None else str(digest)[:length]


# --------------------------------------------------------------------------- #
# Reading the run
# --------------------------------------------------------------------------- #


class RunData:
    """The parsed files of one run directory."""

    def __init__(
        self,
        directory: Path,
        closed_loop: Mapping[str, Any],
        diagnostics: Sequence[Mapping[str, Any]],
        summary: Mapping[str, Any],
        domain: Mapping[str, Any],
        manifest: Mapping[str, Any],
        gnn_source: str,
    ) -> None:
        self.directory = directory
        self.closed_loop = closed_loop
        self.diagnostics = diagnostics
        self.summary = summary
        self.domain = domain
        self.manifest = manifest
        self.gnn_source = gnn_source


def read_json_file(path: Path, *, kind: type) -> Any:
    """Read a JSON file; name the file when it is missing or malformed."""
    if not path.is_file():
        raise MissingRunFileError(f"Cascadia run file is missing: {path.name} ({path})")
    try:
        data = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=evidence.unique_object
        )
    except (OSError, ValueError) as error:
        raise DashboardError(f"{path.name} is not readable JSON: {error}") from error
    if not isinstance(data, kind):
        raise DashboardError(
            f"{path.name} must hold a JSON {kind.__name__}, got {type(data).__name__}"
        )
    return data


def require(mapping: Mapping[str, Any], keys: Sequence[str], where: str) -> None:
    """Raise a ``DashboardError`` naming ``where`` when a key is absent."""
    absent = [key for key in keys if key not in mapping]
    if absent:
        raise DashboardError(f"{where} lacks {', '.join(absent)}")


def load_run(run_dir: Path) -> RunData:
    """Read and structurally check every file the dashboard needs."""
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise MissingRunFileError(f"Cascadia run directory does not exist: {run_dir}")
    for name in RUN_FILES:
        if (run_dir / name).is_symlink():
            raise DashboardError(f"Run input is a symbolic link: {name}")
    closed_loop = read_json_file(run_dir / "closed_loop.json", kind=dict)
    diagnostics = read_json_file(run_dir / "diagnostics.json", kind=list)
    summary = read_json_file(run_dir / "summary.json", kind=dict)
    domain = read_json_file(run_dir / "domain.json", kind=dict)
    manifest = read_json_file(run_dir / "run_manifest.json", kind=dict)
    source_path = run_dir / GNN_SOURCE_NAME
    if not source_path.is_file():
        raise MissingRunFileError(
            f"Cascadia run file is missing: {GNN_SOURCE_NAME} ({source_path})"
        )
    try:
        gnn_source = source_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise DashboardError(f"{GNN_SOURCE_NAME} is not readable: {error}") from error
    require(closed_loop, ("trace", "true_states", "process_seed"), "closed_loop.json")
    require(closed_loop["trace"], ("steps", "state_ids"), "closed_loop.json trace")
    require(
        domain, ("network", "landmarks", "exact", "observation_labels"), "domain.json"
    )
    require(domain["network"], ("cells",), "domain.json network")
    require(summary, ("steps", "home_lower_bound_steps"), "summary.json")
    require(manifest, ("versions", "summary"), "run_manifest.json")
    if not diagnostics or not closed_loop["trace"]["steps"]:
        raise DashboardError("closed_loop.json or diagnostics.json holds no steps")
    return RunData(
        run_dir, closed_loop, diagnostics, summary, domain, manifest, gnn_source
    )


# --------------------------------------------------------------------------- #
# Network: typed cells, real H3 boundaries, light-cone depth
# --------------------------------------------------------------------------- #


def fraction_support(texts: Sequence[str]) -> list[int]:
    """Indices of the strictly positive entries of exact fraction strings."""
    return [index for index, text in enumerate(texts) if Fraction(text) > 0]


def cone_depths(
    cells: Sequence[Mapping[str, Any]], sources: Sequence[int]
) -> list[int | None]:
    """Fewest steps from ``sources`` to each cell along identity and the relations.

    This is the cell-level light cone: a cell is in the prior's reach at step
    ``t`` exactly when its depth is at most ``t``. ``None`` marks unreachable.
    """
    index = {cell["cell"]: position for position, cell in enumerate(cells)}
    moves: list[set[int]] = [set() for _ in cells]
    for position, cell in enumerate(cells):
        for relation in ("successor", "upstream", "side"):
            target = cell.get(relation)
            if target is not None:
                moves[position].add(index[target])
    depth: list[int | None] = [None] * len(cells)
    frontier = list(dict.fromkeys(sources))
    for source in frontier:
        depth[source] = 0
    step = 0
    while frontier:
        step += 1
        following: list[int] = []
        for position in frontier:
            for target in sorted(moves[position]):
                if depth[target] is None:
                    depth[target] = step
                    following.append(target)
        frontier = following
    return depth


def project_network(domain: Mapping[str, Any]) -> dict[str, Any]:
    """Cells as map polygons from real H3 boundaries, relations, landmarks, cone depth."""
    cells = list(domain["network"]["cells"])
    for cell in cells:
        require(cell, ("cell", "role", "label"), "domain.json network cell")
    exact_prior = domain["exact"]["D"]
    sources = fraction_support(exact_prior)
    depths = cone_depths(cells, sources)
    boundaries = [
        [
            (round(lat, 5), round(lng, 5))
            for lat, lng in h3.cell_to_boundary(item["cell"])
        ]
        for item in cells
    ]
    latitudes = [lat for ring in boundaries for lat, _ in ring]
    longitudes = [lng for ring in boundaries for _, lng in ring]
    lat_min, lat_max = min(latitudes), max(latitudes)
    lng_min, lng_max = min(longitudes), max(longitudes)
    scale_x = math.cos(math.radians((lat_min + lat_max) / 2)) * MAP_UNITS_PER_DEGREE
    scale_y = MAP_UNITS_PER_DEGREE

    def place(lat: float, lng: float) -> tuple[float, float]:
        return (
            round((lng - lng_min) * scale_x + MAP_PADDING, 1),
            round((lat_max - lat) * scale_y + MAP_PADDING, 1),
        )

    index = {item["cell"]: position for position, item in enumerate(cells)}
    hops = domain.get("hop_distance", {})
    habitat = domain.get("habitat", [])
    odor = domain.get("odor", [])
    projected: list[dict[str, Any]] = []
    for position, (item, ring) in enumerate(zip(cells, boundaries)):
        points = [place(lat, lng) for lat, lng in ring]
        projected.append(
            {
                "index": position,
                "cell": item["cell"],
                "role": item["role"],
                "label": item["label"],
                "points": [round(value, 1) for point in points for value in point],
                "center": [
                    round(sum(point[0] for point in points) / len(points), 1),
                    round(sum(point[1] for point in points) / len(points), 1),
                ],
                "depth": depths[position],
                "hops": hops.get(item["cell"]),
                "habitat": habitat[position] if position < len(habitat) else None,
                "odor": odor[position] if position < len(odor) else None,
                "successor": (
                    None if item.get("successor") is None else index[item["successor"]]
                ),
            }
        )
    width = round((lng_max - lng_min) * scale_x + 2 * MAP_PADDING, 1)
    height = round((lat_max - lat_min) * scale_y + 2 * MAP_PADDING, 1)
    return {
        "resolution": domain["network"].get("resolution"),
        "cells": projected,
        "view_box": [0, 0, width, height],
        "edges": [
            [cell["index"], cell["successor"]]
            for cell in projected
            if cell["successor"] is not None
        ],
        "landmarks": project_landmarks(domain, projected),
        "prior_support": sources,
        "home_depth": (
            depths[domain["landmarks"]["home"]["index"]]
            if "home" in domain["landmarks"]
            else None
        ),
        "selection": dict(domain.get("network_selection", {})),
        "denominators": dict(domain.get("denominators", {})),
    }


def project_landmarks(
    domain: Mapping[str, Any], cells: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Named cells with plain labels derived from the network's own cell labels."""
    landmarks = domain["landmarks"]

    def feeder(role: str, target: int) -> str | None:
        return next(
            (
                cell["label"]
                for cell in cells
                if cell["role"] == role and cell["successor"] == target
            ),
            None,
        )

    labels: dict[str, str | None] = {}
    for key in LANDMARK_KEYS:
        if key not in landmarks:
            continue
        position = landmarks[key]["index"]
        label = cells[position]["label"]
        if key == "outlet":
            labels[key] = f"{label} mouth"
        elif key == "decoy_confluence":
            stream = feeder("tributary", position)
            labels[key] = f"{stream} joins" if stream else "tributary joins"
        elif key == "natal_confluence":
            stream = feeder("natal", position)
            labels[key] = f"{stream} joins" if stream else "natal stream joins"
        elif key == "home":
            labels[key] = f"home: upper {label}"
        else:
            labels[key] = label
    return [
        {"key": key, "index": landmarks[key]["index"], "label": text}
        for key, text in labels.items()
        if text is not None
    ]


# --------------------------------------------------------------------------- #
# Steps: belief, evidence and expected-free-energy series
# --------------------------------------------------------------------------- #


def project_steps(run: RunData, network: Mapping[str, Any]) -> dict[str, Any]:
    """Column-oriented per-step series from the trace and its diagnostics."""
    trace_steps = run.closed_loop["trace"]["steps"]
    diagnostics = run.diagnostics
    if len(diagnostics) != len(trace_steps):
        raise DashboardError(
            f"diagnostics.json has {len(diagnostics)} steps but closed_loop.json "
            f"has {len(trace_steps)}"
        )
    state_ids = list(run.closed_loop["trace"]["state_ids"])
    cell_ids = [cell["cell"] for cell in network["cells"]]
    if state_ids != cell_ids:
        raise DashboardError("closed_loop.json state_ids differ from domain.json cells")
    true_states = list(run.closed_loop["true_states"])
    if len(true_states) != len(trace_steps):
        raise DashboardError(
            "closed_loop.json true_states length differs from its steps"
        )
    roles = [cell["role"] for cell in network["cells"]]
    natal = [index for index, role in enumerate(roles) if role == "natal"]
    home = run.domain["landmarks"]["home"]["index"]
    if any(type(i) is not int or not 0 <= i < len(cell_ids) for i in true_states):
        raise DashboardError("closed_loop.json true state out of range")
    posterior = [[float(value) for value in step["posterior"]] for step in trace_steps]
    prior = [[float(value) for value in step["prior"]] for step in trace_steps]
    if any(len(row) != len(cell_ids) for row in prior + posterior):
        raise DashboardError(
            "closed_loop.json distribution length differs from the state carrier"
        )
    policies: list[list[dict[str, Any]]] = []
    for record in diagnostics:
        by_action = {term["action"]: term for term in record["policies"]}
        probabilities = record["policy_posterior"]
        policies.append(
            [
                {
                    "risk": by_action[action]["risk"],
                    "ambiguity": by_action[action]["ambiguity"],
                    "efe": by_action[action]["expected_free_energy"],
                    "probability": probabilities[action],
                    "pragmatic_cost": by_action[action]["pragmatic_cost"],
                    "epistemic_value": by_action[action]["epistemic_value"],
                }
                for action in sorted(by_action)
            ]
        )
    step_seconds = run.domain.get("step_seconds")
    step_hours = number(run.summary.get("step_hours"))
    if step_hours is None and number(step_seconds):
        step_hours = float(step_seconds) / 3600
    return {
        "count": len(trace_steps),
        "step_hours": step_hours,
        "timestamps": [step.get("timestamp") for step in trace_steps],
        "true_state": true_states,
        "observation": [step["observation"] for step in trace_steps],
        "action": [step["action"] for step in trace_steps],
        "map_state": [record["map_state"] for record in diagnostics],
        "posterior": posterior,
        "prior": prior,
        "prior_map_state": [row.index(max(row)) for row in prior],
        "prior_mass_home": [row[home] for row in prior],
        "prior_mass_natal": [sum(row[index] for index in natal) for row in prior],
        "prior_mass_true": [row[s] for row, s in zip(prior, true_states)],
        "prior_entropy": [record["prior_entropy"] for record in diagnostics],
        "surprisal": [
            -math.log(row[s]) if row[s] > 0 else None
            for row, s in zip(posterior, true_states)
        ],
        "brier": [
            math.fsum((p - int(i == s)) ** 2 for i, p in enumerate(row))
            for row, s in zip(posterior, true_states)
        ],
        "mass_home": [row[home] for row in posterior],
        "mass_natal": [sum(row[index] for index in natal) for row in posterior],
        "mass_true": [record["posterior_true_state"] for record in diagnostics],
        "free_energy": [record["free_energy"] for record in diagnostics],
        "posterior_entropy": [record["posterior_entropy"] for record in diagnostics],
        "identity_gap": [record["pymdp_identity_gap"] for record in diagnostics],
        "next_prior": [frame["next_prior"] for frame in trace_steps],
        "backend_scores": [
            frame["backend"]["negative_expected_free_energy"] for frame in trace_steps
        ],
        "policies": policies,
    }


def light_cone_violations(
    steps: Mapping[str, Any], network: Mapping[str, Any]
) -> dict[str, list[int]]:
    """Steps whose prior leaves the cone and steps whose posterior leaves the prior."""
    depths = [cell["depth"] for cell in network["cells"]]
    prior_outside = []
    posterior_outside = []
    for step, (prior, posterior) in enumerate(zip(steps["prior"], steps["posterior"])):
        if any(
            mass > 0 and (depths[index] is None or depths[index] > step)
            for index, mass in enumerate(prior)
        ):
            prior_outside.append(step)
        if any(mass > 0 and prior[index] <= 0 for index, mass in enumerate(posterior)):
            posterior_outside.append(step)
    return {"prior": prior_outside, "posterior": posterior_outside}


# --------------------------------------------------------------------------- #
# Provenance
# --------------------------------------------------------------------------- #


def gnn_identity(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """The GNN tag, revision and pin verdict as the run manifest recorded them.

    ``gnn_export`` is the committed export record the run read; ``gnn_pin`` is
    the verdict ``cascadia_homing`` stored when it compared that record with the
    repository pin. Nothing here reads the repository: a run copied elsewhere
    shows the same identity it was made with. ``state`` is ``match`` or
    ``differs`` when the manifest holds a verdict, else ``unknown``.
    """
    export = manifest.get("gnn_export")
    export = export if isinstance(export, Mapping) else {}
    verdict = manifest.get("gnn_pin")
    verdict = verdict if isinstance(verdict, Mapping) else None
    source = export.get("source_sha256")
    artifact = export.get("artifact_canonical_sha256")
    revision = export.get("gnn_revision") or (verdict or {}).get("export_revision")
    tag = export.get("gnn_tag") or (verdict or {}).get("export_tag")
    if verdict is None or not isinstance(verdict.get("matches"), bool):
        state = "unknown"
    elif (
        verdict["matches"]
        and not verdict.get("problems")
        and export.get("gnn_dirty") is False
        and isinstance(revision, str)
        and re.fullmatch("[a-f0-9]{40}", revision)
        and export.get("gnn_revision")
        == verdict.get("export_revision")
        == verdict.get("revision")
        and isinstance(source, str)
        and re.fullmatch("[a-f0-9]{64}", source)
        and source == manifest.get("gnn_source_sha256")
        and isinstance(artifact, str)
        and re.fullmatch("[a-f0-9]{64}", artifact)
        and artifact == manifest.get("artifact_canonical_sha256")
    ):
        state = "match"
    else:
        state = "differs"
    pin = None
    if verdict is not None and verdict.get("revision"):
        pin = {
            "tag": verdict.get("tag"),
            "revision": verdict.get("revision"),
            "file": verdict.get("pin_file"),
        }
    return {
        "revision": revision,
        "tag": tag,
        "state": state,
        "dirty": bool(export.get("gnn_dirty")),
        "pin": pin,
        "problems": [str(item) for item in (verdict or {}).get("problems") or []],
    }


def project_provenance(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Provenance chips: GNN tag and revision against the pin, versions, digests."""
    gnn = gnn_identity(manifest)
    revision, tag, pin = gnn["revision"], gnn["tag"], gnn["pin"]
    versions = dict(manifest.get("versions") or {})
    flowlines = dict(manifest.get("flowlines") or {})
    if isinstance(flowlines.get("source_url"), str):
        flowlines["source_url"] = strip_scheme(flowlines["source_url"])
    digests = [
        ("config", manifest.get("config_sha256")),
        ("network", manifest.get("network_sha256")),
        ("GNN source", manifest.get("gnn_source_sha256")),
        ("GNN artifact", manifest.get("artifact_canonical_sha256")),
        ("flow lines", flowlines.get("sha256")),
    ]
    if gnn["state"] == "unknown":
        pin_text = "the run manifest holds no pin verdict"
    elif pin is not None:
        pin_text = (
            f"pin {pin.get('tag') or 'untagged'} {pin['revision']} in "
            f"{pin.get('file') or 'the repository'}"
        )
    else:
        pin_text = "the pin file could not be read when the run was made"
    gnn_title = f"export revision {revision or 'not recorded'}; tag {tag or 'none'}; "
    gnn_title += pin_text
    if gnn["problems"]:
        gnn_title += "; " + "; ".join(gnn["problems"])
    chips: list[dict[str, Any]] = [
        {
            "group": "gnn",
            "label": "GNN",
            "value": f"{tag or 'untagged'} {short(revision, 7) or 'revision unknown'}",
            "state": gnn["state"],
            "title": gnn_title,
        }
    ]
    if gnn["dirty"]:
        chips.append(
            {
                "group": "gnn",
                "label": "GNN checkout",
                "value": "uncommitted changes",
                "state": "differs",
                "title": "The GNN checkout had uncommitted changes when it exported.",
            }
        )
    for key, label in (
        ("inferactively-pymdp", "pymdp"),
        ("jax", "JAX"),
        ("h3", "h3"),
        ("numpy", "numpy"),
        ("python", "Python"),
    ):
        chips.append(
            {
                "group": "versions",
                "label": label,
                "value": versions.get(key) or "not recorded",
                "state": None,
                "title": f"{label} version recorded in run_manifest.json",
            }
        )
    config_name = manifest.get("config")
    for label, digest in digests:
        value = short(digest) or "not recorded"
        if label == "config" and isinstance(config_name, str) and digest:
            value = f"{config_name} {value}"
        chips.append(
            {
                "group": "digests",
                "label": label,
                "value": value,
                "state": None,
                "title": f"SHA-256 {digest}"
                if digest
                else f"{label} digest not recorded",
            }
        )
    return {
        "chips": chips,
        "reproduction": manifest.get("reproduction"),
        "gnn": gnn,
        "versions": versions,
        "digests": [{"label": label, "sha256": digest} for label, digest in digests],
        "flowlines": flowlines,
        "config": manifest.get("config"),
    }


# --------------------------------------------------------------------------- #
# Model: the GNN v1 specification
# --------------------------------------------------------------------------- #

_SECTION = re.compile(r"^##\s+(.+?)\s*$")
_DECLARATION = re.compile(r"^\s*([^\s\[\]#=]+)\[([^\]]*)\]\s*(?:#\s*(.*?))?\s*$")
MATRIX_NAMES = ("A", "B", "C", "D", "E")


def gnn_sections(source: str) -> dict[str, list[str]]:
    """Split GNN Markdown into ``## Heading`` sections of non-empty lines."""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in source.splitlines():
        heading = _SECTION.match(line)
        if heading:
            current = heading.group(1)
            sections[current] = []
        elif current is not None and line.strip():
            sections[current].append(line.rstrip())
    return sections


def parse_declaration(line: str) -> dict[str, Any] | None:
    """Parse ``A[12,26,type=float]  # comment`` into name, shape, type and comment."""
    match = _DECLARATION.match(line)
    if not match:
        return None
    shape: list[int] = []
    dtype: str | None = None
    for part in (item.strip() for item in match.group(2).split(",")):
        if part.isdigit():
            shape.append(int(part))
        elif part.startswith("type="):
            dtype = part[5:]
    return {
        "name": match.group(1),
        "shape": shape,
        "dtype": dtype,
        "comment": match.group(3) or "",
    }


def project_model(run: RunData, network: Mapping[str, Any]) -> dict[str, Any]:
    """The GNN specification summary read from the run's rendered source."""
    sections = gnn_sections(run.gnn_source)
    declarations = {
        item["name"]: item
        for item in (
            parse_declaration(line) for line in sections.get("StateSpaceBlock", [])
        )
        if item is not None
    }
    parameters: dict[str, str] = {}
    for line in sections.get("ModelParameters", []):
        key, separator, value = line.partition(":")
        if separator:
            parameters[key.strip()] = value.strip()
    time_text = " ".join(sections.get("Time", []))
    seconds_match = re.search(r"StepSeconds\s*=\s*(\d+)", time_text)
    source_seconds = int(seconds_match.group(1)) if seconds_match else None
    domain = run.domain
    denominators = domain.get("denominators", {})

    def shape_of(name: str) -> list[int]:
        return declarations.get(name, {}).get("shape", [])

    def counted(key: str, name: str, axis: int) -> int | None:
        if parameters.get(key, "").isdigit():
            return int(parameters[key])
        shape = shape_of(name)
        return shape[axis] if len(shape) > axis else None

    counts = {
        "states": counted("num_hidden_states", "A", 1),
        "observations": counted("num_obs", "A", 0),
        "actions": counted("num_actions", "B", 2),
    }
    seconds = (
        source_seconds if source_seconds is not None else domain.get("step_seconds")
    )
    expected = {
        "states": len(network["cells"]),
        "observations": len(domain["observation_labels"]),
        "actions": len(domain.get("action_labels", [])),
    }
    problems = [
        f"{name}: source {counts[name]}, run {expected[name]}"
        for name in expected
        if counts[name] != expected[name]
    ]
    if source_seconds is None or source_seconds != domain.get("step_seconds"):
        problems.append(
            f"step seconds: source {source_seconds}, run {domain.get('step_seconds')}"
        )
    for name in MATRIX_NAMES:
        if name not in declarations:
            problems.append(f"{name} is not declared in StateSpaceBlock")
        elif (
            shape_of(name) != evidence.SHAPES[name]
            or declarations[name]["dtype"] != "float"
        ):
            problems.append(f"{name} must have float shape {evidence.SHAPES[name]}")
    header = next((line for line in run.gnn_source.splitlines() if line.strip()), "")
    version_flags = sections.get("GNNVersionAndFlags", [])
    exact = domain["exact"]
    observation_labels = list(domain["observation_labels"])
    action_labels = list(domain.get("action_labels", []))
    preferences = list(domain.get("C", []))
    habit = list(exact.get("E", []))
    result = {
        "values": evidence.matrix_values(domain),
        "name": (sections.get("ModelName") or [None])[0],
        "format": version_flags[0] if version_flags else None,
        "header": header.lstrip("# ").strip(),
        "source_file": GNN_SOURCE_NAME,
        "source_lines": len(run.gnn_source.splitlines()),
        "counts": counts,
        "step_seconds": seconds,
        "step_hours": (seconds / 3600) if isinstance(seconds, (int, float)) else None,
        "matrices": [
            {
                "name": name,
                "shape": shape_of(name),
                "dtype": declarations.get(name, {}).get("dtype"),
                "meaning": declarations.get(name, {}).get("comment", ""),
                "denominator": denominators.get(name),
            }
            for name in MATRIX_NAMES
        ],
        "preferences": [
            {"label": label, "value": number(value)}
            for label, value in zip(observation_labels, preferences)
        ],
        "habit": [
            {"label": label, "fraction": text, "value": float(Fraction(text))}
            for label, text in zip(action_labels, habit)
        ],
        "observation_labels": observation_labels,
        "action_labels": action_labels,
        "problems": problems,
    }
    problems.extend(evidence.model_problems(run, result))
    result["consistent"] = not problems
    return result


# --------------------------------------------------------------------------- #
# Retained seed study
# --------------------------------------------------------------------------- #


def project_study(
    summary_path: Path | None, *, required: bool
) -> dict[str, Any] | None:
    """The retained seed study exactly as recorded, with its manifest caveats.

    A missing default summary yields ``None`` (the page says so); a summary the
    caller named explicitly must exist.
    """
    if summary_path is None or not Path(summary_path).is_file():
        if required and summary_path is not None:
            raise MissingRunFileError(
                f"Retained study summary is missing: {Path(summary_path).name} "
                f"({summary_path})"
            )
        return None
    summary_path = Path(summary_path)
    rows = read_json_file(summary_path, kind=list)
    if not all(isinstance(row, dict) for row in rows):
        raise DashboardError(f"{summary_path.name} must list one object per condition")
    manifest_path = summary_path.with_name(
        "study_manifest.json"
        if summary_path.name == "summary.json"
        else summary_path.name.replace("_summary.json", "_manifest.json")
    )
    manifest: Mapping[str, Any] = {}
    if manifest_path != summary_path and manifest_path.is_file():
        manifest = read_json_file(manifest_path, kind=dict)
    bound = False
    if summary_path == DEFAULT_STUDY_SUMMARY:
        # No loose sidecar can override the archived evidence used for comparison.
        archive = homeward_views._edition("cascadia_seed_study_20261012")
        if (
            archive["summary.json"] != summary_path.read_bytes()
            or not manifest
            or archive["study_manifest.json"] != manifest_path.read_bytes()
        ):
            raise DashboardError(
                "Retained summary or manifest differs from the checked archive"
            )
        bound = True
    if manifest and (manifest.get("files") or {}).get("summary.json") != sha256_file(
        summary_path
    ):
        raise DashboardError("Study summary differs from the study manifest")
    design = manifest.get("design") or {}
    versions = manifest.get("versions") or {}
    custody = manifest.get("source_custody") or {}
    return {
        "archive_verified": bound,
        "edition": summary_path.parent.name
        if summary_path.name == "summary.json"
        else summary_path.name.replace("_summary.json", ""),
        "summary_file": summary_path.name,
        "manifest_file": manifest_path.name if manifest else None,
        "rows": rows,
        "condition_notes": {
            str(row["condition"]): dict(CONDITION_NOTES[str(row["condition"])])
            for row in rows
            if str(row.get("condition")) in CONDITION_NOTES
        },
        "design": {
            "conditions": design.get("conditions"),
            "seeds": design.get("seeds"),
            "steps": design.get("steps"),
            "agent_seed": design.get("agent_seed"),
        },
        "qualified": manifest.get("qualified"),
        "complete": manifest.get("complete"),
        "native_claim_ready": manifest.get("native_claim_ready"),
        "source_drift": manifest.get("source_drift"),
        "geo_infer_revision": custody.get("geo_infer_revision"),
        "versions": {
            key: versions.get(key)
            for key in ("inferactively-pymdp", "jax", "h3", "numpy", "python")
            if key in versions
        },
    }


# --------------------------------------------------------------------------- #
# Files and figures
# --------------------------------------------------------------------------- #


def project_files(
    run_dir: Path, manifest: Mapping[str, Any], exclude: Path | None
) -> list[dict[str, Any]]:
    """Every file under the run directory with size, SHA-256 and manifest status."""
    listed = manifest.get("files") or {}
    if not isinstance(listed, dict):
        raise DashboardError("run_manifest.json files must be an object")
    skip = exclude.resolve() if exclude is not None else None
    records: list[dict[str, Any]] = []
    for path in sorted(run_dir.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        if skip is not None and path.resolve() == skip:
            continue
        if path.name.startswith(".") and path.name.endswith(".tmp"):
            continue
        name = path.relative_to(run_dir).as_posix()
        digest = sha256_file(path)
        if name in listed:
            status = "verified" if listed[name] == digest else "mismatch"
        elif name == MANIFEST_NAME:
            status = "manifest"
        else:
            status = "unlisted"
        records.append(
            {
                "name": name,
                "bytes": path.stat().st_size,
                "sha256": digest,
                "status": status,
            }
        )

    return records


def relative_link(output: Path, target: Path) -> str | None:
    """A percent-encoded relative link from the dashboard to ``target``, if one exists."""
    try:
        relative = os.path.relpath(target.resolve(), output.resolve().parent)
    except ValueError:
        return None
    return quote(Path(relative).as_posix(), safe="/.-_~", errors="surrogateescape")


def project_figures(files: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The run's figures: PNGs (embeddable) and animations (always linked)."""
    figures = []
    for record in files:
        name = str(record["name"])
        if not name.startswith("figures/"):
            continue
        base = name.split("/", 1)[1]
        suffix = Path(base).suffix.lower()
        if suffix not in {".png", ".gif", ".mp4"}:
            continue
        if suffix == ".mp4" and record["status"] == "unlisted":
            continue  # An optional encode may have left a prior run's MP4 on disk.
        figures.append(
            {
                "name": name,
                "caption": FIGURE_CAPTIONS.get(
                    base,
                    "Belief animation over the same steps."
                    if base.startswith("belief_animation")
                    else "Figure written by the run.",
                ),
                "bytes": record["bytes"],
                "embeddable": suffix == ".png",
                "data_uri": None,
            }
        )
    return figures


def embed_figures(
    run_dir: Path, figures: list[dict[str, Any]]
) -> list[dict[str, Any]] | None:
    """Attach a base64 data URI to each embeddable figure.

    ``None`` when the figures would not fit the page budget: their sizes are
    summed first, so an oversized file is never read into memory to find out.
    """
    sizes = [
        (run_dir / figure["name"]).stat().st_size
        for figure in figures
        if figure["embeddable"]
    ]
    if sum(sizes) * 4 // 3 > EMBED_BUDGET_BYTES:
        return None
    embedded = []
    for figure in figures:
        item = dict(figure)
        if figure["embeddable"]:
            data = (run_dir / figure["name"]).read_bytes()
            item["data_uri"] = "data:image/png;base64," + base64.b64encode(data).decode(
                "ascii"
            )
        embedded.append(item)
    return embedded


# --------------------------------------------------------------------------- #
# Events, checks and verdict
# --------------------------------------------------------------------------- #


def project_events(
    run: RunData, steps: Mapping[str, Any], network: Mapping[str, Any]
) -> dict[str, Any]:
    """Headline events from summary.json with the documented reference beside them."""
    summary = run.summary
    keys = tuple(REFERENCE_RUN["events"])
    observed = {key: summary.get(key) for key in keys}
    comparable = (
        run.closed_loop.get("process_seed") == REFERENCE_RUN["process_seed"]
        and run.closed_loop.get("agent_seed") == REFERENCE_RUN["agent_seed"]
        and steps["count"] == REFERENCE_RUN["steps"]
        and run.domain.get("step_seconds") == REFERENCE_RUN["step_seconds"]
        and steps["timestamps"][0] == REFERENCE_RUN["start"]
        and network["cells"][steps["true_state"][0]]["cell"] == REFERENCE_RUN["state"]
        and all(
            run.manifest.get(key) == REFERENCE_RUN[key]
            for key in ("config_sha256", "artifact_canonical_sha256")
        )
    )
    matches = {key: observed[key] == REFERENCE_RUN["events"][key] for key in keys}
    home = summary.get("reached_home_step")
    bound = summary.get("home_lower_bound_steps")
    ratio = (
        home / bound
        if isinstance(home, int) and isinstance(bound, int) and bound > 0
        else None
    )
    return {
        "steps": summary.get("steps"),
        "step_hours": steps["step_hours"],
        "start_cell": summary.get("true_start"),
        "entered_river_step": summary.get("entered_river_step"),
        "entered_natal_step": summary.get("entered_natal_step"),
        "reached_home_step": home,
        "home_lower_bound_steps": bound,
        "ratio_to_bound": ratio,
        "final_posterior_home": summary.get("final_posterior_home"),
        "final_posterior_natal": summary.get("final_posterior_natal"),
        "final_map_cell": summary.get("final_map_cell"),
        "final_map_role": summary.get("final_map_role"),
        "action_counts": summary.get("action_counts"),
        "process_seed": run.closed_loop.get("process_seed"),
        "agent_seed": run.closed_loop.get("agent_seed"),
        "reference": {
            "process_seed": REFERENCE_RUN["process_seed"],
            "agent_seed": REFERENCE_RUN["agent_seed"],
            "events": dict(REFERENCE_RUN["events"]),
            "comparable": comparable,
            "matches": matches,
        },
        "home_depth": network["home_depth"],
        "start_to_home": cone_depths(
            run.domain["network"]["cells"], [steps["true_state"][0]]
        )[run.domain["landmarks"]["home"]["index"]],
        "last_observation": steps["count"] - 1,
        "home_censored": home is None,
    }


def check_record(
    identifier: str,
    label: str,
    passed: bool | None,
    observed: str,
    rule: str,
    source: str,
    detail: str = "",
    group: str = "run",
    meter: float | None = None,
) -> dict[str, Any]:
    """One row of the checks table; ``passed`` is ``None`` when not applicable."""
    return {
        "id": identifier,
        "label": label,
        "passed": passed,
        "observed": observed,
        "rule": rule,
        "source": source,
        "detail": detail,
        "group": group,
        "meter": meter,
    }


def count_text(count: int, noun: str) -> str:
    """``1 step`` or ``3 steps``."""
    return f"{count} {noun}" + ("" if count == 1 else "s")


def build_checks(
    run: RunData,
    steps: Mapping[str, Any],
    network: Mapping[str, Any],
    model: Mapping[str, Any],
    events: Mapping[str, Any],
    files: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """The run's own checks, each recomputed from files where the files allow it."""
    summary = run.summary
    manifest = run.manifest
    violations = light_cone_violations(steps, network)
    saved_prior = list(summary.get("prior_light_cone_violations") or [])
    saved_posterior = list(summary.get("posterior_support_violations") or [])
    cone_ok = not violations["prior"] and not saved_prior
    cone_detail = (
        "Recomputed from closed_loop.json and domain.json; agrees with summary.json."
        if violations["prior"] == saved_prior
        else f"Recomputed {violations['prior']} differs from summary.json {saved_prior}."
    )
    gap = number(summary.get("max_pymdp_identity_gap"))
    gap_ok = gap is not None and 0 <= gap < IDENTITY_GAP_LIMIT
    recomputed_gap = max(
        (value for value in steps["identity_gap"] if number(value) is not None),
        default=None,
    )
    gap_ok = (
        gap_ok
        and recomputed_gap == gap
        and all(
            number(value) is not None and 0 <= value < IDENTITY_GAP_LIMIT
            for value in steps["identity_gap"]
        )
    )
    trace_errors = evidence.trace_problems(run, model)
    summary_errors = evidence.summary_problems(run, steps, network)
    summary_errors.extend(evidence.provenance_problems(run))
    fixtures = manifest.get("fixtures_fresh")
    mismatched = [item["name"] for item in files if item["status"] == "mismatch"]
    listed = set(manifest.get("files") or {})
    present = {item["name"] for item in files}
    absent = sorted(listed - present)
    required_files = set(RUN_FILES) - {MANIFEST_NAME}
    receipt = manifest.get("reproduction") or {}
    if receipt.get("arguments", {}).get("figures") is True:
        required_files.update(f"figures/{name}" for name in FIGURE_CAPTIONS)
        required_files.add("figures/belief_animation.gif")
    unbound = sorted(required_files - listed)
    verified = sum(item["status"] == "verified" for item in files)
    source_digest = sha256_text(run.gnn_source)
    digest_values = {
        "run_manifest.json": manifest.get("gnn_source_sha256"),
        "domain.json": run.domain.get("gnn_source_sha256"),
    }
    digest_bad = [
        name for name, value in digest_values.items() if value != source_digest
    ]
    trace = run.closed_loop["trace"]
    artifact_ok = trace.get("artifact_sha256") == manifest.get(
        "artifact_canonical_sha256"
    )
    network_ok = run.domain.get("network_sha256") == manifest.get(
        "network_sha256"
    ) == evidence.digest(run.domain["network"]) and run.domain.get(
        "flowlines"
    ) == manifest.get("flowlines")
    bound = summary.get("home_lower_bound_steps")
    bound_ok = network["home_depth"] == bound
    reference = events["reference"]
    if reference["comparable"]:
        reference_ok: bool | None = all(reference["matches"].values())
        reference_observed = ", ".join(
            f"{key.replace('_', ' ')} {events[key]}" for key in REFERENCE_RUN["events"]
        )
        reference_detail = "The model, configuration, clock, horizon, start state and seeds match the reference."
    else:
        reference_ok = None
        reference_observed = (
            f"seeds {events['process_seed']} and {events['agent_seed']}"
        )
        reference_detail = (
            "The reference requires the original model, configuration, clock, start state, "
            "48 observations, process seed "
            f"{reference['process_seed']} and agent seed {reference['agent_seed']}."
        )
    gnn = gnn_identity(manifest)
    pin_passed: bool | None = {"match": True, "differs": False}.get(gnn["state"])
    if gnn["state"] == "match":
        pin_observed = f"{gnn['tag'] or 'untagged'} {short(gnn['revision'], 7)}"
    elif gnn["state"] == "differs":
        pin_observed = "; ".join(gnn["problems"]) or "export differs from the pin"
    else:
        pin_observed = "no pin verdict in the run manifest"
    return [
        check_record(
            "light_cone",
            "Prior stays inside the light cone",
            cone_ok,
            f"{count_text(len(violations['prior']), 'violating step')} of "
            f"{steps['count']}",
            "none allowed",
            "summary.json, closed_loop.json, domain.json",
            cone_detail,
        ),
        check_record(
            "posterior_support",
            "Posterior stays inside the prior's support",
            not violations["posterior"] and not saved_posterior,
            f"{count_text(len(violations['posterior']), 'violating step')} of "
            f"{steps['count']}",
            "none allowed",
            "summary.json, closed_loop.json",
        ),
        check_record(
            "identity_gap",
            "pymdp matches the exact risk plus ambiguity identity",
            gap_ok,
            "not recorded" if gap is None else f"{gap:.2e} nats at most",
            f"below {IDENTITY_GAP_LIMIT:.0e}",
            "summary.json",
            (
                ""
                if recomputed_gap == gap
                else "diagnostics.json holds a different maximum than summary.json."
            ),
            meter=None if gap is None else min(gap / IDENTITY_GAP_LIMIT, 1.0),
        ),
        check_record(
            "fixtures_fresh",
            "Committed fixtures are fresh against the compiled model",
            fixtures is True,
            "fresh" if fixtures is True else "stale or not recorded",
            "fresh",
            "run_manifest.json",
        ),
        check_record(
            "lower_bound",
            "Home lower bound recomputed from the network",
            bound_ok,
            f"{network['home_depth']} steps; summary.json {bound}",
            "equal",
            "domain.json, summary.json",
            "The depth of the home cell in the light cone from the prior's support.",
        ),
        check_record(
            "reference_events",
            "Events equal the documented reference run",
            reference_ok,
            reference_observed,
            ", ".join(
                f"{key.replace('_', ' ')} {value}"
                for key, value in REFERENCE_RUN["events"].items()
            ),
            "summary.json",
            reference_detail,
        ),
        check_record(
            "file_digests",
            "Run files match their manifest digests",
            not mismatched and not absent and not unbound,
            f"{verified} of {len(listed)} verified"
            + (f"; changed: {', '.join(mismatched)}" if mismatched else "")
            + (f"; missing: {', '.join(absent)}" if absent else "")
            + (f"; unbound: {', '.join(unbound)}" if unbound else ""),
            "all equal",
            "run_manifest.json",
            group="files",
        ),
        check_record(
            "source_digest",
            "GNN source file matches its recorded digest",
            not digest_bad,
            short(source_digest) or "",
            "equal to " + " and ".join(digest_values),
            GNN_SOURCE_NAME,
            ("Differs from " + ", ".join(digest_bad) + ".") if digest_bad else "",
            group="files",
        ),
        check_record(
            "artifact_digest",
            "Trace was made from the manifest's GNN artifact",
            artifact_ok and network_ok,
            "artifact and network digests equal"
            if artifact_ok and network_ok
            else "digest differs",
            "equal",
            "closed_loop.json, domain.json, run_manifest.json",
            group="files",
        ),
        check_record(
            "gnn_pin",
            "GNN export comes from the repository's pinned GNN revision",
            pin_passed,
            pin_observed,
            "export revision equals the pin and its checkout was clean",
            "run_manifest.json",
            "Compares identities only; it does not authenticate the GNN source.",
            group="files",
        ),
        check_record(
            "trace_consistency",
            "Trace, observations and decisions agree",
            not trace_errors,
            ", ".join(trace_errors) or "all frames agree",
            "normalized to 1e-8, backend within 1e-5",
            "closed_loop.json, diagnostics.json, domain.json",
        ),
        check_record(
            "summary_consistency",
            "Outcomes and provenance agree with the trace",
            not summary_errors,
            ", ".join(summary_errors) or "all outcomes agree",
            "agree with the trace and manifest",
            "summary.json, run_manifest.json, closed_loop.json",
        ),
        check_record(
            "model_shapes",
            "GNN source shapes agree with the run",
            bool(model["consistent"]),
            "agree" if model["consistent"] else "; ".join(model["problems"]),
            "equal",
            GNN_SOURCE_NAME,
            group="files",
        ),
    ]


def normalize_local_checks(
    checks: Sequence[Mapping[str, Any]] | None,
) -> list[dict[str, Any]] | None:
    """Validate ``local_check`` stage records and keep only the fields shown."""
    if checks is None:
        return None
    stages: list[dict[str, Any]] = []
    for position, item in enumerate(checks):
        if not isinstance(item, Mapping) or not isinstance(item.get("stage"), str):
            raise DashboardError(f"checks[{position}] needs a string 'stage'")
        if type(item.get("passed")) is not bool or not item["stage"].strip():
            raise DashboardError(
                f"checks[{position}] needs a named stage and Boolean passed"
            )
        if any(prior["stage"] == item["stage"] for prior in stages):
            raise DashboardError(f"checks[{position}] duplicates {item['stage']}")
        problems = item.get("problems", [])
        if not isinstance(problems, (list, tuple)):
            raise DashboardError(f"checks[{position}].problems must be a list")
        if problems and item["passed"]:
            raise DashboardError(
                f"checks[{position}] reports problems on a passing stage"
            )
        stages.append(
            {
                "stage": item["stage"],
                "passed": item["passed"],
                "problems": [str(problem) for problem in problems],
                "seconds": number(item.get("seconds")),
            }
        )
    return stages


def project_verdict(
    checks: Sequence[Mapping[str, Any]],
    local_checks: Sequence[Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """Overall verdict: failed anywhere is a fail; not-applicable rows do not count."""
    applicable = [item for item in checks if item["passed"] is not None]
    failed = [item["label"] for item in applicable if not item["passed"]]
    stages = list(local_checks or [])
    failed += [
        f"local_check stage {item['stage']}" for item in stages if not item["passed"]
    ]
    unavailable = [
        item["label"]
        for item in checks
        if item["passed"] is None and item["id"] != "reference_events"
    ]
    total = len(applicable) + len(stages)
    return {
        "unavailable": unavailable,
        "status": "fail" if failed else ("unverified" if unavailable else "pass"),
        "passed": total - len(failed),
        "total": total,
        "failed": failed,
        "local_checks_given": local_checks is not None,
        "dashboard_stage_counted": any(item["stage"] == "dashboard" for item in stages),
    }


# --------------------------------------------------------------------------- #
# Assembly and rendering
# --------------------------------------------------------------------------- #


def project_run(
    run: RunData,
    output: Path,
    *,
    checks: Sequence[Mapping[str, Any]] | None = None,
    study_summary: Path | None = None,
) -> dict[str, Any]:
    """Project a loaded run into the dashboard's JSON payload (without figures' bytes)."""
    network = project_network(run.domain)
    steps = project_steps(run, network)
    events = project_events(run, steps, network)
    model = project_model(run, network)
    files = project_files(run.directory, run.manifest, output)
    local_checks = normalize_local_checks(checks)
    run_checks = build_checks(run, steps, network, model, events, files)
    explicit = study_summary is not None
    study = project_study(
        study_summary if explicit else DEFAULT_STUDY_SUMMARY, required=explicit
    )
    if len(files) > FILE_LIMIT:
        LOGGER.warning(
            "Displaying first %d files after verifying all %d", FILE_LIMIT, len(files)
        )
        files = files[:FILE_LIMIT]
    base = run.directory
    for record in files:
        record["href"] = relative_link(output, base / record["name"])
    figures = project_figures(files)
    for figure in figures:
        figure["href"] = relative_link(output, base / figure["name"])
    return {
        "schema": SCHEMA,
        "model_name": model["name"],
        "network": network,
        "steps": steps,
        "events": events,
        "provenance": project_provenance(run.manifest),
        "checks": run_checks,
        "local_checks": local_checks,
        "verdict": project_verdict(run_checks, local_checks),
        "model": model,
        "study": study,
        "files": files,
        "figures": figures,
        "figures_mode": "link",
        "identity_gap_limit": IDENTITY_GAP_LIMIT,
        "run": {
            "directory_name": base.name,
            "config": run.manifest.get("config"),
            "start": steps["timestamps"][0],
            "end": steps["timestamps"][-1],
        },
    }


def embed_json(payload: Mapping[str, Any]) -> str:
    """Serialise for a ``<script type="application/json">`` block.

    ``<``, ``>``, ``&`` and the line separators U+2028/U+2029 are written as
    ``\\u`` escapes, so no string in the data can close the script element or
    start a comment. The output is ASCII.
    """
    text = json.dumps(
        json_safe(payload),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render_html(payload: Mapping[str, Any], template: str | None = None) -> str:
    """Return the template with the payload embedded in place of its placeholder."""
    text = TEMPLATE_PATH.read_text(encoding="utf-8") if template is None else template
    text = homeward_views.assemble(text)
    if text.count(PLACEHOLDER) != 1:
        raise DashboardError(
            f"{TEMPLATE_PATH.name} must contain {PLACEHOLDER} exactly once"
        )
    view = dict(payload)
    # Hash the assembled offline template separately from the scientific record.
    view["viewer_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    view.setdefault("kind", "reference")
    view["recipes"] = {
        name: json.loads((EXAMPLE_DIR / f"homeward_{name}.json").read_bytes())
        for name in ("study", "sensitivity")
    }
    return text.replace(PLACEHOLDER, embed_json(view))


def write_atomic(output: Path, text: str) -> None:
    """Write ``text`` to a temporary file beside ``output``, then ``os.replace`` it."""
    output.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(
        dir=output.parent, prefix=f".{output.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, output)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)
        raise


def build_dashboard(
    run_dir: Path,
    output: Path,
    *,
    checks: Sequence[Mapping[str, Any]] | None = None,
    study_summary: Path | None = None,
) -> Path:
    """Write the dashboard for ``run_dir`` to ``output`` atomically; return ``output``.

    ``checks`` is the list of ``local_check`` stage records (``stage``,
    ``passed``, ``problems``, ``seconds``); the page works without it.
    ``study_summary`` names a retained seed-study summary; the default is the
    committed 2026-10-12 edition. The run's PNG figures are embedded while the
    finished page stays under :data:`EMBED_BUDGET_BYTES`, else linked.
    """
    page, _ = build_dashboard_with_checks(
        run_dir, output, checks=checks, study_summary=study_summary
    )
    return page


def build_dashboard_with_checks(
    run_dir: Path,
    output: Path,
    *,
    checks: Sequence[Mapping[str, Any]] | None = None,
    study_summary: Path | None = None,
) -> tuple[Path, list[str]]:
    """Write the page and return its path and labels of failed run checks."""
    run_dir = Path(run_dir)
    output = Path(output)
    run = load_run(run_dir)
    run_inputs = {(run_dir / name).resolve() for name in RUN_FILES}
    run_inputs.update(
        (run_dir / name).resolve() for name in (run.manifest.get("files") or {})
    )
    summary_path = Path(study_summary or DEFAULT_STUDY_SUMMARY)
    run_inputs.update(
        [
            summary_path.resolve(),
            summary_path.with_name(
                "study_manifest.json"
                if summary_path.name == "summary.json"
                else summary_path.name.replace("_summary.json", "_manifest.json")
            ).resolve(),
            TEMPLATE_PATH.resolve(),
        ]
    )
    if (
        output.resolve() in run_inputs
        or output.is_symlink()
        or (output.exists() and output.suffix.lower() not in {".htm", ".html"})
    ):
        raise DashboardError(f"Refusing to overwrite the run file {output.name}")
    payload = project_run(run, output, checks=checks, study_summary=study_summary)
    homeward_views.enrich(payload, run_dir)
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    figures = embed_figures(run_dir, payload["figures"])
    page = None
    if figures is not None:
        embedded = dict(payload, figures=figures, figures_mode="embedded")
        page = render_html(embedded, template)
    if page is None or len(page.encode("utf-8")) > EMBED_BUDGET_BYTES:
        LOGGER.info(
            "Page exceeds %d bytes with figures; linking them", EMBED_BUDGET_BYTES
        )
        page = render_html(payload, template)
    write_atomic(output, page)
    failures = [item["label"] for item in payload["checks"] if item["passed"] is False]
    failures.extend(payload["verdict"]["unavailable"])
    return output, failures


def load_checks_file(path: Path) -> list[dict[str, Any]]:
    """Read ``local_check.json`` (its report object or a bare list of stages)."""
    data = json.loads(
        Path(path).read_text(encoding="utf-8"), object_pairs_hook=evidence.unique_object
    )
    stages = data.get("stages") if isinstance(data, dict) else data
    if not isinstance(stages, list) or not stages:
        raise DashboardError(f"{Path(path).name} holds no list of stages")
    if isinstance(data, dict) and "passed" in data:
        if data["passed"] is not all(
            isinstance(x, dict) and x.get("passed") is True for x in stages
        ):
            raise DashboardError(
                f"{Path(path).name} overall verdict contradicts stages"
            )
    return stages


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "run_dir", type=Path, help="directory written by cascadia_homing.run"
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="dashboard file to write (default: RUN_DIR/dashboard.html)",
    )
    parser.add_argument(
        "--checks",
        type=Path,
        help="local_check.json from local_check.py, shown beside the run's checks",
    )
    parser.add_argument(
        "--study-summary",
        type=Path,
        help="retained seed-study summary (default: the committed 2026-10-12 edition)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Build the dashboard; print its path. Exit status 2 on unusable input."""
    args = parse_args(argv)
    output = args.output or args.run_dir / "dashboard.html"
    try:
        checks = load_checks_file(args.checks) if args.checks else None
        if args.checks and output.resolve() == args.checks.resolve():
            raise DashboardError("Refusing to overwrite the checks report")
        path, failures = build_dashboard_with_checks(
            args.run_dir, output, checks=checks, study_summary=args.study_summary
        )
    except (DashboardError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except (
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        IndexError,
        AttributeError,
    ) as error:
        # A run file of the wrong shape is unusable input, not a crash.
        print(
            f"error: a run file has an unexpected shape ({type(error).__name__}: {error})",
            file=sys.stderr,
        )
        return 2
    print(path)
    if failures or any(stage["passed"] is False for stage in (checks or [])):
        print("Verification failed or unavailable", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
