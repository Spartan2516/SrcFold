"""Interface to the fictional payment provider."""

import itertools
from typing import Protocol


class GatewayError(Exception):
    """The provider declined or could not be reached."""


class Gateway(Protocol):
    def charge(self, amount_minor: int, currency: str, source: str) -> str: ...

    def refund(self, reference: str, amount_minor: int) -> None: ...


class FakeGateway:
    """In-memory provider. The source "declined" always fails."""

    def __init__(self) -> None:
        self._numbers = itertools.count(1)
        self.refunds: list[tuple[str, int]] = []

    def charge(self, amount_minor: int, currency: str, source: str) -> str:
        if source == "declined":
            raise GatewayError("card declined")
        return f"ch_{next(self._numbers)}"

    def refund(self, reference: str, amount_minor: int) -> None:
        self.refunds.append((reference, amount_minor))
