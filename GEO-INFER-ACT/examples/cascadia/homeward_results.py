"""Adapt a verified experiment to the same offline replay as the reference run."""

from __future__ import annotations

import json
from pathlib import Path
from homeward_analysis import analyze, csv_text, transition_depths
from homeward_batches import blocks, validate_study

import homeward_dashboard as dashboard
import homeward_views as views
from homeward_experiment import check_experiment


def _read(path: Path):
    return json.loads(path.read_bytes())


def _trajectory(root, case, seed, domain, network, models):
    folder = root / "matrix" / "pairs" / case["name"] / f"seed_{seed}"
    run = dashboard.RunData(
        folder,
        _read(folder / "closed_loop.json"),
        _read(folder / "policy_terms.json"),
        {},
        domain,
        {},
        "",
    )
    steps = dashboard.project_steps(run, network)
    cells = network["cells"]
    truth = steps["true_state"]

    def first(predicate):
        return next((i for i, state in enumerate(truth) if predicate(state)), None)

    run.summary = dict(
        steps=len(truth),
        true_start=cells[truth[0]]["cell"],
        entered_river_step=first(lambda i: cells[i]["role"] != "sea"),
        entered_natal_step=first(lambda i: cells[i]["role"] == "natal"),
        reached_home_step=first(lambda i: i == domain["landmarks"]["home"]["index"]),
        home_lower_bound_steps=network["home_depth"],
        final_posterior_home=steps["mass_home"][-1],
        final_posterior_natal=steps["mass_natal"][-1],
        final_map_cell=cells[steps["map_state"][-1]]["cell"],
        final_map_role=cells[steps["map_state"][-1]]["role"],
        action_counts={
            name: steps["action"].count(i)
            for i, name in enumerate(domain["action_labels"])
        },
    )
    events = dashboard.project_events(run, steps, network)
    destination = domain["landmarks"]["home"]["index"]
    process = models[case["process"]]["values"]
    agent = models[case["agent"]]["values"]
    events["process_to_home"] = transition_depths(process["B"], [truth[0]])[destination]
    events["agent_depths"] = transition_depths(
        agent["B"], [i for i, p in enumerate(agent["D"]) if p > 0]
    )
    events["start_to_home"] = events["process_to_home"]
    events["home_depth"] = events["home_lower_bound_steps"] = events["agent_depths"][
        destination
    ]
    arrival = events["reached_home_step"]
    events["home_censored"] = arrival is None and events["process_to_home"] is not None
    events["ratio_to_bound"] = (
        arrival / events["home_depth"]
        if arrival is not None and events["home_depth"]
        else None
    )
    return dict(
        **case,
        seed=seed,
        steps=steps,
        events=events,
        run=dict(
            directory_name=case["name"],
            start=steps["timestamps"][0],
            end=steps["timestamps"][-1],
        ),
    )


def projected_runs(output: Path, design: dict):
    if design["schema_version"].endswith("homeward-study/1"):
        study = validate_study((output / "study.json").read_bytes())
        sources = {
            seed: path
            for path, batch in blocks(output, study)
            for seed in batch.run.seeds
        }
    else:
        sources = {seed: output for seed in design["run"]["seeds"]}
    root = next(iter(sources.values()))
    record = _read(root / "experiment_manifest.json")
    models = {}
    domains = {}
    for name in record["models"]:
        folder = root / "models" / name
        domain = _read(folder / "smith_river_homing.domain.json")
        if domains and not views.compatible(next(iter(domains.values())), domain):
            raise ValueError("Model map, labels or clock do not align")
        domains[name] = domain
        network = dashboard.project_network(domain)
        spec = folder / dashboard.GNN_SOURCE_NAME
        identity = dict(
            state_ids=_read(folder / "smith_river_homing.geo-infer.json")["space"][
                "state_ids"
            ],
            artifact_sha256=record["models"][name]["artifact_sha256"],
        )
        source = dashboard.RunData(
            folder,
            {"trace": identity},
            [],
            {},
            domain,
            {},
            spec.read_text(encoding="utf-8"),
        )
        models[name] = dashboard.project_model(source, network)
        models[name]["source_file"] = spec.relative_to(output).as_posix()
        if not models[name]["consistent"]:
            raise ValueError("Experiment model disagrees with its source")
    runs = [
        _trajectory(sources[seed], case, seed, domains[case["agent"]], network, models)
        for case in design["cases"]
        for seed in design["run"]["seeds"]
    ]
    return runs, models, network, domain, root


