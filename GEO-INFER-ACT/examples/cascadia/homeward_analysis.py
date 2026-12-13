"""Summaries for simulated paired seeds. A final observation is an endpoint, not another interval."""

from __future__ import annotations

from collections import Counter, deque
import csv
from io import StringIO
from math import sqrt
from statistics import fmean

ACTIONS = ("hold", "downstream", "upstream", "turn")


def transition_depths(transitions, sources):
    """Shortest paths using any positive B[next][current][action]."""
    depth = [None] * len(transitions)
    queue = deque(sources)
    for i in sources:
        depth[i] = 0
    while queue:
        state = queue.popleft()
        for i, row in enumerate(transitions):
            if depth[i] is None and any(value > 0 for value in row[state]):
                depth[i] = depth[state] + 1
                queue.append(i)
    return depth


def interval(arrivals, n):
    """95 percent Wilson score limits, descriptive of the simulated seed sample."""
    p = arrivals / n
    z = 1.959963984540054
    scale = 1 + z * z / n
    center = (p + z * z / (2 * n)) / scale
    margin = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / scale
    return [max(0.0, center - margin), min(1.0, center + margin)]


def outcome(run):
    events, steps = run["events"], run["steps"]
    visit = events["reached_home_step"]
    distance = events["process_to_home"]
    final = steps["count"] - 1
    step_hours = steps["step_hours"]
    if visit is not None and (distance is None or visit < distance or visit > final):
        raise ValueError("observed arrival contradicts the process graph or clock")
    outcome = (
        "arrived"
        if visit is not None
        else "unreachable"
        if distance is None
        else "censored"
    )
    actions = Counter(steps["action"])
    return dict(
        case=run["name"],
        agent=run["agent"],
        process=run["process"],
        seed=run["seed"],
        observations=final + 1,
        horizon_hours=final * step_hours,
        status=outcome,
        first_home_step=visit,
        arrival_hours=None if visit is None else visit * step_hours,
        minimum_hops=distance,
        restricted_hours=(final if visit is None else visit) * step_hours,
        final_home_probability=steps["mass_home"][-1],
        brier=fmean(steps["brier"]),
        posterior_entropy_nats=fmean(steps["posterior_entropy"]),
        zero_mass_steps=steps["mass_true"].count(0),
        **{a: actions[i] for i, a in enumerate(ACTIONS)},
    )


def analyze(runs, design):
    """Compare only the same seeds at one horizon, using the first case as baseline."""
    rows = {}
    for run in runs:
        row = outcome(run)
        key = (row["case"], row["seed"])
        if key in rows:
            raise ValueError("duplicate case and seed")
        rows[key] = row
    seeds = design["run"]["seeds"]
    count = design["run"]["steps"]
    cases = design["cases"]
    first = cases[0]["name"]
    expected = {(c["name"], seed) for c in cases for seed in seeds}
    if (
        set(rows) != expected
        or len({r["horizon_hours"] for r in rows.values()}) != 1
        or any(r["observations"] != count for r in rows.values())
    ):
        raise ValueError("study must cover the complete paired grid and one horizon")
    groups = []
    for c in cases:
        sample = [rows[c["name"], s] for s in seeds]
        arrivals = [r["arrival_hours"] for r in sample if r["status"] == "arrived"]
        hits = len(arrivals)
        for r in sample:
            baseline = rows[first, r["seed"]]
            r["arrival_difference"] = int(r["status"] == "arrived") - int(
                baseline["status"] == "arrived"
            )
            for metric in ("restricted_hours", "brier", "posterior_entropy_nats"):
                r[metric + "_difference"] = r[metric] - baseline[metric]
        n = len(seeds)
        metrics = (
            "restricted_hours",
            "brier",
            "posterior_entropy_nats",
            "final_home_probability",
            "arrival_difference",
            "restricted_hours_difference",
            "brier_difference",
            "posterior_entropy_nats_difference",
        )
        histogram = Counter(r["first_home_step"] for r in sample)
        cumulative = []
        for t in range(count):
            cumulative.append(histogram[t] + (cumulative[-1] if cumulative else 0))
        groups.append(
            dict(
                **c,
                seeds=n,
                arrivals=hits,
                rate=hits / n,
                interval=[0.0, 0.0]
                if all(r["status"] == "unreachable" for r in sample)
                else interval(hits, n),
                cumulative=cumulative,
                mean_hours_among_arrivals=fmean(arrivals) if arrivals else None,
                unreachable=sum(r["status"] == "unreachable" for r in sample),
                censored=sum(r["status"] == "censored" for r in sample),
                **{
                    key: sum(r[key] for r in sample)
                    for key in (*ACTIONS, "zero_mass_steps")
                },
                **{key: fmean(r[key] for r in sample) for key in metrics},
            )
        )
    return dict(
        schema_version="geo-infer-act/homeward-analysis/1",
        baseline=first,
        trajectories=len(rows),
        observations=count * len(rows),
        horizon_hours=next(iter(rows.values()))["horizon_hours"],
        cases=groups,
        outcomes=[rows[c["name"], s] for c in cases for s in seeds],
    )


def csv_text(report):
    stream = StringIO(newline="")
    writer = csv.DictWriter(
        stream, fieldnames=list(report["outcomes"][0]), lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(report["outcomes"])
    return stream.getvalue()
