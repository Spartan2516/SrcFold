from __future__ import annotations

import pytest

from srcfold.text import content_words, parse_query, split_words, stem


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("getUserName", ["get", "user", "name"]),
        ("user_name", ["user", "name"]),
        ("HTTPServerError", ["http", "server", "error"]),
        ("MAX_SIZE2", ["max", "size", "2"]),
        ("café au_lait", ["café", "au", "lait"]),
    ],
)
def test_split_words(text, words):
    assert split_words(text) == words


@pytest.mark.parametrize(
    "family",
    [
        ("expire", "expires", "expired", "expiration", "expiring", "expiry"),
        ("authenticate", "authentication", "authenticated", "authenticator"),
        ("query", "queries"),
        ("optimize", "optimise", "optimizer", "optimization"),
        ("database", "databases", "db"),
        ("cache", "caches", "cached", "caching"),
        ("log", "logs", "logging"),
        ("process", "processes", "processing"),
    ],
)
def test_word_families_share_a_stem(family):
    assert len({stem(word) for word in family}) == 1


@pytest.mark.parametrize("word", ["string", "class", "status", "feed", "user", "测试", "v2"])
def test_stem_leaves_other_words_alone(word):
    assert stem(word) == word


def test_query_drops_filler_and_duplicates():
    query = parse_query("Fix the token: tokens expire, and please update userLogin")
    assert query.terms == ("token", "expire", "user", "login")


def test_query_of_only_generic_words_keeps_them():
    assert parse_query("fix the bug").terms == ("fix", "bug")
    assert parse_query("the").terms == ()
    assert parse_query(None).terms == ()


def test_match_weights_related_words_lower():
    query = parse_query("authentication")
    assert query.match(["auth", "authenticate", "author", "other"]) == {"authentication": 1.5}


def test_compounds_are_also_indexed_in_joined_form():
    assert "javascript" in content_words("a JavaScript file")
    assert content_words("Plain words HERE") == ["plain", "words", "here"]
