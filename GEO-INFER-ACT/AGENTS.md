# Agent Instructions: GEO-INFER-ACT

## Scope

- Owning module: `GEO-INFER-ACT`
- Python package: `geo_infer_act`
- Directory role: Advanced Active Inference framework implementing Free Energy Principle for geospatial decision-making, perception, and learning.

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

- `config/`
- `docs/`
- `examples/`
- `src/`
- `tests/`
- `debug_models.py`
- `verify_comprehensive.py`
- `verify_pipeline.py`
- `SKILL.md`
- `pyproject.toml`

## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module ACT
```


## Factored policy decisions

- Keep `first_action_marginal` separate from `infer_factored_step`. Group full
  first control tuples and test exact ties, zero support, policy order and
  scalar versus one-step batch rows. Re-export each changed source in the
  [paired check](../GEO-INFER-TEST/validate_gnn_interchange.py).

## Posterior sampling contracts

- Keep `backend="numpyro"` independent of Bayeux. Exercise its correlated
  Gaussian test with and without Bayeux present and preserve the rejection
  of nonfinite starting gradients and unsupported transforms.
- Verify the integration hub and mapping utility select the requested NUTS
  backend. Both mapping interfaces default to Bayeux. Reject unsupported
  routes and transforms before evaluating caller-provided source.
- Check Bayeux scalar and vector inputs before reducing over any axis.
  Keep chain, sample and event dimensions separate in returned draws.
- Keep the all-extras lock compatible with the Bayeux cold import and its
  real NumPyro NUTS tests. Direct sampling cannot qualify Bayeux on new JAX.
- Compare `direct-backends` with the shared tools in `backends` and the
  sampler requirements in `numpyro`. Check a separate modern JAX wheel
  installation without Bayeux. Keep the release profiles and workspace
  all-extras sync intact.
- Before relaxing the PyTorch bound in either backend extra, verify a fresh
  wheel install with the cold Pyro density and gradient check in
  `tests/integration/test_integration.py`. Dependency resolution alone can
  accept a Pyro release that fails at import.

## Current H3 Contracts

- The Cascadia explorer CLI rejects existing destinations before scientific
  imports. New HTML still requires full archive qualification and an atomic
  exclusive create. Its integration child keeps coverage enabled, a finite
  120-second budget, and 45-second diagnostic stack dumps.
- Production ACT H3 runtime paths must use
  `geo_infer_act.utils.pymdp_adapter` and fail if `inferactively-pymdp` is not
  exactly `1.0.5`.
- Keep flat H3 method signatures and dictionary return shapes backward-compatible.
- Keep trace diagnostics JSON-safe and backed by typed result classes:
  `H3CellDiagnostics`, `H3EdgeDiagnostics`, `H3LevelDiagnostics`, and
  `SpatialInferenceTrace`.
- Use nested methods only for opt-in nested H3 behavior:
  `enable_nested_h3_spatial`, `update_nested_h3_beliefs`,
  `infer_over_nested_h3_grid`, `trace_over_nested_h3_grid`, `step_nested`,
  `trace_nested_step`, and `simulate_nested_h3_lattice`.
- Nested inference must reject invalid cells, observations outside the enabled
  hierarchy, mixed unexpected resolutions, non-finite observations, and empty
  belief vectors.
- Runner nested mode must keep outputs under the configured output directory and
  list generated hierarchy, diagnostics, and visualization files in the manifest.
- Runner flat and nested H3 modes must emit pymdp posterior, negative-EFE,
  free-energy, entropy, and backend-version diagnostics through manifest-linked
  sidecars.
- Runner flat and nested H3 modes must emit spatial trace JSON/CSV outputs plus
  belief-flux, policy-surface, policy-transition, spatial-autocorrelation,
  entropy/free-energy phase, and research-report HTML visualizations through
  the manifest sidecar pipeline.
- Research-profile and gallery runs must remain deterministic, real-H3, and
  non-degenerate: policy probabilities, entropy, local coherence, and belief
  flux should show finite variation above the validator thresholds.
- Use `uv run` for ACT/H3 commands. A system Python installation with a legacy
  `inferactively-pymdp` distribution is outside the supported contract.
- `create_h3_spatial_model` enforces a default 100,000-cell budget; callers
  with intentionally larger domains must pass `config["max_cells"]` explicitly.
- `infer_over_h3_grid` is read-only with respect to the attached generative
  model; preserve this contract when adding grid diagnostics.
- Optional Python model-source integrations (Bayeux, PyMC, and Pyro) require
  `config["allow_dynamic_code"] = True` and execute in per-call namespaces;
  keep this opt-in boundary when adding integrations.
- Preserve the finite-input, solve-based Gaussian, factor-table variational,
  policy information-gain, and multi-agent perception/action contracts when
  extending ACT core behavior.

## Failure Triage

- If nested belief tests fail, inspect `geo_infer_act.core.generative_model`
  before changing agents or runners.
- If artifact validation fails, inspect `geo_infer_act.runners.scenarios` and
  `geo_infer_act.runners.io` together.
- Re-run `uv run python GEO-INFER-TEST/run_unified_tests.py --h3-migration`
  after changing any H3 or nested spatial inference path.

## Visualization Guidance

- Keep plotting inputs finite and shape-aligned; use local figure styling so a
  library call cannot mutate the caller's matplotlib or seaborn configuration.
- H3 visualization writers must create output directories and handle constant
  metric ranges without emitting invalid colorbar limits.

## Large-scale Planning Contracts

- `LookaheadPlanner` and `H3BeliefField` evaluate pymdp's equations directly in
  float64 instead of building pymdp agents. Keep
  `test_flow_planning.py::test_depth_one_equals_pymdp` and
  `test_h3_belief_field.py::test_steps_match_the_pymdp_agent` as their link to
  pymdp 1.0.5. Other H3 runtime paths still go through the adapter.
- `models/river_homing.py` stays free of NumPy and SciPy imports so the study
  command line can parse and reject designs quickly. Array code belongs in
  `models/river_homing_sparse.py`.
- State grouping compares values exactly. Do not add a tolerance: merging states
  that differ slightly makes the plan approximate without saying so.
- Report planning studies with every seed, the step limit and the comparison on
  shared random numbers. Never drop runs that do not arrive.
- `FlowNetworkSelection.outlet="largest"` and `max_sea_gap` above one are
  declared choices for fine resolutions. Keep the defaults for the reference
  example.

## Cascadia Example Contracts

- Keep every river-homing probability an exact dyadic fraction; floats and
  non-dyadic fractions are rejected so GNN, ACT and the FEP_Formal slice read
  identical numbers.
- After changing the network selection, model, or GNN rendering, rerun
  `examples/cascadia/cascadia_homing.py` with `--gnn-repo`, `--gnn-python` and
  `--refresh-fixtures`, then refresh the FEP_Formal slice fixtures. The GNN
  checkout must be clean and at the revision in `.github/gnn-pair.json`
  (`git worktree add --detach <path> <tag>`); the refresh is refused otherwise.
- `examples/cascadia/local_check.py`, `AGENT_PROMPT.md` and the
  `homeward_dashboard.html` headings are tested together: change them in one
  edit, run `local_check.py`, and keep the dashboard offline and deterministic.
- `run_closed_loop` must keep replaying the full record through
  `run_gnn_inference` and raise on any disagreement.
- Seed studies must export each assumption condition through GNN, retain every
  trajectory and failed qualification, and count right-censored arrivals.
- Variant studies never inherit the reference fixture's native Lean receipt;
  qualify an explicitly named variant instance before making a proof claim.
- Keep study semantics in `models/river_homing_study.py` and saved-run checks
  in `models/river_homing_study_evidence.py`; retain the example import surface.
- Parse `--design` before output creation and reject CLI study overrides.
- Static study validation must compare saved per-run records with aggregates,
  not only their hashes. Interactive display uses raw recorded probabilities
  and actual H3 centers, with visible censoring and no new native proof claim.
- Recorded score diagnostics use the observation-time true state and explicit
  artifact clock. Preserve zero-mass infinite surprisal as null in JSON;
  never clip or renormalize probabilities to make a diagnostic pass.

## Integration Notes

- Update this AGENTS.md and the sibling README.md when commands, exports, dependencies, or generated outputs change.
- Keep cross-module references anchored to real package imports and tracked files.
