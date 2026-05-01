from __future__ import annotations

from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/spreadsheets",
]


class GoogleAuth:
    def __init__(
        self,
        credentials_file: Path | str,
        token_file: Path | str,
        scopes: list[str] | None = None,
    ) -> None:
        self.credentials_file = Path(credentials_file)
        self.token_file = Path(token_file)
        self.scopes = scopes or GOOGLE_SCOPES

    def credentials_exist(self) -> bool:
        return self.credentials_file.exists()

    def token_exists(self) -> bool:
        return self.token_file.exists()

    def load_credentials(self, allow_interactive: bool = True) -> Credentials:
        credentials: Credentials | None = None
        if self.token_file.exists():
            credentials = Credentials.from_authorized_user_file(str(self.token_file), self.scopes)

        if credentials and credentials.valid:
            return credentials

        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
            self._save_token(credentials)
            return credentials

        if not allow_interactive:
            raise FileNotFoundError("Google OAuth token is missing or invalid")

        if not self.credentials_file.exists():
            raise FileNotFoundError(
                f"Google OAuth credentials file not found: {self.credentials_file}"
            )

        flow = InstalledAppFlow.from_client_secrets_file(str(self.credentials_file), self.scopes)
        credentials = flow.run_local_server(port=0)
        self._save_token(credentials)
        return credentials

    def build_service(self, service_name: str, version: str, allow_interactive: bool = True) -> Any:
        credentials = self.load_credentials(allow_interactive=allow_interactive)
        return build(service_name, version, credentials=credentials, cache_discovery=False)

    def _save_token(self, credentials: Credentials) -> None:
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(credentials.to_json(), encoding="utf-8")
