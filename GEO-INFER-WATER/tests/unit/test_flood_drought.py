"""Tests for flood and drought analysis module."""

import numpy as np
import pytest
import xarray as xr


from geo_infer_water.core.flood_drought import FloodDroughtAnalyzer


@pytest.fixture
def analyzer():
    return FloodDroughtAnalyzer()


class TestFloodRisk:
    def test_flood_risk_output(self, analyzer):
        precip = xr.DataArray(
            np.random.uniform(0, 50, (30, 5, 5)),
            dims=("time", "y", "x"),
            coords={"time": range(30)},
        )
        elevation = xr.DataArray(
            np.random.uniform(0, 100, (5, 5)),
            dims=("y", "x"),
        )
        result = analyzer.assess_flood_risk(precip, elevation)
        assert "flood_risk" in result
        assert "extreme_precipitation" in result

    def test_flood_risk_range(self, analyzer):
        precip = xr.DataArray(
            np.random.uniform(0, 50, (30, 5, 5)),
            dims=("time", "y", "x"),
            coords={"time": range(30)},
        )
        elevation = xr.DataArray(
            np.random.uniform(0, 100, (5, 5)),
            dims=("y", "x"),
        )
        result = analyzer.assess_flood_risk(precip, elevation)
        assert float(result["flood_risk"].min()) >= 0
        assert float(result["flood_risk"].max()) <= 1

    def test_flood_risk_equal_weight_composite(self, analyzer):
        """Each indicator is averaged with equal weight (GS-160)."""
        # Constant precipitation is never strictly above its own 95th
        # percentile -> extreme-precip frequency 0; high elevation -> 0.
        precip = xr.DataArray(
            np.full(30, 5.0), dims=("time",), coords={"time": range(30)}
        )
        elevation = xr.DataArray(100.0)
        soil = xr.DataArray(1.0)
        result = analyzer.assess_flood_risk(precip, elevation, soil_saturation=soil)
        # sat-only hazard: (0 + 0 + 1) / 3, not the old 0.5
        assert float(result["flood_risk"].mean().values) == pytest.approx(1.0 / 3.0)
        # Without soil, two indicators: (0 + 0) / 2
        result2 = analyzer.assess_flood_risk(precip, elevation)
        assert float(result2["flood_risk"].mean().values) == pytest.approx(0.0)

    def test_drought_risk_equal_weight_composite(self, analyzer):
        """Drought indicators are averaged with equal weight (GS-160)."""
        # Constant precipitation is never strictly below its own 10th
        # percentile, and a constant soil-moisture field is never strictly
        # below its own 20th percentile -> all three indicators are 0.
        precip = xr.DataArray(
            np.full(30, 5.0), dims=("time",), coords={"time": range(30)}
        )
        soil = xr.DataArray(0.0)
        result = analyzer.assess_drought_risk(precip, soil_moisture=soil)
        assert float(result["drought_risk"].mean().values) == pytest.approx(0.0)


class TestDroughtRisk:
    def test_drought_risk_output(self, analyzer):
        precip = xr.DataArray(
            np.random.uniform(0, 10, (30, 5, 5)),
            dims=("time", "y", "x"),
            coords={"time": range(30)},
        )
        result = analyzer.assess_drought_risk(precip)
        assert "drought_risk" in result
        assert "low_precipitation" in result

    def test_water_deficit_none_without_et(self, analyzer):
        precip = xr.DataArray(
            np.random.uniform(0, 10, (30, 5, 5)),
            dims=("time", "y", "x"),
            coords={"time": range(30)},
        )
        result = analyzer.assess_drought_risk(precip)
        # xarray stores the None sentinel as a scalar object variable.
        assert result["water_deficit"].shape == ()
        assert result["water_deficit"].values.item() is None

    def test_with_evapotranspiration(self, analyzer):
        precip = xr.DataArray(
            np.random.uniform(0, 10, (30, 5, 5)),
            dims=("time", "y", "x"),
            coords={"time": range(30)},
        )
        et = xr.DataArray(
            np.random.uniform(5, 15, (30, 5, 5)),
            dims=("time", "y", "x"),
            coords={"time": range(30)},
        )
        result = analyzer.assess_drought_risk(precip, evapotranspiration=et)
        assert "drought_risk" in result


