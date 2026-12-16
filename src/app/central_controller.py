"""Conversation controller for the central Rubika Bot Builder bot."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Awaitable, Callable

from src.app.message_format import clean_text, error as error_screen, screen, success, warning
from src.engine.graph_repository import GraphRepositoryError, SQLiteGraphRepository
from src.engine.nxb_package import NxbPackageError, MAX_PACKAGE_BYTES, HEADER, import_nxb_bytes_to_draft
from src.engine.template_customization import parse_owner_input, schema_from_nodes, schema_hash, TemplateCustomizationError
from src.storage.template_settings import SQLiteTemplateSettingsStore
from src.rubika.client import RubikaClient
from src.rubika.models import RubikaUpdate
from src.storage.database import managed_connection, transaction


logger = logging.getLogger(__name__)


STATUS_LABELS = {
    "active": "فعال",
    "disabled": "غیرفعال",
    "expired": "منقضی",
    "deleted": "حذف‌شده",
}


def main_menu_keypad() -> dict:
    return {
        "rows": [
            {"buttons": [
                {"id": "create_bot", "type": "Simple", "button_text": "➕ ساخت ربات جدید"},
                {"id": "my_bots", "type": "Simple", "button_text": "🤖 ربات‌های من"},
            ]},
            {"buttons": [
                {"id": "help", "type": "Simple", "button_text": "❔ راهنما"},
            ]},
            {"buttons": [
                {"id": "about", "type": "Simple", "button_text": "ℹ️ دربارهٔ پلتفرم"},
            ]},
        ],
        "resize_keyboard": True,
        "one_time_keyboard": False,
    }


def creation_step_keypad() -> dict:
    """A wizard-only keyboard; replaces the main menu at every creation step."""
    return {
        "rows": [{"buttons": [
            {"id": "cancel_creation", "type": "Simple", "button_text": "✖ لغو"},
        ]}],
        "resize_keyboard": True,
        "one_time_keyboard": False,
    }


def bot_list_keypad(rows: list) -> dict:
    buttons = [
        {"buttons": [{
            "id": f"manage_bot:{row['bot_id']}",
            "type": "Simple",
            "button_text": ("🤖 " + str(row["display_name"]))[:60],
        }]}
        for row in rows
    ]
    buttons.append({"buttons": [
        {"id": "main_menu", "type": "Simple", "button_text": "↩ منوی اصلی"}
    ]})
    return {"rows": buttons, "resize_keyboard": True, "one_time_keyboard": False}


def management_keypad(status: str, *, has_nxb_draft: bool = False, has_template_settings: bool = False) -> dict:
    if status == "active":
        toggle_label = "⏸ غیرفعال کردن"
    elif has_nxb_draft:
        toggle_label = "🚀 انتشار و فعال‌سازی"
    else:
        toggle_label = "▶️ فعال کردن"

    buttons = [
        {"buttons": [
            {"id": "edit_bot_name", "type": "Simple", "button_text": "✏️ ویرایش بات"},
            {
                "id": "toggle_bot_status",
                "type": "Simple",
                "button_text": toggle_label,
            },
        ]},
        {"buttons": [
            {"id": "delete_bot", "type": "Simple", "button_text": "🗑 حذف ربات"},
            {"id": "back_to_my_bots", "type": "Simple", "button_text": "↩ بازگشت"},
        ]},
    ]
    if status == "disabled":
        buttons.insert(1, {"buttons": [
            {"id": "import_nxb", "type": "Simple", "button_text": "📥 دریافت فایل نکسورا"},
        ]})
    if has_template_settings:
        insert_at = 2 if status == "disabled" else 1
        buttons.insert(insert_at, {"buttons": [
            {"id": "configure_template", "type": "Simple", "button_text": "⚙️ شخصی‌سازی ربات"},
        ]})
    if status not in {"active", "disabled"}:
        buttons[0]["buttons"] = [
            {"id": "edit_bot_name", "type": "Simple", "button_text": "✏️ ویرایش بات"}
        ]
    return {"rows": buttons, "resize_keyboard": True, "one_time_keyboard": False}


def delete_confirmation_keypad() -> dict:
    return {
        "rows": [
            {"buttons": [
                {"id": "confirm_delete_bot", "type": "Simple", "button_text": "⚠️ بله، حذف شود"},
                {"id": "cancel_delete_bot", "type": "Simple", "button_text": "↩ انصراف"},
            ]}
        ],
        "resize_keyboard": True,
        "one_time_keyboard": False,
    }


def management_input_keypad() -> dict:
    return {
        "rows": [{"buttons": [
            {"id": "cancel_management", "type": "Simple", "button_text": "✖ لغو و بازگشت"},
        ]}],
        "resize_keyboard": True,
        "one_time_keyboard": False,
    }


class CentralBotController:
    def __init__(self, client: RubikaClient, database_path: Path) -> None:
        self.client = client
        self.database_path = database_path
        self.graphs = SQLiteGraphRepository(database_path)
        self.template_settings_store = SQLiteTemplateSettingsStore(database_path)
        # Wired by run_central_bot.py so database management also updates live polling.
        self.on_bot_enabled: Callable[[str], Awaitable[None]] | None = None
        self.on_bot_disabled: Callable[[str], Awaitable[None]] | None = None
        self.on_bot_deleted: Callable[[str, str | None], Awaitable[None]] | None = None

    async def __call__(self, bot_id: str, update: RubikaUpdate) -> None:
        if update.event_type != "NewMessage" or update.new_message is None:
            return

        message = update.new_message
        text = str(message.get("text") or "").strip()
        aux_data = message.get("aux_data") or {}
        button_id = aux_data.get("button_id") if isinstance(aux_data, dict) else None
        button_id = str(button_id) if button_id is not None else ""
        owner_id = str(message.get("sender_id") or update.chat_id)
        self._ensure_user(owner_id)

        if text in {"/cancel", "لغو"} or button_id in {"cancel_creation", "cancel_management"}:
            self._cancel_creation(update.chat_id)
            self._cancel_management(update.chat_id)
            await self._send(update.chat_id, "فرایند لغو شد.", with_menu=True)
            return

        if text in {"/start", "شروع", "منوی اصلی"} or button_id == "main_menu":
            self._cancel_creation(update.chat_id)
            self._cancel_management(update.chat_id)
            await self._show_main_menu(update.chat_id)
            return

        if button_id == "my_bots" or text in {"ربات‌های من", "/mybots"}:
            self._cancel_creation(update.chat_id)
            self._cancel_management(update.chat_id)
            await self._show_my_bots(update.chat_id, owner_id)
            return

        if button_id == "create_bot" or text in {"ساخت ربات جدید", "ساخت ربات"}:
            with managed_connection(self.database_path) as connection:
                owned_count = connection.execute(
                    "SELECT COUNT(*) FROM bots WHERE owner_user_id=? AND status != 'deleted'",
                    (owner_id,),
                ).fetchone()[0]
            if owned_count >= 10:
                await self._send(update.chat_id, "به سقف فعلی ساخت ربات رسیده‌ای؛ هر کاربر حداکثر ۱۰ ربات می‌تواند داشته باشد.", with_menu=True)
                return
            self._cancel_management(update.chat_id)
            self._begin_creation(update.chat_id, owner_id)
            await self._send(
                update.chat_id,
                "مرحلهٔ ۱ از ۲: نام ربات\n\nنامی برای رباتت وارد کن. این نام در پنل مدیریت نمایش داده می‌شود.\nبرای لغو، دکمهٔ «لغو» را بزن.",
                keypad=creation_step_keypad(),
            )
            return

        if button_id == "help" or text == "راهنما":
            await self._send(
                update.chat_id,
                screen(
                    "راهنمای سریع",
                    "۱. از «ساخت ربات جدید» یک پیش‌نویس بساز.\n"
                    "۲. اتصال توکن فقط از کنسول محلی و به‌صورت امن انجام می‌شود.\n"
                    "۳. از «ربات‌های من» ربات را انتخاب کن.\n"
                    "۴. در مدیریت ربات، گزینهٔ دریافت فایل نکسورا را بزن و فایل .nxb را ارسال کن.\n"
                    "۵. پس از واردسازی، ربات را در صورت نیاز فعال کن.",
                    icon="📘",
                    footer="توکن ربات را هرگز در چت ارسال نکن.",
                ),
                with_menu=True,
            )
            return
        if button_id == "about" or text == "دربارهٔ پلتفرم":
            await self._send(
                update.chat_id,
                screen(
                    "دربارهٔ پلتفرم",
                    "این ربات برای ثبت و مدیریت ربات‌های روبیکا و دریافت خروجی برنامهٔ نکسورا استفاده می‌شود.\n"
                    "منطق ربات با گراف کنترل‌شده اجرا می‌شود؛ کد دلخواه، shell یا دسترسی آزاد به فایل اجرا نمی‌شود.",
                    icon="ℹ️",
                    footer="نسخهٔ محلی آزمایشی — Python + SQLite",
                ),
                with_menu=True,
            )
            return

        if button_id.startswith("manage_bot:"):
            selected_bot_id = button_id.partition(":")[2]
            await self._begin_management(update.chat_id, owner_id, selected_bot_id)
            return

        creation = self._get_creation_session(update.chat_id)
        if creation and text:
            await self._handle_creation_step(update.chat_id, owner_id, text, creation)
            return

        management = self._get_management_session(update.chat_id)
        if management and management["owner_user_id"] != owner_id:
            await self._send(update.chat_id, "این عملیات متعلق به کاربر دیگری است.")
            return

        if management and management["step"] == "template_setup" and text:
            await self._handle_template_reply(
                update.chat_id, owner_id, management["bot_id"], text
            )
            return

        if management and management["step"] == "awaiting_nxb":
            uploaded = message.get("file") or message.get("document")
            if not isinstance(uploaded, dict):
                if text:
                    await self._send(update.chat_id, "منتظر فایل .nxb هستم. فایل را به‌صورت پیوست ارسال کن یا «لغو» را بزن.", keypad=management_input_keypad())
                return
            file_id = uploaded.get("file_id")
            file_name = uploaded.get("file_name") or uploaded.get("name") or ""
            file_size = uploaded.get("size")
            if not isinstance(file_id, str) or not file_id or not isinstance(file_name, str) or not file_name.lower().endswith(".nxb"):
                await self._send(update.chat_id, "فایل معتبر نیست؛ فقط خروجی با پسوند .nxb پذیرفته می‌شود.", keypad=management_input_keypad())
                return
            try:
                if file_size is not None and int(file_size) > HEADER.size + MAX_PACKAGE_BYTES:
                    raise NxbPackageError("حجم فایل از سقف ۲ مگابایت بیشتر است.")
                data = await self.client.download_file(file_id, max_bytes=HEADER.size + MAX_PACKAGE_BYTES)
                imported = import_nxb_bytes_to_draft(
                    data, self.graphs, management["bot_id"], owner_id, file_name=file_name
                )
            except (NxbPackageError, ValueError, RuntimeError) as exc:
                await self._send(update.chat_id, error_screen("واردسازی انجام نشد", str(exc)), keypad=management_input_keypad())
                return
            except Exception:
                logger.exception("NXB download/import failed")
                await self._send(update.chat_id, error_screen("دریافت فایل ناموفق بود", "دریافت فایل از روبیکا انجام نشد؛ دوباره تلاش کن."), keypad=management_input_keypad())
                return
            self._set_management_step(update.chat_id, owner_id, "menu")
            await self._send(
                update.chat_id,
                success(
                    "فایل نکسورا وارد شد",
                    f"گراف با {len(imported.nodes)} بلوک و {len(imported.edges)} اتصال در پیش‌نویس ذخیره شد. "
                    "هنوز نسخهٔ فعال تغییر نکرده است. برای انتشار گراف جدید، دکمهٔ «انتشار و فعال‌سازی» را بزن."
                ),
            )
            await self._show_bot_management(update.chat_id, owner_id, management["bot_id"])
            return

        if management and management["step"] == "awaiting_name" and text:
            await self._handle_rename(update.chat_id, owner_id, text, management["bot_id"])
            return

        if not management:
            if text:
                await self._show_main_menu(update.chat_id)
            return

        if button_id in {"edit_bot_name", "toggle_bot_status", "delete_bot", "import_nxb", "configure_template"} and management["step"] not in {"menu", "awaiting_nxb"}:
            await self._show_bot_management(update.chat_id, owner_id, management["bot_id"])
            return
        if button_id == "confirm_delete_bot" and management["step"] != "confirm_delete":
            await self._send(update.chat_id, "برای حذف ابتدا دکمهٔ «حذف ربات» را بزن و سپس تأیید کن.")
            await self._show_bot_management(update.chat_id, owner_id, management["bot_id"])
            return

        if button_id == "edit_bot_name":
            self._set_management_step(update.chat_id, owner_id, "awaiting_name")
            current = self._get_managed_bot(management["bot_id"], owner_id)
            current_name = current["display_name"] if current else "ناموجود"
            await self._send(
                update.chat_id,
                f"نام فعلی: «{current_name}»\nنام جدید را بفرست. نام باید بین ۲ تا ۴۰ نویسه باشد.",
                keypad=management_input_keypad(),
            )
        elif button_id == "toggle_bot_status":
            await self._toggle_bot_status(update.chat_id, owner_id, management["bot_id"])
        elif button_id == "configure_template":
            await self._begin_template_setup(
                update.chat_id, owner_id, management["bot_id"]
            )
        elif button_id == "import_nxb":
            bot = self._get_managed_bot(management["bot_id"], owner_id)
            if bot is None:
                await self._send(update.chat_id, "ربات پیدا نشد.", with_menu=True)
                return
            if bot["status"] != "disabled":
                await self._send(update.chat_id, "برای جایگزینی پیش‌نویس، ابتدا ربات را غیرفعال کن.", keypad=management_keypad(bot["status"]))
                return
            self._set_management_step(update.chat_id, owner_id, "awaiting_nxb")
            await self._send(update.chat_id, "فایل خروجی نکسورا با پسوند .nxb را همین‌جا به‌صورت فایل ارسال کن.\\n\\nحداکثر حجم مجاز ۲ مگابایت است. پس از بررسی، فقط پیش‌نویس جایگزین می‌شود و ربات منتشر یا فعال نخواهد شد.", keypad=management_input_keypad())
        elif button_id == "delete_bot":
            self._set_management_step(update.chat_id, owner_id, "confirm_delete")
            await self._send(
                update.chat_id,
                "حذف این ربات دائمی است و نسخه‌ها، گراف، سوابق اجرا و اطلاعات ذخیره‌شدهٔ آن نیز از دیتابیس پاک می‌شوند.\n\nآیا مطمئنی؟",
                keypad=delete_confirmation_keypad(),
            )
        elif button_id == "confirm_delete_bot":
            await self._delete_bot(update.chat_id, owner_id, management["bot_id"])
        elif button_id == "cancel_delete_bot":
            self._set_management_step(update.chat_id, owner_id, "menu")
            await self._show_bot_management(update.chat_id, owner_id, management["bot_id"])
        elif button_id == "back_to_my_bots":
            self._cancel_management(update.chat_id)
            await self._show_my_bots(update.chat_id, owner_id)
        elif management["step"] == "confirm_delete":
            await self._send(update.chat_id, "برای حذف، دکمهٔ «بله، حذف شود» یا «انصراف» را انتخاب کن.", keypad=delete_confirmation_keypad())

    def _ensure_user(self, owner_id: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute(
                "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
                (owner_id,),
            )

    async def _show_my_bots(self, chat_id: str, owner_id: str) -> None:
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT bot_id, display_name, status, created_at
                   FROM bots WHERE owner_user_id = ? AND status != 'deleted'
                   ORDER BY created_at DESC, bot_id DESC LIMIT 10""",
                (owner_id,),
            ).fetchall()
            total = connection.execute(
                "SELECT COUNT(*) FROM bots WHERE owner_user_id = ? AND status != 'deleted'",
                (owner_id,),
            ).fetchone()[0]

        if not rows:
            await self._send(
                chat_id,
                "هنوز رباتی به حساب شما متصل نشده است.\n\n"
                "برای شروع، گزینهٔ «ساخت ربات جدید» را انتخاب کنید.",
                with_menu=True,
            )
            return

        lines = []
        for index, row in enumerate(rows, start=1):
            status = STATUS_LABELS.get(row["status"], "نامشخص")
            symbol = "🟢" if row["status"] == "active" else "⚪"
            lines.append(f"{index}. {symbol} {row['display_name']}  —  {status}")
        if total > len(rows):
            lines.append(f"\n۱۰ مورد از {total} ربات نمایش داده شد.")
        lines.append("\nبرای مدیریت، دکمهٔ نام ربات را انتخاب کن.")
        await self._send(
            chat_id,
            screen("ربات‌های من", "\n".join(lines), icon="🤖"),
            keypad=bot_list_keypad(rows),
        )

    async def _begin_management(self, chat_id: str, owner_id: str, bot_id: str) -> None:
        bot = self._get_managed_bot(bot_id, owner_id)
        if bot is None:
            await self._send(chat_id, "این ربات پیدا نشد یا به حساب شما تعلق ندارد.", with_menu=True)
            return
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO bot_management_sessions (chat_id, owner_user_id, bot_id, step)
                   VALUES (?, ?, ?, 'menu')
                   ON CONFLICT(chat_id) DO UPDATE SET owner_user_id=excluded.owner_user_id,
                   bot_id=excluded.bot_id, step='menu', updated_at=CURRENT_TIMESTAMP""",
                (chat_id, owner_id, bot_id),
            )
        await self._show_bot_management(chat_id, owner_id, bot_id)

    async def _show_bot_management(self, chat_id: str, owner_id: str, bot_id: str) -> None:
        bot = self._get_managed_bot(bot_id, owner_id)
        if bot is None:
            self._cancel_management(chat_id)
            await self._send(chat_id, "این ربات دیگر در حساب شما وجود ندارد.", with_menu=True)
            return
        status = STATUS_LABELS.get(bot["status"], "نامشخص")
        pending_nxb = (
            self.graphs.pending_nxb_import(bot_id, owner_id)
            if bot["status"] == "disabled" else None
        )
        body = (
            f"وضعیت: {status}\n"
            f"نسخهٔ منتشرشده: {bot['active_version'] or 'ندارد'}\n\n"
            "از این بخش می‌توانی نام و وضعیت ربات را مدیریت کنی یا فایل خروجی نکسورا را وارد کنی."
        )
        if pending_nxb is not None:
            body += (
                f"\n\nپیش‌نویس NEXORA آمادهٔ انتشار است: نسخهٔ {pending_nxb['version']}"
                f"\nفایل: {pending_nxb['file_name']}"
                f"\nبلوک‌ها: {pending_nxb['node_count']}  |  اتصال‌ها: {pending_nxb['edge_count']}"
                "\nبرای جایگزینی نسخهٔ فعال با این گراف، «انتشار و فعال‌سازی» را بزن."
            )
        template_schema = self._template_schema_for_bot(bot_id, owner_id, pending_nxb=pending_nxb)
        if template_schema is not None:
            body += "\n\nاین قالب فرم شخصی‌سازی دارد؛ می‌توانی پیام‌ها و گزینه‌های تعریف‌شده توسط توسعه‌دهنده را بدون ویرایش منطق ربات تغییر بدهی."
        await self._send(
            chat_id,
            screen(
                f"مدیریت ربات: {bot['display_name']}",
                body,
                icon="🤖",
            ),
            keypad=management_keypad(
                bot["status"],
                has_nxb_draft=pending_nxb is not None,
                has_template_settings=template_schema is not None,
            ),
        )

    def _template_schema_for_bot(self, bot_id: str, owner_id: str, *, pending_nxb=None):
        bot = self._get_managed_bot(bot_id, owner_id)
        if bot is None:
            return None
        try:
            if pending_nxb is not None:
                definition = self.graphs.get_draft(bot_id, owner_id)
            elif bot["status"] == "active":
                definition = self.graphs.get_published(bot_id, owner_id)
            else:
                return None
            return schema_from_nodes(definition.nodes)
        except Exception as exc:
            logger.warning(
                "Could not read template manifest for bot %s (%s)",
                bot_id, type(exc).__name__,
            )
            return None

    async def _begin_template_setup(self, chat_id: str, owner_id: str, bot_id: str) -> None:
        bot = self._get_managed_bot(bot_id, owner_id)
        pending = self.graphs.pending_nxb_import(bot_id, owner_id) if bot and bot["status"] == "disabled" else None
        schema = self._template_schema_for_bot(bot_id, owner_id, pending_nxb=pending)
        if schema is None:
            await self._send(chat_id, "این نسخه فرم شخصی‌سازی قابل تنظیمی ندارد.")
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return
        values = self.template_settings_store.load_values(bot_id, schema)
        digest = schema_hash(schema)
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO bot_template_setup_sessions
                   (chat_id, owner_user_id, bot_id, schema_hash, field_index, values_json)
                   VALUES (?, ?, ?, ?, 0, ?)
                   ON CONFLICT(chat_id) DO UPDATE SET
                     owner_user_id=excluded.owner_user_id, bot_id=excluded.bot_id,
                     schema_hash=excluded.schema_hash, field_index=0,
                     values_json=excluded.values_json, updated_at=CURRENT_TIMESTAMP""",
                (chat_id, owner_id, bot_id, digest,
                 json.dumps(values, ensure_ascii=False, separators=(",", ":"))),
            )
        self._set_management_step(chat_id, owner_id, "template_setup")
        await self._send_template_prompt(chat_id, owner_id, bot_id, schema, 0, values)

    async def _send_template_prompt(
        self, chat_id: str, owner_id: str, bot_id: str, schema: dict,
        field_index: int, values: dict,
    ) -> None:
        field = schema["fields"][field_index]
        count = len(schema["fields"])
        value = values.get(field["key"], field["default"])
        type_labels = {
            "text": "متن کوتاه", "textarea": "متن چندخطی", "number": "عدد",
            "boolean": "بله یا خیر", "select": "انتخاب یک گزینه",
            "multiselect": "انتخاب چند گزینه",
        }
        lines = [
            f"شخصی‌سازی: {schema['title']}",
            f"فیلد {field_index + 1} از {count}: {field['label']}",
            f"نوع: {type_labels[field['type']]}",
        ]
        if field.get("description"):
            lines.append(field["description"])
        if field.get("placeholder"):
            lines.append("راهنما: " + field["placeholder"])
        if field["type"] in {"select", "multiselect"}:
            lines.append("گزینه‌ها:")
            lines.extend(
                f"• {item['label']} — {item['value']}" for item in field["options"]
            )
            if field["type"] == "multiselect":
                lines.append("برای چند انتخاب، گزینه‌ها را با ویرگول جدا کن.")
        if field["type"] == "number":
            if field.get("min") is not None: lines.append(f"حداقل: {field['min']}")
            if field.get("max") is not None: lines.append(f"حداکثر: {field['max']}")
        lines.append("مقدار فعلی: " + str(value))
        if field["required"]:
            lines.append("این فیلد اجباری است.")
        lines.append("مقدار جدید را بفرست؛ برای حفظ مقدار فعلی «حفظ» و برای مقدار پیش‌فرض «پیش‌فرض» را بفرست. برای خروج «لغو» را بزن.")
        await self._send(
            chat_id, "\n".join(lines), keypad=management_input_keypad()
        )

    async def _handle_template_reply(
        self, chat_id: str, owner_id: str, bot_id: str, text: str,
    ) -> None:
        with managed_connection(self.database_path) as connection:
            session = connection.execute(
                """SELECT owner_user_id, bot_id, schema_hash, field_index, values_json
                   FROM bot_template_setup_sessions WHERE chat_id=?""",
                (chat_id,),
            ).fetchone()
        if session is None or session["owner_user_id"] != owner_id or session["bot_id"] != bot_id:
            self._set_management_step(chat_id, owner_id, "menu")
            await self._send(chat_id, "فرایند شخصی‌سازی پیدا نشد؛ دوباره آن را آغاز کن.")
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return
        bot = self._get_managed_bot(bot_id, owner_id)
        pending = self.graphs.pending_nxb_import(bot_id, owner_id) if bot and bot["status"] == "disabled" else None
        schema = self._template_schema_for_bot(bot_id, owner_id, pending_nxb=pending)
        if schema is None or schema_hash(schema) != session["schema_hash"]:
            with transaction(self.database_path) as connection:
                connection.execute("DELETE FROM bot_template_setup_sessions WHERE chat_id=?", (chat_id,))
            self._set_management_step(chat_id, owner_id, "menu")
            await self._send(chat_id, "مشخصات فرم این قالب تغییر کرده است. لطفاً شخصی‌سازی را دوباره آغاز کن.")
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return
        try:
            values = json.loads(session["values_json"])
            index = int(session["field_index"])
            field = schema["fields"][index]
            normalized = text.strip().casefold()
            if normalized in {"حفظ", "بدون تغییر"}:
                pass
            elif normalized in {"پیش‌فرض", "پیش فرض"}:
                values[field["key"]] = field["default"]
            elif normalized in {"خالی", "پاک کردن"}:
                if field["required"]:
                    raise TemplateCustomizationError("این فیلد اجباری است و نمی‌تواند خالی باشد.")
                values[field["key"]] = "" if field["type"] in {"text", "textarea"} else field["default"]
            else:
                values[field["key"]] = parse_owner_input(field, text)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            await self._send(
                chat_id,
                f"مقدار پذیرفته نشد: {exc}\nلطفاً مقدار این فیلد را دوباره بفرست.",
                keypad=management_input_keypad(),
            )
            return

        next_index = index + 1
        if next_index >= len(schema["fields"]):
            try:
                self.template_settings_store.save_values(bot_id, schema, values)
            except Exception as exc:
                await self._send(chat_id, f"ذخیره تنظیمات انجام نشد: {exc}")
                return
            with transaction(self.database_path) as connection:
                connection.execute("DELETE FROM bot_template_setup_sessions WHERE chat_id=?", (chat_id,))
            self._set_management_step(chat_id, owner_id, "menu")
            await self._send(
                chat_id,
                success("شخصی‌سازی ذخیره شد", "تنظیمات این ربات ذخیره شدند و از اجرای بعدی استفاده می‌شوند."),
            )
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return

        with transaction(self.database_path) as connection:
            connection.execute(
                """UPDATE bot_template_setup_sessions
                   SET field_index=?, values_json=?, updated_at=CURRENT_TIMESTAMP
                   WHERE chat_id=? AND owner_user_id=? AND bot_id=?""",
                (next_index, json.dumps(values, ensure_ascii=False, separators=(",", ":")),
                 chat_id, owner_id, bot_id),
            )
        await self._send_template_prompt(chat_id, owner_id, bot_id, schema, next_index, values)

    def _get_managed_bot(self, bot_id: str, owner_id: str):
        with managed_connection(self.database_path) as connection:
            return connection.execute(
                """SELECT bot_id, display_name, status, active_version, credential_id
                   FROM bots WHERE bot_id = ? AND owner_user_id = ? AND status != 'deleted'""",
                (bot_id, owner_id),
            ).fetchone()

    def _get_management_session(self, chat_id: str):
        with managed_connection(self.database_path) as connection:
            return connection.execute(
                """SELECT owner_user_id, bot_id, step
                   FROM bot_management_sessions WHERE chat_id = ?""",
                (chat_id,),
            ).fetchone()

    def _set_management_step(self, chat_id: str, owner_id: str, step: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute(
                """UPDATE bot_management_sessions SET step=?, updated_at=CURRENT_TIMESTAMP
                   WHERE chat_id=? AND owner_user_id=?""",
                (step, chat_id, owner_id),
            )

    def _cancel_management(self, chat_id: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute("DELETE FROM bot_management_sessions WHERE chat_id = ?", (chat_id,))
            connection.execute("DELETE FROM bot_template_setup_sessions WHERE chat_id = ?", (chat_id,))

    async def _handle_rename(self, chat_id: str, owner_id: str, new_name: str, bot_id: str) -> None:
        if len(new_name) < 2 or len(new_name) > 40 or any(ord(char) < 32 for char in new_name):
            await self._send(
                chat_id,
                "نام باید بین ۲ تا ۴۰ نویسه باشد و نویسهٔ کنترلی نداشته باشد. دوباره نام را بفرست.",
                keypad=management_input_keypad(),
            )
            return
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                """UPDATE bots SET display_name=?, updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND owner_user_id=? AND status != 'deleted'""",
                (new_name, bot_id, owner_id),
            )
            renamed = cursor.rowcount == 1
            if renamed:
                connection.execute(
                    """UPDATE bot_management_sessions SET step='menu', updated_at=CURRENT_TIMESTAMP
                       WHERE chat_id=? AND owner_user_id=? AND bot_id=?""",
                    (chat_id, owner_id, bot_id),
                )
        if not renamed:
            await self._send(chat_id, "ربات پیدا نشد یا دیگر قابل ویرایش نیست.", with_menu=True)
            return
        await self._send(chat_id, "نام ربات با موفقیت تغییر کرد.")
        await self._show_bot_management(chat_id, owner_id, bot_id)

    async def _toggle_bot_status(self, chat_id: str, owner_id: str, bot_id: str) -> None:
        bot = self._get_managed_bot(bot_id, owner_id)
        if bot is None:
            await self._send(chat_id, "ربات پیدا نشد.", with_menu=True)
            return

        if bot["status"] == "active":
            with transaction(self.database_path) as connection:
                connection.execute(
                    """UPDATE bots SET status='disabled', updated_at=CURRENT_TIMESTAMP
                       WHERE bot_id=? AND owner_user_id=?""",
                    (bot_id, owner_id),
                )
            warning = ""
            if self.on_bot_disabled is not None:
                try:
                    await self.on_bot_disabled(bot_id)
                except Exception:
                    logger.exception("Could not stop runtime for disabled bot")
                    warning = "\nتوقف poller کامل نشد؛ برای اطمینان برنامهٔ مرکزی را restart کن."
            await self._send(chat_id, "ربات غیرفعال شد." + warning)
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return

        if bot["status"] != "disabled":
            await self._send(chat_id, "وضعیت این ربات قابل تغییر نیست.")
            return

        previous_active_version = bot["active_version"]
        pending_nxb = self.graphs.pending_nxb_import(bot_id, owner_id)
        published_nxb_version = None

        if pending_nxb is not None:
            try:
                published_nxb_version = self.graphs.publish_imported_draft(
                    bot_id, owner_id, int(pending_nxb["version"])
                )
            except Exception:
                logger.exception("Could not validate/publish imported NXB draft")
                await self._send(
                    chat_id,
                    error_screen(
                        "انتشار انجام نشد",
                        "گراف NEXORA اعتبارسنجی یا منتشر نشد. ربات و نسخهٔ فعال قبلی بدون تغییر باقی ماندند؛ پیش‌نویس را بررسی و دوباره تلاش کن.",
                    ),
                    keypad=management_keypad("disabled", has_nxb_draft=True),
                )
                await self._show_bot_management(chat_id, owner_id, bot_id)
                return
        else:
            with managed_connection(self.database_path) as connection:
                published = connection.execute(
                    """SELECT 1 FROM bot_versions
                       WHERE bot_id=? AND version=? AND version_status='published'""",
                    (bot_id, bot["active_version"]),
                ).fetchone() if bot["active_version"] is not None else None
            if published is None:
                await self._send(
                    chat_id,
                    "این ربات هنوز نسخهٔ منتشرشده ندارد؛ ابتدا فایل NEXORA را وارد کن تا پیش‌نویس قابل انتشار ساخته شود.",
                    keypad=management_keypad("disabled"),
                )
                return

        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                """UPDATE bots SET status='active', updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND owner_user_id=? AND status='disabled'""",
                (bot_id, owner_id),
            )
            activated = cursor.rowcount == 1
        if not activated:
            if published_nxb_version is not None:
                try:
                    self.graphs.rollback_imported_publish(
                        bot_id, owner_id, published_nxb_version, previous_active_version
                    )
                except Exception:
                    logger.exception("Could not roll back NXB publication after activation race")
            await self._send(chat_id, "وضعیت ربات هم‌زمان تغییر کرد؛ عملیات انتشار متوقف شد.")
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return

        try:
            if self.on_bot_enabled is not None:
                await self.on_bot_enabled(bot_id)
        except Exception:
            logger.exception("Could not load runtime for enabled bot")
            if self.on_bot_disabled is not None:
                try:
                    await self.on_bot_disabled(bot_id)
                except Exception:
                    logger.exception("Could not clean up partially loaded bot runtime")
            with transaction(self.database_path) as connection:
                connection.execute(
                    "UPDATE bots SET status='disabled', updated_at=CURRENT_TIMESTAMP WHERE bot_id=? AND owner_user_id=?",
                    (bot_id, owner_id),
                )
            rollback_warning = ""
            if published_nxb_version is not None:
                try:
                    self.graphs.rollback_imported_publish(
                        bot_id, owner_id, published_nxb_version, previous_active_version
                    )
                except Exception:
                    logger.exception("Could not restore the previous graph after NXB activation failure")
                    rollback_warning = " بازیابی نسخهٔ قبلی خودکار انجام نشد؛ وضعیت دیتابیس باید بررسی شود."
            await self._send(
                chat_id,
                error_screen(
                    "فعال‌سازی انجام نشد",
                    "ربات غیرفعال ماند. "
                    + ("انتشار NEXORA نیز برگشت داده شد و نسخهٔ قبلی بازیابی شد." if published_nxb_version is not None and not rollback_warning else "اعتبارنامه یا اجرای ربات را بررسی کن.")
                    + rollback_warning,
                ),
            )
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return

        if published_nxb_version is not None:
            message = f"نسخهٔ NEXORA شمارهٔ {published_nxb_version} منتشر شد و ربات با همان گراف فعال شد."
        else:
            message = "ربات فعال شد و به چرخهٔ اجرا اضافه شد."
        await self._send(chat_id, message)
        await self._show_bot_management(chat_id, owner_id, bot_id)

    async def _delete_bot(self, chat_id: str, owner_id: str, bot_id: str) -> None:
        with transaction(self.database_path) as connection:
            bot = connection.execute(
                """SELECT credential_id FROM bots
                   WHERE bot_id=? AND owner_user_id=? AND status != 'deleted'""",
                (bot_id, owner_id),
            ).fetchone()
            if bot is not None:
                credential_id = bot["credential_id"]
                # Remove tables without foreign keys explicitly; the other bot data
                # is removed through ON DELETE CASCADE.
                connection.execute("UPDATE bots SET status='deleted' WHERE bot_id=?", (bot_id,))
                connection.execute("DELETE FROM runtime_offsets WHERE bot_id=?", (bot_id,))
                connection.execute("DELETE FROM processed_runtime_updates WHERE bot_id=?", (bot_id,))
                connection.execute("DELETE FROM bots WHERE bot_id=? AND owner_user_id=?", (bot_id, owner_id))
                connection.execute("DELETE FROM bot_management_sessions WHERE chat_id=?", (chat_id,))
        if bot is None:
            await self._send(chat_id, "ربات پیدا نشد یا قبلاً حذف شده است.", with_menu=True)
            return

        cleanup_warning = ""
        if self.on_bot_deleted is not None:
            try:
                await self.on_bot_deleted(bot_id, credential_id)
            except Exception:
                logger.exception("Bot database record deleted, but runtime/credential cleanup failed")
                cleanup_warning = "\nرکورد دیتابیس حذف شد، اما پاک‌سازی کامل فایل اعتبارنامه انجام نشد؛ برنامه را restart کن و فایل باقی‌مانده را بررسی کن."
        await self._send(chat_id, "ربات و اطلاعات وابسته‌اش از دیتابیس حذف شد." + cleanup_warning, with_menu=True)

    def _begin_creation(self, chat_id: str, owner_id: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO bot_creation_sessions (chat_id, owner_user_id, step, display_name)
                   VALUES (?, ?, 'awaiting_name', NULL)
                   ON CONFLICT(chat_id) DO UPDATE SET owner_user_id=excluded.owner_user_id,
                   step='awaiting_name', display_name=NULL, updated_at=CURRENT_TIMESTAMP""",
                (chat_id, owner_id),
            )

    def _get_creation_session(self, chat_id: str):
        with managed_connection(self.database_path) as connection:
            return connection.execute(
                "SELECT owner_user_id, step, display_name FROM bot_creation_sessions WHERE chat_id = ?",
                (chat_id,),
            ).fetchone()

    def _cancel_creation(self, chat_id: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute("DELETE FROM bot_creation_sessions WHERE chat_id = ?", (chat_id,))

    async def _handle_creation_step(self, chat_id: str, owner_id: str, text: str, session) -> None:
        if session["owner_user_id"] != owner_id:
            await self._send(chat_id, "این فرایند متعلق به کاربر دیگری است.")
            return

        if session["step"] == "awaiting_name":
            if len(text) < 2 or len(text) > 40 or any(ord(char) < 32 for char in text):
                await self._send(
                    chat_id,
                    "نام باید بین ۲ تا ۴۰ نویسه باشد. دوباره نام را بفرست.",
                    keypad=creation_step_keypad(),
                )
                return
            with transaction(self.database_path) as connection:
                connection.execute(
                    """UPDATE bot_creation_sessions SET display_name=?, step='awaiting_token',
                       updated_at=CURRENT_TIMESTAMP WHERE chat_id=? AND owner_user_id=?""",
                    (text, chat_id, owner_id),
                )
            await self._send(
                chat_id,
                f"نام «{text}» برای پیش‌نویس ثبت شد.\n\n"
                "مرحلهٔ ۲ از ۲: اتصال امن Token. برای جلوگیری از باقی‌ماندن Token در تاریخچهٔ چت، "
                "آن را اینجا ارسال نکن. در نسخهٔ آزمایشی فعلی، مدیر پروژه اتصال را از کنسول محلی "
                "با دستور `python -m scripts.connect_bot` انجام می‌دهد. پس از اعتبارسنجی، ربات ثبت می‌شود.\n\n"
                "برای لغو پیش‌نویس، دکمهٔ «لغو» را بزن.",
                keypad=creation_step_keypad(),
            )
            return

        await self._send(
            chat_id,
            "این پیش‌نویس منتظر اتصال امن از کنسول محلی است. Token را در چت ارسال نکن؛ "
            "مدیر پروژه باید دستور `python -m scripts.connect_bot` را اجرا کند.",
            keypad=creation_step_keypad(),
        )

    async def _send(
        self,
        chat_id: str,
        text: str,
        *,
        with_menu: bool = False,
        keypad: dict | None = None,
    ) -> None:
        # Deliver the actual reply first. Keypad editing is a separate chat-level
        # API call and must never delay the user-visible response.
        await self.client.send_message(chat_id, clean_text(text))
        target_keypad = main_menu_keypad() if with_menu else keypad
        if target_keypad is not None:
            try:
                await self.client.edit_chat_keypad(chat_id, target_keypad)
            except Exception as exc:
                # The message has already been delivered. A keyboard failure must
                # not cause polling to redeliver the same update and duplicate it.
                logger.warning("Could not update chat keypad (%s)", type(exc).__name__)

    async def _show_main_menu(self, chat_id: str) -> None:
        await self._send(
            chat_id,
            screen(
                "به Rubika Bot Builder خوش آمدید",
                "برای شروع یکی از بخش‌های زیر را انتخاب کن.\n\n"
                "گراف را در برنامهٔ نکسورا بساز و فایل خروجی را برای واردسازی ارسال کن.",
                icon="🚀",
                footer="ساخت، آزمایش و انتشار ربات‌های روبیکا",
            ),
            with_menu=True,
        )
