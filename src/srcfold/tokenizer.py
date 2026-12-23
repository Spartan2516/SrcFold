"""Token counting.

The default counter is an offline estimate. It counts words, digits, punctuation and
line breaks, and weights them with constants fitted by least squares against the
``o200k_base`` encoding. ``docs/token-estimation.md`` gives the measured error.
"""

from __future__ import annotations

import re
from typing import Any, Protocol

from srcfold.errors import ConfigError

TOKENIZERS = ("estimate", "o200k_base", "cl100k_base")

# Weights in hundredths of a token, so that sums stay in exact integer arithmetic.
_WORD = 95
_LONG_WORD_LETTER = 7  # each letter after the fifth
_DIGIT_GROUP = 155  # each group of up to three digits
_PUNCTUATION_RUN = 28
_PUNCTUATION_CHAR = 28
_LINE_BREAK = 195  # a line break with the blank lines and indentation after it
_NON_ASCII = 190

_WORDS = re.compile(r"[A-Za-z]+")
_LONG_WORDS = re.compile(r"[A-Za-z]{6,}")
_DIGITS = re.compile(r"[0-9]{1,3}")
_PUNCTUATION = re.compile(r"[!-/:-@\[-`{-~]+")
_BREAKS = re.compile(r"\n\s*")
_WIDE = re.compile(r"[^\x00-\x7f]")


class TokenCounter(Protocol):
    name: str
    exact: bool

    def count(self, text: str) -> int: ...


class EstimateCounter:
    """Dependency-free estimate; identical on every platform."""

    name = "estimate"
    exact = False

    def count(self, text: str) -> int:
        if not text:
            return 0
        long_words = _LONG_WORDS.findall(text)
        punctuation = _PUNCTUATION.findall(text)
        total = (
            _WORD * len(_WORDS.findall(text))
            + _LONG_WORD_LETTER * (sum(map(len, long_words)) - 5 * len(long_words))
            + _DIGIT_GROUP * len(_DIGITS.findall(text))
            + _PUNCTUATION_RUN * len(punctuation)
            + _PUNCTUATION_CHAR * sum(map(len, punctuation))
            + _LINE_BREAK * len(_BREAKS.findall(text))
        )
        if not text.isascii():
            total += _NON_ASCII * len(_WIDE.findall(text))
        return max(1, -(-total // 100))


class TiktokenCounter:
    """Exact counts for one tiktoken encoding, using only an already cached vocabulary."""

    exact = True

    def __init__(self, encoding: str) -> None:
        self.name = encoding
        self._encoding = _load_offline(encoding)

    def count(self, text: str) -> int:
        return len(self._encoding.encode(text, disallowed_special=()))


def _load_offline(encoding: str) -> Any:
    try:
        import tiktoken
        import tiktoken.load
    except ImportError:
        raise ConfigError(
            f"The '{encoding}' tokenizer needs the optional tiktoken package. "
            "Install SrcFold with its 'tiktoken' extra, or use --tokenizer estimate."
        ) from None

    # tiktoken downloads a missing vocabulary by itself. SrcFold must never use the
    # network, so the one function that fetches remote files is disabled meanwhile.
    def refuse(blobpath: str) -> bytes:
        raise OSError(f"{blobpath} is not cached")

    original = tiktoken.load.read_file
    tiktoken.load.read_file = refuse
    try:
        return tiktoken.get_encoding(encoding)
    except OSError:
        raise ConfigError(
            f"The '{encoding}' vocabulary is not cached on this computer, and SrcFold does not "
            f'download it. Run: python -c "import tiktoken; '
            f"tiktoken.get_encoding('{encoding}')\" once, or use --tokenizer estimate."
        ) from None
    finally:
        tiktoken.load.read_file = original


def get_counter(name: str) -> TokenCounter:
    if name == "estimate":
        return EstimateCounter()
    if name in TOKENIZERS:
        return TiktokenCounter(name)
    raise ConfigError(f"Unknown tokenizer '{name}'. Choose from: {', '.join(TOKENIZERS)}.")
