"""Per-bot account, role and permission storage."""
from __future__ import annotations
import re
import sqlite3
from typing import Any
from src.storage.database import managed_connection, transaction

_PERMISSION_KEY = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")
_ROLE_KEY = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")

class AccessControlError(ValueError):
    """Invalid or unavailable account/permission operation."""

def _bot_id(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise AccessControlError("Invalid bot ID.")
    return value.strip()

def _platform_user_id(value: str | int) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise AccessControlError("Platform user ID must be a string or integer.")
    result = str(value).strip()
    if not result or len(result) > 128:
        raise AccessControlError("Platform user ID must contain 1-128 characters.")
    return result

def _permission_key(value: str) -> str:
    if not isinstance(value, str):
        raise AccessControlError("Permission key must be text.")
    result = value.strip()
    if len(result) > 128 or not _PERMISSION_KEY.fullmatch(result):
        raise AccessControlError("Permission key is invalid.")
    return result

def _role_key(value: str) -> str:
    if not isinstance(value, str):
        raise AccessControlError("Role key must be text.")
    result = value.strip()
    if len(result) > 64 or not _ROLE_KEY.fullmatch(result):
        raise AccessControlError("Role key is invalid.")
    return result

def _optional_text(value: str | None, maximum: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise AccessControlError("Display text must be text.")
    result = value.strip()
    if len(result) > maximum:
        raise AccessControlError(f"Display text cannot exceed {maximum} characters.")
    return result or None

class SQLiteAccessControlStore:
    """Persistent access control isolated by bot_id."""
    def __init__(self, database_path):
        self.database_path = database_path

    def add_account(self, bot_id: str, platform_user_id: str | int, *, display_name: str | None = None) -> dict[str, Any]:
        bot, user = _bot_id(bot_id), _platform_user_id(platform_user_id)
        display_name = _optional_text(display_name, 80)
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO bot_accounts (bot_id, platform_user_id, display_name, is_active)
                   VALUES (?, ?, ?, 1)
                   ON CONFLICT(bot_id, platform_user_id) DO UPDATE SET
                     display_name=COALESCE(excluded.display_name, bot_accounts.display_name),
                     is_active=1, updated_at=CURRENT_TIMESTAMP""",
                (bot, user, display_name),
            )
        return self.get_account(bot, user)

    def get_account(self, bot_id: str, platform_user_id: str | int) -> dict[str, Any] | None:
        bot, user = _bot_id(bot_id), _platform_user_id(platform_user_id)
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT bot_id, platform_user_id, display_name, is_active, created_at, updated_at
                   FROM bot_accounts WHERE bot_id=? AND platform_user_id=?""", (bot, user)
            ).fetchone()
        return self._account_dict(row) if row is not None else None

    @staticmethod
    def _account_dict(row) -> dict[str, Any]:
        return {
            "bot_id": row["bot_id"], "platform_user_id": row["platform_user_id"],
            "display_name": row["display_name"], "is_active": bool(row["is_active"]),
            "created_at": row["created_at"], "updated_at": row["updated_at"],
        }

    def list_accounts(self, bot_id: str, *, active_only: bool = False) -> list[dict[str, Any]]:
        bot = _bot_id(bot_id)
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT bot_id, platform_user_id, display_name, is_active, created_at, updated_at
                   FROM bot_accounts WHERE bot_id=? AND (?=0 OR is_active=1)
                   ORDER BY created_at, platform_user_id""", (bot, int(active_only))
            ).fetchall()
            accounts = [self._account_dict(row) for row in rows]
            for account in accounts:
                user = account["platform_user_id"]
                account["roles"] = [row["role_key"] for row in connection.execute(
                    "SELECT role_key FROM bot_account_roles WHERE bot_id=? AND platform_user_id=? ORDER BY role_key",
                    (bot, user))]
                direct = [row["permission_key"] for row in connection.execute(
                    "SELECT permission_key FROM bot_account_permissions WHERE bot_id=? AND platform_user_id=?",
                    (bot, user))]
                inherited = [row["permission_key"] for row in connection.execute(
                    """SELECT DISTINCT rp.permission_key FROM bot_account_roles ar
                       JOIN bot_role_permissions rp ON rp.bot_id=ar.bot_id AND rp.role_key=ar.role_key
                       WHERE ar.bot_id=? AND ar.platform_user_id=?""", (bot, user))]
                account["direct_permissions"] = sorted(direct)
                account["permissions"] = sorted(set(direct) | set(inherited))
        return accounts

    def list_account_roles(self, bot_id: str, platform_user_id: str | int) -> list[str]:
        bot, user = _bot_id(bot_id), _platform_user_id(platform_user_id)
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT role_key FROM bot_account_roles
                   WHERE bot_id=? AND platform_user_id=? ORDER BY role_key""",
                (bot, user),
            ).fetchall()
        return [row["role_key"] for row in rows]

    def set_account_active(self, bot_id: str, platform_user_id: str | int, is_active: bool) -> bool:
        if type(is_active) is not bool:
            raise AccessControlError("Account active state must be boolean.")
        bot, user = _bot_id(bot_id), _platform_user_id(platform_user_id)
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                "UPDATE bot_accounts SET is_active=?, updated_at=CURRENT_TIMESTAMP WHERE bot_id=? AND platform_user_id=?",
                (int(is_active), bot, user))
        return cursor.rowcount == 1

    def remove_account(self, bot_id: str, platform_user_id: str | int) -> bool:
        bot, user = _bot_id(bot_id), _platform_user_id(platform_user_id)
        with transaction(self.database_path) as connection:
            cursor = connection.execute("DELETE FROM bot_accounts WHERE bot_id=? AND platform_user_id=?", (bot, user))
        return cursor.rowcount == 1

    def define_permission(self, bot_id: str, permission_key: str, *, title: str | None = None,
                          description: str | None = None) -> dict[str, Any]:
        bot, key = _bot_id(bot_id), _permission_key(permission_key)
        title = _optional_text(title, 80)
        description = _optional_text(description, 500)
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO bot_permissions (bot_id, permission_key, title, description) VALUES (?, ?, ?, ?)
                   ON CONFLICT(bot_id, permission_key) DO UPDATE SET
                     title=COALESCE(excluded.title, bot_permissions.title),
                     description=COALESCE(excluded.description, bot_permissions.description),
                     updated_at=CURRENT_TIMESTAMP""", (bot, key, title, description))
        return self.get_permission(bot, key)

    def get_permission(self, bot_id: str, permission_key: str) -> dict[str, Any] | None:
        bot, key = _bot_id(bot_id), _permission_key(permission_key)
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                "SELECT permission_key, title, description, created_at, updated_at FROM bot_permissions WHERE bot_id=? AND permission_key=?",
                (bot, key)).fetchone()
        return dict(row) if row is not None else None

    def list_permissions(self, bot_id: str) -> list[dict[str, Any]]:
        bot = _bot_id(bot_id)
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                "SELECT permission_key, title, description, created_at, updated_at FROM bot_permissions WHERE bot_id=? ORDER BY permission_key",
                (bot,)).fetchall()
        return [dict(row) for row in rows]

    def remove_permission(self, bot_id: str, permission_key: str) -> bool:
        bot, key = _bot_id(bot_id), _permission_key(permission_key)
        with transaction(self.database_path) as connection:
            cursor = connection.execute("DELETE FROM bot_permissions WHERE bot_id=? AND permission_key=?", (bot, key))
        return cursor.rowcount == 1

    def create_role(self, bot_id: str, role_key: str, *, title: str | None = None) -> dict[str, Any]:
        bot, key = _bot_id(bot_id), _role_key(role_key)
        title = _optional_text(title, 80)
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO bot_roles (bot_id, role_key, title) VALUES (?, ?, ?)
                   ON CONFLICT(bot_id, role_key) DO UPDATE SET
                     title=COALESCE(excluded.title, bot_roles.title), updated_at=CURRENT_TIMESTAMP""",
                (bot, key, title))
        return self.get_role(bot, key)

    def get_role(self, bot_id: str, role_key: str) -> dict[str, Any] | None:
        bot, key = _bot_id(bot_id), _role_key(role_key)
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                "SELECT role_key, title, created_at, updated_at FROM bot_roles WHERE bot_id=? AND role_key=?",
                (bot, key)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["permissions"] = [item["permission_key"] for item in connection.execute(
                "SELECT permission_key FROM bot_role_permissions WHERE bot_id=? AND role_key=? ORDER BY permission_key",
                (bot, key))]
        return result

    def list_roles(self, bot_id: str) -> list[dict[str, Any]]:
        bot = _bot_id(bot_id)
        with managed_connection(self.database_path) as connection:
            keys = connection.execute("SELECT role_key FROM bot_roles WHERE bot_id=? ORDER BY role_key", (bot,)).fetchall()
        return [self.get_role(bot, row["role_key"]) for row in keys]

    def delete_role(self, bot_id: str, role_key: str) -> bool:
        bot, key = _bot_id(bot_id), _role_key(role_key)
        with transaction(self.database_path) as connection:
            cursor = connection.execute("DELETE FROM bot_roles WHERE bot_id=? AND role_key=?", (bot, key))
        return cursor.rowcount == 1

    def grant_permission_to_role(self, bot_id: str, role_key: str, permission_key: str) -> bool:
        bot, role, permission = _bot_id(bot_id), _role_key(role_key), _permission_key(permission_key)
        try:
            with transaction(self.database_path) as connection:
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO bot_role_permissions (bot_id, role_key, permission_key) VALUES (?, ?, ?)",
                    (bot, role, permission))
            return cursor.rowcount == 1
        except sqlite3.IntegrityError:
            raise AccessControlError("Role or permission does not exist for this bot.") from None

    def revoke_permission_from_role(self, bot_id: str, role_key: str, permission_key: str) -> bool:
        bot, role, permission = _bot_id(bot_id), _role_key(role_key), _permission_key(permission_key)
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                "DELETE FROM bot_role_permissions WHERE bot_id=? AND role_key=? AND permission_key=?",
                (bot, role, permission))
        return cursor.rowcount == 1

    def assign_role(self, bot_id: str, platform_user_id: str | int, role_key: str) -> bool:
        bot, user, role = _bot_id(bot_id), _platform_user_id(platform_user_id), _role_key(role_key)
        try:
            with transaction(self.database_path) as connection:
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO bot_account_roles (bot_id, platform_user_id, role_key) VALUES (?, ?, ?)",
                    (bot, user, role))
            return cursor.rowcount == 1
        except sqlite3.IntegrityError:
            raise AccessControlError("Account or role does not exist for this bot.") from None

    def unassign_role(self, bot_id: str, platform_user_id: str | int, role_key: str) -> bool:
        bot, user, role = _bot_id(bot_id), _platform_user_id(platform_user_id), _role_key(role_key)
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                "DELETE FROM bot_account_roles WHERE bot_id=? AND platform_user_id=? AND role_key=?",
                (bot, user, role))
        return cursor.rowcount == 1

    def grant_permission(self, bot_id: str, platform_user_id: str | int, permission_key: str) -> bool:
        bot, user, permission = _bot_id(bot_id), _platform_user_id(platform_user_id), _permission_key(permission_key)
        try:
            with transaction(self.database_path) as connection:
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO bot_account_permissions (bot_id, platform_user_id, permission_key) VALUES (?, ?, ?)",
                    (bot, user, permission))
            return cursor.rowcount == 1
        except sqlite3.IntegrityError:
            raise AccessControlError("Account or permission does not exist for this bot.") from None

    def revoke_permission(self, bot_id: str, platform_user_id: str | int, permission_key: str) -> bool:
        bot, user, permission = _bot_id(bot_id), _platform_user_id(platform_user_id), _permission_key(permission_key)
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                "DELETE FROM bot_account_permissions WHERE bot_id=? AND platform_user_id=? AND permission_key=?",
                (bot, user, permission))
        return cursor.rowcount == 1

    def list_direct_permissions(self, bot_id: str, platform_user_id: str | int) -> list[str]:
        bot, user = _bot_id(bot_id), _platform_user_id(platform_user_id)
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT permission_key FROM bot_account_permissions
                   WHERE bot_id=? AND platform_user_id=? ORDER BY permission_key""",
                (bot, user),
            ).fetchall()
        return [row["permission_key"] for row in rows]

    def has_permission(self, bot_id: str, platform_user_id: str | int | None, permission_key: str) -> bool:
        if platform_user_id is None:
            return False
        bot, user, permission = _bot_id(bot_id), _platform_user_id(platform_user_id), _permission_key(permission_key)
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT 1 FROM bot_accounts AS a
                   JOIN bot_permissions AS p ON p.bot_id=a.bot_id AND p.permission_key=?
                   WHERE a.bot_id=? AND a.platform_user_id=? AND a.is_active=1
                     AND (EXISTS (SELECT 1 FROM bot_account_permissions ap
                                  WHERE ap.bot_id=a.bot_id AND ap.platform_user_id=a.platform_user_id
                                    AND ap.permission_key=p.permission_key)
                       OR EXISTS (SELECT 1 FROM bot_account_roles ar
                                  JOIN bot_role_permissions rp ON rp.bot_id=ar.bot_id AND rp.role_key=ar.role_key
                                  WHERE ar.bot_id=a.bot_id AND ar.platform_user_id=a.platform_user_id
                                    AND rp.permission_key=p.permission_key))
                   LIMIT 1""", (permission, bot, user)).fetchone()
        return row is not None


