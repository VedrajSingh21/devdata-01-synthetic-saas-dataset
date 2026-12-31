import csv
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from scripts.import_sqlite import import_database


ROOT = Path(__file__).resolve().parents[1]


class SQLiteImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.output = self.directory / "dev data.sqlite3"

    def run_import(self):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/import_sqlite.py"), str(self.output)],
            cwd=self.directory, capture_output=True, text=True,
        )

    def test_imports_all_tables_and_preserves_types(self):
        result = self.run_import()
        self.assertEqual(result.returncode, 0, result.stderr)
        counts = {
            "organizations": 200, "users": 2000, "subscriptions": 300,
            "invoices": 1500, "activity_logs": 15000, "support_tickets": 800,
        }
        with closing(sqlite3.connect(self.output)) as db:
            for table, count in counts.items():
                with self.subTest(table=table):
                    actual = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    self.assertEqual(actual, count)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            mismatches = db.execute("""
                SELECT COUNT(*) FROM support_tickets t JOIN users u
                ON t.created_by_user_id = u.user_id
                WHERE t.organization_id <> u.organization_id
            """).fetchone()[0]
            self.assertEqual(mismatches, 0)
            types = db.execute("SELECT DISTINCT typeof(amount_minor) FROM invoices")
            self.assertEqual(types.fetchall(), [("integer",)])
            for table, column, expected in (
                ("subscriptions", "ended_at", 173),
                ("invoices", "paid_at", 103),
                ("support_tickets", "resolved_at", 157),
            ):
                count = db.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} IS NULL")
                self.assertEqual(count.fetchone()[0], expected)

    def test_second_run_leaves_existing_database_untouched(self):
        result = self.run_import()
        self.assertEqual(result.returncode, 0, result.stderr)
        before = self.output.read_bytes()
        result = self.run_import()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(self.output.read_bytes(), before)

    def edit_csv(self, name, edit):
        data = shutil.copytree(ROOT / "data", self.directory / "data")
        path = data / name
        with path.open(encoding="utf-8", newline="") as source:
            rows = list(csv.reader(source))
        edit(rows)
        with path.open("w", encoding="utf-8", newline="") as target:
            csv.writer(target).writerows(rows)
        return data

    def test_keeps_quoted_text_and_blank_non_date_fields(self):
        name = "DevData's \"team, one\"\n二"

        def edit(rows):
            rows[1][1:3] = [name, ""]

        data = self.edit_csv("organizations.csv", edit)
        import_database(self.output, data)
        with closing(sqlite3.connect(self.output)) as db:
            row = db.execute(
                "SELECT organization_name, industry FROM organizations ORDER BY rowid LIMIT 1"
            ).fetchone()
            self.assertEqual(row, (name, ""))

    def test_cross_tenant_ticket_rejects_import_without_partial_database(self):
        def edit(rows):
            # Pick a different organization that exists in the dataset.
            rows[1][1] = next(row[1] for row in rows[2:] if row[1] != rows[1][1])

        data = self.edit_csv("support_tickets.csv", edit)
        with self.assertRaises(sqlite3.IntegrityError):
            import_database(self.output, data)
        self.assertFalse(self.output.exists())
