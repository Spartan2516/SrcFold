"""Queries for users and their sessions."""

from shop.database.connection import Database


class UserRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    def create(self, email: str, password_hash: str) -> int:
        statement = "INSERT INTO users (email, password_hash) VALUES (?, ?)"
        return self._database.execute(statement, (email, password_hash))

    def by_email(self, email: str) -> dict | None:
        rows = self._database.query("SELECT * FROM users WHERE email = ?", (email,))
        return rows[0] if rows else None

    def by_id(self, user_id: int) -> dict | None:
        rows = self._database.query("SELECT * FROM users WHERE id = ?", (user_id,))
        return rows[0] if rows else None

    def rename(self, user_id: int, display_name: str) -> None:
        statement = "UPDATE users SET display_name = ? WHERE id = ?"
        self._database.execute(statement, (display_name, user_id))

    def set_avatar(self, user_id: int, path: str) -> None:
        self._database.execute("UPDATE users SET avatar_path = ? WHERE id = ?", (path, user_id))

    def add_session(self, token_id: str, user_id: int) -> None:
        statement = "INSERT INTO sessions (token_id, user_id) VALUES (?, ?)"
        self._database.execute(statement, (token_id, user_id))

    def revoke_session(self, token_id: str) -> None:
        self._database.execute("UPDATE sessions SET revoked = 1 WHERE token_id = ?", (token_id,))

    def session_revoked(self, token_id: str) -> bool:
        rows = self._database.query("SELECT revoked FROM sessions WHERE token_id = ?", (token_id,))
        return not rows or bool(rows[0]["revoked"])
