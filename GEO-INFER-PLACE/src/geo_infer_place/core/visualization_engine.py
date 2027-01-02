"""
InteractiveVisualizationEngine: Interactive geospatial dashboard creation.

This module provides comprehensive visualization capabilities for place-based
analysis, including interactive maps with H3 integration, multi-layer overlays,
and dashboard generation adapted from the climate integration example.
"""

import logging
import math
from html import escape
import hashlib
import json
import folium
import h3
from datetime import datetime
from pathlib import Path
from typing import Any
from folium.plugins import MarkerCluster
import numpy as np

logger = logging.getLogger(__name__)


def _mapping(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _records(value: Any) -> list[dict]:
    return (
        [row for row in value if isinstance(row, dict)]
        if isinstance(value, list)
        else []
    )


def _sources(data: dict | None) -> dict:
    result = _mapping(data)
    acquisition = _mapping(result.get("data_acquisition", result))
    return _mapping(acquisition.get("data_sources", acquisition))


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _number(value: Any, low: float = -math.inf, high: float = math.inf) -> float | None:
    if isinstance(value, bool) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        return None
    try:
        if math.isfinite(value) and low <= value <= high:
            return float(value)
    except OverflowError:
        pass
    return None


def _point(row: dict) -> dict:
    lat = _number(row.get("lat"), -90, 90)
    lon = _number(row.get("lon"), -180, 180)
    if lat is None or lon is None:
        return {}
    return {"lat": lat, "lon": lon}


def _label(value: Any) -> str:
    # Folium embeds popup HTML in a JavaScript template literal.
    return escape(str(value)).translate(_LITERAL_ESCAPES)


_LITERAL_ESCAPES = {ord(c): f"&#{ord(c)};" for c in "\\`${}"}


def _popup(
    title: str, site: dict, fields: tuple[tuple[str, str, str, str], ...]
) -> folium.Popup:
    rows = "".join(
        f"<tr><td><b>{label}:</b></td><td>{_label(format(site[key], spec))}{unit}</td></tr>"
        for key, label, spec, unit in fields
        if key in site
    )
    return folium.Popup(f"<h4>{_label(title)}</h4><table>{rows}</table>", max_width=300)


def _gauge_sites(gauges: dict) -> list[dict]:
    """Locate reported NOAA series without inferring water level units or freshness."""
    sites = []
    for station, series in _mapping(gauges.get("series")).items():
        metadata = _mapping(_mapping(series).get("metadata"))
        if not _text(station) or metadata.get("id") != station:
            continue
        # CO-OPS returns coordinates and levels as decimal strings.
        try:
            point = _point(
                {
                    key: float(metadata[key])
                    if isinstance(metadata[key], str)
                    else metadata[key]
                    for key in ("lat", "lon")
                }
            )
        except (KeyError, ValueError):
            continue
        if not point:
            continue
        times = []
        preliminary = 0
        for row in _records(series.get("data")):
            level = row.get("v")
            try:
                if _number(float(level) if isinstance(level, str) else level) is None:
                    continue
                stamp = datetime.strptime(_text(row.get("t")) or "", "%Y-%m-%d %H:%M")
            except ValueError:
                continue
            times.append(stamp)
            preliminary += row.get("q") == "p"
        if times:
            sites.append(
                {
                    **point,
                    "site_id": station,
                    "gauge": _text(metadata.get("name")) or station,
                    "readings": len(times),
                    "preliminary": preliminary,
                    "first": min(times).isoformat(sep=" ", timespec="minutes"),
                    "last": max(times).isoformat(sep=" ", timespec="minutes"),
                    "time_zone": _text(gauges.get("time_zone")) or "unspecified",
                }
            )
    return sites


class InteractiveVisualizationEngine:
    """Render supplied observations and H3 cells as a layered Folium map.

    The input comes from the caller. Generating the HTML requires no network
    access. Viewing it loads the browser libraries and basemap tiles.

    Example:
        >>> engine = InteractiveVisualizationEngine(location_config, output_dir)
        >>> path = engine.create_comprehensive_dashboard(analysis_results)
    """

    def __init__(
        self, location_config: dict[str, Any], output_dir: Path, h3_resolution: int = 8
    ):
        """
        Initialize visualization engine.

        Args:
            location_config: Configuration for the location
            output_dir: Output directory for generated visualizations
            h3_resolution: H3 spatial resolution for aggregation
        """
        if not isinstance(location_config, dict):
            raise TypeError("location_config must be a mapping")
        if not isinstance(h3_resolution, int) or not 0 <= h3_resolution <= 15:
            raise ValueError("h3_resolution must be an integer between 0 and 15")
        self.location_config = location_config
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.h3_resolution = h3_resolution

        # Get location center and bounds
        self.location_bounds = location_config.get("location", {}).get("bounds", {})
        required_bounds = ("north", "south", "east", "west")
        if any(key not in self.location_bounds for key in required_bounds):
            raise ValueError(f"location bounds must contain {required_bounds}")
        bounds = {key: float(self.location_bounds[key]) for key in required_bounds}
        if not all(np.isfinite(value) for value in bounds.values()):
            raise ValueError("location bounds must contain finite values")
        if not -90 <= bounds["south"] < bounds["north"] <= 90:
            raise ValueError(
                "location latitude bounds must satisfy -90 <= south < north <= 90"
            )
        if not -180 <= bounds["west"] < bounds["east"] <= 180:
            raise ValueError(
                "location longitude bounds must satisfy -180 <= west < east <= 180"
            )
        self.location_bounds = bounds
        self.center_lat = (bounds["north"] + bounds["south"]) / 2
        self.center_lon = (bounds["east"] + bounds["west"]) / 2

        logger.info("InteractiveVisualizationEngine initialized")
        logger.info(f"Location center: ({self.center_lat:.3f}, {self.center_lon:.3f})")
        logger.info(f"H3 resolution: {self.h3_resolution}")

    def create_comprehensive_dashboard(
        self, analysis_results: dict[str, Any], dashboard_config: dict | None = None
    ) -> str:
        """
        Create comprehensive interactive dashboard with all analysis results.

        Args:
            analysis_results: Results from comprehensive analysis
            dashboard_config: Optional dashboard configuration

        Returns:
            Path to generated dashboard HTML file
        """
        if not isinstance(analysis_results, dict):
            raise TypeError("analysis_results must be a mapping")
        dashboard_config = dashboard_config or {}
        if not isinstance(dashboard_config, dict):
            raise TypeError("dashboard_config must be a mapping")
        zoom_start = dashboard_config.get("zoom_start", 10)
        if not isinstance(zoom_start, (int, float)) or not np.isfinite(zoom_start):
            raise ValueError("dashboard_config.zoom_start must be finite")
        tiles = dashboard_config.get("tiles", "CartoDB positron")
        if not isinstance(tiles, str) or not tiles:
            raise ValueError("dashboard_config.tiles must be a non-empty string")
        generated_at = dashboard_config.get("generated_at")
        if generated_at is not None and not isinstance(generated_at, str):
            raise ValueError("dashboard_config.generated_at must be a string")
        output_name = dashboard_config.get("output_name")
        if output_name is not None:
            if not isinstance(output_name, str) or not output_name.endswith(".html"):
                raise ValueError(
                    "dashboard_config.output_name must be an .html filename"
                )
            if Path(output_name).name != output_name:
                raise ValueError(
                    "dashboard_config.output_name must not contain directories"
                )
        logger.info("🎨 Creating comprehensive interactive dashboard...")

        # Create base map with professional styling
        m = folium.Map(
            location=[self.center_lat, self.center_lon],
            zoom_start=int(zoom_start),
            tiles=tiles,
            attr="© CartoDB, © OpenStreetMap contributors",
        )

        # Add title
        title_html = self._create_dashboard_title(generated_at=generated_at)
        m.get_root().html.add_child(folium.Element(title_html))  # type: ignore[attr-defined]

        # Create layer groups for different analysis domains
        layer_groups = self._create_layer_groups()

        # Add domain-specific visualizations
        domain_results = analysis_results.get("domain_results", {})

        if "forest_health" in domain_results:
            self._add_forest_health_layers(
                m, layer_groups, domain_results["forest_health"]
            )

        if "coastal_resilience" in domain_results:
            self._add_coastal_resilience_layers(
                m, layer_groups, domain_results["coastal_resilience"]
            )

        if "fire_risk" in domain_results:
            self._add_fire_risk_layers(m, layer_groups, domain_results["fire_risk"])

        if "community_development" in domain_results:
            self._add_community_development_layers(
                m, layer_groups, domain_results["community_development"]
            )

        # Add integrated results if available
        integrated_results = analysis_results.get("integrated_results", {})
        if integrated_results:
            self._add_integration_layers(m, layer_groups, integrated_results)

        # Add layer control
        for group in layer_groups.values():
            group.add_to(m)
        folium.LayerControl().add_to(m)

        # Save dashboard. Explicit names and timestamps make receipts
        # reproducible for publication and validation runs.
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dashboard_path = self.output_dir / (
            output_name or f"comprehensive_dashboard_{timestamp}.html"
        )
        m.save(str(dashboard_path))

        if dashboard_config.get("write_manifest", True):
            input_digest = hashlib.sha256(
                json.dumps(analysis_results, sort_keys=True, default=str).encode()
            ).hexdigest()
            html = dashboard_path.read_text(encoding="utf-8")
            manifest = {
                "schema_version": "geo-infer-place-visualization/v1",
                "generated_at": generated_at or datetime.now().isoformat(),
                "input_sha256": input_digest,
                "h3_version": h3.__version__,
                "artifacts": [
                    {
                        "path": dashboard_path.name,
                        "bytes": dashboard_path.stat().st_size,
                    }
                ],
                "accessibility": {
                    "nonempty_html": bool(html.strip()),
                    "has_title": "GEO-INFER Place-Based Analysis" in html,
                },
            }
            dashboard_path.with_suffix(".manifest.json").write_text(
                json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
            )

        logger.info(f"✅ Comprehensive dashboard saved to: {dashboard_path}")
        return str(dashboard_path)

    def _create_dashboard_title(self, generated_at: str | None = None) -> str:
        """Create professional dashboard title."""
        location_name = self.location_config.get("location", {}).get("name", "Location")
        rendered_at = generated_at or datetime.now().strftime("%Y-%m-%d %H:%M")

        title_html = f"""
        <div style="position: fixed; 
                    top: 10px; left: 50px; width: 400px; height: 80px; 
                    background-color: white; border: 2px solid grey; z-index:9999; 
                    font-size: 14px; color: black; font-weight: bold;
                    padding: 10px; border-radius: 5px; box-shadow: 0 0 15px rgba(0,0,0,0.2);">
            <div style="font-size: 18px; margin-bottom: 5px; color: #2E8B57;">
                🗺️ GEO-INFER Place-Based Analysis
            </div>
            <div style="font-size: 14px; color: #4682B4;">
                📍 {_label(location_name)}
            </div>
            <div style="font-size: 11px; color: #666; margin-top: 5px;">
                Interactive Geospatial Dashboard generated • {_label(rendered_at)}
            </div>
        </div>
        """
        return title_html

    def _create_layer_groups(self) -> dict[str, folium.FeatureGroup]:
        """Create layer groups for different analysis domains."""
        layer_groups = {
            "h3_grid": folium.FeatureGroup(name="🔷 H3 Spatial Grid", show=True),
            "forest_health": folium.FeatureGroup(name="🌲 Forest Health", show=True),
            "coastal_resilience": folium.FeatureGroup(
                name="🌊 Coastal Resilience", show=True
            ),
            "fire_risk": folium.FeatureGroup(name="🔥 Fire Risk", show=True),
            "community_development": folium.FeatureGroup(
                name="🏘️ Community Development", show=True
            ),
            "integration": folium.FeatureGroup(
                name="🔗 Cross-Domain Integration", show=False
            ),
        }
        return layer_groups

    def _add_forest_health_layers(
        self, m: folium.Map, layer_groups: dict, forest_data: dict[str, Any]
    ) -> None:
        """Map forest inventory without interpreting canopy cover as NDVI."""
        cluster = MarkerCluster(name="Forest Monitoring Sites")
        for site in self._generate_forest_monitoring_sites(forest_data):
            score = site.get("health_index")
            color = (
                "gray"
                if score is None
                else "green"
                if score > 0.7
                else "orange"
                if score > 0.4
                else "red"
            )
            popup = _popup(
                "Forest inventory",
                site,
                (
                    ("site_id", "Site ID", "", ""),
                    ("centroid", "H3 centroid (approximate)", "", ""),
                    ("health_rating", "Health Rating", "", ""),
                    ("health_index", "Health Index", ".2f", ""),
                    ("ndvi", "NDVI", ".3f", ""),
                    ("canopy_cover_percent", "Canopy Cover", "g", "%"),
                    ("tree_density", "Tree Density", "g", "/ha"),
                    ("understory_diversity", "Understory Diversity", ".2f", ""),
                    ("last_survey", "Last Survey", "", ""),
                ),
            )
            tooltip = (
                "Forest inventory" if score is None else f"Health Index: {score:.2f}"
            )
            if "centroid" in site:
                tooltip += " (H3 centroid)"
            folium.Marker(
                location=[site["lat"], site["lon"]],
                popup=popup,
                tooltip=tooltip,
                icon=folium.Icon(color=color, icon="leaf", prefix="fa"),
            ).add_to(cluster)
        cluster.add_to(layer_groups["forest_health"])

    def _add_coastal_resilience_layers(
        self, m: folium.Map, layer_groups: dict, coastal_data: dict[str, Any]
    ) -> None:
        """Keep tide gauge coverage distinct from coastal vulnerability."""
        cluster = MarkerCluster(name="Coastal Monitoring Sites")
        for site in self._generate_coastal_monitoring_sites(coastal_data):
            score = site.get("vulnerability")
            title = "NOAA tide gauge" if "gauge" in site else "Coastal monitoring"
            color = (
                "gray"
                if score is None
                else "blue"
                if score < 0.3
                else "orange"
                if score < 0.7
                else "red"
            )
            popup = _popup(
                title,
                site,
                (
                    ("site_id", "Site ID", "", ""),
                    ("gauge", "Station", "", ""),
                    ("readings", "Water level records", "", ""),
                    ("preliminary", "Preliminary (p)", "", ""),
                    ("first", "First timestamp", "", ""),
                    ("last", "Last timestamp", "", ""),
                    ("time_zone", "Time zone", "", ""),
                    ("vulnerability", "Vulnerability", ".2f", ""),
                    ("erosion_rate", "Erosion Rate", ".1f", " m/yr"),
                    ("sea_level_trend", "Sea Level Trend", ".1f", " mm/yr"),
                    ("storm_exposure", "Storm Exposure", "", ""),
                    ("shoreline_type", "Shoreline Type", "", ""),
                ),
            )
            folium.Marker(
                location=[site["lat"], site["lon"]],
                popup=popup,
                tooltip=title if score is None else f"Vulnerability: {score:.2f}",
                icon=folium.Icon(color=color, icon="anchor", prefix="fa"),
            ).add_to(cluster)
        cluster.add_to(layer_groups["coastal_resilience"])

    def _add_fire_risk_layers(
        self, m: folium.Map, layer_groups: dict, fire_data: dict[str, Any]
    ) -> None:
        """Add fire risk visualization layers."""
        logger.info("Adding fire risk visualization layers...")

        # Create fire monitoring cluster
        fire_cluster = MarkerCluster(name="Fire Risk Monitoring")

        # Extract fire monitoring sites from analysis data
        fire_sites = self._generate_fire_monitoring_sites(fire_data)

        for site in fire_sites:
            # Color code by risk level
            if site["risk_level"] < 0.3:
                marker_color = "green"
                icon = "fire-extinguisher"
            elif site["risk_level"] < 0.7:
                marker_color = "orange"
                icon = "exclamation-triangle"
            else:
                marker_color = "red"
                icon = "fire"

            popup = _popup(
                "Fire weather",
                site,
                (
                    ("site_id", "Site ID", "", ""),
                    ("snapshots", "Snapshots", "", ""),
                    (
                        "fire_weather_index",
                        "Fire weather proxy (snapshot-based)",
                        ".1f",
                        "",
                    ),
                    ("fuel_moisture", "Fuel Moisture", ".1f", "%"),
                    ("suppression_distance", "Suppression Distance", ".1f", " km"),
                ),
            )
            folium.Marker(
                location=[site["lat"], site["lon"]],
                popup=popup,
                tooltip=f"Mean fire weather proxy: {site['fire_weather_index']:.1f}",
                icon=folium.Icon(color=marker_color, icon=icon, prefix="fa"),
            ).add_to(fire_cluster)

        fire_cluster.add_to(layer_groups["fire_risk"])

    def _add_community_development_layers(
        self, m: folium.Map, layer_groups: dict, community_data: dict[str, Any]
    ) -> None:
        """Add community development visualization layers."""
        logger.info("Adding community development visualization layers...")

        # Create community facilities cluster
        community_cluster = MarkerCluster(name="Community Facilities")

        facilities = self._generate_community_facilities(community_data)

        for facility in facilities:
            # Color code by facility type
            facility_colors = {
                "healthcare": "red",
                "education": "blue",
                "emergency": "orange",
                "community": "green",
            }

            facility_icons = {
                "healthcare": "plus",
                "education": "graduation-cap",
                "emergency": "exclamation-triangle",
                "community": "users",
            }

            color = facility_colors.get(facility["type"], "gray")
            icon = facility_icons.get(facility["type"], "info")

            popup = _popup(
                facility["name"],
                facility,
                (
                    ("type", "Type", "", ""),
                    ("capacity", "Capacity", "g", ""),
                    ("service_area", "Service Area", "g", " km²"),
                    ("accessibility", "Accessibility", "", ""),
                ),
            )
            folium.Marker(
                location=[facility["lat"], facility["lon"]],
                popup=popup,
                tooltip=_label(facility["name"]),
                icon=folium.Icon(color=color, icon=icon, prefix="fa"),
            ).add_to(community_cluster)

        community_cluster.add_to(layer_groups["community_development"])

    def _add_integration_layers(
        self, m: folium.Map, layer_groups: dict, integration_data: dict[str, Any]
    ) -> None:
        """Add cross-domain integration visualization layers."""
        logger.info("Adding cross-domain integration layers...")

        # Add H3 hexagonal overlay for integrated analysis
        h3_cells = self._generate_h3_integration_grid(integration_data)
        if not h3_cells:
            return
        precomputed = isinstance(integration_data.get("h3_cells"), dict)
        score_label = "Integration Score" if precomputed else "Risk Proxy"
        score_note = (
            "" if precomputed else " (mean of supplied risk and vulnerability scores)"
        )
        factor_label = "Risk Factors" if precomputed else "Scores Above 0.6"

        for h3_cell, cell_data in h3_cells.items():
            h3_boundary = h3.cell_to_boundary(h3_cell)
            integration_score = cell_data["integration_score"]
            counts = "".join(
                f"<tr><td><b>{label}:</b></td><td>{cell_data[key]}</td></tr>"
                for key, label in (
                    ("domain_count", "Domain Count"),
                    ("risk_factors", factor_label),
                )
                if key in cell_data
            )
            if integration_score > 0.7:
                color = "#FF4500"  # High integration (red-orange)
            elif integration_score > 0.4:
                color = "#FFA500"  # Medium integration (orange)
            elif integration_score > 0.2:
                color = "#FFFF00"  # Low integration (yellow)
            else:
                color = "#87CEEB"  # Minimal integration (light blue)

            popup_html = f"""
            <div style="font-family: Arial; min-width: 200px;">
                <h4 style="color: #8B4513; margin: 0 0 8px 0;">🔗 H3 Integration Cell</h4>
                <table style="font-size: 11px; width: 100%;">
                    <tr><td><b>H3 Index:</b></td><td>{h3_cell}</td></tr>
                    <tr><td><b>{score_label}:</b></td><td>{integration_score:.3f}{score_note}</td></tr>
                    {counts}
                </table>
            </div>
            """

            folium.Polygon(
                locations=[[lat, lng] for lat, lng in h3_boundary],
                popup=folium.Popup(popup_html, max_width=250),
                tooltip=f"{score_label}: {integration_score:.3f}",
                color="black",
                weight=1,
                fill=True,
                fillColor=color,
                fillOpacity=0.6,
            ).add_to(layer_groups["integration"])

    def _generate_forest_monitoring_sites(
        self, forest_data: dict[str, Any] | None = None
    ) -> list[dict]:
        """Keep inventory measurements separate from ratings and H3 locations."""
        inventory = _mapping(_sources(forest_data).get("forest_inventory"))
        sites = []
        for plot in _records(inventory.get("forest_plots")):
            point = _point(plot)
            if not point:
                cell = plot.get("h3_cell")
                if (
                    plot.get("lat") is not None
                    or plot.get("lon") is not None
                    or not isinstance(cell, str)
                    or not h3.is_valid_cell(cell)
                ):
                    continue
                lat, lon = h3.cell_to_latlng(cell)
                point = {"lat": lat, "lon": lon, "centroid": cell}
            details = {
                "site_id": plot.get("plot_id"),
                "health_rating": _text(plot.get("health_rating")),
                "health_index": _number(plot.get("health_index"), 0, 1),
                "ndvi": _number(plot.get("ndvi"), -1, 1),
                "canopy_cover_percent": _number(
                    plot.get("canopy_cover_percent"), 0, 100
                ),
                "tree_density": _number(plot.get("tree_density_per_ha"), 0),
                "understory_diversity": _number(plot.get("understory_diversity"), 0),
                "last_survey": _text(plot.get("survey_date")),
            }
            sites.append(
                {**point, **{k: v for k, v in details.items() if v is not None}}
            )
        return sites

    def _generate_coastal_monitoring_sites(
        self, coastal_data: dict[str, Any] | None = None
    ) -> list[dict]:
        """Map supplied infrastructure, qualifying transects and NOAA gauge records."""
        sources = _sources(coastal_data)
        assets = _mapping(sources.get("coastal_infrastructure"))
        erosion = _mapping(_mapping(coastal_data).get("erosion_analysis"))
        sites = []
        for rows, id_key, score_key in (
            (assets.get("infrastructure"), "id", "vulnerability"),
            (erosion.get("high_risk_areas"), "transect_id", "vulnerability_score"),
        ):
            for item in _records(rows):
                point = _point(item)
                if not point:
                    continue
                details = {
                    "site_id": item.get(id_key),
                    "vulnerability": _number(item.get(score_key), 0, 1),
                    "erosion_rate": _number(item.get("erosion_rate")),
                    "sea_level_trend": _number(item.get("sea_level_trend")),
                    "storm_exposure": _text(item.get("storm_exposure")),
                    "shoreline_type": _text(item.get("shoreline_type")),
                }
                sites.append(
                    {**point, **{k: v for k, v in details.items() if v is not None}}
                )
        sites.extend(_gauge_sites(_mapping(sources.get("tide_gauges"))))
        return sites

    def _generate_fire_monitoring_sites(
        self, fire_data: dict[str, Any] | None = None
    ) -> list[dict]:
        """Aggregate only co-located snapshots with the same station identity."""
        weather = _mapping(_sources(fire_data).get("fire_weather"))
        rows = _records(weather.get("weather_records") or weather.get("measurements"))
        groups: dict[tuple, list[dict]] = {}
        for index, row in enumerate(rows):
            point = _point(row)
            if not point or _number(row.get("fire_weather_index"), 0) is None:
                continue
            station = _text(row.get("station_id"))
            # An anonymous observation has no basis for joining another record.
            key = (
                station,
                point["lat"],
                point["lon"],
                index if station is None else None,
            )
            groups.setdefault(key, []).append(row)

        sites = []
        for (station, lat, lon, _), records in groups.items():
            mean = math.fsum(
                row["fire_weather_index"] / len(records) for row in records
            )
            site: dict[str, Any] = {
                "lat": lat,
                "lon": lon,
                "snapshots": len(records),
                "risk_level": min(1.0, mean / 100),
                "fire_weather_index": mean,
            }
            if station is not None:
                site["site_id"] = station
            moisture = [
                m
                for row in records
                if (m := _number(row.get("fuel_moisture"), 0)) is not None
            ]
            if moisture:
                site["fuel_moisture"] = math.fsum(m / len(moisture) for m in moisture)
            distances = {_number(row.get("suppression_distance"), 0) for row in records}
            distances.discard(None)
            if len(distances) == 1:
                site["suppression_distance"] = distances.pop()
            sites.append(site)
        return sites

    def _generate_community_facilities(
        self, community_data: dict[str, Any] | None = None
    ) -> list[dict]:
        """Show only located facilities supplied for this analysis."""
        sites = []
        for item in _records(_mapping(community_data).get("facilities")):
            point = _point(item)
            name = _text(item.get("name"))
            kind = _text(item.get("type"))
            if not point or not name or not kind:
                continue
            details = {
                "capacity": _number(item.get("capacity"), 0),
                "service_area": _number(item.get("service_area"), 0),
                "accessibility": _text(item.get("accessibility")),
            }
            sites.append(
                {
                    **point,
                    "name": name,
                    "type": kind,
                    **{k: v for k, v in details.items() if v is not None},
                }
            )
        return sites

    def _generate_h3_integration_grid(
        self, integration_data: dict[str, Any]
    ) -> dict[str, dict]:
        """Return valid precomputed rows or a risk proxy from supplied scores.

        The derived proxy equally weights available domain risk or
        vulnerability scores on a zero-to-one scale. It does not convert raw
        NDVI or impute missing scores. The factor count records inputs above
        0.6; it is not a count of observed hazards.
        """
        if not isinstance(integration_data, dict):
            return {}  # type: ignore[unreachable]

        def valid_row(cell_id: Any, row: Any) -> bool:
            return (
                isinstance(cell_id, str)
                and h3.is_valid_cell(cell_id)
                and isinstance(row, dict)
            )

        precomputed = integration_data.get("h3_cells")
        if isinstance(precomputed, dict):
            grid = {}
            for cell_id, row in precomputed.items():
                if not valid_row(cell_id, row):
                    continue
                score = _number(row.get("integration_score"), 0, 1)
                if score is None:
                    continue
                validated = {"integration_score": score}
                for key in ("domain_count", "risk_factors"):
                    value = row.get(key)
                    if (
                        isinstance(value, (int, np.integer))
                        and not isinstance(value, bool)
                        and value >= 0
                    ):
                        validated[key] = int(value)
                grid[cell_id] = validated
            return grid

        domains = integration_data.get("domain_spatial")
        if not isinstance(domains, dict):
            return {}
        cell_scores: dict[str, list[float]] = {}
        score_fields = (
            "fire_risk_score",
            "coastal_vulnerability_score",
            "risk_level",
            "vulnerability",
        )
        for domain in domains.values():
            domain_cells = domain.get("h3_cells") if isinstance(domain, dict) else None
            if not isinstance(domain_cells, dict):
                continue
            for cell_id, row in domain_cells.items():
                if not valid_row(cell_id, row):
                    continue
                score = _number(
                    next((row[key] for key in score_fields if key in row), None), 0, 1
                )
                if score is not None:
                    cell_scores.setdefault(cell_id, []).append(score)

        return {
            cell_id: {
                "integration_score": sum(scores) / len(scores),
                "domain_count": len(scores),
                "risk_factors": sum(score > 0.6 for score in scores),
            }
            for cell_id, scores in cell_scores.items()
        }
