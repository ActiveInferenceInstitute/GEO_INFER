"""Measured USGS daily replay, GNN model identity and information boundaries."""

from __future__ import annotations

from copy import deepcopy
import gzip
import hashlib
from itertools import permutations
import json
import os
from pathlib import Path

import numpy as np
import pytest

from geo_infer_act.core.gnn_factored_contract import (
    FactoredGNNArtifact,
    infer_factored_step,
)
from geo_infer_act.runners.gauge_replay import (
    MAX_DATA_BYTES,
    MAX_RECEIPT_BYTES,
    _verify_receipt,
    PATTERNS,
    SPLIT,
    START,
    encode_source,
    fit_gauges,
    main,
    replay_gauges,
)

DATA = Path(__file__).resolve().parents[2] / "examples" / "gauges"
CUT = (SPLIT - START).days


@pytest.fixture(scope="module")
def data():
    """Read the normalized table without fetching new observations."""
    return json.loads((DATA / "discharge.json").read_bytes())


@pytest.fixture(scope="module")
def artifact():
    """Consume the retained export from the independent producer."""
    return FactoredGNNArtifact.load(DATA / "gauges.geo-infer.json")


@pytest.fixture(scope="module")
def replay(data, artifact):
    """Run all policies once on the complete holdout."""
    result = replay_gauges(data, artifact)
    receipt_path = os.environ.get("GEO_GAUGE_RECEIPT")
    if receipt_path is not None:
        receipt = json.loads(Path(receipt_path).read_bytes())
        assert (
            receipt.pop("data_sha256")
            == hashlib.sha256((DATA / "discharge.json").read_bytes()).hexdigest()
        )
        assert receipt == result
    return result


def test_original_usgs_bytes_and_calibration(data, replay):
    digests = {
        "11532500": "e79ddd4d5ef7568d13012c0268654d95395c11b397240248068be47250daf59c",
        "11482500": "96218ec6f9a55acea85eff222bc845e93ed806701209a35cd32a04c311ecf346",
        "14400000": "5c10cb7f463da739fc1881a8d69c25b4f3830c514f6eded0da8054d90063d2c9",
    }
    for site, digest in digests.items():
        with gzip.open(DATA / f"{site}.json.gz", "rb") as stream:
            assert hashlib.sha256(stream.read()).hexdigest() == digest
    source, _ = fit_gauges(data["stations"], data["days"][:CUT])
    assert encode_source(source) == (DATA / "gauges.gnn.json").read_bytes()
    assert replay["training"] == {
        "complete_days": 710,
        "adjacent_pairs": 701,
        "excluded_days": 20,
        "nearest_rank": 533,
    }
    assert [s["threshold_cfs"] for s in replay["stations"]] == [3530, 753, 2220]
    assert [s["h3"] for s in replay["stations"]] == [
        "88281caaabfffff",
        "8828035927fffff",
        "88281c2715fffff",
    ]
    assert replay["high_days"] == [128, 139, 127]
    assert replay["station_days"] == 1098


def test_cli_pins_the_complete_observation_table(data, replay, tmp_path, capsys):
    """The held-out year can change without changing the fitted model."""
    source = DATA / "discharge.json"
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    pin = ["--expect-data-sha256", expected]
    artifact = ["--artifact", str(DATA / "gauges.geo-infer.json")]
    report = tmp_path / "receipt.json"
    main([str(source), str(report), *pin, *artifact])
    assert json.loads(report.read_bytes()) == dict(replay, data_sha256=expected)

    changed = deepcopy(data)
    changed["days"][CUT]["cfs"][0] = 1_000_000
    modified = tmp_path / "changed.json"
    modified.write_bytes(encode_source(changed))
    fitted = tmp_path / "model.json"
    main([str(modified), str(fitted)])
    assert fitted.read_bytes() == (DATA / "gauges.gnn.json").read_bytes()

    for options in ([], artifact):
        output = tmp_path / "rejected.json"
        with pytest.raises(SystemExit) as error:
            main([str(modified), str(output), *pin, *options])
        assert error.value.code == 1
        assert "dataset SHA-256 mismatch" in capsys.readouterr().err
        assert not output.exists()

    with pytest.raises(SystemExit) as error:
        main([str(source), str(report), *pin])
    assert error.value.code == 1
    assert json.loads(report.read_bytes()) == dict(replay, data_sha256=expected)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b'{"days":[],"days":[]}', "Duplicate JSON key"),
        (b'{"days":[{"cfs":[],"cfs":[]}]}', "Duplicate JSON key"),
        (b'{"days":NaN}', "Nonfinite"),
        (b'{"days":1e500}', "Nonfinite"),
        (b'{"days":{}}', "daily series"),
        (b"[]", "daily series"),
        (b" " * (MAX_DATA_BYTES + 1), "exceeds one MiB"),
    ],
    ids=["duplicate", "nested", "nan", "overflow", "days", "root", "oversize"],
)
def test_cli_rejects_malformed_table(raw, message, tmp_path, capsys):
    path = tmp_path / "input.json"
    path.write_bytes(raw)
    output = tmp_path / "model.json"
    with pytest.raises(SystemExit) as error:
        main([str(path), str(output)])
    assert error.value.code == 1
    assert message in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize("digest", ["", "A" * 64, "0" * 63, "g" * 64])
