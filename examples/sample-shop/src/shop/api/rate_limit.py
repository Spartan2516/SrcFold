"""Fixed-window request throttling per client and path."""

import json
import time
from collections.abc import Callable
from pathlib import Path

LIMITS_FILE = Path(__file__).parents[3] / "config" / "rate_limits.json"


class RateLimiter:
    def __init__(self, limits: dict | None = None, clock: Callable[[], float] = time.time) -> None:
        self._limits = limits or json.loads(LIMITS_FILE.read_text(encoding="utf-8"))
        self._clock = clock
        self._windows: dict[tuple[str, str], tuple[int, int]] = {}

    def allow(self, client: str, path: str) -> bool:
        limit = self._limits.get(path, self._limits["default"])
        window = int(self._clock() // limit["window_seconds"])
        started, count = self._windows.get((client, path), (window, 0))
        count = count + 1 if started == window else 1
        self._windows[client, path] = (window, count)
        return count <= limit["requests"]
