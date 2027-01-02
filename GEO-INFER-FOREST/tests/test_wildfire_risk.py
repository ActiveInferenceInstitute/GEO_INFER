"""
Tests for the GEO-INFER-FOREST wildfire module.
"""

from dataclasses import replace

import pytest
import numpy as np
import xarray as xr

from geo_infer_forest.core.wildfire_risk import (
    WildfireRiskAnalyzer,
    FireDangerRating,
    FuelType,
    FireWeatherObservation,
    FireIncident,
)


class TestWildfireRiskAnalyzer:
    """Test suite for WildfireRiskAnalyzer."""

    @pytest.fixture
    def analyzer(self):
        """Create an analyzer instance."""
        return WildfireRiskAnalyzer()

    def test_init(self, analyzer):
        """Test initialization."""
        assert analyzer.config == {}
        assert "temperature_high" in analyzer.thresholds
        assert FuelType.GRASS in analyzer.base_spread_rates

    def test_assess_wildfire_risk(self, analyzer):
        """Test wildfire risk assessment."""
        temp = xr.DataArray([25, 30, 35], dims=["location"])
        precip = xr.DataArray([[10, 5, 2], [8, 4, 1]], dims=["time", "location"])

        result = analyzer.assess_wildfire_risk(temp, precip)

        assert "wildfire_risk" in result
        assert "drought_index" in result
        assert "temperature_factor" in result

    def test_assess_with_fuel_load(self, analyzer):
        """Test risk assessment with fuel load."""
        temp = xr.DataArray([30, 35], dims=["location"])
        precip = xr.DataArray([[10, 5], [5, 2]], dims=["time", "location"])
        fuel = xr.DataArray([80, 100], dims=["location"])

        result = analyzer.assess_wildfire_risk(temp, precip, fuel_load=fuel)

        assert "wildfire_risk" in result

    def test_all_zero_inputs_produce_finite_risk(self, analyzer):
        """All-zero fuel load / wind speed must not produce NaN risk."""
        temp = xr.DataArray([30.0, 30.0], dims=["location"])
        precip = xr.DataArray([[10.0, 5.0], [5.0, 2.0]], dims=["time", "location"])
        fuel = xr.DataArray(np.zeros(2), dims=["location"])
        wind = xr.DataArray(np.zeros(2), dims=["location"])

        result = analyzer.assess_wildfire_risk(
            temp, precip, fuel_load=fuel, wind_speed=wind
        )
        assert np.isfinite(result["wildfire_risk"].values).all()

        spread = analyzer.predict_fire_spread(
            xr.DataArray(np.ones(2), dims=["location"]),
            xr.DataArray(np.zeros(2), dims=["location"]),
        )
        assert np.isfinite(spread["spread_probability"].values).all()