def test_cli_rejects_malformed_pin(digest, tmp_path, capsys):
    output = tmp_path / "model.json"
    with pytest.raises(SystemExit) as error:
        main(
            [str(DATA / "discharge.json"), str(output), "--expect-data-sha256", digest]
        )
    assert error.value.code == 1
    assert "lowercase hexadecimal" in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize(
    ("key", "value"),
    [("cfs", [10**400, 1, 2]), ("cfs", {1: 1, 2: 2, 3: 3}), ("estimated", None)],
)
def test_rejects_invalid_training_columns(data, key, value):
    training = deepcopy(data["days"][:CUT])
    training[0][key] = value
    with pytest.raises(ValueError, match="Expected three"):
        fit_gauges(data["stations"], training)


def test_no_flagged_value_in_fit_or_transition_across_gap(data):
    training = deepcopy(data["days"][:CUT])
    for day in training:
        if any(day["estimated"]):
            day["cfs"] = [1e8, 1e8, 1e8]
    model, _ = fit_gauges(data["stations"], training)
    assert encode_source(model) == (DATA / "gauges.gnn.json").read_bytes()
    with pytest.raises(ValueError, match="reporting date"):
        fit_gauges(data["stations"], data["days"])


def test_replay_matches_exact_joint_filter_and_observation_entropy(replay, artifact):
    # Independent scalar joint inference retains the query-state coordinate.
    query = infer_factored_step(
        artifact, [0], posterior=artifact.to_dict()["initial_joint"]
    )
    for day in replay["days"]:
        site = day["queried"]
        assert query["selected_action"] == [site]
        prior = np.array(query["next_prior"]).reshape(8, 3)
        assert prior[:, site].sum() == pytest.approx(1)
        p = prior.sum(axis=1) @ PATTERNS
        np.testing.assert_allclose(p, day["forecast"], atol=1e-12, rtol=0)
        entropy = -p * np.log(p) - (1 - p) * np.log1p(-p)
        np.testing.assert_allclose(
            day["information_gain_nats"], entropy, atol=1e-12, rtol=0
        )
        query = infer_factored_step(
            artifact, [day["actual"][site]], prior=query["next_prior"]
        )


def test_baseline_and_rotation_forecasts_follow_only_the_queried_likelihood(
    replay, artifact
):
    model = artifact.to_dict()
    transitions = np.asarray(model["transitions"][0]["probabilities"])
    likelihood = np.asarray(model["modalities"][0]["likelihood"])
    patterns = np.asarray(
        [[int(bit) for bit in state] for state in model["state_factors"][0]["states"]]
    )
    days = replay["days"]
    sites = {"smith": 0, "redwood": 1, "chetco": 2}
    headline = tuple(sites)
    baseline_orders = {name: (site,) for name, site in sites.items()}
    baseline_orders.update({"rotate": tuple(sites.values()), "blind": ()})
    rotation_orders = {
        "-".join(order): tuple(sites[name] for name in order)
        for order in permutations(sites)
        if order != headline
    }
    for group, orders in (
        ("baselines", baseline_orders),
        ("rotations", rotation_orders),
    ):
        assert all(day[group].keys() == orders.keys() for day in days)
        for name, order in orders.items():
            belief = np.asarray(model["initial_joint"]).reshape(8, 3).sum(axis=1)
            for index, day in enumerate(days):
                query = order[index % len(order)] if order else None
                record = day[group][name]
                assert set(record) == {"forecast", "queried"}
                assert record["queried"] == query
                predicted = transitions[:, :, 0 if query is None else query] @ belief
                np.testing.assert_allclose(
                    record["forecast"], predicted @ patterns, atol=1e-12, rtol=0
                )
                # Only the selected gauge can affect the next prior.
                belief = predicted
                if query is not None:
                    weighted = predicted * likelihood[day["actual"][query], :, query]
                    belief = weighted / weighted.sum()


def test_hidden_values_affect_only_scoring_and_queried_values_only_later_forecasts(
    data, replay, artifact
):
    changed = deepcopy(data)
    first = replay["days"][0]
    site = first["queried"]
    hidden = (site + 1) % 3
    changed["days"][CUT]["cfs"][hidden] = 0 if first["actual"][hidden] else 100000
    other = replay_gauges(changed, artifact)
    assert other["scores"]["active"]["brier"] != replay["scores"]["active"]["brier"]
    for old, new in zip(replay["days"], other["days"], strict=True):
        assert old["forecast"] == new["forecast"]
        assert old["queried"] == new["queried"]
    for group in ("baselines", "rotations"):
        for policy, first_record in first[group].items():
            assert other["days"][0][group][policy] == first_record
            if first_record["queried"] == hidden:
                assert (
                    other["days"][1][group][policy]["forecast"]
                    != (replay["days"][1][group][policy]["forecast"])
                )
            else:
                assert [day[group][policy] for day in other["days"]] == [
                    day[group][policy] for day in replay["days"]
                ]
    changed["days"][CUT]["cfs"][site] = 0 if first["actual"][site] else 100000
    other = replay_gauges(changed, artifact)
    assert other["days"][0]["forecast"] == first["forecast"]
    assert other["days"][0]["queried"] == site
    assert other["days"][1]["forecast"] != replay["days"][1]["forecast"]
    assert other["artifact_sha256"] == replay["artifact_sha256"]


