"""Minimal Rubika Bot API v3 client with secret-safe errors."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen


logger = logging.getLogger(__name__)


class RubikaAPIError(RuntimeError):
    """Sanitized API error; never contains the request URL or token."""


@dataclass(frozen=True, slots=True)
class UpdatesPage:
    updates: tuple[dict[str, Any], ...]
    next_offset_id: str | None


class RubikaClient:
    BASE_URL = "https://botapi.rubika.ir/v3"

    def __init__(self, token: str, timeout: float = 15.0) -> None:
        token = token.strip()
        if not token:
            raise ValueError("A non-empty bot token is required.")
        if "/" in token or "\\" in token:
            raise ValueError("The token has an invalid format.")
        self.__token = token
        self.timeout = timeout

    def _post_json_sync(self, method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not method.isascii() or not method.isalnum():
            raise ValueError("Invalid API method name.")

        token_segment = quote(self.__token, safe="")
        url = f"{self.BASE_URL}/{token_segment}/{method}"
        body = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
        request = Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except HTTPError as exc:
            raise RubikaAPIError(f"Rubika HTTP error: {exc.code}") from None
        except (URLError, TimeoutError, OSError):
            raise RubikaAPIError("Could not reach Rubika API; check network and try again.") from None

        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RubikaAPIError("Rubika returned an unreadable response.") from None

        if not isinstance(result, dict):
            raise RubikaAPIError("Rubika returned an unexpected response shape.")

        status = result.get("status")
        if status not in (None, "OK"):
            raise RubikaAPIError("Rubika rejected the API request; verify the token and API status.")

        return result

    async def call(self, method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            return await asyncio.to_thread(self._post_json_sync, method, payload)
        finally:
            elapsed = time.perf_counter() - started
            if method in {"sendMessage", "editChatKeypad"}:
                logger.info("Rubika API %s completed in %.3fs", method, elapsed)
            elif elapsed >= 2.0:
                logger.warning("Slow Rubika API call %s: %.3fs", method, elapsed)

    async def get_me(self) -> dict[str, Any]:
        response = await self.call("getMe")
        data = response.get("data", {})
        if not isinstance(data, dict):
            raise RubikaAPIError("Rubika getMe response is missing its data object.")
        bot = data.get("bot", data)
        if not isinstance(bot, dict):
            raise RubikaAPIError("Rubika getMe response is missing bot information.")
        return bot

    async def get_updates(
        self,
        *,
        offset_id: str | None = None,
        limit: int = 100,
    ) -> UpdatesPage:
        if not 1 <= limit <= 100:
            raise ValueError("Update limit must be between 1 and 100.")
        payload: dict[str, Any] = {"limit": limit}
        if offset_id:
            payload["offset_id"] = offset_id

        response = await self.call("getUpdates", payload)
        data = response.get("data")
        if not isinstance(data, dict):
            raise RubikaAPIError("Rubika getUpdates response is missing its data object.")

        raw_updates = data.get("updates", [])
        if not isinstance(raw_updates, list) or not all(
            isinstance(item, dict) for item in raw_updates
        ):
            raise RubikaAPIError("Rubika returned an invalid updates list.")

        next_offset = data.get("next_offset_id")
        if next_offset is not None and not isinstance(next_offset, str):
            raise RubikaAPIError("Rubika returned an invalid next offset.")

        return UpdatesPage(tuple(raw_updates), next_offset)

    async def send_message(
        self,
        chat_id: str,
        text: str,
        *,
        chat_keypad: dict[str, Any] | None = None,
        chat_keypad_type: str | None = None,
    ) -> str:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if chat_keypad is not None:
            payload["chat_keypad"] = chat_keypad
        if chat_keypad_type is not None:
            payload["chat_keypad_type"] = chat_keypad_type

        response = await self.call("sendMessage", payload)
        data = response.get("data", {})
        if not isinstance(data, dict) or not isinstance(data.get("message_id"), str):
            raise RubikaAPIError("Rubika sendMessage response is missing message_id.")
        logger.info("sendMessage API accepted message and returned message_id")
        return data["message_id"]

    async def edit_chat_keypad(self, chat_id: str, chat_keypad: dict[str, Any]) -> None:
        """Replace the active reply keyboard independently of sending a message."""
        await self.call(
            "editChatKeypad",
            {
                "chat_id": chat_id,
                "chat_keypad_type": "New",
                "chat_keypad": chat_keypad,
            },
        )
        logger.info("editChatKeypad API accepted keypad update")

    async def remove_chat_keypad(self, chat_id: str) -> None:
        """Remove the active reply keyboard."""
        await self.call("editChatKeypad", {
            "chat_id": chat_id,
            "chat_keypad_type": "Remove",
        })
        logger.info("editChatKeypad API accepted keypad removal")


    async def get_file(self, file_id: str) -> str:
        if not isinstance(file_id, str) or not file_id or len(file_id) > 512:
            raise ValueError("Invalid Rubika file ID.")
        response = await self.call("getFile", {"file_id": file_id})
        data = response.get("data")
        url = data.get("download_url") if isinstance(data, dict) else None
        parsed = urlparse(url) if isinstance(url, str) else None
        if parsed is None or parsed.scheme != "https" or not parsed.netloc:
            raise RubikaAPIError("Rubika did not return a valid secure file URL.")
        return url

    async def download_file(self, file_id: str, *, max_bytes: int) -> bytes:
        if not 1 <= max_bytes <= 3 * 1024 * 1024:
            raise ValueError("Invalid download size limit.")
        url = await self.get_file(file_id)

        def download() -> bytes:
            request = Request(url, headers={"User-Agent": "NEXORA-Engine/1.0"})
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    final_url = urlparse(response.geturl())
                    if final_url.scheme != "https":
                        raise RubikaAPIError("Rubika file download did not remain on HTTPS.")
                    declared = response.headers.get("Content-Length")
                    if declared:
                        try:
                            if int(declared) > max_bytes:
                                raise RubikaAPIError("The uploaded file exceeds the size limit.")
                        except ValueError:
                            raise RubikaAPIError("Rubika returned an invalid file size.") from None
                    chunks = bytearray()
                    while True:
                        chunk = response.read(min(65536, max_bytes + 1 - len(chunks)))
                        if not chunk:
                            break
                        chunks.extend(chunk)
                        if len(chunks) > max_bytes:
                            raise RubikaAPIError("The uploaded file exceeds the size limit.")
                    return bytes(chunks)
            except RubikaAPIError:
                raise
            except Exception:
                raise RubikaAPIError("Could not download the file from Rubika.") from None

        return await asyncio.to_thread(download)
