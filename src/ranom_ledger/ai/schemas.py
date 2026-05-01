from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ReceiptExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str | None = Field(
        default=None, description="Receipt or invoice date in YYYY-MM-DD format."
    )
    vendor: str | None = None
    description: str | None = None
    amount_usd: float | None = None
    tax_usd: float | None = None
    currency: str = "USD"
    receipt_number: str | None = None
    payment_method: str | None = None
    last4: str | None = None
    category_guess: str | None = None
    business_purpose: str | None = None
    notes: str | None = None
    confidence: float = Field(default=0.0, ge=0, le=1)


OPENAI_RECEIPT_JSON_SCHEMA: dict[str, object] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "date",
        "vendor",
        "description",
        "amount_usd",
        "tax_usd",
        "currency",
        "receipt_number",
        "payment_method",
        "last4",
        "category_guess",
        "business_purpose",
        "notes",
        "confidence",
    ],
    "properties": {
        "date": {
            "type": ["string", "null"],
            "description": "YYYY-MM-DD date visible on the receipt, or null.",
        },
        "vendor": {"type": ["string", "null"]},
        "description": {"type": ["string", "null"]},
        "amount_usd": {"type": ["number", "null"], "description": "Total paid amount in USD."},
        "tax_usd": {"type": ["number", "null"], "description": "Tax amount only if visible."},
        "currency": {"type": "string", "description": "Currency code, default USD."},
        "receipt_number": {"type": ["string", "null"]},
        "payment_method": {"type": ["string", "null"]},
        "last4": {"type": ["string", "null"], "description": "Payment card last4 only if visible."},
        "category_guess": {"type": ["string", "null"]},
        "business_purpose": {"type": ["string", "null"]},
        "notes": {"type": ["string", "null"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
}
