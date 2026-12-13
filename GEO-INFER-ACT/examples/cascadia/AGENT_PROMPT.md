# Set up Homeward with one agent prompt

Give a coding agent the entire block below. By default it runs the reference,
opens a read-only replay, prepares the pinned GNN exporter, verifies a small
custom experiment and opens the local experiment app. Add **reference only**
to your request to skip the exporter, custom experiment and app. The simulation
uses the lower Smith River as a teaching example of active inference.

For an unpublished edition, give the agent the matching checkout or its
`Homeward-GEO.bundle` and this file. For the published edition, ask the agent
to open https://raw.githubusercontent.com/ActiveInferenceInstitute/GEO_INFER/main/GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md,
read the fenced text block and follow it exactly.

````text
Set up Homeward, run it and verify the results. Use the full setup below
unless I requested "reference only", in which case skip step 6. Keep the
reference, the custom experiment and any archived results distinct. Preserve
existing work and prior runs. Leave tracked files and fixtures unchanged.
Do not commit, push, open a pull request or publish the dashboards.

1. Check the machine. Use macOS or Linux (WSL on Windows), git, curl,
   several GB of free space and access to GitHub and PyPI for first setup.
   uv provisions Python. H.264-capable ffmpeg is optional for the MP4.
   Record command outcomes and short diagnostics. If a step fails, fix the
   cause if possible and continue independent work. Never reuse stale output.

2. Select one source. Use my requested checkout as it stands. Otherwise
   use a fresh clone, specifying a new destination if geo_infer exists.
   git clone --depth 1 https://github.com/ActiveInferenceInstitute/geo_infer
   cd geo_infer

   Only in the new clone, if I supplied Homeward-GEO.bundle, set BUNDLE to
   its absolute path and restore the local candidate with these commands.
   BASE=9b79671178c1438b937f1da022466ceceaee4506
   git fetch --depth 1 origin "$BASE"
   git switch --detach FETCH_HEAD
   git bundle verify "$BUNDLE"
   git fetch "$BUNDLE" refs/heads/codex/homeward-research-20261212
   git switch --detach FETCH_HEAD
   If I requested a published revision instead, fetch that SHA from origin
   and detach at FETCH_HEAD in the fresh clone. Verify the selected revision.

   Run all remaining commands from the repository root. Save these values
   and reuse them, including PATH and UV_PROJECT_ENVIRONMENT, in each shell.
   git rev-parse HEAD
   git status --short
   C=GEO-INFER-ACT/examples/cascadia
   test -f "$C/local_check.py"
   For full setup also run the following file check.
   test -f "$C/homeward.py" && test -f "$C/homeward_smoke.json"
   If the checkout lacks this edition, report the missing files and revision.
   A public branch can lag a supplied candidate. Never silently substitute it.

3. Create an isolated environment. Keep this exact LAB path for the session.
   mkdir -p outputs
   LAB=$(mktemp -d "$PWD/outputs/homeward.XXXXXXXX")
   export UV_PROJECT_ENVIRONMENT="$LAB/venv"
   If directory creation fails, resolve that error before continuing.
   Check uv --version against required-version in uv.toml. This edition
   uses uv 0.13.7 and Python 3.12. If uv is absent or different, use the
   pinned installer. If outputs/homeward-uv is occupied, substitute a new
   directory everywhere in these commands and preserve the previous one.
   mkdir -p outputs/homeward-uv
   curl -fLSs https://astral.sh/uv/0.13.7/install.sh -o outputs/homeward-uv/install.sh
   UV_UNMANAGED_INSTALL="$PWD/outputs/homeward-uv" sh outputs/homeward-uv/install.sh
   export PATH="$PWD/outputs/homeward-uv:$PATH"
   uv --version
   If the checkout pins a different release, use its matching installer
   and record the change. After checking the version, install from uv.lock.
   uv sync --locked --package geo-infer-act --extra examples --extra gnn
   Stop dependent commands if sync fails. A duplicate uv.toml settings
   warning alone does not mean the installation failed.

