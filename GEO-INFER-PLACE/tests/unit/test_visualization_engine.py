#!/usr/bin/env python3
"""
Tests for GEO-INFER-PLACE InteractiveVisualizationEngine.

Validates engine initialization, layer group creation,
dashboard generation, and monitoring site data generation.
"""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import h3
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
        assert sites[0]["canopy_cover_percent"] == 80
        assert "ndvi" not in sites[0]
        assert sites[1]["health_rating"] == "Excellent"
        assert sites[1]["ndvi"] == 0.72
        assert "canopy_cover_percent" not in sites[1]
        for site in sites:
            assert (
                not {"health_index", "tree_density", "species_diversity", "last_survey"}
                & site.keys()
            )

    def test_forest_sites_preserve_zeros_and_use_h3_for_missing_coordinates(
        self, engine
    ):
        cell = "88281caaabfffff"
        data = {
            "forest_inventory": {
                "forest_plots": [
                    {"plot_id": "centroid", "h3_cell": cell, "health_rating": ""},
                    {
                        "plot_id": "zero",
                        "lat": 41.75,
                        "lon": -124.1,
                        "health_index": 0,
                        "ndvi": 0,
                    },
                    {"plot_id": "invalid", "lat": 91, "lon": -124.1},
                    {"plot_id": "missing", "lat": 41.75},
                    {"plot_id": "invalid-cell", "h3_cell": "invalid"},
                ]
            }
        }
        sites = engine._generate_forest_monitoring_sites(data)
        assert [site["site_id"] for site in sites] == ["centroid", "zero"]
        centroid, measured = sites
        assert (centroid["lat"], centroid["lon"]) == pytest.approx(
            h3.cell_to_latlng(cell)
        )
        assert not centroid.get("health_rating")
        assert "health_index" not in centroid
        assert "ndvi" not in centroid
        assert measured["health_index"] == 0
        assert measured["ndvi"] == 0

        path = engine.create_comprehensive_dashboard(
            {"domain_results": {"forest_health": data}}
        )
        html = Path(path).read_text(encoding="utf-8")
        assert "H3 centroid" in html
        assert "Health Index:</b></td><td>0.00" in html
        assert "NDVI:</b></td><td>0.000" in html
        assert "Health Rating:" not in html
        assert "Last Survey:" not in html

    def test_coastal_sites_without_data(self, engine):
        """Without observations, no coastal sites are rendered."""
        sites = engine._generate_coastal_monitoring_sites()
        assert sites == []

    def test_fire_sites_without_data(self, engine):
        """Without observations, no fire sites are rendered."""
        sites = engine._generate_fire_monitoring_sites()
        assert sites == []

    def test_community_facilities_without_supplied_data(self, engine):
        assert engine._generate_community_facilities() == []
        assert engine._generate_community_facilities({}) == []
        assert engine._generate_community_facilities({"facilities": []}) == []

    def test_community_facilities_map_only_valid_supplied_records(self, engine):
        minimal = {
            "name": "Example Clinic",
            "type": "healthcare",
            "lat": 41.7,
            "lon": -124.2,
        }
        complete = {
            **minimal,
            "name": "Example School",
            "type": "education",
            "capacity": 0,
            "service_area": 1.5,
            "accessibility": "Step-free",
        }
        data = {
            "facilities": [
                minimal,
                complete,
                {"name": "Missing coordinate", "type": "community", "lat": 41.7},
                {**minimal, "name": "String coordinate", "lat": "41.7"},
                {**minimal, "name": "Out of range coordinate", "lon": 181},
            ]
        }
        facilities = engine._generate_community_facilities(data)
        assert [facility["name"] for facility in facilities] == [
            "Example Clinic",
            "Example School",
        ]
        assert not {"capacity", "service_area", "accessibility"} & facilities[0].keys()
        assert facilities[1]["capacity"] == 0
        assert facilities[1]["service_area"] == 1.5
        assert facilities[1]["accessibility"] == "Step-free"

        path = engine.create_comprehensive_dashboard(
            {"domain_results": {"community_development": data}}
        )
        html = Path(path).read_text(encoding="utf-8")
        assert "Example Clinic" in html
        assert "Example School" in html
        assert "Capacity:</b></td><td>0" in html
        assert "Step-free" in html
        assert "Missing coordinate" not in html
        assert "String coordinate" not in html
        assert "Out of range coordinate" not in html
        assert "Sutter Coast Hospital" not in html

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


