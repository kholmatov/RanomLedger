from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from ranom_ledger.ai.extractor import ExtractionSource, ReceiptExtractor
from ranom_ledger.ai.schemas import ReceiptExtraction
from ranom_ledger.config import Settings
from ranom_ledger.core.categorizer import categorize_vendor
from ranom_ledger.core.dedupe import check_duplicate
from ranom_ledger.core.filenames import receipt_filename, receipt_month_folder
from ranom_ledger.core.validators import (
    STATUS_DUPLICATE,
    STATUS_FAILED,
    STATUS_MISSING_RECEIPT,
    STATUS_NEEDS_REVIEW,
    validate_expense_for_status,
)
from ranom_ledger.db.models import ProcessedReceiptRecord
from ranom_ledger.google.drive_client import DriveUploadResult
from ranom_ledger.google.gmail_client import GmailAttachment, GmailMessage
from ranom_ledger.google.sheets_client import (
    ExpenseSheetRow,
    count_existing_expenses_for_month,
    next_expense_id,
)
from ranom_ledger.utils.dates import month_key, parse_date, utc_now_iso
from ranom_ledger.utils.files import (
    extension_from_filename,
    extract_pdf_text,
    sha256_text,
)
from ranom_ledger.utils.money import to_decimal

LOGGER = logging.getLogger(__name__)


class GmailClientProtocol(Protocol):
    def ensure_labels(self, label_names: list[str]) -> dict[str, str]: ...

    def search_receipts(self, query: str, limit: int | None = None) -> list[str]: ...

    def get_message(self, message_id: str) -> GmailMessage: ...

    def add_labels(self, message_id: str, label_names: list[str]) -> None: ...


class DriveClientProtocol(Protocol):
    def ensure_receipt_folder(self, base_path: str, month_path: str) -> str: ...

    def upload_bytes(
        self,
        content: bytes,
        filename: str,
        folder_id: str,
        mime_type: str | None = None,
    ) -> DriveUploadResult: ...


class SheetsClientProtocol(Protocol):
    def read_rows(self) -> list[dict[str, str]]: ...

    def append_expense_row(self, row: ExpenseSheetRow) -> None: ...


class ReceiptStoreProtocol(Protocol):
    def initialize(self) -> None: ...

    def insert_processed_receipt(self, record: ProcessedReceiptRecord) -> bool: ...

    def find_by_message_file(self, gmail_message_id: str, file_hash: str): ...

    def find_by_signature(self, expense_date: str | None, vendor: str | None, amount_usd): ...

    def count_sheet_rows_for_month(self, month: str) -> int: ...


@dataclass(frozen=True)
class ReceiptEvidence:
    filename: str
    mime_type: str
    content: bytes
    file_hash: str
    extraction_text: str
    source_kind: str


@dataclass(frozen=True)
class ProcessingResult:
    gmail_message_id: str
    status: str
    vendor: str | None
    amount_usd: Decimal | None
    expense_id: str | None
    drive_filename: str | None
    drive_file_id: str | None
    dry_run: bool
    actions: list[str]


