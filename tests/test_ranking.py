from __future__ import annotations

from pathlib import Path

import pytest

from srcfold.config import Settings
from srcfold.dependencies import build_graph
from srcfold.models import RankedFile
from srcfold.ranking import rank_for_task, rank_overview
from srcfold.scanner import ScanOptions, scan
from srcfold.text import parse_query
from srcfold.tokenizer import EstimateCounter


def rank(root: Path, task: str, *, depth: int = 1) -> list[RankedFile]:
    query = parse_query(task)
    files = scan(root, ScanOptions(), query, EstimateCounter().count).files
    return rank_for_task(files, query, build_graph(files), depth=depth)


def order(ranked: list[RankedFile]) -> list[str]:
    return [item.path for item in ranked if item.score > 0]


def signals(ranked: list[RankedFile], path: str) -> dict[str, str]:
    item = next(item for item in ranked if item.path == path)
    return {part.signal: part.detail for part in item.components if part.points > 0}


def test_relevant_module_ranks_first_with_reasons(auth_repo):
    ranked = rank(auth_repo, "Fix authentication token expiration")
    assert ranked[0].path == "src/demo/auth/tokens.py"
    assert ranked[0].matched_terms == ("authentication", "token", "expiration")
    found = signals(ranked, "src/demo/auth/tokens.py")
    assert found["file name"] == "token"
    assert found["directory"] == "authentication"
    assert found["symbols"] == "token"
    assert found["contents"] == "token, expiration"


def test_dependencies_and_tests_are_credited(auth_repo):
    ranked = rank(auth_repo, "Fix authentication token expiration")
    assert signals(ranked, "src/demo/clock.py") == {
        "dependency": "imported by src/demo/auth/tokens.py"
    }
    assert signals(ranked, "tests/test_tokens.py")["test"] == "tests src/demo/auth/tokens.py"
    assert "src/demo/billing.py" not in order(ranked)


def test_a_test_is_credited_once_for_the_module_it_covers(auth_repo):
    """Regression: importing the tested module added a second bonus for the same module."""
    ranked = rank(auth_repo, "Fix authentication token expiration")
    assert "dependency" not in signals(ranked, "tests/test_tokens.py")


def test_dependency_depth(make_repo):
    root = make_repo({"zebra.py": "import b", "b.py": "import c", "c.py": "import d", "d.py": ""})
    assert order(rank(root, "zebra")) == ["zebra.py", "b.py"]
    ranked = rank(root, "zebra", depth=2)
    assert "c.py" in order(ranked)
    assert "2 steps" in signals(ranked, "c.py")["dependency"]


def test_circular_dependencies_give_finite_scores(make_repo):
    root = make_repo({"zebra.py": "import b", "b.py": "import zebra"})
    ranked = rank(root, "zebra", depth=5)
    assert order(ranked) == ["zebra.py", "b.py"]
    assert ranked[0].score < 20


def test_repetition_does_not_dominate(make_repo):
    root = make_repo({
        "spam.txt": "token " * 5000,
        "auth.py": "def check(token, expiry):\n    return token and expiry\n",
        "other.py": "x = 1\n",
    })  # fmt: skip
    assert rank(root, "token expiry")[0].path == "auth.py"


def test_long_files_are_normalised(make_repo):
    filler = "alpha beta gamma delta\n" * 2000
    root = make_repo({"long.py": f'"""{filler} zebra"""', "short.py": "zebra = 1\n"})
    assert rank(root, "zebra")[0].path == "short.py"


def test_tests_rank_higher_when_the_task_asks_for_them(make_repo):
    root = make_repo({"tests/check_zebra.py": "zebra = 1", "a.py": "", "b.py": ""})
    plain = rank(root, "zebra")[0].score
    asked = rank(root, "test zebra")[0].score
    assert asked > plain


def test_no_match_scores_zero(auth_repo):
    assert order(rank(auth_repo, "quantum chromodynamics")) == []


def test_ranking_is_deterministic(auth_repo):
    first = rank(auth_repo, "token expiration")
    assert first == rank(auth_repo, "token expiration")
    tied = [item.path for item in first if item.score == 0]
    assert tied == sorted(tied)


def test_overview_prefers_readme_manifest_and_entry_points(auth_repo):
    files = scan(auth_repo, ScanOptions(), parse_query(None), EstimateCounter().count).files
    ranked = rank_overview(files, build_graph(files))
    assert [item.path for item in ranked[:3]] == ["README.md", "pyproject.toml", "src/demo/main.py"]
    assert ranked[-1].file.lines == 0


@pytest.mark.parametrize("task", ["", "   ", None])
def test_blank_task_gives_an_overview(auth_repo, task):
    from srcfold.pipeline import build_context

    package = build_context(auth_repo, task, Settings())
    assert package.task is None
    assert package.selection.selected[0].path == "README.md"
