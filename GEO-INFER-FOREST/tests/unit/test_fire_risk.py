"""Tests for fire risk assessment module."""

import numpy as np
import pytest
import xarray as xr


from geo_infer_forest.core.fire_risk import FireRiskAssessor


@pytest.fixture
def assessor():
    return FireRiskAssessor()


class TestKBDI:
    def test_kbdi_range(self, assessor):
        temps = np.full(30, 30.0)
        precip = np.zeros(30)
        kbdi = assessor.calculate_kbdi(temps, precip)
        assert np.all(kbdi >= 0)
        assert np.all(kbdi <= 800)

    def test_kbdi_increases_without_rain(self, assessor):
        temps = np.full(60, 35.0)
        precip = np.zeros(60)
        kbdi = assessor.calculate_kbdi(temps, precip)
        assert kbdi[-1] > kbdi[0]

    def test_kbdi_decreases_with_rain(self, assessor):
        temps = np.full(30, 30.0)
        precip = np.zeros(30)
        kbdi_dry = assessor.calculate_kbdi(temps, precip, initial_kbdi=500)
        precip_wet = np.full(30, 20.0)
        kbdi_wet = assessor.calculate_kbdi(temps, precip_wet, initial_kbdi=500)
        assert kbdi_wet[-1] < kbdi_dry[-1]

    def test_kbdi_processes_first_day(self, assessor):
        # Day 0 weather must be processed: rain reduces the deficit below
        # the initial value, and drying raises it when there is no rain.
        kbdi_rain = assessor.calculate_kbdi(
            np.array([20.0]), np.array([100.0]), initial_kbdi=400.0
        )
        assert kbdi_rain[0] < 400.0

        kbdi_dry = assessor.calculate_kbdi(
            np.full(1, 30.0), np.zeros(1), initial_kbdi=100.0
        )
        assert kbdi_dry[0] > 100.0

    def test_one_day_drying_uses_annual_precip_in_millimetres(self, assessor):
        """KBDI coefficient -0.001736 multiplies mean annual precip in mm.

        One dry day, 30 C = 86 F, Q=0, R=1200 mm:
        dQ = 800*(0.968*exp(0.0486*86)-8.30)*1e-3 / (1+10.88*exp(-0.001736*1200)).
        """
        kbdi = assessor.calculate_kbdi(
            np.array([30.0]),
            np.array([0.0]),
            mean_annual_precip_mm=1200.0,
            initial_kbdi=0.0,
        )
        numerator = 800.0 * (0.968 * np.exp(0.0486 * 86.0) - 8.30)
        denominator = 1.0 + 10.88 * np.exp(-0.001736 * 1200.0)
        expected = numerator / (denominator * 1000.0)
        assert kbdi[0] == pytest.approx(expected, rel=1e-9)
        # Inches (1200/25.4) with the same coefficient understate drying.
        inches = 1200.0 / 25.4
        understated = numerator / (
            (1.0 + 10.88 * np.exp(-0.001736 * inches)) * 1000.0
        )
        assert kbdi[0] > understated * 2


class TestAngstromIndex:
    def test_high_danger(self, assessor):
        result = assessor.calculate_angstrom_index(40.0, 10.0)
        assert result["fire_danger"] == "high"
        assert result["angstrom_index"] < 2.0

    def test_low_danger(self, assessor):
        result = assessor.calculate_angstrom_index(10.0, 90.0)
        assert result["fire_danger"] in ("low", "very_low")
        assert result["angstrom_index"] > 2.5

    def test_moderate_conditions(self, assessor):
        result = assessor.calculate_angstrom_index(25.0, 40.0)
        assert "angstrom_index" in result
        assert "fire_danger" in result


class TestFuelMoisture:
    def test_dry_conditions(self, assessor):
        fm = assessor.calculate_fuel_moisture(35.0, 10.0)
        assert fm > 0
        assert fm < 10  # Very dry

    def test_wet_conditions(self, assessor):
        fm = assessor.calculate_fuel_moisture(15.0, 95.0)
        assert fm > 10

    def test_time_lag_effect(self, assessor):
        fm_1hr = assessor.calculate_fuel_moisture(30.0, 30.0, time_lag_hours=1.0)
        fm_100hr = assessor.calculate_fuel_moisture(30.0, 30.0, time_lag_hours=100.0)
        assert fm_100hr > fm_1hr

    def test_minimum_value(self, assessor):
        fm = assessor.calculate_fuel_moisture(50.0, 1.0)
        assert fm >= 1.0


class TestFireRiskGrid:
    def test_risk_range(self, assessor):
        temp = xr.DataArray(np.full((5, 5), 35.0), dims=("y", "x"))
        hum = xr.DataArray(np.full((5, 5), 15.0), dims=("y", "x"))
        wind = xr.DataArray(np.full((5, 5), 30.0), dims=("y", "x"))
        result = assessor.assess_fire_risk_grid(temp, hum, wind)
        assert float(result["fire_risk_index"].min()) >= 0
        assert float(result["fire_risk_index"].max()) <= 1

    def test_high_risk_conditions(self, assessor):
        temp = xr.DataArray(np.full((5, 5), 42.0), dims=("y", "x"))
        hum = xr.DataArray(np.full((5, 5), 5.0), dims=("y", "x"))
        wind = xr.DataArray(np.full((5, 5), 50.0), dims=("y", "x"))
        result = assessor.assess_fire_risk_grid(temp, hum, wind)
        assert float(result["fire_risk_index"].mean()) > 0.6

    def test_low_risk_conditions(self, assessor):
        temp = xr.DataArray(np.full((5, 5), 10.0), dims=("y", "x"))
        hum = xr.DataArray(np.full((5, 5), 90.0), dims=("y", "x"))
        wind = xr.DataArray(np.full((5, 5), 5.0), dims=("y", "x"))
        result = assessor.assess_fire_risk_grid(temp, hum, wind)
        assert float(result["fire_risk_index"].mean()) < 0.3

    def test_with_slope(self, assessor):
        temp = xr.DataArray(np.full((5, 5), 30.0), dims=("y", "x"))
        hum = xr.DataArray(np.full((5, 5), 30.0), dims=("y", "x"))
        wind = xr.DataArray(np.full((5, 5), 20.0), dims=("y", "x"))
        slope = xr.DataArray(np.full((5, 5), 30.0), dims=("y", "x"))
        result = assessor.assess_fire_risk_grid(temp, hum, wind, slope=slope)
        assert "fire_risk_index" in result
