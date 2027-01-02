# GEO-INFER-ACT

Advanced Active Inference framework implementing Free Energy Principle for geospatial decision-making, perception, and learning.

## Contents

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

## Public Interface

- `debug_models.py:main` (function)
- `verify_comprehensive.py:audit_active_inference_model` (function)
- `verify_comprehensive.py:audit_generative_model` (function)
- `verify_comprehensive.py:audit_free_energy_and_policy` (function)
- `verify_comprehensive.py:audit_inference_math` (function)
- `verify_comprehensive.py:audit_spatial_agent` (function)
- `verify_comprehensive.py:audit_domain_models` (function)
- `verify_comprehensive.py:audit_api_interface` (function)
- `verify_comprehensive.py:audit_visualization_methods` (function)
- `verify_comprehensive.py:audit_scenario_outputs` (function)
- `verify_comprehensive.py:audit_docs_and_mermaid` (function)
- `verify_comprehensive.py:parse_args` (function)
- `verify_comprehensive.py:main` (function)
- `verify_pipeline.py:main` (function)

## Module Metadata

- Module: `GEO-INFER-ACT`
- Package: `geo_infer_act`
- Version: `0.5.1`
- Install: `uv sync --package geo-infer-act`
- Tests: `uv run python GEO-INFER-TEST/run_unified_tests.py --module ACT`

## Dependencies

- `matplotlib>=3.4.0`
- `numpy>=1.20.0`
- `pandas>=1.3.0`
- `pyyaml>=6.0`
- `requests>=2.25.0`
- `scipy>=1.7.0`
- `seaborn>=0.11.0`
- `inferactively-pymdp==1.0.5`
- `h3>=4.5.0,<5`
- `geo-infer-bayes>=0.4.0`


## Validation

```bash
uv run python GEO-INFER-TEST/run_unified_tests.py --module ACT
```


## Which posterior sampler should I select?

`GenerativeModel.integrate_bayeux` defaults to NumPy random-walk Metropolis.
Use `backend="numpyro"` with the `numpyro` extra for a single NUTS chain on
unconstrained real parameters. The differentiable log density takes keyword
arguments and returns one scalar. Draws have a leading sample axis. Inspect
the measured divergence count before interpreting posterior moments.
A zero count alone cannot establish convergence.

For a density accepting one parameter mapping, use
`ModernToolsIntegration.create_bayeux_model(density, point, backend="numpyro")`
or set `model_params["backend"] = "numpyro"` in the `integrate_bayeux`
utility. Both mapping interfaces default to Bayeux. Their `tool` and
`backend` fields identify the sampler route that actually ran.

Bayeux uses one chain initialized at the supplied test point. The density
receives each coordinate in its original shape, including scalar `()` inputs.
For an event of shape `S`, Bayeux returns `(1, n_samples, *S)`, with chain
and sample axes first. Direct NumPyro returns `(n_samples, *S)`. Keep the
event axes when comparing draws. Flattening can hide a spurious dimension.
Earlier Bayeux runs used random initialization and can differ at the same seed.

The direct sampler does not import Bayeux. Select `numpyro` for direct
NUTS or `direct-backends` for the same sampler with the broader PyMC,
Pyro, flowMC, optimization and visualization dependencies. Both allow
current JAX in a separate wheel environment. Neither changes the default
sampler. Explicitly request `backend="numpyro"` on the mapping interfaces.
Only Bayeux accepts `transform_fn`. Sampler errors propagate.

Both `backends` and `direct-backends` require PyTorch below 2.16 because
Pyro 1.9.2 imports `torch.jit.script`. The smaller `numpyro` extra has no
PyTorch requirement.

For an independent CPU environment, start outside the workspace with
one ACT wheel and one matching BAYES wheel from the same build in
`$WHEELS`. The additional JAX requirement selects the modern path.
A compatible JAX wheel must be available for the chosen platform.

