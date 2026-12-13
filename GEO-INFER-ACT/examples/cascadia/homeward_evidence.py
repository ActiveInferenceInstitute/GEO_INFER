"""Offline numerical checks for Homeward run/1, independent of the ACT runtime.

Use only the standard library so an exported run can be inspected without
installing JAX. Keep this a verifier of recorded values, never a simulator.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from fractions import Fraction
import hashlib
import json
import math
import re
from typing import Any


NORMALIZATION_TOLERANCE = 1e-8
BACKEND_TOLERANCE = 1e-5
ACTIONS = ["hold", "downstream", "upstream", "turn"]
CUES = [
    f"{habitat}|{odor}"
    for habitat in ("marine", "estuary", "river", "creek")
    for odor in ("none", "faint", "strong")
]
SHAPES = {"A": [12, 26], "B": [26, 26, 4], "C": [12], "D": [26], "E": [4]}


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject an ambiguous JSON object before any projection."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON member {key!r}")
        result[key] = value
    return result


def digest(value: Any) -> str:
    """Match the canonical hash used by GNNArtifact and H3FlowNetwork."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def finite(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def close(left: Any, right: Any, tolerance: float = 1e-10) -> bool:
    return finite(left) and finite(right) and abs(left - right) <= tolerance


def law(row: list[float], length: int) -> bool:
    return (
        len(row) == length
        and all(finite(p) and 0 <= p <= 1 for p in row)
        and close(math.fsum(row), 1, NORMALIZATION_TOLERANCE)
    )


def entropy(row: list[float]) -> float:
    return math.fsum(-p * math.log(p) for p in row if p > 0)


def matrix_values(domain: dict[str, Any]) -> dict[str, Any]:
    """Decode the exact sidecar, enforcing axes before indexing the data."""

    def decode(value: Any, dimensions: list[int], name: str) -> Any:
        if dimensions:
            if not isinstance(value, list) or len(value) != dimensions[0]:
                raise ValueError(f"domain.json {name} requires shape {SHAPES[name]}")
            return [decode(item, dimensions[1:], name) for item in value]
        if name == "C" and finite(value):
            return float(value)
        if (
            name != "C"
            and isinstance(value, str)
            and re.fullmatch(r"\d+/[1-9]\d*", value)
        ):
            exact = Fraction(value)
            if 0 <= exact <= 1 and exact.denominator.bit_count() == 1:
                return float(exact)
        raise ValueError(f"domain.json {name} contains an invalid entry")

    return {
        key: decode(domain["C"] if key == "C" else domain["exact"][key], shape, key)
        for key, shape in SHAPES.items()
    }


def model_problems(run: Any, model: dict[str, Any]) -> list[str]:
    domain, trace = run.domain, run.closed_loop["trace"]
    m = model["values"]
    problems = []
    if (
        domain["observation_labels"] != CUES
        or domain.get("action_labels") != ACTIONS
        or len(set(trace["state_ids"])) != 26
    ):
        problems.append("state, observation or action order differs")
    if any(
        type(item["index"]) is not int
        or not 0 <= item["index"] < 26
        or trace["state_ids"][item["index"]] != item["cell"]
        for item in domain["landmarks"].values()
    ):
        problems.append("landmark indices differ")
    if not (
        law(m["D"], 26)
        and law(m["E"], 4)
        and all(law(col, 12) for col in zip(*m["A"]))
        and all(
            law([row[s][a] for row in m["B"]], 26) for s in range(26) for a in range(4)
        )
    ):
        problems.append("model distributions do not sum to one")
    artifact = {
        "dimensions": model["counts"],
        "model_name": model["name"],
        "model_type": "categorical",
        "schema_version": "gnn-geo-infer/1",
        "matrices": m,
        "space": {"kind": "h3", "state_ids": trace["state_ids"]},
        "time": {"step_seconds": float(domain["step_seconds"])},
        "provenance": {
            "producer": "GNN strict POMDP extractor",
            "source_sha256": domain["gnn_source_sha256"],
        },
    }
    if digest(artifact) != trace.get("artifact_sha256"):
        problems.append(
            "matrices, source and clock do not reproduce the trace artifact"
        )
    return problems


def _dot(vector: list[float], weights: list[float]) -> float:
    return math.fsum(x * y for x, y in zip(vector, weights, strict=True))


