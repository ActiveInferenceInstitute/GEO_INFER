# The one-prompt agent runbook

`AGENT_PROMPT.md` is a block of text you paste into a coding agent. The agent clones the repository, installs only what Homeward needs, runs the one-command check, serves the results dashboard on the local machine, confirms that the page answers, and reports what happened. This page walks through the prompt step by step, says why each step is there, shows what a good report contains, and explains how the prompt is kept true to the repository.

The report an agent writes describes a finite illustrative model run on declared assumptions. It says nothing about real salmon, float32 arithmetic beyond the checked identity, or the Lean formalization, and the prompt requires the agent to say so.

## Where this lives

- [`GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md): the prompt and its runbook notes.
- [`GEO-INFER-ACT/examples/cascadia/local_check.py`](../../../GEO-INFER-ACT/examples/cascadia/local_check.py): the command the prompt runs, its options and exit codes.
- [`GEO-INFER-ACT/examples/cascadia/homeward_dashboard.html`](../../../GEO-INFER-ACT/examples/cascadia/homeward_dashboard.html): the page whose headings the report follows.
- [`GEO-INFER-ACT/tests/integration/test_cascadia_local_check.py`](../../../GEO-INFER-ACT/tests/integration/test_cascadia_local_check.py): the tests that tie the prompt to the repository.
- [`uv.toml`](../../../uv.toml): the pinned uv version.
- Reference: [`GEO-INFER-ACT/docs/cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md) and [`GEO-INFER-ACT/docs/cascadia_workflow.md`](../../../GEO-INFER-ACT/docs/cascadia_workflow.md).

## What the prompt is for

Running a research example involves a dozen small decisions: which tool version, which extras, where output goes, whether a server is already running, what counts as success. The prompt writes those decisions down so that an agent can follow them without improvising, and so that a human can read the agent's report and trust what it says.

Three properties are designed in:

- **Contained.** The agent does not modify tracked files, push or open pull requests. Output goes to one directory inside its own clone, and the server binds 127.0.0.1 only.
- **Evidence-bearing.** The agent must show the command and the relevant output for every step and must not claim a step passed without its output.
- **Honest about scope.** The report ends with what ran, what failed or was skipped, and what the run does not establish.

The prompt file also carries a one-sentence form for agents that can fetch a URL: it tells the agent to open the raw file, read the fenced text block and follow it exactly. A test requires that URL to name the real path of the file.

## The steps, and why each exists

### 1. Prerequisites

The agent needs `git`, `curl`, internet access to GitHub and PyPI, and macOS
or Linux (WSL on Windows). uv provisions Python. Allow about 3 GB of free space
for the first install. The MP4 requires an available `ffmpeg` with working
H.264 encoding.

### 2. Get the code

Use a requested checkout without changing its branch or overwriting local
work. Otherwise clone into a fresh directory. Record `git rev-parse HEAD` and
`git status --short`. To reproduce a specified commit, fetch and detach at
that revision only in the fresh clone. Use the same root for later commands.

### 3. Install only what this example needs

Check `uv --version` against `required-version` in `uv.toml`. If the installed
version differs or is missing, the prompt downloads the versioned installer,
installs under `outputs/homeward-uv` in the clone, and prepends that directory to
the shell's `PATH`. Repeat the `PATH` change if the command runner starts a new
shell. Install the example from the lockfile.

```bash
uv sync --locked --package geo-infer-act --extra examples --extra gnn
```

The `examples` extra adds Pydantic 2 for study inputs, and `gnn` provides
`geo_infer_time`. The tests also use the `dev` and `integrations` extras.

### 4. Run the check

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs --json
```

`--no-sync` uses the environment from the previous step. The run prints a line
for each attempted stage and a final JSON object. Read the exit status and the
report for the current attempt.

| Status | What to do |
| --- | --- |
| 0 | Continue after all stages passed. |
| 1 | Report the failed stages. Serve the page if the current report includes its path. |
| 2 | Read the environment or argument error and fix it before retrying. Use the locked sync for missing dependencies or a pymdp version mismatch. |

Every new attempt needs a fresh or empty output directory. If publication
failed, use stdout, including the recovery instructions and `report_error`.
A report at an occupied destination belongs to an earlier attempt.

### 5. Serve the dashboard in a managed terminal

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
  --output cascadia_outputs --serve-only --port 0 --json
```

Read the URL, `READY` line, launch identifier and page digest from this
serving session. Verify `verification` is `bound`. An `UNVERIFIED` warning
means the report cannot substantiate a passing result. If the launch does
not announce readiness within 30 seconds, inspect the session before retrying.
Stop with Ctrl-C in the serving terminal. A stale PID file alone cannot
identify a server after a crash or forced shutdown.

### 6. Verify it

With `URL` set to the printed loopback dashboard URL, verify HTTP 200, one
dashboard marker, and a byte-for-byte match to the local file.

```bash
curl --noproxy 127.0.0.1 --connect-timeout 5 --max-time 30 -sS \
  --output cascadia_outputs/curl_check.html --write-out 'HTTP %{http_code}\n' "$URL"
grep -c homeward-dashboard-schema cascadia_outputs/curl_check.html
cmp cascadia_outputs/dashboard.html cascadia_outputs/curl_check.html
```

### 7. Optional screenshot

If an available browser tool or Playwright can load the served page or the
local file, compare the prior and posterior at step 8, then inspect the
home probability on arrival and at the final step. Check action rankings at
step 32. Visit Compare, Experiment and Evidence. Return to Journey at the home
step to capture the screenshot. Report unavailable checks explicitly.