```bash
uv venv --python 3.12
set -- "$WHEELS"/geo_infer_act-*.whl "$WHEELS"/geo_infer_bayes-*.whl
uv pip install "${1}[direct-backends]" "$2" 'jax>=0.7'
uv pip check
uv run --no-project --python .venv/bin/python python -I -W error -c 'import pyro.distributions'
```

The workspace resolves every extra together. Its shared lock and the
legacy `backends` extra retain the JAX ceiling required by Bayeux.
Combining `backends` with `direct-backends` keeps that ceiling. Use a
separate environment for a newer JAX, and keep the existing release
checks for Bayeux.

Check the direct path against a two-dimensional Gaussian with correlation
0.6 using `uv run --frozen python -m pytest GEO-INFER-ACT/tests/integration/test_bayeux_backend.py -k direct_numpyro`.

## Factored policy decisions

Use `core.gnn_factored_contract.first_action_marginal` to compare total support
for first controls with the action of the most probable complete policy.
See the [worked comparison](docs/gnn_factored_interchange.md) for tied modes,
prior support and the unchanged transition rule.

## Implemented H3 Active Inference Contracts

- `core.gnn_factored_batch.FactoredPolicyEvaluator` evaluates bounded batches
  of exact one-step factored GNN policies, retaining information gain and
  expected preference costs. Its results are checked against the exact joint
  reference implementation.
- `core.resource_allocation.allocate_resources` solves bounded multiple-choice
  integer allocation with optional group expenditure floors. Exhaustive small
  examples verify its objective and accounting.

- ACT uses `inferactively-pymdp==1.0.5` through
  `geo_infer_act.utils.pymdp_adapter` for categorical H3 active-inference
  runtime paths. H3 runtime cells are validated with real `h3>=4.5.0,<5`.
- Flat H3 APIs remain available through `GenerativeModel.enable_h3_spatial`,
  `GenerativeModel.update_h3_beliefs`, `ActiveInferenceModel.infer_over_h3_grid`,
  `SpatialActiveInferenceAgent.step`, and `simulate_h3_lattice`.
- Research trace APIs are available through
  `GenerativeModel.compute_h3_cell_diagnostics`,
  `ActiveInferenceModel.trace_over_h3_grid`,
  `ActiveInferenceModel.trace_over_nested_h3_grid`,
  `SpatialActiveInferenceAgent.trace_step`, and
  `SpatialActiveInferenceAgent.trace_nested_step`.
- Nested H3 APIs are opt-in through `enable_nested_h3_spatial`,
  `update_nested_h3_beliefs`, `infer_over_nested_h3_grid`,
  `SpatialActiveInferenceAgent.step_nested`, and
  `MultiAgentModel.simulate_nested_h3_lattice`.
- H3 diagnostics use `H3CellDiagnostics`, `H3EdgeDiagnostics`,
  `H3LevelDiagnostics`, and `SpatialInferenceTrace`; nested results use
  `NestedH3LevelSummary`, `NestedH3BeliefUpdateResult`, and
  `NestedH3GridInferenceResult` from `geo_infer_act`.
- Nested runner mode is enabled with `RunConfig.parameters["nested_h3"] = True`
  and emits `data/h3_hierarchy.csv`, `data/nested_h3_diagnostics.json`,
  `data/nested_h3_parent_child_diagnostics.csv`, and
  `visualizations/nested_h3_hierarchy_map.html`.
- Flat and nested H3 runner outputs include pymdp diagnostics in
  `data/pymdp_h3_diagnostics.json`, `data/pymdp_policy_posteriors.csv`, and
  `visualizations/pymdp_policy_free_energy.html`.
- Flat and nested H3 runner outputs also include
  `data/spatial_inference_trace.json`, `data/spatial_research_statistics.json`,
  `data/h3_cell_diagnostics.csv`, `data/h3_edge_diagnostics.csv`,
  `visualizations/h3_belief_flux_map.html`, `visualizations/h3_policy_surface.html`,
  `visualizations/h3_policy_transitions.html`,
  `visualizations/h3_spatial_autocorrelation.html`,
  `visualizations/h3_entropy_free_energy_phase.html`, and
  `visualizations/spatial_inference_research_report.html`.
