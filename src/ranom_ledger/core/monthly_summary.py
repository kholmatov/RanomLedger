from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from ranom_ledger.core.validators import (
    STATUS_DUPLICATE,
    STATUS_FAILED,
    STATUS_MISSING_RECEIPT,
    STATUS_NEEDS_REVIEW,
)
from ranom_ledger.utils.dates import month_key
from ranom_ledger.utils.money import format_usd_display, sum_money, to_decimal

RECURRING_VENDORS = [
    "AWS",
    "Fly.io",
    "Google Workspace",
    "OpenAI",
    "Anthropic",
    "VAPI",
    "Twilio",
    "Tello",
]


@dataclass(frozen=True)
class ExpenseEntry:
    date: str | None
    vendor: str | None
    amount_usd: Decimal | None
    category: str
    status: str
    founder_loan: str = "Yes"
    paid_with: str = "Personal card"


@dataclass(frozen=True)
class MonthlySummary:
    month: str
    total_expenses: Decimal
    founder_loan_increase: Decimal
    company_paid_expenses: Decimal
    number_of_expenses: int
    by_category: dict[str, Decimal] = field(default_factory=dict)
    needs_review: list[ExpenseEntry] = field(default_factory=list)
    duplicate_suspects: list[ExpenseEntry] = field(default_factory=list)
    missing_receipts: list[ExpenseEntry] = field(default_factory=list)
    recurring_vendors: list[str] = field(default_factory=lambda: RECURRING_VENDORS)

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "total_expenses": format_usd_display(self.total_expenses),
            "founder_loan_increase": format_usd_display(self.founder_loan_increase),
            "company_paid_expenses": format_usd_display(self.company_paid_expenses),
            "number_of_expenses": self.number_of_expenses,
            "by_category": {
                key: format_usd_display(value) for key, value in self.by_category.items()
            },
            "needs_review_count": len(self.needs_review),
            "needs_review": [_expense_entry_to_dict(entry) for entry in self.needs_review],
            "duplicate_suspects_count": len(self.duplicate_suspects),
            "missing_receipts_count": len(self.missing_receipts),
            "recurring_vendors": self.recurring_vendors,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def to_markdown(self) -> str:
        lines = [
            "Ranom Inc — Monthly Expense Summary",
            f"Month: {self.month}",
            f"Total Expenses: {format_usd_display(self.total_expenses)}",
            f"Founder Loan Increase: {format_usd_display(self.founder_loan_increase)}",
            f"Company-Paid Expenses: {format_usd_display(self.company_paid_expenses)}",
            f"Number of Expenses: {self.number_of_expenses}",
            "Expenses by Category:",
        ]
        for category, amount in sorted(self.by_category.items()):
            lines.append(f"- {category}: {format_usd_display(amount)}")
        lines.extend(
            [
                "Needs Review:",
                f"- Count: {len(self.needs_review)}",
            ]
        )
        for entry in self.needs_review:
            lines.append(
                f"- {entry.vendor or 'Unknown'} / {entry.date or 'Unknown'} / "
                f"{format_usd_display(entry.amount_usd)}"
            )
        lines.extend(
            [
                "Duplicate Suspects:",
                f"- Count: {len(self.duplicate_suspects)}",
                "Missing Receipts:",
                f"- Count: {len(self.missing_receipts)}",
                "Recurring Vendors:",
            ]
        )
        lines.extend(f"- {vendor}" for vendor in self.recurring_vendors)
        return "\n".join(lines)


def summarize_expenses(expenses: list[ExpenseEntry], month: str) -> MonthlySummary:
    month_expenses = [
        expense for expense in expenses if expense.date and month_key(expense.date) == month
    ]
    included = [
        expense
        for expense in month_expenses
        if expense.status not in {STATUS_DUPLICATE, STATUS_FAILED, STATUS_MISSING_RECEIPT}
    ]
    category_totals: dict[str, list[Decimal]] = defaultdict(list)
    for expense in included:
        category_totals[expense.category or "Other"].append(expense.amount_usd or Decimal("0.00"))

    total = sum_money([expense.amount_usd for expense in included])
    founder_loan_total = sum_money(
        [expense.amount_usd for expense in included if expense.founder_loan.lower() == "yes"]
    )
    company_paid_total = total - founder_loan_total
    return MonthlySummary(
        month=month,
        total_expenses=total,
        founder_loan_increase=founder_loan_total,
        company_paid_expenses=company_paid_total,
        number_of_expenses=len(included),
        by_category={category: sum_money(values) for category, values in category_totals.items()},
        needs_review=[
            expense for expense in month_expenses if expense.status == STATUS_NEEDS_REVIEW
        ],
        duplicate_suspects=[
            expense for expense in month_expenses if expense.status == STATUS_DUPLICATE
        ],
        missing_receipts=[
            expense for expense in month_expenses if expense.status == STATUS_MISSING_RECEIPT
        ],
    )


def expenses_from_sqlite_rows(rows: list[dict[str, Any]]) -> list[ExpenseEntry]:
    entries: list[ExpenseEntry] = []
    for row in rows:
        raw_ai = row.get("raw_ai_json") or {}
        if isinstance(raw_ai, str):
            try:
                raw_ai = json.loads(raw_ai)
            except json.JSONDecodeError:
                raw_ai = {}
        entries.append(
            ExpenseEntry(
                date=row.get("date"),
                vendor=row.get("vendor"),
                amount_usd=to_decimal(row.get("amount_usd")),
                category=str(
                    raw_ai.get("final_category") or raw_ai.get("category_guess") or "Other"
                ),
                status=row.get("status", ""),
                founder_loan=str(raw_ai.get("founder_loan") or "Yes"),
                paid_with=str(raw_ai.get("paid_with") or "Personal card"),
            )
        )
    return entries


def expenses_from_sheet_rows(rows: list[dict[str, str]]) -> list[ExpenseEntry]:
    return [
        ExpenseEntry(
            date=row.get("Date") or None,
            vendor=row.get("Vendor/Service") or None,
            amount_usd=to_decimal(row.get("Amount (USD)")),
            category=row.get("Category") or "Other",
            status=row.get("Status") or "",
            founder_loan=row.get("Founder Loan?") or "Yes",
            paid_with=row.get("Paid With") or "Personal card",
        )
        for row in rows
    ]


def render_summary(summary: MonthlySummary, output_format: str = "text") -> str:
    if output_format == "json":
        return summary.to_json()
    return summary.to_markdown()


def _expense_entry_to_dict(entry: ExpenseEntry) -> dict[str, str]:
    return {
        "date": entry.date or "",
        "vendor": entry.vendor or "",
        "amount_usd": format_usd_display(entry.amount_usd),
        "category": entry.category,
        "status": entry.status,
    }
