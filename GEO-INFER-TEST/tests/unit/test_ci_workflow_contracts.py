"""Pinned structural contracts for the GitHub Actions workflow definitions.

The workflow files are the behavioral surface of the CI-GATES items
(GS-001/002/005/006/007/008): these tests pin the YAML structure those fixes
depend on, the same way the acceptance probes grep the workflow sources.
"""

from __future__ import annotations

import copy
import importlib.util
from functools import cache
import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"


@cache
def _parsed_workflow(name: str) -> dict:
    document = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


def _load(name: str) -> dict:
    # Parse each immutable workflow once per test process. Return an independent
    # copy so a test cannot mutate the document seen by another contract.
    return copy.deepcopy(_parsed_workflow(name))


def _trigger(document: dict) -> dict:
    # PyYAML resolves a bare `on:` key to the boolean True (YAML 1.1).
    return document.get("on", document.get(True, {}))


def _dump(job: dict) -> str:
    # A wide dump keeps wrapped line-folding from splitting markers.
    return yaml.safe_dump(job, width=10**6)


def test_ci_runs_on_release_tags_for_the_release_gate():
    """GS-002: CI must run on v* tags so the release ci-gate has a run to wait for."""
    push = _trigger(_load("ci.yml"))["push"]
    assert push["tags"] == ["v*"]


def test_linux_numerical_jobs_provision_blas_before_backend_execution():
    """Cold PyTensor must link its declared BLAS without warning suppression."""
    jobs = _load("ci.yml")["jobs"]
    for name in ("validate", "build-smoke", "test", "manuscript"):
        job = jobs[name]
        assert job["runs-on"] == "ubuntu-latest"
        steps = job["steps"]
        indices = [
            index
            for index, step in enumerate(steps)
            if step.get("uses") == "./.github/actions/provision-pytensor-blas"
        ]
        assert len(indices) == 1
        assert indices[0] < next(
            index for index, step in enumerate(steps) if "run" in step
        )
    assert "./.github/actions/provision-pytensor-blas" not in _dump(
        jobs["process-contracts-windows"]
    )
    action = yaml.safe_load(
        (REPO_ROOT / ".github/actions/provision-pytensor-blas/action.yml").read_text(
            encoding="utf-8"
        )
    )
    script = action["runs"]["steps"][0]["run"]
    assert "libblas-dev" in script
    assert "PYTENSOR_FLAGS=blas__ldflags=-lblas" in script
    assert "GITHUB_ENV" in script
    assert "filterwarnings" not in script


def test_release_requires_ci_gate_and_always_verifies_wheels():
    """GS-002: the release job is gated on CI success and tag builds verify."""
    release = _load("release.yml")
    assert "ci-gate" in release["jobs"]
    assert "ci-gate" in release["jobs"]["release"]["needs"]

    build_steps = [
        step
        for step in release["jobs"]["release"]["steps"]
        if step.get("name") == "Build multi-package wheels"
    ]
    assert len(build_steps) == 1
    script = build_steps[0]["run"]
    assert "'--verify'" in script
    # The inverted conditional makes tag builds (empty inputs) verify.
    assert "run_isolated_verify != 'false'" in script


def test_release_attaches_wheels_to_the_release_object_after_verification():
    """REL-02: wheels must reach the release object, not only the 30-day artifact.

    v0.3.0 shipped wheel-less behind a green pipeline because release.yml
    published its 45 wheels solely as the ``geo-infer-wheels`` artifact and
    the release object stayed PDF-only until a manual owner attach. This pins
    the codified attach: it runs after the namespace verification, the
    retention artifact survives beside it, and both skip paths are annotated.
    """
    job = _load("release.yml")["jobs"]["release"]
    # `gh release upload` writes assets; the workflow-level grant is read-only.
    assert job["permissions"]["contents"] == "write"

    names = [step.get("name", "") for step in job["steps"]]
    verify_index = names.index("Verify built wheels cover all distribution namespaces")
    attach_index = names.index("Attach wheels to the release object")
    assert attach_index > verify_index, "the attach must follow the wheel verification"
    # Retention artifact and release attach are complementary, not exclusive.
    assert "Upload wheel artifacts" in names

    attach = job["steps"][attach_index]
    assert attach["env"]["GH_TOKEN"] == "${{ github.token }}"
    script = attach["run"]
    assert 'gh release upload "$GITHUB_REF_NAME" dist/*.whl --clobber' in script
    # A dispatch may run at a branch, and a tag may precede its release
    # object; both cases skip loudly via workflow annotations, never silently.
    assert '[ "$GITHUB_REF_TYPE" != "tag" ]' in script
    assert "::notice::" in script
    assert "::warning::" in script
    # Count equality cannot detect a stale or substituted wheel.
    assert "set -euo pipefail" in script
    assert script.index("gh release upload") < script.index("gh api --paginate --slurp")
    assert "releases/tags/$GITHUB_REF_NAME" in script
    assert "releases/$release_id/assets" in script
    assert "validate_wheel_receipt.py" in script
    assert (
        '--directory dist --revision "$GITHUB_SHA" --require-clean --release-assets'
        in script
    )