def test_warning_resolution_example_matches_exhaustive_policies():
    from itertools import product
    from pathlib import Path
    import runpy

    example = (
        Path(__file__).resolve().parents[2] / "examples" / "flood_warning_zones.py"
    )
    api = runpy.run_path(str(example))
    counts = api["synthetic_counts"]()
    scores = api["compare_resolutions"](counts)
    # Enumerate admissible policies on original cases at each observation resolution.
    observations = []
    for cell in counts.cell.values:
        zone = counts.zone.sel(cell=cell).item()
        for reading in counts.reading.values:
            dry, flood = counts.sel(cell=cell, reading=reading).values
            observations.append((str(cell), zone, str(reading), int(dry), int(flood)))
    labels = {
        "Cell + reading": [(c, r) for c, _, r, _, _ in observations],
        "Zone + reading": [(z, r) for _, z, r, _, _ in observations],
        "Reading only": [r for _, _, r, _, _ in observations],
        "One fixed action": ["all"] * len(observations),
    }
    for name, expected in zip(scores, (13, 22, 24, 28), strict=True):
        keys = labels[name]
        distinct = list(dict.fromkeys(keys))
        losses = []
        for actions in product((False, True), repeat=len(distinct)):
            policy = dict(zip(distinct, actions, strict=True))
            losses.append(
                sum(
                    row[3] if policy[k] else 4 * row[4]
                    for k, row in zip(keys, observations, strict=True)
                )
            )
        assert min(losses) == expected == scores[name].minimum_loss.sum().item()
        assert scores[name].case_count.sum().item() == 40
    fine, zones = scores["Cell + reading"], scores["Zone + reading"]
    assert fine.action.sel(cell="D", reading="quiet").item() == "tie"
    assert (
        fine.minimum_loss.sel(cell=["C", "D"]).sum().item()
        == zones.minimum_loss.sel(zone="Lower").sum().item()
        == 5
    )


def test_pooling_curve_matches_exact_cost_thresholds_and_interpolation():
    from fractions import Fraction
    from itertools import pairwise
    from pathlib import Path
    import runpy

    example = (
        Path(__file__).resolve().parents[2] / "examples" / "flood_warning_zones.py"
    )
    api = runpy.run_path(str(example))
    counts = api["synthetic_counts"]()
    curve = api["pooling_curve"](counts)
    assert dict(curve)[4] == {"Upper": 9, "Lower": 0}
    assert curve[-1] == (11, {"Upper": 5, "Lower": 6})
    for (start, left), (end, right) in pairwise(curve):
        for r in (start, (start + end) / 2, end):
            # Compare interpolation with a fresh policy fit in the original units.
            fits = api["compare_resolutions"](counts, r)
            fine = fits["Cell + reading"].minimum_loss.groupby("zone").sum("cell")
            actual = (fits["Zone + reading"].minimum_loss - fine).sum("reading")
            for zone in left:
                interpolated = ((end - r) * left[zone] + (r - start) * right[zone]) / (
                    end - start
                )
                assert (
                    Fraction(int(actual.sel(zone=zone).item()), r.denominator)
                    == interpolated
                )
            # Each strict interval follows from comparing the two cells' local d/f.
            assert (actual.sel(zone="Upper").item() > 0) == (r > Fraction(2, 3))
            assert (actual.sel(zone="Lower").item() > 0) == (
                0 < r < Fraction(1, 3) or r > 4
            )


def test_zone_certificate_replays_actual_rows_and_rejects_changed_claims(monkeypatch):
    from copy import deepcopy
    from fractions import Fraction
    import json
    from pathlib import Path
    import runpy

    example = (
        Path(__file__).resolve().parents[2] / "examples" / "flood_warning_zones.py"
    )
    api = runpy.run_path(str(example))
    counts = api["synthetic_counts"]()
    make, check = api["warning_certificate"], api["verify_warning_certificate"]
    ratio = Fraction(4)
    certificate = json.loads(json.dumps(make(counts, ratio)))
    shipped = example.parents[2] / "docs/guides/flood-warning-zones-certificate.json"
    assert json.loads(shipped.read_text(encoding="utf-8")) == certificate
    tie_ratio = Fraction(10, 3)
    tied = make(counts, tie_ratio)
    # Prohibit the fitting routine during the independent replay.
    monkeypatch.delattr(FloodDroughtAnalyzer, "score_flood_warnings")
    assert check(counts, ratio, certificate) == (13, 22)
    tie_row = next(
        p for p in tied["policies"] if (p["zone"], p["reading"]) == ("Upper", "quiet")
    )
    assert tie_row["action"] == "wait"
    tie_row["action"] = "warn"
    assert check(counts, tie_ratio, tied)[1] > 0
    for field, value in (("action", "wait"), ("cell_loss", "0"), ("zone_loss", "0")):
        altered = deepcopy(certificate)
        row = next(
            p
            for p in altered["policies"]
            if (p["zone"], p["reading"]) == ("Upper", "quiet")
        )
        row[field] = value
        with pytest.raises(ValueError):
            check(counts, ratio, altered)
    with pytest.raises(ValueError, match="ratio"):
        check(counts, Fraction(1, 2), certificate)
    altered = deepcopy(certificate)
    altered["cell_to_zone"]["A"] = "Lower"
    with pytest.raises(ValueError, match="map"):
        check(counts, ratio, altered)
    with pytest.raises(ValueError, match="omits"):
        check(counts, ratio, {**certificate, "policies": certificate["policies"][:-1]})
    with pytest.raises(ValueError, match="repeated"):
        check(counts, ratio, {**certificate, "policies": certificate["policies"] * 2})


