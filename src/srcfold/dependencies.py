"""Resolving local imports to files.

Supported: Python ``import`` statements, and relative JavaScript and TypeScript imports.
Everything else is left unresolved rather than guessed; see ``docs/how-it-works.md``.
"""

from __future__ import annotations

import posixpath
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import PurePosixPath

from srcfold.languages import JS_LANGUAGES
from srcfold.models import DependencyGraph, ImportRef, SourceFile

_JS_EXTENSIONS = (
    ".ts", ".tsx", ".mts", ".cts", ".d.ts", ".js", ".jsx", ".mjs", ".cjs", ".json",
    ".vue", ".svelte",
)  # fmt: skip
_JS_IMPORTERS = JS_LANGUAGES | {"vue", "svelte"}
# TypeScript projects import "./x.js" where the source file is "./x.ts".
_JS_TO_TS = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}


def build_graph(files: Sequence[SourceFile]) -> DependencyGraph:
    paths = {file.path for file in files}
    python = _PythonResolver([file for file in files if file.language == "python"])
    imports: dict[str, tuple[str, ...]] = {}
    imported_by: defaultdict[str, set[str]] = defaultdict(set)
    for file in files:
        targets: set[str] = set()
        for ref in file.imports:
            if file.language == "python":
                targets.update(python.resolve(file.path, ref))
            elif file.language in _JS_IMPORTERS:
                targets.update(_resolve_js(file.path, ref.module, paths))
        targets.discard(file.path)
        if targets:
            imports[file.path] = tuple(sorted(targets))
            for target in targets:
                imported_by[target].add(file.path)
    return DependencyGraph(
        imports=imports,
        imported_by={path: tuple(sorted(sources)) for path, sources in imported_by.items()},
    )


class _PythonResolver:
    def __init__(self, files: Iterable[SourceFile]) -> None:
        self._files = {file.path: file for file in files}
        self._modules: defaultdict[str, set[str]] = defaultdict(set)
        for path in self._files:
            for name in self._module_names(path):
                self._modules[name].add(path)

    def _module_names(self, path: str) -> set[str]:
        """Names under which ``path`` may be imported.

        The import root is normally the directory above the outermost package. Paths from
        the repository root, and from a top-level ``src`` or ``lib``, cover namespace packages.
        """
        parts = list(PurePosixPath(path).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        start = len(PurePosixPath(path).parts) - 1
        while start > 0 and "/".join([*parts[:start], "__init__.py"]) in self._files:
            start -= 1
        names = {".".join(parts[start:]), ".".join(parts)}
        if parts[:1] in (["src"], ["lib"], ["python"]):
            names.add(".".join(parts[1:]))
        return names - {""}

    def resolve(self, importer: str, ref: ImportRef) -> set[str]:
        return self._resolve(importer, ref, set())

    def _resolve(
        self, importer: str, ref: ImportRef, visited: set[tuple[str, ImportRef]]
    ) -> set[str]:
        if (importer, ref) in visited:  # Packages can re-export from each other in a cycle.
            return set()
        visited.add((importer, ref))
        found: set[str] = set()
        module = self._find(importer, ref.module, ref.level)
        if module:
            found.add(module)
        for name in ref.names:
            submodule = self._find(importer, f"{ref.module}.{name}".lstrip("."), ref.level)
            if submodule:
                found.add(submodule)
            elif module and module.endswith("__init__.py"):
                found.update(self._follow_reexport(module, name, visited))
        return found

    def _follow_reexport(
        self, package: str, name: str, visited: set[tuple[str, ImportRef]]
    ) -> set[str]:
        """Find the file behind ``from package import name`` when ``__init__`` re-exports it."""
        found: set[str] = set()
        for ref in self._files[package].imports:
            if name in ref.names:
                found |= self._resolve(package, ImportRef(ref.module, (name,), ref.level), visited)
        return found

    def _find(self, importer: str, module: str, level: int) -> str | None:
        directory = PurePosixPath(importer).parent
        if level:
            if level - 1 > len(directory.parts):
                return None
            base = directory.parents[level - 2] if level > 1 else directory
            return self._file_for(base, module)
        if not module:
            return None
        candidates = self._modules.get(module)
        if not candidates:
            # Scripts can import their neighbours without a package.
            return self._file_for(directory, module)
        # In a monorepo, prefer the candidate that shares the most directories.
        return min(candidates, key=lambda path: (-_shared_depth(importer, path), path))

    def _file_for(self, base: PurePosixPath, module: str) -> str | None:
        target = base.joinpath(*module.split(".")) if module else base
        options = [target / "__init__.py"]
        if module:
            options += [
                target.with_name(target.name + ".py"),
                target.with_name(target.name + ".pyi"),
            ]
        return next((str(option) for option in options if str(option) in self._files), None)


def _shared_depth(first: str, second: str) -> int:
    return len(posixpath.commonpath([posixpath.dirname(first), posixpath.dirname(second)]))


def _resolve_js(importer: str, specifier: str, paths: set[str]) -> set[str]:
    if not specifier.startswith(("./", "../")) and specifier not in {".", ".."}:
        return set()
    specifier = specifier.partition("?")[0]  # Bundler suffixes such as "./icon.svg?raw".
    target = posixpath.normpath(posixpath.join(posixpath.dirname(importer), specifier))
    if target.startswith(".."):
        return set()
    stem, extension = posixpath.splitext(target)
    index = "index" if target == "." else f"{target}/index"
    candidates = [
        target,
        *(stem + replacement for replacement in _JS_TO_TS.get(extension, ())),
        *(target + suffix for suffix in _JS_EXTENSIONS),
        *(index + suffix for suffix in _JS_EXTENSIONS),
    ]
    match = next((path for path in candidates if path in paths), None)
    return {match} if match else set()
