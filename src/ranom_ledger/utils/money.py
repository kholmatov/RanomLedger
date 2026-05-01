from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")


def to_decimal(value: Decimal | int | float | str | None) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value.quantize(CENT, rounding=ROUND_HALF_UP)
    try:
        return Decimal(str(value).replace("$", "").replace(",", "").strip()).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
    except (InvalidOperation, ValueError):
        return None


def format_usd(value: Decimal | int | float | str | None) -> str:
    amount = to_decimal(value)
    if amount is None:
        return ""
    return f"{amount:.2f}"


def format_usd_display(value: Decimal | int | float | str | None) -> str:
    amount = to_decimal(value) or Decimal("0.00")
    return f"${amount:.2f}"


def sum_money(values: list[Decimal | int | float | str | None]) -> Decimal:
    total = Decimal("0.00")
    for value in values:
        amount = to_decimal(value)
        if amount is not None:
            total += amount
    return total.quantize(CENT, rounding=ROUND_HALF_UP)