def test_validate_job_delegates_gates_to_the_shared_arms():
    """GS-005: gates live in one non-matrix job, and that job runs arms.

    The command text lives in scripts/gate.py only; a workflow that repeats a
    validator, lint or secret-scan command is the duplication that
    test_gate_contracts.py forbids.
    """
    jobs = _load("ci.yml")["jobs"]
    assert "validate" in jobs
    assert "strategy" not in jobs["validate"], "gate job must not be a matrix leg"
    gate_text = _dump(jobs["validate"])
    for call in (
        "scripts/gate.py docs",
        "scripts/gate.py gates",
        "scripts/gate.py lint",
        "scripts/gate.py manuscript-artifacts manuscript-convergence",
    ):
        assert call in gate_text, f"missing arm call: {call}"
    for inline in (
        "validate_repo_contracts.py",
        "validate_packaging.py",
        "validate_logging_hygiene.py",
        "validate_documentation.py",
        "validate_doc_examples.py",
        "validate_skills.py",
        "validate_test_contracts.py",
        "validate_model_contracts.py",
        "run_model_audit.py",
        "gitleaks detect",
        "ruff check",
        "ruff format",
        "generate_research_artifacts.py",
    ):
        assert inline not in gate_text, f"gate command copied into ci.yml: {inline}"
    # The coverage floor needs this event's base commit; it is CI-only.
    assert "check_coverage_floor.py" in gate_text

    test_text = _dump(jobs["test"])
    assert "scripts/gate.py test-${{ matrix.category }}" in test_text
    for marker in (
        "validate_repo_contracts.py",
        "gitleaks",
        "check_coverage_floor.py",
        "run_unified_tests.py",
    ):
        assert marker not in test_text, f"gate duplicated in test legs: {marker}"


def test_coverage_floor_falls_back_to_empty_tree():
    """GS-004: an unresolvable base must widen the diff, not degrade to no-op."""
    gate_text = _dump(_load("ci.yml")["jobs"]["validate"])
    assert "git hash-object -t tree /dev/null" in gate_text


def test_coverage_floor_diff_gate_resolves_full_tree_not_head_parent():
    """CI-02: a v* tag push carries a zero event.before and no PR base; the
    remaining diff-scope gate (module coverage floors) must branch to the
    GS-004 empty-tree (full-tree) measurement instead of silently degrading
    to HEAD^, whose scope covers only the tagged commit. The former
    changed-file lint gate was a strict subset of the whole-tree hygiene
    step, so it no longer carries a diff base."""
    steps = _load("ci.yml")["jobs"]["validate"]["steps"]
    gate_scripts = [
        str(step["run"])
        for step in steps
        if isinstance(step, dict) and 'base_sha="$BASE_SHA"' in str(step.get("run", ""))
    ]
    assert len(gate_scripts) == 1
    assert "check_coverage_floor.py" in gate_scripts[0]
    tag_branch = (
        'if [ "$GITHUB_REF_TYPE" = "tag" ] || [[ "$base_sha" =~ ^0{40}$ ]]; then'
    )
    head_fallback = 'git rev-parse --verify "$HEAD_SHA^"'
    empty_tree = 'base_sha="$(git hash-object -t tree /dev/null)"'
    for script in gate_scripts:
        assert tag_branch in script, "tag/zero-base branch missing"
        branch_pos = script.index(tag_branch)
        # Missing/invalid dispatch and schedule bases also select the full
        # tree, rather than silently narrowing coverage to the last commit.
        assert branch_pos < script.index("^[0-9a-f]{40}$")
        assert head_fallback not in script
        assert script.count(empty_tree) == 2
        branch_body = script[branch_pos : script.index("elif", branch_pos)]
        assert empty_tree in branch_body
        assert head_fallback not in branch_body


def test_each_category_run_is_immediately_followed_by_its_own_retention():
    """GS-001: a category's reports upload before any later category wipes them."""
    steps = _load("ci.yml")["jobs"]["test"]["steps"]
    version_token = "${{ matrix.python-version }}"
    for index, step in enumerate(steps):
        name = step.get("name", "")
        if not (name.startswith("Run ") and name.endswith(" tests")):
            continue
        category = name[len("Run ") : -len(" tests")]
        assert "scripts/gate.py test-${{ matrix.category }}" in str(
            steps[index]["run"]
        ), f"{name} does not run the shared arm"
        retain = steps[index + 1].get("name", "")
        assert retain == f"Retain {category} test reports", (
            f"{name} is not immediately followed by its own retention step"
        )
        artifact = steps[index + 1]["with"]["name"]
        assert artifact == "geo-infer-" + category + "-reports-py" + version_token


def test_test_matrix_covers_all_categories_per_interpreter():
    """GS-005: every category is its own matrix leg for both interpreters."""
    matrix = _load("ci.yml")["jobs"]["test"]["strategy"]["matrix"]
    assert sorted(matrix["python-version"]) == ["3.11", "3.12"]
    assert matrix["category"] == [
        "unit",
        "integration",
        "performance",
        "system",
        "h3",
        "slow",
    ]


def test_build_smoke_builds_wheels_in_pr_ci():
    """GS-006: the real wheel build stays reachable from PRs through ci:full.

    Default PRs and tag pushes skip the wheel build (release.yml builds and
    verifies every wheel on tags); push, schedule, dispatch and ci:full-labeled
    PRs run both interpreter legs.
    """
    job = _load("ci.yml")["jobs"]["build-smoke"]
    build = _dump(job)
    assert job["if"] == _BUILD_SMOKE_IF
    assert "build_package_wheels.py" in build
    assert "--outdir" in build
    assert "--verify --verify-extras" in build
    assert "Retain installed wheel evidence" in build
    assert "include-hidden-files: true" in build
    assert sorted(job["strategy"]["matrix"]["python-version"]) == ["3.11", "3.12"]


def test_documentation_examples_have_a_persistent_ci_gate():
    """The doc-example validator runs in the gate job through the gates arm."""
    validate = _dump(_load("ci.yml")["jobs"]["validate"])
    assert "scripts/gate.py gates" in validate


