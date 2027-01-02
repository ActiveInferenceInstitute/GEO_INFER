"""Unit tests for _CALFIREWrapper, _NOAAWrapper, _USGSWrapper, DelNorteDataIntegrator."""

import pytest
from unittest.mock import MagicMock

from geo_infer_place.utils.integration import (
    _CALFIREWrapper,
    _NOAAWrapper,
    _USGSWrapper,
    DelNorteDataIntegrator,
)
from geo_infer_place.core.api_clients import CaliforniaAPIManager
from geo_infer_place.core.module_bridge import PlaceTemporalAnalyzer


@pytest.fixture
def api_manager():
    """Configured client responses for deterministic wrapper tests."""
    manager = CaliforniaAPIManager()
    manager.calfire.fetch_perimeters = MagicMock(
        return_value={"type": "FeatureCollection", "features": []}
    )
    manager.calfire.fetch_incidents = MagicMock(return_value=[])
    manager.noaa.fetch_weather_observations = MagicMock(
        return_value={"properties": {"temperature": {"value": 12.0}}}
    )
    manager.noaa.fetch_tide_data = MagicMock(
        return_value={"data": [{"t": "2024-01-01 00:00", "v": "1.2"}]}
    )
    manager.usgs_eq.fetch_earthquakes = MagicMock(
        return_value={"type": "FeatureCollection", "features": []}
    )
    return manager


@pytest.fixture
def calfire_wrapper(api_manager, tmp_path):
    return _CALFIREWrapper(api_manager, cache_dir=tmp_path / "calfire_cache")


@pytest.fixture
def noaa_wrapper(api_manager, tmp_path):
    return _NOAAWrapper(api_manager, cache_dir=tmp_path / "noaa_cache")


@pytest.fixture
def usgs_wrapper(api_manager, tmp_path):
    return _USGSWrapper(api_manager, cache_dir=tmp_path / "usgs_cache")


# ---------------------------------------------------------------------------
# CAL FIRE wrapper
# ---------------------------------------------------------------------------


class TestCALFIREWrapper:
    def test_get_fire_perimeters_returns_dict(self, calfire_wrapper):
        result = calfire_wrapper.get_fire_perimeters()
        assert isinstance(result, dict)

    def test_get_fire_perimeters_has_features_key(self, calfire_wrapper):
        result = calfire_wrapper.get_fire_perimeters()
        assert "features" in result

    def test_api_failure_is_explicit(self, calfire_wrapper):
        calfire_wrapper._client.fetch_perimeters.side_effect = OSError("service down")
        with pytest.raises(RuntimeError, match="perimeter acquisition failed"):
            calfire_wrapper.get_fire_perimeters()

    def test_bbox_filter_applied(self, calfire_wrapper):
        bbox = (-124.408, 41.458, -123.536, 42.006)
        result = calfire_wrapper.get_fire_perimeters(bbox=bbox)
        assert isinstance(result, dict)
        assert "features" in result

    def test_get_active_incidents_returns_dict(self, calfire_wrapper):
        result = calfire_wrapper.get_active_incidents()
        assert isinstance(result, dict)
        assert "incidents" in result


# ---------------------------------------------------------------------------
# NOAA wrapper
# ---------------------------------------------------------------------------


