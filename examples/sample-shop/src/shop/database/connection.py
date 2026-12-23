"""SQLite access with transactions."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager


class Database:
    def __init__(self, path: str) -> None:
        self._connection = sqlite3.connect(path, isolation_level=None)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")

    def execute(self, statement: str, parameters: tuple = ()) -> int:
        """Run a write and return the ID of an inserted row."""
        return self._connection.execute(statement, parameters).lastrowid or 0

    def query(self, statement: str, parameters: tuple = ()) -> list[dict]:
        return [dict(row) for row in self._connection.execute(statement, parameters)]

    def script(self, statements: str) -> None:
        self._connection.executescript(statements)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self._connection.execute("BEGIN")
        try:
            yield
        except BaseException:
            self._connection.execute("ROLLBACK")
            raise
        self._connection.execute("COMMIT")
