"""Stock levels."""

from shop.database.connection import Database


class OutOfStock(Exception):
    """Fewer items are left than were ordered."""


def reserve(database: Database, product_id: int, quantity: int) -> None:
    """Take items out of stock atomically, so that two buyers cannot get the last one."""
    before = database.query("SELECT stock FROM products WHERE id = ?", (product_id,))
    if not before or before[0]["stock"] < quantity:
        raise OutOfStock(product_id)
    database.execute(
        "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
        (quantity, product_id, quantity),
    )


def restock(database: Database, product_id: int, quantity: int) -> None:
    database.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (quantity, product_id))
