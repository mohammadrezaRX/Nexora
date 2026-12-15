"""Isolated preview sessions that execute the production BotEngine.

This module deliberately contains no Rubika client or network adapter. Each
session receives its own in-memory state store and a recording message sender.
"""

from __future__ import annotations

import asyncio
import copy
import secrets
import time
from dataclasses import dataclass, replace
from typing import Any

from src.engine.models import BotDefinition
from src.engine.runtime import BotEngine, ExecutionResult
from src.engine.registry import build_builtin_registry
from src.engine.validation import validate_definition
from src.storage.data_store import InMemoryDataStore
from src.storage.access_control import InMemoryAccessControlStore


@dataclass(frozen=True, slots=True)
class PreviewEvent:
    event_id: str
    direction: str
    kind: str
    text: str = ""
    rows: tuple[tuple[str, ...], ...] = ()
    button_ids: tuple[tuple[str, ...], ...] = ()
    metadata: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class PreviewTurn:
    input_event: PreviewEvent
    output_events: tuple[PreviewEvent, ...]
    result: ExecutionResult


class InMemoryPreviewState:
    """ConversationStateStore-compatible state scoped to one preview session."""

    def __init__(self) -> None:
        self._values: dict[tuple[str, str], dict[str, Any]] = {}
        self._expires: dict[tuple[str, str, str], float] = {}

    def load(self, bot_id: str, chat_id: str) -> dict[str, Any]:
        values = self._values.get((bot_id, chat_id), {})
        now = time.monotonic()
        for key in tuple(values):
            expires_at = self._expires.get((bot_id, chat_id, key))
            if expires_at is not None and expires_at <= now:
                values.pop(key, None)
                self._expires.pop((bot_id, chat_id, key), None)
        return copy.deepcopy(values)

    def set(self, bot_id: str, chat_id: str, key: str, value: Any,
            ttl_seconds: int | None = 86400) -> None:
        self._values.setdefault((bot_id, chat_id), {})[key] = copy.deepcopy(value)
        expiry_key = (bot_id, chat_id, key)
        if ttl_seconds is None or ttl_seconds == -1:
            self._expires.pop(expiry_key, None)
        else:
            self._expires[expiry_key] = time.monotonic() + max(0, ttl_seconds)

    def delete(self, bot_id: str, chat_id: str, key: str) -> None:
        self._values.get((bot_id, chat_id), {}).pop(key, None)
        self._expires.pop((bot_id, chat_id, key), None)

    def load_user(self, bot_id: str, sender_id: str) -> dict[str, Any]:
        return self.load(bot_id, "__nexora_user__:" + sender_id)

    def set_user(self, bot_id: str, sender_id: str, key: str, value: Any,
                 ttl_seconds: int | None = 86400) -> None:
        self.set(bot_id, "__nexora_user__:" + sender_id, key, value, ttl_seconds)

    def delete_user(self, bot_id: str, sender_id: str, key: str) -> None:
        self.delete(bot_id, "__nexora_user__:" + sender_id, key)

    def clear(self) -> None:
        self._values.clear()
        self._expires.clear()


class _PreviewSender:
    def __init__(self, session: "PreviewSession") -> None:
        self.session = session

    async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
        return self.session._record_output("text", text)

    async def send_keypad(self, bot_id: str, chat_id: str, text: str,
                          rows: list[list[str]],
                          button_ids: list[list[str]] | None = None) -> str:
        return self.session._record_output(
            "keypad",
            text,
            tuple(tuple(str(cell) for cell in row) for row in rows),
            tuple(tuple(str(item) for item in row) for row in (button_ids or [])),
        )

    async def remove_keypad(self, bot_id: str, chat_id: str) -> None:
        self.session._record_output("keypad_removed", "")


