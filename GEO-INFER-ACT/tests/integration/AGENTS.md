# Agent Instructions: GEO-INFER-ACT/tests/integration

## Scope

- Owning module: `GEO-INFER-ACT`
- Python package: `geo_infer_act`
- Directory role: Integration workspace within `GEO-INFER-ACT`.

## Capabilities

- Maintains the tracked files and subdirectories listed below for this workspace.
- Validates behavior with the command in the Validation section.
- Integrates through `geo_infer_act` and the owning module's public contracts.

## Working Rules

- Keep changes scoped to this directory unless an import, test, or documented command requires a coordinated edit.
- Prefer existing module patterns and public exports over new orchestration layers.
- Do not add planned, fake, mock, stub, or placeholder behavior to user-facing docs.
- If external services are involved, keep deterministic local validation available.

## Local Contents

- `test_active_sensing_trajectories.py`
- `test_bayeux_backend.py`
- `test_cascadia_clean_start.py`
- `test_cascadia_dashboard.py`
- `test_cascadia_diagnostics.py`
- `test_cascadia_explorer.py`
- `test_cascadia_gnn_pin.py`
- `test_cascadia_local_check.py`
- `test_cascadia_river_homing.py`
- `test_cascadia_study.py`
- `test_cascadia_study_custody.py`
- `test_cascadia_study_design.py`
- `test_gauge_replay.py`
- `test_gnn_model_mismatch.py`
- `test_h3_example_smoke.py`
- `test_homeward_app.py`
- `test_homeward_docs.py`
- `test_homeward_experiment.py`
- `test_homeward_study.py`
- `test_integration.py`
- `test_model_matrix.py`
- `test_model_pair_explorer.py`
- `test_prepare_gauges.py`
- `test_space_integration.py`
- `test_stigmergy.py`

## Validation

```bash
uv run python -m pytest GEO-INFER-ACT/tests/integration
```


## Cascadia Test Contracts

- Load example modules with `importlib.util.spec_from_file_location`; the
  packaging validator rejects a plain `import` of a sibling example module.
- `test_cascadia_local_check.py` checks `AGENT_PROMPT.md` against the
  `local_check.py` parser, the repository paths and the dashboard headings;
  `test_cascadia_dashboard.py` ties `REFERENCE_RUN` to
  `local_check.EXPECTED_EVENTS`. Change the prompt, the parser, the template
  and the reference events together.
- Write run outputs to `tmp_path` or a new directory, never to
  `examples/cascadia/data/`. Server tests bind 127.0.0.1 only.

## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
