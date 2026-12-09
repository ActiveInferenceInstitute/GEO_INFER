# Agent Instructions: GEO-INFER-EXAMPLES/examples/climate_integration/spatial_microbiome_soil_climate

## Scope

- Owning module: `GEO-INFER-EXAMPLES`
- Python package: `geo_infer_examples`
- Directory role: Spatial Microbiome Soil Climate workspace within `GEO-INFER-EXAMPLES`.

## Capabilities

- Maintains the tracked files and subdirectories listed below for this workspace.
- Validates behavior with the command in the Validation section.
- Integrates through `geo_infer_examples` and the owning module's public contracts.

## Working Rules

- Keep changes scoped to this directory unless an import, test, or documented command requires a coordinated edit.
- Prefer existing module patterns and public exports over new orchestration layers.
- Do not add planned, fake, mock, stub, or placeholder behavior to user-facing docs.
- If external services are involved, keep deterministic local validation available.

## Local Contents

- `scripts/`
- `DATA_LAYERS_VERIFIED.md`
- `ENHANCEMENTS.md`
- `FINAL_IMPLEMENTATION.md`
- `SPECIFICATION.md`
- `USAGE_GUIDE.md`

## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module EXAMPLES
```


## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
