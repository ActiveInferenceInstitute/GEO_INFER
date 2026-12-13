# Extending Homeward and writing your own example

Use the Experiment view to design a new simulation on the Smith River.
You can start from the reference model, change a cue or movement rule and
compare the outcome at the same process seed. Each design gets a new
directory. The committed fixtures and historical studies stay unchanged.

## Where this lives

- [`GEO-INFER-ACT/examples/cascadia/homeward.py`](../../../GEO-INFER-ACT/examples/cascadia/homeward.py) provides the CLI and app launcher.
- [`runners/homeward_design.py`](../../../GEO-INFER-ACT/src/geo_infer_act/runners/homeward_design.py) validates portable designs.
- [`homeward_experiment.py`](../../../GEO-INFER-ACT/examples/cascadia/homeward_experiment.py) prepares the exporter and creates experiment editions.
- [`GEO-INFER-ACT/examples/cascadia/cascadia_homing.yaml`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_homing.yaml): the model and simulation configuration.
- [`GEO-INFER-ACT/examples/cascadia/cascadia_homing.py`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_homing.py) and [`GEO-INFER-ACT/examples/cascadia/cascadia_study.py`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_study.py): the single run and the seed study.
- [`GEO-INFER-ACT/examples/cascadia/AGENTS.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENTS.md): the example's rules, including reference-run custody.
- [`GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md): the one-prompt runbook that a new example copies as a pattern.
- [`GEO-INFER-ACT/tests/integration/test_homeward_docs.py`](../../../GEO-INFER-ACT/tests/integration/test_homeward_docs.py): the docs test a new example adapts.
- [`GEO-INFER-TEST/doc_examples.json`](../../../GEO-INFER-TEST/doc_examples.json), [`GEO-INFER-TEST/validate_documentation.py`](../../../GEO-INFER-TEST/validate_documentation.py) and [`GEO-INFER-TEST/rewrite_readme_agents.py`](../../../GEO-INFER-TEST/rewrite_readme_agents.py): the registrations a documented example needs.
- [`docs/examples`](../../../docs/examples): where worked examples live.
- Reference: [`GEO-INFER-ACT/docs/cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`GEO-INFER-ACT/docs/cascadia_model_matrix.md`](../../../GEO-INFER-ACT/docs/cascadia_model_matrix.md) and [`GEO-INFER-ACT/docs/cascadia_model_mismatch.md`](../../../GEO-INFER-ACT/docs/cascadia_model_mismatch.md).

## Variations that change no committed file

Complete the [locked installation](02-quickstart.md) first. Run shell commands
from the repository root. Use **Experiment** in the offline dashboard to save a
design or use the example below. Reading, changing or exporting a design on
the offline page starts no simulation.

### Start with one decision

Before a fresh run, compare two observations in **Model → Try a cue**.
You can do this offline. For example, at `#whatif/26/6` ask whether a new
cue would change the leading action. To test a persistent change, use
**Experiment** and pair cases on the same seeds. The first exercise holds
the prior fixed. The second allows different paths and subsequent cues.

### Run from the browser

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/homeward.py app \
  --output outputs/homeward-experiments --port 0 --reference cascadia_outputs
```

Pass a verified `local_check.py` directory as `--reference`. Omit that option
to generate one. Open the loopback URL the application prints. Submit a
bounded design in Experiment, inspect progress, then open the completed
comparison. To stop the service, use Ctrl-C in its terminal. Keep the service
local. Only this separate app can launch a run from a browser.

### Upgrade a saved experiment or study

Use a sealed result containing `delivery.json`, either extracted or in its
complete producer directory. Older archives without that inventory, such as
the original 12-journey example, must keep their original viewer. Keep the
original unchanged. The following command checks its inventory, uses only
the scientific inputs and writes a separate, verified ZIP and dashboard.

```bash
C=GEO-INFER-ACT/examples/cascadia
uv run --no-sync python "$C/homeward.py" rebuild --source outputs/old-study --output outputs/new-viewer
uv run --no-sync python "$C/homeward.py" check --output outputs/new-viewer --delivery
```

The new viewer includes Model even when the original page predates it.
Evidence separates the simulation record from the SHA-256 of the assembled
viewer template, before any run data are inserted. The rebuild receipt also
identifies the complete dashboard file by its SHA-256. Rebuilding does not
re-execute the simulation. Use `check --delivery --replay` with compatible
owners to do so. A changed or incomplete original fails verification.
To view the verified edition in the browser app, add
`--include outputs/new-viewer` at app startup. For a standalone reference,
use [the reference dashboard builder](../../../GEO-INFER-ACT/docs/cascadia_dashboard.md#build-it).

### Paired studies

Load the 32-seed study in **Experiment** or use the commands below. The first
command installs the pinned custom exporter in isolation. The three archived
or committed presets work without that setup. A clean supplied checkout is
also supported by the setup command.

```bash
C=GEO-INFER-ACT/examples/cascadia
uv run --no-sync python "$C/homeward.py" prepare-gnn
uv run --no-sync python "$C/homeward.py" study --output outputs/paired
uv run --no-sync python "$C/homeward.py" check --output outputs/paired --delivery
uv run --no-sync python "$C/homeward.py" study --design "$C/homeward_sensitivity.json" --output outputs/sensitivity
```

The [paired design](../../../GEO-INFER-ACT/examples/cascadia/homeward_study.json)
uses seeds 0 through 31, six ordered agent and environment cases and 48
observations. Two blocks of 16 keep each matrix at 4,608 observations. The
[sensitivity design](../../../GEO-INFER-ACT/examples/cascadia/homeward_sensitivity.json)
varies one assumption per case over eight seeds. Both use the same watershed.
Change a copy of a design to test another question. The study format
`geo-infer-act/homeward-study/1` extends the experiment fields with
`batch_size`, default 16. Choose up to 64 unique seeds, 8,192 observations
per matrix and 32,768 per study. The first case is the comparison baseline.

After an interruption, repeat the same study command with `--resume`.
The runner verifies complete blocks and their owners before reuse. A partial
block stays beside the result for diagnosis. A different design requires a
new directory. In the app, choose **Resume study** after the worker stops.
Pass `--include outputs/paired` to the app to show a verified release in
the run list. Supply one such option per complete producer directory.
Only explicitly selected local results and the app’s own jobs are served.

**Read the curves.** In Compare, scrub the follow-up time. Each line counts
first visits, including earlier visits by fish that later left home. An arrival
on the last observation counts. Step 47 is 282 hours after step 0. A reachable
route with no visit by that time is censored. A graph with no path from the
starting cell is unreachable. Failed execution produces no completed study.
The final 95% Wilson intervals describe simulated arrival counts. Structural
impossibility is fixed at zero. The agent’s belief about the route can differ
from the environment’s movement law.

**Read the paired table.** Capped time uses the earlier of first arrival and
the final observation, retaining all seeds. The separate mean among arrivals
only uses observed arrivals. Each difference subtracts the same seed’s baseline
value before averaging. Brier score sums squared errors over the 26 location
probabilities. Entropy uses natural logarithms. A zero probability on the
actual cell contributes a zero-mass flag and infinite surprisal. The explicit
seed controls random draws. Different models can still take different paths.
These intervals quantify variation in the finite simulation. They provide no
evidence about the frequency of homing in wild salmon.

**Check a delivery.** Keep the ZIP checksum separately. Compare it with the
download before extracting. Run `check` with `--delivery` on the resulting
directory to check every member, including the page, analysis and CSV. Add
`--replay` to recompute the trajectories with matching code and dependencies.
A digest detects change relative to a trusted copy. It cannot authenticate a
producer by itself. Earlier bundles without a delivery inventory support the
scientific check alone. The canonical model digest and the file SHA-256 are
different identities, recorded as `artifact_sha256` and `input_sha256`.

### Run from a file

Save the following as `experiment.json`. It changes the agent's ability to
recognize odor, keeping the environment unchanged. The two cases use the
same process seeds and observation horizon.

```json
{
  "schema_version": "geo-infer-act/homeward-experiment/1",
  "models": [
    {"name": "baseline", "preset": "reference"},
    {"name": "weak", "preset": "uninformative_odor"}
  ],
  "cases": [
    {"name": "matched", "agent": "baseline", "process": "baseline"},
    {"name": "mismatch", "agent": "weak", "process": "baseline"}
  ],
  "run": {"seeds": [0, 7], "steps": 48, "agent_seed": 0}
}
```

```bash
EX=GEO-INFER-ACT/examples/cascadia
uv run --no-sync python "$EX/homeward.py" run --design experiment.json --output outputs/homeward-pairs
uv run --no-sync python "$EX/homeward.py" check --output outputs/homeward-pairs
uv run --no-sync python "$EX/homeward.py" check --output outputs/homeward-pairs --replay
```

`run` requires a new directory. The ordinary check reads recorded evidence.
`--replay` additionally executes the frozen pairs and checks the results.
Preserve `experiment.json`, `experiment_manifest.json`, `models/` and the
complete `matrix/` together. `dashboard.html` and `experiment.zip` are
delivery files beside the sealed matrix. Do not add files inside the matrix.
On failure, inspect the terminal and any `failure.json`, then retry in a new
directory. An incomplete attempt has no qualified experiment manifest.

### Design limits and defaults

The default is 48 observations, process seed 7 and agent seed 0. The fish
starts at sea. Each interval lasts six hours. Use 1–512 observations, up to
64 unique unsigned 32-bit process seeds and an agent seed from 0 to
4,294,966,783. Select at most eight named models and 64 distinct agent/process
pairs. Names start with a lowercase letter and contain lowercase letters,
digits or underscores, up to 64 characters. Each model must be used. The
design is UTF-8 JSON with unique keys and a 64 KiB limit. Multiply cases by
seeds by observations for the total, at most 8,192.

The presets are `reference`, `uniform_habit` and `uninformative_odor`.
Each side can use a different preset. A shared seed can give different
trajectories when probabilities change. Agent seed changes alone have no
effect under deterministic action selection.

### Custom models

Prepare the exporter explicitly once. The command uses the pinned GNN
revision and an isolated environment in `outputs/homeward-gnn`.

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/homeward.py prepare-gnn
```

Alternatively set `GNN_REPO` to a clean checkout at the exact paired commit.
Set `GNN_PYTHON` to its compatible interpreter, or omit `--gnn-python` to
prepare a separate environment. To use a different tools directory, pass
the same `--tools DIR` to `prepare-gnn`, `run` and `app`.

```bash
uv run --no-sync python GEO-INFER-ACT/examples/cascadia/homeward.py prepare-gnn \
  --gnn-repo "$GNN_REPO" --gnn-python "$GNN_PYTHON"
```

To try an evenly weighted habit, replace the second model in the example
design with the following object. Its name keeps the existing case references
valid. Export with the same run command and a fresh output path.

```json
{"name":"weak","preset":"custom","parameters":{"habit":["1/4","1/4","1/4","1/4"]}}
```

Omitted values inherit the reference. Express probabilities as fraction
strings on a 1/64 grid, including `"0"` and `"1"` at the endpoints. Use
the label order in [the model](04-generative-model.md).

| Field | Accepted values |
| --- | --- |
| `habitat_likelihood`, `odor_likelihood` | 4×4 and 3×3 tables. Each true-class row must sum to one. |
| `hold_drift`, `downstream_move`, `upstream_move`, `turn_move` | Movement probabilities from zero to one. |
| `habit` | Four strictly positive action probabilities summing to one. |
| `odor_preference`, `home_preference` | Three odor preferences and a home override from −8 to +8 in steps of 0.25. |

A cue given zero probability by the agent can make an observation impossible.
If the process produces that cue and the predictive evidence is zero, the
run cannot form a posterior. Keep the diagnostic and change the design.
A finite trajectory that never reaches home is a valid censored observation.

### Check a design without running inference

This example uses the same parser as the CLI.

```python
from geo_infer_act.runners.homeward_design import validate_design

design = validate_design({
    "schema_version": "geo-infer-act/homeward-experiment/1",
    "models": [{"name": "river", "preset": "reference"}],
    "cases": [{"name": "matched", "agent": "river", "process": "river"}],
    "run": {"seeds": [0, 7], "steps": 48},
})
matrix = design.matrix()
assert matrix.run.initial_state == 0
assert len(matrix.cases) * len(matrix.run.seeds) * matrix.run.steps == 96
```

## Changes that need a fixture refresh

Changing the committed `parameters` or `network` in place changes the compiled GNN source, domain sidecar or matrices. The run refuses to continue against the committed fixtures. For a changed `hold_drift` the error was:

```text
RuntimeError: Stale Cascadia fixtures: smith_river_homing.gnn.md differs from the compiled source; smith_river_homing.domain.json differs from the compiled source; artifact provenance does not match the GNN source digest; artifact matrices differ from the exact compiled matrices
```

That is the freshness check working. The route forward is a deliberate model change:

1. Edit the configuration (or the model code) and its tests. Probabilities must stay exact dyadic fractions; the loader rejects inexact ones.
2. Refresh the fixtures from a clean checkout at the pinned GNN revision, as described in [GNN specification, export and provenance](07-gnn-and-provenance.md). The refresh refuses any other revision.
3. If the events or the identity gap move, update the four places that hold the reference constants, listed in [Verification](09-verification-and-tests.md).
4. Update `AGENT_PROMPT.md` where it quotes values, and every documentation page that quotes a changed number. The docs tests tell you which ones.
5. Treat the Lean slice as a separate repository. A changed A, B or E needs a new proof instance there before it carries a proof claim; the existing slice's refresh command must not be used to overwrite the reference fixture.
6. Leave retained study editions as they are. A new result is a new, dated edition.

Do not rewrite fixtures, retained editions or the committed summary to make a run pass.

## Experiments the code supports

- **Assumption conditions.** `condition_parameters` defines `uniform_habit` and `uninformative_odor`. A further condition is a change to one field of `RiverHomingParameters`, a new entry there, a note in the dashboard's condition notes (a test requires the notes to match the code) and a new study edition.
- **Model mismatch.** `run_closed_loop` accepts a `process_artifact` that differs from the agent's artifact, so the world can follow a different A or B than the agent believes. [`cascadia_model_mismatch.md`](../../../GEO-INFER-ACT/docs/cascadia_model_mismatch.md) describes the case, and [`cascadia_model_matrix.md`](../../../GEO-INFER-ACT/docs/cascadia_model_matrix.md) describes a configured matrix of agent and process pairs that shares one seed and horizon contract.
- **Another watershed.** The reference page's guidance: change the network selection and configuration, check state order and locality, then export into a new edition.

## Ideas, not implemented

These are directions, not features. None has been built or tested here, and each would change what the example claims.

- **Planning over several steps.** The agent scores single actions (`policy_len=1`). Longer policies would let it plan around the confluence. The pymdp call in `run_pymdp_step` would have to change, and so would the contract and the replay check.
- **Learning.** The matrices are fixed and every pymdp learning option is off. Learning A or B would need counts that persist across steps and a new replay definition.
- **Stochastic action selection.** `run_pymdp_step` takes an `action_selection` argument whose default is deterministic, and `run_gnn_inference` does not pass it, so the agent seed currently has no effect. Enabling it would make the agent seed matter and would need a replay that reproduces the same draws.
- **Time-varying cues or flow.** The artifact schema holds one A and one B for the whole run. A river whose odor or discharge changes with time would need a schema extension.
- **Fitting to telemetry.** This would turn declared assumptions into estimated ones. It needs data the repository does not hold, a fitting method and an out-of-sample check, and the page-by-page language of this documentation set would have to change with it.
- **A second species or river.** A new life history means new habitat classes, odor rules, preferences and habit, each a declared assumption to be stated as such.

## Writing your own example

The Homeward set is the pattern. A new example gets its own folder under `docs/examples/<name>/` with a hub, numbered pages, one runnable page, a docs test and registrations. The steps, in the order that keeps each check meaningful:

### 1. Build the example, with its own check

- Put the code in the owning module's `examples/<name>/` directory, with a configuration file, a runner that writes a run directory and a manifest of digests, and a one-command check that runs the stages and exits 0, 1 or 2 as `local_check.py` does.
- Follow the repository rules: no mock or placeholder code, type hints on every function, seeds as arguments with no hidden global random state, and modern typing.
- Keep the example's own `AGENTS.md` and `README.md` current. The generated signposts are refreshed by `GEO-INFER-TEST/rewrite_readme_agents.py`, and CI runs it with `--check`.
- Decide early which numbers the documentation will quote, and keep each in one named constant.

### 2. Lay out the documentation folder

```text
docs/examples/<name>/
  README.md                  hub: purpose, numbered page list, reading paths
  01-overview.md             what it is, what is assumed, what is not claimed
  02-quickstart.md           requirements, the one-prompt route, the manual route
  03-...                     the model, in pages as small as the topics are
  0n-verification.md         what is checked, what is not
  0n-extending.md            safe variations and this pattern
  0n-glossary-faq-references.md
  0n-agent-runbook.md        why each step of the prompt exists
```

Each page opens with a two or three sentence summary, has a "Where this lives" list of repository paths, and ends with "Related". Use one H1, sentence-case headings, relative links, and fenced code with a language tag. Keep a page to a topic and to roughly 120 to 350 lines. The hub README is a generated file: add its text to `REPOSITORY_DOC_HUBS` in `rewrite_readme_agents.py` and regenerate, rather than editing it by hand.

### 3. Make one page runnable

A runnable page carries fenced `python` blocks that start at column 0. `GEO-INFER-TEST/validate_doc_examples.py` joins the blocks of a page in order, requires at least one `assert`, and executes the result with `python -I` in a fresh temporary directory. Write for that:

- find data from the installed package, for example with `importlib.util.find_spec("package").origin`, not from the working directory or `__file__`, which do not exist there;
- read committed data only and write nothing;
- finish in seconds (the default deadline is 180 seconds per page; the Homeward example takes about 4);
- end with assertions that tie the page's numbers to the code.

Register the page in `GEO-INFER-TEST/doc_examples.json`, a JSON list of repository-relative `.md` paths with no duplicates. Pages that are not runnable carry no `python` fence. The Homeward docs test enforces that rule for its own set.

### 4. Tie the documentation to the example with a test

Copy the shape of `test_homeward_docs.py`. It fails when:

- the set is not the expected numbered pages plus the hub, or the hub misses a page;
- a relative link or anchor does not resolve;
- a page lacks "Where this lives" or "Related", or a path listed under "Where this lives" does not exist;
- a banned marketing word appears, or a page that should not carry a Python fence does;
- a number the page quotes differs from the example's constant, for example the reference events, the model sizes read from the committed fixtures, a command-line flag in the quickstart that the parser lacks, or the install command the example prints.

The test checks structure and numbers. It does not judge prose.

### 5. Register the pages

- Add the pages to `AUTHORITATIVE_DOCS` in `GEO-INFER-TEST/validate_documentation.py`, so the strict documentation check follows their links.
- Add the hub and the examples entry to `docs/index.md` and `docs/documentation-index.md`.
- Add the `REPOSITORY_DOC_HUBS` entry and regenerate with `rewrite_readme_agents.py`.
- Add a changelog entry, as other documentation changes do.

### 6. Write a one-prompt runbook

Place an `AGENT_PROMPT.md` next to the example. Mirror Homeward's: prerequisites with a pinned tool version, a clone, the install command, the check command with `--json`, serving on a loopback address, a verification by `curl` with a content marker, an optional screenshot only if a browser tool already exists, and a report that follows the results page's headings and states what the run does not establish. Add guardrails (do not modify tracked files, do not push, never claim a step passed without its output) and a table of failures. Then add a test, in the style of `test_agent_prompt_commands_match_the_repository`, that fails when the prompt names an option, path, heading or version the example does not have. See [The one-prompt agent runbook](13-agent-runbook.md).

### 7. Add a dashboard if the results deserve one

A dashboard is optional. If you add one, follow the contract Homeward's page keeps: one HTML file made from a fixed template and the run's JSON, no network and no external resource, a restrictive Content-Security-Policy, no `innerHTML`, non-finite numbers as `null`, no clock so that two builds are byte-identical, an atomic write, no overwrite of a run input, and labelled expected values for anything not read from the run. Test byte-identical rebuilds, hostile text and a failed run. See [Output files and the results dashboard](08-outputs-and-dashboard.md).

### 8. State the boundaries

Name which repository owns what, as the Homeward reference page does. In that division, GEO-INFER owns the domain and the experiment, GNN owns interchange, `fep_formal` owns the exact proof instance and LectureCreate owns frozen teaching editions. Say in each page what the example does not establish. A finite illustrative model supports no ecological, float32 or Lean claim from a local run.

## A checklist for a change

- The run passes its own check and the example's tests.
- Fixtures are fresh, or refreshed from the pinned revision.
- Every quoted number has one constant and a test.
- The prompt, the dashboard headings and the pages agree with the code.
- No retained edition or committed fixture was rewritten to pass.
- Claims stay at the strength of a finite illustrative model.

## Related

- [How active inference is used](06-active-inference-in-homeward.md) for what a deeper-planning or learning change would alter.
- [GNN specification, export and provenance](07-gnn-and-provenance.md) for the refresh procedure.
- [Verification](09-verification-and-tests.md) for the reference constants and how to add a check.
- [The retained seed study](10-seed-study.md) for new conditions and study editions.
- [The one-prompt agent runbook](13-agent-runbook.md) for the prompt pattern.
- Repository reference: [`cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`cascadia_model_matrix.md`](../../../GEO-INFER-ACT/docs/cascadia_model_matrix.md), [`cascadia_model_mismatch.md`](../../../GEO-INFER-ACT/docs/cascadia_model_mismatch.md).
