"""Retrying with exponential backoff."""

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def with_retry(
    action: Callable[[], T], retry_on: type[Exception], attempts: int = 3, delay: float = 0.05
) -> T:
    for attempt in range(1, attempts + 1):
        try:
            return action()
        except retry_on:
            if attempt == attempts:
                raise
            time.sleep(delay * 2 ** (attempt - 1))
    raise AssertionError("unreachable")
