"""Unit tests for extreme events module."""

from datetime import date

import numpy as np
import pytest
import xarray as xr
from scipy import stats

from geo_infer_climate.core.extreme_events import (
    ExtremeEventAnalyzer,
    ExtremeEventType,
    ExtremeEvent,
    Severity,
)


@pytest.fixture
def analyzer():
    return ExtremeEventAnalyzer()


class TestHeatwaveDetection:
    def test_detect_heatwave_in_hot_spell(self, analyzer):
        values = np.array([20.0] * 30 + [38.0] * 7 + [20.0] * 30)
        temp = xr.DataArray(values, dims=["time"])
        result = analyzer.detect_heatwaves(temp)
        assert result["events_detected"] >= 1

    def test_no_heatwave_in_mild_data(self, analyzer):
        values = np.full(60, 22.0)
        temp = xr.DataArray(values, dims=["time"])
        result = analyzer.detect_heatwaves(temp)
        assert result["events_detected"] == 0

    def test_heatwave_result_fields(self, analyzer):
        np.random.seed(42)
        values = (
            20
            + 10 * np.sin(np.linspace(0, 4 * np.pi, 365))
            + np.random.normal(0, 3, 365)
        )
        temp = xr.DataArray(values, dims=["time"])
        result = analyzer.detect_heatwaves(temp)
        assert "events_detected" in result
        assert "threshold_temp" in result
        assert "events" in result


class TestColdSpellDetection:
    def test_detect_cold_spell(self, analyzer):
        # Use gradual data so -10 is well below the 10th percentile
        np.random.seed(42)
        normal_temps = np.random.normal(15, 3, 60).tolist()
        cold_spell = [-10.0] * 5
        values = np.array(normal_temps[:30] + cold_spell + normal_temps[30:])
        temp = xr.DataArray(values, dims=["time"])
        result = analyzer.detect_cold_spells(temp)
        assert result["events_detected"] >= 1

    def test_cold_spell_min_duration(self, analyzer):
        np.random.seed(42)
        normal_temps = np.random.normal(15, 3, 60).tolist()
        cold_spell = [-10.0] * 5
        values = np.array(normal_temps[:30] + cold_spell + normal_temps[30:])
        temp = xr.DataArray(values, dims=["time"])
        result = analyzer.detect_cold_spells(temp, min_duration=3)
        if result["events"]:
            for event in result["events"]:
                assert event["duration_days"] >= 3


class TestDroughtDetection:
    def test_detect_drought_in_dry_spell(self, analyzer):
        # A 40-step near-zero dry spell embedded in variable rainfall must
        # be detected as one long consecutive drought run.
        np.random.seed(42)
        wet = np.random.exponential(10, 60).tolist()
        dry = [0.0] * 40
        values = np.array(wet[:30] + dry + wet[30:])
        precip = xr.DataArray(values, dims=["time"])
        result = analyzer.detect_droughts(precip, min_duration=30)
        assert result["events_detected"] == 1
        event = result["events"][0]
        assert event["duration_days"] >= 30
        assert event["min_precip"] <= event["mean_precip"]
        assert result["total_dry_days"] >= 40

    def test_drought_min_duration_filters_short_runs(self, analyzer):
        # Only a 5-step dry spell: with min_duration=30 nothing qualifies.
        np.random.seed(42)
        wet = np.random.exponential(10, 80).tolist()
        values = np.array(wet[:40] + [0.0] * 5 + wet[40:])
        precip = xr.DataArray(values, dims=["time"])
        result = analyzer.detect_droughts(precip, min_duration=30)
        assert result["events_detected"] == 0

    def test_droughts_per_grid_cell(self, analyzer):
        # (time, lat, lon) input: only one cell has a long dry run.
        np.random.seed(42)
        n = 90
        wet = np.random.exponential(10, n)
        data = np.stack([wet, wet + 5.0], axis=1)[:, None, :]  # (time, lat, lon)
        data[:, 0, 1] = 0.0  # second cell permanently dry
        precip = xr.DataArray(data, dims=["time", "lat", "lon"])
        result = analyzer.detect_droughts(precip, min_duration=60)
        assert result["events_detected"] >= 1
        assert any(e["duration_days"] >= 60 for e in result["events"])