def test_monthly_scores_partition_the_continuous_holdout(replay):
    """Check the calendar, weighting and daily alignment across the leap day."""
    monthly = replay["monthly"]
    assert [m["days"] for m in monthly.values()] == [
        31,
        30,
        31,
        31,
        29,
        31,
        30,
        31,
        30,
        31,
        31,
        30,
    ]
    days = replay["days"]
    actual = np.asarray([day["actual"] for day in days])
    for strategy, score in replay["scores"].items():
        trace = [
            day if strategy == "active" else day["baselines"][strategy] for day in days
        ]
        errors = (np.asarray([row["forecast"] for row in trace]) - actual) ** 2
        assert score["brier"] == pytest.approx(errors.mean())
        np.testing.assert_allclose(
            score["by_station"], errors.mean(axis=0), atol=1e-12, rtol=0
        )
        assert score["queries"] == [
            sum(row["queried"] == site for row in trace) for site in range(3)
        ]
        for month, result in monthly.items():
            selected = [day["date"].startswith(month) for day in days]
            assert sum(selected) == result["days"]
            assert result["brier"][strategy] == pytest.approx(errors[selected].mean())
    for order, score in replay["rotation_brier"].items():
        trace = [
            day["baselines"]["rotate"]
            if order == "smith-redwood-chetco"
            else day["rotations"][order]
            for day in days
        ]
        errors = (np.asarray([row["forecast"] for row in trace]) - actual) ** 2
        assert score == pytest.approx(errors.mean())
    assert [
        month
        for month, m in monthly.items()
        if m["brier"]["active"] < m["brier"]["rotate"]
    ] == ["2023-12", "2024-01", "2024-05"]


def test_paired_sensitivity_matches_scoring_omissions_in_daily_traces(replay):
    days = replay["days"]
    dates = [day["date"] for day in days]
    actual = np.asarray([day["actual"] for day in days])
    active_loss = (np.asarray([day["forecast"] for day in days]) - actual) ** 2
    sites = ("smith", "redwood", "chetco")
    alternatives = {
        **{name: "baselines" for name in (*sites, "rotate", "blind")},
        **{
            "-".join(order): "rotations"
            for order in permutations(sites)
            if order != sites
        },
    }
    paired = replay["paired_sensitivity"]
    assert len(alternatives) == 10
    assert paired.keys() == alternatives.keys()

    for name, group in alternatives.items():
        forecast = np.asarray([day[group][name]["forecast"] for day in days])
        comparator_loss = (forecast - actual) ** 2
        comparison = paired[name]
        assert comparison["brier_delta"] == pytest.approx(
            active_loss.mean() - comparator_loss.mean(), abs=1e-12, rel=0
        ), name
        assert comparison["omit_station"].keys() == set(sites)
        for index, site in enumerate(sites):
            kept_sites = [other for other in range(len(sites)) if other != index]
            expected = (
                active_loss[:, kept_sites].mean()
                - comparator_loss[:, kept_sites].mean()
            )
            assert comparison["omit_station"][site] == pytest.approx(
                expected, abs=1e-12, rel=0
            ), (name, site)

        assert comparison["omit_days"].keys() == {"7", "30", "90"}

        for length in (7, 30, 90):
            deltas = []
            for start in range(len(days) - length + 1):
                # Keep the original forecasts. Exclude these dates only when scoring.
                kept = np.ones(len(days), dtype=bool)
                kept[start : start + length] = False
                deltas.append(active_loss[kept].mean() - comparator_loss[kept].mean())

            row = comparison["omit_days"][str(length)]
            assert row["windows"] == len(days) - length + 1, (name, length)
            wins = sum(delta < -1e-12 for delta in deltas)
            assert row["active_lower"] == wins, (name, length)
            assert row["ties"] == sum(abs(delta) <= 1e-12 for delta in deltas)
            assert row["comparator_lower"] == sum(delta > 1e-12 for delta in deltas)
            for key, index in (("min", np.argmin(deltas)), ("max", np.argmax(deltas))):
                extreme = row[key]
                assert extreme["start"] == dates[index], (name, length, key)
                assert extreme["end"] == dates[index + length - 1], (name, length, key)
                assert extreme["delta"] == pytest.approx(
                    deltas[index], abs=1e-12, rel=0
                ), (name, length, key)

    primary = paired["rotate"]
    assert [primary["omit_days"][str(n)]["active_lower"] for n in (7, 30, 90)] == [
        0,
        12,
        31,
    ]
    assert primary["brier_delta"] > 0
    assert all(delta > 0 for delta in primary["omit_station"].values())
    assert (
        paired["chetco"]["brier_delta"]
        < 0
        < paired["chetco"]["omit_station"]["redwood"]
    )


