# Run the Cascadia ("Homeward") example with an agent

Copy the block below into a coding agent (Claude Code, Codex, Cursor or similar)
on a machine with `git`, `curl` and internet access to GitHub and PyPI. It
clones the repository, installs only what the example needs, runs the example
and the retained-study validation, serves a results dashboard on this machine,
checks that it answers, and reports what actually happened. It pushes nothing and
writes nothing outside its own clone, apart from caches and installs under your
home directory: uv's package cache, the Python that uv provisions, matplotlib's
font cache (and uv itself, if it has to be installed).

If your agent can fetch URLs, this one sentence is enough: "Open
https://raw.githubusercontent.com/ActiveInferenceInstitute/GEO_INFER/main/GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md,
read the fenced text block in it, and follow it exactly." The block below holds
the same instructions in full, for agents that cannot fetch.

What the example is: an adult salmon returns from the Pacific up the lower
Smith River (Del Norte County, California) to its natal stream, Rowdy Creek. It
never observes its position, only a noisy habitat cue and a noisy natal-odor
cue. One generative model is expressed as typed Python over real H3 geometry,
as a GNN v1 specification, and (in fep_lean) as checked Lean theorems; this run
exercises the Python and GNN planes with pymdp 1.0.5. The habitat and odor
rules are declared assumptions, not parameters fitted to fish telemetry. See
[`docs/cascadia_river_homing.md`](../../docs/cascadia_river_homing.md).

````text
You are setting up and running the Cascadia river-homing ("Homeward") example
from GEO-INFER on this machine, serving its results dashboard, and reporting
exactly what happened. Do not modify tracked files, do not push, and do not open
pull requests. Never claim a step passed without its output: show the command
and the relevant output for every step. If a step fails, stop, show the command
and its full error, diagnose from GEO-INFER-ACT/docs/cascadia_river_homing.md,
and say what you could not verify.