def _policy_problem(
    frame: dict[str, Any],
    diagnostic: dict[str, Any],
    matrices: dict[str, Any],
    likelihood_entropy: list[float],
) -> str | None:
    """Independently check risk + ambiguity, information gain and policy choice."""
    A, B, C, E = (matrices[name] for name in "ABCE")
    peak = max(C)
    log_z = peak + math.log(math.fsum(math.exp(c - peak) for c in C))
    if not close(diagnostic["log_partition"], log_z):
        return "preference normalizer"
    reported = frame["backend"]["negative_expected_free_energy"]
    if (
        reported != diagnostic["pymdp_neg_efe"]
        or len(reported) != 4
        or len(diagnostic["policies"]) != 4
        or not all(finite(x) for x in reported)
    ):
        return "policy dimensions or backend scores"
    scores, errors = [], []
    for action, term in enumerate(diagnostic["policies"]):
        predicted = [
            _dot([cell[action] for cell in row], frame["posterior"]) for row in B
        ]
        if action == frame["action"] and not all(
            close(p, q) for p, q in zip(predicted, frame["next_prior"], strict=True)
        ):
            return "predicted prior"
        outcomes = [_dot(row, predicted) for row in A]
        cost = log_z - _dot(outcomes, C)
        ambiguity = _dot(predicted, likelihood_entropy)
        gain = entropy(outcomes) - ambiguity
        efe = cost - gain
        terms = {
            "risk": cost - entropy(outcomes),
            "ambiguity": ambiguity,
            "expected_free_energy": efe,
            "pragmatic_cost": cost,
            "epistemic_value": gain,
            "pymdp_neg_efe": log_z - efe,
        }
        if (
            type(term["action"]) is not int
            or term["action"] != action
            or any(not close(term[k], v) for k, v in terms.items())
        ):
            return f"policy decomposition for action {action}"
        errors.append(abs(reported[action] - (log_z - efe)))
        scores.append(E[action] * math.exp(-efe))
    gap = diagnostic["pymdp_identity_gap"]
    if not close(gap, max(errors)) or not 0 <= gap < BACKEND_TOLERANCE:
        return "pymdp identity gap"
    if not all(
        close(score / math.fsum(scores), p, BACKEND_TOLERANCE)
        for score, p in zip(scores, frame["policy_posterior"], strict=True)
    ):
        return "habit-weighted policy probabilities"
    return None


def trace_problems(
    run: Any, model: dict[str, Any], process: dict[str, Any] | None = None
) -> list[str]:
    """Identify the first contradiction. Show broken records as failed evidence."""
    loop, domain = run.closed_loop, run.domain
    trace, truth = loop["trace"], loop["true_states"]
    frames = trace["steps"]
    values = model["values"]
    environment = values if process is None else process["values"]
    if (
        trace["schema_version"] != "gnn-geo-infer/1"
        or len(loop["observations"]) != len(frames)
        or any(
            type(v) is not int or v < 0
            for v in [loop["agent_seed"], loop["process_seed"], trace["random_seed"]]
        )
        or trace["random_seed"] != loop["agent_seed"]
    ):
        return ["trace schema, seeds or observation count"]
    start = datetime.fromisoformat(frames[0]["timestamp"])
    dt = timedelta(seconds=domain["step_seconds"])
    if dt.total_seconds() <= 0 or start.tzinfo is None:
        return ["clock requires a positive interval and time zone"]
    likelihood_entropy = [entropy(col) for col in zip(*values["A"])]
    prior = values["D"]
    for t, (f, d, state, cue) in enumerate(
        zip(frames, run.diagnostics, truth, loop["observations"], strict=True)
    ):
        action, posterior, policy = f["action"], f["posterior"], f["policy_posterior"]
        record = {
            "step": t,
            "observation": cue,
            "true_state": state,
            "action": action,
            "map_state": posterior.index(max(posterior)),
        }
        if (
            not all(
                type(item) is int for item in (state, cue, action, f["observation"])
            )
            or not (0 <= state < 26 and 0 <= cue < 12 and 0 <= action < 4)
            or any(type(d[k]) is not int or d[k] != v for k, v in record.items())
            or f["observation"] != cue
            or d["timestamp"] != f["timestamp"]
            or datetime.fromisoformat(f["timestamp"]) != start + t * dt
        ):
            return [f"step {t} indices, observation or clock"]
        if (
            not all(law(f[key], 26) for key in ("prior", "posterior", "next_prior"))
            or not law(policy, 4)
            or not law(d["policy_posterior"], 4)
            or not law(f["backend"]["action_posterior"], 4)
            or f["prior"] != prior
            or d["policy_posterior"] != policy
            or f["backend"]["action_posterior"] != policy
            or action != policy.index(max(policy))
            or f["backend"]["selected_action_index"] != action
        ):
            return [f"step {t} distributions or action selection"]
        likelihood = values["A"][cue]
        evidence = _dot(likelihood, prior)
        if (
            evidence <= 0
            or environment["A"][cue][state] <= 0
            or (
                t
                and environment["B"][state][truth[t - 1]][frames[t - 1]["action"]] <= 0
            )
            or any(
                not close(p * lik / evidence, q)
                for p, lik, q in zip(prior, likelihood, posterior)
            )
            or not close(f["free_energy"], -math.log(evidence))
            or not close(d["free_energy"], f["free_energy"])
            or not close(d["posterior_true_state"], posterior[state])
            or not close(d["prior_entropy"], entropy(prior))
            or not close(d["posterior_entropy"], entropy(posterior))
        ):
            return [f"step {t} evidence, transition or posterior"]
        error = _policy_problem(f, d, values, likelihood_entropy)
        if error:
            return [f"step {t} {error}"]
        prior = f["next_prior"]
    return []


