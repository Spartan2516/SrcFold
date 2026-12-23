"""Git ignore rules and user-supplied glob patterns."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pathspec import GitIgnoreSpec

from srcfold.errors import ConfigError


@dataclass(frozen=True, slots=True)
class _Layer:
    """The rules of one ignore file, and how to make scan paths relative to it."""

    spec: GitIgnoreSpec
    prefix: str = ""
    """Prepended to paths, for ignore files above the scan root."""
    strip: int = 0
    """Characters removed from paths, for ignore files below the scan root."""

    def verdict(self, path: str) -> bool | None:
        return self.spec.check_file(self.prefix + path[self.strip :]).include


@dataclass(frozen=True, slots=True)
class GitIgnore:
    """Ignore files that apply to one directory, from least to most specific.

    Entering a directory returns a new object, so siblings never see each other's rules.
    """

    layers: tuple[_Layer, ...] = ()

    @classmethod
    def for_root(cls, root: Path) -> GitIgnore:
        """Load the rules above ``root``, when it is inside a Git repository."""
        top = next((path for path in (root, *root.parents) if (path / ".git").exists()), None)
        if top is None:
            return cls()
        parts = root.relative_to(top).parts
        prefix = "".join(f"{part}/" for part in parts)
        layers = [_load(top / ".git" / "info" / "exclude", prefix=prefix)]
        directory = top
        for part in parts:
            layers.append(_load(directory / ".gitignore", prefix=prefix))
            directory /= part
            prefix = prefix[len(part) + 1 :]
        ignore = cls(tuple(layer for layer in layers if layer))
        # Someone who scans an ignored directory by name wants its files.
        return cls() if ignore.ignores("") else ignore

    def enter(self, directory: Path, relative: str) -> GitIgnore:
        """Add the rules of ``directory``, whose path from the scan root is ``relative``."""
        layer = _load(directory / ".gitignore", strip=len(relative) + 1 if relative else 0)
        return GitIgnore((*self.layers, layer)) if layer else self

    def ignores(self, path: str, *, is_directory: bool = False) -> bool:
        """Apply Git's precedence: the most specific file with a matching rule decides."""
        path = path + "/" if is_directory else path
        for layer in reversed(self.layers):
            verdict = layer.verdict(path)
            if verdict is not None:
                return verdict
        return False


def _load(path: Path, *, prefix: str = "", strip: int = 0) -> _Layer | None:
    try:
        if path.is_symlink() or not path.is_file():
            return None
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    return _Layer(_compile(lines), prefix, strip)


def _compile(lines: Sequence[str]) -> GitIgnoreSpec:
    try:
        return GitIgnoreSpec.from_lines(lines)
    except ValueError:
        # One malformed line must not disable the others. Git skips such lines too.
        valid = []
        for line in lines:
            try:
                GitIgnoreSpec.from_lines([line])
            except ValueError:
                continue
            valid.append(line)
        return GitIgnoreSpec.from_lines(valid)


class PatternFilter:
    """The ``--include`` and ``--exclude`` patterns, which use ``.gitignore`` syntax."""

    def __init__(self, include: Sequence[str], exclude: Sequence[str]) -> None:
        self._include = _user_spec(include, "include")
        self._exclude = _user_spec(exclude, "exclude")

    def excluded(self, path: str) -> bool:
        return self._exclude is not None and self._exclude.match_file(path)

    def included(self, path: str) -> bool:
        return self._include is None or self._include.match_file(path)


def _user_spec(patterns: Sequence[str], kind: str) -> GitIgnoreSpec | None:
    if not patterns:
        return None
    try:
        # Accept Windows separators, and "./src" as people type it in a shell.
        cleaned = [pattern.replace("\\", "/").removeprefix("./") for pattern in patterns]
        return GitIgnoreSpec.from_lines(cleaned)
    except ValueError as error:
        raise ConfigError(f"Invalid {kind} pattern: {error}") from None
