# Run Homeward and read its results

Choose the [single agent prompt](13-agent-runbook.md) for a full setup or use
the manual steps below for the read-only example. The full setup also prepares
a pinned exporter, runs two short trajectories, checks their replay and starts
a separate browser app that can execute new experiments.

The run reproduces one simulated fish under declared assumptions. Nothing in it is
fitted to fish telemetry, so a pass shows that the model and the code agree with
their recorded reference, not that real salmon behave this way.

## What you need

| Need | Detail |
| --- | --- |
| Operating system | macOS or Linux; on Windows use WSL |
| Tools | `git` and `curl`; `uv` at exactly 0.13.7 |
| Network | GitHub and PyPI for initial setup, including the optional exporter. Open a saved dashboard offline. |
| Disk and time | Allow several GB and time for the locked environment, JAX, pymdp and the separate exporter |
| Optional | `ffmpeg` with H.264 encoding for the optional MP4 |

Python is not a separate requirement: `uv` provisions it (`.python-version` is
3.12), and the first stage of the run, `preflight`, refuses to continue below
Python 3.11. The repository pins the tool in `uv.toml` with
`required-version = "==0.13.7"`, and `uv` stops on any other version. If your `uv`
differs, use the clone-local installer below after cloning.

## Route 1: give an agent the prompt

