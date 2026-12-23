"""The ``srcfold`` command."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from srcfold import __version__, ui
from srcfold.config import (
    CONFIG_NAME,
    DEFAULT_BUDGET,
    MAX_DEPTH,
    Settings,
    load_settings,
    parse_size,
)
from srcfold.errors import ConfigError, SrcFoldError
from srcfold.exporters import FORMATS
from srcfold.pipeline import build_context, check_output, write_output
from srcfold.scanner import resolve_root
from srcfold.tokenizer import TOKENIZERS

EXAMPLES = """\
examples:
  srcfold .
  srcfold . --task "Fix authentication token expiration"
  srcfold . --task "Optimize database queries" --budget 8000 --explain
  srcfold . --task "Add refunds" --output context.md
  srcfold . --include "*.py" --exclude "tests/**" --format json --output context.json

Without --output, SrcFold only previews the selection and writes nothing.
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="srcfold",
        description="Less context. More relevance.\n\nSrcFold selects the files "
        "of a repository that matter for a task\nand fits them into a token budget, locally.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument("path", nargs="?", default=".", help="repository or directory (default: .)")
    parser.add_argument("--version", action="version", version=f"srcfold {__version__}")

    context = parser.add_argument_group("context")
    context.add_argument("-t", "--task", metavar="TEXT", help="what you want to do, in plain words")
    context.add_argument(
        "-b", "--budget", type=_positive, metavar="TOKENS",
        help=f"maximum size of the document in tokens (default: {DEFAULT_BUDGET})",
    )  # fmt: skip
    context.add_argument(
        "--tokenizer", choices=TOKENIZERS,
        help="how to count tokens; all but 'estimate' need tiktoken (default: estimate)",
    )  # fmt: skip

    output = parser.add_argument_group("output")
    output.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        help="write the context to FILE; '-' means stdout",
    )
    output.add_argument(
        "-f", "--format", choices=FORMATS,
        help="document format (default: json if FILE ends in .json, else markdown)",
    )  # fmt: skip
    output.add_argument("--force", action="store_true", help="overwrite any existing FILE")
    output.add_argument("--dry-run", action="store_true", help="report, but write nothing")
    output.add_argument(
        "--explain", action="store_true", help="show why files were selected or left out"
    )
    output.add_argument("-q", "--quiet", action="store_true", help="print errors only")
    output.add_argument("--no-color", action="store_true", help="disable colors")

    files = parser.add_argument_group("files")
    files.add_argument(
        "-i", "--include", action="append", metavar="GLOB",
        help="only consider matching files, in .gitignore syntax (repeatable)",
    )  # fmt: skip
    files.add_argument(
        "-e", "--exclude", action="append", metavar="GLOB",
        help="leave out matching files, in .gitignore syntax (repeatable)",
    )  # fmt: skip
    files.add_argument(
        "--max-file-size", type=_size, metavar="SIZE", help="skip larger files (default: 512KB)"
    )
    files.add_argument("--no-gitignore", action="store_true", help="do not apply Git ignore rules")

    analysis = parser.add_argument_group("analysis and configuration")
    analysis.add_argument("--no-dependencies", action="store_true", help="ignore imports")
    analysis.add_argument(
        "--dependency-depth", type=_depth, metavar="N",
        help=f"how many imports to follow from a match, 1 to {MAX_DEPTH} (default: 1)",
    )  # fmt: skip
    configuration = analysis.add_mutually_exclusive_group()
    configuration.add_argument(
        "--config",
        type=Path,
        metavar="FILE",
        help=f"settings file (default: PATH/{CONFIG_NAME})",
    )
    configuration.add_argument("--no-config", action="store_true", help=f"ignore {CONFIG_NAME}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return its exit code: 0, 1 for failures or 2 for misuse."""
    for stream in (sys.stdout, sys.stderr):
        # A legacy Windows code page must not crash the report over an unusual file name.
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    errors = ui.make_console(sys.stderr, color=not args.no_color)
    try:
        return _run(args)
    except ConfigError as error:
        ui.print_error(errors, str(error))
        return 2
    except SrcFoldError as error:
        ui.print_error(errors, str(error))
        return 1
    except KeyboardInterrupt:
        ui.print_error(errors, "Interrupted.")
        return 130
    except BrokenPipeError:
        # The reader, such as "head", has gone. Avoid a second error during shutdown.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1


def _run(args: argparse.Namespace) -> int:
    root = resolve_root(Path(args.path))
    settings = _settings(args, root)
    to_stdout = args.output == "-"
    output = None
    if args.output is not None and not to_stdout:
        output = _output_path(args.output)
        check_output(output, force=args.force)

    # The report moves to stderr when the document itself goes to stdout.
    console = ui.make_console(sys.stderr if to_stdout else sys.stdout, color=not args.no_color)
    with ui.scan_progress(ui.make_console(sys.stderr, color=not args.no_color)) as progress:
        package = build_context(root, args.task, settings, output=output, on_file=progress)

    if not args.quiet:
        ui.print_summary(console, package)
        if args.explain:
            ui.print_explanation(console, package)
        else:
            ui.print_selection(console, package)
    if args.output and not package.selection.selected:
        raise SrcFoldError("Nothing to export: no file was selected.")
    if to_stdout and not args.dry_run:
        console.file.flush()
        sys.stdout.buffer.write(package.document.encode("utf-8"))
        sys.stdout.buffer.flush()
    elif output is not None:
        if not args.dry_run:
            write_output(output, package.document)
        if not args.quiet:
            ui.print_exported(console, Path(args.output), dry_run=args.dry_run)
    elif not args.quiet and package.selection.selected and not args.dry_run:
        ui.print_hint(console)
    if not args.quiet:
        console.print()
    return 0


def _output_path(value: str) -> Path:
    if not value:  # An unset shell variable, for example. Do not silently write nothing.
        raise ConfigError("--output needs a file name, or '-' for standard output")
    try:
        path = Path(value).expanduser()
        if path.is_symlink():
            raise ConfigError("The output file cannot be a symbolic link")
        return path.resolve()
    except (OSError, RuntimeError):
        raise ConfigError(f"Cannot resolve the output path: {value}") from None


def _settings(args: argparse.Namespace, root: Path) -> Settings:
    """Combine defaults, the configuration file and the command line, in rising priority."""
    settings = Settings() if args.no_config else load_settings(root, args.config)
    scan = settings.scan
    if args.include is not None:
        scan = replace(scan, include=tuple(args.include))
    if args.exclude is not None:
        scan = replace(scan, exclude=tuple(args.exclude))
    if args.max_file_size is not None:
        scan = replace(scan, max_file_size=args.max_file_size)
    if args.no_gitignore:
        scan = replace(scan, gitignore=False)
    settings = replace(settings, scan=scan)
    if args.format:
        settings = replace(settings, format=args.format)
    elif args.output and args.output != "-":
        suffix = Path(args.output).suffix.lower()
        inferred = {".json": "json", ".md": "markdown", ".markdown": "markdown"}.get(suffix)
        settings = replace(settings, format=inferred or settings.format)
    if args.budget is not None:
        settings = replace(settings, budget=args.budget)
    if args.tokenizer is not None:
        settings = replace(settings, tokenizer=args.tokenizer)
    if args.no_dependencies:
        settings = replace(settings, dependencies=False)
    if args.dependency_depth is not None:
        settings = replace(settings, dependency_depth=args.dependency_depth)
    return settings


def _positive(value: str) -> int:
    try:
        number = int(value.replace(",", "").replace("_", ""))
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError(f"'{value}' is not a positive whole number")
    return number


def _depth(value: str) -> int:
    number = _positive(value)
    if number > MAX_DEPTH:
        raise argparse.ArgumentTypeError(f"must be at most {MAX_DEPTH}")
    return number


def _size(value: str) -> int:
    try:
        return parse_size(value)
    except ConfigError as error:
        raise argparse.ArgumentTypeError(str(error)) from None
