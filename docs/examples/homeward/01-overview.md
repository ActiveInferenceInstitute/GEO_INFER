# Homeward at a glance

Homeward is a small, fully runnable model of an adult salmon that returns from the
Pacific up the lower Smith River in Del Norte County, California, to its natal
stream, Rowdy Creek. The fish never observes where it is. It sees two noisy cues,
habitat and natal odor, and acts to reach the cues it prefers; the example shows how
active inference turns that into a closed perception and action loop over real H3
river geometry.

This page says what the scenario is, which parts are real data, which are declared
assumptions and which are simulated, what the reference run produced and what it
does not show. Nothing in Homeward is fitted to fish telemetry. The habitat and
odor rules, and every probability in the model, are declared assumptions.

## Your first prediction

Open [Journey](02-quickstart.md) and advance to step 26. Where is the salmon?
Where does it think it is? Its true location is home, yet the model assigns
only about 14.6% probability to that cell. Continue to step 47. Now the
probability exceeds 99.99%. The distinction between a location and a belief
about that location is the central question in this example.

Try Compare with the same seed under two cue rules. Matrices lays out every
array the model uses, from the cue likelihoods A to the habits E. In Evidence,
look up the model assumptions and checks.
[Experiment](11-extending-and-experiments.md) lets you design a fresh run
without touching the reference data.

## The scenario

The fish starts in the sea cell. It can move one H3 cell in each six-hour step,
choosing among four actions: `hold`, `downstream`, `upstream` and `turn` (enter the
stream that joins at the current cell). Each action moves the fish toward one target
cell with a declared probability and otherwise leaves it where it is; `hold` can also
drift it downstream. At every step the fish receives one pair of cues: which kind of
water it seems to be in (marine, estuary, river or creek) and how strong the natal
odor seems (none, faint or strong). Each cue is right with a declared probability and
otherwise names a neighbouring class.

The goal is not stated as a place. The fish prefers some cues over others (strong
odor in a creek most of all) and has a habit prior that favours swimming upstream.
From cues alone it has to infer which of 26 cells it is in, and decide when to stay
on the main stem and when to turn into a side stream. Two creeks join the main stem
two cells apart, so the choice is real: Tryon Creek (cell 8) is the wrong stream,
Rowdy Creek (cell 10) is the right one, and cells 9 and 10 give the same cues.

The run lasts 48 steps of six hours, starting at 2026-10-01 00:00 UTC. A step moves
the fish at most one cell, about 0.9 km between cell centres.

## What is real, declared and simulated

| Layer | What it is | Status |
| --- | --- | --- |
| Flow lines | 59 USGS NHDPlus HR reaches in HUC8 18010101 inside the box `[-124.22, 41.88, -124.16, 41.96]`, acquired 2026-09-05, digest-checked | real data |
| Cells | the lines traced onto H3 resolution 8, then 26 cells selected by thresholds in `cascadia_homing.yaml` | real geometry, declared selection rule |
| Roles and landmarks | sea, main stem, slough, tributary and natal cells; the natal stream is named in the config | derived from the cells by the declared rule |
| Habitat classes, odor levels | which cell is estuary or creek, which cells carry odor | declared assumption |
| A, B, C, D, E | cue likelihood, move probabilities, preferences, prior, habit; exact dyadic fractions | declared assumption |
| Inference | the belief update and the choice of action | belief update computed in float64 and checked against pymdp 1.0.5; the action comes from pymdp's policy posterior |
| True path, cues, move outcomes | one trajectory, drawn with process seed 7 | simulated |
| Lean theorems | the light-cone and lower-bound statements for the exported tables | formal, in a separate repository; a local run recomputes the numbers and does not check the proofs |

The geometry is real in the sense that the cells follow the retained reaches. The
network is a tree with one path between any two cells, short side streams and a
single sea cell, so it is a stylised river, not a hydrodynamic model
([The river network and its H3 cells](03-river-network-and-h3.md)).

## What the example demonstrates

