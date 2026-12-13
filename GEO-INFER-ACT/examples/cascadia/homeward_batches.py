"""Run bounded blocks of paired seeds, atomically checkpointing verified blocks."""

from __future__ import annotations

from pathlib import Path
from collections.abc import Callable
from uuid import uuid4

import homeward_experiment as experiment
from geo_infer_act.runners.homeward_design import (
    StudyDesign,
    validate_design,
    validate_study,
)

DESIGN = "study.json"
MANIFEST = "study_manifest.json"


def blocks(folder: Path, design: StudyDesign):
    for i, batch in enumerate(design.batches(), 1):
        yield folder / "batches" / f"{i:03}", batch


def check_block(path, batch, replay=False):
    if path.is_symlink() or (path / "experiment.json").is_symlink():
        raise ValueError("linked study batch")
    if validate_design((path / "experiment.json").read_bytes()) != batch:
        raise ValueError("study batch differs from the specified seed grid or model")
    return experiment.check_experiment(path, replay=replay)


def run_blocks(
    design: StudyDesign,
    output: Path,
    tools: Path | None,
    progress: Callable[[str], None],
    *,
    resume: bool = False,
):
    """Never combine changed designs, changed producers, or partial executions."""
    if (
        output.is_symlink()
        or (output / "batches").is_symlink()
        or (output / DESIGN).is_symlink()
    ):
        raise ValueError("linked study path")
    if output.exists():
        if not resume:
            raise ValueError("choose a new output or resume an unfinished study")
        if validate_study((output / DESIGN).read_bytes()) != design:
            raise ValueError("study design changed since interruption")
    else:
        output.mkdir(parents=True)
        experiment._publish(
            output / DESIGN, design.model_dump(mode="json", exclude_none=True)
        )
    if (output / MANIFEST).exists():
        # finish() verifies the entire published scientific inventory before
        # delivery resumes. No missing input may be recreated in this state.
        return
    if any(
        (output / n).exists()
        for n in ("delivery.json", "experiment.zip", "experiment.zip.sha256")
    ):
        raise ValueError("delivery without study manifest")
    (output / "batches").mkdir(exist_ok=True)
    batches = list(blocks(output, design))
    for n, (path, batch) in enumerate(batches, 1):
        progress(f"Running batch {n} of {len(batches)} · {len(batch.run.seeds)} seeds")
        if not path.exists():
            # An interrupted write stays outside the deliverable. Only verified
            # directories move into the study. The rename is on the same volume.
            scratch = output.with_name(f".{output.name}-batch-{n}-{uuid4().hex}")
            experiment.run_experiment(batch, scratch, tools=tools)
            check_block(scratch, batch)
            scratch.rename(path)
        else:
            receipt = check_block(path, batch)
            current = experiment._environment()
            if any(
                receipt["environment"][k] != current[k]
                for k in ("inputs", "versions", "python", "architecture", "platform")
            ):
                raise ValueError("study runtime or source inputs changed")
            if (
                experiment._json(path / "matrix/matrix_manifest.json")["owners"]
                != experiment_owners()
            ):
                raise ValueError("matrix execution owners changed")
        progress(f"Checking batch {n} of {len(batches)} · retained")


def experiment_owners():
    from geo_infer_act.runners.model_matrix import _owners

    return _owners()
