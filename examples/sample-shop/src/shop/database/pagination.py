"""Keyset pagination, which stays fast on large tables."""

from shop.database.connection import Database

MAXIMUM_PAGE = 100


def fetch_page(database: Database, table: str, after: int = 0, limit: int = 20) -> dict:
    if not table.isidentifier():
        raise ValueError("invalid table name")
    limit = max(1, min(limit, MAXIMUM_PAGE))
    statement = f"SELECT * FROM {table} WHERE id > ? ORDER BY id LIMIT ?"  # noqa: S608
    rows = database.query(statement, (after, limit + 1))
    following = rows[limit - 1]["id"] if len(rows) > limit else None
    return {"items": rows[:limit], "next": following}
