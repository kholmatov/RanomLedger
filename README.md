# RanomLedger

RanomLedger is an open-source AI bookkeeping assistant for founders and small businesses.

It watches a dedicated receipt inbox, downloads receipts and invoices, extracts structured expense data with AI, saves receipt files to Google Drive, and appends clean rows to a Google Sheet ledger.

Built for founder-paid company expenses, reimbursement tracking, and monthly founder-loan summaries.

No Zapier. No n8n. No manual receipt entry.

## What It Solves

Founder-paid company expenses often arrive as scattered receipt emails. RanomLedger keeps the evidence, the extracted expense data, and the founder-loan ledger aligned:

- Gmail label `Receipts` is the controlled inbox queue.
- Original receipt evidence is archived in Google Drive.
- Structured rows are appended to Google Sheets.
- SQLite stores processing state and prevents duplicate inserts.
- Monthly summaries show founder-loan increases and review queues.

This tool helps organize records. It is not accounting, tax, or legal advice. Consult a CPA.

## Architecture

```mermaid
flowchart LR
    Gmail["Gmail: label Receipts - label Processed"] --> Collector["RanomLedger processor"]
    Collector --> Attachments["PDF / image attachments"]
    Collector --> Body["Email body fallback"]
    Attachments --> AI["OpenAI structured extraction"]
    Body --> AI
    AI --> Normalize["Vendor rules + validation"]
    Normalize --> Dedupe["SQLite dedupe state"]
    Dedupe --> Drive["Google Drive receipt archive"]
    Dedupe --> Sheets["Google Sheet: Expenses tab"]
    Dedupe --> Labels["Gmail labels: Processed / Needs Review / Duplicate"]
    Sheets --> Summary["Monthly founder-loan summary"]
```

## Setup

```bash
git clone https://github.com/ranom-inc/ranom-ledger.git
cd ranom-ledger
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
ranom-ledger init
```

Fill `.env` with your OpenAI key, Google OAuth files, and Google Sheet ID.

## Google OAuth Setup

Create an OAuth desktop app in Google Cloud Console and download it as `credentials.json`.

Required scopes:

- `https://www.googleapis.com/auth/gmail.modify`
- `https://www.googleapis.com/auth/drive.file`
- `https://www.googleapis.com/auth/spreadsheets`

The app does not request Gmail send permission, does not ask for a Gmail password, and does not delete emails or files.

Run:

```bash
ranom-ledger auth check
```

The first run opens the local OAuth consent flow and writes `token.json`.

## Gmail Labels

RanomLedger processes only:

```text
label:"Receipts" -label:"Processed"
```

Required labels are created automatically if missing:

- `Receipts`
- `Processed`
- `Needs Review`
- `Duplicate`
- `Ignored`

Move or filter receipt emails for `ranomvoice@gmail.com` into the `Receipts` label. RanomLedger never processes the whole inbox by default.

## Google Drive Folder

Base folder:

```text
Ranom Inc/Accounting/Expenses
```

Receipt files are uploaded under:

```text
YYYY/MM-Month/Receipts
```

Example:

```text
Ranom Inc/Accounting/Expenses/2026/04-April/Receipts
```

Filename example:

```text
2026-04-05-TAXBANDITS-19.95-Receipt.pdf
```

If the receipt comes from the email body, RanomLedger uploads a `.txt` or `.html` evidence file.

## Google Sheet

Create a Google Sheet and set `GOOGLE_SHEET_ID` in `.env`. The required tab is `Expenses`.

Columns:

```text
Expense ID, Date, Month, Vendor/Service, Description, Amount (USD), Tax,
Currency, Paid With, Founder Loan?, Category, Business Purpose, Notes,
Receipt Link, Status, Source Email, Gmail Message ID, Gmail Thread ID,
Drive File ID, File Hash, Confidence, Processed At
```

Defaults:

- `Paid With = Personal card`
- `Founder Loan? = Yes`
- `Currency = USD`
- `Source Email = ranomvoice@gmail.com`

Expense IDs are generated per month, for example `EXP-2026-04-001`.

## Environment

Use `.env.example` as the source of truth:

```dotenv
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
GOOGLE_CREDENTIALS_FILE=credentials.json
GOOGLE_TOKEN_FILE=token.json
GMAIL_ACCOUNT=ranomvoice@gmail.com
GMAIL_RECEIPTS_LABEL=Receipts
GMAIL_PROCESSED_LABEL=Processed
GMAIL_NEEDS_REVIEW_LABEL=Needs Review
GMAIL_DUPLICATE_LABEL=Duplicate
GMAIL_IGNORED_LABEL=Ignored
GOOGLE_DRIVE_BASE_FOLDER=Ranom Inc/Accounting/Expenses
GOOGLE_SHEET_ID=
GOOGLE_SHEET_TAB=Expenses
SQLITE_PATH=data/ranom_ledger.sqlite3
DEFAULT_PAID_WITH=Personal card
DEFAULT_FOUNDER_LOAN=Yes
CONFIDENCE_THRESHOLD=0.80
```

## CLI Usage

```bash
ranom-ledger init
ranom-ledger auth check
ranom-ledger process
ranom-ledger process --limit 10
ranom-ledger vendors
```

Dry run:

```bash
ranom-ledger process --limit 10 --dry-run
```

Dry run reads matching Gmail messages and runs extraction, but skips Drive upload, Sheet append, Gmail labels, and SQLite inserts. It prints the actions it would take.

Monthly summary:

```bash
ranom-ledger summary --month 2026-04
ranom-ledger summary --month 2026-04 --format markdown
ranom-ledger summary --month 2026-04 --format json
```

Example output:

```text
Ranom Inc — Monthly Expense Summary
Month: 2026-04
Total Expenses: $19.95
Founder Loan Increase: $19.95
Company-Paid Expenses: $0.00
Number of Expenses: 1
```

## Extraction Rules

OpenAI is called with Structured Outputs and a strict JSON schema. The model returns:

```json
{
  "date": "YYYY-MM-DD or null",
  "vendor": "string or null",
  "description": "string or null",
  "amount_usd": "number or null",
  "tax_usd": "number or null",
  "currency": "string, default USD",
  "receipt_number": "string or null",
  "payment_method": "string or null",
  "last4": "string or null",
  "category_guess": "string or null",
  "business_purpose": "string or null",
  "notes": "string or null",
  "confidence": "number between 0 and 1"
}
```

Rows are approved only when date, vendor, amount, and confidence `>= 0.80` are present. Otherwise the row is marked `Needs Review` or `Failed`.

## Security Notes

- Never store Gmail password.
- Never commit `credentials.json` or `token.json`.
- Never commit `.env`.
- Never log full receipt contents by default.
- Redact possible card numbers except last4.
- Do not request Gmail send permission.
- Request only the minimum Google scopes needed for Gmail labels, Drive file uploads, and Sheets rows.
- Do not delete emails.
- Do not delete files.

Ignored local files:

```text
.env
credentials.json
token.json
data/
downloads/
logs/
```

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
ranom-ledger --help
```

Run a focused test:

```bash
pytest tests/test_monthly_summary.py
```

## Docker

Build:

```bash
docker build -t ranom-ledger .
```

Run:

```bash
docker compose run --rm ranom-ledger --help
docker compose run --rm ranom-ledger init
```

Mount `credentials.json`, `token.json`, `.env`, and `data/` through `docker-compose.yml`.

## Roadmap

- Add optional OCR fallback for scanned PDFs.
- Add richer duplicate review reports.
- Add configurable vendor rules file.
- Add attachment export audit report.
- Add read-only reconciliation against card statements.
