# GEO-INFER-PLACE API Reference

Complete API reference for the `geo_infer_place` package.

## PlaceInterface

**Module**: `geo_infer_place.core.place_interface`

Unified entry point for place-based analysis. Orchestrates location-specific analyzers, data acquisition, temporal analysis, and quality management.

### Constructor

```python
PlaceInterface(
    location: str = "del_norte",
    config: Optional[Dict[str, Any]] = None,
    output_dir: Optional[str] = None,
    counties: Optional[List[str]] = None,
)
```

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `location` | `str` | `"del_norte"` | Location key (`"del_norte"` or `"cascadia"`) |
| `config` | `Optional[Dict]` | `None` | Override configuration; replaces preset defaults |
| `output_dir` | `Optional[str]` | `None` | Output directory path; defaults to `./<location>_output` under the current working directory |
| `counties` | `Optional[List[str]]` | `None` | County filter for Cascadia (format: `"STATE:County"`) |

**Raises**: `ValueError` if location key is not in `LOCATION_PRESETS`.

**Attributes**:
- `location` (`str`): Location key.
- `location_name` (`str`): Human-readable location name.
- `config` (`Dict`): Active configuration dictionary.
- `output_dir` (`Path`): Output directory path.
- `counties` (`Optional[List[str]]`): County filter list.

### Properties (Lazy-Initialized)

#### `integrator`

Data integrator with wrapped API clients (CAL FIRE, NOAA, USGS). Initialized on first access.

#### `data_manager`

`PlaceDataManager` instance for data quality validation and provenance tracking. Bridges GEO-INFER-DATA when available.

#### `temporal`

`PlaceTemporalAnalyzer` instance for trend detection and anomaly analysis. Bridges GEO-INFER-TIME when available.

### Methods

#### `get_analyzer(name: str) -> Any`

Get or create a named analyzer. Supported analyzers:

| Name | Class | Description |
|------|-------|-------------|
| `"forest_health"` | `ForestHealthMonitor` | Forest canopy, NDVI, biomass health |
| `"coastal_resilience"` | `CoastalResilienceAnalyzer` | Coastal vulnerability and erosion |
| `"fire_risk"` | `FireRiskAssessor` | Wildfire risk scoring |
| `"seismic_hazard"` | `SeismicHazardAnalyzer` | Earthquake and fault exposure |

**Returns**: Analyzer instance, or `None` if not implemented for the location.

