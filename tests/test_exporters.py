from __future__ import annotations

import json
import os
import re

import pytest

from srcfold.config import Settings
from srcfold.errors import BudgetError, ConfigError, SrcFoldError
from srcfold.exporters import get_exporter, render_tree, safe_text
from srcfold.models import SkipReason
from srcfold.pipeline import build_context, check_output, write_output
from srcfold.tokenizer import EstimateCounter


def fences(document: str) -> list[tuple[str, str]]:
    """Parse fenced blocks as a CommonMark reader would: (info string, contents)."""
    blocks, fence, info, body = [], None, "", []
    for line in document.split("\n"):
        match = re.fullmatch(r"(`{3,})([^`]*)", line)
        if fence is None and match:
            fence, info, body = match[1], match[2], []
        elif fence and re.fullmatch(fence + r"`*\s*", line):
            blocks.append((info, "\n".join(body)))
            fence = None
        elif fence:
            body.append(line)
    assert fence is None
    return blocks


def test_markdown_contains_the_documented_parts(auth_repo):
    package = build_context(auth_repo, "Fix token expiration")
    text = package.document
    assert text.startswith("<!-- srcfold:context v1 -->\n# Repository context: `repo`\n")
    for part in ("## Task\n\n> Fix token expiration\n", "## Overview", "## Context usage",
                 "tokens (estimated)", "## Selected files", "### `src/demo/auth/tokens.py`",
                 "- Local imports: `src/demo/clock.py`"):  # fmt: skip
        assert part in text
    assert str(auth_repo) not in text
    blocks = fences(text)
    assert blocks[0][0] == "text"
    assert ("python", "from demo.auth.tokens import verify_token") in blocks


def test_markdown_fences_in_files_do_not_break_the_document(make_repo):
    content = "# Doc\n\n```python\nx = 1\n```\n\n`````\nlonger\n`````\n"
    package = build_context(make_repo({"README.md": content}))
    assert ("markdown", content.rstrip("\n")) in fences(package.document)


def test_multiline_task_stays_inside_its_quote(auth_repo):
    package = build_context(auth_repo, "token\n# Heading\n```")
    assert "> token\n> # Heading\n> ```\n" in package.document
    fences(package.document)


def test_json_schema(auth_repo):
    package = build_context(auth_repo, "Fix token expiration", Settings(format="json"))
    data = json.loads(package.document)
    assert list(data) == [
        "schema", "generator", "repository", "task", "task_terms", "budget", "statistics",
        "files", "omitted",
    ]  # fmt: skip
    assert data["schema"] == "srcfold.context/1"
    assert data["task_terms"] == ["token", "expiration"]
    assert data["budget"] == {"limit": 16000, "tokenizer": "estimate", "exact": False}
    first = data["files"][0]
    assert first["path"] == "src/demo/auth/tokens.py"
    assert first["content"] == (auth_repo / first["path"]).read_text()
    assert first["imports"] == ["src/demo/clock.py"]
    assert set(first["reasons"][0]) == {"signal", "points", "detail"}
    assert data["statistics"]["files_selected"] == len(data["files"])
    assert data["statistics"]["selected_tokens"] == sum(file["tokens"] for file in data["files"])


@pytest.mark.parametrize("format", ["markdown", "json"])
def test_documents_never_exceed_the_budget(make_repo, format):
    head = '"""Tökens "quoted"."""\nimport pkg.module_{}\n'
    root = make_repo({
        f"pkg/module_{n}.py": head.format(n + 1) + "token = 1\n" * (n + 1) for n in range(40)
    })  # fmt: skip
    smallest = 0
    for budget in (250, 400, 700, 1500, 4000, 100_000):
        package = build_context(root, "token", Settings(budget=budget, format=format))
        assert EstimateCounter().count(package.document) == package.document_tokens <= budget
        assert len(package.selection.selected) >= smallest
        smallest = len(package.selection.selected)
    assert smallest == 40


def test_budget_below_the_fixed_overhead_is_an_error(auth_repo):
    with pytest.raises(BudgetError, match="too small"):
        build_context(auth_repo, "token", Settings(budget=20))


def test_omitted_files_are_listed(make_repo):
    root = make_repo({"token_a.py": "token = 1\n", "token_big.py": "token = 1\n" * 2000})
    package = build_context(root, "token", Settings(budget=1000))
    assert "## Relevant files left out" in package.document
    assert "- `token_big.py` (" in package.document
    assert [item.reason for item in package.selection.skipped] == [SkipReason.OVERSIZED]