4. Run the reference. If cascadia_outputs already exists, replace that name
   in every step with a new path such as "$LAB/reference". On a retry pick
   another unused path. Capture the actual exit status and final JSON line.
   uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py --output cascadia_outputs --json
   Check preflight, homing, reference_events, gnn_provenance, figures,
   retained_study and dashboard. Require exit 0, passed, report_written,
   no report_error and verification="bound" for a verified reference.
   On exit 1 inspect the failed stages. On exit 2 fix the preflight or
   argument error. Diagnose with GEO-INFER-ACT/docs/cascadia_river_homing.md.
   If publication failed, follow stdout's recovery path. Only read this
   attempt's local_check.json if report_written is true. Only analyze a
   trace after homing succeeded.

5. Serve this attempt's dashboard if available. Use a managed, persistent
   terminal. Port 0 picks a free loopback port instead of the default 8765.
   uv run --no-sync python GEO-INFER-ACT/examples/cascadia/local_check.py \
     --output cascadia_outputs --serve-only --port 0 --json
   Read READY, the exact dashboard URL and final JSON from this launch.
   Match launch_id and PID to this announcement. Match dashboard_sha256
   and verification to step 4. Call out any UNVERIFIED result.
   If READY is missing after 30 seconds, inspect the running session first.
   A stale server.pid alone cannot identify a live process.

   In another terminal set URL to that exact 127.0.0.1 dashboard URL.
   curl --noproxy 127.0.0.1 --connect-timeout 5 --max-time 30 -fsS \
     --output "$LAB/read-only.html" --write-out 'HTTP %{http_code}\n' "$URL"
   grep -o homeward-dashboard-schema "$LAB/read-only.html" | wc -l
   cmp cascadia_outputs/dashboard.html "$LAB/read-only.html"
   Require HTTP 200, one marker and an exact match. If serving fails,
   keep checking the offline file. Record the failure.

6. Full setup only. Prepare the isolated exporter outside the served paths.
   uv run --no-sync python "$C/homeward.py" prepare-gnn --tools "$LAB/tools"
   If I supplied a trusted clean GNN checkout, append --gnn-repo "$GNN_REPO"
   to that command and optionally --gnn-python "$GNN_PYTHON" for its ready
   interpreter. Do not change a supplied checkout to force a match. Check
   the returned revision against .github/gnn-pair.json. If the checkout is
   ahead of the pin, use the isolated setup in a fresh tools directory.

   After preparation succeeds, execute only this small paired experiment.
   uv run --no-sync python "$C/homeward.py" run --design "$C/homeward_smoke.json" \
     --tools "$LAB/tools" --output "$LAB/smoke"
   uv run --no-sync python "$C/homeward.py" check --output "$LAB/smoke" --delivery --replay
   Require complete, delivery_verified, current_exporter and replayed to
   be true, run_count=2 and observed_steps=8. Report environment_matches.
   Read "$LAB/smoke/outcomes.csv". Expect matched_reference to be
   censored and no_upstream_environment to be unreachable. Each has seed 7
   and four observations. Report any difference and preserve the evidence.

   With a verified reference, launch the app in another persistent session.
   uv run --no-sync python "$C/homeward.py" app --reference cascadia_outputs \
     --tools "$LAB/tools" --output "$LAB/jobs" --include "$LAB/smoke" --port 0
   If the experiment failed, omit --include and its path. Report degraded
   functionality. Read the app's separate READY URL. Set APP to that URL.
   curl --noproxy 127.0.0.1 --max-time 30 -fsS -o /dev/null -w 'HTTP %{http_code}\n' "$APP"
   Require HTTP 200. The app adds session credentials. Keep its HTML private
   and compare bytes only for the read-only page.

