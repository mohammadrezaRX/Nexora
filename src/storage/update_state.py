"""Persistent offsets and update deduplication state."""

from __future__ import annotations

from pathlib import Path

from src.storage.database import transaction, managed_connection


class SQLiteUpdateStateStore:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path

    def load_offset(self, bot_id: str) -> str | None:
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                "SELECT next_offset_id FROM runtime_offsets WHERE bot_id = ?",
                (bot_id,),
            ).fetchone()
        return row["next_offset_id"] if row else None

    def save_offset(self, bot_id: str, next_offset_id: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute(
                """
                INSERT INTO runtime_offsets (bot_id, next_offset_id)
                VALUES (?, ?)
                ON CONFLICT(bot_id) DO UPDATE SET
                    next_offset_id = excluded.next_offset_id,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (bot_id, next_offset_id),
            )

    def is_processed(self, bot_id: str, update_key: str) -> bool:
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """
                SELECT 1 FROM processed_runtime_updates
                WHERE bot_id = ? AND update_key = ?
                """,
                (bot_id, update_key),
            ).fetchone()
        return row is not None

    def mark_processed(self, bot_id: str, update_key: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO processed_runtime_updates (bot_id, update_key)
                VALUES (?, ?)
                """,
                (bot_id, update_key),
            )