class TestFireWeatherIndex:
    """Test suite for FWI calculation."""

    @pytest.fixture
    def analyzer(self):
        return WildfireRiskAnalyzer()

    @pytest.fixture
    def low_risk_observation(self):
        return FireWeatherObservation(
            observation_id="FW_001",
            location=(-118.25, 34.05),
            timestamp="2024-01-15T14:00:00",
            temperature_c=20.0,
            relative_humidity=80.0,
            wind_speed_kmh=10.0,
            wind_direction_deg=180,
            precipitation_mm=5.0,
        )

    @pytest.fixture
    def high_risk_observation(self):
        return FireWeatherObservation(
            observation_id="FW_002",
            location=(-118.25, 34.05),
            timestamp="2024-08-15T14:00:00",
            temperature_c=40.0,
            relative_humidity=10.0,
            wind_speed_kmh=50.0,
            wind_direction_deg=270,
            precipitation_mm=0.0,
        )

    def test_calculate_fwi_low(self, analyzer, low_risk_observation):
        """Test FWI for low-risk conditions."""
        result = analyzer.calculate_fire_weather_index(low_risk_observation)

        assert "fwi" in result
        assert "components" in result
        assert result["danger_rating"] in ["low", "moderate"]

    def test_calculate_fwi_high(self, analyzer, high_risk_observation):
        """Test FWI for high-risk conditions."""
        result = analyzer.calculate_fire_weather_index(high_risk_observation)

        assert result["danger_rating"] in ["high", "very_high", "extreme"]

    def test_fwi_components(self, analyzer, low_risk_observation):
        """Test FWI components are calculated."""
        result = analyzer.calculate_fire_weather_index(low_risk_observation)

        assert "ffmc" in result["components"]
        assert "dmc" in result["components"]
        assert "dc" in result["components"]
        assert "isi" in result["components"]
        assert "bui" in result["components"]

    def test_spring_start_and_next_wet_day(self, analyzer):
        # Rounded equation checks using the Canadian monthly factors and
        # the 85/6/15 spring start (Van Wagner, Forestry Technical Report 35).
        observation = FireWeatherObservation(
            observation_id="spring",
            location=(-115.0, 46.0),
            timestamp="1985-04-13T12:00:00",
            temperature_c=17.0,
            relative_humidity=42.0,
            wind_speed_kmh=25.0,
            wind_direction_deg=90.0,
            precipitation_mm=0.0,
        )
        first = analyzer.calculate_fire_weather_index(observation)
        assert first["components"] == pytest.approx(
            {"ffmc": 87.7, "dmc": 8.5, "dc": 19.0, "isi": 10.9, "bui": 8.5},
            abs=0.05,
        )
        assert first["fwi"] == pytest.approx(10.1, abs=0.05)
        assert "illustrative" in first["rating_basis"]

        next_day = replace(
            observation,
            timestamp="1985-04-14T12:00:00",
            temperature_c=20.0,
            relative_humidity=21.0,
            precipitation_mm=2.4,
        )
        codes = first["components"].copy()
        second = analyzer.calculate_fire_weather_index(next_day, previous_codes=codes)
        assert second["components"] == pytest.approx(
            {"ffmc": 86.2, "dmc": 10.4, "dc": 23.6, "isi": 8.8, "bui": 10.4},
            abs=0.05,
        )
        assert second["fwi"] == pytest.approx(9.3, abs=0.05)
        assert first["components"] == codes
        assert analyzer.calculate_fire_weather_index(observation) == first
        assert analyzer.calculate_fire_weather_index(next_day)["fwi"] != second["fwi"]

    def test_cffdrs_daily_reference(self, analyzer):
        # cffdrs/cffdrs_r@4d20a303bf94febccce62f068cc8ffad0fec57c1,
        # tests/testthat/data/fwi_01.csv, April 13–22, 1985. See the API
        # reference for the calibration sequence, units and coefficient choice.
        # Temperature, RH, wind, rain, FFMC, DMC, DC, ISI, BUI, FWI.
        reference = [
            (17, 42, 25, 0, 87.65, 8.545, 19.01, 10.78, 8.49, 10.04),
            (20, 21, 25, 2.4, 86.2, 10.4, 23.57, 8.771, 10.36, 9.22),
            (8.5, 40, 17, 0, 86.91, 11.8, 26.05, 6.478, 11.74, 7.517),
            (6.5, 25, 6, 0, 88.76, 13.18, 28.18, 4.851, 13.11, 6.095),
            (13, 34, 24, 0, 89.04, 15.44, 31.47, 12.51, 15.34, 14.73),
            (6, 40, 22, 0.4, 88.59, 16.47, 33.5, 10.6, 16.37, 13.36),
            (5.5, 52, 6, 0, 87.28, 17.24, 35.45, 3.923, 17.14, 5.796),
            (8.5, 46, 16, 0, 87.28, 18.49, 37.93, 6.494, 18.4, 9.502),
            (9.5, 54, 20, 0, 86.73, 19.68, 40.6, 7.347, 19.58, 10.88),
            (7, 93, 14, 9, 29.83, 10.14, 29.52, 0.006623, 10.91, 0.004191),
        ]
        observations = (
            FireWeatherObservation(
                observation_id=str(day),
                location=(-100.0, 40.0),
                timestamp=f"1985-04-{day}T12:00:00",
                temperature_c=temp,
                relative_humidity=rh,
                wind_speed_kmh=wind,
                wind_direction_deg=0,
                precipitation_mm=rain,
            )
            for day, (temp, rh, wind, rain, *_) in enumerate(reference, 13)
        )
        daily = analyzer.calculate_fire_weather_series(
            observations, coefficients="cffdrs"
        )
        for row, expected in zip(daily, reference, strict=True):
            assert row["coefficients"] == "cffdrs"
            outputs = {**row["components"], "fwi": row["fwi"]}
            for key, value in zip(
                ("ffmc", "dmc", "dc", "isi", "bui", "fwi"), expected[4:], strict=True
            ):
                tolerance = (
                    0.005 if value >= 10 else 0.0005 if value >= 1 else 0.0000005
                )
                assert outputs[key] == pytest.approx(value, abs=tolerance)

    def test_series_continuation(self, analyzer, low_risk_observation):
        first = replace(
            low_risk_observation,
            timestamp="2024-12-31T12:00:00+10:00",
            location=(147.0, -37.0),
        )
        second = replace(first, timestamp="2025-01-01T12:00:00+10:00")
        daily = analyzer.calculate_fire_weather_series(
            [first, second], hemisphere="south"
        )
        assert daily[0] == analyzer.calculate_fire_weather_index(
            first, hemisphere="south"
        )
        assert daily[0]["coefficients"] == "van_wagner"
        assert daily[1]["initialization"] == "previous_codes"
        codes = daily[0]["components"].copy()
        assert (
            analyzer.calculate_fire_weather_series(
                [second], hemisphere="south", previous_codes=codes
            )
            == daily[1:]
        )
        assert codes == daily[0]["components"]
        assert (
            analyzer.calculate_fire_weather_series([second], hemisphere="south")
            != daily[1:]
        )
        with pytest.raises(ValueError, match="at least one"):
            analyzer.calculate_fire_weather_series([])
        with pytest.raises(ValueError, match="coefficients"):
            analyzer.calculate_fire_weather_series([first], coefficients="unknown")

    @pytest.mark.parametrize(
        ("timestamp", "location", "message"),
        [
            ("2024-04-01T12:00:00", (-100, 40), "consecutive"),
            ("2024-03-31T12:00:00", (-100, 40), "consecutive"),
            ("2024-04-03T12:00:00", (-100, 40), "consecutive"),
            ("2024-04-02T14:00:00", (-100, 40), "noon"),
            ("2024-04-02T12:00:00+02:00", (-100, 40), "offset"),
            ("2024-04-02T12:00:00", (-101, 40), "location"),
            ("2024-04-02T12:00:00", (-101, 91), "latitude"),
        ],
    )
    def test_series_rejects_broken_history(
        self, analyzer, low_risk_observation, timestamp, location, message
    ):
        first = replace(
            low_risk_observation, timestamp="2024-04-01T12:00:00", location=(-100, 40)
        )
        with pytest.raises(ValueError, match=message):
            analyzer.calculate_fire_weather_series(
                [first, replace(first, timestamp=timestamp, location=location)]
            )

    def test_wind_rain_and_seasonal_factors(self, analyzer, high_risk_observation):
        obs = replace(
            high_risk_observation,
            temperature_c=25,
            relative_humidity=40,
            wind_speed_kmh=20,
        )
        dry = analyzer.calculate_fire_weather_index(obs)["components"]
        calm = analyzer.calculate_fire_weather_index(replace(obs, wind_speed_kmh=0))[
            "components"
        ]
        rainy = analyzer.calculate_fire_weather_index(
            replace(obs, precipitation_mm=12)
        )["components"]
        winter = analyzer.calculate_fire_weather_index(
            replace(obs, timestamp="2024-01-15T12:00:00")
        )["components"]
        assert rainy["ffmc"] < calm["ffmc"] < dry["ffmc"]
        assert rainy["dmc"] < dry["dmc"]
        assert rainy["dc"] < dry["dc"]
        assert winter["ffmc"] == dry["ffmc"]
        assert winter["dmc"] < dry["dmc"]
        assert winter["dc"] < dry["dc"]

    def test_southern_hemisphere_shifts_monthly_factors(
        self, analyzer, high_risk_observation
    ):
        # cffdrs moves the DMC day-length and DC seasonal tables by six months
        # south of the equator. FFMC has no monthly term, so it must not move.
        weather = replace(
            high_risk_observation,
            temperature_c=25,
            relative_humidity=40,
            wind_speed_kmh=20,
            precipitation_mm=0,
            timestamp="2024-01-15T12:00:00",
        )
        south_january = analyzer.calculate_fire_weather_index(
            weather, hemisphere="south"
        )
        north_july = analyzer.calculate_fire_weather_index(
            replace(weather, timestamp="2024-07-15T12:00:00"),
            hemisphere="north",
        )
        north_january = analyzer.calculate_fire_weather_index(weather)
        assert south_january["hemisphere"] == "south"
        assert north_january["hemisphere"] == "north"
        assert south_january["components"] == north_july["components"]
        assert south_january["fwi"] == north_july["fwi"]
        assert (
            south_january["components"]["ffmc"] == (north_january["components"]["ffmc"])
        )
        assert south_january["components"]["dmc"] != north_january["components"]["dmc"]
        assert south_january["components"]["dc"] != north_january["components"]["dc"]
        with pytest.raises(ValueError, match="hemisphere"):
            analyzer.calculate_fire_weather_index(weather, hemisphere="equator")

    @pytest.mark.parametrize(
        "old_duff, expected_duff", [(33, 19.581847), (50, 30.858455), (75, 45.900143)]
    )
    def test_rain_wetting_without_evaporative_drying(
        self, analyzer, low_risk_observation, old_duff, expected_duff
    ):
        # Saturated January air below both drying cutoffs isolates the rain
        # equations. Decimal evaluations of the three DMC branches, the
        # high-moisture FFMC correction and the DC recharge term.
        rain = replace(
            low_risk_observation,
            temperature_c=-5,
            relative_humidity=100,
            wind_speed_kmh=0,
            precipitation_mm=6,
            timestamp="2024-01-15T12:00:00",
        )
        codes = {"ffmc": 10, "dmc": old_duff, "dc": 120}
        updated = analyzer.calculate_fire_weather_index(rain, previous_codes=codes)[
            "components"
        ]
        assert updated["ffmc"] == pytest.approx(3.278759, abs=1e-6)
        assert updated["dmc"] == pytest.approx(expected_duff, abs=1e-6)
        assert updated["dc"] == pytest.approx(110.261319, abs=1e-6)

    def test_wet_and_dry_buildup_branches(self, analyzer, high_risk_observation):
        saturated = replace(
            high_risk_observation,
            temperature_c=-5,
            relative_humidity=100,
            wind_speed_kmh=0,
            precipitation_mm=50,
            timestamp="2024-01-01",
        )
        wet = analyzer.calculate_fire_weather_index(
            saturated, previous_codes={"ffmc": 10, "dmc": 0, "dc": 0}
        )
        assert wet["components"]["bui"] == 0
        assert wet["fwi"] == pytest.approx(
            0.2 * wet["components"]["isi"], rel=1e-6, abs=0
        )
        dry = analyzer.calculate_fire_weather_index(
            high_risk_observation, previous_codes={"ffmc": 94, "dmc": 110, "dc": 450}
        )
        components = dry["components"]
        dmc, dc = components["dmc"], components["dc"]
        assert dmc < 0.4 * dc
        assert components["bui"] == pytest.approx(0.8 * dmc * dc / (dmc + 0.4 * dc))
        assert components["bui"] > 80
        intensity = (
            100 * components["isi"] / (25 + 108.64 * np.exp(-0.023 * components["bui"]))
        )
        assert dry["fwi"] == pytest.approx(
            np.exp(2.72 * (0.434 * np.log(intensity)) ** 0.647)
        )

    @pytest.mark.parametrize(
        "invalid",
        [
            {"relative_humidity": 110},
            {"wind_speed_kmh": -2},
            {"precipitation_mm": -1},
            {"temperature_c": np.nan},
        ],
    )
    def test_invalid_weather(self, analyzer, low_risk_observation, invalid):
        with pytest.raises(ValueError):
            analyzer.calculate_fire_weather_index(
                replace(low_risk_observation, **invalid)
            )

    @pytest.mark.parametrize(
        "codes",
        [
            {"ffmc": 85},
            {"ffmc": 102, "dmc": 1, "dc": 2},
            {"ffmc": 90, "dmc": -1, "dc": 1},
        ],
    )
    def test_invalid_previous_codes(self, analyzer, low_risk_observation, codes):
        with pytest.raises(ValueError, match="previous"):
            analyzer.calculate_fire_weather_index(
                low_risk_observation, previous_codes=codes
            )


