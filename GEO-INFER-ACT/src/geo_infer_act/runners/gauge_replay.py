"""One daily query across three USGS gauges, evaluated on an unseen water year.

The discrete day index follows USGS reporting dates. A query selects which
archived threshold bit to condition on. It cannot change the physical dynamics.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from datetime import date, timedelta
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import sys
from typing import Any, NamedTuple, TypeGuard

import numpy as np

from geo_infer_act.core.gnn_factored_batch import FactoredPolicyEvaluator
from geo_infer_act.core.gnn_factored_contract import FactoredGNNArtifact, _unique_object
from geo_infer_act.utils.h3_adapter import get_h3_adapter

MAX_DATA_BYTES = 1_048_576
MAX_RECEIPT_BYTES = 4 * 1_048_576
SITES = ("USGS-11532500", "USGS-11482500", "USGS-14400000")
FIXED = ("smith", "redwood", "chetco")
START = date(2021, 10, 1)
SPLIT = date(2023, 10, 1)
STOP = date(2024, 10, 1)
PATTERNS = np.array(list(itertools.product((0, 1), repeat=3)))


def _finite_number(value: object) -> TypeGuard[int | float]:
    # Large JSON integers can overflow when NumPy converts the series to float.
    if type(value) is not int and type(value) is not float:
        return False
    return abs(value) <= sys.float_info.max


def _daily_arrays(
    days: list[dict], start: date, stop: date
) -> tuple[np.ndarray, np.ndarray]:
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


def _check_export(artifact: FactoredGNNArtifact, model: dict) -> None:
    data = artifact.to_dict()
    digest = hashlib.sha256(encode_source(model)).hexdigest()
    if (
        data["provenance"]["source_sha256"] != digest
        or data["time"]["step_seconds"] != 86400
    ):
        raise ValueError("Export does not match training source and daily step")
    if any(data[key] != value for key, value in model.items()):
        raise ValueError("Exported model differs from fitted tables")


class _Trajectory(NamedTuple):
    forecasts: np.ndarray
    queries: list[int]
    gains: list[list[float]]
    final_prediction: np.ndarray
    final_posterior: np.ndarray


def _predict(kernel: np.ndarray, belief: np.ndarray) -> np.ndarray:
    predicted = kernel @ belief
    return predicted / predicted.sum()


def _simulate(
    model: dict,
    evaluator: FactoredPolicyEvaluator,
    strategy: str,
    n_days: int,
    observe: Callable[[int, int], int | None],
    order: tuple[int, ...] = (0, 1, 2),
    *,
    unavailable: Callable[[int, int], bool] | None = None,
) -> _Trajectory:
    """Forecast and choose before observing. Only the queried bit is accessible."""
    if n_days < 1:
        raise ValueError("Expected at least one reporting day")
    kernel = np.asarray(model["transitions"][0]["probabilities"])[:, :, 0]
    q = np.asarray(model["initial_joint"]).reshape(8, 3).sum(axis=1)
    forecasts, queries, gains = [], [], []
    for t in range(n_days):
        predicted = _predict(kernel, q)
        forecasts.append(predicted @ PATTERNS)
        if strategy == "blind":
            q = predicted
            continue
        if strategy == "active":
            # The previous gauge does not enter either transition kernel.
            joint = np.outer(q, [1, 0, 0]).reshape(1, -1)
            result = evaluator.evaluate(joint)
            query = result.selected_action[0][0]
            if unavailable is not None and unavailable(t, query):
                # A service notice constrains the query, never the physical state.
                # Restrict the one-step posterior to available actions. Keeping
                # their order preserves the evaluator's first-maximum tie break.
                eligible = [i for i in range(len(SITES)) if not unavailable(t, i)]
                query = max(eligible, key=lambda i: result.policy_posterior[0, i])
            gains.append(result.information_gain[0].tolist())
        elif strategy == "rotate":
            query = order[t % len(order)]
            if unavailable is not None and unavailable(t, query):
                # One station is down. Substitute its successor for this day
                # only, keeping the original calendar phase on subsequent days.
                query = order[(t + 1) % len(order)]
        else:
            query = FIXED.index(strategy)
        queries.append(query)
        value = observe(t, query)
        if value is None:
            # A failed query consumes the day but gives no information.
            q = predicted
            continue
        # Exact Bayes filter for this deterministic report modality.
        conditioned = predicted * (PATTERNS[:, query] == value)
        q = conditioned / conditioned.sum()
    return _Trajectory(np.array(forecasts), queries, gains, predicted, q)


def _explain_query(
    model: dict,
    evaluator: FactoredPolicyEvaluator,
    days: list[dict],
    stations: list[dict],
    actual: np.ndarray,
    stamp: str,
) -> dict:
    """Replay the active history through stamp, withholding all later observations."""
    dates = [day["date"] for day in days]
    if stamp not in dates:
        raise ValueError(
            f"Expected a YYYY-MM-DD reporting date from {dates[0]} to {dates[-1]}"
        )
    index = dates.index(stamp)
    trace = _simulate(
        model, evaluator, "active", index + 1, lambda t, site: int(actual[t, site])
    )
    site = trace.queries[-1]
    station = stations[site]
    # Hold the query and its history fixed. A missed report leaves today's
    # prediction unchanged. Both branches take the same physical transition.
    following = None
    if index + 1 < len(days):
        kernel = np.asarray(model["transitions"][0]["probabilities"])[:, :, 0]
        following = {
            "date": dates[index + 1],
            "received": (_predict(kernel, trace.final_posterior) @ PATTERNS).tolist(),
            "missed": (_predict(kernel, trace.final_prediction) @ PATTERNS).tolist(),
        }
    return {
        "schema": "geo-infer-gauge-query/v1",
        "date": stamp,
        "sites": list(SITES),
        "forecast": trace.forecasts[-1].tolist(),
        "information_gain_nats": trace.gains[-1],
        "observation": {
            "site": SITES[site],
            "h3": station["h3"],
            "discharge_cfs": days[index]["cfs"][site],
            "threshold_cfs": station["threshold_cfs"],
            "bit": int(actual[index, site]),
        },
        "patterns": model["state_factors"][0]["states"],
        "predicted": trace.final_prediction.tolist(),
        "posterior": trace.final_posterior.tolist(),
        "next_forecast": following,
    }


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
                summary: dict[str, Any] = {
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


def _dataset_rows(dataset: dict) -> tuple[list[dict], list[dict]]:
    if not isinstance(dataset, dict) or not isinstance(dataset.get("days"), list):
        raise ValueError("Expected a gauge dataset with a daily series")
    return dataset.get("stations", []), dataset["days"]


def _outage_report(
    model: dict,
    evaluator: FactoredPolicyEvaluator,
    days: list[dict],
    actual: np.ndarray,
    outage: tuple[str, str, str],
    announce_outage: bool,
) -> dict:
    """Compare service conditions with identical physical observations and budgets."""
    if (
        not isinstance(outage, tuple)
        or len(outage) != 3
        or not all(isinstance(value, str) for value in outage)
    ):
        raise ValueError("Expected outage (SITE, START, END)")
    site, start, end = outage
    if site not in SITES:
        raise ValueError(f"Outage site must be one of {', '.join(SITES)}")
    # Only exact ISO reporting dates in the validated holdout are eligible.
    dates = [day["date"] for day in days]
    if start not in dates or end not in dates or start > end:
        raise ValueError(
            f"Outage requires ordered YYYY-MM-DD dates from {dates[0]} to {dates[-1]}"
        )
    missing_site = SITES.index(site)
    first, last = dates.index(start), dates.index(end)

    def blocked(t: int, station: int) -> bool:
        return station == missing_site and first <= t <= last

    def full_service(t: int, station: int) -> int:
        return int(actual[t, station])

    def receive(t: int, station: int) -> int | None:
        return None if blocked(t, station) else full_service(t, station)

    traces: list[dict] = [
        {"date": stamp, "actual": bits.tolist()}
        for stamp, bits in zip(dates, actual, strict=True)
    ]
    scores = {}
    for strategy in ("active", "rotate"):
        paired: dict[str, Any] = {}
        conditions = ["full_service", "outage"]
        if announce_outage:
            conditions.append("announced")
        for condition in conditions:
            trace = _simulate(
                model,
                evaluator,
                strategy,
                len(days),
                full_service if condition == "full_service" else receive,
                unavailable=blocked if condition == "announced" else None,
            )
            forecasts, queries = trace.forecasts, trace.queries
            delivered = [0] * len(SITES)
            for t, (forecast, query) in enumerate(zip(forecasts, queries, strict=True)):
                received = condition == "full_service" or not blocked(t, query)
                delivered[query] += int(received)
                traces[t].setdefault(strategy, {})[condition] = {
                    "forecast": forecast.tolist(),
                    "queried": query,
                    "received": received,
                }
            errors = (forecasts - actual) ** 2
            paired[condition] = {
                "brier": float(errors.mean()),
                "by_station": errors.mean(axis=0).tolist(),
                "attempts": [queries.count(i) for i in range(len(SITES))],
                "received": delivered,
                "missed": len(days) - sum(delivered),
            }
        paired["brier_delta"] = (
            paired["outage"]["brier"] - paired["full_service"]["brier"]
        )
        if announce_outage:
            paired["notice_delta"] = (
                paired["announced"]["brier"] - paired["outage"]["brier"]
            )
        scores[strategy] = paired
    return {
        "schema": "geo-infer-gauge-outage/v2"
        if announce_outage
        else "geo-infer-gauge-outage/v1",
        "outage": {"site": site, "start": start, "end": end},
        "scores": scores,
        "station_days": actual.size,
        "days": traces,
    }


def replay_gauges(
    dataset: dict,
    artifact: FactoredGNNArtifact,
    *,
    outage: tuple[str, str, str] | None = None,
    announce_outage: bool = False,
    explain: str | None = None,
) -> dict:
    """Compare policies and retain each pre-observation forecast alongside its date.

    Set explain to an exact holdout date for a single active query and
    its received versus missed next-day forecasts under full service.
    With an inclusive (USGS site ID, start date, end date) outage, return
    a separate paired report for active and rotating queries only.
    Set announce_outage to add a third condition where both observers know
    which gauge is unavailable today before selecting their one query.
    Otherwise the active trace keeps its existing fields. Baselines and alternative
    rotations share the day's actual bits, and a blind query is represented by
    None. The headline rotation appears in baselines only.
    """
    if not isinstance(announce_outage, bool):
        raise ValueError("announce_outage must be a boolean")
    if announce_outage and outage is None:
        raise ValueError("announce_outage requires an outage interval")
    if explain is not None and outage is not None:
        raise ValueError("Cannot combine a query explanation with an outage")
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
    provenance = {
        "artifact_sha256": artifact.digest,
        "source_sha256": artifact.to_dict()["provenance"]["source_sha256"],
    }
    if explain is not None:
        return {
            **_explain_query(
                model, evaluator, test, report["stations"], actual, explain
            ),
            **provenance,
        }
    if outage is not None:
        report.update(
            _outage_report(model, evaluator, test, actual, outage, announce_outage)
        )
        report.update(provenance)
        return report
    # Group scores after forecasting. Never restart the filter at a month boundary.
    months = np.array([row["date"][:7] for row in test])
    periods: dict[str, dict[str, Any]] = {
        month: {"days": int((months == month).sum()), "brier": {}}
        for month in dict.fromkeys(months.tolist())
    }

    def add_trace(
        group: str, name: str, forecasts: np.ndarray, queries: Sequence[int | None]
    ) -> None:
        for day, forecast, query in zip(
            report["days"], forecasts, queries, strict=True
        ):
            day[group][name] = {"forecast": forecast.tolist(), "queried": query}

    scores = {}
    for strategy in ("active", "rotate", *FIXED, "blind"):
        trace = _simulate(
            model, evaluator, strategy, len(test), lambda t, site: actual[t, site]
        )
        forecasts, queries, gains = trace.forecasts, trace.queries, trace.gains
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
        trace = _simulate(
            model,
            evaluator,
            "rotate",
            len(test),
            lambda t, site: actual[t, site],
            order,
        )
        forecasts, queries = trace.forecasts, trace.queries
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
        **provenance,
    )
    return report


def _finite_float(token: str) -> float:
    number = float(token)
    if not math.isfinite(number):
        raise ValueError("Nonfinite number in gauge JSON")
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


def _check_receipt(expected: Any, saved: Any, path: str = "$") -> None:
    """Compare decoded JSON values, including types, and identify the first drift."""
    # Ordinary Python equality identifies True with 1 and 0.0 with 0.
    if type(saved) is not type(expected):
        raise ValueError(f"Gauge receipt type mismatch at {path}")
    if isinstance(expected, dict):
        for key, value in expected.items():
            if key not in saved:
                raise ValueError(f"Gauge receipt missing field at {path}.{key}")
            _check_receipt(value, saved[key], f"{path}.{key}")
        if len(expected) != len(saved):
            raise ValueError(f"Gauge receipt has unexpected fields at {path}")
    elif isinstance(expected, list):
        if len(expected) != len(saved):
            raise ValueError(f"Gauge receipt length mismatch at {path}")
        for index, (left, right) in enumerate(zip(expected, saved, strict=True)):
            _check_receipt(left, right, f"{path}[{index}]")
    elif expected != saved:
        raise ValueError(f"Gauge receipt value mismatch at {path}")


def _verify_receipt(path: Path, report: dict) -> None:
    """Read once and compare against the wire representation of the fresh replay."""
    with path.open("rb") as stream:
        raw = stream.read(MAX_RECEIPT_BYTES + 1)
    if len(raw) > MAX_RECEIPT_BYTES:
        raise ValueError("Gauge receipt exceeds four MiB")
    saved = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_finite_float,
        parse_float=_finite_float,
    )
    _check_receipt(json.loads(encode_source(report)), saved)


def main(argv: list[str] | None = None) -> None:
    """Fit, replay, verify an existing report, or explain a single query."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Normalized USGS daily discharge JSON")
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument(
        "output", type=Path, nargs="?", help="New source or replay file"
    )
    destination.add_argument(
        "--verify",
        type=Path,
        metavar="REPORT",
        help="Compare an existing report with a fresh replay. Supply --artifact and the original outage flags.",
    )
    destination.add_argument(
        "--explain",
        metavar="YYYY-MM-DD",
        help="Print one active query, belief update and next-day forecasts as JSON. Requires --artifact and full service.",
    )
    parser.add_argument("--artifact", type=Path, help="Replay instead of fitting only")
    parser.add_argument(
        "--expect-data-sha256",
        metavar="HEX",
        help="Require this SHA-256 of the complete normalized input before fitting or replay",
    )
    parser.add_argument(
        "--outage",
        action="append",
        nargs=3,
        metavar=("SITE", "START", "END"),
        help=(
            "Compare active and rotating queries with and without missed readings "
            "at one site (" + ", ".join(SITES) + ") over inclusive YYYY-MM-DD dates. "
            "Requires --artifact."
        ),
    )
    parser.add_argument(
        "--announce-outage",
        action="store_true",
        help="Also compare policies told today's unavailable gauge before selection. Requires --outage.",
    )
    args = parser.parse_args(argv)
    if args.explain is not None and (not args.artifact or args.outage):
        parser.error(
            "--explain requires --artifact and cannot be combined with --outage"
        )
    if args.verify is not None and not args.artifact:
        parser.error("--verify requires --artifact")
    if args.announce_outage and not args.outage:
        parser.error("--announce-outage requires --outage")
    if args.outage and len(args.outage) != 1:
        parser.error("Specify only one outage per comparison")
    if args.outage and not args.artifact:
        parser.error("--outage requires --artifact")
    try:
        dataset, digest = _read_dataset(args.data, args.expect_data_sha256)
        if args.artifact:
            report = replay_gauges(
                dataset,
                FactoredGNNArtifact.load(args.artifact),
                outage=tuple(args.outage[0]) if args.outage else None,
                announce_outage=args.announce_outage,
                explain=args.explain,
            )
            report["data_sha256"] = digest
            if args.explain is not None:
                print(encode_source(report).decode(), end="")
                return
            if args.verify is not None:
                _verify_receipt(args.verify, report)
                print(
                    f"Verified {report['station_days']} station-days against data SHA-256 {digest}"
                )
                return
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