1. **A typed path from geometry to an agent.** Real flow lines become H3 cells, the
   cells become the states of an exact discrete model, the model is written as a GNN
   v1 specification and a JSON artifact, and the agent runs from that artifact
   ([03](03-river-network-and-h3.md), [04](04-generative-model.md),
   [07](07-gnn-and-provenance.md)).
2. **A closed loop.** The simulated world draws a cue from the fish's true cell, the
   agent updates its belief, scores the four actions by expected free energy, weights
   them with its habit prior, acts, and the world draws the outcome of the move
   ([05](05-simulation-loop.md), [06](06-active-inference-in-homeward.md)).
3. **Behaviour that follows from the model's structure.** The fish stalls at cell 9,
   one cell below the Rowdy confluence, because cells 9 and 10 give the same cues. In
   the reference run it turns at exactly the three steps where it puts more than half
   of its belief on cell 10 ([05](05-simulation-loop.md)).
4. **Checks that anyone can rerun.** Seeds, digests, an exact replay of the full
   record and a seven-stage local check make a run reproducible and auditable
   ([02](02-quickstart.md), [09](09-verification-and-tests.md)).
5. **Sensitivity to declared assumptions.** A retained study with eight seeds per
   condition shows that, in this model, removing the habit prior or making the odor
   cue uninformative leaves no fish at home within 48 steps
   ([10](10-seed-study.md)).

The pipeline, with the page that explains each part:

```text
NHDPlus HR flow lines (59 reaches)
  -> H3 resolution 8 cells, a typed 26-cell river network        03
  -> exact tables A, B, C, D, E                                  04
  -> GNN v1 specification and JSON artifact, with provenance     07
  -> closed loop: pymdp inference, simulated world               05, 06
  -> summary, diagnostics, figures, results dashboard            08
  -> checks, tests and gates                                     09
```

## The reference run

The numbers below come from a run of `local_check.py` with the configured seeds,
read from `summary.json` and `run_manifest.json`. The software versions are those of
the machine that produced the run used to write these pages. The example's
documentation says that another JAX build can move float diagnostics by about 1e-7
and leaves the discrete events unchanged; this page did not test other builds.

| Item | Value |
| --- | --- |
| Model size | 26 states, 12 cues, 4 actions, policy length 1 |
| Steps | 48, six hours each |
| Process seed, agent seed | 7 and 0 (the agent seed has no effect, see [05](05-simulation-loop.md)) |
| First update | evidence 57/128; belief 18/19 on the sea cell, 1/19 on the mouth |
| Leaves the sea | step 1 |
| Enters Rowdy Creek | step 23, hour 138 (2026-10-06 18:00 UTC) |
| Reaches home | step 26, hour 156 (2026-10-07 12:00 UTC) |
| Proven lower bound | 13 steps from the mouth; the fish starts one move earlier, in the sea, so it needs at least 14 |
| Actions | `upstream` 45, `turn` 3, `hold` 0, `downstream` 0 |
| Belief at the end | 0.99998 on home, 1.0 on the natal stream |
| Largest gap between pymdp and the exact identity | 5.6e-07 (the check requires less than 1e-5) |
| Smallest margin between the two best actions | 0.032, at step 23 |
| Mean free energy | 1.13 nats per step |
| Versions | Python 3.12.16, pymdp 1.0.5, JAX 0.4.38, H3 4.5.0, NumPy 2.5.5 |
| GNN export | GNN v2026.12.12, revision `2bb42d5b`, clean; artifact digest `50810e90` |

In outline, the fish leaves the sea at once, climbs the main stem and passes the
Tryon confluence at step 14 without turning. It then spends seven steps (15 to 21) at
cell 9: four `upstream` moves fail and two `turn` actions change nothing, because
cell 9 has no side stream. The fifth `upstream` move, at step 21, reaches cell 10,
and the `turn` at step 22 succeeds. The fish is in Rowdy Creek at step 23 and at home
three steps later. [The closed simulation loop](05-simulation-loop.md) walks through
these steps with the beliefs.

### The retained seed study

One trajectory is one seed. A retained edition of 2026-10-12 repeats the run for eight
process seeds (0 to 7), 48 steps each, under three conditions that change one
declared assumption at a time:

