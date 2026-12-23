from __future__ import annotations

import time

import pytest

from srcfold.analysis import analyze
from srcfold.dependencies import build_graph
from srcfold.languages import classify, detect_language
from srcfold.models import DependencyGraph, ImportRef, SourceFile


def graph_of(files: dict[str, str]) -> DependencyGraph:
    sources = []
    for path, text in files.items():
        language = detect_language(path) or "text"
        structure = analyze(text, language)
        kind = classify(path, language)
        sources.append(
            SourceFile(path, language, kind, size=len(text), imports=structure.imports),
        )
    return build_graph(sources)


def test_python_absolute_imports_in_src_layout():
    graph = graph_of({
        "src/app/__init__.py": "",
        "src/app/main.py": "import app.db\nfrom app.models import User\nimport os\n",
        "src/app/db.py": "",
        "src/app/models.py": "",
    })  # fmt: skip
    assert graph.imports == {"src/app/main.py": ("src/app/db.py", "src/app/models.py")}
    assert graph.imported_by["src/app/db.py"] == ("src/app/main.py",)


def test_python_relative_imports():
    graph = graph_of({
        "pkg/__init__.py": "",
        "pkg/a/__init__.py": "",
        "pkg/a/one.py": "from . import two\nfrom .two import x\nfrom .. import b\n",
        "pkg/a/two.py": "",
        "pkg/b.py": "",
    })  # fmt: skip
    assert graph.imports["pkg/a/one.py"] == (
        "pkg/__init__.py", "pkg/a/__init__.py", "pkg/a/two.py", "pkg/b.py",
    )  # fmt: skip


def test_relative_import_beyond_the_repository_is_ignored():
    assert graph_of({"a.py": "from .... import x\nfrom ..b import y\n"}).imports == {}


def test_reexports_lead_to_the_defining_module():
    graph = graph_of({
        "pkg/__init__.py": "from .service import Service\n",
        "pkg/service.py": "class Service: ...\n",
        "main.py": "from pkg import Service\n",
    })  # fmt: skip
    assert graph.imports["main.py"] == ("pkg/__init__.py", "pkg/service.py")


def test_circular_imports_and_reexports_terminate():
    graph = graph_of({
        "a/__init__.py": "from b import thing\n",
        "b/__init__.py": "from a import thing\n",
        "x.py": "import y\nfrom a import thing\n",
        "y.py": "import x\n",
    })  # fmt: skip
    assert graph.imports["x.py"] == ("a/__init__.py", "b/__init__.py", "y.py")
    assert graph.imports["y.py"] == ("x.py",)


def test_scripts_import_their_neighbours_and_monorepos_prefer_the_nearest():
    graph = graph_of({
        "one/util.py": "", "one/run.py": "import util",
        "two/util.py": "", "two/run.py": "import util",
    })  # fmt: skip
    assert graph.imports == {"one/run.py": ("one/util.py",), "two/run.py": ("two/util.py",)}


def test_python_with_syntax_errors_uses_a_fallback():
    structure = analyze(
        "from .db import Session as S, engine\nimport app.x\nprint 'old'\n"
        "class Old:\n  def run(self): pass\n",
        "python",
    )
    assert structure.symbols == ("Old", "run")
    assert structure.imports == (ImportRef("db", ("Session", "engine"), 1), ImportRef("app.x"))


def test_imports_inside_functions_count():
    graph = graph_of({"a.py": "def f():\n    import b\n", "b.py": ""})
    assert graph.imports["a.py"] == ("b.py",)


def test_javascript_and_typescript_imports():
    graph = graph_of({
        "src/app.ts": (
            'import a, { b } from "./a";\n'
            "import type { C } from '../lib/c.js';\n"
            'import "./styles.css";\n'
            'export * from "./widgets";\n'
            'const d = require("./d.json");\n'
            "const e = () => import(`./e`);\n"
            'import react from "react";\n'
        ),
        "src/a.tsx": "", "lib/c.ts": "", "src/styles.css": "", "src/widgets/index.jsx": "",
        "src/d.json": "{}", "src/e.mjs": "",
    })  # fmt: skip
    assert graph.imports["src/app.ts"] == (
        "lib/c.ts", "src/a.tsx", "src/d.json", "src/e.mjs", "src/styles.css",
        "src/widgets/index.jsx",
    )  # fmt: skip


def test_commented_out_and_escaping_javascript_imports_are_ignored():
    graph = graph_of({
        "a.js": (
            '// import x from "./b"\n/* require("./b") */\n'
            'const url = "https://example.com"; import c from "./c";\n'
            'import d from "../../outside";\n'
        ),
        "b.js": "", "c.js": "",
    })  # fmt: skip
    assert graph.imports == {"a.js": ("c.js",)}


def test_index_import_of_the_root_directory():
    assert graph_of({"a.js": 'import "."', "index.js": ""}).imports == {"a.js": ("index.js",)}


def test_symbols_of_other_languages():
    cases = {
        "java": ("public class Shop {\n  public static void go(int a) {}\n}", ("Shop", "go")),
        "go": ("func (s *Server) Start() {}\ntype Server struct {}", ("Start", "Server")),
        "rust": ("pub fn parse() {}\nstruct Lexer;", ("parse", "Lexer")),
        "c": ("static int read_all(int fd) {\n  return other(fd);\n}", ("read_all",)),
        "cpp": ("class Engine {\n};\nvoid Engine::run() {\n}", ("Engine",)),
        "sql": ("CREATE TABLE IF NOT EXISTS users (id INT);", ("users",)),
        "typescript": ("const load = async (id: string) => id;\ninterface Row {}", ("load", "Row")),
        "markdown": ("# Title\ntext\n## Part two", ("Title", "Part two")),
        "css": ("a { color: red }", ()),
    }  # fmt: skip
    for language, (code, expected) in cases.items():
        assert analyze(code, language).symbols == expected, language


def test_analysis_never_executes_code(tmp_path):
    target = tmp_path / "ran"
    analyze(f"open({str(target)!r}, 'w').close()\nraise SystemExit\n", "python")
    assert not target.exists()


def test_hostile_input_is_analysed_in_reasonable_time():
    """Unterminated comments, strings and long lines must not cause runaway matching."""
    for text in ("/*" * 50_000, "'" * 50_001, "`a" * 50_001, "a " * 50_000, "import " * 20_000):
        for language in ("javascript", "java", "c", "sql", "go"):
            analyze(text, language)
    assert analyze("(" * 100_000, "python").symbols == ()


def test_python_statements_are_found_at_every_depth():
    text = """
if a:
    import one
else:
    from two import b
try:
    import three
except ImportError:
    import four
finally:
    import five
match a:
    case 1:
        import six
class Outer:
    async def method(self):
        with a:
            def inner():
                import seven
"""
    structure = analyze(text, "python")
    assert set(structure.symbols) == {"Outer", "method", "inner"}
    modules = {ref.module for ref in structure.imports}
    assert modules == {"one", "two", "three", "four", "five", "six", "seven"}


@pytest.mark.parametrize("language", ["python", "javascript", "java", "c", "go", "ruby", "sql"])
def test_long_blank_runs_do_not_take_quadratic_time(language):
    start = time.perf_counter()
    analyze("\n" * 200_000 + "x (", language)
    assert time.perf_counter() - start < 5  # The Ruby pattern once needed minutes.
