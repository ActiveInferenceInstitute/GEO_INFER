"""Reconcile validated Homeward seed blocks and replay each on request."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import json

from homeward_batches import DESIGN, MANIFEST, blocks, check_block, validate_study
from homeward_experiment import _json, _publish, homing


def study_record(output: Path, *, replay=False):
    if any(
        p.is_symlink()
        for p in (output, output / DESIGN, output / MANIFEST, output / "batches")
    ):
        raise ValueError("linked study input")
    with (output / DESIGN).open("rb") as stream:
        design = validate_study(stream.read(65537))
    identities = {}
    reference = None
    revisions = []
    for path, batch in blocks(output, design):
        record = check_block(path, batch, replay)
        environment = record["environment"]
        revisions.append(environment["revision"])
        fingerprint = [
            record["models"],
            _json(path / "matrix/matrix_manifest.json")["owners"],
            {
                k: environment[k]
                for k in ("versions", "inputs", "platform", "architecture", "python")
            },
        ]
        if reference is not None and reference != fingerprint:
            raise ValueError("mixed models, implementations or runtimes across batches")
        reference = fingerprint
        identities[path.name] = homing.sha256_file(path / "experiment_manifest.json")
    if set(identities) != {p.name for p in (output / "batches").iterdir()}:
        raise ValueError("batch roster differs")
    return dict(
        schema_version="geo-infer-act/homeward-study-result/1",
        complete=True,
        native_claim_ready=False,
        design_sha256=homing.sha256_file(output / DESIGN),
        batches=identities,
        revisions=revisions,
        run_count=len(design.run.seeds) * len(design.cases),
        observed_steps=len(design.run.seeds) * len(design.cases) * design.run.steps,
    )


def presentation(output):
    return {
        n: homing.sha256_file(output / n)
        for n in ("dashboard.html", "analysis.json", "outcomes.csv")
    }


def finish(output):
    from homeward_results import build_results

    if (output / MANIFEST).is_symlink():
        raise ValueError("linked study manifest")
    if (output / MANIFEST).exists():
        check_study(output)
        return
    record = study_record(output)
    # A stopped writer must never leave scratch files in the closed inventory.
    # Publish whole files, with the manifest last as the completion marker.
    with TemporaryDirectory(dir=output.parent, prefix=".homeward-results-") as folder:
        stage = Path(folder)
        build_results(output, study=record, destination=stage)
        hashes = presentation(stage)
        _publish(stage / MANIFEST, dict(record, presentation=hashes))
        for name, digest in hashes.items():
            path = output / name
            if path.is_symlink() or (
                path.exists()
                and (not path.is_file() or homing.sha256_file(path) != digest)
            ):
                raise ValueError(f"partial study output differs: {name}")
        for name in (*hashes, MANIFEST):
            if not (output / name).exists():
                (stage / name).replace(output / name)


def check_study(output, *, replay=False):
    from homeward_results import projected_runs
    from homeward_analysis import analyze, csv_text

    record = study_record(output, replay=replay)
    record["presentation"] = presentation(output)
    if _json(output / MANIFEST) != record:
        raise ValueError("study manifest differs")
    design = _json(output / DESIGN)
    runs = projected_runs(output, design)[0]
    report = analyze(runs, design)
    if json.dumps(report, sort_keys=True) != json.dumps(
        _json(output / "analysis.json"), sort_keys=True
    ) or (output / "outcomes.csv").read_text(encoding="utf-8") != csv_text(report):
        raise ValueError("study outcomes differ from recorded trajectories")
    return dict(record, replayed=replay)
