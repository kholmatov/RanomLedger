import json
from decimal import Decimal
from pathlib import Path

from ranom_ledger.core.monthly_summary import ExpenseEntry, summarize_expenses
from ranom_ledger.utils.money import sum_money

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "seed_expenses.json"


def _load_expenses() -> list[ExpenseEntry]:
    rows = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    return [
        ExpenseEntry(
            date=row["date"],
            vendor=row["vendor"],
            amount_usd=Decimal(row["amount_usd"]),
            category=row["category"],
            status=row["status"],
        )
        for row in rows
    ]


def test_monthly_totals() -> None:
    expenses = _load_expenses()
    expected = {
        "2025-11": Decimal("172.84"),
        "2025-12": Decimal("113.56"),
        "2026-01": Decimal("48.10"),
        "2026-02": Decimal("552.96"),
        "2026-04": Decimal("19.95"),
    }
    for month, total in expected.items():
        assert summarize_expenses(expenses, month).total_expenses == total


def test_grand_total() -> None:
    expenses = _load_expenses()
    assert sum_money([expense.amount_usd for expense in expenses]) == Decimal("907.41")
