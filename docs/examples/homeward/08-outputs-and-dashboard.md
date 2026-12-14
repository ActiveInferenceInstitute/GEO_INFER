# Output files and the results dashboard

A Homeward run writes a small set of JSON files, six figures, a GIF and an optional MP4, and a manifest of SHA-256 digests. The results dashboard turns those files into one offline HTML page that shows the run, recomputes what the files allow, and lists what passed. This page describes each output file and its fields, how to read the dashboard section by section, what its checks mean, and the rules that keep the page deterministic and offline.

Everything on the dashboard describes one simulated fish under declared assumptions. Nothing on it is tracked fish data.

## Where this lives

- [`GEO-INFER-ACT/examples/cascadia/cascadia_homing.py`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_homing.py): `run` writes the run directory; `analyze` builds the summary.
- [`GEO-INFER-ACT/examples/cascadia/local_check.py`](../../../GEO-INFER-ACT/examples/cascadia/local_check.py): the seven-stage wrapper that runs the example, extracts the retained study and builds the dashboard.
- [`GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py`](../../../GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py) and [`GEO-INFER-ACT/examples/cascadia/homeward_dashboard.html`](../../../GEO-INFER-ACT/examples/cascadia/homeward_dashboard.html): the projection code and the page template.
- [`GEO-INFER-ACT/src/geo_infer_act/core/efe_decomposition.py`](../../../GEO-INFER-ACT/src/geo_infer_act/core/efe_decomposition.py): `trace_diagnostics`, which produces the diagnostics file.
- Tests: [`GEO-INFER-ACT/tests/integration/test_cascadia_dashboard.py`](../../../GEO-INFER-ACT/tests/integration/test_cascadia_dashboard.py) and [`GEO-INFER-ACT/tests/integration/test_cascadia_local_check.py`](../../../GEO-INFER-ACT/tests/integration/test_cascadia_local_check.py).
- Reference: [`GEO-INFER-ACT/docs/cascadia_dashboard.md`](../../../GEO-INFER-ACT/docs/cascadia_dashboard.md), [`GEO-INFER-ACT/docs/cascadia_diagnostics.md`](../../../GEO-INFER-ACT/docs/cascadia_diagnostics.md) and [`GEO-INFER-ACT/docs/cascadia_workflow.md`](../../../GEO-INFER-ACT/docs/cascadia_workflow.md).

## What a run writes

`local_check.py --output OUTPUT` produces this layout. Running `cascadia_homing.py` directly writes only the contents of `homing/`, by default into `GEO-INFER-ACT/examples/outputs/cascadia_homing`.

```text
OUTPUT/
  homing/                        the run directory (the dashboard's input)
    closed_loop.json             the full trace
    diagnostics.json             per-step expected free energy terms
    summary.json                 headline events and checks
    domain.json                  the typed network and exact model tables
    run_manifest.json            versions, digests and a listing of files
    smith_river_homing.gnn.md    the GNN source the run used
    figures/                     six PNG figures, belief_animation.gif, belief_animation.mp4
  retained/                      the retained 2026-10-12 seed-study archive, extracted
  dashboard.html                 the results page
  local_check.json               stage results of local_check.py
  server.pid                     only when the page is served
```

In the reference run on this repository's checkout the sizes were: `closed_loop.json` 147,340 bytes, `diagnostics.json` 82,646, `domain.json` 55,056, `summary.json` 971, the GNN source 23,374, the animated GIF about 2.1 MB and the MP4 about 124 KB. The MP4 is optional and needs `ffmpeg`; the six PNGs and the GIF are required by `local_check.py`.

## The files, field by field

### `closed_loop.json`

The trace of the run. Top-level keys: `agent_seed`, `process_seed`, `true_states`, `observations` and `trace`. `true_states` and `observations` have one entry per step; the true state is an index into the state order.

`trace` holds `artifact_sha256`, `random_seed`, `schema_version` (`gnn-geo-infer/1`), `state_ids` and `steps`. Each element of `steps` has:

| field | meaning |
| --- | --- |
| `timestamp`, `observation` | the clock value and the observed symbol (`3*habitat + odor`) |
| `prior`, `posterior` | the 26-cell belief before and after the update |
| `free_energy` | `-ln(evidence)`, float64 |
| `policy_posterior` | the four action probabilities, order hold, downstream, upstream, turn |
| `action` | the chosen action index |
| `next_prior` | `B[:,:,action] @ posterior`, the next step's prior |
| `backend` | what pymdp reported: `pymdp_version`, `policy_len`, `inference_mode`, `negative_expected_free_energy`, `free_energy` (its float32 value), `selected_action_index`, `action_posterior`, `policy_beliefs` and bookkeeping fields |

