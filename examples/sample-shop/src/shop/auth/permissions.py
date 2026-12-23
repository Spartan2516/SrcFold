"""Role-based access rules."""

ROLES = {
    "customer": {"orders:read", "profile:write"},
    "support": {"orders:read", "profile:write", "payments:refund"},
    "admin": {"orders:read", "profile:write", "payments:refund", "catalog:write"},
}


class AccessDenied(Exception):
    """The role of the user lacks a permission."""


def require(role: str, permission: str) -> None:
    if permission not in ROLES.get(role, set()):
        raise AccessDenied(permission)
