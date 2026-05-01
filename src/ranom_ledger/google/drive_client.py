from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from typing import Any

from googleapiclient.http import MediaIoBaseUpload

from ranom_ledger.utils.files import mime_type_for_filename

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class DriveUploadResult:
    file_id: str
    web_view_link: str | None


class DriveClient:
    def __init__(self, service: Any) -> None:
        self.service = service

    def ensure_receipt_folder(self, base_path: str, month_path: str) -> str:
        parent_id: str | None = None
        for folder_name in [*base_path.split("/"), *month_path.split("/")]:
            clean_name = folder_name.strip()
            if not clean_name:
                continue
            parent_id = self._find_or_create_folder(clean_name, parent_id)
        if not parent_id:
            raise ValueError("Drive receipt folder path cannot be empty")
        return parent_id

    def upload_bytes(
        self,
        content: bytes,
        filename: str,
        folder_id: str,
        mime_type: str | None = None,
    ) -> DriveUploadResult:
        media = MediaIoBaseUpload(
            io.BytesIO(content),
            mimetype=mime_type or mime_type_for_filename(filename),
            resumable=False,
        )
        file_metadata = {"name": filename, "parents": [folder_id]}
        response = (
            self.service.files()
            .create(
                body=file_metadata,
                media_body=media,
                fields="id, webViewLink",
                supportsAllDrives=True,
            )
            .execute()
        )
        return DriveUploadResult(
            file_id=response["id"],
            web_view_link=response.get("webViewLink")
            or f"https://drive.google.com/file/d/{response['id']}/view",
        )

    def _find_or_create_folder(self, name: str, parent_id: str | None) -> str:
        found = self._find_folder(name, parent_id)
        if found:
            return found
        LOGGER.info("Creating Drive folder: %s", name)
        metadata: dict[str, Any] = {
            "name": name,
            "mimeType": "application/vnd.google-apps.folder",
        }
        if parent_id:
            metadata["parents"] = [parent_id]
        response = (
            self.service.files()
            .create(body=metadata, fields="id", supportsAllDrives=True)
            .execute()
        )
        return response["id"]

    def _find_folder(self, name: str, parent_id: str | None) -> str | None:
        escaped_name = name.replace("'", "\\'")
        query_parts = [
            f"name = '{escaped_name}'",
            "mimeType = 'application/vnd.google-apps.folder'",
            "trashed = false",
        ]
        if parent_id:
            query_parts.append(f"'{parent_id}' in parents")
        else:
            query_parts.append("'root' in parents")
        response = (
            self.service.files()
            .list(
                q=" and ".join(query_parts),
                fields="files(id, name)",
                pageSize=10,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
        files = response.get("files", [])
        return files[0]["id"] if files else None
