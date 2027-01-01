# Local gate

`scripts/gate.py` is the repository's gate entry point and the only place a
gate command is written down. An arm is a named list of commands; `ci.yml` and
the other workflows call the arms instead of repeating the commands, so a
workflow step and a local run are the same command by construction.
`GEO-INFER-TEST/tests/unit/test_gate_contracts.py` fails when a workflow copies
a gate command back into itself, when a workflow stops calling an arm, when two
arms own the same command, or when an arm loses a command whose flags a
workflow contract pins.

```bash
uv run --frozen python scripts/gate.py --list
uv run --frozen python scripts/gate.py lint
uv run --frozen python scripts/gate.py docs gates      # several arms in one run
uv run --frozen python scripts/gate.py fast
uv run --frozen python scripts/gate.py test-unit       # one matrix category
uv run --frozen python scripts/gate.py tests           # every category
uv run --frozen python scripts/gate.py gnn
uv run --frozen python scripts/gate.py manuscript      # all three producer/render arms
uv run --frozen python scripts/gate.py all
```

Every arm runs against one locked GEO workspace. By default
`scripts/gate.py` puts `.venv/bin` first on `PATH`. If you set
`UV_PROJECT_ENVIRONMENT`, keep it set for both `uv sync` and the gate.
Relative paths start at the workspace root. This lets two Python profiles
share a checkout while each uses its own installed dependencies. An arm
stops at its first failing command and prints that command.

## Arms

| Arm | CI source | Commands |
| --- | --- | --- |
| `lint` | `ci.yml`, `validate` job, `Run source runtime hygiene` | `ruff check .`, `ruff format --check .` |
| `docs` | `ci.yml`, `validate` job, `Run documentation gates` | `validate_documentation.py --strict`, `rewrite_readme_agents.py --check` |
| `fast` | `ci.yml`, `fast-contracts` job | the eight-file `--paths` selection |
| `gates` | `ci.yml`, `validate` job, `Run repository, model and secret gates` | repository contracts, packaging, logging hygiene, doc examples, skills, Active Inference contract, syntax, test contracts, model contracts, model audit, secret scan |
| `test-<category>` | `ci.yml`, `test` job, `Run ${{ matrix.category }} tests` | that category's `run_unified_tests.py` command; `test-h3` is `--h3-migration` |
| `gnn` | `gnn-interchange.yml`, `interchange` job | the paired GNN conformance validator |
| `manuscript-artifacts` | `ci.yml`, `manuscript` job, `Generate research artifacts` | the producer's verification sweep |
| `manuscript-convergence` | `ci.yml`, `manuscript` job, `Check published artifacts converge` | the producer's `--check` |
| `manuscript-render` | `ci.yml`, `manuscript` job, `Render the manuscript and run root profiles` | PDF render plus both `ROOT` profiles |

Three groups expand to leaves, so `all` never runs a command twice:

| Group | Leaves |
| --- | --- |
| `tests` | every `test-<category>` arm |
| `manuscript` | `manuscript-artifacts`, `manuscript-convergence`, `manuscript-render` |
| `all` | every leaf, in workflow order |

Steps whose command cannot be an arm keep it: the coverage floor needs the
event's base commit, and the research-custody and DuckDB-provisioning steps
need the CI filesystem. `test_ci_workflow_contracts.py` pins those as CI-only
and forbids every other gate command from appearing in `ci.yml`.

`gates` wraps each validator in `GEO-INFER-TEST/record_validation.py`, exactly
as the workflow does, so a local run leaves the same receipts under
`.geo-infer-test-results/` that CI uploads.

There is no `types` arm. `pyproject.toml` declares `[tool.mypy]` and a `mypy`
dependency, but no workflow runs a type check, so a type arm would invent a
contract instead of mirroring one.

## Measured wall time

One run of each arm on the host that prepared this entry point (macOS, arm64,
workspace `.venv` already synced, uv package cache warm). "Before" is the
command sequence the repository documented before this entry point existed:
the `## Canonical gate` block of `GEO-INFER-TEST/TESTING.md`, which listed the
same validators unwrapped, ran `validate_skills.py --check-xrefs` twice, and
had no fast or GNN arm at all. "After" is the arm, CI-wrapped, in one process.

| Arm | Before | After | What the difference is |
| --- | ---: | ---: | --- |
| `lint` | 1.02 s | 0.19 s | CI paid a whole-tree `ruff check .` (0.71 s) and a diff-scoped `ruff check`/`ruff format --check` (0.31 s); the arm pays one whole-tree check plus a whole-tree format check. |
| `docs` | 4.65 s, failing | 8.08 s, green | The two validators now run once, CI-wrapped (`record_validation.py` writes receipts), and the stale `.github/AGENTS.md` signpost they reported is fixed. The extra seconds are the receipt wrapper. |
| `fast` | 177.4 s | 155.5 s | The removed duplicate `validate_test_contracts.py --strict` was 1.90 s; the eight-file selection that dominates the arm measured 175.5 s before and 155.5 s after, so per-run variance (155–176 s observed) is larger than the dedupe saving. |
| `gates` | 341.5 s for the six validators alone | 570.8 s summed from eleven bounded runs | The arm runs the same commands, so there is no speed claim to make; the sum is per-command, not one arm process. |
| `gnn` | no local arm | 8.2 s (34.3 s on a loaded host) | A new arm, not a faster one: it runs the pinned conformance validator against a GNN checkout at `v5.0.3` (measurement-time pin; the current pin is `v6.0.0` per `.github/gnn-pair.json`). |
| `manuscript` (three arms) | no local arm | 147.1 s | Convergence check 1.1 s, PDF render 15.7 s, `ROOT manuscript-render` profile 6.2 s, `ROOT manuscript` profile 124.1 s. |
| `test-<category>` | no local arm | not measured | The full matrix is a CI lane (45 modules x six categories); it was not run here. |

