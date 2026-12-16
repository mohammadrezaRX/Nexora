"""Scoped, opaque file storage for bot runtime attachments."""
from __future__ import annotations

import hashlib
import mimetypes
import os
import re
import uuid
from pathlib import Path
from typing import Any

from src.storage.database import managed_connection, transaction

MAX_FILE_BYTES = 3 * 1024 * 1024
_ALLOWED_SCOPES = {"bot", "chat", "user"}


class FileStoreError(ValueError):
    pass


class SQLiteFileStore:
    def __init__(self, database_path: Path, storage_root: Path | None = None) -> None:
        self.database_path = Path(database_path)
        self.storage_root = Path(storage_root or (self.database_path.parent / "files"))
        self.storage_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _scope(scope: str, owner_id: str | None) -> tuple[str, str]:
        if scope not in _ALLOWED_SCOPES:
            raise FileStoreError("Unsupported file ownership scope.")
        if scope == "bot":
            return scope, "*"
        if not isinstance(owner_id, str) or not owner_id or len(owner_id) > 128:
            raise FileStoreError("File owner is missing or invalid.")
        return scope, owner_id

    @staticmethod
    def _filename(value: str | None) -> str:
        raw = str(value or "upload.bin").replace("\\", "/").split("/")[-1]
        raw = "".join(ch for ch in raw if ch.isalnum() or ch in "._- ")[:120].strip(" .")
        return raw or "upload.bin"

    def save_bytes(
        self, bot_id: str, scope: str, owner_id: str | None,
        filename: str, mime_type: str | None, data: bytes,
    ) -> dict[str, Any]:
        scope, owner_id = self._scope(scope, owner_id)
        if not isinstance(bot_id, str) or not bot_id or len(bot_id) > 128:
            raise FileStoreError("Bot ID is invalid.")
        if not isinstance(data, bytes) or not data or len(data) > MAX_FILE_BYTES:
            raise FileStoreError("File is empty or exceeds the 3 MiB limit.")
        safe_name = self._filename(filename)
        media_type = str(mime_type or mimetypes.guess_type(safe_name)[0] or "application/octet-stream")[:128]
        file_id = uuid.uuid4().hex
        relative = Path(file_id[:2]) / (file_id + ".blob")
        destination = self.storage_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(".tmp")
        digest = hashlib.sha256(data).hexdigest()
        try:
            temporary.write_bytes(data)
            os.replace(temporary, destination)
            with transaction(self.database_path) as connection:
                connection.execute(
                    """INSERT INTO bot_files
                       (file_id,bot_id,scope_type,scope_id,filename,mime_type,byte_size,sha256,storage_key)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (file_id,bot_id,scope,owner_id,safe_name,media_type,len(data),digest,relative.as_posix()),
                )
        except Exception:
            temporary.unlink(missing_ok=True)
            destination.unlink(missing_ok=True)
            raise
        return {
            "file_id": file_id, "ref": "file://" + file_id, "filename": safe_name,
            "mime_type": media_type, "size": len(data), "sha256": digest,
            "scope": scope, "owner_id": owner_id,
        }

    def get_metadata(
        self, bot_id: str, file_id: str, *, user_id: str | None = None,
        chat_id: str | None = None,
    ) -> dict[str, Any] | None:
        if not isinstance(file_id, str) or not re.fullmatch(r"[a-f0-9]{32}", file_id):
            return None
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                "SELECT * FROM bot_files WHERE bot_id=? AND file_id=?",
                (bot_id,file_id),
            ).fetchone()
        if row is None:
            return None
        allowed = (
            row["scope_type"] == "bot"
            or (row["scope_type"] == "user" and user_id and row["scope_id"] == user_id)
            or (row["scope_type"] == "chat" and chat_id and row["scope_id"] == chat_id)
        )
        if not allowed:
            return None
        return dict(row)

    def read_bytes(self, metadata: dict[str, Any]) -> bytes:
        key = Path(str(metadata.get("storage_key", "")))
        if key.is_absolute() or ".." in key.parts:
            raise FileStoreError("Stored file reference is invalid.")
        path = self.storage_root / key
        data = path.read_bytes()
        if len(data) != int(metadata["byte_size"]):
            raise FileStoreError("Stored file size does not match metadata.")
        return data

    def delete(
        self, bot_id: str, file_id: str, *, user_id: str | None = None,
        chat_id: str | None = None,
    ) -> bool:
        metadata = self.get_metadata(bot_id,file_id,user_id=user_id,chat_id=chat_id)
        if metadata is None:
            return False
        with transaction(self.database_path) as connection:
            connection.execute(
                "DELETE FROM bot_files WHERE bot_id=? AND file_id=?",
                (bot_id,file_id),
            )
        key = Path(metadata["storage_key"])
        path = self.storage_root / key
        path.unlink(missing_ok=True)
        return True

    def exists(self, bot_id: str, file_id: str, *, user_id: str | None = None,
               chat_id: str | None = None) -> bool:
        return self.get_metadata(bot_id,file_id,user_id=user_id,chat_id=chat_id) is not None

    def list_files(self, bot_id: str, scope: str, owner_id: str | None,
                   *, limit: int = 100) -> list[dict[str, Any]]:
        scope, owner_id = self._scope(scope,owner_id)
        if not 1 <= limit <= 100:
            raise FileStoreError("File listing limit is invalid.")
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT file_id,filename,mime_type,byte_size,sha256,scope_type,scope_id,created_at
                   FROM bot_files WHERE bot_id=? AND scope_type=? AND scope_id=?
                   ORDER BY created_at DESC LIMIT ?""",
                (bot_id,scope,owner_id,limit),
            ).fetchall()
        return [dict(row) for row in rows]
