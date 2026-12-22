"""Load published active bots and dispatch their updates to isolated engines."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from pathlib import Path
from typing import Callable

from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine
from src.engine.validation import validate_definition
from src.app.message_format import clean_text
from src.rubika.client import RubikaClient
from src.rubika.models import RubikaUpdate
from src.security.credential_vault import CredentialVaultError
from src.storage.database import managed_connection
from src.storage.execution_recorder import SQLiteExecutionRecorder
from src.storage.conversation_state import SQLiteConversationStateStore
from src.storage.support_tickets import SQLiteSupportTicketStore
from src.storage.record_store import SQLiteGenericRecordStore
from src.storage.file_store import SQLiteFileStore
from src.storage.data_store import SQLiteDataStore
from src.storage.access_control import SQLiteAccessControlStore
from src.storage.capability_store import SQLiteCapabilityStore
from src.storage.template_settings import SQLiteTemplateSettingsStore
from src.engine.capabilities import detect_capabilities


logger = logging.getLogger(__name__)


class RubikaTextSender:
    """Routes engine send operations through the owning bot's API client."""

    def __init__(self, clients: dict[str, RubikaClient]) -> None:
        self._clients = clients

    async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.send_message(chat_id, clean_text(text))

    async def send_keypad(self, bot_id: str, chat_id: str, text: str, rows: list[list[str]], button_ids: list[list[str]] | None = None) -> str:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        keypad_rows = []
        for row_index, row in enumerate(rows):
            buttons = []
            for column_index, label in enumerate(row):
                supplied_id = None
                if button_ids and row_index < len(button_ids) and column_index < len(button_ids[row_index]):
                    supplied_id = button_ids[row_index][column_index]
                buttons.append({
                    "id": supplied_id or f"nx_{row_index}_{column_index}",
                    "type": "Simple",
                    "button_text": label,
                })
            keypad_rows.append({"buttons": buttons})
        return await client.send_message(
            chat_id, clean_text(text),
            chat_keypad={"rows": keypad_rows},
            chat_keypad_type="New",
        )

    async def send_inline_keypad(
        self, bot_id: str, chat_id: str, text: str,
        rows: list[list[str]], button_ids: list[list[str]] | None = None,
    ) -> str:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        keypad_rows = []
        for row_index, row in enumerate(rows):
            buttons = []
            for column_index, label in enumerate(row):
                supplied_id = None
                if button_ids and row_index < len(button_ids) and column_index < len(button_ids[row_index]):
                    supplied_id = button_ids[row_index][column_index]
                buttons.append({
                    "id": supplied_id or f"nxi_{row_index}_{column_index}",
                    "type": "Simple",
                    "button_text": label,
                })
            keypad_rows.append({"buttons": buttons})
        return await client.send_message(
            chat_id, clean_text(text),
            inline_keypad={"rows": keypad_rows},
        )

    async def remove_keypad(self, bot_id: str, chat_id: str) -> None:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        await client.remove_chat_keypad(chat_id)

    async def is_chat_admin(self, bot_id: str, chat_id: str, user_id: str) -> bool:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.is_chat_admin(chat_id, user_id)

    async def delete_message(self, bot_id: str, chat_id: str, message_id: str) -> None:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        await client.delete_message(chat_id, message_id)

    async def ban_chat_member(self, bot_id: str, chat_id: str, user_id: str) -> None:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        await client.ban_chat_member(chat_id, user_id)

    async def unban_chat_member(self, bot_id: str, chat_id: str, user_id: str) -> None:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        await client.unban_chat_member(chat_id, user_id)

    async def get_chat_member(self, bot_id: str, chat_id: str, user_id: str) -> dict:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.get_chat_member(chat_id, user_id)

    async def get_chat_member_count(self, bot_id: str, chat_id: str) -> int:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.get_chat_member_count(chat_id)

    async def get_chat_administrators(self, bot_id: str, chat_id: str) -> list[dict]:
        client = self._clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.get_chat_administrators(chat_id)


