"""Outgoing email."""

from shop.notifications.templates import render
from shop.payments.money import format_money


class Mailer:
    """Collects messages. A real shop would hand them to an SMTP server."""

    def __init__(self, sender: str) -> None:
        self.sender = sender
        self.outbox: list[dict] = []

    def send_receipt(self, address: str, order_id: int, total_minor: int) -> None:
        total = format_money(total_minor, "EUR")
        self._send(address, render("receipt", order_id=order_id, total=total))

    def send_password_reset(self, address: str, link: str) -> None:
        self._send(address, render("password_reset", link=link))

    def _send(self, address: str, message: tuple[str, str]) -> None:
        subject, body = message
        self.outbox.append({"from": self.sender, "to": address, "subject": subject, "body": body})
