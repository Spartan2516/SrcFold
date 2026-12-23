"""Full and partial refunds."""

from shop.auth.permissions import require
from shop.payments.gateway import GatewayError
from shop.payments.service import PaymentService


def refund(payments: PaymentService, reference: str, amount_minor: int, role: str) -> int:
    """Refund part of a captured charge and return the total refunded so far."""
    require(role, "payments:refund")
    payment = payments.orders.payment_by_reference(reference)
    if payment is None or payment["status"] not in {"captured", "refunded"}:
        raise GatewayError("nothing to refund")
    total = payment["refunded_minor"] + amount_minor
    if amount_minor <= 0 or total > payment["amount_minor"]:
        raise ValueError("refund exceeds the captured amount")
    payments.gateway.refund(reference, amount_minor)
    status = "refunded" if total == payment["amount_minor"] else "captured"
    payments.orders.update_payment(payment["id"], status, total)
    return total
