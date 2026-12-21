"""Generic JSON record storage isolated by bot, chat and collection."""

from __future__ import annotations

import json
import math
import re
from typing import Any

from src.storage.database import managed_connection, transaction


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
MAX_FIELDS = 32
MAX_RECORD_JSON_CHARS = 16_384
MAX_RECORD_ID_CHARS = 128


class GenericRecordError(ValueError):
    pass


class SQLiteGenericRecordStore:
    """Stores creator-defined records; every operation is tenant/chat scoped."""

    def __init__(self, database_path):
        self.database_path = database_path

    @staticmethod
    def _scope(bot_id: str, chat_id: str, collection: str, record_id: str | None = None):
        if not isinstance(bot_id, str) or not bot_id or len(bot_id) > 128:
            raise GenericRecordError("Invalid bot scope.")
        if not isinstance(chat_id, str) or not chat_id or len(chat_id) > 128:
            raise GenericRecordError("Invalid chat scope.")
        if not isinstance(collection, str) or not _IDENTIFIER.fullmatch(collection):
            raise GenericRecordError("Collection must be a valid identifier (1-64 characters).")
        if record_id is not None and (
            not isinstance(record_id, str) or not record_id.strip()
            or len(record_id) > MAX_RECORD_ID_CHARS
        ):
            raise GenericRecordError("Record ID must contain 1-128 characters.")

    @staticmethod
    def _encode_fields(fields: dict[str, Any]) -> str:
        if not isinstance(fields, dict) or len(fields) > MAX_FIELDS:
            raise GenericRecordError(f"A record must contain an object with at most {MAX_FIELDS} fields.")
        for key in fields:
            if not isinstance(key, str) or not _IDENTIFIER.fullmatch(key):
                raise GenericRecordError("Field names must be identifiers (1-64 characters).")
        try:
            encoded = json.dumps(fields, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError):
            raise GenericRecordError("Record fields must contain JSON-compatible values.") from None
        if len(encoded) > MAX_RECORD_JSON_CHARS:
            raise GenericRecordError("Record data exceeds the 16 KB limit.")
        return encoded

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        try:
            fields = json.loads(row["fields_json"])
        except (TypeError, json.JSONDecodeError):
            return None
        return {
            "record_id": row["record_id"],
            "collection": row["collection"],
            "fields": fields,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def upsert(self, bot_id: str, chat_id: str, collection: str, record_id: str, fields: dict[str, Any]) -> dict:
        self._scope(bot_id, chat_id, collection, record_id)
        encoded = self._encode_fields(fields)
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO generic_records
                   (bot_id, chat_id, collection, record_id, fields_json)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(bot_id, chat_id, collection, record_id) DO UPDATE SET
                     fields_json=excluded.fields_json, updated_at=CURRENT_TIMESTAMP""",
                (bot_id, chat_id, collection, record_id, encoded),
            )
            row = connection.execute(
                """SELECT record_id, collection, fields_json, created_at, updated_at
                   FROM generic_records WHERE bot_id=? AND chat_id=? AND collection=? AND record_id=?""",
                (bot_id, chat_id, collection, record_id),
            ).fetchone()
        return self._decode(row)

    def get(self, bot_id: str, chat_id: str, collection: str, record_id: str) -> dict | None:
        self._scope(bot_id, chat_id, collection, record_id)
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT record_id, collection, fields_json, created_at, updated_at
                   FROM generic_records WHERE bot_id=? AND chat_id=? AND collection=? AND record_id=?""",
                (bot_id, chat_id, collection, record_id),
            ).fetchone()
        return self._decode(row)

    def update(self, bot_id: str, chat_id: str, collection: str, record_id: str, fields: dict[str, Any]) -> dict | None:
        self._scope(bot_id, chat_id, collection, record_id)
        patch = self._encode_fields(fields)
        with transaction(self.database_path) as connection:
            row = connection.execute(
                """SELECT fields_json FROM generic_records
                   WHERE bot_id=? AND chat_id=? AND collection=? AND record_id=?""",
                (bot_id, chat_id, collection, record_id),
            ).fetchone()
            if row is None:
                return None
            current = json.loads(row["fields_json"])
            current.update(json.loads(patch))
            encoded = self._encode_fields(current)
            connection.execute(
                """UPDATE generic_records SET fields_json=?, updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND chat_id=? AND collection=? AND record_id=?""",
                (encoded, bot_id, chat_id, collection, record_id),
            )
            saved = connection.execute(
                """SELECT record_id, collection, fields_json, created_at, updated_at
                   FROM generic_records WHERE bot_id=? AND chat_id=? AND collection=? AND record_id=?""",
                (bot_id, chat_id, collection, record_id),
            ).fetchone()
        return self._decode(saved)

    def delete(self, bot_id: str, chat_id: str, collection: str, record_id: str) -> bool:
        self._scope(bot_id, chat_id, collection, record_id)
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                "DELETE FROM generic_records WHERE bot_id=? AND chat_id=? AND collection=? AND record_id=?",
                (bot_id, chat_id, collection, record_id),
            )
        return cursor.rowcount == 1

    def prune_older_than_days(
        self, bot_id: str, chat_id: str, collection: str, days: int,
    ) -> int:
        """Delete records older than a bounded retention period."""
        self._scope(bot_id, chat_id, collection)
        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 365:
            raise GenericRecordError("Retention must be between 1 and 365 days.")
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                """DELETE FROM generic_records
                   WHERE bot_id=? AND chat_id=? AND collection=?
                     AND datetime(created_at) < datetime('now', ?)""",
                (bot_id, chat_id, collection, f"-{days} days"),
            )
        return int(cursor.rowcount)

    def list(self, bot_id: str, chat_id: str, collection: str, limit: int = 50) -> list[dict]:
        self._scope(bot_id, chat_id, collection)
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise GenericRecordError("List limit must be an integer.")
        limit = max(1, min(limit, 100))
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT record_id, collection, fields_json, created_at, updated_at
                   FROM generic_records WHERE bot_id=? AND chat_id=? AND collection=?
                   ORDER BY updated_at DESC, record_id LIMIT ?""",
                (bot_id, chat_id, collection, limit),
            ).fetchall()
        return [record for row in rows if (record := self._decode(row)) is not None]
