# Agent Instructions: GEO-INFER-ACT/examples/cascadia

## Scope

- Owning module: `GEO-INFER-ACT`
- Python package: `geo_infer_act`
- Directory role: Cascadia workspace within `GEO-INFER-ACT`.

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

- `data/`
- `cascadia_homing.py`
- `cascadia_study.py`
- `check_homeward_browser.py`
- `homeward.py`
- `homeward_analysis.py`
- `homeward_app.py`
- `homeward_batches.py`
- `homeward_dashboard.py`
- `homeward_delivery.py`
- `homeward_evidence.py`
- `homeward_experiment.py`
- `homeward_results.py`
- `homeward_study.py`
- `homeward_views.py`
- `local_check.py`
- `planning_depth_study.py`
- `plot_model_pairs.py`
- `run_model_matrix.py`
- `run_model_pair.py`
- `study_contract.py`
- `study_custody.py`
- `study_diagnostics.py`
- `study_explorer.py`
- `study_figure.py`
- `validate_study.py`
- `AGENT_PROMPT.md`
- `cascadia_homing.yaml`
- `check_homeward_math.cjs`
- `homeward.css`
- `homeward_cues.css`
- `homeward_cues.js`
- `homeward_dashboard.html`
- `homeward_ensemble.js`
- `homeward_evidence.js`
- `homeward_lab.js`
- `homeward_math.js`
- `homeward_model.css`
- `homeward_model.js`
- `homeward_replay.js`
- `homeward_sensitivity.json`
- `homeward_smoke.json`
- `homeward_study.json`
- `homeward_workings.js`
- `model_matrix_design.json`
- `qualify_homeward.sh`
- `study_design.json`
- `study_explorer.html`

## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module ACT
```


## Reference Run Custody

- Run `bash GEO-INFER-ACT/examples/cascadia/qualify_homeward.sh` on the exact
  clean candidate before merging. The manually triggered GitHub workflow
  runs the same local gate.
- `local_check.py` is the reference check for this example; run it after any
  change here. Its expected events (entry step 23, home step 26, lower bound 13)
  live in four places: `local_check.EXPECTED_EVENTS`,
  `homeward_dashboard.REFERENCE_RUN` (`test_cascadia_dashboard.py` ties the
  two), `docs/cascadia_river_homing.md` and
  `tests/integration/test_cascadia_river_homing.py`; change all four together
  and only for a stated model change.
- `data/` holds committed fixtures and retained study editions. Never rewrite
  them to make a run pass. `--refresh-fixtures` is a deliberate fixture update
  and is refused unless `--gnn-repo` is a clean checkout at the revision in
  `.github/gnn-pair.json`; make that checkout with
  `git -C <gnn> worktree add --detach <path> <tag>`, and bump the pin before
  refreshing from a later release. Study and run outputs go to a new directory.
- `gnn_pin` in `run_manifest.json` and the `gnn_provenance` stage compare the
  export record's revision and clean flag with the pin; they do not
  authenticate the GNN source. A tag difference alone is not a failure.
- Keep `AGENT_PROMPT.md` aligned with the reference and app CLIs, the public
  source URL, and the locked install. The prompt tests parse the commands and
  exercise the reference run and loopback server.
- `local_check.py` imports the example only after `preflight` passes; add any
  new third-party import to `REQUIRED_IMPORTS`. Exit statuses are 0 (all stages
  passed), 1 (a stage failed) and 2 (not ready, or unusable arguments). The
  server binds 127.0.0.1 only. Implicit runs get a fresh temporary directory.
  `--serve-only` takes an explicit `--output`. Stop only the server from the
  current launch. `export_with_gnn` probes
  the GNN interpreter first and raises a `RuntimeError` naming the fix.
- Preserve prior runs. `local_check.py` publishes a fresh output in one rename
  under a directory lock. Keep the report and bound files together. A legacy
  or damaged binding is unverified. Never delete outputs to hide a failure.
- Keep the read-only reference server separate from `homeward.py app`. The
  browser and CLI share the same typed experiment design and matrix runner.
  Prepare the GNN exporter only on explicit request, outside the served root.
  Keep views and delivery files outside sealed pair and matrix directories.
- `homeward_dashboard.py` stays offline and deterministic: no network request or
  external resource, no clock, no `innerHTML`, non-finite numbers as `null`,
  an atomic write and no overwrite of a run input. Derive scientific values
  from the run and identified archives. Label `REFERENCE_RUN` values as
  expectations. The offline builder's only third-party import is `h3`.
- Keep claims at the strength of a finite illustrative model: no ecological,
  float32 or Lean claim follows from a local run.
- `planning_depth_study.py` writes to a new file and never to `data/` itself.
  `data/planning_depth_20261222.json` is a retained edition; publish changed
  runs under a new date.

## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
