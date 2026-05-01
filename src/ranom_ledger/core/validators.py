from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ranom_ledger.utils.dates import parse_date
from ranom_ledger.utils.money import to_decimal

STATUS_APPROVED = "Approved"
STATUS_NEEDS_REVIEW = "Needs Review"
STATUS_DUPLICATE = "Duplicate"
STATUS_MISSING_RECEIPT = "Missing Receipt"
STATUS_FAILED = "Failed"


@dataclass(frozen=True)
class ValidationResult:
    status: str
    reasons: list[str]


def validate_expense_for_status(
    expense_date: str | None,
    vendor: str | None,
    amount_usd: Decimal | int | float | str | None,
    confidence: float | None,
    confidence_threshold: float = 0.80,
    category_needs_review: bool = False,
) -> ValidationResult:
    reasons: list[str] = []
    if not parse_date(expense_date):
        reasons.append("missing_date")
    if not vendor:
        reasons.append("missing_vendor")
    if to_decimal(amount_usd) is None:
        reasons.append("missing_amount")
    if confidence is None or confidence < confidence_threshold:
        reasons.append("low_confidence")
    if category_needs_review:
        reasons.append("category_needs_review")
    if reasons:
        return ValidationResult(status=STATUS_NEEDS_REVIEW, reasons=reasons)
    return ValidationResult(status=STATUS_APPROVED, reasons=[])


def is_approved_status(status: str) -> bool:
    return status == STATUS_APPROVED
