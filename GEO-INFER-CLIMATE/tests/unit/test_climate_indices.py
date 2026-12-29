"""Tests for climate indices calculation module."""

import numpy as np
import pytest
import xarray as xr
from scipy import stats

from geo_infer_climate.core.climate_indices import ClimateIndicesCalculator


@pytest.fixture
def calculator():
    return ClimateIndicesCalculator()


class TestSPI:
    @pytest.mark.parametrize("timescale", [1, 3])
    def test_gamma_mixed_dry_and_wet_windows(self, calculator, timescale):
        # At scale 3 the six complete windows total 0, 1, 3, 7, 6, 12.
        rain = np.array([0.0, 0, 0, 1, 2, 4, 0, 8, np.nan])
        precip = xr.DataArray(
            np.column_stack([rain, np.zeros_like(rain)]),
            dims=("time", "site"),
            coords={"site": ["mixed", "dry"]},
        )
        spi = calculator.calculate_spi(precip, timescale=timescale)
        assert spi.dims == precip.dims
        assert spi.sel(site="dry").isnull().all()
        actual = spi.sel(site="mixed").values
        assert np.isnan(actual[: timescale - 1]).all()
        assert np.isnan(actual[-1])
        totals = rain[:-1] if timescale == 1 else np.array([0, 1, 3, 7, 6, 12])
        q = 4 / 8 if timescale == 1 else 1 / 6
        shape, _, scale = stats.gamma.fit(totals[totals > 0], floc=0)
        expected = stats.norm.ppf(
            q + (1 - q) * stats.gamma.cdf(totals, shape, scale=scale)
        )
        np.testing.assert_allclose(actual[timescale - 1 : -1], expected)
        assert actual[timescale - 1] == pytest.approx(stats.norm.ppf(q))

    def test_gamma_masks_invalid_amounts_before_accumulation(self, calculator):
        rain = xr.DataArray([1, 2, -1, 4, 2, 5, np.inf, 8], dims="time")
        result = calculator.calculate_spi(rain, timescale=2)
        np.testing.assert_array_equal(
            np.isfinite(result), [False, True, False, False, True, True, False, False]
        )

    @pytest.mark.parametrize("values", [[0, 0, 0], [0, 3, 3], [np.nan, 1, np.nan]])
    def test_gamma_unidentifiable_fit(self, calculator, values):
        precip = xr.DataArray(values, dims="time")
        assert calculator.calculate_spi(precip, timescale=1).isnull().all()

    def test_spi_normal_distribution(self, calculator):
        np.random.seed(42)
        precip = xr.DataArray(
            np.random.exponential(50, 120),
            dims=["time"],
        )
        spi = calculator.calculate_spi(precip, timescale=1, distribution="normal")
        assert spi.shape == (120,)
        assert abs(float(spi.mean())) < 1.0

    def test_spi_gamma_distribution(self, calculator):
        np.random.seed(42)
        precip = xr.DataArray(
            np.random.gamma(2, 25, 120),
            dims=["time"],
        )
        spi = calculator.calculate_spi(precip, timescale=1, distribution="gamma")
        assert spi.shape == (120,)

    def test_spi_unknown_distribution_raises(self, calculator):
        # GS-149: an unknown distribution must fail loudly, not silently
        # fall back to the normal-distribution path.
        np.random.seed(42)
        precip = xr.DataArray(np.random.exponential(50, 120), dims=["time"])
        with pytest.raises(ValueError, match="bogus"):
            calculator.calculate_spi(precip, timescale=1, distribution="bogus")

    def test_spi_accumulation_timescale(self, calculator):
        np.random.seed(42)
        precip = xr.DataArray(
            np.random.exponential(50, 120),
            dims=["time"],
        )
        spi_1 = calculator.calculate_spi(precip, timescale=1, distribution="normal")
        spi_3 = calculator.calculate_spi(precip, timescale=3, distribution="normal")
        assert spi_1.name == "SPI_1"
        assert spi_3.name == "SPI_3"

    def test_spi_output_range(self, calculator):
        np.random.seed(42)
        precip = xr.DataArray(
            np.random.exponential(50, 240),
            dims=["time"],
        )
        spi = calculator.calculate_spi(precip, timescale=1, distribution="normal")
        valid = spi.values[~np.isnan(spi.values)]
        assert float(np.std(valid)) > 0

    def test_spi_gamma_time_axis_in_any_position(self, calculator):
        # (lat, lon, time) input: gamma must be fit per grid cell, not once
        # across all cells, and the time axis may be last.
        np.random.seed(42)
        n = 200
        cell_a = np.random.exponential(5, n)  # dry cell
        cell_b = np.random.exponential(80, n)  # wet cell
        data = np.array(
            [
                [cell_a, cell_b],
                [cell_b, cell_a],
            ]
        )  # (lat, lon, time)
        precip = xr.DataArray(data, dims=["lat", "lon", "time"])
        spi = calculator.calculate_spi(precip, timescale=1, distribution="gamma")
        assert spi.shape == (2, 2, n)
        # Each cell's SPI is standard-normal-scaled: mean near zero per cell.
        means = spi.values.mean(axis=-1)
        assert np.all(np.abs(means) < 0.5)
        # Dry and wet cells cannot share one fit: their value ranges differ.
        assert np.nanmax(np.abs(spi.values[0, 1])) > 1.0

    def test_spi_gamma_finite_values(self, calculator):
        np.random.seed(42)
        precip = xr.DataArray(np.random.exponential(50, 120), dims=["time"])
        spi = calculator.calculate_spi(precip, timescale=1, distribution="gamma")
        assert np.isfinite(spi.values).all()
        assert abs(float(spi.mean())) < 1.0


