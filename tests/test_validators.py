from ranom_ledger.core.validators import (
    STATUS_APPROVED,
    STATUS_NEEDS_REVIEW,
    validate_expense_for_status,
)


def test_missing_amount_needs_review() -> None:
    result = validate_expense_for_status("2026-04-05", "TaxBandits", None, 0.90)
    assert result.status == STATUS_NEEDS_REVIEW
    assert "missing_amount" in result.reasons


def test_missing_date_needs_review() -> None:
    result = validate_expense_for_status(None, "TaxBandits", 19.95, 0.90)
    assert result.status == STATUS_NEEDS_REVIEW
    assert "missing_date" in result.reasons


def test_confidence_threshold() -> None:
    assert validate_expense_for_status("2026-04-05", "TaxBandits", 19.95, 0.79).status == (
        STATUS_NEEDS_REVIEW
    )
    assert validate_expense_for_status("2026-04-05", "TaxBandits", 19.95, 0.80).status == (
        STATUS_APPROVED
    )
