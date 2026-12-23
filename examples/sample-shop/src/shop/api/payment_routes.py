"""Endpoints for payments and provider notifications."""

import time

from shop.api.router import Request, Router
from shop.auth.tokens import TokenError
from shop.config.settings import Settings
from shop.payments.refunds import refund
from shop.payments.service import PaymentService
from shop.payments.webhooks import handle_webhook


def register_payment_routes(router: Router, payments: PaymentService, settings: Settings) -> None:
    def pay(request: Request) -> dict:
        if request.user is None:
            raise TokenError("sign in first")
        return {"reference": payments.pay(request.body["order_id"], request.body["source"])}

    def give_back(request: Request) -> dict:
        role = request.user["role"] if request.user else ""
        body = request.body
        return {"refunded": refund(payments, body["reference"], body["amount_minor"], role)}

    def notify(request: Request) -> dict:
        timestamp = int(request.headers["X-Timestamp"])
        signature = request.headers["X-Signature"]
        kind = handle_webhook(
            payments, request.raw, timestamp, signature, settings.webhook_key, time.time()
        )
        return {"handled": kind}

    router.add("POST", "/payments", pay)
    router.add("POST", "/payments/refund", give_back)
    router.add("POST", "/payments/webhook", notify)
