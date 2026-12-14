"""Prepare an opt-in exporter and run Homeward designs through ACT's matrix runner.

The caller chooses a new output directory. Only experiment_manifest.json
publishes a complete experiment. The matrix has its own closed file inventory.
"""

from __future__ import annotations

from collections.abc import Callable
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Any
from zipfile import ZipFile

import cascadia_homing as homing
from geo_infer_act.core.gnn_contract import GNNArtifact, _unique_object
from geo_infer_act.models.river_homing import RiverHomingModel, compile_river_homing
from geo_infer_act.runners.homeward_design import (
    ExperimentDesign,
    ExperimentEnvironment,
    ExperimentModel,
    validate_design as validate_design,
)
from geo_infer_act.runners.model_matrix import check_model_matrix, create_model_matrix

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "data"
PIN = ROOT / homing.PIN_FILE
STUDY = DATA / "cascadia_seed_study_20261012.zip"
FILES = homing.FIXTURE_NAMES
RECEIPT = "experiment_manifest.json"
SCHEMA = "geo-infer-act/homeward-experiment-result/1"
GNN_REPOSITORY = "ActiveInferenceInstitute/Generalized_Notation_Notation"


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes(), object_pairs_hook=_unique_object)
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must be an object")
    return value


def _publish(path: Path, value: dict[str, Any]) -> None:
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temporary = Path(f.name)
        json.dump(value, f, allow_nan=False, indent=2, sort_keys=True)
        f.write("\n")
    temporary.replace(path)


def _command(
    cwd: Path, *args: str, env: dict[str, str] | None = None, timeout: int = 60
) -> str:
    result = subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, env=env, timeout=timeout
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()[-1200:]
        raise RuntimeError(f"{args[0]} exited {result.returncode}: {detail}")
    return result.stdout.strip()


def _check_checkout(repo: Path) -> str:
    pin = homing.read_gnn_pin(PIN)
    revision = _command(repo, "git", "rev-parse", "HEAD")
    if (
        revision != pin.revision
        or Path(_command(repo, "git", "rev-parse", "--show-toplevel")).resolve()
        != repo.resolve()
        or _command(repo, "git", "status", "--porcelain")
    ):
        raise RuntimeError(f"GNN must be clean at {pin.revision}. Run prepare-gnn.")
    return revision


def _exporter(tools: Path | None) -> tuple[Path, Path]:
    if tools is None or not (tools / "exporter.json").is_file():
        raise RuntimeError("Custom models require homeward.py prepare-gnn")
    record = _json(tools / "exporter.json")
    repo = Path(record["gnn_repo"])
    python = Path(record["gnn_python"])
    if (
        not python.is_absolute()
        or not python.is_file()
        or not repo.is_absolute()
        or _check_checkout(repo) != record["revision"]
        or homing.sha256_file(repo / "uv.lock") != record["lock_sha256"]
    ):
        raise RuntimeError("Exporter environment changed. Run prepare-gnn.")
    return repo, python


def gnn_ready(tools: Path) -> bool:
    """Check the prepared revision without downloading or installing anything."""
    try:
        _exporter(tools)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        subprocess.TimeoutExpired,
    ):
        return False
    return True


