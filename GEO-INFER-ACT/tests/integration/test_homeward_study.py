"""Check paired estimands, interruption recovery and exported delivery integrity."""

from __future__ import annotations

from pathlib import Path
import json
import shutil
import sys
from zipfile import ZipFile

import pytest

from geo_infer_act.runners.homeward_design import validate_study

EXAMPLE = Path(__file__).resolve().parents[2] / "examples/cascadia"


@pytest.fixture(scope="module")
def lab():
    sys.path.insert(0, str(EXAMPLE))
    try:
        import homeward_analysis
        import homeward_batches
        import homeward_study
        import homeward_delivery

        yield homeward_analysis, homeward_batches, homeward_study, homeward_delivery
    finally:
        sys.path.remove(str(EXAMPLE))


def test_paired_design_limits():
    study = validate_study((EXAMPLE / "homeward_study.json").read_bytes())
    left, right = study.batches()
    assert left.run.seeds + right.run.seeds == tuple(range(32))
    assert left.cases == right.cases and len(left.cases) == 6
    assert len(left.cases) * len(left.run.seeds) * left.run.steps == 4608
    assert (
        len(validate_study((EXAMPLE / "homeward_sensitivity.json").read_bytes()).cases)
        == 5
    )
    data = study.model_dump(mode="json", exclude_none=True)
    for mutation in (
        dict(batch_size=0),
        dict(batch_size=32),
        dict(run={"seeds": list(range(16)) + [0]}),
        dict(batch_size=1, run={"seeds": list(range(64)), "steps": 512}),
        dict(run={"seeds": [-1]}),
        dict(output="/tmp"),
    ):
        with pytest.raises(ValueError):
            validate_study(json.dumps(data | mutation).encode())
    with pytest.raises(ValueError):
        validate_study(b'{"run":0,"run":1}')


def test_paired_outcomes_keep_nonarrivals(lab):
    analysis = lab[0]
    cases = [dict(name=n, agent="a", process=n) for n in ("normal", "blocked")]
    design = dict(cases=cases, run=dict(seeds=[0, 7], steps=4))

    def trajectory(i, seed, visit, distance):
        return dict(
            **cases[i],
            seed=seed,
            events=dict(reached_home_step=visit, process_to_home=distance),
            steps=dict(
                count=4,
                step_hours=6,
                mass_home=[0.5] * 4,
                action=[2] * 4,
                brier=[0.4] * 4,
                posterior_entropy=[0.3] * 4,
                mass_true=[0.5, 0, 0.25, 0.1],
            ),
        )

    runs = [
        trajectory(0, 7, 1, 1),
        trajectory(1, 0, None, None),
        trajectory(0, 0, None, 1),
        trajectory(1, 7, None, None),
    ]
    report = analysis.analyze(runs, design)
    a, b = report["cases"]
    assert (
        a["arrivals"],
        a["censored"],
        a["mean_hours_among_arrivals"],
        a["restricted_hours"],
    ) == (1, 1, 6, 12)
    assert a["cumulative"] == [0, 1, 1, 1]
    assert b["arrival_difference"] == -0.5 and b["restricted_hours_difference"] == 6
    assert b["unreachable"] == 2 and b["censored"] == 0 and b["zero_mass_steps"] == 2
    assert b["mean_hours_among_arrivals"] is None
    assert report["outcomes"][0]["seed"] == 0
    assert len(analysis.csv_text(report).splitlines()) == 5
    for invalid in (
        runs[:-1],
        runs + [runs[0]],
        runs[:-1] + [trajectory(1, 7, 0, None)],
    ):
        with pytest.raises(ValueError):
            analysis.analyze(invalid, design)


