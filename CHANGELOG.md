# GEO-INFER Changelog

All notable changes to the GEO-INFER framework will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `WildfireRiskAnalyzer.calculate_fire_weather_index` accepts
  `hemisphere="south"`. Duff and drought codes then use the Canadian monthly
  factors six months away, the published southern-hemisphere shift. Northern
  calls are unchanged, and fine fuel moisture still ignores the month. The
  daily Van Wagner (1987) step already on main is what issue 261 asked for.

### Fixed

- Keetch-Byram daily drying now multiplies the published coefficient
  -0.001736 by mean annual precipitation in millimetres, not by inches.
  This corrects the existing drought-factor formula; it is not a new
  fire-weather system.
- The Homeward dashboard and application servers start without a reverse DNS
  lookup, which could block them for more than 30 seconds on macOS.
- The Homeward Evidence tab no longer scrolls sideways on narrow phones with
  wide system fonts. A long file name in a table caption now wraps, and the
  browser check also measures every tab at 320 pixels with a wide font.

## [0.5.1] - 2026-12-24

[PR #160](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/160)
prepared the version metadata on 2026-12-01. This release also contains the
later changes on `main`, listed first. Where both name the same dependency or
the GNN pin, the later entry gives the released state.

### Added

- ACT plans several moves ahead on networks with thousands of states.
  `core.flow_planning.LookaheadPlanner` scores every action sequence exactly by
  grouping states that the remaining moves cannot tell apart. Its results equal
  pymdp 1.0.5 at depth one and dense evaluation at greater depths.
  `models.river_homing_sparse.compile_sparse_river_homing` compiles river-homing
  networks without a dense transition table, and `branching_river_homing`
  declares abstract rivers of any size.
- `core.h3_belief_field.H3BeliefField` updates one belief per H3 cell for large
  grids that share a model. It matches `SpatialActiveInferenceAgent`, which is
  limited to about 1,000 cells and now names the alternative in its size error.
- `runners.planning_depth.run_planning_depth` compares planning depths on shared
  random numbers. `examples/cascadia/planning_depth_study.py` runs the study in
  `GEO-INFER-ACT/docs/planning_depth_study.md` on a CPU.
- `FlowNetworkSelection` accepts `outlet="largest"` and `max_sea_gap` for fine H3
  resolutions, where the retained lower Smith River lines leave a second sink
  and end short of the coast. The defaults and the reference network are
  unchanged.

- Homeward supports reproducible paired seed studies, a sensitivity design,
  a guided replay of the agent and environment laws, cumulative arrival
  curves and per-seed outcomes. The opt-in app resumes interrupted studies.
  Delivery verification checks the viewer and exported data.
- The operational GNN exporter now uses v2026.12.12. All four teaching
  models match their earlier artifact bytes. The published companion release
  identities and retained study editions are preserved.

- `docs/examples/` holds one folder of short, numbered pages per runnable
  example. `docs/examples/homeward/` explains the Homeward simulation in thirteen
  pages: the scenario and its reference run, the river network and H3 cells, the
  generative model (A, B, C, D, E), the closed loop, how active inference is used
  (belief update, free energy, expected free energy as risk plus ambiguity, the
  habit prior and action choice, with what is not used), GNN provenance, the
  output files and dashboard, verification, the retained seed study, extension
  patterns, a glossary and the agent runbook. The model and active-inference
  pages carry Python examples that `validate_doc_examples.py` runs, and
  `tests/integration/test_homeward_docs.py` ties the pages' links, paths, flags
  and reference numbers to the example. The pages, and
  `docs/cascadia_river_homing.md`, state that the agent seed is recorded but has
  no effect, because pymdp's action selection is deterministic here.
- The Homeward dashboard has a Journey section (the kind of water the true fish
  was in, stage by stage, with the lower-bound, natal-stream and home marks) and
  a How the fish decides section (a static figure of the six-move loop with a
  numbered explanation whose counts come from the model). The seed-study table
  now says what each condition changes (`CONDITION_NOTES`, checked against
  `condition_parameters`) and defines the identity gap and decision margin;
  overlapping event labels on the charts move up a row. Under the policy table
  beside the map, a sentence says whether the action taken has the lowest
  expected free energy (to three decimals), ties for it, or was chosen because
  the habit prior `E` raised its probability, and counts the steps of the run
  where it had the lowest (29 of 48 in the reference run).
- The Homeward dashboard explains its own terms in a collapsed glossary (belief,
  free energy, expected free energy with risk and ambiguity, light cone, lower
  bound, H3, GNN). `AGENT_PROMPT.md` checks the installed uv against the
  `uv.toml` pin before the one `uv sync`, names the pinned installer version, and
  offers a one-sentence short form for agents that can fetch a URL; tests tie
  the uv version and the URL in it to the repository.
- The Cascadia river-homing ("Homeward") example has a one-command local check,
  `GEO-INFER-ACT/examples/cascadia/local_check.py`, that runs it from the
  committed fixtures, asserts the documented reference events, checks the
  figures and re-validates the retained 2026-10-12 seed study, and a single
  copy-paste agent prompt, `examples/cascadia/AGENT_PROMPT.md`, that takes a
  coding agent from a clean machine to a verified run. The documented install is
  `uv sync --package geo-infer-act --extra examples --extra gnn`; without the
  `gnn` extra the run stops on a missing `geo_infer_time`.
- `local_check.py` begins with a `preflight` stage that checks the Python
  version, every third-party import, the exact pymdp 1.0.5 distribution, the
  retained archive and a writable output directory, and names the install
  command when one fails. Its tests cover a missing ffmpeg, a rerun into the
  same output and a failed preflight.
- The Cascadia example has an offline results dashboard,
  `GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py` with its template
  `homeward_dashboard.html`. It turns a run directory into one HTML file: the
  verdict, a typed H3 map with a step slider and a prior light-cone toggle, the
  belief, free-energy and risk-plus-ambiguity series, eleven checks recomputed
  from the saved files, the GNN v1 model, the retained 2026-10-12 seed study as
  recorded and the file digests. The page makes no network request, carries no
  clock, so two builds into one directory are byte-identical, and is written
  atomically. `docs/cascadia_dashboard.md` documents it and
  `tests/integration/test_cascadia_dashboard.py` tests it, including escaping
  and the offline contract. It shows what the run files contain and does not
  rerun the model or check the Lean proof.
- `local_check.py` gains a `gnn_provenance` stage and a `dashboard` stage, which
  writes `OUTPUT/dashboard.html` even after another stage failed, so a failing
  run shows its failure. New options: `--serve` (serve `OUTPUT` on 127.0.0.1
  after the stages, with a `READY` line and `OUTPUT/server.pid`), `--serve-only`
  (serve an earlier run without running a stage), `--port`, `--open` and
  `--json` (one JSON object as the last line). There is no option for another
  host. `local_check.json` gains `exit_code`, `dashboard`, `next_steps` and
  `optional_files_missing` (the MP4 when `ffmpeg` is absent). The server serves
  only files that resolve inside `OUTPUT`, answers a foreign `Host` with 421 and
  listens as soon as its port is bound; a run first removes the previous
  dashboard, manifest and figures, and never deletes a `retained/` folder it did
  not make. The dashboard's sections draw independently, so one failure shows an
  alert instead of blanking the page, and its slider has an accessible name.
- The Cascadia example checks its GNN export against the repository's pin.
  Every run records `gnn_pin` in `run_manifest.json` (the pin, the export
  record's revision and tag, `matches` and `problems`), and the export record
  gains `gnn_tag`. `--refresh-fixtures` now raises a `RuntimeError` and writes
  nothing unless `--gnn-repo` is at the revision in `.github/gnn-pair.json`
  with no uncommitted change under `src`, `pyproject.toml` or `uv.lock`. The
  comparison covers identities and does not authenticate the GNN source. `tests/integration/test_cascadia_gnn_pin.py`
  covers it.

### Changed

- Repository documentation under `docs/` is organized by task. `docs/README.md`
  links to four hubs: guides (installation, first analysis, GNN interchange),
  reference (modules by theme with package and catalog links, architecture,
  APIs and conventions), development (validation, contribution, release) and
  the manuscript. `rewrite_readme_agents.py` renders the hub READMEs, and
  `validate_documentation.py` checks them as authoritative pages. The root
  Module Themes now list AG under Spatial & Place-based and BIO under
  Governance, Risk & Domain; `CLAUDE.md`, `.agents/` and the OPS and TEST
  manuscript sections follow. This re-lands the reviewed #152 candidate on
  current `main` (#153).
- The lock moves NumPy from 2.4.6 to 2.5.5 on Python 3.12 and later (#163);
  Python 3.11 stays on 2.4.6 because NumPy 2.5 requires 3.12. Under the strict
  warning policy, NumPy 2.5's deprecations of assigning `ndarray.shape` and of
  the generic `timedelta64` unit fail any library that still uses them, and
  pandas 2.3.3, the last 2.x release, still does. The lock therefore also moves
  pandas 2.3.1 → 3.0.6, statsmodels 0.14.5 → 0.15.0, geopandas 1.1.2 → 1.2.1,
  pyogrio 0.11.1 → 0.13.0, joblib 1.5.1 → 1.6.0, matplotlib 3.10.5 → 3.11.2,
  rasterio 1.4.3 → 1.5.2 (1.4.4 on Python 3.11), netCDF4 1.7.2 → 1.7.5.1.post1
  and click 8.2.1 → 8.5.1. NORMS raises its pandas cap from `<3` to `<4`. The
  warning policy is unchanged. pandas 3.1.2 with shapely 2.2 is not adopted:
  199 unit cases failed on that pair.
- pandas 3 compatibility: ART's automatic legend column and ECON's
  WKT/GeoJSON geometry parsing select text columns by both the pandas 2
  `object` dtype and the pandas 3 `str` dtype. Before, ECON's
  `load_regional_data` passed WKT text to GeoPandas as if it were geometry.
  TIME's `normalize_datetime_index` keeps a declared calendar cadence, such as
  month ends, exactly when it still generates the UTC axis. pandas 3 drops
  those offsets on timezone conversion, which reported a two-sample monthly
  series as `696h`. TIME's decomposition passes `extrapolate_trend=period - 1`
  instead of the deprecated `"freq"` value, with the same result.
- BAYES drops its `arviz<1` cap (#162). ArviZ 1.x requires Python 3.12, so the
  lock moves Python 3.12 and later to arviz 1.3.0 (with arviz-base 1.3.1,
  arviz-stats 1.3.3, arviz-plots 1.3.2 and lazy-loader 0.6), PyMC 5.25.1 →
  6.3.2, PyTensor 2.31.7 → 3.3.4, numba 0.68.1 → 0.68.0 and nutpie 0.16.8 →
  0.16.11. Python 3.11 keeps arviz 0.23.4, PyMC 5.25.1 and PyTensor 2.31.7.
  The root and SPM `bayesian` extras give PyTensor per-Python ranges:
  `>=2.31.7,<2.32` on 3.11 and `>=3.2.2,<3.3.5` on 3.12 and later. PyMC 6.3
  imports `pytensor.ifelse`, which PyTensor 3.3.5 deprecates, and PyMC 6.4
  needs SciPy 1.18. A new `geo_infer_bayes.utils.arviz_compat` module carries
  every BAYES ArviZ call, so posteriors are `xarray.DataTree` under arviz 1.x
  and `InferenceData` under 0.23. `PosteriorAnalysis.summary()` returns the
  installed ArviZ's interval columns (`eti89_lb`/`eti89_ub` under 1.x); the
  spatial analysis example prints `credible_interval` instead of the 0.x
  `hdi_3%`/`hdi_97%` columns.
- SPM's Bayesian GLM, BAYES's `PyMCInterface.sample` and ACT's PyMC
  integration name PyMC's own NUTS (`nuts_sampler="pymc"`, PyMC 5's default).
  Otherwise PyMC 6 switches to nutpie whenever it is installed, and ACT's
  `backends` extra installs it through bayeux-ml. PyTensor 3.3's default
  linker is Numba rather than C; the SPM C-linker check is unchanged. ACT's
  PyMC integration also runs its four chains in-process (`cores=1`): PyMC
  forks worker processes on Linux, and forking after ACT's bayeux backend has
  loaded JAX can deadlock.
- The Cascadia reference fixtures were re-exported by GNN v6.0.0
  (`574a43ed25670d52e1e6c0a8418ab25cb2f47041`, the revision in
  `.github/gnn-pair.json`) instead of `d20b76a5486592b1e7ee8a36029cea0f14c4f052`.
  The artifact's canonical digest `50810e9083d6...` is unchanged, as are the GNN
  source, state IDs, domain sidecar and artifact files; only
  `smith_river_homing.export.json` changed (revision, `gnn_tag`, and the GNN
  interpreter and H3 versions). The reference events (entry at step 23, home at
  step 26, lower bound 13) did not move. A consumer that copies the export
  record, such as a FEP_Formal slice that records the GNN revision, still holds
  the earlier revision until it is refreshed.
- `local_check.py` exits 2, not 1, when `preflight` fails or the arguments are
  unusable (an unknown option, a busy or out-of-range port, `--port` without a
  serve option, `--serve-only` with no dashboard); 1 now means that a stage
  failed. `AGENT_PROMPT.md` is rewritten as one prompt that installs, runs
  `local_check.py --json`, serves the dashboard in the background, checks it
  with `curl`, and reports a section-by-section walk through the page. It drops
  the optional second `uv sync` and test step; the tests stay in
  `docs/cascadia_river_homing.md`. `test_cascadia_local_check.py` checks the
  prompt against the parser, the repository paths and the dashboard headings.
- The reference events of the Cascadia example now live in four places that
  change together: `local_check.EXPECTED_EVENTS`, `homeward_dashboard.REFERENCE_RUN`
  (a test ties the two), `docs/cascadia_river_homing.md` and
  `test_cascadia_river_homing.py`.

### Fixed

- SPACE preserves small differences in great-circle distances near
  antipodes. This also corrects distance joins near half a circumference.
  Equivalent coordinates at either pole or across ±180° now have zero
  separation even for very small join thresholds.
- ACT's missing-package test now restores the original SPACE modules so
  later tests in the same Python process can import and reload them.
- Local gate commands honor the workspace selected by
  `UV_PROJECT_ENVIRONMENT`. Paired GNN verification now checks which
  GEO consumer interpreter ran and verifies its recorded revision,
  lock digest and dirty state against the selected checkout.
- The manuscript workflow now uses the cross-reference filter built for
  Pandoc 3.11 and checks the build pairing before rendering.
- ACT's `backends` and `direct-backends` extras now select PyTorch below
  2.16. Pyro 1.9.2 needs `torch.jit.script` at import time, and PyTorch
  2.16 removed it. The standalone `numpyro` extra is unchanged.
- The Linux test runner checks descendants of an unreaped launcher when
  `ps` omits their launch token. A live descendant with an unreadable
  environment now fails the census. Reused process IDs are checked by
  creation time within the original deadline. Cleanup still requires proof
  of ownership. If an identity or status check also raises `AccessDenied`,
  the saved diagnostic includes any initial kernel facts already observed.
- Homeward documentation: `mathematical_framework.md` now gives the policy
  posterior with the habit prior, `q(π) = σ(ln E(π) − γ × G(π))`;
  `fep_lean_notation_bridge.md` says `fep-008` (argmin) and the softmax rows do
  not cover a habit prior, so they do not describe the Homeward action choice;
  the pymdp paper (Heins et al. 2022, JOSS 7(73), 4098) is in `references.md`;
  `AGENT_PROMPT.md` gives the run time as one to two minutes, reads out the
  new policy sentence, and says what the preflight does without `--extra gnn`;
  `cascadia_homing.py` reports `run_manifest.json` in its file count.
- `cascadia_homing.export_with_gnn` (the optional `--gnn-repo` re-export, also
  used by `cascadia_study.py`) probes GNN's exporter in the given interpreter
  first. A missing checkout, interpreter or GNN `geo-infer` extra now raises a
  `RuntimeError` naming the fix, rather than a bare `CalledProcessError`, and a
  relative `--gnn-python` no longer re-resolves inside the GNN checkout.
- BAYES `PosteriorAnalysis` reads a single-chain pooled `(n_draws, k)` vector
  parameter as one chain of `n_draws` draws. It had been passed to ArviZ 0.x
  unchanged, which read it as `n_draws` chains of `k` draws, so its summary
  and R-hat used the wrong axes.
- BAYES PSIS-LOO reports `se = sqrt(n * Var(elpd_i))` with the sample variance
  (Vehtari et al. 2017, eq. 23), as arviz 1.x and R `loo` do, instead of
  arviz 0.x's population variance; `se` is 0 for one observation. With fewer
  than five Pareto-tail draws the weights stay unsmoothed with `pareto_k = inf`
  under both ArviZ majors, and a tail that cannot be fit reports `inf`
  instead of NaN.

- The 39 module pages under `GEO-INFER-INTRA/docs/modules/` no longer assert
  `__version__ == "0.4.0"`. Their import examples now check the runtime
  `__version__` against the installed distribution's metadata, so a release no
  longer breaks them: `validate_doc_examples.py` passes 83/83, up from 44/83.
  ACT's runner contract test drops the same stale literal while still checking
  that `package_version()` falls back to `__version__`.
- `validate_test_contracts.py --strict` accepts pytest's built-in
  `filterwarnings` marker. It had rejected SPM's targeted NUTS overflow filter
  as an unknown marker, so the strict test-contract gate failed on `main`.
- `check_coverage_floor.py` maps changes under `docs/manuscript/` to the ROOT
  coverage profile again. It still matched the old top-level `manuscript/`
  directory, so a manuscript-only change skipped ROOT coverage.
- ECON's non-Bearer authorization test checks its three schemes in a plain loop
  instead of `unittest` `subTest`. pytest 9 counts each subtest in the JUnit
  suite total, so the unified runner reported a testcase count mismatch
  (declared 206, recorded 203) and failed the ECON unit suite.
- Six files that the manuscript move pushed past the line limit are
  reformatted, so `ruff format --check` passes again.
- The packaged agent skills bundle (`geo_infer_api/agent_skills.json`) is
  regenerated. It still carried the root `SKILL.md` text from before the
  manuscript moved to `docs/manuscript/`.
- `cascadia_homing.run` no longer raises `FileNotFoundError` after the run when
  the committed `smith_river_homing.export.json` is absent: the manifest's
  `gnn_export` is `null` and `gnn_pin` reports the record as missing.
- The `homing` stage of `local_check.py` deletes `OUTPUT/dashboard.html` and
  `OUTPUT/homing/run_manifest.json` before it runs, so a failed rerun into the
  same directory cannot leave an earlier run or dashboard that looks current.
- The Homeward dashboard's verdict says when its count was taken before its own
  dashboard stage was recorded, so 17 of 17 from `local_check.py` and 18 of 18
  from a rebuild are distinguished on the page instead of in the documentation
  alone.
- The Homeward dashboard test for non-UTF-8 figure names skips on filesystems
  that reject such names (macOS/APFS) instead of failing before the dashboard is
  built; it still runs where the name can be created.

### Security

- The lock moves MLflow (`mlflow`, `mlflow-skinny`, `mlflow-tracing`) from
  3.17.2 to 3.18.0 (#158), which fixes CVE-2026-53995 (GHSA-wqmh-qccw-pqwf).
  MLflow is only used by GEO-INFER-AI's `mlops` extra. That module's 221 tests,
  15 of them MLflow tests, pass on 3.18.0, as do all 45 integration suites.

The next three entries were added after publication. The changelog inside the
0.5.1 source archive does not contain them; the release notes do.

- COMMS rejects every REST and WebSocket token until `COMMS_JWT_SECRET` is set
  (#233). Before, it accepted any bearer token when the secret was missing.
  COMMS and ECON allow credentialed cross-origin requests only for an explicit
  origin list without a wildcard. SPACE, DATA and the HEALTH command-line server
  no longer allow them.
- LightGBM is removed from the root `ai` and `all` extras and from three example
  installs (#232). No code used it, and GHSA-fhjh-xqqj-cjf5 listed no patched
  version at review.
- The documentation extras require `docutils>=0.23.1`, which fixes
  GHSA-c3cf-rq9c-2hg9 and GHSA-v94f-35v7-v735. The Sphinx tools in those extras
  now need Python 3.13 or later. On 3.11 and 3.12 the extras install docutils
  alone.

### Version preparation (2026-12-01, #160)

- BAYES: drop the `numpy<2` cap; cap `arviz<1`, the real constraint (arviz 1.x
  migration tracked separately). BAYES also raises its floor to
  `xarray>=2026.4.0`, because older xarray creates a unit-less `timedelta64` at
  import, which NumPy 2.5 deprecates and the strict pytest policy turns into a
  collection error. The lock now resolves numpy 2.4.6, arviz 0.23.4 and xarray
  2026.9.0, with the upgrades NumPy 2 forces on previously locked packages:
  tensorflow 2.22.0, numba 0.68.1, ortools 9.15 and protobuf 6. The lock stays
  on NumPy 2.4 because the locked joblib, rasterio, pandas and matplotlib
  releases still trigger NumPy 2.5 deprecations under the strict pytest policy.
- Dependencies: vaex is removed from the root `performance` and `all` extras,
  along with the 29 packages only it required. No code imports vaex, CI already
  skipped it, and no vaex release supports NumPy 2 without forcing dask back to
  2024.8.2 on Python 3.11. ACT's `backends` extra keeps `jax<0.5`: bayeux-ml
  0.1.15 imports tensorflow-probability 0.25.0 (both the latest releases), whose
  JAX substrate uses an API that later jax releases removed.
- The paired GNN interchange pin (`.github/gnn-pair.json`) now selects the
  published GNN v5.4.0 release (`e2bba8ae2bb5c656558a59cfa5927229f3f4e436`), a
  licensing release whose exporters, parsers and schema roster are unchanged
  from v5.3.0. The paired interchange gate, the pinned reader and the pin
  lineage check pass. The published companion identities in
  `.github/companion-releases.json` stay at GNN 5.0.1 and FEP_Formal 2.1.0 until
  a FEP_Formal release and a GNN 5.4.0 version DOI exist.
- The 45 DOCS-01 spatial preview cards and their module pages were regenerated
  with `build_docs_previews.py`, so every card prints AGPL-3.0-only. The
  regeneration also brings the bundles to the producer's current output
  (refreshed H3 geometry, a labelled map region, and the preview section the
  producer maintains on each module page). The DOCS-01 browser verification was
  re-run against the regenerated bundles, with all nine checks passing; the
  receipt records that OpenStreetMap tiles were unreachable from the
  verification environment.

## [0.5.0] - 2026-11-30

### Licensing

- GEO-INFER is now licensed under the GNU Affero General Public License v3.0
  only (`AGPL-3.0-only`, full text in `LICENSE`), replacing CC BY-NC-SA 4.0.
  Releases up to and including v0.4.0 remain available under CC BY-NC-SA 4.0;
  AGPL-3.0-only applies from v0.5.0 forward. Commercial use is permitted. If you
  modify GEO-INFER and make the modified version available to users over a
  network, AGPL-3.0 section 13 requires offering those users its Corresponding
  Source.
- Third-party material keeps its own terms, listed in `NOTICE` and mapped
  path-by-path in `REUSE.toml` (REUSE 3.3 compliant; licence texts in
  `LICENSES/`): the SRAI documentation snapshot (Apache-2.0 AND BSD-2-Clause),
  the Cascadia Bioregion Boundary data by Aquila Flower (CC BY-NC-SA 4.0,
  publisher licence), and USGS and U.S. Census Bureau data (U.S. Government
  works, public domain).
- Root and module `pyproject.toml` licence expressions, runtime `__license__`
  values, OpenAPI licence objects, `CITATION.cff`, the `.aii` sidecar, the
  generated READMEs (new License section) and new module preview cards name
  AGPL-3.0-only. `.github/companion-releases.json` targets 0.5.0 with the same
  published companions (GNN 5.0.1, FEP_Formal 2.1.0).

### Security

- Answer missing, non-Bearer and invalid REST credentials with HTTP 401 and a
  `WWW-Authenticate: Bearer` challenge in ECON, COMMS and SEC (#132). ECON and
  COMMS use `HTTPBearer(auto_error=False)` and raise the challenge themselves,
  because their declared `fastapi>=0.100.0` range includes releases before
  0.122 that answer a missing Bearer header with 403. 403 remains reserved for
  authenticated callers without a permission.
- Repair COMMS REST authentication: routes received the `HTTPBearer` scheme
  object instead of parsed credentials, so every authenticated request failed
  with HTTP 500. Routes now resolve credentials through `Security`.

### Maintenance

- Bump ACT's `inferactively-pymdp` pin from `1.0.4` to the released `1.0.5`
  and regenerate `uv.lock` (only the pymdp resolution changes). `1.0.5` is a
  correctness release: it keeps structural zeros out of Dirichlet expectations,
  draws each stochastic control factor with its own PRNG key, batches marginal
  multiaction probabilities, preserves the action axis for empty
  `B_action_dependencies`, fixes `dot_likelihood` to squeeze only axis 0, and
  drops pymdp's `jax<0.11.1` cap. ACT builds one control factor with
  `batch_size=1`, explicit RNG keys and `sampling_mode="marginal"`, so the
  adapter's version contract, the exact EFE-identity tests and the H3 posterior
  contracts stay green under `1.0.5`.
- Adopt the GNN–FEP shared pin reader. Advance `.github/gnn-pair.json` to GNN
  `v5.1.0` (`75c834bd8519dc7b5adc4d24f16bf393cfd1ecdf`) and run
  `python -m gnn.importers check --repo . --require-pointer` from the pinned
  checkout in the `gnn` arm, then delete this repository's own pin reading:
  `scripts/gate.py` no longer asserts the pin schema or revision shape, the
  companion-revision workflow step selects the revision alone, and the pin
  freshness review consumes the reader's `pin` record. Retain the lineage,
  published-companion identity and interchange-custody checks.
- Remove obsolete optional-TIME availability scaffolding from the PLACE bridge,
  retaining its public capability property and value-only sequence statistics;
  convert seismic event epochs with an explicit UTC timezone.
- Correct PLACE skill dependency guidance and regenerate the packaged skill
  reference bundle. Share SPACE's H3 version parser while preserving backend
  unavailability and utility import errors for unsupported versions.
- Replace the stale data-format guide with actual vector/raster I/O contracts
  and a maintained executable GeoJSON/GeoTIFF round-trip example.

## [0.4.0] - 2026-10-25

### GNN 5.0.1 and FEP_Formal 2.1.0 compatibility

- Pin the released GNN source and record exact companion commits, annotated tags,
  versions and source DOIs. Validate the three checkouts and their actual pin
  relationships; retain the published GNN release's earlier GEO baseline.
- Accept GNN's optional Step 7 notation audit metadata in categorical and Gaussian
  artifacts with strict structure and timestep consistency. Retain provenance in
  canonical snapshots and exercise real derived exports through paired replay.
- Keep matrices, axes, explicit units, inference algorithms and existing Cascadia
  proof fixtures unchanged. Source compatibility and numerical replay remain
  distinct from historical Lean compilation and broader formal proof.
- Upgrade the locked Brotli decoder to 1.2.1 and apply reviewed security updates
  to affected dependency branches, preserving project metadata and the named
  Python 3.11/3.12 profiles. Add frozen universal dependency auditing with exact
  package-roster and source/lock custody checks. Keep the upstream Torch pt2
  limitation explicit; catalogue coverage does not establish its remediation.
- Repair interchange commands and paths, publish a current companion compatibility
  guide, and link the released software versions from citation metadata.

### Validation compatibility

- Select official Torch 2.13.0 CUDA 12.6 on Linux x86_64 so Torch and
  XGBoost share one NCCL distribution. Bind isolated wheel installation to
  the exact locked artifact and hash; retain explicit advisory mappings
  for the released variant and preserve other platforms and minimal profiles.
- Compare nested Windows test timings within one synthetic clock coordinate,
  preserving the production timing code and exact deadline assertions.
- Use Starlette's canonical 422 status with the same numeric fallback for
  older declared versions, preserving invalid-GeoJSON validation responses
  under strict warning handling.
- Align the ECON missing-credentials regression with FastAPI's current 401
  Bearer challenge. Production authentication checks retain their behavior.
- Declare security-patched HTTPX2 in the workspace development group for
  Starlette's current test client. Retain existing HTTPX consumers, runtime
  package requirements and strict warning handling.
- Collect all 15 optional-import boundary cases separately under pytest 9,
  preserving isolated child processes, assertions and timeouts. Keep strict
  JUnit counts and selected/executed test identity checks unchanged.

### Documentation accuracy and template publication (2026-10-18)

- Correct legacy guides that advertised nonexistent umbrella imports, commands,
  ontology runtime APIs, Kafka integration and authentication middleware. Keep
  conceptual designs and external application patterns explicitly labelled.
- Validate malformed code fences and nonexistent imports across module docs;
  check explicit skill Python syntax. Preserve executable example assertions.
  Canonicalize the duplicate H3 README case alias for portable checkouts.
- Add optional source-bound docxology/template PDF rendering in a separate
  interpreter, with exact template revision, input/runtime/owned-process
  receipts and the generated graphical abstract on the cover. Share the
  manuscript's line-breaking settings across rendering lanes.
- Disable bytecode writes in the isolated template worker; verify clean
  failure paths independently of a developer's global Git ignore settings.
- Correct manuscript metric, fingerprint and interruption descriptions and
  verify bibliography metadata against primary sources. Historical acceptance
  measurements remain labelled with their original source checkpoint.
- Flush the interruption fixture's required stdout before publishing readiness,
  preserving child cleanup, failed receipts, hash checks and existing deadlines.

### Native swarm memory measurement (2026-10-16)

- Keep ANT's fresh-process RSS benchmark independent of inherited coverage
  autostart, and reject active tracing/profiling in that measurement child.
  Preserve its real workload, 200 MiB ceiling, 60-second deadline and parent
  suite coverage. Retain phase timings and timeout stack diagnostics.

### Complete sourced Cascadia boundary (2026-10-16)

- Capture Aquila Flower's licensed watershed delineation from its named ArcGIS
  service with original metadata/geometry, stable FID inventory, source epoch,
  complete WGS84 extent, attribution and hash-bound offline replay. Preserve
  every vertex and the historical USGS display-layer captures.
- Verify captured boundary custody before rendering, fit the full extent, display
  publisher/license credit, and keep narrower USGS-layer scope explicit.
- Exercise complete, incomplete, changed-license/source/epoch/extent and tampered
  captures, portable raw-byte checkout and installed Cascadia wheel rendering.

### Service deployment qualification (2026-10-16)

- Preserve runtime PR89 and use frozen, hash-locked Python 3.12 CPU service
  profiles for BIO, OPS and IoT. Remove unconstrained service dependency installs,
  align Compose build contexts, and restrict Docker context contents.
- Add the real IoT uvicorn factory with strict explicit configuration and worker
  ownership. Keep the entrypoint as a direct exec for signal delivery.
- Build and start all three actual images in a dedicated CI health gate, retaining
  failure and image/runtime evidence. Keep CI cache contracts tied to the selected
  interpreter and require both compatibility versions independently of order.

### Module composition

- Add EXAMPLES `LocalAPIConnector` and explicit constructor injection for real
  in-process module compositions. Validate dependency graphs and budgets, apply
  output mappings in parallel groups, cancel and drain unfinished peers, retain
  unique execution identities and completed timing metrics, and restrict recovery
  to explicitly bounded retries without changing required steps to optional.
  Feedback convergence now orders iteration indices numerically. Real persisted
  DATA→SPACE→TIME→ENERGY compositions run through sequential and parallel modes.

### Module correctness and routing additions

- TRANSPORT now honors cost and emissions edge weights, uses bidirectional
  Dijkstra when requested, preserves node identifier zero, and reports totals
  from the selected parallel edge. Unknown route objectives fail explicitly.
- ENERGY demand fitting preserves daily and sub-daily time spacing within
  calendar months and rejects missing timestamps and nonfinite observations.
- GIT conflict analysis excludes diff3/zdiff3 ancestor sections. Cherry-pick
  resolution preserves complete indexed file bytes, stages only resolved paths,
  and finishes empty resolved picks without creating a spurious content change.
- TEST accepts either valid POSIX primary error when a scanner fails before
  the deadline or during timeout cleanup, retaining output and diagnostic checks
  without changing execution budgets.

### 0.4.0 candidate preparation

- Generate GitHub's `.github/README.md` and the root overview from one source,
  with a runnable Crescent City H3 example, workflow entrypoints and linked
  module inventories. Check both pages for drift and relative-link failures,
  including deletion of the GitHub entrypoint.
- Remove six obsolete root handoff/scope reports and the historical ISA;
  keep historical references pinned to their original files in Git history,
  and point current acceptance guidance at the maintained release and issue
  ledgers. Install SPACE and ACT together in the first-analysis walkthrough.

- Pin ACT to `inferactively-pymdp==1.0.4` (hashable policies, an exact
  parameter info-gain fix, and a `jax<0.11.1` cap that the locked JAX 0.4.38
  already satisfies). The Cascadia river-homing run is bit-identical under 1.0.4:
  every observation, action, belief and float diagnostic matches 1.0.3, and only
  the recorded version changes. The required version now lives in one constant
  per owner (`EXPECTED_PYMDP_VERSION` in the adapter, `REQUIRED_PYMDP_VERSION` in
  each validator); tests, run titles and the gallery read it instead of repeating
  a literal, and the README generator derives its pymdp prose from the pin.

- Make INSURANCE queue timing tests deterministic with controlled timestamps,
  exact running-mean assertions and legitimate zero waits, removing dependence
  on wall-clock resolution without changing production queue behavior.

- Apply HEALTH facility-type filtering to zero-population counts, bound valid
  antipodal haversine roundoff, and calculate radius-query distances once per
  eligible facility while preserving tie order. Remove stale commented-out API
  stubs and document current query and spherical-distance contracts.

- Complete content-free Linux process-denial diagnostics with all-four GID
  equality; report missing credentials explicitly and restrict LSM mode output
  to known values, preventing arbitrary profile suffix disclosure. Keep ownership
  inspection fail-closed and historical denial causality unresolved.
- Reconcile tracked readiness documentation with accepted main PR #81 and closed
  issues #61–68; preserve the six unmet issue requirements and bounded next steps.

- Load SPACE's optional SRAI backend only on request or explicit discovery;
  default H3 operations no longer import its numerical/ML dependency stack.
  Preserve installed dependency failures when SRAI is requested. Measure ANT's
  unchanged 100-agent/200 MB memory contract in an owned fresh process, avoiding
  prior-suite resident allocations; preserve the earlier failure as unexplained.
- Document the existing native macOS 27 PyTensor compiler profile in root agent
  commands, retaining actual C compilation rather than a numerical fallback.

- Let manuscript sections flow across pages, removing unconditional section
  breaks that stranded short tails on otherwise empty pages. Retain the
  declared section order and native readability/layout acceptance.

- Add a hosted disposable-service acceptance job for real PostGIS, Redis and
  MinIO/S3-compatible operations, including projected/custom geometry and signed
  payload tamper rejection; retain receipts separately from installed clients.
- Correct DATA PostgreSQL generic retrieval/deletion and same-second identifier
  collisions. Write tables transactionally without replacing existing data;
  delegate PostGIS indexing to GeoPandas/GeoAlchemy2 and declare the required
  extra. Preserve observation identity for H3 and R-tree indexes with duplicate
  or string labels, retain schema/CRS on empty results, and isolate indexed data
  from caller mutation. Actual SQLite regressions cover SQL routing; native
  PostgreSQL service verification remains a separate acceptance requirement.

- Validate an orthonormal basis of the graph face-boundary numerical span;
  tiny invalid faces cannot pass the chain check and produce divergent curl
  projections. Analytical regressions cover tiny and large valid/invalid faces
  zero and dependent valid columns, and near-dependent invalid columns. Refresh readiness records to distinguish verified
  candidate evidence from historical failures and pending main publication.

- Make the non-pytest exit-code regression launch a real child and assert its
  exit code, output, failure classification and complete receipt custody;
  a metadata failure can no longer satisfy the test. Limit allowed-empty
  exit-code handling and pytest diagnostics to actual pytest entry points;
  ordinary commands returning code 5 remain failures even with allow_empty.

- Add MATH finite-real skew decomposition, transition/rate probability currents,
  detailed-balance checks and discrete graph Hodge projections with an explicit
  harmonic remainder. Analytical tests cover nonuniform stationary measures,
  irreversible cycles, face/no-face topology, disconnected gauges and invalid
  inputs; these numerical anchors do not claim external formal proof acceptance.
- Repair SPM formula rejection, degenerate radial/Gaussian bases and the default
  polynomial basis expansion; document supported grammar and polynomial order.
- Share locked CPU workspace installation and interpreter-specific uv package
  caches across CI jobs, with one cache writer per interpreter. Prune only
  those cache writers; readers skip cleanup of caches they never save. Cache parsed
  workflow fixtures while returning independent copies to each contract test.
- Stop manuscript verification admission after interruption, retaining the
  interrupted attempt and explicit not-run groups.
- Replace obsolete H3 installation/API examples and unsupported RNG docstrings
  with current uv, H3 v4 and generator contracts.

- Measure owning TEST source files named `test_*` instead of excluding them by
  filename, with regression coverage for each declared coverage configuration.
- Propagate ownership census timeouts separately from target pipe polling and
  retain target, census, cleanup and receipt timing evidence. Avoid regex scans
  of token-negative native rows while preserving exact ownership verification.
- Treat the Linux `PF_EXITING` kernel flag as a positive exit observation when
  an owned task's environment is denied after `exit_mm()` but before it is a
  zombie. Under hosted load that window outlasted the 50 ms observation budget
  and failed the GEO-INFER-SPACE coverage measurement after all 814 tests
  passed. Persistent denial of a live or unobservable task remains fatal.
- Append content-free kernel facts, observed at the moment of denial, to a
  persistent owned-process environment denial (run state, flags, `environ`
  inode owner, credential equality, thread count, no_new_privs, seccomp and
  LSM confinement without profile names) so the remaining short-lived
  live-task denial class (#78) can be identified. Platforms without POSIX
  credentials report no facts.
- Seed the MATH Metropolis-Hastings integration chain through its owning `rng`
  parameter. The sampler draws from its own generator, so the legacy global
  `np.random.seed` never reached it and the 200-sample mean tolerance stayed
  unseeded (hosted Python 3.12 drew a 1.035-off mean).
- Exclude the reserved `ROOT` and `ALL` selectors from the discoverer's
  generated module names. Hypothesis drew `ROOT`, which correctly resolves to
  the repository root rather than a `GEO-INFER-ROOT` directory; both
  selector meanings are now pinned by explicit tests.
- Run the manuscript generator's and ROOT tests' git commands with
  `core.fsmonitor=false`, matching the existing custody reads. A user-level
  `core.fsmonitor=true` made each shim-worktree `git status` start a detached
  daemon that outlived the worktree and failed ROOT acceptance as a leaked
  owned process.
- Preserve exact Cascadia publisher bytes and LF replay outputs through Windows
  checkout, and exercise explicit UTF-8 renderer reads under a cp1252 default.
- Synchronize deadline regression injections with real target completion and
  distinguish preliminary, final and cleanup scans, including a real forced
  incomplete poll without changing production deadlines. Permit a preliminary
  scan to retain the full original budget when the clock has not advanced.
- Reject empty programmatic runner selections, restore discovery after scoped
  runs, and bound parallel admission so fail-fast stops queued work. Retain
  admitted worker outcomes through repeated shutdown interruption before reuse.
- Validate and bound the manuscript producer's five JSON evidence records before
  upload, retaining a separate custody receipt on every outcome and rejecting
  replacement of validated source paths.
- Add a locked native Windows PLACE lane for real loopback worker deadlines,
  process cleanup, batch failure preservation and exact captured-source replay.
  Keep its installed profile isolated from optional sibling source paths and
  retain the real canonical poisoning failure as a separate negative control.
- Preserve LF lockfile bytes on Windows Git checkouts so raw receipt hashes
  match the committed workspace lock.
- Introduce strict TIME-owned UTC normalization and ordered H3 observation
  alignment, retaining explicit gaps and state identities across composition.
- Retain immutable execution attempts and require fresh JUnit/receipts; preserve
  all category lanes, add required slow tests and paired GNN interchange.
- Require owned JUnit reports for pytest console and Python module entry points,
  retaining both report aliases, split operands, and ordinary validator arguments.
  Negative report checks require the actual child exit and specific report
  diagnostic, so setup failures cannot satisfy them.
- Repair DATA async transport and optional integrations, IOT timestamp and bounds
  semantics, ART registry-only persistence, and OPS metrics lifecycle.
- Consolidate Cascadia inside PLACE, defer GPU probing, rename misleading AI
  value metrics and MATH memory constraints, and separate large climate timing
  cases from numerical unit tests.
- Align root, member, public runtime and citation versions to 0.4.0. This section
  records preparation changes, not publication or hosted acceptance. See the
  [migration guide](GEO-INFER-INTRA/docs/releases/0.4.0_migration.md).
- Solve LOG supply-chain models with the declared MILP constraints, preserve ACT
  scoring state and analyzer history across cell permutations, and verify SPM's
  real compiled backend with an explicit macOS 27 compiler profile.
- Execute maintained documentation examples, test all 45 installed wheels outside
  the checkout, and provision DuckDB Spatial explicitly for actual fast-path proof.
- Review SPACE, TIME and ACT method surfaces; correct H3 identity, owned caches,
  CRS processing, undefined spatial statistics, forecast cadence and options,
  missing-data aggregation, stream budgets, Gaussian measurement free energy,
  factored domain inference and elapsed-time causal dynamics.
- Bind ANT physical actions to real ACT transitions, preserve prediction retries
  without repeated physical work, and route RISK, PLACE and ECON through explicit
  temporal interfaces and failure boundaries.
- Preserve coverage interruption and cleanup diagnostics, recognize positively
  stopped Linux process identities within bounded census deadlines, and check
  manuscript census drift in the early documentation gate.
- Generate the manuscript prerequisites before ROOT coverage and synchronize
  subprocess regression fixtures with bounded readiness handshakes.
- Stabilize compressed HTTP fixtures and their parameter identities across
  independent test-category collections.
- Exclude internal native census observers from inherited launch ownership while
  retaining target ancestry, bounded inspection and fail-closed access errors.
- Declare the Windows process profile explicitly and run strict test-contract
  validation before the early runtime fixtures.
- Observe real descendant readiness and identity in cleanup regressions, retaining
  actual deadlines, immediate parent exit, and captured output under coverage.
- Require completed stream emission before timeout-retention assertions, checking
  exact payloads, receipt hashes, and the original command deadline.
- Index signpost directory facts once per render, restore caller state on failure,
  and exclude ignored scratch source files from generated public exports.
- Validate mixed ISO timestamp formats per record, count distinct invalid rows,
  and distinguish absent optional civic-intelligence packages from broken imports.
- Replace stale Active Inference and temporal tutorials with executable public
  interface examples and centralize manuscript inventory measurements.
- Retain full wheel build/probe logs and immutable wheel copies, validate operation
  code hashes, include staged bytes in source custody, and widen dispatch/scheduled
  diff gates to the complete tree.


### Post-0.3.0 waves (2026-09-26 .. 2026-09-28, PRs #40-#60)

- Ledger reconciliation and scope passes (#40, #44, #45, #52); test-guard and
  dependency-truth lanes (#41, #42, #47, #56, #60); ART offline VGG19 fixture
  (#46); release wheel attach and scheduled-run concurrency (#48, #49); stamp
  sweep (#50); flake hardening (#51, #53, #54, #59); repo-wide `ruff format`
  and format-check uv install (#55, #57); tag-scoped release gate,
  target-keyed release queue, manuscript PDF attach and no import-probe push
  leg (#53); GNN pair-pin bumps (#43 and later).

### Legacy sweep (2026-10-01)

#### Removed

- **Packaging mirrors**: 38 module `setup.py` shims and 45 module
  `requirements.txt` files; `pyproject.toml` + root `uv.lock` are the only
  dependency declaration. The `wheel` build requirement, `[tool.black]`,
  `[tool.isort]`, and the black/isort/pydocstyle dev dependencies are gone
  (Ruff is the only lint/format tool).
- **One-shot migration tooling and snapshots**: ten `GEO-INFER-INTRA/scripts`
  migration/fix scripts, the UV migration guide, and every bannered
  "Historical artifact" assessment snapshot.
- **Compatibility aliases and branches** (breaking for any external caller):
  `numpy.random.RandomState` seeds in every `resolve_rng`; ACT untyped
  coordinate-only boundaries, the SPACE `sys.path` fallback and
  `obj_array_zeros`; BAYES split `SpatioTemporalGP.predict(spatial, temporal)`
  and 3-argument `log_likelihood`; MATH `core` star re-exports,
  `info_spatial_entropy`, `GeoInferMathError` and `New*Error` aliases; SPM
  PyMC3 fallback and global-stream default; SPACE `HAS_CUPY/HAS_GPU/HAS_JAX/
  HAS_TORCH`, `use_gpu` and `spatial_join_kernel(resolution=)`; PLACE OSC
  loader attributes and Cascadia re-export shims; IOT `CoordinateTransform`,
  `OSCCatalog`, `HAS_GEO_*` and flat `max_change_rate`; SEC
  `SecurityUtils.sanitize_input`; OPS `DeploymentConfig.DockerConfig/
  KubernetesConfig`; RISK `seed` keyword/param aliases, legacy vulnerability
  keys and `CatastropheModelManager.models`; ART custom-algorithm files
  without `function_name`; SIM checkpoints without RNG snapshots.
- **Stray entrypoints**: ANT `run_tests.py`, ART `tests/run_all_tests.py`,
  GIT `clone_repos.py`, EXAMPLES `demo_orchestrator.py` and
  `update_to_thin_orchestrators.py`, OPS `setup_framework.py` and
  `geo_infer_paths.py`; `sys.path` hacks across tests, examples and scripts.

#### Changed

- Root `[tool.ruff.lint]` contract (E4/E7/E9/F/UP/B/NPY); the whole tree is
  clean and CI now runs `ruff check .` plus root-config `ruff check` on changed
  files. PEP 585/604 typing throughout.
- The seven vendored `utils/rng.py` helpers share one implementation
  (`resolve_rng`, `resolve_optional_rng`, `spawn_rng`, `derive_int_seed`),
  enforced by `validate_rng_helper_parity`.
- `validate_repo_contracts.py` rejects module `setup.py`/`setup.cfg`/
  `requirements.txt` and retired formatter sections; requirement-file parity
  machinery is deleted from `validate_packaging.py`.
- TIME and DATA timestamp normalisers reject naive datetimes.
- `calculate_aal` requires `exposure_years`; ART generators, MATH optimizers,
  SEC anonymization and IOT cross-validation take explicit seeds.
- `geo_infer_examples.orchestration` hosts the orchestrator engine used by all
  `run_orchestrator.py` scripts.
- README theme table is validated to list every module exactly once; module
  signposts advertise `uv sync --package <dist>`.

- **Hard-dependency import guards**: 72 `try/except ImportError` guards
  (plus `HAS_*`/`*_AVAILABLE` flags and fallback branches) around packages
  each module declares in `[project.dependencies]` are removed across ACT,
  ANT, API, BAYES, COMMS, DATA, IOT, MATH, NORMS, PEP, PLACE, RISK, SPACE,
  SPM and TEST; guards remain only for optional extras. BAYES LOO is always
  PSIS-LOO; DATA spatial indexes always use a real R-tree.
- **Tracked runtime logs** (EXAMPLES, OPS, PLACE, Cascadia) and the
  machine-specific Cascadia `data_cleanup_config.json`; `*.log` is ignored
  except the curated ACT audit bundle and INTRA realms receipts.

#### Added

- `validate_packaging.validate_test_import_parity` (DEP-02): every
  third-party or sibling import under a module's `tests/` must be declared
  (dependency, extra, or PEP 735 `[dependency-groups]`); remaining gaps live
  in `test` groups. CI and the canonical sync command use `--all-groups`.
- `validate_repo_contracts.validate_rng_helper_parity` and
  `validate_pyproject_only_packaging`.
- IOT `models.measurement.normalize_timestamp` (explicit-UTC contract shared
  with TIME/DATA).

#### Fixed

- SPM scale-location plot imported a nonexistent `scipy.stats.lowess`.
- ANT mutual information divided nats by an entropy in bits.
- PLACE Cascadia CLI validated an always-empty `locals()` lookup; data
  quality is wired to `geo_infer_data`'s `GeospatialValidator`; the cleanup
  config is written with portable relative paths.
- NORMS zoning report printed format specs instead of values, and area
  statistics were in square degrees / Web Mercator (now EPSG:6933 equal-area).
- RISK spatial correlation mixed degrees and kilometres.
- PLACE `process_to_h3` always returned `{}`.
- SPACE H3 visualization used the removed `plt.cm.get_cmap`.
- HEALTH loguru log format; CLI tests no longer write `logs/` into the repo.
- MATH/SPM/EXAMPLES scripts printed literal `".3f"` format specs.
- DATA tests whose `assert False` sat inside `except Exception`.

## [0.3.0] - 2026-09-17 — manuscript catalog wave + token auto-injection

> **Manuscript catalog.** The research manuscript became a deterministic,
> 50-page per-module catalog: one `GEO-INFER-*` section per module (45
> sections) with framework figures and auto-injected count tokens so no
> hard-coded numbers can drift. Alongside it: the README/AGENTS inventories
> were regenerated from the current module tree.

### Added (2026-09-16/17 — per-module manuscript wave + GEO_* tokens)

- **Per-module manuscript catalog** (50 pages): the manuscript was expanded
  into 45 `GEO-INFER-*` module sections, each a deterministic summary of the
  module's purpose, package layout, and testing route, with three new
  deterministic figures (module theme map, framework data flow, verification
  landscape) and margins tightened 2 cm -> 1.5 cm for the denser layout.
- **Auto-injected manuscript tokens**: `GEO_MODULE_COUNT`, `GEO_MODULE_TABLE`
  and `GEO_TEST_COUNT` are generated from the live module tree at render time
  (via the template `_render_pdf_override` hook), replacing hand-written
  counts so future module additions cannot drift the manuscript.
- **README/AGENTS inventory regeneration**: the generated README and AGENTS
  inventories were refreshed from the current module tree.
- **Failure surfacing in the TEST harness verdicts**: the coverage-floor
  gate's FAILED-SUITE verdict now names the failing tests recorded in the
  measurement's JUnit report (capped at 20 names with a `... and N more`
  line) instead of hiding the per-test detail behind a one-line summary —
  `measure_module_coverage.py` captures a JUnit report per measurement and
  carries `failing_tests` in its result JSON. The unified test runner gains
  `--show-failures`, which prints each failed suite's failing test names in
  the final verdict (JUnit-backed suites contribute exact testcase names;
  validators and timeouts fall back to a bounded output tail), and
  `summary.json` records per-result `failures` regardless of the flag.
  (`GEO-INFER-TEST/run_unified_tests.py`, `GEO-INFER-TEST/check_coverage_floor.py`,
  `GEO-INFER-TEST/measure_module_coverage.py`.)

### Tests (2026-09-15/17 — pre-release hardening folded into the tag)

- SEC test-hardening series (pre-rewrite history SHAs `fff0fb59`,
  `b73de0a7`, `bdf5fb51`; identifiers predate the 2026-09-07 history
  rewrite and no longer resolve — recorded evidence stands): physical
  security, access control and audit surfaces gained regression coverage
  under the strict marker policy.
- GEO-INFER-TEST import-smoke kill-margin widening (pre-rewrite SHA
  `fc5dd1ac`).

### Changed

- Manuscript figure polish series landed between the [0.2.1] fold and the
  v0.3.0 tag (pre-rewrite history SHAs; see the Tests note above).

## [0.2.1] - 2026-09-15 — fleet-wide error-handling hardening

Patch release over the 18 commits since
[0.2.0](https://github.com/ActiveInferenceInstitute/GEO_INFER/releases/tag/v0.2.0):
the LOG-EXC-01 error-handling pattern (domain `ValueError` → HTTP 400,
unexpected exception → generic non-leaking 500) extended fleet-wide with an
`ErrorHandlerMiddleware` in the DATA, NORMS, GIT and PEP API surfaces, the
matching `starlette` dependency declarations, LOG endpoint contract tests,
two statistical test-flake repairs, and docs/ledger housekeeping (2026-09-15
scope pass, CODE-01 index refresh, GNN pair-pin procedure).

### Fixed

- **LOG-EXC-01** (`0125d397`): LOG API error handling narrowed — the sibling
  routes / supply-chain / delivery routers now distinguish domain
  `ValueError`s (client faults, HTTP 400 with the domain message) from
  unexpected exceptions (server faults, HTTP 500 with a generic non-leaking
  `INTERNAL_ERROR` body) instead of masking every failure as a 400 that
  leaked internal exception text; the delivery coverage endpoint fails
  loudly on malformed service-area geometry instead of fabricating zero
  coverage (GS-223 transport-router fix extended fleet-wide).
  `0e6a47d4` reformatted the LOG-EXC-01 test file that landed unformatted
  (the CI 3.12 format gate caught it).
- **ErrorHandlerMiddleware fleet-wide** (`3f67344b`, `2cbb6782`,
  `aff9776e`): DATA, NORMS, GIT and PEP eliminated detail-leak 500s across
  their API surfaces — blanket `except Exception`→400 handlers narrowed to
  domain-value mapping (NORMS: 59 detail-leak sites with a `ValueError`→400
  domain mapping), and an `ErrorHandlerMiddleware` installed per module on
  the LOG-EXC-01 pattern so unexpected server faults return the generic
  non-leaking body.

### Packaging

- **starlette declared** (`1037bc7b`): the new `ErrorHandlerMiddleware`
  modules import `starlette.middleware.base` (`BaseHTTPMiddleware`), now
  declared in the DATA, GIT, NORMS and PEP pyprojects and
  `requirements.txt`, matching LOG's existing declaration; the generated
  README/AGENTS artifacts were regenerated after the dependency inputs
  changed (`8f4b8d66`).

### Tests

- LOG endpoint contract tests for 14 previously-untested endpoints
  (`ef3db992`).
- Two statistical-flake repairs (`8d3cb5e2`, `f5e5baf1`): the
  observability timer asserts non-negative instead of a positive lower
  bound (sub-ms ops measure 0.0 on coarse clocks), and the MCMC
  metropolis-hastings test pins `np.random.seed(0)` so its 200-sample mean
  tolerance is deterministic.

## [0.2.0] - 2026-09-11 — repo-wide quality campaign (189 items)

Shipped as the SCOPE-2026-09-11 campaign ([spec](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/8836e516bb7f3479cfa7bb4241700989b99de215/SCOPE-2026-09-11.md),
shipped at `f1b5b376`): a 14-lane scoping swarm over all 45 modules produced
189 bounded items (48 Medium / 141 Minor / 0 Major), executed in six
reviewed waves ([PR #28](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/28)
and the wave commits it merges) with per-fix regression tests and CI green
at every wave boundary.

### Fixed

- **Probe-confirmed numeric bugs (wave 1)**: MARINE sea-level projections
  inflated ~45x (datetime year arithmetic); ENERGY demand forecast per-step
  trend applied per year; TRANSPORT reverse edges lacked `travel_time`
  (reverse routing ~free); ECON Okun employment-impact sign inversion;
  METAGOV governance ID collision after delete; AGENT `start_agent`
  fire-and-forget task retention.
- **Silent-fabrication family (wave 2, 82 items)**: fabricated fallbacks,
  sentinel error values, ignored contracts, and silent no-ops replaced with
  correct math or explicit errors across 36 modules (e.g. SPACE Moran's I
  S2 term, DATA DuckDB CRS resolution, DATA retry recursion cap, MATH
  polygon centroid, COMMS websocket wiring, IOT latency instrumentation).
- **Packaging coherence (wave 3, 20 items)**: classifier/license/keyword
  normalization across 42 pyprojects, dependency-floor alignment, 9
  undeclared imports declared, SPACE extras rebuilt, BIO subpackage
  `__init__.py` wheel drop fixed, single integration re-lock.
- **Test gaps (wave 4, 21 items)**: behavior-defining surfaces brought
  under the canonical runner (INSURANCE 131, SEC 72, GIT 79, COMMS 104+
  new tests); cascadia + demo lanes wired into the unified runner; 17
  conftest `sys.path` hacks removed; zero-skip contract enforced.
- **Docs & API honesty (wave 5, 29 items)**: new `validate_doc_imports.py`
  import-truth gate wired into `validate_documentation --strict` (195 pages
  verified, 62 legacy pages bannered); every SKILL.md pytest directive
  redirected to the canonical runner; phantom SPACE API claims replaced
  with real backend methods.
- **CI gates & structure (wave 6, 31 items)**: deduplicated validate job,
  python×category test matrix, release CI-success gate + always-verify tag
  builds, 45-wheel build-smoke, actionlint job, wheel-resource migrations
  (GS-023, 10 modules), manuscript verification timeouts + section-aware
  parsing, ANT patterns package split, TIME cusum O(n), CLIMATE
  Mann-Kendall/Sen vectorization, dead-code deletions.

### Verification

Full-battery CI went green at the release tag; per-push coverage was not
uniform: waves 1-3 green per push, wave 4 red on the source-language-debt
gate (fixed before wave 5), wave 5's per-push run unconfirmed, and wave 6
(PR #28) merged under paths-filtered interchange-only checks — every wave
was subsequently validated by the full 14-job battery at the tag, whose
always-verify wheel gate caught two real cross-platform defects (GIT
identity handling, OPS clean-install import) fixed via PRs #30/#31 before
publication.
Strict gates at tag: `validate_repo_contracts --strict-source-language`
(45 modules, 0 errors), `validate_packaging --strict` (45/0/0 including
the new import-parity and classifier gates), `validate_test_contracts
--strict`, `validate_model_contracts --strict --seed 42`,
`validate_documentation --strict` (76 pages), `validate_skills
--check-xrefs --warnings-fatal` (46/46).

### [0.2.0] detail — deep-horizon log 2026-09-08 → 2026-09-10 (pre-tag work folded under the 2026-09-11 campaign entry)

### Deep horizon 2026-09-08 - Green-Ampt infiltration (WATER-01)

- Implemented physically based Green-Ampt infiltration in
  `HydrologicalModeler.green_ampt_infiltration`: capacity
  `f = Ks*(1 + S/F)` with `S = suction_head * delta_theta`; pre-ponding
  steps absorb all rain; ponded steps advance cumulative infiltration
  with the implicit Green-Ampt relation
  `F' = F + Ks*dt + S*ln((F'+S)/(F+S))` solved by Newton iteration
  (unconditionally stable); the partition is mass-exact
  (`runoff + infiltration == precipitation`).
- Shipped 10 physics tests (`tests/unit/test_green_ampt.py`): S=0
  degenerate capacity, capacity declining toward Ks, implicit-equation
  residual < 1e-8, mass balance exact, wet-vs-dry soil ordering,
  ponding flags, first-contact absorption, runoff feeding
  `water_balance_closure` with zero residual, invalid-parameter
  rejection. Full WATER suite green (94 tests); diff-scoped coverage
  gate: WATER 96.0% vs floor 90%.
- Re-scoped `GEO-INFER-WATER/SKILL.md`: Green-Ampt moved to capabilities
  with a usage snippet; the remaining three surfaces
  (aquifer/well-drawdown, flood-frequency, inundation mapping) stay
  explicitly not-implemented.
- Extended the autoresearch harness
  (`GEO-INFER-TEST/water_surface_metric.py`) with the instrument:
  `water_not_implemented_surfaces` (4 → 3).


### Deep horizon 2026-09-07 - maintenance-script conformance

- Close the HYG-05 drift: canonicalize the 10 non-canonical scripts under
  `GEO-INFER-INTRA/scripts/` with one bounded `ruff format` pass
  (`>=0.15.6,<0.16`), verified semantics-preserving by AST-dump equality on
  all 13 files in the scope.
- Convert the three E722 bare `except:` handlers (`audit_agents_docs.py`,
  `migrate_to_uv.py`) to `except BaseException:` — identical runtime
  semantics to a bare except, so no behavior change.
- Settle DOCS-04: `.aii/config.yaml` `tasks.test.cmd` now runs
  `uv run python GEO-INFER-TEST/run_unified_tests.py --category unit`
  instead of bare `python -m pytest`, matching the AGENTS.md test-command
  surfaces and the CI unit lane.
- Close HYG-06: delete the obsolete generator
  `update_documentation_signposts.py` (uninvoked dynamic orphan — CI runs
  only the canonical `rewrite_readme_agents.py --check`) and regenerate its
  generated README/AGENTS listings; no dangling references remain.

### Deep horizon 2026-09-07 - geo-code01 index refresh

- Refreshed the CODE-01 GitNexus index in the geo-code01 worktree: `gitnexus
  analyze` (GitNexus 1.6.9) indexed the tree at
  `61f697fc84f3070edeab8da80a3db7212bb086fd` (4,162 files, 64,530 nodes,
  90,952 edges, 1,623 clusters, 300 flows, no embeddings), wrote the local
  `.gitnexus/` store (now gitignored) and registered the repository in
  `~/.gitnexus/registry.json`. Indexed/current-commit parity and the
  explicit-file Gaussian-contract (`validate_gaussian_artifact`) and
  sparse-transition (`SparseTransitionArtifact`) lookups verified through
  `gitnexus context -r GEO-INFER`. `analyze` rewrites the AGENTS.md/CLAUDE.md
  context sections and creates `.claude/`; both were restored to the canonical
  generator output.
- Added the dated pre-rewrite history note to ISA.md: its recorded SHAs
  (including `fc62502c`, `cee1b5f0…`, `b45f108…` and the GNN-side
  identifiers) are historical after the published-history identity rewrite,
  and TODO.md and CHANGELOG.md already carried the note while ISA.md did not.
  All 12 historical identifiers in ISA.md are now covered by a file-level
  note, consistent with the other two ledger surfaces.
- Extended the dated pre-rewrite history notes to the two GEO-INFER-TEST GNN
  receipt files (`gnn_continuation_2026_09.md`, `gnn_space_time_2026_09.md`;
  22 further historical identifiers now covered), hardened the
  `autoresearch.sh` benchmark (ellipsis-truncated content digests excluded,
  receipt SHA must be a HEAD ancestor, dated-note requirement), and recorded
  the indexed branch name in the CODE-01 receipt.
- CODE-01 acceptance reconciliation: the Gaussian exporter lives in the GNN
  repository (artifacts are exported in a separate GNN environment per the
  continuation receipt), so the GEO-side explicit-file lookup target is the
  Gaussian contract surface (`validate_gaussian_artifact` /
  `GaussianGNNArtifact`), verified through the index receipt.

### Deep horizon 2026-09-07 - geo-render-lane

- Delivered the permanent in-repo CI render lane (ROOT-01): the manuscript
  job renders the manuscript in-runner through the repository's own render
  path (`scripts/render_manuscript_pdf.py`: generator hydration,
  published-section combine with the image-target-scoped figure-prefix
  rewrite, preamble injection, pandoc, XeLaTeX to a clean final pass) and
  then runs the 7 render-dependent root tests the main job excludes
  (6 × `test_manuscript_pdf_layout.py` plus the deselected paths test);
  receipts (PDF, combined document, LaTeX source, final log) upload as
  artifacts. The union of the tracked CI selections covers all 109 root
  tests per PR.
- The render pins the template text block to the measured geometry
  (430.00462 × 556.47656 pt), wraps code-block lines at spaces via fvextra,
  forbids 1-3-line widow/orphan remainders, and raises tolerance with 8em
  emergency stretch for the runner TeX's denser line breaking of
  machine-token paragraphs; LaTeX `!` errors, `Missing character` reports,
  and missing artifacts fail the build. The runner toolchain is a minimal
  fail-closed apt set plus a sha256-pinned pandoc 3.11 / pandoc-crossref
  0.3.25 pair.
- Added the ROOT-01 benchmark harness (`autoresearch.sh` +
  `GEO-INFER-TEST/render_lane_metric.py`): it collects the root battery,
  replays every tracked workflow's pytest selection through real pytest
  collection, and reports the union of collected test ids
  (`ci_root_tests_covered`, 102 → 109) plus local render-path health
  (`render_dependent_tests_local_passing`, 0 → 7).

### Deep horizon 2026-09-08 - tests hygiene (HYG-04)

- Cleared the module test suites' dead-import surface: the 398
  F401/F841/F811 hits (361 F401, 35 F841, 2 F811 across 214 files) in
  `GEO-INFER-*/tests` measured at the 2026-09-07 recount are 0, by the
  HYG-01 per-site method — pure dead imports and pointless assignments
  removed, sanctioned availability probes and deliberate re-exports
  preserved as redundant-alias re-exports (which F401 exempts), F841
  side-effect calls bare-called or underscore-prefixed. No `# noqa`, no
  test semantics changed; every touched file's test subset passes, and
  compileall plus full-suite collection cover the whole tree.
- Added the durable sanctioned-select gate to the ci.yml
  source-runtime-hygiene step: `ruff check GEO-INFER-*/tests --select
  F401,F841,F811` keeps the floor at zero.
- Extended the autoresearch harness (`autoresearch.sh` +
  `GEO-INFER-TEST/tests_lint_metric.py`) with the HYG-04 instrument:
  `tests_lint_hits` plus per-rule and top-file ASI diagnostics.

### Deep horizon 2026-09-08 - secret-scan gate (SEC-02)

- Added the fail-closed secret-scanning gate to ci.yml: gitleaks 8.30.1
  (sha256-pinned release tarball) scans the full git history on every pull
  request and every push to `main`; any non-allowlisted finding fails the
  job.
- Audited the 29 default-rule baseline findings (426 commits) site by
  site — none is a live credential: documented API examples, synthetic
  test-fixture credentials, and one historical untracked egg-info
  artifact. The committed `.gitleaks.toml` allowlists exactly those sites,
  file-path- and rule-scoped, each with a written justification.
- Documented the scan policy and the pre-rewrite-object rule in
  `GEO-INFER-TEST/docs/secret_scan_policy.md` (surfaced pre-rewrite
  objects are treated as historical, revoke-first, and recorded).
- Extended the autoresearch harness
  (`GEO-INFER-TEST/secret_scan_metric.py`) with the instrument:
  `secret_scan_findings` (29 → 0 after policy).

### Deep horizon 2026-09-08 - assessment-artifact banners (DOCS-03)

- Banner-marked all 27 tracked assessment artifacts (INTRA/EXAMPLES
  assessment_results plus the EXAMPLES documentation analysis) with a
  visible dated historical-artifact banner (markdown blockquote; JSON
  `_historical_artifact` key), so stale point-in-time snapshots —
  DEPENDENCY_ANALYSIS.md's wrong dependency counts,
  COMPREHENSIVE_DOCUMENTATION_ANALYSIS.md's contradicted claims — can no
  longer read as live guidance. The generated README/AGENTS pairs inside
  those directories are canonical generator output and are excluded.
- Recorded the recurring drift review: the per-commit
  `rewrite_readme_agents.py --check` in ci.yml is the cadence.
- Extended the autoresearch harness
  (`GEO-INFER-TEST/stale_assessment_metric.py`) with the instrument:
  `stale_assessment_artifacts` (27 → 0).

### Deep horizon 2026-09-08 - coverage floors (TEST-03)

- Measured per-module line coverage across all 45 modules (each module's
  unit and integration suites under pytest-cov, xdist -n 4; performance
  and system suites excluded and noted) and committed the baseline as
  `GEO-INFER-TEST/coverage_baseline.json` with a per-module floor =
  measured rounded down to the nearest 5 percent (rationale: floors catch
  coverage collapses, not refactor churn; sweep range 16.7-98.6).
- Enforcement is diff-scoped: `GEO-INFER-TEST/check_coverage_floor.py`
  re-measures only modules whose src or tests changed in the event and
  fails below the recorded floor; wired into ci.yml after the
  secret-scan step and proven both ways locally (raised floor exits 1,
  real floor exits 0).
- Extended the autoresearch harness
  (`GEO-INFER-TEST/coverage_baseline_metric.py`) with the instrument:
  `modules_missing_coverage_baseline` (45 → 0). The sweep script
  (`measure_module_coverage.py`) uses pytest-cov because plain
  `coverage run` cannot see xdist's execnet workers.

### Deep horizon 2026-09-08 - orchestrator coverage (EXAMPLES-01)

- Added the eight missing thin orchestrators (CLIMATE, EDU, EMERGENCY,
  ENERGY, FOREST, MARINE, TRANSPORT, WATER) on the delivered INSURANCE
  exemplar: `examples/module_orchestrators/<MOD>/scripts/run_orchestrator.py`
  plus `config/orchestrator_config.yaml` on the ACT pattern. Each drives
  one documented end-to-end operation through the module's real public API
  on deterministic synthetic data and was executed twice with exit 0 and
  byte-identical results; FOREST/MARINE real-data upgrades stay gated on
  the acquisition rule.
- Registry entries added to `generate_orchestrators.py`;
  `docs/index.md` gallery table and Examples-by-Module cross-reference
  updated — all 45 modules are now listed.
- Extended the autoresearch harness
  (`GEO-INFER-TEST/orchestrator_coverage_metric.py`) with the instrument:
  `modules_without_orchestrator_example` (8 → 0).

### Deep horizon 2026-09-08 - preview browser verification (DOCS-01)

- Executed the deferred browser verification of the 45 spatial preview
  cards with real Chromium (headless, Puppeteer) against a local server:
  all 45 pages load with Leaflet online, the map rendered, the static SVG
  fallback present, and zero console errors; accessible labels verified on
  every page.
- Cold-cache incognito CDN failure (unpkg.com and openstreetmap.org
  blocked at the CDP Fetch layer) degrades to the always-present
  `details#static-preview` SVG — the map container stays `display:none`
  via the page's own guard, zero page errors — and Enter on the details
  summary toggles the preview online and offline; the 375×667 viewport
  shows no horizontal overflow.
- Asset receipts recomputed from disk against all 45 manifests:
  180/180 artifacts match (sha256+bytes). The committed receipt lives at
  `GEO-INFER-INTRA/docs/modules/previews/verification/` (JSON + markdown +
  six printToPDF page versions; raster captureScreenshot is unavailable in
  the hidden headless browser, documented in the receipt).
- Extended the autoresearch harness
  (`GEO-INFER-TEST/preview_receipt_metric.py`) with the instruments:
  `docs01_verification_checks_open` (9 → 0) and
  `preview_receipt_mismatches`.

### September 7 root health and CI integration

- Run the root manuscript regression suite (102 of 109 tests) in the CI
  manuscript job after artifact verification; the render-dependent files stay
  scoped to the render lane (ROOT-01 in TODO.md). Convert the remaining
  `pytest.skip` calls in the root suites to explicit failures, matching the
  suite's no-skip policy.
- Harden declared dependency floors to post-CVE minima (urllib3>=2.0.6,
  requests>=2.31.0, aiohttp>=3.9.0, jinja2>=3.1.3) without moving the locked
  versions, add `pydocstyle` to the `all` extra, and drop its weaker duplicate
  `pymc>=4.0.0` pin.
- Retain system-test reports in CI and raise the test-job timeout to 60
  minutes; record the recurring CI-01 verification at `24c6741d`.
- Correct the module count (44 -> 45) left in SKILL.md, the INTRA developer
  and integration docs, the maintenance-script taxonomy comment and the `.aii`
  sidecar, and add INSURANCE to the SKILL.md and CLAUDE.md module tables.
- Stop tracking the three committed PLACE runtime region caches (root `cache/`
  and two `GEO-INFER-PLACE/locations/cascadia/**/cache/` copies, same cache
  key, all offline-regenerable); refresh the
  TODO.md ledger (dead ledger link, CODE-01 due note, new CI-02 and ROOT-01
  rows, HYG-03 receipt).
- Re-attribute all hum-side personal commit identities to docxology via a
  published-history rewrite across all branches; commit SHAs cited anywhere in
  the documentation before this date are pre-rewrite historical identifiers.
- Bound the CI ruff gate to `>=0.15.6,<0.16` across the workflow, the package
  extras and every documented command surface, reformat the six drifted
  manuscript suites, and land the safe action majors (setup-python v7.0.0,
  setup-uv v10.0.1, upload-artifact v7.0.1) after release-note review.
- Attribute the root package to docxology in the pyproject metadata.
- Re-render the manuscript via the docxology lane for this checkout (27
  pages, fail-closed green) and record receipts: all 109 root tests pass
  locally, including the 7 render-dependent ones.

### September 5 GNN, space/time and acquisition integration

- Add explicit GNN Gaussian and factored model contracts alongside categorical
  and H3 interchange, with bounded validation, source digests and reproducible
  inference traces. Preserve matrix axes, physical units and declared policies.
- Correct repeated observation conditioning during legacy policy evaluation;
  reject nonfinite policy scores and invalid covariance declarations.
- Add bounded sparse H3 transitions and conservative resolution transfers,
  including pentagons. Irregular temporal observations require explicit
  intervening actions and exact prediction counts.
- Extend source-backed regional display layers and the checksummed lower Smith
  envelope to 59 reaches. Supervise regional HTTP acquisition in an isolated
  process with a parent-enforced deadline and bounded cleanup.
- Pin the merged GNN companion revision. Run paired-contract and Linux/Windows
  import-probe checks on main pushes, and retain test-category artifacts before
  the unified runner cleans its output directory.
- Record verified main integration separately from physical GPU, complete browser,
  licensed-boundary and Windows regional-worker verification in [TODO.md](TODO.md).



### September 5 hardening ledger and compliance annex close-out

The September review ledger (`GEO-INFER-TEST/docs/hardening_2026_09.md`) and the
compliance annex (`GEO-INFER-TEST/docs/compliance_2026_09/`) were removed from the
working tree on 2026-09-05 as transient review artifacts. Their durable evidence is
preserved here and in the TODO.md CONSOL-01/COMPL-01 rows; the tracked ledger
remains restorable from git history. Verified annex shape: 46 audit-finding files
(44 modules plus `_ROOT.md` and `_BACKLOG.md`) and 46 fix-report files (43
per-module reports — MATH is the one audited module without a dedicated report —
plus 3 structural item reports).

**Verification record (from the ledger).** Baseline `fc62502c`: 8,213 pass / 16
failures (DATA wall-clock benchmark under concurrent load, SPACE numeric precision,
PLACE 14 absent-layer cases). Final pre-merge tree: 8,413 pass, zero failures.
Post-merge combined tree: 8,607 pass on Python 3.11.15 and 3.12.11 (44 modules).
Compliance wave on the unified runner: unit 44/44 → 45/45 after INSURANCE,
integration 44/44, performance 4/4, system 1/1, H3 2/2; repo contracts 0 errors /
0 warnings; skills 45/45 → 46/46; generated signposts 1,692 → 1,639 current. Model
reproducibility hash `d195004a4030f4362b0f9402b218a318864766f7f321ef77697a595db18f32dc`
on both interpreters. Post-consolidation wheel receipts supersede the pre-wave ones:
45 wheels, isolated-install import probes pass on 3.11 and 3.12 (macOS and Linux
ARM64 containers). Known limits: contract-validator 30s import probes can time out
for heavy modules (ANT, ART, IOT, MATH, RISK, INSURANCE) under concurrent load
(PERF-01); pre-wave isolated-install receipts described `b45f108`, not the current
tree.

**API migrations.** SPACE lazy device selection, float64 parity and honest
host-only H3 reporting; TIME real WebSocket/Kafka ingestion with replay and
event-time buffers ([migration guide](GEO-INFER-TIME/docs/streaming_migration.md));
PLACE resumable checksummed hydrography with the bundled 34-reach Smith River
excerpt; raster `map_algebra` restricted to an allowlisted AST (4096 chars / 128
nodes); 45 preview bundles with real H3 res-7 geometry; civic-intel core
canonicalized in BAYES; `geospatial_ai` moved to `geo_infer_ai.models.predictive`;
GEO-INFER-INSURANCE split from RISK.

**Compliance-wave per-module fixes.**

| Module | Fix | Evidence |
| --- | --- | --- |
| ACT | Model renamed `ActiveInferenceModel` → `BaseActiveInferenceModel`; runtime/optional deps split | `models/base.py` rename |
| AG | Examples verified; `carbon_rate` initialized; equal-area CRS (EPSG:6933) | `core/sustainability.py`, `core/field_boundary.py` |
| AGENT | SKILL rewritten to real `BaseAgent`/BDI/Telemetry; phantom `GeoAgent` removed | fixwave#3: snippets executed |
| AI | SKILL rewritten to real 10-class ML API; fake `SpatialPipeline` deleted | fixwave#4: import probes |
| ANT | Hard cross-module imports → guarded try/except; prerequisites downgraded | `core/agent_base.py` pattern |
| API | SKILL rewritten to real `create_app`; fake APIs removed | fixwave#6: import probes |
| APP | SKILL + guide to real AgentManager/BDI; phantom dashboard moved to Roadmap | fixwave#7 |
| ART | SKILL/api-spec to real 10-class API; fictional classes removed | fixwave#8: imports executed |
| BAYES | Unimplemented prior/hierarchical claims removed; guarded PyMC import | fixwave#9: import probes |
| BIO | SKILL/docs to real sequence/climate/soil API; 958-line phantom schema addressed | fixwave#10: smoke calls |
| CIV | SKILL to real attendance/participation API; fake integrations removed | fixwave#11: smoke calls |
| CLIMATE | SPI gamma fix; real Thornthwaite PET; examples rewritten | fixwave#12: 110 passed |
| COG | `analyze_decision` return blocker fixed; same-package fallbacks removed | `decision/support.py` |
| COMMS | SKILL to real broker/router API; JWT policy documented honestly | fixwave#14: HS256, invalid → 401 |
| DATA | SKILL to real ingestion/ETL/storage API; all 20 findings addressed | fixwave#15: 357 passed |
| ECON | SKILL/examples to real market-design + spatial-econometrics API | fixwave#16: examples verified |
| EDU | Competency ordinal-compare fix; real GIS&T BoK standards | `core/progress.py` |
| EMERGENCY | SKILL to real 5-class API; phantom SAR APIs deleted | fixwave#18: examples run |
| ENERGY | SKILL to real 8-class renewable API; phantom LCOE/site-selector modules deleted | fixwave#19 |
| EXAMPLES | Fake snippets → real APIs; orchestrator fixed; tests added | fixwave#20: 78 passed, demos exit 0 |
| FOREST | SKILL/docs to real API; vectorized fragmentation; packaging trimmed | fixwave#21: 95 passed |
| GIT | `CloneConfig` subscript fix; `api/__init__` restored; schema rewrite | fixwave#22: 131 passed |
| HEALTH | SKILL to real symbols; CLI/env-analysis implemented | fixwave#23: 218 passed |
| INTRA | Phantom module references removed; schema via `importlib.resources` | fixwave#24: 51 passed |
| IOT | `BayesianSpatialInference` → `core.inference`; circular imports fixed | fixwave#25: 114 passed |
| LOG | `get_all_metrics` deadlock fixed; duplicates removed; CBC on arm64 | fixwave#26: 79 passed |
| MARINE | Coriolis guard consolidated; NaN priority guard; empty `api/` deleted | fixwave#27: 94 passed |
| METAGOV | Dead `models/` deleted; entity support fixed; `bounds_to_polygon` implemented | fixwave#29: 150 passed |
| NORMS | Missing deps declared with upper bounds; `setup.py` → shim | fixwave#30 |
| OPS | SKILL to real API; phantom `/backup` endpoints removed; `CacheConfig` added | fixwave#31: 161 passed |
| ORG | Phantom OpenAPI spec → design note; IRV tabulation; capacity weighting | fixwave#32: 97 passed |
| PEP | Fictional CRM → real 18-name API; shared `data_store` | fixwave#33: 84 passed |
| PLACE | Fictional backends removed; lazy `LOCATION_PRESETS`; outputs out of source tree | fixwave#34: 182 passed |
| REQ | P3IF fiction removed; 21-export `__all__`; canonical cycle detector | fixwave#35: 76 passed |
| RISK | geopandas/shapely declared; missing `__init__.py` packages created (wheel safety) | fixwave#36: 263 passed |
| SEC | RFC 6238 TOTP MFA (bypass closed); `password_salt` field fix | fixwave#37: 288 passed |
| SIM | SKILL to real surface; checkpoint RNG reproducibility | fixwave#38: 67 passed |
| SPACE | Synthetic-demo labeling; dead fallback flags removed; haversine dedup | fixwave#39: 152 passed |
| SPM | Broken `utils.visualization` import fixed; pymc3 → pymc | fixwave#40: 120 passed |
| TEST | Phantom `[project.scripts]` removed; 10 unused deps → extras | fixwave#41 |
| TIME | statsmodels hard dep; forecast dedupe; `decompose` raises; `inference_schedule.py` added | 497 passed |
| TRANSPORT | SKILL to real class-method API; dead `EmissionsCalculator` removed | fixwave#43: 103 passed |
| WATER | Mass-conserving `rainfall_runoff`; canonical `water_balance_closure` | fixwave#44: 84 passed |

**Structural item reports.** `item1.md`: underwriting split RISK → INSURANCE (RISK
251 + INSURANCE 22 pass); `item-1.md`: `geospatial_ai` extraction ACT → AI (AI 114 +
ACT consumers 12 pass); `item1-civic-intel-consolidation.md`: civic-intel
canonicalization (BAYES 317 + 7 cross-module tests pass). The three similarly-named
files are distinct fixes, not duplicates.

**Audit shape.** ~53 blocker findings across 31 module files; dominant categories:
fictional/planned-API advertising in SKILL.md and docs (~25 modules),
dependency-ledger errors in both directions, wheel-exclusion packaging defects
(missing `__init__.py`, broken entry points, version drift), fake connectors and
fallbacks, and committed build artifacts. Finding files carried no per-finding
status markers; the fix table above is the resolution evidence. `_BACKLOG`'s open
rows (SPACE-01 hardware, DOCS-01 browser, TEST-02 Windows, CI-01 hosted CI,
PLACE-02/-V14 acquisitions) remain tracked in TODO.md.

**Hosted verification (CI-01) executed at `e87c7703`.** The GNN interchange
merge initially broke all three hosted workflows; each attributable failure was
diagnosed and fixed in-flight: `uv.lock` resolved against the consolidated
dependencies (`c4586205`), companion docs regenerated post-merge (`1655b7b1`),
the post-reorg INSURANCE governance pin committed into the generator
(`24c4bf81`), the generator canonicalized under ruff format (`da9c9453`), and
INTRA package-data aligned with the repo-wide resource-glob convention
(`e87c7703`). GEO-INFER CI (quality gate, repository contracts including
packaging, full per-module pytest battery on Python 3.11/3.12 Linux x86),
import-probe portability, paired GNN interchange and dependency-graph jobs all
pass at that SHA.

### September 5 hygiene, completion and report-cleanup wave

- HYG-01 executed as a cleanup wave: repo-wide F401/F841/F811 hygiene sweep,
  1,030 measured hits → 0 across 44 packages, with a per-site audit before
  every deletion (side-effect imports, try/except availability probes and
  externally-imported names preserved as redundant-alias re-exports; unused
  locals removed only where the RHS was pure, side-effect calls kept as bare
  calls; shadowed redefinitions removed). The sanctioned F821/F823/E721/E722
  gate and `compileall` are clean post-wave. Two real defects surfaced and
  were fixed en route: COMMS `rest_api.py` broadcast_message kept its live
  `user_id` assignment (a bare-call conversion had broken authenticated
  sender attribution; restored verbatim — the sanctioned gate caught the F821),
  and MATH `utils/parallel.py` restored a broken f-string progress log line.
- DOCS-02 completed: `geo-infer-insurance.md` conceptual page
  (template-consistent, real API only), INSURANCE row in the INTRA
  modules/index.md catalog, 45th deterministic preview bundle generated via
  the sanctioned builder (the 44 pre-existing bundles verified
  sha256-identical), EXAMPLES gallery + orchestrator-registry entries, and a
  thin INSURANCE orchestrator running the real assess → underwrite → premium
  → claim flow end-to-end.
- Tests: INSURANCE gains its first integration suite (deterministic
  underwrite → policy → claim end-to-end over the public API); TEST gains a
  bundled-seed uniqueness test pinning the true invariant — all bundled
  Crescent City seed copies are byte-identical, so first-match resolution is
  deterministic, and the BAYES packaged loader yields the same schema-v1
  contract.
- IOT: the 1,365-line monolithic `geo_infer_iot/__init__.py` extracted to
  `core/systems.py` (84-line `__init__` re-exporting the identical 38-name
  public surface, verified set-equal before/after); 107 IOT unit tests pass.
- HYG-02 executed: untracked runtime artifacts removed (GEO-INFER-RISK
  `outputs/`, GEO-INFER-NORMS `examples/output/`, and 18 stale `__pycache__`
  files for moved or deleted sources); zero tracked-file changes.
- Transient agent-cycle reports deleted (deep_review_2026_09_05.md plus three
  stale tracked assessment/execution reports) with references cleaned; the
  September review ledger and its compliance annex remain the durable
  evidence record. `docs/manuscript/README.md` was resynced by the sanctioned
  writer (+1 line: the final generator inventory lists
  `refresh_config_metadata`); generated signposts 1639/1639 current.

### September 5 structural consolidation and wheel-receipt wave

- Executed the three recorded consolidation candidates. Civic-intel: the shared
  Crescent City ingestion core (schema constant + contract resolver + the single
  bundled `crescent-city-geo-intel.json`) is canonical in GEO-INFER-BAYES; ACT
  and RISK resolve the same objects via guarded delegation (identity pinned by
  cross-module tests) and keep their module-specific surfaces, so each
  consumer still computes when a sibling is absent (PLACE degradation test
  passes unchanged). `geospatial_ai`: the 1626-line spatial-ML toolkit moved
  verbatim from GEO-INFER-ACT/utils to
  `geo_infer_ai.models.predictive.geospatial_ai` with its 22-test suite; ACT
  dropped scikit-learn and gained a workspace dep on geo-infer-ai. Underwriting:
  split out of GEO-INFER-RISK into the new 45th module GEO-INFER-INSURANCE
  (underwriting engine, decisions, rules, pricing, policy, claims, portfolio,
  compliance), with all module-count pins updated (validators, INTRA
  MODULE_PROFILES and index, TEST ecosystem test, CLAUDE.md, ISA.md).
- Rebuilt wheel receipts on the final tree: 45 source-matching wheels with
  isolated-install import probes on Python 3.11 and 3.12
  (`build_package_wheels.py --verify`), both exit 0.
- Cleaned the remaining 12 source-language debt hits to zero warnings by
  rewording honest prose (cloud/stream connectors, SIM toy models, SPACE
  synthetic labeling, TRANSPORT bbox docs, AGENT $CONFIG docs); no behavior
  changed.
- Full gate suite on the final tree: unified unit 45/45, integration 44 (no
  failures; INSURANCE ships unit tests only), performance 4/4, system 1/1,
  H3 2/2; repo contracts 0 errors 0 warnings (on an idle host; import-probe
  30s timeouts for heavy modules appear only under concurrent load and remain
  PERF-01); skills 46/46; ACT contract, model contracts (seed 42), model
  audit, ruff F821/F823/E721/E722 all clean; generated signposts 1639/1639
  current.
- INSURANCE starts at 0.1.0 while the other modules remain 0.2.0; version
  alignment is a release decision (CI-01), not assumed here.

### September 5 repository-wide compliance and coherence wave

- Ran a 47-report per-module audit (44 modules + import-graph, backlog, and root
  surfaces) against runtime, packaging, documentation, and test contracts; fixed
  all blocker and major findings per module with behavior-pinning regression
  tests. Every module suite passes locally (details in the review ledger).
- Rewrote 30+ SKILL.md files and ~20 broken example scripts against the real
  public APIs; removed all advertised-but-nonexistent APIs (planned capabilities
  now carry explicit "Roadmap (not implemented)" notes with no code snippets).
- Fixed real code defects, including: an OPS CacheManager/Config schema mismatch,
  a LOG metrics deadlock, COMMS JWT-fallback auth bypass, SEC MFA bypass (now
  RFC 6238 TOTP), BAYES Poisson-likelihood factorial error, COG analyze_decision
  returning None, GIT CloneConfig subscript crash, RISK wheel-excluded
  subpackages (missing __init__.py), EDU progress-export/level-comparison bugs,
  IOT permanently-disabled Bayesian inference API, and CLIMATE broken drought
  run detection and quantile mapping.
- Normalized packaging: every setup.py reduced to a thin shim delegating to
  pyproject (canonical surface); removed all phantom console entry points
  (AGENT, SEC now have real scripts); undeclared runtime dependencies added and
  unused heavy dependencies pruned or moved to documented optional extras
  (torch/tensorflow in AI, pytest-in-runtime in API, 10 unused test tools in
  TEST, etc.); requirements.txt files synced to pyproject.
- Declared previously undeclared cross-module dependencies (ACT->space/time,
  IOT->bayes/space, RISK->bayes/data/math/space/time, and 8 more) via
  [project.dependencies] + [tool.uv.sources] workspace pins or documented
  integrations extras; removed BIO's phantom declarations.
- Replaced fabricated data with real behavior: SPACE place_analyzer now labels
  synthetic analysis explicitly, TRANSPORT equity coverage computes from zone
  demographics, COMMS spatial routing no longer fabricates recipients, IOT
  adaptive sampling derives candidates from coverage gaps, SEC threat
  indicators load from configurable YAML.
- Deleted dead/stub surfaces: WATER WatershedAnalyzer (real D8 owner is
  WatershedDelineator), OPS core/backup duplicate package, ANT empty api/models
  subpackages, REQ/MARINE/ORG/EDU empty shell subpackages, AG's fake-fallback
  mock blocks, placeholder `assert True` tests in COMMS/LOG/SIM/TRANSPORT.
- Replaced fabricated geodesy with correct projections: AG field areas in
  EPSG:6933 equal-area, metric-CRS buffering/distances, RISK spatial-correlation
  cos(lat) scaling, IOT interpolation unit fix.
- Updated AG/edu-style phrasing in root docs where commands or counts changed;
  CI now runs the `system` test category alongside unit/integration/performance.
- Deleted empty stray root directories (`repos/`, `del_norte_dashboard/`) and
  fixed the PLACE cwd-relative dashboard default that created them.


- Deliver real WebSocket/Kafka ingestion with explicit replay and acknowledgements
  after processing; preserve upstream adapter injection and broker timestamps.
- Add lazy GPU capability checks, bounded float64 spatial kernels and explicit
  host-only H3 topology diagnostics. Physical GPU validation remains deferred.
- Package resumable, checksummed USGS hydrography acquisition and a 34-reach lower
  Smith River pilot; retain explicit missing-data, offline and projection controls.
- Regenerate all 44 H3 preview bundles with deterministic geometry/assets,
  illustrative-data labels, provenance and an offline fallback.
- Replace unrestricted raster expression execution with a bounded allowlisted AST;
  reject filesystem access, output mutation and incompatible raster alignment.
- Verify fresh wheel metadata, code and resources; require complete isolated-import
  receipts and terminate timed-out process groups. Keep dependency parity and
  passive-logging gates from the upstream integration.
- Align runtime versions with distribution metadata, fix CI formatting and merge
  the upstream fix wave without rewriting published history.
- Document API migrations and separate deferred verification from regional data
  acquisition in [TODO.md](TODO.md). Pre-merge and combined-tree evidence and
  platform limits are preserved in the September 5 hardening close-out section
  below.

### Added

- A dated validation receipt for the 2026-08-13 performance and isolated
  module-coverage campaign, including failed-attempt evidence, optional-backend
  availability, artifact digests, and the all-extras CuPy build boundary.
- Typed, redacted email-provider delivery failures and regression tests for
  SMTP, SendGrid, and AWS SES integrations.
- A deterministic Cascadia validation profile shared by the focused and
  comprehensive compatibility entry points.
- Documentation hub refresh covering installation, first spatial inference,
  architecture, module selection, H3 v4 usage, developer workflow, testing,
  and contribution guidance.
- Root documentation map linking conceptual INTRA guides to source-backed
  module README/SKILL files and executable GEO-INFER-TEST gates.

### September 2 module wave

- Unified test runner `GEO-INFER-TEST/run_unified_tests.py` with `--module`, `--category`, and `--h3-migration` flags
- Cross-module integration tests covering SPACE↔TIME, AGENT↔ACT, and DATA↔API interactions
- `WATER` module WQI calculation and 2D Gaussian pollution plume modeling
- `MARINE` module ocean monitoring, Blue Carbon estimation, and Marine Protected Area analysis
- `FOREST` module NDVI health monitoring, wildfire risk index (FWI), and carbon sequestration
- `ENERGY` module renewable site suitability mapping and LCOE benchmarking
- `CLIMATE` module climate change adaptation modeling with Bayesian uncertainty quantification

### Changed and Fixed - 2026-09-02 fix wave

- Merged `codex/act-categorical-runtime` hardening into `main`; the
  2026-09-02 fix wave then applied real-implementation, contract, and
  hygiene corrections across all modules, with the repository validators
  (`validate_test_contracts.py --strict`, `validate_model_contracts.py
  --strict --seed 42`, `run_model_audit.py --seed 42 --reproducible`,
  `validate_active_inference_contract.py`) re-run against the result.
- **MATH**: replaced simplified numerics with real implementations for
  kriging, CP and Tucker tensor decompositions, BA estimation, and theorem
  verification; added a unified Moran variance implementation used across
  the spatial-statistics paths.
- **DATA**: added SQL/GraphQL identifier validation on query surfaces and
  restricted decompression to envelope payloads only.
- **API**: required `SECRET_KEY` for signed operations and hardened CORS
  configuration.
- **TIME**: replaced mock stream transports with real WebSocket and Kafka
  adapters behind the optional `streaming` extra (`websockets`, `aiokafka`).
- **EMERGENCY**: replaced simplified evacuation routing with a real
  `networkx`-based routing implementation.
- **SIM**: fixed the pause/resume state machine so transitions respect the
  declared run states.
- **LOG**: restored compatibility with `networkx` 3.x APIs.
- **RISK**: implemented the previously missing-but-advertised `api`
  (`RiskAPI`, `ModelRegistry`, `ResultsFormatter`) and peril-model export
  surfaces against the existing engine, with export-contract tests.
- **ECON**: removed duplicate shadowing class definitions and the undefined
  `ConsumerTheoryModels` export so every `__all__` name resolves.
- **COG**/**AI**: threaded deterministic seeded `np.random.Generator`
  instances through stochastic code paths.
- **OPS**: reduced module-level logging to a single `getLogger(__name__)`
  entry point.
- **HEALTH**/**CLIMATE**/**MARINE**/**TRANSPORT**/**FOREST**/**EDU**/**WATER**:
  module-specific real-implementation, contract, and hygiene fixes from the
  same fix wave.
- **EXAMPLES**: replaced placeholder orchestration scripts with real
  end-to-end module orchestrators.

### Changed

- The unified coverage runner now executes each module in an isolated pytest
  subprocess, rejects skips/xfails from JUnit evidence, emits aggregate
  coverage JSON, and removes stale per-module receipts before a run.
- GEO-INFER-AI spatial feature transforms reuse the training centroid and
  clear it on a coordinate-free refit; RISK cross-validation now evaluates a
  fitted mean-loss baseline per fold and validates finite samples.
- Cascadia configuration and validation no longer depend on the caller's
  working directory; the ownership data source resolves its tracked URL
  configuration from the framework root.
- **PEP 8 package naming normalization completed** — all 44 modules now use lowercase `geo_infer_<module>` package directories (`geo_infer_forest`, `geo_infer_marine`, `geo_infer_energy`, `geo_infer_water` included). Stale docs referencing mixed-case paths corrected.
- **TIME module**: `sklearn` now guarded with a `HAS_SKLEARN` flag and `LinearRegression` raises an actionable `RuntimeError` when unavailable; `requirements.txt` lists `scikit-learn>=1.6.1` to match `pyproject.toml`.
- **BAYES module**: Full-rank variational inference now uses a scalar Cholesky covariance approximation; vector-valued full-rank parameters raise a clear `ValueError`, while mean-field inference remains available for vector parameters.
- **COMMS module**: REST models now use the repository's Pydantic v2/FastAPI contract, preserve intentional HTTP errors, and isolate per-instance CORS configuration.
- **Repository toolchain**: Module-level mypy configurations now target the supported Python 3.11 baseline consistently.

### Fixed

- Removed stale COMMS integration exports for modules that do not exist and
  corrected MIME imports used by real email attachments.
- Replaced vacuous/skipped Cascadia validation scripts with strict real
  backend, H3, configuration, and module-initialization checks.
- Corrected the INTRA system-test workspace root, removed a wall-clock HEALTH
  assertion, and made root matplotlib cleanup explicit and test-covered.
- Strict repository terminology no longer mistakes completed SIM acceptance
  evidence for module-local planned work.
- Documentation drift: README, CLAUDE.md, AGENTS.md and module-level docs updated to reflect completed lowercase normalization.
- Replaced stale INTRA navigation and examples that referenced nonexistent
  API, deployment, workflow, and package paths with current repository links.
- WATER pollution plume dispersion now derives its grid extent from
  `grid_resolution`, computes `plume_area_km2` from the actual grid cell size
  instead of the nominal resolution, and guards zero diffusion/time so
  concentration fields stay finite and the reported area is no longer
  underestimated.

---

### February 2026 groundwork

### Added

- PAI Algorithm integration (`PAI.md`): 7-phase OBSERVE→LEARN methodology for GEO-INFER development
- `GEO-INFER-SPM`: Statistical Parametric Mapping module (spatial GLM, random field theory)
- `GEO-INFER-EXAMPLES`: Cross-module integration demonstrations and entry-point tutorials
- Root-level `.agents/` directory with framework-wide development rules and standards
- Backend-agnostic spatial dispatch pattern (`SpatialIndexingInterface`) in SPACE module

### Changed

- **SPACE module**: Fully migrated to H3 v4 API (`latlng_to_cell`, `cell_to_latlng`, `geo_to_cells`)
- **PLACE module**: Fully migrated to H3 v4 API (FULLY MIGRATED status)
- **Environmental modules**: Groundwork for lowercase package dir normalization landed (completed in this release).
- **Zero-Mock Policy**: Enforced across all 45 modules — every function has real algorithmic logic
- **BAYES module**: GaussianProcess upgraded to real Cholesky decomposition; model comparison uses LOO/WAIC/DIC/BIC/AIC
- **ACT module**: Free energy calculation hardened with proper NumPy array handling
- License standardized to CC BY-NC-SA 4.0 across all 45 modules
- All 45 modules now maintain minimum 4 test files (unit, integration, performance, system)

### Fixed

- Interpolation bug in `GEO-INFER-TIME` temporal analysis
- F-string formatting issues in `GEO-INFER-AI` and `GEO-INFER-COG`
- Import compatibility issues in `GEO-INFER-AGENT` and `GEO-INFER-ANT`
- 13 source bugs across applied domain modules (HEALTH, ECON, RISK, AG, BIO)
- 7 source bugs across governance modules (NORMS, METAGOV, SEC, COMMS)
- Zero illegitimate `pass` stubs (remaining `pass` only in abstract methods, exception handlers, import guards)

---

## [0.1.0] - 2026-01-26

### Added

- Initial release of GEO-INFER framework
- **Core Modules**:
  - GEO-INFER-ACT: Active Inference implementation
  - GEO-INFER-BAYES: Bayesian inference and probabilistic modeling
  - GEO-INFER-SPACE: Spatial operations and H3 indexing
  - GEO-INFER-TIME: Temporal analysis and forecasting
  - GEO-INFER-DATA: Data management and ETL
  - GEO-INFER-MATH: Mathematical foundations
  - GEO-INFER-AI: Machine learning and deep learning

- **Agent Framework**:
  - GEO-INFER-AGENT: Agent orchestration
  - GEO-INFER-ANT: Swarm intelligence
  - GEO-INFER-NORMS: Normative reasoning
  - GEO-INFER-METAGOV: Meta-governance

- **Domain Applications**:
  - GEO-INFER-AG: Precision agriculture
  - GEO-INFER-BIO: Biodiversity and ecology
  - GEO-INFER-CLIMATE: Climate analysis
  - GEO-INFER-ECON: Spatial economics
  - GEO-INFER-EDU: Educational technology
  - GEO-INFER-EMERGENCY: Emergency management
  - GEO-INFER-ENERGY: Energy systems
  - GEO-INFER-FOREST: Forest monitoring
  - GEO-INFER-HEALTH: Public health
  - GEO-INFER-LOG: Logistics and supply chain
  - GEO-INFER-MARINE: Marine analysis
  - GEO-INFER-RISK: Risk assessment
  - GEO-INFER-TRANSPORT: Transportation
  - GEO-INFER-WATER: Water resources

- **Infrastructure**:
  - GEO-INFER-API: API infrastructure
  - GEO-INFER-APP: Application development
  - GEO-INFER-COMMS: Communications
  - GEO-INFER-IOT: IoT integration
  - GEO-INFER-OPS: DevOps and operations
  - GEO-INFER-SEC: Security
  - GEO-INFER-TEST: Testing framework

- **Visualization & UX**:
  - GEO-INFER-ART: Cartographic design
  - GEO-INFER-COG: Cognitive spatial reasoning
  - GEO-INFER-CIV: Civic engagement
  - GEO-INFER-PLACE: Place-based analysis

- **Analysis**:
  - GEO-INFER-SIM: Simulation framework
  - GEO-INFER-SPM: Statistical parametric mapping

---

## Version History

| Version | Date | Description |
|---------|------|-------------|
| 0.5.1 (pending) | 2026-12-01 | NumPy 2 support: BAYES drops `numpy<2`, caps `arviz<1` |
| 0.5.0 | 2026-11-30 | AGPL-3.0-only relicensing |
| 0.4.0 | 2026-10-25 | Versioned GNN/FEP integration and qualified fleet release |
| 0.3.0 | 2026-09-17 | Per-module manuscript catalog wave |
| 0.2.1 | 2026-09-15 | Fleet-wide error-handling hardening |
| 0.2.0 | 2026-09-11 | Repo-wide quality campaign (189 items) |
| 0.1.0 | 2026-01-26 | Initial release |

---

[0.2.0]: https://github.com/ActiveInferenceInstitute/GEO_INFER/compare/v0.1.0...v0.2.0
[0.2.1]: https://github.com/ActiveInferenceInstitute/GEO_INFER/compare/v0.2.0...v0.2.1
[Unreleased]: https://github.com/ActiveInferenceInstitute/GEO_INFER/compare/v0.5.1...main
[0.5.1]: https://github.com/ActiveInferenceInstitute/GEO_INFER/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/ActiveInferenceInstitute/GEO_INFER/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/ActiveInferenceInstitute/GEO_INFER/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/ActiveInferenceInstitute/GEO_INFER/compare/v0.2.1...v0.3.0
[0.1.0]: https://github.com/ActiveInferenceInstitute/GEO_INFER/releases/tag/v0.1.0
