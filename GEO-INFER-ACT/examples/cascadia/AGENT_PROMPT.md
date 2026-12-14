# Set up and open Homeward with one agent prompt

Paste the block below into a coding agent with terminal and browser access.
If the agent can fetch a URL, this sentence also works.

> Open https://raw.githubusercontent.com/ActiveInferenceInstitute/GEO_INFER/main/GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md, then execute its fenced prompt on this machine to install Homeward and open the verified dashboard and experiment app.

Add **reference only** for the dashboard by itself. Changes to Homeward use
the [local merge gate](../../../docs/examples/homeward/09-verification-and-tests.md#qualify-a-homeward-change).

````text
Install Homeward on this machine and open the newly generated dashboard in
my browser. Run the commands yourself. Default to the full install. With
"reference only", skip the exporter, smoke run and experiment app. Open the
dashboard as soon as it passes verification, then finish the full setup.
Leave both loopback services running after you reply. Keep the installation
local and leave tracked source untouched.

1. Select the source and create an isolated install.
   Use Bash on macOS or Linux (including WSL), with Git, curl, internet
   access and a few GB free. uv installs Python. ffmpeg is optional for MP4.
   Set WORKSPACE to an absolute, writable directory outside existing source
   checkouts that will remain available for the next launch.
   HOMEWARD_WORK=$(mktemp -d "$WORKSPACE/homeward-setup.XXXXXXXX")

   If I supplied a checkout, use it as-is and record its tracked changes.
   Otherwise clone the current public main:
   git clone --depth 1 --branch main https://github.com/ActiveInferenceInstitute/GEO_INFER.git "$HOMEWARD_WORK/geo_infer"
   cd "$HOMEWARD_WORK/geo_infer"

   Use a fresh clone for a requested revision or Git bundle. For a revision,
   fetch its full SHA explicitly with git fetch --depth 1 origin SHA, then
   detach at FETCH_HEAD and confirm HEAD. For a bundle, list and verify its
   refs with git bundle list-heads and git bundle verify. Fetch any missing
   prerequisite SHAs from origin, then fetch the bundle's Homeward ref and
   detach at FETCH_HEAD. Keep source checkouts and prior runs intact.

   From the selected repository root, set up the following paths. Restore
   the same working directory, variables and PATH in every new terminal.
   REPO=$(pwd -P)
   C=GEO-INFER-ACT/examples/cascadia
   LAB="$HOMEWARD_WORK/lab"
   mkdir -p "$LAB"
   git rev-parse HEAD
   git status --short
   Check that local_check.py, homeward_cues.js, homeward.py and
   homeward_smoke.json exist under C. The last two are only needed for full
   setup. Report missing files with the source SHA.

2. Install the locked Homeward dependencies.
   unset VIRTUAL_ENV UV_PROJECT UV_WORKING_DIRECTORY
   export UV_PROJECT_ENVIRONMENT="$LAB/venv"
   Read required-version in uv.toml. This revision uses uv 0.13.7. If the
   version on PATH differs or uv is missing, install the pin locally:
   curl --retry 2 -fLsS https://astral.sh/uv/0.13.7/install.sh -o "$LAB/uv-install.sh"
   UV_UNMANAGED_INSTALL="$LAB/bin" sh "$LAB/uv-install.sh"
   export PATH="$LAB/bin:$PATH"
   hash -r
   If the selected checkout pins a different version, use it in the URL.
   Require the selected version before running the locked install.
   uv --version
   uv sync --locked --package geo-infer-act --extra examples --extra gnn
   PYTHON="$LAB/venv/bin/python"
   test -x "$PYTHON"

3. Generate, verify and open the dashboard.
   uv run --no-sync python "$C/local_check.py" --output "$LAB/reference" --json
   Save the command output and actual exit status. Require exit 0, all seven
   stages passed, report_written=true, verification="bound" and no
   report_error in the final JSON. Diagnose any failure using the current
   output and GEO-INFER-ACT/docs/cascadia_river_homing.md. If retrying, choose
   a fresh reference directory and use that path for every later command.

   Start the reference service in a terminal that survives your final
   reply. If the tool ends its terminal on reply, use an OS background
   process detached from the tool with stdin closed and output redirected
   to a new log under LAB. Record the actual process ID and log.
   "$PYTHON" -u "$C/local_check.py" --output "$LAB/reference" --serve-only --port 0 --json
   Wait for READY and its JSON. If the launch exits or stays silent, inspect
   that process and its log. Require verification="bound" and match the
   dashboard_sha256 and report_sha256 to the completed run. Take URL from
   this launch's dashboard_url. Require a loopback URL, curl exit 0, HTTP 200,
   exactly one schema marker, and an exact match with the local page:
   curl --noproxy 127.0.0.1 --connect-timeout 5 --max-time 30 -fsS -o "$LAB/served.html" -w 'HTTP %{http_code}\n' "$URL"
   grep -o homeward-dashboard-schema "$LAB/served.html" | wc -l
   cmp "$LAB/reference/dashboard.html" "$LAB/served.html"

   Open "${URL}#whatif/26/6" in a visible browser on the host running the
   service. Use the browser tool if it shares the host's loopback and
   desktop. Otherwise use the desktop opener, e.g. open on macOS or
   xdg-open on Linux. In WSL, use the Windows browser if localhost is
   forwarded. Inspect Model → Try a cue at step 26 and confirm the leading
   action changes from upstream to downstream. Leave the tab open.
   If serving fails after a successful build, open the saved dashboard.html
   from this run. If visibility or inspection is unavailable, report what
   you verified and give the loopback URL with #whatif/26/6 and the offline
   file path. Keep the service on loopback.

4. Finish the full install and open the experiment app.
   Install the pinned exporter into its own environment, then run and replay
   the included smoke design:
   uv run --no-sync python "$C/homeward.py" prepare-gnn --tools "$LAB/tools"
   uv run --no-sync python "$C/homeward.py" run --design "$C/homeward_smoke.json" --tools "$LAB/tools" --output "$LAB/smoke"
   uv run --no-sync python "$C/homeward.py" check --output "$LAB/smoke" --delivery --replay
   Check the exporter receipt against .github/gnn-pair.json. A supplied clean
   GNN checkout at the pin can be used with --gnn-repo and optionally
   --gnn-python. Require complete, delivery_verified, current_exporter and
   replayed, with 2 journeys and 8 observations. In outcomes.csv, check
   matched_reference is censored and no_upstream_environment is unreachable.
   For a smoke retry, choose a fresh output directory and use it in check
   and app --include.

   Start the app in its own persistent terminal or detached process:
   "$PYTHON" -u "$C/homeward.py" app --reference "$LAB/reference" --tools "$LAB/tools" --output "$LAB/jobs" --include "$LAB/smoke" --port 0
   Read its READY URL and Loaded result path. Verify HTTP 200 for the app
   and the result, discarding response bodies. Open the app's #experiment
   tab in the same desktop browser. Check the custom controls and use
   Open journey in a new tab to verify the saved two-journey result. Leave
   the reference and app tabs open. If full setup fails, leave the verified
   reference available and report the failing command and blocker.

5. Reply with the dashboard link first, then the app link if ready and the
   absolute offline dashboard path. Include the source SHA, stage and
   smoke results, any errors, and what was actually opened and inspected.
   Give restart commands using the real paths. Stop only a failed launch
   you started. For a verified service, give its terminal or PID so I can
   stop it later. Keep the installation directory for future restarts.
````

## Runbook notes

- The [Homeward guide](../../../docs/examples/homeward/README.md) is the full
  walkthrough.
- The [agent guide](../../../docs/examples/homeward/13-agent-runbook.md) covers
  verification, supplied source kits, recovery and restarting the services.
- The [manual quickstart](../../../docs/examples/homeward/02-quickstart.md)
  builds the reference from your checkout.
- The [experiment guide](../../../docs/examples/homeward/11-extending-and-experiments.md)
  covers configurable seeds, custom models and larger studies.
