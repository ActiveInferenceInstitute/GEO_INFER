# GEO-INFER-EXAMPLES/examples/area_study

Area Study workspace within `GEO-INFER-EXAMPLES`.

## Contents

- `config/`
- `data/`
- `docs/`
- `output/`
- `scripts/`
- `requirements.txt`

## Public Interface

- No public Python symbols are defined directly in this directory.

## Module Metadata

- Module: `GEO-INFER-EXAMPLES`
- Package: `geo_infer_examples`
- Version: `0.5.1`
- Install: `uv sync --package geo-infer-examples`
- Tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --module EXAMPLES`

## Dependencies

- `pyyaml>=6.0`


## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module EXAMPLES
```


## Area study dependencies

The workspace provides the core GEO-INFER modules. The example's
`requirements.txt` also lists third-party tools for analysis, documentation
and streaming. Its fifteen GEO-INFER requirements accept patch releases from
0.5.1 up to, but excluding, 0.6. The package metadata above describes the
examples library. Installing the library alone does not install the full set
of example tools.

To check the module versions against this checkout, run
`uv run python -m pytest GEO-INFER-EXAMPLES/tests/unit/test_module_extras.py -k area_study`
from the workspace root.

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
