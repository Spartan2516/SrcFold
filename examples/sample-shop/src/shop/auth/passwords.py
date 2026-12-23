"""Password hashing with scrypt."""

import hashlib
import hmac
import os

MINIMUM_LENGTH = 10


def hash_password(password: str) -> str:
    if len(password) < MINIMUM_LENGTH:
        raise ValueError(f"password needs at least {MINIMUM_LENGTH} characters")
    salt = os.urandom(16)
    return f"{salt.hex()}${_derive(password, salt)}"


def check_password(password: str, stored: str) -> bool:
    salt, _, digest = stored.partition("$")
    return hmac.compare_digest(_derive(password, bytes.fromhex(salt)), digest)


def _derive(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**12, r=8, p=1).hex()
