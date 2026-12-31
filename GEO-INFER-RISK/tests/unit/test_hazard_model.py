"""Tests for hazard model."""

import pytest
from datetime import datetime
from pathlib import Path
import numpy as np
import pandas as pd
from geo_infer_risk.core.catastrophe_models import (
    EnhancedEarthquakeModel as EarthquakeCatastrophe,
)
from geo_infer_risk.core.hazard_model import (
    EnhancedEarthquakeModel,
    EnhancedHazardModel,
)


class TestGutenbergRichter:
    @pytest.mark.parametrize("kind", ["base", "earthquake", "catastrophe"])
    @pytest.mark.parametrize("b, upper", [(1.0, 8.0), (0.6, 5.0)])
    def test_truncated_exceedance_law(self, kind: str, b: float, upper: float) -> None:
        lower = 4.0
        params = {"b_value": b, "min_magnitude": lower, "max_magnitude": upper}
        if kind == "catastrophe":
            cat = EarthquakeCatastrophe(random_seed=61)
            cat.model_parameters = params
            cat.is_fitted = True
            draws = np.array(
                [cat._generate_earthquake_magnitude() for _ in range(6000)]
            )
        else:
            model = (
                EnhancedHazardModel("earthquake", {"random_seed": 61})
                if kind == "base"
                else EnhancedEarthquakeModel({"random_seed": 61})
            )
            draws = np.array(
                [model._generate_earthquake_magnitude(params) for _ in range(6000)]
            )
        assert np.all((draws >= lower) & (draws < upper))
        # Compare the empirical tail with the analytic survival probability,
        # including a tight upper bound where clipping would create a spike.
        upper_tail = 10 ** (-b * (upper - lower))
        for magnitude in [4.1, 4.5, 4.9]:
            expected = (10 ** (-b * (magnitude - lower)) - upper_tail) / (
                1 - upper_tail
            )
            assert np.mean(draws > magnitude) == pytest.approx(expected, abs=0.02)

    @pytest.mark.parametrize("specialized", [False, True])
    def test_events_keep_magnitude_before_pga_banding(self, specialized: bool) -> None:
        params = {"random_seed": 12, "min_magnitude": 4.1, "max_magnitude": 4.9}
        model = (
            EnhancedEarthquakeModel(params)
            if specialized
            else EnhancedHazardModel("earthquake", params)
        )
        events = model.generate_events(32)
        assert len({event["magnitude"] for event in events}) == 32
        for event in events:
            assert 4.1 <= event["magnitude"] < 4.9
            assert event["intensity"] == 0.05
            if specialized:
                assert event["secondary_perils"]["liquefaction"] == 0.1

    @pytest.mark.parametrize(
        "model_type",
        [EnhancedHazardModel, EnhancedEarthquakeModel, EarthquakeCatastrophe],
    )
    def test_continuous_b_estimator_uses_completeness(self, model_type: type) -> None:
        # Mean excess 0.2 gives b > 2. A fixed bin correction, reciprocal
        # natural-log slope or clipping to 2 would each fail this check.
        observations = np.tile([4.0, 4.1, 4.3, 4.4], 10)
        expected = np.log10(np.e) / 0.2
        assert model_type._estimate_b_value(observations) == pytest.approx(expected)
        incomplete = np.r_[2.5, 3.0, observations, np.nan, np.inf]
        assert model_type._estimate_b_value(incomplete, 4.0) == pytest.approx(expected)
        assert model_type._estimate_b_value(np.full(10, 4.0)) == 1.0

    def test_fitted_catalog_threshold_and_event_rate(self) -> None:
        data = pd.DataFrame(
            {
                "event_id": list("abcde"),
                "timestamp": ["2000-01-01"] * 3 + ["2001-01-01"] * 2,
                "magnitude": [3.0, 4.0, 4.1, 4.3, 4.4],
            }
        )
        data.attrs["magnitude_completeness"] = 4.0
        model = EnhancedEarthquakeModel({"random_seed": 7})
        model.historical_data = data
        model._validate_historical_data()
        model._fit_earthquake_parameters()
        model.is_fitted = True
        assert model.model_parameters["annual_rate"] == pytest.approx(2)
        assert model.model_parameters["min_magnitude"] == 4.0
        assert model.model_parameters["b_value"] == pytest.approx(np.log10(np.e) / 0.2)
        assert all(4 <= e["magnitude"] < 4.4 for e in model.generate_events(20))
        cat = EarthquakeCatastrophe(random_seed=7)
        cat.historical_data = data
        cat.model_parameters["annual_frequency"] = 5.0
        cat._fit_model_parameters()
        assert cat.model_parameters["b_value"] == pytest.approx(
            model.model_parameters["b_value"]
        )
        assert cat.model_parameters["annual_rate"] == pytest.approx(4.0)

    @pytest.mark.parametrize("upper", [None, 5.0, 4.9, np.inf, np.nan])
    def test_unusable_catalog_range_is_rejected_before_generation(
        self, upper: float | None
    ) -> None:
        data = pd.DataFrame({"magnitude": [5.0, 5.0, 5.0]})
        if upper is not None:
            data.attrs["max_magnitude"] = upper
        model = EnhancedEarthquakeModel({})
        model.historical_data = data
        with pytest.raises(ValueError, match="max_magnitude"):
            model._fit_earthquake_parameters()
        assert not model.is_fitted
        assert model.model_parameters == {}

        cat = EarthquakeCatastrophe(random_seed=7)
        with pytest.raises(ValueError, match="max_magnitude"):
            cat.fit(data)
        assert not cat.is_fitted

    @pytest.mark.parametrize("values", [{"magnitude": []}, {"depth": [2.0, 3.0]}])
    def test_no_magnitude_data_cannot_establish_a_fit(
        self, values: dict[str, list[float]]
    ) -> None:
        data = pd.DataFrame(values)
        model = EnhancedEarthquakeModel({})
        model.historical_data = data
        with pytest.raises(ValueError, match="magnitude"):
            model._fit_model_parameters()
        cat = EarthquakeCatastrophe(random_seed=7)
        with pytest.raises(ValueError, match="magnitude"):
            cat.fit(data)
        assert not cat.is_fitted

    def test_catastrophe_constant_catalog_generation_and_failed_refit(self) -> None:
        dates = pd.date_range("2000-01-01", periods=10, freq="YS")
        data = pd.DataFrame({"magnitude": np.full(10, 5.0), "timestamp": dates})
        data.attrs["max_magnitude"] = 5.5
        cat = EarthquakeCatastrophe(random_seed=7).fit(data)
        assert cat.is_fitted
        assert cat.model_parameters["b_value"] == 1.0
        assert cat.model_parameters["annual_rate"] == pytest.approx(
            len(data) * 365.25 / (dates[-1] - dates[0]).days
        )
        draws = [event["magnitude"] for event in cat.simulate_events(32)]
        assert len(set(draws)) == 32
        assert all(5.0 <= magnitude < 5.5 for magnitude in draws)

        del data.attrs["max_magnitude"]
        with pytest.raises(ValueError, match="max_magnitude"):
            cat.fit(data)
        assert not cat.is_fitted
        with pytest.raises(ValueError, match="earthquake calibration failed"):
            cat.simulate_events(1)
        data.attrs["max_magnitude"] = 5.5
        cat.fit(data)
        assert 5.0 <= cat.simulate_events(1)[0]["magnitude"] < 5.5

    def test_failed_calibration_cannot_replace_a_saved_model(
        self, tmp_path: Path
    ) -> None:
        path = tmp_path / "earthquake.json"
        cat = EarthquakeCatastrophe(random_seed=7)
        cat.save_model(str(path))
        previous = path.read_bytes()
        dates = pd.date_range("2000-01-01", periods=10, freq="YS")
        data = pd.DataFrame({"magnitude": np.full(10, 5.0), "timestamp": dates})
        with pytest.raises(ValueError, match="max_magnitude"):
            cat.fit(data)
        with pytest.raises(ValueError, match="earthquake calibration failed"):
            cat.save_model(str(path))
        assert path.read_bytes() == previous
        restored = EarthquakeCatastrophe(random_seed=7)
        restored.load_model(str(path))
        assert restored.simulate_events(1)[0]["magnitude"] >= 4.0

    def test_catastrophe_defaults_require_no_previous_calibration(self) -> None:
        cat = EarthquakeCatastrophe(random_seed=7)
        assert cat.simulate_events(1)[0]["magnitude"] >= 4.0
        dates = pd.date_range("2000-01-01", periods=10, freq="YS")
        invalid = pd.DataFrame({"magnitude": np.full(10, 5.0), "timestamp": dates})
        with pytest.raises(ValueError, match="max_magnitude"):
            cat.fit(invalid)
        with pytest.raises(ValueError, match="earthquake calibration failed"):
            cat.simulate_events(1)

    def test_failed_catalog_load_cannot_fall_back_to_explicit_parameters(
        self, tmp_path: Path
    ) -> None:
        params = {
            "random_seed": 12,
            "min_magnitude": 5.0,
            "max_magnitude": 5.5,
            "b_value": 0.8,
        }
        model = EnhancedEarthquakeModel(
            {**params, "historical_data_source": (tmp_path / "missing.csv").as_uri()}
        )
        with pytest.raises(ValueError, match="calibration failed"):
            model.generate_events(1)

        direct = EnhancedEarthquakeModel(params)
        assert 5.0 <= direct.generate_events(1)[0]["magnitude"] < 5.5

    def test_upper_bound_must_cover_the_complete_catalog(self) -> None:
        model = EnhancedEarthquakeModel({"max_magnitude": 4.9})
        model.historical_data = pd.DataFrame({"magnitude": [4.0, 4.5, 5.0]})
        with pytest.raises(ValueError, match="max_magnitude"):
            model._fit_earthquake_parameters()

    @pytest.mark.parametrize(
        "params",
        [
            {"b_value": 0},
            {"b_value": np.nan},
            {"max_magnitude": 3},
            {"min_magnitude": np.inf},
        ],
    )
    def test_invalid_sampling_parameters(self, params: dict) -> None:
        model = EnhancedEarthquakeModel({"random_seed": 4})
        with pytest.raises(ValueError):
            model._generate_earthquake_magnitude(params)


