"""Normalized Rubika update models."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class RubikaUpdate:
    event_type: str
    chat_id: str
    new_message: dict[str, Any] | None = None
    updated_message: dict[str, Any] | None = None
    inline_message: dict[str, Any] | None = None
    removed_message_id: str | None = None
    raw: dict[str, Any] | None = None

    @classmethod
    def from_api(cls, payload: dict[str, Any]) -> "RubikaUpdate":
        event_type = payload.get("type")
        chat_id = payload.get("chat_id")
        inline_message = payload.get("inline_message")
        if not isinstance(event_type, str) or not event_type:
            raise ValueError("Update type is missing.")
        if chat_id is None and isinstance(inline_message, dict):
            chat_id = inline_message.get("chat_id")
        if not isinstance(chat_id, str) or not chat_id:
            raise ValueError("Update chat_id is missing.")

        new_message = payload.get("new_message")
        updated_message = payload.get("updated_message")
        removed_message_id = payload.get("removed_message_id")

        if new_message is not None and not isinstance(new_message, dict):
            raise ValueError("Update new_message has an invalid shape.")
        if updated_message is not None and not isinstance(updated_message, dict):
            raise ValueError("Update updated_message has an invalid shape.")
        if inline_message is not None and not isinstance(inline_message, dict):
            raise ValueError("Update inline_message has an invalid shape.")
        if removed_message_id is not None and not isinstance(removed_message_id, str):
            raise ValueError("Update removed_message_id has an invalid shape.")

        return cls(
            event_type=event_type,
            chat_id=chat_id,
            new_message=new_message,
            updated_message=updated_message,
            inline_message=inline_message,
            removed_message_id=removed_message_id,
            raw=payload,
        )

    @property
    def message(self) -> dict[str, Any] | None:
        return self.inline_message or self.new_message or self.updated_message

    @property
    def deduplication_key(self) -> str:
        # Hash the complete event so distinct edits to the same message do not collide.
        canonical = json.dumps(self.raw or {}, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
