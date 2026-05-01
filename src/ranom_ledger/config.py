from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4.1-mini", alias="OPENAI_MODEL")
    google_credentials_file: Path = Field(
        default=Path("credentials.json"), alias="GOOGLE_CREDENTIALS_FILE"
    )
    google_token_file: Path = Field(default=Path("token.json"), alias="GOOGLE_TOKEN_FILE")
    gmail_account: str = Field(default="ranomvoice@gmail.com", alias="GMAIL_ACCOUNT")
    gmail_receipts_label: str = Field(default="Receipts", alias="GMAIL_RECEIPTS_LABEL")
    gmail_processed_label: str = Field(default="Processed", alias="GMAIL_PROCESSED_LABEL")
    gmail_needs_review_label: str = Field(default="Needs Review", alias="GMAIL_NEEDS_REVIEW_LABEL")
    gmail_duplicate_label: str = Field(default="Duplicate", alias="GMAIL_DUPLICATE_LABEL")
    gmail_ignored_label: str = Field(default="Ignored", alias="GMAIL_IGNORED_LABEL")
    google_drive_base_folder: str = Field(
        default="Ranom Inc/Accounting/Expenses", alias="GOOGLE_DRIVE_BASE_FOLDER"
    )
    google_sheet_id: str | None = Field(default=None, alias="GOOGLE_SHEET_ID")
    google_sheet_tab: str = Field(default="Expenses", alias="GOOGLE_SHEET_TAB")
    sqlite_path: Path = Field(default=Path("data/ranom_ledger.sqlite3"), alias="SQLITE_PATH")
    default_paid_with: str = Field(default="Personal card", alias="DEFAULT_PAID_WITH")
    default_founder_loan: str = Field(default="Yes", alias="DEFAULT_FOUNDER_LOAN")
    confidence_threshold: float = Field(default=0.80, alias="CONFIDENCE_THRESHOLD")

    @field_validator("confidence_threshold")
    @classmethod
    def validate_confidence_threshold(cls, value: float) -> float:
        if not 0 <= value <= 1:
            raise ValueError("CONFIDENCE_THRESHOLD must be between 0 and 1")
        return value

    @property
    def gmail_required_labels(self) -> list[str]:
        return [
            self.gmail_receipts_label,
            self.gmail_processed_label,
            self.gmail_needs_review_label,
            self.gmail_duplicate_label,
            self.gmail_ignored_label,
        ]

    @property
    def gmail_search_query(self) -> str:
        return f'label:"{self.gmail_receipts_label}" -label:"{self.gmail_processed_label}"'

    def missing_runtime_values(self) -> list[str]:
        missing: list[str] = []
        if not self.openai_api_key:
            missing.append("OPENAI_API_KEY")
        if not self.google_sheet_id:
            missing.append("GOOGLE_SHEET_ID")
        if not self.google_credentials_file.exists():
            missing.append("GOOGLE_CREDENTIALS_FILE")
        return missing


@lru_cache
def get_settings() -> Settings:
    return Settings()
