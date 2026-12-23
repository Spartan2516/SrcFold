"""Queries for orders and payments."""

from shop.database.connection import Database


class OrderRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    def create(self, user_id: int, lines: list[dict], total_minor: int) -> int:
        with self._database.transaction():
            order_id = self._database.execute(
                "INSERT INTO orders (user_id, total_minor) VALUES (?, ?)", (user_id, total_minor)
            )
            for line in lines:
                self._database.execute(
                    "INSERT INTO order_lines VALUES (?, ?, ?, ?)",
                    (order_id, line["product_id"], line["quantity"], line["price_minor"]),
                )
        return order_id

    def get(self, order_id: int) -> dict | None:
        rows = self._database.query("SELECT * FROM orders WHERE id = ?", (order_id,))
        return rows[0] if rows else None

    def set_status(self, order_id: int, status: str) -> None:
        self._database.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))

    def add_payment(self, order_id: int, reference: str, amount_minor: int) -> int:
        return self._database.execute(
            "INSERT INTO payments (order_id, provider_ref, status, amount_minor)"
            " VALUES (?, ?, 'pending', ?)",
            (order_id, reference, amount_minor),
        )

    def payment_by_reference(self, reference: str) -> dict | None:
        rows = self._database.query("SELECT * FROM payments WHERE provider_ref = ?", (reference,))
        return rows[0] if rows else None

    def update_payment(self, payment_id: int, status: str, refunded_minor: int) -> None:
        self._database.execute(
            "UPDATE payments SET status = ?, refunded_minor = ? WHERE id = ?",
            (status, refunded_minor, payment_id),
        )
