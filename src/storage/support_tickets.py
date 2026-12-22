"""Persistent support tickets with strict bot, chat and operator ownership."""

from __future__ import annotations

import uuid
import re
from typing import Any

from src.storage.database import managed_connection, transaction


TICKET_STATUSES = frozenset({
    "open", "waiting_operator", "in_progress", "resolved", "closed",
})


class SupportTicketError(ValueError):
    pass


class SQLiteSupportTicketStore:
    def __init__(self, database_path):
        self.database_path = database_path

    @staticmethod
    def _clean_text(value: Any, *, field: str, limit: int, minimum: int = 1) -> str:
        if not isinstance(value, str):
            raise SupportTicketError(f"{field} must be text.")
        value = value.strip()
        if not minimum <= len(value) <= limit:
            raise SupportTicketError(f"{field} length is outside the allowed range.")
        return value

    def create(
        self,
        bot_id: str,
        chat_id: str,
        subject: str,
        description: str,
        category: str = "general",
    ) -> dict[str, Any]:
        subject = self._clean_text(subject, field="Subject", limit=160, minimum=3)
        description = self._clean_text(
            description, field="Description", limit=3000, minimum=5
        )
        category = self._clean_text(category or "general", field="Category", limit=64)
        ticket_id = "NX-" + uuid.uuid4().hex[:10].upper()

        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO support_tickets
                   (ticket_id, bot_id, chat_id, subject, description, category, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'open')""",
                (ticket_id, bot_id, chat_id, subject, description, category),
            )
            connection.execute(
                """INSERT INTO support_ticket_events
                   (ticket_id, actor_type, event_type, note)
                   VALUES (?, 'user', 'created', 'درخواست جدید ثبت شد.')""",
                (ticket_id,),
            )
            row = connection.execute(
                """SELECT ticket_id, subject, description, category, status,
                          created_at, updated_at
                   FROM support_tickets WHERE ticket_id=? AND bot_id=? AND chat_id=?""",
                (ticket_id, bot_id, chat_id),
            ).fetchone()
        return dict(row)

    def get(self, bot_id: str, chat_id: str, ticket_id: str) -> dict[str, Any] | None:
        ticket_id = str(ticket_id or "").strip().upper()
        if not ticket_id or len(ticket_id) > 32:
            return None
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT ticket_id, subject, description, category, status,
                          created_at, updated_at, resolved_at
                   FROM support_tickets
                   WHERE bot_id=? AND chat_id=? AND ticket_id=?""",
                (bot_id, chat_id, ticket_id),
            ).fetchone()
        return dict(row) if row is not None else None

    def update_status(
        self,
        bot_id: str,
        chat_id: str,
        ticket_id: str,
        status: str,
        *,
        actor_type: str = "system",
        note: str = "",
    ) -> bool:
        if status not in TICKET_STATUSES:
            raise SupportTicketError("Unsupported ticket status.")
        if actor_type not in {"system", "user", "operator"}:
            raise SupportTicketError("Unsupported ticket actor.")
        ticket_id = str(ticket_id or "").strip().upper()
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                """UPDATE support_tickets
                   SET status=?, updated_at=CURRENT_TIMESTAMP,
                       resolved_at=CASE WHEN ? IN ('resolved', 'closed')
                                        THEN CURRENT_TIMESTAMP ELSE NULL END
                   WHERE bot_id=? AND chat_id=? AND ticket_id=?""",
                (status, status, bot_id, chat_id, ticket_id),
            )
            if cursor.rowcount != 1:
                return False
            connection.execute(
                """INSERT INTO support_ticket_events
                   (ticket_id, actor_type, event_type, note)
                   VALUES (?, ?, 'status_changed', ?)""",
                (ticket_id, actor_type, str(note or "")[:500]),
            )
        return True

    @staticmethod
    def _operator_ids(raw: Any) -> tuple[str, ...]:
        """Parse the authorized Rubika sender IDs saved for a shared support chat."""
        value = str(raw or "")
        ids = tuple(part.strip() for part in re.split(r"[,،;\r\n]+", value) if part.strip())
        if not ids or len(ids) > 20 or any(len(item) > 128 for item in ids):
            return ()
        if len(set(ids)) != len(ids):
            return ()
        return ids

    @classmethod
    def _operator_allowed(cls, configured_ids: Any, sender_id: str) -> bool:
        sender = str(sender_id or "").strip()
        return bool(sender) and sender in cls._operator_ids(configured_ids)

    def assign_operator(
        self,
        bot_id: str,
        chat_id: str,
        ticket_id: str,
        operator_chat_id: str,
        operator_sender_id: str | None = None,
    ) -> bool:
        operator_chat_id = str(operator_chat_id or "").strip()
        operator_ids = self._operator_ids(operator_sender_id)
        if not operator_chat_id or len(operator_chat_id) > 128:
            raise SupportTicketError("Operator chat ID is invalid.")
        if not operator_ids:
            raise SupportTicketError("At least one valid operator sender ID is required.")
        # Keep the existing database column and legacy single-ID records compatible.
        serialized_operator_ids = ",".join(operator_ids)
        ticket_id = str(ticket_id or "").strip().upper()
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                """UPDATE support_tickets
                   SET status='waiting_operator', operator_chat_id=?,
                       operator_sender_id=?, updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND chat_id=? AND ticket_id=?""",
                (
                    operator_chat_id, serialized_operator_ids,
                    bot_id, chat_id, ticket_id,
                ),
            )
            if cursor.rowcount != 1:
                return False
            connection.execute(
                """INSERT INTO support_ticket_events
                   (ticket_id, actor_type, event_type, note)
                   VALUES (?, 'system', 'handed_off', 'درخواست به گفت‌وگوی پشتیبانی ارجاع شد.')""",
                (ticket_id,),
            )
        return True

    def get_for_operator(
        self,
        bot_id: str,
        operator_chat_id: str,
        operator_sender_id: str,
        ticket_id: str,
    ) -> dict[str, Any] | None:
        ticket_id = str(ticket_id or "").strip().upper()
        operator_chat_id = str(operator_chat_id or "").strip()
        if not ticket_id or not operator_chat_id or not str(operator_sender_id or "").strip():
            return None
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT ticket_id, chat_id, subject, description, category, status,
                          operator_chat_id, operator_sender_id, created_at, updated_at
                   FROM support_tickets
                   WHERE bot_id=? AND operator_chat_id=?
                     AND ticket_id=? AND status IN ('waiting_operator', 'in_progress')""",
                (bot_id, operator_chat_id, ticket_id),
            ).fetchone()
        if row is None or not self._operator_allowed(row["operator_sender_id"], operator_sender_id):
            return None
        return dict(row)

    def resolve_for_operator(
        self, bot_id: str, operator_chat_id: str,
        operator_sender_id: str, ticket_id: str,
    ) -> dict[str, Any] | None:
        ticket_id = str(ticket_id or "").strip().upper()
        operator_chat_id = str(operator_chat_id or "").strip()
        with transaction(self.database_path) as connection:
            row = connection.execute(
                """SELECT ticket_id, chat_id, operator_sender_id
                   FROM support_tickets
                   WHERE bot_id=? AND operator_chat_id=?
                     AND ticket_id=? AND status IN ('waiting_operator', 'in_progress')""",
                (bot_id, operator_chat_id, ticket_id),
            ).fetchone()
            if row is None or not self._operator_allowed(row["operator_sender_id"], operator_sender_id):
                return None
            connection.execute(
                """UPDATE support_tickets
                   SET status='resolved', updated_at=CURRENT_TIMESTAMP,
                       resolved_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND operator_chat_id=? AND ticket_id=?
                     AND status IN ('waiting_operator', 'in_progress')""",
                (bot_id, operator_chat_id, row["ticket_id"]),
            )
            connection.execute(
                """INSERT INTO support_ticket_events
                   (ticket_id, actor_type, event_type, note)
                   VALUES (?, 'operator', 'resolved', 'اپراتور درخواست را حل‌شده علامت زد.')""",
                (row["ticket_id"],),
            )
            return {"ticket_id": row["ticket_id"], "chat_id": row["chat_id"]}

    def add_operator_reply(
        self,
        bot_id: str,
        operator_chat_id: str,
        operator_sender_id: str,
        ticket_id: str,
        reply_text: str,
    ) -> dict[str, Any] | None:
        reply_text = self._clean_text(
            reply_text, field="Operator reply", limit=3000, minimum=1
        )
        ticket_id = str(ticket_id or "").strip().upper()
        operator_chat_id = str(operator_chat_id or "").strip()
        with transaction(self.database_path) as connection:
            row = connection.execute(
                """SELECT ticket_id, chat_id, operator_sender_id
                   FROM support_tickets
                   WHERE bot_id=? AND operator_chat_id=?
                     AND ticket_id=? AND status IN ('waiting_operator', 'in_progress')""",
                (bot_id, operator_chat_id, ticket_id),
            ).fetchone()
            if row is None or not self._operator_allowed(row["operator_sender_id"], operator_sender_id):
                return None
            connection.execute(
                """UPDATE support_tickets
                   SET status='in_progress', updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND operator_chat_id=? AND ticket_id=?
                     AND status IN ('waiting_operator', 'in_progress')""",
                (bot_id, operator_chat_id, row["ticket_id"]),
            )
            connection.execute(
                """INSERT INTO support_ticket_events
                   (ticket_id, actor_type, event_type, note)
                   VALUES (?, 'operator', 'reply', ?)""",
                (row["ticket_id"], reply_text),
            )
            return {"ticket_id": row["ticket_id"], "chat_id": row["chat_id"]}

    def is_operator_chat(self, bot_id: str, operator_chat_id: str) -> bool:
        """Identify shared support conversations so operator chatter is not treated as a customer."""
        operator_chat_id = str(operator_chat_id or "").strip()
        if not operator_chat_id:
            return False
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT 1 FROM support_tickets
                   WHERE bot_id=? AND operator_chat_id=? LIMIT 1""",
                (bot_id, operator_chat_id),
            ).fetchone()
        return row is not None

    def events(
        self, bot_id: str, chat_id: str, ticket_id: str, limit: int = 30
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 50))
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT e.event_id, e.actor_type, e.event_type, e.note, e.created_at
                   FROM support_ticket_events AS e
                   JOIN support_tickets AS t ON t.ticket_id=e.ticket_id
                   WHERE t.bot_id=? AND t.chat_id=? AND t.ticket_id=?
                   ORDER BY e.event_id DESC LIMIT ?""",
                (bot_id, chat_id, str(ticket_id or "").strip().upper(), limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def recent(self, bot_id: str, chat_id: str, limit: int = 10) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 20))
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT ticket_id, subject, category, status, created_at, updated_at
                   FROM support_tickets
                   WHERE bot_id=? AND chat_id=?
                   ORDER BY created_at DESC, ticket_id DESC LIMIT ?""",
                (bot_id, chat_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]
