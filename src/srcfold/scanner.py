"""Discovering eligible files and reading them safely."""

from __future__ import annotations

import os
import stat
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from srcfold import safety
from srcfold.analysis import analyze
from srcfold.errors import SrcFoldError
from srcfold.ignore import GitIgnore, PatternFilter
from srcfold.languages import classify, detect_language
from srcfold.models import ExcludeReason, Exclusion, ScanResult, SourceFile
from srcfold.text import Query, content_words

DEFAULT_MAX_FILE_SIZE = 512 * 1024

_AMBIGUOUS_DIRECTORIES = {
    "target": {"Cargo.toml", "pom.xml", "build.sbt"},
    "vendor": {"go.mod", "composer.json", "Gemfile"},
}


@dataclass(frozen=True, slots=True)
class ScanOptions:
    include: Sequence[str] = ()
    exclude: Sequence[str] = ()
    extensions: Sequence[str] = ()
    """When not empty, only these extensions are eligible."""
    extra_extensions: Sequence[str] = ()
    """Further extensions to accept, treated as plain text."""
    max_file_size: int = DEFAULT_MAX_FILE_SIZE
    gitignore: bool = True
    detect_secrets: bool = True


class Rejected(Exception):
    """A file turned out to be ineligible while it was being read."""

    def __init__(self, reason: ExcludeReason, detail: str = "") -> None:
        super().__init__(reason.value)
        self.reason = reason
        self.detail = detail


def resolve_root(path: Path) -> Path:
    try:
        root = path.expanduser().resolve(strict=True)
    except (OSError, RuntimeError):
        raise SrcFoldError(f"Directory not found: {path}") from None
    if not root.is_dir():
        raise SrcFoldError(f"Not a directory: {path}")
    try:
        os.scandir(root).close()
    except OSError:
        raise SrcFoldError(f"Cannot read directory: {path}") from None
    return root


def scan(
    root: Path,
    options: ScanOptions,
    query: Query,
    count_tokens: Callable[[str], int],
    encode_body: Callable[[str], str] | None = None,
    skip: Path | None = None,
    on_file: Callable[[int], None] | None = None,
) -> ScanResult:
    """Walk ``root`` and analyse every eligible file, holding one file in memory at a time.

    ``encode_body`` is the transformation that the export format applies to contents, so
    that its cost can be measured in the same pass. ``skip`` is an output file to leave out.
    """
    result = ScanResult(root=root)
    patterns = PatternFilter(options.include, options.exclude)
    for relative, reason in _walk(root, options, result):
        if on_file is not None:
            on_file(result.discovered + 1)
        if reason is None:
            reason = _reject_by_name(relative, options, patterns)
        if reason is None and skip is not None and root / relative == skip:
            reason = ExcludeReason.SRCFOLD_OUTPUT
        if reason is not None:
            result.exclusions.append(Exclusion(relative, reason))
            continue
        try:
            text, size = read_text(root, relative, options)
        except Rejected as rejection:
            result.exclusions.append(Exclusion(relative, rejection.reason, rejection.detail))
            continue
        language = _language(relative, options)
        structure = analyze(text, language)
        words = content_words(text)
        tokens = count_tokens(text)
        result.files.append(
            SourceFile(
                path=relative,
                language=language,
                kind=classify(relative, language),
                size=size,
                lines=text.count("\n") + (not text.endswith("\n") and bool(text)),
                tokens=tokens,
                body_tokens=count_tokens(encode_body(text)) if encode_body else tokens,
                word_count=len(words),
                term_counts=query.match(words),
                symbols=structure.symbols,
                imports=structure.imports,
            )
        )
    result.files.sort(key=lambda file: file.path)
    result.exclusions.sort(key=lambda exclusion: exclusion.path)
    return result


