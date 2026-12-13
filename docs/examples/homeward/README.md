# Homeward: simulation and active inference

Homeward is the Cascadia river-homing example in `GEO-INFER-ACT`: an adult
salmon returns from the Pacific up the lower Smith River toward its natal
stream, Rowdy Creek. It never observes its position, only a noisy habitat cue
and a noisy odor cue, so it infers where it is and acts on that belief. The
habitat and odor rules are declared assumptions, not parameters fitted to fish
telemetry. These pages explain the simulation and how active inference is used
in it. The exhaustive reference stays in
[`GEO-INFER-ACT/docs`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md).

## Start here

- **Set up** with one [agent prompt](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md).
  It verifies a reference and a four-observation custom experiment and starts
  two local services. Ask for *reference only* to skip the experiment app.
- **Try a different cue** in [the dashboard](08-outputs-and-dashboard.md).
  At step 0 select estuary with faint odor. Why do two cells tie?
- **Calculate** the first update in [Model](08-outputs-and-dashboard.md).
  Select A[1, 0], see the cue probability 9/16 and follow the belief to 18/19.
- **Learn** by following the [guided replay](08-outputs-and-dashboard.md).
  At step 26, compare the true location with the model's belief about home.
- **Reproduce** the [reference run](02-quickstart.md), then inspect
  [its evidence](09-verification-and-tests.md).
- **Investigate** a [fresh experiment](11-extending-and-experiments.md)
  from a design file or the optional local app.

## Pages

1. [Homeward at a glance](01-overview.md): the scenario, what is real and what
   is assumed, the reference run, and what is not claimed.
2. [Run Homeward and read its results](02-quickstart.md): requirements, the
   one-prompt and manual routes, outputs, exit codes.
3. [The river network and its H3 cells](03-river-network-and-h3.md): geometry,
   roles, landmarks, adjacency, light cone and lower bound.
4. [The generative model: states, cues, actions and matrices](04-generative-model.md):
   A, B, C, D and E, with a runnable check against the committed fixtures.
5. [The closed simulation loop](05-simulation-loop.md): what the world and the
   agent do at each step, and a walk-through of the reference trajectory.
6. [How active inference is used](06-active-inference-in-homeward.md): belief
   update, free energy, expected free energy, habit prior, action choice, what
   is not used, with a runnable worked step.
7. [GNN specification, export and provenance](07-gnn-and-provenance.md): the
   notation, the pinned release and the digests a run records.
8. [Output files and the results dashboard](08-outputs-and-dashboard.md): every
   file a run writes and a section-by-section reading guide to the dashboard.
9. [Verification: checks, tests and gates](09-verification-and-tests.md): what
   is recomputed, tested and gated, and what none of it proves.
10. [The retained seed study](10-seed-study.md): three conditions on eight
    seeds, as recorded.
11. [Extending Homeward and writing your own example](11-extending-and-experiments.md):
    presets, custom exports, browser execution and a runnable design check.
12. [Glossary, FAQ and references](12-glossary-faq-references.md)
13. [The one-prompt agent runbook](13-agent-runbook.md): why each step of the
    agent prompt exists.

## Reading paths

- To understand the results page you just opened: 1, 5, 8, then 6.
- To learn how active inference is used: 4, 6, 5, then 10.
- To reproduce or modify the run: 2, 3, 4, 9, then 11.
- To hand the example to an agent: 2, 13, then 9.

[Run it with one prompt](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md) ·
[ACT module reference](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md) ·
[Dashboard reference](../../../GEO-INFER-ACT/docs/cascadia_dashboard.md)

## Verify documentation changes

From the repository root, run the canonical documentation gate.

```bash
uv run --frozen python scripts/gate.py docs
```
