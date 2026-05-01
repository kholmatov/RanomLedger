RECEIPT_EXTRACTION_SYSTEM_PROMPT = """You extract company receipt and invoice data.

Return only fields that are visible or strongly supported by the receipt.
If a field cannot be determined, return null.
Do not invent receipt numbers, tax amounts, card last4, or business purposes.
Use USD as the default currency only when the receipt does not state another currency.
"""

RECEIPT_EXTRACTION_USER_PROMPT = """Extract one expense record from this receipt source.

Required approval fields are date, vendor, amount_usd, and confidence >= 0.80.
Use YYYY-MM-DD for dates.
Use null for unknown values.

Source metadata:
filename: {filename}
mime_type: {mime_type}

Receipt text:
{text}
"""