def test_equal_query_budgets_and_rotation_sensitivity(replay):
    scores = replay["scores"]
    assert scores["active"]["queries"] == [208, 83, 75]
    assert scores["rotate"]["queries"] == [122] * 3
    for name, score in scores.items():
        assert sum(score["queries"]) == (0 if name == "blind" else 366)
    assert scores["active"]["brier"] == pytest.approx(0.048811200362123504)
    assert scores["rotate"]["brier"] == pytest.approx(0.044911350949299024)
    assert replay["rotation_brier"]["smith-redwood-chetco"] == scores["rotate"]["brier"]
    assert len(replay["rotation_brier"]) == 6
    assert (
        sum(x < scores["active"]["brier"] for x in replay["rotation_brier"].values())
        == 3
    )


@pytest.mark.parametrize("key", ["date", "estimated", "unit_of_measure", "cfs"])
def test_reject_shifted_calendar_invalid_discharge_or_unusable_truth(
    data, artifact, key
):
    changed = deepcopy(data)
    if key == "unit_of_measure":
        changed["stations"][0][key] = "m3/s"
    else:
        changed["days"][CUT][key] = {
            "date": "2023-10-02",
            "estimated": [True, False, False],
            "cfs": [0, True, 9],
        }[key]
    with pytest.raises(ValueError):
        replay_gauges(changed, artifact)


def test_reject_relabelled_model_even_with_copied_source_digest(data, artifact):
    model = artifact.to_dict()
    model["modalities"][0]["likelihood"].reverse()
    with pytest.raises(ValueError, match="fitted tables"):
        replay_gauges(data, FactoredGNNArtifact.from_dict(model))


@pytest.mark.parametrize("sensitivity", [False, True])
def test_plot_replay_is_create_only(tmp_path, replay, sensitivity):
    """The study chart renders the whole held-out year without a tile service."""
    import subprocess
    import sys

    report = tmp_path / "report.json"
    report.write_bytes(encode_source(replay))
    figure = tmp_path / "figure.png"
    command = [
        sys.executable,
        str(DATA.parent / "plot_gauge_replay.py"),
        str(report),
        str(figure),
    ]
    if sensitivity:
        command.append("--sensitivity")
    subprocess.run(command, check=True, timeout=90)
    original = figure.read_bytes()
    assert original.startswith(b"\x89PNG\r\n\x1a\n")
    again = subprocess.run(command, capture_output=True, check=False, timeout=90)
    assert again.returncode == 1
    assert figure.read_bytes() == original


@pytest.mark.parametrize("sensitivity", [False, True])
@pytest.mark.parametrize(
    ("change", "diagnostic"),
    [
        ("rotate", b"forecasts disagree with the rotate Brier score"),
        ("blind", b"forecasts disagree with the blind Brier score"),
        ("duplicate", b"Duplicate JSON key in replay"),
        ("swapped_stations", b"Smith, Redwood, Chetco order"),
        ("boolean_forecast", b"Invalid chetco forecast"),
        ("boolean_actual", b"binary high-flow flag"),
    ],
)
def test_plot_rejects_inconsistent_replay(
    tmp_path, replay, sensitivity, change, diagnostic
):
    import subprocess
    import sys

    changed = deepcopy(replay)
    if change in {"rotate", "blind"}:
        changed["scores"][change]["brier"] += 0.01
    elif change == "swapped_stations":
        changed["stations"].reverse()
    elif change == "boolean_forecast":
        changed["days"][0]["baselines"]["chetco"]["forecast"][0] = True
    elif change == "boolean_actual":
        changed["days"][0]["actual"][0] = False
    report = tmp_path / "report.json"
    payload = encode_source(changed)
    if change == "duplicate":
        payload = payload.replace(b'"brier":', b'"brier": 0.75, "brier":', 1)
    report.write_bytes(payload)
    figure = tmp_path / "figure.png"
    command = [
        sys.executable,
        str(DATA.parent / "plot_gauge_replay.py"),
        str(report),
        str(figure),
    ]
    if sensitivity:
        command.append("--sensitivity")
    result = subprocess.run(command, capture_output=True, check=False, timeout=90)
    assert result.returncode == 1
    assert diagnostic in result.stderr
    assert b"Traceback" not in result.stderr
    assert not figure.exists()


