"""Sparse river-homing models and the paired planning-depth study."""

from __future__ import annotations

from fractions import Fraction
import json
from pathlib import Path

import h3
import numpy as np
import pytest

from geo_infer_act.core.h3_flow_network import (
    FlowNetworkSelection,
    compile_flow_network,
)
from geo_infer_act.models.river_homing import (
    RiverHomingParameters,
    compile_river_homing,
)
from geo_infer_act.models.river_homing_sparse import (
    branching_river_homing,
    compile_sparse_river_homing,
)
from geo_infer_act.runners.planning_depth import run_planning_depth

FLOWLINES = (
    Path(__file__).resolve().parents[3]
    / "GEO-INFER-PLACE/src/geo_infer_place/hydrography/data/smith_expanded/flowlines.geojson"
)
EDITION = (
    Path(__file__).resolve().parents[2]
    / "examples/cascadia/data/planning_depth_20261222.json"
)
SMALL = {
    "main_stem": 30,
    "natal_confluence": 10,
    "natal_length": 5,
    "tributary_spacing": 5,
    "tributary_length": 5,
}


@pytest.fixture(scope="module")
def features() -> list[dict]:
    """The retained lower Smith River lines."""
    return json.loads(FLOWLINES.read_text(encoding="utf-8"))["features"]


def test_sparse_model_equals_the_exact_dense_model(features: list[dict]) -> None:
    """Every A-E value equals the exact fraction table converted to float."""
    network = compile_flow_network(
        features, FlowNetworkSelection(resolution=8, natal_stream="Rowdy Creek")
    )
    parameters = RiverHomingParameters(hold_drift=Fraction(1, 8), home_preference=3.0)
    dense = compile_river_homing(network, parameters)
    sparse = compile_sparse_river_homing(network, parameters)
    model = sparse.model
    np.testing.assert_array_equal(model.observation, np.array(dense.A, dtype=float))
    np.testing.assert_array_equal(
        model.to_dense_transition(), np.array(dense.B, dtype=float)
    )
    np.testing.assert_array_equal(model.preferences, dense.C)
    np.testing.assert_array_equal(model.initial, np.array(dense.D, dtype=float))
    np.testing.assert_array_equal(model.habit, np.array(dense.E, dtype=float))
    index = network.index()
    assert sparse.home == index[dense.landmarks["home"]]
    assert sparse.lower_bound == network.hop_distance()[dense.landmarks["home"]]
    assert sparse.natal.sum() == 4


def test_fine_network_needs_the_declared_outlet_rules(features: list[dict]) -> None:
    """At resolution 12 the river has 2,000 cells once both rules are declared."""
    settings = {
        "resolution": 12,
        "natal_stream": "Rowdy Creek",
        "natal_cells": 10_000,
        "side_channel_cells": 10_000,
    }
    with pytest.raises(ValueError, match="outlet sink"):
        compile_flow_network(features, FlowNetworkSelection(**settings))
    with pytest.raises(ValueError, match="seaward"):
        compile_flow_network(
            features, FlowNetworkSelection(**settings, outlet="largest")
        )
    network = compile_flow_network(
        features, FlowNetworkSelection(**settings, outlet="largest", max_sea_gap=40)
    )
    assert len(network.cells) == 2000
    assert all(h3.are_neighbor_cells(a, b) for _, a, b in network.relation_pairs())
    river = compile_sparse_river_homing(network)
    assert river.lower_bound == 600
    for change in ({"outlet": "any"}, {"max_sea_gap": 0}, {"max_sea_gap": True}):
        with pytest.raises(ValueError):
            FlowNetworkSelection(**settings, **change)


