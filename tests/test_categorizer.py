from ranom_ledger.core.categorizer import categorize_vendor


def test_vendor_categorization_rules() -> None:
    assert categorize_vendor("AWS").category == "Server"
    assert categorize_vendor("Fly.io").category == "Server"
    assert categorize_vendor("OpenAI").category == "Tools"
    assert categorize_vendor("TaxBandits").category == "Legal & Accounting"


def test_unknown_vendor_defaults_to_other() -> None:
    result = categorize_vendor("Unknown Vendor")
    assert result.category == "Other"
    assert result.needs_review is True
