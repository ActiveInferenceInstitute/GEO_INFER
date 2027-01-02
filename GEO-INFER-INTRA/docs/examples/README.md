# GEO-INFER-INTRA/docs/examples

Examples workspace within `GEO-INFER-INTRA`.

## Contents

- `agricultural_applications.md`
- `agricultural_intelligence.md`
- `california_statewide_monitoring.md`
- `climate_modeling.md`
- `environmental_monitoring.md`
- `gauge_replay.md`
- `urban_analytics.md`
- `urban_planning.md`

## Public Interface

- No public Python symbols are defined directly in this directory.

## Module Metadata

- Module: `GEO-INFER-INTRA`
- Package: `geo_infer_intra`
- Version: `0.5.1`
- Install: `uv sync --package geo-infer-intra`
- Tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --module INTRA`

## Dependencies

- `h3>=4.5.0,<5`
- `jsonschema>=4.0.0`
- `pillow>=10.0.0`
- `pyyaml>=6.0`


## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module INTRA
```


## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
