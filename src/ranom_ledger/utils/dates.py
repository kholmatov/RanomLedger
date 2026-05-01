from __future__ import annotations

import calendar
from datetime import date, datetime, timezone

DATE_FORMAT = "%Y-%m-%d"


def parse_date(value: str | date | datetime | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = value.strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def month_key(value: str | date | datetime | None) -> str | None:
    parsed = parse_date(value)
    if not parsed:
        return None
    return parsed.strftime("%Y-%m")


def month_folder(value: str | date | datetime) -> str:
    parsed = parse_date(value)
    if not parsed:
        raise ValueError("Valid date is required for a month folder")
    month_name = calendar.month_name[parsed.month]
    return f"{parsed.year}/{parsed.month:02d}-{month_name}/Receipts"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
