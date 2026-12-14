# Set up and open Homeward with one agent prompt

Paste the fenced block into a coding agent with terminal and browser access.
If the agent can fetch a URL, you can paste this sentence instead.

> Open https://raw.githubusercontent.com/ActiveInferenceInstitute/GEO_INFER/main/GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md, read its fenced text block, and follow it to install Homeward and open the dashboard.

The prompt installs the locked dependencies, opens the verified offline-capable
replay, and sets up the optional local experiment app. Add **reference only**
for the replay alone. Contributor changes use the
[local Homeward gate](../../../docs/examples/homeward/09-verification-and-tests.md#qualify-a-homeward-change).

````text
Install Homeward, run the reference simulation and open the updated dashboard
on this machine. Execute the steps yourself. Default to full setup. If I say
"reference only", skip step 5. Preserve existing checkouts, environments and
runs. Use the local checks below as the verification for this install. Keep
services on loopback. Do not commit, push or publish anything.

1. Use a Bash-compatible shell on macOS or Linux (including WSL). Check
   Git, curl, free space and access to GitHub and the Python package indexes.
   uv provisions Python. ffmpeg with H.264 is optional for video. Use one
   fresh writable directory.
   HOMEWARD_WORK=$(mktemp -d "$PWD/homeward-setup.XXXXXXXX")
   Save its absolute path. If this folder is unsuitable, create the same
   fresh directory under another writable workspace and use it throughout.

   If I supply a checkout, change into its repository root and use it in
   place. If I request different source bytes, select them in a fresh clone
   so the supplied checkout stays available. For a normal fresh install run:
   git clone --depth 1 --branch main https://github.com/ActiveInferenceInstitute/GEO_INFER.git "$HOMEWARD_WORK/geo_infer"
   cd "$HOMEWARD_WORK/geo_infer"
   If I supply a revision, fetch it explicitly when the shallow clone lacks
   it. Detach at the fetched revision and verify HEAD before continuing.
   If I supply Homeward-GEO.bundle, restore it in the fresh clone. Set BUNDLE
   to the absolute file path. Run git bundle list-heads "$BUNDLE" and use the
   Homeward ref it lists. If git bundle verify reports a prerequisite commit
   missing from the shallow clone, fetch that SHA from origin and verify
   the bundle again. Fetch its Homeward ref and detach at FETCH_HEAD only
   after verification succeeds. Keep the repository root as the working
   directory for subsequent commands.

   REPO=$(pwd -P)
   C=GEO-INFER-ACT/examples/cascadia
   git rev-parse HEAD
   git status --short
   test -f "$C/local_check.py" && test -f "$C/homeward_cues.js"
   For full setup also require "$C/homeward.py" and "$C/homeward_smoke.json".
   If files are missing, show the checkout SHA and the missing files.

2. Keep the environment and outputs together. Reuse these absolute values,
   including PATH and UV_PROJECT_ENVIRONMENT, across terminal calls.
   LAB="$HOMEWARD_WORK/lab"
   mkdir -p "$LAB"
   unset VIRTUAL_ENV UV_PROJECT UV_WORKING_DIRECTORY
   export UV_PROJECT_ENVIRONMENT="$LAB/venv"
   Read required-version from the selected checkout's uv.toml. For this
   edition, use uv 0.13.7. If uv is missing or its version differs,
   install the pinned release under LAB:
   curl --retry 2 -fLsS https://astral.sh/uv/0.13.7/install.sh -o "$LAB/uv-install.sh"
   UV_UNMANAGED_INSTALL="$LAB/bin" sh "$LAB/uv-install.sh"
   export PATH="$LAB/bin:$PATH"
   hash -r
   If a supplied checkout pins a different version, substitute it in the
   installer URL. Require the pinned version in uv --version before sync.
   uv --version
   uv sync --locked --package geo-infer-act --extra examples --extra gnn
   PYTHON="$LAB/venv/bin/python"
   test -x "$PYTHON"
   If sync fails, diagnose the actual error before running the simulation.
   Keep the lockfile intact.

3. Create and verify the reference.
   uv run --no-sync python "$C/local_check.py" --output "$LAB/reference" --json
   Capture the real exit code and JSON object. Require exit 0, passed,
   report_written, verification="bound", and no report_error. The seven
   stages are preflight, homing, reference_events, gnn_provenance, figures,
   retained_study and dashboard. If it fails, inspect the failed stage
   and the recovery path in the output. Retry into a fresh directory, and
   substitute its path everywhere below. Keep the report and dashboard
   alongside their original files. See
   GEO-INFER-ACT/docs/cascadia_river_homing.md for recovery.

4. Start the read-only server and open the fresh dashboard before the
   optional exporter work. Use a managed terminal that stays running after
   your reply. If the terminal ends with the turn, detach your own process
   from the terminal, preserve its stdout and stderr in a fresh log under LAB,
   and record its PID. From REPO launch:
   "$PYTHON" -u "$C/local_check.py" --output "$LAB/reference" --serve-only --port 0 --json
   Port 0 allocates a free port. Read this launch's READY line and the JSON
   object it emits. Check that it reports verification="bound" and the same
   dashboard_sha256 and report_sha256 as the completed reference. Set URL
   to the exact dashboard_url from that JSON. The response must be HTTP 200
   with one schema marker and the same bytes as the saved dashboard.
   curl --noproxy 127.0.0.1 --connect-timeout 5 --max-time 30 -fsS --output "$LAB/served.html" --write-out 'HTTP %{http_code}\n' "$URL"
   grep -o homeward-dashboard-schema "$LAB/served.html" | wc -l
   cmp "$LAB/reference/dashboard.html" "$LAB/served.html"

   Open URL with #whatif/26/6 in the visible browser. Confirm the selected
   step is 26 and **Try a cue** shows the leading action change from
   upstream to downstream. Return the exact URL with the fragment. Leave this tab
   open, using the browser tool's keep-open action if available. If the
   browser tool is unavailable, use the installed desktop opener, such
   as open on macOS or xdg-open on Linux, with the same complete URL.
   If serving fails, open the absolute saved dashboard.html file from
   this run. Say whether you could see the page. If there is no browser,
   give the actual HTTP URL and offline file in your reply.

5. Full setup only. Install the exact GNN exporter in its own environment.
   uv run --no-sync python "$C/homeward.py" prepare-gnn --tools "$LAB/tools"
   A supplied clean checkout at the pinned revision may be passed with
   --gnn-repo and, optionally, --gnn-python. Compare the exporter receipt
   with .github/gnn-pair.json. If the supplied GNN checkout differs, use the
   default isolated preparation with a fresh tools directory.

   Run and replay the two-journey smoke experiment.
   uv run --no-sync python "$C/homeward.py" run --design "$C/homeward_smoke.json" --tools "$LAB/tools" --output "$LAB/smoke"
   uv run --no-sync python "$C/homeward.py" check --output "$LAB/smoke" --delivery --replay
   Require complete, delivery_verified, current_exporter and replayed
   to be true, with 2 runs and 8 observations. Check that the matched
   reference was censored and the blocked environment was unreachable.

   Start the local app in a second persistent terminal from REPO.
   "$PYTHON" -u "$C/homeward.py" app --reference "$LAB/reference" --tools "$LAB/tools" --output "$LAB/jobs" --include "$LAB/smoke" --port 0
   Read the app's own READY URL and check HTTP 200 with curl, discarding
   the session-specific response body. Open that URL with #experiment and
   verify the custom controls and the two-journey result. Leave the read-only tab open.
   If exporter, experiment or app setup fails, preserve the reference
   dashboard and clearly describe which part of full setup remains incomplete.

6. Give me the verified dashboard URL, the app URL if ready, and the absolute
   path to the offline dashboard. Report the checked-out SHA, stage result,
   exporter and smoke status, and whether the browser actually showed the
   updated dashboard. Include restart commands with the actual paths.
   Keep both verified services running. Stop only your own processes when
   replacing a failed launch, using the live session or the verified PID.

   For optional arithmetic verification, see Belief update at step 0 for
   evidence 57/128 and posterior 18/19 at cell 0. In Try a cue on step 0,
   cue 4 has evidence 28.125% and ties cells 0 and 1. Cue 9 has zero
   evidence and no posterior. The preview changes one calculation and leaves
   the saved journey intact. If Node.js is available, this audits all 48
   reference frames and their 576 cue possibilities:
   node "$C/check_homeward_math.cjs" --all-cues "$LAB/reference/dashboard.html"
   The full walkthrough is in docs/examples/homeward/README.md.
````

## Runbook notes

- The [agent guide](../../../docs/examples/homeward/13-agent-runbook.md) covers
  verification, recovery and restarting the services.
- The [manual quickstart](../../../docs/examples/homeward/02-quickstart.md)
  builds the reference from your checkout.
- The [experiment guide](../../../docs/examples/homeward/11-extending-and-experiments.md)
  covers configurable seeds, custom models and larger studies.
