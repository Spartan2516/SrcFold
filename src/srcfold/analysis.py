"""Static extraction of symbols and imports. Scanned code is never executed."""

from __future__ import annotations

import ast
import re
import warnings
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import TypeVar

from srcfold.languages import JS_LANGUAGES
from srcfold.models import ImportRef

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Structure:
    symbols: tuple[str, ...] = ()
    imports: tuple[ImportRef, ...] = ()


def analyze(text: str, language: str) -> Structure:
    """Extract declared names, and imports where the language is supported."""
    if language == "python":
        return _analyze_python(text)
    if language in JS_LANGUAGES or language in {"vue", "svelte"}:
        code = _strip_js_comments(text)
        return Structure(_find_symbols(code, _JS_SYMBOLS), _js_imports(code))
    pattern = _SYMBOLS.get(language)
    return Structure(_find_symbols(text, pattern)) if pattern else Structure()


# --- Python -----------------------------------------------------------------------------


def _analyze_python(text: str) -> Structure:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # Invalid escapes in scanned code, for example.
            tree = ast.parse(text)
        symbols: list[str] = []
        imports: list[ImportRef] = []
        for node in _statements(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                symbols.append(node.name)
            elif isinstance(node, ast.Import):
                imports.extend(ImportRef(alias.name) for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                names = tuple(alias.name for alias in node.names)
                imports.append(ImportRef(node.module or "", names, node.level))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        # Python 2, templates and unfinished edits still deserve approximate results.
        return Structure(_find_symbols(text, _PYTHON_SYMBOLS), _python_imports_fallback(text))
    return Structure(_unique(symbols), _unique(imports))


def _statements(tree: ast.Module) -> Iterator[ast.AST]:
    """Visit every statement. Skipping expressions takes a fraction of the time of ``ast.walk``."""
    pending: list[ast.AST] = [tree]
    while pending:
        node = pending.pop()
        yield node
        for name in ("body", "orelse", "finalbody", "handlers", "cases"):
            pending.extend(getattr(node, name, ()))


_PYTHON_SYMBOLS = re.compile(r"^[ \t]*(?:async[ \t]+)?(?:def|class)[ \t]+(\w+)", re.MULTILINE)
_PYTHON_IMPORT = re.compile(
    r"^[ \t]*(?:from[ \t]+(\.*)([\w.]*)[ \t]+import[ \t]+\(?([\w, \t*]*)|import[ \t]+([\w.]+))",
    re.MULTILINE,
)


def _python_imports_fallback(text: str) -> tuple[ImportRef, ...]:
    imports = []
    for dots, module, names, plain in _PYTHON_IMPORT.findall(text):
        if plain:
            imports.append(ImportRef(plain))
        else:
            parts = (name.split()[0] for name in names.split(",") if name.strip())
            imports.append(ImportRef(module, tuple(parts), len(dots)))
    return _unique(imports)


# --- JavaScript and TypeScript ----------------------------------------------------------

# Strings come first so that "https://..." is not mistaken for a comment. Closing
# delimiters are optional, which keeps matching linear on unterminated input.
_JS_LEXEME = re.compile(
    r"""("(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?|`(?:\\.|[^`\\])*`?)|//[^\n]*|/\*.*?(?:\*/|\Z)""",
    re.DOTALL,
)
_JS_IMPORT = re.compile(
    r"""\b(?:from|import|(?:import|require)\s*\()\s*(?:"([^"\n]+)"|'([^'\n]+)'|`([^`$\n]+)`)"""
)
_JS_SYMBOLS = re.compile(
    r"\b(?:function\s*\*?|class|interface|enum|type)\s+([A-Za-z_$][\w$]*)"
    r"|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=\n]{0,200})?=\s*"
    r"(?:async\b\s*)?(?:function\b|\(|[A-Za-z_$][\w$]*\s*=>)"
)


def _strip_js_comments(text: str) -> str:
    return _JS_LEXEME.sub(lambda match: match[1] or " ", text)


def _js_imports(code: str) -> tuple[ImportRef, ...]:
    specifiers = (double or single or tick for double, single, tick in _JS_IMPORT.findall(code))
    return _unique(ImportRef(specifier) for specifier in specifiers)


# --- Symbols of other languages ---------------------------------------------------------

_TYPES = r"\b(?:class|interface|enum|record|struct|trait|union|namespace)\s+([A-Za-z_]\w*)"
_C_FUNCTION = r"^(?:[A-Za-z_][\w:<>,\[\]]*[ \t*&]+){1,8}~?([A-Za-z_]\w*)[ \t]*\([^;\n]*$"
_C_LIKE = re.compile(f"{_TYPES}|{_C_FUNCTION}", re.MULTILINE)
_JAVA_LIKE = re.compile(
    rf"{_TYPES}|^[ \t]*(?:(?:public|private|protected|internal|static|final|abstract|async|"
    r"override|virtual|synchronized)[ \t]+)+[\w<>\[\],.? \t]{0,200}?[ \t]([A-Za-z_]\w*)[ \t]*\(",
    re.MULTILINE,
)
_SYMBOLS: dict[str, re.Pattern[str]] = {
    "java": _JAVA_LIKE,
    "csharp": _JAVA_LIKE,
    "c": _C_LIKE,
    "cpp": _C_LIKE,
    "go": re.compile(r"^(?:func\s+(?:\([^)\n]*\)\s*)?|type\s+)([A-Za-z_]\w*)", re.MULTILINE),
    "rust": re.compile(r"\b(?:fn|struct|enum|trait|mod|type|union)\s+([A-Za-z_]\w*)"),
    "kotlin": re.compile(r"\b(?:fun|class|interface|object)\s+([A-Za-z_]\w*)"),
    "swift": re.compile(r"\b(?:func|class|struct|enum|protocol|extension)\s+([A-Za-z_]\w*)"),
    "ruby": re.compile(
        r"^[ \t]*(?:def\s+(?:self\.)?|class\s+|module\s+)([A-Za-z_]\w*)", re.MULTILINE
    ),
    "php": re.compile(r"\b(?:function|class|interface|trait)\s+([A-Za-z_]\w*)"),
    "sql": re.compile(
        r"\bcreate\s+(?:or\s+replace\s+)?(?:unique\s+)?(?:table|view|function|procedure|index|"
        r'trigger)\s+(?:if\s+not\s+exists\s+)?["`\[]?([\w.]+)',
        re.IGNORECASE,
    ),
    "markdown": re.compile(r"^#{1,4}[ \t]+(.{1,120})", re.MULTILINE),
}


def _find_symbols(text: str, pattern: re.Pattern[str]) -> tuple[str, ...]:
    return _unique(
        next(group for group in match.groups() if group)
        for match in pattern.finditer(text)
        if any(match.groups())
    )


def _unique(items: Iterable[T]) -> tuple[T, ...]:
    return tuple(dict.fromkeys(items))
