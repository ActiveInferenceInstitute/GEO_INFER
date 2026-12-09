# Run the Cascadia ("Homeward") example with an agent

Copy the block below into a coding agent (Claude Code, Codex, Cursor or similar)
on a machine with `git`, `curl` and internet access to GitHub and PyPI. It
clones the repository, installs only what the example needs, runs the example
and the retained-study validation, and reports what actually happened. It
writes nothing outside its own clone and pushes nothing.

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
from GEO-INFER on this machine, then reporting exactly what happened. Do not
modify tracked files, do not push, and do not open pull requests. Never claim a
step passed without its output; if a step fails, stop, show the command and its
full error, diagnose from GEO-INFER-ACT/docs/cascadia_river_homing.md, and say
what you could not verify.

1. Prerequisites. Need: git, curl, and internet access to GitHub and PyPI.
   If `uv` is missing, install it (curl -LsSf https://astral.sh/uv/install.sh | sh)
   and make sure it is on PATH. ffmpeg is optional (it only adds an MP4).

2. Get the code:
   git clone --depth 1 https://github.com/ActiveInferenceInstitute/geo_infer
   cd geo_infer

3. Install only what this example needs (uv provisions Python):
   uv sync --package geo-infer-act --extra examples --extra gnn

4. Run the one-command check from the repository root:
   uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs
   Expect, in about one minute: PASS lines for homing, reference_events, figures
   and retained_study, then "PASSED", exit status 0. It compiles the typed H3
   network from the retained NHDPlus HR flow lines, runs the pymdp closed loop,
   compares the run with the documented reference events, and re-validates the
   retained 2026-10-12 seed study.

5. Report. Show the PASS/FAIL table. Then read cascadia_outputs/homing/summary.json
   and explain in plain words: the step at which the fish entered Rowdy Creek
   (expected 23, which is 138 hours at six hours per step) and reached home
   (expected 26); the proven lower bound on steps (13); the final posterior on
   home and on the natal stream; the maximum gap between pymdp and the exact
   risk-plus-ambiguity identity (expected below 1e-5); and the light-cone
   violation list (expected empty). List the files in cascadia_outputs/homing/figures
   with one line each on what they show, and say whether the MP4 was produced.

6. Optional deeper verification, only if step 4 passed. Install the test extras and
   run the example's tests:
   uv sync --package geo-infer-act --extra examples --extra gnn --extra dev --extra integrations
   uv run --no-sync python -m pytest GEO-INFER-ACT/tests/integration/test_cascadia_river_homing.py GEO-INFER-ACT/tests/integration/test_cascadia_local_check.py GEO-INFER-ACT/tests/unit/test_h3_flow_network.py GEO-INFER-ACT/tests/unit/test_efe_decomposition.py -q -p no:cacheprovider
   Report the pass count.

7. Close with three short lists: what ran and passed, what failed or was skipped,
   and what this run does not establish. It does not prove anything about real
   salmon, about float32 arithmetic, or about the Lean formalization; it is a
   reproduction of a finite illustrative model.
````

## Why these commands

- `--extra examples` adds Pydantic 2 for the study inputs; `--extra gnn`
  provides `geo_infer_time`, which `run_gnn_inference` imports. Without
  `--extra gnn` the run stops with `No module named 'geo_infer_time'`.
- `local_check.py` needs no GNN checkout and no Lean toolchain. Re-exporting the
  GNN source through GNN's own exporter (`--gnn-repo`) and the Lean proof slice
  are separate, optional workflows described in
  [`docs/cascadia_river_homing.md`](../../docs/cascadia_river_homing.md).
- The reference events (entry at step 23, home at step 26, bound 13) are
  asserted by `local_check.py` and pinned by
  `tests/integration/test_cascadia_river_homing.py`. A different JAX build can
  move float diagnostics by about 1e-7; the exact first update, the discrete
  trajectory and the homing events do not change.
- Outputs go to the directory you name. The default is a temporary directory,
  so a bare run leaves no trace in the checkout.
