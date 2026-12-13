"""Command-line entry point for portable Homeward experiments and local execution."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

DEFAULT_TOOLS = Path(__file__).resolve().parents[3] / "outputs/homeward-gnn"


def build_bundle(output: Path, receipt: dict) -> Path:
    """Package only validated scientific files and the generated offline page."""
    matrix = json.loads((output / "matrix/matrix_manifest.json").read_bytes())
    names = {"experiment_manifest.json", "dashboard.html", *receipt["files"]}
    names.update(f"matrix/{name}" for name in matrix["files"])
    bundle = output / "experiment.zip"
    with NamedTemporaryFile(dir=output, delete=False) as tmp:
        scratch = Path(tmp.name)
    try:
        with ZipFile(scratch, "w", compression=ZIP_DEFLATED) as archive:
            for name in sorted(names):
                path = output / name
                if (
                    not path.is_file()
                    or path.is_symlink()
                    or not path.resolve().is_relative_to(output.resolve())
                ):
                    raise ValueError(f"unavailable bundle member: {name}")
                archive.write(path, name)
        os.replace(scratch, bundle)
    finally:
        scratch.unlink(missing_ok=True)
    return bundle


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
    check = commands.add_parser("check", help="Check a completed experiment")
    check.add_argument(
        "--replay", action="store_true", help="Re-execute all frozen model pairs"
    )
    app = commands.add_parser("app", help="Open a loopback-only experiment server")
    app.add_argument(
        "--reference", type=Path, help="Use an existing verified local_check output"
    )
    app.add_argument(
        "--port", type=int, default=0, help="Loopback port, 0 selects a free port"
    )
    for command in (run, check, app):
        command.add_argument("--output", required=True, type=Path)
    for command in (prepare, run, app):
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

            return serve(args.output, args.tools, args.reference, args.port)
        import homeward_experiment as experiment

        if args.command == "prepare-gnn":
            result = experiment.prepare_gnn(
                args.tools, gnn_repo=args.gnn_repo, gnn_python=args.gnn_python
            )
        elif args.command == "check":
            result = experiment.check_experiment(args.output, replay=args.replay)
        else:
            from homeward_results import build_results

            with args.design.open("rb") as stream:
                design = experiment.validate_design(stream.read(65537))
            output = args.output.absolute()

            def progress(message: str) -> None:
                print(message, file=sys.stderr, flush=True)

            manifest = experiment.run_experiment(
                design, output, tools=args.tools, progress=progress
            )
            progress("Building the offline comparison")
            receipt = experiment.check_experiment(output)
            page = build_results(output)
            bundle = build_bundle(output, receipt)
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
