"""
DelNorteComprehensiveDashboard: Interactive geospatial dashboard for Del Norte County.

Map supplied Del Norte County observations, domain results and civic overlays.
Coverage and delivery depend on the configured sources and acquisition run.
"""

import logging
import html
import json
import folium
import h3
import yaml
from folium.plugins import MarkerCluster
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

from geo_infer_space.utils.config_loader import LocationConfigLoader
from geo_infer_space.core.visualization_receipt import write_visualization_receipt

from ...utils.data_sources import CaliforniaDataSources
from ...utils.integration import _synthetic_source
from ...core.api_clients import CaliforniaAPIManager
from ...core.visualization_engine import (
    InteractiveVisualizationEngine,
    _mapping,
    _number,
    _point,
    _popup,
    _records,
    _sources,
    _text,
)

# Import Del Norte County analyzers
from .forest_health_monitor import ForestHealthMonitor
from .coastal_resilience_analyzer import CoastalResilienceAnalyzer
from .fire_risk_assessor import FireRiskAssessor

logger = logging.getLogger(__name__)

# A civic policy "applies" in a cell when its hazard-coverage weight clears
# this threshold (mirrors _COVERAGE_THRESHOLD in crescent_city_intel.py so the
# rendered "domains applying" count matches the mapper's stored one).
_CIVIC_COVERAGE_THRESHOLD = 0.30
_CIVIC_LEGEND_ID = "civic-intel-legend"
_CIVIC_SUMMARY_ID = "civic-intel-summary"
# Panel id for the RISK/BAYES/ACT computed module results on the civic overlay.
_CIVIC_MODULE_SUMMARY_ID = "civic-intel-module-weights"


def _html(value: Any) -> str:
    """HTML-escape a value before it is interpolated into rendered markup.

    The civic-intel contract is an external data surface; its hazard tags,
    domain names and derived action strings are interpolated into the civic
    overlay's tooltips, popups and panels. Escaping keeps a malformed or
    hostile contract from injecting markup into the generated dashboard.
    """
    return html.escape(str(value), quote=True)


def _perimeter_geometry(raw: Any) -> dict | None:
    """Accept bounded GeoJSON positions and closed rings, including holes."""
    geometry = _mapping(raw)
    kind, coords = geometry.get("type"), geometry.get("coordinates")
    if (
        kind not in ("Polygon", "MultiPolygon")
        or not isinstance(coords, list)
        or not coords
    ):
        return None
    for polygon in [coords] if kind == "Polygon" else coords:
        if not isinstance(polygon, list) or not polygon:
            return None
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                return None
            for point in ring:
                if (
                    not isinstance(point, list)
                    or len(point) not in (2, 3)
                    or _number(point[0], -180, 180) is None
                    or _number(point[1], -90, 90) is None
                    or (len(point) == 3 and _number(point[2]) is None)
                ):
                    return None
            if len({tuple(point[:2]) for point in ring}) < 3:
                return None
    return {"type": kind, "coordinates": coords}


class _DefaultLocationBounds:
    """Fallback location bounds for Del Norte County when config loading fails."""

    north: float = 42.006
    south: float = 41.458
    east: float = -123.536
    west: float = -124.408

    def to_bbox(self) -> tuple[float, float, float, float]:
        return (self.west, self.south, self.east, self.north)

    def center(self) -> tuple[float, float]:
        return ((self.north + self.south) / 2.0, (self.east + self.west) / 2.0)


