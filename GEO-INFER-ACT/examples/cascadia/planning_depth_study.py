#!/usr/bin/env python3
"""Ask how far ahead a river-homing agent must plan as the network grows.

Runs paired closed loops on real H3 networks traced from the retained lower
Smith River lines, on declared regular branching rivers with thousands of
cells, and on a seeded set of parameter settings. Everything runs on a CPU.

    uv run python GEO-INFER-ACT/examples/cascadia/planning_depth_study.py \
        --part smoke --output /tmp/planning-depth.json
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterator
from dataclasses import replace
from fractions import Fraction
import json
from pathlib import Path
import platform
from typing import Any

import numpy as np

from geo_infer_act.core.h3_flow_network import (
    FlowNetworkSelection,
    compile_flow_network,
)
from geo_infer_act.models.river_homing import RiverHomingParameters
from geo_infer_act.models.river_homing_sparse import (
    SparseRiverHoming,
    branching_river_homing,
    compile_sparse_river_homing,
)
from geo_infer_act.models.river_homing_study import Condition, condition_parameters
from geo_infer_act.runners.planning_depth import run_planning_depth

FLOWLINES = (
    Path(__file__).resolve().parents[3]
    / "GEO-INFER-PLACE/src/geo_infer_place/hydrography/data"
    / "smith_expanded/flowlines.geojson"
)
Case = tuple[dict[str, Any], SparseRiverHoming, dict[str, Any]]

BRANCHING = {
    "branching-5k": {
        "main_stem": 1000,
        "natal_confluence": 150,
        "natal_length": 40,
        "tributary_spacing": 10,
        "tributary_length": 40,
    },
    "branching-20k": {
        "main_stem": 4000,
        "natal_confluence": 600,
        "natal_length": 40,
        "tributary_spacing": 10,
        "tributary_length": 40,
    },
}


def smith_river(resolution: int, parameters: RiverHomingParameters | None = None):
    """Compile the whole retained lower Smith River excerpt at one resolution."""
    features = json.loads(FLOWLINES.read_text(encoding="utf-8"))["features"]
    selection = FlowNetworkSelection(
        resolution=resolution,
        natal_stream="Rowdy Creek",
        natal_cells=10_000,
        side_channel_cells=10_000,
        outlet="largest",
        max_sea_gap=40,
    )
    return compile_sparse_river_homing(
        compile_flow_network(features, selection), parameters
    )


def size_cases() -> Iterator[Case]:
    """Real and branching rivers of growing size with the reference values."""
    for resolution, depths, seeds in (
        (10, [1, 2, 3, 4, 6, 8], 128),
        (12, [1, 2, 3, 4, 6], 128),
        (13, [1, 2, 3, 4, 5], 64),
    ):
        yield (
            {"network": f"smith-river-res{resolution}", "condition": "reference"},
            smith_river(resolution),
            {"depths": depths, "seeds": seeds, "bounds": 8},
        )
    for name, depths, seeds in (
        ("branching-5k", [1, 2, 3, 4, 6, 8], 128),
        ("branching-20k", [1, 2, 3, 4, 5], 64),
    ):
        yield (
            {"network": name, "condition": "reference"},
            branching_river_homing(**BRANCHING[name]),
            {"depths": depths, "seeds": seeds, "bounds": 8},
        )


def condition_cases() -> Iterator[Case]:
    """The two altered assumptions of the retained seed study."""
    for condition in (Condition.UNIFORM_HABIT, Condition.UNINFORMATIVE_ODOR):
        parameters = condition_parameters(RiverHomingParameters(), condition)
        for name, river in (
            ("smith-river-res10", smith_river(10, parameters)),
            (
                "branching-5k",
                branching_river_homing(
                    **BRANCHING["branching-5k"], parameters=parameters
                ),
            ),
        ):
            yield (
                {"network": name, "condition": condition.value},
                river,
                {"depths": [1, 2, 3, 4, 5], "seeds": 64, "bounds": 8},
            )


def sampled_parameters(count: int, seed: int = 0) -> list[RiverHomingParameters]:
    """Draw distinct dyadic parameter settings from declared ranges."""
    rng = np.random.default_rng(seed)
    eighths = lambda *values: [Fraction(value, 8) for value in values]  # noqa: E731
    choices: dict[str, list[Any]] = {
        "hold_drift": eighths(1, 2, 3, 4),
        "downstream_move": eighths(4, 5, 6, 7),
        "upstream_move": eighths(3, 4, 5, 6),
        "turn_move": eighths(2, 4, 6),
        "home_preference": [2.0, 4.0, 6.0],
        "odor_preference": [(-4.0, 1.0, 2.0), (-2.0, 1.0, 2.0), (-1.0, 1.0, 2.0)],
        "habit": [
            tuple(eighths(1, 1, 4, 2)),
            tuple(eighths(1, 1, 5, 1)),
            tuple(eighths(1, 1, 3, 3)),
            tuple(eighths(1, 2, 3, 2)),
        ],
    }
    settings: dict[RiverHomingParameters, None] = {}
    while len(settings) < count:
        drawn = {
            name: values[int(rng.integers(len(values)))]
            for name, values in choices.items()
        }
        settings[replace(RiverHomingParameters(), **drawn)] = None
    return list(settings)


def sensitivity_cases() -> Iterator[Case]:
    """One hundred parameter settings on the 5,000-cell branching river."""
    for number, parameters in enumerate(sampled_parameters(100)):
        yield (
            {
                "network": "branching-5k",
                "condition": f"setting-{number:03d}",
                "parameters": {
                    name: str(getattr(parameters, name))
                    for name in (
                        "hold_drift",
                        "downstream_move",
                        "upstream_move",
                        "turn_move",
                        "home_preference",
                    )
                }
                | {
                    "odor_preference": list(parameters.odor_preference),
                    "habit": [str(value) for value in parameters.habit],
                },
            },
            branching_river_homing(**BRANCHING["branching-5k"], parameters=parameters),
            {"depths": [1, 3, 5], "seeds": 64, "bounds": 6},
        )


def rule_cases() -> Iterator[Case]:
    """Four habits, judging each move by all of its plans or by the best one."""
    for combine in ("all", "best"):
        for eighths in ((1, 1, 4, 2), (1, 1, 5, 1), (1, 2, 3, 2), (1, 1, 3, 3)):
            habit = tuple(Fraction(value, 8) for value in eighths)
            yield (
                {
                    "network": "branching-5k",
                    "condition": f"{combine}-habit-{'-'.join(map(str, eighths))}",
                    "combine": combine,
                },
                branching_river_homing(
                    **BRANCHING["branching-5k"],
                    parameters=RiverHomingParameters(habit=habit),
                ),
                {"depths": [1, 2, 3, 5], "seeds": 64, "bounds": 6},
            )


def smoke_cases() -> Iterator[Case]:
    """A run of a few seconds that touches both kinds of network."""
    yield (
        {"network": "smith-river-res10", "condition": "reference"},
        smith_river(10),
        {"depths": [1, 3], "seeds": 8, "bounds": 4},
    )
    yield (
        {"network": "branching-5k", "condition": "reference"},
        branching_river_homing(**BRANCHING["branching-5k"]),
        {"depths": [1, 3], "seeds": 8, "bounds": 4},
    )


PARTS: dict[str, Callable[[], Iterator[Case]]] = {
    "smoke": smoke_cases,
    "size": size_cases,
    "conditions": condition_cases,
    "sensitivity": sensitivity_cases,
    "rule": rule_cases,
}


def main() -> None:
    """Run one part and write every seed outcome and summary as JSON."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--part", choices=sorted(PARTS), default="smoke")
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    if arguments.output.exists():
        parser.error(f"{arguments.output} already exists")
    records: list[dict[str, Any]] = []
    for label, river, run in PARTS[arguments.part]():
        result = run_planning_depth(
            river,
            depths=run["depths"],
            seeds=range(run["seeds"]),
            steps=run["bounds"] * river.lower_bound,
            combine=label.get("combine", "all"),
        )
        records.append({**label, **result.to_dict()})
        for row in result.summary():
            print(
                f"{label['network']} {label['condition']} cells={result.states} "
                f"depth={row['depth']} home={row['home_arrivals']}/{run['seeds']} "
                f"mean_steps={row['restricted_mean_home_steps']:.1f} "
                f"saved={row['paired_saving']:.1f} "
                f"ms={row['milliseconds_per_decision']:.2f}",
                flush=True,
            )
        report = {
            "schema_version": "geo-infer-act/planning-depth/1",
            "part": arguments.part,
            "numpy": np.__version__,
            "python": platform.python_version(),
            "runs": records,
        }
        arguments.output.write_text(
            json.dumps(report, sort_keys=True) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
