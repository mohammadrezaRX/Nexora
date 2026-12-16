"""Private, owner-authenticated management panel for published Rubika bots."""
from __future__ import annotations

import asyncio
import secrets
from typing import Any

from src.security.admin_protocol import AdminCommand, AdminCommandRegistry, format_admin_command
from src.storage.access_control import AccessControlError, SQLiteAccessControlStore
from src.storage.admin_credentials import SQLiteAdminCredentialStore
from src.storage.admin_panel import AdminPanelStore
from src.storage.database import managed_connection


def _graph_permission_keys(definition) -> list[str]:
    return sorted({
        str(node.config.get("permission"))
        for node in definition.nodes
        if node.kind == "logic.condition"
        and node.config.get("condition_type", "variable") == "permission"
        and isinstance(node.config.get("permission"), str)
    })


def _admin_features(definition) -> set[str]:
    node = next((item for item in definition.nodes if item.node_id == definition.entry_node_id), None)
    if node is None:
        return set()
    config = node.config.get("admin", {})
    if not isinstance(config, dict) or config.get("enabled") is not True:
        return set()
    features = config.get("features", [])
    return {item for item in features if isinstance(item, str)} if isinstance(features, list) else set()


class AdminPanelController:
    """Owns the private chat UI, stateful workflows, and verified ownership handoff."""

    def __init__(self, database_path, access_store: SQLiteAccessControlStore,
                 panel_store: AdminPanelStore, credential_store: SQLiteAdminCredentialStore):
        self.database_path = database_path
        self.access = access_store
        self.sessions = panel_store
        self.credentials = credential_store
        self.commands = AdminCommandRegistry()
        self.commands.register("ADMIN", "OPEN", self._handle_admin_open)
        self.commands.register(
            "OWNER", "ACCEPT", self._handle_owner_accept, authorization="target",
        )

    def register_command(
        self, namespace: str, action: str, handler, *,
        version: int = 1, authorization: str = "owner",
    ) -> None:
        """Register a future command; owner-only private-chat authorization is the safe default."""
        self.commands.register(
            namespace, action, handler, version=version,
            authorization=authorization,
        )

    def current_owner(self, bot_id: str) -> str | None:
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id=? AND status='active'",
                (bot_id,),
            ).fetchone()
        return str(row["owner_user_id"]) if row else None

    @staticmethod
    def _private_chat(chat_id: str, sender_id: str) -> bool:
        return bool(chat_id and sender_id and chat_id == sender_id)

    @staticmethod
    def _valid_user_id(value: str) -> str:
        result = value.strip()
        if not result or len(result) > 128 or any(ord(char) < 33 or char.isspace() for char in result):
            raise ValueError("شناسهٔ روبیکا باید یک مقدار تک‌خطی و حداکثر ۱۲۸ نویسه باشد.")
        return result

    @staticmethod
    def _keypad(rows: list[list[str]], ids: list[list[str]]) -> dict[str, Any]:
        return {
            "rows": [
                {"buttons": [
                    {"id": ids[row_index][column_index], "type": "Simple", "button_text": label}
                    for column_index, label in enumerate(row)
                ]}
                for row_index, row in enumerate(rows)
            ],
            "resize_keyboard": True,
            "one_time_keyboard": False,
        }

    async def _send(self, client, chat_id: str, text: str,
                    rows: list[list[str]] | None = None,
                    ids: list[list[str]] | None = None) -> None:
        if rows and ids:
            await client.send_message(
                chat_id, text,
                chat_keypad=self._keypad(rows, ids),
                chat_keypad_type="New",
            )
        else:
            await client.send_message(chat_id, text)

    async def _main_menu(self, client, bot_id: str, chat_id: str,
                         owner_id: str, features: set[str], text: str = "پنل مدیریت ربات") -> None:
        self.sessions.set_session(bot_id, chat_id, owner_id, step="menu", payload={"features": sorted(features)})
        rows: list[list[str]] = []
        ids: list[list[str]] = []
        if "accounts" in features:
            rows.append(["👤 مدیریت شناسه‌ها"])
            ids.append(["nxadmin:accounts"])
        if "permissions" in features:
            rows.extend([["🔐 دسترسی‌های کاربران"], ["👥 مدیریت نقش‌ها"]])
            ids.extend([["nxadmin:permissions"], ["nxadmin:roles"]])
        if "owner_transfer" in features:
            rows.append(["👑 انتقال مالکیت"])
            ids.append(["nxadmin:transfer"])
        rows.append(["بستن پنل"])
        ids.append(["nxadmin:close"])
        await self._send(client, chat_id, text, rows, ids)

    async def handle_command(self, bot_id: str, chat_id: str, sender_id: str,
                             command: AdminCommand, definition, client, engine) -> bool:
        """Dispatch only registered commands after their central authorization policy."""
        handler = self.commands.resolve(command)
        if handler is None:
            owner_id = self.current_owner(bot_id)
            if self._private_chat(chat_id, sender_id) and sender_id == owner_id:
                await self._send(client, chat_id, "این فرمان در نسخهٔ فعلی پنل پشتیبانی نمی‌شود.")
            return True

        if not self._private_chat(chat_id, sender_id):
            return True
        policy = self.commands.authorization_for(command)
        if policy == "owner":
            owner_id = self.current_owner(bot_id)
            if owner_id is None or sender_id != owner_id:
                return True
        return bool(await handler(
            bot_id, chat_id, sender_id, command, definition, client, engine,
        ))

    async def _handle_admin_open(self, bot_id: str, chat_id: str, sender_id: str,
                                 command: AdminCommand, definition, client, engine) -> bool:
        if not self._private_chat(chat_id, sender_id):
            return True
        owner_id = self.current_owner(bot_id)
        if owner_id is None:
            return True
        features = _admin_features(definition)
        if "admin_panel" not in self._enabled_capabilities(definition):
            if sender_id == owner_id:
                await self._send(client, chat_id, "پنل مدیریت مخفی برای این ربات فعال نیست.")
            return True
        if sender_id != owner_id:
            return True
        valid = await asyncio.to_thread(self.credentials.verify_code, bot_id, command.payload)
        if not valid:
            await self._send(client, chat_id, "کد مدیریت معتبر نیست یا ورود موقتاً قفل شده است.")
            return True
        engine.owner_user_id = owner_id
        await self._main_menu(
            client, bot_id, chat_id, owner_id, features,
            "احراز هویت مالک موفق بود. بخش موردنظر را انتخاب کن.",
        )
        return True

    async def _handle_owner_accept(self, bot_id: str, chat_id: str, sender_id: str,
                                   command: AdminCommand, definition, client, engine) -> bool:
        if not self._private_chat(chat_id, sender_id):
            return True
        owner_id = self.current_owner(bot_id)
        if owner_id is None:
            return True
        features = _admin_features(definition)
        if "owner_transfer" not in features or sender_id == owner_id:
            return True

        new_code = secrets.token_urlsafe(32)
        previous_owner = await asyncio.to_thread(
            self.credentials.accept_owner_transfer,
            bot_id, sender_id, command.payload, new_code,
        )
        if previous_owner is None:
            await self._send(client, chat_id, "درخواست انتقال معتبر، فعال یا متعلق به این شناسه نیست.")
            return True

        engine.owner_user_id = sender_id
        await self._main_menu(
            client, bot_id, chat_id, sender_id, features,
            "مالکیت ربات با موفقیت به حساب شما منتقل شد. کد تازهٔ مدیریت فقط همین یک‌بار نمایش داده می‌شود.",
        )
        await self._send(
            client, chat_id,
            "کد جدید مالک:\n"
            + format_admin_command("ADMIN", "OPEN", new_code)
            + "\n\nاین کد را محرمانه نگه دار. کد مالک قبلی دیگر معتبر نیست.",
        )
        return True

    @staticmethod
    def _enabled_capabilities(definition) -> set[str]:
        node = next((item for item in definition.nodes if item.node_id == definition.entry_node_id), None)
        config = node.config.get("admin", {}) if node is not None else {}
        return {"admin_panel"} if isinstance(config, dict) and config.get("enabled") is True else set()

    async def handle_update(self, bot_id: str, chat_id: str, sender_id: str,
                            text: str, button_id: str | None, definition,
                            client) -> bool:
        """Route authenticated panel button callbacks and step input."""
        if not self._private_chat(chat_id, sender_id):
            return False
        owner_id = self.current_owner(bot_id)
        if owner_id is None or sender_id != owner_id:
            return False
        is_panel_button = bool(button_id and button_id.startswith("nxadmin:"))
        if "admin_panel" not in self._enabled_capabilities(definition):
            self.sessions.clear_session(bot_id, chat_id)
            if is_panel_button:
                await self._send(client, chat_id, "پنل مدیریت مخفی در تنظیمات فعلی ربات غیرفعال است.")
                return True
            return False

        session = self.sessions.get_session(bot_id, chat_id, owner_id)
        if session is None:
            if is_panel_button:
                await self._send(client, chat_id, "نشست پنل منقضی شده است؛ دوباره با کد مالک وارد شو.")
                return True
            return False

        step = session["step"]
        payload = session["payload"]
        features = _admin_features(definition)
        required_feature = None
        if step == "accounts" or step.startswith("await_account_"):
            required_feature = "accounts"
        elif (step in {"permissions", "roles"}
              or step.startswith("await_grant_")
              or step.startswith("await_revoke_")
              or step.startswith("await_role_")):
            required_feature = "permissions"
        elif step == "await_transfer_target":
            required_feature = "owner_transfer"
        if required_feature is not None and required_feature not in features:
            await self._main_menu(
                client, bot_id, chat_id, owner_id, features,
                "این بخش در تنظیمات فعلی شروع ربات غیرفعال است؛ منو به‌روزرسانی شد.",
            )
            return True
        if step == "menu" and sorted(payload.get("features", [])) != sorted(features):
            await self._main_menu(
                client, bot_id, chat_id, owner_id, features,
                "قابلیت‌های پنل تغییر کرده‌اند؛ منو به‌روزرسانی شد.",
            )
            return True
        if button_id == "nxadmin:transfer:cancel" and "owner_transfer" in features:
            cancelled = await asyncio.to_thread(
                self.sessions.cancel_transfer_request, bot_id, owner_id,
            )
            message = (
                "درخواست انتقال مالکیت لغو شد؛ فرمان قبلی دیگر قابل استفاده نیست."
                if cancelled else
                "درخواست انتقال فعالی برای لغو وجود ندارد."
            )
            await self._main_menu(client, bot_id, chat_id, owner_id, features, message)
            return True
        if button_id == "nxadmin:close":
            self.sessions.clear_session(bot_id, chat_id)
            await self._send(client, chat_id, "پنل مدیریت بسته شد.")
            return True
        if button_id == "nxadmin:back":
            await self._main_menu(client, bot_id, chat_id, owner_id, features)
            return True
        if button_id == "nxadmin:accounts" and "accounts" in features:
            self.sessions.set_session(bot_id, chat_id, owner_id, step="accounts")
            await self._send(
                client, chat_id, "مدیریت شناسه‌های کاربران",
                [["➕ افزودن شناسه", "📋 فهرست شناسه‌ها"],
                 ["🗑 حذف شناسه", "فعال/غیرفعال کردن"], ["↩ بازگشت"]],
                [["nxadmin:account:add", "nxadmin:account:list"],
                 ["nxadmin:account:remove", "nxadmin:account:toggle"], ["nxadmin:back"]],
            )
            return True
        if button_id == "nxadmin:permissions" and "permissions" in features:
            self.sessions.set_session(bot_id, chat_id, owner_id, step="permissions")
            await self._send(
                client, chat_id, "مدیریت دسترسی‌های مستقیم کاربران",
                [["➕ اعطای دسترسی", "➖ لغو دسترسی"],
                 ["📋 فهرست دسترسی‌ها"], ["↩ بازگشت"]],
                [["nxadmin:permission:grant", "nxadmin:permission:revoke"],
                 ["nxadmin:permission:list"], ["nxadmin:back"]],
            )
            return True
        if button_id == "nxadmin:roles" and "permissions" in features:
            self.sessions.set_session(bot_id, chat_id, owner_id, step="roles")
            await self._send(
                client, chat_id, "مدیریت نقش‌ها",
                [["➕ ایجاد نقش", "📋 فهرست نقش‌ها"],
                 ["🔗 اختصاص نقش", "✖ لغو نقش"],
                 ["🔐 اعطا به نقش", "🔓 لغو از نقش"],
                 ["🗑 حذف نقش"], ["↩ بازگشت"]],
                [["nxadmin:role:create", "nxadmin:role:list"],
                 ["nxadmin:role:assign", "nxadmin:role:unassign"],
                 ["nxadmin:role:grant", "nxadmin:role:revoke"],
                 ["nxadmin:role:delete"], ["nxadmin:back"]],
            )
            return True
        if button_id == "nxadmin:transfer" and "owner_transfer" in features:
            self.sessions.set_session(bot_id, chat_id, owner_id, step="await_transfer_target")
            await self._send(
                client, chat_id,
                "شناسهٔ روبیکای مالک جدید را وارد کن. انتقال تا زمانی که خود آن حساب درخواست را تأیید نکند انجام نمی‌شود.",
            )
            return True
        if button_id == "nxadmin:account:add" and "accounts" in features:
            self.sessions.set_session(bot_id, chat_id, owner_id, step="await_account_add")
            await self._send(client, chat_id, "شناسهٔ روبیکای کاربر را برای افزودن وارد کن.")
            return True
        if button_id == "nxadmin:account:list" and "accounts" in features:
            accounts = await asyncio.to_thread(self.access.list_accounts, bot_id)
            if not accounts:
                body = "هنوز شناسه‌ای ثبت نشده است."
            else:
                lines = []
                for item in accounts[:40]:
                    state = "فعال" if item["is_active"] else "غیرفعال"
                    lines.append(
                        f"• {item['platform_user_id']} — {state}"
                        + (f" | نقش‌ها: {', '.join(item.get('roles', []))}" if item.get("roles") else "")
                        + (f" | دسترسی‌ها: {', '.join(item.get('permissions', []))}" if item.get("permissions") else "")
                    )
                body = "فهرست شناسه‌ها:\n" + "\n".join(lines)
                if len(accounts) > 40:
                    body += f"\n... و {len(accounts) - 40} شناسهٔ دیگر"
            await self._send(
                client, chat_id, body,
                [["↩ بازگشت به شناسه‌ها"], ["بازگشت به پنل"]],
                [["nxadmin:accounts"], ["nxadmin:back"]],
            )
            return True
        if button_id in {"nxadmin:account:remove", "nxadmin:account:toggle"} and "accounts" in features:
            step_name = "await_account_remove" if button_id.endswith("remove") else "await_account_toggle"
            self.sessions.set_session(bot_id, chat_id, owner_id, step=step_name)
            await self._send(client, chat_id, "شناسهٔ روبیکای کاربر را وارد کن.")
            return True
        if button_id == "nxadmin:permission:list" and "permissions" in features:
            permissions = await asyncio.to_thread(self.access.list_permissions, bot_id)
            active_keys = set(_graph_permission_keys(definition))
            active = sorted(item["permission_key"] for item in permissions
                            if item["permission_key"] in active_keys)
            historical = sorted(item["permission_key"] for item in permissions
                                if item["permission_key"] not in active_keys)
            lines = ["دسترسی‌های فعال در شرط‌های گراف:"]
            lines.extend(f"• {key}" for key in active[:60])
            if not active:
                lines.append("در گراف منتشرشده شرط دسترسی فعالی وجود ندارد.")
            if historical:
                lines.append("\nکلیدهای قدیمی نگهداری‌شده (قابل اعطای مجدد نیستند):")
                lines.extend(f"• {key}" for key in historical[:30])
            body = "\n".join(lines)
            await self._send(client, chat_id, body,
                             [["↩ بازگشت به دسترسی‌ها"], ["بازگشت به پنل"]],
                             [["nxadmin:permissions"], ["nxadmin:back"]])
            return True
        if button_id in {"nxadmin:permission:grant", "nxadmin:permission:revoke"} and "permissions" in features:
            action = "grant" if button_id.endswith("grant") else "revoke"
            self.sessions.set_session(bot_id, chat_id, owner_id,
                                      step=f"await_{action}_account")
            await self._send(client, chat_id, "شناسهٔ روبیکای کاربری را وارد کن که دسترسی‌اش تغییر می‌کند.")
            return True
        if button_id == "nxadmin:role:create" and "permissions" in features:
            self.sessions.set_session(bot_id, chat_id, owner_id, step="await_role_create")
            await self._send(client, chat_id, "کلید نقش را با حروف کوچک لاتین وارد کن؛ مثال: support_agent")
            return True
        if button_id == "nxadmin:role:list" and "permissions" in features:
            roles = await asyncio.to_thread(self.access.list_roles, bot_id)
            if not roles:
                body = "هنوز نقشی تعریف نشده است."
            else:
                body = "فهرست نقش‌ها:\n" + "\n".join(
                    f"• {role['role_key']}: {', '.join(role.get('permissions', [])) or 'بدون دسترسی'}"
                    for role in roles[:40]
                )
            await self._send(client, chat_id, body,
                             [["↩ بازگشت به نقش‌ها"], ["بازگشت به پنل"]],
                             [["nxadmin:roles"], ["nxadmin:back"]])
            return True
        if button_id in {"nxadmin:role:assign", "nxadmin:role:unassign"} and "permissions" in features:
            action = "assign" if button_id == "nxadmin:role:assign" else "unassign"
            self.sessions.set_session(bot_id, chat_id, owner_id, step=f"await_role_{action}_user")
            await self._send(client, chat_id, "شناسهٔ روبیکای کاربر را وارد کن.")
            return True
        if button_id in {"nxadmin:role:grant", "nxadmin:role:revoke"} and "permissions" in features:
            action = "grant" if button_id.endswith("grant") else "revoke"
            roles = await asyncio.to_thread(self.access.list_roles, bot_id)
            await self._show_role_picker(client, bot_id, chat_id, owner_id, action, roles)
            return True
        if button_id == "nxadmin:role:delete" and "permissions" in features:
            self.sessions.set_session(bot_id, chat_id, owner_id, step="await_role_delete")
            await self._send(client, chat_id, "کلید نقش موردنظر برای حذف را وارد کن.")
            return True

        if button_id and button_id.startswith("nxadmin:grantperm:") and step == "await_grant_permission":
            return await self._apply_permission_choice(bot_id, chat_id, owner_id, button_id, payload, "grant", definition, client)
        if button_id and button_id.startswith("nxadmin:revokeperm:") and step == "await_revoke_permission":
            return await self._apply_permission_choice(bot_id, chat_id, owner_id, button_id, payload, "revoke", definition, client)
        if button_id and button_id.startswith("nxadmin:roleperm:") and step in {
            "await_role_grant_permission", "await_role_revoke_permission"
        }:
            action = "grant" if step == "await_role_grant_permission" else "revoke"
            return await self._apply_role_permission_choice(bot_id, chat_id, owner_id, button_id, payload, action, definition, client)
        if button_id and button_id.startswith("nxadmin:rolepick:") and step in {
            "await_role_grant_select", "await_role_revoke_select"
        }:
            action = "grant" if step == "await_role_grant_select" else "revoke"
            return await self._apply_role_pick(bot_id, chat_id, owner_id, button_id, payload, action, definition, client)
        if button_id and button_id.startswith("nxadmin:assignrole:") and step in {
            "await_role_assign_role", "await_role_unassign_role"
        }:
            action = "assign" if step == "await_role_assign_role" else "unassign"
            return await self._apply_assign_role_choice(bot_id, chat_id, owner_id, button_id, payload, action, definition, client)

        if text.strip() and step != "menu":
            return await self._handle_text_step(bot_id, chat_id, owner_id, text.strip(), step, payload, features, definition, client)
        return is_panel_button

    async def _show_permissions_picker(self, client, bot_id: str, chat_id: str,
                                       owner_id: str, action: str, user_id: str,
                                       definition) -> None:
        if action == "grant":
            keys = _graph_permission_keys(definition)
        else:
            keys = await asyncio.to_thread(
                self.access.list_direct_permissions, bot_id, user_id,
            )
        if not keys:
            self.sessions.set_session(
                bot_id, chat_id, owner_id, step="permissions",
                payload={"features": sorted(_admin_features(definition))},
            )
            message = (
                "هیچ دسترسی فعالی در شرط‌های گراف برای اعطا وجود ندارد."
                if action == "grant" else
                "این حساب هیچ دسترسی مستقیمی ندارد. دسترسی‌های ارث‌رسیده از نقش‌ها را از بخش «مدیریت نقش‌ها» لغو کن."
            )
            await self._send(
                client, chat_id, message,
                [["↩ بازگشت به دسترسی‌ها"], ["بازگشت به پنل"]],
                [["nxadmin:permissions"], ["nxadmin:back"]],
            )
            return
        shown = keys[:18]
        self.sessions.set_session(
            bot_id, chat_id, owner_id,
            step=f"await_{action}_permission",
            payload={"user_id": user_id, "permission_options": shown},
        )
        rows = [[key] for key in shown]
        ids = [[f"nxadmin:{action}perm:{index}"] for index in range(len(shown))]
        rows.append(["↩ بازگشت"])
        ids.append(["nxadmin:permissions"])
        suffix = (
            "\\nاین فهرست فقط کلیدهای فعال در شرط‌های گراف را برای اعطا نشان می‌دهد."
            if action == "grant" else
            "\\nاین فهرست فقط دسترسی‌های مستقیمی را نشان می‌دهد که اکنون روی این حساب ثبت شده‌اند."
        )
        if len(keys) > len(shown):
            suffix += f"\n۱۸ مورد اول از {len(keys)} مورد نمایش داده شده‌اند."
        await self._send(client, chat_id, "دسترسی موردنظر را انتخاب کن." + suffix, rows, ids)

    async def _show_role_picker(self, client, bot_id: str, chat_id: str,
                                owner_id: str, action: str, roles: list[dict]) -> None:
        keys = [role["role_key"] for role in roles]
        if not keys:
            await self._send(client, chat_id, "ابتدا یک نقش بساز.",
                             [["➕ ایجاد نقش"], ["↩ بازگشت"]],
                             [["nxadmin:role:create"], ["nxadmin:roles"]])
            return
        shown = keys[:18]
        self.sessions.set_session(
            bot_id, chat_id, owner_id,
            step=f"await_role_{action}_select",
            payload={"role_options": shown},
        )
        await self._send(
            client, chat_id, "نقش موردنظر را انتخاب کن.",
            [[key] for key in shown] + [["↩ بازگشت"]],
            [[f"nxadmin:rolepick:{i}"] for i in range(len(shown))] + [["nxadmin:roles"]],
        )

    async def _apply_permission_choice(self, bot_id, chat_id, owner_id, button_id,
                                       payload, action, definition, client) -> bool:
        try:
            index = int(button_id.rsplit(":", 1)[1])
            options = payload.get("permission_options", [])
            permission = options[index]
            user_id = payload["user_id"]
            if action == "grant":
                if permission not in set(_graph_permission_keys(definition)):
                    raise ValueError("این دسترسی دیگر در شرط‌های گراف فعال نیست.")
                changed = self.access.grant_permission(bot_id, user_id, permission)
                result = "اعطا شد." if changed else "این دسترسی از قبل به‌صورت مستقیم ثبت شده بود."
            else:
                changed = self.access.revoke_permission(bot_id, user_id, permission)
                result = (
                    "دسترسی مستقیم لغو شد."
                    if changed else
                    "برای این حساب اعطای مستقیم وجود نداشت؛ دسترسی ارث‌رسیده از نقش را از بخش نقش‌ها لغو کن."
                )
            self.sessions.set_session(
                bot_id, chat_id, owner_id, step="permissions",
                payload={"features": sorted(_admin_features(definition))},
            )
            await self._send(client, chat_id,
                             f"{permission} برای شناسهٔ {user_id}: {result}",
                             [["↩ بازگشت به دسترسی‌ها"]], [["nxadmin:permissions"]])
        except (ValueError, KeyError, IndexError, AccessControlError) as exc:
            await self._send(client, chat_id, f"عملیات انجام نشد: {exc}",
                             [["↩ بازگشت"]], [["nxadmin:permissions"]])
        return True

    async def _apply_role_pick(self, bot_id, chat_id, owner_id, button_id,
                               payload, action, definition, client) -> bool:
        try:
            index = int(button_id.rsplit(":", 1)[1])
            role_key = payload.get("role_options", [])[index]
            role = self.access.get_role(bot_id, role_key)
            if role is None:
                raise ValueError("نقش دیگر وجود ندارد.")
            if action == "grant":
                perms = _graph_permission_keys(definition)[:18]
                step = "await_role_grant_permission"
                if not perms:
                    raise ValueError("در گراف منتشرشده هیچ شرط دسترسی فعالی برای اعطا وجود ندارد.")
            else:
                perms = list(role.get("permissions", []))[:18]
                step = "await_role_revoke_permission"
                if not perms:
                    raise ValueError("این نقش دسترسی‌ای ندارد که لغو شود.")
            self.sessions.set_session(
                bot_id, chat_id, owner_id, step=step,
                payload={"role_key": role_key, "permission_options": perms},
            )
            verb = "برای نقش" if action == "grant" else "از نقش"
            await self._send(
                client, chat_id, f"دسترسی موردنظر را {verb} {role_key} انتخاب کن.",
                [[permission] for permission in perms],
                [[f"nxadmin:roleperm:{i}"] for i in range(len(perms))],
            )
        except (ValueError, IndexError, KeyError) as exc:
            await self._send(client, chat_id, f"عملیات انجام نشد: {exc}",
                             [["↩ بازگشت"]], [["nxadmin:roles"]])
        return True

    async def _apply_role_permission_choice(self, bot_id, chat_id, owner_id,
                                             button_id, payload, action, definition, client) -> bool:
        try:
            index = int(button_id.rsplit(":", 1)[1])
            permission = payload.get("permission_options", [])[index]
            role_key = payload["role_key"]
            role = self.access.get_role(bot_id, role_key)
            if role is None:
                raise ValueError("این نقش دیگر وجود ندارد.")
            if action == "grant":
                if permission not in set(_graph_permission_keys(definition)):
                    raise ValueError("این دسترسی دیگر در شرط‌های گراف فعال نیست.")
                changed = self.access.grant_permission_to_role(bot_id, role_key, permission)
                result = "اعطا شد." if changed else "این دسترسی از قبل به نقش اختصاص یافته بود."
            else:
                if permission not in set(role.get("permissions", [])):
                    raise ValueError("این دسترسی دیگر به این نقش اختصاص ندارد.")
                changed = self.access.revoke_permission_from_role(bot_id, role_key, permission)
                result = "لغو شد." if changed else "تغییری انجام نشد."
            self.sessions.set_session(
                bot_id, chat_id, owner_id, step="roles",
                payload={"features": sorted(_admin_features(definition))},
            )
            await self._send(client, chat_id,
                             f"{permission} برای نقش {role_key}: {result}",
                             [["↩ بازگشت به نقش‌ها"]], [["nxadmin:roles"]])
        except (ValueError, IndexError, KeyError, AccessControlError) as exc:
            await self._send(client, chat_id, f"عملیات انجام نشد: {exc}",
                             [["↩ بازگشت"]], [["nxadmin:roles"]])
        return True

    async def _apply_assign_role_choice(self, bot_id, chat_id, owner_id,
                                        button_id, payload, action, definition, client) -> bool:
        try:
            index = int(button_id.rsplit(":", 1)[1])
            role_key = payload.get("role_options", [])[index]
            user_id = payload["user_id"]
            if self.access.get_account(bot_id, user_id) is None:
                raise ValueError("این حساب دیگر در فهرست کاربران وجود ندارد.")
            if self.access.get_role(bot_id, role_key) is None:
                raise ValueError("این نقش دیگر وجود ندارد.")
            assigned = set(self.access.list_account_roles(bot_id, user_id))
            if action == "assign":
                if role_key in assigned:
                    raise ValueError("این نقش از قبل به این حساب اختصاص یافته است.")
                self.access.assign_role(bot_id, user_id, role_key)
                result = "به حساب اختصاص یافت."
            else:
                if role_key not in assigned:
                    raise ValueError("این نقش به این حساب اختصاص ندارد.")
                self.access.unassign_role(bot_id, user_id, role_key)
                result = "از حساب لغو شد."
            self.sessions.set_session(
                bot_id, chat_id, owner_id, step="roles",
                payload={"features": sorted(_admin_features(definition))},
            )
            await self._send(client, chat_id,
                             f"نقش {role_key} برای شناسهٔ {user_id}: {result}",
                             [["↩ بازگشت به نقش‌ها"]], [["nxadmin:roles"]])
        except (ValueError, IndexError, KeyError, AccessControlError) as exc:
            await self._send(client, chat_id, f"عملیات انجام نشد: {exc}",
                             [["↩ بازگشت"]], [["nxadmin:roles"]])
        return True

    async def _handle_text_step(self, bot_id: str, chat_id: str, owner_id: str,
                                value: str, step: str, payload: dict,
                                features: set[str], definition, client) -> bool:
        try:
            if step == "await_account_add":
                user_id = self._valid_user_id(value)
                if user_id == owner_id:
                    raise ValueError("مالک نیازی به ثبت به‌عنوان کاربر عادی ندارد.")
                self.access.add_account(bot_id, user_id)
                self.sessions.set_session(bot_id, chat_id, owner_id, step="accounts",
                                          payload={"features": sorted(features)})
                await self._send(client, chat_id, f"شناسهٔ {user_id} به فهرست کاربران اضافه شد.",
                                 [["↩ بازگشت به شناسه‌ها"]], [["nxadmin:accounts"]])
            elif step == "await_account_remove":
                user_id = self._valid_user_id(value)
                if user_id == owner_id:
                    raise ValueError("حذف مالک از فهرست کاربران مجاز نیست.")
                removed = self.access.remove_account(bot_id, user_id)
                if not removed:
                    raise ValueError("این شناسه در فهرست کاربران وجود ندارد.")
                self.sessions.set_session(bot_id, chat_id, owner_id, step="accounts",
                                          payload={"features": sorted(features)})
                await self._send(client, chat_id, f"شناسهٔ {user_id} حذف شد.",
                                 [["↩ بازگشت به شناسه‌ها"]], [["nxadmin:accounts"]])
            elif step == "await_account_toggle":
                user_id = self._valid_user_id(value)
                if user_id == owner_id:
                    raise ValueError("وضعیت مالک قابل غیرفعال‌سازی نیست.")
                account = self.access.get_account(bot_id, user_id)
                if account is None:
                    raise ValueError("این شناسه در فهرست کاربران وجود ندارد.")
                active = not account["is_active"]
                self.access.set_account_active(bot_id, user_id, active)
                self.sessions.set_session(bot_id, chat_id, owner_id, step="accounts",
                                          payload={"features": sorted(features)})
                state = "فعال" if active else "غیرفعال"
                await self._send(client, chat_id, f"حساب {user_id} اکنون {state} است.",
                                 [["↩ بازگشت به شناسه‌ها"]], [["nxadmin:accounts"]])
            elif step in {"await_grant_account", "await_revoke_account"}:
                user_id = self._valid_user_id(value)
                if self.access.get_account(bot_id, user_id) is None:
                    raise ValueError("ابتدا این شناسه را از بخش مدیریت شناسه‌ها اضافه کن.")
                await self._show_permissions_picker(
                    client, bot_id, chat_id, owner_id,
                    "grant" if step == "await_grant_account" else "revoke", user_id,
                    definition,
                )
            elif step == "await_role_create":
                key = value.strip()
                role = self.access.create_role(bot_id, key, title=key)
                self.sessions.set_session(bot_id, chat_id, owner_id, step="roles",
                                          payload={"features": sorted(features)})
                await self._send(client, chat_id, f"نقش {role['role_key']} ساخته شد.",
                                 [["↩ بازگشت به نقش‌ها"]], [["nxadmin:roles"]])
            elif step == "await_role_delete":
                key = value.strip()
                if not self.access.delete_role(bot_id, key):
                    raise ValueError("این نقش وجود ندارد.")
                self.sessions.set_session(bot_id, chat_id, owner_id, step="roles",
                                          payload={"features": sorted(features)})
                await self._send(client, chat_id, f"نقش {key} حذف شد.",
                                 [["↩ بازگشت به نقش‌ها"]], [["nxadmin:roles"]])
            elif step in {"await_role_assign_user", "await_role_unassign_user"}:
                user_id = self._valid_user_id(value)
                if self.access.get_account(bot_id, user_id) is None:
                    raise ValueError("ابتدا شناسه را در بخش مدیریت شناسه‌ها اضافه کن.")
                action = "assign" if step == "await_role_assign_user" else "unassign"
                roles = self.access.list_roles(bot_id)
                assigned = set(self.access.list_account_roles(bot_id, user_id))
                all_keys = [role["role_key"] for role in roles]
                keys = (
                    [key for key in all_keys if key not in assigned]
                    if action == "assign" else
                    [key for key in all_keys if key in assigned]
                )[:18]
                if not keys:
                    raise ValueError(
                        "همهٔ نقش‌های موجود به این حساب اختصاص دارند."
                        if action == "assign" else
                        "این حساب هیچ نقشی ندارد که لغو شود."
                    )
                self.sessions.set_session(bot_id, chat_id, owner_id,
                                          step=f"await_role_{action}_role",
                                          payload={"user_id": user_id, "role_options": keys})
                await self._send(client, chat_id, "نقش موردنظر را انتخاب کن.",
                                 [[key] for key in keys] + [["↩ بازگشت"]],
                                 [[f"nxadmin:assignrole:{i}"] for i in range(len(keys))] + [["nxadmin:roles"]])
            elif step == "await_transfer_target":
                target_id = self._valid_user_id(value)
                if target_id == owner_id:
                    raise ValueError("این حساب هم‌اکنون مالک است.")
                token = self.sessions.create_transfer_request(bot_id, owner_id, target_id)
                command = format_admin_command("OWNER", "ACCEPT", token)
                self.sessions.set_session(bot_id, chat_id, owner_id, step="menu",
                                          payload={"features": sorted(features)})
                await self._send(
                    client, chat_id,
                    f"درخواست انتقال برای شناسهٔ {target_id} ساخته شد و تا ۲۴ ساعت معتبر است. "
                    "این فرمان را فقط به همان شخص بده تا در گفت‌وگوی خصوصی با ربات ارسال کند:\n"
                    + command
                    + "\nتا تأیید حساب مقصد انجام نشود، مالکیت تغییر نمی‌کند.",
                    [["لغو درخواست انتقال"], ["↩ بازگشت به پنل"]],
                    [["nxadmin:transfer:cancel"], ["nxadmin:back"]],
                )
            else:
                return False
        except (ValueError, AccessControlError) as exc:
            await self._send(client, chat_id, f"عملیات انجام نشد: {exc}")
        return True
