#!/usr/bin/env python3
"""
Tests for GEO-INFER-PLACE InteractiveVisualizationEngine.

Validates engine initialization, layer group creation,
dashboard generation, and monitoring site data generation.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from geo_infer_place.core.api_clients import CaliforniaAPIManager
from geo_infer_place.core.visualization_engine import InteractiveVisualizationEngine
from geo_infer_place.locations.del_norte_county.fire_risk_assessor import (
    FireRiskAssessor,
)
from geo_infer_place.utils.integration import _NOAAWrapper


@pytest.fixture
def location_config():
    """Minimal location config for testing."""
    return {
        "location": {
            "name": "Del Norte County",
            "bounds": {
                "north": 42.006,
                "south": 41.458,
                "east": -123.536,
                "west": -124.408,
            },
        }
    }


@pytest.fixture
def engine(location_config, tmp_path):
    """Create a visualization engine pointing at a temp output dir."""
    return InteractiveVisualizationEngine(
        location_config=location_config,
        output_dir=tmp_path,
        h3_resolution=8,
    )


class TestEngineInitialization:
    """Test viz engine init and configuration."""

    def test_creates_output_dir(self, engine, tmp_path):
        assert tmp_path.exists()

    def test_center_coordinates(self, engine):
        # Center of (42.006+41.458)/2 ≈ 41.732
        assert abs(engine.center_lat - 41.732) < 0.01
        assert abs(engine.center_lon - (-123.972)) < 0.01

    def test_h3_resolution(self, engine):
        assert engine.h3_resolution == 8


class TestLayerGroups:
    """Test layer group creation."""

    def test_creates_expected_groups(self, engine):
        groups = engine._create_layer_groups()
        expected = {
            "h3_grid",
            "forest_health",
            "coastal_resilience",
            "fire_risk",
            "community_development",
            "integration",
        }
        assert set(groups.keys()) == expected


class TestMonitoringSites:
    """Test data-driven monitoring site generators."""

    def test_forest_sites_without_data(self, engine):
        """Without observations, no forest sites are rendered."""
        sites = engine._generate_forest_monitoring_sites()
        assert sites == []

    def test_forest_sites_from_data(self, engine):
        """With forest analysis data, extracts real plots."""
        data = {
            "data_acquisition": {
                "data_sources": {
                    "forest_inventory": {
                        "forest_plots": [
                            {
                                "plot_id": "P01",
                                "lat": 41.75,
                                "lon": -124.1,
                                "canopy_cover_percent": 80,
                                "health_rating": "Good",
                            },
                            {
                                "plot_id": "P02",
                                "lat": 41.80,
                                "lon": -124.0,
                                "ndvi": 0.72,
                                "health_rating": "Excellent",
                            },
                        ]
                    }
                }
            }
        }
        sites = engine._generate_forest_monitoring_sites(data)
        assert len(sites) == 2
        assert sites[0]["site_id"] == "P01"
        assert sites[1]["health_index"] == 0.9  # Excellent

    def test_coastal_sites_without_data(self, engine):
        """Without observations, no coastal sites are rendered."""
        sites = engine._generate_coastal_monitoring_sites()
        assert sites == []

    def test_fire_sites_without_data(self, engine):
        """Without observations, no fire sites are rendered."""
        sites = engine._generate_fire_monitoring_sites()
        assert sites == []

    def test_community_facilities(self, engine):
        """Returns real verified Del Norte County facilities."""
        facilities = engine._generate_community_facilities()
        assert len(facilities) >= 8
        types = {f["type"] for f in facilities}
        assert "healthcare" in types
        assert "education" in types
        # Verify real facility name
        names = {f["name"] for f in facilities}
        assert "Sutter Coast Hospital" in names

    def test_h3_integration_grid_without_domain_data(self, engine):
        """H3 integration has no cells without domain observations."""
        grid = engine._generate_h3_integration_grid({})
        assert grid == {}


class TestDashboardGeneration:
    """Test comprehensive dashboard generation."""

    def test_generates_html_file(self, engine, tmp_path):
        """Dashboard generation should produce an HTML file."""
        analysis_results = {
            "domain_results": {
                "forest_health": {"ndvi_mean": 0.65},
                "coastal_resilience": {"vulnerability": 0.4},
                "fire_risk": {"risk_score": 0.55},
            }
        }
        path = engine.create_comprehensive_dashboard(analysis_results)
        assert Path(path).exists()
        assert path.endswith(".html")
        # File should have real content
        assert Path(path).stat().st_size > 1000
        manifest = Path(path).with_suffix(".manifest.json")
        assert manifest.exists()
        receipt = manifest.read_text(encoding="utf-8")
        assert '"h3_version": "4.5.0"' in receipt
        assert '"nonempty_html": true' in receipt

    def test_dashboard_labels_legacy_fire_weather_field_as_snapshot_proxy(self, engine):
        fire_risk = {
            "fire_weather": {
                "weather_records": [
                    {
                        "station_id": "KCEC",
                        "lat": 41.78,
                        "lon": -124.24,
                        "fire_weather_index": 47.0,
                    }
                ]
            }
        }

        path = Path(
            engine.create_comprehensive_dashboard(
                {"domain_results": {"fire_risk": fire_risk}}
            )
        )
        html = path.read_text(encoding="utf-8")

        assert "Fire weather proxy (snapshot-based):</b></td><td>47.0" in html
        assert "Fire Weather Index:" not in html
        assert "Fuel Moisture:" not in html
        assert "Suppression Distance:" not in html

    @pytest.mark.parametrize(
        ("geometry", "mapped"),
        [
            ({"type": "Point", "coordinates": [-124.24, 41.78]}, True),
            (None, False),
            ({"type": "Point", "coordinates": [41.78, -124.24]}, False),
        ],
    )
    def test_dashboard_maps_del_norte_noaa_measurement_only_with_coordinates(
        self, engine, location_config, tmp_path, monkeypatch, geometry, mapped
    ):
        manager = CaliforniaAPIManager()
        wrapper = _NOAAWrapper(manager, cache_dir=tmp_path / "weather-cache")
        fetch = Mock(
            return_value={
                "geometry": geometry,
                "properties": {
                    "timestamp": "2026-01-25T16:00:00+00:00",
                    "temperature": {"value": 25.0},
                    "relativeHumidity": {"value": 40.0},
                    "windSpeed": {"value": 36.0, "unitCode": "wmoUnit:km_h-1"},
                },
            }
        )
        monkeypatch.setattr(manager.noaa, "fetch_weather_observations", fetch)
        integrator = SimpleNamespace(
            noaa_client=wrapper,
            calfire_client=SimpleNamespace(get_fire_perimeters=Mock(return_value={})),
        )
        assessor = FireRiskAssessor(location_config, integrator, None, tmp_path)
        monkeypatch.setattr(assessor, "_load_fuel_moisture_data", lambda: {})

        acquisition = assessor._acquire_fire_data(None)
        fire_risk = {"data_acquisition": acquisition}
        sites = engine._generate_fire_monitoring_sites(fire_risk)
        if mapped:
            assert len(sites) == 1
            assert (sites[0]["lon"], sites[0]["lat"]) == (-124.24, 41.78)
        else:
            assert sites == []
        path = Path(
            engine.create_comprehensive_dashboard(
                {"domain_results": {"fire_risk": fire_risk}}
            )
        )
        html = path.read_text(encoding="utf-8")
        assert (
            "Fire weather proxy (snapshot-based):</b></td><td>48.2" in html
        ) == mapped
        assert "Fuel Moisture:" not in html
        assert "Suppression Distance:" not in html
        fetch.assert_called_once_with("KCEC")

    @pytest.mark.parametrize(
        ("unit", "speed", "expected"),
        [
            ("wmoUnit:m_s-1", 10.0, 36.0),
            ("wmoUnit:km_h-1", 36.0, 36.0),
            ("wmoUnit:kn", 10.0, 18.52),
            ("wmoUnit:mi_h-1", 10.0, 16.09344),
            (None, 0.0, 0.0),
            (None, 12.0, None),
            ("unexpected", 12.0, None),
            ("wmoUnit:m_s-1", -1.0, None),
        ],
    )
    def test_weather_wrapper_preserves_and_normalizes_wind(
        self, tmp_path, monkeypatch, unit, speed, expected
    ):
        manager = CaliforniaAPIManager()
        wrapper = _NOAAWrapper(manager, cache_dir=tmp_path / "weather-cache")
        fetch = Mock(
            return_value={
                "properties": {"windSpeed": {"value": speed, "unitCode": unit}}
            }
        )
        monkeypatch.setattr(manager.noaa, "fetch_weather_observations", fetch)
        observed = wrapper.get_weather_data()
        assert observed["wind_speed"] == speed
        assert observed["wind_speed_unit"] == unit
        if expected is None:
            assert observed["wind_speed_kmh"] is None
        else:
            assert observed["wind_speed_kmh"] == pytest.approx(expected)
        assert wrapper.get_weather_data() == observed
        fetch.assert_called_once_with("KCEC")

    def test_unusable_wind_does_not_generate_a_fire_weather_score(
        self, location_config, tmp_path
    ):
        integrator = SimpleNamespace(
            noaa_client=SimpleNamespace(
                get_weather_data=Mock(
                    return_value={
                        "success": True,
                        "temperature": 20.0,
                        "humidity": 40.0,
                        "timestamp": "2026-01-01T12:00:00",
                        "wind_speed": 10.0,
                        "wind_speed_unit": "unexpected",
                        "wind_speed_kmh": None,
                    }
                )
            ),
            calfire_client=SimpleNamespace(get_fire_perimeters=Mock(return_value={})),
        )
        assessor = FireRiskAssessor(location_config, integrator, None, tmp_path)
        with pytest.raises(RuntimeError, match="wind speed or unit"):
            assessor._acquire_fire_data(None)

    def test_dashboard_receipt_is_deterministic_with_explicit_metadata(self, engine):
        """Explicit run metadata produces a stable, auditable artifact pair."""
        path = Path(
            engine.create_comprehensive_dashboard(
                {"domain_results": {}},
                {
                    "output_name": "deterministic.html",
                    "generated_at": "2026-07-30T00:00:00Z",
                },
            )
        )
        receipt = path.with_suffix(".manifest.json").read_text(encoding="utf-8")
        assert path.name == "deterministic.html"
        assert '"generated_at": "2026-07-30T00:00:00Z"' in receipt
        assert '"path": "deterministic.html"' in receipt


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
