# GNN specification, export and provenance

Homeward writes its model as a plain-text GNN (Generalized Notation Notation) source, has GNN's strict exporter turn that source into a typed JSON artifact, and runs the simulation from the artifact only. Digests, a pinned exporter revision and a freshness check tie the committed files together, so a reader can tell which source, exporter and network produced a run. This page explains each link in that chain and says what it does and does not establish.

None of this verifies the biology. The habitat and odor tables inside the specification are declared assumptions, and nothing in the provenance chain fits or checks them against fish data.

## Where this lives

- [`GEO-INFER-ACT/examples/cascadia/data`](../../../GEO-INFER-ACT/examples/cascadia/data): the five committed fixtures: the GNN source, the state-ID list, the typed-network sidecar, the exported artifact and the export record.
- [`GEO-INFER-ACT/examples/cascadia/cascadia_homing.py`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_homing.py): `render_sources`, `export_with_gnn`, `fixture_problems`, `gnn_pin_report`, `require_pinned_export`, `run`.
- [`GEO-INFER-ACT/src/geo_infer_act/core/gnn_contract.py`](../../../GEO-INFER-ACT/src/geo_infer_act/core/gnn_contract.py): `GNNArtifact`, the artifact schema and its validation.
- [`GEO-INFER-ACT/src/geo_infer_act/core/gnn_spec.py`](../../../GEO-INFER-ACT/src/geo_infer_act/core/gnn_spec.py) and [`GEO-INFER-ACT/src/geo_infer_act/core/gnn_metadata_derivation.py`](../../../GEO-INFER-ACT/src/geo_infer_act/core/gnn_metadata_derivation.py): the specification writer and the optional audit record.
- [`.github/gnn-pair.json`](../../../.github/gnn-pair.json): the pinned GNN revision. [`.github/GNN.md`](../../../.github/GNN.md) describes the CI conformance job.
- Reference: [`GEO-INFER-ACT/docs/gnn_interchange.md`](../../../GEO-INFER-ACT/docs/gnn_interchange.md), [`GEO-INFER-ACT/docs/cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md) and [`GEO-INFER-ACT/docs/fep_lean_notation_bridge.md`](../../../GEO-INFER-ACT/docs/fep_lean_notation_bridge.md).

## Preparing custom exports

The reference check reads the committed model and export record. The three
preset models are available without an exporter checkout. For custom
parameters, run this explicit setup once from the repository root.

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/homeward.py prepare-gnn
```

The installer prepares a checkout at the release named by `.github/gnn-pair.json`
and a separate locked environment under `outputs/homeward-gnn`. It checks
the full revision and a clean working tree. To reuse a compatible checkout,
pass `--gnn-repo` and optionally `--gnn-python` as described in the
[experiment guide](11-extending-and-experiments.md). Keep the tools outside
served output. The browser never installs the exporter. Preserve the source,
domain sidecar and resulting artifact with each experiment.

## Why GNN sits in the loop

The same model could be built directly as NumPy arrays. Homeward goes through GNN for three reasons that the code enforces:

- The model has one human-readable, diffable source. `smith_river_homing.gnn.md` lists every probability as an exact decimal.
- The step that parses that source is not GEO-INFER's. GNN's exporter is a separate program at a pinned revision, so the artifact is not just a copy of GEO-INFER's own arrays. When an export is made, `run` compares the exported matrices with the compiled ones and raises `RuntimeError` if they differ.
- The agent consumes only the artifact. `run_closed_loop` takes a `GNNArtifact`; A, B, C, D and E come from it, not from the Python model object.

The pipeline, left to right:

```text
config + flow lines  ->  typed H3 network  ->  exact model (A B C D E)
        |                                              |
        v                                              v
   network_sha256                        GNN source  +  state_ids  +  domain sidecar
                                                       |
                                       GNN exporter (pinned revision)
                                                       |
                                                       v
                                  artifact gnn-geo-infer/1  +  export record
                                                       |
                                                       v
                                       closed loop, diagnostics, manifest
```

The network and model steps are described in [The river network and its H3 cells](03-river-network-and-h3.md) and [The generative model](04-generative-model.md).

## The GNN source

`smith_river_homing.gnn.md` is 23,374 bytes. It is rendered by `render_sources` from the compiled model, not edited by hand, and a freshness check fails if the committed copy differs from a fresh render. Its sections, in order:

| section | content |
| --- | --- |
| `GNNSection` | `ActInfPOMDP` |
| `GNNVersionAndFlags` | `GNN v1` |
| `ModelName`, `ModelAnnotation` | the model name and a prose description, including that habitat classes, odor levels, movement probabilities and preferences are declared assumptions not fitted to telemetry |
| `StateSpaceBlock` | shapes: A `[12,26]`, B `[26,26,4]`, C `[12]`, D `[26]`, E `[4]`, plus the state, observation, policy, action and time variables |
| `Connections` | the graph `D>s`, `s-A`, `A-o`, `s-B`, `B>u`, `u>s_prime`, `C>G`, `E>π`, `G>π`, `π>u`, `s>s_prime` |
| `InitialParameterization` | the five matrices as nested literals |
| `Equations` | one sentence of prose |
| `Time` | `Dynamic`, `Discrete`, `StepSeconds=21600`, `SpaceKind=h3` |
| `ActInfOntologyAnnotation` | the mapping from letters to ontology terms (for example `E=Habit`) |
| `ModelParameters` | counts, `b_tensor_order: next_state_previous_state_action`, `action_labels`, `h3_resolution: 8`, `observation_labels`, `home_cell`, `sea_cell` |
| `Footer` | a pointer back to the reference page |

Three details are worth knowing when you read it.

- **Exact decimals.** Every probability is a dyadic fraction written as a decimal, such as `0.015625` for 1/64. The common denominators are 64 for A, 4 for B, 4 for D and 8 for E, and a test asserts them. Exact dyadic values are what let the first posterior be 18/19 with evidence 57/128, computed exactly.
- **C is not normalized.** `C` is a vector of log-preferences, `(-2, 1, 2, -2, 1, 2, -2, 1, 2, -2, 1, 4)`, described in the `StateSpaceBlock` as "Log-preferences over observations". The loader does not require it to sum to anything.
- **The B axis order is stated.** `b_tensor_order: next_state_previous_state_action` says B is indexed `[next, previous, action]`. The reference page asks the exporter to reject ambiguous or transposed B axes, and one of the Lean mutants is a transposed B.

The source does not declare a precision parameter `gamma`. The value 1 used in policy scoring is pymdp's default in `Agent`; see [How active inference is used](06-active-inference-in-homeward.md). The `Equations` sentence says that action selection minimizes expected free energy under the habit prior. Strictly, the action is the most probable policy under the habit-weighted posterior, which differs from the EFE minimizer at 35 of 48 steps in the reference run, so read that sentence as shorthand.

## The exported artifact

The exporter writes `smith_river_homing.geo-infer.json`, schema `gnn-geo-infer/1`. Its keys are exactly `schema_version`, `model_type` (`categorical`), `model_name`, `dimensions` (`states`, `observations`, `actions`), `matrices` (`A`, `B`, `C`, `D`, `E`), `space` (`kind`, `state_ids`), `time` (`step_seconds`) and `provenance`.

`GNNArtifact` refuses an artifact unless all of the following hold:

- the key sets are exact, with no extras and no omissions, and the schema version and model type are the supported ones;
- dimensions are positive integers, and the dense entry count `o*s + s*s*u + o + s + u` is at most 1,000,000;
- each matrix is JSON numbers of the declared shape, all finite;
- A, B, D and E are nonnegative and sum to 1 along axis 0 within `1e-8` (C is exempt);
- `state_ids` are unique non-empty strings, one per state; for `space.kind` `h3` each is a canonical H3 cell and all share one resolution;
- `step_seconds` is finite and positive;
- `provenance` has `producer` and a lowercase 64-character `source_sha256`, with at most one optional `metadata_derivation` record;
- the canonical JSON is at most 32 MiB.

The optional `metadata_derivation` record is an audit trail of declarations the exporter found in the source. Only the derived time step is authoritative; the record neither authenticates the source digest nor adds inputs to inference.

Loading an artifact does not import GEO-INFER-TIME. Running `run_gnn_inference` does, because the time schedule comes from there.

## The export record

`smith_river_homing.export.json` records how the committed artifact was made:

| key | meaning |
| --- | --- |
| `producer_module`, `command` | `gnn.export.geo_infer` and the command line, with file names relative to the fixtures folder |
| `gnn_revision`, `gnn_tag`, `gnn_dirty` | the exporter's git commit, the release tag if HEAD is exactly on one, and whether `src`, `pyproject.toml` or `uv.lock` had uncommitted changes |
| `gnn_python`, `gnn_h3` | interpreter and H3 versions in the exporter's own environment |
| `source_sha256` | SHA-256 of the GNN source bytes |
| `artifact_canonical_sha256` | SHA-256 of the artifact's canonical JSON |

The record for the committed fixtures names revision `20989d4af4b57e8afcce95bf1106c8ccf980c253`, tag `v2026.12.12`, and `gnn_dirty` false. The exporter's environment (Python 3.14, its own H3) is deliberately separate from GEO-INFER's; the repository does not import GNN at runtime.

## The pin and what `gnn_pin` compares

`.github/gnn-pair.json` holds schema `gnn-importer-pin/v1`, the GNN repository, a revision, a tag and a recorded date. `gnn_pin_report` builds the `gnn_pin` entry of every run manifest:

```json
{
  "pin_file": ".github/gnn-pair.json",
  "tag": "v2026.12.12",
  "revision": "20989d4af4b57e8afcce95bf1106c8ccf980c253",
  "export_revision": "20989d4af4b57e8afcce95bf1106c8ccf980c253",
  "export_tag": "v2026.12.12",
  "matches": true,
  "problems": []
}
```

`matches` is true only if the pin file reads cleanly, an export record exists, its `gnn_revision` is a 40-character lowercase commit, `gnn_dirty` is recorded as false, that revision equals the pinned one, and the export record's source and canonical artifact digests match the model used in the run. Each reason for false is a sentence in `problems`. A tag difference alone is not a problem, since a checkout between tags is identified by its revision.

The check compares identities. It does not authenticate the GNN source or the exporter, and a record that passes it is not evidence about the model. This is the same limit the reference page states, and the `gnn_provenance` stage of `local_check.py` reports exactly this field.

## Digests

| digest | what it covers | where recorded |
| --- | --- | --- |
| `gnn_source_sha256` | bytes of `smith_river_homing.gnn.md` | export record, domain sidecar, run manifest |
| `artifact_canonical_sha256` | sorted, compact JSON of the artifact (`json.dumps(sort_keys=True, separators=(",", ":"))`) | export record, run manifest |
| `network_sha256` | the typed H3 flow network | domain sidecar, run manifest |
| `config_sha256` | the YAML configuration file | run manifest |
| per-file SHA-256 | each output file | `files` in the run manifest, which lists 13 files and not itself |

A run's manifest and the fixtures can be compared from the shell. After a run into `OUTPUT`:

```bash
D=GEO-INFER-ACT/examples/cascadia/data
sha256sum $D/smith_river_homing.gnn.md
jq -r .gnn_source_sha256 OUTPUT/homing/run_manifest.json
jq -S -c . $D/smith_river_homing.geo-infer.json | tr -d '\n' | sha256sum
jq -r .artifact_canonical_sha256 OUTPUT/homing/run_manifest.json
```

The first pair and the second pair should each agree. In a check for this page, `jq` 1.7 reproduced the recorded canonical digest. A different `jq` may print numbers differently, and then `GNNArtifact.digest` is the authoritative computation.

A digest shows that bytes are unchanged. It does not show that the bytes are right.

## Freshness of the committed fixtures

Every run calls `fixture_problems`, which recompiles the model from the configuration and flow lines and compares it with the committed files. It reports a problem when:

- the source, state-ID list or domain sidecar text differs from the fresh render;
- the artifact is missing;
- the artifact's `source_sha256` is not the digest of the fresh source;
- the artifact's matrices differ from the exact compiled matrices, or its state order or space kind differs;
- the artifact's `step_seconds` differs from the declared step.

Without `--gnn-repo`, any problem stops the run with `Stale Cascadia fixtures`. The manifest records the result as `fixtures_fresh`, and the dashboard shows it as the `fixtures_fresh` check.

## Refreshing the fixtures

Refresh only for a stated model change: a different network selection, a different habitat or odor rule, new probabilities. It is not part of running the example. The refresh needs a clean checkout of the pinned GNN revision and an environment that can run its exporter:

```bash
git -C ../Generalized_Notation_Notation worktree add --detach ../gnn-pinned v2026.12.12
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/cascadia_homing.py \
  --gnn-repo ../gnn-pinned \
  --gnn-python ../Generalized_Notation_Notation/.venv/bin/python \
  --refresh-fixtures
git -C ../Generalized_Notation_Notation worktree remove ../gnn-pinned
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py
```

The commands are the reference page's recipe. The interpreter must belong to a GNN environment that has its `geo-infer` extra (`uv sync --extra geo-infer` in that checkout); the run puts the worktree's `src` first on `PYTHONPATH`, so the interpreter may come from a different GNN checkout than the worktree. Add `--output <directory>` to keep the run files out of the default location.

`--refresh-fixtures` requires `--gnn-repo`, and `--gnn-repo` requires `--gnn-python`. The export runs in a temporary directory first. `require_pinned_export` then refuses to write anything unless the export's revision equals the pin and the checkout was clean, so a refresh from another revision or from edited exporter sources fails before any fixture changes. To move the pin, edit `.github/gnn-pair.json` first and refresh from the new checkout.

Fixtures, digests, the reference events, the dashboard constants, the documentation numbers and the Lean slice fixtures are separate records of the same model. A refresh that changes the model has to update them together; [Verification](09-verification-and-tests.md) lists where the reference constants live, and [Extending Homeward](11-extending-and-experiments.md) walks through the order.

## The Lean plane

A separate repository, called `fep_formal` in some pages and `fep_lean` in others, holds a Lean 4 slice at `specs/cascadia-geo-act-proof/`. These are prose paths in a sibling checkout, not links from this repository. The slice reads byte copies of the fixtures, generates a Lean file with the artifact's tables as exact naturals over their denominators, and compiles it. Among its instance theorems, as the reference page lists them:

- `homing_lower_bound`: no plan of fewer than 13 steps predicts positive mass at home.
- `homing_bound_tight`: a 13-step plan reaches home with positive mass.
- `first_posterior_sea`: the exact posterior on the sea cell after the first observation is 18/19.
- `efe_bridge` and `policy_posterior_bridge`: pymdp's negative expected free energy equals `log Z - (risk + ambiguity)`, and pymdp's policy posterior is the control posterior of risk plus ambiguity.
- `riverStep_h3Adjacent`: every river move joins cells adjacent in the recorded H3 table.

The verification receipt also compiles four deliberately wrong instances, which Lean must reject: transposed B axes, one adjacency edge removed, an arrival bound one step too strong and a wrong posterior.

The scope is narrow. The theorems are about the exported finite model. They say nothing about pymdp's float32 arithmetic, H3 geometry beyond the recorded adjacency table, or real fish. [`fep_lean_notation_bridge.md`](../../../GEO-INFER-ACT/docs/fep_lean_notation_bridge.md) adds explicit non-claims: no GEO-INFER-ACT implementation is verified by any FEP_Formal topic, no FEP_Formal theorem is exercised by any GEO-INFER-ACT test, simulation or trace, and its policy-selection row covers argmin and softmax layers, not exploration bonuses or habit priors. It also says the slice's native receipt names a historical GEO revision (`2e20fe2e86d1...`) and Lean 4.34.1, and that inclusion in a newer FEP_Formal release does not renew the proof for a later GEO source or variant. The dashboard and `local_check.py` read saved files and do not run Lean.

The reference page's own division of ownership applies: GEO-INFER owns the domain and the experiment, GNN owns interchange, `fep_formal` owns the proof instance, and LectureCreate owns frozen teaching editions. A study condition with a changed A or E needs a new named proof instance before it can carry a proof claim, and the slice's refresh command must not be used to overwrite the reference fixture with study conditions.

## What the provenance chain does not establish

- It does not show that the specification is a correct model of salmon homing.
- Matching model digests, revision and cleanliness cannot authenticate the GNN source or exporter.
- It does not show that the pymdp run is correct beyond the identities the run checks.
- It gives no native Lean proof for any condition other than the reference instance.

## Related

- [How active inference is used](06-active-inference-in-homeward.md) for what is done with the artifact's matrices.
- [Output files and the results dashboard](08-outputs-and-dashboard.md) for `run_manifest.json`, `gnn_pin` and the digest checks as the dashboard shows them.
- [Verification](09-verification-and-tests.md) for `test_cascadia_gnn_pin.py` and the other tests around this chain.
- [The generative model](04-generative-model.md) for the matrices in the source.
- Repository reference: [`gnn_interchange.md`](../../../GEO-INFER-ACT/docs/gnn_interchange.md), [`cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`fep_lean_notation_bridge.md`](../../../GEO-INFER-ACT/docs/fep_lean_notation_bridge.md).
