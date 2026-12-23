"""Shared set-up."""

from shop.database.connection import Database
from shop.database.migrations import migrate
from shop.database.user_repository import UserRepository


def new_database() -> Database:
    database = Database(":memory:")
    migrate(database)
    return database


def add_user(database: Database) -> dict:
    user_id = UserRepository(database).create("ada@example.com", "unused")
    return {"id": user_id, "email": "ada@example.com"}


def add_product(database: Database, name: str = "Tea", stock: int = 5) -> dict:
    statement = "INSERT INTO products (name, price_minor, stock) VALUES (?, ?, ?)"
    return {"id": database.execute(statement, (name, 450, stock)), "price_minor": 450}
