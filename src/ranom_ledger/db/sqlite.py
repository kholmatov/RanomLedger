from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from contextlib import contextmanager, suppress
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from ranom_ledger.core.categorizer import normalize_vendor
from ranom_ledger.db.migrations import migrate
from ranom_ledger.db.models import ExistingReceipt, ProcessedReceiptRecord
from ranom_ledger.utils.money import format_usd, to_decimal


class SQLiteStore:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            migrate(connection)

    @contextmanager
    def connect(self) -> Iterable[sqlite3.Connection]:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        finally:
            connection.close()

    def insert_processed_receipt(self, record: ProcessedReceiptRecord) -> bool:
        self.initialize()
        payload = asdict(record)
        payload["amount_usd"] = (
            format_usd(record.amount_usd) if record.amount_usd is not None else None
        )
        payload["normalized_vendor"] = normalize_vendor(record.vendor)
        with self.connect() as connection:
            try:
                connection.execute(
                    """
                    INSERT INTO processed_receipts (
                        gmail_message_id,
                        gmail_thread_id,
                        source_email,
                        attachment_filename,
                        file_hash,
                        vendor,
                        normalized_vendor,
                        date,
                        amount_usd,
                        drive_file_id,
                        sheet_expense_id,
                        status,
                        processed_at,
                        raw_ai_json
                    ) VALUES (
                        :gmail_message_id,
                        :gmail_thread_id,
                        :source_email,
                        :attachment_filename,
                        :file_hash,
                        :vendor,
                        :normalized_vendor,
                        :date,
                        :amount_usd,
                        :drive_file_id,
                        :sheet_expense_id,
                        :status,
                        :processed_at,
                        :raw_ai_json
                    )
                    """,
                    payload,
                )
                connection.commit()
                return True
            except sqlite3.IntegrityError:
                return False

    def find_by_message_file(self, gmail_message_id: str, file_hash: str) -> ExistingReceipt | None:
        self.initialize()
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT gmail_message_id, file_hash, date, normalized_vendor, amount_usd, status
                FROM processed_receipts
                WHERE gmail_message_id = ? AND file_hash = ?
                """,
                (gmail_message_id, file_hash),
            ).fetchone()
        return _existing_from_row(row)

    def find_by_signature(
        self,
        expense_date: str | None,
        vendor: str | None,
        amount_usd: Decimal | int | float | str | None,
    ) -> ExistingReceipt | None:
        self.initialize()
        amount = format_usd(amount_usd)
        normalized = normalize_vendor(vendor)
        if not expense_date or not normalized or not amount:
            return None
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT gmail_message_id, file_hash, date, normalized_vendor, amount_usd, status
                FROM processed_receipts
                WHERE date = ? AND normalized_vendor = ? AND amount_usd = ?
                ORDER BY id ASC
                LIMIT 1
                """,
                (expense_date, normalized, amount),
            ).fetchone()
        return _existing_from_row(row)

    def records_for_month(self, month: str) -> list[dict[str, Any]]:
        self.initialize()
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM processed_receipts
                WHERE substr(date, 1, 7) = ?
                ORDER BY date ASC, id ASC
                """,
                (month,),
            ).fetchall()
        return [_row_to_dict(row) for row in rows]

    def count_sheet_rows_for_month(self, month: str) -> int:
        self.initialize()
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS count
                FROM processed_receipts
                WHERE sheet_expense_id LIKE ?
                """,
                (f"EXP-{month}-%",),
            ).fetchone()
        return int(row["count"]) if row else 0

    def all_records(self) -> list[dict[str, Any]]:
        self.initialize()
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM processed_receipts ORDER BY date, id"
            ).fetchall()
        return [_row_to_dict(row) for row in rows]


def _existing_from_row(row: sqlite3.Row | None) -> ExistingReceipt | None:
    if row is None:
        return None
    return ExistingReceipt(
        gmail_message_id=row["gmail_message_id"],
        file_hash=row["file_hash"],
        date=row["date"],
        normalized_vendor=row["normalized_vendor"],
        amount_usd=to_decimal(row["amount_usd"]),
        status=row["status"],
    )


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    if data.get("raw_ai_json"):
        with suppress(json.JSONDecodeError):
            data["raw_ai_json"] = json.loads(data["raw_ai_json"])
    return data
