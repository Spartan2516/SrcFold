"""Signed access tokens with an expiration time."""

import base64
import hashlib
import hmac
import json
import time


class TokenError(Exception):
    """The token is malformed, forged or expired."""


def issue_token(claims: dict, key: str, lifetime: int, now: float | None = None) -> str:
    issued = int(time.time() if now is None else now)
    payload = {**claims, "iat": issued, "exp": issued + lifetime}
    body = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode())
    return f"{body.decode()}.{_sign(body, key)}"


def verify_token(token: str, key: str, now: float | None = None) -> dict:
    body, _, signature = token.partition(".")
    if not hmac.compare_digest(_sign(body.encode(), key), signature):
        raise TokenError("bad signature")
    claims = json.loads(base64.urlsafe_b64decode(body))
    current = time.time() if now is None else now
    if claims["exp"] <= current:
        raise TokenError("token expired")
    return claims


def _sign(body: bytes, key: str) -> str:
    return hmac.new(key.encode(), body, hashlib.sha256).hexdigest()