def test_manuscript_filter_matches_the_pinned_pandoc_build():
    """Crossref releases 0.3.25 and 0.3.25a print the same filter version."""
    steps = _load("ci.yml")["jobs"]["manuscript"]["steps"]
    names = [step.get("name") for step in steps]
    install = names.index("Install pinned pandoc and pandoc-crossref")
    assert install < names.index("Render the manuscript and run root profiles")
    script = steps[install]["run"]
    assert "/3.11/pandoc-3.11-linux-amd64.tar.gz" in script
    assert "/v0.3.25a/pandoc-crossref-Linux-X64.tar.xz" in script
    digest = "7f8b7c5c91233db2dcb1145fa580a9ee8343695589bdb0ece8661490bc12a644"
    assert f'{digest}  /tmp/pandoc-crossref.tar.xz" | sha256sum -c -' in script
    assert "pandoc --version" in script and "pandoc-crossref --version" in script
    guard = script.index("built with Pandoc v${pandoc_version},")
    assert script.index("sudo tar -xJf") < guard < script.index("exit 1", guard)


def test_manuscript_jobs_use_registered_root_profiles_and_receipts():
    """The render arm owns the render and both registered ROOT profiles."""
    steps = _load("ci.yml")["jobs"]["manuscript"]["steps"]
    render = next(
        step["run"]
        for step in steps
        if step.get("name") == "Render the manuscript and run root profiles"
    )
    assert "scripts/gate.py manuscript-render" in render
    upload = next(
        step
        for step in steps
        if step.get("name") == "Retain root manuscript execution evidence"
    )
    assert upload["if"] == "always()"
    assert upload["with"]["if-no-files-found"] == "error"


def test_manuscript_retains_bounded_producer_evidence_before_later_gates():
    """A render failure must preserve the producer's actual attribution tier."""
    steps = _load("ci.yml")["jobs"]["manuscript"]["steps"]
    names = [step.get("name", "") for step in steps]
    retained = names.index("Retain generated research evidence")
    validated = names.index("Validate bounded research evidence custody")
    custody = names.index("Retain research custody result")
    assert names.index("Generate research artifacts") < validated < custody < retained
    assert retained < names.index("Check published artifacts converge")
    validation = steps[validated]
    assert validation["id"] == "research_evidence"
    assert validation["if"] == "always()"
    assert "validate_research_evidence.py" in validation["run"]
    assert (
        "--receipt-path .geo-infer-test-results/research-custody.json"
        in validation["run"]
    )
    assert steps[custody]["if"] == "always()"
    assert (
        steps[custody]["with"]["path"]
        == ".geo-infer-test-results/research-custody.json"
    )
    assert steps[custody]["with"]["if-no-files-found"] == "error"
    upload = steps[retained]
    assert (
        upload["if"]
        == "${{ always() && steps.research_evidence.outcome == 'success' }}"
    )
    assert upload["with"]["if-no-files-found"] == "error"
    assert set(upload["with"]["path"].splitlines()) == {
        "output/data/research_manifest.json",
        "output/data/research_inventory.json",
        "output/data/research_verification.json",
        "output/data/manuscript_variables.json",
        "output/figures/figure_registry.json",
    }


def test_standalone_import_probes_install_locked_process_dependency():
    steps = _load("import-probes.yml")["jobs"]["probes"]["steps"]
    resolve = next(step["run"] for step in steps if step.get("id") == "locked_tools")
    install = next(
        step["run"]
        for step in steps
        if step.get("name") == "Install standalone probe test tools"
    )
    assert "psutil_version" in resolve and 'pkg.get("name") == "psutil"' in resolve
    assert '"psutil==${{ steps.locked_tools.outputs.psutil_version }}"' in install


def test_workflow_definitions_are_linted_in_ci():
    """GS-008: a workflow-lint job runs actionlint on the workflow sources."""
    lint = _dump(_load("ci.yml")["jobs"]["workflow-lint"])
    assert "actionlint" in lint


def test_gnn_interchange_only_runs_on_contract_relevant_changes():
    """GS-007: no unfiltered push/PR legs duplicate the paired interchange run."""
    trigger = _trigger(_load("gnn-interchange.yml"))
    assert "push" not in trigger
    paths = trigger["pull_request"]["paths"]
    assert "GEO-INFER-ACT/**" in paths
    assert "GEO-INFER-TEST/validate_gnn_interchange.py" in paths
    assert ".github/gnn-pair.json" in paths
    assert ".github/workflows/gnn-interchange.yml" in paths


def test_gnn_interchange_publishes_stable_check_name_and_selects_the_pin():
    """The 3.12 matrix leg carries the stable fleet check name."""
    job = _load("gnn-interchange.yml")["jobs"]["interchange"]
    assert "matrix.python" in job["name"]
    assert "gnn conformance (pinned)" in job["name"]
    assert job["strategy"]["matrix"]["python"] == ["3.11", "3.12"]
    assert "if" not in job
    steps = job["steps"]
    pair_reader = next(
        step["run"]
        for step in steps
        if step.get("name") == "Select the reviewed companion revision"
    )
    # The step selects the revision the companion checkout is made at; the pin
    # shape, the pointer and the specifications belong to the shared reader the
    # `gnn` arm runs from that checkout's interpreter.
    assert "pair['revision']" in pair_reader
    assert "re.fullmatch" not in pair_reader
    geo_runtime = next(
        step for step in steps if step.get("name") == "Install GEO locked runtime"
    )
    gnn_runtime = next(
        step for step in steps if step.get("name") == "Install GNN locked runtime"
    )
    assert geo_runtime["env"]["GEO_PYTHON"] == "${{ matrix.python }}"
    assert '--project geo --locked --python "$GEO_PYTHON"' in geo_runtime["run"]
    assert "--project gnn --locked --python 3.12" in gnn_runtime["run"]
    runs = "\n".join(str(step.get("run", "")) for step in steps)
    assert "cp geo/.github/gnn-pair.json receipts/pair.json" in runs


