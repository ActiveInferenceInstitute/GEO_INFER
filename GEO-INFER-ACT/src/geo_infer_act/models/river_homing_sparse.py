"""River-homing models for networks with thousands of cells.

:mod:`geo_infer_act.models.river_homing` compiles exact fractions into dense
tables for small networks and GNN export. This module compiles the same declared
rules to float64 relation arrays for
:class:`~geo_infer_act.core.flow_planning.LookaheadPlanner`.
"""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping

import numpy as np

from geo_infer_act.core.flow_planning import SparseFlowModel
from geo_infer_act.core.h3_flow_network import H3FlowNetwork
from geo_infer_act.models.river_homing import (
    HABITATS,
    ODORS,
    RiverHomingParameters,
    cue_fields,
    log_preferences,
)


@dataclass(frozen=True, eq=False)
class SparseRiverHoming:
    """River-homing model on relation arrays, without a dense transition table.

    ``model`` holds the same A-E values as :class:`RiverHomingModel` in float64.
    ``natal`` marks the natal stream; ``home`` is its last selected cell.
    ``lower_bound`` is the fewest moves from the sea cell to ``home``.
    """

    model: SparseFlowModel
    natal: np.ndarray
    sea: int
    home: int
    lower_bound: int


def _sparse_river(
    *,
    habitat: np.ndarray,
    odor: np.ndarray,
    successor: np.ndarray,
    upstream: np.ndarray,
    side: np.ndarray,
    natal: np.ndarray,
    sea: int,
    outlet: int,
    home: int,
    parameters: RiverHomingParameters,
) -> SparseRiverHoming:
    """Assemble A-E from cue fields and relation indices (``-1`` for no relation)."""
    states = len(habitat)
    cell = np.arange(states)
    habitat_table = np.array(parameters.habitat_likelihood, dtype=float)
    odor_table = np.array(parameters.odor_likelihood, dtype=float)
    observation = (
        habitat_table[habitat][:, :, None] * odor_table[odor][:, None, :]
    ).reshape(states, -1)
    relations = np.stack([successor, successor, upstream, side])
    probability = np.array(
        [
            parameters.hold_drift,
            parameters.downstream_move,
            parameters.upstream_move,
            parameters.turn_move,
        ],
        dtype=float,
    )
    present = relations >= 0
    initial = np.zeros(states)
    initial[sea] = float(parameters.initial_sea)
    initial[outlet] += 1 - float(parameters.initial_sea)
    current, bound = home, 0
    while current != sea:
        current, bound = int(successor[current]), bound + 1
        if current < 0 or bound > states:
            raise ValueError("The home cell must drain to the sea cell")
    return SparseRiverHoming(
        model=SparseFlowModel(
            observation=observation.T,
            targets=np.where(present, relations, cell),
            move=probability[:, None] * present,
            preferences=log_preferences(parameters),
            initial=initial,
            habit=np.array(parameters.habit, dtype=float),
        ),
        natal=natal,
        sea=sea,
        home=home,
        lower_bound=bound,
    )


def compile_sparse_river_homing(
    network: H3FlowNetwork, parameters: RiverHomingParameters | None = None
) -> SparseRiverHoming:
    """Compile the river-homing model of ``network`` without dense tables.

    Values equal :func:`compile_river_homing` converted to float64. Use this
    form for networks with thousands of cells; exact fractions, GNN export and
    the domain sidecar stay with the dense compiler.
    """
    parameters = parameters or RiverHomingParameters()
    index = network.index()
    habitat, odor, landmarks = cue_fields(network, parameters)

    def relation(targets: Mapping[str, str | None]) -> np.ndarray:
        return np.array(
            [
                -1 if (target := targets[cell]) is None else index[target]
                for cell in network.cells
            ]
        )

    return _sparse_river(
        habitat=np.array(habitat),
        odor=np.array(odor),
        successor=relation(network.successor),
        upstream=relation(network.upstream),
        side=relation(network.side),
        natal=np.array([network.roles[cell] == "natal" for cell in network.cells]),
        sea=index[landmarks["sea"]],
        outlet=index[landmarks["outlet"]],
        home=index[landmarks["home"]],
        parameters=parameters,
    )


def branching_river_homing(
    *,
    main_stem: int,
    natal_confluence: int,
    natal_length: int,
    tributary_spacing: int,
    tributary_length: int,
    parameters: RiverHomingParameters | None = None,
) -> SparseRiverHoming:
    """Build the river-homing model on a declared regular branching river.

    This is an abstract network for studying size and planning depth. It has no
    geography: a sea cell, ``main_stem`` cells numbered from the outlet, one
    natal stream joining at main-stem position ``natal_confluence`` and one
    tributary every ``tributary_spacing`` positions elsewhere. Cue fields and
    probabilities follow the same rules as the H3 networks.
    """
    parameters = parameters or RiverHomingParameters()
    for name, value, minimum in (
        ("main_stem", main_stem, 2),
        ("natal_confluence", natal_confluence, 0),
        ("natal_length", natal_length, 1),
        ("tributary_spacing", tributary_spacing, 1),
        ("tributary_length", tributary_length, 0),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ValueError(f"{name} must be an integer of at least {minimum}")
    if natal_confluence >= main_stem:
        raise ValueError("natal_confluence must lie on the main stem")
    joins = [(natal_confluence, natal_length)]
    if tributary_length:
        joins += [
            (position, tributary_length)
            for position in range(tributary_spacing - 1, main_stem, tributary_spacing)
            if position != natal_confluence
        ]
    states = 1 + main_stem + sum(length for _, length in joins)
    successor = np.full(states, -1)
    upstream = np.full(states, -1)
    side = np.full(states, -1)
    habitat = np.full(states, HABITATS.index("creek"))
    odor = np.zeros(states, dtype=np.int64)
    main = np.arange(1, main_stem + 1)
    successor[main] = main - 1
    upstream[main - 1] = main
    habitat[main] = np.where(
        main - 1 <= parameters.estuary_hops,
        HABITATS.index("estuary"),
        HABITATS.index("river"),
    )
    habitat[0] = HABITATS.index("marine")
    confluence = 1 + natal_confluence
    odor[: confluence + 1] = ODORS.index("faint")
    strong = max(0, confluence - parameters.strong_plume_hops)
    odor[strong : confluence + 1] = ODORS.index("strong")
    start = main_stem + 1
    for position, length in joins:
        stream = np.arange(start, start + length)
        side[1 + position] = start
        successor[stream] = np.concatenate([[1 + position], stream[:-1]])
        upstream[stream[:-1]] = stream[1:]
        start += length
    natal = np.zeros(states, dtype=bool)
    natal[main_stem + 1 : main_stem + 1 + natal_length] = True
    odor[natal] = ODORS.index("strong")
    return _sparse_river(
        habitat=habitat,
        odor=odor,
        successor=successor,
        upstream=upstream,
        side=side,
        natal=natal,
        sea=0,
        outlet=1,
        home=main_stem + natal_length,
        parameters=parameters,
    )
