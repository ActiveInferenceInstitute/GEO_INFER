"""Command-line entry point for portable Homeward experiments and local execution."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
from pathlib import Path
import subprocess
import sys

DEFAULT_TOOLS = Path(__file__).resolve().parents[3] / "outputs/homeward-gnn"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser(
        "prepare-gnn", help="Install or verify the pinned custom exporter"
    )
    prepare.add_argument("--gnn-repo", type=Path, help="Clean pinned GNN checkout")
    prepare.add_argument(
        "--gnn-python", type=Path, help="Interpreter for that checkout"
    )
    run = commands.add_parser(
        "run", help="Run a portable experiment and publish an offline dashboard"
    )
    run.add_argument("--design", required=True, type=Path)
    study = commands.add_parser(
        "study", help="Run a paired study as bounded, verified seed blocks"
    )
    study.add_argument(
        "--design", type=Path, default=Path(__file__).with_name("homeward_study.json")
    )
    study.add_argument(
        "--resume",
        action="store_true",
        help="Reuse verified blocks from the same unfinished design",
    )
    rebuild = commands.add_parser(
        "rebuild",
        help="Upgrade the viewer of a sealed experiment or study containing delivery.json",
    )
    rebuild.add_argument("--source", type=Path, required=True)
    check = commands.add_parser("check", help="Check a completed experiment")
    check.add_argument(
        "--replay", action="store_true", help="Re-execute all frozen model pairs"
    )
    check.add_argument(
        "--delivery",
        action="store_true",
        help="Require the complete delivery inventory including the viewer",
    )
    app = commands.add_parser("app", help="Open a loopback-only experiment server")
    app.add_argument(
        "--include",
        type=Path,
        action="append",
        default=[],
        help="Also offer a completed local release directory in the run list (repeatable)",
    )
    app.add_argument(
        "--reference", type=Path, help="Use an existing verified local_check output"
    )
    app.add_argument(
        "--port", type=int, default=0, help="Loopback port, 0 selects a free port"
    )
    for command in (run, study, check, rebuild, app):
        command.add_argument("--output", required=True, type=Path)
    for command in (prepare, run, study, app):
        command.add_argument(
            "--tools",
            type=Path,
            default=DEFAULT_TOOLS,
            help="Exporter setup directory (default: repository outputs/homeward-gnn)",
        )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "app":
            from homeward_app import serve

            return serve(
                args.output, args.tools, args.reference, args.port, args.include
            )
        import homeward_experiment as experiment

        import homeward_delivery as delivery
        import homeward_study as study

        if args.command == "prepare-gnn":
            result = experiment.prepare_gnn(
                args.tools, gnn_repo=args.gnn_repo, gnn_python=args.gnn_python
            )
        elif args.command == "rebuild":
            result = delivery.rebuild(args.source, args.output)
        elif args.command == "check":
            fn = (
                study.check_study
                if (args.output / study.MANIFEST).is_file()
                else experiment.check_experiment
            )
            sealed = (args.output / delivery.INVENTORY).exists()
            if args.delivery or sealed or fn is study.check_study:
                delivery.verify(args.output)
            result = dict(fn(args.output, replay=args.replay), delivery_verified=sealed)
        else:
            from homeward_results import build_results

            from homeward_batches import run_blocks, validate_study

            with args.design.open("rb") as stream:
                raw = stream.read(65537)
            output = args.output.absolute()

            def progress(message: str) -> None:
                print(message, file=sys.stderr, flush=True)

            if args.command == "study":
                run_blocks(
                    validate_study(raw),
                    output,
                    args.tools,
                    progress,
                    resume=args.resume,
                )
                progress("Building the offline ensemble")
                study.finish(output)
                manifest = output / study.MANIFEST
                page = output / "dashboard.html"
            else:
                manifest = experiment.run_experiment(
                    experiment.validate_design(raw),
                    output,
                    tools=args.tools,
                    progress=progress,
                )
                progress("Building the offline comparison")
                page = build_results(output)
            bundle = delivery.seal(
                output, resume=args.command == "study" and args.resume
            )
            result = {
                "dashboard": str(page),
                "bundle": str(bundle),
                "manifest": str(manifest),
            }
        print(json.dumps(result, allow_nan=False), flush=True)
        return 0
    except (
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        ImportError,
        subprocess.SubprocessError,
    ) as error:
        print(f"Homeward: {error}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
