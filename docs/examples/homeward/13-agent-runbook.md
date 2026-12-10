# The one-prompt agent runbook

`AGENT_PROMPT.md` is a block of text you paste into a coding agent. The agent clones the repository, installs only what Homeward needs, runs the one-command check, serves the results dashboard on the local machine, confirms that the page answers, and reports what happened. This page walks through the prompt step by step, says why each step is there, shows what a good report contains, and explains how the prompt is kept true to the repository.

The report an agent writes describes a finite illustrative model run on declared assumptions. It says nothing about real salmon, float32 arithmetic beyond the checked identity, or the Lean formalization, and the prompt requires the agent to say so.

## Where this lives

- [`GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md): the prompt, its rationale section and its failure table.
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

The agent needs `git`, `curl`, internet access to GitHub and PyPI, and macOS or Linux (Windows through WSL). uv provisions Python itself.

The repository pins uv to exactly 0.13.7 in `uv.toml` (`required-version = "==0.13.7"`), and uv refuses any other version. So the prompt tells the agent to check `uv --version` first and, if uv is missing or another version, to install the pinned one from the versioned installer URL and put it first on `PATH`. That installs beside any other uv and removes nothing. Without this step the first `uv` command fails with a version message that a fresh agent may not recognize.

The prompt also says what is optional and what is expensive. `ffmpeg` only adds an MP4. The first install downloads JAX and pymdp, so the prompt allows several minutes and about 3 GB of disk. It tells the agent that every uv command prints a harmless warning about `uv.toml` and `[tool.uv]` both setting `index` and `constraint-dependencies`, so the agent does not report it as a failure.

### 2. Get the code

A shallow clone (`git clone --depth 1`) of the repository. If a `geo_infer` directory already exists, the agent clones into a new name instead of reusing or deleting it, and treats that directory as the repository root for every later step. A shell that does not keep its working directory between commands must `cd` first each time. The prompt says so because agents often lose their working directory.

### 3. Install only what this example needs

One command, the same one `local_check.py` prints when its preflight fails:

```bash
uv sync --package geo-infer-act --extra examples --extra gnn
```

`--extra examples` adds Pydantic 2 for the study inputs. `--extra gnn` provides `geo_infer_time`, which `run_gnn_inference` imports; without it the run stops with `No module named 'geo_infer_time'`. The tests need more extras (`dev` and `integrations`), and those are deliberately not part of the prompt. The prompt installs this one package and two extras, not the whole workspace.

### 4. Run the check

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs --json
```

`--no-sync` stops uv from changing the environment the previous step built. `--output` puts everything under `cascadia_outputs` inside the clone, and `--json` makes the last line of output one JSON object that the agent can parse. The prompt says the run takes one to two minutes (31 to 37 seconds on an idle machine and 72 seconds on a busy one in the checks behind these pages). It prints one `PASS` or `FAIL` line for each of the stages `preflight`, `homing`, `reference_events`, `gnn_provenance`, `figures`, `retained_study` and `dashboard`, then `PASSED` or `FAILED`.

The exit status carries meaning, and the prompt spells out what to do with each:

| status | meaning | what the agent does |
| --- | --- | --- |
| 0 | every stage passed | continue |
| 1 | a stage failed; the dashboard is still built and shows the failure | continue to the serve step and report the failure |
| 2 | preflight failed or an argument is unusable; nothing else ran | run the install command it prints, never `pip install` into system Python, and repeat |

Repeating a run into the same directory is safe. If the `dashboard` stage failed there is no page, and the agent skips the serve, verify and screenshot steps.

### 5. Serve the dashboard in the background

```bash
nohup uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
  --output cascadia_outputs --serve-only --port 8765 < /dev/null \
  > cascadia_outputs/server.log 2>&1 &
```

The server is the Python standard library, bound to 127.0.0.1 with no option for another address. `nohup` and the redirections keep it alive after the agent's command returns. The agent waits for a `READY` line (or an `error` line) in the log, up to ten seconds, and stops if neither appears. The log shows the dashboard URL and the server's PID, which is also written to `cascadia_outputs/server.pid`. If an earlier attempt left a server running, the agent stops it with `kill $(cat cascadia_outputs/server.pid)` first. If port 8765 is in use, the agent leaves the program that holds it alone and starts again with `--port 0`, which picks a free port.

### 6. Verify it

```bash
curl -s -o cascadia_outputs/curl_check.html -w 'HTTP %{http_code}\n' URL
grep -c homeward-dashboard-schema cascadia_outputs/curl_check.html
```

The agent expects `HTTP 200` and a count of 1. The marker `homeward-dashboard-schema` is in the page, so a count of 1 shows the server returned the dashboard and not an error page. In a check for this page, serving a finished run this way gave HTTP 200 and a count of 1, and `kill` on the recorded PID ended the server with a `STOPPED` line in its log. Anything else means the dashboard is not being served, and the agent shows both outputs and the log and stops.

### 7. Optional screenshot

Only if the agent already has a browser tool or Playwright. The prompt says not to install one, and, if there is none, to report the step as not run and not to describe how the page looks. This keeps an agent from inventing a visual description of a page it never saw.

### 8. Report

The agent reads `summary.json`, `diagnostics.json`, the `gnn_export` and `gnn_pin` keys of `run_manifest.json`, and `local_check.json`, and then writes the report described next.

## What a good report contains

The report follows the dashboard's own headings, in order, with one or two plain sentences per section and only numbers read from the files:

| dashboard section | what the agent states |
| --- | --- |
| Verdict | how many checks passed; entry to Rowdy Creek (expected step 23, 138 hours); home (expected step 26); the proven lower bound (13); final posterior on home and the natal stream; the maximum identity gap (expected below 1e-5); the light-cone violation list (expected empty); the GNN tag and revision; whether `gnn_pin.matches` is true |
| The journey | the kind of water the true fish was in, stage by stage, with the steps it left the sea, entered the natal stream and reached home |
| Typed H3 network map | the cells coloured by role, and that the step slider moves the belief and true position |
| How the fish decides, one step at a time | the six moves in the agent's own words |
| Belief, free energy and expected free energy over time | how the posterior on home and the free energy move, and the action counts |
| Checks | every run check and every stage, naming any that failed |
| The model | the GNN v1 specification behind the run: sizes and the A, B, C, D, E matrices |
| The retained seed study | what the 2026-10-12 edition records and its caveat |
| Files in the run directory | that they carry SHA-256 digests and whether any digest mismatched |
| What this does and does not establish | restated in the agent's own words |

It also gives the URL, the absolute path of `dashboard.html` (which opens from disk without the server), the PASS and FAIL table, where to read more (`docs/examples/homeward/README.md` in the clone), how to stop the server, and three lists: what ran and passed, what failed or was skipped, and what the run does not establish.

For the reference run the values the agent should find are these. They come from the run files and the manifest, so an agent can check each one:

```text
entered the natal creek   step 23  (138 hours at six hours per step)
reached home             step 26
proven lower bound       13 steps
identity gap             5.6e-7, below the 1e-5 limit
light-cone violations    none
gnn_pin.matches          true, tag v6.0.0
checks on the Verdict    17 of 17: 11 run checks and the 6 stages that finished before the dashboard
```

A different JAX build can move float diagnostics by about 1e-7. The exact first update, the discrete trajectory and the homing events do not change.

## Guardrails, and what they prevent

| rule in the prompt | what it prevents |
| --- | --- |
| do not modify tracked files, push or open pull requests | an agent "fixing" a failing check by editing fixtures, or publishing results |
| show the command and relevant output for every step | a report that claims success without evidence |
| if a step fails, stop, show the full error and diagnose from the reference page | an agent working around a failure and reporting a clean run |
| leave a program that holds the port alone | killing someone else's process |
| clone into a new name when the directory exists | deleting a user's checkout |
| never `pip install` into system Python | a broken environment that preflight then cannot diagnose |
| do not describe the page if no screenshot was taken | invented visual claims |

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

- It does not run the example's tests, the GNN re-export or the Lean checks. The prompt's own rationale says those are separate, optional workflows.
- It does not guarantee a screenshot. The step is conditional on a tool the agent already has.
- It is not an authentication of the run. A passing report shows the example computed what it was specified to compute, with the identities that the checks cover.

## Adapting the pattern to another example

A one-prompt runbook for a new example needs the same parts: prerequisites with a pinned tool version, a clone, one install command that matches the example's check, the check with `--json`, a loopback server with a marker, a verification by `curl`, a conditional screenshot, a report that follows the results page's headings, guardrails, a failure table and a test that ties them to the code. [Extending Homeward and writing your own example](11-extending-and-experiments.md) gives the full pattern.

## Related

- [Run Homeward and read its results](02-quickstart.md) for the manual route and the options.
- [Output files and the results dashboard](08-outputs-and-dashboard.md) for the sections the report walks through.
- [Verification](09-verification-and-tests.md) for the stages and reference constants.
- [Extending Homeward and writing your own example](11-extending-and-experiments.md) for adapting this pattern.
- Repository reference: [`AGENT_PROMPT.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md), [`cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`cascadia_workflow.md`](../../../GEO-INFER-ACT/docs/cascadia_workflow.md).
