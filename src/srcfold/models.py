"""Data structures shared between the pipeline stages."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class FileKind(StrEnum):
    SOURCE = "source"
    TEST = "test"
    DOCUMENTATION = "documentation"
    CONFIGURATION = "configuration"


class ExcludeReason(StrEnum):
    """Why a file never became a candidate for selection."""

    GITIGNORED = "ignored by Git rules"
    PATTERN = "excluded by pattern"
    NOT_INCLUDED = "not matched by include patterns"
    SENSITIVE = "potentially sensitive"
    GENERATED = "generated file"
    SRCFOLD_OUTPUT = "SrcFold export"
    BINARY = "binary file"
    UNSUPPORTED = "unsupported file type"
    TOO_LARGE = "larger than the file size limit"
    SYMLINK = "symbolic link"
    UNREADABLE = "unreadable"


class SkipReason(StrEnum):
    """Why an eligible, scored file is absent from the selection."""

    BUDGET = "remaining budget too small"
    OVERSIZED = "larger than the whole budget"
    LOW_RELEVANCE = "low relevance"


@dataclass(frozen=True, slots=True)
class Exclusion:
    path: str
    reason: ExcludeReason
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ImportRef:
    """One import statement, before it is resolved to a file.

    ``level`` is the number of leading dots of a Python relative import. For JavaScript
    and TypeScript, ``module`` holds the specifier as written and the rest is unused.
    """

    module: str
    names: tuple[str, ...] = ()
    level: int = 0


@dataclass(slots=True)
class SourceFile:
    """An eligible file and everything later stages need, except its contents."""

    path: str
    language: str
    kind: FileKind
    size: int
    lines: int = 0
    tokens: int = 0
    body_tokens: int = 0
    """Cost of the contents as encoded by the chosen export format."""
    word_count: int = 0
    term_counts: dict[str, float] = field(default_factory=dict)
    """Weighted occurrences of each task term in the contents."""
    symbols: tuple[str, ...] = ()
    imports: tuple[ImportRef, ...] = ()


@dataclass(slots=True)
class ScanResult:
    root: Path
    files: list[SourceFile] = field(default_factory=list)
    exclusions: list[Exclusion] = field(default_factory=list)
    skipped_directories: int = 0

    @property
    def discovered(self) -> int:
        """Files seen, not counting the contents of skipped directories."""
        return len(self.files) + len(self.exclusions)

    @property
    def total_tokens(self) -> int:
        return sum(file.tokens for file in self.files)


@dataclass(frozen=True, slots=True)
class DependencyGraph:
    """Resolved local imports, in both directions, with sorted neighbours."""

    imports: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    imported_by: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ScoreComponent:
    """One additive part of a relevance score."""

    signal: str
    points: float
    detail: str


@dataclass(frozen=True, slots=True)
class RankedFile:
    file: SourceFile
    score: float
    components: tuple[ScoreComponent, ...]
    matched_terms: tuple[str, ...] = ()

    @property
    def path(self) -> str:
        return self.file.path


@dataclass(frozen=True, slots=True)
class SkippedFile:
    ranked: RankedFile
    reason: SkipReason
    cost: int


@dataclass(frozen=True, slots=True)
class Selection:
    """The chosen files in rank order, and the scored files that were left out."""

    selected: tuple[RankedFile, ...]
    skipped: tuple[SkippedFile, ...]

    @property
    def limited(self) -> list[SkippedFile]:
        """Relevant files that only the budget kept out."""
        return [item for item in self.skipped if item.reason is not SkipReason.LOW_RELEVANCE]


@dataclass(frozen=True, slots=True)
class ContextPackage:
    """The finished result of a run: statistics, selection and rendered document."""

    root: Path
    task: str | None
    terms: tuple[str, ...]
    unmatched_terms: tuple[str, ...]
    budget: int
    format: str
    tokenizer: str
    exact_tokens: bool
    scan: ScanResult
    graph: DependencyGraph
    selection: Selection
    costs: Mapping[str, int]
    document: str
    document_tokens: int
    warnings: tuple[str, ...] = ()

    @property
    def reduction(self) -> float:
        """Fraction of the original context saved; negative if the document is larger."""
        original = self.scan.total_tokens
        return 1 - self.document_tokens / original if original else 0.0
