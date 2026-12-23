"""Grouped lookahead planning equals pymdp and exhaustive dense evaluation."""

from __future__ import annotations

from itertools import product

import numpy as np
import pytest
from scipy.special import xlogy

from geo_infer_act.core.flow_planning import (
    LookaheadPlanner,
    SparseFlowModel,
    state_groups,
)
from geo_infer_act.models.river_homing_sparse import (
    SparseRiverHoming,
    branching_river_homing,
)
from geo_infer_act.utils.pymdp_adapter import run_pymdp_step


@pytest.fixture(scope="module")
def river() -> SparseRiverHoming:
    """A small branching river with repeated and distinct surroundings."""
    return branching_river_homing(
        main_stem=20,
        natal_confluence=9,
        natal_length=4,
        tributary_spacing=5,
        tributary_length=3,
    )


def _random_model(seed: int) -> SparseFlowModel:
    """An irregular model: random targets, moves and cues with exact zeros."""
    rng = np.random.default_rng(seed)
    states, actions, outcomes = 23, 3, 5
    cues = rng.dirichlet(np.ones(outcomes), 4).T
    cues[0, 0] = 0
    cues /= cues.sum(axis=0)
    move = rng.choice([0.0, 0.25, 0.5, 1.0], size=(actions, states))
    return SparseFlowModel(
        observation=cues[:, rng.integers(4, size=states)],
        targets=rng.integers(states, size=(actions, states)),
        move=move,
        preferences=rng.normal(size=outcomes),
        initial=rng.dirichlet(np.ones(states)),
        habit=np.array([0.5, 0.5, 0.0]),
    )


def _dense_scores(model: SparseFlowModel, belief: np.ndarray, depth: int) -> np.ndarray:
    """Evaluate every sequence separately from the dense transition table."""
    transition = model.to_dense_transition()
    scores = []
    for sequence in product(range(model.actions), repeat=depth):
        state, total = belief, 0.0
        for action in sequence:
            state = transition[:, :, action] @ state
            cue = model.observation @ state
            total += float(
                cue @ model.preferences
                - xlogy(cue, cue).sum()
                - model.ambiguity @ state
            )
        scores.append(total)
    return np.array(scores)


@pytest.mark.parametrize("depth", [1, 2, 3, 4])
def test_scores_equal_exhaustive_dense_evaluation(
    river: SparseRiverHoming, depth: int
) -> None:
    """Every sequence score, in order, matches the ungrouped calculation."""
    rng = np.random.default_rng(depth)
    for model in (river.model, _random_model(depth)):
        beliefs = rng.dirichlet(np.ones(model.states), 3).T
        scores = LookaheadPlanner(model, depth).sequence_scores(beliefs)
        expected = np.stack([_dense_scores(model, b, depth) for b in beliefs.T])
        np.testing.assert_allclose(scores, expected, rtol=0, atol=1e-11)


def test_depth_one_equals_pymdp(river: SparseRiverHoming) -> None:
    """Posterior, scores, policy posterior and action match pymdp 1.0.5."""
    model = river.model
    rng = np.random.default_rng(3)
    prior = rng.dirichlet(np.ones(model.states))
    result = run_pymdp_step(
        observation=np.eye(len(model.observation))[7],
        observation_model=model.observation,
        transition_model=model.to_dense_transition(),
        preferences=model.preferences,
        prior=prior,
        policy_prior=model.habit,
        action_count=model.actions,
        strict=True,
    )
    planner = LookaheadPlanner(model, 1)
    posterior = model.condition(prior[:, None], np.array([7]))
    np.testing.assert_allclose(posterior[:, 0], result.beliefs, atol=1e-6)
    np.testing.assert_allclose(
        planner.sequence_scores(posterior)[0],
        result.negative_expected_free_energy,
        atol=2e-5,
    )
    np.testing.assert_allclose(
        np.exp(planner.action_log_posterior(posterior)[0]),
        result.policy_posterior,
        atol=1e-5,
    )
    assert planner.choose(posterior)[0] == result.selected_action_index


def test_groups_do_not_grow_with_a_repeating_network() -> None:
    """A regular river ten times longer has the same groups and faster layers."""
    settings = {
        "natal_confluence": 60,
        "natal_length": 20,
        "tributary_spacing": 10,
        "tributary_length": 30,
    }
    short = branching_river_homing(main_stem=200, **settings)
    long = branching_river_homing(main_stem=2000, **settings)
    counts = LookaheadPlanner(short.model, 6).group_counts
    assert long.model.states > 8000
    assert LookaheadPlanner(long.model, 6).group_counts == counts
    assert counts[0] < counts[-1] < 100


def test_groups_refine_and_separate_distinguishable_states() -> None:
    """Each level refines the previous one and keeps different cues apart."""
    model = _random_model(0)
    levels = state_groups(model, 4)
    for coarse, fine in zip(levels, levels[1:]):
        assert len(np.unique(np.column_stack([coarse, fine]), axis=0)) == fine.max() + 1
    for label in np.unique(levels[0]):
        columns = model.observation[:, levels[0] == label]
        assert np.array_equal(columns, np.repeat(columns[:, :1], columns.shape[1], 1))


