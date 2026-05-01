from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from ranom_ledger.utils.money import format_usd

REQUIRED_EXPENSE_COLUMNS = [
    "Expense ID",
    "Date",
    "Month",
    "Vendor/Service",
    "Description",
    "Amount (USD)",
    "Tax",
    "Currency",
    "Paid With",
    "Founder Loan?",
    "Category",
    "Business Purpose",
    "Notes",
    "Receipt Link",
    "Status",
    "Source Email",
    "Gmail Message ID",
    "Gmail Thread ID",
    "Drive File ID",
    "File Hash",
    "Confidence",
    "Processed At",
]


@dataclass(frozen=True)
class ExpenseSheetRow:
    expense_id: str
    date: str | None
    month: str | None
    vendor: str | None
    description: str | None
    amount_usd: Decimal | int | float | str | None
    tax: Decimal | int | float | str | None
    currency: str
    paid_with: str
    founder_loan: str
    category: str
    business_purpose: str | None
    notes: str | None
    receipt_link: str | None
    status: str
    source_email: str
    gmail_message_id: str
    gmail_thread_id: str | None
    drive_file_id: str | None
    file_hash: str
    confidence: float | None
    processed_at: str

    def values(self) -> list[str]:
        return [
            self.expense_id,
            self.date or "",
            self.month or "",
            self.vendor or "",
            self.description or "",
            format_usd(self.amount_usd),
            format_usd(self.tax),
            self.currency or "USD",
            self.paid_with,
            self.founder_loan,
            self.category,
            self.business_purpose or "",
            self.notes or "",
            self.receipt_link or "",
            self.status,
            self.source_email,
            self.gmail_message_id,
            self.gmail_thread_id or "",
            self.drive_file_id or "",
            self.file_hash,
            f"{self.confidence:.2f}" if self.confidence is not None else "",
            self.processed_at,
        ]


class SheetsClient:
    def __init__(self, service: Any, spreadsheet_id: str, tab_name: str = "Expenses") -> None:
        self.service = service
        self.spreadsheet_id = spreadsheet_id
        self.tab_name = tab_name

    def ensure_header(self) -> None:
        response = (
            self.service.spreadsheets()
            .values()
            .get(spreadsheetId=self.spreadsheet_id, range=f"{self.tab_name}!1:1")
            .execute()
        )
        values = response.get("values", [])
        if values and values[0] == REQUIRED_EXPENSE_COLUMNS:
            return
        if values and any(values[0]):
            raise ValueError(
                f"Sheet tab {self.tab_name!r} has a non-matching header. "
                "Create the required Expenses columns before running."
            )
        (
            self.service.spreadsheets()
            .values()
            .update(
                spreadsheetId=self.spreadsheet_id,
                range=f"{self.tab_name}!A1",
                valueInputOption="RAW",
                body={"values": [REQUIRED_EXPENSE_COLUMNS]},
            )
            .execute()
        )

    def read_rows(self) -> list[dict[str, str]]:
        response = (
            self.service.spreadsheets()
            .values()
            .get(spreadsheetId=self.spreadsheet_id, range=f"{self.tab_name}!A:V")
            .execute()
        )
        values = response.get("values", [])
        if not values:
            return []
        headers = values[0]
        rows: list[dict[str, str]] = []
        for row in values[1:]:
            padded = [*row, *[""] * (len(headers) - len(row))]
            rows.append(dict(zip(headers, padded, strict=False)))
        return rows

    def append_expense_row(self, row: ExpenseSheetRow) -> None:
        self.ensure_header()
        (
            self.service.spreadsheets()
            .values()
            .append(
                spreadsheetId=self.spreadsheet_id,
                range=f"{self.tab_name}!A:V",
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": [row.values()]},
            )
            .execute()
        )


def next_expense_id(month: str, existing_rows_for_month: int) -> str:
    return f"EXP-{month}-{existing_rows_for_month + 1:03d}"


def count_existing_expenses_for_month(rows: list[dict[str, str]], month: str) -> int:
    prefix = f"EXP-{month}-"
    return sum(1 for row in rows if row.get("Expense ID", "").startswith(prefix))