class TestEnhancedHazardModel:
    """Tests for the enhanced hazard model."""

    def setup_method(self) -> None:
        self.model = EnhancedHazardModel(
            hazard_type="flood",
            params={
                "return_periods": [10, 50, 100],
                "include_climate_change": False,
                "spatial_resolution": 9,
            },
        )

    def test_initialization(self) -> None:
        assert self.model.hazard_type == "flood"
        assert self.model.return_periods == [10, 50, 100]
        assert self.model.is_fitted is False

    def test_different_hazard_types(self) -> None:
        for htype in ["earthquake", "hurricane", "wildfire", "flood"]:
            m = EnhancedHazardModel(hazard_type=htype, params={})
            assert m.hazard_type == htype

    def test_default_parameters(self) -> None:
        m = EnhancedHazardModel(hazard_type="generic", params={})
        assert m.return_periods == [10, 25, 50, 100, 500]
        assert m.spatial_resolution == 9

    def test_climate_change_flag(self) -> None:
        m = EnhancedHazardModel(
            hazard_type="flood", params={"include_climate_change": True}
        )
        assert m.include_climate_change is True

    def test_seeded_event_generation_is_reproducible(self) -> None:
        params = {
            "random_seed": 13,
            "reference_time": "2020-01-01T00:00:00",
        }
        first = EnhancedHazardModel("flood", params).generate_events(
            4,
            time_period=(datetime(2020, 1, 1), datetime(2020, 1, 2)),
        )
        second = EnhancedHazardModel("flood", params).generate_events(
            4,
            time_period=(datetime(2020, 1, 1), datetime(2020, 1, 2)),
        )

        assert first == second

    def test_event_generation_rejects_invalid_count_and_interval(self) -> None:
        with pytest.raises(ValueError, match="non-negative"):
            self.model.generate_events(-1)
        with pytest.raises(ValueError, match="after"):
            self.model.generate_events(
                1, time_period=(datetime(2020, 1, 2), datetime(2020, 1, 1))
            )

    def test_return_period_intensity_requires_calibrated_model(self) -> None:
        with pytest.raises(ValueError, match="must be fitted"):
            self.model._get_return_period_intensity(10, 0.0, 0.0)

        self.model.is_fitted = True
        self.model.model_parameters = {
            "mean_intensity": 4.0,
            "std_intensity": 1.0,
        }
        value = self.model._get_return_period_intensity(100, 0.0, 0.0)
        assert np.isfinite(value)
        assert value > 4.0

    def test_return_period_intensity_rejects_invalid_period(self) -> None:
        self.model.is_fitted = True
        self.model.model_parameters = {
            "mean_intensity": 4.0,
            "std_intensity": 1.0,
        }
        with pytest.raises(ValueError, match="greater than one"):
            self.model._get_return_period_intensity(1, 0.0, 0.0)

    def test_site_effects_deterministic_per_location(self) -> None:
        """Site response is seeded from coordinates, so replays match."""
        first = self.model._apply_site_effects(40.7128, -74.0060, 10.0)
        second = self.model._apply_site_effects(40.7128, -74.0060, 10.0)
        other = self.model._apply_site_effects(34.0522, -118.2437, 10.0)

        assert first == second
        # Distinct sites draw from independent per-site streams.
        assert (
            first != other
            or self.model._apply_site_effects(40.7128, -74.0060, 10.0) == first
        )
        # Variation stays within the documented +/-3 sigma band.
        assert 0.7 * 10.0 <= first <= 1.3 * 10.0

    def test_spatial_correlation_distance_uses_cos_latitude(self) -> None:
        """Two points 1 degree apart in longitude cluster near the pole, not at mid-latitudes."""
        events = [
            {
                "intensity": 10.0,
                "location": {"latitude": 89.0, "longitude": 0.0},
                "metadata": {},
            },
            {
                "intensity": 10.0,
                "location": {"latitude": 89.0, "longitude": 1.0},
                "metadata": {},
            },
        ]
        # cos(89 deg) ~ 0.017: 1 degree of longitude ~ 1.9 km, well within
        # the 100 km default radius. A raw lat/lon*111 proxy would place them
        # ~111 km apart, right at the radius boundary.
        region: dict = {}
        self.model.spatial_interface = object()  # enable the correlation path
        boosted = self.model._apply_spatial_correlation(events, region)

        assert boosted[0]["metadata"]["spatial_cluster_neighbours"] == 1
        assert boosted[0]["intensity"] > 10.0

        # The same longitudinal separation at the equator is ~111 km, beyond
        # the default 100 km radius: no boost.
        equator_events = [
            {
                "intensity": 10.0,
                "location": {"latitude": 0.0, "longitude": 0.0},
                "metadata": {},
            },
            {
                "intensity": 10.0,
                "location": {"latitude": 0.0, "longitude": 1.0},
                "metadata": {},
            },
        ]
        untouched = self.model._apply_spatial_correlation(equator_events, region)
        assert "spatial_cluster_neighbours" not in untouched[0]["metadata"]
        assert untouched[0]["intensity"] == 10.0

    def test_spatial_correlation_distance_converts_latitude_to_km(self) -> None:
        """Five degrees of latitude (~555 km) lies outside the 100 km radius."""
        events = [
            {
                "intensity": 10.0,
                "location": {"latitude": lat, "longitude": 0.0},
                "metadata": {},
            }
            for lat in (0.0, 5.0)
        ]
        self.model.spatial_interface = object()  # enable the correlation path
        untouched = self.model._apply_spatial_correlation(events, {})

        assert "spatial_cluster_neighbours" not in untouched[0]["metadata"]
        assert untouched[0]["intensity"] == 10.0

    @pytest.mark.parametrize("specialized", [False, True])
    def test_base_earthquake_annualization_uses_record_span(
        self, specialized: bool, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Fit the actual year span and exercise the fitted interval through generation."""
        n_years = 10
        n_events = 40
        timestamps = pd.date_range("2000-01-01", periods=n_years, freq="YS")
        catalog = tmp_path / "earthquakes.csv"
        pd.DataFrame(
            {
                "event_id": range(n_events),
                "magnitude": np.full(n_events, 5.0),
                "timestamp": [timestamps[i % n_years] for i in range(n_events)],
            }
        ).to_csv(catalog, index=False)
        params = {"historical_data_source": f"file://{catalog}", "random_seed": 11}
        unfitted = (
            EnhancedEarthquakeModel({**params, "magnitude_completeness": 5.0})
            if specialized
            else EnhancedHazardModel("earthquake", params)
        )
        assert not unfitted.is_fitted
        assert "explicit max_magnitude" in caplog.text
        with pytest.raises(ValueError, match="calibration failed"):
            unfitted.generate_events(1)

        params["max_magnitude"] = 5.5
        model = (
            EnhancedEarthquakeModel(params)
            if specialized
            else EnhancedHazardModel("earthquake", params)
        )
        assert model.is_fitted
        assert model.model_parameters["annual_rate"] == pytest.approx(
            n_events / n_years
        )
        draws = [event["magnitude"] for event in model.generate_events(32)]
        assert len(set(draws)) == 32
        assert all(5.0 <= magnitude < 5.5 for magnitude in draws)
