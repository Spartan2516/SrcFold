"""A minimal background job queue."""

from collections import deque
from collections.abc import Callable


class JobQueue:
    def __init__(self) -> None:
        self._jobs: deque[Callable[[], object]] = deque()
        self.failures: list[Exception] = []

    def enqueue(self, job: Callable[[], object]) -> None:
        self._jobs.append(job)

    def run_all(self) -> int:
        done = 0
        while self._jobs:
            try:
                self._jobs.popleft()()
                done += 1
            except Exception as error:
                self.failures.append(error)
        return done
