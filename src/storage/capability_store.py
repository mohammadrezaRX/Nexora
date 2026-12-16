"""Persistent manifest of management capabilities used by each bot."""
from __future__ import annotations
from src.storage.database import managed_connection, transaction

class SQLiteCapabilityStore:
    def __init__(self, database_path):
        self.database_path = database_path

    def sync(self, bot_id: str, capability_keys) -> tuple[str, ...]:
        if not isinstance(bot_id, str) or not bot_id.strip() or len(bot_id) > 128:
            raise ValueError("Invalid bot ID.")
        keys = sorted(set(capability_keys))
        if any(not isinstance(key, str) or not key or len(key) > 64
               or not key.replace("_", "").isalnum() for key in keys):
            raise ValueError("Invalid capability key.")
        bot_id = bot_id.strip()
        with transaction(self.database_path) as connection:
            connection.execute(
                "UPDATE bot_capabilities SET is_active=0, updated_at=CURRENT_TIMESTAMP WHERE bot_id=?",
                (bot_id,))
            for key in keys:
                connection.execute(
                    """INSERT INTO bot_capabilities (bot_id, capability_key, is_active)
                       VALUES (?, ?, 1)
                       ON CONFLICT(bot_id, capability_key) DO UPDATE SET
                         is_active=1, last_seen_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP""",
                    (bot_id, key))
        return tuple(keys)

    def list_for_bot(self, bot_id: str, *, include_inactive: bool = True) -> list[dict]:
        if not isinstance(bot_id, str) or not bot_id.strip():
            raise ValueError("Invalid bot ID.")
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT capability_key, is_active, first_seen_at, last_seen_at, updated_at
                   FROM bot_capabilities WHERE bot_id=? AND (?=1 OR is_active=1)
                   ORDER BY capability_key""", (bot_id.strip(), int(include_inactive))).fetchall()
        return [{"capability_key": row["capability_key"], "is_active": bool(row["is_active"]),
                 "first_seen_at": row["first_seen_at"], "last_seen_at": row["last_seen_at"],
                 "updated_at": row["updated_at"]} for row in rows]
