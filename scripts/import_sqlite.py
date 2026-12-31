"""Import the six DevData-01 CSVs into a new SQLite database."""

import argparse
import csv
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
TABLES = (
    "organizations", "users", "subscriptions", "invoices", "activity_logs", "support_tickets",
)
NULLABLE_DATES = {"ended_at", "paid_at", "resolved_at"}

SCHEMA = """
CREATE TABLE organizations (
    organization_id TEXT PRIMARY KEY NOT NULL,
    organization_name TEXT NOT NULL,
    industry TEXT NOT NULL,
    country_code TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE users (
    user_id TEXT PRIMARY KEY NOT NULL,
    organization_id TEXT NOT NULL REFERENCES organizations(organization_id),
    display_name TEXT NOT NULL,
    email TEXT NOT NULL,
    role TEXT NOT NULL,
    signup_at TEXT NOT NULL,
    status TEXT NOT NULL,
    UNIQUE (user_id, organization_id)
);
CREATE TABLE subscriptions (
    subscription_id TEXT PRIMARY KEY NOT NULL,
    organization_id TEXT NOT NULL REFERENCES organizations(organization_id),
    plan TEXT NOT NULL,
    billing_cycle TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    status TEXT NOT NULL
);
CREATE TABLE invoices (
    invoice_id TEXT PRIMARY KEY NOT NULL,
    subscription_id TEXT NOT NULL REFERENCES subscriptions(subscription_id),
    issued_at TEXT NOT NULL,
    due_at TEXT NOT NULL,
    paid_at TEXT,
    amount_minor INTEGER NOT NULL CHECK (typeof(amount_minor) = 'integer' AND amount_minor >= 0),
    currency_code TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE activity_logs (
    event_id TEXT PRIMARY KEY NOT NULL,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    event_type TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    session_id TEXT NOT NULL
);
CREATE TABLE support_tickets (
    ticket_id TEXT PRIMARY KEY NOT NULL,
    organization_id TEXT NOT NULL REFERENCES organizations(organization_id),
    created_by_user_id TEXT NOT NULL,
    category TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    resolved_at TEXT,
    FOREIGN KEY (created_by_user_id, organization_id) REFERENCES users(user_id, organization_id)
);
"""


def import_database(output: Path, data_dir: Path = DATA_DIR) -> int:
    if output.exists():
        raise FileExistsError(output)

    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        staging = Path(directory) / "devdata.sqlite3"
        with closing(sqlite3.connect(staging)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript(SCHEMA)
            for table in TABLES:
                columns = [row[1] for row in db.execute(f"PRAGMA table_info({table})")]
                values = ", ".join(
                    "NULLIF(?, '')" if column in NULLABLE_DATES else "?" for column in columns
                )
                path = data_dir / f"{table}.csv"
                with path.open(encoding="utf-8", newline="") as source:
                    rows = csv.reader(source, strict=True)
                    if next(rows, None) != columns:
                        raise ValueError(f"Unexpected CSV header in {path}")
                    db.executemany(f"INSERT INTO {table} VALUES ({values})", rows)
            db.commit()
            count = db.total_changes

        # Linking fails if another process created the destination during the import.
        os.link(staging, output)
        return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Path to a new .sqlite3 file")
    args = parser.parse_args()
    try:
        count = import_database(args.output)
    except FileExistsError:
        parser.exit(1, f"Refusing to overwrite {args.output}: file already exists.\n")
    except (OSError, sqlite3.Error, csv.Error, ValueError) as exc:
        parser.exit(1, f"Import failed: {exc}\n")
    print(f"Imported {count:,} rows into {args.output}")


if __name__ == "__main__":
    main()
