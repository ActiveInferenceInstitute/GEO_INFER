# Run Homeward and read its results

A full Homeward run takes about 35 seconds on the machine used to write these pages,
once its packages are installed. This page gives two ways to run it, a coding agent
following one prompt and a short list of shell commands, then shows what a passing run
prints, where the files land, how to open the results dashboard offline or serve it,
and what to read first in the output.

The run reproduces one simulated fish under declared assumptions. Nothing in it is
fitted to fish telemetry, so a pass shows that the model and the code agree with
their recorded reference, not that real salmon behave this way.

## What you need

| Need | Detail |
| --- | --- |
| Operating system | macOS or Linux; on Windows use WSL |
| Tools | `git` and `curl`; `uv` at exactly 0.13.7 |
| Network | GitHub and PyPI for the first install; nothing after that, and the dashboard makes no network request |
| Disk and time | the agent prompt budgets about 3 GB and several minutes for the first install, because it downloads JAX and pymdp (`jaxlib` alone is about 370 MB) |
| Optional | `ffmpeg`, which only adds an MP4 of the belief animation |

Python is not a separate requirement: `uv` provisions it (`.python-version` is
3.12), and the first stage of the run, `preflight`, refuses to continue below
Python 3.11. The repository pins the tool in `uv.toml` with
`required-version = "==0.13.7"`, and `uv` stops on any other version. If your `uv`
differs, install the pinned one beside it:

```bash
curl -LsSf https://astral.sh/uv/0.13.7/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv --version
```

The last command should print `uv 0.13.7`.

## Route 1: give an agent the prompt

