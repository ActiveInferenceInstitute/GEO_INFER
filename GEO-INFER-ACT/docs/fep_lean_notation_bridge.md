# FEP_Formal Notation Bridge

## Introduction

This page maps the Active Inference constructs implemented in GEO-INFER-ACT
onto the corresponding topics of the FEP_Formal 2.1.0 (`fep_lean`) catalogue,
a separate repository with 168 Lean 4 topics (`fep-001` through `fep-168`)
in 22 declared families. These include FEP, Active Inference, Bayesian
Mechanics, Information Geometry and Thermodynamics. The source identity is
`96bf714d91c088e79b9dea54af0f9151f70de64f`; each topic retains its own
statement, assumptions and semantic maturity.

The [companion release guide](../../GEO-INFER-INTRA/docs/integration/companion_releases.md)
records the published GNN 5.0.1 and FEP_Formal 2.1.0 identities and the
direction of their pins. New GEO compatibility evidence belongs to the new
GEO source; neither published companion release certifies it.

Current checkout paths and commands use `fep_formal` and `fep-formal`.
The published identity above and this page's retained filename remain unchanged.

The mapping is **documentation-level**: it states correspondence of symbols
and constructs between two independent artifacts. It does not state, and
must never be read as stating, that any GEO-INFER implementation is
verified or proved by FEP_Formal, or that any FEP_Formal proof is
validated by GEO-INFER numerical behavior.

## Evidence boundary

The two repositories are distinct evidence planes, mirroring the evidence
firewall of the FEP_Formal bridge contract at
`fep_formal/docs/design/gnn-bridge/bridge-contract.md` (referenced by prose
path only; cross-repository references are never Markdown links):

- **FEP_Formal is the formalization surface.** Native Lean compilation
  (`fep-formal verify`) establishes that the named theorem body compiles
  without warnings; the catalogue's own semantic-review layer
  (`fep_formal/config/theorem_maturity.yaml`) bounds how far each theorem
  proxy reaches toward its topic label. Neither establishes numerical
  behavior of any implementation.
- **GEO-INFER-ACT is the numerical implementation surface.** Its unit and
  contract tests establish executable behavior of the implemented
  estimators. Neither establishes mathematical proof.
- The mapping below is correspondence of constructs. A correspondence
  row is exactly as strong as its weakest side, and it never promotes a
  Lean proof claim into this module's documentation or a simulation
  statistic into a proved property.

The canonical machine-readable mapping artifact lives in the FEP_Formal
checkout at `fep_formal/specs/geo-infer-notation-bridge/data/notation-map.yaml`
(prose path; it is owned and versioned by the FEP_Formal slice). This page
is the human-readable GEO-INFER-side view of that mapping's machine-checked
core subset: the YAML carries the rows that have landed in the FEP_Formal
slice so far and is not exhaustive of the tables below, which cover the
implemented constructs this module actually uses.

## Notation correspondence

The symbols of [Mathematical Framework](./mathematical_framework.md)
correspond to FEP_Formal constructs as follows:

| ACT symbol | ACT reading | FEP_Formal counterpart |
| --- | --- | --- |
| `q(·)` | Approximate posterior | Approximate posterior law of the variational bound topics (`fep-001`, `fep-002`); posterior kernel reconstruction (`fep-017`) (canonical machine-checked row: fep-090) |
| `p(·)` | Generative model | Generative measures/kernels over the finite and Gaussian carrier families |
| `F` | Variational free energy, `F = complexity − accuracy` | Variational free energy as surprisal plus KL (`fep-002`), the variational upper bound (`fep-001`), surprise/self-information (`fep-011`), KL laws (`fep-014`) |
| `G` | Expected free energy | EFE as pragmatic cost minus epistemic value in `fep-021`; discounted pragmatic cost input (`fep-003`); expected information gain via measure KL (`fep-041`) |
| `γ` | Precision / inverse temperature in `p(π) = σ(−γ·G(π))` | Boltzmann–Gibbs inverse-temperature weighting (`fep-031`); entropy-regularized policy cost (`fep-012`) |
| `π` | Policy (action sequence) | Finite policy set with deterministic argmin layer (`fep-008`) and stochastic softmax layer (`fep-028`); neither covers a habit prior `E(π)` (see the note after the second table) |

