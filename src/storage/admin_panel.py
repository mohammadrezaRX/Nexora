"""Persistent sessions and two-person owner transfer requests for the hidden panel."""
from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any

from src.storage.database import managed_connection, transaction


class AdminPanelStore:
    SESSION_TTL_MINUTES = 15
    TRANSFER_TTL_HOURS = 24

    def __init__(self, database_path):
        self.database_path = database_path

    def set_session(
        self, bot_id: str, chat_id: str, owner_user_id: str,
        *, step: str = "menu", payload: dict[str, Any] | None = None,
    ) -> None:
        if not all(isinstance(value, str) and value.strip() for value in (bot_id, chat_id, owner_user_id, step)):
            raise ValueError("Invalid admin session identity.")
        serialized = json.dumps(payload or {}, ensure_ascii=True, separators=(",", ":"))
        if len(serialized) > 4096:
            raise ValueError("Admin session data exceeds the limit.")
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO bot_admin_sessions
                   (bot_id, chat_id, owner_user_id, step, payload_json, expires_at)
                   VALUES (?, ?, ?, ?, ?, datetime('now', ?))
                   ON CONFLICT(bot_id, chat_id) DO UPDATE SET
                     owner_user_id=excluded.owner_user_id, step=excluded.step,
                     payload_json=excluded.payload_json, expires_at=excluded.expires_at,
                     updated_at=CURRENT_TIMESTAMP""",
                (bot_id, chat_id, owner_user_id, step, serialized,
                 f"+{self.SESSION_TTL_MINUTES} minutes"),
            )

    def get_session(self, bot_id: str, chat_id: str, owner_user_id: str) -> dict[str, Any] | None:
        with transaction(self.database_path) as connection:
            row = connection.execute(
                """SELECT step, payload_json FROM bot_admin_sessions
                   WHERE bot_id=? AND chat_id=? AND owner_user_id=?
                     AND expires_at > CURRENT_TIMESTAMP""",
                (bot_id, chat_id, owner_user_id),
            ).fetchone()
            if row is None:
                connection.execute(
                    "DELETE FROM bot_admin_sessions WHERE bot_id=? AND chat_id=?",
                    (bot_id, chat_id),
                )
                return None
            try:
                payload = json.loads(row["payload_json"])
            except (TypeError, ValueError):
                payload = {}
            connection.execute(
                """UPDATE bot_admin_sessions SET expires_at=datetime('now', ?),
                   updated_at=CURRENT_TIMESTAMP WHERE bot_id=? AND chat_id=? AND owner_user_id=?""",
                (f"+{self.SESSION_TTL_MINUTES} minutes", bot_id, chat_id, owner_user_id),
            )
        return {"step": row["step"], "payload": payload if isinstance(payload, dict) else {}}

    def clear_session(self, bot_id: str, chat_id: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute(
                "DELETE FROM bot_admin_sessions WHERE bot_id=? AND chat_id=?",
                (bot_id, chat_id),
            )

    def clear_bot_sessions(self, bot_id: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute("DELETE FROM bot_admin_sessions WHERE bot_id=?", (bot_id,))

    def cancel_transfer_request(self, bot_id: str, requester_user_id: str) -> bool:
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                """UPDATE bot_owner_transfer_requests SET status='cancelled'
                   WHERE bot_id=? AND requester_user_id=? AND status='pending'""",
                (bot_id, requester_user_id),
            )
        return cursor.rowcount > 0

    def create_transfer_request(
        self, bot_id: str, requester_user_id: str, target_user_id: str,
    ) -> str:
        if not all(isinstance(value, str) and value.strip() for value in (bot_id, requester_user_id, target_user_id)):
            raise ValueError("شناسهٔ ربات یا حساب مقصد معتبر نیست.")
        if requester_user_id == target_user_id:
            raise ValueError("مالک نمی‌تواند مالکیت را به حساب خودش منتقل کند.")
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("ascii")).digest()
        request_id = secrets.token_hex(16)
        with transaction(self.database_path) as connection:
            row = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id=? AND status != 'deleted'",
                (bot_id,),
            ).fetchone()
            if row is None or row["owner_user_id"] != requester_user_id:
                raise ValueError("فقط مالک فعلی می‌تواند انتقال مالکیت را درخواست کند.")
            connection.execute(
                """UPDATE bot_owner_transfer_requests SET status='cancelled'
                   WHERE bot_id=? AND status='pending'""",
                (bot_id,),
            )
            connection.execute(
                """INSERT INTO bot_owner_transfer_requests
                   (request_id, bot_id, requester_user_id, target_user_id, token_hash, expires_at)
                   VALUES (?, ?, ?, ?, ?, datetime('now', ?))""",
                (request_id, bot_id, requester_user_id, target_user_id, token_hash,
                 f"+{self.TRANSFER_TTL_HOURS} hours"),
            )
        return token
