"""Amounts in minor units, and their display."""

SYMBOLS = {"EUR": "€", "USD": "$", "GBP": "£"}
WITHOUT_DECIMALS = {"JPY"}


def format_money(amount_minor: int, currency: str) -> str:
    if currency in WITHOUT_DECIMALS:
        return f"{amount_minor:,} {currency}"
    symbol = SYMBOLS.get(currency, f"{currency} ")
    return f"{symbol}{amount_minor / 100:,.2f}"


def percentage(amount_minor: int, percent: int) -> int:
    """Round half up, as invoices expect."""
    return (amount_minor * percent + 50) // 100