def build_results(output: Path, study=None, *, destination: Path | None = None) -> Path:
    """Render from one scientific projection; keep all sealed inputs immutable."""
    destination = destination or output
    design_name = "study.json" if study else "experiment.json"
    if not study:
        check_experiment(output)
    design = _read(output / design_name)
    runs, models, network, domain, root = projected_runs(output, design)
    record = _read(root / "experiment_manifest.json")
    analysis = analyze(runs, design)
    dashboard.write_atomic(
        destination / "analysis.json",
        json.dumps(analysis, allow_nan=False, indent=2) + "\n",
    )
    dashboard.write_atomic(destination / "outcomes.csv", csv_text(analysis))
    gap = max(abs(value) for run in runs for value in run["steps"]["identity_gap"])
    if gap >= dashboard.IDENTITY_GAP_LIMIT:
        raise ValueError("Policy decomposition exceeds the numerical tolerance")
    checks = [
        dashboard.check_record(
            "model",
            "Agent and process identities",
            True,
            str(len(models)),
            "Match the experiment design",
            design_name,
        ),
        dashboard.check_record(
            "policy",
            "Maximum absolute policy identity gap",
            True,
            f"{gap:.6g}",
            f"Below {dashboard.IDENTITY_GAP_LIMIT:g} nats",
            "policy_terms.json",
        ),
        dashboard.check_record(
            "matrix",
            "Matrix and pair inventory",
            True,
            f"{len(runs)} trajectories",
            "Validated manifest and file digests",
            "study_manifest.json" if study else "matrix/matrix_manifest.json",
            group="files",
        ),
    ]
    files = []
    names = [design_name, "analysis.json", "outcomes.csv"]
    if study:
        for key in study["batches"]:
            names.extend(
                f"batches/{key}/{name}"
                for name in (
                    "experiment_manifest.json",
                    "matrix/matrix_manifest.json",
                    "matrix/comparison.html",
                )
            )
        names.extend(
            f"batches/001/{name}"
            for name in record["files"]
            if name.startswith("models/")
        )
    else:
        names.extend(
            [
                *record["files"],
                "experiment_manifest.json",
                "matrix/comparison.html",
                "matrix/comparison.svg",
            ]
        )
    for name in dict.fromkeys(names):
        path = (
            destination if name in ("analysis.json", "outcomes.csv") else output
        ) / name
        files.append(
            dict(
                name=name,
                href=name,
                bytes=path.stat().st_size,
                sha256=dashboard.sha256_file(path),
                status="manifest" if name.endswith("manifest.json") else "verified",
            )
        )
    env = record["environment"]
    provenance = dict(
        versions=env["versions"],
        flowlines=None,
        gnn={},
        chips=[dict(label=k, value=v) for k, v in env["versions"].items()]
        + [
            dict(label=name + " · " + m["origin"], value=m["gnn_revision"][:12])
            for name, m in record["models"].items()
        ],
        digests=[
            dict(label=name, sha256=m["artifact_sha256"])
            for name, m in record["models"].items()
        ],
        reproduction=dict(env, study=study, models=record["models"]),
    )
    payload = dict(
        schema=dashboard.SCHEMA,
        network=network,
        experiments=runs,
        analysis=analysis,
        kind="study" if study else "experiment",
        models=models,
        design=design,
        provenance=provenance,
        checks=checks,
        local_checks=None,
        verdict=dashboard.project_verdict(checks, None),
        study=dashboard.project_study(dashboard.DEFAULT_STUDY_SUMMARY, required=False),
        files=files,
        figures=[],
        figures_mode="link",
        identity_gap_limit=dashboard.IDENTITY_GAP_LIMIT,
    )
    try:
        payload.update(comparisons=views.history(domain), archives=views.ARCHIVES)
    except (ValueError, OSError, KeyError) as exc:
        payload.update(comparisons=[], history_error=str(exc))
    page = destination / "dashboard.html"
    dashboard.write_atomic(page, dashboard.render_html(payload))
    return page