class TestFireSpreadModeling:
    """Test suite for fire spread modeling."""

    @pytest.fixture
    def analyzer(self):
        return WildfireRiskAnalyzer()

    def test_predict_fire_spread(self, analyzer):
        """Test fire spread prediction."""
        ignition = xr.DataArray([[0, 1, 0], [0, 0, 0]], dims=["y", "x"])
        fuel = xr.DataArray([[50, 80, 60], [40, 70, 50]], dims=["y", "x"])

        result = analyzer.predict_fire_spread(ignition, fuel)

        assert "spread_probability" in result
        assert "potential_spread" in result

    def test_model_fire_perimeter(self, analyzer):
        """Test fire perimeter modeling."""
        result = analyzer.model_fire_perimeter(
            ignition_point=(-118.25, 34.05),
            fuel_type=FuelType.GRASS,
            wind_speed_kmh=20.0,
            wind_direction_deg=270,
            slope_pct=10.0,
            time_hours=2.0,
        )

        assert "area_hectares" in result
        assert result["area_hectares"] > 0
        assert "spread_rates" in result
        assert "perimeter_x" in result
        assert "perimeter_y" in result

    @pytest.mark.parametrize(
        "bearing, direction",
        [
            (0, (0, 1)),
            (90, (1, 0)),
            (180, (0, -1)),
            (270, (-1, 0)),
            (30, (0.5, np.sqrt(3) / 2)),
        ],
    )
    def test_head_follows_downwind_compass_bearing(self, analyzer, bearing, direction):
        result = analyzer.model_fire_perimeter(
            (-118, 34), FuelType.GRASS, 20, bearing, 10, 2
        )
        vertices = np.column_stack([result["perimeter_x"], result["perimeter_y"]])
        distances = result["distances"]
        np.testing.assert_allclose(
            vertices[0], np.array(direction) * distances["head_m"], atol=1e-10
        )
        np.testing.assert_allclose(vertices[0], vertices[-1], atol=1e-10)
        # Exclude the repeated closing vertex when finding the offset center.
        offset = (distances["head_m"] - distances["back_m"]) / 2
        np.testing.assert_allclose(
            vertices[:-1].mean(axis=0), np.array(direction) * offset, atol=1e-10
        )
        expected_area = (
            np.pi
            * (distances["head_m"] + distances["back_m"])
            * distances["flank_m"]
            / 2
        )
        assert result["area_hectares"] == pytest.approx(expected_area / 10000)

    def test_perimeter_fuel_types(self, analyzer):
        """Test perimeter with different fuel types."""
        grass_result = analyzer.model_fire_perimeter(
            ignition_point=(-118.0, 34.0),
            fuel_type=FuelType.GRASS,
            wind_speed_kmh=15,
            wind_direction_deg=0,
            slope_pct=5,
            time_hours=1,
        )

        timber_result = analyzer.model_fire_perimeter(
            ignition_point=(-118.0, 34.0),
            fuel_type=FuelType.TIMBER_LITTER,
            wind_speed_kmh=15,
            wind_direction_deg=0,
            slope_pct=5,
            time_hours=1,
        )

        # Grass should spread faster than timber litter
        assert grass_result["area_hectares"] > timber_result["area_hectares"]


