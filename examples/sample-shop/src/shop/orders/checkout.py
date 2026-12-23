"""Turning a cart into an order."""

from shop.catalog.inventory import reserve
from shop.database.connection import Database
from shop.database.order_repository import OrderRepository
from shop.notifications.email import Mailer
from shop.orders.cart import Cart
from shop.payments.service import PaymentService


def check_out(
    database: Database,
    payments: PaymentService,
    mailer: Mailer,
    cart: Cart,
    user: dict,
    source: str,
) -> int:
    if not cart.lines:
        raise ValueError("cart is empty")
    for line in cart.lines.values():
        reserve(database, line["product_id"], line["quantity"])
    order_id = OrderRepository(database).create(user["id"], list(cart.lines.values()), cart.total())
    payments.pay(order_id, source)
    mailer.send_receipt(user["email"], order_id, cart.total())
    return order_id