@pytest.fixture(scope="module")
def april_outage(tmp_path_factory, replay):
    """Generate the documented CLI comparison once with the retained GNN export."""
    tmp_path = tmp_path_factory.mktemp("gauge-outage")
    source = DATA / "discharge.json"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    path = tmp_path / "outage.json"
    window = ("USGS-14400000", "2024-04-01", "2024-04-30")
    main(
        [
            str(source),
            str(path),
            "--artifact",
            str(DATA / "gauges.geo-infer.json"),
            "--expect-data-sha256",
            digest,
            "--outage",
            *window,
        ]
    )
    result = json.loads(path.read_bytes())
    assert result["schema"] == "geo-infer-gauge-outage/v1"
    assert result["outage"] == dict(zip(("site", "start", "end"), window, strict=True))
    assert result["data_sha256"] == digest
    for key in (
        "artifact_sha256",
        "source_sha256",
        "stations",
        "training",
        "station_days",
    ):
        assert result[key] == replay[key]

    return result, window, path


def test_outage_filters_and_paired_scores(april_outage, replay, artifact):
    """A failed attempt advances the calendar without revealing the hidden bit."""
    result, window, _ = april_outage
    model = artifact.to_dict()
    kernel = np.asarray(model["transitions"][0]["probabilities"])[:, :, 0]
    for strategy, missed in (("active", 28), ("rotate", 10)):
        q = np.array(model["initial_joint"]).reshape(8, 3).sum(axis=1)
        losses = []
        attempts = [0, 0, 0]
        received = [0, 0, 0]
        for i, (row, day) in enumerate(
            zip(result["days"], replay["days"], strict=True)
        ):
            assert (row["date"], row["actual"]) == (day["date"], day["actual"])
            reference = day if strategy == "active" else day["baselines"]["rotate"]
            assert row[strategy]["full_service"] == {
                "queried": reference["queried"],
                "forecast": reference["forecast"],
                "received": True,
            }
            predicted = kernel @ q
            predicted /= predicted.sum()
            p = predicted @ PATTERNS
            step = row[strategy]["outage"]
            np.testing.assert_allclose(step["forecast"], p, atol=1e-12, rtol=0)
            entropy = -p * np.log(p) - (1 - p) * np.log1p(-p)
            site = int(entropy.argmax()) if strategy == "active" else i % 3
            assert step["queried"] == site
            attempts[site] += 1
            losses.append((p - row["actual"]) ** 2)
            if site == 2 and window[1] <= row["date"] <= window[2]:
                assert step["received"] is False
                q = predicted
            else:
                assert step["received"] is True
                received[site] += 1
                q = predicted * (PATTERNS[:, site] == row["actual"][site])
                q /= q.sum()
        paired = result["scores"][strategy]
        score = paired["outage"]
        original = replay["scores"][strategy]
        assert paired["full_service"]["brier"] == original["brier"]
        assert paired["full_service"]["received"] == original["queries"]
        assert score["attempts"] == attempts
        assert score["received"] == received
        assert score["missed"] == 366 - sum(received) == missed
        assert score["brier"] == pytest.approx(np.mean(losses))
        np.testing.assert_allclose(score["by_station"], np.mean(losses, axis=0))
        assert paired["brier_delta"] == pytest.approx(
            np.mean(losses) - original["brier"]
        )


def test_outage_targets_only_affect_scoring(april_outage, data, artifact):
    result, window, _ = april_outage
    # Change all hidden Chetco targets, including both inclusive endpoints.
    changed = deepcopy(data)
    for row in changed["days"][CUT:]:
        if window[1] <= row["date"] <= window[2]:
            row["cfs"][2] = (
                0 if row["cfs"][2] >= result["stations"][2]["threshold_cfs"] else 100000
            )
    other = replay_gauges(changed, artifact, outage=window)
    for policy in ("active", "rotate"):
        assert (
            other["scores"][policy]["outage"]["brier"]
            != result["scores"][policy]["outage"]["brier"]
        )
        for old, new in zip(result["days"], other["days"], strict=True):
            assert old[policy]["outage"] == new[policy]["outage"]


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_outage_report_cannot_be_plotted_as_benchmark(april_outage, tmp_path, version):
    import subprocess
    import sys

    _, _, path = april_outage
    if version == "v2":
        # Reject the report type before trying to read ordinary benchmark fields.
        path = tmp_path / "comparison.json"
        path.write_text(
            json.dumps({"schema": "geo-infer-gauge-outage/v2"}), encoding="utf-8"
        )
    figure = tmp_path / "outage.png"
    plot = subprocess.run(
        [
            sys.executable,
            str(DATA.parent / "plot_gauge_replay.py"),
            str(path),
            str(figure),
        ],
        capture_output=True,
        check=False,
        timeout=90,
    )
    assert plot.returncode == 1 and b"without --outage" in plot.stderr
    assert not figure.exists()