### `diagnostics.json`

A list with one record per step, from `trace_diagnostics`. Each record has `step`, `timestamp`, `observation`, `true_state`, `map_state`, `action`, `free_energy`, `log_partition`, `prior_entropy`, `posterior_entropy`, `posterior_true_state`, `policy_posterior`, `pymdp_neg_efe`, `pymdp_identity_gap` and `policies`. Each entry of `policies` has `action`, `risk`, `ambiguity`, `expected_free_energy`, `pragmatic_cost`, `epistemic_value` and `pymdp_neg_efe`. The top-level `pymdp_neg_efe` is what pymdp reported; the one inside `policies` is the float64 recomputation. The terms are defined in [How active inference is used](06-active-inference-in-homeward.md), and the longer reference is [`cascadia_diagnostics.md`](../../../GEO-INFER-ACT/docs/cascadia_diagnostics.md).

### `summary.json`

The headline numbers, built by `analyze`. In the reference run:

| key | value and meaning |
| --- | --- |
| `entered_river_step` | 1, first step whose true cell is not the sea |
| `entered_natal_step` | 23, first step in a natal cell |
| `reached_home_step` | 26, first step at the home cell |
| `home_lower_bound_steps` | 13, the earliest step at which home is reachable from the prior support along the network |
| `action_counts` | hold 0, downstream 0, upstream 45, turn 3 |
| `min_decision_margin` | 0.0322, the smallest gap between the top two policy probabilities |
| `max_pymdp_identity_gap` | 5.599e-7, the largest difference between pymdp's `neg_efe` and the float64 recomputation |
| `mean_free_energy` | 1.1323 |
| `final_posterior_home`, `final_posterior_natal`, `final_map_cell`, `final_map_role` | the final belief; the natal mass is 1.0 and the most probable cell is the natal cell |
| `prior_light_cone_violations`, `posterior_support_violations` | step lists, empty when the checks pass |
| `home_prior_mass_before_bound` | 0, the largest prior mass on home at any step before the bound |
| `exact_first_update`, `first_posterior_float` | the first posterior as exact fractions (18/19 and 1/19) and as floats |
| `true_start`, `step_hours`, `steps`, `tributary_steps`, `slough_steps`, `overshoot_steps`, `confluence_steps` | where the fish started, the clock step, and counts of true steps by kind of cell |

### `domain.json`

The typed network and the model tables as fractions. Keys: `network` (the cells and resolution, each cell with its role, side, successor and upstream links), `h3_adjacency`, `hop_distance`, `landmarks`, `habitat`, `odor`, `observation_labels`, `action_labels`, `C`, `exact` and `denominators`, `step_seconds`, `network_sha256`, `network_selection`, `flowlines` (source and bounding box of the flow-line excerpt), `gnn_source_sha256` and `schema_version`.

### `run_manifest.json`

Identity of the run: `schema_version` (`geo-infer-act/cascadia-homing-run/1`), `config` and `config_sha256`, `network_sha256`, `gnn_source_sha256`, `artifact_canonical_sha256`, `flowlines`, `gnn_export`, `gnn_pin`, `fixtures_fresh`, `versions` (Python, pymdp, jax, jaxlib, h3, numpy), `summary` and `files`. `files` maps each output file to its SHA-256 and does not list the manifest itself. The digests and the pin are explained in [GNN specification, export and provenance](07-gnn-and-provenance.md). The versions matter because pymdp scores policies in JAX float32, so the JAX build is part of a run's identity.

The `reproduction` object captures source, configuration, clock, software and
platform information. A local change to the working tree can matter even
when the Git revision matches. Preserve that candidate with the receipt.

### Figures and animations

| file | shows |
| --- | --- |
| `cascadia_context.png` | the study window within the Cascadia watersheds |
| `smith_river_network.png` | the typed H3 network with its habitat and odor fields |
| `belief_snapshots.png` | the belief and true position at selected steps |
| `free_energy_trace.png` | free energy and the chosen action at every step |
| `efe_decomposition.png` | risk, ambiguity and expected free energy for each action |
| `light_cone.png` | cells the prior may reach at each step, against the belief |
| `belief_animation.gif` and `.mp4` | the belief and the true cell stepping through the run |

### `local_check.json`

Written by `local_check.py`. The main fields are `schema_version`, `passed`, `exit_code`, `output`, `stages` (each with `stage`, `passed`, `problems`, `seconds`), `dashboard`, `next_steps`, `optional_files_present` and `optional_files_missing`. The stages are `preflight`, `homing`, `reference_events`, `gnn_provenance`, `figures`, `retained_study` and `dashboard`. The exit code is 0 when all pass, 1 when a stage fails (the report includes the dashboard path if the page was built), and 2 when the environment is not ready or the arguments are unusable.

