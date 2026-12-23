"""Explainable relevance scoring.

A score is a plain sum of components. Term matches use the BM25 formula: a term counts for
more when few files contain it, repeated occurrences saturate, and long files are normalised.
Relationships then pass a share of a file's score to its neighbours. Scores only order the
files of one run; they are not probabilities.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import PurePosixPath

from srcfold.languages import is_entry_point, is_manifest, is_readme, is_test_path, test_subject
from srcfold.models import DependencyGraph, FileKind, RankedFile, ScoreComponent, SourceFile
from srcfold.text import Query, content_words, stem

K1 = 1.2
B = 0.75

# How much a matching term is worth in each part of a file, relative to its contents.
NAME_WEIGHT = 1.5
DIRECTORY_WEIGHT = 0.75
SYMBOL_WEIGHT = 1.0
CONTENT_WEIGHT = 1.0

# Share of a file's text score that reaches related files.
IMPORTED_SHARE = 0.35
IMPORTER_SHARE = 0.15
TEST_SHARE = 0.3

# Text scores of these kinds are reduced, unless the task asks for them.
KIND_FACTORS = {FileKind.TEST: 0.7, FileKind.DOCUMENTATION: 0.6, FileKind.CONFIGURATION: 0.6}
_KIND_STEMS = {
    FileKind.TEST: {stem(word) for word in ("test", "testing", "spec", "coverage", "fixture")},
    FileKind.DOCUMENTATION: {
        stem(word) for word in ("doc", "documentation", "documents", "readme", "guide", "changelog")
    },
    FileKind.CONFIGURATION: {
        stem(word) for word in ("config", "configuration", "settings", "deployment", "docker")
    },
}


def rank_for_task(
    files: Sequence[SourceFile], query: Query, graph: DependencyGraph, *, depth: int = 1
) -> list[RankedFile]:
    """Score every file for a task. ``depth`` limits how far scores follow imports."""
    components: dict[str, list[ScoreComponent]] = {}
    matched: dict[str, tuple[str, ...]] = {}
    text_scores: dict[str, float] = {}
    fields = {file.path: _fields(file, query) for file in files}
    idf = _inverse_document_frequency(fields, query)
    average = sum(file.word_count for file in files) / len(files) if files else 0.0
    for file in files:
        requested = not _KIND_STEMS.get(file.kind, frozenset()).isdisjoint(query.stems)
        factor = 1.0 if requested else KIND_FACTORS.get(file.kind, 1.0)
        parts = _score_text(file, fields[file.path], idf, average, factor)
        components[file.path] = parts
        text_scores[file.path] = sum(part.points for part in parts)
        matched[file.path] = tuple(
            term for term in query.terms if any(term in counts for counts in fields[file.path])
        )
    # Only the strongest relationship counts. A test usually also imports the module it is
    # named after, and must not be credited for the same module twice.
    related = _related_scores(text_scores, graph, depth)
    for path, component in _test_scores(files, text_scores).items():
        if path not in related or component.points > related[path].points:
            related[path] = component
    for path, component in related.items():
        components[path].append(component)
    return _sorted(files, components, matched)


def rank_overview(files: Sequence[SourceFile], graph: DependencyGraph) -> list[RankedFile]:
    """Score files by how much they reveal about a repository when there is no task."""
    components: dict[str, list[ScoreComponent]] = {}
    for file in files:
        parts = [_base_importance(file)]
        level = file.path.count("/")
        if is_readme(file.path):
            parts.append(ScoreComponent("documentation", 6.0 / (1 + level), "README"))
        if is_manifest(file.path):
            parts.append(ScoreComponent("manifest", 5.0 / (1 + level), "project manifest"))
        if is_entry_point(file.path) and file.kind is FileKind.SOURCE:
            parts.append(ScoreComponent("entry point", 3.0, "conventional entry point name"))
        importers = [p for p in graph.imported_by.get(file.path, ()) if not is_test_path(p)]
        if importers:
            detail = f"imported by {_count(len(importers), 'file')}"
            parts.append(ScoreComponent("dependency", math.log2(1 + len(importers)), detail))
        components[file.path] = parts
    return _sorted(files, components, {})


def _base_importance(file: SourceFile) -> ScoreComponent:
    points = {
        FileKind.SOURCE: 1.5,
        FileKind.DOCUMENTATION: 0.6,
        FileKind.CONFIGURATION: 0.6,
        FileKind.TEST: 0.4,
    }[file.kind]
    if file.lines <= 1:
        points = 0.1  # Empty package markers and similar.
    level = file.path.count("/")
    return ScoreComponent("file type", points / (1 + 0.15 * level), f"{file.kind} file")


Fields = tuple[dict[str, float], dict[str, float], dict[str, float], dict[str, float]]


def _fields(file: SourceFile, query: Query) -> Fields:
    path = PurePosixPath(file.path)
    return (
        query.match(set(content_words(path.stem))),
        query.match({word for part in path.parts[:-1] for word in content_words(part)}),
        query.match(word for symbol in file.symbols for word in content_words(symbol)),
        file.term_counts,
    )


def _inverse_document_frequency(fields: dict[str, Fields], query: Query) -> dict[str, float]:
    total = len(fields)
    result = {}
    for term in query.terms:
        # Related forms count by weight, so "author" does not make "auth" look common.
        frequency = sum(
            min(1.0, max(counts.get(term, 0.0) for counts in parts)) for parts in fields.values()
        )
        result[term] = math.log(1 + (total - frequency + 0.5) / (frequency + 0.5))
    return result


def _score_text(
    file: SourceFile, fields: Fields, idf: dict[str, float], average: float, factor: float
) -> list[ScoreComponent]:
    name, directory, symbols, content = fields
    length = 1 - B + B * file.word_count / average if average else 1.0
    parts = []
    for signal, counts, weight, norm in (
        ("file name", name, NAME_WEIGHT, 1.0),
        ("directory", directory, DIRECTORY_WEIGHT, 1.0),
        ("symbols", symbols, SYMBOL_WEIGHT, 1.0),
        ("contents", content, CONTENT_WEIGHT, length),
    ):
        if counts:
            points = sum(
                idf[term] * count * (K1 + 1) / (count + K1 * norm)
                for term, count in sorted(counts.items())
            )
            detail = ", ".join(term for term in idf if term in counts)
            parts.append(ScoreComponent(signal, weight * factor * points, detail))
    return parts


def _related_scores(
    text_scores: dict[str, float], graph: DependencyGraph, depth: int
) -> dict[str, ScoreComponent]:
    """Pass scores along imports. A fixed number of rounds makes import cycles harmless."""
    best: dict[str, tuple[float, str]] = {}
    current = text_scores
    for hop in range(depth):
        following: dict[str, float] = {}
        for path in sorted(text_scores):
            importers = graph.imported_by.get(path, ())
            # A module that everything imports says little about any one task.
            popularity = 1 + math.log2(max(1, len(importers)))
            offers = [
                (current.get(p, 0.0) * IMPORTED_SHARE / popularity, f"imported by {p}")
                for p in importers
            ]
            offers += [
                (current.get(p, 0.0) * IMPORTER_SHARE, f"imports {p}")
                for p in graph.imports.get(path, ())
            ]
            points, detail = max(offers, key=lambda offer: (offer[0], offer[1]), default=(0.0, ""))
            following[path] = points
            if points > best.get(path, (0.0, ""))[0]:
                suffix = f" ({hop + 1} steps from a match)" if hop else ""
                best[path] = (points, detail + suffix)
        current = following
    return {
        path: ScoreComponent("dependency", points, detail)
        for path, (points, detail) in best.items()
    }


def _test_scores(
    files: Sequence[SourceFile], text_scores: dict[str, float]
) -> dict[str, ScoreComponent]:
    """Credit a test file with part of the score of the module it is named after."""
    sources: dict[str, list[str]] = {}
    for file in files:
        if file.kind is FileKind.SOURCE:
            sources.setdefault(PurePosixPath(file.path).stem.lower(), []).append(file.path)
    result = {}
    for file in files:
        subject = test_subject(file.path) if file.kind is FileKind.TEST else None
        candidates = sources.get(subject, []) if subject else []
        if candidates:
            source = max(candidates, key=lambda path: (text_scores[path], path))
            points = text_scores[source] * TEST_SHARE
            if points > 0:
                result[file.path] = ScoreComponent("test", points, f"tests {source}")
    return result


def _sorted(
    files: Sequence[SourceFile],
    components: dict[str, list[ScoreComponent]],
    matched: dict[str, tuple[str, ...]],
) -> list[RankedFile]:
    ranked = []
    for file in files:
        parts = sorted(components[file.path], key=lambda part: (-part.points, part.signal))
        # Rounding hides differences in the last bits between math libraries.
        score = round(math.fsum(part.points for part in parts), 6)
        ranked.append(RankedFile(file, score, tuple(parts), matched.get(file.path, ())))
    ranked.sort(key=lambda item: (-item.score, item.path))
    return ranked


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