class TestHeatIndex:
    def test_heat_index_temp_only(self, calculator):
        temp = xr.DataArray(
            np.array([25.0, 30.0, 35.0, 40.0]),
            dims=["time"],
        )
        hi = calculator.calculate_heat_index(temp)
        assert hi.name == "heat_index"
        assert hi.shape == (4,)

    def test_heat_index_with_humidity(self, calculator):
        temp = xr.DataArray(
            np.array([30.0, 35.0, 40.0]),
            dims=["time"],
        )
        rh = xr.DataArray(
            np.array([50.0, 60.0, 70.0]),
            dims=["time"],
        )
        hi = calculator.calculate_heat_index(temp, humidity=rh)
        assert hi.name == "heat_index"
        assert float(hi[2]) > float(hi[0])

    def test_heat_index_high_humidity_increases_apparent(self, calculator):
        temp = xr.DataArray(np.array([35.0, 35.0]), dims=["time"])
        rh_low = xr.DataArray(np.array([30.0, 30.0]), dims=["time"])
        rh_high = xr.DataArray(np.array([80.0, 80.0]), dims=["time"])
        hi_low = calculator.calculate_heat_index(temp, humidity=rh_low)
        hi_high = calculator.calculate_heat_index(temp, humidity=rh_high)
        assert float(hi_high.mean()) > float(hi_low.mean())


