from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from ranom_ledger.db.models import ExistingReceipt


class ReceiptLookup(Protocol):
    def find_by_message_file(
        self, gmail_message_id: str, file_hash: str
    ) -> ExistingReceipt | None: ...

    def find_by_signature(
        self,
        expense_date: str | None,
        vendor: str | None,
        amount_usd: Decimal | int | float | str | None,
    ) -> ExistingReceipt | None: ...


@dataclass(frozen=True)
class DeduplicationResult:
    is_duplicate: bool
    is_suspect: bool
    reason: str | None = None
    existing: ExistingReceipt | None = None


def check_duplicate(
    lookup: ReceiptLookup,
    gmail_message_id: str,
    file_hash: str,
    expense_date: str | None = None,
    vendor: str | None = None,
    amount_usd: Decimal | int | float | str | None = None,
) -> DeduplicationResult:
    primary = lookup.find_by_message_file(gmail_message_id, file_hash)
    if primary:
        return DeduplicationResult(
            is_duplicate=True,
            is_suspect=False,
            reason="same_gmail_message_id_and_file_hash",
            existing=primary,
        )

    secondary = lookup.find_by_signature(expense_date, vendor, amount_usd)
    if secondary:
        return DeduplicationResult(
            is_duplicate=True,
            is_suspect=True,
            reason="same_date_vendor_amount",
            existing=secondary,
        )

    return DeduplicationResult(is_duplicate=False, is_suspect=False)
