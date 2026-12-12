"""TTL-aware per-bot, per-chat persistent variables."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone

from src.storage.database import managed_connection, transaction


MAX_STATE_KEY_LENGTH = 64
MAX_STATE_VALUE_CHARS = 4096
MAX_STATE_TTL_SECONDS = 30 * 24 * 60 * 60


class ConversationStateError(ValueError):
    pass


class SQLiteConversationStateStore:
    def __init__(self, database_path):
        self.database_path = database_path

    @staticmethod
    def _validate_key(key: str) -> None:
        if not isinstance(key, str) or not key.isidentifier() or len(key) > MAX_STATE_KEY_LENGTH:
            raise ConversationStateError("Conversation variable key is invalid.")

    def load(self, bot_id: str, chat_id: str) -> dict:
        with transaction(self.database_path) as connection:
            connection.execute(
                """DELETE FROM conversation_state
                   WHERE bot_id=? AND chat_id=? AND expires_at IS NOT NULL
                     AND expires_at <= CURRENT_TIMESTAMP""",
                (bot_id, chat_id),
            )
            rows = connection.execute(
                """SELECT state_key, value_json FROM conversation_state
                   WHERE bot_id=? AND chat_id=?""",
                (bot_id, chat_id),
            ).fetchall()
        values = {}
        for row in rows:
            try:
                values[row["state_key"]] = json.loads(row["value_json"])
            except json.JSONDecodeError:
                continue
        return values

    def set(self, bot_id: str, chat_id: str, key: str, value, ttl_seconds: int | None = 86400) -> None:
        self._validate_key(key)
        if not isinstance(value, (str, int, float, bool, type(None))):
            raise ConversationStateError("Conversation values must be simple scalar values.")
        if isinstance(value, float) and not math.isfinite(value):
            raise ConversationStateError("Conversation numeric values must be finite.")
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if len(encoded) > MAX_STATE_VALUE_CHARS:
            raise ConversationStateError("Conversation value is too large.")
        expires_at = None
        if ttl_seconds is not None:
            if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int):
                raise ConversationStateError("TTL must be an integer number of seconds.")
            if not 1 <= ttl_seconds <= MAX_STATE_TTL_SECONDS:
                raise ConversationStateError("TTL must be between 1 second and 30 days.")
            expires_at = (
                datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
            ).strftime("%Y-%m-%d %H:%M:%S")
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO conversation_state
                   (bot_id, chat_id, state_key, value_json, expires_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(bot_id, chat_id, state_key) DO UPDATE SET
                     value_json=excluded.value_json,
                     expires_at=excluded.expires_at,
                     updated_at=CURRENT_TIMESTAMP""",
                (bot_id, chat_id, key, encoded, expires_at),
            )

    def delete(self, bot_id: str, chat_id: str, key: str) -> None:
        self._validate_key(key)
        with transaction(self.database_path) as connection:
            connection.execute(
                """DELETE FROM conversation_state
                   WHERE bot_id=? AND chat_id=? AND state_key=?""",
                (bot_id, chat_id, key),
            )


    @staticmethod
    def _user_scope_id(sender_id: str) -> str:
        if not isinstance(sender_id, str) or not sender_id or len(sender_id) > 128:
            raise ConversationStateError("User scope requires a valid sender ID.")
        return "__nexora_user__:" + sender_id

    def load_user(self, bot_id: str, sender_id: str) -> dict:
        """Load values private to one sender, separate from shared group-chat state."""
        return self.load(bot_id, self._user_scope_id(sender_id))

    def set_user(
        self, bot_id: str, sender_id: str, key: str, value,
        ttl_seconds: int | None = 86400,
    ) -> None:
        self.set(bot_id, self._user_scope_id(sender_id), key, value, ttl_seconds)

    def delete_user(self, bot_id: str, sender_id: str, key: str) -> None:
        self.delete(bot_id, self._user_scope_id(sender_id), key)