def test_outage_requires_one_valid_holdout_interval(tmp_path, capsys):
    """No output should survive invalid site, date, or model choices."""
    output = tmp_path / "invalid.json"
    command = [str(DATA / "discharge.json"), str(output)]
    model = ["--artifact", str(DATA / "gauges.geo-infer.json")]
    start, end = "2023-10-01", "2024-09-30"
    site = "USGS-11532500"
    window = ["--outage", site, start, end]
    for args, expected in (
        (window, "requires --artifact"),
        (model + ["--announce-outage"], "requires --outage"),
        (model + window + window, "one outage"),
        (model + ["--outage", "Smith", start, end], "Outage site"),
        (model + ["--outage", site, end, start], "ordered"),
        (model + ["--outage", site, "2023-09-30", end], "ordered"),
        (model + ["--outage", site, start, "2024-10-01"], "ordered"),
        (model + ["--outage", site, "20240229", end], "ordered"),
    ):
        with pytest.raises(SystemExit) as error:
            main(command + args)
        assert error.value.code != 0 and expected in capsys.readouterr().err
        assert not output.exists()


def test_announced_outage_cli(tmp_path, april_outage):
    """The opt-in condition preserves both original comparison arms."""
    reference, window, _ = april_outage
    path = tmp_path / "announced.json"
    main(
        [
            str(DATA / "discharge.json"),
            str(path),
            "--artifact",
            str(DATA / "gauges.geo-infer.json"),
            "--expect-data-sha256",
            reference["data_sha256"],
            "--outage",
            *window,
            "--announce-outage",
        ]
    )
    result = json.loads(path.read_bytes())
    assert result["schema"] == "geo-infer-gauge-outage/v2"
    assert "notice_delta" not in reference["scores"]["active"]
    for strategy in ("active", "rotate"):
        pair = result["scores"][strategy]
        notified = pair.pop("announced")
        assert notified["missed"] == 0
        assert sum(notified["attempts"]) == 366
        assert notified["attempts"] == notified["received"]
        assert pair.pop("notice_delta") == pytest.approx(
            notified["brier"] - pair["outage"]["brier"]
        )
        for row in result["days"]:
            row[strategy].pop("announced")
    result["schema"] = reference["schema"]
    assert result == reference


@pytest.mark.parametrize(
    "site, start, end",
    [
        (0, "2023-10-01", "2023-10-01"),
        (1, "2024-02-29", "2024-03-05"),
        (2, "2024-04-01", "2024-04-30"),
        (2, "2024-09-30", "2024-09-30"),
    ],
)
def test_announced_outage_limits_only_todays_actions(data, artifact, site, start, end):
    """Rebuild forecasts, constrained choices and losses without the policy evaluator."""
    station = data["stations"][site]["id"]
    result = replay_gauges(
        data, artifact, outage=(station, start, end), announce_outage=True
    )
    model = artifact.to_dict()
    kernel = np.asarray(model["transitions"][0]["probabilities"])[:, :, 0]
    for strategy in ("active", "rotate"):
        q = np.asarray(model["initial_joint"]).reshape(8, 3).sum(axis=1)
        losses = []
        attempts = [0, 0, 0]
        for t, row in enumerate(result["days"]):
            step = row[strategy]["announced"]
            predicted = kernel @ q
            predicted /= predicted.sum()
            p = predicted @ PATTERNS
            np.testing.assert_allclose(step["forecast"], p, rtol=0, atol=1e-12)
            blocked = start <= row["date"] <= end
            if strategy == "active":
                entropy = -p * np.log(p) - (1 - p) * np.log1p(-p)
                if blocked:
                    entropy[site] = -np.inf
                query = int(entropy.argmax())
            else:
                query = (t + 1) % 3 if blocked and t % 3 == site else t % 3
            assert step["received"] is True and step["queried"] == query
            assert not (blocked and query == site)
            attempts[query] += 1
            losses.append((p - row["actual"]) ** 2)
            q = predicted * (PATTERNS[:, query] == row["actual"][query])
            q /= q.sum()
        score = result["scores"][strategy]["announced"]
        assert score["attempts"] == score["received"] == attempts
        assert score["brier"] == pytest.approx(np.mean(losses))
        np.testing.assert_allclose(score["by_station"], np.mean(losses, axis=0))


def test_announcement_cannot_reveal_a_hidden_reading(data, artifact):
    window = ("USGS-14400000", "2024-04-01", "2024-04-30")
    original = replay_gauges(data, artifact, outage=window, announce_outage=True)
    changed = deepcopy(data)
    for row in changed["days"][CUT:]:
        if window[1] <= row["date"] <= window[2]:
            row["cfs"][2] = (
                0
                if row["cfs"][2] >= original["stations"][2]["threshold_cfs"]
                else 100000
            )
    rerun = replay_gauges(changed, artifact, outage=window, announce_outage=True)
    for strategy in ("active", "rotate"):
        for left, right in zip(original["days"], rerun["days"], strict=True):
            assert left[strategy]["announced"] == right[strategy]["announced"]
        assert (
            original["scores"][strategy]["announced"]["brier"]
            != rerun["scores"][strategy]["announced"]["brier"]
        )
    with pytest.raises(ValueError, match="requires an outage"):
        replay_gauges(data, artifact, announce_outage=True)


