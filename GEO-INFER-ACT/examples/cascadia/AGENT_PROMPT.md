# Run the Cascadia ("Homeward") example with an agent

This runbook takes a coding agent from a fresh checkout to a verified local
dashboard. The example models an adult salmon returning from the Pacific up
the lower Smith River to Rowdy Creek. The simulated fish senses noisy habitat
and natal-odor cues. The model uses typed Python, NHDPlus HR / H3 geometry,
a GNN v1 specification and pymdp 1.0.5. Its cue rules are declared assumptions.
See [Cascadia river homing](../../docs/cascadia_river_homing.md).

If your agent can fetch URLs, use this sentence: "Open
https://raw.githubusercontent.com/ActiveInferenceInstitute/GEO_INFER/main/GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md,
read the fenced text block in it, and follow it exactly." Otherwise paste the
block below.

````text
Run the Cascadia river-homing ("Homeward") example and verify the local
dashboard. For this reproduction, leave tracked files alone and do not push
or open a pull request. Report the commands, exit statuses and relevant output.
If a step fails, give its error and continue any independent work or recovery
described below. Use GEO-INFER-ACT/docs/cascadia_river_homing.md to diagnose.

1. Prerequisites. Use macOS or Linux (WSL on Windows), with git, curl, internet
   access to GitHub and PyPI, and about 3 GB free for the first install. uv
   provisions Python. ffmpeg with H.264 encoding is optional for the MP4.

2. Use the checkout the user explicitly requested, preserving local changes.
   Otherwise clone into a fresh directory and record the checkout.
   git clone --depth 1 https://github.com/ActiveInferenceInstitute/geo_infer
   cd geo_infer
   git rev-parse HEAD
   git status --short
   For a requested revision, set REVISION to the full commit ID. Use these
   commands only in a fresh clone.
   git fetch --depth 1 origin "$REVISION"
   git switch --detach FETCH_HEAD
   git rev-parse HEAD
   Confirm the requested revision. If the checkout has changes, describe
   the result as a local candidate, including the source digests when available.
   If geo_infer already exists, pass a fresh destination to git clone and use
   that path. Run the commands below from the clone root. Repeat the working
   directory and any PATH changes when your tool starts a new shell.

3. Check `uv --version` against `required-version` in uv.toml. It must print
   uv 0.13.7 for this revision. If it is missing or different, install the
   pinned release inside the clone and put it first on this shell's PATH:
   mkdir -p outputs/homeward-uv
   curl -fLSs https://astral.sh/uv/0.13.7/install.sh -o outputs/homeward-uv/install.sh
   UV_UNMANAGED_INSTALL="$PWD/outputs/homeward-uv" sh outputs/homeward-uv/install.sh
   export PATH="$PWD/outputs/homeward-uv:$PATH"
   uv --version
   If the clone's pin has moved, use that version in the installer URL and
   report the difference. The clone's .python-version selects Python 3.12.
   Install the example from the committed lockfile:
   uv sync --locked --package geo-infer-act --extra examples --extra gnn
   The warning about duplicate uv.toml and pyproject.toml settings is
   informational. If sync fails, show the error and stop the dependent steps.

4. Run the check and capture its actual exit status. Use cascadia_outputs in
   this fresh clone. An existing checkout or a retry needs a new, unused path
   under outputs/. Reuse the exact chosen path in all later commands. Never
   clear or overwrite an earlier attempt.
   uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs --json
   Expect one PASS or FAIL line per attempted stage and a final JSON object on
   stdout. Check report_written and report_error. If publication failed, use
   stdout and the diagnostic path it names. Do not open an older report at
   the requested location. The stages are preflight, homing,
   reference_events, gnn_provenance,
   figures, retained_study and dashboard.
   - On exit 0, every stage passed. Continue.
   - On exit 1, use local_check.json only when report_written is true.
     Continue to serving only if this attempt's report has a dashboard path.
   - On exit 2, read the preflight or argument error. Fix the identified issue
     and retry if possible. For missing packages or a pymdp version mismatch
     use the locked sync from step 3. Use the failing command's stdout if
     there is no report.
   Only use simulation files from an attempt whose homing stage succeeded.

5. Serve only the page named by this attempt's report. Run the command in a
   managed long-lived terminal session and keep that session open. Use the OS
   to choose a free loopback port. The CLI default is 8765.
   uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
     --output cascadia_outputs --serve-only --port 0 --json
   From the serving session read the dashboard URL, READY and JSON. Match
   the launch_id, Python PID and page digest to this launch and its report.
   Expect verification="bound". Report UNVERIFIED explicitly if it occurs.
   After 30 seconds without READY, inspect the session output and check that
   the process is still running. Do not use a stale server.pid as evidence of
   process ownership. Leave the verified server running. Tell the user how to
   stop it with Ctrl-C in that session. Normal shutdown prints STOPPED and
   removes the PID file created by this process.

6. In another terminal verify the response. Set URL to the exact loopback
   dashboard URL printed by this launch:
   curl --noproxy 127.0.0.1 --connect-timeout 5 --max-time 30 -sS \
     --output cascadia_outputs/curl_check.html --write-out 'HTTP %{http_code}\n' "$URL"
   grep -c homeward-dashboard-schema cascadia_outputs/curl_check.html
   cmp cascadia_outputs/dashboard.html cascadia_outputs/curl_check.html
   Require curl success with HTTP 200, one marker, and byte-for-byte equality.
   If verification fails, report the outputs and serving-session log. Check whether the
   process survived before retrying. Continue with the local-file report if
   the server is unavailable.

