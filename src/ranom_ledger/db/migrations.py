from __future__ import annotations

import sqlite3

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS processed_receipts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    gmail_message_id TEXT NOT NULL,
    gmail_thread_id TEXT,
    source_email TEXT NOT NULL,
    attachment_filename TEXT,
    file_hash TEXT NOT NULL,
    vendor TEXT,
    normalized_vendor TEXT,
    date TEXT,
    amount_usd TEXT,
    drive_file_id TEXT,
    sheet_expense_id TEXT,
    status TEXT NOT NULL,
    processed_at TEXT NOT NULL,
    raw_ai_json TEXT,
    UNIQUE(gmail_message_id, file_hash)
);

CREATE INDEX IF NOT EXISTS idx_processed_receipts_primary
ON processed_receipts(gmail_message_id, file_hash);

CREATE INDEX IF NOT EXISTS idx_processed_receipts_signature
ON processed_receipts(date, normalized_vendor, amount_usd);

CREATE INDEX IF NOT EXISTS idx_processed_receipts_month
ON processed_receipts(date, status);
"""


def migrate(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA_SQL)
    connection.commit()
