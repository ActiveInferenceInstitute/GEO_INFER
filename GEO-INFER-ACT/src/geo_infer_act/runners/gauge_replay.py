"""One daily query across three USGS gauges, evaluated on an unseen water year.

The discrete day index follows USGS reporting dates. A query selects which
archived threshold bit to condition on. It cannot change the physical dynamics.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

from geo_infer_act.core.gnn_factored_batch import FactoredPolicyEvaluator
from geo_infer_act.core.gnn_factored_contract import FactoredGNNArtifact, _unique_object
from geo_infer_act.utils.h3_adapter import get_h3_adapter

MAX_DATA_BYTES = 1_048_576
SITES = ("USGS-11532500", "USGS-11482500", "USGS-14400000")
FIXED = ("smith", "redwood", "chetco")
START = date(2021, 10, 1)
SPLIT = date(2023, 10, 1)
STOP = date(2024, 10, 1)
PATTERNS = np.array(list(itertools.product((0, 1), repeat=3)))


def _finite_number(value):
    # Large JSON integers can overflow when NumPy converts the series to float.
    return type(value) in (int, float) and abs(value) <= sys.float_info.max


def _daily_arrays(days, start, stop):
    """Keep dates on their original grid, including missing-quality days."""
    if not isinstance(days, list) or len(days) != (stop - start).days:
        raise ValueError("Expected one row per reporting date")
    for i, row in enumerate(days):
        if (
            not isinstance(row, dict)
            or row.get("date") != (start + timedelta(days=i)).isoformat()
        ):
            raise ValueError("Expected consecutive reporting dates in order")
        if (
            not isinstance(row.get("cfs"), list)
            or len(row["cfs"]) != 3
            or any(not _finite_number(x) or x < 0 for x in row["cfs"])
        ):
            raise ValueError("Expected three finite nonnegative discharge values")
        if (
            not isinstance(row.get("estimated"), list)
            or len(row["estimated"]) != 3
            or any(type(flag) is not bool for flag in row["estimated"])
        ):
            raise ValueError("Expected three boolean quality flags")
    return (
        np.array([row["cfs"] for row in days], dtype=float),
        np.array([row["estimated"] for row in days], dtype=bool),
    )


def fit_gauges(stations: list[dict], training: list[dict]) -> tuple[dict, dict]:
    """Build an explicit GNN source using water years 2022 and 2023 only."""
    if (
        not isinstance(stations, list)
        or not all(isinstance(site, dict) for site in stations)
        or tuple(site.get("id") for site in stations) != SITES
    ):
        raise ValueError("Expected Smith, Redwood, Chetco station order")
    adapter = get_h3_adapter()
    cells = []
    for station in stations:
        if (
            station.get("parameter_code"),
            station.get("statistic_id"),
            station.get("unit_of_measure"),
            station.get("approval_status"),
        ) != ("00060", "00003", "ft^3/s", "Approved"):
            raise ValueError("Expected approved USGS daily mean discharge in ft^3/s")
        lat, lon = station.get("lat"), station.get("lon")
        if (
            not _finite_number(lat)
            or not _finite_number(lon)
            or not -90 <= lat <= 90
            or not -180 <= lon <= 180
        ):
            raise ValueError("Invalid station coordinates")
        cells.append(adapter.latlng_to_cell(lat, lon, 8))
    if len(set(cells)) != len(SITES):
        raise ValueError("Each gauge must occupy a distinct H3 cell")

    flow, estimated = _daily_arrays(training, START, SPLIT)
    valid = ~estimated.any(axis=1)
    adjacent = valid[1:] & valid[:-1]
    if not adjacent.any():
        raise ValueError("No complete adjacent training days")
    # Nearest-rank quantile. Do not close holes before counting transitions.
    rank = math.ceil(0.75 * valid.sum())
    threshold = np.sort(flow[valid], axis=0)[rank - 1]
    pattern = (flow >= threshold) @ np.array([4, 2, 1])
    counts = np.ones((8, 8), dtype=int)
    np.add.at(counts, (pattern[1:][adjacent], pattern[:-1][adjacent]), 1)
    kernel = counts / counts.sum(axis=0)
    initial = np.bincount(pattern[valid], minlength=8) / valid.sum()

    # Prior to the first query the sensor coordinate is arbitrary. The next
    # action deterministically sets it, independently of its previous value.
    labels = [f"{site}@{cell}" for site, cell in zip(SITES, cells, strict=True)]
    model = {
        "model_name": "Northern California and Oregon daily gauge queries",
        "state_factors": [
            {"id": "high_flow", "states": ["".join(map(str, row)) for row in PATTERNS]},
            {"id": "gauge", "states": labels},
        ],
        "control_factors": [{"id": "query", "actions": labels}],
        "modalities": [
            {
                "id": "discharge_class",
                "dependencies": [0, 1],
                "outcomes": ["below", "high"],
                "likelihood": [(1 - PATTERNS).tolist(), PATTERNS.tolist()],
                "preferences": [0, 0],
            }
        ],
        "transitions": [
            {
                "dependencies": [0],
                "control_factor": 0,
                "probabilities": np.repeat(kernel[:, :, None], 3, axis=2).tolist(),
            },
            {
                "dependencies": [],
                "control_factor": 0,
                "probabilities": np.eye(3, dtype=int).tolist(),
            },
        ],
        "initial_joint": np.outer(initial, [1, 0, 0]).ravel().tolist(),
        "policies": [[[i]] for i in range(3)],
        "policy_prior": [1 / 3] * 3,
    }
    metadata = {
        "stations": [
            dict(station, h3=cell, threshold_cfs=float(cutoff))
            for station, cell, cutoff in zip(stations, cells, threshold, strict=True)
        ],
        "training": {
            "complete_days": int(valid.sum()),
            "adjacent_pairs": int(adjacent.sum()),
            "excluded_days": int((~valid).sum()),
            "nearest_rank": rank,
        },
    }
    return model, metadata


def encode_source(model: dict) -> bytes:
    """Canonical source bytes for the separately installed GNN producer."""
    return (json.dumps(model, indent=2, allow_nan=False) + "\n").encode()


def _check_export(artifact, model):
    data = artifact.to_dict()
    digest = hashlib.sha256(encode_source(model)).hexdigest()
    if (
        data["provenance"]["source_sha256"] != digest
        or data["time"]["step_seconds"] != 86400
    ):
        raise ValueError("Export does not match training source and daily step")
    if any(data[key] != value for key, value in model.items()):
        raise ValueError("Exported model differs from fitted tables")


def _simulate(model, evaluator, strategy, n_days, observe, order=(0, 1, 2)):
    """Forecast and choose before observing. Only the queried bit is accessible."""
    kernel = np.asarray(model["transitions"][0]["probabilities"])[:, :, 0]
    q = np.asarray(model["initial_joint"]).reshape(8, 3).sum(axis=1)
    forecasts, queries, gains = [], [], []
    for t in range(n_days):
        predicted = kernel @ q
        predicted /= predicted.sum()
        forecasts.append(predicted @ PATTERNS)
        if strategy == "blind":
            q = predicted
            continue
        if strategy == "active":
            # The previous gauge does not enter either transition kernel.
            joint = np.outer(q, [1, 0, 0]).reshape(1, -1)
            result = evaluator.evaluate(joint)
            query = result.selected_action[0][0]
            gains.append(result.information_gain[0].tolist())
        elif strategy == "rotate":
            query = order[t % 3]
        else:
            query = FIXED.index(strategy)
        queries.append(query)
        value = observe(t, query)
        # Exact Bayes filter for this deterministic report modality.
        conditioned = predicted * (PATTERNS[:, query] == value)
        q = conditioned / conditioned.sum()
    return np.array(forecasts), queries, gains


def _paired_sensitivity(days: list[dict]) -> dict:
    """Rescore fixed trajectories, leaving out dates or sites only after inference.

    Each day contributes one paired loss difference averaged across sites.
    Keeping the forecasts fixed measures the influence of score terms, not
    the effect of a gauge outage on later beliefs or decisions.
    """
    actual = np.array([day["actual"] for day in days])
    active_loss = (np.array([day["forecast"] for day in days]) - actual) ** 2
    n = len(days)
    comparisons = {}
    for group in ("baselines", "rotations"):
        for name in days[0][group]:
            forecasts = np.array([day[group][name]["forecast"] for day in days])
            paired = active_loss - (forecasts - actual) ** 2
            daily = paired.mean(axis=1)
            cumulative = np.concatenate(([0.0], np.cumsum(daily)))
            total = daily.sum()
            omissions = {}
            for length in (7, 30, 90):
                # Subtract every contiguous window in one pass, without
                # wrapping September into the previous October.
                removed = cumulative[length:] - cumulative[:-length]
                remaining = (total - removed) / (n - length)
                lower = int(np.count_nonzero(remaining < -1e-12))
                higher = int(np.count_nonzero(remaining > 1e-12))
                summary = {
                    "windows": len(remaining),
                    "active_lower": lower,
                    "comparator_lower": higher,
                    "ties": len(remaining) - lower - higher,
                }
                for key, index in (
                    ("min", int(remaining.argmin())),
                    ("max", int(remaining.argmax())),
                ):
                    summary[key] = {
                        "start": days[index]["date"],
                        "end": days[index + length - 1]["date"],
                        "delta": float(remaining[index]),
                    }
                omissions[str(length)] = summary
            comparisons[name] = {
                "brier_delta": float(total / n),
                "omit_days": omissions,
                "omit_station": {
                    site: float(np.delete(paired, i, axis=1).mean())
                    for i, site in enumerate(FIXED)
                },
            }
    return comparisons


def _dataset_rows(dataset):
    if not isinstance(dataset, dict) or not isinstance(dataset.get("days"), list):
        raise ValueError("Expected a gauge dataset with a daily series")
    return dataset.get("stations"), dataset["days"]


def replay_gauges(dataset: dict, artifact: FactoredGNNArtifact) -> dict:
    """Compare policies and retain each pre-observation forecast alongside its date.

    The active trace keeps its existing fields. Baselines and alternative
    rotations share the day's actual bits, and a blind query is represented by
    None. The headline rotation appears in baselines only.
    """
    cut = (SPLIT - START).days
    stations, days = _dataset_rows(dataset)
    model, report = fit_gauges(stations, days[:cut])
    _check_export(artifact, model)
    test = days[cut:]
    flow, estimated = _daily_arrays(test, SPLIT, STOP)
    if estimated.any():
        raise ValueError("Held-out series contains estimated values")
    thresholds = [station["threshold_cfs"] for station in report["stations"]]
    actual = (flow >= thresholds).astype(int)
    evaluator = FactoredPolicyEvaluator(artifact)
    # Group scores after forecasting. Never restart the filter at a month boundary.
    months = np.array([row["date"][:7] for row in test])
    periods = {
        month: {"days": int((months == month).sum()), "brier": {}}
        for month in dict.fromkeys(months.tolist())
    }

    def add_trace(group, name, forecasts, queries):
        for day, forecast, query in zip(
            report["days"], forecasts, queries, strict=True
        ):
            day[group][name] = {"forecast": forecast.tolist(), "queried": query}

    scores = {}
    for strategy in ("active", "rotate", *FIXED, "blind"):
        forecasts, queries, gains = _simulate(
            model, evaluator, strategy, len(test), lambda t, site: actual[t, site]
        )
        errors = (forecasts - actual) ** 2
        for month, period in periods.items():
            period["brier"][strategy] = float(errors[months == month].mean())
        scores[strategy] = {
            "brier": float(errors.mean()),
            "by_station": errors.mean(axis=0).tolist(),
            "queries": [queries.count(i) for i in range(3)],
        }
        if strategy == "active":
            report["days"] = [
                {
                    "date": day["date"],
                    "queried": queries[i],
                    "forecast": forecasts[i].tolist(),
                    "actual": actual[i].tolist(),
                    "information_gain_nats": gains[i],
                    "baselines": {},
                    "rotations": {},
                }
                for i, day in enumerate(test)
            ]
        else:
            aligned_queries = [None] * len(test) if strategy == "blind" else queries
            add_trace("baselines", strategy, forecasts, aligned_queries)
    # Sensitivity only. The headline rotation starts with Smith, then
    # Redwood and Chetco, regardless of which order scores best.
    rotations = {"-".join(FIXED): scores["rotate"]["brier"]}
    for order in itertools.permutations(range(3)):
        if order == (0, 1, 2):
            continue
        forecasts, queries, _ = _simulate(
            model,
            evaluator,
            "rotate",
            len(test),
            lambda t, site: actual[t, site],
            order,
        )
        name = "-".join(FIXED[i] for i in order)
        rotations[name] = float(np.mean((forecasts - actual) ** 2))
        add_trace("rotations", name, forecasts, queries)
    report.update(
        paired_sensitivity=_paired_sensitivity(report["days"]),
        rotation_brier=rotations,
        scores=scores,
        monthly=periods,
        station_days=actual.size,
        high_days=actual.sum(axis=0).tolist(),
        artifact_sha256=artifact.digest,
        source_sha256=artifact.to_dict()["provenance"]["source_sha256"],
    )
    return report


def _finite_float(token: str) -> float:
    number = float(token)
    if not math.isfinite(number):
        raise ValueError("Nonfinite number in gauge dataset")
    return number


def _read_dataset(path: Path, expected: str | None) -> tuple[dict, str]:
    """Bind the full observation table, including the held-out year, to one read."""
    if expected is not None and not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError(
            "Expected 64 lowercase hexadecimal digits for --expect-data-sha256"
        )
    with path.open("rb") as stream:
        raw = stream.read(MAX_DATA_BYTES + 1)
    if len(raw) > MAX_DATA_BYTES:
        raise ValueError("Gauge dataset exceeds one MiB")
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError(f"Gauge dataset SHA-256 mismatch (received {digest})")
    dataset = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_finite_float,
        parse_float=_finite_float,
    )
    return dataset, digest


def main(argv: list[str] | None = None) -> None:
    """Write a new model source, or replay a separately exported model."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Normalized USGS daily discharge JSON")
    parser.add_argument("output", type=Path, help="New source or replay file")
    parser.add_argument("--artifact", type=Path, help="Replay instead of fitting only")
    parser.add_argument(
        "--expect-data-sha256",
        metavar="HEX",
        help="Require this SHA-256 of the complete normalized input before fitting or replay",
    )
    args = parser.parse_args(argv)
    try:
        dataset, digest = _read_dataset(args.data, args.expect_data_sha256)
        if args.artifact:
            report = replay_gauges(dataset, FactoredGNNArtifact.load(args.artifact))
            report["data_sha256"] = digest
            payload = encode_source(report)
        else:
            stations, days = _dataset_rows(dataset)
            source, _ = fit_gauges(stations, days[: (SPLIT - START).days])
            payload = encode_source(source)
        with args.output.open("xb") as stream:
            stream.write(payload)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