@pytest.mark.parametrize("kind", ["benchmark", "outage", "announced"])
def test_verify_report_is_read_only(kind, tmp_path, capsys):
    data_file = DATA / "discharge.json"
    pin = hashlib.sha256(data_file.read_bytes()).hexdigest()
    flags = [
        "--artifact",
        str(DATA / "gauges.geo-infer.json"),
        "--expect-data-sha256",
        pin,
    ]
    if kind != "benchmark":
        flags += ["--outage", "USGS-14400000", "2024-04-01", "2024-04-30"]
    if kind == "announced":
        flags.append("--announce-outage")
    report = tmp_path / "saved.json"
    main([str(data_file), str(report), *flags])
    # Whitespace and property order are immaterial. Make any rewrite visible.
    raw = json.dumps(
        json.loads(report.read_bytes()), sort_keys=True, separators=(",", ":")
    ).encode()
    report.write_bytes(raw)
    stamp = report.stat().st_mtime_ns
    args = [str(data_file), "--verify", str(report), *flags]
    main(args)
    assert (
        f"Verified 1098 station-days against data SHA-256 {pin}"
        in capsys.readouterr().out
    )
    assert report.stat().st_mtime_ns == stamp
    assert report.read_bytes() == raw and list(tmp_path.iterdir()) == [report]
    if kind == "outage":
        with pytest.raises(SystemExit) as err:
            main([*args, "--announce-outage"])
        assert err.value.code == 1 and "$.schema" in capsys.readouterr().err
        assert report.read_bytes() == raw


def test_verify_receipt_rejects_trace_or_provenance_drift(
    tmp_path, april_outage, capsys
):
    original, window, _ = april_outage
    report = tmp_path / "drift.json"
    args = [
        str(DATA / "discharge.json"),
        "--verify",
        str(report),
        "--artifact",
        str(DATA / "gauges.geo-infer.json"),
        "--outage",
        *window,
    ]
    changed = deepcopy(original)
    step = changed["days"][0]["active"]["outage"]
    assert step["queried"] == 0 and step["received"] is True
    step["queried"] = False
    # Python dictionary equality alone would accept this changed decision.
    assert changed == original
    raw = encode_source(changed)
    report.write_bytes(raw)
    with pytest.raises(SystemExit) as error:
        main(args)
    output = capsys.readouterr()
    assert error.value.code == 1 and not output.out
    assert "$.days[0].active.outage.queried" in output.err
    assert report.read_bytes() == raw

    for field in ("artifact_sha256", "source_sha256", "data_sha256"):
        report.write_bytes(encode_source({**original, field: "0" * 64}))
        with pytest.raises(ValueError, match=field):
            _verify_receipt(report, original)
    for trace in ("forecast", "received"):
        changed = deepcopy(original)
        changed["days"][1]["rotate"]["outage"][trace] = None
        report.write_bytes(encode_source(changed))
        with pytest.raises(ValueError, match=trace):
            _verify_receipt(report, original)


def test_verify_receipt_rejects_invalid_json_and_shapes(tmp_path):
    report = tmp_path / "invalid.json"
    for raw, detail in (
        (b'{"rows":[],"rows":[0]}', "Duplicate JSON key"),
        (b'{"rows":[NaN]}', "Nonfinite"),
        (b'{"rows":[1e500]}', "Nonfinite"),
        (b'{"rows":[0,0]}', "length mismatch"),
        (b'{"rows":[0.0]}', "type mismatch"),
        (b'{"rows":[0],"extra":true}', "unexpected fields"),
        (b"{}", "missing field"),
        (b'{"rows":[0]}' + b" " * MAX_RECEIPT_BYTES, "exceeds four MiB"),
    ):
        report.write_bytes(raw)
        with pytest.raises(ValueError, match=detail):
            _verify_receipt(report, {"rows": [0]})


def test_verify_requires_one_destination_and_an_artifact(tmp_path, capsys):
    report = tmp_path / "absent.json"
    data_file = str(DATA / "discharge.json")
    verify = ["--verify", str(report)]
    artifact = ["--artifact", str(DATA / "gauges.geo-infer.json")]
    for args in ([], verify, [str(tmp_path / "out.json"), *verify, *artifact]):
        with pytest.raises(SystemExit) as error:
            main([data_file, *args])
        assert error.value.code == 2
    with pytest.raises(SystemExit) as error:
        main([data_file, *verify, *artifact])
    assert error.value.code == 1 and "absent.json" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_observed_flow_groups_recover_full_year_scores(replay):
    """Study diagnostic using the saved pre-query forecasts and unchanged targets."""
    actual = np.array([row["actual"] for row in replay["days"]])
    active = np.array([row["forecast"] for row in replay["days"]])
    rotation = np.array(
        [row["baselines"]["rotate"]["forecast"] for row in replay["days"]]
    )
    a = (active - actual) ** 2
    r = (rotation - actual) ** 2
    expected = [(704, 0.02902, 0.02755, 0.00094), (394, 0.08417, 0.07593, 0.00296)]
    contributions = []
    for high, (count, first, second, contribution) in enumerate(expected):
        mask = actual == high
        assert int(mask.sum()) == count
        assert round(float(a[mask].mean()), 5) == first
        assert round(float(r[mask].mean()), 5) == second
        gap = float((a - r)[mask].sum() / actual.size)
        assert round(gap, 5) == contribution
        contributions.append(gap)
        redwood = mask[:, 1]
        assert a[redwood, 1].mean() < r[redwood, 1].mean()
    scores = replay["scores"]
    assert sum(contributions) == pytest.approx(
        scores["active"]["brier"] - scores["rotate"]["brier"], abs=1e-12
    )


