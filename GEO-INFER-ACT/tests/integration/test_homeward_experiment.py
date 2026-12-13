"""Exercise real Homeward designs, sealed matrix replay and bounded export inputs."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

from geo_infer_act.runners.homeward_design import validate_design


@pytest.fixture(scope="module")
def backend():
    directory = str(Path(__file__).resolve().parents[2] / "examples/cascadia")
    sys.path.insert(0, directory)
    try:
        import homeward_experiment

        yield homeward_experiment
    finally:
        sys.path.remove(directory)


def recipe(*presets: str) -> dict:
    return {
        "schema_version": "geo-infer-act/homeward-experiment/1",
        "models": [{"name": p, "preset": p} for p in presets],
        "cases": [{"name": p, "agent": p, "process": presets[0]} for p in presets],
        "run": {"steps": 1, "seeds": [7], "agent_seed": 0},
    }


def test_bounds_and_path_free_models():
    request = recipe("reference")
    design = validate_design(request)
    assert design.matrix().run.initial_state == 0
    assert design == validate_design(design.model_dump_json(exclude_none=True))
    for change in (
        {"steps": 0},
        {"steps": 513},
        {"seeds": [True]},
        {"seeds": [2**32]},
        {"seeds": [7, 7]},
        {"steps": 512, "seeds": list(range(17))},
        {"seeds": list(range(65))},
        {"agent_seed": 2**32 - 512},
        {"initial_state": 1},
        {"steps": None},
    ):
        with pytest.raises(ValueError):
            validate_design(request | {"run": change})
    with pytest.raises(ValueError, match="Duplicate"):
        validate_design('{"models":[], "models":[]}')
    with pytest.raises(ValueError, match="64 KiB"):
        validate_design(b" " * 65537)
    for change in (
        {"name": "../other"},
        {"artifact": "/absolute"},
        {"preset": "custom"},
        {"parameters": {}},
        {"parameters": None},
    ):
        with pytest.raises(ValueError):
            validate_design(request | {"models": [request["models"][0] | change]})


@pytest.mark.parametrize(
    "parameters",
    [
        {},
        {"step_seconds": 60},
        {"odor_likelihood": [["1", "0", "1"]] * 3},
        {"habitat_likelihood": [["1/2", "1/2"]] * 4},
        {"hold_drift": "1/128"},
        {"turn_move": "2/3"},
        {"upstream_move": 0.5},
        {"downstream_move": "1/0"},
        {"habit": ["0", "1/4", "1/4", "1/2"]},
        {"home_preference": 8.25},
        {"home_preference": 0.125},
        {"home_preference": True},
        {"odor_preference": [-9, 0, 1]},
        {"odor_preference": [1, 2]},
    ],
)
def test_invalid_custom_controls(parameters):
    request = recipe("custom")
    request["models"][0]["parameters"] = parameters
    with pytest.raises(ValueError):
        validate_design(request)


def test_custom_extremes_require_explicit_preparation(backend, tmp_path):
    request = recipe("custom")
    request["models"][0]["parameters"] = {
        "home_preference": 8,
        "odor_preference": [-8, 0, 0.25],
        "turn_move": "63/64",
        "upstream_move": "0",
        "hold_drift": "1",
        "habit": ["1/64", "1/64", "1/64", "61/64"],
        "odor_likelihood": [["1", "0", "0"]] * 3,
        "habitat_likelihood": [["1/4"] * 4] * 4,
    }
    design = validate_design(request)
    parameters = design.models[0].compile_parameters({})
    assert parameters.turn_move == 63 / 64
    assert parameters.odor_preference == (-8, 0, 0.25)
    assert not backend.gnn_ready(tmp_path)
    output = tmp_path / "new"
    with pytest.raises(RuntimeError, match="prepare-gnn"):
        backend.run_experiment(design, output)
    assert not output.exists()
    with pytest.raises(ValueError, match="requires --gnn-repo"):
        backend.prepare_gnn(tmp_path, gnn_python=Path(sys.executable))


def test_retained_only_experiment_has_no_active_exporter(backend, tmp_path):
    edition = tmp_path / "historical"
    backend.run_experiment(validate_design(recipe("uniform_habit")), edition)
    record = backend.check_experiment(edition)
    assert record["exporter_status"] == {"uniform_habit": "retained_archive"}
    assert record["current_exporter"] is None


def test_presets_matrix_replay_and_integrity(backend, tmp_path):
    request = recipe("reference", "uniform_habit", "uninformative_odor")
    design = validate_design(request)
    edition = tmp_path / "experiment"
    progress = []
    manifest = backend.run_experiment(design, edition, progress=progress.append)
    assert len(progress) == 5
    assert json.loads(manifest.read_bytes())["complete"] is True
    with pytest.raises(FileExistsError):
        backend.run_experiment(design, edition)
    # Presentation is separate from the closed scientific matrix and model roster.
    import homeward_results

    page = homeward_results.build_results(edition).read_text()
    data = json.loads(page.split('id="homeward-data">')[1].split("</script>")[0])
    assert len(data["comparisons"]) == 32
    assert len(data["experiments"]) == 3
    for item in data["experiments"]:
        assert item["events"]["home_censored"]
        assert item["events"]["start_to_home"] == 14
        assert item["events"]["process_to_home"] == 14
        assert item["events"]["home_depth"] == 13
        assert item["steps"]["count"] == 1
    movement = data["models"]["reference"]["values"]["B"]
    for target, row in enumerate(movement):
        row[0] = [float(target == 0)] * 4
    assert homeward_results.transition_depths(movement, [0])[25] is None
    record = backend.check_experiment(edition, replay=True)
    assert record["replayed"] is True
    assert record["run_count"] == record["observed_steps"] == 3
    assert record["models"]["reference"]["origin"] == "reference_fixture"
    assert record["current_exporter"] is True
    assert record["exporter_status"]["reference"] == "current_pin"
    assert record["exporter_status"]["uniform_habit"] == "retained_archive"
    assert (
        backend.exporter_status(record["models"], "other")["reference"]
        == "archived_pin"
    )
    assert record["models"]["uniform_habit"]["origin"] == backend.STUDY.name
    for name in (
        "experiment.json",
        "matrix/comparison.html",
        "models/uniform_habit/smith_river_homing.domain.json",
    ):
        path = edition / name
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        with pytest.raises(ValueError):
            backend.check_experiment(edition)
        path.write_bytes(original)
    receipt = json.loads(manifest.read_bytes())
    original = receipt["environment"]["act_dirty"]
    receipt["environment"]["act_dirty"] = "false"
    manifest.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="act_dirty"):
        backend.check_experiment(edition)
    receipt["environment"]["act_dirty"] = original
    receipt["files"] = {}
    manifest.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="inventory"):
        backend.check_experiment(edition)


def test_supplied_checkout_must_match_the_pin(backend, tmp_path):
    # This repository is GEO_INFER, not its GNN companion. No sync is allowed.
    with pytest.raises(RuntimeError, match="GNN must be clean"):
        backend.prepare_gnn(
            tmp_path, gnn_repo=backend.ROOT, gnn_python=Path(sys.executable)
        )
    assert not (tmp_path / "exporter.json").exists()


def test_interrupted_attempt_retains_design_without_success(backend, tmp_path):
    design = validate_design(recipe("reference"))

    def interrupt(message: str) -> None:
        raise InterruptedError(message)

    folder = tmp_path / "interrupted"
    with pytest.raises(InterruptedError):
        backend.run_experiment(design, folder, progress=interrupt)
    assert not (folder / "experiment_manifest.json").exists()
    assert json.loads((folder / "failure.json").read_bytes())["complete"] is False
    assert validate_design((folder / "experiment.json").read_bytes()) == design
    with pytest.raises(FileExistsError):
        backend.run_experiment(design, folder)


def test_full_setup_design_and_retained_only_rebuild(backend, tmp_path):
    """Keep the prompt's quick experiment and both model owners executable."""
    import homeward_delivery
    import homeward_results
    import homeward

    example = Path(backend.__file__).parent
    design = validate_design((example / "homeward_smoke.json").read_bytes())
    assert list(design.run.seeds) == [7] and design.run.steps == 4
    assert [case.name for case in design.cases] == [
        "matched_reference",
        "no_upstream_environment",
    ]
    assert design.models[1].preset == "custom"
    old, new = tmp_path / "old", tmp_path / "new"
    backend.run_experiment(validate_design(recipe("uniform_habit")), old)
    homeward_results.build_results(old)
    homeward_delivery.seal(old)
    assert homeward.main(["rebuild", "--source", str(old), "--output", str(new)]) == 0
    assert homeward_delivery.verify(new) == homeward_delivery.verify(old)
    assert backend.check_experiment(new)["current_exporter"] is None