def _walk(
    root: Path, options: ScanOptions, result: ScanResult
) -> Iterator[tuple[str, ExcludeReason | None]]:
    """Yield each file with the reason to exclude it, if the walk already knows one."""
    ignore = GitIgnore.for_root(root) if options.gitignore else GitIgnore()
    pending = [(root, "", ignore)]
    while pending:
        directory, relative, ignore = pending.pop()
        try:
            with os.scandir(directory) as iterator:
                entries = sorted(iterator, key=lambda entry: entry.name)
        except OSError:
            result.exclusions.append(Exclusion(f"{relative}/", ExcludeReason.UNREADABLE))
            continue
        if options.gitignore:
            ignore = ignore.enter(directory, relative)
        names = {entry.name for entry in entries}
        if relative and "pyvenv.cfg" in names:  # A virtual environment under any name.
            result.skipped_directories += 1
            continue
        for entry in entries:
            path = f"{relative}/{entry.name}" if relative else entry.name
            try:
                if entry.is_symlink() or _is_junction(entry):
                    yield path, ExcludeReason.SYMLINK
                elif entry.is_dir(follow_symlinks=False):
                    if _skip_directory(entry, names) or ignore.ignores(path, is_directory=True):
                        result.skipped_directories += 1
                    else:
                        pending.append((Path(entry.path), path, ignore))
                elif entry.is_file(follow_symlinks=False):
                    yield path, ExcludeReason.GITIGNORED if ignore.ignores(path) else None
            except OSError:
                yield path, ExcludeReason.UNREADABLE


def _is_junction(entry: os.DirEntry[str]) -> bool:
    """Detect Windows directory junctions, which ``is_symlink`` does not report."""
    if os.name != "nt":  # Elsewhere this would cost a system call for every file.
        return False
    tag = getattr(entry.stat(follow_symlinks=False), "st_reparse_tag", 0)
    return bool(tag) and tag == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)


def _skip_directory(entry: os.DirEntry[str], siblings: set[str]) -> bool:
    name = entry.name.lower()
    if name in safety.EXCLUDED_DIRECTORIES or name.endswith(".egg-info"):
        return True
    # These names are common in source trees too, so look for the tool that creates them.
    return not siblings.isdisjoint(_AMBIGUOUS_DIRECTORIES.get(name, ()))


def _reject_by_name(
    relative: str, options: ScanOptions, patterns: PatternFilter
) -> ExcludeReason | None:
    name = PurePosixPath(relative).name
    if safety.is_sensitive_name(name):
        return ExcludeReason.SENSITIVE
    if patterns.excluded(relative):
        return ExcludeReason.PATTERN
    if safety.is_binary_name(name):
        return ExcludeReason.BINARY
    if safety.is_generated_name(name):
        return ExcludeReason.GENERATED
    if not patterns.included(relative):
        return ExcludeReason.NOT_INCLUDED
    if _language(relative, options) == "":
        return ExcludeReason.UNSUPPORTED
    return None


def _language(relative: str, options: ScanOptions) -> str:
    """Return the language of an eligible file, or an empty string if it is unsupported."""
    suffix = PurePosixPath(relative.lower()).suffix
    if options.extensions and suffix not in options.extensions:
        return ""
    language = detect_language(relative)
    if language is None:
        accepted = suffix in options.extra_extensions or suffix in options.extensions
        return "text" if suffix and accepted else ""
    return language


def read_text(root: Path, relative: str, options: ScanOptions) -> tuple[str, int]:
    """Read one file, refusing anything that must not be exported.

    Called for the analysis and again for the export, so that a file which changed in
    between is checked again. Raises :class:`Rejected`.
    """
    path = root / relative
    # Refuse links atomically where the platform allows it. O_NONBLOCK avoids hanging if
    # the file was replaced by a named pipe; O_BINARY matters on Windows.
    flags = os.O_RDONLY
    for flag in ("O_NOFOLLOW", "O_NONBLOCK", "O_BINARY"):
        flags |= getattr(os, flag, 0)
    try:
        if not path.resolve(strict=True).is_relative_to(root) or path.is_symlink():
            raise Rejected(ExcludeReason.SYMLINK, "resolves outside its place in the repository")
        with os.fdopen(os.open(path, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise Rejected(ExcludeReason.UNREADABLE, "not a regular file")
            if info.st_size > options.max_file_size:
                raise Rejected(ExcludeReason.TOO_LARGE, f"{info.st_size:,} bytes")
            data = stream.read(options.max_file_size + 1)
    except OSError as error:
        raise Rejected(ExcludeReason.UNREADABLE, error.strerror or "") from None
    if len(data) > options.max_file_size:
        raise Rejected(ExcludeReason.TOO_LARGE)
    text = safety.decode(data)
    if text is None:
        raise Rejected(ExcludeReason.BINARY)
    if safety.is_srcfold_output(text):
        raise Rejected(ExcludeReason.SRCFOLD_OUTPUT)
    if options.detect_secrets and (label := safety.find_secret(text)):
        raise Rejected(ExcludeReason.SENSITIVE, f"contains what looks like a {label}")
    if safety.is_generated_text(text, _language(relative, options)):
        raise Rejected(ExcludeReason.GENERATED)
    return text, len(data)
