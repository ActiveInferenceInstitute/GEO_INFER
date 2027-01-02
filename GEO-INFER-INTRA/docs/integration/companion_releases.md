# GEO-INFER companion compatibility

The original release identities below connect published
[GEO-INFER 0.4.0](https://github.com/ActiveInferenceInstitute/GEO_INFER/releases/tag/v0.4.0)
to published GNN 5.0.1 and FEP_Formal 2.1.0. GEO's released source is
`71ce1f77418c6f8c6edc8f83c7682c8eab207e01`, tree
`46a4febd0a5a794c275afc5f74f4412bca8885b4`, annotated tag object
`891d4bb6774c31028891180d4dc1d0a90a28f127`. These identities and pins do
not qualify subsequent source, numerical behavior, manuscript output or
hosted results; later changes require their own acceptance.

GEO-INFER 0.5.0 is a licensing release (AGPL-3.0-only). Its manifest
`target_version` is `0.5.0` and it carries the same published companion
identities forward (GNN 5.0.1, FEP_Formal 2.1.0); the 0.4.0 source identities
above remain the published 0.4.0 record.

GEO-INFER 0.5.1 is a dependency release (NumPy 2 support for GEO-INFER-BAYES).
Its manifest `target_version` is `0.5.1` and it carries the same published
companion identities forward (GNN 5.0.1, FEP_Formal 2.1.0).

| Project | Published tag | Exact source commit | Exact annotated tag object | Automatic source DOI |
| --- | --- | --- | --- | --- |
| GNN | `v5.0.1` | `e54813b4197df36f7ae0054d5e79f3ad2d5db0ff` | `35e71d1a6f109f6e0d08fda2acd5a94376482cf4` | [10.5281/zenodo.23631909](https://doi.org/10.5281/zenodo.23631909) |
| FEP_Formal | `v2.1.0` | `96bf714d91c088e79b9dea54af0f9151f70de64f` | `6bc61ffa58428190055245781328820c7c86abac` | [10.5281/zenodo.23631895](https://doi.org/10.5281/zenodo.23631895) |

The published release pages are [GNN 5.0.1](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/releases/tag/v5.0.1)
and [FEP_Formal 2.1.0](https://github.com/ActiveInferenceInstitute/fep_formal/releases/tag/v2.1.0).

The DOI links identify automatic software source archives. Verifying the
public metadata, downloaded source bytes, separate distribution assets and
manuscript publication remains a separate release procedure. The offline
identity check performs no network requests or DOI resolution.

## Current Git identities

The original tag objects above are historical. On 2027-01-01 the public
repositories advertised different objects with the same source trees.
The v2 manifest pins the following exact current identities and keeps the
three original commit IDs in `historical_revisions`.

| Source | Current commit | Current annotated tag object |
| --- | --- | --- |
| GNN v5.0.1 | `74c7c537a2ca92cddfaa71dd2e1241541b116bcf` | `5c825dcc3d738f28587a5f18ec5a62a5684fd88e` |
| FEP_Formal v2.1.0 | `11137e715795814c9db833af46a1a301457a52ea` | `e5af790522ae855214df67cf1774655a6bc4e5a4` |
| GEO baseline | `b56cb12b3cfbaca3561089244afc8828f6d88c21` | No tag required |

The source check reads all six commit objects, requires identical Git tree
IDs within each pair, verifies the current tags and checks ancestry against
the current GEO baseline. It still checks GNN's embedded pins against the
historical commits. These comparisons establish identical tracked content.
They cannot establish the cause of a history change, authenticate a tag
or transfer a DOI or proof receipt to a different commit.

## Check model annotations and formal references

The [Smith River model](../../../GEO-INFER-ACT/examples/cascadia/data/smith_river_homing.gnn.md)
declares GNN labels in its `ActInfOntologyAnnotation` section. The companion
checks produce two receipts alongside the separate
[numerical interchange evidence](../../../GEO-INFER-TEST/docs/gate.md#gnn-companion-conformance).

- **`ontology.json`** checks that Smith River's annotations match ACT's
  renderer defaults and that the declared bindings and identifier counts
  agree with the vocabulary bundled by the paired GNN checkout. Each row
  records the label, resolution status, canonical term name and identifier.
  For example, `B=TransitionMatrix` resolves to `term-transition`. At GNN
  `v2026.12.12`, the bundled ontology revision `ad808b12` resolves B, G, s, o,
  u and t. A, C, D, E, s_prime and π are declared but unresolved and retain
  null term names and identifiers. The receipt covers these Smith River
  annotations. The [three-gauge USGS replay](../examples/gauge_replay.md)
  uses factored JSON and discusses vocabulary and scoped roles through
  manual interpretation.
- **`notation.json`** records the digests of FEP_Formal's
  [notation map](https://github.com/ActiveInferenceInstitute/fep_formal/blob/11137e715795814c9db833af46a1a301457a52ea/specs/geo-infer-notation-bridge/data/notation-map.yaml)
  and [theorem maturity registry](https://github.com/ActiveInferenceInstitute/fep_formal/blob/11137e715795814c9db833af46a1a301457a52ea/config/theorem_maturity.yaml)
  in `map_sha256` and `maturity_sha256`. It checks each mapped topic and
  theorem against that registry and resolves a unique top-level Python
  declaration in the recorded GEO revision. Each row includes the registry
  role (`primary`, `supporting`, or `boundary`) and disposition. The
  published map contains 18 `formalized` topics, one `conditional_proxy`
  (`fep-079`) and one `structural_proxy` (`fep-081`). These are registry
  classifications. The check runs no Lean proofs and establishes no
  equivalence between the theorem and the Python implementation. The
  `fep-014` row describes the KL risk construct and cites historical
  `pymdp` 1.0.4. GEO's ACT runtime currently pins
  `inferactively-pymdp==1.0.5`.

For numerical replay, choose the [categorical or Gaussian contract](../../../GEO-INFER-ACT/docs/gnn_interchange.md)
or the [factored contract](../../../GEO-INFER-ACT/docs/gnn_factored_interchange.md).
Axis order and probability tables come from these contracts. The
[Cascadia workflow](../../../GEO-INFER-ACT/docs/cascadia_workflow.md)
describes how to reproduce the Smith River run.

Use the GNN interpreter for the shared parser and resolver and the GEO
interpreter with PyYAML for the FEP sources. Run from the clean GEO root
with clean checkouts at the **interchange** GNN and **published** FEP
revisions. Write local receipts outside the checkouts so their source
identities stay clean.

```bash
gnn=/absolute/path/to/paired/Generalized_Notation_Notation
fep=/absolute/path/to/published/fep_formal
receipts=$(mktemp -d)
PYTHONPATH=GEO-INFER-TEST/src "$gnn/.venv/bin/python" -B -m geo_infer_test.companion_links --gnn-root "$gnn" > "$receipts/ontology.json"
PYTHONPATH=GEO-INFER-TEST/src .venv/bin/python -B -m geo_infer_test.companion_links --fep-root "$fep" > "$receipts/notation.json"
jq '.annotations.B, .counts' "$receipts/ontology.json"
jq '.anchors[] | select(.topic == "fep-079" or .topic == "fep-081")' "$receipts/notation.json"
```

In CI, download `ontology.json` from paired interchange and `notation.json`
from the companion identity job. If an anchor or registry entry changes,
review the corresponding FEP row before advancing the published manifest.

### Check the Smith River model behind both receipts

From the same GEO root, compare the ontology receipt with the retained
GNN export. This reads the original Markdown bytes and uses ACT's
canonical digest for the numerical artifact. A file hash of the exported
JSON would also include its formatting.

```bash
uv run --frozen --no-sync python - "$receipts/ontology.json" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

from geo_infer_act.core.gnn_contract import GNNArtifact

root = Path("GEO-INFER-ACT/examples/cascadia/data")
receipt = json.loads(Path(sys.argv[1]).read_bytes())
record = json.loads((root / "smith_river_homing.export.json").read_bytes())
model = GNNArtifact.load(root / "smith_river_homing.geo-infer.json")
digest = hashlib.sha256((root / "smith_river_homing.gnn.md").read_bytes()).hexdigest()
if not (digest == receipt["model_sha256"] == record["source_sha256"]
        == model.to_dict()["provenance"]["source_sha256"]):
    raise SystemExit("Smith River source mismatch")
if receipt["source"]["gnn"]["revision"] != record["gnn_revision"]:
    raise SystemExit("GNN revision mismatch")
if model.digest != record["artifact_canonical_sha256"]:
    raise SystemExit("Canonical export mismatch")
print("Smith River source", digest)
print("GNN revision", record["gnn_revision"])
print("Canonical export", model.digest)
PY
```

A match ties the annotation lookup to the same source bytes and GNN
revision as the export record. It leaves unresolved labels unresolved.
The [Cascadia workflow](../../../GEO-INFER-ACT/docs/cascadia_workflow.md)
covers the numerical replay. For a separate model built from measured
discharge, [inspect a USGS query](../examples/gauge_replay.md#explain-one-query).
That example uses a factored export and has no Smith River homing annotations.

## Direction of the pins

The manifest records the published release identities above: GEO 0.4.0 was
released with GNN 5.0.1 and FEP_Formal 2.1.0, and that GNN release's own
`.github/fep-lean-pair.json` selects the exact FEP_Formal source above. GNN
5.0.1's own GEO pin remains the accepted historical GEO commit
`21b65a26dd15288d6e578baef86a8bcfd6a7b5db`. A new GEO candidate must retain
the corresponding current baseline as an ancestor and obtain its own paired interchange evidence.
GNN's already published tag does not pin a later GEO release.

GEO's `.github/gnn-pair.json` is the current interchange pin and its only home.
It advances through the documented
[pair-pin bump procedure](../../../GEO-INFER-TEST/docs/gnn_space_time_2026_09.md#gnn-pair-pin-bump-procedure),
so it may select a later GNN revision than the published companion. The identity
check verifies the pin's shape and records whether it still equals the published
companion; the revision pair's conformance is owned by the paired GNN
interchange workflow, which exports in a locked GNN environment and consumes in
GEO.

| Date | Interchange pin | Basis |
| --- | --- | --- |
| 2026-12-06 | `574a43ed25670d52e1e6c0a8418ab25cb2f47041` (GNN v6.0.0) | Advanced from `e2bba8ae…` (v5.4.0). The three consumer exporters (`src/gnn/export/geo_infer*.py`) and their contract documents are byte-identical between the two revisions, and the schema roster is unchanged. In `src/gnn/export/` only `processor.py` and `registry.py` change: automatic pickle exports use `.pickle` instead of `.pkl`, which the interchange does not consume. The pin reader (`gnn.importers check`) passed against the v6.0.0 install; the paired interchange receipts for Python 3.11 and 3.12 were not re-recorded for this bump (hosted Actions unavailable). |
| 2026-11-30 | `e2bba8ae2bb5c656558a59cfa5927229f3f4e436` (GNN v5.4.0) | Advanced from `8db7dab6…` (v5.3.0). GNN 5.4.0 is a licensing release (Apache-2.0 tooling, CC BY 4.0 specification and documentation): `src/gnn/export/`, `src/gnn/parsers/` and `src/gnn/extract/` are byte-identical between the two revisions and the schema roster is unchanged. The paired interchange gate passed on Python 3.12, the pinned reader reported no findings, and the lineage check reports the pin equal to the newest GNN release. |
| 2026-11-12 | `75c834bd8519dc7b5adc4d24f16bf393cfd1ecdf` (GNN v5.1.0) | Advanced from `8f293d9b…` (v5.0.3) to adopt the shipped `gnn.importers` pin reader, which `v5.0.3` predates. In the reviewed delta the three consumer exporters (`src/gnn/export/geo_infer*.py`) and the supported schema roster are unchanged; `src/gnn/parsers/` and two export helpers (`notation_metadata.py`, `processor.py`) moved with the release. |
| 2026-11-01 | `8f293d9ba810e6eda5c09842d9c7ed9ffa5f92c1` (GNN v5.0.3) | Advanced from `e54813b4…` (v5.0.1) after reviewing the delta: `src/gnn/export/`, `src/gnn/parsers/` and `src/gnn/extract/` are byte-identical between the two revisions and the schema roster is unchanged, so the exported contract surface does not move. Supersedes the earlier `codex/gnn-companion-pin-20261028` attempt, whose target `4582f99c…` is an ancestor of v5.0.3. |

The published companion identities above are not moved to GNN 5.4.0. Two published identities are missing: GNN 5.4.0's `.github/fep-lean-pair.json` selects FEP_Formal `c7fb90848189b335c0d6fff8cc766b7813f34b82`, which no FEP_Formal release tags (the latest is 2.1.0), so GNN 5.4.0 cannot be paired with FEP_Formal 2.1.0; and Zenodo has not yet minted a GNN 5.4.0 version DOI (checked 2026-11-30). Requalify the manifest when both exist.

The supported interchange schemas remain `gnn-geo-infer/1`,
`gnn-geo-infer/2` and `gnn-geo-infer/factored/1`. The existing
[two-environment interchange procedure](../../../GEO-INFER-TEST/docs/gnn_space_time_2026_09.md#gnn-pair-pin-bump-procedure)
and [ACT interchange guide](../../../GEO-INFER-ACT/docs/gnn_interchange.md)
own exporter/consumer execution. Source identity checks do not execute
categorical, H3, Gaussian or factored models and do not establish numerical
equivalence.

## Run the offline identity check

Use three clean, separate local checkouts. The companion checkouts must be at
the current tagged commits listed above and contain their annotated tag objects;
the GEO checkout must contain the committed manifest and current pin.
Before going offline, make the original source commits available in the
respective clones. If the objects are missing, the check fails. The following
fetches leave branches and tags unchanged.

```bash
git -C /absolute/path/to/GEO_INFER fetch --no-tags --filter=blob:none origin 21b65a26dd15288d6e578baef86a8bcfd6a7b5db
git -C /absolute/path/to/Generalized_Notation_Notation fetch --no-tags --filter=blob:none origin e54813b4197df36f7ae0054d5e79f3ad2d5db0ff
git -C /absolute/path/to/fep_formal fetch --no-tags --filter=blob:none origin 96bf714d91c088e79b9dea54af0f9151f70de64f
```

No scientific dependencies, environment synchronization or native proof build
is needed for this stdlib-only command on Python 3.11 or newer:

```bash
PYTHONPATH=GEO-INFER-TEST/src python -B GEO-INFER-TEST/validate_companion_releases.py \
  --geo-root /absolute/path/to/GEO_INFER \
  --gnn-root /absolute/path/to/Generalized_Notation_Notation \
  --fep-root /absolute/path/to/fep_formal \
  --expected-geo-revision FULL_ACTUAL_GEO_COMMIT
```

The result binds exact HEAD/tree/tag identities, project and citation versions,
the released GNN pins, GEO's current interchange pin and whether it still equals
the published companion revision, manifest bytes, GEO baseline ancestry and
unchanged before/after inputs. A dirty checkout, lightweight or moved companion
tag, wrong version, disconnected GEO history or malformed interchange pin fails
the check. The local check trusts the reviewed pin and manifest and the supplied
Git objects; it does not authenticate a remote origin, resolve an advanced pin's
revision or establish publication acceptance.

## Review the interchange pin's release lineage

The identity check verifies the pin's shape and records whether it equals the
published companion; it does not resolve an advanced revision. The separate
bounded check reads the pin's lineage from a local GNN checkout without
fetching, and reports the release tags at the pin, how far the checkout has
moved past it and whether the pin is behind the newest release tag.
`--require-current` turns a pin behind the newest release tag into a refusal.

The check does not parse `.github/gnn-pair.json` itself. The estate's single pin
reader, `gnn.importers`, supplies the pin record from the environment built
from the pinned revision:

```bash
python -m gnn.importers check --repo /absolute/path/to/GEO_INFER --json \
  > /tmp/gnn-pin-report.json
PYTHONPATH=GEO-INFER-TEST/src python -B GEO-INFER-TEST/validate_gnn_pin_freshness.py \
  --gnn-root /absolute/path/to/Generalized_Notation_Notation \
  --pin-report /tmp/gnn-pin-report.json --require-current
```

The pin must exist in the checkout and retain the published companion revision
as an ancestor. The receipt is local Git evidence only; it does not fetch,
authenticate tags or execute any model.

The standalone `companion-releases.yml` workflow checks out the actual GEO
event SHA and the two literal companion SHAs. It retains the resulting JSON
disposition. This complements the scientific two-environment workflow; it
does not replace it. Its remote checkouts provide the hosted source context
that is absent from a purely local invocation.

## Formal and historical evidence

FEP_Formal 2.1.0's catalogue contains 168 topics (`fep-001` through `fep-168`)
in 22 declared families. Topic statements, assumptions, semantic maturity and
native compilation receipts retain the scope of their actual FEP source.
The [notation bridge](../../../GEO-INFER-ACT/docs/fep_lean_notation_bridge.md)
is a correspondence guide; it does not prove GEO code or extend an instance
proof to later GEO source.

The retained Cascadia reference fixture provenance names historical GEO
`2e20fe2e86d19c1f5dfb6184ae88b5f224731a9c`. Its slice-local native receipt
uses Lean 4.34.1. These source and toolchain identities remain historical even
when the files are included in FEP_Formal 2.1.0. New source, variants or
sampled trajectories cannot inherit that receipt. See the existing
[Cascadia guide](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md) for the
finite-model and implementation boundaries.

## Current GEO release evidence

The published [0.4.0 evidence](../releases/0.4.0_readiness.md) separates exact
source identity, paired numerical interchange, native proof, installed profiles,
manuscript review and publication. All 52 GitHub assets passed anonymous and
authenticated byte verification; the checksum file lists the other 51 assets.
The 46 successful tag-qualification jobs and separate two operational release
jobs precede the explicit asset publication and do not substitute for it.
Hardware, configured-advisor and historical-cause limitations remain open.

For later releases, follow the [research artifact contracts](research_artifacts.md):
freeze source, refresh generator-owned config in a separate commit when required,
and collect fresh local and hosted evidence. The 0.4.0 wheel-operation registry
defines 26 independent profiles; derive a future required roster from its actual
registry rather than reusing a historical count. Preserve the published sources,
annotated tags, assets and original receipts.

## Next cross-repository handoff: E4 and S1

E4 and S1 are GNN roadmap identifiers, not new GEO interchange schemas or claims
that the linked releases completed those workstreams. The
[maintained GNN roadmap](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/main/TO-DO.md)
and its [bounded contracts](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/main/docs/development/remaining_roadmap_contracts.md)
own their current implementation scope; these links can advance beyond the
published 5.0.1 source. FEP's [maintained backlog](https://github.com/ActiveInferenceInstitute/fep_formal/blob/main/TODO.md)
retains its independently governed proof and empirical lanes.

| Workstream | Ownership and first handoff | Acceptance before extending claims |
| --- | --- | --- |
| E4: formal-to-numerical semantics | GNN extraction/semantic-witness owners, GEO ACT/SPACE/TIME consumer owners and the relevant FEP theorem owner agree one explicitly admitted finite or Gaussian fixture. Record exact source identities, independent extraction, quantities, axes, conditioning/time, authored actions, units and precision. | Compare independently specified numerical references and actual native results. Include source, axis, action-time, conditioning and covariance mismatch controls. Bind any formal statement to its actual assumptions and current native compiler receipt separately; matching hashes, shapes or values and successful runners do not prove general equivalence. |
| S1: source-preserving multi-request processing | GNN Step 13 scheduler/provider owners define the synthesis/checkpoint contract. A participating GEO workflow supplies an immutable manifest of every selected source byte and required prompt, plus cross-part questions whose answer requires the full selection. | Verify provider/model/context admission, genuine terminal completion and joint synthesis for every required task, cross-part evidence, source-preserving resume, cancellation/deadline behavior and explicit unfinished/refused work. Independent fragment answers or displayed saved receipts do not establish joint interpretation or new model execution. |

Before implementation, agree the bounded contract, owning files, source baselines,
required negative controls and which companion owners change. An extension beyond
the admitted model grammar or proof assumptions needs a new explicit contract.
After implementation, collect fresh native, numerical, formal and custody evidence
for their separate scopes, and use the
[paired-revision procedure](../../../GEO-INFER-TEST/docs/gnn_space_time_2026_09.md#gnn-pair-pin-bump-procedure)
when source/pin changes require it. This documentation handoff changes no pins,
formal statements or runtime behavior. GNN's historical GEO `21b65a26` baseline
and the historical Cascadia GEO `2e20fe2e` / Lean 4.34.1 receipt remain historical;
neither is refreshed by this roadmap.
