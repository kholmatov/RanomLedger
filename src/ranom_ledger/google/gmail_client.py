from __future__ import annotations

import base64
import logging
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

from ranom_ledger.utils.files import is_supported_receipt_attachment, sha256_bytes
from ranom_ledger.utils.text import html_to_text

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class GmailAttachment:
    filename: str
    mime_type: str
    content: bytes
    file_hash: str


@dataclass(frozen=True)
class GmailMessage:
    message_id: str
    thread_id: str | None
    sender: str | None
    subject: str | None
    date: datetime | None
    plain_text_body: str | None
    html_body: str | None
    attachments: list[GmailAttachment]

    @property
    def body_text(self) -> str:
        if self.plain_text_body:
            return self.plain_text_body.strip()
        return html_to_text(self.html_body)


class GmailClient:
    def __init__(self, service: Any, user_id: str = "me") -> None:
        self.service = service
        self.user_id = user_id
        self._label_name_to_id: dict[str, str] | None = None

    def ensure_labels(self, label_names: list[str]) -> dict[str, str]:
        existing = self._labels()
        for label_name in label_names:
            if label_name not in existing:
                LOGGER.info("Creating Gmail label: %s", label_name)
                created = (
                    self.service.users()
                    .labels()
                    .create(
                        userId=self.user_id,
                        body={
                            "name": label_name,
                            "labelListVisibility": "labelShow",
                            "messageListVisibility": "show",
                        },
                    )
                    .execute()
                )
                existing[label_name] = created["id"]
        self._label_name_to_id = existing
        return existing

    def search_receipts(self, query: str, limit: int | None = None) -> list[str]:
        message_ids: list[str] = []
        page_token: str | None = None
        while True:
            max_results = min(100, limit - len(message_ids)) if limit else 100
            response = (
                self.service.users()
                .messages()
                .list(userId=self.user_id, q=query, maxResults=max_results, pageToken=page_token)
                .execute()
            )
            message_ids.extend(message["id"] for message in response.get("messages", []))
            if limit and len(message_ids) >= limit:
                return message_ids[:limit]
            page_token = response.get("nextPageToken")
            if not page_token:
                return message_ids

    def get_message(self, message_id: str) -> GmailMessage:
        message = (
            self.service.users()
            .messages()
            .get(userId=self.user_id, id=message_id, format="full")
            .execute()
        )
        payload = message.get("payload", {})
        headers = _headers(payload)
        parts = list(_walk_parts(payload))
        plain_text = _first_body(parts, "text/plain")
        html = _first_body(parts, "text/html")
        attachments = self._attachments_from_parts(message_id, parts)
        return GmailMessage(
            message_id=message["id"],
            thread_id=message.get("threadId"),
            sender=headers.get("from"),
            subject=headers.get("subject"),
            date=_parse_email_date(headers.get("date")),
            plain_text_body=plain_text,
            html_body=html,
            attachments=attachments,
        )

    def add_labels(self, message_id: str, label_names: list[str]) -> None:
        if not label_names:
            return
        labels = self._labels()
        missing = [label for label in label_names if label not in labels]
        if missing:
            self.ensure_labels(missing)
            labels = self._labels()
        label_ids = [labels[label_name] for label_name in label_names]
        (
            self.service.users()
            .messages()
            .modify(userId=self.user_id, id=message_id, body={"addLabelIds": label_ids})
            .execute()
        )

    def _labels(self) -> dict[str, str]:
        if self._label_name_to_id is not None:
            return self._label_name_to_id
        response = self.service.users().labels().list(userId=self.user_id).execute()
        self._label_name_to_id = {
            label["name"]: label["id"] for label in response.get("labels", [])
        }
        return self._label_name_to_id

    def _attachments_from_parts(
        self, message_id: str, parts: list[dict[str, Any]]
    ) -> list[GmailAttachment]:
        attachments: list[GmailAttachment] = []
        for part in parts:
            filename = part.get("filename") or ""
            mime_type = part.get("mimeType") or "application/octet-stream"
            if not filename or not is_supported_receipt_attachment(filename, mime_type):
                continue
            body = part.get("body", {})
            attachment_id = body.get("attachmentId")
            data = body.get("data")
            if attachment_id:
                response = (
                    self.service.users()
                    .messages()
                    .attachments()
                    .get(userId=self.user_id, messageId=message_id, id=attachment_id)
                    .execute()
                )
                data = response.get("data")
            if not data:
                continue
            content = _urlsafe_b64decode(data)
            attachments.append(
                GmailAttachment(
                    filename=filename,
                    mime_type=mime_type,
                    content=content,
                    file_hash=sha256_bytes(content),
                )
            )
        return attachments


def _headers(payload: dict[str, Any]) -> dict[str, str]:
    return {
        header["name"].lower(): header.get("value", "") for header in payload.get("headers", [])
    }


def _walk_parts(part: dict[str, Any]) -> list[dict[str, Any]]:
    parts = [part]
    for child in part.get("parts", []) or []:
        parts.extend(_walk_parts(child))
    return parts


def _first_body(parts: list[dict[str, Any]], mime_type: str) -> str | None:
    for part in parts:
        if part.get("mimeType") != mime_type:
            continue
        data = part.get("body", {}).get("data")
        if data:
            return _urlsafe_b64decode(data).decode("utf-8", errors="replace")
    return None


def _urlsafe_b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def _parse_email_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
