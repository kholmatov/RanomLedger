from __future__ import annotations

import re
from dataclasses import dataclass

VENDOR_CATEGORY_RULES: dict[str, str] = {
    "AWS": "Server",
    "AMAZON WEB SERVICES": "Server",
    "FLY.IO": "Server",
    "GOOGLE WORKSPACE": "Tools",
    "GOOGLE": "Tools",
    "OPENAI": "Tools",
    "ANTHROPIC": "Tools",
    "CLAUDE": "Tools",
    "VAPI": "SaaS",
    "VAPI.AI": "SaaS",
    "TWILIO": "Phone Number",
    "TELLO": "Phone Number",
    "IPOSTAL1": "Legal",
    "PROOF": "Legal",
    "NOTARIZE": "Legal",
    "TAXBANDITS": "Legal & Accounting",
    "STATE OF DELAWARE": "State Taxes & Fees",
    "DELAWARE DIVISION OF CORPORATIONS": "State Taxes & Fees",
    "FRONTIER AIRLINES": "Business Travel",
    "AMERICAN AIRLINES": "Business Travel",
    "DELTA": "Business Travel",
    "UNITED AIRLINES": "Business Travel",
    "UBER": "Business Travel",
    "LYFT": "Business Travel",
}


@dataclass(frozen=True)
class CategoryResult:
    category: str
    source: str
    needs_review: bool


def normalize_vendor(value: str | None) -> str:
    text = (value or "").upper()
    text = text.replace("&", " AND ")
    text = re.sub(r"[^A-Z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def categorize_vendor(
    vendor: str | None,
    ai_category_guess: str | None = None,
    confidence: float | None = None,
    confidence_threshold: float = 0.80,
) -> CategoryResult:
    normalized = normalize_vendor(vendor)
    for rule_vendor, category in VENDOR_CATEGORY_RULES.items():
        if normalize_vendor(rule_vendor) in normalized or normalized in normalize_vendor(
            rule_vendor
        ):
            return CategoryResult(category=category, source="vendor_rule", needs_review=False)

    if ai_category_guess and confidence is not None and confidence >= confidence_threshold:
        return CategoryResult(category=ai_category_guess, source="ai_guess", needs_review=False)

    return CategoryResult(category="Other", source="fallback", needs_review=True)


def vendor_mapping_lines() -> list[str]:
    return [f"{vendor} -> {category}" for vendor, category in VENDOR_CATEGORY_RULES.items()]