class DelNorteComprehensiveDashboard:
    """
    Comprehensive interactive dashboard for Del Norte County analysis.

    Render supplied observations, H3 cells and a separate civic overlay.
    The layer control exposes available evidence. A station location alone
    does not establish current service or a county-wide risk score.

    Example Usage:
        >>> dashboard = DelNorteComprehensiveDashboard()
        >>> dashboard.load_configuration()
        >>> dashboard.fetch_real_data()
        >>> results = dashboard.run_comprehensive_analysis()
        >>> html_path = dashboard.generate_comprehensive_dashboard()
        >>> dashboard.export_analysis_results()
    """

    def __init__(
        self,
        config_path: str | None = None,
        api_keys: dict[str, str] | None = None,
        h3_resolution: int = 8,
        output_dir: str | None = None,
    ):
        """
        Initialize Del Norte County comprehensive dashboard.

        Args:
            config_path: Path to configuration file
            api_keys: API keys for data sources
            h3_resolution: H3 resolution for spatial analysis
            output_dir: Output directory for generated files
        """
        # Set up paths and configuration
        self.config_path = config_path
        self.h3_resolution = h3_resolution
        # Default output lives beside the location package (locations/
        # del_norte_county/output), never in the caller's cwd — a cwd default
        # scatters stray dashboard directories into whatever directory the
        # user happens to run from.
        self.output_dir = (
            Path(output_dir)
            if output_dir
            else Path(__file__).resolve().parent / "output"
        )
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Initialize core components
        self.config_loader = LocationConfigLoader()
        self.data_sources = CaliforniaDataSources()
        self.api_manager = CaliforniaAPIManager()

        # Configuration and data storage
        self.config: Any = None
        self.location_bounds: Any = _DefaultLocationBounds()
        self.processed_data: dict[str, Any] = {}
        self.real_data: dict[str, Any] = {}
        self.analysis_results: dict[str, Any] = {}

        # Initialize specialized analyzers
        self.forest_analyzer: Any = None
        self.coastal_analyzer: Any = None
        self.fire_analyzer: Any = None

        # Visualization engine
        self.viz_engine: InteractiveVisualizationEngine | None = None

        logger.info("DelNorteComprehensiveDashboard initialized")

    def load_configuration(self) -> dict[str, Any]:
        """
        Load Del Norte County configuration and initialize analyzers.

        Returns:
            Configuration dictionary
        """
        logger.info("Loading Del Norte County configuration...")

        # Load location configuration
        if self.config_path:
            # User-supplied custom config file takes precedence.
            with open(self.config_path) as fh:
                self.config = yaml.safe_load(fh) or {}
        else:
            try:
                self.config = self.config_loader.load_location_config(
                    location="del_norte_county"
                )
            except Exception as exc:
                logger.warning("Location config load failed, using defaults: %s", exc)
                self._init_analyzers_with_defaults()
                return cast(dict[str, Any], self.config or {})

        # Guarantee the del-norte location bounds are present so the
        # visualization engine and analyzers can construct H3 grids. The SPACE
        # loader's generic config (and custom files) may omit location.bounds.
        self._ensure_default_bounds()

        # Extract location bounds
        self.location_bounds = self.config_loader.get_location_bounds(self.config)

        # Initialize visualization engine
        self.viz_engine = InteractiveVisualizationEngine(
            location_config=self.config,
            output_dir=self.output_dir,
            h3_resolution=self.h3_resolution,
        )

        # Initialize specialized analyzers with configuration
        from geo_infer_place.utils.integration import DelNorteDataIntegrator

        integrator = DelNorteDataIntegrator()
        self.processed_data = {}
        self.forest_analyzer = ForestHealthMonitor(
            config=self.config,
            data_integrator=integrator,
            spatial_processor=None,
            output_dir=self.output_dir,
        )

        self.coastal_analyzer = CoastalResilienceAnalyzer(
            config=self.config,
            data_integrator=integrator,
            spatial_processor=None,
            output_dir=self.output_dir,
        )

        self.fire_analyzer = FireRiskAssessor(
            config=self.config,
            data_integrator=integrator,
            spatial_processor=None,
            output_dir=self.output_dir,
        )

        logger.info("Configuration loaded and analyzers initialized")
        return cast(dict[str, Any], self.config)

    def _ensure_default_bounds(self) -> None:
        """Merge Del Norte bounds into the loaded config if they are absent.

        The SPACE loader's generic default config (and user-supplied custom
        files) may omit the ``location.bounds`` keys that the visualization
        engine and analyzers require to build H3 grids. Fill them from the
        canonical Del Norte extent when missing so the pipeline runs offline.
        """
        bounds: dict[str, Any] = {
            "west": -124.408,
            "south": 41.458,
            "east": -123.536,
            "north": 42.006,
        }
        location: dict[str, Any] = {}
        config_location = self.config.get("location")
        if isinstance(config_location, dict):
            location = config_location
        existing = location.get("bounds")
        if not isinstance(existing, dict):
            location["bounds"] = bounds
        else:
            for key in ("west", "south", "east", "north"):
                location["bounds"].setdefault(key, bounds[key])
        self.config.setdefault("location", location)
        self.config["location"] = location

    def fetch_real_data(self) -> dict[str, Any]:
        """
        Fetch real data from California and federal APIs.

        Returns:
            Dictionary with fetched data from all sources
        """
        logger.info("Fetching real data from California and federal APIs...")

        # The bundled manager exposes individual clients. Domain analyzers
        # acquire their own data. A deployment may also supply a batch client.
        self.real_data = {}
        self.processed_data = {}
        fetch = getattr(self.api_manager, "get_comprehensive_data_for_location", None)
        if not callable(fetch):
            logger.info(
                "No batch client configured. Domain acquisition runs separately."
            )
            return self.real_data
        self.real_data = fetch(
            location_bounds=self.location_bounds.to_bbox(),
            location_name="Del Norte County, CA",
            start_date=datetime.now() - timedelta(days=365),  # 1 year of data
            end_date=datetime.now(),
        )

        # Log data fetch results
        successful_fetches = sum(
            1 for result in self.real_data.values() if result.success
        )
        total_fetches = len(self.real_data)

        logger.info(
            f"Data fetch completed: {successful_fetches}/{total_fetches} successful"
        )

        # Store successful data for analysis
        for data_type, response in self.real_data.items():
            if response.success:
                self.processed_data[data_type] = response.data
            else:
                logger.warning(f"Failed to fetch {data_type}: {response.error}")

        return self.real_data

    def run_comprehensive_analysis(self) -> dict[str, Any]:
        """
        Run comprehensive analysis across all domains.

        Returns:
            Dictionary with analysis results from all analyzers
        """
        logger.info("Running comprehensive analysis across all domains...")

        self.analysis_results = {}

        # Forest health analysis
        logger.info("Analyzing forest health...")
        try:
            self.analysis_results["forest_health"] = self.forest_analyzer.run_analysis()
        except Exception as exc:
            logger.warning("Forest health analysis failed: %s", exc)
            self.analysis_results["forest_health"] = {
                "status": "unavailable",
                "error": str(exc),
            }

        # Coastal resilience analysis
        logger.info("Analyzing coastal resilience...")
        try:
            self.analysis_results["coastal_resilience"] = (
                self.coastal_analyzer.run_analysis()
            )
        except Exception as exc:
            logger.warning("Coastal resilience analysis failed: %s", exc)
            self.analysis_results["coastal_resilience"] = {
                "status": "unavailable",
                "error": str(exc),
            }

        # Fire risk assessment
        logger.info("Assessing fire risk...")
        try:
            self.analysis_results["fire_risk"] = self.fire_analyzer.run_analysis()
        except Exception as exc:
            logger.warning("Fire risk analysis failed: %s", exc)
            self.analysis_results["fire_risk"] = {
                "status": "unavailable",
                "error": str(exc),
            }

        # Cross-domain integration analysis
        logger.info("Performing cross-domain integration analysis...")
        self.analysis_results["integration"] = self._analyze_cross_domain_interactions()

        # Crescent City civic-intel surface (from the crescent-city-intel contract)
        logger.info("Mapping Crescent City civic-intel contract...")
        self.analysis_results["crescent_city_intel"] = (
            self._analyze_crescent_city_intel()
        )

        # Generate H3 spatial aggregation
        logger.info("Generating H3 spatial aggregation...")
        self.analysis_results["h3_aggregation"] = self._generate_h3_spatial_analysis()

        logger.info("Comprehensive analysis completed")
        return self.analysis_results

    def _analyze_cross_domain_interactions(self) -> dict[str, Any]:
        """Analyze interactions between different analysis domains."""
        # The domain outputs have no calibrated joint model or common scale.
        return {
            "status": "unavailable",
            "reason": "No county-wide integration model supplied",
            "fire_forest_interaction": None,
            "coastal_development_risk": None,
            "climate_vulnerability_index": None,
            "integrated_risk_score": None,
        }

    def _analyze_crescent_city_intel(self) -> dict[str, Any]:
        """Map the crescent-city-intel civic contract onto the Del Norte canvas.

        Loads the machine-readable crescent-city-intel contract (schema
        ``crescent-city-geo-intel/v1``) via ``CrescentCityIntelMapper`` and
        projects its civic intelligence domains + hazard-relevant subset onto
        the H3 grid so the dashboard weights municipal-code policy by hazard
        intent. Returns a ``status``-flagged result; a missing contract is
        reported (``unavailable``) rather than fabricated.
        """
        try:
            from .crescent_city_intel import CrescentCityIntelMapper

            mapper = CrescentCityIntelMapper(h3_resolution=self.h3_resolution)
        except Exception as exc:  # pragma: no cover - defensive import gate
            logger.warning("CrescentCityIntelMapper unavailable: %s", exc)
            return {"status": "unavailable", "error": str(exc)}

        if not mapper.loaded:
            return {
                "status": "unavailable",
                "error": mapper.error or "Crescent City intel contract not loaded",
            }

        h3_cells = mapper.generate_h3_cells()
        base_result: dict[str, Any] = {
            "status": "ok",
            "schema": "crescent-city-geo-intel/v1",
            "domainCount": len(mapper.domains()),
            "domains": mapper.domain_ids(),
            "municipality": mapper.municipality_name(),
            "anchor": mapper.anchor(),
            "hazard": mapper.generate_hazard_surface(),
            "h3_resolution": self.h3_resolution,
            "h3_cells": h3_cells,
            "total_cells": len(h3_cells),
        }
        # Feed the SAME contract into the RISK / BAYES / ACT civic-intel
        # helpers so their computed hazard weights, categorical priors and
        # policy preference are surfaces on the map alongside the raw contract
        # geometry. Each module independently degrades to ``unavailable``.
        return self.enrich_civic_intel_with_module_results(
            base_result, contract=mapper.contract
        )

    @staticmethod
    def _display_hazard_tag(value: Any) -> str:
        """Collapse a producer hazard tag to one canonical (lowercase) token.

        RISK and BAYES fold qualified tags onto word boundaries (hyphen/
        underscore -> space) while ACT preserves hyphens, so the dashboard
        reconciles the three computed surfaces on a single display token.
        """
        return " ".join(
            str(value).strip().casefold().replace("_", " ").replace("-", " ").split()
        )

    def _import_civic_intel_module(self, dotted_name: str) -> Any | None:
        """Import a sibling civic-intel helper module, or None when absent.

        The sibling packages (RISK / BAYES / ACT) are not hard dependencies of
        the PLACE dashboard; when one is missing the dashboard must keep
        rendering the raw civic-intel surface and record the module result as
        ``unavailable`` rather than crash the map. Broken installed imports
        propagate so a packaging failure cannot masquerade as an absent extra.
        """
        import importlib.util

        if importlib.util.find_spec(dotted_name.split(".", 1)[0]) is None:
            logger.warning("Civic-intel helper module %s unavailable", dotted_name)
            return None
        return importlib.import_module(dotted_name)

    def enrich_civic_intel_with_module_results(
        self,
        result: dict[str, Any],
        *,
        contract: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Add RISK/BAYES/ACT computed results to a civic-intel surface dict.

        Each civic-intel consumer (``geo_infer_risk.civic_intel``,
        ``geo_infer_bayes.civic_intel`` and
        ``geo_infer_act.core.civic_intel``) parses the SAME
        ``crescent-city-geo-intel/v1`` contract and emits its own computed
        result:

        - ``riskWeights``: hazard-tag -> policy-evidence weight (RISK)
        - ``bayesPriors``: hazard-domain -> categorical prior probability (BAYES)
        - ``actPolicy``: ACT's deterministic policy preference over hazards
        - ``moduleWeights``: a reconciled per-hazard row (risk + prior +
          policy preference + action) ready for tooltips and the map panel

        ``contract`` defaults to ``CrescentCityIntelMapper``'s packaged seed
        when omitted. Every module is best-effort: an import failure or a
        malformed contract degrades that module to ``{"status": "unavailable"}``
        and the others still compute, so the map never hard-fails.
        """
        result = dict(result or {})
        if contract is None:
            try:
                from .crescent_city_intel import CrescentCityIntelMapper

                pending = CrescentCityIntelMapper(h3_resolution=self.h3_resolution)
                contract = pending.contract if pending.loaded else None
            except Exception as exc:  # pragma: no cover - defensive import gate
                logger.warning("Civic-intel contract resolve failed: %s", exc)
                contract = None

        sources: dict[str, str] = {}
        result["riskWeights"] = self._risk_results_from_contract(contract, sources)
        result["bayesPriors"] = self._bayes_results_from_contract(contract, sources)
        result["actPolicy"] = self._act_results_from_contract(contract, sources)
        result["moduleWeights"] = self._consolidate_module_weights(result, contract)
        result["moduleResults"] = {
            "status": "ok" if contract is not None else "unavailable",
            "sources": sources,
        }
        return result

    def _risk_results_from_contract(
        self, contract: dict[str, Any] | None, sources: dict[str, str]
    ) -> dict[str, Any]:
        """RISK hazard-weight surface from the shared contract (best-effort)."""
        risk_mod = self._import_civic_intel_module("geo_infer_risk.civic_intel")
        if risk_mod is None:
            sources["risk"] = "unavailable"
            return {
                "status": "unavailable",
                "error": "geo_infer_risk.civic_intel not importable",
            }
        if contract is None:
            sources["risk"] = "unavailable"
            return {"status": "unavailable", "error": "No civic-intel contract"}
        try:
            intel = risk_mod.load_crescent_city_hazard(contract)
            raw_tags = sorted(
                {
                    str(tag)
                    for domain in intel.get("hazardDomains", [])
                    for tag in (domain.get("hazardTags") or [])
                }
            )
            hazard_types = sorted({self._display_hazard_tag(t) for t in raw_tags})
            weights = risk_mod.crescent_city_hazard_weights(
                intel, hazard_types=hazard_types, default_weight=0.0
            )
            sources["risk"] = "ok" if hazard_types else "no_hazards"
            return {
                self._display_hazard_tag(str(tag)): float(weight)
                for tag, weight in weights.items()
            }
        except Exception as exc:  # pragma: no cover - contract validation path
            logger.warning("RISK civic-intel enrichment failed: %s", exc)
            sources["risk"] = "unavailable"
            return {"status": "unavailable", "error": str(exc)}

    def _bayes_results_from_contract(
        self, contract: dict[str, Any] | None, sources: dict[str, str]
    ) -> dict[str, Any]:
        """BAYES categorical-prior table from the shared contract (best-effort)."""
        bayes_mod = self._import_civic_intel_module("geo_infer_bayes.civic_intel")
        if bayes_mod is None:
            sources["bayes"] = "unavailable"
            return {
                "status": "unavailable",
                "error": "geo_infer_bayes.civic_intel not importable",
            }
        if contract is None:
            sources["bayes"] = "unavailable"
            return {"status": "unavailable", "error": "No civic-intel contract"}
        try:
            intel = bayes_mod.load_crescent_city_intel(source=contract)
            table = bayes_mod.build_hazard_prior_table(intel)
            prior = bayes_mod.build_hazard_categorical_prior(table)
            sources["bayes"] = "ok" if table else "no_hazards"
            return {
                "status": "ok",
                "priorTable": dict(table),
                "priorByDomain": prior.as_probability_table(),
            }
        except Exception as exc:  # pragma: no cover - contract validation path
            logger.warning("BAYES civic-intel enrichment failed: %s", exc)
            sources["bayes"] = "unavailable"
            return {"status": "unavailable", "error": str(exc)}

    def _act_results_from_contract(
        self, contract: dict[str, Any] | None, sources: dict[str, str]
    ) -> dict[str, Any]:
        """ACT policy-preference surface from the shared contract (best-effort)."""
        act_mod = self._import_civic_intel_module("geo_infer_act.core.civic_intel")
        if act_mod is None:
            sources["act"] = "unavailable"
            return {
                "status": "unavailable",
                "error": "geo_infer_act.core.civic_intel not importable",
            }
        if contract is None:
            sources["act"] = "unavailable"
            return {"status": "unavailable", "error": "No civic-intel contract"}
        try:
            parsed = act_mod.parse_crescent_city_intel(source=contract)
            prior = act_mod.hazard_policy_prior(parsed, seed=None, hedge_share=0.0)
            tags = list(prior.get("hazardTags") or [])
            preference_map = {
                self._display_hazard_tag(str(tag)): float(pref)
                for tag, pref in (prior.get("preference_weights") or {}).items()
            }
            sources["act"] = "ok" if parsed.get("hazardDomains") else "no_hazards"
            return {
                "status": "ok",
                "deterministic": bool(prior.get("deterministic", True)),
                "hazardTags": [self._display_hazard_tag(str(t)) for t in tags],
                "preferenceWeights": preference_map,
                "dominantHazard": self._display_hazard_tag(
                    str(prior.get("dominantHazard") or "")
                ),
                "selectedAction": self._select_act_action(prior),
            }
        except Exception as exc:  # pragma: no cover - contract validation path
            logger.warning("ACT civic-intel enrichment failed: %s", exc)
            sources["act"] = "unavailable"
            return {"status": "unavailable", "error": str(exc)}

    @staticmethod
    def _select_act_action(prior: dict[str, Any]) -> dict[str, Any]:
        """Deterministically select the ACT policy that best matches the prior.

        Runs ``PolicySelector(selection_mode=\"deterministic\")`` over one
        candidate policy per state (baseline + each hazard) on a belief axis
        aligned to the prior preferences. The baseline (all-clear) state has
        the highest preference, so the deterministic argmin over expected free
        energy selects it.
        """
        import numpy as np

        from geo_infer_act.core.policy_selection import PolicySelector

        tags = list(prior.get("hazardTags") or [])
        state_labels = ["all-clear"] + tags
        raw_preferences = prior.get("preferences")
        if raw_preferences is None or len(raw_preferences) == 0:
            preferences = np.ones(len(state_labels)) / len(state_labels)
        else:
            preferences = np.asarray(raw_preferences, dtype=float)
        if len(preferences) != len(state_labels):
            preferences = np.ones(len(state_labels)) / len(state_labels)
        selector = PolicySelector(selection_mode="deterministic")
        policies = [
            {
                "id": label,
                "exploration_bonus": 0.1,
                "predicted_beliefs": np.eye(len(state_labels))[i],
            }
            for i, label in enumerate(state_labels)
        ]
        selection = selector.select_policy(preferences, policies, preferences)
        return {
            "action": str(selection["policy"].get("id")),
            "expected_free_energy": round(float(selection["expected_free_energy"]), 4),
            "probability": round(float(selection["probability"]), 4),
        }

    def _consolidate_module_weights(
        self, result: dict[str, Any], contract: dict[str, Any] | None
    ) -> list[dict[str, Any]]:
        """Reconcile RISK / BAYES / ACT module outputs onto per-tag rows.

        Rows are keyed by the canonical display hazard tag and carry the
        computed ``riskWeight``, ``priorWeight`` (BAYES domain mean), ACT
        ``preference`` and a plain-language ``action`` so the panel and tooltip
        can surface every module's number on the same hazard axis.
        """
        risk = result.get("riskWeights")
        bayes = result.get("bayesPriors")
        act = result.get("actPolicy")
        if not isinstance(risk, dict):
            risk = {}
        if isinstance(bayes, dict) and bayes.get("status") != "unavailable":
            by_domain = bayes.get("priorByDomain") or {}
        else:
            by_domain = {}
        if isinstance(act, dict) and act.get("status") != "unavailable":
            act_prefs = act.get("preferenceWeights") or {}
            dominant = act.get("dominantHazard") or ""
        else:
            act_prefs = {}
            dominant = ""

        domain_tags: dict[str, list[str]] = {}
        if isinstance(contract, dict):
            for domain in contract.get("hazard", {}).get("relevantDomains") or []:
                did = domain.get("id")
                tags = [
                    self._display_hazard_tag(t)
                    for t in (domain.get("hazardTags") or [])
                ]
                if did:
                    domain_tags[str(did)] = tags

        rows: list[dict[str, Any]] = []
        if isinstance(risk, dict) and risk.get("status") != "unavailable":
            for tag in sorted(risk):
                try:
                    risk_weight = float(risk[tag])
                except (TypeError, ValueError):
                    continue
                matched_domains = [
                    did
                    for did, tags in domain_tags.items()
                    if tag in tags and did in by_domain
                ]
                prior_values = [float(by_domain[did]) for did in matched_domains]
                prior_weight = (
                    (sum(prior_values) / len(prior_values)) if prior_values else None
                )
                preference = act_prefs.get(tag)
                if preference is not None:
                    preference = float(preference)
                if tag == dominant:
                    action = f"mitigate dominant hazard: {dominant}"
                elif preference is not None:
                    action = "avoid"
                else:
                    action = "monitor"
                rows.append(
                    {
                        "tag": tag,
                        "riskWeight": risk_weight,
                        "priorWeight": (
                            round(prior_weight, 4) if prior_weight is not None else None
                        ),
                        "preference": (
                            round(preference, 4) if preference is not None else None
                        ),
                        "action": action,
                    }
                )
        rows.sort(key=lambda row: float(row["riskWeight"]), reverse=True)
        return rows

    @staticmethod
    def _hazard_bin_color(density: float) -> str:
        """Colour a civic-intel cell by its hazard density (0..1)."""
        if density >= 0.70:
            return "#d73027"  # high hazard
        if density >= 0.50:
            return "#fc8d59"  # medium-high
        if density >= 0.30:
            return "#fee08b"  # medium
        if density >= 0.12:
            return "#d9ef8b"  # low-medium
        return "#4575b4"  # low

    def _add_crescent_city_intel_layer(self, m: folium.Map, layer_groups: dict) -> None:
        """Add the civic-intel H3 surface + hazard-domain markers to the map.

        Rendering reads the per-cell ``hazard_density`` (colour ramp),
        ``coverage_by_domain`` (which civic policies apply) and ``hazard_tags``
        from ``analysis_results['crescent_city_intel']`` and anchors the
        hazard-domain callouts at the contract's municipal seat, so it is
        location-agnostic rather than pinned to Del Norte hard-coded points.
        """
        result = self.analysis_results.get("crescent_city_intel", {})
        if not isinstance(result, dict) or result.get("status") != "ok":
            logger.warning("No Crescent City intel surface to render (skipped).")
            return

        hazard = result.get("hazard", {})
        surface = hazard.get("domains", []) if isinstance(hazard, dict) else []
        # Computed RISK / BAYES / ACT results surface (moduleWeights is a
        # reconciled per-tag row set; see enrich_civic_intel_with_module_results).
        module_rows = result.get("moduleWeights", []) or []
        if not isinstance(module_rows, list):
            module_rows = []
        # Index hazard domains so a cell can show names + municipal-code section
        # counts for the policies that apply to it.
        domain_by_id: dict[str, Any] = {}
        for d in surface:
            dom_id = d.get("id")
            if not dom_id:
                continue
            section_count = sum(
                len(t.get("sections", []) or []) for t in (d.get("topics") or [])
            )
            domain_by_id[str(dom_id)] = {
                "name": d.get("name", str(dom_id)),
                "icon": d.get("icon", ""),
                "section_count": int(section_count),
            }

        h3_cells = result.get("h3_cells", {})
        # The module-results tooltip suffix and popup table are layer-global
        # (module_rows is not per-cell), so build them ONCE before the cell
        # loop instead of recomputing identical HTML for every polygon.
        module_tooltip_suffix = ""
        if module_rows:
            top_row = module_rows[0]
            top_risk = float(top_row.get("riskWeight", 0.0))
            top_tag = _html(top_row.get("tag", ""))
            top_action = _html(top_row.get("action", "monitor"))
            module_tooltip_suffix = (
                f" · risk {top_tag} {top_risk:.2f} · policy {top_action}"
            )
        module_popup_block = self._module_rows_popup_html(module_rows)

        for cell_id, cell_data in h3_cells.items():
            try:
                h3_boundary = h3.cell_to_boundary(cell_id)
                density = float(cell_data.get("hazard_density", 0.0))
                color = self._hazard_bin_color(density)
                applying = [
                    did
                    for did, weight in (
                        cell_data.get("coverage_by_domain") or {}
                    ).items()
                    if float(weight) >= _CIVIC_COVERAGE_THRESHOLD
                ]
                hazard_tags = cell_data.get("hazard_tags", []) or []
                tooltip = (
                    f"Civic intel · {cell_data.get('domain_coverage', 0)} domains "
                    f"apply · hazard density {density:.2f}"
                )
                tooltip += module_tooltip_suffix
                popup_html = self._civic_intel_popup(
                    cell_id,
                    density,
                    applying,
                    domain_by_id,
                    hazard_tags,
                    module_rows_block=module_popup_block,
                )
                folium.Polygon(
                    locations=[[lat, lng] for lat, lng in h3_boundary],
                    popup=folium.Popup(popup_html, max_width=320),
                    tooltip=tooltip,
                    color="black",
                    weight=1,
                    fill=True,
                    fillColor=color,
                    fillOpacity=0.55,
                ).add_to(layer_groups["crescent_city_intel"])
            except Exception as exc:  # pragma: no cover - per-cell guard
                logger.warning(f"Error rendering civic-intel cell {cell_id}: {exc}")

        # Hazard-domain callouts anchored at the contract's municipal seat
        # (falling back to Crescent City harbor geometry only if the contract
        # omits a seat).
        anchor = result.get("anchor", {}) or {}
        base_lat = float(anchor.get("latitude", 41.76))
        base_lon = float(anchor.get("longitude", -124.20))
        for idx, domain in enumerate(surface[:8]):
            # Offset markers so they do not stack exactly on one another.
            lat = base_lat + (idx % 3) * 0.004
            lon = base_lon + (idx // 3) * 0.004
            tags = _html(", ".join(domain.get("hazardTags", []) or []) or "hazard")
            coverage = float(domain.get("coverage", 0.0))
            domain_name = _html(domain.get("name", ""))
            domain_icon = _html(domain.get("icon", ""))
            popup_html = f"""\
            <div style="font-family: Arial; min-width: 220px;">
                <h4 style="color:#2266AA;">{domain_icon} {domain_name}</h4>
                <p><b>Hazard Tags:</b> {tags}</p>
                <p><b>Grid Coverage:</b> {coverage:.2f}</p>
                <p style="font-size:10px;color:#555;">Municipal-code policy weighted
by natural-hazard intent (from the crescent-city-intel contract).</p>
            </div>"""
            folium.Marker(
                location=[lat, lon],
                popup=folium.Popup(popup_html, max_width=280),
                tooltip=f"{domain_name} · {tags} · cov {coverage:.2f}",
                icon=folium.Icon(color="darkblue", icon="building", prefix="fa"),
            ).add_to(layer_groups["crescent_city_intel"])

        self._add_civic_intel_legend(m)
        self._add_civic_intel_summary_panel(m, result, surface)
        self._add_module_hazard_weights_panel(m, result)
        self._bind_civic_intel_panel_visibility(m, layer_groups["crescent_city_intel"])

    @staticmethod
    def _module_rows_popup_html(module_rows: list[dict[str, Any]]) -> str:
        """Build the RISK/BAYES/ACT module-results block for a cell popup.

        Invariant across every cell in the layer, so the caller builds it once
        and reuses it per cell. Returns an empty string when there are no rows
        (e.g. the sibling modules are unavailable), which keeps the popup
        rendering the raw contract surface alone.
        """
        if not module_rows:
            return ""
        module_sections: list[str] = []
        for row in module_rows[:4]:
            tag = _html(row.get("tag", ""))
            risk = float(row.get("riskWeight", 0.0))
            prior = row.get("priorWeight")
            prior_txt = f"{prior:.3f}" if prior is not None else "—"
            preference = row.get("preference")
            pref_txt = f"{preference:.3f}" if preference is not None else "—"
            module_sections.append(
                "<tr>"
                f'<td style="padding:2px 0;"><b>{tag}</b></td>'
                f'<td style="text-align:right;color:#d73027;">⚠ {risk:.2f}</td>'
                f'<td style="text-align:right;color:#555;">P {prior_txt}</td>'
                f'<td style="text-align:right;color:#666;">A {pref_txt}</td>'
                "</tr>"
            )
        return (
            '<div style="font-size:10px;color:#666;margin-top:6px;">'
            "Module results · RISK ⚠ / BAYES prior / ACT preference"
            "</div>"
            '<table style="font-size: 11px; width: 100%; border-collapse: collapse;">'
            f'<tr><td style="padding:2px 6px 2px 0;color:#888;"><b>hazard</b></td>'
            f'<td style="text-align:right;color:#888;"><b>risk</b></td>'
            f'<td style="text-align:right;color:#888;"><b>prior</b></td>'
            f'<td style="text-align:right;color:#888;"><b>ACT</b></td></tr>'
            f"{''.join(module_sections)}</table>"
        )

    def _civic_intel_popup(
        self,
        cell_id: str,
        density: float,
        applying: list[str],
        domain_by_id: dict[str, Any],
        hazard_tags: list[str],
        module_rows_block: str = "",
    ) -> str:
        """Build a clean, information-dense popup for a civic-intel cell.

        ``module_rows_block`` is the pre-built RISK/BAYES/ACT module-results
        table (see ``_module_rows_popup_html``) so the popup surfaces, alongside
        the raw contract coverage, each module's computed risk weight, Bayesian
        prior and ACT policy preference for the hazards that apply. All
        contract-derived strings are HTML-escaped.
        """
        if not applying:
            domain_rows = '<tr><td colspan="2" style="color:#999;padding:2px 6px;">no policy applies</td></tr>'
        else:
            rows: list[str] = []
            for did in applying:
                meta = domain_by_id.get(did) or {}
                name = _html(meta.get("name", did))
                sections = meta.get("section_count", 0)
                rows.append(
                    "<tr>"
                    f'<td style="padding:2px 6px 2px 0;"><b>{name}</b></td>'
                    f'<td style="text-align:right;color:#555;">{sections} §</td>'
                    "</tr>"
                )
            domain_rows = "".join(rows)
        tags_txt = ", ".join(_html(t) for t in hazard_tags) or "—"
        cell_id_esc = _html(cell_id)
        return f"""\
        <div style="font-family: Arial; min-width: 260px;">
            <h4 style="color: #2255AA; margin: 0 0 8px 0;">🏛️ Civic Intel — coverage</h4>
            <table style="font-size: 11px; width: 100%; border-collapse: collapse;">
                <tr><td style="padding:2px 6px 2px 0;"><b>H3 Index:</b></td><td style="text-align:right;font-family:monospace;">{cell_id_esc}</td></tr>
                <tr><td style="padding:2px 6px 2px 0;"><b>Hazard Density:</b></td><td style="text-align:right;">{density:.2f}</td></tr>
                <tr><td style="padding:2px 6px 2px 0;"><b>Domains Applying:</b></td><td style="text-align:right;">{len(applying)}</td></tr>
                <tr><td style="padding:2px 6px 2px 0;"><b>Hazard Tags:</b></td><td style="text-align:right;">{tags_txt}</td></tr>
            </table>
            <hr style="margin:6px 0;border:none;border-top:1px solid #ddd;">
            <div style="font-size:10px;color:#666;">Civic policy section coverage</div>
            <table style="font-size: 11px; width: 100%; border-collapse: collapse;">{domain_rows}</table>
            {module_rows_block}
        </div>"""

    def _add_civic_intel_legend(self, m: folium.Map) -> None:
        """Add a small colour-ramp legend for the civic-intel hazard layer."""
        legend_html = f"""\
        <div id="{_CIVIC_LEGEND_ID}" style="display: none;
            position: fixed; bottom: 20px; left: 20px;
            background: rgba(255,255,255,0.95); border: 1px solid #ccc;
            border-radius: 6px; padding: 8px 12px; font-family: Arial;
            font-size: 11px; z-index: 1000; box-shadow: 0 2px 6px rgba(0,0,0,0.25);">
            <div style="font-weight: bold; margin-bottom: 5px;">🏛️ Civic-Intel Hazard Density</div>
            <div style="display:flex; align-items:center; gap:4px;">
                <span style="width:14px;height:14px;background:#4575b4;display:inline-block;"></span><span style="margin-right:6px;">low</span>
                <span style="width:14px;height:14px;background:#d9ef8b;display:inline-block;"></span><span style="margin-right:6px;">med-low</span>
                <span style="width:14px;height:14px;background:#fee08b;display:inline-block;"></span><span style="margin-right:6px;">med</span>
                <span style="width:14px;height:14px;background:#fc8d59;display:inline-block;"></span><span style="margin-right:6px;">med-high</span>
                <span style="width:14px;height:14px;background:#d73027;display:inline-block;"></span><span>high</span>
            </div>
        </div>"""
        m_root: Any = m.get_root()
        m_root.html.add_child(folium.Element(legend_html))

    def _add_civic_intel_summary_panel(
        self, m: folium.Map, result: dict[str, Any], surface: list[dict[str, Any]]
    ) -> None:
        """Render a summary panel of the top hazard-relevant civic domains."""
        if not surface:
            return
        municipality = _html(result.get("municipality") or "Municipality")
        top = sorted(
            surface, key=lambda d: float(d.get("coverage", 0.0)), reverse=True
        )[:4]
        rows = "".join(
            (
                f'<div style="display:flex;justify-content:space-between;'
                f'align-items:center;margin:3px 0;">'
                f"<span>{_html(d.get('icon', ''))} {_html(d.get('name', ''))}</span>"
                f'<span style="color:{color};font-weight:bold;">{float(d.get("coverage", 0)):.2f}</span></div>'
            )
            for d, color in zip(top, ["#d73027", "#fc8d59", "#fee08b", "#d9ef8b"])
        )
        panel = f"""\
        <div id="{_CIVIC_SUMMARY_ID}" style="display: none;
            position: fixed; bottom: 20px; right: 20px;
            background: rgba(255,255,255,0.95); border: 1px solid #ccc;
            border-radius: 6px; padding: 10px 14px; font-family: Arial;
            font-size: 12px; z-index: 1000; min-width: 200px;
            box-shadow: 0 2px 6px rgba(0,0,0,0.25);">
            <div style="font-weight: bold; margin-bottom: 6px;">🏛️ Top Hazard Domains — {municipality}</div>
            <div style="font-size:10px;color:#888;margin-bottom:4px;">mean municipal-code coverage score (0–1)</div>
            {rows}
        </div>"""
        m_root: Any = m.get_root()
        m_root.html.add_child(folium.Element(panel))

    def _add_module_hazard_weights_panel(
        self, m: folium.Map, result: dict[str, Any]
    ) -> None:
        """Render the RISK / BAYES / ACT computed module-results panel.

        Surfaces the reconciled hazard rows (risk weight, Bayesian prior,
        ACT preference + action) computed from the shared civic-intel contract
        by the three sibling modules. Skips silently when no module rows are
        present (e.g. the sibling packages are unavailable offline).
        """
        module_rows = result.get("moduleWeights", []) or []
        if not isinstance(module_rows, list) or not module_rows:
            return
        module_names = result.get("moduleResults", {}).get("sources", {})
        footer = (
            " · ".join(
                f"{_html(name)}: {_html(state)}" for name, state in module_names.items()
            )
            if module_names
            else ""
        )
        rows = "".join(
            (
                f'<div style="display:flex;justify-content:space-between;'
                f'align-items:center;margin:3px 0;gap:6px;">'
                f'<span style="flex:1;"><b>{_html(row.get("tag", ""))}</b> '
                f'<span style="color:#888;font-size:10px;">{_html(row.get("action", ""))}</span></span>'
                f'<span style="color:#d73027;font-weight:bold;width:44px;text-align:right;">'
                f"{float(row.get('riskWeight', 0)):.2f}</span>"
                f'<span style="color:#557;width:44px;text-align:right;">'
                f"{row.get('priorWeight', 0) if row.get('priorWeight') is not None else 0:.3f}</span>"
                f'<span style="color:#666;width:44px;text-align:right;">'
                f"{row.get('preference', 0) if row.get('preference') is not None else 0:.2f}</span>"
                f"</div>"
            )
            for row in module_rows[:5]
        )
        header = (
            '<div style="display:flex;">'
            '<span style="flex:1;">hazard</span>'
            '<span style="width:44px;text-align:right;">RISK</span>'
            '<span style="width:44px;text-align:right;">PRIOR</span>'
            '<span style="width:44px;text-align:right;">ACT</span>'
            "</div>"
        )
        panel = f"""\
        <div id="{_CIVIC_MODULE_SUMMARY_ID}" style="display: none;
            position: fixed; bottom: 20px; right: 240px;
            background: rgba(255,255,255,0.95); border: 1px solid #ccc;
            border-radius: 6px; padding: 10px 14px; font-family: Arial;
            font-size: 12px; z-index: 1000; min-width: 260px;
            box-shadow: 0 2px 6px rgba(0,0,0,0.25);">
            <div style="font-weight: bold; margin-bottom: 6px;">🧮 Module Hazard Weights</div>
            <div style="font-size:10px;color:#888;margin-bottom:4px;">RISK weight · BAYES prior · ACT preference</div>
            {header}
            {rows}
            {('<div style="font-size:9px;color:#aaa;margin-top:6px;">' + footer + "</div>") if footer else ""}
        </div>"""
        m_root: Any = m.get_root()
        m_root.html.add_child(folium.Element(panel))

    def _bind_civic_intel_panel_visibility(
        self, m: folium.Map, civic_layer: folium.FeatureGroup
    ) -> None:
        """Show civic panels exactly when the civic overlay is visible."""
        map_name = m.get_name()
        layer_name = civic_layer.get_name()
        script = f"""
        window.addEventListener("load", function () {{
            var civicMap = {map_name};
            var civicLayer = {layer_name};
            var civicPanelIds = ["{_CIVIC_LEGEND_ID}", "{_CIVIC_SUMMARY_ID}", "{_CIVIC_MODULE_SUMMARY_ID}"];

            function setCivicPanelsVisible(visible) {{
                civicPanelIds.forEach(function (id) {{
                    var panel = document.getElementById(id);
                    if (panel) {{
                        panel.style.display = visible ? "block" : "none";
                    }}
                }});
            }}

            setCivicPanelsVisible(civicMap.hasLayer(civicLayer));
            civicMap.on("overlayadd", function (event) {{
                if (event.layer === civicLayer) {{
                    setCivicPanelsVisible(true);
                }}
            }});
            civicMap.on("overlayremove", function (event) {{
                if (event.layer === civicLayer) {{
                    setCivicPanelsVisible(false);
                }}
            }});
        }});
        """
        m_root: Any = m.get_root()
        m_root.script.add_child(folium.Element(script))

    def _generate_h3_spatial_analysis(self) -> dict[str, Any]:
        """Join exact, same-resolution cells without inventing a county risk score."""
        cells: dict[str, dict[str, Any]] = {}
        # Each producer owns its own measurement. In particular the forest
        # producer calls the mean NDVI "forest_health_score".
        for domain, fields in (
            ("forest_health", ("forest_health_score", "forest_health_index")),
            (
                "coastal_resilience",
                ("coastal_vulnerability_score", "coastal_vulnerability"),
            ),
            ("fire_risk", ("fire_risk_score",)),
        ):
            result = _mapping(self.analysis_results.get(domain))
            if domain == "coastal_resilience" and _synthetic_source(
                _sources(result).get("shoreline_change")
            ):
                # The county analyzer derives these cells from erosion transects.
                continue
            nested = _mapping(result.get("spatial_data"))
            rows = _mapping(result.get("h3_cells")) or _mapping(nested.get("h3_cells"))
            for key, row in rows.items():
                if not self._local_cell(key) or not isinstance(row, dict):
                    continue
                values = {}
                for name in fields:
                    minimum = -1 if name == "forest_health_score" else 0
                    value = _number(row.get(name), minimum, 1)
                    if value is not None:
                        values[name] = value
                if not values:
                    continue
                cell = cells.setdefault(
                    key, {"data_sources": [], "analysis_domains": []}
                )
                cell.update(values)
                cell["analysis_domains"].append(domain)
                sources = row.get("data_sources")
                if isinstance(sources, list):
                    for source in sources:
                        if (
                            isinstance(source, str)
                            and source not in cell["data_sources"]
                        ):
                            cell["data_sources"].append(source)
        return {
            "status": "ok" if cells else "no_data",
            "h3_cells": cells,
            "resolution": self.h3_resolution,
            "total_cells": len(cells),
            "coverage_area_km2": sum(h3.cell_area(cell, unit="km^2") for cell in cells),
        }

    def _local_cell(self, key: Any) -> bool:
        return (
            isinstance(key, str)
            and h3.is_valid_cell(key)
            and h3.get_resolution(key) == self.h3_resolution
        )

    def _engine(self) -> InteractiveVisualizationEngine:
        """Support rendering archived results without loading or fetching a project."""
        if self.viz_engine is None:
            bounds = {
                name: getattr(self.location_bounds, name)
                for name in ("north", "south", "east", "west")
            }
            self.viz_engine = InteractiveVisualizationEngine(
                {"location": {"bounds": bounds}}, self.output_dir, self.h3_resolution
            )
        return self.viz_engine

    def generate_comprehensive_dashboard(self) -> str:
        """
        Generate comprehensive interactive dashboard with all analysis results.

        Returns:
            Path to generated HTML dashboard file
        """
        logger.info("Generating comprehensive interactive dashboard...")

        # Create the comprehensive map
        center_lat, center_lon = self.location_bounds.center()

        # Create base map with professional styling
        m = folium.Map(
            location=[center_lat, center_lon],
            zoom_start=10,
            tiles="CartoDB positron",
            attr="© CartoDB, © OpenStreetMap contributors",
        )

        # Create layer groups for different analysis domains
        layer_groups = self._create_advanced_layer_groups()

        # Add H3 spatial analysis layer
        self._add_h3_analysis_layer(m, layer_groups)

        # Add forest health layers
        self._add_forest_health_layers(m, layer_groups)

        # Add coastal resilience layers
        self._add_coastal_resilience_layers(m, layer_groups)

        # Add fire risk layers
        self._add_fire_risk_layers(m, layer_groups)

        # Add integration analysis layers
        self._add_integration_layers(m, layer_groups)

        # Add Crescent City civic-intel layer (from the crescent-city-intel contract)
        self._add_crescent_city_intel_layer(m, layer_groups)

        # The shared renderer also builds clusters for empty inputs. Expose
        # a layer only when it has a feature or a populated cluster.
        available = 0
        for group in layer_groups.values():
            if any(
                not isinstance(child, MarkerCluster) or child._children
                for child in group._children.values()
            ):
                group.add_to(m)
                available += 1

        # A Leaflet layer control lets the user toggle the individual layers
        # (required for the off-by-default civic-intel layer to be viewable).
        folium.LayerControl(collapsed=True).add_to(m)

        # Add dashboard title and metadata
        self._add_dashboard_header(m, available)

        # Generate output filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        dashboard_filename = f"del_norte_comprehensive_dashboard_{timestamp}.html"
        dashboard_path = self.output_dir / dashboard_filename

        # Save the map
        m.save(str(dashboard_path))

        # Write a deterministic visualization receipt alongside the dashboard so
        # the HTML artifact is auditable (input hash, H3 version, accessibility).
        try:
            write_visualization_receipt(
                artifact_path=dashboard_path,
                input_payload={
                    "analysis_results": self.analysis_results,
                    "processed_data": self.processed_data,
                    "h3_resolution": self.h3_resolution,
                    "center": [center_lat, center_lon],
                },
                schema_version="geo-infer-place-del-norte-visualization/v1",
                title_marker="Del Norte County Comprehensive Dashboard",
                extra={"location": "Del Norte County, CA"},
            )
        except Exception as receipt_err:
            logger.warning(f"Could not write dashboard receipt: {receipt_err}")

        logger.info(f"Comprehensive dashboard generated: {dashboard_path}")
        return str(dashboard_path)

    def _create_advanced_layer_groups(self) -> dict[str, folium.FeatureGroup]:
        """Create advanced layer groups for the dashboard."""
        return {
            "h3_analysis": folium.FeatureGroup(
                name="🔷 H3 Spatial Analysis", show=True
            ),
            "forest_health": folium.FeatureGroup(name="🌲 Forest Health", show=True),
            "coastal_resilience": folium.FeatureGroup(
                name="🌊 Coastal Resilience", show=True
            ),
            "fire_risk": folium.FeatureGroup(name="🔥 Fire Risk", show=True),
            "integration": folium.FeatureGroup(
                name="🔗 Cross-Domain Integration", show=False
            ),
            "crescent_city_intel": folium.FeatureGroup(
                name="🏛️ Crescent City Civic Intel", show=False
            ),
        }

    def _add_h3_analysis_layer(self, m: folium.Map, layer_groups: dict) -> None:
        """Display available measurements separately. Missing values are not zeros."""
        aggregation = self.analysis_results.get("h3_aggregation")
        if not isinstance(aggregation, dict):
            aggregation = self._generate_h3_spatial_analysis()
        for key, row in _mapping(aggregation.get("h3_cells")).items():
            if not self._local_cell(key) or not isinstance(row, dict):
                continue
            fields = (
                ("integration_score", "Integration score", ".3f", ""),
                ("fire_risk_score", "Fire risk score", ".3f", ""),
                ("forest_health_score", "Mean NDVI", ".3f", ""),
                ("forest_health_index", "Forest health index", ".3f", ""),
                ("coastal_vulnerability_score", "Coastal vulnerability", ".3f", ""),
            )
            values: dict[str, Any] = {}
            for name, *_ in fields:
                raw = row.get(name)
                if name == "coastal_vulnerability_score" and raw is None:
                    raw = row.get("coastal_vulnerability")
                value = _number(raw, -1 if name == "forest_health_score" else 0, 1)
                if value is not None:
                    values[name] = value
            if not values:
                continue
            values["area"] = h3.cell_area(key, unit="km^2")
            folium.Polygon(
                locations=h3.cell_to_boundary(key),
                popup=_popup(
                    "H3 cell " + key,
                    values,
                    (*fields, ("area", "Cell area", ".3f", " km²")),
                ),
                tooltip="H3 observations",
                color="#28536b",
                weight=1,
                fill=True,
                fill_opacity=0.24,
            ).add_to(layer_groups["h3_analysis"])

    def _add_forest_health_layers(self, m: folium.Map, layer_groups: dict) -> None:
        """Accept the analyzer's acquisition envelope and older flat plot lists."""
        result = _mapping(self.analysis_results.get("forest_health"))
        sources = _sources(result)
        if "forest_inventory" not in sources:
            plots = _records(result.get("forest_plots", result.get("sites")))
            sources = {
                "forest_inventory": {
                    "forest_plots": [
                        {**row, "plot_id": row.get("plot_id", row.get("site_id"))}
                        for row in plots
                    ]
                }
            }
        self._engine()._add_forest_health_layers(m, layer_groups, sources)

    def _add_coastal_resilience_layers(self, m: folium.Map, layer_groups: dict) -> None:
        """A station marker requires matching metadata and water level records."""
        result = _mapping(self.analysis_results.get("coastal_resilience"))
        sources = dict(_sources(result))
        if "tide_gauges" not in sources:
            tide = _mapping(self.processed_data.get("tide_data"))
            station = _text(_mapping(tide.get("metadata")).get("id"))
            if station and "series" not in tide:
                tide = {"series": {station: tide}, "time_zone": tide.get("time_zone")}
            sources["tide_gauges"] = tide
        self._engine()._add_coastal_resilience_layers(
            m,
            layer_groups,
            {
                "data_sources": sources,
                "erosion_analysis": result.get("erosion_analysis"),
            },
        )

    def _add_fire_risk_layers(self, m: folium.Map, layer_groups: dict) -> None:
        """Distinguish reported weather stations, snapshot proxies and perimeter geometry."""
        sources = _sources(self.analysis_results.get("fire_risk"))
        self._engine()._add_fire_risk_layers(m, layer_groups, sources)
        stations = self.processed_data.get("weather_stations")
        if isinstance(stations, dict):
            stations = stations.get("stations")
        for station in _records(stations):
            point = _point(
                {"lat": station.get("latitude"), "lon": station.get("longitude")}
            )
            name = _text(station.get("station_id"))
            if not point or not name:
                continue
            folium.Marker(
                location=[point["lat"], point["lon"]],
                popup=_popup(
                    "Weather station", {"id": name}, (("id", "Station ID", "", ""),)
                ),
                tooltip="Weather station",
                icon=folium.Icon(color="orange", icon="thermometer", prefix="fa"),
            ).add_to(layer_groups["fire_risk"])

        fire = _mapping(
            sources.get("fire_perimeters", self.processed_data.get("fire_perimeters"))
        )
        features = []
        for feature in _records(fire.get("features")):
            geometry = _perimeter_geometry(feature.get("geometry"))
            if geometry:
                features.append(
                    {"type": "Feature", "geometry": geometry, "properties": {}}
                )
        if features:
            folium.GeoJson(
                {"type": "FeatureCollection", "features": features},
                name="Reported fire perimeters",
                style_function=lambda _: {
                    "color": "#ac4520",
                    "weight": 2,
                    "fillOpacity": 0.2,
                },
            ).add_to(layer_groups["fire_risk"])

    def _add_integration_layers(self, m: folium.Map, layer_groups: dict) -> None:
        """Accept explicit integration inputs only, never hardcoded hotspots."""
        result = _mapping(self.analysis_results.get("integration"))
        self._engine()._add_integration_layers(m, layer_groups, result)

    def _add_dashboard_header(self, m: folium.Map, available: int) -> None:
        """Leave the Leaflet layer picker and zoom buttons accessible."""
        title = "Del Norte County Comprehensive Dashboard"
        generated = datetime.now().strftime("%Y-%m-%d %H:%M")
        note = (
            f"{available} populated layers. Observation times may differ."
            if available
            else "No mapped observations. Check source coverage and coordinates."
        )
        header = f"""
        <details id="comprehensive-control-panel" open style="
            position:fixed;top:10px;left:58px;max-width:calc(100vw - 146px);
            background:#164b41;color:white;padding:10px 14px;border-radius:8px;
            font:14px/1.5 system-ui,sans-serif;z-index:900;">
            <summary style="cursor:pointer;font-weight:bold">{title}</summary>
            Map generated {generated} · H3 resolution {self.h3_resolution}<br>
            <small>{note}</small>
        </details>
        """
        root: Any = m.get_root()
        root.header.add_child(folium.Element(f"<title>{title}</title>"))
        root.html.add_child(folium.Element(header))

    def export_analysis_results(self) -> str:
        """
        Export comprehensive analysis results to JSON.

        Returns:
            Path to exported results file
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        results_filename = f"del_norte_analysis_results_{timestamp}.json"
        results_path = self.output_dir / results_filename

        export_data = {
            "metadata": {
                "location": "Del Norte County, CA",
                "analysis_timestamp": datetime.now().isoformat(),
                "h3_resolution": self.h3_resolution,
                "data_sources": list(self.real_data.keys()),
            },
            "configuration": {
                "location_bounds": {
                    "north": self.location_bounds.north,
                    "south": self.location_bounds.south,
                    "east": self.location_bounds.east,
                    "west": self.location_bounds.west,
                }
            },
            "data_fetch_results": {
                source: {"success": response.success, "error": response.error}
                for source, response in self.real_data.items()
            },
            "analysis_results": self.analysis_results,
        }

        with open(results_path, "w") as f:
            json.dump(export_data, f, indent=2, default=str)

        # Write a deterministic visualization receipt alongside the JSON export
        # so the artifact is auditable (input hash, H3 version, accessibility).
        try:
            write_visualization_receipt(
                artifact_path=results_path,
                input_payload=export_data,
                schema_version="geo-infer-place-del-norte-export/v1",
            )
        except Exception as receipt_err:
            logger.warning(f"Could not write export receipt: {receipt_err}")

        logger.info(f"Analysis results exported to: {results_path}")
        return str(results_path)

    def run_analysis(self) -> dict[str, Any]:
        """Convenience wrapper: init analyzers, run all domains, generate HTML dashboard.

        Handles configuration and data-fetch failures gracefully so tests can run
        without live API access or a configured location config file.

        Returns:
            Dictionary with results from all analysis domains plus ``integrated_risk``
            and ``seismic_hazard`` keys.
        """
        try:
            self.load_configuration()
        except Exception as exc:
            logger.warning("Configuration load failed (using defaults): %s", exc)
            self._init_analyzers_with_defaults()

        if not getattr(self, "processed_data", None):
            try:
                self.fetch_real_data()
            except Exception as exc:
                logger.warning("Data fetch failed (using empty): %s", exc)
                self.processed_data = {}

        results: dict[str, Any] = {}

        # Forest health
        try:
            results["forest_health"] = self.forest_analyzer.run_analysis()
        except Exception as exc:
            logger.warning("Forest analysis failed: %s", exc)
            results["forest_health"] = {"status": "unavailable", "error": str(exc)}

        # Coastal resilience
        try:
            results["coastal_resilience"] = self.coastal_analyzer.run_analysis()
        except Exception as exc:
            logger.warning("Coastal analysis failed: %s", exc)
            results["coastal_resilience"] = {"status": "unavailable", "error": str(exc)}

        # Fire risk
        try:
            results["fire_risk"] = self.fire_analyzer.run_analysis()
        except Exception as exc:
            logger.warning("Fire risk analysis failed: %s", exc)
            results["fire_risk"] = {"status": "unavailable", "error": str(exc)}

        # Seismic hazard
        try:
            from .seismic_hazard_analyzer import SeismicHazardAnalyzer
            from geo_infer_place.utils.integration import DelNorteDataIntegrator

            seismic_config = {
                "location": {
                    "bounds": {
                        "west": -124.408,
                        "south": 41.458,
                        "east": -123.536,
                        "north": 42.006,
                    }
                },
                "spatial": {"h3_resolution": self.h3_resolution},
            }
            seismic_analyzer = SeismicHazardAnalyzer(
                config=seismic_config,
                data_integrator=DelNorteDataIntegrator(),
                output_dir=self.output_dir,
            )
            results["seismic_hazard"] = seismic_analyzer.run_analysis()
        except Exception as exc:
            logger.warning("Seismic analysis failed: %s", exc)
            results["seismic_hazard"] = {"status": "unavailable", "error": str(exc)}

        results["integration"] = self._analyze_cross_domain_interactions()
        results["integrated_risk"] = results["integration"]["integrated_risk_score"]
        # Bind the receipt and map to this run, before adding the output path.
        self.analysis_results = dict(results)
        self.analysis_results["h3_aggregation"] = self._generate_h3_spatial_analysis()
        results["h3_aggregation"] = self.analysis_results["h3_aggregation"]

        # Generate HTML dashboard
        try:
            html_path = self.generate_comprehensive_dashboard()
            results["dashboard_html"] = html_path
        except Exception as exc:
            logger.warning("Dashboard HTML generation failed: %s", exc)

        return results

    def _init_analyzers_with_defaults(self) -> None:
        """Initialize analyzers with default Del Norte County config on load failure."""
        from geo_infer_place.utils.integration import DelNorteDataIntegrator

        default_config: dict[str, Any] = {
            "location": {
                "bounds": {
                    "west": -124.408,
                    "south": 41.458,
                    "east": -123.536,
                    "north": 42.006,
                }
            },
            "spatial": {"h3_resolution": self.h3_resolution},
            "analyses": {},
        }
        integrator = DelNorteDataIntegrator()

        self.forest_analyzer = ForestHealthMonitor(
            config=default_config,
            data_integrator=integrator,
            spatial_processor=None,
            output_dir=self.output_dir,
        )
        self.coastal_analyzer = CoastalResilienceAnalyzer(
            config=default_config,
            data_integrator=integrator,
            spatial_processor=None,
            output_dir=self.output_dir,
        )
        self.fire_analyzer = FireRiskAssessor(
            config=default_config,
            data_integrator=integrator,
            spatial_processor=None,
            output_dir=self.output_dir,
        )
        self.location_bounds = _DefaultLocationBounds()
        self.config = default_config
        self.viz_engine = None
        self.processed_data = {}

    def generate_summary_report(self) -> str:
        """
        Generate a summary report of the analysis.

        Returns:
            Summary report as string
        """
        successful_data_sources = sum(
            1 for response in self.real_data.values() if response.success
        )
        total_data_sources = len(self.real_data)

        if "h3_aggregation" in self.analysis_results:
            h3_data = self.analysis_results["h3_aggregation"]
            total_h3_cells = h3_data.get("total_cells", 0)
            coverage_area = h3_data.get("coverage_area_km2", 0)
        else:
            total_h3_cells = 0
            coverage_area = 0

        def status(name: str) -> str:
            domain = _mapping(self.analysis_results.get(name))
            return str(
                domain.get("status") or ("reported" if domain else "unavailable")
            )

        def score(key: str) -> str:
            value = _number(
                _mapping(self.analysis_results.get("integration")).get(key), 0, 1
            )
            return "unavailable" if value is None else f"{value:.2f}"

        summary = f"""
Del Norte County Comprehensive Analysis Summary
=============================================

Analysis Date: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
Location: Del Norte County, California

Data Integration:
- Successful batch fetches: {successful_data_sources}/{total_data_sources}
- Successful batch responses: {[source for source, response in self.real_data.items() if response.success]}

Spatial Analysis:
- H3 Resolution: {self.h3_resolution}
- Total H3 Cells: {total_h3_cells}
- Coverage Area: {coverage_area:.2f} km²

Analysis Domains:
- Forest Health Monitoring: {status("forest_health")}
- Coastal Resilience Assessment: {status("coastal_resilience")}
- Fire Risk Assessment: {status("fire_risk")}
- Cross-Domain Integration: {status("integration")}

County-wide scores:
- Climate Vulnerability Index: {score("climate_vulnerability_index")}
- Integrated Risk Score: {score("integrated_risk_score")}

Generated by GEO-INFER Del Norte County Dashboard
        """

        return summary.strip()
