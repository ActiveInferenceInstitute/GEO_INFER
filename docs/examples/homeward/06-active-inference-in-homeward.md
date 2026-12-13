# How active inference is used

Homeward is a small discrete active inference agent. It holds a belief over 26 H3 cells, updates it by exact Bayes after each observation, scores four one-step actions by expected free energy, weights those scores by a habit prior, and takes the most probable action. This page maps each part of that loop to the code that implements it and to the field that records it, states which approximations are involved, and lists what the example does not use.

The habitat and odor rules that feed the model are declared assumptions. Nothing here is fitted to fish telemetry, so the page describes how an inference scheme behaves on a stated model and makes no claim about how real salmon decide.

## Where this lives

- [`GEO-INFER-ACT/src/geo_infer_act/core/gnn_contract.py`](../../../GEO-INFER-ACT/src/geo_infer_act/core/gnn_contract.py): `GNNArtifact`, `run_gnn_inference`; exact posterior, free energy, next prior and the cross-check against pymdp.
- [`GEO-INFER-ACT/src/geo_infer_act/utils/pymdp_adapter.py`](../../../GEO-INFER-ACT/src/geo_infer_act/utils/pymdp_adapter.py): `run_pymdp_step`; the single place pymdp is constructed and called.
- [`GEO-INFER-ACT/src/geo_infer_act/core/efe_decomposition.py`](../../../GEO-INFER-ACT/src/geo_infer_act/core/efe_decomposition.py): `one_step_policy_terms`, `log_partition`, `trace_diagnostics`; float64 recomputation of the expected free energy terms.
- [`GEO-INFER-ACT/src/geo_infer_act/runners/closed_loop.py`](../../../GEO-INFER-ACT/src/geo_infer_act/runners/closed_loop.py): `run_closed_loop`; the observe, infer, act, transition loop and the final replay.
- [`GEO-INFER-ACT/src/geo_infer_act/models/river_homing.py`](../../../GEO-INFER-ACT/src/geo_infer_act/models/river_homing.py): builds A, B, C, D, E from the typed river network.
- [`GEO-INFER-ACT/examples/cascadia/data/smith_river_homing.geo-infer.json`](../../../GEO-INFER-ACT/examples/cascadia/data/smith_river_homing.geo-infer.json): the committed model the example below loads.
- Reference: [`GEO-INFER-ACT/docs/cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md) and [`GEO-INFER-ACT/docs/cascadia_diagnostics.md`](../../../GEO-INFER-ACT/docs/cascadia_diagnostics.md).

## Active inference as used here

An active inference agent keeps a belief over hidden states, explains observations by that belief, and chooses actions whose predicted outcomes it expects to be both preferred and informative. Homeward uses the discrete, one-factor, one-step form of that scheme:

```text
hidden state    s      one of 26 H3 cells (the fish's true position)
observation     o      one of 12 symbols: habitat (4) x odor (3)
action          a      hold, downstream, upstream, turn
likelihood      A[o,s] probability of o given s
transition      B[s',s,a]
preference      C[o]   log-preference over outcomes (never normalized)
initial prior   D[s]   sea 3/4, outlet 1/4
habit prior     E[a]   (1/8, 1/8, 1/2, 1/4) over (hold, downstream, upstream, turn)
```

The agent does not see its cell. It sees one symbol per step, the process samples that symbol from `A[:, true_state]`, and the agent has to infer where it is. The matrices and their construction are described in [The generative model](04-generative-model.md); the loop around them is in [The closed simulation loop](05-simulation-loop.md). This page follows one agent step.

One step has five parts:

```text
1. perceive    q(s)  = A[o,s] prior(s) / p(o)           p(o) = sum_s A[o,s] prior(s)
2. score       for each action a: q(s'|a) = B[:,:,a] q(s),  q(o|a) = A q(s'|a)
               EFE(a) = KL[q(o|a) || softmax(C)] + sum_s' q(s'|a) H[A[:,s']]
3. weight      q(pi) = softmax(gamma * (log Z - EFE(a)) + ln E),   gamma = 1
4. act         a* = argmax q(pi)
5. predict     next prior = B[:,:,a*] q(s)
```

Here `log Z = ln sum_o exp C(o)` is the log partition of the preferences. The process then moves the true state with `B[:, s, a*]`, and the next step starts from the predicted prior.

## Perception: the belief update

The belief update is exact Bayes. Each step the contract computes `evidence = A[obs] @ prior`, refuses to continue if the evidence is zero, and forms `posterior = A[obs] * prior / evidence` in float64. This posterior is the one stored, displayed, and propagated to the next prior.

pymdp is called with the same inputs and returns its own posterior. For one hidden factor, pymdp's fixed-point inference reduces to a single softmax of log likelihood plus log prior, which is the same Bayes update, so the number of fixed-point iterations does not matter. The contract compares the two with `np.allclose(atol=1e-5, rtol=1e-5)` and raises `RuntimeError` if they disagree. pymdp therefore acts as an independent implementation that the exact result has to match, not as the source of the belief.

Cells that cannot emit the observed symbol, or that lie outside the prior's reach, get exactly zero posterior in float64. That is what the `light_cone` and `posterior_support` checks rely on (see [Verification](09-verification-and-tests.md)).

## Free energy: which number is displayed

The `free_energy` recorded for each step is `-ln(evidence)`, computed by the contract from the exact evidence. With an exact posterior, variational free energy equals negative log evidence, so this is the surprise of the observation under the agent's predictive prior. At step 0 the evidence is 57/128, so `free_energy = -ln(57/128) = 0.808979`.

pymdp also reports a variational free energy, stored as `backend.free_energy` in each step record. It is computed in float32 and differs from the displayed value by at most 5.3e-7 over the reference run (step 0: 0.80897892 against 0.808978996). The dashboard and diagnostics use the contract's value.

Free energy is large when the observation was unexpected and small when it was predicted. Over the reference run it ranges from 0.4212 to 5.1758 with mean 1.1323. It measures the fit of belief to observation at one step. It does not measure progress toward home.

## Policies: four one-step actions

A policy here is a single action. pymdp is configured with `policy_len=1`, which gives four policies of shape `(4, 1, 1)`: hold, downstream, upstream and turn. There is no search over sequences. The agent is myopic: it asks what each action would do to its beliefs and outcomes one step ahead and does not plan around the confluence or toward the natal creek.

The reference run reaches home with this myopic scheme, but only with both the habit prior and an informative odor cue: the retained [seed study](10-seed-study.md) removes either one and gets 0 arrivals in 8 seeds. How the habitat and odor tables create the cues is covered in [The river network and its H3 cells](03-river-network-and-h3.md).

## Expected free energy

For each action the agent predicts the next state belief and the outcome it would see:

```text
q(s'|a) = B[:,:,a] q(s)          predicted state
q(o|a)  = A q(s'|a)              predicted outcome
```

and scores the action by expected free energy in two equivalent forms, both computed in `one_step_policy_terms`:

```text
risk       = KL[ q(o|a) || softmax(C) ]
ambiguity  = sum_s' q(s'|a) H[ A[:,s'] ]
EFE        = risk + ambiguity

pragmatic cost  = - sum_o q(o|a) ln softmax(C)(o)           (cross-entropy, includes log Z)
epistemic value = H[ q(o|a) ] - ambiguity                   (information gain about the state)
EFE             = pragmatic cost - epistemic value
```

Risk asks how far predicted outcomes are from preferred ones. Ambiguity asks how noisy the cue will be in the states the action leads to. The second form splits the same number into the cost of unwanted outcomes and the value of learning. Lower EFE is better.

pymdp reports the negative of a shifted quantity. Its `neg_efe` is `utility + information gain`, where `utility = sum_o q(o|a) C(o)` uses the raw log-preferences. The relation to the terms above is exact:

```text
neg_efe = utility + epistemic value = log Z - EFE
utility = log Z - pragmatic cost
```

`log_partition(C)` for the reference preferences is 4.4793777618810395. Because C is never normalized, `log Z` is the constant that connects pymdp's `neg_efe` to the normalized EFE shown in the diagnostics. The example below asserts each of these identities.

### What the preferences encode

`C = (-2, 1, 2,  -2, 1, 2,  -2, 1, 2,  -2, 1, 4)` over the 12 outcomes, ordered habitat by odor. Within each habitat the odor preference is none -2, faint 1, strong 2, and the outcome creek with strong odor, which stands for home, is 4. These are declared preferences. They say the agent would rather smell its natal water than not, and would most like to be at home.

## The habit prior and the policy posterior

The habit prior `E = (1/8, 1/8, 1/2, 1/4)` is a prior over actions that does not depend on the state or the outcome. pymdp's policy posterior combines it with the expected free energy:

```text
q(pi) = softmax( gamma * neg_efe(pi) + ln E(pi) ),   gamma = 1
```

Two details matter when reading the numbers. First, `gamma` is pymdp's `Agent` default of 1.0. The inductive policy-posterior function in pymdp documents a default of 16.0, but `Agent` passes its own `gamma`, so 16 is not used. Second, E enters as a log prior and shifts the logits by `ln E`, which is why the habit can outweigh small EFE differences.

### The habit prior can override the EFE minimum

Because the action is the most probable policy under `q(pi)`, it is not always the action with the lowest EFE. In the reference run the chosen action differs from the EFE minimizer at 35 of 48 steps. How large the disagreement is varies:

- 10 steps differ by more than 0.1 nat (steps 1, 2, 8, 9, 10, 17, 19, 21, 23, 24; the largest gap is 0.61 nat at step 23).
- 3 steps differ by between 0.01 and 0.1 nat (steps 11, 25, 26).
- 22 steps differ by 0.01 nat or less (steps 3 and 27 to 47). At step 3 downstream (EFE 3.5275) and upstream (3.5305) are nearly tied, and the habit favours upstream. From step 26 the true state is the home cell, and from step 27 the four EFE values lie within 6e-3 nat of each other (within 2e-3 from step 28), so the habit decides.

At step 47 the four EFE values differ by 7e-8 nat, so the policy posterior is E to within float32 precision: (0.125, 0.125, 0.5, 0.25).

Compare actions using the stored scores before rounding. In the reference
trace the chosen action is a minimum at 13 of 48 steps. Rounding can make
different scores look equal. At step 32, downstream has the lowest recorded
expected free energy, while upstream has the highest policy probability.
Inspect both columns in Journey. The action follows the policy probabilities.

The three `turn` steps (18, 20 and 22) show the opposite case. There the utility advantage of turning over going upstream is 1.271, 1.413 and 1.442 nats, which exceeds the habit's `ln 2 = 0.693` advantage for upstream over turn, so the EFE preference wins. A flat habit changes these outcomes; the retained [seed study](10-seed-study.md) runs that comparison.

## Action selection

pymdp is configured with `action_selection="deterministic"` and `sampling_mode="marginal"`. The action is the argmax of the marginal policy posterior over actions. The random key passed to pymdp is ignored in this mode, so the agent seed has no effect on the agent's choices: running a full 48-step trajectory with `agent_seed=99` instead of 0 gives identical true states, observations, actions and policy posteriors. `run_gnn_inference` never passes `action_selection`, so stochastic selection cannot be switched on from Homeward.

Ties go to the first maximum. The smallest decision margin in the reference run (probability of the chosen action minus the runner-up) is 0.0322, at step 23, so no step is decided by a tie.

Randomness enters the loop in one place: the process RNG, seeded by `process_seed`, samples the observation from `A[:, true_state]` and the next state from `B[:, s, a]`. The starting true state is not random; `run_closed_loop` takes it as an explicit `initial_state` argument, which overrides the process D. Changing the process seed changes the observations and can change the trajectory. Changing the agent seed does not.

## Cross-check the live calculation

Start at step 0 in **Model → Belief update** and inspect cell 0. Read the
three lines of arithmetic below against the displayed cell weights. At step
8, switch between cells 3 and 4. The cell with the largest prior probability
can differ from the one with the largest posterior probability.

In **Policy scores** at step 26, compare the minimum G with the largest
habit-weighted probability. At step 32 repeat the comparison. In **Next
move**, change the preview to hold. The recorded next prior belongs only
to the chosen action. To compare movement laws directly, open the blocked
example from the full setup. At step 0, given sea, upstream stays at sea
with probability 1/2 under the agent and 1 under the environment. The
agent’s averaged next sea probability is 9/19 because its posterior gives
the sea 18/19 and the other possible cell does not move to sea under this
action.

## Worked example: step 0

The reference run starts with the true state at the sea cell. The agent does not know that; its prior is D, sea 3/4 and outlet 1/4. The first observation is symbol 1, marine habitat with faint odor.

- Evidence `p(o) = 57/128`. Posterior: 18/19 on the sea cell `88281c3663fffff`, 1/19 on the outlet cell `88281c3667fffff`, zero elsewhere. Free energy 0.808979.
- Prior entropy 0.5623 nats; posterior entropy 0.2062 nats.

| action | risk | ambiguity | EFE | utility | epistemic value | ln E | q(pi) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hold | 2.38118 | 1.30480 | 3.68598 | 0.75000 | 0.04340 | -2.0794 | 0.11327 |
| downstream | 2.41261 | 1.30024 | 3.71285 | 0.75000 | 0.01653 | -2.0794 | 0.11027 |
| upstream | 2.10815 | 1.38916 | 3.49731 | 0.75000 | 0.23207 | -0.6931 | 0.54717 |
| turn | 2.36684 | 1.30708 | 3.67392 | 0.75000 | 0.05546 | -1.3863 | 0.22929 |

Reading the table:

- Every action predicts marine outcomes, so the utility is the same 0.75 for all four. The pragmatic cost is therefore also the same, 3.72938. The EFE ordering at this step comes entirely from epistemic value.
- Upstream has the lowest EFE and the highest epistemic value (0.232 against 0.017 to 0.055). Its predicted state belief is spread over three cells (sea 0.474, outlet 0.500, the cell above the outlet 0.026), where the other actions keep at least 0.947 on the sea cell. Its predicted outcomes are therefore the most spread across habitats (marine 0.42, estuary 0.51, river 0.07, against marine 0.73, estuary 0.27, river 0.005 for hold), which is what a larger epistemic value means here.
- With the habit prior left out, the same scores give `q(pi) = (0.238, 0.232, 0.288, 0.241)`, a nearly flat choice. With E included the posterior is `(0.113, 0.110, 0.547, 0.229)`. The habit concentrates a weak EFE preference into a clear one.
- The action is upstream (index 2). The next prior is `B[:,:,2] @ posterior`.

The identity gap at this step (pymdp's float32 `neg_efe` against the float64 recomputation) is 1.345e-7.

## Change only the first cue

Imagine the fish sensed **estuary water with faint odor**. Keep the sea
and outlet priors. On the reference open **Model → Try a cue** at step 0
and select cue 4. The two contributions to the evidence are equal.

| Cell | Prior | Likelihood A[4, cell] | Product | Posterior |
| --- | ---: | ---: | ---: | ---: |
| Sea (0) | 3/4 | 3/16 | 9/64 | 1/2 |
| Outlet (1) | 1/4 | 9/16 | 9/64 | 1/2 |

The evidence is `9/32`. The outlet was three times less probable initially
and the cue is three times as likely there. They now tie. Entropy rises
to `ln 2` and variational free energy is `−ln(9/32)`, about 1.2685 nats.
That answers how surprising this observation was. Expected free energy
scores *future* observations under each action. The habit weights E also
affect which action leads. Upstream still leads here.

Now try cue 9 at the same step. Every cell with positive prior gives that
cue zero probability. There is no conditional belief to normalize.
At step 26, cue 6 does have support. It changes the leading action from
upstream to downstream. This calculation stops before any simulated move.

## Runnable example

The two blocks below run in sequence. The first loads the committed GNN artifact and checks the belief update at step 0. The second recomputes expected free energy in float64, rebuilds the policy posterior from `softmax(gamma * neg_efe + ln E)`, and checks the action, the agent-seed invariance and the next prior. It reads committed data only, writes nothing, and runs in a few seconds.

```python
import importlib.util
import math
from pathlib import Path

import numpy as np

from geo_infer_act.core.efe_decomposition import log_partition, one_step_policy_terms
from geo_infer_act.core.gnn_contract import GNNArtifact, run_gnn_inference

# Load the committed GNN artifact from the package location, not the working directory.
package = Path(importlib.util.find_spec("geo_infer_act").origin).resolve()
fixtures = package.parents[2] / "examples" / "cascadia" / "data"
artifact = GNNArtifact.load(fixtures / "smith_river_homing.geo-infer.json")
matrices = {name: np.asarray(table) for name, table in artifact.to_dict()["matrices"].items()}
A, B, C, D, E = (matrices[name] for name in "ABCDE")
assert A.shape == (12, 26) and B.shape == (26, 26, 4) and C.shape == (12,)
assert D.shape == (26,) and np.allclose(E, [1 / 8, 1 / 8, 1 / 2, 1 / 4])

# One agent step at the reference run's first observation: habitat marine, odor faint.
OBSERVATION = 1
record = [{"timestamp": "2026-10-01T00:00:00+00:00", "observation": OBSERVATION}]
step = run_gnn_inference(artifact, record, random_seed=0)["steps"][0]

# 1. Belief update: exact Bayes, and the displayed free energy is -log evidence.
evidence = float(A[OBSERVATION] @ D)
posterior = A[OBSERVATION] * D / evidence
assert math.isclose(evidence, 57 / 128)
assert np.allclose(step["posterior"], posterior, atol=1e-12)
assert math.isclose(step["free_energy"], -math.log(57 / 128), rel_tol=1e-12)
assert sorted(np.round(posterior[posterior > 0], 6)) == [round(1 / 19, 6), round(18 / 19, 6)]
```

```python
# 2. Expected free energy per one-step policy: risk + ambiguity, recomputed in float64.
terms = one_step_policy_terms(posterior, A, B, C)
log_z = log_partition(C)
reported = np.asarray(step["backend"]["negative_expected_free_energy"])
for term in terms:
    utility = log_z - term.pragmatic_cost  # sum_o q(o|a) C(o)
    assert math.isclose(term.pymdp_neg_efe, utility + term.epistemic_value)
    assert math.isclose(term.expected_free_energy, term.risk + term.ambiguity)
    assert math.isclose(term.expected_free_energy, log_z - term.pymdp_neg_efe)
assert np.max(np.abs(reported - [t.pymdp_neg_efe for t in terms])) < 1e-5  # float32 vs float64

# 3. Policy posterior: softmax(gamma * (-EFE) + log E) with pymdp's default gamma = 1.
neg_efe = np.array([-t.expected_free_energy + log_z for t in terms])
logits = 1.0 * neg_efe + np.log(E)
policy_posterior = np.exp(logits - logits.max()) / np.exp(logits - logits.max()).sum()
assert np.allclose(step["policy_posterior"], policy_posterior, atol=1e-6)

# 4. The action is the argmax (deterministic), so the agent seed cannot change it.
other = run_gnn_inference(artifact, record, random_seed=12345)["steps"][0]
assert step["action"] == other["action"] == int(np.argmax(policy_posterior)) == 2  # upstream
assert step["policy_posterior"] == other["policy_posterior"]

# 5. The next prior is the chosen action's transition applied to the posterior.
assert np.allclose(step["next_prior"], B[:, :, step["action"]] @ posterior, atol=1e-12)
print("policy posterior", np.round(policy_posterior, 4), "action", step["action"])
```

The run prints `policy posterior [0.1133 0.1103 0.5472 0.2293] action 2`. To see the same quantities for every step of a full run, read `diagnostics.json` (see [Output files and the results dashboard](08-outputs-and-dashboard.md)).

## Symbol, code and output

| concept | symbol | code | recorded in | where the dashboard shows it |
| --- | --- | --- | --- | --- |
| observation | `o` | `run_closed_loop` samples `A[:, s]` | `closed_loop.json` `steps[].observation` | Series table, "Cue" column |
| predictive prior | `prior` | `D` at step 0, then previous `next_prior` | `steps[].prior` | Map, "Prior" belief option |
| evidence | `p(o)` | `run_gnn_inference` | not stored; `exp(-free_energy)` | not shown |
| posterior | `q(s)` | `A[o]*prior/evidence`, float64 | `steps[].posterior` | Map, "Posterior" belief option; Series panel "Posterior mass" |
| free energy | `F = -ln p(o)` | contract value | `steps[].free_energy` | Series panel "Free energy and belief entropy" |
| pymdp free energy | float32 VFE | `run_pymdp_step` | `steps[].backend.free_energy` | not shown |
| risk, ambiguity, EFE | `G` | `one_step_policy_terms` | `diagnostics.json` `policies[]` | Map readout table "One-step policies at this step"; Series panel on the chosen action's risk and ambiguity |
| pymdp `neg_efe` | `log Z - G` | `agent.infer_policies` | `backend.negative_expected_free_energy`; `diagnostics.json` `pymdp_neg_efe` | Checks, `identity_gap` row |
| policy posterior | `q(pi)` | softmax with `ln E` | `steps[].policy_posterior` | Map readout table, probability column |
| action | `a*` | argmax of `q(pi)` | `steps[].action`, `backend.selected_action_index` | Series panel "Chosen action" |
| next prior | `B q(s)` | contract, not pymdp | `steps[].next_prior` | Map, "Prior" belief option at the next step |
| identity gap | max difference | `trace_diagnostics` | `diagnostics.json` `pymdp_identity_gap` | Checks |

The dashboard column names panels and sections by their titles. The section "How the fish decides, one step at a time" draws the same loop as six boxes (cell, cue, belief update, scoring, weighing by the habit prior, action) with a numbered explanation; the recorded fields are the authoritative values.

## What pymdp computes and what is recomputed

| quantity | pymdp | recomputed in this repository |
| --- | --- | --- |
| posterior | float32 fixed-point update | float64 exact Bayes; pymdp checked against it |
| free energy | float32 VFE, stored as `backend.free_energy` | `-ln(evidence)`, displayed |
| `neg_efe` | float32, at pymdp's posterior | float64 at the exact posterior (`policies[].pymdp_neg_efe`) |
| EFE terms | not exposed | risk, ambiguity, pragmatic cost, epistemic value |
| policy posterior | `softmax(gamma * neg_efe + ln E)` in float32 | not recomputed per step; one step in the example above |
| action | argmax of the marginal over actions | read back, not recomputed |
| next prior | not computed | `B[:,:,a] @ posterior`, float64 |

## Approximations and checks

- **Float32 in pymdp.** pymdp runs in JAX float32. The belief that drives the loop is the float64 exact posterior, not pymdp's. The roughly 1e-7 differences against pymdp are float32 arithmetic.
- **Zero probabilities.** pymdp clips the log of zero at machine epsilon (2.2e-16). In a scratch inspection of pymdp's posterior, cells with structural zero probability held about 1e-16 of mass in total, so the 1e-7 gap does not come from this floor.
- **Identity gap.** `neg_efe` as reported by pymdp is evaluated at pymdp's float32 posterior. The diagnostics recompute it in float64 at the exact posterior. The largest difference over the reference run is 5.599e-7 at step 34, against a limit of 1e-5.
- **Policy posterior not checked per step.** The run's checks cover the `neg_efe` identity, the posterior and the free energy. No Python test recomputes `softmax(gamma * neg_efe + ln E)` across a run; the example above checks it for one step. The Lean slice cited by the reference page states a policy-posterior bridge for the exported finite model (see [GNN specification, export and provenance](07-gnn-and-provenance.md)).
- **Final replay.** After the loop, the whole observation record is replayed through `run_gnn_inference` with the agent seed. Every action, posterior and next prior must be reproduced exactly or `run_closed_loop` raises `RuntimeError`. This ties the stored record to the contract rather than to pymdp's internal state.

## What this example does not use

- No learning. The matrices A, B, C, D and E are fixed; pymdp's `learn_*` options are off and no Dirichlet counts are kept.
- No deep planning. `policy_len=1`, so there is no tree search and no sequence of actions is scored.
- No hierarchy and no factorization. There is one hidden factor and one modality.
- No inductive inference and no parameter information gain.
- No stochastic action selection and no precision learning. `gamma` stays at 1.
- No fit to data. The habitat, odor and habit tables are declared assumptions.
- No model mismatch in the reference run. The process uses the same A and B as the agent. A mismatched process is available through the optional `process_artifact`; see [`cascadia_model_mismatch.md`](../../../GEO-INFER-ACT/docs/cascadia_model_mismatch.md).

These are choices that keep the example small enough to check exactly. Variations that change them are discussed, as ideas and not as results, in [Extending Homeward](11-extending-and-experiments.md).

## Related

- [The generative model](04-generative-model.md) and [The closed simulation loop](05-simulation-loop.md) for the matrices and the loop around this step.
- [GNN specification, export and provenance](07-gnn-and-provenance.md) for how the artifact the example loads is produced.
- [Output files and the results dashboard](08-outputs-and-dashboard.md) and [Verification](09-verification-and-tests.md) for the records and checks named above.
- [The retained seed study](10-seed-study.md) for the habit and odor ablations.
- [Glossary, FAQ and references](12-glossary-faq-references.md) for terms and sources.
- Repository reference: [`cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`cascadia_diagnostics.md`](../../../GEO-INFER-ACT/docs/cascadia_diagnostics.md), [`mathematical_framework.md`](../../../GEO-INFER-ACT/docs/mathematical_framework.md).
