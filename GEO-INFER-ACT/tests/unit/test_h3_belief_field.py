"""The batched H3 belief field equals the per-cell pymdp spatial agent."""

from __future__ import annotations

import h3
import numpy as np
import pytest

from geo_infer_act.core.h3_belief_field import MISSING, H3BeliefField
from geo_infer_act.core.spatial_agent import SpatialActiveInferenceAgent

CENTER = h3.latlng_to_cell(41.7558, -124.2026, 9)


def _field(agent: SpatialActiveInferenceAgent) -> H3BeliefField:
    """A field with the agent's shared model and starting beliefs."""
    field = H3BeliefField(
        agent.cells,
        observation=agent.observation_model[0],
        transition=agent.transition_model[0],
        preferences=agent.preferences[0],
        diffusion=agent.diffusion_rate / (1 + agent.precision_scale),
    )
    field.beliefs = agent.beliefs.copy()
    return field


def test_steps_match_the_pymdp_agent() -> None:
    """Beliefs and action scores agree over two steps with missing cells."""
    agent = SpatialActiveInferenceAgent(
        9, initial_cells=sorted(h3.grid_disk(CENTER, 1)), enable_logging=False
    )
    rng = np.random.default_rng(1)
    agent.beliefs = rng.dirichlet(np.ones(4), len(agent.cells))
    field = _field(agent)
    for _ in range(2):
        observed = rng.integers(0, 4, len(agent.cells))
        observed[2] = MISSING
        agent.spatial_perception(
            {
                cell: np.eye(4)[value]
                for cell, value in zip(agent.cells, observed)
                if value != MISSING
            }
        )
        result = field.step(observed)
        np.testing.assert_allclose(result.beliefs, agent.beliefs, atol=1e-6)
        for position, cell in enumerate(agent.cells):
            scores = result.negative_expected_free_energy[position]
            if observed[position] == MISSING:
                assert np.isnan(scores).all()
                continue
            expected = agent.latest_pymdp_cell_metadata[cell]
            np.testing.assert_allclose(
                scores, expected["negative_expected_free_energy"], atol=1e-5
            )


def test_ten_thousand_cells_and_isolated_cells() -> None:
    """A grid beyond the agent's limit stays normalized; loners do not mix."""
    cells = [*h3.grid_disk(CENTER, 60), h3.latlng_to_cell(0.0, 0.0, 9)]
    field = H3BeliefField(
        cells,
        observation=[[0.9, 0.2], [0.1, 0.8]],
        transition=np.eye(2)[:, :, None],
        preferences=[1.0, 0.0],
        diffusion=0.5,
    )
    assert len(cells) == 10_982
    assert field.neighbor_counts[-1] == 0
    assert field.neighbor_counts.max() == 6
    observed = np.zeros(len(cells), dtype=int)
    result = field.step(observed)
    np.testing.assert_allclose(result.beliefs.sum(axis=1), 1)
    np.testing.assert_allclose(result.beliefs[-1], [9 / 11, 2 / 11])
    result.beliefs[:] = 0
    assert field.beliefs.min() > 0


def test_invalid_fields_and_observations_are_rejected() -> None:
    """Bad cells, tables, diffusion and observations raise clear errors."""
    valid = {
        "cells": [CENTER],
        "observation": np.eye(2),
        "transition": np.eye(2)[:, :, None],
        "preferences": np.zeros(2),
        "diffusion": 0.1,
    }

    def build(**change: object) -> H3BeliefField:
        arguments = {**valid, **change}
        return H3BeliefField(arguments.pop("cells"), **arguments)

    for change, message in (
        ({"cells": []}, "unique"),
        ({"cells": [CENTER, CENTER]}, "unique"),
        ({"cells": ["not-a-cell"]}, "canonical"),
        ({"cells": [CENTER, h3.cell_to_parent(CENTER, 8)]}, "resolution"),
        ({"observation": np.ones(2)}, "2D"),
        ({"transition": np.eye(3)[:, :, None]}, "states"),
        ({"observation": np.ones((2, 2))}, "probability"),
        ({"preferences": np.zeros(3)}, "per observation"),
        ({"diffusion": 1.5}, "diffusion"),
    ):
        with pytest.raises(ValueError, match=message):
            build(**change)
    field = build()
    with pytest.raises(ValueError, match="integer"):
        field.step(np.array([0.0]))
    with pytest.raises(ValueError, match="indices"):
        field.step(np.array([2]))
    field.beliefs = np.array([[1.0, 0.0]])
    with pytest.raises(ValueError, match="zero probability"):
        field.step(np.array([1]))