class TestSuppressionPlanning:
    """Test suite for suppression resource planning."""

    @pytest.fixture
    def analyzer(self):
        return WildfireRiskAnalyzer()

    def test_plan_suppression_small_fire(self, analyzer):
        """Test suppression planning for small fire."""
        result = analyzer.plan_suppression_resources(
            fire_size_ha=10,
            danger_rating=FireDangerRating.MODERATE,
            terrain_difficulty="easy",
        )

        assert "personnel" in result
        assert "equipment" in result
        assert "timeline" in result
        assert result["personnel"]["firefighters_needed"] > 0

    def test_plan_suppression_large_fire(self, analyzer):
        """Test suppression planning for large fire."""
        result = analyzer.plan_suppression_resources(
            fire_size_ha=500,
            danger_rating=FireDangerRating.EXTREME,
            terrain_difficulty="difficult",
        )

        # Large extreme fire needs more resources
        assert result["personnel"]["firefighters_needed"] > 100
        assert result["equipment"]["helicopters"] >= 1
        assert result["equipment"]["airtankers"] >= 1

    def test_suppression_terrain_factor(self, analyzer):
        """Test terrain affects resource needs."""
        easy = analyzer.plan_suppression_resources(
            fire_size_ha=100,
            danger_rating=FireDangerRating.HIGH,
            terrain_difficulty="easy",
        )

        difficult = analyzer.plan_suppression_resources(
            fire_size_ha=100,
            danger_rating=FireDangerRating.HIGH,
            terrain_difficulty="difficult",
        )

        assert (
            difficult["personnel"]["firefighters_needed"]
            > easy["personnel"]["firefighters_needed"]
        )


