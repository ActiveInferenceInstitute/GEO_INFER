#!/usr/bin/env python3
"""Cascadia river homing: typed geospatial active inference, end to end.

An adult salmon returns from the Pacific to its natal stream, Rowdy Creek, a
tributary of the lower Smith River in Del Norte County, California. The
pipeline has five stages; each writes manifest-listed artifacts:

1. compile: trace the retained NHDPlus HR lower Smith River flow lines onto H3
   resolution 8, select a typed sea/main/slough/tributary/natal network, and
   compile exact dyadic A-E matrices (:mod:`geo_infer_act.models.river_homing`);
2. gnn: render the GNN v1 Markdown source. With ``--gnn-repo`` the source is
   exported by GNN's own strict ``gnn.export.geo_infer`` in GNN's environment;
   otherwise the committed artifact fixture is checked against the source. The
   export record's GNN revision is compared with the repository's pin
   (``.github/gnn-pair.json``) and the verdict is stored as ``gnn_pin`` in the
   run manifest;
3. infer: run the closed loop through ``run_gnn_inference`` (pymdp 1.0.5);
4. analyze: EFE terms, the pymdp identity gap, the light cone, homing events;
5. figures: context and network maps, traces, EFE panels, belief animation.

Run from the GEO-INFER repository root::

    uv run python GEO-INFER-ACT/examples/cascadia/cascadia_homing.py
    uv run python GEO-INFER-ACT/examples/cascadia/cascadia_homing.py \\
        --gnn-repo ../Generalized_Notation_Notation \\
        --gnn-python ../Generalized_Notation_Notation/.venv/bin/python
"""

from __future__ import annotations

import argparse
from datetime import datetime
from importlib.metadata import version
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
from typing import Any, NamedTuple
from collections.abc import Mapping, Sequence

import h3
import numpy as np
import yaml

from geo_infer_act.core.efe_decomposition import support
from geo_infer_act.core.gnn_contract import GNNArtifact
from geo_infer_act.core.h3_flow_network import (
    FlowNetworkSelection,
    H3FlowNetwork,
    compile_flow_network,
)
from geo_infer_act.models.river_homing import (
    ACTIONS,
    HABITATS,
    ODORS,
    RiverHomingModel,
    RiverHomingParameters,
    compile_river_homing,
)
from geo_infer_act.runners.closed_loop import (
    ClosedLoopResult,
    run_closed_loop,
    trace_diagnostics,
)
from geo_infer_act.runners.model_pair import runner_fingerprint
from geo_infer_act.utils import flow_network_visualization as viz

EXAMPLE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = EXAMPLE_DIR / "cascadia_homing.yaml"
DEFAULT_OUTPUT = EXAMPLE_DIR.parent / "outputs" / "cascadia_homing"
STEM = "smith_river_homing"
FIXTURE_NAMES = {
    "source": f"{STEM}.gnn.md",
    "state_ids": f"{STEM}.state_ids.json",
    "domain": f"{STEM}.domain.json",
    "artifact": f"{STEM}.geo-infer.json",
    "export": f"{STEM}.export.json",
}
PIN_FILE = Path(".github") / "gnn-pair.json"
PIN_SCHEMA = "gnn-importer-pin/v1"
COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")
LANDMARK_LABELS = {
    "sea": "Pacific Ocean",
    "outlet": "Smith River mouth",
    "decoy_confluence": "Tryon Creek joins",
    "natal_confluence": "Rowdy Creek joins",
    "home": "home: upper Rowdy Creek",
}
ANNOTATION = """\
Adult salmon homing on the lower Smith River (Del Norte County, California) as
one-factor categorical active inference over H3 resolution-8 cells. Hidden
state: the cell the fish occupies, in state_ids order (sea cell, main stem from
the mouth upstream, estuary sloughs, lower Tryon Creek, lower Rowdy Creek).
Observation: one of 12 outcomes, habitat cue (marine, estuary, river, creek)
times natal-odor cue (none, faint, strong), index = 3 * habitat + odor.
Actions: hold, downstream, upstream (continue the current stream), turn (enter
the stream joining at this cell). Cells and flow relations are traced from the
measured USGS NHDPlus HR excerpt retained by GEO-INFER-PLACE; habitat classes,
odor levels, movement probabilities and preferences are declared assumptions,
not fitted to telemetry. Every probability is an exact dyadic fraction."""


def sha256_bytes(data: bytes) -> str:
    """Return the lowercase SHA-256 of bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """Return the lowercase SHA-256 of a file's bytes."""
    return sha256_bytes(Path(path).read_bytes())


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    """Load the YAML config and resolve data paths against its directory."""
    config_path = Path(path).resolve()
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if config.get("schema_version") != "geo-infer-act/cascadia-homing/1":
        raise ValueError("Unsupported Cascadia homing config schema")
    base = config_path.parent
    config["data"] = {
        key: (base / value).resolve() for key, value in config["data"].items()
    }
    config["_path"] = config_path
    config["_sha256"] = sha256_file(config_path)
    return config


