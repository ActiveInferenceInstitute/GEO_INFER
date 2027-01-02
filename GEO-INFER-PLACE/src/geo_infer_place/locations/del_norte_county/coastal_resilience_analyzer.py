"""
CoastalResilienceAnalyzer: Del Norte County coastal resilience analysis.

This module provides comprehensive coastal resilience analysis for Del Norte County's
45 miles of rugged Pacific coastline, including sea level rise vulnerability,
coastal erosion monitoring, storm surge assessment, and infrastructure resilience.
Integrates real California coastal data sources.
"""

import logging
import json
import math
import h3
import pandas as pd
from datetime import datetime
from pathlib import Path
from typing import Any

from ...utils.integration import _synthetic_source, _tide_coverage

logger = logging.getLogger(__name__)


class CoastalResilienceAnalyzer:
    """
    Coastal resilience analysis system for Del Norte County.

    This class provides comprehensive coastal resilience assessment capabilities
    tailored to Del Norte County's Pacific coastline, including vulnerability
    to sea level rise, coastal erosion, storm surge impacts, and infrastructure
    resilience planning.

    Key Features:
    - Sea level rise vulnerability assessment
    - Coastal erosion rate monitoring
    - Storm surge impact modeling
    - Infrastructure vulnerability mapping
    - Tsunami risk assessment
    - Habitat connectivity analysis
    - Community adaptation planning

    Data Sources:
    - NOAA tide gauge data (Crescent City station)
    - USGS coastal erosion monitoring
    - California Coastal Commission data
    - LiDAR elevation models
    - Historical storm records

    Configure local sources under analyses.coastal_resilience.data_sources.
    Supply tide_gauges to replay an archive without a live NOAA request.
    Check the acquisition errors and component status before using results.
    """

    def __init__(
        self,
        config: dict[str, Any],
        data_integrator: Any,
        spatial_processor: Any,
        output_dir: Path,
    ):
        """
        Initialize coastal resilience analyzer.

        Args:
            config: Configuration dictionary
            data_integrator: Data integration engine
            spatial_processor: Spatial processing engine
            output_dir: Output directory for results
        """
        self.config = config
        self.data_integrator = data_integrator
        self.spatial_processor = spatial_processor
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Set up caching for the data integrator
        cache_dir = self.output_dir / "cache"
        if (
            not hasattr(self.data_integrator, "cache_dir")
            or self.data_integrator.cache_dir is None
        ):
            self.data_integrator.cache_dir = cache_dir

        # Get coastal resilience configuration
        self.coastal_config = config.get("analyses", {}).get("coastal_resilience", {})
        self.h3_resolution = config.get("spatial", {}).get("h3_resolution", 8)

        # Initialize analysis parameters
        self.sea_level_scenarios = self.coastal_config.get("sea_level_scenarios", {})
        self.erosion_analysis = self.coastal_config.get("erosion_analysis", {})
        self.vulnerability_factors = self.coastal_config.get(
            "vulnerability_factors", []
        )
        self.monitoring_sites = self.coastal_config.get("monitoring_sites", {})

        self.last_analysis_time: datetime | None = None

        logger.info("CoastalResilienceAnalyzer initialized for Del Norte County")

    def run_analysis(
        self, temporal_range: tuple[str, str] | None = None
    ) -> dict[str, Any]:
        """
        Run comprehensive coastal resilience analysis.

        Args:
            temporal_range: Optional (start_date, end_date) for analysis period

        Returns:
            Dictionary containing coastal resilience analysis results
        """
        logger.info("🌊 Starting coastal resilience analysis for Del Norte County...")

        start_time = datetime.now()
        results = {
            "analysis_type": "coastal_resilience",
            "location": "del_norte_county",
            "timestamp": start_time.isoformat(),
            "temporal_range": temporal_range,
            "config": self.coastal_config,
        }

        try:
            # Step 1: Acquire coastal data
            logger.info("Step 1: Acquiring coastal data...")
            coastal_data = self._acquire_coastal_data(temporal_range)
            results["data_acquisition"] = coastal_data

            # Step 2: Sea level rise analysis
            logger.info("Step 2: Analyzing sea level rise...")
            sea_level_analysis = self._analyze_sea_level_rise(coastal_data)
            results["sea_level_analysis"] = sea_level_analysis

            # Step 3: Coastal erosion assessment
            logger.info("Step 3: Assessing coastal erosion...")
            erosion_analysis = self._assess_coastal_erosion(coastal_data)
            results["erosion_analysis"] = erosion_analysis

            # Step 4: Storm surge vulnerability
            logger.info("Step 4: Analyzing storm surge vulnerability...")
            storm_surge_analysis = self._analyze_storm_surge_vulnerability(coastal_data)
            results["storm_surge_analysis"] = storm_surge_analysis

            # Step 5: Infrastructure vulnerability
            logger.info("Step 5: Assessing infrastructure vulnerability...")
            infrastructure_vulnerability = self._assess_infrastructure_vulnerability(
                coastal_data
            )
            results["infrastructure_vulnerability"] = infrastructure_vulnerability

            # Step 6: Habitat connectivity analysis
            logger.info("Step 6: Analyzing habitat connectivity...")
            habitat_analysis = self._analyze_habitat_connectivity(coastal_data)
            results["habitat_analysis"] = habitat_analysis

            # Step 7: Tsunami risk assessment
            logger.info("Step 7: Assessing tsunami risk...")
            tsunami_analysis = self._assess_tsunami_risk(coastal_data)
            results["tsunami_analysis"] = tsunami_analysis

            # Step 8: Integrated vulnerability assessment
            logger.info("Step 8: Generating integrated vulnerability assessment...")
            vulnerability_assessment = self._generate_vulnerability_assessment(results)
            results["vulnerability_assessment"] = vulnerability_assessment

            # Step 9: Prepare spatial data for integration
            logger.info("Step 9: Preparing spatial data...")
            spatial_data = self._prepare_spatial_data(results)
            results["spatial_data"] = spatial_data

            # Step 10: Generate adaptation recommendations
            logger.info("Step 10: Generating adaptation recommendations...")
            adaptation_recommendations = self._generate_adaptation_recommendations(
                results
            )
            results["adaptation_recommendations"] = adaptation_recommendations

            processing_time = datetime.now() - start_time
            results["processing_time"] = str(processing_time)
            errors = coastal_data.get("errors", {})
            required = {
                "elevation",
                "shoreline_change",
                "infrastructure",
                "waves_storms",
            }
            if required.issubset(errors):
                # Preserve gauge coverage for callers but no completed county report.
                results["status"] = "error"
                results["error_message"] = (
                    "No configured coastal layers could be loaded"
                )
                return results
            results["status"] = (
                "partial"
                if errors or vulnerability_assessment["status"] == "incomplete"
                else "success"
            )
            self._save_analysis_results(results)
            self.last_analysis_time = datetime.now()

            logger.info("Coastal analysis %s in %s", results["status"], processing_time)

        except Exception as e:
            logger.error(f"❌ Coastal resilience analysis failed: {e}", exc_info=True)
            results["status"] = "error"
            results["error_message"] = str(e)
            results["error_type"] = type(e).__name__
            results["processing_time"] = str(datetime.now() - start_time)
            # Ensure partial results are still useful
            if not results.get("data_acquisition"):
                results["data_acquisition"] = {"status": "failed", "error": str(e)}
            if not results.get("sea_level_analysis"):
                results["sea_level_analysis"] = {"status": "failed", "error": str(e)}
            if not results.get("erosion_analysis"):
                results["erosion_analysis"] = {"status": "failed", "error": str(e)}

        return results

    def _acquire_coastal_data(
        self, temporal_range: tuple[str, str] | None
    ) -> dict[str, Any]:
        """Acquire coastal data from multiple sources."""
        logger.info("Acquiring coastal data from multiple sources...")

        # Get location bounds
        bounds = self.config.get("location", {}).get("bounds", {})
        bbox = (
            bounds.get("west"),
            bounds.get("south"),
            bounds.get("east"),
            bounds.get("north"),
        )

        coastal_data: dict[str, Any] = {
            "bbox": bbox,
            "temporal_range": temporal_range,
            "data_sources": {},
        }

        configured = self.coastal_config.get("data_sources", {})

        def tide_gauges() -> dict[str, Any]:
            if "tide_gauges" in configured:
                return self._load_coastal_source("tide_gauges")
            series = self.data_integrator.noaa_client.get_tide_gauge_data(
                bbox=bbox, stations=["9419750"], time_range=temporal_range
            )
            if not isinstance(series, dict):
                raise ValueError("Expected a NOAA station series")
            return series

        # Each acquisition is independent. In particular a missing terrain file
        # must not discard the station record or trigger a live archive fallback.
        coastal_data["errors"] = {}
        for name, load in (
            ("tide_gauges", tide_gauges),
            ("elevation", lambda: self._acquire_coastal_elevation_data(bbox)),
            (
                "shoreline_change",
                lambda: self._acquire_shoreline_change_data(bbox, temporal_range),
            ),
            ("infrastructure", lambda: self._acquire_coastal_infrastructure_data(bbox)),
            (
                "waves_storms",
                lambda: self._acquire_wave_storm_data(bbox, temporal_range),
            ),
        ):
            try:
                payload = load()
                if _synthetic_source(payload):
                    raise ValueError("Source explicitly marked synthetic")
                if (
                    name == "tide_gauges"
                    and isinstance(payload, dict)
                    and not _tide_coverage(payload)
                ):
                    raise ValueError("No usable station records")
                if not isinstance(payload, dict) or payload.get("status") in (
                    "error",
                    "failed",
                    "unavailable",
                ):
                    raise ValueError(
                        payload.get("error_message", "Source unavailable")
                        if isinstance(payload, dict)
                        else "Expected a source object"
                    )
            except Exception as exc:
                logger.warning("Coastal source %s unavailable: %s", name, exc)
                coastal_data["errors"][name] = str(exc)
                payload = {
                    "status": "error",
                    "error_message": str(exc),
                    "error_type": type(exc).__name__,
                }
            coastal_data["data_sources"][name] = payload

        return coastal_data

    def _load_coastal_source(self, source_name: str) -> dict[str, Any]:
        """Load a configured coastal dataset without manufacturing observations."""
        sources = self.coastal_config.get("data_sources", {})
        source = sources.get(source_name)
        if not source:
            raise RuntimeError(
                f"Coastal analysis requires a configured data source for {source_name!r}"
            )
        if callable(source):
            payload = source()
        else:
            path = Path(source)
            if not path.is_file():
                raise FileNotFoundError(f"Coastal source does not exist: {path}")
            if path.suffix.lower() == ".json":
                payload = json.loads(path.read_text(encoding="utf-8"))
            elif path.suffix.lower() in {".csv", ".tsv"}:
                frame = pd.read_csv(
                    path, sep="\t" if path.suffix.lower() == ".tsv" else ","
                )
                key = {
                    "elevation": "elevation_points",
                    "shoreline_change": "transects",
                    "infrastructure": "infrastructure_assets",
                    "waves_storms": "storm_events",
                }.get(source_name)
                if key is None:
                    raise ValueError("Tide series require station metadata in JSON")
                clean = frame.astype(object).where(frame.notna(), None)
                payload = {key: clean.to_dict(orient="records")}
            else:
                raise ValueError(f"Unsupported coastal source format: {path.suffix}")
        if not isinstance(payload, dict):
            raise ValueError(
                f"Coastal source {source_name!r} must return a JSON object"
            )
        # A historical analysis contains both observations and derived results.
        # Select only the named acquisition source, never archived scores.
        if "data_acquisition" in payload:
            if _synthetic_source(payload):
                raise ValueError("Archive explicitly marked synthetic")
            payload = payload["data_acquisition"]["data_sources"][source_name]
        expected = {
            "tide_gauges": ("series", dict),
            "elevation": ("elevation_points", list),
            "shoreline_change": ("transects", list),
            "infrastructure": ("infrastructure_assets", list),
            "waves_storms": ("storm_events", list),
        }
        field, kind = expected[source_name]
        if not isinstance(payload, dict) or not isinstance(payload.get(field), kind):
            raise ValueError(f"Expected {field} in coastal source {source_name!r}")
        return payload

    def _acquire_coastal_elevation_data(
        self, bbox: tuple[float, float, float, float]
    ) -> dict[str, Any]:
        """Acquire coastal elevation and topography data."""
        return self._load_coastal_source("elevation")

    def _acquire_shoreline_change_data(
        self,
        bbox: tuple[float, float, float, float],
        temporal_range: tuple[str, str] | None,
    ) -> dict[str, Any]:
        """Acquire shoreline change analysis data."""
        return self._load_coastal_source("shoreline_change")

    def _acquire_coastal_infrastructure_data(
        self, bbox: tuple[float, float, float, float]
    ) -> dict[str, Any]:
        """Acquire coastal infrastructure inventory data."""
        return self._load_coastal_source("infrastructure")

    def _acquire_wave_storm_data(
        self,
        bbox: tuple[float, float, float, float],
        temporal_range: tuple[str, str] | None,
    ) -> dict[str, Any]:
        """Acquire wave height and storm event data."""
        return self._load_coastal_source("waves_storms")

    @staticmethod
    def _sample_screen(
        elevation: dict[str, Any], threshold: float, *, surge: bool = False
    ) -> dict[str, Any]:
        """Count eligible points, never infer an area or hydraulic connection."""

        def finite(value: Any) -> bool:
            return (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
            )

        if not finite(threshold):
            raise ValueError("Expected a finite scenario level in metres")
        rows = elevation.get("elevation_points")
        if not isinstance(rows, list):
            rows = []
        eligible = hits = 0
        cells = set()
        for row in rows:
            if not isinstance(row, dict) or not finite(row.get("elevation_m")):
                continue
            distance = row.get("distance_from_shore_m", float("nan"))
            if surge and (not finite(distance) or distance < 0):
                continue
            eligible += 1
            if row["elevation_m"] > threshold or (surge and distance > 2000):
                continue
            hits += 1
            cell = row.get("h3_cell")
            if isinstance(cell, str) and h3.is_valid_cell(cell):
                cells.add(cell)
        count_key = "vulnerable_points" if surge else "inundated_area_points"
        percentage_key = "vulnerable_percentage" if surge else "inundation_percentage"
        return {
            "status": "sample_screen" if eligible else "unavailable",
            "total_points": eligible,
            "excluded_points": len(rows) - eligible,
            count_key: hits if eligible else None,
            percentage_key: 100 * hits / eligible if eligible else None,
            "affected_h3_cells": sorted(cells),
        }

    def _analyze_sea_level_rise(self, coastal_data: dict[str, Any]) -> dict[str, Any]:
        """Separate recorded water levels from hypothetical elevation thresholds."""
        sources = coastal_data["data_sources"]
        return {
            "observed_coverage": _tide_coverage(sources.get("tide_gauges", {})),
            "current_trends": {
                "status": "not_estimated",
                "trend_mm_per_year": None,
                "confidence_level": None,
                "data_period": None,
                "reason": "No validated long-term relative sea level trend supplied",
            },
            "scenario_impacts": {
                name: {
                    "sea_level_rise_m": level,
                    **self._sample_screen(sources.get("elevation", {}), level),
                }
                for name, level in self.sea_level_scenarios.items()
            },
            "inundation_analysis": {
                "status": "not_modeled",
                "basis": "Sample thresholds only. A shared vertical datum and hydraulic connectivity are unverified.",
            },
        }

    def _assess_coastal_erosion(self, coastal_data: dict[str, Any]) -> dict[str, Any]:
        """Assess coastal erosion patterns and trends."""
        logger.info("Assessing coastal erosion patterns...")

        shoreline_data = coastal_data["data_sources"].get("shoreline_change", {})
        transects = shoreline_data.get("transects", [])

        erosion_analysis: dict[str, Any] = {
            "summary_statistics": {},
            "high_risk_areas": [],
            "erosion_hotspots": [],
        }

        if not transects:
            return erosion_analysis

        df = pd.DataFrame(transects)
        rates = pd.to_numeric(df["erosion_rate_m_per_year"], errors="coerce")
        df["erosion_rate_m_per_year"] = rates
        df = df[rates.map(math.isfinite)]
        if df.empty:
            return erosion_analysis

        # Calculate summary statistics
        erosion_analysis["summary_statistics"] = {
            "mean_erosion_rate": df["erosion_rate_m_per_year"].mean(),
            "max_erosion_rate": df["erosion_rate_m_per_year"].max(),
            "min_erosion_rate": df["erosion_rate_m_per_year"].min(),
            "std_erosion_rate": df["erosion_rate_m_per_year"].std()
            if len(df) > 1
            else None,
            "high_erosion_transects": int((df["erosion_rate_m_per_year"] > 1.0).sum()),
            "accretion_transects": int((df["erosion_rate_m_per_year"] < 0).sum()),
        }

        # Identify high-risk areas
        threshold = self.erosion_analysis.get("annual_rate_threshold", 0.5)
        high_risk_transects = df[df["erosion_rate_m_per_year"] > threshold]

        for _, transect in high_risk_transects.iterrows():
            high_risk_area = {
                "transect_id": transect["transect_id"],
                "lat": transect["lat"],
                "lon": transect["lon"],
                "erosion_rate": transect["erosion_rate_m_per_year"],
                "shoreline_type": transect["shoreline_type"],
                "vulnerability_score": transect["vulnerability_score"],
                "h3_cell": transect.get("h3_cell"),
                "erosion_confidence": transect.get("erosion_confidence"),
            }
            erosion_analysis["high_risk_areas"].append(high_risk_area)

        return erosion_analysis

    def _analyze_storm_surge_vulnerability(
        self, coastal_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Analyze storm surge vulnerability."""
        logger.info("Analyzing storm surge vulnerability...")

        wave_data = coastal_data["data_sources"].get("waves_storms", {})
        elevation_data = coastal_data["data_sources"].get("elevation", {})
        storm_events = wave_data.get("storm_events", [])

        storm_surge_analysis: dict[str, Any] = {
            "historical_storms": {},
            "surge_heights": {},
            "vulnerability_mapping": {},
        }

        # Analyze historical storm patterns
        classified = [
            event
            for event in storm_events
            if isinstance(event, dict)
            and isinstance(event.get("storm_intensity"), str)
            and event["storm_intensity"].strip()
        ]
        if classified:
            waves = [
                event["max_wave_height_m"]
                for event in classified
                if isinstance(event.get("max_wave_height_m"), (float, int))
                and not isinstance(event["max_wave_height_m"], bool)
                and math.isfinite(event["max_wave_height_m"])
                and event["max_wave_height_m"] >= 0
            ]
            damage = [
                event["damage_reported"]
                for event in classified
                if isinstance(event.get("damage_reported"), bool)
            ]
            storm_surge_analysis["historical_storms"] = {
                "total_events": len(classified),
                "severe_storms": sum(
                    e["storm_intensity"].strip().casefold() == "severe"
                    for e in classified
                ),
                "max_wave_height": max(waves) if waves else None,
                "avg_wave_height": sum(waves) / len(waves) if waves else None,
                "storms_with_damage": sum(damage)
                if len(damage) == len(classified)
                else None,
            }

        # Storm surge height scenarios
        surge_heights = self.coastal_config.get("erosion_analysis", {}).get(
            "storm_surge_heights", [1.0, 2.0, 3.0, 5.0]
        )

        for surge_height in surge_heights:
            storm_surge_analysis["surge_heights"][f"{surge_height}m"] = (
                self._sample_screen(elevation_data, surge_height, surge=True)
            )

        return storm_surge_analysis

    def _assess_infrastructure_vulnerability(
        self, coastal_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Assess coastal infrastructure vulnerability."""
        logger.info("Assessing infrastructure vulnerability...")

        infrastructure_data = coastal_data["data_sources"].get("infrastructure", {})
        assets = infrastructure_data.get("infrastructure_assets", [])

        vulnerability_assessment: dict[str, Any] = {
            "asset_vulnerabilities": [],
            "critical_assets_at_risk": [],
            "total_value_at_risk": 0,
        }

        # Sea level rise scenarios for vulnerability assessment
        scenarios = self.sea_level_scenarios

        for asset in assets:
            asset_vulnerability = {
                "asset_id": asset["asset_id"],
                "asset_name": asset["name"],
                "asset_type": asset["type"],
                "elevation_m": asset["elevation_m"],
                "criticality": asset["criticality"],
                "replacement_value": asset["replacement_value_usd"],
                "vulnerability_by_scenario": {},
            }

            # Assess vulnerability under each sea level rise scenario
            for scenario_name, rise_amount in scenarios.items():
                if asset["elevation_m"] <= rise_amount + 1.0:  # Add 1m for wave action
                    vulnerability_level = "High"
                elif asset["elevation_m"] <= rise_amount + 2.0:
                    vulnerability_level = "Medium"
                else:
                    vulnerability_level = "Low"

                asset_vulnerability["vulnerability_by_scenario"][scenario_name] = {
                    "vulnerability_level": vulnerability_level,
                    "inundation_depth": max(0, rise_amount - asset["elevation_m"]),
                    "at_risk": asset["elevation_m"] <= rise_amount + 1.0,
                }

            vulnerability_assessment["asset_vulnerabilities"].append(
                asset_vulnerability
            )

            # Check if critical asset is at risk
            if asset["criticality"] in ["Critical", "High"]:
                for scenario_name, rise_amount in scenarios.items():
                    if asset["elevation_m"] <= rise_amount + 1.0:
                        vulnerability_assessment["critical_assets_at_risk"].append(
                            {
                                "asset_id": asset["asset_id"],
                                "asset_name": asset["name"],
                                "scenario": scenario_name,
                                "elevation_m": asset["elevation_m"],
                                "rise_amount": rise_amount,
                            }
                        )
                        break

        # Calculate total value at risk
        for asset_vuln in vulnerability_assessment["asset_vulnerabilities"]:
            for vuln_data in asset_vuln["vulnerability_by_scenario"].values():
                if vuln_data["at_risk"]:
                    vulnerability_assessment["total_value_at_risk"] += asset_vuln[
                        "replacement_value"
                    ]
                    break  # Count each asset only once

        if not assets or not scenarios:
            vulnerability_assessment["total_value_at_risk"] = None
        return vulnerability_assessment

    def _analyze_habitat_connectivity(
        self, coastal_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Analyze coastal habitat connectivity."""
        logger.info("Analyzing coastal habitat connectivity...")

        return {
            "status": "unavailable",
            "reason": "No habitat connectivity assessment supplied",
            "habitat_types": {},
            "connectivity_corridors": [],
            "migration_pathways": {},
            "conservation_priorities": [],
        }

    def _assess_tsunami_risk(self, coastal_data: dict[str, Any]) -> dict[str, Any]:
        """Water levels and terrain alone do not establish tsunami preparedness."""
        return {
            "status": "unavailable",
            "reason": "No tsunami model or verified evacuation information supplied",
            "risk_assessment": {},
            "evacuation_planning": {},
            "historical_events": [],
        }

    def _generate_vulnerability_assessment(
        self, analysis_results: dict[str, Any]
    ) -> dict[str, Any]:
        """Generate integrated coastal vulnerability assessment."""
        logger.info("Generating integrated vulnerability assessment...")

        # Extract key metrics from component analyses
        sea_level_analysis = analysis_results.get("sea_level_analysis", {})
        erosion_analysis = analysis_results.get("erosion_analysis", {})
        storm_surge_analysis = analysis_results.get("storm_surge_analysis", {})
        infrastructure_vulnerability = analysis_results.get(
            "infrastructure_vulnerability", {}
        )

        medium = sea_level_analysis.get("scenario_impacts", {}).get("medium", {})
        pct = medium.get("inundation_percentage")
        rate = erosion_analysis.get("summary_statistics", {}).get("mean_erosion_rate")
        storms = storm_surge_analysis.get("historical_storms", {})
        events = storms.get("total_events", 0)
        severe = storms.get("severe_storms")
        critical = [
            a
            for a in infrastructure_vulnerability.get("asset_vulnerabilities", [])
            if a.get("criticality") in ("Critical", "High")
        ]
        at_risk = len(infrastructure_vulnerability.get("critical_assets_at_risk", []))
        components = {
            "sea_level_rise": pct / 100 if pct is not None else None,
            "coastal_erosion": min(max(float(rate), 0.0) / 2.0, 1.0)
            if rate is not None and math.isfinite(rate)
            else None,
            "storm_surge": float(severe) / events
            if events and severe is not None
            else None,
            "infrastructure": at_risk / len(critical)
            if critical and self.sea_level_scenarios
            else None,
        }
        missing = [k for k, v in components.items() if v is None]
        score = None
        if not missing:
            # Retain the original heuristic only when all four terms are known.
            weights = {
                "sea_level_rise": 0.3,
                "coastal_erosion": 0.25,
                "storm_surge": 0.25,
                "infrastructure": 0.2,
            }
            score = sum(weights[k] * v for k, v in components.items() if v is not None)
        return {
            "status": "incomplete" if missing else "screening_only",
            "missing_components": missing,
            "vulnerability_components": components,
            "overall_vulnerability_score": score,
            "adaptation_urgency": "unavailable"
            if score is None
            else "High"
            if score > 0.7
            else "Medium"
            if score > 0.4
            else "Low",
            "spatial_vulnerability_map": {},
            "priority_actions": [
                action
                for key, threshold, action in (
                    ("sea_level_rise", 0.5, "Develop sea level rise adaptation plan"),
                    ("coastal_erosion", 0.5, "Implement erosion control measures"),
                    (
                        "infrastructure",
                        0.3,
                        "Upgrade vulnerable critical infrastructure",
                    ),
                )
                if (value := components[key]) is not None and value > threshold
            ]
            if score is not None
            else [],
        }

    def _prepare_spatial_data(self, analysis_results: dict[str, Any]) -> dict[str, Any]:
        """Prepare spatial data for cross-domain integration."""
        logger.info("Preparing spatial data for integration...")

        spatial_data = {
            "h3_resolution": self.h3_resolution,
            "h3_cells": {},
            "data_type": "coastal_resilience",
        }

        # Get coastal H3 cells from various analyses
        erosion_analysis = analysis_results.get("erosion_analysis", {})
        high_risk_areas = erosion_analysis.get("high_risk_areas", [])

        for area in high_risk_areas:
            h3_cell = area.get("h3_cell")
            if (
                not isinstance(h3_cell, str)
                or not h3.is_valid_cell(h3_cell)
                or h3.get_resolution(h3_cell) != self.h3_resolution
            ):
                continue
            spatial_data["h3_cells"][h3_cell] = {
                "coastal_vulnerability_score": area["vulnerability_score"],
                "erosion_rate": area["erosion_rate"],
                "data_quality": area.get("erosion_confidence"),
            }

        return spatial_data

    def _generate_adaptation_recommendations(
        self, analysis_results: dict[str, Any]
    ) -> dict[str, Any]:
        """Generate coastal adaptation recommendations."""
        logger.info("Generating adaptation recommendations...")

        vulnerability_assessment = analysis_results.get("vulnerability_assessment", {})
        infrastructure_vulnerability = analysis_results.get(
            "infrastructure_vulnerability", {}
        )

        recommendations: dict[str, Any] = {
            "immediate_actions": [],
            "short_term_strategies": [],
            "long_term_planning": [],
            "nature_based_solutions": [],
            "infrastructure_upgrades": [],
            "policy_recommendations": [],
        }

        overall_vulnerability = vulnerability_assessment.get(
            "overall_vulnerability_score"
        )

        if overall_vulnerability is None:
            recommendations["status"] = "insufficient_evidence"
            return recommendations
        recommendations["status"] = "screening_only"

        # Immediate actions (1-2 years)
        if overall_vulnerability > 0.5:
            recommendations["immediate_actions"].extend(
                [
                    "Establish coastal monitoring system",
                    "Update emergency evacuation plans",
                    "Conduct detailed vulnerability assessments",
                ]
            )

        # General planning options require additional site-specific evidence.
        # Infrastructure upgrades
        critical_assets = infrastructure_vulnerability.get(
            "critical_assets_at_risk", []
        )
        for asset in critical_assets[:3]:  # Top 3 priority assets
            recommendations["infrastructure_upgrades"].append(
                f"Upgrade flood protection for {asset['asset_name']}"
            )

        return recommendations

    def _save_analysis_results(self, results: dict[str, Any]) -> None:
        """Save analysis results to file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        results_file = self.output_dir / f"coastal_resilience_analysis_{timestamp}.json"

        def serializable(value: Any) -> Any:
            # A rejected nonfinite input may still be in the acquisition payload.
            if isinstance(value, float) and not math.isfinite(value):
                return None
            if isinstance(value, dict):
                return {k: serializable(v) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return [serializable(v) for v in value]
            if callable(value):
                return "configured callable"
            return value

        text = json.dumps(serializable(results), indent=2, default=str, allow_nan=False)
        with results_file.open("x", encoding="utf-8") as f:
            f.write(text)

        logger.info(f"Coastal resilience analysis results saved to: {results_file}")

    def get_monitoring_status(self) -> dict[str, Any]:
        """Get current monitoring system status."""
        return {
            "monitor_type": "coastal_resilience",
            "location": "del_norte_county",
            "last_analysis": (
                self.last_analysis_time.isoformat() if self.last_analysis_time else None
            ),
            "configuration": self.coastal_config,
            "monitoring_sites": len(self.monitoring_sites),
            "monitoring_active": None,
        }
