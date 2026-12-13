# Glossary, FAQ and references

This page defines the terms the Homeward pages use, answers the questions a reader usually has after a first run, and lists the sources the repository already cites for the active inference it implements. Definitions are tied to the code and the committed fixtures, so each can be checked.

Homeward simulates one fish on declared assumptions. None of the answers below should be read as a statement about real salmon.

## Where this lives

- [`GEO-INFER-ACT/examples/cascadia/data/smith_river_homing.domain.json`](../../../GEO-INFER-ACT/examples/cascadia/data/smith_river_homing.domain.json): cells, roles, landmarks, labels and exact tables.
- [`GEO-INFER-ACT/examples/cascadia/cascadia_homing.yaml`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_homing.yaml): the parameters named below.
- [`GEO-INFER-ACT/src/geo_infer_act/models/river_homing.py`](../../../GEO-INFER-ACT/src/geo_infer_act/models/river_homing.py): how the matrices are built.
- [`GEO-INFER-ACT/docs/references.md`](../../../GEO-INFER-ACT/docs/references.md): the module's own reference list, reused below.
- Reference: [`GEO-INFER-ACT/docs/cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`GEO-INFER-ACT/docs/mathematical_framework.md`](../../../GEO-INFER-ACT/docs/mathematical_framework.md) and [`GEO-INFER-ACT/docs/free_energy_principle.md`](../../../GEO-INFER-ACT/docs/free_energy_principle.md).

## Glossary

**A (likelihood matrix).** The 12 by 26 table giving the probability of each observation symbol from each cell. Columns sum to 1. See [The generative model](04-generative-model.md).

**Action.** One of four: `hold`, `downstream`, `upstream` (continue the current stream) and `turn` (enter the stream that joins at this cell). Indices 0 to 3 in that order.

**Agent seed.** The seed passed to pymdp. Action selection is deterministic, so it does not change any choice in this example.

**Ambiguity.** The expected entropy of the observation given the state: how noisy the cue is in the cells an action leads to. Part of expected free energy.

**Artifact.** The validated JSON file in schema `gnn-geo-infer/1` that the simulation runs from. See [GNN specification, export and provenance](07-gnn-and-provenance.md).

**B (transition tensor).** The 26 by 26 by 4 array indexed next state, previous state, action. Each column over next states sums to 1.

**Belief.** A probability distribution over the 26 cells. The prior is the belief before an observation and the posterior the belief after it.

**C (log-preferences).** Twelve numbers, one per observation symbol, in natural-log units. Not normalized. See [How active inference is used](06-active-inference-in-homeward.md).

**Cell.** One H3 hexagon at resolution 8. The hidden state is the cell the fish occupies.

**Closed loop.** The cycle in which the process emits a cue, the agent updates and acts, and the process moves the fish. See [The closed simulation loop](05-simulation-loop.md).

**Cue.** An observation symbol: a habitat reading (marine, estuary, river, creek) combined with an odor reading (none, faint, strong). Index is `3 * habitat + odor`, giving 12 symbols.

**D (initial prior).** The agent's belief before the first observation: sea 3/4, outlet 1/4.

**Decision margin.** The gap between the two largest policy probabilities at a step. A small margin means a near tie.

**Declared assumption.** A rule stated in the model, such as which cells count as estuary or how strong the odor is, that is not estimated from data. The habitat and odor tables, the movement probabilities, the preferences and the habit prior are declared assumptions.

**Decoy confluence.** The main-stem cell whose side link leads into the side creek (lower Tryon Creek in the source annotation). It lies downstream of the natal confluence and is a landmark in the domain file.

**Digest.** A SHA-256 hash of a file or of canonical JSON. The run manifest records several. See [GNN specification, export and provenance](07-gnn-and-provenance.md).

**Dyadic fraction.** A fraction whose denominator is a power of two. Every probability in the model is dyadic, which makes the exact tables exactly representable in binary floating point.

**E (habit prior).** The prior over the four one-step policies, `(1/8, 1/8, 1/2, 1/4)` for hold, downstream, upstream and turn. It enters the policy posterior as `ln E`.

**Evidence.** `p(o)`, the probability of the observation under the predictive prior. Its negative log is the displayed free energy.

**Expected free energy (EFE).** For an action, risk plus ambiguity, equivalently pragmatic cost minus epistemic value. Lower is better. pymdp reports a related score, `neg_efe = log Z - EFE`.

**Epistemic value.** The expected information gain about the state from the observation an action would produce: the outcome entropy minus the ambiguity.

**Export record.** `smith_river_homing.export.json`, which records the GNN revision, tag, clean flag, interpreter and digests behind the committed artifact.

**Fixture.** A committed file derived from the model: the GNN source, state IDs, domain sidecar, artifact and export record. A freshness check compares them with a fresh compile.

**Free energy.** In the recorded trace, `-ln(evidence)` for the step: the surprise of the observation. Not progress toward home.

**GNN.** Generalized Notation Notation, a plain-text model notation with a strict exporter. Homeward's model is written in it and exported to the artifact.

**H3.** A hexagonal geospatial index. Homeward uses resolution 8, where a cell averages about 0.74 km² and an edge of about 0.53 km (from the `h3` library).

**Habit prior.** See E.

**Home.** The last natal cell, `88281cada5fffff` (index 25). Arrival means the true state is home.

**Identity gap.** The largest difference at a step between pymdp's float32 `neg_efe` and the float64 recomputation. The limit is 1e-5; the reference run's maximum is 5.6e-7.

**Landmark.** A named cell: `sea`, `outlet`, `decoy_confluence`, `natal_confluence` and `home`.

**Light cone.** The cells reachable from the initial prior's support within k steps along the typed relations. A belief with mass outside it is a violation. The name is borrowed for the reachability set, not from physics.

**Log partition.** `log Z = ln sum_o exp C(o)`, 4.4794 for the reference preferences. It relates pymdp's `neg_efe` to the normalized EFE.

**Lower bound (proven).** The smallest k at which home is in the light cone, computed from the network: 13 steps. It is a property of the graph and the move rules, not of the agent.

**Main stem.** The Smith River channel cells, from the mouth upstream. Role `main`; 16 cells.

**Manifest.** `run_manifest.json`, the record of a run's versions, digests and files.

**Natal stream.** Rowdy Creek, the creek the fish is homing to. Its cells have role `natal`; there are 4.

**Observation.** The symbol the process samples from `A[:, true_state]` at each step.

**Odor cue.** The odor reading: none, faint or strong. Natal cells, the natal confluence and one cell below it carry strong odor; the rest of the plume down to the sea is faint.

**Pin.** `.github/gnn-pair.json`, the GNN revision the committed fixtures must come from.

**Policy.** Here a single action. There are four, from `policy_len=1`.

**Policy posterior.** `softmax(gamma * neg_efe + ln E)` with gamma 1. The chosen action is its argmax.

**Pragmatic cost.** The cross-entropy of the predicted outcome against the preferred distribution `softmax(C)`. Includes `log Z`.

**Process.** The simulated world: it holds the true cell, emits cues and moves the fish. It uses the same A and B as the agent unless a different process artifact is supplied.

**Process seed.** The seed of the process random generator. It varies observations and transitions. The reference run uses 7.

**pymdp.** The Python library for discrete active inference that scores policies. This example requires `inferactively-pymdp` 1.0.5.

**Qualification.** The conditions a study run must meet before it is counted: no light-cone or support violation, identity gap below 1e-5, and arrival within the horizon and no earlier than the lower bound.

**Reference run.** Process seed 7, agent seed 0, 48 steps from 2026-10-01T00:00:00+00:00: entry to the natal creek at step 23, home at step 26, lower bound 13.

**Restricted mean.** The mean of `min(T, 47)` over seeds, with non-arrivals counted at 47.

**Right-censoring.** Recording a non-arrival as "not yet" at the last observed step instead of dropping it.

**Risk.** The divergence between the predicted outcome distribution and the preferred one. Part of EFE.

**Slough.** An estuary side channel. Role `slough`; 2 cells.

**Step.** One 6-hour interval (21,600 seconds). A run has 48 steps.

**Typed network.** The H3 cells with a role, a side and links to the cell upstream and downstream, compiled from measured flow lines.

## Frequently asked questions

### Is this fish telemetry?

No. The geometry is a measured flow-line excerpt of the lower Smith River. The habitat classes, odor levels, movement probabilities, preferences and habit prior are declared assumptions, and nothing is fitted to tagged fish. See [Homeward at a glance](01-overview.md).

### Why 26 cells?

The compiled network has the sea cell, 16 main-stem cells, 2 slough cells, 3 side-creek cells and 4 natal-creek cells. The `network` block of `cascadia_homing.yaml` sets `natal_cells: 4`, `side_channel_cells: 3`, `slough_hops: 2` and a main-stem discharge threshold, and the flow-line excerpt supplies the rest. See [The river network and its H3 cells](03-river-network-and-h3.md).

### Why does arrival take about twice the lower bound?

The bound of 13 is the shortest number of moves along the graph if every move succeeds. The declared movement probabilities make `upstream` and `turn` succeed with probability 1/2 per step, so 13 successful moves take about 26 steps on average. The reference run arrives at step 26 and the eight retained reference seeds average 28.125. This is an arithmetic reading of the declared probabilities. The study does not separate delay from movement chance from delay caused by uncertainty.

### Why does the fish choose `upstream` almost every step?

Because the habit prior E gives upstream 1/2 of the prior mass, and the policy posterior adds `ln E` to the expected-free-energy score. In the reference run the chosen action differs from the lowest-EFE action at 35 of 48 steps, and many of those are near ties. See [How active inference is used](06-active-inference-in-homeward.md).

### Why does the seed of the agent change nothing?

Action selection is the argmax of the policy posterior, which does not use the seed. The process seed does change the observations. See [The closed simulation loop](05-simulation-loop.md).

### Why is there no learning and no planning?

The example is kept small enough to check exactly: one hidden factor, fixed matrices and one-step policies. Page [11](11-extending-and-experiments.md) lists learning and multi-step planning as ideas that would change the contract, the replay check and the claims.

### Why use pymdp if the posterior is computed exactly anyway?

pymdp supplies the policy scoring and the action choice. The contract computes the same posterior exactly in float64 and requires pymdp's to agree within 1e-5, so the library's belief update acts as a cross-check. The belief that is carried forward is the exact one.

### Why does the displayed free energy differ from pymdp's?

The recorded `free_energy` is `-ln(evidence)` computed in float64. pymdp's own value is stored as `backend.free_energy`, in float32, and differs by at most 5.3e-7 over the reference run.

### Why GNN?

The model has one readable source and one exporter that is not GEO-INFER's. The run uses the exported artifact, and a pinned revision plus digests record where it came from. It does not authenticate the exporter. See [GNN specification, export and provenance](07-gnn-and-provenance.md).

### Why H3?

H3 gives a hexagonal index with a defined neighbor relation. The model's states are H3 cells, every typed relation must join H3 neighbors, and the light cone is computed along those relations. See [The river network and its H3 cells](03-river-network-and-h3.md).

### Do I need a GNN checkout or Lean to run it?

No. `local_check.py` runs from the committed fixtures and needs neither. The experiment presets use existing artifacts. For custom parameters use [the isolated exporter](11-extending-and-experiments.md). Refreshing reference fixtures and building new seed-study editions also require GNN. Lean checks belong to a separate repository.

### How long does it take, and what does it write?

A full `local_check.py` run took about 34 seconds in the check behind these pages, mostly the homing stage. It writes the files described in [Output files and the results dashboard](08-outputs-and-dashboard.md).

### My numbers differ from the pages. Why?

Check, in order: the complete reference design (model, clock, 48 observations, start and seeds 7 and 0), the pymdp and JAX versions in `run_manifest.json` (the check requires pymdp 1.0.5), whether the committed fixtures are fresh, and the identity gap. Differences near 1e-7 in margins and gaps appeared between the retained archive and a live run; changed events would be a different matter. See [Verification](09-verification-and-tests.md).

### Does the dashboard rerun the model?

The offline page and read-only server replay saved data. A fresh run requires an explicit CLI invocation or submission to the opt-in [local app](11-extending-and-experiments.md). Neither option executes the Lean proof.

### Why does serving say UNVERIFIED?

The saved page may predate report binding, or a required file may be missing or changed. Preserve it for inspection. For verified serving copy the original report, dashboard, `homing/` and `retained/` intact, or use a fresh directory to reproduce the run.

### Can I use it for another species or river?

That is an idea, not a feature. A new network needs a new selection and configuration, and a new life history needs new declared rules. See [Extending Homeward](11-extending-and-experiments.md).

## References

The module's own list, [`references.md`](../../../GEO-INFER-ACT/docs/references.md), is the source for the entries below. Homeward uses discrete, one-step active inference; the first four are the active inference sources the module cites for that kind of scheme.

1. Friston, K. (2010). The free-energy principle: a unified brain theory? *Nature Reviews Neuroscience*, 11(2), 127-138.
2. Friston, K., FitzGerald, T., Rigoli, F., Schwartenbeck, P., & Pezzulo, G. (2017). Active inference: a process theory. *Neural Computation*, 29(1), 1-49.
3. Parr, T., Pezzulo, G., & Friston, K. J. (2022). *Active Inference: The Free Energy Principle in Mind, Brain, and Behavior*. MIT Press.
4. Da Costa, L., Parr, T., Sajid, N., Veselic, S., Neacsu, V., & Friston, K. (2020). Active inference on discrete state-spaces: A synthesis. *Journal of Mathematical Psychology*, 99, 102447.

For the library that scores policies, the repository points to the pymdp project at `https://github.com/infer-actively/pymdp` and requires `inferactively-pymdp==1.0.5`. The library is described in Heins, C., Millidge, B., Demekas, D., Klein, B., Friston, K., Couzin, I. D., & Tschantz, A. (2022). pymdp: A Python library for active inference in discrete state spaces. *Journal of Open Source Software*, 7(73), 4098, [doi:10.21105/joss.04098](https://doi.org/10.21105/joss.04098). It is also listed in the ACT [references](../../../GEO-INFER-ACT/docs/references.md).

Page [11](11-extending-and-experiments.md) mentions deeper temporal models as an idea. The repository's list cites Champion, T., Bowman, H., & Grześ, M. (2022). Branching Time Active Inference with Bayesian Filtering. *Neural Computation*, 34(10), 2132-2172, in that area. Homeward does not use it.

The module's [`mathematical_framework.md`](../../../GEO-INFER-ACT/docs/mathematical_framework.md) writes the policy posterior as `p(pi) = sigma(-gamma * G(pi))` without a habit term. Homeward's posterior adds `ln E` as described in [How active inference is used](06-active-inference-in-homeward.md).

## Related

- [Homeward at a glance](01-overview.md) for the scenario these terms describe.
- [The generative model](04-generative-model.md) and [How active inference is used](06-active-inference-in-homeward.md) for A, B, C, D, E and the scores.
- [Verification](09-verification-and-tests.md) for the identity gap, qualification and reference constants.
- [The retained seed study](10-seed-study.md) for restricted mean and right-censoring.
- Repository reference: [`references.md`](../../../GEO-INFER-ACT/docs/references.md), [`cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`free_energy_principle.md`](../../../GEO-INFER-ACT/docs/free_energy_principle.md).
