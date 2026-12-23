"""Verification and handling of provider webhooks."""

import hashlib
import hmac
import json

from shop.payments.service import PaymentService

TOLERANCE_SECONDS = 300


class WebhookError(Exception):
    """The event is unsigned, altered or too old."""


def signature_for(body: bytes, timestamp: int, key: str) -> str:
    return hmac.new(key.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


def handle_webhook(
    payments: PaymentService, body: bytes, timestamp: int, signature: str, key: str, now: float
) -> str:
    if abs(now - timestamp) > TOLERANCE_SECONDS:
        raise WebhookError("event too old")
    if not hmac.compare_digest(signature_for(body, timestamp, key), signature):
        raise WebhookError("bad signature")
    event = json.loads(body)
    if event["type"] == "charge.captured":
        payments.confirm(event["reference"])
    return event["type"]
