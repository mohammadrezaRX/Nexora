"""Minimal Rubika Bot API v3 client with secret-safe errors."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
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
        inline_keypad: dict[str, Any] | None = None,
    ) -> str:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if chat_keypad is not None:
            payload["chat_keypad"] = chat_keypad
        if chat_keypad_type is not None:
            payload["chat_keypad_type"] = chat_keypad_type
        if inline_keypad is not None:
            payload["inline_keypad"] = inline_keypad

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


    async def delete_message(self, chat_id: str, message_id: str) -> None:
        """Delete a message from a chat using the bot API."""
        if not isinstance(chat_id, str) or not chat_id or len(chat_id) > 128:
            raise ValueError("Invalid chat ID.")
        if not isinstance(message_id, str) or not message_id or len(message_id) > 128:
            raise ValueError("Invalid message ID.")
        await self.call("deleteMessage", {
            "chat_id": chat_id,
            "message_id": message_id,
        })

    async def get_chat_member(self, chat_id: str, user_id: str) -> dict[str, Any]:
        """Return one member record without exposing raw API errors."""
        if not isinstance(chat_id, str) or not chat_id or len(chat_id) > 128:
            raise ValueError("Invalid chat ID.")
        if not isinstance(user_id, str) or not user_id or len(user_id) > 128:
            raise ValueError("Invalid user ID.")
        response = await self.call("getChatMember", {
            "chat_id": chat_id,
            "user_id": user_id,
        })
        data = response.get("data")
        if not isinstance(data, dict):
            raise RubikaAPIError("Rubika getChatMember response is missing member data.")
        member = (
            data.get("chat_member") or data.get("member")
            or data.get("chatMember") or data
        )
        if not isinstance(member, dict):
            raise RubikaAPIError("Rubika getChatMember response contains invalid member data.")
        return member

    async def is_chat_admin(self, chat_id: str, user_id: str) -> bool:
        """Check admin status; callers should treat API failures as no permission."""
        member = await self.get_chat_member(chat_id, user_id)
        status = str(member.get("status", "")).strip().lower()
        role = str(member.get("role", "")).strip().lower()
        return (
            status in {"creator", "administrator", "admin", "owner"}
            or role in {"creator", "administrator", "admin", "owner"}
            or member.get("is_admin") is True
            or member.get("can_manage_chat") is True
        )

    async def get_chat_member_count(self, chat_id: str) -> int:
        """Return the member count for a group or channel."""
        if not isinstance(chat_id, str) or not chat_id or len(chat_id) > 128:
            raise ValueError("Invalid chat ID.")
        response = await self.call("getChatMemberCount", {"chat_id": chat_id})
        data = response.get("data")
        if isinstance(data, dict):
            value = data.get("member_count", data.get("count"))
        else:
            value = data
        if isinstance(value, bool):
            raise RubikaAPIError("Rubika returned an invalid member count.")
        try:
            count = int(value)
        except (TypeError, ValueError):
            raise RubikaAPIError("Rubika returned an invalid member count.") from None
        if count < 0:
            raise RubikaAPIError("Rubika returned an invalid member count.")
        return count

    async def get_chat_administrators(self, chat_id: str) -> list[dict[str, Any]]:
        """Return the administrators of a chat."""
        if not isinstance(chat_id, str) or not chat_id or len(chat_id) > 128:
            raise ValueError("Invalid chat ID.")
        response = await self.call("getChatAdministrators", {"chat_id": chat_id})
        data = response.get("data")
        if isinstance(data, list):
            admins = data
        elif isinstance(data, dict):
            admins = (
                data.get("administrators") or data.get("admins")
                or data.get("members") or data.get("chat_members")
            )
        else:
            admins = None
        if not isinstance(admins, list) or not all(isinstance(item, dict) for item in admins):
            raise RubikaAPIError("Rubika returned an invalid administrator list.")
        return admins

    async def ban_chat_member(self, chat_id: str, user_id: str) -> None:
        """Ban a group member. The bot must have the required group permission."""
        if not isinstance(chat_id, str) or not chat_id or len(chat_id) > 128:
            raise ValueError("Invalid chat ID.")
        if not isinstance(user_id, str) or not user_id or len(user_id) > 128:
            raise ValueError("Invalid user ID.")
        await self.call("banChatMember", {
            "chat_id": chat_id,
            "user_id": user_id,
        })

    async def unban_chat_member(self, chat_id: str, user_id: str) -> None:
        """Lift a previous member ban."""
        if not isinstance(chat_id, str) or not chat_id or len(chat_id) > 128:
            raise ValueError("Invalid chat ID.")
        if not isinstance(user_id, str) or not user_id or len(user_id) > 128:
            raise ValueError("Invalid user ID.")
        await self.call("unbanChatMember", {
            "chat_id": chat_id,
            "user_id": user_id,
        })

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

    async def send_file(
        self, chat_id: str, filename: str, mime_type: str, data: bytes,
        *, max_bytes: int = 3 * 1024 * 1024,
    ) -> str:
        """Upload a bounded file through Rubika's upload URL, then send it by file_id."""
        if not isinstance(chat_id, str) or not chat_id or len(chat_id) > 128:
            raise ValueError("Invalid destination chat ID.")
        if not isinstance(data, bytes) or not data or len(data) > max_bytes or max_bytes > 3 * 1024 * 1024:
            raise ValueError("File is empty or exceeds the supported size limit.")
        safe_name = str(filename or "file.bin").replace("\\\\", "/").split("/")[-1]
        safe_name = "".join(ch for ch in safe_name if ch.isalnum() or ch in "._- ")[:120].strip(" .") or "file.bin"
        media_type = str(mime_type or "application/octet-stream")[:128]

        upload_info = await self.call("requestSendFile", {"type": "File"})
        upload_data = upload_info.get("data")
        upload_url = upload_data.get("upload_url") if isinstance(upload_data, dict) else None
        parsed = urlparse(upload_url) if isinstance(upload_url, str) else None
        if parsed is None or parsed.scheme != "https" or not parsed.netloc:
            raise RubikaAPIError("Rubika did not return a valid secure upload URL.")

        boundary = "----Nexora" + uuid.uuid4().hex
        disposition_name = safe_name.replace('"', "")
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{disposition_name}"\r\n'
            f"Content-Type: {media_type}\r\n\r\n"
        ).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("ascii")

        def upload() -> dict[str, Any]:
            request = Request(
                upload_url, data=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                method="POST",
            )
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    final_url = urlparse(response.geturl())
                    if final_url.scheme != "https":
                        raise RubikaAPIError("Rubika upload did not remain on HTTPS.")
                    raw = response.read(64 * 1024)
            except RubikaAPIError:
                raise
            except Exception:
                raise RubikaAPIError("Could not upload the file to Rubika.") from None
            try:
                result = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise RubikaAPIError("Rubika upload returned an unreadable response.") from None
            if not isinstance(result, dict):
                raise RubikaAPIError("Rubika upload returned an unexpected response.")
            if result.get("status") not in (None, "OK"):
                raise RubikaAPIError("Rubika rejected the file upload.")
            data_result = result.get("data")
            file_id = (
                data_result.get("file_id") if isinstance(data_result, dict)
                else result.get("file_id")
            )
            if not isinstance(file_id, str) or not file_id:
                raise RubikaAPIError("Rubika upload response is missing file_id.")
            return {"file_id": file_id}

        uploaded = await asyncio.to_thread(upload)
        sent = await self.call("sendFile", {
            "chat_id": chat_id,
            "file_id": uploaded["file_id"],
            "type": "File",
        })
        result = sent.get("data")
        message_id = result.get("message_id") if isinstance(result, dict) else None
        if not isinstance(message_id, str) or not message_id:
            raise RubikaAPIError("Rubika sendFile response is missing message_id.")
        return message_id