class TestPostFireDamage:
    """Test suite for post-fire damage assessment."""

    @pytest.fixture
    def analyzer(self):
        return WildfireRiskAnalyzer()

    def test_assess_post_fire_damage(self, analyzer):
        """Test post-fire damage assessment."""
        pre_ndvi = xr.DataArray([[0.7, 0.8, 0.75], [0.65, 0.7, 0.8]], dims=["y", "x"])
        post_ndvi = xr.DataArray([[0.2, 0.3, 0.6], [0.1, 0.5, 0.75]], dims=["y", "x"])

        result = analyzer.assess_post_fire_damage(pre_ndvi, post_ndvi)

        assert "dndvi" in result
        assert "burn_severity" in result
        assert "total_burned_pct" in result.attrs


class TestEvacuationZones:
    """Test suite for evacuation zone calculation."""

    @pytest.fixture
    def analyzer(self):
        return WildfireRiskAnalyzer()

    def test_calculate_evacuation_zones(self, analyzer):
        """Test evacuation zone calculation."""
        result = analyzer.calculate_evacuation_zones(
            fire_location=(-118.25, 34.05),
            predicted_spread_km=5.0,
            wind_direction_deg=270,
        )

        assert "zones" in result
        assert "immediate_evacuation" in result["zones"]
        assert "evacuation_warning" in result["zones"]
        assert "evacuation_advisory" in result["zones"]

    def test_zone_priorities(self, analyzer):
        """Test zone priorities are correct."""
        result = analyzer.calculate_evacuation_zones(
            fire_location=(-118.0, 34.0),
            predicted_spread_km=3.0,
            wind_direction_deg=180,
        )

        zones = result["zones"]
        assert zones["immediate_evacuation"]["priority"] == "CRITICAL"
        assert zones["evacuation_warning"]["priority"] == "HIGH"
        assert zones["evacuation_advisory"]["priority"] == "MODERATE"