### 8. Report

Read the CLI report, the successful homing attempt's simulation files and
provenance, and the dashboard's embedded `homeward-data` JSON. Report any
failed or skipped steps and the page path or verified URL when available.

## What a good report contains

Begin with the difference between arriving and recognizing home. Explain
the four views. Include the historical cases and seeds available in Compare,
the offline design workflow and the opt-in local app. Report the following
topics using only recorded values.

| dashboard section | what the agent states |
| --- | --- |
| Verdict | how many checks passed; entry to Rowdy Creek (expected step 23, 138 hours); home (expected step 26); the proven lower bound (13); final posterior on home and the natal stream; the maximum identity gap (expected below 1e-5); the light-cone violation list (expected empty); the GNN tag and revision; whether `gnn_pin.matches` is true |
| The journey | the kind of water the true fish was in, stage by stage, with the steps it left the sea, entered the natal stream and reached home |
| Typed H3 network map | the cell roles and slider, and the expected-free-energy scores and habit prior at the home step |
| How the fish decides, one step at a time | the six moves in the agent's own words |
| Belief, free energy and expected free energy over time | how the posterior on home and the free energy move, and the action counts |
| Checks | every run check and every stage, naming any that failed |
| The model | the GNN v1 specification behind the run: sizes and the A, B, C, D, E matrices |
| The retained seed study | what the 2026-10-12 edition records and its caveat |
| Files in the run directory | that they carry SHA-256 digests and whether any digest mismatched |
| What this does and does not establish | restated in the agent's own words |

The report also gives the checkout SHA, CLI stage table, absolute output paths, verified URL and screenshot if available, and the stop method. The page opens from disk. For the walkthrough, see [Homeward](README.md).

For the reference run the values the agent should find are these. They come from the run files and the manifest, so an agent can check each one:

```text
entered the natal creek   step 23  (138 hours at six hours per step)
reached home             step 26
network lower bound      13 steps from prior support, 14 from the sea
identity gap             5.6e-7, below the 1e-5 limit
light-cone violations    none
gnn_pin.matches          true, tag v2026.12.12
CLI stage report         7 of 7 stages
dashboard verdict        applicable checks and 6 stages before construction
```

A different JAX build can change floating-point diagnostics. Verify the events and trajectory for the version you ran.

## Guardrails, and what they prevent

| rule in the prompt | what it prevents |
| --- | --- |
| do not modify tracked files, push or open pull requests | an agent "fixing" a failing check by editing fixtures, or publishing results |
| show the command and relevant output for every step | a report that claims success without evidence |
| report the failed step and continue available verification | a clean report based on an incomplete run |
| use a free loopback port and stop only the current launch | interference with another process |
| clone into a new name when the directory exists | deleting a user's checkout |
| never `pip install` into system Python | a broken environment that preflight then cannot diagnose |
| report the screenshot as skipped when no existing browser can open the page | invented visual claims |

## How the prompt stays true

A prompt that names a flag or a heading that no longer exists is worse than none. `test_cascadia_local_check.py` fails when:

- the sync command in the prompt does not name `--package geo-infer-act` or names an extra the package does not declare;
- a path under `GEO-INFER-ACT/` does not exist;
- the install command, the clone command or the uv version differs from `local_check.INSTALL_COMMAND`, from the pin in `uv.toml` or from the installer URL;
- the expected events in the prompt differ from `local_check.EXPECTED_EVENTS`;
- the prompt uses an option the `local_check.py` parser lacks, or omits `--output`, `--json`, `--serve-only` or `--port`;
- a stage name, the default port, the `READY` prefix, the dashboard marker or the PID file name is missing from the prompt;
- the first words of any `<h2>` in the dashboard template do not appear in the prompt.

The documentation tests add one more tie: the prompt must name `docs/examples/homeward/README.md`, and this page and the quickstart must name `AGENT_PROMPT.md`.

So adding a dashboard section means adding its first words to the prompt's walk-through, and changing a reference event means changing the prompt along with the other places listed in [Verification](09-verification-and-tests.md).

## What the prompt does not do

- It does not run the example's tests, the GNN re-export or the Lean checks. The runbook notes link to those separate workflows.
- It does not guarantee a screenshot. The step is conditional on a tool the agent already has.
- It is not an authentication of the run. A passing report shows the example computed what it was specified to compute, with the identities that the checks cover.

## Adapting the pattern to another example

A one-prompt runbook for a new example needs the same parts: prerequisites with a pinned tool version, a clone, one install command that matches the example's check, the check with `--json`, a loopback server with a marker, a verification by `curl`, a conditional screenshot, a report that follows the results page's headings, failure handling and a test that ties the workflow to the code. [Extending Homeward and writing your own example](11-extending-and-experiments.md) gives the full pattern.

## Related

- [Run Homeward and read its results](02-quickstart.md) for the manual route and the options.
- [Output files and the results dashboard](08-outputs-and-dashboard.md) for the sections the report walks through.
- [Verification](09-verification-and-tests.md) for the stages and reference constants.
- [Extending Homeward and writing your own example](11-extending-and-experiments.md) for adapting this pattern.
- Repository reference: [`AGENT_PROMPT.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md), [`cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`cascadia_workflow.md`](../../../GEO-INFER-ACT/docs/cascadia_workflow.md).
