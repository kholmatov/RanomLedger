from __future__ import annotations

import logging
from pathlib import Path

import typer

from ranom_ledger.ai.extractor import OpenAIReceiptExtractor
from ranom_ledger.config import Settings, get_settings
from ranom_ledger.core.categorizer import vendor_mapping_lines
from ranom_ledger.core.monthly_summary import (
    expenses_from_sheet_rows,
    expenses_from_sqlite_rows,
    render_summary,
    summarize_expenses,
)
from ranom_ledger.core.processor import ReceiptProcessor
from ranom_ledger.db.sqlite import SQLiteStore
from ranom_ledger.google.auth import GoogleAuth
from ranom_ledger.google.drive_client import DriveClient
from ranom_ledger.google.gmail_client import GmailClient
from ranom_ledger.google.sheets_client import SheetsClient
from ranom_ledger.logging_config import configure_logging

app = typer.Typer(help="RanomLedger private AI bookkeeping assistant.")
auth_app = typer.Typer(help="Google/OpenAI authentication checks.")
app.add_typer(auth_app, name="auth")


@app.callback()
def main(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging."),
) -> None:
    configure_logging(logging.DEBUG if verbose else logging.INFO)


@app.command("init")
def init_command() -> None:
    """Create local folders, SQLite DB, and validate required environment values."""

    settings = get_settings()
    for folder in [Path("data"), Path("downloads"), Path("logs")]:
        folder.mkdir(parents=True, exist_ok=True)
        typer.echo(f"created: {folder}")

    store = SQLiteStore(settings.sqlite_path)
    store.initialize()
    typer.echo(f"sqlite ready: {settings.sqlite_path}")

    if not Path(".env").exists():
        typer.echo("warning: .env not found; copy .env.example and fill in credentials")

    missing = settings.missing_runtime_values()
    if missing:
        typer.echo("missing runtime values: " + ", ".join(missing))
    else:
        typer.echo("configuration looks complete")


@auth_app.command("check")
def auth_check() -> None:
    """Verify Google OAuth credentials, API access, and OpenAI API key presence."""

    settings = get_settings()
    missing = settings.missing_runtime_values()
    if missing:
        for name in missing:
            typer.echo(f"missing: {name}")
        raise typer.Exit(1)

    auth = GoogleAuth(settings.google_credentials_file, settings.google_token_file)
    typer.echo("google credentials file: ok")

    gmail_service = auth.build_service("gmail", "v1")
    gmail_service.users().labels().list(userId="me").execute()
    typer.echo("gmail access: ok")

    drive_service = auth.build_service("drive", "v3")
    drive_service.files().list(pageSize=1, fields="files(id)", supportsAllDrives=True).execute()
    typer.echo("drive access: ok")

    sheets_service = auth.build_service("sheets", "v4")
    sheets_service.spreadsheets().values().get(
        spreadsheetId=settings.google_sheet_id,
        range=f"{settings.google_sheet_tab}!A1:A1",
    ).execute()
    typer.echo("sheets access: ok")

    typer.echo("openai api key: present")


@app.command("process")
def process_command(
    limit: int | None = typer.Option(
        None, "--limit", min=1, help="Maximum number of Gmail messages."
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Skip Drive uploads, Sheet appends, SQLite inserts, and Gmail label changes.",
    ),
) -> None:
    """Process receipt emails with label Receipts and without label Processed."""

    settings = get_settings()
    _validate_process_settings(settings, dry_run=dry_run)
    auth = GoogleAuth(settings.google_credentials_file, settings.google_token_file)

    gmail_client = GmailClient(auth.build_service("gmail", "v1"))
    drive_client = None if dry_run else DriveClient(auth.build_service("drive", "v3"))
    sheets_client = None
    if settings.google_sheet_id:
        sheets_client = SheetsClient(
            auth.build_service("sheets", "v4"),
            spreadsheet_id=settings.google_sheet_id,
            tab_name=settings.google_sheet_tab,
        )
    extractor = OpenAIReceiptExtractor(settings.openai_api_key or "", settings.openai_model)
    store = SQLiteStore(settings.sqlite_path)

    processor = ReceiptProcessor(
        settings=settings,
        gmail_client=gmail_client,
        drive_client=drive_client,
        sheets_client=sheets_client,
        store=store,
        extractor=extractor,
    )
    results = processor.process(limit=limit, dry_run=dry_run)
    if not results:
        typer.echo("No matching receipt emails found.")
        return
    for result in results:
        amount = f"{result.amount_usd:.2f}" if result.amount_usd is not None else ""
        typer.echo(
            f"{result.gmail_message_id}: {result.status} "
            f"{result.vendor or 'Unknown'} {amount} {result.expense_id or ''}".strip()
        )
        for action in result.actions:
            typer.echo(f"  - {action}")


@app.command("summary")
def summary_command(
    month: str = typer.Option(..., "--month", help="Month in YYYY-MM format."),
    output_format: str = typer.Option("text", "--format", help="text, markdown, or json."),
    source: str = typer.Option("sqlite", "--source", help="sqlite or sheets."),
) -> None:
    """Generate a monthly founder-loan expense summary."""

    settings = get_settings()
    if source not in {"sqlite", "sheets"}:
        raise typer.BadParameter("--source must be sqlite or sheets")
    if output_format not in {"text", "markdown", "json"}:
        raise typer.BadParameter("--format must be text, markdown, or json")

    if source == "sheets":
        if not settings.google_sheet_id:
            typer.echo("GOOGLE_SHEET_ID is required for --source sheets")
            raise typer.Exit(1)
        auth = GoogleAuth(settings.google_credentials_file, settings.google_token_file)
        sheets_client = SheetsClient(
            auth.build_service("sheets", "v4"),
            spreadsheet_id=settings.google_sheet_id,
            tab_name=settings.google_sheet_tab,
        )
        expenses = expenses_from_sheet_rows(sheets_client.read_rows())
    else:
        store = SQLiteStore(settings.sqlite_path)
        expenses = expenses_from_sqlite_rows(store.records_for_month(month))

    summary = summarize_expenses(expenses, month)
    typer.echo(render_summary(summary, output_format=output_format))


@app.command("vendors")
def vendors_command() -> None:
    """Print deterministic vendor/category rules."""

    for line in vendor_mapping_lines():
        typer.echo(line)


def _validate_process_settings(settings: Settings, dry_run: bool) -> None:
    missing = []
    if not settings.openai_api_key:
        missing.append("OPENAI_API_KEY")
    if not settings.google_credentials_file.exists():
        missing.append("GOOGLE_CREDENTIALS_FILE")
    if not dry_run and not settings.google_sheet_id:
        missing.append("GOOGLE_SHEET_ID")
    if missing:
        for name in missing:
            typer.echo(f"missing: {name}")
        raise typer.Exit(1)
