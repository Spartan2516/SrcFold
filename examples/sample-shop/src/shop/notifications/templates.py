"""Message texts."""

TEMPLATES = {
    "receipt": ("Your order {order_id}", "Thank you. You paid {total}."),
    "password_reset": ("Reset your password", "Open {link} within one hour."),
}


def render(name: str, **values: object) -> tuple[str, str]:
    subject, body = TEMPLATES[name]
    return subject.format(**values), body.format(**values)