[`AGENT_PROMPT.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md)
holds one fenced text block for a coding agent (Claude Code, Codex, Cursor or
similar) on a machine with `git`, `curl` and internet access. It has eight steps:

1. check prerequisites, including the pinned `uv`;
2. clone the repository;
3. install only what the example needs;
4. run `local_check.py` and read the stage lines;
5. serve the dashboard on `127.0.0.1` in the background;
6. check with `curl` that it answers with HTTP 200;
7. take a screenshot, only if a browser tool is already present;
8. report from the run files, with explicit lists of what passed, what failed and
   what the run does not establish.

It pushes nothing and modifies no tracked file; its writes go to `cascadia_outputs`
inside the clone, plus caches and installs under your home directory. An agent that
can fetch URLs needs one sentence, given at the top of the prompt file: open the
file's raw URL, read the fenced block and follow it exactly. [The one-prompt agent
runbook](13-agent-runbook.md) explains each step and its guardrails.

## Route 2: the commands

Run them from a shell. The first block fetches the code and installs the example's
packages (`--extra examples` adds Pydantic 2 and `--extra gnn` adds
`geo_infer_time`, which the run imports):

```bash
git clone --depth 1 https://github.com/ActiveInferenceInstitute/geo_infer
cd geo_infer
uv --version
uv sync --package geo-infer-act --extra examples --extra gnn
```

The second block runs the check, with everything written under `cascadia_outputs`
in the clone (a git-ignored path):

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs
```

`--no-sync` runs in the environment that the `uv sync` line built, without syncing
again. Every `uv` command prints a warning that `uv.toml` and `[tool.uv]` in
`pyproject.toml` both set `index` and `constraint-dependencies`; it is harmless.

### What a pass looks like

On the machine used to write these pages the run took 37 seconds from an installed
environment, almost all of it in the `homing` stage (the prompt says about one
minute). The output is one line per stage, then the report location:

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
| `retained_study` | the retained 2026-10-12 seed-study archive re-hashes and its summaries agree; this is custody and consistency, not a fresh replay |
| `dashboard` | builds `dashboard.html` from the run files and the stage records |

If `preflight` fails, nothing else runs. If `homing` fails, `reference_events`,
`gnn_provenance` and `figures` are skipped, while `retained_study` and `dashboard`
still run so that the page shows the failure. The stages are described further in
[Verification: checks, tests and gates](09-verification-and-tests.md).

### Exit status

| Status | Meaning |
| --- | --- |
| 0 | every stage passed (with a server, after it was stopped) |
| 1 | a stage failed; `local_check.json` and, if the run files exist, `dashboard.html` are still written |
| 2 | not ready or unusable arguments: `preflight` failed, an unknown option, a busy or out-of-range port, or `--serve-only` with no dashboard |

### Options

| Option | Effect |
| --- | --- |
| `--output DIR` | where outputs go; the default is a directory in the system temp folder (`cascadia_local_check`), so a bare run leaves nothing in the checkout |
| `--no-figures` | skip figure drawing and the `figures` stage; one run here took 19 seconds and wrote no `figures/` directory |
| `--serve` | after the stages, serve `DIR` on `127.0.0.1` until Ctrl-C or `kill` |
| `--serve-only` | serve the `dashboard.html` of an earlier run and run no stage |
| `--port N` | server port (default 8765; 0 picks a free one); allowed only with a serve option, otherwise the parser exits with status 2 |
| `--open` | also ask the default browser to open the URL; implies `--serve` |
| `--json` | print one JSON object as the last line of standard output |

Repeating a run into the same directory is safe.

## Open or serve the dashboard

`dashboard.html` is one file with its data and figures inside it. It makes no network
request, so opening it from disk works: in a browser, open the absolute path that the
run printed, for example `file:///path/to/cascadia_outputs/dashboard.html`.

To serve it instead, start the server in the background, wait for its `READY` line,
and check it with `curl`:

```bash
nohup uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
  --output cascadia_outputs --serve-only --port 8765 \
  < /dev/null > cascadia_outputs/server.log 2>&1 &
for i in 1 2 3 4 5 6 7 8 9 10; do
  grep -q -e '^READY' -e '^error' cascadia_outputs/server.log && break
  sleep 1
done
cat cascadia_outputs/server.log
```

The log then shows the URL and the server's process id. This example comes from a
server started with `--port 0`, so the port is the one the system chose; the process
id differs on every run:

```text
dashboard URL: http://127.0.0.1:39815/dashboard.html
READY serving /path/to/cascadia_outputs on 127.0.0.1:39815 (pid 29930); stop with Ctrl-C or `kill 29930`
```

```bash
curl -s -o cascadia_outputs/curl_check.html -w 'HTTP %{http_code}\n' http://127.0.0.1:8765/dashboard.html
grep -c homeward-dashboard-schema cascadia_outputs/curl_check.html
```

Expect `HTTP 200` and a count of `1`. The server binds `127.0.0.1` only and has no
option for another address. If port 8765 is taken, start it again with `--port 0`
and use the URL in the new log. Stop the server with the process id it saved:

```bash
kill $(cat cascadia_outputs/server.pid)
```

Its log then ends with `STOPPED: server on 127.0.0.1:PORT closed` and the pid file
is removed. After a `kill -9` the pid file is stale, so check it with
`kill -0 $(cat cascadia_outputs/server.pid)` before reusing it. `--serve` does the
whole thing in one command (stages, then the server).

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
  server.pid, server.log       only while or after a server runs there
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

It has ten sections:

| Section | What it shows |
| --- | --- |
| Verdict | pass or fail, the headline events beside their documented values, versions and digests |
| The journey | where the fish really was, step by step, by role of cell |
| Typed H3 network map | the 26 cells by role, the belief and the true cell at each step, a step slider |
| How the fish decides, one step at a time | the six operations of one step ([05](05-simulation-loop.md)) |
| Belief, free energy and expected free energy over time | posterior mass, free energy, risk and ambiguity, the chosen action |
| Checks | run checks, file and digest checks, and the stages |
| The model: GNN v1 specification | sizes and the A, B, C, D, E matrices |
| The retained seed study | the 2026-10-12 study and its caveat ([10](10-seed-study.md)) |
| Files in the run directory | every file with its SHA-256 and manifest status |
| What this does and does not establish | the limits of the run |

[Output files and the results dashboard](08-outputs-and-dashboard.md) reads it
section by section. The reference trajectory in numbers, and why step 23 and step 26
are what they are, is in [The closed simulation loop](05-simulation-loop.md); the
cells it moves through are in [The river network and its H3
cells](03-river-network-and-h3.md).

## If something fails

The prompt file ends with a longer "If it fails" table. The usual causes:

| Symptom | Cause and fix |
| --- | --- |
| `uv: command not found` | Put `$HOME/.local/bin` first on `PATH` after installing, or open a new shell |
| `Required uv version ==0.13.7 does not match the running version` | Another `uv` comes first on `PATH`; install the pinned one as shown above |
| Exit status 2 and `preflight` names missing packages or a pymdp version other than 1.0.5 | Run the `uv sync` line from the repository root, then the check with `uv run --no-sync` |
| `preflight` reports `missing Python package 'geo_infer_time'` | The sync lacked `--extra gnn` |
| `--port` rejected with status 2 | `--port` needs `--serve` or `--serve-only` |
| `--serve-only` says `dashboard.html does not exist` | The run did not build it, or `--output` differs between the two commands |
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
