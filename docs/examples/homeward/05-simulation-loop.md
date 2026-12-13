# The closed simulation loop

Each step of a Homeward run has the simulated world produce a noisy cue from
the fish's true cell, the agent update its belief from that cue and choose one
of four actions, and the world move the fish according to that action. The loop
runs 48 times, once every six hours of simulated time starting 2026-10-01 00:00
UTC. The only random draws belong to the world and use the process seed; the
agent is deterministic.

This page follows the code in order, then walks through the real reference run
(process seed 7). It assumes the arrays of [04](04-generative-model.md) and the
network of [03](03-river-network-and-h3.md). What the agent's computation means
as active inference is in [06](06-active-inference-in-homeward.md).

## What runs

| Function | File under `GEO-INFER-ACT/` | Role |
| --- | --- | --- |
| `run` | `examples/cascadia/cascadia_homing.py` | compile the model, check fixtures, call the loop, analyse, draw figures, write the manifest |
| `run_closed_loop` | `src/geo_infer_act/runners/closed_loop.py` | the loop, the world's sampling and the replay check |
| `run_gnn_inference` | `src/geo_infer_act/core/gnn_contract.py` | one agent step per call, and the full replay |
| `run_pymdp_step` | `src/geo_infer_act/utils/pymdp_adapter.py` | builds the pymdp `Agent`; returns beliefs, policy posterior, negative expected free energy, action |
| `trace_diagnostics` | `src/geo_infer_act/runners/closed_loop.py` | per-step risk, ambiguity and identity gap, recomputed from the record |
| `analyze` | `examples/cascadia/cascadia_homing.py` | events, light-cone checks, headline numbers |

The inputs are the committed GNN artifact and the `simulation` block of
`cascadia_homing.yaml`: `steps: 48`, `process_seed: 7`, `agent_seed: 0`,
`start: 2026-10-01T00:00:00+00:00` and `initial_state: sea` (state index 0). The
step length, 21600 s, is the artifact's `time.step_seconds`.

## One step, in order

```text
   world (true cell s_t)                       agent (prior over cells)
   ---------------------                       ------------------------
   o_t ~ A[:, s_t]            --- cue o_t -->  evidence  = A[o_t] . prior
                                               posterior = A[o_t] * prior / evidence
                                               pymdp: q(policy), -EFE per action
                                               a_t = argmax q(policy)
   s_t+1 ~ B[:, s_t, a_t]     <-- action a_t -- next_prior = B[:, :, a_t] @ posterior
```

For step `t` from 0 to 47, `run_closed_loop` does the following:

1. **Cue.** Draw `o_t` from `A[:, s_t]` with `rng.choice(12, p=...)`, where
   `rng = np.random.default_rng(process_seed)`. Append `s_t` and `o_t` to the
   record. At step 0 the true cell `s_0` is the configured sea cell.