def prepare_gnn(
    tools: Path, *, gnn_repo: Path | None = None, gnn_python: Path | None = None
) -> dict[str, str]:
    """Explicit setup only. Never move a supplied checkout or sync into its venv."""
    if gnn_python is not None and gnn_repo is None:
        raise ValueError("--gnn-python requires --gnn-repo")
    pin = homing.read_gnn_pin(PIN)
    if _json(PIN)["repository"] != GNN_REPOSITORY or not pin.tag:
        raise RuntimeError("Expected the paired GNN repository and release tag")
    tools = tools.resolve()
    tools.mkdir(parents=True, exist_ok=True)
    repo = gnn_repo.resolve(strict=True) if gnn_repo is not None else tools / "gnn"
    if gnn_repo is None and not repo.exists():
        _command(
            tools,
            "git",
            "clone",
            "--depth",
            "1",
            "--filter=blob:none",
            "--sparse",
            "--branch",
            pin.tag,
            f"https://github.com/{GNN_REPOSITORY}.git",
            "gnn",
            timeout=600,
        )
        _command(repo, "git", "sparse-checkout", "set", "src", "LICENSES", timeout=600)
    revision = _check_checkout(repo)
    if gnn_python is None:
        env = os.environ.copy()
        for name in ("VIRTUAL_ENV", "UV_PYTHON", "UV_PROJECT", "UV_WORKING_DIRECTORY"):
            env.pop(name, None)
        venv = tools / "exporter-venv"
        marker = tools / ".homeward-venv"
        if venv.is_symlink():
            raise ValueError("Refusing a linked exporter environment")
        if venv.exists() and not marker.exists():
            # A previous completed preparation has a receipt identifying its venv.
            receipt = tools / "exporter.json"
            if not receipt.is_file() or _json(receipt).get("gnn_python") != str(
                venv / "bin/python"
            ):
                raise ValueError(
                    "Existing exporter-venv is unowned. Choose a new --tools directory."
                )
        if not marker.exists():
            with marker.open("x", encoding="utf-8") as stream:
                stream.write("Homeward-managed exporter-venv\n")
        env["UV_PROJECT_ENVIRONMENT"] = str(venv)
        _command(
            repo,
            "uv",
            "sync",
            "--locked",
            "--extra",
            "geo-infer",
            "--no-default-groups",
            env=env,
            timeout=900,
        )
        gnn_python = venv / "bin" / "python"
    # Resolving the symlink would bypass the supplied venv.
    python = gnn_python.absolute()
    with TemporaryDirectory(dir=tools) as scratch:
        artifact = Path(scratch) / FILES["artifact"]
        provenance = homing.export_with_gnn(
            DATA / FILES["source"],
            DATA / FILES["state_ids"],
            artifact,
            gnn_repo=repo,
            gnn_python=python,
            step_seconds=homing.load_config()["parameters"]["step_seconds"],
        )
        homing.require_pinned_export(provenance)
        if artifact.read_bytes() != (DATA / FILES["artifact"]).read_bytes():
            raise RuntimeError(
                "Pinned exporter did not reproduce the reference artifact bytes"
            )
    _check_checkout(repo)
    record = {
        "gnn_repo": str(repo),
        "gnn_python": str(python),
        "revision": revision,
        "tag": pin.tag,
        "lock_sha256": homing.sha256_file(repo / "uv.lock"),
        "python_version": provenance["gnn_python"],
        "h3_version": provenance["gnn_h3"],
    }
    _publish(tools / "exporter.json", record)
    return record


def _retained(preset: str) -> dict[str, bytes]:
    """Read exactly five preset members, each bound to the retained study manifest."""
    if preset == "reference":
        return {name: (DATA / name).read_bytes() for name in FILES.values()}
    manifest = STUDY.with_name(STUDY.stem + "_manifest.json")
    with ZipFile(STUDY) as archive:
        prefix = STUDY.stem + "_final/"
        names = archive.namelist()
        if (
            len(names) != len(set(names))
            or archive.read(prefix + "study_manifest.json") != manifest.read_bytes()
        ):
            raise ValueError(
                "retained study manifest differs or contains duplicate entries"
            )
        record = _json(manifest)
        if record["complete"] is not True or record["qualified"] is not True:
            raise ValueError("retained study was not qualified")
        files = {}
        for name in FILES.values():
            member = f"{preset}/{name}"
            data = archive.read(prefix + member)
            if homing.sha256_bytes(data) != record["files"][member]:
                raise ValueError(f"retained model digest differs: {member}")
            files[name] = data
        return files


def _model_sources(item: ExperimentModel) -> tuple[RiverHomingModel, dict[str, str]]:
    config = homing.load_config()
    reference, _, provenance = homing.build_model(config)
    model = compile_river_homing(
        reference.network, item.compile_parameters(config["parameters"])
    )
    if model.network.index()[model.landmarks["sea"]] != 0:
        raise ValueError("Smith River sea cell order changed")
    return model, homing.render_sources(model, config, provenance)


def _write_model(item: ExperimentModel, folder: Path, tools: Path | None) -> None:
    folder.mkdir()
    if item.preset != "custom":
        for name, data in _retained(item.preset).items():
            (folder / name).write_bytes(data)
        return
    model, sources = _model_sources(item)
    for key, content in sources.items():
        (folder / FILES[key]).write_text(content, encoding="utf-8")
    repo, python = _exporter(tools)
    source = folder / FILES["source"]
    artifact = folder / FILES["artifact"]
    export = homing.export_with_gnn(
        source,
        folder / FILES["state_ids"],
        artifact,
        gnn_repo=repo,
        gnn_python=python,
        step_seconds=model.parameters.step_seconds,
    )
    _check_checkout(repo)
    homing.require_pinned_export(export)
    assert tools is not None
    prepared = _json(tools / "exporter.json")
    if (
        export["gnn_python"] != prepared["python_version"]
        or export["gnn_h3"] != prepared["h3_version"]
    ):
        raise RuntimeError("Exporter versions changed. Run prepare-gnn.")
    export["source_sha256"] = homing.sha256_file(source)
    export["artifact_canonical_sha256"] = GNNArtifact.load(artifact).digest
    export["gnn_lock_sha256"] = homing.sha256_file(repo / "uv.lock")
    homing.write_json(folder / FILES["export"], export)