def test_every_workflow_definition_parses():
    for workflow in sorted(WORKFLOWS.glob("*.yml")):
        document = yaml.safe_load(workflow.read_text(encoding="utf-8"))
        assert isinstance(document, dict), workflow.name
        assert "jobs" in document, workflow.name


def test_pr_triggers_share_one_branch_policy():
    """GS19-21: PR legs target main/develop across all three CI workflows."""
    ci_branches = _trigger(_load("ci.yml"))["pull_request"]["branches"]
    assert ci_branches == ["main", "develop"]
    for name in ("gnn-interchange.yml", "import-probes.yml"):
        branches = _trigger(_load(name))["pull_request"]["branches"]
        assert branches == ci_branches, name


def test_release_job_is_timeout_bounded_and_release_queue_is_serialized():
    """GS19-22 + CI-08: the release job has a ceiling; one target's releases queue.

    CI-08: keying on ``github.ref`` gave every branch dispatch its own group
    and never tied the group to the release object being written. The group
    is keyed on the release target: tag refs (the tag push and a
    workflow_dispatch recovery run at that tag) resolve to ``tag-<name>``;
    branch dispatches, which never write a release object, share one fixed
    ``dispatch`` group.
    """
    release = _load("release.yml")
    assert release["jobs"]["release"].get("timeout-minutes") == 60
    concurrency = release["concurrency"]
    assert concurrency["group"] == (
        "geo-infer-release-${{ github.ref_type == 'tag'"
        " && format('tag-{0}', github.ref_name) || 'dispatch' }}"
    )
    # The dispatch case: a branch dispatch must not key per-branch on the ref.
    assert "github.ref }}" not in concurrency["group"]
    assert "|| 'dispatch'" in concurrency["group"]
    assert concurrency.get("cancel-in-progress", False) is False


def test_release_ci_gate_polls_only_the_tag_push_run():
    """CI-07: other ci.yml runs on the tagged SHA must not shadow the tag's run.

    A tagged main-tip SHA carries a main-push run (routinely cancelled by
    supersession), the tag-push run, and schedule/dispatch runs. The gate
    polls only the tag-push run and exports its id for the REL-03 attach.
    """
    gate = _load("release.yml")["jobs"]["ci-gate"]
    steps = [s for s in gate["steps"] if s.get("id") == "wait_ci"]
    assert len(steps) == 1
    script = steps[0]["run"]
    assert '--commit "$GITHUB_SHA"' in script
    assert '--event push --branch "$GITHUB_REF_NAME"' in script
    assert "--limit 1" in script
    assert 'echo "ci_run_id=$run_id" >> "$GITHUB_OUTPUT"' in script
    # The id is exported only on the success branch, never for a failed run.
    success = script.index('if [ "$conclusion" = "success" ]; then')
    assert success < script.index("ci_run_id=") < script.index("exit 0")
    assert gate["outputs"]["ci_run_id"] == "${{ steps.wait_ci.outputs.ci_run_id }}"


