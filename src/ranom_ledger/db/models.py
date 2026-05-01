from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class ProcessedReceiptRecord:
    gmail_message_id: str
    gmail_thread_id: str | None
    source_email: str
    attachment_filename: str | None
    file_hash: str
    vendor: str | None
    date: str | None
    amount_usd: Decimal | None
    drive_file_id: str | None
    sheet_expense_id: str | None
    status: str
    processed_at: str
    raw_ai_json: str | None


@dataclass(frozen=True)
class ExistingReceipt:
    gmail_message_id: str
    file_hash: str
    date: str | None
    normalized_vendor: str | None
    amount_usd: Decimal | None
    status: str