- Research-profile runs are opt-in through
  `RunConfig.parameters["research_profile"] = True` or
  `geo-infer-act-run --research-profile`; they keep real H3 geometry and
  `inferactively-pymdp==1.0.5` while using deterministic offline spatial
  fields that avoid collapsed policy and entropy traces.
- Generate the deterministic four-run gallery with
  `uv run python GEO-INFER-ACT/examples/spatial_active_inference_gallery.py`.
  The supported runtime is `uv run`; system Python may contain older pymdp
  distributions and is not a valid H3 runtime contract.
- Optional Python model-source integrations (Bayeux, PyMC, and Pyro) require
  `config["allow_dynamic_code"] = True` and execute in per-call namespaces.
- Core inference utilities validate finite probability inputs, use local RNG
  instances for reproducible categorical sampling, and apply solve-based
  Joseph-form Gaussian updates. `PolicySelector` accepts
  `expected_posterior`/`posterior_beliefs` for KL information gain.
- `VariationalInference.structured_update` consumes explicit categorical factor
  tables with `variables` and `potential`/`values`/`table` fields, and
  `MultiAgentModel.step` runs a perception-action-resource cycle with optional
  movement and harvest fields in action dictionaries.

```python
import numpy as np
from geo_infer_act import ActiveInferenceModel, GenerativeModel

model = GenerativeModel("categorical", {"state_dim": 4, "obs_dim": 4})
model.enable_nested_h3_spatial([7, 8, 9], cells=["89283082803ffff"])

agent = ActiveInferenceModel(model_type="categorical")
agent.set_generative_model(model)
result = agent.infer_over_nested_h3_grid(
    {model.h3_cells[0]: np.array([1.0, 0.0, 0.0, 0.0])},
    return_result=True,
)
trace = agent.trace_over_nested_h3_grid(
    {model.h3_cells[0]: np.array([1.0, 0.0, 0.0, 0.0])},
    grid_result=result,
)
```

## Visualization Contracts

- Belief, policy, free-energy, hierarchical, and H3-grid plots validate finite
  aligned inputs, preserve caller-supplied figure sizes, and avoid changing
  process-wide matplotlib or seaborn state.
- H3 static and animated outputs create their parent directories before writing;
  constant-valued grids still receive a valid color scale.

Nested validation command:

```bash
uv run pytest GEO-INFER-ACT/tests/unit/test_nested_h3_active_inference.py -q
uv run python GEO-INFER-TEST/validate_h3_active_inference_contract.py
uv run python GEO-INFER-TEST/validate_act_geospatial_contract.py
```

## Versioned GNN provenance

Categorical and Gaussian GNN artifacts accept the optional Step 7
`metadata_derivation` audit record with strict structure and exact timestep
agreement. Complete metadata stays in canonical snapshots and artifact digests;
it does not authenticate the source or change matrices, axes, explicit units or
inference methods. Explicit space options remain authoritative over recorded
declarations. Factored artifacts retain their existing provenance contract.
See [GNN interchange](docs/gnn_interchange.md) for released producer commands.

## Large Grids and Multi-step Planning

- `geo_infer_act.core.flow_planning.LookaheadPlanner` scores every action
  sequence of a chosen depth on a `SparseFlowModel` with thousands of states.
  It groups states that no remaining action sequence can tell apart, so results
  are exact and the deepest layers do not grow with the network. At depth one it
  equals pymdp 1.0.5.
- `geo_infer_act.models.river_homing_sparse.compile_sparse_river_homing`
  compiles an `H3FlowNetwork` without a dense transition table;
  `branching_river_homing` declares an abstract river of any size.
- `geo_infer_act.runners.planning_depth.run_planning_depth` compares depths with
  shared random numbers and keeps every seed, including runs that never arrive.
- `geo_infer_act.core.h3_belief_field.H3BeliefField` updates one belief per H3
  cell when all cells share a model. `SpatialActiveInferenceAgent` keeps a
  separate pymdp agent per cell and stops at about 1,000 cells.
- All of these use float64 on the CPU. See `docs/planning_depth_study.md`.