Bounded runs are recorded with the exact command, not as a green arm. The
`gates` arm was stopped at `timeout 600` inside its first validator while other
work on the host held every core, so it is not reported as green. Each of its
commands was then run alone under `timeout 300` (600 for the model gates):

| Command | Wall time | Result |
| --- | ---: | --- |
| `python -m compileall GEO-INFER-*/src GEO-INFER-*/examples` | 0.2 s | green |
| `validate_repo_contracts.py --strict-source-language --strict-import-smoke` | 76.2 s | green |
| `validate_packaging.py --strict` | 5.9 s | green |
| `validate_logging_hygiene.py` | 3.8 s | green |
| `validate_doc_examples.py` | 218.2 s | green |
| `validate_skills.py --check-xrefs --warnings-fatal` | 0.1 s | green |
| `validate_active_inference_contract.py` | 11.6 s | green |
| `validate_test_contracts.py --strict` | 5.1 s | green |
| `validate_model_contracts.py --strict --seed 42` | 4.9 s | green |
| `run_model_audit.py --seed 42 --reproducible` | 3.8 s | green |
| `gitleaks detect --source . --config .gitleaks.toml --redact --verbose` | 241.0 s | green (896 commits, 1.25 GB, no leaks) |

Every `gates` command passed. The arm was measured as eleven bounded runs
rather than one process because other work held the host and a single arm run
crosses the ten-minute local ceiling; 570.8 s is the sum of those runs. Two
lanes were not completed locally: the `tests` matrix and the `manuscript-artifacts`
arm's `--verify --rerun-verification` group sweep. The four render legs (convergence,
render, `ROOT manuscript-render`, `ROOT manuscript`) were completed, and the
render produced `output/pdf/GEO-INFER_combined.pdf` from the 11 published
sections.


## What an arm does not cover

A hosted runner supplies things this host has or has not. These CI surfaces
have no arm because they need a hosted-only dependency; they are listed so a
green local gate is never read as a green CI:

- `validate` job coverage floors (`check_coverage_floor.py --base/--head`) need the
  event's base commit; the module-list measurement is a CI event artifact.
- `build-smoke` builds and installs all wheels outside the checkout, with both
  interpreter legs.
- `process-contracts-windows` runs on `windows-latest`.
- `optional-data-services` needs disposable PostGIS, Redis and MinIO services.
- `import-probes.yml`, `dependency-audit.yml`, `companion-releases.yml`,
  `container-profiles.yml` and `release.yml` own their own environments.
- `workflow-lint` runs `actionlint`, which CI installs from a pinned release.
- The secret-scan command is in `gates`, but the pinned `gitleaks` binary is a
  host prerequisite; the arm fails with the required version rather than
  skipping the scan.

## CI lanes

`ci.yml` keeps its weekly Monday 06:00 UTC `schedule`, `workflow_dispatch` and
`v*` tag trigger; job-level `if:` conditions choose what each event runs.

- Default pull requests to `main`/`develop` run `paired-interchange`,
  `validate`, `fast-contracts`, `workflow-lint`, `test`, `manuscript` and
  `optional-data-services`. Apply `ci:full` before pushing the next commit to
  the PR branch so the `synchronize` event includes `build-smoke` and
  `process-contracts-windows`. Opening or reopening a labeled PR also opts
  in. Adding or removing a label alone leaves the current run unchanged.
- Pushes to `main`/`develop`, branch `workflow_dispatch` and the weekly
  schedule run all validation jobs, including both `build-smoke` interpreter
  legs.
- Coordinated release tags run the full category matrix and the Windows
  process contract on the exact tagged revision. `release.yml` builds and
  verifies the wheels, so tag CI skips `build-smoke`. The manuscript job
  renders the PDF that the release attaches from the gate-validated run.
- Calendar snapshot tags (`vYYYY.MM.DD` or `vYYYY.MM.DD.N`) also skip the
  category matrix and the Windows process contract. Both tag lanes use the
  same classification for tag pushes and CI dispatches at a tag.
- `homeward.yml` is dispatch-only and cancels a superseded run in the same ref
  with one `concurrency` group keyed on `github.ref`.

## GNN companion conformance

The `gnn` arm mirrors the required fleet check, not a new contract:

