"""Applies the numbered files in the sql directory once each."""

from pathlib import Path

from shop.database.connection import Database

SCHEMA_DIRECTORY = Path(__file__).parents[3] / "sql"


def migrate(database: Database, directory: Path = SCHEMA_DIRECTORY) -> list[str]:
    database.script("CREATE TABLE IF NOT EXISTS applied_migrations (name TEXT PRIMARY KEY)")
    done = {row["name"] for row in database.query("SELECT name FROM applied_migrations")}
    applied = []
    for path in sorted(directory.glob("*.sql")):
        if path.name not in done:
            database.script(path.read_text(encoding="utf-8"))
            database.execute("INSERT INTO applied_migrations VALUES (?)", (path.name,))
            applied.append(path.name)
    return applied
