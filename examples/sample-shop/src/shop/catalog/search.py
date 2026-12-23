"""Product search."""

from shop.database.connection import Database


def search_products(database: Database, text: str, limit: int = 20) -> list[dict]:
    """Match every word against the name or description; names rank first."""
    words = text.lower().split()
    if not words:
        return []
    condition = " AND ".join(["(lower(name) LIKE ? OR lower(description) LIKE ?)"] * len(words))
    parameters = tuple(f"%{word}%" for word in words for _ in range(2))
    rows = database.query(f"SELECT * FROM products WHERE {condition}", parameters)  # noqa: S608
    rows.sort(key=lambda row: (words[0] not in row["name"].lower(), row["name"]))
    return rows[:limit]