The report also contains `artifacts`, the SHA-256 inventory for the page,
run and retained evidence, plus `report_sha256` to detect accidental edits
to the report itself. The shorter `--json` result gives `artifact_count`,
`dashboard_sha256`, optional files, `report_written`, `report_error` and
`verification`. A bound report can describe a failing simulation. Check
`passed` separately. An unverified page cannot establish a passing result.

## Reading the files from the shell

With `RUN=OUTPUT/homing`:

```bash
jq '{entered_natal_step, reached_home_step, home_lower_bound_steps, max_pymdp_identity_gap}' $RUN/summary.json
jq '.trace.steps[0] | {observation, action, free_energy, policy_posterior}' $RUN/closed_loop.json
jq '.[0].policies[] | {action, risk, ambiguity, expected_free_energy, epistemic_value}' $RUN/diagnostics.json
jq '[.gnn_pin.matches, .fixtures_fresh]' $RUN/run_manifest.json
```

For the reference run the first command shows 23, 26, 13 and an identity gap near 5.6e-7. The second shows observation 1, action 2 and a policy posterior of about (0.113, 0.110, 0.547, 0.229). The third lists the four actions' terms at step 0, and the fourth should print `[true, true]`.

## The dashboard

`homeward_dashboard.py` prepares one offline page from the run and the
identified historical archives. The Python builder inlines local HTML, CSS
and JavaScript using `homeward_views.py`. Reference expectations are labeled
separately from measured events.

Build a separate copy from a finished run directory. Keep the original page intact so its checksum stays valid.

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py OUTPUT/homing \
  --output OUTPUT/rebuilt.html --checks OUTPUT/local_check.json
```

`--checks` is optional and shows the stages of `local_check.json` beside the run's own checks. `--study-summary` selects another retained-study summary; the default is the committed 2026-10-12 edition. Exit status is 2 for unusable input, including a run file with an unexpected shape. The build refuses to overwrite one of the run's own files.

### The determinism and offline contract

- Two builds from the same run directory are byte-identical. The page carries no clock, the dashboard file is left out of its own file listing, and non-finite numbers become `null`. Building the same run directory twice in a check for this page gave identical bytes.
- The page needs no network and works from `file://`. Its Content-Security-Policy is `default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'`. The offline build requires no external resource. Only the separately launched app can contact the local execution service.
- The write is atomic, through a temporary file renamed into place.
- Figures are embedded as data URIs while the finished page stays under `EMBED_BUDGET_BYTES` (6,000,000 bytes), otherwise they are listed as links. The file listing stops at `FILE_LIMIT` (500 files).
- Its only third-party import is `h3`. The page re-derives what the saved files allow (the prior light cone, the home lower bound, file and source digests). It does not rerun the model and does not check the Lean proof.

Page size depends on the figures and the number of trajectories. Matrix views use the selected trajectory and compute just one step at a time.

### Reading it, section by section

**Journey** begins at the first observation. Step through the recorded path,
toggle the prior and posterior, and read the cue and action explanation
alongside the map. In the reference replay try steps 0, 8, 13, 23, 26 and 47.
The most probable cell is computed separately for each distribution.
The true position is available to the reader, never directly to the agent.
Use the slider and keyboard controls for precise navigation.

**Model** keeps the same clock. In Matrices, use a square or the arrow keys
to read the selected entry. A column tells you how one cell can produce
different cues. A row tells you how one cue could arise in different cells.
In B, pin an action to inspect a slice. Try C, D and E to separate what the
fish prefers, where it starts and how it tends to act.