class TestObservationCoverage:
    """Separate delivered measurements, geographic support, and derived scores."""

    def test_crescent_city_sources_match_preliminary_map_counts(self, engine):
        """Replay the retained CO-OPS series without inferring a local offset."""
        archive = (
            Path(__file__).resolve().parents[2]
            / "locations/del_norte_county/del_norte_dashboard"
        )
        result = json.loads(
            (archive / "coastal_resilience_analysis_20260125_162113.json").read_bytes()
        )
        raw = (archive / "tide_levels_20260125_162113.json").read_bytes()
        assert (
            hashlib.sha256(raw).hexdigest()
            == "454c071844295fa9329e815c93e6b1c2be37cf14bd1e7ca4c4741b32fa768a02"
        )
        gauges = result["data_acquisition"]["data_sources"]["tide_gauges"]
        assert gauges["series"]["9419750"]["data"] == json.loads(raw)["observations"]
        data = {"tide_gauges": gauges}
        (site,) = engine._generate_coastal_monitoring_sites(data)
        assert site == {
            "lat": 41.7456,
            "lon": -124.1844,
            "site_id": "9419750",
            "gauge": "Crescent City",
            "readings": 1603,
            "preliminary": 1603,
            "first": "2026-01-19 00:00",
            "last": "2026-01-25 16:12",
            "time_zone": "unspecified",
        }
        path = engine.create_comprehensive_dashboard(
            {"domain_results": {"coastal_resilience": data}}
        )
        html = Path(path).read_text(encoding="utf-8")
        assert "Crescent City" in html
        assert "Preliminary (p):</b></td><td>1603" in html
        assert "Time zone:</b></td><td>unspecified" in html
        assert "Vulnerability:" not in html
        assert "Sea Level Trend:" not in html

    def test_gauges_require_matching_station_and_observations(self, engine):
        gauges = {"stations": ["x"], "time_zone": "UTC"}
        data = {"data_acquisition": {"data_sources": {"tide_gauges": gauges}}}
        assert not engine._generate_coastal_monitoring_sites(data)
        row = {"t": "2026-01-01 00:00", "v": "0", "q": "v"}
        station = {
            "metadata": {"id": "y", "lat": "41.7", "lon": "-124.2"},
            "data": [row],
        }
        gauges["series"] = {"x": station}
        assert not engine._generate_coastal_monitoring_sites(data)
        station["metadata"]["id"] = "x"
        station["data"] = [dict(row, v=v) for v in ("NaN", "", None, False, "inf")]
        station["data"].append(dict(row, t="bad date"))
        assert not engine._generate_coastal_monitoring_sites(data)
        station["data"].extend([dict(row, t="2026-01-02 00:00", v="-0.02", q="p"), row])
        (site,) = engine._generate_coastal_monitoring_sites(data)
        assert (site["readings"], site["preliminary"], site["time_zone"]) == (
            2,
            1,
            "UTC",
        )
        assert site["first"] == row["t"]
        station["metadata"]["lon"] = "181"
        assert not engine._generate_coastal_monitoring_sites(data)

    def test_partial_coast_assets_and_native_transects(self, engine):
        point = {"lat": 41.75, "lon": -124.1}
        data = {
            "coastal_infrastructure": {
                "infrastructure": [dict(point, id="C"), None, {"lat": 41.75}]
            },
            "erosion_analysis": {
                "high_risk_areas": [
                    dict(
                        point, transect_id="T", vulnerability_score=0, erosion_rate=1.25
                    )
                ]
            },
        }
        asset, transect = engine._generate_coastal_monitoring_sites(data)
        assert asset == dict(point, site_id="C")
        assert transect == dict(point, site_id="T", vulnerability=0, erosion_rate=1.25)

    def test_forest_popup_reports_canopy_separately(self, engine):
        plot = {
            "plot_id": "Grove & Bay",
            "lat": 41.7,
            "lon": -124.2,
            "canopy_cover_percent": 80,
            "health_rating": "Good",
            "tree_density_per_ha": 0,
            "health_index": False,
            "ndvi": 1.1,
        }
        path = engine.create_comprehensive_dashboard(
            {
                "domain_results": {
                    "forest_health": {"forest_inventory": {"forest_plots": [plot]}}
                }
            }
        )
        html = Path(path).read_text(encoding="utf-8")
        assert "Canopy Cover:</b></td><td>80%" in html
        assert "Tree Density:</b></td><td>0/ha" in html
        assert "Grove &amp; Bay" in html
        for key in ("Health Index:", "NDVI:", "Last Survey:", "Understory Diversity:"):
            assert key not in html

    def test_h3_uses_only_reported_risk_and_vulnerability(self, engine):
        cell = "88281caaabfffff"
        data = {
            "domain_spatial": {
                "fire": {
                    "h3_cells": {cell: {"fire_risk_score": 0.8, "risk_level": 0.3}}
                },
                "coast": {"h3_cells": {cell: {"coastal_vulnerability_score": 0.2}}},
                "forest": {"h3_cells": {cell: {"forest_health_score": 0.91}}},
                "metadata": {"h3_cells": {cell: {"name": "Smith"}}},
                "missing": {"h3_cells": None},
            }
        }
        assert engine._generate_h3_integration_grid(data) == {
            cell: {"integration_score": 0.5, "domain_count": 2, "risk_factors": 1}
        }
        path = engine.create_comprehensive_dashboard({"integrated_results": data})
        html = Path(path).read_text(encoding="utf-8")
        assert "Risk Proxy:</b></td><td>0.500" in html
        assert "Scores Above 0.6:</b></td><td>1" in html
        data["h3_cells"] = {}
        assert engine._generate_h3_integration_grid(data) == {}

    def test_precomputed_h3_cells_do_not_invent_counts(self, engine):
        cell = "88281caaabfffff"
        for score in (None, True, "0.7", float("inf"), float("nan"), -0.1, 1.1):
            assert not engine._generate_h3_integration_grid(
                {"h3_cells": {cell: {"integration_score": score}}}
            )
        data = {
            "h3_cells": {
                cell: {
                    "integration_score": 0,
                    "domain_count": True,
                    "risk_factors": -1,
                },
                "invalid": {"integration_score": 0.5},
                "8828035927fffff": {"domain_count": 3},
            }
        }
        assert engine._generate_h3_integration_grid(data) == {
            cell: {"integration_score": 0.0}
        }
        html = Path(
            engine.create_comprehensive_dashboard({"integrated_results": data})
        ).read_text(encoding="utf-8")
        assert "Integration Score:</b></td><td>0.000" in html
        assert "Domain Count:" not in html and "Risk Factors:" not in html


def test_fire_snapshots_need_a_common_station_and_point(engine):
    row = {"station_id": "KCEC", "lat": 41.78, "lon": -124.24, "fire_weather_index": 20}
    data = {
        "fire_weather": {
            "measurements": [
                dict(row, fuel_moisture=0, suppression_distance=0),
                dict(row, fire_weather_index=40, suppression_distance=3),
                dict(row, lat=41.8, fire_weather_index=80),
                dict(row, station_id=None),
                dict(row, station_id=None, fire_weather_index=60),
                dict(row, fire_weather_index=False),
                dict(row, lon=500),
                None,
            ]
        }
    }
    first, moved, *anonymous = engine._generate_fire_monitoring_sites(data)
    assert (first["site_id"], first["snapshots"], first["fire_weather_index"]) == (
        "KCEC",
        2,
        30,
    )
    assert first["fuel_moisture"] == 0 and "suppression_distance" not in first
    assert (moved["lat"], moved["fire_weather_index"]) == (41.8, 80)
    assert [site["fire_weather_index"] for site in anonymous] == [20, 60]
    assert all("site_id" not in site for site in anonymous)
