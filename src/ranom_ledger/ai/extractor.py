from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

from openai import OpenAI

from ranom_ledger.ai.prompts import RECEIPT_EXTRACTION_SYSTEM_PROMPT, RECEIPT_EXTRACTION_USER_PROMPT
from ranom_ledger.ai.schemas import OPENAI_RECEIPT_JSON_SCHEMA, ReceiptExtraction
from ranom_ledger.utils.files import data_url


@dataclass(frozen=True)
class ExtractionSource:
    text: str
    filename: str | None = None
    mime_type: str | None = None
    content: bytes | None = None


class ReceiptExtractor(Protocol):
    def extract(self, source: ExtractionSource) -> ReceiptExtraction: ...


class OpenAIReceiptExtractor:
    def __init__(self, api_key: str, model: str) -> None:
        self.client = OpenAI(api_key=api_key)
        self.model = model

    def extract(self, source: ExtractionSource) -> ReceiptExtraction:
        user_text = RECEIPT_EXTRACTION_USER_PROMPT.format(
            filename=source.filename or "email-body",
            mime_type=source.mime_type or "text/plain",
            text=source.text[:24000],
        )
        content: list[dict[str, object]] | str
        if source.content and (source.mime_type or "").lower().startswith("image/"):
            content = [
                {"type": "text", "text": user_text},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": data_url(source.content, source.mime_type or "image/jpeg")
                    },
                },
            ]
        else:
            content = user_text

        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[
                {"role": "system", "content": RECEIPT_EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "receipt_extraction",
                    "strict": True,
                    "schema": OPENAI_RECEIPT_JSON_SCHEMA,
                },
            },
        )
        message = response.choices[0].message.content
        if not message:
            raise ValueError("OpenAI returned an empty extraction response")
        return ReceiptExtraction.model_validate(json.loads(message))


class StaticReceiptExtractor:
    """Test helper for integration tests that need deterministic extraction."""

    def __init__(self, extraction: ReceiptExtraction) -> None:
        self.extraction = extraction

    def extract(self, source: ExtractionSource) -> ReceiptExtraction:
        return self.extraction