def test_list_of_omitted_files_gives_way_to_files(make_repo):
    """Regression: with a small budget, the list used to push out files that would fit."""
    names = [f"token_with_a_rather_long_file_name_{n}.py" for n in range(20)]
    root = make_repo(dict.fromkeys(names, "token = 1\n"))
    package = build_context(root, "token", Settings(budget=320))
    assert package.selection.selected
    assert "left out" not in package.document


@pytest.mark.parametrize("budget", [300, 500, 900])
def test_budget_holds_when_the_whole_costs_more_than_its_parts(make_repo, monkeypatch, budget):
    """Exact tokenizers are not additive, so per-file costs can be too low."""

    class Superadditive(EstimateCounter):
        def count(self, text: str) -> int:
            return super().count(text) + 5 * text.count("### ") ** 2

    monkeypatch.setattr("srcfold.pipeline.get_counter", lambda name: Superadditive())
    root = make_repo({f"token_{n}.py": "token = 1\n" for n in range(30)})
    package = build_context(root, "token", Settings(budget=budget))
    assert Superadditive().count(package.document) == package.document_tokens <= budget


def test_output_is_reproducible(auth_repo):
    first = build_context(auth_repo, "token expiration")
    assert build_context(auth_repo, "token expiration").document == first.document


def test_file_that_changes_during_the_run_is_checked_again(auth_repo, monkeypatch):
    """A secret written between analysis and export must not be exported."""
    from srcfold import pipeline

    original = pipeline.build_graph
    secret = "gh" + "p_" + "b" * 36

    def interfere(files):
        (auth_repo / "src/demo/auth/tokens.py").write_text(f"token = '{secret}'\n")
        (auth_repo / "src/demo/clock.py").unlink()
        return original(files)

    monkeypatch.setattr(pipeline, "build_graph", interfere)
    package = build_context(auth_repo, "token expiration")
    assert secret not in package.document
    assert any("tokens.py changed during the run" in warning for warning in package.warnings)
    assert "src/demo/auth/tokens.py" not in [item.path for item in package.selection.selected]


def test_tree_and_safe_text():
    assert render_tree(["a/b/c.py", "a/d.py", "e.py", "a/b/b.py"]) == [
        "a/", "  b/", "    b.py", "    c.py", "  d.py", "e.py",
    ]  # fmt: skip
    assert safe_text("a\nb\x1b[31m\udcff é") == "a\\nb\\x1b[31m\\udcff é"


def test_file_names_with_markup_are_quoted(make_repo):
    try:
        root = make_repo({"we`ird [name].py": "token = 1\n"})
    except OSError:
        pytest.skip("name not allowed on this file system")
    assert "### `` we`ird [name].py ``" in build_context(root, "token").document


def test_unknown_format():
    with pytest.raises(ConfigError, match="Unknown format"):
        get_exporter("xml")


def test_output_checks(tmp_path):
    with pytest.raises(SrcFoldError, match="is a directory"):
        check_output(tmp_path)
    with pytest.raises(SrcFoldError, match="does not exist"):
        check_output(tmp_path / "missing" / "a.md")
    target = tmp_path / "notes.md"
    target.write_text("my notes")
    with pytest.raises(SrcFoldError, match="--force"):
        check_output(target)
    check_output(target, force=True)
    target.write_text("<!-- srcfold:context v1 -->")
    check_output(target)


def test_write_uses_unix_line_endings_and_leaves_no_temporary_file(tmp_path):
    write_output(tmp_path / "a.md", "é\n")
    assert (tmp_path / "a.md").read_bytes() == "é\n".encode()
    assert [path.name for path in tmp_path.iterdir()] == ["a.md"]


def test_write_preserves_unrelated_temporary_files(tmp_path):
    existing = tmp_path / f".a.md.{os.getpid()}.tmp"
    existing.write_text("unrelated")
    write_output(tmp_path / "a.md", "context")
    assert existing.read_text() == "unrelated"
    assert (tmp_path / "a.md").read_text() == "context"


def test_failed_write_is_reported_and_cleaned_up(tmp_path):
    target = tmp_path / "taken"
    target.mkdir()
    (target / "x").write_text("")
    with pytest.raises(SrcFoldError, match="Cannot write"):
        write_output(target, "text")
    assert [path.name for path in tmp_path.iterdir()] == ["taken"]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_special_files_are_not_replaced(tmp_path):
    target = tmp_path / "pipe"
    os.mkfifo(target)
    for force in (False, True):
        with pytest.raises(SrcFoldError, match="not a regular file"):
            check_output(target, force=force)