class ReceiptProcessor:
    def __init__(
        self,
        settings: Settings,
        gmail_client: GmailClientProtocol,
        store: ReceiptStoreProtocol,
        extractor: ReceiptExtractor,
        drive_client: DriveClientProtocol | None = None,
        sheets_client: SheetsClientProtocol | None = None,
    ) -> None:
        self.settings = settings
        self.gmail_client = gmail_client
        self.drive_client = drive_client
        self.sheets_client = sheets_client
        self.store = store
        self.extractor = extractor

    def process(self, limit: int | None = None, dry_run: bool = False) -> list[ProcessingResult]:
        self.store.initialize()
        if not dry_run:
            self.gmail_client.ensure_labels(self.settings.gmail_required_labels)
        message_ids = self.gmail_client.search_receipts(
            self.settings.gmail_search_query, limit=limit
        )
        results: list[ProcessingResult] = []
        for message_id in message_ids:
            try:
                results.extend(self.process_message(message_id, dry_run=dry_run))
            except Exception:
                LOGGER.exception("Failed to process Gmail message %s", message_id)
                if not dry_run:
                    self.gmail_client.add_labels(
                        message_id,
                        [
                            self.settings.gmail_needs_review_label,
                            self.settings.gmail_processed_label,
                        ],
                    )
        return results

    def process_message(self, message_id: str, dry_run: bool = False) -> list[ProcessingResult]:
        message = self.gmail_client.get_message(message_id)
        evidence_items = self._evidence_from_message(message)
        if not evidence_items:
            result = self._record_missing_receipt(message, dry_run=dry_run)
            self._apply_message_labels(message.message_id, [result], dry_run=dry_run)
            return [result]

        results = [
            self._process_evidence(message, evidence, dry_run=dry_run)
            for evidence in evidence_items
        ]
        self._apply_message_labels(message.message_id, results, dry_run=dry_run)
        return results

    def _process_evidence(
        self, message: GmailMessage, evidence: ReceiptEvidence, dry_run: bool
    ) -> ProcessingResult:
        actions: list[str] = []
        primary_duplicate = check_duplicate(
            self.store,
            gmail_message_id=message.message_id,
            file_hash=evidence.file_hash,
        )
        if primary_duplicate.is_duplicate:
            actions.append(f"duplicate: {primary_duplicate.reason}")
            return ProcessingResult(
                gmail_message_id=message.message_id,
                status=STATUS_DUPLICATE,
                vendor=None,
                amount_usd=None,
                expense_id=None,
                drive_filename=None,
                drive_file_id=None,
                dry_run=dry_run,
                actions=actions,
            )

        extraction, extraction_failed = self._extract(evidence)
        category = categorize_vendor(
            extraction.vendor,
            ai_category_guess=extraction.category_guess,
            confidence=extraction.confidence,
            confidence_threshold=self.settings.confidence_threshold,
        )
        validation = validate_expense_for_status(
            extraction.date,
            extraction.vendor,
            extraction.amount_usd,
            extraction.confidence,
            confidence_threshold=self.settings.confidence_threshold,
            category_needs_review=category.needs_review,
        )
        status = STATUS_FAILED if extraction_failed else validation.status
        amount = to_decimal(extraction.amount_usd)

        duplicate = check_duplicate(
            self.store,
            gmail_message_id=message.message_id,
            file_hash=evidence.file_hash,
            expense_date=extraction.date,
            vendor=extraction.vendor,
            amount_usd=amount,
        )
        if duplicate.is_duplicate:
            status = STATUS_DUPLICATE
            actions.append(f"duplicate: {duplicate.reason}")

        drive_file_id: str | None = None
        receipt_link: str | None = None
        drive_filename: str | None = None
        expense_id: str | None = None

        if status != STATUS_DUPLICATE:
            fallback_date = _fallback_expense_date(extraction.date, message.date)
            drive_filename = receipt_filename(
                fallback_date,
                extraction.vendor,
                amount or Decimal("0.00"),
                extension_from_filename(evidence.filename),
            )
            if dry_run:
                actions.append(f"would upload Drive file {drive_filename}")
            else:
                self._require_drive_client()
                folder_id = self.drive_client.ensure_receipt_folder(  # type: ignore[union-attr]
                    self.settings.google_drive_base_folder,
                    receipt_month_folder(fallback_date),
                )
                uploaded = self.drive_client.upload_bytes(  # type: ignore[union-attr]
                    evidence.content,
                    drive_filename,
                    folder_id,
                    evidence.mime_type,
                )
                drive_file_id = uploaded.file_id
                receipt_link = uploaded.web_view_link
                actions.append(f"uploaded Drive file {drive_filename}")

            expense_month = month_key(extraction.date) or month_key(fallback_date)
            expense_id = self._next_expense_id(expense_month or fallback_date[:7], dry_run=dry_run)
            sheet_row = ExpenseSheetRow(
                expense_id=expense_id,
                date=extraction.date,
                month=month_key(extraction.date),
                vendor=extraction.vendor,
                description=extraction.description,
                amount_usd=amount,
                tax=extraction.tax_usd,
                currency=extraction.currency or "USD",
                paid_with=self.settings.default_paid_with,
                founder_loan=self.settings.default_founder_loan,
                category=category.category,
                business_purpose=extraction.business_purpose,
                notes=_join_notes(extraction.notes, validation.reasons),
                receipt_link=receipt_link,
                status=status,
                source_email=self.settings.gmail_account,
                gmail_message_id=message.message_id,
                gmail_thread_id=message.thread_id,
                drive_file_id=drive_file_id,
                file_hash=evidence.file_hash,
                confidence=extraction.confidence,
                processed_at=utc_now_iso(),
            )
            if dry_run:
                actions.append(f"would append sheet row {expense_id}")
            else:
                self._require_sheets_client()
                self.sheets_client.append_expense_row(sheet_row)  # type: ignore[union-attr]
                actions.append(f"appended sheet row {expense_id}")

        raw_ai_json = extraction.model_dump()
        raw_ai_json.update(
            {
                "final_category": category.category,
                "category_source": category.source,
                "validation_reasons": validation.reasons,
                "paid_with": self.settings.default_paid_with,
                "founder_loan": self.settings.default_founder_loan,
            }
        )
        if duplicate.reason:
            raw_ai_json["duplicate_reason"] = duplicate.reason

        if not dry_run:
            inserted = self.store.insert_processed_receipt(
                ProcessedReceiptRecord(
                    gmail_message_id=message.message_id,
                    gmail_thread_id=message.thread_id,
                    source_email=self.settings.gmail_account,
                    attachment_filename=evidence.filename,
                    file_hash=evidence.file_hash,
                    vendor=extraction.vendor,
                    date=extraction.date,
                    amount_usd=amount,
                    drive_file_id=drive_file_id,
                    sheet_expense_id=expense_id,
                    status=status,
                    processed_at=utc_now_iso(),
                    raw_ai_json=json.dumps(raw_ai_json, sort_keys=True),
                )
            )
            if not inserted:
                LOGGER.info(
                    "Record already exists for message %s / %s",
                    message.message_id,
                    evidence.file_hash,
                )
        else:
            actions.append("would insert SQLite processing record")

        return ProcessingResult(
            gmail_message_id=message.message_id,
            status=status,
            vendor=extraction.vendor,
            amount_usd=amount,
            expense_id=expense_id,
            drive_filename=drive_filename,
            drive_file_id=drive_file_id,
            dry_run=dry_run,
            actions=actions,
        )

    def _extract(self, evidence: ReceiptEvidence) -> tuple[ReceiptExtraction, bool]:
        try:
            extraction = self.extractor.extract(
                ExtractionSource(
                    text=evidence.extraction_text,
                    filename=evidence.filename,
                    mime_type=evidence.mime_type,
                    content=evidence.content if evidence.mime_type.startswith("image/") else None,
                )
            )
            return extraction, False
        except Exception as exc:
            LOGGER.exception("AI extraction failed for %s", evidence.filename)
            return (
                ReceiptExtraction(
                    date=None,
                    vendor=None,
                    description=None,
                    amount_usd=None,
                    tax_usd=None,
                    currency="USD",
                    receipt_number=None,
                    payment_method=None,
                    last4=None,
                    category_guess=None,
                    business_purpose=None,
                    notes=f"AI extraction failed: {exc.__class__.__name__}",
                    confidence=0,
                ),
                True,
            )

    def _evidence_from_message(self, message: GmailMessage) -> list[ReceiptEvidence]:
        if message.attachments:
            return [
                self._evidence_from_attachment(attachment) for attachment in message.attachments
            ]

        if message.plain_text_body:
            content = message.plain_text_body.encode("utf-8")
            return [
                ReceiptEvidence(
                    filename=f"{message.message_id}-email-body.txt",
                    mime_type="text/plain",
                    content=content,
                    file_hash=sha256_text(message.plain_text_body),
                    extraction_text=message.plain_text_body,
                    source_kind="email_text",
                )
            ]

        if message.html_body:
            content = message.html_body.encode("utf-8")
            return [
                ReceiptEvidence(
                    filename=f"{message.message_id}-email-body.html",
                    mime_type="text/html",
                    content=content,
                    file_hash=sha256_text(message.html_body),
                    extraction_text=message.body_text,
                    source_kind="email_html",
                )
            ]

        return []

    def _evidence_from_attachment(self, attachment: GmailAttachment) -> ReceiptEvidence:
        extraction_text = ""
        if attachment.mime_type == "application/pdf" or attachment.filename.lower().endswith(
            ".pdf"
        ):
            try:
                extraction_text = extract_pdf_text(attachment.content)
            except Exception:
                LOGGER.exception("Could not extract PDF text from %s", attachment.filename)
                extraction_text = ""
        if not extraction_text:
            extraction_text = f"Receipt attachment filename: {attachment.filename}"
        return ReceiptEvidence(
            filename=attachment.filename,
            mime_type=attachment.mime_type,
            content=attachment.content,
            file_hash=attachment.file_hash,
            extraction_text=extraction_text,
            source_kind="attachment",
        )

    def _record_missing_receipt(self, message: GmailMessage, dry_run: bool) -> ProcessingResult:
        file_hash = sha256_text(f"missing-receipt:{message.message_id}")
        if not dry_run:
            self.store.insert_processed_receipt(
                ProcessedReceiptRecord(
                    gmail_message_id=message.message_id,
                    gmail_thread_id=message.thread_id,
                    source_email=self.settings.gmail_account,
                    attachment_filename=None,
                    file_hash=file_hash,
                    vendor=None,
                    date=_fallback_expense_date(None, message.date),
                    amount_usd=None,
                    drive_file_id=None,
                    sheet_expense_id=None,
                    status=STATUS_MISSING_RECEIPT,
                    processed_at=utc_now_iso(),
                    raw_ai_json=json.dumps({"validation_reasons": ["missing_receipt"]}),
                )
            )
        return ProcessingResult(
            gmail_message_id=message.message_id,
            status=STATUS_MISSING_RECEIPT,
            vendor=None,
            amount_usd=None,
            expense_id=None,
            drive_filename=None,
            drive_file_id=None,
            dry_run=dry_run,
            actions=["no receipt attachment or body found"],
        )

    def _apply_message_labels(
        self, message_id: str, results: list[ProcessingResult], dry_run: bool
    ) -> None:
        if dry_run:
            return
        labels = [self.settings.gmail_processed_label]
        if any(
            result.status in {STATUS_NEEDS_REVIEW, STATUS_FAILED, STATUS_MISSING_RECEIPT}
            for result in results
        ):
            labels.append(self.settings.gmail_needs_review_label)
        if any(result.status == STATUS_DUPLICATE for result in results):
            labels.append(self.settings.gmail_duplicate_label)
        self.gmail_client.add_labels(message_id, labels)

    def _next_expense_id(self, month: str, dry_run: bool) -> str:
        if self.sheets_client:
            try:
                existing_rows = self.sheets_client.read_rows()
                existing_count = count_existing_expenses_for_month(existing_rows, month)
                return next_expense_id(month, existing_count)
            except Exception:
                if not dry_run:
                    raise
                LOGGER.info(
                    "Could not read sheet rows during dry-run; falling back to SQLite count"
                )
        return next_expense_id(month, self.store.count_sheet_rows_for_month(month))

    def _require_drive_client(self) -> None:
        if not self.drive_client:
            raise RuntimeError("Drive client is required when dry_run is false")

    def _require_sheets_client(self) -> None:
        if not self.sheets_client:
            raise RuntimeError("Sheets client is required when dry_run is false")


def _fallback_expense_date(extracted_date: str | None, email_date: datetime | None) -> str:
    parsed = parse_date(extracted_date)
    if parsed:
        return parsed.isoformat()
    if email_date:
        return email_date.date().isoformat()
    return date.today().isoformat()


def _join_notes(notes: str | None, reasons: list[str]) -> str | None:
    chunks = [note for note in [notes] if note]
    if reasons:
        chunks.append("Validation: " + ", ".join(reasons))
    return " | ".join(chunks) if chunks else None
