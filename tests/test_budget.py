from __future__ import annotations

import sys
from types import ModuleType

import pytest

from srcfold.budget import select_files
from srcfold.errors import ConfigError
from srcfold.models import FileKind, RankedFile, SkipReason, SourceFile
from srcfold.tokenizer import EstimateCounter, get_counter


def ranked(*items: tuple[str, float]) -> list[RankedFile]:
    return [
        RankedFile(SourceFile(p, "python", FileKind.SOURCE, 0), score, ()) for p, score in items
    ]


def chosen(items, costs, available):
    return [item.path for item in select_files(items, costs, available).selected]


def test_everything_relevant_is_selected_when_it_fits():
    selection = select_files(ranked(("a", 5), ("b", 4), ("c", 0)), {"a": 10, "b": 10, "c": 1}, 100)
    assert [item.path for item in selection.selected] == ["a", "b"]
    assert selection.skipped == ()
    assert not selection.limited


def test_oversized_file_is_skipped_and_smaller_ones_still_considered():
    selection = select_files(
        ranked(("big", 9), ("a", 5), ("b", 4)), {"big": 99, "a": 5, "b": 5}, 20
    )
    assert [item.path for item in selection.selected] == ["a", "b"]
    assert selection.skipped[0].reason is SkipReason.OVERSIZED
    assert selection.limited


def test_combination_beats_a_single_expensive_file():
    costs = {"a": 100, "b": 40, "c": 40}
    assert chosen(ranked(("a", 5), ("b", 4.5), ("c", 4.5)), costs, 100) == ["b", "c"]


def test_best_file_is_not_traded_for_many_marginal_ones():
    """Regression: the top file of a real repository lost to twenty small ones."""
    items = ranked(("top", 10), *((f"s{n}", 6) for n in range(20)))
    costs = {"top": 40, **{f"s{n}": 5 for n in range(20)}}
    assert "top" in chosen(items, costs, 100)


def test_low_relevance_is_reported():
    selection = select_files(ranked(("a", 10), ("b", 1)), {"a": 1, "b": 1}, 100)
    assert [item.reason for item in selection.skipped] == [SkipReason.LOW_RELEVANCE]


@pytest.mark.parametrize("available", [0, 1, 7, 23, 50, 1000])
def test_costs_never_exceed_the_limit(available):
    items = ranked(*((f"f{n}", 20 - n) for n in range(20)))
    costs = {f"f{n}": (n * 7) % 13 + 1 for n in range(20)}
    assert sum(costs[path] for path in chosen(items, costs, available)) <= available


def test_estimate_basics():
    count = EstimateCounter().count
    assert count("") == 0
    assert count("a") == 1
    assert count("one two three four five") == 5
    assert count("internationalization " * 10) > count("international " * 10)
    assert count("数据库") >= 3
    assert not EstimateCounter.exact


def test_estimate_is_close_to_known_counts():
    """Reference counts were taken once from tiktoken's o200k_base encoding."""
    code = "def add(a, b):\n    return a + b\n"
    prose = "The quick brown fox jumps over the lazy dog. It was not amused by the interruption.\n"
    for text, exact in ((code * 20, 240), (prose * 20, 360)):
        assert EstimateCounter().count(text) == pytest.approx(exact, rel=0.15)


def fake_tiktoken(monkeypatch, load):
    package, loader = ModuleType("tiktoken"), ModuleType("tiktoken.load")
    loader.read_file = lambda path: b"downloaded"
    package.load = loader
    package.get_encoding = lambda name: load(loader)
    monkeypatch.setitem(sys.modules, "tiktoken", package)
    monkeypatch.setitem(sys.modules, "tiktoken.load", loader)
    return loader


def test_exact_tokenizer_is_used_when_cached(monkeypatch):
    class Encoding:
        def encode(self, text, disallowed_special):
            assert disallowed_special == ()
            return text.split()

    fake_tiktoken(monkeypatch, lambda loader: Encoding())
    counter = get_counter("o200k_base")
    assert counter.exact
    assert counter.name == "o200k_base"
    assert counter.count("a b c") == 3


def test_exact_tokenizer_never_downloads(monkeypatch):
    loader = fake_tiktoken(
        monkeypatch, lambda loader: loader.read_file("https://example.com/vocab")
    )
    original = loader.read_file
    with pytest.raises(ConfigError, match="does not download"):
        get_counter("o200k_base")
    assert loader.read_file is original


def test_exact_tokenizer_without_tiktoken(monkeypatch):
    monkeypatch.setitem(sys.modules, "tiktoken", None)
    with pytest.raises(ConfigError, match="optional tiktoken package"):
        get_counter("cl100k_base")


def test_unknown_tokenizer():
    with pytest.raises(ConfigError, match="Unknown tokenizer"):
        get_counter("gpt")