def test_release_attaches_the_manuscript_pdf_from_the_gate_validated_run():
    """REL-03: the PDF reaches the release object from the ci-gate's CI run.

    v0.3.0 carries the manuscript PDF but no workflow attached it. The
    release job cross-run downloads ci.yml's render receipts from exactly
    the run the ci-gate validated; it never renders LaTeX itself (the
    release job has a 60-minute ceiling).
    """
    release = _load("release.yml")
    job = release["jobs"]["release"]
    assert job["permissions"] == {"contents": "write", "actions": "read"}

    names = [step.get("name", "") for step in job["steps"]]
    wheel_index = names.index("Attach wheels to the release object")
    pdf_index = names.index("Attach the manuscript PDF to the release object")
    assert pdf_index > wheel_index, "the wheels attach first"

    step = job["steps"][pdf_index]
    assert step["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert step["env"]["CI_RUN_ID"] == "${{ needs.ci-gate.outputs.ci_run_id }}"
    script = step["run"]
    artifact = "geo-infer-manuscript-render-receipts"
    assert 'gh run download "$CI_RUN_ID"' in script
    assert f"--name {artifact}" in script
    assert 'asset="GEO-INFER-manuscript-${released}.pdf"' in script
    assert 'gh release upload "$GITHUB_REF_NAME" "$asset" --clobber' in script
    # Non-tag refs, gate-less dispatches and a missing release object skip
    # loudly; an absent PDF in the validated receipts fails closed.
    assert '[ "$GITHUB_REF_TYPE" != "tag" ]' in script
    assert '[ -z "$CI_RUN_ID" ]' in script
    assert script.count("::warning::") == 2
    assert '[ ! -s "$pdf" ]' in script
    assert 'grep -Fxq "$asset" <<< "$assets"' in script

    # The artifact name and PDF path are the ones ci.yml actually uploads.
    uploads = [
        s
        for s in _load("ci.yml")["jobs"]["manuscript"]["steps"]
        if s.get("with", {}).get("name") == artifact
    ]
    assert len(uploads) == 1
    assert "output/pdf/GEO-INFER_combined.pdf" in uploads[0]["with"]["path"]
    assert 'pdf="manuscript-receipts/GEO-INFER_combined.pdf"' in script

    release_text = _dump(release["jobs"])
    for marker in ("render_manuscript_pdf.py", "xelatex", "texlive"):
        assert marker not in release_text, f"release must not render: {marker}"


def test_scheduled_runs_get_their_own_concurrency_bucket():
    """CI-06: schedule events must not share the push-to-main group.

    The weekly slow-scheduled lane resolves github.ref to refs/heads/main,
    which previously collided with push concurrency and let the Monday
    fire (or a mid-lane push) cancel the slow category.
    """
    group = _load("ci.yml")["concurrency"]["group"]
    assert "'schedule'" in group
    assert "'scheduled'" in group
    # Non-schedule events keep the existing PR-number/ref behavior.
    assert "github.event.pull_request.number || github.ref" in group
    # The push expression is preserved verbatim (the schedule arm only
    # prepends a ternary to the same parenthesized fallback).
    assert (
        group == "geo-infer-ci-${{ github.workflow }}-"
        "${{ github.event_name == 'schedule' && 'scheduled' ||"
        " (github.event.pull_request.number || github.ref) }}"
    )


CI_EXCLUDED_PACKAGES = ("cupy", "mayavi")
_FULL_PR_IF = (
    "(github.event_name != 'pull_request' || "
    "contains(github.event.pull_request.labels.*.name, 'ci:full'))"
)
_BUILD_SMOKE_IF = f"github.ref_type != 'tag' && {_FULL_PR_IF}"
_TEST_AND_WINDOWS_IF = (
    "!cancelled() && "
    "(github.ref_type != 'tag' || needs.classify-tag.outputs.coordinated == 'true')"
)


def test_category_and_windows_gates_run_on_coordinated_tags():
    """Release wheels do not substitute for category and Windows checks."""
    jobs = _load("ci.yml")["jobs"]
    for name in ("test", "process-contracts-windows"):
        assert jobs[name]["needs"] == "classify-tag"
    assert jobs["test"]["if"].strip() == _TEST_AND_WINDOWS_IF
    assert jobs["process-contracts-windows"]["if"].strip() == (
        f"{_TEST_AND_WINDOWS_IF} && {_FULL_PR_IF}"
    )
    for name in ("paired-interchange", "validate", "fast-contracts", "workflow-lint"):
        assert "if" not in jobs[name], name


def test_ci_tag_classifier_matches_release_snapshot_guard():
    classifier = _load("ci.yml")["jobs"]["classify-tag"]
    assert classifier["if"] == "github.ref_type == 'tag'"
    assert (
        classifier["outputs"]["coordinated"] == "${{ steps.tag.outputs.coordinated }}"
    )
    step = next(step for step in classifier["steps"] if step.get("id") == "tag")
    release_guard = next(
        step
        for step in _load("release.yml")["jobs"]["release"]["steps"]
        if step.get("name") == "Reject a calendar snapshot for asset publication"
    )
    prefix = '"$GITHUB_REF_NAME" =~ '
    ci_pattern = step["run"].split(prefix, 1)[1].split(" ]]", 1)[0]
    release_pattern = release_guard["run"].split(prefix, 1)[1].split(" ]]", 1)[0]
    assert ci_pattern == release_pattern
    for tag in ("v2026.12.27", "v2026.12.27.12"):
        assert re.fullmatch(ci_pattern, tag)
    for tag in ("v0.3.0", "v0.3.0-rc1"):
        assert not re.fullmatch(ci_pattern, tag)
    assert step["run"].split("else\n", 1) == [
        f'if [[ "$GITHUB_REF_NAME" =~ {ci_pattern} ]]; then\n'
        '  echo "coordinated=false" >> "$GITHUB_OUTPUT"\n',
        '  echo "coordinated=true" >> "$GITHUB_OUTPUT"\nfi\n',
    ]


def test_weekly_schedule_and_tag_triggers_stay_pinned():
    """The weekly envelope and the v* tag trigger the release gate polls remain."""
    trigger = _trigger(_load("ci.yml"))
    assert trigger["schedule"] == [{"cron": "0 6 * * 1"}]
    assert trigger["push"]["tags"] == ["v*"]
    assert trigger["pull_request"]["branches"] == ["main", "develop"]


def test_ci_full_is_checked_on_pr_updates_without_label_only_runs():
    trigger = _trigger(_load("ci.yml"))["pull_request"]
    assert trigger["types"] == ["opened", "synchronize", "reopened"]


def test_manual_homeward_qualification_cancels_superseded_runs():
    """The dispatch-only browser qualification workflow shares one concurrency group."""
    document = _load("homeward.yml")
    assert document["concurrency"] == {
        "group": "homeward-${{ github.ref }}",
        "cancel-in-progress": True,
    }


def _workspace_sync_commands(text: str) -> list[str]:
    """Return every ``uv sync`` command in a workflow, continuations joined."""
    joined = re.sub(r"\\\n\s*", " ", text)
    return [
        line.strip() for line in joined.splitlines() if re.match(r"^\s*uv sync\b", line)
    ]


def test_workspace_syncs_install_every_dependency_group():
    """DEP-02: workspace syncs install PEP 735 groups as well as extras.

    ``uv sync`` installs only the default ``dev`` group, so the per-module
    ``[dependency-groups] test`` declarations would never reach CI without
    ``--all-groups``. Every workspace-wide sync keeps the CPU-runner package
    exclusions alongside it.
    """
    commands = [
        command
        for workflow in sorted(WORKFLOWS.glob("*.yml"))
        + sorted((REPO_ROOT / ".github/actions").glob("*/action.yml"))
        for command in _workspace_sync_commands(workflow.read_text(encoding="utf-8"))
        if "--all-packages" in command
    ]
    assert len(commands) >= 3
    for command in commands:
        tokens = command.split()
        assert {"--locked", "--all-extras", "--all-groups"} <= set(tokens), command
        excluded = {
            tokens[index + 1]
            for index, token in enumerate(tokens[:-1])
            if token == "--no-install-package"
        }
        assert set(CI_EXCLUDED_PACKAGES) <= excluded, command


def test_import_probes_derive_pytest_from_the_workspace_lock():
    """GS19-23: no floating pytest pin; the version comes from uv.lock."""
    job = _dump(_load("import-probes.yml")["jobs"]["probes"])
    assert "steps.locked_tools.outputs.pytest_version" in job
    assert "pytest==8.4.2" not in job


def test_import_probes_do_not_rerun_on_main_push():
    """CI-09: a merge must not re-run the probe matrix its PR leg just ran.

    GS-007 dropped the same duplicate push leg from gnn-interchange.yml; the
    probes keep their PR leg and an on-demand workflow_dispatch.
    """
    trigger = _trigger(_load("import-probes.yml"))
    assert "push" not in trigger
    assert "pull_request" in trigger
    assert "workflow_dispatch" in trigger


def test_repo_wide_format_check_is_scheduled():
    """GS19-03: a periodic repo-wide ruff format --check surface exists."""
    document = _load("format-check.yml")
    triggers = _trigger(document)
    assert "schedule" in triggers
    assert "workflow_dispatch" in triggers
    assert "ruff format --check" in _dump(document["jobs"])


def test_generated_signposts_carry_ci_strict_flags():
    """GS19-02: rendered README/AGENTS commands mirror the CI invocations.

    The generator's embedded command blocks must not document flags weaker
    than the CI invocation (GS19-02): --strict-import-smoke and
    --warnings-fatal belong on the signpost commands exactly as in ci.yml.
    """
    spec = importlib.util.spec_from_file_location(
        "geo_infer_rewrite_readme_agents_for_contracts",
        REPO_ROOT / "GEO-INFER-TEST" / "rewrite_readme_agents.py",
    )
    assert spec is not None and spec.loader is not None
    rewriter = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = rewriter
    spec.loader.exec_module(rewriter)
    modules = {
        "GEO-INFER-TEST": rewriter.ModuleInfo(
            name="GEO-INFER-TEST",
            path=REPO_ROOT / "GEO-INFER-TEST",
            package="geo_infer_test",
            description="Unified testing framework",
            version="0.3.0",
            dependencies=[],
            source_files=1,
            test_files=1,
        ),
    }

    readme = rewriter.render_root_readme(modules, 1, 1)
    agents = rewriter.render_root_agents(modules)

    for rendered in (readme, agents):
        assert (
            "validate_repo_contracts.py --strict-source-language"
            " --strict-import-smoke" in rendered
        )
        assert "validate_skills.py --check-xrefs --warnings-fatal" in rendered


def test_slow_complement_is_required_for_both_release_interpreters():
    jobs = _load("ci.yml")["jobs"]
    matrix = jobs["test"]["strategy"]["matrix"]
    assert set(matrix["python-version"]) == {"3.11", "3.12"}
    assert set(matrix["category"]) == {
        "unit",
        "integration",
        "performance",
        "system",
        "h3",
        "slow",
    }
    assert jobs["test"]["if"].strip() == _TEST_AND_WINDOWS_IF
    assert jobs["test"]["strategy"]["fail-fast"] is False
    assert "slow-scheduled" not in jobs
    assert (
        jobs["paired-interchange"]["uses"] == "./.github/workflows/gnn-interchange.yml"
    )


def test_fast_and_validation_jobs_retain_full_attempt_artifacts():
    jobs = _load("ci.yml")["jobs"]
    for name in ("fast-contracts", "validate", "process-contracts-windows"):
        uploads = [
            step
            for step in jobs[name]["steps"]
            if "actions/upload-artifact@" in step.get("uses", "")
        ]
        assert len(uploads) == 1
        assert uploads[0]["if"] == "always()"
        assert uploads[0]["with"]["include-hidden-files"] is True
        assert uploads[0]["with"]["if-no-files-found"] == "error"
        assert uploads[0]["with"]["path"] == ".geo-infer-test-results/"
    assert "needs" not in jobs["fast-contracts"]
    fast = _dump(jobs["fast-contracts"])
    assert "scripts/gate.py fast" in fast
    assert "./.github/actions/sync-cpu-workspace" in fast


def test_process_tree_contract_has_real_hosted_windows_execution():
    job = _load("ci.yml")["jobs"]["process-contracts-windows"]
    assert job["runs-on"] == "windows-latest"
    assert job["if"].strip() == f"{_TEST_AND_WINDOWS_IF} && {_FULL_PR_IF}"
    assert "test_execution_contracts.py" in _dump(job)
    assert "test_process_ownership_contracts.py" in _dump(job)
    assert (
        "timeout_terminates" not in _dump(job).split("'-k',")[1].split("--junitxml")[0]
    )
    assert "continue-on-error" not in job


def test_paired_interchange_consumers_trigger_and_receipt_custody():
    workflow = _load("gnn-interchange.yml")
    trigger = _trigger(workflow)
    assert "workflow_call" in trigger
    paths = trigger["pull_request"]["paths"]
    for path in (
        "GEO-INFER-SPACE/**",
        "GEO-INFER-TIME/**",
        "GEO-INFER-TEST/src/**",
        "pyproject.toml",
        "**/pyproject.toml",
        "uv.lock",
        "conftest.py",
    ):
        assert path in paths
    job = workflow["jobs"]["interchange"]
    geo_checkout = next(
        step for step in job["steps"] if step.get("with", {}).get("path") == "geo"
    )
    assert geo_checkout["with"]["ref"] == "${{ github.sha }}"
    conformance = next(
        step["run"]
        for step in job["steps"]
        if "scripts/gate.py gnn" in step.get("run", "")
    )
    assert "--output receipts/interchange.json" in conformance
    assert '--expect-geo-revision "$GITHUB_SHA"' in conformance
    assert "> receipts" not in conformance
    # The invocation and every receipt assertion live in the arm; this job
    # keeps no second copy and no separate verification step.
    job_text = _dump(job)
    assert "validate_gnn_interchange.py" not in job_text
    assert not any(
        step.get("name") == "Verify exact candidate receipt and retained artifacts"
        for step in job["steps"]
    )
    gate_source = (REPO_ROOT / "scripts" / "gate.py").read_text(encoding="utf-8")
    for marker in ("custody_complete", "sha256", 'document["gnn"]["revision"]'):
        assert marker in gate_source, marker


def test_paired_gauge_replay_uses_separate_runtimes_and_retains_diagnostics():
    """Exercise the pinned GNN exporter and the actual GEO consumer on both legs."""
    steps = _load("gnn-interchange.yml")["jobs"]["interchange"]["steps"]
    script = next(s["run"] for s in steps if "qualify_factored.py" in s.get("run", ""))
    assert 'cmp receipts/discharge.json "$gauges/discharge.json"' in script
    assert "gnn/.venv/bin/python gnn/docs/other/geo_infer/qualify_factored.py" in script
    assert "--step-seconds 86400 --check" in script
    assert "geo/.venv/bin/python -m geo_infer_act.runners.gauge_replay" in script
    assert "receipts/discharge.json receipts/gauge-replay.json" in script
    check = next(s for s in steps if "test_gauge_replay.py" in s.get("run", ""))
    assert check["working-directory"] == "geo"
    assert (
        check["env"]["GEO_GAUGE_RECEIPT"]
        == "${{ github.workspace }}/receipts/gauge-replay.json"
    )
    assert steps.index(check) > next(
        i for i, s in enumerate(steps) if s.get("run") == script
    )
    assert "continue-on-error" not in check
    assert steps[-1]["with"]["path"] == "receipts/"


def test_cpu_jobs_explicitly_provision_real_duckdb_spatial_runtime():
    for name in ("validate", "fast-contracts", "test"):
        job = _load("ci.yml")["jobs"][name]
        provision = next(
            step
            for step in job["steps"]
            if step.get("name") == "Provision compatible DuckDB Spatial runtime"
        )
        assert "provision_duckdb_spatial.py" in provision["run"]
        assert "json.loads" in provision["run"] and "verified" in provision["run"]
        assert "continue-on-error" not in provision


def test_called_and_standalone_pair_jobs_have_distinct_concurrency_groups():
    group = _load("gnn-interchange.yml")["concurrency"]["group"]
    assert "github.workflow" in group and "github.event_name" in group


def test_cpu_workspace_setup_is_shared_and_remains_fail_closed():
    jobs = _load("ci.yml")["jobs"]
    for name in ("validate", "fast-contracts", "test", "manuscript"):
        steps = jobs[name]["steps"]
        sync = [
            step
            for step in steps
            if step.get("uses") == "./.github/actions/sync-cpu-workspace"
        ]
        assert len(sync) == 1, name
        assert "continue-on-error" not in sync[0]
        assert not _workspace_sync_commands(_dump(jobs[name]))
        setup_index = next(
            i
            for i, step in enumerate(steps)
            if step.get("uses", "").startswith("astral-sh/setup-uv@")
        )
        assert steps.index(sync[0]) > setup_index


def test_cpu_cache_has_one_writer_per_interpreter_and_no_environment_reuse():
    jobs = _load("ci.yml")["jobs"]
    for name in ("validate", "fast-contracts", "test", "manuscript"):
        setup = next(
            step
            for step in jobs[name]["steps"]
            if step.get("uses", "").startswith("astral-sh/setup-uv@")
        )["with"]
        expected = (
            "cpu-workspace-py${{ matrix.python-version }}"
            if name == "test"
            else "cpu-workspace-py" + jobs[name]["env"]["UV_PYTHON"]
        )
        assert setup["cache-suffix"] == expected
        assert setup["enable-cache"] is True
        assert setup["save-cache"] == (
            "${{ matrix.category == 'unit' }}" if name == "test" else False
        )
        assert setup["cache-dependency-glob"].splitlines() == [
            "**/pyproject.toml",
            "**/uv.lock",
            ".python-version",
        ]
        # Only the uv package download/build cache is reused; the composite
        # action still constructs and synchronizes each job's environment.
        assert ".venv" not in setup.get("cache-local-path", "")


def test_cpu_cache_readers_do_not_prune_unsaved_cache():
    jobs = _load("ci.yml")["jobs"]
    for name in ("validate", "fast-contracts", "manuscript"):
        assert not any(
            "uv cache prune" in step.get("run", "") for step in jobs[name]["steps"]
        )
    pruning = [
        step
        for step in jobs["test"]["steps"]
        if "uv cache prune" in step.get("run", "")
    ]
    assert len(pruning) == 1
    assert pruning[0]["if"] == "always() && matrix.category == 'unit'"


def test_cpu_workspace_binds_native_lookup_after_frozen_install():
    action = yaml.safe_load(
        (REPO_ROOT / ".github/actions/sync-cpu-workspace/action.yml").read_text()
    )
    install, configure = action["runs"]["steps"]
    assert "uv sync --locked" in install["run"]
    assert configure["if"] == "runner.os == 'Linux'"
    assert (
        "uv run --frozen --no-sync python GEO-INFER-TEST/native_io_profile.py"
        in configure["run"]
    )
    assert '--github-env "$GITHUB_ENV"' in configure["run"]
    jobs = _load("ci.yml")["jobs"]
    assert "native-io-experiment" not in jobs
    assert "DEBUG-geo-native-io" not in _dump(jobs)
    for name in (
        "validate",
        "fast-contracts",
        "test",
        "manuscript",
        "optional-data-services",
    ):
        steps = jobs[name]["steps"]
        sync = next(
            i
            for i, step in enumerate(steps)
            if step.get("uses") == "./.github/actions/sync-cpu-workspace"
        )
        assert sync < next(
            i for i, step in enumerate(steps) if i > sync and "run" in step
        )

    assert "./.github/actions/sync-cpu-workspace" not in _dump(jobs["build-smoke"])
    assert "--no-project" in _dump(jobs["build-smoke"])


def test_template_pdf_is_a_separate_read_only_render():
    workflow = _load("manuscript-template.yml")
    assert set(_trigger(workflow)) == {"pull_request", "workflow_dispatch"}
    paths = _trigger(workflow)["pull_request"]["paths"]
    assert "docs/manuscript/generate_research_artifacts.py" in paths
    assert "uv.lock" in paths
    assert "scripts/render_manuscript_pdf.py" in paths
    assert workflow["permissions"] == {"contents": "read"}
    job = workflow["jobs"]["template"]
    assert "permissions" not in job
    guard = "github.event.pull_request.head.repo.full_name == github.repository"
    assert guard in job["if"]
    assert job["steps"][0]["with"]["persist-credentials"] is False
    assert job["steps"][0]["with"]["ref"] == "${{ env.GEO_SOURCE_COMMIT }}"
    pin = job["env"]["GEO_TEMPLATE_COMMIT"]
    assert re.fullmatch(r"[0-9a-f]{40}", pin)
    guide = REPO_ROOT / "GEO-INFER-INTRA/docs/integration/manuscript_rendering.md"
    assert f"export GEO_TEMPLATE_COMMIT={pin}" in guide.read_text(encoding="utf-8")
    steps = {step.get("name"): step for step in job["steps"]}
    shared = _load("ci.yml")["jobs"]["manuscript"]["steps"]
    tools = "Install pinned pandoc and pandoc-crossref"
    assert steps[tools] == next(step for step in shared if step.get("name") == tools)
    script = "\n".join(step.get("run", "") for step in job["steps"])
    assert '--template-python "$template/.venv/bin/python"' in script
    assert '--template-revision "$GEO_TEMPLATE_COMMIT"' in script
    assert "--allow-dirty-template-render" not in script
    assert script.index("--preflight") < script.index("--verify-template-receipt")
    assert "--expect-receipt-sha256" in script
    assert "TestGaugeEvidence" in script
    upload = steps["Retain verified template attempt"]
    assert "if" not in upload
    assert upload["with"]["path"] == "${{ runner.temp }}/verified-attempts/"
    assert upload["with"]["if-no-files-found"] == "error"


def test_template_rechecks_the_selected_measurement_before_upload():
    workflow = _load("manuscript-template.yml")
    inputs = _trigger(workflow)["workflow_dispatch"]["inputs"]
    assert inputs["full_validation"]["type"] == "boolean"
    assert inputs["full_validation"]["default"] is False
    job = workflow["jobs"]["template"]
    assert job["timeout-minutes"] >= 90
    steps = {step.get("name"): step for step in job["steps"]}
    names = list(steps)
    select = steps["Select publication tier"]["run"]
    assert "docs/manuscript/generate_research_artifacts.py" in select
    assert ".github/workflows/manuscript-template.yml" in select
    sweep = steps["Measure all eleven publication groups"]
    assert sweep["if"] == "steps.tier.outputs.full == 'true'"
    assert "--full-validation --publication --rerun-verification" in sweep["run"]
    default = steps["Measure the seven default groups"]
    assert default["if"] == "steps.tier.outputs.full == 'false'"
    assert "scripts/gate.py manuscript-artifacts" in default["run"]
    render = names.index("Preflight and render the clean source")
    check = "Recheck local publication receipts after rendering"
    assert render < names.index(check) < names.index("Retain verified template attempt")
    assert 'sha256sum -c "$RUNNER_TEMP/measurement.sha256"' in steps[check]["run"]
    assert 'sha256sum -c --quiet "$RUNNER_TEMP/receipts.sha256"' in steps[check]["run"]
    assert "--check --publication" in steps[check]["run"]
    assert "--full-validation" in steps[check]["run"]
    upload = steps["Retain generated research evidence"]
    assert upload["if"] == "steps.research_evidence.outcome == 'success'"
    standard = _load("ci.yml")["jobs"]["manuscript"]["steps"]
    evidence = next(
        step
        for step in standard
        if step.get("name") == "Retain generated research evidence"
    )
    assert upload["with"]["path"] == evidence["with"]["path"]