class TestIncidentRegistry:
    """Test suite for incident registry."""

    @pytest.fixture
    def analyzer(self):
        return WildfireRiskAnalyzer()

    def test_register_incident(self, analyzer):
        """Test incident registration."""
        incident = FireIncident(
            incident_id="INC_001",
            name="Test Fire",
            location=(-118.25, 34.05),
            start_time="2024-08-15T10:00:00",
            area_hectares=50,
            containment_pct=10,
            cause="lightning",
        )

        result = analyzer.register_incident(incident)

        assert result == "INC_001"
        assert len(analyzer.get_active_incidents()) == 1

    def test_get_active_incidents(self, analyzer):
        """Test getting active incidents."""
        for i in range(3):
            incident = FireIncident(
                incident_id=f"INC_{i}",
                name=f"Fire {i}",
                location=(-118.0, 34.0),
                start_time="2024-08-15",
                area_hectares=10 * (i + 1),
            )
            analyzer.register_incident(incident)

        incidents = analyzer.get_active_incidents()
        assert len(incidents) == 3


class TestEnums:
    """Test suite for enum types."""

    def test_fire_danger_ratings(self):
        """Test fire danger rating enum."""
        ratings = [
            FireDangerRating.LOW,
            FireDangerRating.MODERATE,
            FireDangerRating.HIGH,
            FireDangerRating.VERY_HIGH,
            FireDangerRating.EXTREME,
        ]
        assert len(ratings) == 5

    def test_fuel_types(self):
        """Test fuel type enum."""
        types = [
            FuelType.GRASS,
            FuelType.SHRUB,
            FuelType.TIMBER_UNDERSTORY,
            FuelType.TIMBER_LITTER,
        ]
        assert len(types) == 4


