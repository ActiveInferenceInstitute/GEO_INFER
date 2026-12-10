# H3 module configuration guide

This guide describes the configuration used by H3 integration code. It is
not a generator for unimplemented modules. No YAML file containing these
settings ships with the module; the block below is illustrative, and its fields
and defaults mirror
`IndexingConfig` in
`GEO-INFER-SPACE/src/geo_infer_space/models/config_models.py`.

```yaml
indexing:
  h3_default_resolution: 8
  default_index_type: rtree
  rtree_leaf_capacity: 10
  quadtree_max_depth: 20
  geohash_precision: 12
  enable_caching: true
  cache_size_mb: 100
```

H3 integration requires h3-py `>=4.5.0,<5`. Native H3 inputs use
`(latitude, longitude)` and GeoJSON uses `(longitude, latitude)`. Per-call cell
budgets (`max_cells`, default `1_000_000`) and `H3_HARD_CELL_CAP` (200,000
estimated cells) are separate code limits, not configuration keys.

Modules should validate the resolution range `0..15`, finite WGS84
coordinates, a positive per-call cell budget, and the installed H3 version
before expanding a polygon. Use `h3.geo_to_cells` for GeoJSON geometry and preserve
holes and multipolygons. Use `h3.LatLngPoly` only for native
`(latitude, longitude)` rings.

A module's public API should expose an explicit backend capability or a clear
`H3UnavailableError`; it must not fabricate H3 IDs when the dependency is
missing. Add focused tests for point conversion, polygon conversion, invalid
inputs, and GeoJSON ring order.

```bash
uv run python GEO-INFER-TEST/validate_h3_active_inference_contract.py
uv run python GEO-INFER-TEST/validate_repo_contracts.py --strict-source-language
```
