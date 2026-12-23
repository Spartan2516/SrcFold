"""Validation and storage of uploaded profile pictures."""

import hashlib
from pathlib import Path

from shop.database.user_repository import UserRepository

MAXIMUM_BYTES = 2_000_000
SIGNATURES = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg"}


def save_avatar(users: UserRepository, user_id: int, data: bytes, directory: Path) -> Path:
    if len(data) > MAXIMUM_BYTES:
        raise ValueError("image too large")
    suffix = next((end for start, end in SIGNATURES.items() if data.startswith(start)), None)
    if suffix is None:
        raise ValueError("unsupported image type")
    path = directory / (hashlib.sha256(data).hexdigest()[:16] + suffix)
    path.write_bytes(data)
    users.set_avatar(user_id, path.name)
    return path