class ActiveBotRuntime:
    """A validated, published bot definition paired with its own API client."""

    def __init__(
        self,
        database_path: Path,
        vault,
        *,
        client_factory: Callable[[str], RubikaClient] = RubikaClient,
        engine_factory: Callable = BotEngine,
        execution_recorder=None,
    ) -> None:
        self.database_path = database_path
        self.vault = vault
        self.client_factory = client_factory
        self.engine_factory = engine_factory
        self.execution_recorder = execution_recorder or SQLiteExecutionRecorder(database_path)
        self.conversation_store = SQLiteConversationStateStore(database_path)
        self.support_store = SQLiteSupportTicketStore(database_path)
        self.generic_record_store = SQLiteGenericRecordStore(database_path)
        self.file_store = SQLiteFileStore(database_path)
        self.data_store = SQLiteDataStore(database_path)
        self.access_control_store = SQLiteAccessControlStore(database_path)
        self.template_settings_store = SQLiteTemplateSettingsStore(database_path)
        self.capability_store = SQLiteCapabilityStore(database_path)
        self.clients: dict[str, RubikaClient] = {}
        self.platform_ids: dict[str, str] = {}
        self.engines: dict[str, BotEngine] = {}
        self.operator_chat_ids: dict[str, set[str]] = {}

    def load(self, bot_id: str | None = None) -> tuple[str, ...]:
        """Load only active bots with a published active version.

        A single broken credential or graph is logged and skipped; it must not
        prevent the central bot or other customer bots from starting.
        """
        if bot_id is None:
            for loaded_id in tuple(self.clients):
                self.unload(loaded_id)
        else:
            self.unload(bot_id)

        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT b.bot_id, b.platform_bot_id, b.credential_id,
                       b.active_version, v.entry_node_id
                FROM bots AS b
                JOIN bot_versions AS v
                  ON v.bot_id = b.bot_id AND v.version = b.active_version
                WHERE (? IS NULL OR b.bot_id = ?)
                  AND b.status = 'active'
                  AND b.active_version IS NOT NULL
                  AND v.version_status = 'published'
                  AND b.credential_id IS NOT NULL
                ORDER BY b.created_at, b.bot_id
                """,
                (bot_id, bot_id),
            ).fetchall()

            definitions: list[tuple[str, str, str, BotDefinition]] = []
            for row in rows:
                node_rows = connection.execute(
                    """
                    SELECT node_id, node_kind, config_json
                    FROM bot_nodes WHERE bot_id = ? AND version = ?
                    ORDER BY rowid
                    """,
                    (row["bot_id"], row["active_version"]),
                ).fetchall()
                edge_rows = connection.execute(
                    """
                    SELECT source_node_id, output_key, target_node_id
                    FROM bot_edges WHERE bot_id = ? AND version = ?
                    ORDER BY rowid
                    """,
                    (row["bot_id"], row["active_version"]),
                ).fetchall()
                try:
                    nodes = tuple(
                        Node(
                            node_id=item["node_id"],
                            kind=item["node_kind"],
                            config=json.loads(item["config_json"]),
                        )
                        for item in node_rows
                    )
                    edges = tuple(
                        Edge(
                            source_node_id=item["source_node_id"],
                            output_key=item["output_key"],
                            target_node_id=item["target_node_id"],
                        )
                        for item in edge_rows
                    )
                    definition = BotDefinition(
                        bot_id=row["bot_id"],
                        version=row["active_version"],
                        entry_node_id=row["entry_node_id"],
                        nodes=nodes,
                        edges=edges,
                    )
                    from src.engine.registry import build_builtin_registry
                    validate_definition(definition, build_builtin_registry())
                    definitions.append((
                        row["bot_id"], row["platform_bot_id"],
                        row["credential_id"], definition,
                    ))
                except Exception as exc:
                    logger.warning(
                        "Skipped bot %s: invalid published graph (%s)",
                        row["bot_id"], type(exc).__name__,
                    )

        loaded: list[str] = []
        for bot_id, platform_bot_id, credential_id, definition in definitions:
            try:
                token = self.vault.load(credential_id)
                client = self.client_factory(token)
                self.clients[bot_id] = client
                self.platform_ids[bot_id] = platform_bot_id
                loaded.append(bot_id)
            except (CredentialVaultError, OSError, ValueError) as exc:
                logger.warning(
                    "Skipped bot %s: credential unavailable (%s)",
                    bot_id, type(exc).__name__,
                )

        sender = RubikaTextSender(self.clients)
        for bot_id in loaded:
            definition = next(item[3] for item in definitions if item[0] == bot_id)
            self.operator_chat_ids[bot_id] = {
                chat_id
                for node in definition.nodes
                if node.kind == "support.handoff"
                for chat_id in [str(node.config.get("operator_chat_id") or "").strip()]
                if chat_id
            }
            self.capability_store.sync(bot_id, detect_capabilities(definition))
            self.engines[bot_id] = self.engine_factory(
                sender,
                recorder=self.execution_recorder,
                conversation_store=self.conversation_store,
                support_store=self.support_store,
                generic_record_store=self.generic_record_store,
                data_store=self.data_store,
                access_control_store=self.access_control_store,
                template_settings_store=self.template_settings_store,
                file_store=self.file_store,
                file_downloader=self._download_file,
                file_sender=self._send_file,
            )
        return tuple(loaded)

    async def _download_file(self, bot_id: str, file_id: str, max_bytes: int) -> bytes:
        client = self.clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.download_file(file_id, max_bytes=max_bytes)

    async def _send_file(
        self, bot_id: str, chat_id: str, filename: str, mime_type: str, data: bytes,
    ) -> str:
        client = self.clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.send_file(chat_id, filename, mime_type, data)

    def unload(self, bot_id: str) -> None:
        """Forget a bot's in-memory client and engine after it is disabled or deleted."""
        self.clients.pop(bot_id, None)
        self.platform_ids.pop(bot_id, None)
        self.engines.pop(bot_id, None)
        self.operator_chat_ids.pop(bot_id, None)

    async def __call__(self, bot_id: str, update: RubikaUpdate) -> None:
        engine = self.engines.get(bot_id)
        if engine is None or update.event_type not in {"NewMessage", "ReceiveInlineMessage", "InlineMessage"}:
            return
        message = (
            update.inline_message
            if update.event_type in {"ReceiveInlineMessage", "InlineMessage"}
            else update.new_message
        )
        if not isinstance(message, dict):
            return
        if str(message.get("sender_id") or "") == self.platform_ids.get(bot_id):
            return
        text = message.get("text")
        if not isinstance(text, str):
            text = ""
        aux_data = message.get("aux_data")
        button_id = aux_data.get("button_id") if isinstance(aux_data, dict) else None
        if not isinstance(button_id, str) or not button_id.strip():
            button_id = None
        attachment = (
            message.get("file") or message.get("document") or message.get("photo")
            or message.get("video") or message.get("audio") or message.get("voice")
        )
        if not isinstance(attachment, dict):
            attachment = {}
        incoming_file_id = message.get("file_id") or attachment.get("file_id")
        if not isinstance(incoming_file_id, str) or not incoming_file_id.strip():
            incoming_file_id = None
        incoming_file_name = message.get("file_name") or attachment.get("file_name") or attachment.get("name")
        incoming_mime_type = message.get("mime_type") or attachment.get("mime_type")
        if not isinstance(incoming_file_name, str): incoming_file_name = None
        if not isinstance(incoming_mime_type, str): incoming_mime_type = None
        if not text.strip() and button_id is None and incoming_file_id is None:
            return

        client = self.clients.get(bot_id)
        operator_chat_id = str(update.chat_id)
        operator_sender_id = str(message.get("sender_id") or "")
        reply_match = re.fullmatch(
            r"/reply\s+(NX-[A-Z0-9]{10})\s+([\s\S]{1,3000})",
            text.strip(), re.IGNORECASE,
        )
        if reply_match:
            ticket_id, reply_text = reply_match.groups()
            saved = await asyncio.to_thread(
                self.support_store.add_operator_reply,
                bot_id, operator_chat_id, operator_sender_id, ticket_id, reply_text,
            )
            if saved is None:
                await client.send_message(
                    operator_chat_id,
                    "این شناسه درخواست به این اپراتور اختصاص ندارد یا دیگر باز نیست.",
                )
                return
            await client.send_message(
                saved["chat_id"],
                f"پاسخ پشتیبان برای درخواست {saved['ticket_id']}:\n{reply_text.strip()}",
            )
            await client.send_message(operator_chat_id, "پاسخ برای کاربر ارسال و در تاریخچه ثبت شد.")
            return

        resolve_match = re.fullmatch(
            r"/resolve\s+(NX-[A-Z0-9]{10})",
            text.strip(), re.IGNORECASE,
        )
        if resolve_match:
            ticket_id = resolve_match.group(1)
            saved = await asyncio.to_thread(
                self.support_store.resolve_for_operator,
                bot_id, operator_chat_id, operator_sender_id, ticket_id,
            )
            if saved is None:
                await client.send_message(
                    operator_chat_id,
                    "این شناسه درخواست به این گفتگوی اپراتور اختصاص ندارد یا دیگر باز نیست.",
                )
            else:
                await client.send_message(
                    saved["chat_id"],
                    f"درخواست {saved['ticket_id']} توسط پشتیبان حل‌شده اعلام شد. اگر هنوز مشکلی داری، درخواست تازه ثبت کن.",
                )
                await client.send_message(operator_chat_id, "درخواست حل‌شده شد و به کاربر اطلاع داده شد.")
            return

        # Messages written by support staff in the shared operator room must not
        # start the customer-facing graph or create accidental support tickets.
        if (
            operator_chat_id in self.operator_chat_ids.get(bot_id, set())
            or await asyncio.to_thread(
                self.support_store.is_operator_chat, bot_id, operator_chat_id,
            )
        ):
            return

        try:
            with managed_connection(self.database_path) as connection:
                row = connection.execute(
                    "SELECT active_version, entry_node_id FROM bots "
                    "JOIN bot_versions ON bot_versions.bot_id = bots.bot_id "
                    "AND bot_versions.version = bots.active_version "
                    "WHERE bots.bot_id = ? AND bots.status = 'active' "
                    "AND bot_versions.version_status = 'published'",
                    (bot_id,),
                ).fetchone()
                if row is None:
                    return
                version = row["active_version"]
                node_rows = connection.execute(
                    "SELECT node_id, node_kind, config_json FROM bot_nodes "
                    "WHERE bot_id = ? AND version = ? ORDER BY rowid",
                    (bot_id, version),
                ).fetchall()
                edge_rows = connection.execute(
                    "SELECT source_node_id, output_key, target_node_id FROM bot_edges "
                    "WHERE bot_id = ? AND version = ? ORDER BY rowid",
                    (bot_id, version),
                ).fetchall()

            definition = BotDefinition(
                bot_id=bot_id,
                version=version,
                entry_node_id=row["entry_node_id"],
                nodes=tuple(
                    Node(item["node_id"], item["node_kind"], json.loads(item["config_json"]))
                    for item in node_rows
                ),
                edges=tuple(
                    Edge(item["source_node_id"], item["output_key"], item["target_node_id"])
                    for item in edge_rows
                ),
            )
            result = await engine.execute(
                definition,
                chat_id=update.chat_id,
                message_text=text,
                sender_id=str(message.get("sender_id")) if message.get("sender_id") is not None else None,
                message_id=str(message.get("message_id")) if message.get("message_id") is not None else None,
                button_id=button_id,
                update_id=update.deduplication_key,
                incoming_file_id=incoming_file_id,
                incoming_file_name=incoming_file_name,
                incoming_mime_type=incoming_mime_type,
            )
            if result.status != "succeeded":
                logger.warning(
                    "Bot execution ended with status=%s code=%s node=%s",
                    result.status, result.error_code, result.failed_node_id,
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Malformed stored JSON or an unexpected adapter error must not crash
            # the poller or expose message contents in logs.
            logger.error(
                "Customer bot event failed safely for bot %s (%s)",
                bot_id, type(exc).__name__,
            )


class UpdateRouter:
    """Route central-builder updates and customer-bot updates separately."""

    def __init__(self, central_bot_id: str, central_handler, customer_handler) -> None:
        self.central_bot_id = central_bot_id
        self.central_handler = central_handler
        self.customer_handler = customer_handler

    async def __call__(self, bot_id: str, update: RubikaUpdate) -> None:
        if bot_id == self.central_bot_id:
            await self.central_handler(bot_id, update)
        else:
            await self.customer_handler(bot_id, update)
