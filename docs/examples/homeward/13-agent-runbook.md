# The one-prompt agent runbook

Give a coding agent the single text block in
[AGENT_PROMPT.md](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md).
The full setup leaves you with a verified reference, an offline dashboard,
a small replayed experiment, and two local URLs. One URL serves the reference
as saved. The other opens the app where you can run new designs.

If you only need the reference, add **reference only** to your request. This
skips the exporter, paired experiment and app. You can still explore the
matrices and calculations, compare recorded journeys and save a design.

## Where this lives

- [AGENT_PROMPT.md](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md) gives the agent the commands and acceptance checks.
- [`local_check.py`](../../../GEO-INFER-ACT/examples/cascadia/local_check.py) builds and verifies the reference and runs the read-only server.
- [`homeward.py`](../../../GEO-INFER-ACT/examples/cascadia/homeward.py) prepares the exporter, executes designs, checks deliveries and starts the app.
- [`homeward_dashboard.html`](../../../GEO-INFER-ACT/examples/cascadia/homeward_dashboard.html) defines the views and the controls.
- [`test_cascadia_local_check.py`](../../../GEO-INFER-ACT/tests/integration/test_cascadia_local_check.py) ties the reference instructions to the CLI, install command and recorded expectations.
- [`uv.toml`](../../../uv.toml) and [`.github/gnn-pair.json`](../../../.github/gnn-pair.json) identify the expected tool and exporter.

## Choose the right edition

Use the prompt that came with your checkout or source kit. During development,
the public branch can lack features in a supplied bundle. Give the agent
the absolute path to the bundle. The checkout SHA identifies which edition
ran. If you supplied a working checkout, the agent should
record its current revision and local changes without switching branches.
The bundle instructions in the prompt apply in a fresh clone.

## What the agent checks

| Step | Evidence to look for |
|---|---|
| 1. Machine | macOS or Linux, including WSL, with Git, curl, disk space and access to dependencies. The optional MP4 needs H.264-capable ffmpeg. |
| 2. Source | The selected SHA, local changes and presence of the requested example files. |
| 3. Environment | The pinned uv version and successful locked install in a fresh environment. |
| 4. Reference | Seven recorded stages, exit 0 and a saved, bound report. |
| 5. Delivery | A read-only loopback URL, HTTP 200, one dashboard marker and matching local and served bytes. |
| 6. Full setup | The exporter reproduced the pinned artifact. The small experiment passed delivery checks and replay. A separate loopback app opened the result. |
| 7. Browser | A recorded belief update, decision and prediction, plus a screenshot if available. If no browser is available, the agent should clearly identify untested interactions. |
| 8. Report | Actual observations, file locations, command outcomes, any failures and instructions for stopping or restarting the services. |

The prompt installs the `examples` and `gnn` extras from the lockfile. The
first supplies Pydantic for designs. The second supplies the time module
for inference. Running from the synced environment with `--no-sync` keeps it
stable. The optional exporter has its own environment. Supplying a clean GNN
checkout at the pinned revision saves the clone. You can also supply that
checkout’s ready Python interpreter. A checkout ahead of the pin will fail
the identity check.

### Two journeys that teach different things

The full setup uses `homeward_smoke.json`. The agent follows its ordinary
reference model in both cases. The process seed is 7. Four observations,
at steps 0 through 3, cover 18 hours. Look for two rows in `outcomes.csv`.

| Case | Expected status | Reason |
|---|---|---|
| `matched_reference` | Censored | A path exists, but the shortest path from sea takes 14 moves. This run ends after three intervals. |
| `no_upstream_environment` | Unreachable | The environment blocks both ways of moving upstream. No path from sea can reach home. |

In the app, go to **Experiment** and open the two-journey result. Select
the second trajectory. In **Model**, examine B at step 0, choosing the
upstream action and cell 0 as both source and destination. The agent gives
staying at sea probability 1/2. The environment gives it probability 1.
These numbers answer different questions. The agent predicts where its
action may take it. The environment determines what actually happens.

The larger 192-journey paired study and 40-journey sensitivity study are
previewed during setup. Their previews establish design sizes. To obtain
outcomes, follow [the study workflow](11-extending-and-experiments.md).

### Check the arithmetic yourself

Open the **reference** in Journey and start at step 0. Follow the same
step into Model. Watch how a single cue changes the estimate.

1. **Matrices.** D gives cells 0 and 1 probabilities 3/4 and 1/4. A gives
   the observed marine, faint-odor cue probabilities 9/16 and 3/32 in
   those cells. The other cells have no initial probability.
2. **Belief update.** Multiplying each prior by its likelihood gives
   54/128 and 3/128. Their sum, 57/128, is the probability of the cue.
   Divide by that sum to get 18/19 and 1/19. The surprise of the cue is
   −ln(57/128), approximately 0.809 nats.