def test_study_resume_and_sealed_delivery(tmp_path, lab):
    _, batches, study, delivery = lab
    raw = json.loads((EXAMPLE / "homeward_study.json").read_text())
    raw.update(
        models=raw["models"][:1],
        cases=raw["cases"][:1],
        run={"seeds": [0, 7], "steps": 1},
        batch_size=1,
    )
    design = validate_study(json.dumps(raw).encode())
    root = tmp_path / "study"

    def interrupt(line):
        if "Running batch 2" in line:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        batches.run_blocks(design, root, None, interrupt)
    frozen = root / "batches/001/experiment_manifest.json"
    stamp = frozen.stat().st_mtime_ns
    other = validate_study(json.dumps(raw | dict(batch_size=2)).encode())
    with pytest.raises(ValueError, match="design changed"):
        batches.run_blocks(other, root, None, print, resume=True)
    batches.run_blocks(design, root, None, print, resume=True)
    assert frozen.stat().st_mtime_ns == stamp
    # Simulate interruption between individual output moves. A partial
    # publication can be reused only when every published byte still matches.
    import homeward_results

    stage = tmp_path / ".homeward-results-stopped"
    stage.mkdir()
    homeward_results.build_results(
        root, study=study.study_record(root), destination=stage
    )
    assert not (root / "dashboard.html").exists()
    (stage / "unfinished").touch()
    published = root / "dashboard.html"
    (stage / "dashboard.html").replace(published)
    saved = published.stat().st_mtime_ns
    (root / "outcomes.csv").write_text("changed")
    with pytest.raises(ValueError, match="partial study output differs"):
        study.finish(root)
    assert not (root / study.MANIFEST).exists()
    assert not (root / "analysis.json").exists()
    (root / "outcomes.csv").unlink()
    study.finish(root)
    assert published.stat().st_mtime_ns == saved
    batches.run_blocks(design, root, None, print, resume=True)
    study.finish(root)
    archive = delivery.seal(root, resume=True)
    checksum = root / delivery.CHECKSUM
    checksum.unlink()
    delivery.seal(root, resume=True)
    assert checksum.is_file()
    original = (root / "dashboard.html").read_bytes()
    (root / "dashboard.html").write_text("tampered")
    with pytest.raises(ValueError, match="manifest"):
        study.finish(root)
    with pytest.raises(ValueError, match="digest"):
        delivery.seal(root, resume=True)
    (root / "dashboard.html").write_bytes(original)
    assert study.check_study(root, replay=True)["run_count"] == 2
    extracted = tmp_path / "opened"
    with ZipFile(archive) as z:
        z.extractall(extracted)
    delivery.verify(extracted)
    assert study.check_study(extracted)["observed_steps"] == 2
    rebuilt = tmp_path / "rebuilt"
    before = delivery.digest(archive)
    receipt = delivery.rebuild(extracted, rebuilt)
    assert receipt["run_count"] == 2 and receipt["replayed"] is False
    assert receipt["delivery_verified"] and receipt["scientific_files_preserved"] > 0
    assert receipt["dashboard_sha256"] == delivery.digest(rebuilt / "dashboard.html")
    inventory = extracted / delivery.INVENTORY
    saved = inventory.read_bytes()
    inventory.unlink()
    with pytest.raises(ValueError, match="delivery.json"):
        delivery.rebuild(extracted, tmp_path / "legacy")
    assert not (tmp_path / "legacy").exists()
    inventory.write_bytes(saved)
    assert delivery.digest(archive) == before
    assert delivery.verify(rebuilt)["study.json"] == delivery.digest(
        root / "study.json"
    )
    assert "Inside the model" in (rebuilt / "dashboard.html").read_text()
    with pytest.raises(ValueError, match="new output"):
        delivery.rebuild(root, rebuilt)
    with pytest.raises(ValueError, match="outside"):
        delivery.rebuild(root, root / "subfolder")
    page = extracted / "dashboard.html"
    page.write_text("changed")
    with pytest.raises(ValueError, match="digest"):
        delivery.verify(extracted)
    with pytest.raises(ValueError, match="digest"):
        delivery.rebuild(extracted, tmp_path / "refused")
    assert not (tmp_path / "refused").exists()
    shutil.copyfile(root / "dashboard.html", page)
    (extracted / "extra").touch()
    with pytest.raises(ValueError, match="unexpected"):
        delivery.verify(extracted)
    with ZipFile(archive, "a") as z:
        z.writestr("extra", "changed")
    with pytest.raises(ValueError, match="ZIP digest"):
        delivery.verify(root)
