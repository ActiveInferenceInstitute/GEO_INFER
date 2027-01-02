"""Unit tests for DelNorteComprehensiveDashboard.

Source: src/geo_infer_place/locations/del_norte_county/comprehensive_dashboard.py

These tests exercise the implemented dashboard contract.
"""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import folium
import h3

from geo_infer_place.locations.del_norte_county.comprehensive_dashboard import (
    DelNorteComprehensiveDashboard,
)


class TestDelNorteComprehensiveDashboard:
    def test_init(self, temp_output_dir):
        dashboard = DelNorteComprehensiveDashboard(output_dir=str(temp_output_dir))
        assert dashboard is not None

    def test_county_partial_run_and_rerun(self, temp_output_dir, monkeypatch):
        """Exercise both public entry points with offline domain inputs."""
        from geo_infer_place.locations.del_norte_county import (
            comprehensive_dashboard as county,
        )
        from geo_infer_place.locations.del_norte_county.seismic_hazard_analyzer import (
            SeismicHazardAnalyzer,
        )

        dashboard = DelNorteComprehensiveDashboard(output_dir=str(temp_output_dir))
        monkeypatch.setattr(
            dashboard, "load_configuration", dashboard._init_analyzers_with_defaults
        )

        def unavailable(self):
            raise OSError("Source unavailable")

        forest = {
            "sites": [
                {
                    "site_id": "Current-plot",
                    "lat": 41.8,
                    "lon": -124.2,
                    "health_index": 0.33,
                }
            ]
        }
        monkeypatch.setattr(
            county.ForestHealthMonitor, "run_analysis", lambda self: forest
        )
        for analyzer in (
            county.CoastalResilienceAnalyzer,
            county.FireRiskAssessor,
            SeismicHazardAnalyzer,
        ):
            monkeypatch.setattr(analyzer, "run_analysis", unavailable)
        dashboard.analysis_results = {
            "forest_health": {
                "sites": [{"site_id": "Previous-plot", "lat": 41.8, "lon": -124.2}]
            }
        }
        result = dashboard.run_analysis()
        assert result["forest_health"] == forest
        for domain in ("coastal_resilience", "fire_risk", "seismic_hazard"):
            assert result[domain] == {
                "status": "unavailable",
                "error": "Source unavailable",
            }
        assert result["integrated_risk"] is None
        path = Path(result["dashboard_html"])
        assert path.with_suffix(".manifest.json").is_file()
        page = path.read_text(encoding="utf-8")
        assert "Current-plot" in page and "Previous-plot" not in page
        assert "dashboard_html" not in dashboard.analysis_results
        monkeypatch.setattr(county.ForestHealthMonitor, "run_analysis", unavailable)
        monkeypatch.setattr(dashboard, "_analyze_crescent_city_intel", lambda: {})
        rerun = dashboard.run_comprehensive_analysis()
        assert "seismic_hazard" not in rerun
        assert rerun["forest_health"]["status"] == "unavailable"
        assert "Current-plot" not in Path(
            dashboard.generate_comprehensive_dashboard()
        ).read_text(encoding="utf-8")
        assert path.read_text(encoding="utf-8") == page

    def test_county_perimeters_preserve_valid_neighbors(self, temp_output_dir):
        dashboard = DelNorteComprehensiveDashboard(output_dir=str(temp_output_dir))
        ring = [[-124.134, 41.7], [-124.2, 41.73], [-124.18, 41.7], [-124.134, 41.7]]
        bad = [[-124.123, 41.7], [-124.2, 91], [-124.18, 41.7], [-124.123, 41.7]]
        dashboard.processed_data = {
            "fire_perimeters": {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": kind, "coordinates": coords},
                        "properties": {"name": "ignored-property"},
                    }
                    for kind, coords in [
                        ("Polygon", [bad]),
                        ("Polygon", [ring[:-1]]),
                        ("MultiPolygon", [[ring]]),
                    ]
                ],
            }
        }
        page = Path(dashboard.generate_comprehensive_dashboard()).read_text(
            encoding="utf-8"
        )
        assert "MultiPolygon" in page and "-124.134" in page
        assert "-124.123" not in page and "ignored-property" not in page

    def test_civic_panels_follow_overlay_visibility(self, temp_output_dir):
        """The off-by-default civic panels follow their Leaflet overlay."""
        dashboard = DelNorteComprehensiveDashboard(output_dir=str(temp_output_dir))
        dashboard.analysis_results = {
            "crescent_city_intel": {
                "status": "ok",
                "municipality": "Crescent City",
                "anchor": {"latitude": 41.76, "longitude": -124.20},
                "h3_cells": {},
                "hazard": {
                    "domains": [
                        {
                            "id": "emergency-management",
                            "name": "Emergency Management",
                            "icon": "warning",
                            "hazardTags": ["tsunami", "seismic"],
                            "topics": [
                                {
                                    "name": "Tsunami readiness",
                                    "sections": ["2.30.010"],
                                }
                            ],
                            "coverage": 0.75,
                        }
                    ]
                },
            }
        }
        dashboard_map = folium.Map(location=[41.76, -124.20], zoom_start=10)
        layer_groups = dashboard._create_advanced_layer_groups()
        dashboard._add_crescent_city_intel_layer(dashboard_map, layer_groups)
        layer_groups["crescent_city_intel"].add_to(dashboard_map)

        html = dashboard_map.get_root().render()
        civic_layer_name = layer_groups["crescent_city_intel"].get_name()

        assert 'id="civic-intel-legend" style="display: none;' in html
        assert 'id="civic-intel-summary" style="display: none;' in html
        assert f"var civicLayer = {civic_layer_name};" in html
        assert "civicMap.hasLayer(civicLayer)" in html
        assert 'civicMap.on("overlayadd"' in html
        assert 'civicMap.on("overlayremove"' in html

    def test_empty_render_has_no_invented_sites_or_scores(self, temp_output_dir):
        dashboard = DelNorteComprehensiveDashboard(output_dir=str(temp_output_dir))
        dashboard.processed_data = {"tide_data": {}, "weather_stations": [None]}
        dashboard.analysis_results = {"coastal_resilience": {"status": "unavailable"}}
        path = Path(dashboard.generate_comprehensive_dashboard())
        page = path.read_text(encoding="utf-8")
        assert "Del Norte County Comprehensive Dashboard" in page
        assert "No mapped observations" in page
        assert "L.marker(" not in page and "L.circleMarker(" not in page
        for text in (
            "Real-time",
            "Connected",
            "Last Updated",
            "9419750",
            "Smith River Mouth",
            "Integration Hotspot",
            "h3-analysis-toggle",
        ):
            assert text not in page
        summary = dashboard.generate_summary_report()
        assert "Coastal Resilience Assessment: unavailable" in summary
        assert "Integrated Risk Score: unavailable" in summary
        assert "Climate Vulnerability Index: unavailable" in summary
        assert (
            dashboard._analyze_cross_domain_interactions()["integrated_risk_score"]
            is None
        )

    def test_archived_noaa_coverage_and_receipt(self, temp_output_dir):
        root = (
            Path(__file__).resolve().parents[2]
            / "locations/del_norte_county/del_norte_dashboard"
        )
        coast = json.loads(
            (root / "coastal_resilience_analysis_20260125_162113.json").read_bytes()
        )
        gauges = coast["data_acquisition"]["data_sources"]["tide_gauges"]
        archive = json.loads((root / "tide_levels_20260125_162113.json").read_bytes())
        assert gauges["series"]["9419750"]["data"] == archive["observations"]
        dashboard = DelNorteComprehensiveDashboard(output_dir=str(temp_output_dir))
        dashboard.analysis_results = {
            "coastal_resilience": {
                "data_acquisition": {"data_sources": {"tide_gauges": gauges}}
            }
        }
        dashboard.processed_data = {"tide_data": gauges["series"]["9419750"]}
        before = deepcopy(dashboard.analysis_results)
        path = Path(dashboard.generate_comprehensive_dashboard())
        page = path.read_text(encoding="utf-8")
        assert page.count("[41.7456, -124.1844]") == 1
        assert page.count(">1603<") == 2
        assert "9419750" in page and "Crescent City" in page
        assert "2026-01-19 00:00" in page and "2026-01-25 16:12" in page
        assert "unspecified" in page and "Real-time" not in page
        assert dashboard.analysis_results == before
        manifest = json.loads(path.with_suffix(".manifest.json").read_bytes())
        payload = {
            "analysis_results": before,
            "processed_data": dashboard.processed_data,
            "h3_resolution": 8,
            "center": list(dashboard.location_bounds.center()),
        }
        assert (
            manifest["input_sha256"]
            == hashlib.sha256(
                json.dumps(payload, sort_keys=True, default=str).encode()
            ).hexdigest()
        )
        assert manifest["accessibility"]["has_title"]

    def test_native_layers_join_only_reported_same_resolution_cells(
        self, temp_output_dir
    ):
        dashboard = DelNorteComprehensiveDashboard(output_dir=str(temp_output_dir))
        cell = h3.latlng_to_cell(41.75, -124.20, 8)
        other = h3.cell_to_parent(cell, 7)
        row = {"forest_health_score": -0.15, "data_sources": ["canopy survey"]}
        dashboard.analysis_results = {
            "forest_health": {
                "data_acquisition": {
                    "data_sources": {
                        "forest_inventory": {
                            "forest_plots": [
                                {
                                    "plot_id": "Plot-A",
                                    "h3_cell": cell,
                                    "canopy_cover_percent": 0,
                                    "survey_date": "2024-03-05",
                                },
                                {
                                    "plot_id": "invalid-site",
                                    "lat": 130,
                                    "lon": 10,
                                    "h3_cell": cell,
                                },
                            ]
                        }
                    }
                },
                "spatial_data": {"h3_cells": {cell: row, "invalid": row, other: row}},
            },
            "fire_risk": {
                "h3_cells": {cell: {"fire_risk_score": 0}},
                "fire_weather": {
                    "measurements": [
                        {
                            "lat": 41.72,
                            "lon": -124.1,
                            "station_id": "W-1",
                            "fire_weather_index": 0,
                        }
                    ]
                },
            },
            "coastal_resilience": {
                "spatial_data": {
                    "h3_cells": {cell: {"coastal_vulnerability_score": 0.25}}
                },
                "erosion_analysis": {
                    "high_risk_areas": [
                        {
                            "lat": 41.73,
                            "lon": -124.2,
                            "transect_id": "T-2",
                            "erosion_rate": 0.0,
                        },
                    ]
                },
            },
        }
        before = deepcopy(dashboard.analysis_results)
        first = dashboard._generate_h3_spatial_analysis()
        assert dashboard.analysis_results == before
        assert first["total_cells"] == 1
        assert first["coverage_area_km2"] == h3.cell_area(cell, unit="km^2")
        assert first["h3_cells"][cell]["data_sources"] == ["canopy survey"]
        assert set(first["h3_cells"][cell]["analysis_domains"]) == set(before)
        dashboard.analysis_results["h3_aggregation"] = first
        assert dashboard._generate_h3_spatial_analysis() == first
        page = Path(dashboard.generate_comprehensive_dashboard()).read_text(
            encoding="utf-8"
        )
        for text in (
            "Plot-A",
            "H3 centroid (approximate)",
            "2024-03-05",
            "Mean NDVI",
            "-0.150",
            "Fire risk score",
            ">0.000<",
            "Coastal vulnerability",
            "0.250",
            "T-2",
            "W-1",
            "Fire weather proxy (snapshot-based)",
            "L.control.layers",
        ):
            assert text in page
        for text in (
            "invalid-site",
            "Integration Score",
            "Forest health index",
            "Last Updated",
        ):
            assert text not in page

    def test_legacy_station_and_plot_inputs(self, temp_output_dir):
        dashboard = DelNorteComprehensiveDashboard(output_dir=str(temp_output_dir))
        dashboard.analysis_results = {
            "forest_health": {
                "sites": [
                    {
                        "site_id": "Old-1",
                        "lat": 41.71,
                        "lon": -124.2,
                        "health_index": 0.0,
                    },
                ]
            }
        }
        dashboard.processed_data = {
            "weather_stations": {
                "stations": [
                    {"station_id": "W<2>", "latitude": 41.74, "longitude": -124.14},
                    {
                        "station_id": "bad-location",
                        "latitude": False,
                        "longitude": -123.8,
                    },
                ]
            },
            "tide_data": {
                "metadata": {"id": "G-9", "lat": "41.7", "lon": "-124.1"},
                "time_zone": "UTC",
                "data": [{"v": "0", "t": "2025-01-01 00:00"}],
            },
        }
        page = Path(dashboard.generate_comprehensive_dashboard()).read_text(
            encoding="utf-8"
        )
        for text in ("Old-1", "Health Index", "W&lt;2&gt;", "G-9", "UTC"):
            assert text in page
        assert "W<2>" not in page and "bad-location" not in page
        assert "9419750" not in page
