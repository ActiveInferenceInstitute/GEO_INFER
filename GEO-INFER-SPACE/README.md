# GEO-INFER-SPACE

H3 v4 spatial indexing and comprehensive geospatial analysis framework with advanced spatial methods and coordinate transformations.

## Contents

- `docs/`
- `examples/`
- `output/`
- `reports/`
- `src/`
- `test_output/`
- `tests/`
- `.gitignore`
- `LICENSE`
- `SKILL.md`
- `pyproject.toml`

## Public Interface

- No public Python symbols are defined directly in this directory.

## Module Metadata

- Module: `GEO-INFER-SPACE`
- Package: `geo_infer_space`
- Version: `0.5.1`
- Install: `uv sync --package geo-infer-space`
- Tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --module SPACE`

## Dependencies

- `geo-infer-time>=0.4.0`
- `fastapi>=0.100.0`
- `geojson-pydantic>=2.0.0`
- `geopandas>=0.13.0`
- `h3>=4.5.0,<5`
- `networkx>=2.6.0`
- `numpy>=1.20.0`
- `pandas>=1.3.0`
- `psutil>=5.9.0`
- `pydantic>=2.0.0`
- `pyproj>=3.3.0`
- `python-multipart>=0.0.5`
- `pyyaml>=6.0`
- `requests>=2.28.0`
- `rasterio>=1.3.0`
- `scikit-learn>=1.0.0`
- `scipy>=1.7.0`
- `shapely>=2.0.0`
- `uvicorn>=0.15.0`


## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module SPACE
```


## Check a spatial index

The [quick start](../README.md#quick-start) checks a resolution-nine H3
cell and its center. Keep the original latitude, longitude and resolution
with each observation. Several points can map to one cell, and indexing
alone cannot establish a posterior over hidden states. Continue to
[SPACE and ACT](../GEO-INFER-INTRA/docs/getting_started/first_analysis.md)
to specify a model and update beliefs.

## Great-circle distances

Use `geo_infer_space.backends.gpu.pairwise_haversine_kernel` with
`backend="cpu"` for float64 distances in kilometres without device discovery.
It preserves small offsets near opposite points on the globe and returns
zero for equivalent coordinates at a pole or the dateline. See the
[distance and join contracts](docs/GPU_ACCELERATION.md#numerical-and-memory-contracts).

## Vector I/O Engines

- Standalone SPACE delegates native vector I/O to GeoPandas and its installed
  default engine; it does not require a second engine alongside GeoPandas.
- Install `geo-infer-space[fiona]` to select `engine="fiona"` explicitly.
  Workspace root and other modules can independently require Fiona.
- `GeoJSONHandler`, `ShapefileHandler`, and `VectorWriter` forward caller engine
  and format options. GeoJSON writing does not inject engine-specific options;
  serialized formatting and supported options can differ across engines.
- `VectorReader` delegates explicit GeoJSON engine requests to GeoPandas.
  Its default standard-library GeoJSON path accepts GeoDataFrame construction
  options such as `crs`; other native formats use GeoPandas directly.
- Real Unicode, geometry, CRS, sidecar, engine-selection, and invalid-file
  contracts are tested in `tests/unit/test_vector_engine_roundtrips.py`.

## Implemented Nested H3 Contracts

- Default H3 dispatch loads only H3. SRAI initializes on an explicit request,
  default selection, or full backend inspection. Missing SRAI is reported by
  its interface; broken installed dependencies propagate when it is loaded.
- `dispatcher.backends` contains realized implementations. Use
  `get_available_backends()` or `get_backend_info()` for full discovery.
- H3 and SRAI point indexing share the same latitude-first WGS84 and integer
  resolution validation. See [method contracts](docs/METHOD_CONTRACTS.md).


- `geo_infer_space.nested.NestedH3Grid` builds real `h3>=4.5.0,<5`
  hierarchies from seed cells or boundary vertices across ordered resolutions.
- Hierarchy outputs include deterministic `parent_child_map`,
  `child_parent_map`, `same_level_neighbors`, level summaries, validation
  diagnostics, and finite child-to-parent aggregation.
- Validation rejects invalid H3 cells, unordered resolutions, orphan children,
  wrong-resolution children, and parent/child mismatches.

```python
from geo_infer_space.nested import NestedH3Grid

grid = NestedH3Grid("sf_nested")
hierarchy = grid.build_h3_hierarchy_from_cells(
    ["89283082803ffff"],
    resolutions=[7, 8, 9],
)
assert hierarchy["validation"]["is_valid"]
assert hierarchy["validation"]["orphan_count"] == 0
```

## Visualization Contracts

- The visualization engine validates H3 resolution and finite geographic bounds
  at construction, and validates dashboard result/configuration mappings.
- Dashboard configuration honors validated `zoom_start` and `tiles` values.

Nested validation command:

```bash
uv run pytest GEO-INFER-SPACE/tests/unit/test_nested_h3_contract.py -q
uv run python GEO-INFER-TEST/validate_h3_active_inference_contract.py
```

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
