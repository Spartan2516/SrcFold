"""Language detection and file classification, based on names only."""

from __future__ import annotations

from pathlib import PurePosixPath

from srcfold.models import FileKind

# Extension -> language. The language doubles as the Markdown code fence label.
EXTENSIONS: dict[str, str] = {
    ".py": "python", ".pyi": "python", ".pyw": "python",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "jsx",
    ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx",
    ".java": "java",
    ".c": "c", ".h": "c",
    ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".hh": "cpp", ".hpp": "cpp", ".hxx": "cpp",
    ".go": "go", ".rs": "rust",
    ".html": "html", ".htm": "html", ".css": "css", ".scss": "scss", ".less": "less",
    ".sql": "sql", ".json": "json", ".yaml": "yaml", ".yml": "yaml",
    ".md": "markdown", ".markdown": "markdown", ".mdx": "markdown",
    # Text-based fallbacks: ranked on names and contents only.
    ".toml": "toml", ".ini": "ini", ".cfg": "ini", ".conf": "text", ".properties": "properties",
    ".xml": "xml", ".rst": "rst", ".txt": "text", ".adoc": "asciidoc",
    ".sh": "bash", ".bash": "bash", ".zsh": "zsh", ".fish": "fish",
    ".ps1": "powershell", ".bat": "batch", ".cmd": "batch",
    ".rb": "ruby", ".php": "php", ".cs": "csharp", ".fs": "fsharp", ".vb": "vbnet",
    ".kt": "kotlin", ".kts": "kotlin", ".swift": "swift", ".scala": "scala", ".dart": "dart",
    ".lua": "lua", ".pl": "perl", ".r": "r", ".jl": "julia", ".ex": "elixir", ".exs": "elixir",
    ".erl": "erlang", ".hs": "haskell", ".clj": "clojure", ".zig": "zig", ".m": "objectivec",
    ".vue": "vue", ".svelte": "svelte", ".graphql": "graphql", ".gql": "graphql",
    ".proto": "protobuf", ".tf": "hcl", ".gradle": "groovy", ".groovy": "groovy",
    ".cmake": "cmake", ".jsonc": "jsonc",
}  # fmt: skip

FILENAMES: dict[str, str] = {
    "dockerfile": "dockerfile", "containerfile": "dockerfile", "makefile": "makefile",
    "gnumakefile": "makefile", "cmakelists.txt": "cmake", "gemfile": "ruby", "rakefile": "ruby",
    "jenkinsfile": "groovy", "procfile": "text", "go.mod": "go",
    "readme": "text", "license": "text", "changelog": "text",
    ".gitignore": "text", ".dockerignore": "text", ".editorconfig": "ini",
    ".gitattributes": "text",
}  # fmt: skip

JS_LANGUAGES = frozenset({"javascript", "jsx", "typescript", "tsx"})

_CONFIG_LANGUAGES = frozenset({
    "json", "jsonc", "yaml", "toml", "ini", "properties", "xml", "hcl",
    "dockerfile", "makefile", "cmake",
})  # fmt: skip
_CONFIG_NAMES = frozenset({
    ".gitignore", ".dockerignore", ".gitattributes", "go.mod", "gemfile", "procfile",
    "jenkinsfile", "requirements.txt", "build.gradle", "build.gradle.kts", "settings.gradle",
})  # fmt: skip
_DOC_LANGUAGES = frozenset({"markdown", "rst", "asciidoc", "text"})
_TEST_DIRECTORIES = frozenset({"test", "tests", "__tests__", "spec", "specs", "testing", "e2e"})
_ENTRY_STEMS = frozenset(
    {"main", "__main__", "app", "cli", "index", "server", "manage", "wsgi", "asgi"}
)
_MANIFESTS = frozenset({
    "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "package.json", "cargo.toml",
    "go.mod", "pom.xml", "build.gradle", "build.gradle.kts", "cmakelists.txt", "gemfile",
    "composer.json", "dockerfile", "makefile",
})  # fmt: skip


def detect_language(path: str) -> str | None:
    """Return the language of a file, or ``None`` for an unknown type."""
    name = PurePosixPath(path.lower()).name
    return FILENAMES.get(name) or EXTENSIONS.get(PurePosixPath(name).suffix)


def is_test_path(path: str) -> bool:
    """Recognise the usual test naming conventions of the supported languages."""
    pure = PurePosixPath(path)
    if any(part.lower() in _TEST_DIRECTORIES for part in pure.parts[:-1]):
        return True
    stem, lower = pure.stem, pure.stem.lower()
    return (
        lower.startswith("test_")
        or lower.endswith(("_test", "_spec", ".test", ".spec"))
        or lower == "conftest"
        or (pure.suffix in {".java", ".kt", ".cs", ".scala"} and stem.endswith(("Test", "Tests")))
    )


def classify(path: str, language: str) -> FileKind:
    if language in _DOC_LANGUAGES and PurePosixPath(path).name.lower() not in _CONFIG_NAMES:
        return FileKind.DOCUMENTATION
    if is_test_path(path):
        return FileKind.TEST
    if language in _CONFIG_LANGUAGES or PurePosixPath(path).name.lower() in _CONFIG_NAMES:
        return FileKind.CONFIGURATION
    return FileKind.SOURCE


def is_entry_point(path: str) -> bool:
    return PurePosixPath(path).stem.lower() in _ENTRY_STEMS and not is_test_path(path)


def is_manifest(path: str) -> bool:
    return PurePosixPath(path).name.lower() in _MANIFESTS


def is_readme(path: str) -> bool:
    return PurePosixPath(path).stem.lower() == "readme"


def test_subject(path: str) -> str | None:
    """Return the lower-case stem of the module that a test file is named after.

    ``tests/test_auth.py``, ``auth.spec.ts``, ``auth_test.go`` and ``AuthTest.java``
    all give ``auth``.
    """
    stem = PurePosixPath(path).stem
    lower = stem.lower()
    for prefix in ("test_", "test-"):
        if lower.startswith(prefix):
            return lower[len(prefix) :] or None
    for suffix in ("_test", "_spec", ".test", ".spec"):
        if lower.endswith(suffix):
            return lower[: -len(suffix)] or None
    for suffix in ("Tests", "Test"):
        if stem.endswith(suffix):
            return lower[: -len(suffix)] or None
    return None