class TestFloodDetection:
    def test_floods_on_different_scales_never_merge_across_cells(self, analyzer):
        # Adjacent peaks in different cells have independent thresholds and runs.
        data = np.array([[1, 2, 9, 11, 3, 4], [100, 200, 300, 400, 900, 1100], [8] * 6])
        flow = xr.DataArray(data[:, None, :], dims=("lat", "lon", "time"))
        result = analyzer.detect_floods(flow, threshold_percentile=70, min_duration=2)
        assert result["events_detected"] == 2
        np.testing.assert_allclose(result["threshold_flow"], [[6.5], [650], [8]])
        first, last = result["events"]
        assert first["cell"] == [0, 0]
        assert (first["start_index"], first["end_index"]) == (2, 3)
        assert first["mean_flow"] == 10
        assert first["exceedance_factor"] == pytest.approx(11 / 6.5)
        assert last["cell"] == [1, 0]
        assert (last["start_index"], last["end_index"]) == (4, 5)
        assert last["peak_flow"] == result["max_peak"] == 1100
        assert last["mean_flow"] == 1000

    def test_sparse_flow_and_calendar_gaps(self, analyzer):
        dates = np.array(
            ["2024-01-01", "2024-01-02", "2024-01-04", "2024-01-05"],
            dtype="datetime64[D]",
        )
        flow = xr.DataArray([0, 4, 5, 0], dims="time", coords={"time": dates})
        result = analyzer.detect_floods(flow, threshold_percentile=20)
        assert result["threshold_flow"] == 0
        assert [e["duration_days"] for e in result["events"]] == [1, 1]
        assert all(e["exceedance_factor"] is None for e in result["events"])
        assert all("cell" not in e for e in result["events"])

    def test_detect_flood_peak(self, analyzer):
        # Need enough variation so 200 is clearly above 95th percentile
        np.random.seed(42)
        base_flow = np.random.uniform(30, 80, 90).tolist()
        flood_flow = [200.0] * 5
        values = np.array(base_flow[:45] + flood_flow + base_flow[45:])
        flow = xr.DataArray(values, dims=["time"])
        result = analyzer.detect_floods(flow)
        assert result["events_detected"] >= 1

    def test_flood_peak_value(self, analyzer):
        np.random.seed(42)
        base_flow = np.random.uniform(30, 80, 90).tolist()
        flood_flow = [200.0] * 5
        values = np.array(base_flow[:45] + flood_flow + base_flow[45:])
        flow = xr.DataArray(values, dims=["time"])
        result = analyzer.detect_floods(flow)
        if result["events"]:
            assert result["max_peak"] == pytest.approx(200.0)


class TestReturnPeriod:
    @pytest.mark.parametrize("shape", [-0.2, 0.0, 0.2])
    def test_gev_matches_fitted_scipy_survival_function(self, analyzer, shape):
        # Mid-quantiles give a deterministic sample for all three tail families.
        quantiles = (np.arange(500) + 0.5) / 500
        sample = stats.genextreme.ppf(quantiles, shape, loc=10, scale=2)
        value = float(stats.genextreme.ppf(0.99, shape, loc=10, scale=2))
        fitted = stats.genextreme.fit(sample)
        expected = stats.genextreme.sf(value, *fitted)
        data = xr.DataArray(np.r_[sample, np.nan, np.inf], dims="time")
        result = analyzer.calculate_return_period(data, value)
        assert result["method"] == "gev"
        assert result["exceedance_probability"] == pytest.approx(expected, rel=1e-9)
        assert result["return_period_years"] == pytest.approx(1 / expected)
        assert result["return_period_years"] == pytest.approx(100, rel=0.1)
        assert result["historical_stats"]["max"] == pytest.approx(sample.max())

    def test_bounded_gev_endpoint_has_no_finite_return_period(self, analyzer):
        maxima = stats.genextreme.ppf(np.linspace(0.01, 0.99, 100), 0.4)
        result = analyzer.calculate_return_period(xr.DataArray(maxima), value=100)
        assert result["exceedance_probability"] == 0
        assert result["return_period_years"] is None
        assert result["severity"] == "catastrophic"

    def test_gev_rejects_unidentifiable_or_unknown_fits(self, analyzer):
        with pytest.raises(ValueError, match="distinct"):
            analyzer.calculate_return_period(xr.DataArray([1, np.nan, 1]), 2)
        with pytest.raises(ValueError, match="unsupported"):
            analyzer.calculate_return_period(xr.DataArray([1, 2, 3]), 2, method="typo")

    def test_empirical_return_period(self, analyzer):
        np.random.seed(42)
        data = xr.DataArray(np.random.normal(100, 20, 1000), dims=["time"])
        result = analyzer.calculate_return_period(data, value=150, method="empirical")
        assert "return_period_years" in result
        assert result["return_period_years"] > 0

    def test_gumbel_return_period(self, analyzer):
        np.random.seed(42)
        data = xr.DataArray(np.random.normal(100, 20, 1000), dims=["time"])
        result = analyzer.calculate_return_period(data, value=150, method="gumbel")
        assert "return_period_years" in result
        assert result["return_period_years"] is not None

    def test_severity_extreme_value(self, analyzer):
        np.random.seed(42)
        data = xr.DataArray(np.random.normal(100, 20, 1000), dims=["time"])
        result = analyzer.calculate_return_period(data, value=200, method="gev")
        assert result["severity"] in ["severe", "extreme", "catastrophic"]


