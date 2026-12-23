"""Exact multi-step planning over sparse flow models with thousands of states.

A :class:`SparseFlowModel` stores one agent whose hidden state is its position
in a directed network. Each action either leaves the state unchanged or moves
it to one declared target, so the transition model is a target index and a move
probability per action and state instead of a dense ``states x states x
actions`` table.

:class:`LookaheadPlanner` scores every action sequence of a fixed depth. It is
exact, not a pruned or sampled search. States are grouped when they have the
same observation column and their targets fall in the same groups one move
earlier (backward partition refinement, an exact lumping of the chain for the
remaining moves). After ``t`` of ``depth`` moves only ``depth - t`` moves remain,
so the predicted belief is carried on the coarser groups for that many moves.
The deepest and most numerous layers therefore work on a handful of groups,
whatever the size of the network.

Scores follow the pymdp 1.0.5 convention used by
:func:`geo_infer_act.utils.pymdp_adapter.run_pymdp_step`: for each future step,
expected utility ``C . o`` plus the entropy of the predicted observation minus
its expected entropy given the state. All arithmetic is NumPy/SciPy float64 on
the CPU; no accelerator is required.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

import numpy as np
from scipy import sparse
from scipy.special import xlogy

_TOLERANCE = 1e-8
_BLOCK = 65_536


def _log_sum_exp(values: np.ndarray, axis: int) -> np.ndarray:
    peak = values.max(axis=axis, keepdims=True)
    total = np.exp(values - peak).sum(axis=axis, keepdims=True)
    return np.asarray(np.squeeze(peak + np.log(total), axis=axis))


def _frozen(values: Any, dtype: Any) -> np.ndarray:
    array = np.array(values, dtype=dtype)
    array.setflags(write=False)
    return array


@dataclass(frozen=True, eq=False)
class SparseFlowModel:
    """Categorical model whose every action stays put or moves to one target.

    Attributes:
        observation: ``A`` with shape ``(observations, states)``.
        targets: Target state of each action, shape ``(actions, states)``. Use
            the state itself where an action has no target.
        move: Probability of reaching the target, shape ``(actions, states)``;
            the remaining mass stays.
        preferences: Log preferences ``C`` with shape ``(observations,)``.
        initial: Initial belief ``D`` with shape ``(states,)``.
        habit: First-action prior ``E`` with shape ``(actions,)``.
    """

    observation: np.ndarray
    targets: np.ndarray
    move: np.ndarray
    preferences: np.ndarray
    initial: np.ndarray
    habit: np.ndarray
    ambiguity: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        raw_targets = np.asarray(self.targets)
        if raw_targets.ndim != 2 or not np.issubdtype(raw_targets.dtype, np.integer):
            raise ValueError("targets must be an integer (actions, states) array")
        for name in ("observation", "move", "preferences", "initial", "habit"):
            object.__setattr__(self, name, _frozen(getattr(self, name), float))
        object.__setattr__(self, "targets", _frozen(raw_targets, np.int64))
        actions, states = self.targets.shape
        if not actions or not states or self.observation.ndim != 2:
            raise ValueError("The model needs states, actions and a 2D observation")
        shapes = {
            "observation": (self.observation.shape[0], states),
            "move": (actions, states),
            "preferences": (self.observation.shape[0],),
            "initial": (states,),
            "habit": (actions,),
        }
        for name, shape in shapes.items():
            array = getattr(self, name)
            if array.shape != shape or not np.all(np.isfinite(array)):
                raise ValueError(f"{name} requires finite values with shape {shape}")
            if name != "preferences" and (array.min() < 0 or array.max() > 1):
                raise ValueError(f"{name} must contain probabilities")
        for name in ("observation", "initial", "habit"):
            if not np.allclose(
                getattr(self, name).sum(axis=0), 1, rtol=0, atol=_TOLERANCE
            ):
                raise ValueError(f"{name} must be normalized")
        if self.targets.min() < 0 or self.targets.max() >= states:
            raise ValueError("targets must be state indices")
        object.__setattr__(
            self,
            "ambiguity",
            _frozen(-xlogy(self.observation, self.observation).sum(axis=0), float),
        )

    @property
    def states(self) -> int:
        """Number of hidden states."""
        return int(self.targets.shape[1])

    @property
    def actions(self) -> int:
        """Number of actions."""
        return int(self.targets.shape[0])

    def condition(self, prior: np.ndarray, observed: np.ndarray) -> np.ndarray:
        """Return posteriors for priors ``(states, agents)`` and observed indices."""
        prior = self._beliefs(prior)
        observed = np.asarray(observed)
        if observed.shape != (prior.shape[1],) or not np.issubdtype(
            observed.dtype, np.integer
        ):
            raise ValueError("One integer observation is required per agent")
        if observed.min() < 0 or observed.max() >= self.observation.shape[0]:
            raise ValueError("Observations must be observation indices")
        joint = prior * self.observation[observed].T
        evidence = joint.sum(axis=0)
        if np.any(evidence <= 0):
            raise ValueError("An observation has zero probability under its prior")
        return np.asarray(joint / evidence)

    def advance(self, belief: np.ndarray, action: np.ndarray) -> np.ndarray:
        """Predict beliefs ``(states, agents)`` after one action per agent."""
        belief = self._beliefs(belief)
        action = np.asarray(action)
        if action.shape != (belief.shape[1],) or not np.issubdtype(
            action.dtype, np.integer
        ):
            raise ValueError("One integer action is required per agent")
        if action.min() < 0 or action.max() >= self.actions:
            raise ValueError("Actions must be action indices")
        result = np.empty_like(belief)
        for chosen in np.unique(action):
            columns = action == chosen
            result[:, columns] = self._operators[chosen] @ belief[:, columns]
        return result

    @cached_property
    def _operators(self) -> tuple[Any, ...]:
        """Sparse ``(next, current)`` transition operator of each action."""
        current = np.arange(self.states)
        return tuple(
            sparse.csr_matrix(
                (
                    np.concatenate([1 - probability, probability]),
                    (
                        np.concatenate([current, target]),
                        np.concatenate([current, current]),
                    ),
                ),
                shape=(self.states, self.states),
            )
            for target, probability in zip(self.targets, self.move)
        )

    def to_dense_transition(self, *, max_entries: int = 50_000_000) -> np.ndarray:
        """Return dense ``B[next, current, action]``, refusing oversized tables."""
        entries = self.states * self.states * self.actions
        if entries > max_entries:
            raise ValueError(
                f"A dense transition table needs {entries} entries; "
                f"the budget is {max_entries}"
            )
        dense = np.zeros((self.states, self.states, self.actions))
        current = np.arange(self.states)
        for action in range(self.actions):
            dense[current, current, action] += 1 - self.move[action]
            np.add.at(dense, (self.targets[action], current, action), self.move[action])
        return dense

    def _beliefs(self, values: np.ndarray) -> np.ndarray:
        array = np.asarray(values, dtype=float)
        if array.ndim != 2 or array.shape[0] != self.states or not array.shape[1]:
            raise ValueError("Beliefs must have shape (states, agents)")
        if not np.all(np.isfinite(array)) or array.min() < 0:
            raise ValueError("Beliefs must be finite and nonnegative")
        if not np.allclose(array.sum(axis=0), 1, rtol=0, atol=_TOLERANCE):
            raise ValueError("Beliefs must be normalized")
        return array


def state_groups(model: SparseFlowModel, moves: int) -> tuple[np.ndarray, ...]:
    """Return group labels that are exact for ``0, 1, ..., moves`` further moves.

    Two states share a label at level ``k`` when no sequence of at most ``k``
    actions can tell them apart: every predicted observation distribution and
    every expected ambiguity agrees. Values are compared exactly, without a
    tolerance, so grouping never merges states that differ numerically.
    """
    if isinstance(moves, bool) or not isinstance(moves, int) or moves < 0:
        raise ValueError("moves must be a nonnegative integer")

    def relabel(columns: np.ndarray) -> np.ndarray:
        labels = np.unique(columns, axis=0, return_inverse=True)[1]
        return np.asarray(labels).reshape(-1)

    levels = [relabel(model.observation.T)]
    # Where a move changes nothing, its probability is irrelevant.
    current = np.arange(model.states)
    for _ in range(moves):
        last = levels[-1]
        columns = [last.astype(float)]
        for target, probability in zip(model.targets, model.move):
            reached = last[target]
            still = (target == current) | (reached == last) | (probability == 0)
            columns.append(np.where(still, last, reached).astype(float))
            columns.append(np.where(still, 0.0, probability))
        levels.append(relabel(np.column_stack(columns)))
    return tuple(levels)


class LookaheadPlanner:
    """Score every action sequence of a fixed depth, exactly, on grouped states."""

    def __init__(
        self,
        model: SparseFlowModel,
        depth: int,
        *,
        max_sequences: int = 4_194_304,
        combine: str = "all",
    ) -> None:
        """Prepare the grouped transition operators for ``depth`` moves.

        Args:
            model: Sparse network model.
            depth: Moves in each scored sequence.
            max_sequences: Largest number of sequences times agents evaluated
                in one block. Batches are split by agent, usually into smaller
                blocks that suit the processor cache. A depth whose sequences
                alone exceed the budget is rejected.
            combine: ``"all"`` weighs a first action by every sequence that
                starts with it, as pymdp marginalizes policies. ``"best"`` uses
                only its highest-scoring sequence.
        """
        if combine not in {"all", "best"}:
            raise ValueError("combine must be 'all' or 'best'")
        self.combine = combine
        if isinstance(depth, bool) or not isinstance(depth, int) or depth < 1:
            raise ValueError("depth must be a positive integer")
        if model.actions**depth > max_sequences:
            raise ValueError(
                f"{model.actions}**{depth} action sequences exceed "
                f"max_sequences={max_sequences}"
            )
        self.model = model
        self.depth = depth
        self.sequences = model.actions**depth
        self._agents_per_block = max(1, min(max_sequences, _BLOCK) // self.sequences)
        levels = state_groups(model, depth)
        self.group_counts = tuple(int(level.max()) + 1 for level in levels)
        count = self.group_counts[depth]
        self._collect = sparse.csr_matrix(
            (np.ones(model.states), (levels[depth], np.arange(model.states))),
            shape=(count, model.states),
        )
        self._layers: list[tuple[list[Any], np.ndarray, np.ndarray]] = []
        for remaining in range(depth - 1, -1, -1):
            source, label = levels[remaining + 1], levels[remaining]
            _, member = np.unique(source, return_index=True)
            size = self.group_counts[remaining]
            groups = np.arange(len(member))
            operators = []
            for action in range(model.actions):
                probability = model.move[action][member]
                operators.append(
                    sparse.csr_matrix(
                        (
                            np.concatenate([1 - probability, probability]),
                            (
                                np.concatenate(
                                    [
                                        label[member],
                                        label[model.targets[action][member]],
                                    ]
                                ),
                                np.concatenate([groups, groups]),
                            ),
                        ),
                        shape=(size, len(member)),
                    )
                )
            _, first = np.unique(label, return_index=True)
            self._layers.append(
                (operators, model.observation[:, first], model.ambiguity[first])
            )

    def sequence_scores(self, beliefs: np.ndarray) -> np.ndarray:
        """Return negative expected free energy with shape ``(agents, sequences)``.

        Sequences are ordered lexicographically with the first action most
        significant, as in ``itertools.product(range(actions), repeat=depth)``.
        """
        beliefs = self.model._beliefs(beliefs)
        return np.concatenate(
            [
                self._block(beliefs[:, start : start + self._agents_per_block])
                for start in range(0, beliefs.shape[1], self._agents_per_block)
            ]
        )

    def action_log_posterior(self, beliefs: np.ndarray) -> np.ndarray:
        """Return first-action log probabilities with shape ``(agents, actions)``.

        Sequences are weighted by ``exp(score)`` times the habit of their first
        action, or only the best sequence counts (see ``combine``). At depth
        one both equal the pymdp policy posterior.
        """
        beliefs = self.model._beliefs(beliefs)
        with np.errstate(divide="ignore"):
            habit = np.log(self.model.habit)
        blocks = []
        for start in range(0, beliefs.shape[1], self._agents_per_block):
            scores = self._block(beliefs[:, start : start + self._agents_per_block])
            grouped = scores.reshape(len(scores), self.model.actions, -1)
            blocks.append(
                (
                    grouped.max(axis=2)
                    if self.combine == "best"
                    else _log_sum_exp(grouped, 2)
                )
                + habit
            )
        weights = np.concatenate(blocks)
        return np.asarray(weights - _log_sum_exp(weights, 1)[:, None])

    def choose(self, beliefs: np.ndarray) -> np.ndarray:
        """Return the most probable first action per agent; ties take the lowest."""
        return np.asarray(self.action_log_posterior(beliefs).argmax(axis=1))

    def _block(self, beliefs: np.ndarray) -> np.ndarray:
        agents, actions = beliefs.shape[1], self.model.actions
        state = self._collect @ beliefs
        total = np.zeros((1, agents))
        for operators, likelihood, ambiguity in self._layers:
            width = state.shape[1]
            following = np.empty((likelihood.shape[1], actions, width))
            for action, operator in enumerate(operators):
                following[:, action] = operator @ state
            state = following.reshape(likelihood.shape[1], -1)
            predicted = likelihood @ state
            gain = self.model.preferences @ predicted - ambiguity @ state
            logs = np.log(np.where(predicted > 0, predicted, 1.0))
            gain -= np.einsum("ij,ij->j", predicted, logs)
            # Column order is newest action first, then older actions, then agent.
            total = (total[None] + gain.reshape(actions, -1, agents)).reshape(
                -1, agents
            )
        ordered = total.reshape((actions,) * self.depth + (agents,))
        return np.ascontiguousarray(ordered.transpose()).reshape(agents, -1)