def test_agent_blocks_do_not_change_results(river: SparseRiverHoming) -> None:
    """A small sequence budget splits agents without changing any value."""
    beliefs = np.random.default_rng(1).dirichlet(np.ones(river.model.states), 5).T
    whole = LookaheadPlanner(river.model, 3)
    split = LookaheadPlanner(river.model, 3, max_sequences=128)
    np.testing.assert_allclose(
        split.sequence_scores(beliefs), whole.sequence_scores(beliefs), atol=1e-12
    )
    np.testing.assert_array_equal(split.choose(beliefs), whole.choose(beliefs))


def test_belief_updates_match_dense_algebra() -> None:
    """Conditioning and movement agree with the dense A and B tables."""
    model = _random_model(2)
    rng = np.random.default_rng(4)
    beliefs = rng.dirichlet(np.ones(model.states), 4).T
    actions = np.array([0, 2, 1, 2])
    transition = model.to_dense_transition()
    np.testing.assert_allclose(transition.sum(axis=0), 1)
    expected = np.stack(
        [transition[:, :, a] @ b for a, b in zip(actions, beliefs.T)], axis=1
    )
    np.testing.assert_allclose(model.advance(beliefs, actions), expected, atol=1e-15)
    joint = beliefs * model.observation[3][:, None]
    np.testing.assert_allclose(
        model.condition(beliefs, np.full(4, 3)), joint / joint.sum(axis=0)
    )


def test_zero_habit_excludes_an_action() -> None:
    """An action with zero habit is never chosen."""
    model = _random_model(5)
    beliefs = np.random.default_rng(6).dirichlet(np.ones(model.states), 20).T
    planner = LookaheadPlanner(model, 2)
    assert np.all(planner.action_log_posterior(beliefs)[:, 2] == -np.inf)
    assert planner.choose(beliefs).max() < 2


def test_best_rule_uses_the_highest_scoring_continuation(
    river: SparseRiverHoming,
) -> None:
    """Both rules agree at depth one; deeper, ``best`` takes the maximum."""
    model = river.model
    beliefs = np.random.default_rng(8).dirichlet(np.ones(model.states), 4).T
    rules = [LookaheadPlanner(model, 1, combine=rule) for rule in ("all", "best")]
    np.testing.assert_allclose(
        *[planner.action_log_posterior(beliefs) for planner in rules]
    )
    planner = LookaheadPlanner(model, 3, combine="best")
    best = planner.sequence_scores(beliefs).reshape(4, 4, -1).max(axis=2)
    weights = np.exp(best) * model.habit
    np.testing.assert_allclose(
        np.exp(planner.action_log_posterior(beliefs)),
        weights / weights.sum(axis=1, keepdims=True),
    )
    with pytest.raises(ValueError, match="combine"):
        LookaheadPlanner(model, 1, combine="mean")


def test_invalid_models_and_requests_are_rejected(river: SparseRiverHoming) -> None:
    """Malformed tables, budgets, beliefs and indices raise clear errors."""
    model = river.model
    valid = {
        name: getattr(model, name)
        for name in (
            "observation",
            "targets",
            "move",
            "preferences",
            "initial",
            "habit",
        )
    }
    for change, message in (
        ({"targets": model.targets.astype(float)}, "integer"),
        ({"targets": np.where(model.targets == 0, 10**6, model.targets)}, "indices"),
        ({"move": model.move * 2}, "probabilities"),
        ({"observation": model.observation * 0.5}, "normalized"),
        ({"habit": np.array([1.0])}, "shape"),
        ({"preferences": np.full_like(model.preferences, np.nan)}, "finite"),
    ):
        with pytest.raises(ValueError, match=message):
            SparseFlowModel(**(valid | change))
    with pytest.raises(ValueError, match="max_sequences"):
        LookaheadPlanner(model, 6, max_sequences=1000)
    for depth in (0, True, 1.0):
        with pytest.raises(ValueError, match="positive integer"):
            LookaheadPlanner(model, depth)
    with pytest.raises(ValueError, match="nonnegative"):
        state_groups(model, -1)
    with pytest.raises(ValueError, match="budget"):
        model.to_dense_transition(max_entries=10)
    belief = np.full((model.states, 1), 1 / model.states)
    with pytest.raises(ValueError, match="normalized"):
        model.condition(belief * 2, np.array([0]))
    with pytest.raises(ValueError, match="shape"):
        LookaheadPlanner(model, 1).choose(belief[:, 0])
    with pytest.raises(ValueError, match="finite"):
        model.condition(belief * np.nan, np.array([0]))
    for method in (model.condition, model.advance):
        with pytest.raises(ValueError, match="integer"):
            method(belief, np.array([0.0]))
        with pytest.raises(ValueError, match="indices"):
            method(belief, np.array([99]))
    at_sea = np.eye(model.states)[:, [river.sea]]
    creek_strong = len(model.observation) - 1
    with pytest.raises(ValueError, match="zero probability"):
        model.condition(at_sea, np.array([creek_strong]))