class PreviewSession:
    """One isolated conversation executing a validated production definition."""

    def __init__(self, definition: BotDefinition, session_id: str | None = None) -> None:
        validate_definition(definition, build_builtin_registry())
        self.session_id = session_id or secrets.token_urlsafe(18)
        # Unique bot/chat IDs isolate conversation, user and bot-scoped variables.
        self.bot_id = "preview_" + self.session_id
        self.definition = replace(copy.deepcopy(definition), bot_id=self.bot_id)
        self.chat_id = "preview_chat_" + self.session_id
        self.sender_id = "preview_user_" + self.session_id
        self.state = InMemoryPreviewState()
        self.data_store = InMemoryDataStore()
        self.access_control_store = InMemoryAccessControlStore()
        self.events: list[PreviewEvent] = []
        self.turns: list[PreviewTurn] = []
        self._event_counter = 0
        self._lock = asyncio.Lock()
        self.engine = BotEngine(
            sender=_PreviewSender(self),
            conversation_store=self.state,
            data_store=self.data_store,
            access_control_store=self.access_control_store,
        )

    def _next_id(self) -> str:
        self._event_counter += 1
        return f"{self.session_id}:{self._event_counter}"

    def _record_output(self, kind: str, text: str,
                       rows: tuple[tuple[str, ...], ...] = (),
                       button_ids: tuple[tuple[str, ...], ...] = ()) -> str:
        event_id = self._next_id()
        self.events.append(PreviewEvent(
            event_id=event_id,
            direction="out",
            kind=kind,
            text=str(text),
            rows=rows,
            button_ids=button_ids,
        ))
        return event_id

    async def submit_message(self, text: str = "", *, button_id: str | None = None) -> PreviewTurn:
        if not isinstance(text, str) or len(text) > 4096:
            raise ValueError("Preview message must be text with at most 4096 characters.")
        if button_id is not None and (
            not isinstance(button_id, str) or len(button_id) > 64
            or not button_id.isascii() or not button_id.isidentifier()
        ):
            raise ValueError("Preview button ID is invalid.")
        if not text.strip() and button_id is None:
            raise ValueError("A preview turn requires text or a button ID.")

        async with self._lock:
            input_event = PreviewEvent(
                event_id=self._next_id(), direction="in",
                kind="button" if button_id else "text", text=text,
                metadata=(("button_id", button_id),) if button_id else (),
            )
            self.events.append(input_event)
            output_start = len(self.events)
            result = await self.engine.execute(
                self.definition,
                chat_id=self.chat_id,
                message_text=text,
                sender_id=self.sender_id,
                message_id=input_event.event_id,
                button_id=button_id,
                update_id=input_event.event_id,
            )
            turn = PreviewTurn(
                input_event=input_event,
                output_events=tuple(self.events[output_start:]),
                result=result,
            )
            self.turns.append(turn)
            return turn

    async def reset(self) -> None:
        async with self._lock:
            self.state.clear()
            self.events.clear()
            self.turns.clear()
            self._event_counter = 0
            self.engine.last_variable_snapshot = {
                "execution": {}, "user": {}, "bot": {},
            }

    def variable_snapshot(self) -> dict[str, dict[str, Any]]:
        """Return latest execution values and persistent Preview scopes."""
        latest = self.engine.last_variable_snapshot
        return {
            "execution": copy.deepcopy(latest.get("execution", {})),
            "conversation": self.state.load(self.bot_id, self.chat_id),
            "user": self.state.load_user(self.bot_id, self.sender_id),
            "bot": self.state.load(self.bot_id, "__nexora_bot_scope__"),
        }


class PreviewSessionManager:
    def __init__(self) -> None:
        self._sessions: dict[str, PreviewSession] = {}

    def create(self, definition: BotDefinition) -> PreviewSession:
        session = PreviewSession(definition)
        self._sessions[session.session_id] = session
        return session

    def create_from_nxb(self, package_bytes: bytes) -> PreviewSession:
        from src.engine.nxb_package import decode_nxb
        return self.create(decode_nxb(package_bytes))

    def get(self, session_id: str) -> PreviewSession:
        try:
            return self._sessions[session_id]
        except KeyError:
            raise KeyError("Preview session was not found.") from None

    async def reset(self, session_id: str) -> None:
        await self.get(session_id).reset()

    def close(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def close_all(self) -> None:
        self._sessions.clear()
