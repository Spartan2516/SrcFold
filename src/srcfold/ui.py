"""Terminal output. All repository-derived text is escaped before it is printed."""

from __future__ import annotations

import os
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

from rich.console import Console
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from srcfold.exporters import safe_text, summarize
from srcfold.models import ContextPackage, FileKind, SkipReason

LISTED_FILES = 25
EXPLAINED_SKIPS = 10
_PLAIN_WIDTH = 120


def make_console(stream: IO[str], *, color: bool = True) -> Console:
    """Create a console that also behaves when output is piped or redirected."""
    piped = not stream.isatty()
    width = _PLAIN_WIDTH if piped and not os.environ.get("COLUMNS") else None
    return Console(file=stream, no_color=not color or None, highlight=False, width=width)


def print_error(console: Console, message: str) -> None:
    console.print(Text.assemble(("Error: ", "bold red"), _clean(message)), soft_wrap=True)


@contextmanager
def scan_progress(console: Console) -> Iterator[Callable[[int], None] | None]:
    """Show a running file count, on interactive terminals only."""
    if not console.is_terminal:
        yield None
        return
    with console.status("Scanning repository") as status:

        def update(count: int) -> None:
            if count % 50 == 0:
                status.update(f"Scanning repository: {count:,} files")

        yield update


def print_summary(console: Console, package: ContextPackage) -> None:
    unit = "tokens" if package.exact_tokens else "estimated tokens"
    console.print()
    console.print("  SrcFold", style="bold cyan")
    console.print()
    header = _pairs()
    header.add_row("Repository", _clean(package.root.name))
    if package.task:
        header.add_row("Task", _clean(package.task))
    else:
        header.add_row("Task", Text("none, general overview", style="dim"))
    header.add_row("Context budget", f"{package.budget:,} {unit}")
    if package.exact_tokens:
        header.add_row("Tokenizer", package.tokenizer)
    _indented(console, header)

    _heading(console, "Repository analysis")
    selected = package.selection.selected
    statistics = _pairs(numeric=True)
    statistics.add_row("Files discovered", f"{package.scan.discovered:,}")
    statistics.add_row("Eligible files", f"{len(package.scan.files):,}")
    statistics.add_row("Files selected", f"{len(selected):,}")
    if selected:
        statistics.add_row("Original context", f"{package.scan.total_tokens:,}")
        statistics.add_row("Selected context", f"{package.document_tokens:,}")
        saved = package.reduction
        statistics.add_row("Context reduction", f"{saved:.1%}" if saved > 0 else "none")
    _indented(console, statistics)

    for warning in package.warnings:
        console.print()
        _note(console, warning)
    if not selected:
        console.print()
        _note(console, _why_empty(package))


def _why_empty(package: ContextPackage) -> str:
    if not package.scan.discovered:
        return "The directory contains no files."
    if not package.scan.files:
        return "No eligible files. Run with --explain to see what was excluded."
    return "No file fits the budget. Try a larger --budget."


def print_selection(console: Console, package: ContextPackage) -> None:
    selected = package.selection.selected
    if not selected:
        return
    _heading(console, "Selected files")
    table = Table(box=None, show_header=False, pad_edge=False, padding=(0, 3, 0, 0))
    table.add_column(overflow="fold")
    table.add_column(justify="right", style="dim", no_wrap=True)
    for item in selected[:LISTED_FILES]:
        table.add_row(Text(safe_text(item.path)), f"{package.costs[item.path]:,} tokens")
    _indented(console, table)
    if len(selected) > LISTED_FILES:
        console.print(
            f"  and {len(selected) - LISTED_FILES} more; --explain lists all", style="dim"
        )
    left_out = len(package.selection.limited)
    if left_out:
        noun = "file" if left_out == 1 else "files"
        console.print()
        console.print(f"  {left_out:,} more relevant {noun} did not fit the budget.", style="dim")