7. Use an available browser or Playwright. Open the read-only reference,
   falling back to the offline dashboard. Record untested interactions.
   - Journey. At step 8 compare Prior and Posterior. At the first home step
     and at the last observation compare belief in the actual home cell.
   - Model. Follow the same step into Matrices. Inspect A through E. At
     step 0 check that Belief update gives evidence 57/128 and posterior
     18/19 for cell 0. At steps 26 and 32 compare the lowest expected free
     energy in Policy scores with the chosen action. Check Next move against
     the following prior. If downloads work, save a matrix CSV and a
     calculation JSON under LAB. Verify the selected entries and step.
   - In Model open Try a cue. On the reference check #whatif/0/4.
     Expect evidence 28.125% and a tie between cells 0 and 1. Try cue 9.
     Expect zero evidence and no posterior. At #whatif/26/6 the leading
     action changes from upstream to downstream. Save preview JSON under
     LAB if possible. Treat this as a hypothetical single update only.
     If Node.js is available, also run this from the checkout root.
     node "$C/check_homeward_math.cjs" --all-cues cascadia_outputs/dashboard.html
     Require ok=true, 48 frames and 576 supported plus zero-evidence cues
     in total. Report skipped checks and any disagreement.
   - Compare and Evidence. Check the available cases, seeds, verdict and
     file digests. In Experiment preview the 32-seed study (192 journeys,
     9,216 observations) and sensitivity study (40 journeys). Save a design
     offline. Do not submit the previews or launch any additional runs.
   - Full setup. Open the app's Experiment view. Confirm custom controls
     are available and the two-journey result opens. Choose the blocked
     trajectory (trace=1). Compare agent and environment B at step 0 for
     upstream movement from cell 0. Check whether remaining there has
     probability 1/2 for the agent and 1 for the environment.
   Return to the reference Journey at arrival. Save and inspect a screenshot
   under LAB if possible. Report any unavailable browser or optional MP4.

8. Report the difference between reaching home and recognizing home first.
   Separate browser observations, saved numbers and expected values. Give
   the source SHA and changes, commands and exit statuses, seven-stage table,
   any skipped checks, absolute file paths, verified URLs, screenshot and
   restart commands with the actual paths. Leave verified services running.
   Stop each with Ctrl-C in its own terminal. Stop only your own launches.

   Use local_check.json, the dashboard's homeward-data, and the homing
   files summary.json, diagnostics.json, closed_loop.json, domain.json and
   run_manifest.json. Keep the following evidence concise.
   - Verdict and Checks. Distinguish the page tally from the seven CLI stages.
     Give natal entry (expected 23, or 138 hours), home (expected 26), the
     prior-support bound (13) and distance from the actual start. Include
     final home and natal probabilities, maximum pymdp identity gap (limit
     1e-5), light-cone violations, gnn_export tag and SHA and gnn_pin match.
   - The journey and Typed H3 network map. Explain how water type, cue,
     location and belief change and what the slider controls.
   - The model. Give dimensions and explain A, B, C, D and E. Show one
     numerical belief update. Explain how the fish decides, including the
     habit weights. Summarize belief, free energy and expected free energy
     over time and the action counts.
   - The retained seed study. Report the archived grid and its censoring
     caveat. Distinguish archive checks from fresh replay. Summarize the
     custom experiment, replay and exporter status separately in full setup.
   - Files in the run directory. Identify missing files or digest mismatches.
   - What this does and does not establish. This finite simulation cannot
     establish real salmon behavior, float32 portability or a Lean proof.

   Point to docs/examples/homeward/README.md for the full walkthrough.
````

## Runbook notes

- The [manual quickstart](../../../docs/examples/homeward/02-quickstart.md)
  covers the reference alone. The [agent guide](../../../docs/examples/homeward/13-agent-runbook.md)
  explains how to check the results and restart the services.
- The [experiment guide](../../../docs/examples/homeward/11-extending-and-experiments.md)
  covers new designs and resumable studies. The 32-seed and sensitivity
  presets are previews during setup. The small custom experiment exercises
  the real exporter, runner and replay.
- Keep the entire reference directory for verified serving. Keep the complete
  custom result including its ZIP and checksum for app inclusion. Only the
  local app can execute a design from the browser.