1. Prerequisites. Need: git, curl, and internet access to GitHub and PyPI, on
   macOS or Linux (on Windows use WSL). uv provisions Python itself.
   This repository pins uv to exactly 0.13.7 in `uv.toml`, and uv refuses any
   other version, so check `uv --version` first. If uv is missing or reports
   another version, install the pinned one
   (curl -LsSf https://astral.sh/uv/0.13.7/install.sh | sh), put it first on PATH
   for this shell (export PATH="$HOME/.local/bin:$PATH") and confirm
   `uv --version` prints 0.13.7. That installs beside any other uv and removes
   nothing. ffmpeg is optional (it only adds an MP4). The first install
   downloads JAX and pymdp (jaxlib alone is about 370 MB), so allow several
   minutes and about 3 GB of free disk. Every uv command prints a warning that
   `uv.toml` and `[tool.uv]` in pyproject.toml both set `index` and
   `constraint-dependencies`; it is harmless, so do not report it as a failure.

2. Get the code:
   git clone --depth 1 https://github.com/ActiveInferenceInstitute/geo_infer
   cd geo_infer
   If a geo_infer directory already exists here, clone into a new directory name
   instead of reusing or deleting it, and `cd` into that directory: it is the
   "repository root" in every later step. Run each later command from there; if
   your shell does not keep the working directory between commands, start each
   one with `cd` into that directory.

3. Install only what this example needs, with this one sync (uv provisions Python):
   uv sync --package geo-infer-act --extra examples --extra gnn

4. Run the check from the repository root. Everything goes under cascadia_outputs
   inside the clone, and the last line of output is one JSON object:
   uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs --json
   In one to two minutes it prints one PASS or FAIL line per stage (preflight,
   homing, reference_events, gnn_provenance, figures, retained_study, dashboard),
   then PASSED or FAILED. It compiles the typed H3 network from the retained
   NHDPlus HR flow lines, runs the pymdp closed loop, compares the run with the
   documented reference events and the GNN pin, re-validates the retained
   2026-10-12 seed study, and builds the dashboard.
   Exit status 0: every stage passed. Exit status 1: a stage failed; the dashboard
   is still built from the run's files and shows the failure, so continue with
   step 5 and report the failure. Exit status 2: preflight failed or an argument
   is unusable, and nothing else ran; it lists what is missing, so run the install
   command it prints from the repository root (never pip install into the system
   Python) and run this step again. Repeating the run into the same directory is
   safe. If the dashboard stage failed there is no page: skip steps 5 to 7.

5. Serve the dashboard in the background. The server binds 127.0.0.1 only; its log
   and its PID file stay inside cascadia_outputs. If a server from an earlier
   attempt of yours is still running there (cascadia_outputs/server.pid exists),
   stop it first with `kill $(cat cascadia_outputs/server.pid)`:
   nohup uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs --serve-only --port 8765 < /dev/null > cascadia_outputs/server.log 2>&1 &
   Wait for its READY line, then read the log:
   for i in 1 2 3 4 5 6 7 8 9 10; do grep -q -e '^READY' -e '^error' cascadia_outputs/server.log && break; sleep 1; done; cat cascadia_outputs/server.log
   If neither a READY nor an error line appeared within the ten seconds, show the
   log and stop: do not go on to step 6.
   The log shows "dashboard URL: http://127.0.0.1:PORT/dashboard.html" and a READY
   line with the server's PID, which the server also writes to
   cascadia_outputs/server.pid. If the log instead says port 8765 is already in
   use, leave the program that holds it alone and start the server again with
   --port 0 (the system picks a free port); use the URL in the new log.

6. Verify it, with the URL from the log in place of URL:
   curl -s -o cascadia_outputs/curl_check.html -w 'HTTP %{http_code}\n' URL
   grep -c homeward-dashboard-schema cascadia_outputs/curl_check.html
   Expect HTTP 200 and a count of 1. Anything else means the dashboard is not
   being served: show both outputs and the server log, and stop.

7. Only if you already have a browser tool or Playwright (do not install one): open
   the URL, wait for the page to load, save a full-page screenshot to
   cascadia_outputs/dashboard.png and look at it. Otherwise report this step as
   not run, and do not describe how the page looks.

8. Report. Read cascadia_outputs/homing/summary.json and diagnostics.json, the
   gnn_export and gnn_pin keys of cascadia_outputs/homing/run_manifest.json, and
   cascadia_outputs/local_check.json. Then give the user:
   - the URL, and that cascadia_outputs/dashboard.html (give its absolute path)
     opens in a browser without the server;
   - the PASS/FAIL table from step 4;
   - a walk through the dashboard, one or two plain sentences per section, using
     only numbers you read from those files:
     Verdict: how many checks passed, and the headline events: the step at which
     the fish entered Rowdy Creek (expected 23, which is 138 hours at six hours
     per step) and reached home (expected 26); the proven lower bound on steps
     (13); the final posterior on home and on the natal stream; the maximum gap
     between pymdp and the exact risk-plus-ambiguity identity (expected below
     1e-5); the light-cone violation list (expected empty); the GNN tag and
     revision, and whether gnn_pin.matches is true.
     The journey: the kind of water the true fish was in, stage by stage (sea,
     main stem, natal stream), with the steps at which it left the sea, entered
     the natal stream and reached home (closed_loop.json and domain.json).
     Typed H3 network map: the cells of the lower Smith River coloured by role,
     and that the step slider moves the fish's belief and true position. At step
     26, read the sentence under the policy table: it says whether the action
     taken has the lowest expected free energy or the habit prior decided.
     How the fish decides, one step at a time: the six moves in your own words
     (cell, cue, belief update, expected-free-energy scoring, habit prior,
     action).
     Belief, free energy and expected free energy over time: how the posterior on
     home and the free energy move (diagnostics.json), and the action counts
     (summary.json).
     Checks: every run check and every stage, naming any that failed.
     The model: the GNN v1 specification behind the run (sizes and the A, B, C,
     D, E matrices).
     The retained seed study: what the 2026-10-12 edition records, and its stated
     caveat.
     Files in the run directory: that they are listed with SHA-256 digests and
     whether any digest mismatched.
     What this does and does not establish: restate it in your own words.
   - where to read more: docs/examples/homeward/README.md inside the clone, the
     step-by-step account of the simulation and of how active inference is used
     in it;
   - how to stop the server: kill $(cat cascadia_outputs/server.pid), after which
     its log shows STOPPED (leave it running unless asked to stop it; if the
     server was ever killed with kill -9, the pid file is stale: check with
     `kill -0 $(cat cascadia_outputs/server.pid)` before using it), and where
     the files live: the absolute path of cascadia_outputs inside the clone;
   - three short lists: what ran and passed, what failed or was skipped, and what
     this run does not establish. It does not prove anything about real salmon,
     about float32 arithmetic, or about the Lean formalization; it is a
     reproduction of a finite illustrative model.
````

## Why these commands

- `--extra examples` adds Pydantic 2 for the study inputs; `--extra gnn`
  provides `geo_infer_time`, which `run_gnn_inference` imports. Without
  `--extra gnn` the check's preflight stops with exit status 2 and prints the
  install command; calling `cascadia_homing.py` directly raises
  `No module named 'geo_infer_time'`. The
  example's own tests need more extras (`--extra dev --extra integrations`); they
  are listed in [`docs/cascadia_river_homing.md`](../../docs/cascadia_river_homing.md)
  and are not part of this prompt.
- `local_check.py` needs no GNN checkout and no Lean toolchain. The
  `gnn_provenance` stage compares the committed GNN export record with the GNN
  release pinned in `.github/gnn-pair.json`; re-exporting the GNN source through
  GNN's own exporter (`--gnn-repo`) and the Lean proof slice are separate,
  optional workflows described in the same document.
- The reference events (entry at step 23, home at step 26, bound 13) are
  asserted by `local_check.py` and pinned by
  `tests/integration/test_cascadia_river_homing.py`. A different JAX build can
  move float diagnostics by about 1e-7; the exact first update, the discrete
  trajectory and the homing events do not change.
- Outputs go to the directory you name. The default is a temporary directory,
  so a bare run leaves no trace in the checkout.
- `preflight` runs first and stops the run before any import can fail. It
  checks Python 3.11 or newer, every third-party package the run imports, the
  exact pymdp version, the retained archive, and that the output directory is
  writable. A failure names the missing piece and the install command.
- The dashboard is one HTML file that makes no network request, so it also opens
  straight from disk. `--serve-only` serves an earlier run with the Python
  standard library on 127.0.0.1; there is deliberately no option for another
  address. It prints the exact URL, a `READY` line and its PID, writes the PID
  to `cascadia_outputs/server.pid`, and stops cleanly on Ctrl-C or `kill`.
  `--port 0` lets the system choose a free port.
- Exit status 1 still leaves a dashboard, because the page of a failing run shows
  which checks failed. The same run can be done in one command with `--serve`
  (stages, then the server).

## If it fails

| Symptom | Cause and fix |
| --- | --- |
| `uv: command not found` | Run `export PATH="$HOME/.local/bin:$PATH"` after installing uv, or open a new shell. |
| `Required uv version ==0.13.7 does not match the running version` | Another uv is first on PATH. Install the pinned one with the step 1 command and put `$HOME/.local/bin` first on PATH. |
| Exit status 2 and `preflight` lists missing packages or a pymdp version other than 1.0.5 | Run the step 3 command from the repository root, then step 4 with `uv run --no-sync`. |
| `retained archive ... not a zip file` | The checkout is damaged or incomplete; clone again. |
| `cannot write to the output directory` | Pass `--output` a directory you can create and write. |
| `reference_events` fails | The model, the fixtures or the pymdp/JAX build changed. Report the table and the dashboard; never edit `data/` to make it pass. |
| `gnn_provenance` fails | The committed GNN export record does not match `.github/gnn-pair.json` (another revision, or a dirty GNN checkout). Report the problem text; refreshing needs a clean GNN checkout at the pinned tag, as described in the example's documentation. |
| `dashboard` fails | The message names the run file it could not read, usually because `homing` failed; fix that stage first. |
| The server log says the port is in use | Start it again with `--port 0` and use the URL in the new log. |
| `--serve-only` says `dashboard.html does not exist` | Step 4 did not build it, or `--output` differs between steps 4 and 5. |
| `curl` prints `HTTP 000` or another status | The server is not running or not on that port; read `cascadia_outputs/server.log`. |
| A `--gnn-repo` re-export reports that GNN's exporter does not import | Optional workflow only. The GNN checkout's environment needs its `geo-infer` extra: run `uv sync --extra geo-infer` in that checkout. |
