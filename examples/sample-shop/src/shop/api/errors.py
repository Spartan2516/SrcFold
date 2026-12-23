"""Mapping from exceptions to HTTP status codes."""

import logging

from shop.api.router import Response
from shop.auth.permissions import AccessDenied
from shop.auth.tokens import TokenError
from shop.catalog.inventory import OutOfStock
from shop.payments.gateway import GatewayError
from shop.payments.webhooks import WebhookError

STATUS_CODES = {
    TokenError: 401,
    AccessDenied: 403,
    LookupError: 404,
    OutOfStock: 409,
    GatewayError: 402,
    WebhookError: 400,
    ValueError: 422,
}


def to_response(error: Exception) -> Response:
    for kind, status in STATUS_CODES.items():
        if isinstance(error, kind):
            return Response(status, {"error": str(error)})
    logging.getLogger("shop").exception("unhandled error", exc_info=error)
    return Response(500, {"error": "internal error"})