In **Belief update**, pin cell 25 at arrival and read its prior, cue
likelihood, joint weight and posterior. In **Policy scores**, switch the
inspected action. Expand the cue and state tables to see what contributes
to risk and ambiguity. **Next move** compares the whole distribution with
the simulator's movement from the actual cell when the location is visible.
Use the bottom link to return to a particular step. Download CSV or
calculation JSON to check the numbers yourself. The calculation file includes
the model, the previous action and posterior when available, the recorded
quantities at this step, the next frame’s prior when available, and the
independent reconstruction. The final step still has a prediction but no
following observation. A tied forecast lists every maximum. Select a B row
to carry its destination into Next move. The column remains the origin.
[Matrix axes and exported fields](../../../GEO-INFER-ACT/docs/cascadia_dashboard.md#follow-one-calculation)
describe the file formats and tolerances.

**Try a cue** asks what a different observation would do to this one
decision. The water and odor grid gives the probability of each cue **before**
the fish senses it. The outlined cue was recorded. Pick another to see
what changed in the location probabilities and action scores. Expand the
tables for all 26 cells and all four actions. Use **Most likely alternative**
to follow the strongest other cue when stepping through the journey.

A step link such as `#whatif/26/6` pins cue 6. The preview JSON uses
`homeward-cue-preview/1`. The `reconstructed` section checks the recorded
observation. The separate `preview` section reports the selected cue,
evidence and a one-step result, or `null` for zero evidence. No trajectory,
seed or saved measurement changes. To see how a different model behaves
over many observations, [run an experiment](11-extending-and-experiments.md).

**Matrices** lays out every array on one page. A is a 12 × 26 heat map
and B is four 26 × 26 slices, one per action. Shading runs from 0 to 1;
outlined squares are exactly zero, and hovering a square gives its exact
fraction and meaning. C is in nats, so it is listed beside its preferred
probabilities rather than shaded. D and E show exact fractions. Each
array states whether its columns sum to one and downloads as the same CSV
as Model. In an experiment the environment's A and B follow, each with
the number of entries that differ from the agent's. The tab only reads
the embedded arrays; use Model to follow one entry through a step.

**Compare** synchronizes two recorded paths on a common clock. Choose
corresponding seeds first, then change one case. Historical study and matrix
data carry their original identities. A missing archive or incompatible map
can make this view unavailable without changing the trajectory itself.

**Experiment** prepares a portable design. Run it through the
[CLI or optional app](11-extending-and-experiments.md). The offline page
cannot start a process.

**Evidence** connects the verdict to its checks and stage records, the
model's A–E arrays, the study, the numerical series, files and digests.
The page built by the check can include only stages already completed.
Read `local_check.json` for the dashboard stage itself and any delivery error.
Compare scores before rounding. The most probable action can differ from
the minimum expected free energy because the habit prior also contributes.

## The checks

The dashboard computes run and file checks. Key checks include the following.

| group | id | passes when |
| --- | --- | --- |
| run | `light_cone` | every step's prior support lies inside the cone reachable from the initial support, recomputed and equal to `summary.json` |
| run | `posterior_support` | every posterior support lies inside its prior's support |
| run | `identity_gap` | the largest pymdp identity gap is below `1e-5` |
| run | `fixtures_fresh` | the manifest records fresh committed fixtures |
| run | `lower_bound` | the home lower bound recomputed from the network equals `summary.json` |
| run | `reference_events` | the complete reference case reproduces creek entry 23, home 26 and bound 13 |
| files | `file_digests` | the inventory is present, complete and consistent with the measured SHA-256 digests |
| files | `source_digest` | the GNN source's digest equals the manifest and domain records |
| files | `artifact_digest` | the trace's artifact digest and the network digest equal the manifest's |
| files | `gnn_pin` | the export revision equals the pin and its checkout was clean |
| run | `trace_consistency` | aligned observations, distributions and policy decisions agree with the recorded diagnostics |
| run | `summary_consistency` | outcomes and maxima agree across the trace, summary and manifest |
| files | `model_shapes` | the GNN source's shapes agree with the run |

The verdict fails if any applicable check fails or any given stage failed. A row shown as "Not compared" does not count toward the total. Reference comparison requires the reference configuration, model, start, clock, horizon and seeds. Other runs have their own outcomes. [Verification](09-verification-and-tests.md) covers what these checks do and do not prove.

## Serving the page

`local_check.py` can serve the output folder for a browser: `--serve` builds and then serves, `--serve-only` serves an existing build, `--port` picks the port (default 8765, 0 picks a free one) and `--open` opens a browser. The server binds 127.0.0.1 only, writes `server.pid`, prints a `READY` line, and the page carries the marker `homeward-dashboard-schema`, which the one-prompt runbook checks with `curl`. See [The one-prompt agent runbook](13-agent-runbook.md).

## Related

- [Run Homeward and read its results](02-quickstart.md) for the first run.
- [The closed simulation loop](05-simulation-loop.md) for how the trace is produced.
- [How active inference is used](06-active-inference-in-homeward.md) for the quantities in `diagnostics.json`.
- [GNN specification, export and provenance](07-gnn-and-provenance.md) for the digests and pin.
- [Verification](09-verification-and-tests.md) and [The retained seed study](10-seed-study.md).
- Repository reference: [`cascadia_dashboard.md`](../../../GEO-INFER-ACT/docs/cascadia_dashboard.md), [`cascadia_diagnostics.md`](../../../GEO-INFER-ACT/docs/cascadia_diagnostics.md), [`cascadia_workflow.md`](../../../GEO-INFER-ACT/docs/cascadia_workflow.md).