LEGACY_EXPORTER = "574a43ed25670d52e1e6c0a8418ab25cb2f47041"
LEGACY_REFERENCE_RECORD = (
    "fbf319014e75eae040ddcc6e34cb6c60206ac3139fc22a84d78dea33d73c463d"
)


def _verify_model(
    item: ExperimentModel, folder: Path, *, allow_archive: bool = False
) -> dict[str, str]:
    model, sources = _model_sources(item)
    problems = homing.fixture_problems(model, sources, folder)
    if problems:
        raise ValueError("; ".join(problems))
    export_path = folder / FILES["export"]
    export = _json(export_path)
    legacy = (
        allow_archive
        and export.get("gnn_revision") == LEGACY_EXPORTER
        and export.get("gnn_tag") == "v6.0.0"
    )
    if item.preset != "custom":
        for name, data in _retained(item.preset).items():
            if (
                item.preset == "reference"
                and legacy
                and name == FILES["export"]
                and homing.sha256_file(export_path) == LEGACY_REFERENCE_RECORD
            ):
                continue
            if data != (folder / name).read_bytes():
                raise ValueError(f"preset bytes differ: {item.name}/{name}")
    artifact = folder / FILES["artifact"]
    canonical = GNNArtifact.load(artifact).digest
    if (
        export["gnn_dirty"] is not False
        or export["source_sha256"] != homing.sha256_file(folder / FILES["source"])
        or export["artifact_canonical_sha256"] != canonical
    ):
        raise ValueError(f"export binding differs: {item.name}")
    if item.preset in ("custom", "reference") and not legacy:
        homing.require_pinned_export(export)
    return {
        "preset": item.preset,
        "origin": {"custom": "pinned_export", "reference": "reference_fixture"}.get(
            item.preset, STUDY.name
        ),
        "gnn_revision": export["gnn_revision"],
        "artifact_sha256": canonical,
        "input_sha256": homing.sha256_file(artifact),
    }


def _inventory(output: Path, design: ExperimentDesign) -> dict[str, str]:
    names = {"experiment.json", "matrix/matrix_manifest.json"}
    names.update(
        f"models/{item.name}/{name}"
        for item in design.models
        for name in FILES.values()
    )
    if (
        output.is_symlink()
        or (output / "models").is_symlink()
        or (output / "matrix").is_symlink()
    ):
        raise ValueError("experiment directory cannot be a symlink")
    for path in (output / "models").rglob("*"):
        if path.is_symlink() or (
            path.is_file() and path.relative_to(output).as_posix() not in names
        ):
            raise ValueError("unexpected model file or symlink")
    inventory = {}
    for name in sorted(names):
        path = output / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"missing or linked experiment file: {name}")
        inventory[name] = homing.sha256_file(path)
    return inventory


