# GEO-INFER Open Task & Backlog Ledger

> Last reviewed: 2026-11-12 (estate pin adoption recorded, local gate residuals filed, #70 closure corrected; historical evidence retains its original dates)
> Scope: Multi-package repository (`GEO-INFER`) across workspace packages and 45 domain modules.
> Centralization Rule: All planned, open, or deferred engineering work across all modules is tracked exclusively in this ledger. Module source code and tests must never carry local task markers (`TODO`, `FIXME`, `XXX`, `HACK`).
> History note (2026-09-07): the published history was rewritten to re-attribute
> hum-side personal commit identities to docxology
> <docxology@users.noreply.github.com>. Every commit SHA recorded in this
> ledger, in CHANGELOG.md and in ISA.md before that rewrite refers to
> pre-rewrite history and no longer resolves; the recorded evidence and run
> results remain valid, only the identifiers changed. Future contributions
> from this checkout are authored as docxology.

---

## Open work and acceptance criteria

### Current disposition after 0.4.0 publication — 2026-10-26

[GEO-INFER 0.4.0](https://github.com/ActiveInferenceInstitute/GEO_INFER/releases/tag/v0.4.0)
is published from main `71ce1f77418c6f8c6edc8f83c7682c8eab207e01`, tree
`46a4febd0a5a794c275afc5f74f4412bca8885b4`, under annotated tag object
`891d4bb6774c31028891180d4dc1d0a90a28f127`. Issue
[#74](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/74) is closed
as completed. All 52 GitHub release assets were verified through both anonymous
and authenticated downloads; `CHECKSUMS.txt` covers the other 51 assets.
The 46 qualification jobs across eight tag workflows and the separate two-job
release workflow succeeded. That operational workflow completed before the
release object existed; the later explicit publication and destination-byte
verification establish the release assets. These are distinct acceptance steps.
See [0.4.0 release evidence](GEO-INFER-INTRA/docs/releases/0.4.0_readiness.md)
and the [current issue reconciliation](GEO-INFER-INTRA/docs/releases/issue_reconciliation_2026_10.md#current-disposition-2026-10-26).

The release links published GNN 5.0.1 and FEP_Formal 2.1.0 through the
[companion contract](GEO-INFER-INTRA/docs/integration/companion_releases.md).
Their source, pin and proof identities remain unchanged. Later roadmap work
requires its own acceptance and cannot inherit the released source's receipts.
GitHub publication does not establish a registry deployment or a separately
uploaded manuscript DOI.

| Open item | Next action | Evidence required for closure |
| --- | --- | --- |
| SPACE-01 / [#69](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/69) | Retain the owner hold on SPACE GPU experiments; first define a Mac-compatible backend and precision contract when resumed. On 2026-12-22 the owner lifted the hold for the ACT [planning-depth study](GEO-INFER-ACT/docs/planning_depth_study.md) only. That study runs on a CPU and used no GPU backend. | Actual physical-backend numerical parity, failure/chunk behavior, memory and cold/warm timing. CPU operation and host-CPU H3 do not qualify GPU hardware. |
| TEST-GNN-01 / [#72](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/72) | Investigate a bounded recurrence of the historical PROJ SQLite I/O failure. | Loaded versions, import/file state and a demonstrated causal chain; successful current CRS tests alone leave the cause unknown. |
| TEST-04 / [#73](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/73) | Await the account owner's configured-advisor availability decision. | An actual successful configured-service review bound to the chosen source; native independent review remains separate. |
| TEST-CENSUS-01 / [#78](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/78) | Capture the actual owned live-process denial class if it recurs. | Positive kernel/credential/LSM evidence with fail-closed ownership and privacy; nonrecurrence does not identify the historical task. |

The next cross-repository work is a scoped handoff, not completion of GNN's
broader E4/S1 roadmap. Detailed responsibilities and admission checks are in
[the companion handoff](GEO-INFER-INTRA/docs/integration/companion_releases.md#next-cross-repository-handoff-e4-and-s1).

| Handoff | GEO-owned next deliverable | Acceptance boundary |
| --- | --- | --- |
| E4 — formal-to-numerical semantics | Agree one admitted finite or Gaussian interchange fixture with GNN's independent semantic-witness owner and the relevant FEP theorem owner; declare source, quantities, axes, conditioning/time, units and precision before implementation. | Independent source extraction and numerical references, mismatch counterexamples, and separate current native/proof/custody receipts. Compatible values or shapes do not prove equivalence. |
| S1 — source-preserving multi-request processing | Supply an immutable selected-source/prompt manifest if a GEO workflow participates in GNN's synthesis acceptance; agree required cross-part questions and completion/refusal criteria. | Every selected byte and required prompt accounted for, exact provider/model/context identities, genuine joint synthesis and resume/cancellation/deadline controls. Fragment answers do not establish joint interpretation. |

### GNN–FEP shared-reader migration — adopted

The [GNN–FEP workflow contract](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation/blob/75c834bd8519dc7b5adc4d24f16bf393cfd1ecdf/docs/workflows/gnn-fep.md)
gives the estate one pin reader, and GEO_INFER now calls it instead of carrying
its own. The pin stays `.github/gnn-pair.json` and the pointer stays
`.github/GNN.md`; the `gnn` arm starts with the reader, executed by the pinned
checkout's interpreter:

```bash
python -m gnn.importers check --repo . --require-pointer \
    --workflow .github/workflows/gnn-interchange.yml --job interchange
```

- **Pin.** `8f293d9ba810e6eda5c09842d9c7ed9ffa5f92c1` (`v5.0.3`) advanced to
  `75c834bd8519dc7b5adc4d24f16bf393cfd1ecdf` (`v5.1.0`). The earlier attempt
  was blocked because `v5.0.3` predates `src/gnn/importers.py`; the released
  `v5.1.0` contains it, so the blocker is retired rather than bypassed.
- **Local pin reading removed.** `scripts/gate.py` no longer reads the pin JSON
  or asserts its schema and revision shape — `PIN_FILE`, `PIN_SCHEMA` and
  `_read_pin` are gone, and the arm holds the pin record the reader reports for
  its interchange receipt assertions. The companion-revision step in
  `.github/workflows/gnn-interchange.yml` reads the revision alone, and
  `GEO-INFER-TEST/src/geo_infer_test/gnn_pin_freshness.py` takes the reader's
  `pin` record (`validate_gnn_pin_freshness(pin=...)`,
  `validate_gnn_pin_freshness.py --pin-report`) instead of parsing the pin.
  The pin-shape and pointer assertions that duplicated the reader's
  `pin-*`/`pointer-*` findings are deleted with their tests.
- **What stays GEO's.** The published-companion identity review keeps its
  direction-aware pin reads: it runs against the companions at their released
  revisions (`companion-releases.yml` pins GNN `5.0.1`, which predates the
  reader), so invoking the reader there would break the contract's
  single-revision environment rule. The lineage review keeps its local Git
  facts — release tags at the pin, ancestry and currency — and the `gnn` arm
  keeps the interchange receipt, custody and artifact-digest assertions.

### Estate pin adoption — 2026-11-12

Both estate pins now resolve to released revisions, and each adoption is
recorded by its merge rather than by a local note:

- **GNN–FEP.** `.github/gnn-pair.json` selects GNN
  `75c834bd8519dc7b5adc4d24f16bf393cfd1ecdf` (`v5.1.0`) and the `gnn` arm runs
  the shared reader instead of reading the pin itself — see the migration
  section above. Evidence: PR
  [#130](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/130), merge
  `f58268693`. The pair pin has since advanced to `v5.2.1` (`1e00574e6`),
  `v5.3.0` (`95e257f34`) and `v5.4.0`
  (`e2bba8ae2bb5c656558a59cfa5927229f3f4e436`, `27a512978`, 2026-11-30);
  [`.github/GNN.md`](.github/GNN.md) records the current pin.
- **inferactively-pymdp.** `GEO-INFER-ACT` pins `inferactively-pymdp==1.0.5`
  (`GEO-INFER-ACT/pyproject.toml`) and `uv.lock` re-resolves only that package.
  `EXPECTED_PYMDP_VERSION`
  (`GEO-INFER-ACT/src/geo_infer_act/utils/pymdp_adapter.py`) and
  `REQUIRED_PYMDP_VERSION` in
  `GEO-INFER-TEST/validate_act_geospatial_contract.py` and
  `GEO-INFER-TEST/validate_h3_active_inference_contract.py` agree on it, so the
  adapter, the geospatial contract and the H3 contract share one installed
  release. ACT SKILL, the ACT docs, the INTRA inference contracts and the
  generated README/AGENTS signposts state the current pin; the 0.4.0 changelog
  entry, the dated Cascadia seed study and its frozen manifests stay at the
  versions they ran under. Evidence: PR
  [#134](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/134), merge
  `a15c4a5d80f9423cfbb08ecfece2ff35a9c39274`.
  1.0.5 keeps structural zeros out of Dirichlet expectations, draws each
  stochastic control factor with its own PRNG key, batches marginal multiaction
  probabilities and drops pymdp's `jax<0.11.1` cap; ACT builds one control
  factor with `batch_size=1`, explicit keys and `sampling_mode="marginal"` and
  uses no learning or MCTS path, so the exact EFE-identity, version-contract, H3
  and Cascadia closed-loop tests pass unchanged.
- **What adoption does not establish.** No release: 0.4.0 is still the only
  published artifact set, and a later release needs its own authorization,
  readiness candidates and acceptance. No hosted receipt: GitHub Actions is
  billing-locked org-wide, so the evidence for both pins is the local gate.

### Local gate residuals — 2026-11-12

`scripts/gate.py <arm>` is the only current gate evidence, so the arms that are
red stay in this ledger instead of being folded into the pin pull requests. Each
row names the surface that fails and who can clear it. That entry point is
itself new: PRs [#127](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/127)
(one local gate entry point, with the guide in `GEO-INFER-TEST/docs/gate.md`),
[#128](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/128) (workflows
call arms instead of copying gate commands) and
[#129](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/129) (the GNN
job runs the conformance arm) merged on 2026-11-12, so a local run and a
workflow step are the same command by construction.

| Item | Failure and cause | Next action / owner |
| --- | --- | --- |
| CAL-CUSTODY-01 | `GEO-INFER-PLACE/tests/unit/test_california_execution_binding.py::test_execution_binding_does_not_require_a_checkout` asserts 17 owners, but `contracts.execution_binding()` enumerates every `*.py` in `locations/california/` (11 modules, before #133) plus six fixed owners. `robustness.py` arrived with #133 (`3bf668e61`), so the directory holds 12 modules and the binding holds 18. `GEO-INFER-TEST/tests/unit/test_build_package_wheels.py::test_california_profile_covers_current_execution_owners` fails for the same reason: the `owner_paths` tuple in `GEO-INFER-TEST/src/geo_infer_test/wheel_profiles.py` does not list `robustness.py`. | Update the count to 18 and add `robustness.py` to `owner_paths`; this is a stale custody count from #133, not new behaviour. Owner: the next maintainer to touch California custody — no issue is filed, so fix it forward with the count. |
| ECON-AUTH-01 / [#132](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/132) | An unauthenticated `POST /api/models/execute` returns HTTP 403 where `GEO-INFER-ECON/tests/unit/test_enhanced_capabilities.py::TestAPI::test_model_execution_requires_auth` expects 401. It fails identically on pre-change base `4e461f00f`, so it predates the #131 audit. | The security/API owner decides which status the contract promises, then implementation, test and docs move together. Owner: authenticated repository maintainer; no assertion tightened or relaxed before that decision. |
| GNN-ARM-01 | The `gnn` arm refuses before it runs: it needs a GNN companion checkout at the pinned `75c834bd`, and the sibling checkout `../Generalized_Notation_Notation` is at `e48b1568`. | Sync that companion to the pin (or pass `--gnn-repo`/`--gnn-python`) and record a fresh interchange receipt; the arm is environment-gated, not skipped. Owner: whoever runs the gnn arm locally. |
| TEST-ENV-01 | `GEO-INFER-TEST/tests/unit/test_native_io_environment.py::test_native_grib_gis_and_array_backends_coexist[eccodes-first]` and `[rasterio-first]` failed in the #131 audit run with `RuntimeError: Cannot find the ecCodes library`, and did not appear in the #134 red list. The profile constant is `linux-ecmwf-local-v1` (`GEO-INFER-TEST/src/geo_infer_test/native_io_environment.py`), and `eccodeslib` is declared only in CLIMATE's `grib` extra (`GEO-INFER-CLIMATE/pyproject.toml`). | Decide the supported-host contract for the native profile on macOS, then either provision ecCodes in the locked workspace or scope the test explicitly; no silent skip. Owner: repository environment/packaging owner — no issue is filed. |
| DOC-CHANGELOG-01 | #133 (`3bf668e61`) changed user-facing California monitoring behaviour (separate measurement generators), added `GEO-INFER-PLACE/src/geo_infer_place/locations/california/robustness.py` and the `research/measurement-quality/` corpus, but `CHANGELOG.md` `[Unreleased]` has no entry for it — the file states that all notable changes are documented there. | Add the `[Unreleased]` entry describing the adopted feature; owner is the maintainer who merged #133. Release notes are otherwise incomplete for the next version. |

The other red families in those two runs are environment selection, not source
defects: eight SPM cases fail on PyTensor's `ld: library 'd64' not found` until
the documented `PYTENSOR_FLAGS` profile
(`GEO-INFER-SPM/pytensor_clang++_macos27.py`) is selected, and
`manuscript-render` was red because the retained verification chain records a
failed `test-unit`, so the arm never reached Pandoc/XeLaTeX or the ROOT
profiles; the isolated non-publication render in #131 (34 pages, SHA-256
`2fc89e4a…`) rehearses receipt plumbing only. Clear CAL-CUSTODY-01 and
ECON-AUTH-01, produce a fresh passing unit verification, then run
`scripts/gate.py manuscript`.

### GNN pin and E4 handoff progress — 2026-11-01

- **Pin advanced.** `.github/gnn-pair.json` selected GNN
  `8f293d9ba810e6eda5c09842d9c7ed9ffa5f92c1` (v5.0.3) at this date; superseded
  on 2026-11-12 by the v5.1.0 shared-reader adoption above, and retained as the
  2026-11-01 record. The reviewed delta
  changes no file under GNN `src/gnn/export/`, `src/gnn/parsers/` or
  `src/gnn/extract/`, and the supported interchange schema roster is unchanged.
  Supersedes the `codex/gnn-companion-pin-20261028` attempt, which targeted the
  intermediate `4582f99c…` revision. The published 0.4.0 companion identities
  (GNN 5.0.1, FEP_Formal 2.1.0) remain historical and unchanged.
- **Pin gates.** The published-companion identity check accepts a reviewed pin
  ahead of the published revision, verifies its shape and records
  `equals_released_revision`, so the pin file stays the pin's only home. A
  bounded lineage check (`GEO-INFER-TEST/validate_gnn_pin_freshness.py`) reports
  the pin's release tags, ancestry and distance from the GNN checkout, with
  `--require-current` escalating a pin behind the newest release tag.
- **E4.** The GEO-side fixture admission proposal is published in
  [the E4 fixture admission](GEO-INFER-INTRA/docs/integration/e4_fixture_admission.md):
  the Gaussian v2 rectangular interchange fixture at the canonical pin, its
  quantities, axes, conditioning/time, units and precision, the existing
  consumer-side analytic references and mismatch controls, and the precise
  remaining gap (the independent witness does not yet read this source, and
  authored controls are outside its passive contract). The E4 row above stays
  open until the GNN semantic-witness and FEP theorem owners agree the fixture
  and its independent receipts exist.

### Historical GEO-INFER continuation — 2026-10-18

The following campaign description retains its original source epochs and
then-open issue decisions. The current disposition above supersedes its release
status; it does not reinterpret the historical measurements.

The latest accepted checkpoint before this continuation is
`0ea7341e99ec80488238672ebed4d0f358b986b2`, published through
[PR #98](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/98).
Its 45 PR and 27 post-main check executions passed. Source-bound evidence
includes 45 installed wheels/imports and 24 operation profiles per scientific
interpreter, 46 coverage measurements with 45 unchanged historical floors,
the native eleven-group publication verification, 192 ROOT cases, 80 executable
documentation pages and the reviewed 38-page docxology/template PDF with its
informative cover. These outcomes remain bound to that checkpoint.

The documentation and template publication phase is complete. The new review
targets reproduced functionality defects in composable agent sessions, REST
identity handling, information-theory calculations, raster resampling and
structured visualization/profiling outputs. Changed sources require fresh
validation; the accepted checkpoint's green checks do not qualify this continuation.

| Work package | Concrete scope | Acceptance |
| --- | --- | --- |
| COMPOSE-01 | Unwind contexts when result retention fails; stable lazy app identity; canonical REST polygon IDs | Native resource lifecycle and actual HTTP regressions, then shared transport checks |
| SCIENCE-01 | Honor MIMO power constraints without unstable determinants; propagate entropy bases; handle zero-gain channels | Independent analytic/numerical references, finite-input rejection and owning-module suites |
| VISUAL-01 | Resize raster spatial axes with masks and affine footprints; retain active vector geometry; strict dashboard/map JSON snapshots | Numeric pixel/coordinate references, source immutability and actual render/export tests |
| PROFILE-01 | Retain checked-process failure evidence and report failed profiles without hiding their disposition | Real process/profile failures, corrupt-receipt controls and actual Python 3.15 profiling |
| PUBLICATION-01 | Check static bibliography before expensive verification or output mutation; retain the resolved-text audit | Undefined/orphan citations fail without executing verification or changing prior outputs; policy-disabled behavior stays explicit |

The reproduced defects have implementation and focused regressions. Fresh
source-bound validation is required for acceptance; no performance speedup or
scientific-stack Python 3.15 qualification is implied.

Scope is GEO-INFER. Further companion-repository implementation is deferred;
using docxology/template for rendering does not authorize changes to that repo.
Issues [#69](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/69),
[#72](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/72),
[#73](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/73),
[#74](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/74) and
[#78](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/78) remain
open for physical GPU evidence, historical PROJ cause, configured-advisor
review, release decisions and historical denied-process classification.
Passing current tests cannot establish those unmet criteria.

### Historical composable integration campaign — 2026-10-16

Scope: GEO_INFER and integration companions GNN, FEP_Formal, and the
Cascadia teaching companion when locally available. Preserve existing local
changes and existing source-pair pins. Runtime, numerical, native proof,
installed-wheel, and publication evidence remain separate.

| Work package | Deliverable | Acceptance / current state |
| --- | --- | --- |
| HORIZON-01 | Explicit local workflow operations through the existing EXAMPLES engine | Real SPACE→TIME→ENERGY composition; sync/async operation handling; valid DAGs; mapped parallel outputs; required failure propagation; finite opt-in retries; cancellation/deadline/identity tests. Implemented and behavior-tested; frozen distribution acceptance remains separate. |
| HORIZON-02 | Current two-environment GNN interchange | Categorical, H3, Gaussian, factored producer/consumer replay with source receipts; no implicit pin update. Categorical/H3/Gaussian/factored replay passed after installing the declared H3 extra; original missing-extra failure is retained. |
| HORIZON-03 | Formal and teaching companion qualification | Current Cascadia proof-impact and diagnostic tests, exact export reproduction, explicit variant-proof obligations. Native proofs require their own compilation receipt. LectureCreate arrived through the existing bootstrap; its typed companion dependencies are now declared and a real study companion passes live-tool checks. The retained native receipt is stale at the current Lean pin; fresh compilation is a separate gate. |
| HORIZON-04 | Distribution and extended verification | All 45 wheels built; the 56 slow cases and all changed-module coverage floors pass. Frozen isolated installation/profile and Python 3.11/3.12 matrices retain separate receipts; source changes during a wheel attempt invalidate it. |
| HORIZON-05 | Durable acceptance ledger and user guide | Runnable local composition guide, generated signposts, source-bound evidence, remaining external/resource requirements and honest failure records. Guide and generated signposts are implemented; final evidence is collected outside the source tree after freezing. |


Completed implementation and deferred verification are tracked separately below.
Module names identify the responsible area, not an assigned person. Acquisition
items require an explicit area, source and resource budget before running them;
this ledger does not authorize full-region downloads or a package release.
Rows are tiered: **Major** needs external resources or is a release-scale
decision, **Medium** is self-serve multi-session engineering, **Minor** is a
bounded single-session change. Re-tiered 2026-09-07 from a nine-scout ledger
audit: the previously open rows verified current against the tree, delivered
claims were spot-checked, and module/package surfaces were swept for untracked
next steps.

### Historical 0.4.0 continuation checkpoint (2026-10-08)

See the [issue reconciliation ledger](GEO-INFER-INTRA/docs/releases/issue_reconciliation_2026_10.md)
for current evidence and explicitly unmet acceptance across all open issues.

The owner authorized repo-wide modernization, verification and an ordinary main
push on 2026-10-08. Release tags, registry publication, deployment, licensed data,
external hardware and account changes remain separately scoped.

The starting-main checkpoint was
`6781c75ed56de99790a35bd815d7b39054c44444`. Main subsequently incorporated
GNN 4.1.0 at `c1027a9d538f4656ed854f2735874f0e0782686c`; modernization preserves
that ancestry and sweep ancestor `cbe6b9c59975254487452d697c2ea961a19f2286`.
The reviewed modernization checkpoint was published at
`42d2964b4a3919f3865b2b41a69acbe100b97c7c` through PR #80. The DATA and
service continuation was subsequently accepted at `fea9f95706e618b61ff9b2cd1e955ef84eae007e`
through PR #81. All required readiness issues #61–68 are closed. Exact-main
local eleven-group validation, 45 unit suites / 10,883 cases, separate 144+7
ROOT/native tests, and fresh independent source, hosted and output-custody
reviews passed. All 22 main CI jobs and four supplementary workflows passed;
32 raw archives, all 46 coverage dispositions and both interpreters' 45-wheel,
45-base-import and 20-operation-profile inventories were independently audited. TEST main coverage
is 2,976/3,383 lines (87.9693%); the unchanged floor is 85%.
At that checkpoint, the four figures and 30-page native manuscript passed independent
scientific/readability review. Evidence remains bound to that accepted revision;
new changes require fresh validation. See [accepted checkpoint evidence](GEO-INFER-INTRA/docs/releases/0.4.0_readiness.md).
The remaining external issues #69, #72, #73 and #78 retain their unmet
acceptance; #74 closed with the 0.4.0 publication recorded above.
Issue #70 closed as completed on 2026-10-17 through PR
[#91](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/91), merge
`ae78301973e2382cc21f7208c954f568c30623d7`: the packaged Aquila Flower
boundary with its eight original responses, native FID inventory, source epoch,
full WGS84 extent, attribution and hash-bound replay was accepted at that
candidate, and installed Cascadia operations verify and render the packaged
capture outside the checkout. Historical
failures and older source-bound receipts remain preserved.

The modernization pass replaces obsolete H3 setup guidance with supported APIs,
corrects RNG documentation, and repairs SPM helper input rejection, silently
omitted formula interactions, nonfinite degenerate bases and the default
polynomial basis's nonterminating expansion. Migration guidance records the
new polynomial ordering and explicit supported formula grammar. CI now shares a
locked CPU workspace sync and per-interpreter uv package cache, with one writer
per key and isolated job environments. Workflow tests reuse parsed YAML through
independent copies; the full 36-contract selection passed. Working public
API names, security rejection tests, publisher URLs and hash-bound historical
identities remain meaningful contracts rather than removal targets.

The accepted checkpoint has complete local and hosted verification. Every later
source change still requires proportionate focused checks, the declared integration
gates and fresh independent review before main publication. Starting-main evidence
is not proof for a new revision.

The [readiness tracker (#61)](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/61)
links the complete next-work graph. Dependencies govern completion; preparation
may overlap after a stable source freeze with bounded resources and explicit
source/output ownership. The rows below retain acceptance requirements and historical failed evidence;
the issue ledger distinguishes completed candidate verification from unmet scope.

| ID | Owning area / status | Preserved implementation step / next work | Acceptance / dependencies |
| --- | --- | --- | --- |
| **R04-00** | Repository / accepted at fea9f9570; #61 closed | [#61: exact-candidate readiness](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/61) coordinates every required child and separate deferred scope. | One clean revision binds local, hosted, wheel, paired, security and manuscript evidence; successful required children precede main integration. |
| **R04-01** | TEST / accepted at fea9f9570; #62 closed | [#62: ordinary-validator timeout](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/62): inspect actual child/parent timing, ownership census, cleanup and receipts; repair only a demonstrated contract problem. | Real command outcomes, fresh nonzero JUnit where promised, validators without JUnit, invalid/empty selections, POSIX/Windows descendants and interruption; no automatic retries, suppressed errors or production-budget workaround. Fresh independent shared-infrastructure review. |
| **R04-02** | TEST / accepted at fea9f9570; #63 closed | [#63: real runner behavior and 85% floor](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/63): review policy fix; add meaningful public runner/error/cancellation behavior coverage. | Preserve the 116 existing core behavior identities and 111 policy controls; fully passing whole TEST measurement with genuine raw coverage ≥85%. Complete all 46 final package/ROOT dispositions and inventory reconciliation. Depends on R04-01. |
| **R04-03** | Repository and connected modules / accepted at fea9f9570; #64 closed | [#64: strict and analytical acceptance](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/64): freeze reviewed source and complete all declared local contracts/categories, real composition oracles, security and reproducibility; reduce measured fixture/setup cost without losing coverage. | UTC/DST/ns/step/gap/order/ownership/allocation contracts; real DATA→SPACE→TIME, BAYES/ACT permutations, seven-cell/pentagon transitions/posteriors/policy, IOT coordinate oracle, ART hostile input, OPS port cleanup and async lifecycle. Strict repository/package/docs/skills/test/model/logging/lint/format/workflow/secret gates. Depends on R04-01/R04-02. |
| **R04-04** | Packaging and GNN / accepted at fea9f9570; #65 closed | [#65: all wheels, optional boundaries and paired interchange](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/65). | 45 wheels, 45 base and 20 operation profiles outside checkout on 3.11/3.12; metadata/resources/extra parity, real signed DuckDB fast path; exact pinned GNN four-family/exporter/replay evidence. Stable candidate from R04-03. |
| **R04-05 / CODE-01** | Documentation, manuscript, index / accepted at fea9f9570; #66 closed | [#66: executable docs and manuscript](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/66): finish truthful API/migration/configuration guidance, generated signposts, 0.4.0 parity, Git-derived metadata fixed point and source-current GitNexus. | Coordinator-only full eleven-group producer, independent whole-output custody/snapshot, real native PDF/figure inspection, generator drift checks and fresh ROOT inventory (144+7 at fea9f9570). Retain producer manifest/inventory/variables/figure-registry JSON or state hosted upload limits. No old-output or default-seven-tier passing claim. Depends on stable R04-03 source. |
| **R04-06** | CI / accepted at fea9f9570; #67 closed | [#67: complete hosted evidence](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/67): run declared workflows once on the reviewed candidate and audit actual receipts/artifact bytes. | Required unit/integration/performance/system/slow/H3 matrix on 3.11/3.12, native Windows and early contracts; actual profile/inventory reconciliation, all 46 floors, wheels/paired/ROOT/models/security and complete uploaded artifacts. Derive fresh counts; preserve failures. Depends on R04-01 through R04-05. |
| **R04-07** | Git/main / accepted at fea9f9570; #68 closed | [#68: accepted main integration](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/68): for subsequent changes when fresh candidate GO exists, recheck remote/protection/ancestry, integrate ordinarily and verify exact published/main-triggered evidence. | No force-push, ancestry rewrite, stale-SHA acceptance or protection bypass; preserve rollback and unrelated work. Main SHA parity plus actual same-SHA hosted results. Depends on R04-03 through R04-06. |
| **SPACE-01** | SPACE / owner-deferred GPU work | [#69: physical backend validation](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/69). SPACE GPU experiments are on hold; future work must be usable from a Mac laptop. | Establish a backend compatible with the Mac target and the declared precision contract before physical numerical parity, failure/chunk boundaries, memory and cold/warm timings. Preserve laptop CPU operation; H3 remains host CPU. No CPU-fallback hardware claim. |
| **PLACE-V14** | PLACE / #70 closed 2026-10-17 (completed) | [#70: complete Cascadia boundary](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/70), closed by PR [#91](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/91). | Aquila Flower watershed delineation: publisher CC BY-NC-SA 4.0 metadata, complete FID inventory/source epoch/extent, preserved raw responses, offline replay and strict full-map attribution. Met at the #91 candidate, including installed-wheel verification of the packaged capture; retained here as the acceptance definition, not as pending work. |
| **TEST-GNN-01** | SPACE/TIME/ACT / historical cause unresolved | [#72: PROJ SQLite I/O causality](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/72). | Bounded evidence-driven reproduction with version/import/file state; respect prior negative lock probes and distinguish non-recurrence from explanation. Do not suppress CRS tests. |
| **TEST-04** | TEST / deferred configured-advisor review | [#73: advisor review](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/73). | Human-owned account/authentication decisions; actual configured-service review bound to the candidate when available. No auth/key/model/billing/hook changes or review claim from service errors. |
| **REL-04 / REL-01** | Release / separate future authorization | [#74: 0.4.0 release decision and execution](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/74). | Explicit tag/release/attachment/registry authorization after exact-main readiness; verify destination bytes and retain rollback. Main preparation does not authorize publication or deployment. |
| **TEST-CENSUS-01** | TEST / historical denial class unresolved | [#78: live owned-process denial](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/78). Content-free GID and LSM privacy improvements are under renewed review. | Observe the actual denied task under the installed SPM Bayesian profile on Ubuntu 24.04; distinguish non-dumpable credentials, LSM mediation and task exit from direct evidence. Keep ownership fail-closed and retain failed attempts. |

Implemented preparation changes remain recorded in [CHANGELOG.md](CHANGELOG.md);
do not reopen completed work without a concrete source/behavior finding.
The older standing rows below retain their historical evidence. CODE-01 was refreshed at fea9f9570 and recurs after major source changes.
At that checkpoint the release boundary was REL-04, rather than the historical
0.2.x/0.3.x actions described in REL-01. REL-04 / #74 subsequently completed in
the published 0.4.0 disposition above; the older release narratives are history,
not instructions to repeat publication.

### Major — external resources or release-scale decisions

| ID | Area / status | Bounded next step | Acceptance evidence / dependencies |
| --- | --- | --- | --- |
| **SPACE-01** | SPACE / owner-deferred GPU verification | [DEFERRED-VERIFY] GPU work is on hold by owner direction (2026-10-06). Future design must be runnable from a Mac laptop, retaining CPU operation. First establish a compatible backend and precision contract; then run numeric distance and grouped-reduction parity for each backend claimed as supported, including empty inputs, float64 precision, chunk boundaries and allocation failure. Keep H3 topology labeled as host CPU. | Record device/driver/library versions, actual backend diagnostics, CPU-reference tolerances, peak memory and separate cold/warm timings. Publish speed claims only for measured workloads; do not infer support from CPU fallback or claim Apple GPU float64 support without evidence. [Guide](GEO-INFER-SPACE/docs/GPU_ACCELERATION.md). No external GPU machine or budget is requested while work is on hold. |
| **CODE-01** | Repository / recurring index refresh | [REFRESHED 2026-09-15] Incremental `node .gitnexus/run.cjs analyze` on `main` at `0e6a47d4` (~100 s, incremental path healthy this time — no invalid-UTF-8 failure, no forced rebuild): index updated in the worktree `.gitnexus/` store (gitignored; 67,245 nodes, 96,848 edges, 1,824 clusters, 300 flows, no embeddings; same three files skipped >512 KB) with `.gitnexus/meta.json` `lastCommit` now at the tip. The analyze's block injection into root `AGENTS.md` was again stripped by hand per the cadence note, and `CLAUDE.md`'s committed block was count-refreshed only (65872/93811 → 67245/96848). | Indexed/current-commit parity plus correct explicit-file Gaussian-contract (the GNN-repo exporter is outside this index) and sparse-transition lookups verified at the receipt SHA as recorded; direct source/caller review remains the documented fallback while no index exists. Recurring cadence: re-run `gitnexus analyze .` after major refactors or when `gitnexus status` reports stale, restoring the generated AGENTS.md afterwards. 2026-09-15 scope pass: freshness residual — the tip has advanced 9 commits past the indexed `0e6a47d4` (`git rev-list --count 0e6a47d4..HEAD`), including ErrorHandlerMiddleware source in DATA/NORMS/GIT/PEP (`3f67344b`, `2cbb6782`, `aff9776e`), starlette dependency declarations (`1037bc7b`), LOG endpoint tests (`ef3db992`) and two test-flake repairs (`8d3cb5e2`, `f5e5baf1`), so the index no longer reflects the source surface; refresh due before the next index-reliant task. |
| **REL-01** | Repository / release authorization and execution | Prep complete 2026-09-10: the `[Unreleased]` content folded into `## [0.2.0] - 2026-09-10` (Keep-a-Changelog fold; February content retained as a subsection; link refs updated), GEO-INFER-INSURANCE promoted 0.1.0→0.2.0 (pyproject `version`; Development Status kept at 3-Alpha to match the fleet classifier majority; the `KNOWN_VERSION_DEVIATIONS` entry removed), `validate_packaging --strict` green (45 modules, 0 errors/warnings). 2026-09-15 truth correction: the release happened — local tag `v0.2.0` was created 2026-09-11 20:01:41 -0700 at `0a30df63` (merge of PR #31; contained in `main` and `origin/main`), the pushed tag fired `release.yml` to completion (run [34669262158](https://github.com/ActiveInferenceInstitute/GEO_INFER/actions/runs/34669262158), head `v0.2.0`, concluded success 2026-09-12T03:01Z after an earlier failed attempt at `db400e3b` fixed by PR #31), and the prior "tagging remains withheld pending go/no-go" text was stale. Remaining act: the deliberate go/no-go on the post-tag delta — 18 commits have landed since `v0.2.0` (`git rev-list --count v0.2.0..HEAD`), including fleet-wide ErrorHandlerMiddleware source in DATA/NORMS/GIT/PEP (`3f67344b`, `2cbb6782`, `aff9776e`), starlette dependency declarations (`1037bc7b`), LOG endpoint contract tests (`ef3db992`) and two statistical-flake repairs (`8d3cb5e2`, `f5e5baf1`) — either cut `v0.2.1` (fold the `[Unreleased]` CHANGELOG entry, bump versions per the fleet classifier, `validate_packaging --strict`, tag) or record the decision to carry the delta to a later release. 2026-09-15 GO decision (GS15-03): PATCH RELEASE STAGED, TAG DEFERRED TO ORCHESTRATOR — the 18-commit delta since `v0.2.0` is 5 user-facing bug-fix commits (LOG-EXC-01 router narrowing `0125d397`; ErrorHandlerMiddleware + detail-leak 500 elimination in DATA/NORMS/GIT/PEP `3f67344b`/`2cbb6782`/`aff9776e`), packaging dep declarations (`1037bc7b`) and test/docs-only commits; no features, no breaking changes, so SemVer patch. Staged: `[Unreleased]` folded into `## [0.2.1] - 2026-09-15` (delta summarized, `[0.2.1]` compare ref added), all 45 member pyprojects + root bumped 0.2.0→0.2.1 per the fleet-uniform classifier rule (`validate_version_uniformity`; the 0.2.0 precedent promoted the single outlier INSURANCE to the fleet majority — a new uniform fleet version moves all members together, and partial bumps are warnings that `--strict` turns into errors), `uv.lock` re-locked offline (46 member-version lines; CI runs `uv sync --locked`), generated README/AGENTS version metadata regenerated (`rewrite_readme_agents.py --check` green: 1629 files current), `validate_packaging --strict` green (45 modules, 0 errors/0 warnings). No tag created — `git tag -l v0.2.1` is empty; tagging, push and the `release.yml` run remain with the orchestrator. 2026-09-26 audited correction: the staged `v0.2.1` was subsequently tagged and its release run succeeded (run [35053351237](https://github.com/ActiveInferenceInstitute/GEO_INFER/actions/runs/35053351237), 2026-09-16) but left no GitHub release object; **v0.3.0 (tag `07a5fe31`, 2026-09-17) published NO wheels** — release.yml run [35274969824](https://github.com/ActiveInferenceInstitute/GEO_INFER/actions/runs/35274969824) concluded failure (its ci-gate observed the same-SHA tag-push CI run 35274969748 fail the coverage-floor step; root cause = the tag-event diff-scope divergence, spec CI-02), and the v0.3.0 release object still carries only the manuscript PDF as a binary asset (re-verified 2026-09-26 via the GitHub API). Durable in-tree fixes landed (GS19-01 version-only hunk filter + bounded FAILED-SUITE retry `9267f33d`; CI-02 tag/zero-SHA empty-tree base `74c17323`). 2026-09-27 CLOSURE (owner-authorized): the tag-push validate job re-run (attempt 2) → success; release run 35274969824 re-run → success (ci-gate + release); the 45 wheels were published as the run artifact `geo-infer-wheels` — release.yml uploads wheels ONLY as a workflow artifact, never to the release object (same design at v0.2.0, so that release's 45 assets were attached owner-side) — and the coordinator attached them to the v0.3.0 release per the owner's authorization: 46 assets (45 `.whl` + manuscript PDF). **CI-01 ≙ GS19-01 CLOSED.** Residual pipeline gap filed as **REL-02**. [SCOPE-2026-09-19.md](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/8836e516bb7f3479cfa7bb4241700989b99de215/SCOPE-2026-09-19.md) Disposition (2026-09-26). |

### Medium — self-serve, multi-session

| ID | Area / status | Bounded next step | Acceptance evidence / dependencies |
| --- | --- | --- | --- |
| **TEST-GNN-01** | TEST / Python 3.12 PROJ SQLite disk-I/O cause | Investigate the failure observed during the combined ACT/SPACE/TIME test process; a fresh integrity probe and all 587 SPACE tests passed separately, and the continuation receipt records non-recurrence with versions (Python 3.12.13, pyproj 3.7.1, PROJ 9.5.1, SQLite 3.53.1) — establish the historical cause, not just current success. | Minimal import/order reproduction, loaded PROJ/GDAL/SQLite versions and file-descriptor state; correct a reproducible cause without suppressing CRS tests or declaring an unverified environment fix. 2026-09-10 bounded investigation delivered (dated section in the continuation receipt): the exact historical version combination reproduced clean across 400 CRS iterations, concurrent-process stress clean — leading hypothesis transient concurrent-access contention on the shared embedded proj.db; exact trigger honestly unexplained. 2026-09-11 follow-up probe (dated section in the receipt): combined ACT/SPACE/TIME CRS subsets in one pytest process ×8 (1,557 tests), intra-process thread hammering (~42,800 CRS ops) and a simultaneous pytest+thread storm — all clean on the current build (Python 3.12.11, SQLite 3.50.4); this weakens the internal-concurrency half of the hypothesis, while `journal_mode=delete` on the shared in-worktree proj.db plus live-observed co-tenant worktree edits during the clean runs keep external interference a demonstrated always-present factor; 2026-09-15 induced-lock probe (dated section in the receipt): a verified external SQLite `BEGIN EXCLUSIVE` lock on the shared embedded proj.db did NOT reproduce — database-bound CRS creation and authority lookups succeeded under the lock while ordinary SQLite readers in the same process were blocked (`database is locked`), so SQLite-level lock contention is ruled out as the trigger for PROJ CRS reads on this build (libproj's lock-bypass mechanism itself unresolved) and the causal chain narrows to I/O-class/file-content-level external interference (the historical text is a disk-I/O/SQLITE_IOERR-class error, orthogonal to the SQLITE_BUSY class); still open (no reproducer; induced-lock minimal case negative). [Receipt](GEO-INFER-TEST/docs/gnn_continuation_2026_09.md). |

The [database read guide](GEO-INFER-TEST/docs/native_io_profiles.md#diagnosing-a-proj-database-read-error)
explains why an exclusive lock can block an ordinary SQLite reader while
PROJ 9.5.1 succeeds. [Issue #72](https://github.com/ActiveInferenceInstitute/GEO_INFER/issues/72)
records a separate Linux descriptor-loss reproduction. The initiating event
in the historical run remains unknown.

### Minor — bounded single-session changes

| ID | Area / status | Bounded next step | Acceptance evidence / dependencies |
| --- | --- | --- | --- |
| **TEST-04** | TEST / advisor review repeat | [DEFERRED-VERIFY] The configured advisor exited with an error during the September GNN campaign so no advisor review ran (gnn_space_time_2026_09.md): repeat the advisor review when the service is available. | 2026-09-10 probe: the configured advisor is Cato via Codex CLI 0.153.2; ChatGPT-account auth rejects the gpt-5.2 slug (HTTP 400) and no OPENAI_API_KEY is configured, so no review could run — probe appended to the continuation receipt. Unblocking is an account-level auth decision (codex login --with-api-key). 2026-09-11 re-check: environment still exposes no OPENAI_API_KEY and the CLI auth state is unchanged — remains blocked on the account-level decision. 2026-09-15 re-check: environment still exposes no OPENAI_API_KEY — remains blocked, unchanged. |

## Completed-record reset (2026-09-11)

The delivered-capabilities table, the completed-audit log and the dated
receipt sections were cleared on 2026-09-11 as part of the repo-wide
scoping reset that precedes the fresh minor/medium/major pass over the
package and all 45 modules. All prior records remain restorable from git
history, and standing receipts live in `GEO-INFER-TEST/docs/` and the
CHANGELOG.
The fresh pass itself lands as `SCOPE-2026-09-11.md`.

## Campaign execution record (2026-09-11)

The full 189-item spec was executed the same day in six reviewed waves,
each pushed with CI green (probe-confirmed bug fixes; 82 silent-fabrication
fixes across 36 modules; packaging coherence with a single integration
re-lock; 21 test-gap closures; 29 docs/API-honesty fixes including the new
`validate_doc_imports.py` gate; 31 CI/structural items via
[PR #28](https://github.com/ActiveInferenceInstitute/GEO_INFER/pull/28)).
The campaign is recorded in CHANGELOG under
`## [0.2.0] - 2026-09-11 - repo-wide quality campaign`. All spec items are
delivered; the ledger's open rows below are the survivors.

---


## GNN interoperability follow-up (September 2026)

TEST-GNN-01 (Python 3.12 PROJ SQLite disk-I/O cause) is tiered **Medium** in
the open-work table above with the continuation-receipt evidence; this section
is retained only as a pointer for existing links.


## Scope pass (2026-09-15)

Docs-only truth pass at `main @ f5e5baf1` (clean tree; no code changes):
every open row above was re-verified against the tree and re-stated with
current evidence. Method, per-row dispositions and the fresh scoping items
live in [SCOPE-2026-09-15.md](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/8836e516bb7f3479cfa7bb4241700989b99de215/SCOPE-2026-09-15.md). Disposition summary:
SPACE-01, PLACE-V14 and PLACE-04 verified current and remain open on their
external blockers (hardware, licensed data, Windows runtime); CODE-01
verified current at `0e6a47d4` with a recorded 9-commit freshness residual;
REL-01 corrected — the `v0.2.0` tag exists and its release run succeeded,
so the residual is the go/no-go on the 18-commit post-tag delta; TEST-GNN-01
already carried the 2026-09-15 induced-lock probe outcome (SQLite lock
contention ruled out, hypothesis narrowed to I/O-class faults) and needed no
edit; TEST-04 re-checked and still blocked on the account-level advisor auth
decision. No rows were cleared this pass.

## Scope pass (2026-09-19)

Fresh 14-lane read-only scoping swarm against `main @ 07a5fe31` (v0.3.0 tip;
CI green at tip, run 35268910816): five package-level lenses (CI/gates,
packaging, docs-truth, test-estate, pipeline/perf/security) + nine module
batches over all 45 packages. Method, items, tiering and probes live in
[SCOPE-2026-09-19.md](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/8836e516bb7f3479cfa7bb4241700989b99de215/SCOPE-2026-09-19.md) — 78 items (1 Major, 14 Medium,
63 Minor); no prior-scope items re-opened; no TODO rows cleared or edited
this pass (the CI-01/REL-01 row update below lands with the first wave's
ledger commit).

Headline: **REL-01 residual changed.** v0.3.0 (tag at `07a5fe31`, local +
remote; CHANGELOG/CITATION.cff/manuscript consistent) published **no
wheels**: release.yml run 35274969824 concluded failure because its ci-gate
observed the tag-push CI (run 35274969748, same SHA) fail the
coverage-floor step — root cause is the tag-event `BASE_SHA` diff-scope
divergence (spec item CI-02). The v0.3.0 release object carries only the
manuscript PDF vs v0.2.0's 45 wheel assets, and tag `v0.2.1` has no GitHub
release object at all. Bounded path: land the CI-02 fix, then a
user-authorized release.yml `workflow_dispatch` re-run at `07a5fe31` (or a
dated no-wheel decision). Also recorded this pass: GNN pair-pin drift
(CI-05 — bump only through the SC-22 paired-custody ritual), test-contract
validator scan gaps (TST-01..03), and the full 78-item inventory.

## Wave closeout (2026-09-22)

The CI-01/REL-01 row update promised above, plus the supplement-wave
disposition, recorded at branch `wave/scope-2026-09-19` after reconciling
`origin/main` (merge `7f0dcdf7`).

- **REL-01/CI-01 (release)**: the durable half is landed — GS19-01's
  version-only hunk filter plus one bounded FAILED-SUITE retry in
  `GEO-INFER-TEST/check_coverage_floor.py` (commit `9267f33d`), and CI-02's
  tag-event diff-scope fix (commit `74c17323`). The recovery half remains
  open and owner-gated: v0.3.0 still ships zero wheels (run 35274969824,
  failure, no re-attempt); unblocking requires an authorized re-run of the
  failed validate job then release.yml's ci-gate, now complicated by the
  org migration (below). Row stays open on that external action.
- **Org migration completed in-tree**: the repository is
  `ActiveInferenceInstitute/GEO_INFER` (GitHub PR #34, merge `c3c8854a`);
  this branch swept the residual old-slug references (commit `771e1a42`),
  repointed the paired GNN interchange to
  `Generalized_Notation_Notation` @ `4b50307cb` through the merge, and the
  local remote now points at the underscore slug.
- **SCOPE-2026-09-19 supplement executed**: all 88 GS19 items are landed or
  verifiably already satisfied — the final residue lane (13 minor items +
  TST-08/M4-06) and the closeout wave (GS19-15/16/17/18/19/20/65/67/71/88
  plus the previously-missing halves of 38/51/63/84) landed in commits
  `3a1a135c`..`8f3e0154` on this branch. Wave P (GS19-04/05/28/29/34/36/39/74
  + the scheduled slow lane) landed via PR #35 (merge `6f8fd263`); the wave
  branch itself was never pushed as a branch and is obsolete — 2026-09-26
  reconciliation verified its only tree delta vs `main` is the stale
  `.github/gnn-pair.json` pin (main's newer cycle-29 pin wins).
- **Still open, external-blocked**: SPACE-01 (hardware), PLACE-V14
  (licensed data), PLACE-04 (Windows runtime), TEST-04 (advisor auth);
  TEST-GNN-01 remains Medium with its recorded investigation.

## Reconciliation pass (2026-09-26)

Fresh audit of both 2026-09-19 specs (78 main items + 88 GS19 items) against
`origin/main @ 5a1e3801` by two read-only audit lanes. Verdicts: 158 of 166
item-records DELIVERED (73 + 85; unique set is smaller after the addendum
overlap mapping). Six unique OPEN items and one EXTERNAL action remained;
all six OPEN items landed the same day (receipts below):

- **RESOLVED the same pass (2026-09-26/27)** — all six OPEN items landed:
  PR #40 (merge `a55a0460`) = this ledger + the DOC-05 stamp drop (main
  ci.yml run 36285058396 success); PR #41 (merge `fbf5681b`, lane t-0001
  `test-guards`) = TST-03 + M1-05 (155/155 touched-file tests green; local
  CI-gate battery replicated: diff-scoped ruff check + format, repo-wide
  src/tests surfaces, `validate_test_contracts --strict`); PR #42
  (merge `565aa438`, lane t-0002 `dep-truth`) = M5-03 + GS19-50 + GS19-87
  (cli import + 15 CLI tests + `SystemValidator.MIN_PYTHON == (3, 11)`;
  `validate_test_contracts --strict` green; `rewrite_readme_agents --check`
  green, 1617 files current). Both lane PRs had green pre-merge CI (runs
  36285562519 / 36285588084); their main push runs (36286371848 /
  36286450117) were CANCELLED by ci.yml cancel-in-progress when PR #43
  (GNN pair bump c30) pushed at 01:57Z; the successor run at tip
  `0b482cfa` (36287083986) re-measured the union — all substantive jobs
  success, slow-scheduled failed once on the ART VGG19 live-fetch flake
  (below) and passed on the bounded rerun (attempt 2, 02:32:42Z).
- **RESOLVED 2026-09-27 (owner-authorized)**: CI-01 ≙ GS19-01 v0.3.0 wheel
  re-release — tag-push validate attempt 2 green (run 35274969748), release
  run 35274969824 rerun green (ci-gate + release), the 45 wheels built as
  the run artifact `geo-infer-wheels` and attached to the release per the
  owner's go: `v0.3.0` now carries 46 assets (45 `.whl` + the manuscript
  PDF). Pipeline gap (wheels never reach the release object without a
  manual step) filed as **REL-02**.
- **Branch hygiene**: `wave/scope-2026-09-19` fully delivered via PR #35
  (`6f8fd263`); obsolete, retained for history. No repo TASKS.md exists
  (`git ls-tree -r main`); this TODO.md is the sole task ledger. No
  completed TODO rows were cleared this pass — REL-01 closed 2026-09-27
  (below); the remaining pre-existing open rows (SPACE-01, PLACE-V14,
  PLACE-04, CODE-01, TEST-GNN-01, TEST-04) are all externally blocked and
  verified still open; the three new self-serve rows (ANT-DEP-01,
  ART-FLAKE-01, REL-02) are filed in the Minor table.
- **Execution findings → new Minor rows `ANT-DEP-01` and `ART-FLAKE-01`
  (below)**: ANT's undeclared `geo_infer_math` test dep (the deleted
  availability guard masked it; resolves via workspace-wide sync today), and
  the ART `test_style_transfer.py` live VGG19 GCS download that flaked the
  scheduled slow lane (run 36287083986 attempt 1, network reset; rerun
  green).
- **Superseded 2026-09-27**: the cli.py:256/:340 geopandas sites (try/log-
  reraise wrappers) were recorded here as a verified non-defect; ModuleSweep
  and an independent advisory reclassified them as a half-finished M5-03
  cutover — filed as **HEALTH-01** (finish the cutover to match the landed
  :441/:572 treatment).

## Scope pass (2026-09-27)

Six-lane read-only scout fleet (DepSweep, FlakeHunter, WorkflowLens,
DocsTruth, ModuleSweep, AuditVerifier) against `main @ 27557432` plus two
implementation-verification passes; the integrated spec with per-item
evidence, probes and execution order is
[SCOPE-2026-09-27.md](https://github.com/ActiveInferenceInstitute/GEO_INFER/blob/8836e516bb7f3479cfa7bb4241700989b99de215/SCOPE-2026-09-27.md) — 19 items (3 Medium, 16 Minor).
AuditVerifier independently confirmed 13/14 of the 2026-09-26 dispositions;
its 1 REFUTE (DOC-05's bold-variant stamp family, invisible to the
plain-phrase probe) was fixed same-day. A 6/6 inline spot-check of other
DELIVERED verdicts also confirmed.

**Landed the same wave:**

- **ANT-DEP-01**: PR #47 (merge `4e592897`) — `geo-infer-math>=0.3.0` in
  ANT's integrations extra + workspace pin; `uv.lock` +2 lines; row deleted.
- **ART-FLAKE-01**: PR #46 (merge `a5dd2ccf`) — offline VGG19 fixture (real
  architecture, seeded local weights, URL/socket blockers assert); zero
  live-fetch sites left in ART tests; row deleted.
- **REL-02**: PR #48 — job-scoped `contents: write` on the release job;
  attach-wheels step gated on tag refs (warn+skip when the release object is
  absent — release-object creation stays an owner action); receipt check
  fails on a short asset count; contract pins mutation-verified. Residual:
  the manuscript PDF attach (REL-03). Row deleted.
- **CI-06**: PR #49 — scheduled runs get their own concurrency bucket
  (landed before the first scheduled fire, Mon 2026-09-28 06:00 UTC).
- **DOC-05 residue**: PR #50 (merge `f844c21e`) — all 8 bold-variant
  `**Last Updated**: 2026-02-24` stamps removed (5 already false per git
  log); `2026-02-24` now has zero hits repo-wide. Follow-up DOC-09 filed
  for the other-date stamp families.
- **FLK-01** (filed from FlakeHunter after `test_import_smoke_timeout_stops_descendants`
  blocked three CI runs on 2026-09-28 — runs 36361629171 ×2, 36363203677):
  PR #51 (merge `1f050175`) — 30 s latency-tolerant poll; the termination
  property is asserted in both spawn outcomes.

**Queued (15 rows below)**: REL-03, DEP-02 (Medium); CI-07, CI-08, CI-09,
DEP-03, FLK-02, FLK-03, FLK-04, TST-09, TST-10, HEALTH-01, DOC-06, DOC-07,
DOC-08, DOC-09 (Minor). HEALTH-01 supersedes the 2026-09-26
"verified non-defect" note below: ModuleSweep reclassified the
cli.py:256/:340 sites as a half-finished M5-03 cutover, and consistency
with the landed :441/:572 treatment argues for finishing it.

## Legacy sweep and closures (2026-10-01)

Full review of `main @ 510f1008` (local `main` == `origin/main`), followed by a
repository-wide legacy removal and modernization branch
(`review/2026-10-01-legacy-sweep`); details in `CHANGELOG.md` `[Unreleased]`;
current priorities and acceptance boundaries in the
[issue reconciliation ledger](GEO-INFER-INTRA/docs/releases/issue_reconciliation_2026_10.md).

**Closed rows (removed from the tables above):**

- **CI-07, CI-08, CI-09, REL-03**: delivered by PR #53 (tag-scoped release
  gate, target-keyed release queue, manuscript PDF attach, no import-probe
  push leg); contract pins present in `test_ci_workflow_contracts.py`.
- **FLK-02, FLK-03, FLK-04**: delivered by PRs #54/#59; the sweep further
  replaced OPS's sleep-assert with a deadline poll and made the PEP talent
  importer clock injectable.
- **TST-09, HEALTH-01**: delivered by PR #56. **TST-10**: PR #56 plus the
  sweep (SPACE io dead `HAS_*` guards and the anti-pattern docstring removed).
- **DEP-03**: retired at the root — module `requirements.txt` mirrors (and
  `setup.py` shims) are deleted and `validate_repo_contracts.py` now rejects
  them; `pyproject.toml` + `uv.lock` are the only dependency declaration.
- **DEP-02 / TST-11**: `validate_packaging.py` gains
  `validate_test_import_parity` (every third-party or sibling import under a
  module's `tests/`, including guarded, function-local and string-literal
  dynamic imports, must be declared as a runtime dep, an extra, or a PEP 735
  `[dependency-groups]` entry); the remaining undeclared test imports (HEALTH
  pyogrio, OPS and TEST workspace siblings) live in `test` groups with
  `[tool.uv.sources]` workspace pins. CI and the canonical sync command add
  `--all-groups`.
- **DOC-06**: `[Unreleased]` CHANGELOG section opened. **DOC-07**: ISA
  cross-reference repointed at `[0.2.0]`. **DOC-08**: CLAUDE.md "Module
  Themes" now mirrors the generated README theme table, which the generator
  enforces lists every module exactly once (RISK was missing).

**Still open:** DOC-09 (other-date
stamps), and the externally blocked Major/Medium rows.

## DOC-09 closure (2026-10-05)

Removed the 11 manually maintained `Last Updated` footers named in DOC-09.
Seven were stale after meaningful content changes; the other four were removed
to avoid maintaining dates separately from Git history. Narrative content,
examples, citations and links remain unchanged.

The INTRA template `last_updated` fields had already been removed in the
2026-10-01 documentation cleanup; those templates required no further change.
The October 1 open-status note above is retained as a historical statement.