def test_explain_first_query_cli(replay, capsys):
    """An archived value explains the filter but only its bit enters the update."""
    path = DATA / "discharge.json"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    main(
        [
            str(path),
            "--artifact",
            str(DATA / "gauges.geo-infer.json"),
            "--expect-data-sha256",
            digest,
            "--explain",
            "2023-10-01",
        ]
    )
    result = json.loads(capsys.readouterr().out)
    assert result["schema"] == "geo-infer-gauge-query/v1"
    assert result["data_sha256"] == digest
    for key in ("artifact_sha256", "source_sha256"):
        assert result[key] == replay[key]
    assert result["observation"] == {
        "site": "USGS-11532500",
        "h3": "88281caaabfffff",
        "discharge_cfs": 333,
        "threshold_cfs": 3530,
        "bit": 0,
    }
    assert result["posterior"][4:] == [0.0] * 4
    assert result["posterior"][0] == pytest.approx(0.91838336)
    following = result["next_forecast"]
    assert following["date"] == "2023-10-02"
    assert following["received"] == pytest.approx([0.05214850, 0.06324173, 0.05665085])
    assert following["missed"] == pytest.approx([0.25848215, 0.25362806, 0.25818631])


@pytest.mark.parametrize("stamp", ["2023-10-01", "2024-02-29", "2024-09-30"])
def test_explain_matches_continuous_replay_and_single_miss(
    data, artifact, replay, stamp
):
    result = replay_gauges(data, artifact, explain=stamp)
    i = next(i for i, day in enumerate(replay["days"]) if day["date"] == stamp)
    day = replay["days"][i]
    for key in ("date", "forecast", "information_gain_nats"):
        assert result[key] == day[key]
    site = day["queried"]
    assert result["sites"] == [s["id"] for s in replay["stations"]]
    assert result["observation"]["site"] == result["sites"][site]
    assert result["patterns"] == [f"{n:03b}" for n in range(8)]
    prior = np.array(result["predicted"])
    assert prior.sum() == pytest.approx(1)
    np.testing.assert_allclose(prior @ PATTERNS, day["forecast"])
    bit = day["actual"][site]
    assert result["observation"]["bit"] == bit
    masked = prior * (PATTERNS[:, site] == bit)
    np.testing.assert_allclose(result["posterior"], masked / masked.sum())
    following = result["next_forecast"]
    if i == len(replay["days"]) - 1:
        assert following is None
        return
    outage = replay_gauges(data, artifact, outage=(result["sites"][site], stamp, stamp))
    assert following["date"] == replay["days"][i + 1]["date"]
    assert following["received"] == replay["days"][i + 1]["forecast"]
    assert following["missed"] == outage["days"][i + 1]["active"]["outage"]["forecast"]


def test_explain_conditions_only_on_the_selected_bit(data, artifact):
    changed = deepcopy(data)
    changed["days"][CUT]["cfs"][1:] = [1e6, 1e6]
    changed["days"][CUT + 1]["cfs"] = [1e6] * 3
    stamp = "2023-10-01"
    original = replay_gauges(data, artifact, explain=stamp)
    assert replay_gauges(changed, artifact, explain=stamp) == original
    changed["days"][CUT]["cfs"][0] = 3530
    high = replay_gauges(changed, artifact, explain=stamp)
    assert high["observation"]["bit"] == 1
    assert high["predicted"] == original["predicted"]
    assert high["posterior"][:4] == [0.0] * 4
    assert high["next_forecast"]["missed"] == original["next_forecast"]["missed"]
    assert high["next_forecast"]["received"] != original["next_forecast"]["received"]


def test_explain_rejects_invalid_dates_and_conflicts(tmp_path, capsys):
    path = str(DATA / "discharge.json")
    artifact = ["--artifact", str(DATA / "gauges.geo-infer.json")]
    report = str(tmp_path / "absent.json")
    stamp = "2023-10-01"
    for args in (
        [],
        [*artifact, report],
        [*artifact, "--verify", report],
        [*artifact, "--outage", "USGS-11532500", stamp, stamp],
        [*artifact, "--announce-outage"],
    ):
        with pytest.raises(SystemExit) as error:
            main([path, *args, "--explain", stamp])
        assert error.value.code == 2
    for invalid in ("2023-09-30", "2024-10-01", "20240229", "2024-02-30"):
        with pytest.raises(SystemExit) as error:
            main([path, *artifact, "--explain", invalid])
        assert error.value.code == 1
        assert "YYYY-MM-DD reporting date" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