def load_flowlines(
    config: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read the flow lines after checking the retained manifest digest."""
    flowlines_path = config["data"]["flowlines"]
    manifest = json.loads(Path(config["data"]["manifest"]).read_text(encoding="utf-8"))
    digest = sha256_file(flowlines_path)
    if manifest.get("status") != "complete" or manifest.get("sha256") != digest:
        raise ValueError("Flow-line bytes do not match their retained manifest")
    features = json.loads(Path(flowlines_path).read_text(encoding="utf-8"))["features"]
    if len(features) != manifest.get("feature_count"):
        raise ValueError("Flow-line feature count does not match the manifest")
    provenance = {
        "dataset": manifest["dataset"],
        "sha256": digest,
        "feature_count": len(features),
        "source_url": manifest["source_url"],
        "selection": manifest["selection"],
        "acquired_at": manifest["acquired_at"],
    }
    return features, provenance


def build_model(
    config: Mapping[str, Any],
) -> tuple[RiverHomingModel, list[dict[str, Any]], dict[str, Any]]:
    """Compile the typed network and exact homing model from the config."""
    features, provenance = load_flowlines(config)
    network = compile_flow_network(features, FlowNetworkSelection(**config["network"]))
    model = compile_river_homing(
        network, RiverHomingParameters.from_mapping(config["parameters"])
    )
    return model, features, provenance


def render_sources(
    model: RiverHomingModel, config: Mapping[str, Any], provenance: Mapping[str, Any]
) -> dict[str, str]:
    """Return the GNN source, state-ID list and domain sidecar texts."""
    spec = model.gnn_spec(
        model_name=config["model_name"],
        annotation=ANNOTATION,
        footer="Cascadia river homing - GEO-INFER-ACT example; see GEO-INFER-ACT/docs/cascadia_river_homing.md.",
    )
    source = spec.render()
    domain = model.domain_record()
    domain["gnn_source_sha256"] = sha256_bytes(source.encode("utf-8"))
    domain["flowlines"] = dict(provenance)
    domain["network_selection"] = dict(config["network"])
    return {
        "source": source,
        "state_ids": json.dumps(list(model.network.cells), indent=1) + "\n",
        "domain": json.dumps(domain, indent=1, sort_keys=True) + "\n",
    }


class GnnPin(NamedTuple):
    """The GNN release this repository pins, as read from ``.github/gnn-pair.json``."""

    revision: str
    tag: str | None


def repository_root(start: Path = EXAMPLE_DIR) -> Path | None:
    """Return the nearest checkout root at or above ``start``, or ``None``.

    A checkout root holds a ``.git`` entry (a directory, or a file in a linked
    worktree) or the GNN pin file, so a source archive without ``.git`` still
    resolves. The answer depends on where the example file lives, never on the
    working directory.
    """
    start = Path(start).resolve()
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists() or (candidate / PIN_FILE).is_file():
            return candidate
    return None


def _no_duplicate_members(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    record: dict[str, Any] = {}
    for key, value in pairs:
        if key in record:
            raise ValueError(f"duplicate JSON member {key!r}")
        record[key] = value
    return record


def _alias(record: Mapping[str, Any], names: tuple[str, str]) -> Any:
    """Read a field that older pins spell differently; disagreeing spellings fail."""
    present = [record[name] for name in names if record.get(name)]
    if len(set(map(str, present))) > 1:
        raise ValueError(f"{names[0]} and {names[1]} disagree")
    return present[0] if present else None


def read_gnn_pin(path: Path) -> GnnPin:
    """Read the pin file; raise ``ValueError`` naming what is wrong with it.

    ``commit`` is accepted for ``revision`` and ``release`` for ``tag``, the
    spellings other importers of the same pin schema use.
    """
    label = f"GNN pin file {PIN_FILE.as_posix()}"
    if not Path(path).is_file():
        raise ValueError(f"{label} is missing")
    try:
        record = json.loads(
            Path(path).read_text(encoding="utf-8"),
            object_pairs_hook=_no_duplicate_members,
        )
    except (OSError, ValueError) as error:
        raise ValueError(f"{label} is not valid JSON: {error}") from error
    if not isinstance(record, dict):
        raise ValueError(f"{label} is not a JSON object")
    if record.get("schema") != PIN_SCHEMA:
        raise ValueError(
            f"{label} declares schema {record.get('schema')!r}, expected {PIN_SCHEMA!r}"
        )
    try:
        revision = _alias(record, ("revision", "commit"))
        tag = _alias(record, ("tag", "release"))
    except ValueError as error:
        raise ValueError(f"{label}: {error}") from error
    if not isinstance(revision, str) or not COMMIT_PATTERN.fullmatch(revision):
        raise ValueError(
            f"{label} records {revision!r}, not a 40-character lowercase commit id"
        )
    if tag is not None and not isinstance(tag, str):
        raise ValueError(f"{label} records a tag that is not a string")
    return GnnPin(revision=revision, tag=tag)


def read_export_record(path: Path) -> dict[str, Any] | None:
    """Return the committed GNN export record, or ``None`` when the file is absent."""
    if not Path(path).is_file():
        return None
    return json.loads(
        Path(path).read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_members
    )


def gnn_pin_report(
    export_record: Mapping[str, Any] | None,
    pin_path: Path | None = None,
    *,
    source_sha256: str | None = None,
    artifact_canonical_sha256: str | None = None,
) -> dict[str, Any]:
    """Compare a GNN export record with the repository pin and supplied model hashes.

    ``pin_path`` defaults to ``.github/gnn-pair.json`` under the repository
    root found from this file's location. ``matches`` is true only when the pin
    reads cleanly, the export record exists, names a 40-character revision from
    a clean GNN checkout, and that revision equals the pinned one. Every reason
    it is false is a sentence in ``problems``. Run manifests also supply
    the source and canonical artifact digests to bind the record to the run.
    The check does not authenticate the GNN source that produced the export.
    """
    problems: list[str] = []
    pin: GnnPin | None = None
    if pin_path is None:
        root = repository_root()
        if root is None:
            problems.append(
                f"repository root not found above the example, so {PIN_FILE.as_posix()} "
                "cannot be located"
            )
        else:
            pin_path = root / PIN_FILE
    if pin_path is not None:
        try:
            pin = read_gnn_pin(pin_path)
        except ValueError as error:
            problems.append(str(error))
    revision: str | None = None
    export_tag: str | None = None
    if export_record is None:
        problems.append("GNN export record is missing")
    elif not isinstance(export_record, Mapping):
        problems.append("GNN export record is not a JSON object")
    else:
        recorded = export_record.get("gnn_revision")
        if isinstance(recorded, str) and COMMIT_PATTERN.fullmatch(recorded):
            revision = recorded
        else:
            problems.append(
                f"export record gnn_revision {recorded!r} is not a 40-character "
                "lowercase commit id"
            )
        if export_record.get("gnn_dirty") is True:
            problems.append(
                "export record gnn_dirty is true: the GNN checkout had uncommitted "
                "changes in src, pyproject.toml or uv.lock"
            )
        elif export_record.get("gnn_dirty") is not False:
            problems.append("export record does not record gnn_dirty as false")
        recorded_tag = export_record.get("gnn_tag")
        export_tag = recorded_tag if isinstance(recorded_tag, str) else None
        for field, expected in (
            ("source_sha256", source_sha256),
            ("artifact_canonical_sha256", artifact_canonical_sha256),
        ):
            if expected is not None and export_record.get(field) != expected:
                problems.append(f"GNN export record {field} does not match the run")
    if pin is not None and revision is not None and revision != pin.revision:
        problems.append(
            f"GNN export revision {revision} (tag {export_tag or 'none'}) differs "
            f"from the pinned revision {pin.revision} (tag {pin.tag or 'none'}) in "
            f"{PIN_FILE.as_posix()}"
        )
    return {
        "pin_file": PIN_FILE.as_posix(),
        "tag": pin.tag if pin else None,
        "revision": pin.revision if pin else None,
        "export_revision": revision,
        "export_tag": export_tag,
        "matches": not problems,
        "problems": problems,
    }


def gnn_pin_problems(
    export_record: Mapping[str, Any] | None, pin_path: Path | None = None
) -> list[str]:
    """Return why the export record disagrees with the GNN pin; empty when it agrees."""
    return list(gnn_pin_report(export_record, pin_path)["problems"])


def require_pinned_export(
    export_record: Mapping[str, Any], pin_path: Path | None = None
) -> None:
    """Raise ``RuntimeError`` unless a fresh export came from the pinned GNN.

    Committed fixtures must be producible at the pin, so a refresh from another
    revision, or from a checkout with uncommitted source edits, is refused
    before any fixture is written. To move the pin, edit
    ``.github/gnn-pair.json`` first, then refresh from the new checkout.
    """
    problems = gnn_pin_problems(export_record, pin_path)
    if problems:
        raise RuntimeError(
            "Refusing to refresh fixtures: the GNN export does not match the pin. "
            + "; ".join(problems)
            + ". Pass a clean checkout of the pinned GNN revision as --gnn-repo "
            "(for example git worktree add --detach <path> <tag>)."
        )


def exact_tag(checkout: Path) -> str | None:
    """Return the release tag HEAD is exactly at, else ``None``.

    A checkout between tags is identified by its revision alone.
    """
    described = subprocess.run(
        ["git", "describe", "--tags", "--exact-match", "HEAD"],
        cwd=checkout,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if described.returncode != 0:
        return None
    return described.stdout.strip() or None


def export_with_gnn(
    source: Path,
    state_ids: Path,
    artifact: Path,
    *,
    gnn_repo: Path,
    gnn_python: Path,
    step_seconds: int,
) -> dict[str, Any]:
    """Run GNN's strict exporter in GNN's environment and record its provenance.

    Raises ``RuntimeError`` naming the likely fix when the checkout or its
    environment cannot run the exporter, instead of a bare subprocess failure.
    """
    try:
        root = gnn_repo.resolve(strict=True)
    except FileNotFoundError as error:
        raise RuntimeError(f"--gnn-repo {gnn_repo} does not exist") from error
    # Keep the venv interpreter's own path: resolving its symlink would run the
    # base interpreter without the environment's packages.
    gnn_python = Path(os.path.abspath(gnn_python))
    if not gnn_python.is_file():
        raise RuntimeError(f"--gnn-python {gnn_python} is not a file")
    environment = dict(os.environ, PYTHONPATH=str(root / "src"))
    probe = subprocess.run(
        [str(gnn_python), "-c", "import gnn.export.geo_infer"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if probe.returncode != 0:
        detail = (probe.stderr.strip().splitlines() or ["no error output"])[-1]
        raise RuntimeError(
            f"GNN's exporter does not import in {gnn_python}: {detail}. "
            "Use a GNN checkout whose environment has its `geo-infer` extra "
            "(in that checkout: uv sync --extra geo-infer)."
        )
    command = [
        str(gnn_python),
        "-m",
        "gnn.export.geo_infer",
        str(source),
        str(artifact),
        "--step-seconds",
        str(step_seconds),
        "--space-kind",
        "h3",
        "--state-ids",
        str(state_ids),
    ]
    exported = subprocess.run(
        command,
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if exported.returncode != 0:
        raise RuntimeError(
            f"GNN's exporter failed with status {exported.returncode}:\n"
            + (exported.stderr or exported.stdout).strip()[-2000:]
        )

    def git(*arguments: str) -> str:
        return subprocess.check_output(
            ["git", *arguments], cwd=root, text=True, timeout=60
        ).strip()

    version = subprocess.check_output(
        [
            str(gnn_python),
            "-c",
            "import sys, h3; print(sys.version.split()[0], h3.__version__)",
        ],
        cwd=root,
        env=environment,
        text=True,
        timeout=60,
    ).split()
    return {
        "producer_module": "gnn.export.geo_infer",
        "command": [
            "python",
            "-m",
            "gnn.export.geo_infer",
            FIXTURE_NAMES["source"],
            FIXTURE_NAMES["artifact"],
            "--step-seconds",
            str(step_seconds),
            "--space-kind",
            "h3",
            "--state-ids",
            FIXTURE_NAMES["state_ids"],
        ],
        "gnn_revision": git("rev-parse", "HEAD"),
        "gnn_dirty": bool(
            git("status", "--porcelain", "--", "src", "pyproject.toml", "uv.lock")
        ),
        "gnn_tag": exact_tag(root),
        "gnn_python": version[0],
        "gnn_h3": version[1],
    }


def fixture_problems(
    model: RiverHomingModel, sources: Mapping[str, str], fixtures: Path
) -> list[str]:
    """Compare committed fixtures with freshly compiled sources; empty when fresh."""
    problems = []
    for key in ("source", "state_ids", "domain"):
        path = fixtures / FIXTURE_NAMES[key]
        if not path.exists() or path.read_text(encoding="utf-8") != sources[key]:
            problems.append(f"{FIXTURE_NAMES[key]} differs from the compiled source")
    artifact_path = fixtures / FIXTURE_NAMES["artifact"]
    if not artifact_path.exists():
        return problems + [f"{FIXTURE_NAMES['artifact']} is missing"]
    data = GNNArtifact.load(artifact_path).to_dict()
    if data["provenance"]["source_sha256"] != sha256_bytes(
        sources["source"].encode("utf-8")
    ):
        problems.append("artifact provenance does not match the GNN source digest")
    spec = model.gnn_spec(model_name="check", annotation="check")
    if data["matrices"] != spec.float_matrices():
        problems.append("artifact matrices differ from the exact compiled matrices")
    if data["space"] != {"kind": "h3", "state_ids": list(model.network.cells)}:
        problems.append("artifact state order or space kind differs")
    if data["time"]["step_seconds"] != model.parameters.step_seconds:
        problems.append("artifact step_seconds differs from the declared step")
    return problems


def exact_first_update(model: RiverHomingModel, observation: int) -> dict[str, str]:
    """Exact Bayes posterior after the first observation, as fraction strings."""
    joint = [
        model.D[state] * model.A[observation][state] for state in range(len(model.D))
    ]
    evidence = sum(joint, Fraction(0))
    return {
        "evidence": f"{evidence.numerator}/{evidence.denominator}",
        **{
            model.network.cells[
                state
            ]: f"{(value / evidence).numerator}/{(value / evidence).denominator}"
            for state, value in enumerate(joint)
            if value
        },
    }


def analyze(
    model: RiverHomingModel,
    result: ClosedLoopResult,
    diagnostics: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Homing events, light-cone and identity checks, and headline metrics."""
    network = model.network
    cells = network.cells
    roles = [network.roles[cell] for cell in cells]
    landmarks = model.landmarks
    home = cells.index(landmarks["home"])
    confluence = cells.index(landmarks["natal_confluence"])
    hops = network.hop_distance()
    steps = result.trace["steps"]
    priors = [np.asarray(step["prior"]) for step in steps]
    posteriors = [np.asarray(step["posterior"]) for step in steps]
    start = [cells[index] for index in support(model.D)]
    cone = [network.reachable(start, step) for step in range(len(steps))]
    cone_indices = [{cells.index(cell) for cell in reach} for reach in cone]
    prior_violations = [
        step
        for step, prior in enumerate(priors)
        if not support(prior) <= cone_indices[step]
    ]
    posterior_violations = [
        step
        for step, (pre, post) in enumerate(zip(priors, posteriors))
        if not support(post) <= support(pre)
    ]
    home_bound = next(
        step
        for step in range(len(cells) + 1)
        if landmarks["home"] in network.reachable(start, step)
    )
    true_path = result.true_states

    def first(predicate: Any) -> int | None:
        return next(
            (step for step, state in enumerate(true_path) if predicate(state)), None
        )

    overshoot = [
        cells.index(cell)
        for cell in cells
        if network.roles[cell] == "main"
        and hops[cell] > hops[landmarks["natal_confluence"]]
    ]
    final = posteriors[-1]
    natal = [index for index, role in enumerate(roles) if role == "natal"]
    return {
        "steps": len(steps),
        "step_hours": model.parameters.step_seconds / 3600,
        "true_start": cells[true_path[0]],
        "entered_river_step": first(lambda state: roles[state] != "sea"),
        "entered_natal_step": first(lambda state: roles[state] == "natal"),
        "reached_home_step": first(lambda state: state == home),
        "home_lower_bound_steps": home_bound,
        "tributary_steps": sum(roles[state] == "tributary" for state in true_path),
        "slough_steps": sum(roles[state] == "slough" for state in true_path),
        "overshoot_steps": sum(state in overshoot for state in true_path),
        "confluence_steps": sum(state == confluence for state in true_path),
        "action_counts": {
            label: sum(step["action"] == index for step in steps)
            for index, label in enumerate(ACTIONS)
        },
        "final_posterior_home": float(final[home]),
        "final_posterior_natal": float(final[natal].sum()),
        "final_map_cell": cells[int(np.argmax(final))],
        "final_map_role": roles[int(np.argmax(final))],
        "max_pymdp_identity_gap": max(
            record["pymdp_identity_gap"] for record in diagnostics
        ),
        "min_decision_margin": min(
            float(np.diff(np.sort(record["policy_posterior"])[-2:])[0])
            for record in diagnostics
        ),
        "prior_light_cone_violations": prior_violations,
        "posterior_support_violations": posterior_violations,
        "home_prior_mass_before_bound": max(
            float(prior[home]) for prior in priors[:home_bound]
        ),
        "mean_free_energy": float(
            np.mean([record["free_energy"] for record in diagnostics])
        ),
        "exact_first_update": exact_first_update(model, result.observations[0]),
        "first_posterior_float": {
            cells[index]: float(posteriors[0][index])
            for index in support(posteriors[0])
        },
    }


def save_context_map(path: Path, layers: Path, network: H3FlowNetwork) -> Path:
    """Regional Cascadia context: HU4 watersheds, volcanoes, the convergent boundary."""
    from matplotlib.patches import Polygon, Rectangle  # noqa: PLC0415

    def read(name: str) -> list[dict[str, Any]]:
        return json.loads((layers / name).read_text(encoding="utf-8"))["features"]

    figure = viz._figure(7.2, 8.0)
    ax = figure.add_subplot(1, 1, 1)
    ax.set_facecolor("#eaf1f5")
    palette = ["#e8e2d0", "#dfe7d0", "#ece0d6", "#dde3e8"]
    for position, feature in enumerate(read("cascadia_major_watersheds.geojson")):
        geometry = feature["geometry"]
        polygons = (
            [geometry["coordinates"]]
            if geometry["type"] == "Polygon"
            else geometry["coordinates"]
        )
        for polygon in polygons:
            ax.add_patch(
                Polygon(
                    polygon[0],
                    closed=True,
                    facecolor=palette[position % 4],
                    edgecolor="#9a9a8a",
                    linewidth=0.5,
                    zorder=1,
                )
            )
        lng, lat = np.mean(np.asarray(polygons[0][0]), axis=0)
        ax.text(
            lng,
            lat,
            feature["properties"]["name"],
            fontsize=5.2,
            color="#6b6b5e",
            ha="center",
            zorder=2,
        )
    for feature in read("ca_del_norte_boundary.geojson"):
        ring = feature["geometry"]["coordinates"][0]
        ax.add_patch(
            Polygon(
                ring,
                closed=True,
                facecolor="none",
                edgecolor="#9b2d1f",
                linewidth=0.9,
                linestyle="--",
                zorder=3,
            )
        )
        ax.text(
            ring[0][0] - 0.15,
            ring[0][1],
            "Del Norte County\n(simplified outline)",
            fontsize=5.8,
            color="#9b2d1f",
            ha="right",
            va="bottom",
            zorder=4,
        )
    for feature in read("cascadia_subduction_zone.geojson"):
        xs, ys = zip(*feature["geometry"]["coordinates"])
        ax.plot(xs, ys, color="#1d2a33", linewidth=1.6, zorder=3)
        ax.text(
            xs[len(xs) // 2] - 0.3,
            ys[len(ys) // 2],
            "Cascadia\nsubduction zone",
            fontsize=6.5,
            color="#1d2a33",
            ha="right",
            zorder=4,
        )
    volcanoes = read("cascadia_volcanoes.geojson")
    ax.scatter(
        [feature["geometry"]["coordinates"][0] for feature in volcanoes],
        [feature["geometry"]["coordinates"][1] for feature in volcanoes],
        marker="^",
        s=22,
        color="#c0392b",
        edgecolor="white",
        linewidth=0.5,
        zorder=4,
    )
    west, east, south, north = viz._extent(network, pad=0.02)
    ax.add_patch(
        Rectangle(
            (west, south),
            east - west,
            north - south,
            fill=False,
            edgecolor="#e4704f",
            linewidth=1.6,
            zorder=5,
        )
    )
    ax.annotate(
        "lower Smith River\n(this model)",
        (east, north),
        xytext=(18, 12),
        textcoords="offset points",
        fontsize=7,
        color="#9b2d1f",
        arrowprops=dict(arrowstyle="-", color="#9b2d1f", linewidth=0.8),
    )
    ax.set_xlim(-128.5, -114.0)
    ax.set_ylim(39.5, 50.0)
    ax.set_aspect(1.0 / math.cos(math.radians(45)))
    ax.set_title(
        "Cascadia study window: USGS WBD HU4 subregions (clipped), USGS volcanoes (▲),\n"
        "Cascadia convergent boundary",
        fontsize=8.5,
        loc="left",
    )
    ax.tick_params(labelsize=6.5)
    figure.tight_layout()
    return viz._save(figure, path)


def write_figures(
    output: Path,
    config: Mapping[str, Any],
    model: RiverHomingModel,
    features: Sequence[Mapping[str, Any]],
    result: ClosedLoopResult,
    diagnostics: Sequence[Mapping[str, Any]],
    summary: Mapping[str, Any],
) -> list[Path]:
    """Render every figure and the belief animation; return written paths."""
    network = model.network
    figures = output / "figures"
    steps = result.trace["steps"]
    hours = model.parameters.step_seconds / 3600
    posteriors = [step["posterior"] for step in steps]
    actions = [step["action"] for step in steps]
    landmarks = dict(model.landmarks)
    written = [
        save_context_map(
            figures / "cascadia_context.png", config["data"]["regional_layers"], network
        ),
        viz.save_network_figure(
            figures / "smith_river_network.png",
            network,
            features,
            habitat=model.habitat,
            odor=model.odor,
            habitat_names=HABITATS,
            odor_names=ODORS,
            landmarks=landmarks,
            landmark_labels=LANDMARK_LABELS,
        ),
        viz.save_belief_snapshots(
            figures / "belief_snapshots.png",
            network,
            features,
            posteriors,
            result.true_states,
            [
                step
                for step in config["simulation"]["snapshot_steps"]
                if step < len(steps)
            ],
            actions=actions,
            action_labels=ACTIONS,
            step_hours=hours,
        ),
        viz.save_trace_figure(
            figures / "free_energy_trace.png",
            diagnostics,
            action_labels=ACTIONS,
            step_hours=hours,
            events={
                name: step
                for name, step in (
                    ("enters river", summary["entered_river_step"]),
                    ("enters Rowdy Creek", summary["entered_natal_step"]),
                    ("home", summary["reached_home_step"]),
                )
                if step is not None
            },
        ),
        viz.save_efe_figure(
            figures / "efe_decomposition.png",
            diagnostics,
            action_labels=ACTIONS,
            steps=[
                step for step in config["simulation"]["efe_steps"] if step < len(steps)
            ],
            step_hours=hours,
        ),
        viz.save_light_cone_figure(
            figures / "light_cone.png",
            network,
            [step["prior"] for step in steps],
            [network.cells[index] for index in support(model.D)],
            home=landmarks["home"],
        ),
    ]
    captions = [
        f"t = {index} ({index * hours:g} h)  obs {model.observation_labels[step['observation']]}  "
        f"→ {ACTIONS[step['action']]}"
        for index, step in enumerate(steps)
    ]
    written += viz.save_belief_animation(
        figures / "belief_animation",
        network,
        features,
        posteriors,
        result.true_states,
        captions=captions,
    )
    return written


def write_json(path: Path, payload: Any) -> Path:
    """Write sorted, indented JSON with a trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return path


def reproduction_receipt(
    config: Mapping[str, Any], steps: int, *, figures: bool, fresh_export: bool
) -> dict[str, Any]:
    """Record effective arguments and the actual sources without local filesystem paths."""
    root = repository_root()
    revision = dirty = None
    if root and (root / ".git").exists():
        try:

            def git(*args: str) -> str:
                return subprocess.run(
                    ["git", *args],
                    cwd=root,
                    check=True,
                    timeout=10,
                    capture_output=True,
                    text=True,
                ).stdout.strip()

            revision = git("rev-parse", "HEAD")
            dirty = bool(
                git(
                    "status",
                    "--porcelain",
                    "--",
                    "GEO-INFER-ACT",
                    "uv.lock",
                    PIN_FILE.as_posix(),
                )
            )
        except (OSError, subprocess.SubprocessError):
            # Source archives and minimal execution environments can omit git.
            pass
    owners = runner_fingerprint()
    package = Path(viz.__file__).resolve().parents[1]
    for name in (
        "core/gnn_spec.py",
        "core/h3_flow_network.py",
        "models/river_homing.py",
        "utils/flow_network_visualization.py",
    ):
        owners[name] = sha256_file(package / name)
    for path in EXAMPLE_DIR.iterdir():
        if (
            path.is_file()
            and path.suffix in {".py", ".js", ".html", ".css"}
            and (
                path.name.startswith("homeward")
                or path.name in {"cascadia_homing.py", "local_check.py"}
            )
        ):
            owners["examples/cascadia/" + path.name] = sha256_file(path)
    lock = root / "uv.lock" if root else None
    return {
        "schema_version": "geo-infer-act/homeward-reproduction/1",
        "revision": revision,
        "act_dirty": dirty,
        "platform": platform.system(),
        "architecture": platform.machine(),
        "uv_lock_sha256": sha256_file(lock) if lock and lock.is_file() else None,
        "sources": owners,
        "source_sha256": sha256_bytes(
            json.dumps(owners, sort_keys=True, separators=(",", ":")).encode()
        ),
        "arguments": dict(
            config["simulation"],
            steps=steps,
            figures=figures,
            fresh_export=fresh_export,
            config=config["_path"].name,
        ),
    }


def run(
    config_path: str | Path = DEFAULT_CONFIG,
    output: str | Path = DEFAULT_OUTPUT,
    *,
    gnn_repo: Path | None = None,
    gnn_python: Path | None = None,
    refresh_fixtures: bool = False,
    figures: bool = True,
    steps: int | None = None,
) -> dict[str, Any]:
    """Run every stage; return the run manifest."""
    config = load_config(config_path)
    simulation = config["simulation"]
    total = simulation["steps"] if steps is None else steps
    if type(total) is not int or total < 1:
        raise ValueError("steps must be a positive integer")
    receipt = reproduction_receipt(
        config, total, figures=figures, fresh_export=gnn_repo is not None
    )
    output = Path(output)
    model, features, provenance = build_model(config)
    sources = render_sources(model, config, provenance)
    fixtures = config["data"]["fixtures"]
    export_record: dict[str, Any] | None = None
    if gnn_repo is not None:
        if gnn_python is None:
            raise ValueError("--gnn-repo requires --gnn-python")
        with tempfile.TemporaryDirectory(prefix="cascadia-gnn-") as temp:
            temp_dir = Path(temp)
            for key in ("source", "state_ids"):
                (temp_dir / FIXTURE_NAMES[key]).write_text(
                    sources[key], encoding="utf-8"
                )
            exported = temp_dir / FIXTURE_NAMES["artifact"]
            export_record = export_with_gnn(
                temp_dir / FIXTURE_NAMES["source"],
                temp_dir / FIXTURE_NAMES["state_ids"],
                exported,
                gnn_repo=gnn_repo,
                gnn_python=gnn_python,
                step_seconds=model.parameters.step_seconds,
            )
            artifact_text = exported.read_text(encoding="utf-8")
        artifact = GNNArtifact(artifact_text)
        export_record["source_sha256"] = sha256_bytes(sources["source"].encode("utf-8"))
        export_record["artifact_canonical_sha256"] = artifact.digest
        if refresh_fixtures:
            require_pinned_export(export_record)
            fixtures.mkdir(parents=True, exist_ok=True)
            for key in ("source", "state_ids", "domain"):
                (fixtures / FIXTURE_NAMES[key]).write_text(
                    sources[key], encoding="utf-8"
                )
            (fixtures / FIXTURE_NAMES["artifact"]).write_text(
                artifact_text, encoding="utf-8"
            )
            write_json(fixtures / FIXTURE_NAMES["export"], export_record)
    elif refresh_fixtures:
        raise ValueError(
            "--refresh-fixtures requires --gnn-repo so GNN produces the artifact"
        )
    problems = fixture_problems(model, sources, fixtures)
    if problems and gnn_repo is None:
        raise RuntimeError("Stale Cascadia fixtures: " + "; ".join(problems))
    if gnn_repo is None:
        artifact = GNNArtifact.load(fixtures / FIXTURE_NAMES["artifact"])
    elif (
        artifact.to_dict()["matrices"]
        != model.gnn_spec(model_name="check", annotation="check").float_matrices()
    ):
        raise RuntimeError("GNN export changed the compiled matrices")
    recorded_export = export_record or read_export_record(
        fixtures / FIXTURE_NAMES["export"]
    )
    result = run_closed_loop(
        artifact,
        initial_state=model.network.index()[
            model.landmarks[simulation["initial_state"]]
        ],
        steps=total,
        process_seed=simulation["process_seed"],
        agent_seed=simulation["agent_seed"],
        start=datetime.fromisoformat(simulation["start"]),
    )
    diagnostics = trace_diagnostics(artifact, result)
    summary = analyze(model, result, diagnostics)
    written = [
        write_json(output / "closed_loop.json", result.to_dict()),
        write_json(output / "diagnostics.json", diagnostics),
        write_json(output / "summary.json", summary),
        write_json(output / "domain.json", json.loads(sources["domain"])),
    ]
    (output / FIXTURE_NAMES["source"]).write_text(sources["source"], encoding="utf-8")
    written.append(output / FIXTURE_NAMES["source"])
    if figures:
        written += write_figures(
            output, config, model, features, result, diagnostics, summary
        )
    source_sha256 = sha256_bytes(sources["source"].encode("utf-8"))
    artifact_canonical_sha256 = artifact.digest
    manifest = {
        "schema_version": "geo-infer-act/cascadia-homing-run/1",
        "config": str(config["_path"].name),
        "reproduction": receipt,
        "config_sha256": config["_sha256"],
        "flowlines": provenance,
        "network_sha256": model.network.digest,
        "gnn_source_sha256": source_sha256,
        "artifact_canonical_sha256": artifact_canonical_sha256,
        "gnn_export": recorded_export,
        "gnn_pin": gnn_pin_report(
            recorded_export,
            source_sha256=source_sha256,
            artifact_canonical_sha256=artifact_canonical_sha256,
        ),
        "fixtures_fresh": not problems,
        # pymdp scores policies in JAX float32, so the JAX build is part of a run's identity.
        "versions": {
            "python": platform.python_version(),
            "inferactively-pymdp": version("inferactively-pymdp"),
            "jax": version("jax"),
            "jaxlib": version("jaxlib"),
            "h3": h3.__version__,
            "numpy": np.__version__,
        },
        "summary": summary,
        "files": {
            str(path.relative_to(output)): sha256_file(path) for path in sorted(written)
        },
    }
    write_json(output / "run_manifest.json", manifest)
    return manifest


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--gnn-repo", type=Path, help="GNN checkout used to export the artifact"
    )
    parser.add_argument("--gnn-python", type=Path, help="Python of the GNN environment")
    parser.add_argument(
        "--refresh-fixtures",
        action="store_true",
        help="Rewrite committed fixtures from this compile and GNN export",
    )
    parser.add_argument("--no-figures", action="store_true")
    parser.add_argument("--steps", type=int, help="Override the configured step count")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the pipeline and print the headline summary."""
    args = parse_args(argv)
    manifest = run(
        args.config,
        args.output,
        gnn_repo=args.gnn_repo,
        gnn_python=args.gnn_python,
        refresh_fixtures=args.refresh_fixtures,
        figures=not args.no_figures,
        steps=args.steps,
    )
    summary = manifest["summary"]
    print(
        json.dumps(
            {
                key: summary[key]
                for key in (
                    "entered_natal_step",
                    "reached_home_step",
                    "home_lower_bound_steps",
                    "final_posterior_home",
                    "final_posterior_natal",
                    "max_pymdp_identity_gap",
                    "prior_light_cone_violations",
                )
            },
            indent=1,
        )
    )
    print(
        f"wrote {len(manifest['files'])} files and run_manifest.json under {args.output}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