3. **Policy scores.** Jump to step 26. Turning has lower expected free
   energy, about 1.299 nats, than going upstream, about 1.357. Yet E gives
   upstream twice the habit weight of turning. The resulting probabilities
   are about 49.0% for upstream and 26.0% for turning. The agent chooses
   the most probable action.
4. **Next move.** Apply B for the chosen action to the entire updated
   belief. Compare the resulting distribution with the prior at step 27.
   An alternative action gives a prediction for a different decision. The
   last step has no subsequent recorded observation to compare against.

The step control is shared with Journey. **Link to this step** gives a
shortcut to the calculation on this dashboard. **Download CSV** saves the
matrix view for inspection in a spreadsheet. **Download calculation JSON**
saves a numerical record for the selected step. Keep that file with the
original delivery so the input matrices and run identity stay available.

### Verify a hypothetical observation

In the reference use **Model → Try a cue**. The step 0
[worked calculation](06-active-inference-in-homeward.md#change-only-the-first-cue)
predicts a tie for cue 4 and no supported state for cue 9. Check these
against the preview JSON. For the optional [all-cue check](09-verification-and-tests.md#check-every-alternative-cue),
expect 576 cue evaluations across the 48 reference observations. These
are calculations from the same run, not additional observations.

### Read the report

The reference salmon enters Rowdy Creek at step 23, or 138 hours. At step
26, or 156 hours, it reaches home while assigning only about 14.6% probability
to that cell. The last observation gives home about 99.9984%. The graph
bound of 13 moves uses every possible starting cell in the initial belief.
The actual starting cell needs at least 14 moves.

The CLI report includes the dashboard stage. The first dashboard counts
its own applicable checks and the six stages finished before construction.
For a passing reference, expect no light-cone violations, a maximum pymdp
identity gap below 1e-5, matching GNN provenance and no missing or changed
manifest files. Small floating-point differences can depend on the runtime.

The historical study check verifies recorded files and summaries. The
small experiment’s `--delivery --replay` check separately validates its
inventory and re-executes its model pairs. Neither test establishes how
real salmon behave or proves numerical correctness on all platforms.
Native Lean checks have a separate workflow.

## Restart without recomputing

Keep the absolute paths in the agent’s report. From the same checkout root,
restore the recorded PATH and set `LAB` to the original setup directory.
Set `REF` to the saved reference directory. Use one terminal per service.
Repeat the exports in each shell. Restart only a stopped service.

```bash
export UV_PROJECT_ENVIRONMENT="$LAB/venv"
C=GEO-INFER-ACT/examples/cascadia
uv run --no-sync python "$C/local_check.py" --output "$REF" --serve-only --port 0 --json
```

For the full app, retain the entire experiment folder including its ZIP
and checksum. An unpacked delivery can be verified and viewed offline.
The app’s `--include` option requires a complete producer directory.

```bash
export UV_PROJECT_ENVIRONMENT="$LAB/venv"
C=GEO-INFER-ACT/examples/cascadia
uv run --no-sync python "$C/homeward.py" app --reference "$REF" \
  --tools "$LAB/tools" --output "$LAB/jobs" --include "$LAB/smoke" --port 0
```

Read the new URLs from the two READY messages. The app serves an additional
session credential, so the byte comparison applies only to the read-only
URL. Use Ctrl-C in each server’s own terminal to stop it. Keep the setup
directory if you plan to restart.

## Recover from a failed step

- **Reference exit 1.** Read the failed stages from this attempt’s report.
  If writing the report failed, follow the recovery path in stdout. A report
  already present at an occupied destination may belong to an earlier run.
- **Reference exit 2.** Check the arguments and the preflight diagnostics.
  Restore the pinned environment before retrying in a fresh directory.
- **Exporter or experiment failure.** Keep the working reference available.
  Check the pinned revision, tools path and available disk space. Retain the
  previous attempt for diagnosis. Omit a failed experiment from the app.
- **Missing READY or a mismatched response.** Inspect the current terminal
  and compare the URL, launch identity and file digest. A PID file alone
  cannot prove that the server is still running. Use the local page while
  investigating.

## Related

- [Quickstart](02-quickstart.md) for the manual reference workflow.
- [The generative model](04-generative-model.md) for matrix shapes and axes.
- [Active inference in Homeward](06-active-inference-in-homeward.md) for the calculations.
- [Dashboard guide](08-outputs-and-dashboard.md) for the views and saved files.
- [Verification](09-verification-and-tests.md) for tests and evidence.
- [Extending Homeward](11-extending-and-experiments.md) for new designs and studies.