2. **Agent input.** Copy the artifact with D replaced by the current prior (the
   artifact's own D at step 0, the predictive prior `next_prior` afterwards) and
   take one observation record with timestamp `start + t * 21600 s`.
3. **Agent step**, inside `run_gnn_inference` with `random_seed = agent_seed + t`:
   - `evidence = A[o_t] . prior`. Zero evidence raises (the sampled cue was
     impossible under the agent's prior; `ClosedLoopInferenceError` keeps the
     sampled history).
   - `run_pymdp_step` runs in strict mode, which validates shapes and
     normalisation and repairs nothing. It builds a pymdp `Agent` with one-step
     policies (`policy_len=1`), E as the policy prior and
     `action_selection="deterministic"`, then runs `infer_states`,
     `infer_policies` and `sample_action`.
   - The recorded posterior is the exact float64 update
     `A[o_t] * prior / evidence`; it must match pymdp's belief within 1e-5 or a
     `RuntimeError` is raised.
   - `next_prior = B[:, :, a_t] @ posterior`, and `free_energy = -log(evidence)`.
4. **Move.** Draw `s_t+1` from `B[:, s_t, a_t]`, the second draw from the same
   `rng`. The world uses the action the agent chose.
5. Set `prior = next_prior` and continue.

After the loop, the whole cue record is replayed through `run_gnn_inference`
with the artifact's own D and `random_seed = agent_seed`. Every action,
posterior and next prior must equal the online value exactly (`np.array_equal`),
otherwise a `RuntimeError` names the step. The replay re-runs the agent on the
recorded cues; it does not resample. The trace that is saved is the replay's.

The agent never sees `s_t`, the world's A and B, or the process seed. By default
the world's A and B are the agent's own (`process_artifact` is `None`), so the
agent's model is correct by construction; [model mismatch](../../../GEO-INFER-ACT/docs/cascadia_model_mismatch.md)
covers a distinct process artifact.

## What is random

- **The world.** Two `rng.choice` draws per step, a cue and a move: 96 draws for
  48 steps. The move drawn after the last cue (step 47) is made and discarded,
  so `true_states` holds 48 cells, not 49.
- **The agent.** Nothing. With `action_selection="deterministic"` the action is
  the argmax of the marginal policy posterior (`jnp.argmax`, which takes the
  lowest index on an exact tie). The `agent_seed` is passed on as the JAX key
  seed `agent_seed + t`, but that key is not read. Checked for this page: process
  seed 7 with agent seed 5 gave the same true cells, cues and actions as agent
  seed 0, and bit-identical posteriors. The seed is recorded (`agent_seed` and
  `trace.random_seed` in `closed_loop.json`) and a stochastic mode would use it.
- **Consequence.** A run is a function of the process seed. The reference run is
  one trajectory; the [retained seed study](10-seed-study.md) shows others.

## The time axis

| Step | Hours | UTC |
| --- | --- | --- |
| 0 | 0 | 2026-10-01 00:00 |
| 1 | 6 | 2026-10-01 06:00 |
| 23 | 138 | 2026-10-06 18:00 |
| 26 | 156 | 2026-10-07 12:00 |
| 47 | 282 | 2026-10-12 18:00 |

Step `t` is `t * 6` hours after the start; `inference_schedule`
(`GEO-INFER-TIME`) requires timezone-aware timestamps spaced by exactly
`step_seconds`. The 48 steps span 282 hours of cues (288 h of simulated time).
`true_states[t]` is the cell when cue `t` is drawn, and action `t` acts between
step `t` and step `t + 1`. "Enters Rowdy Creek at step 23" therefore means the
true cell at step 23 (138 h) is the first natal cell.

## What is recorded

| Where | Per-step content |
| --- | --- |
| `closed_loop.json` | top level `process_seed`, `agent_seed`, `true_states`, `observations`; `trace.steps[t]` has `timestamp`, `observation`, `prior`, `posterior`, `next_prior` (26 numbers each), `action`, `policy_posterior` (4), `free_energy` and `backend` (pymdp's report: negative expected free energy per action, float32 `free_energy`, versions) |
| `diagnostics.json` | `true_state`, `prior_entropy`, `posterior_entropy`, `posterior_true_state`, `map_state`, `free_energy`, `policy_posterior`, `policies` (risk, ambiguity, pragmatic cost, epistemic value, expected free energy and pymdp's score for each action), `log_partition`, `pymdp_identity_gap` |
| `summary.json` | events (`entered_river_step`, `entered_natal_step`, `reached_home_step`), `home_lower_bound_steps`, action counts, light-cone and support checks, `min_decision_margin`, final belief |

`free_energy` is the negative log evidence of the cue under the prior, in nats.
Field-by-field detail is in [08](08-outputs-and-dashboard.md).

## Determinism and float caveats

- Rerunning process seed 7 and agent seed 0 here gave the same true cells,
  cues, actions and bit-identical posteriors as the saved run.
- Beliefs are float64 NumPy. pymdp scores policies in JAX float32, so the
  recorded policy posterior and negative expected free energy are good to about
  1e-7 (the largest gap to the independent float64 recomputation is 5.6e-07
  nats). The action is an argmax, so a different JAX build could change it only
  if two policies were that close. The smallest margin between the two best
  policies in this run is 0.032, at step 23.
- NumPy does not promise that `default_rng` streams are identical across
  releases, so `run_manifest.json` records the Python, pymdp, JAX, jaxlib, h3
  and NumPy versions of each run.
- Nothing else is random: no clock, no environment input.

## Walk-through of the reference run

True cell is the state index of [03](03-river-network-and-h3.md); p(true) is the
posterior mass on it; MAP is the most probable cell.

| Step | Hours | True cell | Cue (habitat, odor) | Action | p(true) | MAP | Free energy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 0 | 0 sea | marine, faint | upstream | 0.947 | 0 | 0.81 |
| 1 | 6 | 1 mouth | estuary, faint | upstream | 0.731 | 1 | 0.95 |
| 8 | 48 | 4 main | creek, strong | upstream | 0.890 | 4 | 5.18 |
| 15 | 90 | 9 main | river, strong | upstream | 0.531 | 9 | 1.71 |
| 18 | 108 | 9 main | river, strong | turn | 0.431 | 10 | 0.72 |
| 20 | 120 | 9 main | river, strong | turn | 0.362 | 10 | 0.71 |
| 22 | 132 | 10 confluence | river, strong | turn | 0.599 | 10 | 0.76 |
| 23 | 138 | 22 Rowdy | river, strong | upstream | 0.147 | 9 | 0.70 |
| 24 | 144 | 23 Rowdy | creek, strong | upstream | 0.301 | 23 | 1.73 |
| 25 | 150 | 24 Rowdy | creek, strong | upstream | 0.255 | 23 | 0.85 |
| 26 | 156 | 25 home | river, strong | upstream | 0.146 | 24 | 1.46 |
| 28 | 168 | 25 home | creek, strong | upstream | 0.532 | 25 | 0.44 |
| 32 | 192 | 25 home | creek, strong | upstream | 0.917 | 25 | 0.42 |
| 47 | 282 | 25 home | creek, faint | upstream | 1.000 | 25 | 2.37 |

**Start (step 0).** The fish is in the sea cell, the agent's prior is 3/4 sea and
1/4 mouth, and the first cue is marine and faint. Its evidence is 57/128 and the
exact posterior is 18/19 on the sea and 1/19 on the mouth. The policy posterior
is (0.113, 0.110, 0.547, 0.229) for (hold, downstream, upstream, turn), so the
agent chooses `upstream`, and the predictive prior for step 1 is 1/2 on the
mouth, 9/19 on the sea and 1/38 on cell 2.

**Entering the river (step 1).** The upstream move succeeded (probability 1/2):
`true_states[1]` is the mouth, the first main-stem cell, so `entered_river_step`
is 1. The agent still gives the sea 0.23 of its belief.

**The climb (steps 2 to 14).** Eight successful moves, at steps 2, 3, 7, 8, 9,
12, 13 and 14, take the fish from the mouth to cell 9; between them it stalls
(each move succeeds with probability 1/2). The cues say little on this
stretch, because cells with the same habitat and odor look alike, so the belief
spreads over neighbouring cells and the posterior entropy climbs to 1.46 nats at
step 13. A rare cue can sharpen it at once. At step 8 the cue is creek and
strong, which has probability 0 in estuary cells (they held 0.64 of the prior)
and 1/64 in river cells 4 to 8, so the belief moves to cell 4 (p(true) 0.890)
and the free energy peaks at 5.18. The habitat cue is correct in 39 of the 48
steps and the odor cue in 41.

**The stall below the confluence (steps 15 to 21).** The fish reaches cell 9, one
cell below the Rowdy confluence, at step 15 and leaves at step 22. In between,
four `upstream` attempts fail (each has probability 1/2) and two `turn` actions
do nothing. Cells 9 and 10 both look like (river, strong), so from step 17 to
step 22 the belief on cell 9 stays between 0.33 and 0.54, on cell 10 between 0.26
and 0.60, and the most probable cell alternates between them.

**The three turns (steps 18, 20, 22).** `turn` is chosen at exactly the three
steps where the belief on the confluence, cell 10, exceeds 0.5 (0.54, 0.59,
0.60); at step 18 its risk is 0.82 against 1.77 for `upstream`. At steps 18 and
20 the fish is in cell 9, which has no side channel, so `turn` leaves it in
place with probability 1. At step 22 the fish is at the confluence and `turn`
moves it into Rowdy Creek with probability 1/2.

**Step 23: in Rowdy Creek, and not aware of it.** The fish is in cell 22, the
first natal cell, so `entered_natal_step` is 23. The cue is river and strong,
which has probability 7/32 in a natal cell (the habitat cue is wrong). The
posterior puts 0.439 on cell 9, 0.398 on cell 10 and 0.147 on cell 22; the mass on all four natal cells
is 0.163. The two best policies are `upstream` (0.403) and `turn` (0.371), the
smallest margin of the run, and `upstream` wins.

**Step 26: home, still unsure.** The fish reaches cell 25, the upper end of
Rowdy Creek, so `reached_home_step` is 26. The cue is again river and strong,
and the posterior has 0.879 on the natal stream but only 0.146 on home, with the
mode at cell 24. "Reaches home" is a statement about the true cell, not about
the agent's belief.

**After arrival (steps 27 to 47).** Home has no upstream cell, so every
`upstream` leaves the fish in place. Its belief on home passes 0.5 at step 28,
0.9 at step 32 and is 0.99998 at step 47. Over the run the agent chose
`upstream` 45 times and `turn` 3 times, never `hold` or `downstream`.

**Why 26 steps for a bound of 13.** The 13-step bound counts moves; each of them
succeeds with probability 1/2 (`upstream_move` and `turn_move`). From the true
start in the sea, the fish needs 14 successful moves, so even an agent that
knew its cell and always chose the useful action would need 14 / (1/2) = 28
steps on average. The reference run made its 14 moves in 26 steps, 12 of them
without a move. This is arithmetic from B, not a measured result; the study in
[10](10-seed-study.md) records the arrivals of eight seeds.

### Reading a short trajectory

A run with N observations has indices 0 through N−1. The selected action
describes a choice at the current observation. Look at the next true state
to see its realized effect. There is no later observation for the last choice.
When a run ends before home is observed, record arrival as censored at the
last observed time. Do not substitute the horizon for the arrival time.

## Inspect a run

```bash
python3 -c "import json; d = json.load(open('cascadia_outputs/homing/closed_loop.json')); print(d['true_states']); print([s['action'] for s in d['trace']['steps']])"
```

prints the 48 true cells and the 48 action indices (0 hold, 1 downstream,
2 upstream, 3 turn). The dashboard ([08](08-outputs-and-dashboard.md)) shows the
same trajectory with a step slider.

## Where this lives

- `GEO-INFER-ACT/src/geo_infer_act/runners/closed_loop.py`: `run_closed_loop`,
  `trace_diagnostics`.
- `GEO-INFER-ACT/src/geo_infer_act/core/gnn_contract.py`: `run_gnn_inference`.
- `GEO-INFER-ACT/src/geo_infer_act/utils/pymdp_adapter.py`: `run_pymdp_step`.
- `GEO-INFER-ACT/examples/cascadia/cascadia_homing.py`: `run`, `analyze`;
  `cascadia_homing.yaml`: the `simulation` block.

## Related

- Previous: [04 The generative model](04-generative-model.md). Next:
  [06 How active inference is used](06-active-inference-in-homeward.md).
- [08 Output files and the results dashboard](08-outputs-and-dashboard.md),
  [09 Verification](09-verification-and-tests.md),
  [10 The retained seed study](10-seed-study.md).
- Reference: [Cascadia river homing](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md),
  [recorded-run diagnostics](../../../GEO-INFER-ACT/docs/cascadia_diagnostics.md).
