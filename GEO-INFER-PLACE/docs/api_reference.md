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

## InteractiveVisualizationEngine

**Module**: `geo_infer_place.core.visualization_engine`

H3 hexagonal map generation and interactive dashboard creation.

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
