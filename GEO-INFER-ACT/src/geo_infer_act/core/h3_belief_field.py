"""Batched beliefs for large H3 grids that share one small categorical model.

:class:`~geo_infer_act.core.spatial_agent.SpatialActiveInferenceAgent` keeps a
separate model and pymdp agent for every cell and a dense cell-by-cell
precision matrix, which limits it to about a thousand cells. When all cells
share one observation, transition and preference model, the same update is a few
array operations over all cells. :class:`H3BeliefField` performs it in float64
NumPy with memory proportional to the number of cells.

The update matches the agent's perception step: a categorical Bayes update at
observed cells, one-step negative expected free energy in the pymdp 1.0.5
convention from the local posterior, then diffusion towards the mean belief of
the neighbors inside the grid.
"""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Sequence

import h3
import numpy as np
from scipy import sparse
from scipy.special import xlogy

MISSING = -1


@dataclass(frozen=True, eq=False)
class BeliefFieldStep:
    """Arrays of one update in cell order.

    ``negative_expected_free_energy`` is NaN at cells without an observation,
    where the agent evaluates no policy either.
    """

    beliefs: np.ndarray
    negative_expected_free_energy: np.ndarray


class H3BeliefField:
    """One categorical belief per H3 cell under a shared model."""

    def __init__(
        self,
        cells: Sequence[str],
        *,
        observation: np.ndarray,
        transition: np.ndarray,
        preferences: np.ndarray,
        diffusion: float,
    ) -> None:
        """Build the neighbor structure and start from uniform beliefs.

        Args:
            cells: Unique canonical H3 cells of one resolution.
            observation: ``A[observation, state]``.
            transition: ``B[next, current, action]``.
            preferences: Log preferences ``C`` over observations.
            diffusion: Weight in [0, 1] of the mean neighbor belief. The agent
                uses ``diffusion_rate / (1 + precision_scale)``.
        """
        self.cells = tuple(cells)
        if not self.cells or len(set(self.cells)) != len(self.cells):
            raise ValueError("cells must be nonempty and unique")
        if any(
            not isinstance(cell, str)
            or not h3.is_valid_cell(cell)
            or h3.int_to_str(h3.str_to_int(cell)) != cell
            for cell in self.cells
        ):
            raise ValueError("cells must be canonical H3 cell strings")
        if len({h3.get_resolution(cell) for cell in self.cells}) != 1:
            raise ValueError("cells must share one resolution")
        self.observation = np.array(observation, dtype=float)
        self.transition = np.array(transition, dtype=float)
        self.preferences = np.array(preferences, dtype=float)
        if self.observation.ndim != 2 or self.transition.ndim != 3:
            raise ValueError("observation must be 2D and transition 3D")
        outcomes, states = self.observation.shape
        if self.transition.shape[:2] != (states, states):
            raise ValueError("transition must match the number of states")
        if self.preferences.shape != (outcomes,) or not np.all(
            np.isfinite(self.preferences)
        ):
            raise ValueError("preferences need one finite value per observation")
        for name in ("observation", "transition"):
            table = getattr(self, name)
            if (
                not table.size
                or not np.all(np.isfinite(table))
                or table.min() < 0
                or not np.allclose(table.sum(axis=0), 1, rtol=0, atol=1e-8)
            ):
                raise ValueError(f"{name} columns must be probability vectors")
        if not np.isfinite(diffusion) or not 0 <= diffusion <= 1:
            raise ValueError("diffusion must lie between zero and one")
        self.diffusion = float(diffusion)
        index = {cell: position for position, cell in enumerate(self.cells)}
        pairs = [
            (position, index[neighbor])
            for position, cell in enumerate(self.cells)
            for neighbor in h3.grid_disk(cell, 1)
            if neighbor != cell and neighbor in index
        ]
        rows, columns = np.array(pairs, dtype=np.int64).reshape(-1, 2).T
        self._neighbors = sparse.csr_matrix(
            (np.ones(len(rows)), (rows, columns)), shape=(len(index), len(index))
        )
        self.neighbor_counts = np.bincount(rows, minlength=len(index))
        self.beliefs = np.full((len(index), states), 1 / states)

    def step(self, observed: np.ndarray) -> BeliefFieldStep:
        """Update all cells from one observation index per cell.

        ``observed`` holds observation indices in cell order, with ``-1`` where
        a cell has no observation.
        """
        observed = np.asarray(observed)
        if observed.shape != (len(self.cells),) or not np.issubdtype(
            observed.dtype, np.integer
        ):
            raise ValueError("One integer observation is required per cell")
        if observed.min() < MISSING or observed.max() >= len(self.observation):
            raise ValueError("Observations must be observation indices or -1")
        seen = observed != MISSING
        local = self.beliefs.copy()
        joint = local[seen] * self.observation[observed[seen]]
        evidence = joint.sum(axis=1, keepdims=True)
        if np.any(evidence <= 0):
            raise ValueError("An observation has zero probability under its prior")
        local[seen] = joint / evidence
        scores = np.full((len(local), self.transition.shape[2]), np.nan)
        scores[seen] = self._scores(local[seen])
        inside = self.neighbor_counts > 0
        mean = (self._neighbors @ local)[inside] / self.neighbor_counts[inside, None]
        updated = local
        updated[inside] = (1 - self.diffusion) * local[inside] + self.diffusion * mean
        updated /= updated.sum(axis=1, keepdims=True)
        self.beliefs = updated
        return BeliefFieldStep(updated.copy(), scores)

    def _scores(self, beliefs: np.ndarray) -> np.ndarray:
        """Return one-step expected utility plus information gain per action."""
        predicted_state = np.einsum("nsa,cs->can", self.transition, beliefs)
        predicted = predicted_state @ self.observation.T
        ambiguity = -xlogy(self.observation, self.observation).sum(axis=0)
        return np.asarray(
            predicted @ self.preferences
            - xlogy(predicted, predicted).sum(axis=2)
            - predicted_state @ ambiguity
        )