def test_branching_river_follows_the_homing_rules() -> None:
    """Size, landmarks, cue fields and relations follow the declared layout."""
    river = branching_river_homing(**SMALL)
    model = river.model
    assert model.states == 1 + 30 + 5 + 6 * 5
    assert (river.sea, river.lower_bound) == (0, 1 + 10 + 5)
    upstream, turn = model.targets[2], model.targets[3]
    assert model.targets[1, 1] == river.sea
    assert turn[11] == 31 and river.natal[31:36].all() and river.natal.sum() == 5
    assert upstream[34] == river.home == 35
    assert model.move[2, river.home] == 0
    strong_creek = len(model.observation) - 1
    assert model.observation[strong_creek, river.home] == pytest.approx(3 / 4 * 7 / 8)
    for change in (
        {"natal_confluence": 30},
        {"natal_length": 0},
        {"main_stem": True},
        {"tributary_spacing": 0},
    ):
        with pytest.raises(ValueError):
            branching_river_homing(**(SMALL | change))


def test_study_is_reproducible_paired_and_respects_the_lower_bound() -> None:
    """Repeated runs agree; agents and depths do not disturb each other."""
    river = branching_river_homing(**SMALL)
    result = run_planning_depth(river, depths=[1, 2], seeds=range(12), steps=300)
    again = run_planning_depth(river, depths=[2], seeds=[3], steps=300)
    assert again.outcomes[0].home_steps[0] == result.outcomes[1].home_steps[3]
    for outcome in result.outcomes:
        for natal, home in zip(outcome.natal_steps, outcome.home_steps):
            if home is not None:
                assert natal is not None and natal <= home
                assert river.lower_bound <= home < 300
    first, second = result.summary()
    assert first["paired_saving"] == 0 and first["rescued"] == first["lost"] == 0
    assert (
        second["rescued"] - second["lost"]
        == second["home_arrivals"] - first["home_arrivals"]
    )
    assert second["paired_saving"] == pytest.approx(
        first["restricted_mean_home_steps"] - second["restricted_mean_home_steps"]
    )
    assert json.loads(json.dumps(result.to_dict()))["states"] == river.model.states


def test_censored_runs_count_at_the_step_limit() -> None:
    """No agent can be home before the lower bound, and none is dropped."""
    river = branching_river_homing(**SMALL)
    steps = river.lower_bound
    result = run_planning_depth(river, depths=[1], seeds=[0], steps=steps)
    assert result.outcomes[0].home_steps == (None,)
    record = result.summary()[0]
    assert record["restricted_mean_home_steps"] == steps
    assert record["decisions"] == steps
    assert record["paired_saving_95"] is None


def test_retained_edition_is_reproduced_by_the_current_code() -> None:
    """Recomputed runs and summaries equal the retained 2026-12-22 records."""
    edition = json.loads(EDITION.read_text(encoding="utf-8"))["parts"]
    record = next(
        run
        for run in edition["size"]
        if run["network"] == "branching-5k" and run["condition"] == "reference"
    )
    river = branching_river_homing(
        main_stem=1000,
        natal_confluence=150,
        natal_length=40,
        tributary_spacing=10,
        tributary_length=40,
    )
    assert (river.model.states, river.lower_bound) == (5041, 191)
    result = run_planning_depth(
        river, depths=[1, 3], seeds=range(6), steps=record["steps"]
    )
    for outcome in result.outcomes:
        retained = next(o for o in record["outcomes"] if o["depth"] == outcome.depth)
        assert list(outcome.home_steps) == retained["home_steps"][:6]
        assert list(outcome.natal_steps) == retained["natal_steps"][:6]
    for runs in edition.values():
        for run in runs:
            for outcome, summary in zip(run["outcomes"], run["summary"]):
                assert len(outcome["home_steps"]) == run["seed_count"]
                assert summary["home_arrivals"] == sum(
                    step is not None for step in outcome["home_steps"]
                )


def test_study_rejects_invalid_designs() -> None:
    """Empty, repeated or non-integer designs raise before any run."""
    river = branching_river_homing(**SMALL)
    valid = {"depths": [1], "seeds": [0], "steps": 5}
    for change in (
        {"depths": []},
        {"depths": [1, 1]},
        {"seeds": []},
        {"seeds": [0, 0]},
        {"seeds": [-1]},
        {"steps": 0},
    ):
        with pytest.raises(ValueError):
            run_planning_depth(river, **(valid | change))
