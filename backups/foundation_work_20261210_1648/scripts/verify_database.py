"""Verify database migrations, integrity and the required NXB import ledger."""

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
database_path = ROOT / "data" / "botbuilder.sqlite3"

with sqlite3.connect(database_path) as connection:
    migrations = [
        row[0]
        for row in connection.execute(
            "SELECT migration_name FROM schema_migrations ORDER BY migration_name"
        )
    ]
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()

required = {
    "runtime_offsets",
    "processed_runtime_updates",
    "nxb_imports",
    "support_tickets",
    "support_ticket_events",
}
missing = required.difference(tables)

print("Applied migrations:", ", ".join(migrations))
print("Required runtime/import tables:", "OK" if not missing else f"Missing: {sorted(missing)}")
print("SQLite integrity:", integrity)
print("Foreign-key check:", "OK" if not foreign_key_errors else f"{len(foreign_key_errors)} violations")

raise SystemExit(1 if missing or integrity != "ok" or foreign_key_errors else 0)
