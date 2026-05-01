from decimal import Decimal

from ranom_ledger.utils.money import format_usd, sum_money, to_decimal


def test_money_parsing_and_formatting() -> None:
    assert to_decimal("$1,234.567") == Decimal("1234.57")
    assert format_usd("19.9") == "19.90"
    assert sum_money(["1.10", "2.20", None]) == Decimal("3.30")
