from __future__ import annotations

import base64
import hashlib
import io
import mimetypes
from pathlib import Path

from pypdf import PdfReader

SUPPORTED_ATTACHMENT_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
}


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_text(content: str) -> str:
    return sha256_bytes(content.encode("utf-8"))


def extension_from_filename(filename: str, default: str = "bin") -> str:
    suffix = Path(filename).suffix.lower().lstrip(".")
    return suffix or default


def mime_type_for_filename(filename: str) -> str:
    return mimetypes.guess_type(filename)[0] or "application/octet-stream"


def is_supported_receipt_attachment(filename: str, mime_type: str | None) -> bool:
    ext = extension_from_filename(filename)
    if mime_type and mime_type.lower() in SUPPORTED_ATTACHMENT_MIME_TYPES:
        return True
    return ext in {"pdf", "jpg", "jpeg", "png", "webp", "heic", "heif"}


def data_url(content: bytes, mime_type: str) -> str:
    encoded = base64.b64encode(content).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def extract_pdf_text(content: bytes, max_pages: int = 8) -> str:
    reader = PdfReader(io.BytesIO(content))
    chunks: list[str] = []
    for page in reader.pages[:max_pages]:
        page_text = page.extract_text() or ""
        if page_text.strip():
            chunks.append(page_text.strip())
    return "\n\n".join(chunks)
