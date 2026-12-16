"""Per-bot owner trigger credential storage with salted scrypt hashes."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from src.storage.database import managed_connection, transaction

_CODE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_TRANSFER_TOKEN = re.compile(r"^[A-Za-z0-9_-]{32,64}$")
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
        if row is None or not row["is_active"]:
            return False
        # A previous lock may have expired. Clear it before evaluating the new attempt.
        if row["locked_until"] is not None:
            with transaction(self.database_path) as connection:
                connection.execute(
                    """UPDATE bot_admin_credentials SET failed_attempts=0, locked_until=NULL
                       WHERE bot_id=? AND locked_until <= CURRENT_TIMESTAMP""",
                    (bot_id.strip(),),
                )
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

    def accept_owner_transfer(
        self, bot_id: str, target_user_id: str, transfer_token: str, new_code: str,
    ) -> str | None:
        """Atomically accept a one-time transfer and rotate the owner code."""
        if not isinstance(bot_id, str) or not bot_id.strip() or len(bot_id) > 128:
            return None
        if not isinstance(target_user_id, str) or not target_user_id.strip() or len(target_user_id) > 128:
            return None
        if not isinstance(transfer_token, str) or not _TRANSFER_TOKEN.fullmatch(transfer_token):
            return None
        secret = validate_admin_code(new_code)
        salt = secrets.token_bytes(16)
        digest = _derive(secret, salt)
        token_hash = hashlib.sha256(transfer_token.encode("ascii")).digest()

        with transaction(self.database_path) as connection:
            rows = connection.execute(
                """SELECT request_id, requester_user_id, token_hash
                   FROM bot_owner_transfer_requests
                   WHERE bot_id=? AND target_user_id=? AND status='pending'
                     AND expires_at > CURRENT_TIMESTAMP
                   ORDER BY created_at DESC LIMIT 10""",
                (bot_id.strip(), target_user_id.strip()),
            ).fetchall()
            selected = next(
                (row for row in rows
                 if hmac.compare_digest(token_hash, bytes(row["token_hash"]))),
                None,
            )
            if selected is None:
                return None

            current = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id=? AND status != 'deleted'",
                (bot_id.strip(),),
            ).fetchone()
            if current is None or current["owner_user_id"] != selected["requester_user_id"]:
                connection.execute(
                    "UPDATE bot_owner_transfer_requests SET status='cancelled' WHERE request_id=?",
                    (selected["request_id"],),
                )
                return None

            connection.execute(
                "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
                (target_user_id.strip(),),
            )
            updated = connection.execute(
                """UPDATE bots SET owner_user_id=?, updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND owner_user_id=? AND status != 'deleted'""",
                (target_user_id.strip(), bot_id.strip(), selected["requester_user_id"]),
            )
            if updated.rowcount != 1:
                return None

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
            connection.execute(
                """UPDATE bot_owner_transfer_requests SET status='accepted',
                   accepted_at=CURRENT_TIMESTAMP WHERE request_id=?""",
                (selected["request_id"],),
            )
            connection.execute(
                """UPDATE bot_owner_transfer_requests SET status='cancelled'
                   WHERE bot_id=? AND status='pending' AND request_id != ?""",
                (bot_id.strip(), selected["request_id"]),
            )
            connection.execute(
                "DELETE FROM bot_admin_sessions WHERE bot_id=?",
                (bot_id.strip(),),
            )
            return str(selected["requester_user_id"])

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
