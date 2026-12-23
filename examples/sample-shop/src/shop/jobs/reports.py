"""Daily sales report."""

import csv
import io

from shop.database.connection import Database


def sales_report(database: Database) -> str:
    rows = database.query(
        "SELECT status, COUNT(*) AS orders, SUM(total_minor) AS total FROM orders"
        " GROUP BY status ORDER BY status"
    )
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["status", "orders", "total_minor"])
    writer.writerows([row["status"], row["orders"], row["total"]] for row in rows)
    return stream.getvalue()