class TestCompoundEvents:
    def test_paired_cell_days_and_run_indices(self, analyzer):
        # All four cells have the same ten-day event, at different local levels.
        offsets = np.array([[0.0, 50.0], [100.0, 200.0]])
        values = np.full((100, 2, 2), 20.0) + offsets
        values[50:60] += 10
        rain = np.full_like(values, 10.0) + offsets
        rain[50:60] -= 10
        temp = xr.DataArray(
            values, dims=("time", "lat", "lon"), coords={"lat": [4, 5], "lon": [9, 10]}
        )
        precip = temp.copy(data=rain).transpose("lon", "time", "lat")
        result = analyzer.detect_compound_events(temp, precip)
        assert result["days_analyzed"] == 400
        assert result["compound_days"] == 40
        assert result["compound_frequency"] == 10
        assert result["events_detected"] == 4
        np.testing.assert_allclose(result["correlation"], -1)
        np.testing.assert_allclose(result["temp_threshold"], offsets + 21)
        np.testing.assert_allclose(result["precip_threshold"], offsets + 9)
        for i, event in enumerate(result["events"]):
            assert event["cell"] == [i // 2, i % 2]
            assert (event["start_index"], event["end_index"]) == (50, 59)
            assert event["duration_days"] == 10
            assert event["max_temp"] == offsets.flat[i] + 30
            assert event["mean_precip"] == offsets.flat[i]

    def test_mismatched_coordinates_are_not_silently_paired(self, analyzer):
        tx = xr.DataArray(
            np.ones((3, 2)), dims=("time", "site"), coords={"site": ["a", "b"]}
        )
        with pytest.raises(ValueError, match="site"):
            analyzer.detect_compound_events(tx, tx.sel(site=["b", "a"]))
        with pytest.raises(ValueError, match="time"):
            analyzer.detect_compound_events(tx, tx.isel(time=slice(1, None)))
        with pytest.raises(ValueError, match="dimensions"):
            analyzer.detect_compound_events(tx, tx.rename({"site": "other"}))
        geolocated = tx.assign_coords(latitude=("site", [50.0, 52.0]))
        with pytest.raises(ValueError, match="latitude"):
            analyzer.detect_compound_events(
                geolocated, geolocated.assign_coords(latitude=("site", [40.0, 42.0]))
            )

    @pytest.mark.parametrize("calendar", ["standard", "noleap", "360_day"])
    def test_numeric_cf_time_gap_splits_compound_events(
        self, analyzer: ExtremeEventAnalyzer, calendar: str
    ) -> None:
        attrs = {"units": "days since 2001-01-01", "calendar": calendar}
        coords = {"time": ("time", [29, 30, 32], attrs)}
        tx = xr.DataArray([20.0, 30.0, 30.0], dims="time", coords=coords)
        rain = xr.DataArray([10.0, 0.0, 0.0], dims="time", coords=coords)
        result = analyzer.detect_compound_events(tx, rain)
        assert result["compound_days"] == 2
        assert result["events_detected"] == 2

    def test_numeric_time_coordinates_require_matching_calendars(
        self, analyzer: ExtremeEventAnalyzer
    ) -> None:
        attrs = {"units": "days since 2001-01-01", "calendar": "360_day"}
        tx = xr.DataArray(
            [20.0, 30.0], dims="time", coords={"time": ("time", [30, 31], attrs)}
        )
        rain = xr.DataArray(
            [10.0, 0.0], dims="time", coords={"time": ("time", [30, 31], attrs)}
        )
        assert analyzer.detect_compound_events(tx, rain)["compound_days"] == 1
        for metadata in (dict(attrs, calendar="noleap"), {"units": attrs["units"]}):
            other = rain.assign_coords(time=("time", [30, 31], metadata))
            with pytest.raises(ValueError, match="time calendars"):
                analyzer.detect_compound_events(tx, other)
            with pytest.raises(ValueError, match="time calendars"):
                analyzer.calculate_climate_indices(tx, tmin=other)

    @pytest.mark.parametrize("coordinate", ["x", "easting"])
    def test_paired_fields_require_matching_coordinate_units(
        self, analyzer: ExtremeEventAnalyzer, coordinate: str
    ) -> None:
        tx = xr.DataArray(
            [[20.0], [30.0]],
            dims=("time", "x"),
            coords={coordinate: ("x", [1.0], {"units": "m"})},
            attrs={"units": "degC"},
        )
        rain = xr.DataArray(
            [[10.0, 0.0]],
            dims=("x", "time"),
            coords={coordinate: ("x", [1.0], {"units": "m", "long_name": "East"})},
            attrs={"units": "mm"},
        )
        assert analyzer.detect_compound_events(tx, rain)["compound_days"] == 1
        for attrs in ({"units": "km"}, {}):
            other = rain.assign_coords({coordinate: ("x", [1.0], attrs)})
            with pytest.raises(ValueError, match=f"{coordinate} units"):
                analyzer.detect_compound_events(tx, other)
            with pytest.raises(ValueError, match=f"{coordinate} units"):
                analyzer.calculate_climate_indices(tx, tmin=other)
            with pytest.raises(ValueError, match=f"{coordinate} units"):
                analyzer.calculate_climate_indices(
                    tx, reference_temperature=other.isel(time=[0])
                )

    def test_station_identity_on_an_unindexed_axis(self, analyzer):
        tx = xr.DataArray(
            [[10, 40], [30, 20], [10, 40]],
            dims=("time", "site"),
            coords={"station_id": ("site", ["west", "east"])},
        )
        rain = (40 - tx).transpose("site", "time")
        assert analyzer.detect_compound_events(tx, rain)["days_analyzed"] == 6
        reversed_sites = rain.isel(site=[1, 0])
        unlabeled = xr.DataArray(rain.values, dims=rain.dims)
        for mismatch in (unlabeled, reversed_sites):
            with pytest.raises(ValueError, match="station_id"):
                analyzer.detect_compound_events(tx, mismatch)
            with pytest.raises(ValueError, match="station_id"):
                analyzer.detect_compound_events(mismatch, tx)
            with pytest.raises(ValueError, match="station_id"):
                analyzer.calculate_climate_indices(tx, tmin=mismatch)
            with pytest.raises(ValueError, match="station_id"):
                analyzer.calculate_climate_indices(
                    tx, reference_temperature=mismatch.isel(time=slice(0, 2))
                )

    def test_auxiliary_grid_and_projection_are_compared(self, analyzer):
        tx = xr.DataArray(
            np.ones((3, 2, 2)),
            dims=("time", "row", "col"),
            coords={
                "easting": (("row", "col"), [[1, 2], [3, 4]]),
                "spatial_ref": xr.DataArray(0, attrs={"crs_wkt": "EPSG:32610"}),
            },
        )
        rain = tx.transpose("col", "time", "row")
        assert analyzer.detect_compound_events(tx, rain)["days_analyzed"] == 12
        with pytest.raises(ValueError, match="easting"):
            analyzer.detect_compound_events(tx, rain.isel(row=[1, 0]))
        with pytest.raises(ValueError, match="spatial_ref"):
            analyzer.detect_compound_events(
                tx,
                rain.assign_coords(
                    spatial_ref=xr.DataArray(0, attrs={"crs_wkt": "EPSG:32611"})
                ),
            )

    def test_missing_cell_days_do_not_become_observations(self, analyzer):
        missing = xr.DataArray([np.nan, np.nan], dims="time")
        result = analyzer.detect_compound_events(missing, missing)
        assert result["days_analyzed"] == result["events_detected"] == 0
        assert result["temp_threshold"] is result["precip_threshold"] is None
        assert result["correlation"] is result["compound_frequency"] is None
        assert analyzer.detect_floods(missing)["threshold_flow"] is None

    def test_constant_and_unpaired_values(self, analyzer):
        temp = xr.DataArray([[20, 1], [20, 2], [20, 3], [20, 4]], dims=("time", "cell"))
        rain = xr.DataArray(
            [[1, 8], [2, 5], [3, np.nan], [4, 0]], dims=("time", "cell")
        )
        result = analyzer.detect_compound_events(temp, rain)
        assert result["days_analyzed"] == 7
        assert result["correlation"][0] is None
        assert result["events_detected"] == result["compound_days"] == 1
        assert result["events"][0]["cell"] == [1]
        assert result["events"][0]["end_index"] == 3

    def test_detect_compound_hot_dry(self, analyzer):
        temp = xr.DataArray([20, 35, 36, 35, 20, 20], dims=["time"])
        precip = xr.DataArray([10, 0, 0.5, 0.2, 10, 5], dims=["time"])
        result = analyzer.detect_compound_events(temp, precip)
        assert "compound_type" in result
        assert "compound_days" in result
        assert "correlation" in result

    def test_compound_frequency(self, analyzer):
        # Need continuous variation so hot days are above 90th pctl
        np.random.seed(42)
        temps = np.concatenate(
            [np.random.normal(38, 1, 20), np.random.normal(15, 2, 80)]
        )
        precips = np.concatenate(
            [np.random.uniform(0, 0.5, 20), np.random.uniform(5, 20, 80)]
        )
        temp = xr.DataArray(temps, dims=["time"])
        precip = xr.DataArray(precips, dims=["time"])
        result = analyzer.detect_compound_events(temp, precip)
        assert result["compound_frequency"] > 0


class TestClimateIndices:
    @pytest.mark.parametrize("calendar", ["noleap", "360_day"])
    @pytest.mark.parametrize("indexed", [True, False])
    def test_native_calendar_days_across_february_and_a_gap(
        self, analyzer, calendar, indexed
    ):
        dates = xr.date_range(
            "2000-02-27", periods=7, freq="D", calendar=calendar, use_cftime=True
        )
        tx = xr.DataArray([30.0] * 7, dims="time", coords={"time": dates})
        split = tx.isel(time=[0, 1, 2, 4, 5, 6])
        if not indexed:
            tx = tx.drop_indexes("time")
            split = split.drop_indexes("time")
        ref = xr.DataArray([20.0], dims="time")
        complete = analyzer.calculate_climate_indices(tx, reference_temperature=ref)
        assert complete["indices"]["WSDI"] == 7

        assert ("time" in split.indexes) == indexed
        result = analyzer.calculate_climate_indices(
            split, split * 0, reference_temperature=ref
        )
        assert result["indices"]["WSDI"] == 0
        assert result["indices"]["CDD"] == 3
        peaks = split.copy(data=np.array([0, 4, 4, 4, 4, 0]))
        floods = analyzer.detect_floods(peaks)
        compound = analyzer.detect_compound_events(peaks, 4 - peaks)
        for events in (floods["events"], compound["events"]):
            assert [event["duration_days"] for event in events] == [2, 2]

        for positions in ([0, 0], [1, 0]):
            with pytest.raises(ValueError, match="distinct and increasing"):
                analyzer.detect_floods(tx.isel(time=positions))
            with pytest.raises(ValueError, match="distinct and increasing"):
                analyzer.calculate_climate_indices(
                    tx, reference_temperature=tx.isel(time=positions)
                )

    def test_reference_dates_cannot_reweight_daily_percentiles(self, analyzer):
        dates = np.arange("2001-01-01", "2001-01-07", dtype="datetime64[D]")
        tx = xr.DataArray([18.5] * 6, dims="time", coords={"time": dates})
        base_dates = np.arange("2000-01-01", "2000-01-04", dtype="datetime64[D]")
        reference = xr.DataArray(
            [10.0, 20.0], dims="time", coords={"time": base_dates[:2]}
        )
        # The 90th percentile is 19. Counting January 1 twice would give
        # 18 and turn all six days into a warm spell.
        gapped = reference.assign_coords(time=base_dates[::2])
        for valid in (reference, gapped):
            result = analyzer.calculate_climate_indices(tx, reference_temperature=valid)
            assert result["indices"]["TX90p"] == 0.0
            assert result["indices"]["WSDI"] == 0
        duplicate = reference.isel(time=[0, 0, 1])
        with pytest.raises(ValueError, match="distinct and increasing"):
            analyzer.calculate_climate_indices(tx, reference_temperature=duplicate)
        # Different timestamps on the same calendar day still count twice.
        hours = np.array([0, 12, 24], dtype="timedelta64[h]")
        same_day = duplicate.assign_coords(time=base_dates[0] + hours)
        with pytest.raises(ValueError, match="distinct and increasing"):
            analyzer.calculate_climate_indices(tx, reference_temperature=same_day)
        missing = reference.assign_coords(
            time=np.array(["2000-01-01", "NaT"], dtype="datetime64[D]")
        )
        with pytest.raises(ValueError, match="missing dates"):
            analyzer.calculate_climate_indices(tx, reference_temperature=missing)

    @pytest.mark.parametrize("indexed", [True, False])
    def test_python_date_reference_and_spell_gaps(self, analyzer, indexed):
        days = np.array([date(2000, 1, d) for d in range(1, 8)], dtype=object)
        tx = xr.DataArray([18.5] * 7, dims="time", coords={"time": days})
        if not indexed:
            tx = tx.drop_indexes("time")
        assert tx.time.dtype.kind == "O"
        reference = tx.isel(time=[0, 1]).copy(data=np.array([10.0, 20.0]))
        # Repeating January 1 would lower the threshold from 19 to 18.
        for positions in ([0, 0, 1], [1, 0]):
            with pytest.raises(ValueError, match="distinct and increasing"):
                analyzer.calculate_climate_indices(
                    tx, reference_temperature=reference.isel(time=positions)
                )
        missing = reference.assign_coords(time=np.array([days[0], None], dtype=object))
        with pytest.raises(ValueError, match="missing dates"):
            analyzer.calculate_climate_indices(tx, reference_temperature=missing)
        gapped = tx.isel(time=[0, 1, 2, 4, 5, 6])
        valid = tx.isel(time=[0, 2]).copy(data=reference.values)
        indices = analyzer.calculate_climate_indices(
            gapped, reference_temperature=valid
        )["indices"]
        assert indices["TX90p"] == 0
        assert indices["WSDI"] == 0
        # Six hot rows split by the missing January 4 do not make a spell.
        indices = analyzer.calculate_climate_indices(
            gapped + 2, reference_temperature=valid
        )["indices"]
        assert indices["TX90p"] == 100
        assert indices["WSDI"] == 0

    def test_daily_maxima_percentages_spells_and_paired_range(self, analyzer):
        # Constant reference makes the strict boundaries exactly 20°C.
        # A six-day spell qualifies, a separate five-day run does not.
        tx = xr.DataArray([25.0] * 6 + [20, 19] + [30] * 5 + [np.nan, 31], dims="time")
        tn = tx - 7
        tn[0] = -1
        tn[1] = np.nan
        reference = xr.DataArray(np.full(30, 20.0), dims="time")
        result = analyzer.calculate_climate_indices(
            tx, tmin=tn, reference_temperature=reference
        )
        indices = result["indices"]
        assert indices["TX90p"] == pytest.approx(100 * 12 / 14)
        assert indices["TX10p"] == pytest.approx(100 / 14)
        assert indices["WSDI"] == 6
        assert indices["DTR"] == pytest.approx((26 + 12 * 7) / 13)
        assert indices["TNn"] == -1
        assert indices["FD0"] == 1
        assert indices["SU25"] == 6
        assert set(indices) == set(result["description"])

    def test_no_minimum_temperature_or_isolated_warm_spell(self, analyzer):
        tx = xr.DataArray([20] * 9 + [40], dims="time")
        indices = analyzer.calculate_climate_indices(tx)["indices"]
        assert indices["TX90p"] == pytest.approx(10)
        assert indices["WSDI"] == 0
        assert "DTR" not in indices
        assert indices["TNn"] is indices["FD0"] is None

    def test_spells_across_cells_and_missing_calendar_dates(self, analyzer):
        dates = np.arange("2020-01-01", "2020-01-09", dtype="datetime64[D]")
        dates = np.delete(dates, 3)
        tx = xr.DataArray(
            [[30.0] * 7, [10.0] * 7],
            dims=("site", "time"),
            coords={"site": ["a", "b"], "time": dates},
        )
        reference = tx.isel(time=slice(0, 2)) * 0 + 20
        result = analyzer.calculate_climate_indices(tx, reference_temperature=reference)
        assert result["indices"]["TX90p"] == [100.0, 0.0]
        assert result["indices"]["WSDI"] == [0, 0]

    def test_wet_day_indices_exclude_trace_amounts(self, analyzer):
        rain = xr.DataArray([0.5, 1.0, 10.0, np.nan, 20.0], dims="time")
        tx = xr.DataArray([20] * 5, dims="time")
        indices = analyzer.calculate_climate_indices(tx, rain)["indices"]
        assert indices["PRCPTOT"] == 31
        assert indices["SDII"] == pytest.approx(31 / 3)
        assert indices["CWD"] == 2
        assert indices["CDD"] == 1

    def test_temperature_indices(self, analyzer):
        temp = xr.DataArray(np.random.uniform(-5, 35, 365), dims=["time"])
        result = analyzer.calculate_climate_indices(temp)
        assert "TXx" in result["indices"]
        assert "TNn" in result["indices"]
        assert "SU25" in result["indices"]
        assert "FD0" in result["indices"]

    def test_precipitation_indices(self, analyzer):
        temp = xr.DataArray(np.random.uniform(10, 30, 365), dims=["time"])
        precip = xr.DataArray(np.random.exponential(5, 365), dims=["time"])
        result = analyzer.calculate_climate_indices(temp, precip)
        assert "PRCPTOT" in result["indices"]
        assert "RX1day" in result["indices"]
        assert "CDD" in result["indices"]
        assert "CWD" in result["indices"]


class TestEventRegistry:
    def test_register_and_retrieve(self, analyzer):
        event = ExtremeEvent(
            event_id="HW_2024_001",
            event_type=ExtremeEventType.HEATWAVE,
            start_date="2024-07-15",
            end_date="2024-07-20",
            duration_days=5,
            peak_value=42.5,
            severity=Severity.SEVERE,
        )
        result = analyzer.register_event(event)
        assert result == "HW_2024_001"

    def test_event_statistics(self, analyzer):
        events = [
            ExtremeEvent(
                "HW1",
                ExtremeEventType.HEATWAVE,
                "2024-06",
                "2024-06",
                5,
                40,
                Severity.MODERATE,
            ),
            ExtremeEvent(
                "HW2",
                ExtremeEventType.HEATWAVE,
                "2024-07",
                "2024-07",
                7,
                42,
                Severity.SEVERE,
            ),
            ExtremeEvent(
                "DR1",
                ExtremeEventType.DROUGHT,
                "2024-08",
                "2024-09",
                30,
                0.5,
                Severity.SEVERE,
            ),
        ]
        for event in events:
            analyzer.register_event(event)
        stats = analyzer.get_event_statistics()
        assert stats["total_events"] == 3
        assert "heatwave" in stats["by_type"]


class TestEnums:
    def test_event_types_exist(self):
        assert ExtremeEventType.HEATWAVE is not None
        assert ExtremeEventType.DROUGHT is not None
        assert ExtremeEventType.FLOOD is not None
        assert ExtremeEventType.COMPOUND is not None

    def test_severity_levels_exist(self):
        assert Severity.MINOR is not None
        assert Severity.MODERATE is not None
        assert Severity.SEVERE is not None
        assert Severity.EXTREME is not None
        assert Severity.CATASTROPHIC is not None
