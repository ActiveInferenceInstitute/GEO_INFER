# The retained seed study

The reference run is one trajectory from one seed. The retained 2026-10-12 seed study runs the same 26-cell model for eight process seeds under three exact assumption conditions, 24 trajectories in all, and keeps every outcome including the ones that never reach home. In the recorded results the reference condition reaches home in 8 of 8 seeds, and removing either the habit prior or the odor information gives 0 of 8.

The study is a descriptive comparison on a declared finite model and a fixed seed grid. It is not a homing rate for fish, it carries no confidence interval, and its variants have no native proof receipt. The habitat and odor rules remain declared assumptions that nothing here fits to telemetry.

## Where this lives

- [`GEO-INFER-ACT/examples/cascadia/cascadia_study.py`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_study.py): runs a new study edition.
- [`GEO-INFER-ACT/examples/cascadia/study_design.json`](../../../GEO-INFER-ACT/examples/cascadia/study_design.json): the portable default design.
- [`GEO-INFER-ACT/src/geo_infer_act/models/river_homing_study.py`](../../../GEO-INFER-ACT/src/geo_infer_act/models/river_homing_study.py): `StudyDesign`, `condition_parameters`, the numerical measures and the censored summaries.
- [`GEO-INFER-ACT/examples/cascadia/validate_study.py`](../../../GEO-INFER-ACT/examples/cascadia/validate_study.py), [`GEO-INFER-ACT/examples/cascadia/study_custody.py`](../../../GEO-INFER-ACT/examples/cascadia/study_custody.py) and [`GEO-INFER-ACT/examples/cascadia/study_contract.py`](../../../GEO-INFER-ACT/examples/cascadia/study_contract.py): read-only validation and custody.
- [`GEO-INFER-ACT/examples/cascadia/study_figure.py`](../../../GEO-INFER-ACT/examples/cascadia/study_figure.py): redraws the outcomes figure from retained outcomes.
- [`GEO-INFER-ACT/examples/cascadia/data`](../../../GEO-INFER-ACT/examples/cascadia/data): the retained archives, manifests and summary, and the outcomes figure `cascadia_seed_outcomes_20261012_svg_v2.svg`.
- [`GEO-INFER-ACT/docs/cascadia_seed_study_20261012.md`](../../../GEO-INFER-ACT/docs/cascadia_seed_study_20261012.md): the retained edition's own page, with custody details.
- [`GEO-INFER-ACT/docs/cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md): the experiment contract, under "Seed and assumption sensitivity".

## Explore the archive

In Compare choose two conditions with process seed 7. Scrub the same six-hour
clock on both maps. Then repeat with seed 0. A shared seed controls the
random stream. Changes in observation and transition rules can still produce
different histories. Report the fraction of simulated fish that reach home
alongside any average arrival time. A trajectory that ends before home is
observed contributes to the denominator.

The October 12 study has 24 trajectories. The October 14 matrix adds eight
trajectories across two matched cases and both directions of a mismatch.
The map joins each matrix model to a study domain by its artifact digest.
The archived inputs and software versions stay attached to those results.
A current run with the same settings is a separate experiment. Strict
computational replay can reject changed implementation fingerprints even
when every file in the old archive still passes integrity checks.

## What the study asks

Two questions about the reference model, answered by changing one assumption at a time:

- Does the habit prior E, which favors going upstream, matter for reaching home?
- Does the odor cue, which separates the natal creek from the decoy creek, matter?

Each answer is a statement about the model as specified. A study run says what the finite model does when an assumption is removed. It does not say what a fish would do.

## Design

| item | value |
| --- | --- |
| process seeds | 0, 1, 2, 3, 4, 5, 6, 7 |
| agent seed | 0 |
| steps | 48 observations per trajectory |
| conditions | `reference`, `uniform_habit`, `uninformative_odor` |
| trajectories | 24, with 1,152 observed inference steps |
| grid budget | at most 64 seeds, and seeds x conditions x steps at most 8,192; larger designs are rejected before any output is created |

The design is declared in `study_design.json`. The agent seed is held at 0, and since action selection is deterministic (see [How active inference is used](06-active-inference-in-homeward.md)) it has no effect on the choices; the process seed is what varies the observations and the transitions.

## The three conditions

`condition_parameters` in `river_homing_study.py` is the only place the conditions are defined. Each is compiled with the exact model compiler and exported once through GNN, so every condition has its own source, state order, domain, artifact and export record.

| condition | what changes | what stays shared |
| --- | --- | --- |
| `reference` | nothing | the reference configuration |
| `uniform_habit` | E becomes `(1/4, 1/4, 1/4, 1/4)` | A, B, C, D, geometry, clock |
| `uninformative_odor` | every true-odor row of the odor likelihood becomes `(1/2, 1/4, 1/4)` for none, faint, strong | habitat likelihood, B, C, D, E, geometry, clock |

For `uninformative_odor` the odor reading no longer depends on the true odor, so the likelihood A changes and C, E, D, B and the habitat table do not. The dashboard's study section carries a "What each condition changes" block, and a test recomputes it from `condition_parameters` so it cannot drift from the code.

### Matched process, and a caveat on the odor condition

In each condition the simulated process uses that condition's own A and B. The agent and the world agree, so this is a matched-model comparison and not an experiment with a misspecified sensor. For a mismatched process see [`cascadia_model_mismatch.md`](../../../GEO-INFER-ACT/docs/cascadia_model_mismatch.md).

The odor condition also changes how often each cue is emitted, because the process uses the changed A. It therefore removes the dependence of cues on true odor but does not preserve the marginal cue frequencies, so it does not isolate the value of information on its own. The reference page makes the same point.

## Measures

- **First arrival T** is the first step at which the true cell is the home cell, counted from the initial observed state at step 0.
- **Right-censoring.** With H = 48 observations the last recorded state is step H-1 = 47. The transition sampled after it is not observed. A run that never reaches home has a null arrival and is censored at 47. An arrival exactly at step 47 still counts as an arrival.
- **Arrival fraction** is arrivals over runs.
- **Restricted mean first-home step** is the average of `min(T, 47)` over all seeds, with null arrivals counted at 47. It is not a mean over successful runs only, and 47 in that column is not an observed arrival.
- **Minimum decision margin** is the smallest gap, over all steps, between the top two policy probabilities. A tiny margin means a near tie between actions.
- **Maximum identity gap** is the largest pymdp identity gap in the condition.

A run is qualified only if there is no prior light-cone violation, no posterior-support violation, no prior mass on home before the lower bound, an identity gap below 1e-5, an arrival within the horizon when one is reported, and no arrival earlier than the lower bound of 13. Failed qualification is retained and makes the study fail; it cannot produce a qualified study.

## Recorded results

From the retained summary, `cascadia_seed_study_20261012_summary.json`:

| condition | home arrivals | right-censored | restricted mean | min decision margin | max identity gap |
| --- | --- | --- | --- | --- | --- |
| reference | 8 of 8 | 0 | 28.125 | 0.01921 | 5.599e-7 |
| uniform_habit | 0 of 8 | 8 | 47 | 5.871e-6 | 3.400e-7 |
| uninformative_odor | 0 of 8 | 8 | 47 | 0.1767 | 5.352e-7 |

Reference arrival steps by process seed 0 to 7 are 33, 26, 28, 23, 27, 30, 32 and 26, which sum to 225 and average 28.125. Seed 7 is the reference run of this documentation set, with arrival at step 26. The earliest reference arrival is 23, at seed 3, and the proven lower bound is 13.

The reference condition's minimum margin over all 8 seeds is 0.0192, smaller than the 0.0322 of the single seed-7 run, because it is a minimum over more trajectories.

### Per-seed facts from the archive

Each seed's `summary.json` in the archive records these, for the reference, uniform-habit and uninformative-odor conditions respectively.

- **Reference.** Every seed ends with the most probable cell in the natal creek. The fish takes the `upstream` action 45 to 47 times in 48 steps, takes `turn` 1 to 3 times, and `downstream` at most once. It spends 0 or 1 steps in the main stem above the natal confluence.
- **Uniform habit.** No seed enters the natal creek or reaches home. Action counts vary across seeds within hold 15 to 25, downstream 6 to 10, upstream 16 to 23 and turn 0 or 1. The first step out of the sea is between 1 and 7, and the final most probable cell is in the sea or the main stem.
- **Uninformative odor.** No seed enters the natal creek or reaches home. Every seed takes `upstream` at all 48 steps and never `turn`. Each spends 22 to 31 steps in the main stem above the natal confluence, and ends with the most probable cell in the main stem.

### A reading, not a tested result

The recorded counts fit this reading. With a flat habit the four actions score almost the same, the smallest margin being 5.9e-6, so the choice flips on tiny differences and the fish hovers and drifts without a sustained climb. With an uninformative odor the margin stays large and the fish climbs every step, but nothing in the model makes turning into the natal creek attractive, so the upstream habit carries it past the confluence. Neither reading is tested separately here. The study establishes the outcomes, not the mechanism.

## What the results do and do not say

- They describe a finite model and a fixed grid. They are not an ecological homing rate and give no interval.
- Neither single ablation reached home by step 47 for the eight simulated seeds. These runs do not establish that both ingredients are necessary for homing in the model or in wild fish.
- A near tie in `uniform_habit` is retained and reported. It is a fact about that condition, not a defect to filter out.
- The variants have no native Lean proof receipt, and `native_claim_ready` is false in both manifests. A changed A or E needs a new named proof instance before it can carry a proof claim.

## Custody

Two editions are retained under `data/`:

| edition | archive and manifest | source custody |
| --- | --- | --- |
| first | `cascadia_seed_study_20261012.zip`, `..._manifest.json` | GEO-INFER revision `1e04c7bfa501`, `workspace_dirty: true`, empty source-drift list |
| edition 2 (SVG correction) | `cascadia_seed_study_20261012_svg_v2.zip`, `..._svg_v2_manifest.json` | GEO-INFER revision `1a57483ebe49`, `workspace_dirty: false`, empty source-drift list |

In the first edition `workspace_dirty` is true because documentation generation changed a file that is not a simulation owner. Edition 2 was produced because the first edition's raw SVG had trailing whitespace; every trajectory, diagnostic, run summary, outcome and aggregate is byte-identical between the two, and only the figure and the custody records differ.

Both manifests record `complete` and `qualified` as true and `native_claim_ready` as false. An archive holds `study_design.json`, `study_manifest.json`, `summary.json`, `outcomes.json`, the outcomes figure as PNG and SVG, the frozen `source_owners/` tree, and one directory per condition with its GNN source, state IDs, domain, artifact and export record and a `seed_N/` directory per seed with `closed_loop.json`, `diagnostics.json`, `outcome.json` and `summary.json`.

The retained editions were run with pymdp 1.0.4, Python 3.12.11 and NumPy 1.26.4. The current example requires pymdp 1.0.5, and its fixtures were later re-exported from GNN v2026.12.12. The retained editions are not re-exported, so their GNN identities describe those editions.

### Checking the archive

`validate_study.py` is read-only. It re-hashes the bound files and checks the ordered grid, each run's summary against its aggregate and the closed-loop seeds, horizon, states and artifact digest against the declared design. It establishes custody and summary consistency. It does not replay the trajectories and gives no native proof.

```bash
mkdir GEO-INFER-ACT/examples/outputs/cascadia_retained_check
uv run python -m zipfile -e \
  GEO-INFER-ACT/examples/cascadia/data/cascadia_seed_study_20261012.zip \
  GEO-INFER-ACT/examples/outputs/cascadia_retained_check
uv run python GEO-INFER-ACT/examples/cascadia/validate_study.py \
  GEO-INFER-ACT/examples/outputs/cascadia_retained_check/cascadia_seed_study_20261012_final
```

On the extracted first edition it printed `{"custody_and_summary_ready": true, "native_claim_ready": false, "problems": []}` and exited 0. Adding `--geo-infer-root .` compares the frozen source owners with the live checkout. It is fail-closed, and it reports source owners that differ because the repository has moved on since the study was run. That is expected, and the archive remains an intact historical record.

The `retained_study` stage of `local_check.py` runs this validation on the committed archive.

### Replaying the retained trajectories

A replay of all 24 retained trajectories with `run_closed_loop` under the current environment (pymdp 1.0.5), using each condition's retained artifact, process seeds 0 to 7, agent seed 0 and 48 steps, reproduced every true state, observation and action. This was a one-off check made while writing this page and is not part of any test or gate. The policy posteriors for the seed-7 reference run agree between the archive and a live run to within 1.7e-7, and the minimum margin is 0.03219688 in the archive against 0.03219661 live, a difference of the size of float32 rounding.

## Running a new study

The study writes a new edition and never rewrites a fixture. It needs a GNN checkout and interpreter with the `geo-infer` extra, because each condition is exported through GNN. The output directory must be new; an interrupted or failed directory is retained, so choose another name to retry.

```bash
uv run python GEO-INFER-ACT/examples/cascadia/cascadia_study.py \
  --gnn-repo ../Generalized_Notation_Notation \
  --gnn-python ../Generalized_Notation_Notation/.venv/bin/python \
  --output GEO-INFER-ACT/examples/outputs/cascadia_seed_study_new
```

- `--seeds`, `--steps`, `--agent-seed` and `--conditions` select a smaller or different design. `--design GEO-INFER-ACT/examples/cascadia/study_design.json` (or a copy of it) takes a design file instead and cannot be combined with those four, even when a flag equals its default.
- Duplicate seeds, empty grids, out-of-range integers and designs above 8,192 observed steps are rejected before any output exists.
- Validate the result with `validate_study.py`, redraw the figure with `study_figure.py`, and publish it as a new, dated edition. Do not add study results to an existing reference artifact, video or proof.

A study of more seeds is cheap to describe and not cheap to run: each trajectory of 48 steps took about 15 seconds to replay in the check above, before export and qualification.

## Related

- [How active inference is used](06-active-inference-in-homeward.md) for why the habit prior and the odor cue matter to the decision.
- [GNN specification, export and provenance](07-gnn-and-provenance.md) for the export record each condition carries.
- [Output files and the results dashboard](08-outputs-and-dashboard.md) for the study section of the page.
- [Verification](09-verification-and-tests.md) for the study tests and the qualification checks.
- [Extending Homeward and writing your own example](11-extending-and-experiments.md) for designing a new condition.
- Repository reference: [`cascadia_seed_study_20261012.md`](../../../GEO-INFER-ACT/docs/cascadia_seed_study_20261012.md), [`cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`cascadia_diagnostics.md`](../../../GEO-INFER-ACT/docs/cascadia_diagnostics.md).
