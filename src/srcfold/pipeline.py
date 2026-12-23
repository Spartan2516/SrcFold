"""The complete run: scan, rank, select, render."""

from __future__ import annotations

import contextlib
import tempfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from srcfold.budget import select_files
from srcfold.config import Settings
from srcfold.dependencies import build_graph
from srcfold.errors import BudgetError, SrcFoldError
from srcfold.exporters import MAX_OMITTED, Document, count_languages, get_exporter
from srcfold.models import (
    ContextPackage,
    DependencyGraph,
    Exclusion,
    RankedFile,
    ScanResult,
    Selection,
)
from srcfold.ranking import rank_for_task, rank_overview
from srcfold.safety import is_srcfold_output
from srcfold.scanner import Rejected, read_text, resolve_root, scan
from srcfold.text import Query, parse_query
from srcfold.tokenizer import get_counter


def build_context(
    path: Path,
    task: str | None = None,
    settings: Settings | None = None,
    *,
    output: Path | None = None,
    on_file: Callable[[int], None] | None = None,
) -> ContextPackage:
    """Analyse the repository at ``path`` and render a context document. Writes nothing.

    ``output`` only names the file the caller will write, so that it is not scanned.
    """
    settings = settings or Settings()
    # Undecodable bytes in an argument become surrogates, which cannot be written as UTF-8.
    task = (task or "").encode("utf-8", "replace").decode("utf-8").strip() or None
    root = resolve_root(path)
    counter = get_counter(settings.tokenizer)
    exporter = get_exporter(settings.format)
    query = parse_query(task)
    scanned = scan(
        root,
        settings.scan,
        query,
        counter.count,
        encode_body=exporter.encode_body if settings.format == "json" else None,
        skip=output,
        on_file=on_file,
    )
    graph = build_graph(scanned.files) if settings.dependencies else DependencyGraph()
    ranked, matched_terms = _rank(scanned, query, graph, settings.dependency_depth)
    warnings = []
    if task and not matched_terms:
        warnings.append("No file matches the task, so this is a general repository overview.")
    if not settings.scan.detect_secrets:
        warnings.append("Secret detection is off, so files with recognisable keys can be selected.")

    blank = Document(
        repository=root.name or "repository",
        task=task,
        terms=query.terms,
        budget=settings.budget,
        tokenizer=counter.name,
        exact=counter.exact,
        discovered=scanned.discovered,
        eligible=len(scanned.files),
        original_tokens=scanned.total_tokens,
        languages=count_languages(scanned.files),
        graph=graph,
    )
    base = counter.count(exporter.render(blank))
    if base > settings.budget:
        raise BudgetError(
            f"A budget of {settings.budget:,} tokens is too small: the document needs "
            f"{base:,} tokens before any file is added."
        )

    def cost(item: RankedFile) -> int:
        alone = exporter.render(replace(blank, entries=[(item, "")]))
        return item.file.body_tokens + max(0, counter.count(alone) - base)

    costs = {item.path: cost(item) for item in ranked}
    available = settings.budget - base
    contents: dict[str, str] = {}
    while True:
        selection = select_files(ranked, costs, available)
        rejected = _read_contents(root, selection, settings, contents)
        if rejected:
            # Changed since the scan. Choose again without these files.
            warnings += [f"{item.path} changed during the run: {item.reason}." for item in rejected]
            gone = {item.path for item in rejected}
            ranked = [item for item in ranked if item.path not in gone]
            continue
        entries = [(item, contents[item.path]) for item in selection.selected]
        # The list of files left out is useful, but must not displace a file.
        for length in (MAX_OMITTED, MAX_OMITTED // 2, 0):
            omitted = selection.limited[:length]
            document = exporter.render(replace(blank, entries=entries, omitted=omitted))
            tokens = counter.count(document)
            if tokens <= settings.budget:
                break
        if tokens <= settings.budget:
            break
        # Costs are measured per file, and the whole can need slightly more, for example with
        # an exact tokenizer. Tighten the limit by the difference and choose again.
        available -= tokens - settings.budget
        if available <= 0:
            document, tokens = exporter.render(blank), base
            selection = select_files(ranked, costs, 0)
            break

    return ContextPackage(
        root=root,
        task=task,
        terms=query.terms,
        unmatched_terms=tuple(term for term in query.terms if term not in matched_terms),
        budget=settings.budget,
        format=settings.format,
        tokenizer=counter.name,
        exact_tokens=counter.exact,
        scan=scanned,
        graph=graph,
        selection=selection,
        costs=costs,
        document=document,
        document_tokens=tokens,
        warnings=tuple(warnings),
    )


def _rank(
    scanned: ScanResult, query: Query, graph: DependencyGraph, depth: int
) -> tuple[list[RankedFile], set[str]]:
    ranked = rank_for_task(scanned.files, query, graph, depth=depth) if query.terms else []
    matched = {term for item in ranked for term in item.matched_terms}
    if not matched:
        ranked = rank_overview(scanned.files, graph)
    return ranked, matched


def _read_contents(
    root: Path, selection: Selection, settings: Settings, contents: dict[str, str]
) -> list[Exclusion]:
    """Load the selected files into ``contents`` and report those no longer eligible."""
    rejected = []
    for item in selection.selected:
        if item.path not in contents:
            try:
                contents[item.path], _ = read_text(root, item.path, settings.scan)
            except Rejected as error:
                rejected.append(Exclusion(item.path, error.reason, error.detail))
    return rejected


def check_output(output: Path, *, force: bool = False) -> None:
    """Refuse to write where it would destroy something other than an earlier export."""
    if output.is_dir():
        raise SrcFoldError(f"The output path is a directory: {output}")
    if not output.parent.is_dir():
        raise SrcFoldError(f"The output directory does not exist: {output.parent}")
    if output.exists() and not output.is_file():
        raise SrcFoldError(f"The output path is not a regular file: {output}")
    if output.exists() and not force:
        try:
            with output.open(encoding="utf-8", errors="replace") as stream:
                head = stream.read(1000)
        except OSError:
            raise SrcFoldError(f"Cannot read the existing output file: {output}") from None
        if head and not is_srcfold_output(head):
            raise SrcFoldError(
                f"{output} exists and was not created by SrcFold. Use --force to overwrite it."
            )


def write_output(output: Path, document: str) -> None:
    """Write through a temporary file, so that a failure cannot leave a partial document."""
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=output.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(document)
        temporary.replace(output)
    except OSError as error:
        if temporary is not None:
            with contextlib.suppress(OSError):
                temporary.unlink()
        raise SrcFoldError(f"Cannot write {output}: {error.strerror or error}") from None
