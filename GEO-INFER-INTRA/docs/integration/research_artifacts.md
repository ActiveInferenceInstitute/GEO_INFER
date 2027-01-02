# Reusable research figures and publication artifacts

The repository's manuscript producer is
`docs/manuscript/generate_research_artifacts.py`. It measures the current source,
resolves authored tokens, draws four figures, and records executed verification
separately from repository file counts. Generated files belong under ignored
`output/`; authored Markdown and bibliography remain the reviewable sources.

## Build and check a clean publication

At the GEO_INFER root, define the
[platform-aware `geo_paper` helper](../../../docs/guides/research-workflow.md#set-up-the-python-command).
Use it for the full sweep so Linux child processes inherit the native I/O
profile. Commit source changes first. Refresh and review the four
generator-owned metadata fields and commit only `docs/manuscript/config.yaml`
if it changed.

```bash
geo_paper docs/manuscript/generate_research_artifacts.py --refresh-config
git diff -- docs/manuscript/config.yaml
```

### Prepare the full test environment

A minimal installation can render a preview while lacking the dependencies
needed by individual test suites. For the eleven groups, follow the
[CPU workspace installation](../../../README.md#choose-an-installation-profile)
and the [native I/O profile](../../../GEO-INFER-TEST/docs/native_io_profiles.md).
The Linux CI runner uses [reference BLAS](../../../.github/actions/provision-pytensor-blas/action.yml)
for PyTensor. With its development libraries installed, match the CI settings
in the shell that will launch the tests.

```bash
export PYTENSOR_FLAGS=blas__ldflags=-lblas
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 NUMEXPR_NUM_THREADS=1
```

If Python packages are shared between environments, check the interpreter
and its console scripts before launching the full measurement. The runner
tests invoke both pytest entry points from that interpreter's scripts
directory. The ART tests exercise neural style transfer even though regular
map generation can run without TensorFlow.

```bash
geo_paper - <<'PYTHON'
import os
import sys
import sysconfig
from importlib.util import find_spec
from pathlib import Path

scripts = Path(sysconfig.get_path("scripts"))
print("Interpreter", sys.executable)
suffix = ".exe" if os.name == "nt" else ""
missing = [str(scripts / (name + suffix)) for name in ("pytest", "py.test")
           if not (scripts / (name + suffix)).is_file()]
for name in ("duckdb", "geoalchemy2", "selenium", "tensorflow", "torch"):
    if find_spec(name) is None:
        missing.append(name)
if missing:
    raise SystemExit("Missing " + ", ".join(missing))
PYTHON
```

This quick check covers common setup failures. It tests package discovery,
so run the full suites to establish that native libraries and models work.

Before going offline, provision DuckDB's signed HTTPFS and Spatial extensions
for the Python environment, OS and architecture that will run the tests.
Run this once per runtime and keep the same home directory for the test run.

```bash
geo_paper GEO-INFER-DATA/provision_duckdb_spatial.py
```

Check for `"status": "verified"` and `"extension": "spatial"` in the JSON
result. A successful import of DuckDB alone does not exercise the extension.

### Measure and check the publication revision

Run both commands from the clean revision. The first requests a fresh
measurement. The second checks the resulting bundle without running tests.

```bash
geo_paper docs/manuscript/generate_research_artifacts.py \
  --full-validation --publication --rerun-verification
geo_paper docs/manuscript/generate_research_artifacts.py --check --publication --full-validation
```

Run the second command again after a clean template render. Keep the
original checkout, working directory and local attempts. The check compares
the full command list and source identity and reopens the outer group
receipts and hashed logs. It starts no tests. Inspect nested results
separately for case counts. A seven-group measurement
requires `--check --publication` without `--full-validation`. Ordinary
`--check` remains available to inspect a preview without requiring local
execution logs. For an archive transferred to another machine, use the
[template receipt verifier](manuscript_rendering.md#verify-an-archived-attempt).

On a slower CPU, add `--module-timeout 3000` to the full measurement
command if a large module such as ACT reaches its deadline. The option
forces a fresh run. It accepts 600 through 3000 seconds per module for
unit, integration and performance tests. Each category still has one hour.
The verification JSON records the exact commands. Report the chosen
deadline alongside elapsed times when comparing runs. The standard
deadline remains 600 seconds and the H3 command is unchanged.

COMMS integration tests open a real loopback WebSocket. To run a local
client alongside other services, create
`WebSocketAPIManager(system, host="127.0.0.1", port=0)` with a running
communication system. After `await manager.start()`, use
`manager.bound_port` for the client and call `await manager.stop()` in
a `finally` block. This lets the operating system reserve a free port.

The explicit metadata commit reaches a fixed point because the manuscript's
source date excludes config-only commits. Any subsequent source change requires
a new refresh. `--allow-dirty` is a development rendering option; it cannot be
combined with `--publication`. A carried verification record keeps its original
source identity, tier, and measured-elsewhere status.

## Trace a full-validation result

Start with `output/data/research_verification.json`. The first seven groups
check repository and model contracts. The four additional groups launch
the unified runner for unit, integration, performance and H3 checks.
The outer command's exit code describes the group. Use the nested run for
case counts. H3 runs three validators and reports no pytest cases.

Keep `.geo-infer-test-results/runs/` with the measured bundle. Each attempt
has its own `receipt.json`, `stdout.log` and `stderr.log`. For a pytest
category, follow a `--junitxml` path from the outer log to the child run's
`summary.json`. Check the revision, working directory, selected cases and
reported failures before comparing results. A later run replaces the summary
at the top level. The per-run summaries retain the earlier measurements.

A failed publication attempt leaves the previous generated bundle in place.
Read the new run's logs before using a PDF or verification record already
on disk. After correcting a failure, rerun the whole publication command.

## Verify a shared environment

A shared editable install can point to a different GEO_INFER checkout. Run the
scripts from the checkout you intend to measure in a fresh process. The CLI
loads that checkout's test runner first. If you see a runner mismatch, check
the active environment and restart any long-lived Python session.

Open `output/data/research_verification.json` and follow each `results[].receipt`
relative to the repository root. A path like `../other/attempt.json` belongs
outside this checkout. Keep that record for diagnosis and use `--verify
--rerun-verification` to measure again. Older preview records may omit these
paths. Publication generation reruns the selected groups and checks each
outer attempt's
command, working directory, clean Git revision, outcome and capture status.
The full publication procedure above selects all eleven groups.

`--check` writes nothing. It compares the current Git commit when available,
source fingerprint, tracked
config metadata, and verification summary, then verifies every delivered figure,
data table, resolved manuscript file, and supporting evidence file against its
recorded SHA-256. Missing files, changed bytes, duplicate figure identifiers,
unsafe artifact names, symlinked files, and incomplete digest sets fail the
check. These hashes establish byte consistency; they are not a signature or
independent scientific validation.

## Figure bundle contract

Each figure has four files in `output/figures/`:

| Format | Purpose |
| --- | --- |
| PNG | Fixed-DPI manuscript rendering, with enforced print dimensions |
| SVG | Editable vector artwork with text, title, description and source identity |
| JSON | Typed tables and explicit measurement semantics |
| CSV | Flat table rows with table name, source commit and source hash |

`figure_registry.json` retains the primary PNG's `filename` and `sha256`, plus
`label`, `caption`, `alt_text`, and `generated_by`. Its additive `artifacts` list
records each companion's filename, media type, and SHA-256. Companion files
must be regular files in the registry's directory. SVG exports omit a build
timestamp and use a source-derived identifier salt. Their text remains text,
which supports editing and assistive readers; this does not establish a tagged
PDF accessibility certification.

The JSON schema is `geo-infer-manuscript-figure-data/v1`. The top-level fields
are `source_commit`, `source_hash`, `figure_label`, `measurement`, and `tables`.
The inventory and research-spine tables expose module/package identity,
source/test file counts, declared theme, and research-spine membership. The
validation figure exports test-directory categories and repository surfaces.
The graphical abstract exports module themes and one row per command group
in `tables.verification_groups`. Its seven or eleven rows follow the tier of
the recorded measurement, including when a preview carries earlier results.
Missing groups appear as `not-run`. A timeout has its own status and counts
as a failure in the aggregate verification totals.

File counts are implementation surfaces. They do not measure test coverage,
executed cases, model quality, causal validity, or forecasting skill. Theme
membership is an editorial classification. Read the source-bound verification
record and actual runner receipts for execution evidence.

`output/data/research_manifest.json` lists resolved manuscript paths and an
`artifact_sha256` mapping covering all delivered dependencies other than the
manifest itself. The figure registry binds captions and alt text as well as
the figures; the manifest binds that registry and the resolved bibliography.
Retain this entire bundle when sharing a PDF so its measurements remain
inspectable and reusable.

Bibliography preflight checks the resolved top-level text in memory and the
authored module chapters that the PDF renderer appends after the catalog.
Fatal preflight findings stop before verification and output writes. The
post-generation audit and `--check` apply the same citation scope.
Module chapters are appended literally; generated variable substitution applies
to the top-level manuscript files.

## Visualization and profiling interfaces

For reusable map construction, use the owning `GeoArt` APIs described in
[geospatial visualization](../geospatial/visualization/index.md). Discover
their current signatures through `geo-infer catalog ART`, then
`geo-infer describe`. Python scripts, persistent CLI sessions, MCP `geo_call`,
and module skills share the same public methods and object handles.

Use [backend profiling](backend_profiling.md) for actual workload execution and
read-only hotspot reports. Python 3.15 tracing and sampling have different
measurement units; neither an instrumented profile nor the repository surface
charts establish a throughput improvement. Keep successful and failed receipts
with their original artifact bytes.