def summary_problems(
    run: Any, steps: dict[str, Any], network: dict[str, Any]
) -> list[str]:
    """Recompute all recorded outcome summaries and bind the manifest copy."""
    summary = run.summary
    domain, path, cells = run.domain, steps["true_state"], network["cells"]
    roles = [cells[s]["role"] for s in path]
    home = domain["landmarks"]["home"]["index"]
    confluence = domain["landmarks"]["natal_confluence"]["index"]

    def first(indices: list[int]) -> int | None:
        return next((i for i, state in enumerate(path) if state in indices), None)

    final = steps["posterior"][-1]
    best = cells[final.index(max(final))]
    bound = network["home_depth"]
    first_joint = [
        Fraction(p) * Fraction(lik)
        for p, lik in zip(
            domain["exact"]["D"], domain["exact"]["A"][steps["observation"][0]]
        )
    ]
    evidence = sum(first_joint)
    exact = {"evidence": f"{evidence.numerator}/{evidence.denominator}"}
    for i, p in enumerate(first_joint):
        if p and evidence:
            q = p / evidence
            exact[cells[i]["cell"]] = f"{q.numerator}/{q.denominator}"
    expected = {
        "steps": len(path),
        "step_hours": domain["step_seconds"] / 3600,
        "true_start": cells[path[0]]["cell"],
        "entered_river_step": first(
            [i for i, c in enumerate(cells) if c["role"] != "sea"]
        ),
        "entered_natal_step": first(
            [i for i, c in enumerate(cells) if c["role"] == "natal"]
        ),
        "reached_home_step": first([home]),
        "home_lower_bound_steps": bound,
        "tributary_steps": roles.count("tributary"),
        "slough_steps": roles.count("slough"),
        "confluence_steps": path.count(confluence),
        "overshoot_steps": sum(
            cells[s]["role"] == "main" and cells[s]["hops"] > cells[confluence]["hops"]
            for s in path
        ),
        "action_counts": {
            label: steps["action"].count(i) for i, label in enumerate(ACTIONS)
        },
        "final_posterior_home": final[home],
        "final_posterior_natal": steps["mass_natal"][-1],
        "final_map_cell": best["cell"],
        "final_map_role": best["role"],
        "max_pymdp_identity_gap": max(steps["identity_gap"]),
        "min_decision_margin": min(
            sorted(p["probability"] for p in row)[-1]
            - sorted(p["probability"] for p in row)[-2]
            for row in steps["policies"]
        ),
        "home_prior_mass_before_bound": max(
            (p[home] for p in steps["prior"][:bound]), default=0.0
        ),
        "mean_free_energy": math.fsum(steps["free_energy"]) / len(path),
        "exact_first_update": exact,
        "first_posterior_float": {
            cells[i]["cell"]: p for i, p in enumerate(steps["posterior"][0]) if p > 0
        },
        "prior_light_cone_violations": [],
        "posterior_support_violations": [],
    }
    errors = []
    for key, value in expected.items():
        recorded = summary.get(key)
        matches = (
            close(recorded, value)
            if type(value) is float
            else json.dumps(recorded, sort_keys=True)
            == json.dumps(value, sort_keys=True)
        )
        if key not in summary or not matches:
            errors.append(key)
    if json.dumps(summary, sort_keys=True) != json.dumps(
        run.manifest["summary"], sort_keys=True
    ):
        errors.append("manifest copy of summary")
    return errors


def provenance_problems(run: Any) -> list[str]:
    """Verify stored identities without consulting a possibly newer checkout."""
    manifest, loop = run.manifest, run.closed_loop
    issues = []
    if manifest.get("schema_version") != "geo-infer-act/cascadia-homing-run/1":
        issues.append("manifest schema")
    if not re.fullmatch("[a-f0-9]{64}", str(manifest.get("config_sha256"))):
        issues.append("configuration digest")
    backend = loop["trace"]["steps"][0]["backend"]
    if manifest["versions"].get("inferactively-pymdp") != backend["pymdp_version"]:
        issues.append("pymdp version")
    if "reproduction" not in manifest:
        # Original run/1 editions predate the optional execution receipt.
        return issues
    receipt = manifest["reproduction"]
    sources = receipt["sources"]
    if (
        receipt.get("schema_version") != "geo-infer-act/homeward-reproduction/1"
        or not sources
        or receipt.get("source_sha256") != digest(sources)
        or any(not re.fullmatch("[0-9a-f]{64}", value) for value in sources.values())
    ):
        issues.append("execution source fingerprint")
    args = receipt["arguments"]
    expected = {
        "steps": len(loop["true_states"]),
        "start": loop["trace"]["steps"][0]["timestamp"],
        "process_seed": loop["process_seed"],
        "agent_seed": loop["agent_seed"],
        "config": manifest["config"],
    }
    if (
        any(
            type(args.get(k)) is not type(v) or args[k] != v
            for k, v in expected.items()
        )
        or run.domain["landmarks"][args["initial_state"]]["index"]
        != loop["true_states"][0]
        or type(args.get("figures")) is not bool
        or type(args.get("fresh_export")) is not bool
    ):
        issues.append("execution arguments")
    return issues
