# Extending Homeward and writing your own example

Some changes to Homeward are safe and leave every committed file alone: another process seed, a shorter run, a new study design. Others change the model, and those have to move the fixtures, the reference numbers, the prompt, the tests and the documentation together. This page separates the two, lists ideas that are not implemented, and gives the pattern this repository uses to document a new worked example.

Every variation here runs the same declared model. Habitat and odor rules stay declared assumptions, and no change on this page fits them to fish telemetry.

## Where this lives

- [`GEO-INFER-ACT/examples/cascadia/cascadia_homing.yaml`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_homing.yaml): the model and simulation configuration.
- [`GEO-INFER-ACT/examples/cascadia/cascadia_homing.py`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_homing.py) and [`GEO-INFER-ACT/examples/cascadia/cascadia_study.py`](../../../GEO-INFER-ACT/examples/cascadia/cascadia_study.py): the single run and the seed study.
- [`GEO-INFER-ACT/examples/cascadia/AGENTS.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENTS.md): the example's rules, including reference-run custody.
- [`GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md`](../../../GEO-INFER-ACT/examples/cascadia/AGENT_PROMPT.md): the one-prompt runbook that a new example copies as a pattern.
- [`GEO-INFER-ACT/tests/integration/test_homeward_docs.py`](../../../GEO-INFER-ACT/tests/integration/test_homeward_docs.py): the docs test a new example adapts.
- [`GEO-INFER-TEST/doc_examples.json`](../../../GEO-INFER-TEST/doc_examples.json), [`GEO-INFER-TEST/validate_documentation.py`](../../../GEO-INFER-TEST/validate_documentation.py) and [`GEO-INFER-TEST/rewrite_readme_agents.py`](../../../GEO-INFER-TEST/rewrite_readme_agents.py): the registrations a documented example needs.
- [`docs/examples`](../../../docs/examples): where worked examples live.
- Reference: [`GEO-INFER-ACT/docs/cascadia_river_homing.md`](../../../GEO-INFER-ACT/docs/cascadia_river_homing.md), [`GEO-INFER-ACT/docs/cascadia_model_matrix.md`](../../../GEO-INFER-ACT/docs/cascadia_model_matrix.md) and [`GEO-INFER-ACT/docs/cascadia_model_mismatch.md`](../../../GEO-INFER-ACT/docs/cascadia_model_mismatch.md).

## Variations that change no committed file

Run these into a new output directory. They write nothing to `data/`.

| change | how | what to expect |
| --- | --- | --- |
| a different process seed | copy the configuration and change `simulation.process_seed` (below) | a different cue and transition history; the events move |
| a different agent seed | change `simulation.agent_seed` | no change in actions, because action selection is deterministic |
| a shorter or longer run | `--steps N` on `cascadia_homing.py` | the same trajectory up to step N |
| no figures | `--no-figures` | faster run, no figure or animation files |
| a different study grid | a copy of `study_design.json` passed to `cascadia_study.py --design` | a new study edition (see [The retained seed study](10-seed-study.md)) |

The configuration resolves its `data` paths against its own directory, so a copy elsewhere needs absolute paths. From the repository root, this makes a copy with process seed 3 outside the repository:

```bash
REPO=$(pwd)
EX=$REPO/GEO-INFER-ACT/examples/cascadia
sed -e "s#flowlines: \.\./\.\./\.\./#flowlines: $REPO/#" \
    -e "s#manifest: \.\./\.\./\.\./#manifest: $REPO/#" \
    -e "s#regional_layers: \.\./\.\./\.\./#regional_layers: $REPO/#" \
    -e "s#fixtures: data#fixtures: $EX/data#" \
    -e "s#process_seed: 7#process_seed: 3#" \
    $EX/cascadia_homing.yaml > /tmp/homeward_seed3.yaml
uv run python $EX/cascadia_homing.py --config /tmp/homeward_seed3.yaml \
  --output /tmp/homeward_seed3 --no-figures
jq '{entered_natal_step, reached_home_step, home_lower_bound_steps}' /tmp/homeward_seed3/summary.json
```

In a check for this page, process seed 3 entered the natal creek at step 19 and reached home at step 23, with the lower bound still 13. Those are the retained reference-condition values for seed 3, so the single run and the retained study agree. The `--steps 30` run of the reference seed gave the same events as the full run, 23 and 26.

A run with another seed is not the reference run. `local_check.py` runs the committed configuration and compares the events with the reference, so a changed `simulation.process_seed` in the committed file would move the events and fail its `reference_events` stage. That is why the copy above leaves the committed file alone. The dashboard shows a changed-seed run as "Not compared" against the reference.

## Changes that need a fixture refresh

Changing anything in `parameters` or `network` changes the compiled GNN source, domain sidecar or matrices. The run refuses to continue against the committed fixtures. For a changed `hold_drift` the error was:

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