The Del Norte `FireRiskAssessor` computes a snapshot proxy from measured
air temperature, relative humidity, and wind speed. Results retain the
`fire_weather_index` and `mean_fwi` keys for compatibility. When the
NOAA observation includes a valid GeoJSON point, the dashboard can map
the measurement and labels it **Fire weather proxy (snapshot-based)**.
Observations without coordinates remain available for the analysis but
do not create map markers. The NOAA wrapper preserves the provider's
`wind_speed` and `wind_speed_unit`. It converts km/h, m/s, knots or mph to
`wind_speed_kmh` for display. The proxy converts that value to mph. Missing
or ambiguous nonzero wind measurements prevent scoring. Legacy custom
integrators that only supply `wind_speed` must use m/s. The distribution
bins are local PLACE score bands. The daily Canadian Fire Weather Index in
[GEO-INFER-FOREST](../../GEO-INFER-FOREST/docs/api_reference.md#daily-fire-weather-at-one-station) also uses rainfall and
prior moisture codes. Use that daily model when those inputs are available.

#### `run_full_analysis(analyzers: Optional[List[str]] = None, include_temporal: bool = True) -> Dict[str, Any]`

Run all configured analyzers and return unified results.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `analyzers` | `Optional[List[str]]` | `None` | Analyzer names to run; defaults to all for location |
| `include_temporal` | `bool` | `True` | Run temporal analysis on applicable data |

**Returns**: Dictionary with keys:
- `location` (`str`): Location name.
- `timestamp` (`str`): ISO 8601 timestamp.
- `config` (`Dict`): Analysis configuration.
- `analyses` (`Dict[str, Any]`): Per-analyzer results.
- `temporal_analysis` (`Dict[str, Any]`): Trend and anomaly results.
- `data_quality` (`Dict[str, Any]`): Per-analyzer quality reports.
- `provenance` (`List`): Data provenance log.

Results are saved to `<output_dir>/<location>_full_analysis_<timestamp>.json`.

#### `get_earthquakes(bbox: Optional[tuple] = None) -> Dict[str, Any]`

Fetch recent earthquakes for the location from USGS.

#### `get_cascadia_seismicity(days: int = 30) -> Dict[str, Any]`

Fetch Cascadia-wide seismicity data from USGS.

#### `get_tide_data(stations: Optional[List[str]] = None, time_range: Optional[tuple] = None) -> Dict[str, Any]`

Fetch tide gauge data from NOAA in UTC. The response retains raw station
payloads in `series` and records the timestamp basis in `time_zone`.

#### `get_fire_perimeters(bbox: Optional[tuple] = None, start_year: Optional[int] = None) -> Dict[str, Any]`

Fetch fire perimeter data from CAL FIRE.

#### `get_weather(station_id: str = "KCEC") -> Dict[str, Any]`

Fetch current weather observations from NOAA.

#### `status() -> Dict[str, Any]`

Return status of all components including module availability, initialized analyzers, and cache statistics.

---

## PlaceDataManager

**Module**: `geo_infer_place.core.module_bridge`

Data quality validation and provenance tracking. Bridges GEO-INFER-DATA module when available; provides standalone fallback otherwise.

**Attributes**:
- `has_data_module` (`bool`): Whether GEO-INFER-DATA is installed.

### Methods

#### `validate_dataset(data: Any, name: str = "unnamed") -> Dict`

Validate dataset quality. Returns completeness and anomaly metrics.

#### `log_provenance(source_name: str, metadata: Optional[Dict] = None) -> None`

Record provenance metadata for a data processing step.

#### `get_provenance() -> List`

Return accumulated provenance log.

---

## PlaceTemporalAnalyzer

**Module**: `geo_infer_place.core.module_bridge`

Temporal trend detection and anomaly analysis. Bridges GEO-INFER-TIME module when available.

**Attributes**:
- `has_time_module` (`bool`): Whether GEO-INFER-TIME is installed.

### Methods

#### `analyze_tide_trends(tide_data: Dict) -> Dict`

Analyze tide gauge data in observation order after sorting by UTC instant.
Legacy inputs can supply explicit UTC offsets. Naive timestamps require the
UTC marker from acquisition. Malformed observations are skipped, and stations
with fewer than two usable observations or duplicate instants return an error.

#### `analyze_seismic_rates(csz_data: Dict) -> Dict`

Analyze seismic event rates for temporal patterns.

### Replay the archived Crescent City tide levels

The [NOAA CO-OPS archive](../locations/del_norte_county/del_norte_dashboard/tide_levels_20260125_162113.json)
contains preliminary six-minute water levels for station 9419750. Its timestamp
strings omit the time basis. This replay assumes Crescent City local standard
time (UTC−08:00) for this archive, then converts a copy to UTC. The observation
values and NOAA quality fields are preserved.

Run from the configured GEO_INFER root. The command uses the
[native I/O profile](../../GEO-INFER-TEST/docs/native_io_profiles.md) on Linux.
On other platforms use `uv run --frozen --no-sync python -` as the launcher.

```bash
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- python - <<'PY'
import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from geo_infer_place.core.module_bridge import PlaceTemporalAnalyzer

archive = (
    Path("GEO-INFER-PLACE/locations/del_norte_county/del_norte_dashboard")
    / "tide_levels_20260125_162113.json"
)
raw = archive.read_bytes()
assert hashlib.sha256(raw).hexdigest() == (
    "454c071844295fa9329e815c93e6b1c2be37cf14bd1e7ca4c4741b32fa768a02"
)
rows = json.loads(raw)["observations"]
assert len(rows) == 1603 and all(row["q"] == "p" for row in rows)

station = "9419750"
analyzer = PlaceTemporalAnalyzer()
unknown = analyzer.analyze_tide_trends({"series": {station: {"data": rows}}})
assert unknown[station] == {"error": "no_valid_measurements"}

local_standard = timezone(timedelta(hours=-8))
utc_rows = []
for row in rows:
    local = datetime.fromisoformat(row["t"]).replace(tzinfo=local_standard)
    utc_rows.append({**row, "t": local.astimezone(UTC).isoformat()})

result = analyzer.analyze_tide_trends({"series": {station: {"data": utc_rows}}})
assert result[station]["n_measurements"] == 1603
print(f"{len(utc_rows)} readings: {utc_rows[0]['t']} through {utc_rows[-1]['t']}")
PY
```

Expect 1,603 readings from `2026-01-19T08:00:00+00:00` through
`2026-01-26T00:12:00+00:00`. This checks timestamp handling and ingestion.
The bridge's forecast horizon is 24 sample steps. Forecast accuracy needs
a separate evaluation. The [PLACE bridge tests](../tests/unit/test_module_bridge.py)
include `test_crescent_city_archive_requires_explicit_time_basis`, which checks
the same input and the UTC endpoints passed to TIME.

---

## CoastalResilienceAnalyzer

### Check the provenance of an archived county analysis

The [Del Norte archive](../locations/del_norte_county/del_norte_dashboard/coastal_resilience_analysis_20260125_162113.json)
mixes the Crescent City tide series with four layers explicitly labeled
synthetic. Selecting this file as a source reads only the named entry in
`data_acquisition.data_sources`. The analyzer ignores stored scores and
recomputes summaries. A configured `tide_gauges` file disables live NOAA
acquisition, even when the file fails to load.

Run this offline check from the configured repository root. Use
`uv run --frozen --no-sync python -` outside Linux.

```bash
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
import yaml
from geo_infer_place.locations.del_norte_county import CoastalResilienceAnalyzer
from geo_infer_place.utils.integration import DelNorteDataIntegrator

root = Path("GEO-INFER-PLACE/locations/del_norte_county")
config = yaml.safe_load((root / "config/analysis_config.yaml").read_bytes())
archive = root / "del_norte_dashboard/coastal_resilience_analysis_20260125_162113.json"
layers = ("elevation", "shoreline_change", "infrastructure", "waves_storms")
config["analyses"]["coastal_resilience"]["data_sources"] = dict.fromkeys(
    ("tide_gauges", *layers), str(archive)
)
with TemporaryDirectory() as output:
    analyzer = CoastalResilienceAnalyzer(config, DelNorteDataIntegrator(), None, Path(output))
    result = analyzer.run_analysis()
    assert not list(Path(output).glob("coastal_resilience_analysis_*.json"))

errors = result["data_acquisition"]["errors"]
assert result["status"] == "error" and set(errors) == set(layers)
assert all("synthetic" in reason for reason in errors.values())
sea = result["sea_level_analysis"]
station = sea["observed_coverage"]["9419750"]
assert station["readings"] == station["preliminary"] == 1603
assert sea["current_trends"]["trend_mm_per_year"] is None
assert result["vulnerability_assessment"]["overall_vulnerability_score"] is None
print(station, errors)
PY
```

Here `error` is the expected county result. The gauge summary remains
available in memory and the analyzer saves no county report. The four
excluded sources cannot establish local vulnerability. Absence of a
synthetic label alone does not establish authenticity. Check provenance,
coverage, units, vertical datum and location before using other inputs.

### Interpret a new run

Configure paths or zero-argument loaders under
`analyses.coastal_resilience.data_sources`. Standalone JSON objects use
the fields below. A CSV or TSV file can supply the rows of any list field.

| Source | Field | Interpretation |
| --- | --- | --- |
| `tide_gauges` | `series` keyed by station ID | CO-OPS metadata and records. The station ID must match. A requested station alone supplies no coverage. |
| `elevation` | `elevation_points` | Finite numeric `elevation_m` values. Surge screening additionally requires nonnegative `distance_from_shore_m`. |
| `shoreline_change` | `transects` | `erosion_rate_m_per_year`. Above-threshold transects include ID, location, shoreline type and vulnerability score. |
| `infrastructure` | `infrastructure_assets` | Asset ID, name, type, elevation, criticality and replacement value in USD. |
| `waves_storms` | `storm_events` | Events with a reported storm intensity. Unreported damage remains unknown. |

Inspect `data_acquisition.errors` before using a report. A run with some
usable local layers and missing inputs can save a `partial` report. When
all four local layers fail acquisition the county result is `error`.
`observed_coverage` counts usable rows, including repeated timestamps.
For unique UTC instants see [temporal replay](#replay-the-archived-crescent-city-tide-levels).
`current_trends` carries no annual estimate, confidence or observation period.

The legacy `inundation_percentage` field measures the fraction of eligible
sample points at or below the configured height. The surge screen also
requires a distance of at most 2,000 m for a hit. A missing denominator
gives JSON `null`. A measured zero remains zero. These counts cannot
establish flooded area, hydraulic connectivity or evacuation safety.

The optional screening score combines the medium scenario share (30%),
positive mean erosion scaled to 2 m/year and capped at one (25%), severe
storm fraction (25%) and the fraction of critical or high-priority assets
within the scenario heights plus a one-metre buffer (20%). A missing
component leaves the aggregate and urgency unavailable. The score is an
uncalibrated planning heuristic. The analyzer supplies no operational
tsunami information or habitat survey.

---

## InteractiveVisualizationEngine

**Module**: `geo_infer_place.core.visualization_engine`

### Map archived NOAA coverage

A mapped gauge means the input contains a station location and usable
records. It says nothing about the station's current status. This example
pairs [the coastal analysis](../locations/del_norte_county/del_norte_dashboard/coastal_resilience_analysis_20260125_162113.json)
with [the water level archive](../locations/del_norte_county/del_norte_dashboard/tide_levels_20260125_162113.json).
Run from the configured repository root on Linux with the native I/O
profile, or use `uv run --frozen --no-sync python -` on other platforms.

```bash
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- python - <<'PY'
import json
from pathlib import Path
from tempfile import mkdtemp

from geo_infer_place.core.visualization_engine import InteractiveVisualizationEngine

root = Path("GEO-INFER-PLACE/locations/del_norte_county/del_norte_dashboard")
coast = json.loads((root / "coastal_resilience_analysis_20260125_162113.json").read_bytes())
gauges = coast["data_acquisition"]["data_sources"]["tide_gauges"]
observations = json.loads((root / "tide_levels_20260125_162113.json").read_bytes())
assert gauges["series"]["9419750"]["data"] == observations["observations"]

bounds = {"north": 41.79, "south": 41.70, "west": -124.24, "east": -124.13}
config = {"location": {"name": "Crescent City · archived NOAA readings", "bounds": bounds}}
Path("output").mkdir(exist_ok=True)
output = Path(mkdtemp(prefix="tide-map-", dir="output"))
engine = InteractiveVisualizationEngine(config, output)
path = Path(engine.create_comprehensive_dashboard(
    {"domain_results": {"coastal_resilience": {"tide_gauges": gauges}}},
    {"output_name": "crescent-city.html", "zoom_start": 12},
))
print(path, path.with_suffix(".manifest.json"))
PY
```

Open the printed HTML file and select the gauge. Folium loads its browser
assets and basemap tiles over the network. Generation and tests use local
files. The adjacent manifest records the analysis input digest. The title
shows when the dashboard was generated.

Expect station 9419750 at 41.7456° N, 124.1844° W, with 1,603 records
flagged preliminary (`q=p`). The popup preserves the first and last
reported timestamps, 19 January 2026 at 00:00 and 25 January at 16:12.
The archive omits a time zone. The [temporal replay](#replay-the-archived-crescent-city-tide-levels)
makes a separate local standard time assumption. The map leaves the time
zone unspecified unless the series container declares one. It counts rows
with a parseable NOAA minute timestamp and a finite water level, including
zero. Duplicate rows count individually. Trend inference still requires
checking instants, flags, units and datum.

### Supply partial observations

Within `domain_results`, use the following keys. Empty lists and absent
measurements never supply a default reading. Gray markers indicate sites
without a numerical health or vulnerability score.

| Key | Expected input and map interpretation |
| --- | --- |
| `forest_health` | Supply `forest_inventory.forest_plots`. Canopy cover, NDVI, qualitative ratings and health indices remain separate. If both coordinates are absent, a valid `h3_cell` locates a labeled approximate centroid. |
| `coastal_resilience` | Supply `tide_gauges.series`, `coastal_infrastructure.infrastructure` or `erosion_analysis.high_risk_areas`. Each gauge requires matching station metadata and records. A missing transect is inconclusive about local risk. |
| `community_development` | Supply `facilities` with name, type and numeric latitude and longitude in `lat` and `lon`. Include capacity, service area and accessibility only when available. Earlier versions inserted Del Norte examples when this list was empty. |
| `fire_risk` | Supply `fire_weather.measurements` or `fire_weather.weather_records`. Mean snapshot proxies combine records only for the same station ID and coordinates. Anonymous rows remain separate. Use FOREST for a daily Canadian Fire Weather Index calculation. |

The engine accepts acquisition sources directly or under
`data_acquisition.data_sources`. The analysis-level erosion results and
facility list stay at the top level of their respective domains.

### Render the Del Norte county dashboard from the archive

Use the county dashboard to inspect the same Crescent City gauge alongside
other Del Norte layers. The example selects just the archived gauge series.
It skips live acquisition and analysis. Run from the configured repository
root using the same platform guidance as [the station map](#map-archived-noaa-coverage).

```bash
uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py -- python - <<'PY'
import json
from pathlib import Path
from tempfile import mkdtemp
from geo_infer_place.locations.del_norte_county.comprehensive_dashboard import (
    DelNorteComprehensiveDashboard,
)

root = Path("GEO-INFER-PLACE/locations/del_norte_county/del_norte_dashboard")
coast = json.loads((root / "coastal_resilience_analysis_20260125_162113.json").read_bytes())
gauges = coast["data_acquisition"]["data_sources"]["tide_gauges"]
Path("output").mkdir(exist_ok=True)
output = Path(mkdtemp(prefix="del-norte-", dir="output"))
county = DelNorteComprehensiveDashboard(output_dir=str(output))
county.analysis_results = {
    "coastal_resilience": {"data_acquisition": {"data_sources": {"tide_gauges": gauges}}}
}
path = Path(county.generate_comprehensive_dashboard())
receipt = path.with_suffix(".manifest.json")
print(path, receipt, json.loads(receipt.read_bytes())["input_sha256"])
PY
```

Open the HTML and select the coastal marker. Expect one station with 1,603
preliminary readings and an unspecified time zone. Browser assets and tiles
require network access. The layer control lists populated layers. A missing
layer gives no information about safety or service availability. The
manifest hashes the analysis results, processed inputs, H3 resolution and
map center. Compare that digest across renders because generated HTML IDs
can differ.

For a multi-domain run, use `county.run_analysis()` and check each domain's
status before using its output. An analyzer exception leaves the other
domains available. The county H3 overlay joins exact cell IDs at the
configured resolution and preserves reported zeros. The forest producer's
`forest_health_score` is mean NDVI, distinct from `forest_health_index`.
Cell area measures the full hexagon, even at a county boundary.

**Compatibility change.** The county workflow supplies no calibrated joint
model. Its `integrated_risk` and `integration.integrated_risk_score` now
return `None` (JSON `null`). Check for `None` before formatting. A separately
supplied `integration.h3_cells` layer can still display precomputed scores.

### Interpret H3 cells

Supply `integrated_results.h3_cells` for precomputed cells. Each row needs a
valid H3 key and a numeric `integration_score` in [0, 1]. An explicit empty
mapping means no cells. Optional counts must be nonnegative integers.

Alternatively, `integrated_results.domain_spatial` maps domain names to
their own `h3_cells` mappings. For each exact cell ID, the **Risk Proxy**
is the arithmetic mean of the available bounded domain scores. Each row
uses the first present key in this order — `fire_risk_score`,
`coastal_vulnerability_score`, `risk_level`, `vulnerability`. Invalid values,
metadata-only cells and raw forest NDVI contribute nothing. The popup
shows how many scores contributed and how many exceeded 0.6. Different
spatial resolutions remain separate. Compare cells only when the inputs
use compatible definitions and spatial support. This descriptive mean
has no calibrated probability interpretation.

---

## API Clients

**Module**: `geo_infer_place.core.api_clients`

### CaliforniaAPIManager

Manages connections to all California-specific data APIs.

### NOAAClient

Client for NOAA weather and tide data. Includes retry logic and response caching.
Direct `fetch_tide_data` calls default to NOAA local standard time. Pass
`time_zone="gmt"` for UTC, as the PLACE wrapper does.

### USGSClient / USGSEarthquakeClient

Client for USGS earthquake catalog and geological data.

### CALFIREClient

Client for CAL FIRE wildfire perimeter and incident data.

### CDECClient

Client for California Data Exchange Center hydrological data.

---

## H3 Utility Functions

**Module**: `geo_infer_place.utils.h3_operations`

Re-exported H3 v4 functions for convenience:

| Function | Description |
|----------|-------------|
| `latlng_to_cell(lat, lng, resolution)` | Convert point to H3 cell |
| `cell_to_latlng(cell)` | Get cell centroid |
| `cell_to_latlng_boundary(cell)` | Get cell boundary polygon |
| `geo_to_cells(geojson, resolution)` | Fill GeoJSON with cells |
| `polygon_to_cells(polygon, resolution)` | Fill polygon with cells |
| `grid_disk(cell, k)` | K-ring neighborhood |
| `grid_distance(cell1, cell2)` | Grid distance between cells |
| `grid_ring(cell, k)` | Hollow ring at distance k |
| `cell_area(cell, unit)` | Cell area in km2 or m2 |
| `get_resolution(cell)` | Get cell resolution |
| `is_valid_cell(cell)` | Validate cell string |
| `are_neighbor_cells(cell1, cell2)` | Check adjacency |
| `cells_to_geodataframe(cells)` | Convert to GeoDataFrame |
| `cell_to_parent(cell, resolution)` | Get parent cell |
| `cell_to_children(cell, resolution)` | Get child cells |
| `compact_cells(cells)` | Compact cell set |
| `uncompact_cells(cells, resolution)` | Uncompact to resolution |
| `estimate_cell_count(area_km2, resolution)` | Estimate the number of cells covering an area |

---

## Configuration

### Location Presets

Loaded from `config/location_presets.yaml` or hardcoded fallback:

```yaml
del_norte:
  name: "Del Norte County, California"
  bounds:
    west: -124.408
    south: 41.458
    east: -123.536
    north: 42.006
  h3_resolution: 8
  analyzers:
    - forest_health
    - coastal_resilience
    - fire_risk
    - seismic_hazard
  data_sources:
    - calfire
    - noaa
    - usgs

cascadia:
  name: "Cascadia Bioregion (BC, WA, OR, CA)"
  bounds:
    west: -124.8
    south: 40.0
    east: -114.5
    north: 49.0
  h3_resolution: 7
  analyzers:
    - seismic_hazard
    - forest_health
    - salmon_habitat
    - volcanic_hazard
  data_sources:
    - usgs
    - noaa
    - calfire
```

## Hydrography acquisition and network analysis

**Module**: `geo_infer_place.hydrography`

See the [hydrography guide](../src/geo_infer_place/hydrography/GUIDE.md) for
bounded USGS ingestion, resumable page checksums, native NHDPlusID aliases,
full-network topology before filtering, and installed sample access.

```python
from geo_infer_place.hydrography import (
    HydrographySelection, NHDPlusHRIngestor, CascadianSurfaceWaterDataSources,
    SMITH_RIVER_HUC8, SMITH_RIVER_PILOT_BBOX,
)

path = NHDPlusHRIngestor().ingest(
    HydrographySelection(SMITH_RIVER_PILOT_BBOX, SMITH_RIVER_HUC8),
    "smith-river-data",
)
network = CascadianSurfaceWaterDataSources(path).get_flowline_network(4)
```

The pilot is a bounded lower Smith River excerpt. Whole-watershed and regional
acquisition require explicit selections and resource budgets. Unknown native
orders remain unknown; network H3 indexing reports its sampling approximation.

## Bioregion layer rendering

**Module**: `geo_infer_place.core.bioregion_visualization`

```python
create_bioregion_map(
    config_dir, h3_data, output_path,
    integration_results=None, *, allow_missing_layers=False,
)
```

Provide an explicit directory containing WGS84 GeoJSON:
`cascadia_bioregion_boundary.geojson` and `cascadia_major_watersheds.geojson`
(Polygon/MultiPolygon), `cascadia_subduction_zone.geojson`
(LineString/MultiLineString), and `cascadia_volcanoes.geojson` (Point).
Features preserve their supplied names and properties. Supplied H3 IDs render
with actual cell boundaries. Invalid CRS, coordinates and geometry are rejected;
source text is escaped before HTML interpolation. No earthquake probability or
volcano threat level is inferred from geometry alone.

Missing required files raise `FileNotFoundError`. Explicit
`allow_missing_layers=True` produces a partial map with a visible unavailable
layer notice. A sibling `.layers.json` records loaded/unavailable layer status.
The packaged snapshot includes Aquila Flower's complete watershed-based
bioregion boundary and three narrower USGS display layers. Captured boundary
metadata, geometry, attribution and receipt hashes are verified before rendering;
the map fits the full source extent and displays its attribution/license. See
[boundary capture and scope](cascadia_boundary.md) and
[USGS display-layer scope](usgs_regional_layers.md). Constructed geometry fixtures
remain separate behavior controls. Legacy location imports remain compatibility shims.