class TestAnisotropicSpread:
    """Wind direction must make spread faster downwind than upwind."""

    @pytest.fixture
    def analyzer(self):
        return WildfireRiskAnalyzer()

    @pytest.fixture
    def field(self):
        ignition = xr.DataArray([[0, 1, 0], [0, 0, 0]], dims=["y", "x"])
        fuel = xr.DataArray([[50.0, 80.0, 60.0], [40.0, 70.0, 50.0]], dims=["y", "x"])
        return ignition, fuel

    def test_downwind_faster_than_upwind(self, analyzer, field):
        ignition, fuel = field
        result = analyzer.predict_fire_spread(
            ignition, fuel, wind_direction=xr.DataArray(90.0)
        )
        downwind = float(result["directional_spread"].sel(direction=90.0).sum())
        upwind = float(result["directional_spread"].sel(direction=270.0).sum())
        assert downwind > upwind

    def test_multipliers_range(self, analyzer, field):
        """Multiplier floor is 1.0, ceiling is 1 + spread_boost."""
        ignition, fuel = field
        result = analyzer.predict_fire_spread(
            ignition, fuel, wind_direction=xr.DataArray(90.0), spread_boost=0.5
        )
        base = float(result["potential_spread"].sum())
        directional = result["directional_spread"].sum(dim=["y", "x"])
        ratios = directional / base
        assert float(ratios.min()) >= 1.0
        assert float(ratios.max()) <= 1.5 + 1e-9

    def test_isotropic_without_wind(self, analyzer, field):
        ignition, fuel = field
        result = analyzer.predict_fire_spread(ignition, fuel)
        assert float(result["directional_spread"].sel(direction=90.0).sum()) == (
            float(result["directional_spread"].sel(direction=270.0).sum())
        )
        assert "spread_probability" in result
        assert "potential_spread" in result

    def test_isotropic_equals_potential_spread(self, analyzer, field):
        """Without wind, directional_spread equals potential_spread in every direction."""
        ignition, fuel = field
        result = analyzer.predict_fire_spread(ignition, fuel)
        for direction in np.arange(0.0, 360.0, 45.0):
            np.testing.assert_allclose(
                result["directional_spread"].sel(direction=direction).values,
                result["potential_spread"].values,
            )