class TestExtremeIndices:
    def test_reference_period_and_missing_baseline(self, calculator):
        temp = xr.DataArray(
            [[1.0, 2.0, 3.0, 4.0], [np.nan, np.nan, 5.0, 6.0]],
            dims=("site", "time"),
            coords={"time": [2000, 2001, 2002, 2003]},
        )
        result = calculator.calculate_extreme_indices(
            temp, temp, base_period=(2000, 2001)
        )
        np.testing.assert_array_equal(result.hot_days, [3, np.nan])
        np.testing.assert_array_equal(result.cold_days, [1, np.nan])
        np.testing.assert_array_equal(result.heavy_precip_days, [3, np.nan])
        np.testing.assert_array_equal(result.total_precip, [10, 11])
        with pytest.raises(ValueError, match="empty reference"):
            calculator.calculate_extreme_indices(temp, base_period=(1990, 1995))

    @pytest.mark.parametrize("time_first", [False, True])
    def test_per_cell_thresholds_keep_coordinates(self, calculator, time_first):
        # Three disjoint ranges and a constant cell exercise strict comparisons.
        temp = xr.DataArray(
            np.arange(20.0) + np.array([[0, 100], [200, 300]])[:, :, None],
            dims=("lat", "lon", "time"),
            coords={"lat": [10, 12], "lon": [30, 40]},
        )
        temp[1, 1, :] = 300
        if time_first:
            temp = temp.transpose("time", "lat", "lon")
        result = calculator.calculate_extreme_indices(temp, precipitation=2 * temp)
        assert result.hot_days.dims == ("lat", "lon")
        assert "quantile" not in result.coords
        xr.testing.assert_identical(result.lat, temp.lat)
        xr.testing.assert_identical(result.lon, temp.lon)
        np.testing.assert_array_equal(result.hot_days, [[2, 2], [2, 0]])
        np.testing.assert_array_equal(result.cold_days, [[2, 2], [2, 0]])
        np.testing.assert_array_equal(result.heavy_precip_days, [[1, 1], [1, 0]])
        xr.testing.assert_equal(result.total_precip, (2 * temp).sum("time"))

    def test_temperature_extremes(self, calculator):
        np.random.seed(42)
        temp = xr.DataArray(
            np.random.normal(20, 8, 365),
            dims=["time"],
        )
        result = calculator.calculate_extreme_indices(temp)
        assert "hot_days" in result
        assert "cold_days" in result
        assert "max_temp" in result
        assert "min_temp" in result
        assert float(result["max_temp"]) > float(result["min_temp"])

    def test_with_precipitation(self, calculator):
        np.random.seed(42)
        temp = xr.DataArray(
            np.random.normal(20, 8, 365),
            dims=["time"],
        )
        precip = xr.DataArray(
            np.random.exponential(5, 365),
            dims=["time"],
        )
        result = calculator.calculate_extreme_indices(temp, precipitation=precip)
        assert "heavy_precip_days" in result
        assert "total_precip" in result

    def test_hot_cold_days_sum(self, calculator):
        np.random.seed(42)
        temp = xr.DataArray(
            np.random.normal(20, 8, 100),
            dims=["time"],
        )
        result = calculator.calculate_extreme_indices(temp)
        hot = int(result["hot_days"].values)
        cold = int(result["cold_days"].values)
        assert hot + cold <= 100


class TestPDSI:
    def test_pdsi_output_range(self, calculator):
        np.random.seed(42)
        precip = xr.DataArray(
            np.random.exponential(50, 120),
            dims=["time"],
        )
        temp = xr.DataArray(
            np.random.normal(20, 5, 120),
            dims=["time"],
        )
        pdsi = calculator.calculate_pdsi(precip, temp)
        assert float(pdsi.min()) >= -6.0
        assert float(pdsi.max()) <= 6.0

    def test_pdsi_name(self, calculator):
        np.random.seed(42)
        precip = xr.DataArray(
            np.random.exponential(50, 60),
            dims=["time"],
        )
        temp = xr.DataArray(
            np.random.normal(20, 5, 60),
            dims=["time"],
        )
        pdsi = calculator.calculate_pdsi(precip, temp)
        assert pdsi.name == "PDSI"

    def test_pdsi_shape_matches_input(self, calculator):
        np.random.seed(42)
        precip = xr.DataArray(
            np.random.exponential(50, 48),
            dims=["time"],
        )
        temp = xr.DataArray(
            np.random.normal(20, 5, 48),
            dims=["time"],
        )
        pdsi = calculator.calculate_pdsi(precip, temp)
        assert pdsi.shape == (48,)
