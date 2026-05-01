from __future__ import annotations

import logging
import re

CARD_NUMBER_PATTERN = re.compile(r"\b(?:\d[ -]?){12,19}\b")


class RedactingFilter(logging.Filter):
    """Redact possible payment card numbers while preserving visible last4."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = CARD_NUMBER_PATTERN.sub(_redact_card_candidate, message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def _redact_card_candidate(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    if len(digits) < 12:
        return match.group(0)
    return f"[REDACTED_CARD_LAST4_{digits[-4:]}]"


def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger().addFilter(RedactingFilter())