7. If a browser tool or Playwright is available, open Journey. Move the step
   slider to step 8. Compare Prior and Posterior, then inspect arrival at the
   recorded home step and the last observation. Compare the probability of
   being home at both times. At step 32 distinguish the minimum expected free
   energy from the selected action. Check Compare, the offline Experiment
   designer and Evidence. In Experiment load the 32-seed preset and verify
   its preview shows 192 trajectories and 9,216 observations. Load the
   sensitivity preset and check for 40 trajectories. These are previews,
   so do not report new outcomes or submit a job. Return to Journey at the recorded home step. Save
   and inspect a screenshot at cascadia_outputs/dashboard.png. When HTTP is
   unavailable, try dashboard.html from disk. Install no browser. Mark skipped
   interactions explicitly. Leave the run service and exporter setup off.

8. Report. Give the checkout SHA, run and HTTP status, seven-stage table
   (mark stages that did not run), absolute output and offline page paths,
   verified URL when available, screenshot if captured, and the stop method.
   Use local_check.json, homing/summary.json, diagnostics.json, closed_loop.json,
   domain.json, the gnn_export and gnn_pin objects of homing/run_manifest.json,
   and the homeward-data JSON embedded in the page. A failed or missing
   artifact can only support claims from the files it left.

   Start with the difference between arriving home and recognizing home.
   Give one or two sentences per topic. Separate what you observed in the
   browser from values read directly from the saved files.
   - Verdict. Distinguish the CLI stages from the page's verdict tally. The
     initial page counts applicable run checks and the stages completed before
     dashboard construction. Report natal entry (expected 23, or 138 hours at
     six hours per step), home (expected 26), the lower bound (13), final
     probabilities for home and natal water, the largest pymdp identity gap
     (limit 1e-5), any light-cone violations, and the recorded GNN tag, full
     revision and pin match.
   - The journey. Use the trace for the kinds of water occupied and the
     transitions out of the sea, into Rowdy Creek and to home. The graph
     bound uses the initial belief's support. Give the separate shortest
     path from the simulated starting cell if it can be verified.
   - Typed H3 network map. Describe what the roles and step slider encode.
     At the home step, state what the policy table says about minimum expected
     free energy and the habit prior. If browser inspection was skipped, use
     the action probabilities and scores in the embedded data.
   - How the fish decides, one step at a time. Explain the cell, cue, belief
     update, expected-free-energy scores, habit prior and selected action.
   - Belief, free energy and expected free energy over time. Summarize the
     observed trend and action counts.
   - Compare. Distinguish archived trajectories from new simulations. Report
     any missing comparison data. Include the selected cases and seeds.
   - Experiment. Describe exporting a design and the separate opt-in local
     application. The agent uses A through E to choose an action. The
     environment generates cues and motion from its own A and B. Explain how
     a mismatch could change the outcome. Do not execute a new design
     during this reproduction.
   - Evidence. Checks. Name the applicable run checks and all CLI stages. Report any
     failures, skips or cases where a check could not be compared.
   - The model. Give the GNN dimensions and the roles of A, B, C, D and E.
   - The retained seed study. Report the 2026-10-12 edition's recorded grid,
     its censoring caveat and what the archive validation actually checked.
   - Files in the run directory. Report whether any listed SHA-256 digests
     mismatched or any manifest-bound files were missing.
   - What this does and does not establish. Describe the finite reference
     simulation and its bounds. Real salmon behavior, float32 portability
     and Lean verification are outside this local workflow.

   Point to docs/examples/homeward/README.md inside the clone for the full
   walkthrough. Report any omitted optional output, including the MP4 or
   screenshot. Leave fixture refresh and release integration to a separate task.
````

## Runbook notes

- `--locked` requires the committed `uv.lock` to match the project. The
  `examples` extra supplies Pydantic for study inputs. The `gnn` extra supplies
  `geo_infer_time` for inference. The example tests also use `dev` and
  `integrations`. See [verification](../../docs/cascadia_river_homing.md#checks).
- The committed GNN export record is compared with `.github/gnn-pair.json`.
  Matching the release revision and the recorded clean flag verifies the pin
  comparison. Re-export and the Lean proof are separate workflows.
- The working exporter pin for this edition is GNN v2026.12.12. Older archives
  retain their recorded producers. Verify each artifact against its own edition.
  Inspecting an old study and replaying it with the original owners are separate
  checks. The optional research workflow uses `homeward.py study`.
- For experiments after reproduction, see [the design and local app guide](../../../docs/examples/homeward/11-extending-and-experiments.md).
  A supplied GNN checkout or isolated setup is needed only for custom exports.
- With no `--output`, a new run gets a fresh system temporary directory.
  `--serve-only` requires the path to an existing output directory.
- The retained-study stage verifies the hashes and summaries of files
  extracted from the retained edition. It does not replay the seed grid.
- The offline dashboard renders from its embedded data. Keep it next to the
  `homing/` directory to use the downloadable run files and animation links.
  Keep `retained/` and `local_check.json` too for verified serving.