| Condition | What changes | Fish at home within 48 steps |
| --- | --- | --- |
| `reference` | nothing | 8 of 8; first arrival at steps 23 to 33, mean 28.1 |
| `uniform_habit` | the habit prior E is uniform (1/4 each) | 0 of 8 |
| `uninformative_odor` | the odor cue has the same distribution for every odor level | 0 of 8 |

The retained summary marks `native_claim_ready` as false: the variant conditions do
not inherit the reference fixture's Lean receipt, and the study makes no proof claim
for them. See [The retained seed study](10-seed-study.md).

## What this does not show

- **Nothing about real salmon.** No habitat map, odor model or move probability is
  fitted to tracking data, and no result is a prediction of migration, timing or
  survival. The example is for studying how a generative model and its inference
  behave, not for ecological or management decisions.
- **Nothing from one seed.** The reference trajectory is one draw. In the retained
  study the eight reference fish reach home at steps 23 to 33; the run described here
  is seed 7, which arrives at step 26.
- **No learning.** A, B, C, D and E are fixed during a run, and by default the
  simulated world uses the same A and B as the agent, so the agent's model of the
  world is exact by construction. Real animals face a world their model does not
  match.
- **Nothing about float32 or other hardware.** pymdp computes in float32 on JAX. A
  local run tests one build; it says nothing about the agreement of other builds
  beyond the note above the reference table.
- **No proof.** A local run recomputes the lower bound and the light cone from the
  exported tables. It does not run the Lean formalization.

## How to read this set

| If you are | Read in this order |
| --- | --- |
| A newcomer who has just run the example | [02](02-quickstart.md), [03](03-river-network-and-h3.md), [05](05-simulation-loop.md), [08](08-outputs-and-dashboard.md) |
| An active inference researcher | [04](04-generative-model.md), [06](06-active-inference-in-homeward.md), [05](05-simulation-loop.md), [10](10-seed-study.md), [09](09-verification-and-tests.md) |
| A developer who will change or copy the example | [02](02-quickstart.md), [04](04-generative-model.md) (it has a runnable check), [07](07-gnn-and-provenance.md), [11](11-extending-and-experiments.md), [09](09-verification-and-tests.md) |
| Someone handing the run to a coding agent | [02](02-quickstart.md), [13](13-agent-runbook.md) |
| Looking up a term or a question | [12](12-glossary-faq-references.md) |

The pages are short and modular: each answers one question and links to the others
instead of repeating them. The exhaustive reference stays in
[Cascadia river homing](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md) and its
sibling pages.

## Where this lives

- `GEO-INFER-ACT/examples/cascadia/`: the example. `cascadia_homing.py` runs the
  pipeline, `local_check.py` runs it with checks and builds the dashboard,
  `cascadia_homing.yaml` holds the parameters, `data/` the committed fixtures and
  the retained study, `AGENT_PROMPT.md` the prompt for a coding agent.
- `GEO-INFER-ACT/src/geo_infer_act/models/river_homing.py`: `compile_river_homing`
  builds the typed network and the exact tables.
- `GEO-INFER-ACT/src/geo_infer_act/core/h3_flow_network.py`: the H3 network.
- `GEO-INFER-ACT/src/geo_infer_act/runners/closed_loop.py`: `run_closed_loop`, the
  simulated world and the agent step.
- `GEO-INFER-PLACE/src/geo_infer_place/hydrography/data/smith_expanded/`: the
  retained NHDPlus HR flow lines and their manifest.
- `GEO-INFER-ACT/tests/integration/`: the `test_cascadia_*.py` tests.

## Related

- Next: [02 Run Homeward and read its results](02-quickstart.md).
- [03 The river network and its H3 cells](03-river-network-and-h3.md),
  [04 The generative model](04-generative-model.md) and
  [05 The closed simulation loop](05-simulation-loop.md): the simulation in detail.
- [06 How active inference is used](06-active-inference-in-homeward.md): the theory
  mapped onto this code.
- [12 Glossary, FAQ and references](12-glossary-faq-references.md).
- Reference: [Cascadia river homing](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md)
  and [`AGENT_PROMPT.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md).
