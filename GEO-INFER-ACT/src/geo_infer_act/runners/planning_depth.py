"""Paired closed-loop study of planning depth on large river networks.

Every depth faces the same random numbers: seed ``s`` uses the same uniform
draws for its cues and movements whichever planner acts. Differences between
depths therefore come from the plans. The simulated process and the agent share
one model; all of its probabilities are declared, not fitted to animals.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import time
from collections.abc import Sequence
from typing import Any

import numpy as np

from geo_infer_act.core.flow_planning import LookaheadPlanner
from geo_infer_act.models.river_homing_sparse import SparseRiverHoming

_DRAW_BLOCK = 256


@dataclass(frozen=True)
class DepthOutcome:
    """Arrivals of every seed at one planning depth; ``None`` means censored."""

    depth: int
    natal_steps: tuple[int | None, ...]
    home_steps: tuple[int | None, ...]
    decisions: int
    seconds: float
    group_counts: tuple[int, ...]


@dataclass(frozen=True)
class PlanningDepthResult:
    """All depths of one network under one step limit."""

    states: int
    lower_bound: int
    steps: int
    seeds: tuple[int, ...]
    outcomes: tuple[DepthOutcome, ...]

    def summary(self) -> list[dict[str, Any]]:
        """Return one record per depth, paired against the first depth.

        ``restricted_mean_home_steps`` averages ``min(arrival, steps)`` over all
        seeds, so censored runs count at the step limit. ``paired_saving`` is
        the mean number of steps saved against the first depth with a normal
        95% interval across seeds. ``rescued`` and ``lost`` count the seeds that
        reach home at this depth but not at the first, and the reverse.
        """
        reference = self._restricted(self.outcomes[0])
        reference_home = np.array(
            [step is not None for step in self.outcomes[0].home_steps]
        )
        records = []
        for outcome in self.outcomes:
            restricted = self._restricted(outcome)
            saving = reference - restricted
            came_home = np.array([step is not None for step in outcome.home_steps])
            half = (
                1.96 * float(saving.std(ddof=1)) / len(saving) ** 0.5
                if len(saving) > 1
                else float("nan")
            )
            mean = float(saving.mean())
            records.append(
                {
                    "depth": outcome.depth,
                    "home_arrivals": sum(x is not None for x in outcome.home_steps),
                    "natal_arrivals": sum(x is not None for x in outcome.natal_steps),
                    "restricted_mean_home_steps": float(restricted.mean()),
                    "paired_saving": mean,
                    "paired_saving_95": None
                    if np.isnan(half)
                    else [mean - half, mean + half],
                    "rescued": int((came_home & ~reference_home).sum()),
                    "lost": int((reference_home & ~came_home).sum()),
                    "decisions": outcome.decisions,
                    "milliseconds_per_decision": 1000
                    * outcome.seconds
                    / outcome.decisions,
                    "groups": outcome.group_counts[-1],
                }
            )
        return records

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe record with every seed and the summary."""
        return {**asdict(self), "summary": self.summary()}

    def _restricted(self, outcome: DepthOutcome) -> np.ndarray:
        return np.array(
            [self.steps if step is None else step for step in outcome.home_steps],
            dtype=float,
        )


def run_planning_depth(
    river: SparseRiverHoming,
    *,
    depths: Sequence[int],
    seeds: Sequence[int],
    steps: int,
    max_sequences: int = 4_194_304,
    combine: str = "all",
) -> PlanningDepthResult:
    """Run one closed loop per depth and seed from the sea cell.

    At each step the agent senses one cue, updates its exact belief, scores all
    action sequences of the given depth, takes the most probable first action
    and moves. A run ends when it reaches ``river.home`` or after ``steps``.
    """
    depths, seeds = list(depths), list(seeds)
    if not depths or len(set(depths)) != len(depths):
        raise ValueError("depths must be nonempty and unique")
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be nonempty and unique")
    if any(isinstance(s, bool) or not isinstance(s, int) or s < 0 for s in seeds):
        raise ValueError("seeds must be nonnegative integers")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps < 1:
        raise ValueError("steps must be a positive integer")
    outcomes = tuple(
        _run_depth(
            river,
            LookaheadPlanner(
                river.model, depth, max_sequences=max_sequences, combine=combine
            ),
            seeds,
            steps,
        )
        for depth in depths
    )
    return PlanningDepthResult(
        states=river.model.states,
        lower_bound=river.lower_bound,
        steps=steps,
        seeds=tuple(seeds),
        outcomes=outcomes,
    )


def _run_depth(
    river: SparseRiverHoming,
    planner: LookaheadPlanner,
    seeds: Sequence[int],
    steps: int,
) -> DepthOutcome:
    model = river.model
    cumulative = np.cumsum(model.observation, axis=0)
    generators = [np.random.default_rng(seed) for seed in seeds]
    natal: list[int | None] = [None] * len(seeds)
    home: list[int | None] = [None] * len(seeds)
    active = np.arange(len(seeds))
    true_state = np.full(len(seeds), river.sea)
    belief = np.repeat(model.initial[:, None], len(seeds), axis=1)
    decisions = 0
    started = time.perf_counter()
    for step in range(steps):
        if step % _DRAW_BLOCK == 0:
            draws = np.stack([g.random((_DRAW_BLOCK, 2)) for g in generators], axis=1)
        for position, agent in enumerate(active):
            if natal[agent] is None and river.natal[true_state[position]]:
                natal[agent] = step
            if true_state[position] == river.home:
                home[agent] = step
        moving = true_state != river.home
        active, true_state, belief = (
            active[moving],
            true_state[moving],
            belief[:, moving],
        )
        if not len(active):
            break
        cue, chance = draws[step % _DRAW_BLOCK, active].T
        observed = np.minimum(
            (cue[None] >= cumulative[:, true_state]).sum(axis=0),
            len(cumulative) - 1,
        )
        belief = model.condition(belief, observed)
        action = planner.choose(belief)
        decisions += len(active)
        belief = model.advance(belief, action)
        moved = chance < model.move[action, true_state]
        true_state = np.where(moved, model.targets[action, true_state], true_state)
    return DepthOutcome(
        depth=planner.depth,
        natal_steps=tuple(natal),
        home_steps=tuple(home),
        decisions=decisions,
        seconds=time.perf_counter() - started,
        group_counts=planner.group_counts,
    )
