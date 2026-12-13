"""Build the offline viewer from local assets and digest-bound historical traces."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ARCHIVES = {
    "cascadia_seed_study_20261012": "eb9dc83fd91b0f6e366169442eccb5e15776f95982625443a3e770474b51f220",
    "model_matrix_20261014": "3b0d78324574dbe528e1a50ab50f0928c8b6dc8cb3fc6152af3a3861b7e3dd1d",
}


def assemble(template: str) -> str:
    """Inline only the known files, independently of the working directory."""
    for asset in (
        "homeward.css",
        "homeward_model.css",
        "homeward_cues.css",
        "homeward_cues.js",
        "homeward_math.js",
        "homeward_model.js",
        "homeward_workings.js",
        "homeward_replay.js",
        "homeward_lab.js",
        "homeward_ensemble.js",
        "homeward_evidence.js",
    ):
        marker = f"__{asset}__"
        if marker in template:
            template = template.replace(
                marker, (HERE / asset).read_text(encoding="utf-8")
            )
    return template


def _edition(name: str) -> dict[str, bytes]:
    data = (HERE / "data" / f"{name}.zip").read_bytes()
    if hashlib.sha256(data).hexdigest() != ARCHIVES[name]:
        raise ValueError(f"Historical archive digest mismatch: {name}")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {
            key.split("/", 1)[1]: archive.read(key)
            for key in archive.namelist()
            if not key.endswith("/")
        }


def compatible(domain: dict, other: dict) -> bool:
    """A common step and cell index must have the same meaning on both maps."""
    return all(
        domain[k] == other[k]
        for k in (
            "network_sha256",
            "step_seconds",
            "action_labels",
            "observation_labels",
            "landmarks",
        )
    ) and [c["cell"] for c in domain["network"]["cells"]] == [
        c["cell"] for c in other["network"]["cells"]
    ]


def history(domain: dict) -> list[dict]:
    study, matrix = map(_edition, ARCHIVES)
    study_design = json.loads(study["study_manifest.json"])["design"]
    matrix_design = json.loads(matrix["matrix_design.json"])
    models = {}
    runs = []

    def collect(edition, path, group, name, design):
        for seed in design["seeds"]:
            data = json.loads(edition[f"{path}/seed_{seed}/closed_loop.json"])
            trace = data["trace"]
            frames = trace["steps"]
            if (
                trace["state_ids"] != [c["cell"] for c in domain["network"]["cells"]]
                or len(frames) != design["steps"]
                or seed != data["process_seed"]
            ):
                raise ValueError("Historical trajectory differs from its design")
            runs.append(
                dict(
                    group=group,
                    name=name,
                    seed=seed,
                    truth=data["true_states"],
                    action=[f["action"] for f in frames],
                    posterior=[f["posterior"] for f in frames],
                )
            )

    for condition in study_design["conditions"]:
        stem = f"{condition}/smith_river_homing."
        sidecar = json.loads(study[stem + "domain.json"])
        if not compatible(domain, sidecar):
            raise ValueError("The historical study uses a different domain")
        if (
            sidecar["gnn_source_sha256"]
            != hashlib.sha256(study[stem + "gnn.md"]).hexdigest()
        ):
            raise ValueError("Historical model source mismatch")
        models[hashlib.sha256(study[stem + "geo-infer.json"]).hexdigest()] = sidecar
        collect(study, condition, "Study", condition, study_design)
    for model in matrix_design["models"]:
        digest = hashlib.sha256(
            matrix[f"models/{model['name']}.geo-infer.json"]
        ).hexdigest()
        if digest not in models:
            raise ValueError("Historical matrix has no verified map")
    for case in matrix_design["cases"]:
        collect(
            matrix,
            "pairs/" + case["name"],
            "Matrix",
            case["name"],
            matrix_design["run"],
        )
    return runs


def enrich(payload: dict[str, Any], run_dir: Path) -> None:
    """Comparison data is optional. Never imply historical replay certification."""
    try:
        payload["comparisons"] = history(
            json.loads((run_dir / "domain.json").read_bytes())
        )
        payload["archives"] = ARCHIVES
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
        payload["history_error"] = str(exc)
        payload["comparisons"] = []
