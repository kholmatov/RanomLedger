from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

from ranom_ledger.utils.dates import month_folder, parse_date
from ranom_ledger.utils.money import format_usd

UNSAFE_FILENAME_RE = re.compile(r"[^A-Z0-9-]+")
SEPARATOR_RE = re.compile(r"-+")


def vendor_slug(vendor: str | None) -> str:
    text = (vendor or "UNKNOWN-VENDOR").upper()
    text = text.replace("&", " AND ")
    text = re.sub(r"[\s_/]+", "-", text)
    text = UNSAFE_FILENAME_RE.sub("", text)
    text = SEPARATOR_RE.sub("-", text).strip("-")
    return text or "UNKNOWN-VENDOR"


def receipt_filename(
    expense_date: str | date | datetime,
    vendor: str | None,
    amount: Decimal | int | float | str | None,
    extension: str,
) -> str:
    parsed_date = parse_date(expense_date)
    if not parsed_date:
        raise ValueError("Valid date is required for receipt filename")
    clean_extension = extension.lower().lstrip(".") or "bin"
    amount_text = format_usd(amount) or "0.00"
    return f"{parsed_date:%Y-%m-%d}-{vendor_slug(vendor)}-{amount_text}-Receipt.{clean_extension}"


def receipt_month_folder(expense_date: str | date | datetime) -> str:
    return month_folder(expense_date)
