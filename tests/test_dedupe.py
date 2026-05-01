from decimal import Decimal

from ranom_ledger.core.dedupe import check_duplicate
from ranom_ledger.db.models import ExistingReceipt


class FakeLookup:
    def __init__(self) -> None:
        self.primary: ExistingReceipt | None = None
        self.secondary: ExistingReceipt | None = None

    def find_by_message_file(self, gmail_message_id: str, file_hash: str) -> ExistingReceipt | None:
        return self.primary

    def find_by_signature(
        self,
        expense_date: str | None,
        vendor: str | None,
        amount_usd: Decimal | int | float | str | None,
    ) -> ExistingReceipt | None:
        return self.secondary


def test_same_gmail_message_id_and_file_hash_is_duplicate() -> None:
    lookup = FakeLookup()
    lookup.primary = ExistingReceipt(
        "msg-1", "hash-1", "2026-04-05", "TAXBANDITS", Decimal("19.95"), "Approved"
    )
    result = check_duplicate(lookup, "msg-1", "hash-1")
    assert result.is_duplicate is True
    assert result.is_suspect is False
    assert result.reason == "same_gmail_message_id_and_file_hash"


def test_same_date_vendor_amount_is_duplicate_suspect() -> None:
    lookup = FakeLookup()
    lookup.secondary = ExistingReceipt(
        "msg-1", "hash-1", "2026-04-05", "TAXBANDITS", Decimal("19.95"), "Approved"
    )
    result = check_duplicate(
        lookup, "msg-2", "hash-2", "2026-04-05", "TaxBandits", Decimal("19.95")
    )
    assert result.is_duplicate is True
    assert result.is_suspect is True
    assert result.reason == "same_date_vendor_amount"