[`AGENT_PROMPT.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md)
holds one fenced text block for a coding agent (Claude Code, Codex, Cursor or
similar) on a machine with `git`, `curl` and internet access. It has eight steps:

1. Check prerequisites.
2. Use the requested checkout or make a fresh clone. Record the SHA and local changes.
3. Check the pinned uv version and install the example from the lockfile.
4. Run `local_check.py` and read the stage lines.
5. Serve the verified file on `127.0.0.1` and check its bytes over HTTP.
6. Prepare the exporter, run the small paired design, replay it and launch the app.
7. Exercise the five views and check the displayed calculations in a browser.
8. Report results, URLs, output paths, checks and restart commands.

Add **reference only** to skip step 6. The prompt uses an isolated virtual
environment and preserves prior runs. Keep its `LAB` directory to restart.
For an unpublished build, supply its checkout or Git bundle and the matching
prompt. The public branch may contain an earlier version.
[The agent guide](13-agent-runbook.md) explains the checks and service lifetimes.

## Route 2: the commands

Use a requested checkout as it stands, or start with the fresh clone below.
For an exact revision, set `REVISION` to its full commit ID. In the new clone,
run `git fetch --depth 1 origin "$REVISION"` and `git switch --detach FETCH_HEAD`.
Confirm `git rev-parse HEAD` and record `git status --short`. A changed working
tree requires its own source digests to reproduce it.

```bash
git clone --depth 1 https://github.com/ActiveInferenceInstitute/geo_infer
cd geo_infer
git rev-parse HEAD
uv --version
```

If uv is missing or differs from the pin in `uv.toml`, install the pinned version in this clone.

```bash
mkdir -p outputs/homeward-uv
curl -fLSs https://astral.sh/uv/0.13.7/install.sh -o outputs/homeward-uv/install.sh
UV_UNMANAGED_INSTALL="$PWD/outputs/homeward-uv" sh outputs/homeward-uv/install.sh
export PATH="$PWD/outputs/homeward-uv:$PATH"
uv --version
```

Install from the committed lockfile. The `examples` extra adds Pydantic 2 and
`gnn` adds `geo_infer_time`.

```bash
uv sync --locked --package geo-infer-act --extra examples --extra gnn
```

Run the check with `cascadia_outputs` as the git-ignored output directory.

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs
```

`--no-sync` runs in the environment that the `uv sync` line built, without syncing
again. Every `uv` command prints a warning that `uv.toml` and `[tool.uv]` in
`pyproject.toml` both set `index` and `constraint-dependencies`; it is harmless.

### What a pass looks like

On the machine used to write these pages the run took 37 seconds from an installed
environment, almost all of it in the `homing` stage. The output is one line per stage, then the report location:

```text
PASS  preflight             1.77s
PASS  homing               34.02s
PASS  reference_events      0.00s
PASS  gnn_provenance        0.00s
PASS  figures               0.00s
PASS  retained_study        0.25s
PASS  dashboard             0.03s
dashboard at /path/to/cascadia_outputs/dashboard.html
PASSED: report at /path/to/cascadia_outputs/local_check.json
next steps:
  - open /path/to/cascadia_outputs/dashboard.html in a browser (the page needs no network), or serve it on 127.0.0.1 with ...
  - read the run's numbers in /path/to/cascadia_outputs/homing/summary.json
```

The `figures` stage only checks that the figure files exist, so it takes no time;
the figures are drawn inside `homing`. The seven stages, in order:

| Stage | What it checks |
| --- | --- |
| `preflight` | Python 3.11 or newer, every third-party package the run imports, pymdp at exactly 1.0.5, the retained archive, a writable output directory |
| `homing` | runs `cascadia_homing.run`: compile the network, check the GNN source, run the pymdp closed loop, analyse, draw figures, with process seed 7 |
| `reference_events` | the fish enters Rowdy Creek at step 23 and reaches home at step 26, the proven lower bound is 13 steps, the prior light cone has no violation, the pymdp identity gap is below 1e-5 |
| `gnn_provenance` | the committed GNN export record names the revision pinned in `.github/gnn-pair.json` and came from a clean GNN checkout |
| `figures` | the seven figure files exist and are non-empty (the MP4 is optional) |
| `retained_study` | the extracted files from the retained 2026-10-12 archive match their manifest hashes, and the summary checks pass |
| `dashboard` | builds `dashboard.html` from the run files and stage records and passes its applicable run checks |

If `preflight` fails, nothing else runs. If `homing` fails, `reference_events`,
`gnn_provenance` and `figures` are skipped, while `retained_study` and `dashboard`
are still attempted. If the page was built, it shows the failure. The stages are described further in
[Verification: checks, tests and gates](09-verification-and-tests.md).

### Exit status

| Status | Meaning |
| --- | --- |
| 0 | every stage passed (with a server, after it was stopped) |
| 1 | A stage or publication failed, or a saved page is unverified. Read the JSON on stdout before looking for the report. |
| 2 | not ready or unusable arguments: `preflight` failed, an unknown option, a busy or out-of-range port, or `--serve-only` without an output directory containing a dashboard |

### Options

| Option | Effect |
| --- | --- |
| `--output DIR` | where outputs go. A new run without `--output` gets a fresh system temporary directory |
| `--no-figures` | skip figure drawing and the `figures` stage; one run here took 19 seconds and wrote no `figures/` directory |
| `--serve` | after the stages, serve `DIR` on `127.0.0.1` until Ctrl-C or `kill` |
| `--serve-only` | serve an earlier `dashboard.html`. Requires an explicit `--output DIR` |
| `--port N` | server port (default 8765; 0 picks a free one); allowed only with a serve option, otherwise the parser exits with status 2 |
| `--open` | also ask the default browser to open the URL; implies `--serve` |
| `--json` | print one JSON object as the last line of standard output |

Every new check needs a fresh or empty output directory. Use the same path
to serve its page. Choose another path for each retry. If publication fails,
`--json` includes `report_written`, `report_error` and any recoverable staging
path. An occupied destination keeps the original attempt intact.

## Open or serve the dashboard

Open the absolute path to `dashboard.html` in a browser, for example
`file:///path/to/cascadia_outputs/dashboard.html`. The page works offline.
Keep it beside `homing/` for its relative downloads and animation links.

To serve a completed run, keep this command running in a terminal.

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs --serve-only --port 0
```

Set `URL` in a second terminal to the loopback dashboard URL printed by the
server.
Require HTTP 200, one dashboard marker and a byte-for-byte match.

```bash
curl --noproxy 127.0.0.1 --connect-timeout 5 --max-time 30 -sS \
  --output cascadia_outputs/curl_check.html --write-out 'HTTP %{http_code}\n' "$URL"
grep -c homeward-dashboard-schema cascadia_outputs/curl_check.html
cmp cascadia_outputs/dashboard.html cascadia_outputs/curl_check.html
```

Press Ctrl-C in the serving terminal to stop. The server prints `STOPPED` and
removes its PID file. Use `--serve --port 0` to run the stages and start the
server in one command.

## Where the outputs land

```text
cascadia_outputs/
  dashboard.html               the results page
  local_check.json             stage records, dashboard path and next steps
  homing/                      the run directory
    closed_loop.json           the full trace
    diagnostics.json           per-step expected free energy terms
    summary.json               headline events and checks
    domain.json                the typed network and exact model tables
    run_manifest.json          versions, digests and a file listing
    smith_river_homing.gnn.md  the GNN source the run used
    figures/                   six PNGs and belief_animation.gif, plus .mp4 with ffmpeg
  retained/                    the retained 2026-10-12 seed-study archive, extracted
  server.pid                   only while this server owns its PID file
```

The fields of each file are in [Output files and the results
dashboard](08-outputs-and-dashboard.md). The same run directory, without the
wrapper, comes from the simulation script alone:

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/cascadia_homing.py --no-figures --output homing_only
```

It took 18 seconds here and prints seven summary values (`entered_natal_step`,
`reached_home_step`, `home_lower_bound_steps`, `final_posterior_home`,
`final_posterior_natal`, `max_pymdp_identity_gap` and `prior_light_cone_violations`)
before it lists what it wrote. Without `--output` it writes to
`GEO-INFER-ACT/examples/outputs/cascadia_homing`, also a git-ignored path. `--steps N`
shortens the run. `--gnn-repo`, `--gnn-python` and `--refresh-fixtures` belong to the
fixture-refresh workflow, which needs a clean GNN checkout, and are not part of this
quickstart ([GNN specification, export and provenance](07-gnn-and-provenance.md)).

## Read the results

Read three things, in this order.

### 1. The stage lines

All seven `PASS` and exit status 0.

### 2. The headline numbers

`summary.json` holds them. A shell one-liner prints the ones the check asserts:

```bash
python3 -c "
import json
s = json.load(open('cascadia_outputs/homing/summary.json'))
for k in ('entered_river_step', 'entered_natal_step', 'reached_home_step',
          'home_lower_bound_steps', 'prior_light_cone_violations',
          'max_pymdp_identity_gap', 'final_posterior_home'):
    print(k, s[k])
"
```

The reference run prints `entered_river_step 1`, `entered_natal_step 23`,
`reached_home_step 26`, `home_lower_bound_steps 13`, an empty
`prior_light_cone_violations` list, `max_pymdp_identity_gap` of about `5.6e-07` (the
check requires it below `1e-5`) and `final_posterior_home` of about `0.99998`. A step
is six hours, so step 23 is hour 138.

### 3. The dashboard

Start with the five views.

| View | First exercise |
| --- | --- |
| Journey | At step 8 compare the predicted distribution with the posterior. At steps 26 and 47 compare the true location with the measured confidence in home. |
| Model | At step 0 read A[1, 0]. Follow the likelihood 9/16 through the update to 18/19. Preview all four actions. |
| Compare | Choose the same seed in two recorded conditions. Watch for a different path even with the same seed. |
| Experiment | Choose a preset, inspect the workload and save a portable design. Use the local app for execution. |
| Evidence | Inspect the action scores, model, numerical checks, historical study, provenance and file digests. |

### Run a new experiment from the browser

After the reference check, start the optional application in its own terminal.

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/homeward.py app \
  --output outputs/homeward-experiments --port 0 --reference cascadia_outputs
```

Use the URL from this process and keep the terminal open. Omit `--reference`
to make a new reference run. The application accepts bounded simulation
designs. The offline file and `--serve-only` stay read-only. See the
[experiment guide](11-extending-and-experiments.md) for the CLI, exporter
setup and checks.

[Output files and the results dashboard](08-outputs-and-dashboard.md) reads it
section by section. The reference trajectory in numbers, and why step 23 and step 26
are what they are, is in [The closed simulation loop](05-simulation-loop.md); the
cells it moves through are in [The river network and its H3
cells](03-river-network-and-h3.md).

## If something fails

Start with the first error in the current attempt.

| Symptom | Cause and fix |
| --- | --- |
| `uv: command not found` | Run the clone-local installer above and prepend `$PWD/outputs/homeward-uv` to `PATH` in this shell |
| `Required uv version ==0.13.7 does not match the running version` | Another `uv` comes first on `PATH`; install the pinned one as shown above |
| Exit status 2 and `preflight` names missing packages or a pymdp version other than 1.0.5 | Run the `uv sync` line from the repository root, then the check with `uv run --no-sync` |
| `preflight` reports `missing Python package 'geo_infer_time'` | The sync lacked `--extra gnn` |
| `--port` rejected with status 2 | `--port` needs `--serve` or `--serve-only` |
| `--serve-only` says `dashboard.html does not exist` | The run did not build it, or `--output` differs between the two commands |
| Occupied output | Select a fresh directory and keep the previous attempt intact. |
| `UNVERIFIED` while serving | Check the report and bound files. Reproduce the reference in a fresh directory if any are unavailable. |
| `reference_events` fails | The model, the fixtures or the pymdp/JAX build changed; report the table and the dashboard, and do not edit `GEO-INFER-ACT/examples/cascadia/data/` to make it pass |

Never `pip install` into the system Python: the supported path is `uv` with the
pinned versions.

## What a pass does and does not mean

A pass shows that this checkout compiles the typed network, reproduces the recorded
trajectory (entry at step 23, home at step 26, bound 13), keeps pymdp's numbers
within 1e-5 of an exact calculation, matches the pinned GNN export record and
re-hashes the retained study. It is one trajectory from one process seed. It does not
establish anything about real salmon, about float32 arithmetic on other hardware, or
about the Lean formalization, and it does not replay the seed study.
[Homeward at a glance](01-overview.md) lists the non-claims.

## Where this lives

- `GEO-INFER-ACT/examples/cascadia/local_check.py`: the seven stages, the options
  and the exit statuses; `--help` prints all three.
- `GEO-INFER-ACT/examples/cascadia/cascadia_homing.py`: the simulation script, with
  `run` and `analyze`.
- `GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md`: the agent prompt and its
  failure table.
- `GEO-INFER-ACT/examples/cascadia/homeward_dashboard.py` and
  `homeward_dashboard.html`: the page builder and its template.
- `uv.toml` and `.python-version` at the repository root: the pinned `uv` and the
  default Python.
- `.gitignore`: ignores `/cascadia_outputs/` and `GEO-INFER-*/examples/outputs/`.

## Related

- Previous: [01 Homeward at a glance](01-overview.md). Next:
  [03 The river network and its H3 cells](03-river-network-and-h3.md).
- [08 Output files and the results dashboard](08-outputs-and-dashboard.md): each
  file and each section of the page.
- [09 Verification: checks, tests and gates](09-verification-and-tests.md): what
  each check means and how to run the tests.
- [13 The one-prompt agent runbook](13-agent-runbook.md): the prompt step by step.
- Reference: [Cascadia river homing](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md),
  [Cascadia workflow](../../../GEO-INFER-ACT/docs/cascadia_workflow.md) and
  [Cascadia dashboard](../../../GEO-INFER-ACT/docs/cascadia_dashboard.md).
