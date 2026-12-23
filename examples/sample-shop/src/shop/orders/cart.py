"""Shopping cart totals and discounts."""

from dataclasses import dataclass, field

from shop.payments.money import percentage


@dataclass
class Cart:
    lines: dict[int, dict] = field(default_factory=dict)
    discount_percent: int = 0

    def add(self, product: dict, quantity: int = 1) -> None:
        line = self.lines.setdefault(
            product["id"],
            {"product_id": product["id"], "price_minor": product["price_minor"], "quantity": 0},
        )
        line["quantity"] += quantity

    def subtotal(self) -> int:
        return sum(line["price_minor"] * line["quantity"] for line in self.lines.values())

    def total(self) -> int:
        return self.subtotal() - percentage(self.subtotal(), self.discount_percent)
