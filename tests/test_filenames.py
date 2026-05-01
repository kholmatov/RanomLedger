from ranom_ledger.core.filenames import receipt_filename, receipt_month_folder
from ranom_ledger.google.sheets_client import next_expense_id


def test_receipt_filename_generation() -> None:
    assert (
        receipt_filename(
            expense_date="2026-04-05",
            vendor="TaxBandits",
            amount=19.95,
            extension="pdf",
        )
        == "2026-04-05-TAXBANDITS-19.95-Receipt.pdf"
    )


def test_month_folder_generation() -> None:
    assert receipt_month_folder("2026-04-05") == "2026/04-April/Receipts"


def test_expense_id_generation() -> None:
    assert next_expense_id("2025-11", 12) == "EXP-2025-11-013"
