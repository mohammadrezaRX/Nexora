"""Securely validate and register a user's Rubika bot credential."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from src.rubika.client import RubikaClient
from src.storage.database import managed_connection, transaction


@dataclass(frozen=True, slots=True)
class ConnectedBot:
    bot_id: str
    platform_bot_id: str
    username: str | None
    display_name: str


class BotConnectionError(RuntimeError):
    pass


class BotConnectionService:
    def __init__(self, database_path: Path, vault, client_factory: Callable[[str], RubikaClient] = RubikaClient):
        self.database_path = database_path
        self.vault = vault
        self.client_factory = client_factory

    async def connect_pending_draft(self, chat_id: str, token: str) -> ConnectedBot:
        token = token.strip()
        if not token or "\n" in token or "\r" in token:
            raise BotConnectionError("توکن باید یک مقدار تک‌خطی و غیرخالی باشد.")

        with managed_connection(self.database_path) as connection:
            session = connection.execute(
                """SELECT owner_user_id, step, display_name
                   FROM bot_creation_sessions WHERE chat_id = ?""",
                (chat_id,),
            ).fetchone()
        if session is None or session["step"] != "awaiting_token" or not session["display_name"]:
            raise BotConnectionError("پیش‌نویس معتبری برای این شناسهٔ گفتگو پیدا نشد.")

        with managed_connection(self.database_path) as connection:
            owned_count = connection.execute(
                "SELECT COUNT(*) FROM bots WHERE owner_user_id=? AND status != 'deleted'",
                (session["owner_user_id"],),
            ).fetchone()[0]
        if owned_count >= 10:
            raise BotConnectionError("هر کاربر فعلاً حداکثر ۱۰ ربات می‌تواند ثبت کند.")

        # Validate before creating any persistent bot record. RubikaClient errors are sanitized.
        try:
            identity = await self.client_factory(token).get_me()
        except Exception as exc:
            from src.rubika.client import RubikaAPIError
            if isinstance(exc, RubikaAPIError):
                raise BotConnectionError(str(exc)) from None
            raise

        platform_bot_id = identity.get("bot_id")
        username = identity.get("username")
        if not isinstance(platform_bot_id, str) or not platform_bot_id.strip():
            raise BotConnectionError("پاسخ getMe شناسهٔ معتبر ربات را برنگرداند.")
        if username is not None and not isinstance(username, str):
            username = None

        bot_id = str(uuid.uuid4())
        credential_id = str(uuid.uuid4())
        entry_node_id = "trigger_message"
        end_node_id = "flow_end"
        self.vault.save(credential_id, token)
        try:
            with transaction(self.database_path) as connection:
                # Re-check the draft inside the write transaction to prevent stale/racing sessions.
                current = connection.execute(
                    """SELECT owner_user_id, step, display_name
                       FROM bot_creation_sessions WHERE chat_id = ?""",
                    (chat_id,),
                ).fetchone()
                if current is None or current["step"] != "awaiting_token":
                    raise BotConnectionError("پیش‌نویس تغییر کرده یا قبلاً تکمیل شده است.")
                if current["owner_user_id"] != session["owner_user_id"] or current["display_name"] != session["display_name"]:
                    raise BotConnectionError("پیش‌نویس هنگام اتصال تغییر کرده است؛ دوباره تلاش کن.")
                duplicate = connection.execute(
                    """SELECT owner_user_id, display_name, status
                       FROM bots WHERE platform_bot_id = ?""",
                    (platform_bot_id,),
                ).fetchone()
                if duplicate:
                    if duplicate["owner_user_id"] == current["owner_user_id"]:
                        status_labels = {
                            "active": "فعال",
                            "disabled": "غیرفعال",
                            "expired": "منقضی",
                            "deleted": "حذف‌شده",
                        }
                        status = status_labels.get(duplicate["status"], "نامشخص")
                        raise BotConnectionError(
                            f"این ربات از قبل در Bot Builder ثبت شده است: "
                            f"«{duplicate['display_name']}» — {status}. "
                            "برای مدیریت آن از بخش «ربات‌های من» استفاده کن؛ "
                            "برای ساخت ربات دیگر باید توکن ربات متفاوتی وارد کنی."
                        )
                    raise BotConnectionError(
                        "این ربات قبلاً به حساب دیگری در Bot Builder متصل شده است."
                    )

                owned_count = connection.execute(
                    "SELECT COUNT(*) FROM bots WHERE owner_user_id=? AND status != 'deleted'",
                    (current["owner_user_id"],),
                ).fetchone()[0]
                if owned_count >= 10:
                    raise BotConnectionError("هر کاربر فعلاً حداکثر ۱۰ ربات می‌تواند ثبت کند.")

                connection.execute(
                    "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
                    (current["owner_user_id"],),
                )
                connection.execute(
                    """INSERT INTO bots
                       (bot_id, owner_user_id, display_name, platform_bot_id, status, credential_id)
                       VALUES (?, ?, ?, ?, 'disabled', ?)""",
                    (bot_id, current["owner_user_id"], current["display_name"], platform_bot_id, credential_id),
                )
                connection.execute(
                    """INSERT INTO bot_versions
                       (bot_id, version, entry_node_id, version_status)
                       VALUES (?, 1, ?, 'draft')""",
                    (bot_id, entry_node_id),
                )
                connection.executemany(
                    """INSERT INTO bot_nodes (bot_id, version, node_id, node_kind, config_json)
                       VALUES (?, 1, ?, ?, '{}')""",
                    ((bot_id, entry_node_id, "trigger.message"), (bot_id, end_node_id, "flow.end")),
                )
                connection.execute(
                    """INSERT INTO bot_edges
                       (bot_id, version, source_node_id, output_key, target_node_id)
                       VALUES (?, 1, ?, 'next', ?)""",
                    (bot_id, entry_node_id, end_node_id),
                )
                connection.execute("DELETE FROM bot_creation_sessions WHERE chat_id = ?", (chat_id,))
        except Exception:
            self.vault.delete(credential_id)
            raise

        return ConnectedBot(
            bot_id=bot_id,
            platform_bot_id=platform_bot_id,
            username=username,
            display_name=session["display_name"],
        )