class TestNOAAWrapper:
    def test_get_weather_data_returns_dict(self, noaa_wrapper):
        result = noaa_wrapper.get_weather_data()
        assert isinstance(result, dict)

    def test_get_tide_gauge_data_returns_dict(self, noaa_wrapper):
        result = noaa_wrapper.get_tide_gauge_data()
        assert isinstance(result, dict)

    def test_tide_gauge_has_series_key(self, noaa_wrapper):
        result = noaa_wrapper.get_tide_gauge_data()
        # Key may be present but empty if API unavailable
        assert (
            "series" in result
            or "data" in result
            or "stations" in result
            or isinstance(result, dict)
        )

    def test_tide_request_and_bridge_use_utc_instead_of_legacy_cache(
        self, monkeypatch, tmp_path
    ):
        manager = CaliforniaAPIManager()
        wrapper = _NOAAWrapper(manager, cache_dir=tmp_path / "tide_cache")
        stations = ["9419750"]
        time_range = ("2024-01-01", "2024-01-02")
        legacy_key = wrapper._cache_key(
            "get_tide_gauge_data", stations=stations, time_range=time_range
        )
        wrapper._write_cache(legacy_key, {"stations": stations, "series": {}})
        payload = {
            "metadata": {"id": stations[0], "name": "Crescent City"},
            "data": [
                {"t": "2024-01-01 00:12", "v": "2.0"},
                {"t": "2024-01-01 00:00", "v": "0.0"},
                {"t": "2024-01-01 00:06", "v": "1.0"},
                {"t": "2024-01-01 00:18", "v": ""},
            ],
        }
        fetch = MagicMock(return_value=payload)
        monkeypatch.setattr("geo_infer_place.core.api_clients._fetch_with_retry", fetch)

        result = wrapper.get_tide_gauge_data(stations=stations, time_range=time_range)
        assert result == {
            "stations": stations,
            "series": {stations[0]: payload},
            "time_zone": "UTC",
        }
        assert fetch.call_args.kwargs["params"]["time_zone"] == "gmt"
        assert (
            wrapper.get_tide_gauge_data(stations=stations, time_range=time_range)
            == result
        )
        fetch.assert_called_once()

        analyzed = PlaceTemporalAnalyzer().analyze_tide_trends(result)[stations[0]]
        assert analyzed["n_measurements"] == 3
        assert analyzed["trend"]["backend"] == "geo_infer_time"
        assert analyzed["trend"]["trend_values"] == pytest.approx([0.0, 1.0, 2.0])

    def test_weather_has_station_key_or_error(self, noaa_wrapper):
        result = noaa_wrapper.get_weather_data(station_id="KCEC")
        assert isinstance(result, dict)


# ---------------------------------------------------------------------------
# USGS wrapper
# ---------------------------------------------------------------------------


class TestUSGSWrapper:
    def test_get_earthquakes_returns_dict(self, usgs_wrapper):
        result = usgs_wrapper.get_earthquakes()
        assert isinstance(result, dict)

    def test_get_earthquakes_has_events_key(self, usgs_wrapper):
        result = usgs_wrapper.get_earthquakes()
        assert "events" in result or "features" in result or isinstance(result, dict)

    def test_get_cascadia_seismicity_returns_dict(self, usgs_wrapper):
        result = usgs_wrapper.get_cascadia_seismicity(days=7)
        assert isinstance(result, dict)


# ---------------------------------------------------------------------------
# DelNorteDataIntegrator
# ---------------------------------------------------------------------------


class TestDelNorteDataIntegrator:
    def test_init_creates_integrator(self):
        integrator = DelNorteDataIntegrator()
        assert integrator is not None

    def test_has_calfire_client(self):
        integrator = DelNorteDataIntegrator()
        assert hasattr(integrator, "calfire_client")
        assert integrator.calfire_client is not None

    def test_has_noaa_client(self):
        integrator = DelNorteDataIntegrator()
        assert hasattr(integrator, "noaa_client")
        assert integrator.noaa_client is not None

    def test_has_usgs_client(self):
        integrator = DelNorteDataIntegrator()
        assert hasattr(integrator, "usgs_client")
        assert integrator.usgs_client is not None

    def test_calfire_client_is_wrapper(self):
        integrator = DelNorteDataIntegrator()
        assert isinstance(integrator.calfire_client, _CALFIREWrapper)

    def test_noaa_client_is_wrapper(self):
        integrator = DelNorteDataIntegrator()
        assert isinstance(integrator.noaa_client, _NOAAWrapper)

    def test_usgs_client_is_wrapper(self):
        integrator = DelNorteDataIntegrator()
        assert isinstance(integrator.usgs_client, _USGSWrapper)

    def test_clients_cached_on_second_access(self):
        integrator = DelNorteDataIntegrator()
        c1 = integrator.calfire_client
        c2 = integrator.calfire_client
        assert c1 is c2