def _environment() -> dict[str, Any]:
    try:
        revision = _command(ROOT, "git", "rev-parse", "HEAD")
        dirty = bool(
            _command(ROOT, "git", "status", "--porcelain", "--", "GEO-INFER-ACT")
        )
    except (OSError, RuntimeError):
        revision = dirty = None
    owners = [
        Path(__file__).resolve(),
        Path(homing.__file__).resolve(),
        ROOT / "GEO-INFER-ACT/src/geo_infer_act/runners/homeward_design.py",
        ROOT / "GEO-INFER-ACT/src/geo_infer_act/models/river_homing.py",
        ROOT / "GEO-INFER-ACT/src/geo_infer_act/models/river_homing_study.py",
        homing.DEFAULT_CONFIG,
        PIN,
        ROOT / "uv.lock",
    ]
    return {
        "revision": revision,
        "act_dirty": dirty,
        "platform": platform.system(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "versions": {
            name: version(name)
            for name in (
                "inferactively-pymdp",
                "jax",
                "jaxlib",
                "h3",
                "numpy",
                "pydantic",
            )
        },
        "inputs": {
            p.relative_to(ROOT).as_posix(): homing.sha256_file(p) for p in owners
        },
    }


def _check_traces(output: Path, design: ExperimentDesign) -> None:
    """Reconstruct the agent update independently and verify process support."""
    from types import SimpleNamespace
    from homeward_evidence import matrix_values, trace_problems

    domains = {
        m.name: _json(output / "models" / m.name / FILES["domain"])
        for m in design.models
    }
    models = {
        name: {"values": matrix_values(domain)} for name, domain in domains.items()
    }
    for case in design.cases:
        for seed in design.run.seeds:
            folder = output / "matrix" / "pairs" / case.name / f"seed_{seed}"
            loop = _json(folder / "closed_loop.json")
            if (
                loop["process_seed"] != seed
                or loop["agent_seed"] != design.run.agent_seed
                or len(loop["true_states"]) != design.run.steps
                or loop["true_states"][0] != 0
            ):
                raise ValueError("seed, starting cell or observation count differs")
            run = SimpleNamespace(
                closed_loop=loop,
                domain=domains[case.agent],
                diagnostics=json.loads(
                    (folder / "policy_terms.json").read_bytes(),
                    object_pairs_hook=_unique_object,
                ),
            )
            problems = trace_problems(run, models[case.agent], models[case.process])
            if problems:
                raise ValueError(f"{case.name} seed {seed}: {problems[0]}")


def _verify(output: Path, design: ExperimentDesign, *, replay: bool) -> dict[str, Any]:
    files = _inventory(output, design)
    models = {
        item.name: _verify_model(
            item, output / "models" / item.name, allow_archive=True
        )
        for item in design.models
    }
    matrix = check_model_matrix(output / "matrix", replay=replay)
    _check_traces(output, design)
    if matrix.design != design.matrix():
        raise ValueError("model matrix design differs from experiment")
    for identity in matrix.models:
        metadata = models[identity.name]
        if (
            identity.input_sha256 != metadata["input_sha256"]
            or identity.artifact_sha256 != metadata["artifact_sha256"]
        ):
            raise ValueError(f"matrix model differs from experiment: {identity.name}")
    return {
        "schema_version": SCHEMA,
        "complete": True,
        "native_claim_ready": False,
        "files": files,
        "models": models,
        "run_count": len(design.cases) * len(design.run.seeds),
        "observed_steps": len(design.cases) * len(design.run.seeds) * design.run.steps,
    }


def exporter_status(models, pin):
    """Retained presets keep their historical producer independently of the current pin."""
    return {
        name: (
            "retained_archive"
            if m["preset"] not in ("custom", "reference")
            else "current_pin"
            if m["gnn_revision"] == pin
            else "archived_pin"
        )
        for name, m in models.items()
    }


def check_experiment(output: Path, *, replay: bool = False) -> dict[str, Any]:
    """Inspect a closed experiment. Replay additionally executes every frozen pair."""
    path = output / RECEIPT
    if (
        output.is_symlink()
        or path.is_symlink()
        or (output / "experiment.json").is_symlink()
    ):
        raise ValueError("refusing a linked experiment or manifest")
    record = _json(path)
    with (output / "experiment.json").open("rb") as stream:
        design = validate_design(stream.read(65537))
    evidence = _verify(output, design, replay=replay)
    environment = ExperimentEnvironment.model_validate(
        record.get("environment")
    ).model_dump()
    current = _environment()
    if any(environment[k].keys() != current[k].keys() for k in ("inputs", "versions")):
        raise ValueError("missing or invalid experiment environment")
    if json.dumps(record, sort_keys=True, allow_nan=False) != json.dumps(
        dict(evidence, environment=environment), sort_keys=True, allow_nan=False
    ):
        raise ValueError("experiment manifest or model inventory differs")
    pin = homing.read_gnn_pin(PIN).revision
    statuses = exporter_status(record["models"], pin)
    relevant = set(statuses.values()) - {"retained_archive"}
    current_exporter = (relevant == {"current_pin"}) if relevant else None
    return dict(
        record,
        replayed=replay,
        environment_matches=environment == current,
        current_exporter=current_exporter,
        exporter_status=statuses,
    )


def run_experiment(
    design: ExperimentDesign,
    output: Path,
    *,
    tools: Path | None = None,
    progress: Callable[[str], None] | None = None,
) -> Path:
    """Create one immutable attempt. Failures are retained without a success marker."""
    design = validate_design(design.model_dump_json(exclude_none=True))
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"choose a new experiment directory: {output}")
    if any(item.preset == "custom" for item in design.models):
        _exporter(tools)
    environment = _environment()
    output.mkdir(parents=True, exist_ok=False)
    folder = output.resolve()
    try:
        (folder / "experiment.json").write_text(
            design.model_dump_json(exclude_none=True, indent=2) + "\n", encoding="utf-8"
        )
        models = folder / "models"
        models.mkdir()
        for item in design.models:
            if progress:
                progress(f"Preparing {item.name}")
            _write_model(item, models / item.name, tools)
            _verify_model(item, models / item.name)
        if progress:
            progress(
                f"Running {len(design.cases) * len(design.run.seeds)} trajectories"
            )
        create_model_matrix(design.matrix(), models, folder / "matrix")
        if progress:
            progress("Checking model identities and completed trajectories")
        record = _verify(folder, design, replay=False)
        if environment["inputs"] != _environment()["inputs"]:
            raise RuntimeError("experiment sources changed during execution")
        _publish(folder / RECEIPT, dict(record, environment=environment))
    except Exception as error:
        _publish(
            folder / "failure.json",
            {
                "complete": False,
                "error_type": type(error).__name__,
                "error": str(error),
            },
        )
        raise
    return output / RECEIPT