def print_explanation(console: Console, package: ContextPackage) -> None:
    if package.terms:
        _heading(console, "Task keywords")
        table = _pairs()
        matched = [term for term in package.terms if term not in package.unmatched_terms]
        table.add_row("Matched", _clean(", ".join(matched) or "none"))
        if package.unmatched_terms:
            table.add_row("Not found", _clean(", ".join(package.unmatched_terms)))
        _indented(console, table)

    if package.selection.selected:
        _heading(console, "Why these files were selected")
        for item in package.selection.selected:
            cost = package.costs[item.path]
            line = Text.assemble("  ", (safe_text(item.path), "bold"))
            line.append(f"  score {item.score:.2f}, {cost:,} tokens", style="dim")
            console.print(line, soft_wrap=True)
            for part in item.components:
                if part.points >= 0.005:
                    text = f"    {part.points:6.2f}  {part.signal}: {safe_text(part.detail)}"
                    console.print(Text(text), soft_wrap=True)
        console.print()
        console.print(
            "  Scores order the files of this run. They are not probabilities.", style="dim"
        )

    skipped = package.selection.skipped
    if skipped:
        _heading(console, "Scored files that were left out")
        budget_first = sorted(skipped, key=lambda item: item.reason is SkipReason.LOW_RELEVANCE)
        for skip in budget_first[:EXPLAINED_SKIPS]:
            ranked = skip.ranked
            line = Text.assemble("  ", safe_text(ranked.path))
            line.append(
                f"  score {ranked.score:.2f}, {skip.cost:,} tokens: {skip.reason}", style="dim"
            )
            console.print(line, soft_wrap=True)
            if skip.reason is not SkipReason.LOW_RELEVANCE:
                console.print(Text(f"          {safe_text(summarize(ranked))}"), soft_wrap=True)
        if len(skipped) > EXPLAINED_SKIPS:
            console.print(f"  and {len(skipped) - EXPLAINED_SKIPS:,} more", style="dim")

    _heading(console, "Budget")
    if package.selection.limited:
        verdict = "The budget limited the selection. A larger --budget would add files."
    else:
        verdict = "The budget did not limit the selection."
    usage = f"{package.document_tokens:,} of {package.budget:,} tokens used."
    console.print(f"  {usage} {verdict}")

    if package.scan.exclusions or package.scan.skipped_directories:
        _heading(console, "Files excluded before scoring")
        table = _pairs(numeric=True)
        reasons = Counter(exclusion.reason for exclusion in package.scan.exclusions)
        for reason, count in sorted(reasons.items(), key=lambda item: (-item[1], item[0])):
            table.add_row(reason.capitalize(), f"{count:,}")
        if package.scan.skipped_directories:
            table.add_row("Directories skipped", f"{package.scan.skipped_directories:,}")
        _indented(console, table)
        detailed = [exclusion for exclusion in package.scan.exclusions if exclusion.detail]
        for exclusion in detailed[:EXPLAINED_SKIPS]:
            text = f"  {safe_text(exclusion.path)}: {exclusion.reason}, {exclusion.detail}"
            console.print(Text(text, style="dim"), soft_wrap=True)

    kinds = Counter(file.kind for file in package.scan.files)
    if kinds:
        _heading(console, "Eligible files by type")
        table = _pairs(numeric=True)
        for kind in FileKind:
            if kinds[kind]:
                table.add_row(kind.capitalize(), f"{kinds[kind]:,}")
        _indented(console, table)


def print_exported(console: Console, output: Path, *, dry_run: bool) -> None:
    console.print()
    if dry_run:
        console.print(Text(f"  Dry run: {safe_text(str(output))} was not written."), soft_wrap=True)
    else:
        message = Text.assemble("  Context exported to ", (safe_text(str(output)), "bold green"))
        console.print(message, soft_wrap=True)


def print_hint(console: Console) -> None:
    console.print()
    console.print("  Preview only. Add --output context.md to write the context.", style="dim")


def _indented(console: Console, table: Table) -> None:
    console.print(Padding(table, (0, 0, 0, 2), expand=False))


def _heading(console: Console, title: str) -> None:
    console.print()
    console.print(f"  {title}", style="bold")
    console.print()


def _note(console: Console, message: str) -> None:
    console.print(Text.assemble("  ", ("Note: ", "yellow"), _clean(message)), soft_wrap=True)


def _pairs(*, numeric: bool = False) -> Table:
    table = Table(box=None, show_header=False, pad_edge=False, padding=(0, 3, 0, 0))
    table.add_column(style="dim", no_wrap=True, min_width=20)
    table.add_column(justify="right" if numeric else "left", overflow="fold")
    return table


def _clean(text: str) -> Text:
    return Text(safe_text(text.replace("\n", " ")))