class InMemoryAccessControlStore:
    """Session-local access control for offline Preview only."""
    def __init__(self) -> None:
        self.accounts: dict[tuple[str, str], bool] = {}
        self.permissions: set[tuple[str, str]] = set()
        self.roles: dict[tuple[str, str], set[str]] = {}
        self.account_roles: set[tuple[str, str, str]] = set()
        self.direct_permissions: set[tuple[str, str, str]] = set()

    def add_account(self, bot_id: str, platform_user_id: str | int, *, display_name=None):
        bot, user = _bot_id(bot_id), _platform_user_id(platform_user_id)
        self.accounts[(bot, user)] = True
        return {"bot_id": bot, "platform_user_id": user, "is_active": True}

    def set_account_active(self, bot_id: str, platform_user_id: str | int, is_active: bool) -> bool:
        key = (_bot_id(bot_id), _platform_user_id(platform_user_id))
        if key not in self.accounts: return False
        self.accounts[key] = bool(is_active)
        return True

    def define_permission(self, bot_id: str, permission_key: str, *, title=None, description=None):
        key = (_bot_id(bot_id), _permission_key(permission_key))
        self.permissions.add(key)
        return {"bot_id": key[0], "permission_key": key[1], "title": title}

    def create_role(self, bot_id: str, role_key: str, *, title=None):
        key = (_bot_id(bot_id), _role_key(role_key))
        self.roles.setdefault(key, set())
        return {"bot_id": key[0], "role_key": key[1], "permissions": sorted(self.roles[key])}

    def grant_permission_to_role(self, bot_id: str, role_key: str, permission_key: str) -> bool:
        bot, role, permission = _bot_id(bot_id), _role_key(role_key), _permission_key(permission_key)
        if (bot, role) not in self.roles or (bot, permission) not in self.permissions:
            raise AccessControlError("Role or permission does not exist for this bot.")
        before = len(self.roles[(bot, role)])
        self.roles[(bot, role)].add(permission)
        return len(self.roles[(bot, role)]) != before

    def assign_role(self, bot_id: str, platform_user_id: str | int, role_key: str) -> bool:
        bot, user, role = _bot_id(bot_id), _platform_user_id(platform_user_id), _role_key(role_key)
        if (bot, user) not in self.accounts or (bot, role) not in self.roles:
            raise AccessControlError("Account or role does not exist for this bot.")
        key = (bot, user, role)
        existed = key in self.account_roles
        self.account_roles.add(key)
        return not existed

    def grant_permission(self, bot_id: str, platform_user_id: str | int, permission_key: str) -> bool:
        bot, user, permission = _bot_id(bot_id), _platform_user_id(platform_user_id), _permission_key(permission_key)
        if (bot, user) not in self.accounts or (bot, permission) not in self.permissions:
            raise AccessControlError("Account or permission does not exist for this bot.")
        key = (bot, user, permission)
        existed = key in self.direct_permissions
        self.direct_permissions.add(key)
        return not existed

    def has_permission(self, bot_id: str, platform_user_id: str | int | None, permission_key: str) -> bool:
        if platform_user_id is None: return False
        bot, user, permission = _bot_id(bot_id), _platform_user_id(platform_user_id), _permission_key(permission_key)
        if not self.accounts.get((bot, user), False) or (bot, permission) not in self.permissions:
            return False
        if (bot, user, permission) in self.direct_permissions: return True
        return any(b == bot and u == user and permission in self.roles.get((b, role), set())
                   for b, u, role in self.account_roles)
