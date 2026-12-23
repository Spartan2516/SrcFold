"""Turning tasks, identifiers and file contents into comparable terms."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache

# "HTTPServer_v2" -> HTTP, Server, v, 2. The last branch covers non-ASCII letters.
_PARTS = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
_ASCII_IDENTIFIER = re.compile(r"[A-Za-z0-9]+")
_ANY_WORD = re.compile(r"[^\W_]+")

STOP_WORDS = frozenset({
    "a", "an", "and", "any", "are", "as", "at", "be", "because", "been", "but", "by", "can",
    "could", "do", "does", "for", "from", "had", "has", "have", "how", "i", "if", "in", "into",
    "is", "it", "its", "let", "me", "my", "need", "needs", "not", "of", "on", "or", "our",
    "please", "should", "so", "some", "than", "that", "the", "their", "them", "then", "there",
    "these", "they", "this", "to", "up", "us", "use", "used", "using", "via", "want", "was",
    "we", "were", "what", "when", "where", "which", "while", "who", "why", "will", "with",
    "would", "you", "your",
})  # fmt: skip

# Verbs and nouns that describe the kind of work, not the code it concerns.
TASK_WORDS = frozenset({
    "add", "adding", "bug", "bugs", "change", "changes", "check", "code", "create", "explain",
    "fix", "fixes", "fixing", "find", "implement", "improve", "investigate", "issue", "issues",
    "make", "optimise", "optimize", "problem", "problems", "refactor", "remove", "rewrite",
    "support", "understand", "update", "work", "works", "working", "write",
})  # fmt: skip

# Common abbreviations that are not simply a prefix of the full word.
ALIASES = {
    "cfg": "config", "db": "database", "dbs": "database", "env": "environment",
    "img": "image", "msg": "message", "pkg": "package", "passwd": "password", "pwd": "password",
    "req": "request", "txn": "transaction", "usr": "user",
}  # fmt: skip

RELATED_WEIGHT = 0.5
"""Weight of a prefix match, such as ``auth`` for ``authentication``."""

_SUFFIXES = (
    "izations", "isations", "ization", "isation", "ations", "ation", "ators", "ator",
    "ating", "ated", "ates", "ate", "izing", "ising", "ized", "ised", "izer", "iser",
    "ize", "ise", "ing", "ers", "ors", "er", "or", "ed",
)  # fmt: skip
_VOWEL = re.compile(r"[aeiouy]")


def split_words(text: str) -> list[str]:
    """Split text into lower-case words, breaking up camelCase and snake_case."""
    if text.isascii():
        return [part.lower() for part in _PARTS.findall(text)]
    words: list[str] = []
    for word in _ANY_WORD.findall(text):
        if word.isascii():
            words.extend(part.lower() for part in _PARTS.findall(word))
        else:
            words.append(word.casefold())
    return words


@lru_cache(maxsize=65536)
def stem(word: str) -> str:
    """Reduce an English word to a crude stem: ``expires`` and ``expiration`` to ``expir``."""
    word = ALIASES.get(word, word)
    if len(word) <= 3 or not (word.isascii() and word.isalpha()):
        return word
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith(("sses", "ches", "shes", "xes", "zes")):
        word = word[:-2]
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    if word == "author":  # Not related to "auth".
        return word
    for suffix in _SUFFIXES:
        base = word[: -len(suffix)]
        minimum = 3 if suffix == "ing" else 4
        if word.endswith(suffix) and len(base) >= minimum and _VOWEL.search(base):
            if base[-1] == base[-2] and base[-1] not in "sl":
                base = base[:-1]
            return base
    if word.endswith(("tion", "sion")) and len(word) > 6:
        return word[:-3]
    if word.endswith(("e", "y")) and len(word) > 4:
        return word[:-1]
    return word


@dataclass(frozen=True, slots=True)
class Query:
    """The searchable terms of a task."""

    terms: tuple[str, ...] = ()
    """Display form of each distinct term, in task order."""
    stems: tuple[str, ...] = ()
    """The stem of each term, in the same order."""

    def match(self, words: Iterable[str]) -> dict[str, float]:
        """Count weighted occurrences of each query term among ``words``."""
        found: dict[str, float] = {}
        if self.stems:
            for word, count in Counter(words).items():
                for term, weight in _match_word(word, self):
                    found[term] = found.get(term, 0.0) + weight * count
        return found


@lru_cache(maxsize=65536)
def _match_word(word: str, query: Query) -> tuple[tuple[str, float], ...]:
    word_stem = stem(word)
    matches = []
    for term, term_stem in zip(query.terms, query.stems, strict=True):
        if word_stem == term_stem:
            matches.append((term, 1.0))
        elif min(len(word_stem), len(term_stem)) >= 4 and (
            word_stem.startswith(term_stem) or term_stem.startswith(word_stem)
        ):
            matches.append((term, RELATED_WEIGHT))
    return tuple(matches)


def parse_query(task: str | None) -> Query:
    """Extract search terms from a task description.

    Stop words and generic task verbs are dropped unless nothing else is left.
    """
    words = [word for word in split_words(task or "") if len(word) > 1]
    useful = [w for w in words if w not in STOP_WORDS and w not in TASK_WORDS]
    if not useful:
        useful = [w for w in words if w not in STOP_WORDS]
    by_stem: dict[str, str] = {}
    for word in useful:
        by_stem.setdefault(stem(word), word)
    return Query(terms=tuple(by_stem.values()), stems=tuple(by_stem))


def content_words(text: str) -> list[str]:
    """Words of a file, plus the joined form of compounds such as ``JavaScript``."""
    words = split_words(text)
    for compound in _ASCII_IDENTIFIER.findall(text):
        if not (compound.islower() or compound.isupper() or compound.isdigit()):
            lower = compound.lower()
            if lower != compound[0].lower() + compound[1:]:
                words.append(lower)
    return words