def test_paid_lookup_matches_all_two_stage_warning_policies(monkeypatch):
    from fractions import Fraction
    from itertools import product
    from pathlib import Path
    import runpy

    examples = Path(__file__).resolve().parents[2] / "examples"
    monkeypatch.syspath_prepend(str(examples))
    api = runpy.run_path(str(examples / "price_cell_location.py"))
    counts = api["synthetic_counts"]()
    ratio = Fraction(4)
    certificate = api["warning_certificate"](counts, ratio)
    # For each group enumerate two direct actions and four possible
    # lookup-then-act rules on its two cells, scoring the original cases.
    branches = []
    for zone in ("Upper", "Lower"):
        for reading in ("quiet", "high"):
            cells = counts.sel(reading=reading).where(counts.zone == zone, drop=True)
            rows = [
                tuple(map(int, row))
                for row in cells.sel(outcome=["dry", "flood"]).values
            ]
            n = sum(d + f for d, f in rows)
            options = [(sum(d for d, _ in rows), 0), (sum(4 * f for _, f in rows), 0)]
            for actions in product(("warn", "wait"), repeat=len(rows)):
                warning = sum(
                    d if action == "warn" else 4 * f
                    for action, (d, f) in zip(actions, rows, strict=True)
                )
                options.append((warning, n))
            branches.append(options)
    plans = [
        (sum(w for w, _ in plan), sum(c for _, c in plan))
        for plan in product(*branches)
    ]
    assert len(plans) == 1296
    for fee in map(Fraction, ("0", "1/4", "4/13", "1/3", "1/2", "1")):
        groups = api["choose_refinements"](counts, certificate, ratio, fee)
        purchased = sum(g.cases for g in groups if g.buy)
        warning = sum(g.warning_loss for g in groups)
        best = min((w + fee * c, c) for w, c in plans)
        assert (warning + fee * purchased, purchased) == best
    groups = api["choose_refinements"](counts, certificate, ratio, Fraction(1, 3))
    assert [(g.zone, g.reading, g.cases) for g in groups if g.buy] == [
        ("Upper", "high", 10)
    ]
    assert sum(g.warning_loss for g in groups) == 17
    empty = counts * 0
    groups = api["choose_refinements"](
        empty, api["warning_certificate"](empty, ratio), ratio, Fraction(0)
    )
    assert all(
        g.threshold is None and not g.buy and g.warning_loss == 0 for g in groups
    )


def test_warning_losses_align_outcome_labels_and_preserve_zero_support():
    counts = xr.DataArray(
        [[0, 0], [2, 3], [1, 4]],
        dims=("reading", "outcome"),
        coords={"reading": ["missing", "high", "quiet"], "outcome": ["flood", "dry"]},
    )
    result = FloodDroughtAnalyzer.score_flood_warnings(
        counts, missed_flood_cost=4, false_alarm_cost=1
    )
    assert result.action.values.tolist() == ["no cases", "warn", "tie"]
    assert result.warn_loss.values.tolist() == [0, 3, 4]
    assert result.no_warning_loss.values.tolist() == [0, 8, 4]
    assert result.minimum_loss.values.tolist() == [0, 3, 4]
    assert result.case_count.values.tolist() == [0, 5, 5]
    reversed_labels = counts.isel(outcome=[1, 0]).transpose("outcome", "reading")
    xr.testing.assert_identical(
        result,
        FloodDroughtAnalyzer.score_flood_warnings(
            reversed_labels, missed_flood_cost=4, false_alarm_cost=1
        ),
    )


def test_warning_loss_keeps_large_counts_and_costs_exact():
    counts = xr.DataArray(
        np.array([2**63, 2], dtype="uint64"), coords={"outcome": ["dry", "flood"]}
    )
    result = FloodDroughtAnalyzer.score_flood_warnings(
        counts, missed_flood_cost=2**65, false_alarm_cost=3
    )
    assert result.warn_loss.item() == 3 * 2**63
    assert result.no_warning_loss.item() == 2**66
    assert result.case_count.item() == 2**63 + 2
    assert result.action.item() == "warn"


@pytest.mark.parametrize("values", [[-1, 2], [0.5, 1.0], [True, False]])
def test_warning_counts_require_nonnegative_integers(values):
    counts = xr.DataArray(values, coords={"outcome": ["dry", "flood"]})
    with pytest.raises(ValueError, match="counts must be nonnegative integers"):
        FloodDroughtAnalyzer.score_flood_warnings(
            counts, missed_flood_cost=1, false_alarm_cost=1
        )


@pytest.mark.parametrize("labels", [["flood", "flood"], ["dry", "wet"], ["dry"]])
def test_warning_counts_require_both_distinct_outcomes(labels):
    counts = xr.DataArray([1] * len(labels), coords={"outcome": labels})
    with pytest.raises(ValueError, match="outcome labels"):
        FloodDroughtAnalyzer.score_flood_warnings(
            counts, missed_flood_cost=1, false_alarm_cost=1
        )


@pytest.mark.parametrize("cost", [-1, True, 2.5])
def test_warning_cost_requires_nonnegative_integer(cost):
    counts = xr.DataArray([1, 1], coords={"outcome": ["dry", "flood"]})
    with pytest.raises(ValueError, match="warning costs must be nonnegative integers"):
        FloodDroughtAnalyzer.score_flood_warnings(
            counts, missed_flood_cost=cost, false_alarm_cost=1
        )