## Empirical gauge replay

[Replay one daily query](../GEO-INFER-INTRA/docs/examples/gauge_replay.md)
across three H3-indexed USGS stations. The archived responses, daily table,
factored GNN source and exported artifact are in `examples/gauges/`.
`geo_infer_act.runners.gauge_replay` fits two water years and scores
the next one before each query. `examples/plot_gauge_replay.py` draws the
locations, observed high flows and policy comparison. Pass
`--sensitivity` to see how the ranking changes when the score excludes
a week, 30 days or 90 days. The report also gives score differences with each
station omitted in turn.

## Cascadia River Homing Example

- `examples/cascadia/cascadia_homing.py` compiles the retained NHDPlus HR
  lower Smith River lines into a typed H3 resolution-8 network
  (`geo_infer_act.core.h3_flow_network.H3FlowNetwork`), compiles exact dyadic
  A-E matrices (`geo_infer_act.models.river_homing`), renders GNN v1 Markdown
  (`geo_infer_act.core.gnn_spec.CategoricalGNNSpec`), and runs a closed loop
  through `run_gnn_inference` (`geo_infer_act.runners.closed_loop`).
- `examples/cascadia/data/` holds the rendered GNN source, state IDs, typed
  network sidecar, the artifact exported by GNN's strict exporter, and its
  export provenance; runs without `--gnn-repo` refuse stale fixtures. The
  export is from GNN v2026.12.12, the revision pinned in `.github/gnn-pair.json`;
  each run records the comparison as `gnn_pin` in its manifest, and
  `--refresh-fixtures` is refused from any other revision or a dirty checkout.
- `examples/cascadia/local_check.py` runs the example and its checks in one
  command and can serve an offline results page,
  `examples/cascadia/homeward_dashboard.py`, on 127.0.0.1 with `--serve`. See
  `docs/cascadia_river_homing.md` and `docs/cascadia_dashboard.md`. To have a
  coding agent set it up and run it end to end, give it the prompt in
  `examples/cascadia/AGENT_PROMPT.md`.
- `geo_infer_act.core.efe_decomposition` evaluates risk and ambiguity and the
  exact relation to pymdp 1.0.5's score; see `docs/cascadia_river_homing.md`.
- `examples/cascadia/homeward.py` runs and verifies portable designs. Its
  optional `app` command accepts bounded local jobs. `prepare-gnn` sets up
  a pinned exporter for custom cue, movement, habit and preference parameters.
- `examples/cascadia/cascadia_study.py` compares declared seed grids under
  reference, uniform-habit and uninformative-odor assumptions. It retains
  source custody, every trajectory and censored arrivals; `validate_study.py`
  checks the archive without rerunning inference. The retained edition is
  documented in `docs/cascadia_seed_study_20261012.md`.
- `models/river_homing_study.py` owns study semantics and bounded JSON designs;
  `models/river_homing_study_evidence.py` checks saved run agreement. The
  `--design` option excludes CLI study overrides. CLI design rejection uses
  lazy ACT package exports and defers scientific execution/plot imports until
  after parsing; invalid input never initializes the scientific stack.
- `examples/cascadia/study_explorer.py` projects a qualified edition to an
  offline interactive HTML view through `runners/study_visualization.py`.
  Existing destinations are refused before scientific imports; new outputs
  retain full qualification and an atomic exclusive create.
  See `docs/cascadia_workflow.md` for configuration, ownership and teaching.
- `runners/study_diagnostics.py` scores recorded observation-time posteriors;
  `examples/cascadia/study_diagnostics.py` exports manifest-bound JSON. See
  `docs/cascadia_diagnostics.md` for units, clock alignment and score bounds.
- `runners/model_pair.py` executes separate compatible GNN agent/process
  artifacts with real pymdp; `examples/cascadia/run_model_pair.py` creates
  editions and checks integrity or fresh replay. See `docs/cascadia_model_mismatch.md`.

## Documentation Notes

This README describes current repository state only. Keep examples and claims tied to importable code, tracked files, or validation commands.