## Implemented-construct mapping

| GEO-INFER-ACT construct | Implementation | FEP_Formal formal analogue | FEP literature |
| --- | --- | --- | --- |
| Categorical VFE, `F = complexity − accuracy`, returning `FreeEnergyBreakdown` | [`core/free_energy.py`](../src/geo_infer_act/core/free_energy.py) `FreeEnergyCalculator.compute_categorical_free_energy()` | `fep-001` (variational free energy bound), `fep-002` (variational evidence bound via KL divergence), `fep-011` (surprise and self-information), `fep-014` (KL nonnegativity, identity, chain rule) | Friston 2010; Parr, Pezzulo & Friston 2022 (ch. 4) |
| Gaussian VFE with precision matrices | [`core/free_energy.py`](../src/geo_infer_act/core/free_energy.py) `FreeEnergyCalculator.compute_gaussian_free_energy()` | `fep-002` (evidence bound), `fep-014` (KL laws), with `fep-016` (exact scalar quadratic Laplace kernel) as the finite Gaussian analogue | Parr, Pezzulo & Friston 2022 (ch. 4); Friston 2010 |
| EFE with epistemic/pragmatic (risk/ambiguity) decomposition | [`core/free_energy.py`](../src/geo_infer_act/core/free_energy.py) `FreeEnergyCalculator.compute_expected_free_energy()` | `fep-021` (EFE epistemic–pragmatic balance), `fep-003` (discounted pragmatic cost), `fep-041` (expected information gain via measure KL) | Parr, Pezzulo & Friston 2022 (ch. 5); Da Costa et al. 2020 |
| Policy-level EFE and softmax/deterministic selection, `p(π) = σ(−γ·G(π))` | [`core/policy_selection.py`](../src/geo_infer_act/core/policy_selection.py) `PolicySelector` | `fep-028` (support-aware finite softmax policy), `fep-008` (finite policy objective minimizer), `fep-012` (entropy-regularized policy cost), `fep-031` (finite Boltzmann–Gibbs weights) | Friston, FitzGerald, Rigoli, Schwartenbeck & Pezzulo 2017; Parr, Pezzulo & Friston 2022 (ch. 5) |
| Markov blanket four-block partition with conditional-independence check | [`core/generative_model.py`](../src/geo_infer_act/core/generative_model.py) `MarkovBlanket` | `fep-005` (four-block state partition) and `fep-009` (conditional independence laws) as the exact finite analogues; `fep-017` (posterior kernel reconstruction) for the belief-update side. The correspondence is of the partition and conditional-independence constructs only: `fep-005` deliberately does not identify any block as a learned Markov blanket. Canonical machine-checked row for this symbol: `fep-079`. The canonical yaml additionally anchors `HierarchicalLevel` as `fep-081`, which has no page-level row yet (page-level correspondences pending yaml growth). | Friston 2010; Parr, Pezzulo & Friston 2022 (ch. 3) |
| Precision as inverse covariance / inverse temperature | [`core/free_energy.py`](../src/geo_infer_act/core/free_energy.py) Gaussian precision arguments; `PolicySelector.temperature` | `fep-031` (finite Boltzmann–Gibbs weights: positive exponential weights with an attained Gibbs optimizer), `fep-012` (temperature in the entropy-regularized objective) | Friston 2010 |

## Rows for the Cascadia example constructs

The canonical yaml also anchors three constructs added with the
[Cascadia river homing](cascadia_river_homing.md) example:

| GEO-INFER-ACT construct | Implementation | FEP_Formal counterpart |
| --- | --- | --- |
| Risk as KL divergence of predicted outcomes from `softmax(C)` | `core/efe_decomposition.py` `one_step_policy_terms()` | `fep-014` (KL nonnegativity and zero characterization) |
| Preference law from log-preferences | `core/efe_decomposition.py` `preference_law()` | `fep-031` (finite Boltzmann–Gibbs weights normalize) |
| Deterministic choice of the lowest-EFE one-step policy | `runners/closed_loop.py` `run_closed_loop()` | `fep-008` (a finite nonempty policy set attains a minimum) |

