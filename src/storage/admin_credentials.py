"""Per-bot owner trigger credential storage with salted scrypt hashes."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from src.storage.database import managed_connection, transaction

_CODE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_SCRYPT_N = 1 << 14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SCRYPT_MAXMEM = 64 * 1024 * 1024


class AdminCredentialError(ValueError):
    """Invalid owner trigger credential."""


def validate_admin_code(code: str) -> str:
    if not isinstance(code, str) or not _CODE.fullmatch(code):
        raise AdminCredentialError(
            "کد مالک باید ۳۲ تا ۱۲۸ نویسهٔ لاتین از حروف، عدد، _ یا - باشد."
        )
    return code


def _derive(code: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        code.encode("ascii"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R,
        p=_SCRYPT_P, dklen=_SCRYPT_DKLEN, maxmem=_SCRYPT_MAXMEM,
    )


class SQLiteAdminCredentialStore:
    """Stores only salted code hashes; ownership remains in bots.owner_user_id."""

    def __init__(self, database_path):
        self.database_path = database_path

    def set_code(self, bot_id: str, code: str) -> None:
        if not isinstance(bot_id, str) or not bot_id.strip() or len(bot_id) > 128:
            raise AdminCredentialError("شناسهٔ ربات معتبر نیست.")
        secret = validate_admin_code(code)
        salt = secrets.token_bytes(16)
        digest = _derive(secret, salt)
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO bot_admin_credentials
                   (bot_id, code_salt, code_hash, hash_n, hash_r, hash_p,
                    is_active, failed_attempts, locked_until)
                   VALUES (?, ?, ?, ?, ?, ?, 1, 0, NULL)
                   ON CONFLICT(bot_id) DO UPDATE SET
                     code_salt=excluded.code_salt, code_hash=excluded.code_hash,
                     hash_n=excluded.hash_n, hash_r=excluded.hash_r, hash_p=excluded.hash_p,
                     is_active=1, failed_attempts=0, locked_until=NULL,
                     updated_at=CURRENT_TIMESTAMP""",
                (bot_id.strip(), salt, digest, _SCRYPT_N, _SCRYPT_R, _SCRYPT_P),
            )

    def verify_code(self, bot_id: str, code: str) -> bool:
        if not isinstance(bot_id, str) or not bot_id.strip():
            return False
        if not isinstance(code, str) or not _CODE.fullmatch(code):
            return False
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT code_salt, code_hash, hash_n, hash_r, hash_p,
                          failed_attempts, locked_until, is_active
                   FROM bot_admin_credentials
                   WHERE bot_id=? AND (locked_until IS NULL OR locked_until <= CURRENT_TIMESTAMP)""",
                (bot_id.strip(),),
            ).fetchone()
        if row is None or not row["is_active"] or row["locked_until"] is not None:
            return False
        try:
            candidate = hashlib.scrypt(
                code.encode("ascii"), salt=bytes(row["code_salt"]),
                n=int(row["hash_n"]), r=int(row["hash_r"]), p=int(row["hash_p"]),
                dklen=len(row["code_hash"]), maxmem=_SCRYPT_MAXMEM,
            )
        except (ValueError, TypeError):
            return False
        matched = hmac.compare_digest(candidate, bytes(row["code_hash"]))
        with transaction(self.database_path) as connection:
            if matched:
                connection.execute(
                    "UPDATE bot_admin_credentials SET failed_attempts=0, locked_until=NULL WHERE bot_id=?",
                    (bot_id.strip(),),
                )
            else:
                connection.execute(
                    """UPDATE bot_admin_credentials
                       SET failed_attempts=failed_attempts+1,
                           locked_until=CASE WHEN failed_attempts+1 >= 5
                               THEN datetime('now', '+5 minutes') ELSE locked_until END
                       WHERE bot_id=?""",
                    (bot_id.strip(),),
                )
        return matched

    def set_active(self, bot_id: str, enabled: bool) -> bool:
        if type(enabled) is not bool:
            raise AdminCredentialError("Admin trigger state must be boolean.")
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                """UPDATE bot_admin_credentials SET is_active=?, failed_attempts=0,
                   locked_until=NULL, updated_at=CURRENT_TIMESTAMP WHERE bot_id=?""",
                (int(enabled), bot_id),
            )
        return cursor.rowcount == 1
