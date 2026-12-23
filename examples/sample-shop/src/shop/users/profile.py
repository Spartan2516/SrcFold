"""Reading and editing user profiles."""

from shop.database.connection import Database
from shop.database.user_repository import UserRepository

MAXIMUM_NAME = 80


class ProfileService:
    def __init__(self, database: Database) -> None:
        self._users = UserRepository(database)

    def get(self, user_id: int) -> dict:
        user = self._users.by_id(user_id)
        if user is None:
            raise LookupError("no such user")
        return {key: user[key] for key in ("id", "email", "display_name", "avatar_path")}

    def rename(self, user_id: int, display_name: str) -> dict:
        name = " ".join(display_name.split())
        if not name or len(name) > MAXIMUM_NAME:
            raise ValueError("invalid display name")
        self._users.rename(user_id, name)
        return self.get(user_id)
