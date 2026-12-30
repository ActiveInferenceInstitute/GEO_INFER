"""Tests for climate projections module."""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from geo_infer_climate.core.projections import ClimateProjections


@pytest.fixture
def projector():
    return ClimateProjections()


def _historical_linear(
    slope_per_year: float, start_year: int = 2000, n_years: int = 11
) -> xr.DataArray:
    """Linear series starting at 10 deg C with an exact per-year slope."""
    years = np.arange(start_year, start_year + n_years)
    values = 10.0 + slope_per_year * (years - start_year)
    return xr.DataArray(
        values,
        dims=["time"],
        coords={
            "time": pd.date_range(f"{start_year}-01-01", periods=n_years, freq="YS")
        },
    )


class TestProjectFutureClimate:
    @pytest.mark.parametrize(
        "dims", [("time", "lat", "lon"), ("lat", "time", "lon"), ("lat", "lon", "time")]
    )
    def test_gridded_linear_trend_and_missing_cells(self, projector, dims):
        years = np.array([2000, 2001, 2005, 2010])
        slopes = np.array([[1.0, -0.2, 0.0], [2.0, 0.1, np.nan]])
        historical = xr.DataArray(
            15.0 + (years - 2000)[:, None, None] * slopes,
            dims=("time", "lat", "lon"),
            coords={"time": years, "lat": [20, 10], "lon": [-2, 0, 2]},
        )
        historical[0, 0, 0] = np.nan
        historical[1:, 1, 2] = np.nan
        historical[0, 1, 2] = 42
        historical = historical.transpose(*dims)
        trend = projector._calculate_trend(historical)
        assert trend.dims == ("lat", "lon")
        np.testing.assert_allclose(trend, slopes, equal_nan=True)
        result = projector.project_future_climate(historical, years=[2020, 2030])
        xr.testing.assert_identical(result.lat, historical.lat)
        xr.testing.assert_identical(result.lon, historical.lon)
        for i, elapsed in enumerate([20, 30]):
            np.testing.assert_allclose(
                result.isel(time=i), 15 + elapsed * slopes, equal_nan=True
            )

    def test_distinct_observation_times_are_required_per_cell(self, projector):
        # Three copies of 11 / 365.25 need not average to the same float.
        dates = pd.to_datetime(["2000-01-01"] + ["2000-01-12"] * 3)
        data = xr.DataArray(
            [
                [np.nan, 15.2, 15.2, 15.2],
                [np.inf, 1.0, 2.0, 3.0],
                [np.nan] * 4,
                [0.0, 11.0, 11.0, 11.0],
            ],
            dims=("site", "time"),
            coords={"time": dates},
        )
        # Only the final site supplies two distinct days, rising one unit
        # per day throughout a leap year. Its repeated observations are valid.
        trend = projector._calculate_trend(data)
        np.testing.assert_allclose(trend, [np.nan, np.nan, np.nan, 365.25])
        projected = projector.project_future_climate(data, years=[2001])
        np.testing.assert_allclose(projected, [[np.nan, np.nan, np.nan, 366.0]])

    def test_site_series_and_reverse_fractional_years(self, projector):
        years = np.array([2002.5, 2001.5, 2000.5])
        data = xr.DataArray(
            (years - 2000)[:, None] * [1.0, -1.0],
            dims=("time", "site"),
            coords={"time": years, "site": ["a", "b"]},
        )
        projected = projector.project_future_climate(data, years=[2010])
        np.testing.assert_allclose(projected, [[10.0, -10.0]])

    @pytest.mark.parametrize("order", [[0, 1], [1, 0]])
    def test_elapsed_days_from_leap_year_are_order_invariant(self, projector, order):
        data = xr.DataArray(
            [0.0, 366.0],
            dims="time",
            coords={"time": pd.to_datetime(["2000-01-01", "2001-01-01"])},
        ).isel(time=order)
        projected = projector.project_future_climate(data, "ssp245", years=[2002])
        assert projected.item() == pytest.approx(731.0, abs=1e-10)

    def test_subdaily_observations_project_to_january_midnight(self, projector):
        dates = pd.to_datetime(
            ["2001-01-01 06:00", "2000-12-31 12:00", "2000-12-30 00:00"]
        )
        data = xr.DataArray([2.25, 1.5, 0.0], dims="time", coords={"time": dates})
        projected = projector.project_future_climate(data, years=[2002, 2001])
        np.testing.assert_allclose(projected, [367.0, 2.0], atol=1e-10)

    @pytest.mark.parametrize("calendar", ["360_day", "noleap", "all_leap"])
    @pytest.mark.parametrize("indexed", [True, False])
    def test_native_cf_years_preserve_dates_and_units(
        self, projector: ClimateProjections, calendar: str, indexed: bool
    ) -> None:
        dates = xr.date_range(
            "2000-01-01", periods=2, freq="YS", calendar=calendar, use_cftime=True
        )
        data = xr.DataArray(
            [[1.0, 0.0], [4.0, np.nan]],
            dims=("site", "time"),
            coords={"site": ["a", "b"], "time": dates[::-1]},
            attrs={"units": "degC"},
        )
        if not indexed:
            data = data.drop_indexes("time")
        units = "hours since 1990-01-01"
        data.time.encoding.update(units=units, calendar=calendar)
        projected = projector.project_future_climate(data, years=[2002, 1999])
        assert projected.dims == ("time", "site")
        xr.testing.assert_identical(projected.site, data.site)
        assert isinstance(projected.indexes["time"], xr.CFTimeIndex)
        assert projected.time.dt.calendar == calendar
        assert projected.time.encoding["units"] == units
        assert projected.time.encoding["calendar"] == calendar
        assert projected.attrs["units"] == "degC"
        assert list(projected.time.values) == [
            dates[0].replace(year=2002),
            dates[0].replace(year=1999),
        ]
        np.testing.assert_allclose(projected, [[2.0, np.nan], [-1.0, np.nan]])

    def test_native_cf_subdaily_offsets_include_february_30(
        self, projector: ClimateProjections
    ) -> None:
        dates = xr.date_range(
            "2000-02-29 12:00",
            periods=2,
            freq="12h",
            calendar="360_day",
            use_cftime=True,
        )
        data = xr.DataArray([0.0, 0.5], dims="time", coords={"time": dates})
        # February 29 noon is day 58.5 after January 1 on this calendar.
        projected = projector.project_future_climate(data, years=[2001, 2000])
        np.testing.assert_allclose(projected, [301.5, -58.5], atol=1e-10)

    @pytest.mark.parametrize("missing", [True, False])
    def test_missing_or_mixed_cf_dates_are_rejected(
        self, projector: ClimateProjections, missing: bool
    ) -> None:
        first = xr.date_range(
            "2000-01-01", periods=1, freq="D", calendar="360_day", use_cftime=True
        )[0]
        second = xr.date_range(
            "2001-01-01", periods=1, freq="D", calendar="noleap", use_cftime=True
        )[0]
        coords = xr.Coordinates(
            {"time": [first, None if missing else second]}, indexes={}
        )
        data = xr.DataArray([0.0, 1.0], dims="time", coords=coords)
        with pytest.raises(ValueError, match="one CF calendar"):
            projector.project_future_climate(data, years=[2002])

    def test_known_trend_extrapolates_correctly(self, projector):
        # Exact linear series with 0.1 deg C/yr trend; ssp245 factor is 1.0.
        # The least-squares line passes through the historical mean (10.5,
        # the mid-2005 value on a calendar-year axis), so the 2050 projection
        # is 10.5 + 0.1 * (2050 - 2005) = 15.0 (tiny leap-day fuzz for
        # datetime coordinates).
        hist = _historical_linear(0.1)
        projected = projector.project_future_climate(
            hist, scenario="ssp245", years=[2050]
        )
        assert float(projected.values[0]) == pytest.approx(15.0, abs=1e-2)

    def test_scenario_scaling_is_monotonic(self, projector):
        hist = _historical_linear(0.1)
        values = {}
        for scenario in ["ssp126", "ssp245", "ssp370", "ssp585"]:
            projected = projector.project_future_climate(
                hist, scenario=scenario, years=[2100]
            )
            values[scenario] = float(projected.values[0])
        assert values["ssp126"] < values["ssp245"] < values["ssp370"] < values["ssp585"]

    def test_unknown_scenario_raises(self, projector):
        hist = _historical_linear(0.1)
        with pytest.raises(ValueError):
            projector.project_future_climate(hist, scenario="rcp85")

    def test_default_years_present(self, projector):
        hist = _historical_linear(0.1)
        projected = projector.project_future_climate(hist)
        assert projected.sizes["time"] == 2
        assert [int(t) for t in projected.time.dt.year.values] == [2050, 2100]

    def test_numeric_year_time_coordinate(self, projector):
        # A float year index on the time coordinate must also work.
        hist = _historical_linear(0.1)
        hist = hist.assign_coords(time=np.arange(2000.0, 2011.0))
        projected = projector.project_future_climate(
            hist, scenario="ssp245", years=[2050]
        )
        assert float(projected.values[0]) == pytest.approx(15.0, abs=1e-6)

    def test_monthly_and_annual_same_span_identical_projections(self, projector):
        # GS-150: the trend slope is per calendar year, so monthly and
        # annual series covering the same span (both exactly linear in
        # elapsed 365.25-day years) must yield the same projection. Under
        # the old per-index-step slope the monthly projection was ~12x low.
        slope = 0.1
        annual_dates = pd.date_range("2000-01-01", periods=11, freq="YS")
        annual_days = (annual_dates - annual_dates[0]).days.values.astype(float)
        annual = xr.DataArray(
            10.0 + slope * annual_days / 365.25,
            dims=["time"],
            coords={"time": annual_dates},
        )
        monthly_dates = pd.date_range("2000-01-01", "2010-12-01", freq="MS")
        monthly_days = (monthly_dates - monthly_dates[0]).days.values.astype(float)
        monthly = xr.DataArray(
            10.0 + slope * monthly_days / 365.25,
            dims=["time"],
            coords={"time": monthly_dates},
        )
        from_annual = projector.project_future_climate(annual, years=[2050])
        from_monthly = projector.project_future_climate(monthly, years=[2050])
        assert float(from_monthly.values[0]) == pytest.approx(
            float(from_annual.values[0]), rel=1e-9
        )
        # January 2000 to January 2050 includes thirteen leap days.
        days = (pd.Timestamp("2050-01-01") - annual_dates[0]).days
        expected = 10.0 + slope * days / 365.25
        assert float(from_annual.values[0]) == pytest.approx(expected, abs=1e-10)

    def test_monthly_trend_is_per_year_not_per_step(self, projector):
        # A monthly series rising 0.1 deg C per *year* must extrapolate at
        # the per-year rate, not be deflated by the per-step slope.
        dates = pd.date_range("2000-01-01", periods=120, freq="MS")
        years_elapsed = (dates.year - 2000) + (dates.month - 1) / 12.0
        hist = xr.DataArray(
            10.0 + 0.1 * years_elapsed, dims=["time"], coords={"time": dates}
        )
        projected = projector.project_future_climate(
            hist, scenario="ssp245", years=[2050]
        )
        # mean (10.49 at mid-2004.96) + 0.1 * (2050 - 2004.96)
        assert float(projected.values[0]) == pytest.approx(15.0, abs=1e-2)