- Pin file: `.github/gnn-pair.json`, schema `gnn-importer-pin/v1`.
- Pin: `ActiveInferenceInstitute/Generalized_Notation_Notation` at `v2026.12.12`,
  revision `20989d4af4b57e8afcce95bf1106c8ccf980c253`.
- Reader: `python -m gnn.importers check --repo . --require-pointer
  --workflow .github/workflows/gnn-interchange.yml --job interchange`, run by
  the pinned checkout's interpreter. It is the estate's single pin reader: the
  arm asserts no pin shape and no pointer text of its own.
- Workflow: `.github/workflows/gnn-interchange.yml`; job key `interchange`;
  the required check name `gnn conformance (pinned)` is the `3.12` matrix leg,
  and the `3.11` leg reports as `gnn interchange (3.11)`.
  Each leg runs GEO with its matrix interpreter and the pinned GNN exporter
  in a separate Python 3.12 environment.
- Caller: `ci.yml` job `paired-interchange` (`uses: ./.github/workflows/gnn-interchange.yml`).
- Validator: `GEO-INFER-TEST/validate_gnn_interchange.py --gnn-repo … --gnn-python … --output …`.
- The workflow runs this arm, not its own copy of the command: `geo/.venv/bin/python
  geo/scripts/gate.py gnn --gnn-repo "$PWD/gnn" --gnn-python
  "$PWD/gnn/.venv/bin/python" --output receipts/interchange.json
  --expect-geo-revision "$GITHUB_SHA"`. The arm runs the reader, then performs
  every receipt assertion the job used to inline: schema `1.0`, success, both
  exact revisions (GNN against the pin the reader reports, GEO against the
  event's candidate), both clean worktrees, complete execution custody, and
  each retained artifact digest against its bytes. The arm launches the GEO
  consumer with the selected workspace Python and checks the interpreter
  path recorded in `geo_execution.executable`. The imported TEST package must
  report the same candidate revision, raw `uv.lock` digest and dirty state as
  the selected checkout. A clean run must have an empty changed-file inventory.
  Two environments can use the same base Python and install different packages.
  Use a fresh `--output`
  path. The validator refuses an existing receipt or its sibling
  `<receipt-stem>-artifacts` directory. Choose a new path to retry an
  interrupted run with artifacts but no receipt.
- [`.github/GNN.md`](../../.github/GNN.md) records what the job parses and what
  it deliberately does not cover.
- `.github/companion-releases.json` (schema `geo-infer-companion-releases/v1`)
  is the release-facing companion identity (`5.0.1`), not the importer pin. A
  reviewed importer pin may run ahead of the published companion, and neither
  file substitutes for the other.

A local paired-arm run on 2026-12-09 at GEO_INFER
`f2e3aa966f7ebe8b77daced57966ab5c9e6fbc70` against GNN
`574a43ed25670d52e1e6c0a8418ab25cb2f47041` passed with both worktrees clean.
The retained `receipts/interchange.json` has `success: true`,
`custody_complete: true` and sha256
`165243f87769905ed59174b776fa6871acb56308c580f3b618f50353de83f3da`. The
receipt itself stays untracked; this line is the recorded evidence.

The arm needs a GNN checkout at the pinned revision and that checkout's own
interpreter with the `geo-infer` extra:

```bash
export GEO_INFER_GNN_REPO=/path/to/Generalized_Notation_Notation
uv sync --project "$GEO_INFER_GNN_REPO" --locked --python 3.12 --extra dev --extra geo-infer
uv run --frozen python scripts/gate.py gnn
```

It runs the shared reader against the pin, the pointer and every `*.gnn.md`,
then verifies the checkout revision, the receipt's success flag, both recorded
revisions, execution custody, every retained artifact digest, and a clean
worktree pair. `--allow-dirty` permits a non-publication run on a dirty tree.
The two GEO records must still agree.

This repository's workflows use `astral-sh/setup-uv` directly; they do not use
the shared `ActiveInferenceInstitute/.github/.github/actions/setup-python-uv`
composite action, so this gate documents no pin for it.

## Manuscript render

The `manuscript` arm runs the repository's own producer and render path:

- `docs/manuscript/generate_research_artifacts.py` is the only producer of
  variables, captions, the figure registry and resolved manuscript copies.
- `scripts/render_manuscript_pdf.py` is the only render script; it hydrates the
  evidence bundle, combines the published sections in `docs/manuscript/SYNTAX.md`
  order, and runs Pandoc, `pandoc-crossref` and XeLaTeX fail-closed.
- The arm requires `pandoc`, `pandoc-crossref` and `xelatex` on `PATH`; the
  render script names any missing tool and fails.
- The two `ROOT` profiles run after the PDF exists: `manuscript-render` reads
  the produced artifacts, `manuscript` is the ordinary regression profile.
  Running them before a render measures the CI job's own ordering, so the arm
  keeps it.

## Adding an arm

Add the commands to `ARMS` in `scripts/gate.py` with the workflow step that
owns them, then extend
`GEO-INFER-TEST/tests/unit/test_gate_contracts.py`. A command that is not in
the workflow, a gate that appears in two jobs, or a command owned by two arms
fails that test.