The Cascadia ("Homeward") run does not use that choice rule. Its pymdp `Agent`
selects the most probable action under `q(π) = σ(ln E(π) − γ × G(π))` with a
habit prior `E` and `γ = 1`, so the action taken is not always the minimizer of
`G` and `fep-008` does not describe it. No catalogue row covers a habit prior,
and the Cascadia slice below concerns the exported finite model, not a
GEO-INFER code path. See
[the Homeward guide](../../docs/examples/homeward/06-active-inference-in-homeward.md).

Separately from these catalogue rows, the FEP_Formal slice
`fep_formal/specs/cascadia-geo-act-proof/` (prose path) proves instance-level
theorems about the Cascadia artifact itself, including the exact identity
between risk plus ambiguity and pymdp 1.0.5's score. Those theorems concern
the exported finite model only; they do not verify any GEO-INFER code path.
The retained fixture provenance names historical GEO
`2e20fe2e86d19c1f5dfb6184ae88b5f224731a9c`, and its native receipt uses
Lean 4.34.1. Inclusion in the newer FEP_Formal release preserves those
epochs; it does not renew that proof for a later GEO source or variant.

## Measured gauge example

[Explain one USGS query](../../GEO-INFER-INTRA/docs/examples/gauge_replay.md#explain-one-query)
to inspect the finite Bayes update for a measured day. On 1 October 2023
the selected Smith River report was below threshold. In the
[gauge runner](../src/geo_infer_act/runners/gauge_replay.py), `_simulate`
multiplies the predicted mass of each pattern by its binary likelihood
and normalizes. The report has positive predictive probability.

The [FEP_Formal map](https://github.com/ActiveInferenceInstitute/fep_formal/blob/11137e715795814c9db833af46a1a301457a52ea/specs/geo-infer-notation-bridge/data/notation-map.yaml)
anchors `fep-157` to [MarkovDecisionProcess](../src/geo_infer_act/core/markov_decision_process.py).
The gauge runner implements its own filter. The correspondence concerns
conditioning only. The theorem's identity-transition comparison does
not establish the learned daily transition, the choice of sensor or the
accuracy of a forecast.

## Explicit non-claims

1. No GEO-INFER-ACT implementation is verified, proved or certified by any
   FEP_Formal topic.
2. No FEP_Formal theorem is validated, corroborated or exercised by any
   GEO-INFER-ACT test, simulation or trace.
3. Topic ids above name correspondence of constructs at the granularity of
   the FEP_Formal catalogue's own semantic-review boundaries; each topic's
   assumption scope (see `fep_formal/config/topics.yaml`) bounds the
   correspondence, and several rows deliberately cover only a fragment of
   the ACT behavior (for example, the policy-selection row covers argmin
   and softmax layers, not exploration bonuses or habit priors).
4. Numerical agreement or disagreement between a GEO-INFER trace and a
   FEP_Formal witness is a finding to be reported through the bridge
   contract's certificate mechanism, never averaged away and never
   reclassified as proof or validation on either side.

## Further Reading

- [Mathematical Framework](./mathematical_framework.md) — the ACT-side notation table this page maps from
- [Free Energy Principle](./free_energy_principle.md) — conceptual background
- [GNN and GEO-INFER interchange](./gnn_interchange.md) — the executable artifact-level collaboration with GNN, distinct from this notation mapping
- [References](./references.md) — full citations for the literature above
- `fep_formal/specs/geo-infer-notation-bridge/data/notation-map.yaml` — canonical mapping artifact (in the `fep_formal` checkout, prose path)
- `fep_formal/docs/design/gnn-bridge/bridge-contract.md` — bridge contract including the evidence firewall (in the `fep_formal` checkout, prose path)
