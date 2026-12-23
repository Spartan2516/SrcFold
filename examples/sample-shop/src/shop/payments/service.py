"""Payment processing for orders."""

from shop.database.connection import Database
from shop.database.order_repository import OrderRepository
from shop.payments.gateway import Gateway, GatewayError
from shop.payments.retry import with_retry


class PaymentService:
    def __init__(self, database: Database, gateway: Gateway) -> None:
        self.orders = OrderRepository(database)
        self.gateway = gateway

    def pay(self, order_id: int, source: str, currency: str = "EUR") -> str:
        order = self.orders.get(order_id)
        if order is None or order["status"] != "pending":
            raise GatewayError("order cannot be paid")
        reference = with_retry(
            lambda: self.gateway.charge(order["total_minor"], currency, source),
            retry_on=ConnectionError,
        )
        self.orders.add_payment(order_id, reference, order["total_minor"])
        return reference

    def confirm(self, reference: str) -> None:
        payment = self.orders.payment_by_reference(reference)
        if payment is None:
            raise GatewayError("unknown charge")
        if payment["status"] == "pending":
            self.orders.update_payment(payment["id"], "captured", 0)
            self.orders.set_status(payment["order_id"], "paid")
