"""Conversation controller for the central Rubika Bot Builder bot."""

from __future__ import annotations

import json
import logging
import sqlite3
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Awaitable, Callable

from src.app.message_format import clean_text, error as error_screen, screen, success, warning
from src.engine.graph_repository import GraphRepositoryError, SQLiteGraphRepository
from src.engine.validation import GraphValidationError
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
                {"id": "templates", "type": "Simple", "button_text": "🧩 ربات‌های آماده"},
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


def management_keypad(status: str) -> dict:
    buttons = [
        {"buttons": [
            {"id": "edit_bot_name", "type": "Simple", "button_text": "✏️ ویرایش بات"},
            {
                "id": "toggle_bot_status",
                "type": "Simple",
                "button_text": "⏸ غیرفعال کردن" if status == "active" else "▶️ فعال کردن",
            },
        ]},
        {"buttons": [
            {"id": "build_graph", "type": "Simple", "button_text": "🧱 ساخت منطق ربات"},
        ]},
        {"buttons": [
            {"id": "delete_bot", "type": "Simple", "button_text": "🗑 حذف ربات"},
            {"id": "back_to_my_bots", "type": "Simple", "button_text": "↩ بازگشت"},
        ]},
    ]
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


def graph_builder_keypad() -> dict:
    rows = [
        {"buttons": [
            {"id": "graph_add_reply", "type": "Simple", "button_text": "📝 افزودن پاسخ"},
            {"id": "graph_add_condition", "type": "Simple", "button_text": "🔀 شرط برابر"},
            {"id": "graph_add_condition_contains", "type": "Simple", "button_text": "🔎 شامل عبارت"},
        ]},
        {"buttons": [
            {"id": "graph_add_variable", "type": "Simple", "button_text": "🧠 متغیر موقت"},
            {"id": "graph_add_state", "type": "Simple", "button_text": "💾 حافظهٔ مکالمه"},
        ]},
        {"buttons": [
            {"id": "graph_delete_state", "type": "Simple", "button_text": "🧹 حذف از حافظه"},
        ]},
        {"buttons": [
            {"id": "graph_add_delay", "type": "Simple", "button_text": "⏱ مکث کوتاه"},
            {"id": "graph_preview", "type": "Simple", "button_text": "🔍 پیش‌نمایش"},
        ]},
        {"buttons": [
            {"id": "graph_publish", "type": "Simple", "button_text": "✅ اعتبارسنجی و انتشار"},
        ]},
        {"buttons": [
            {"id": "graph_back", "type": "Simple", "button_text": "↩ مدیریت ربات"},
        ]},
    ]
    return {"rows": rows, "resize_keyboard": True, "one_time_keyboard": False}


class CentralBotController:
    def __init__(self, client: RubikaClient, database_path: Path) -> None:
        self.client = client
        self.database_path = database_path
        self.graphs = SQLiteGraphRepository(database_path)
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
            self._cancel_builder(update.chat_id)
            await self._send(update.chat_id, "فرایند لغو شد.", with_menu=True)
            return

        if text in {"/start", "شروع", "منوی اصلی"} or button_id == "main_menu":
            self._cancel_creation(update.chat_id)
            self._cancel_management(update.chat_id)
            self._cancel_builder(update.chat_id)
            await self._show_main_menu(update.chat_id)
            return

        if button_id == "my_bots" or text in {"ربات‌های من", "/mybots"}:
            self._cancel_creation(update.chat_id)
            self._cancel_management(update.chat_id)
            self._cancel_builder(update.chat_id)
            await self._show_my_bots(update.chat_id, owner_id)
            return

        if button_id == "create_bot" or text in {"ساخت ربات جدید", "ساخت ربات"}:
            self._cancel_management(update.chat_id)
            self._cancel_builder(update.chat_id)
            self._begin_creation(update.chat_id, owner_id)
            await self._send(
                update.chat_id,
                "مرحلهٔ ۱ از ۲: نام ربات\n\nنامی برای رباتت وارد کن. این نام در پنل مدیریت نمایش داده می‌شود.\nبرای لغو، دکمهٔ «لغو» را بزن.",
                keypad=creation_step_keypad(),
            )
            return

        if button_id == "templates" or text == "ربات‌های آماده":
            await self._send(
                update.chat_id,
                screen(
                    "کتابخانهٔ الگوها",
                    "قالب‌های آماده هنوز به نسخهٔ اجرایی متصل نشده‌اند.\n"
                    "در حال حاضر می‌توانی از بخش «ساخت منطق ربات» گراف اختصاصی بسازی.",
                    icon="🧩",
                ),
                with_menu=True,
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
                    "۴. در «ساخت منطق ربات» پاسخ، شرط، مکث و متغیر اضافه کن.\n"
                    "۵. گراف را اعتبارسنجی و منتشر کن؛ سپس ربات را فعال کن.",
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
                    "Rubika Bot Builder یک محیط بلوکی برای طراحی، اعتبارسنجی و اجرای ربات‌های روبیکاست.\n"
                    "منطق ربات با گراف کنترل‌شده اجرا می‌شود؛ کد دلخواه، shell یا دسترسی آزاد به فایل اجرا نمی‌شود.",
                    icon="ℹ️",
                    footer="نسخهٔ محلی آزمایشی — Python + SQLite",
                ),
                with_menu=True,
            )
            return

        if button_id.startswith("manage_bot:"):
            self._cancel_builder(update.chat_id)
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

        builder = self._get_builder_session(update.chat_id)
        if builder and builder["owner_user_id"] != owner_id:
            await self._send(update.chat_id, "این ویرایشگر متعلق به کاربر دیگری است.")
            return
        if builder:
            if button_id.startswith("graph_"):
                await self._handle_builder_button(update.chat_id, owner_id, button_id, builder)
                return
            if builder["step"] != "menu" and text:
                await self._handle_builder_input(update.chat_id, owner_id, text, builder)
                return

        if management and management["step"] == "awaiting_name" and text:
            await self._handle_rename(update.chat_id, owner_id, text, management["bot_id"])
            return

        if not management:
            if text:
                await self._show_main_menu(update.chat_id)
            return

        if button_id in {"edit_bot_name", "toggle_bot_status", "delete_bot", "build_graph"} and management["step"] != "menu":
            await self._show_bot_management(update.chat_id, owner_id, management["bot_id"])
            return
        if button_id == "confirm_delete_bot" and management["step"] != "confirm_delete":
            await self._send(update.chat_id, "برای حذف ابتدا دکمهٔ «حذف ربات» را بزن و سپس تأیید کن.")
            await self._show_bot_management(update.chat_id, owner_id, management["bot_id"])
            return

        if button_id in {"edit_bot_name", "toggle_bot_status", "delete_bot"}:
            self._cancel_builder(update.chat_id)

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
        elif button_id == "build_graph":
            await self._open_graph_builder(update.chat_id, owner_id, management["bot_id"])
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

    def _get_builder_session(self, chat_id: str):
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT owner_user_id, bot_id, step, payload_json
                   FROM graph_builder_sessions WHERE chat_id=?""",
                (chat_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            payload = json.loads(row["payload_json"])
            if not isinstance(payload, dict):
                payload = {}
        except (TypeError, json.JSONDecodeError):
            payload = {}
        return {
            "owner_user_id": row["owner_user_id"],
            "bot_id": row["bot_id"],
            "step": row["step"],
            "payload": payload,
        }

    def _set_builder_step(self, chat_id: str, owner_id: str, step: str, payload: dict | None = None) -> None:
        encoded = json.dumps(payload or {}, ensure_ascii=False, separators=(",", ":"))
        with transaction(self.database_path) as connection:
            connection.execute(
                """UPDATE graph_builder_sessions
                   SET step=?, payload_json=?, updated_at=CURRENT_TIMESTAMP
                   WHERE chat_id=? AND owner_user_id=?""",
                (step, encoded, chat_id, owner_id),
            )

    def _cancel_builder(self, chat_id: str) -> None:
        with transaction(self.database_path) as connection:
            connection.execute(
                "DELETE FROM graph_builder_sessions WHERE chat_id=?",
                (chat_id,),
            )

    async def _open_graph_builder(self, chat_id: str, owner_id: str, bot_id: str) -> None:
        try:
            definition = self.graphs.ensure_draft(bot_id, owner_id)
        except GraphRepositoryError as exc:
            await self._send(
                chat_id,
                warning("ویرایش گراف در دسترس نیست", str(exc)),
                keypad=management_keypad("active"),
            )
            return

        with managed_connection(self.database_path) as connection:
            existing = connection.execute(
                """SELECT 1 FROM graph_builder_sessions
                   WHERE bot_id=? AND chat_id!=?""",
                (bot_id, chat_id),
            ).fetchone()
        if existing is not None:
            await self._send(
                chat_id,
                warning(
                    "ویرایشگر در حال استفاده است",
                    "این ربات از گفتگوی دیگری در حال ویرایش است. ابتدا همان ویرایش را ببند.",
                ),
                keypad=management_keypad("disabled"),
            )
            return

        try:
            with transaction(self.database_path) as connection:
                connection.execute(
                    """INSERT INTO graph_builder_sessions
                       (chat_id, owner_user_id, bot_id, step, payload_json)
                       VALUES (?, ?, ?, 'menu', '{}')
                       ON CONFLICT(chat_id) DO UPDATE SET
                         owner_user_id=excluded.owner_user_id,
                         bot_id=excluded.bot_id,
                         step='menu',
                         payload_json='{}',
                         updated_at=CURRENT_TIMESTAMP""",
                    (chat_id, owner_id, bot_id),
                )
        except sqlite3.IntegrityError:
            await self._send(
                chat_id,
                warning(
                    "ویرایشگر در حال استفاده است",
                    "یک گفتگوی دیگر زودتر ویرایش این ربات را آغاز کرده است.",
                ),
                keypad=management_keypad("disabled"),
            )
            return

        await self._show_graph_builder(chat_id, definition)

    async def _show_graph_builder(self, chat_id: str, definition=None) -> None:
        session = self._get_builder_session(chat_id)
        if session is None:
            return
        try:
            definition = definition or self.graphs.get_draft(
                session["bot_id"], session["owner_user_id"]
            )
            body = self.graphs.summary(definition)
        except (GraphRepositoryError, GraphValidationError) as exc:
            body = f"پیش‌نویس هنوز قابل نمایش نیست.\n{exc}"
        body += (
            "\n\nاز دکمه‌های زیر برای افزودن بلوک استفاده کن. "
            "تغییرات فوراً در پیش‌نویس ذخیره می‌شوند؛ تا زمان انتشار، ربات اجرا نمی‌شود."
        )
        await self._send(
            chat_id,
            screen("ویرایشگر منطق ربات", body, icon="🧱"),
            keypad=graph_builder_keypad(),
        )

    async def _handle_builder_button(self, chat_id: str, owner_id: str, button_id: str, session) -> None:
        bot_id = session["bot_id"]
        payload = dict(session["payload"])
        prompts = {
            "graph_add_reply": ("awaiting_reply", "متن پاسخ را بفرست. می‌توانی از متغیرهایی مثل {{message_text}} استفاده کنی."),
            "graph_add_delay": ("awaiting_delay", "مدت مکث را بر حسب ثانیه بفرست؛ مقدار مجاز از ۰ تا ۵ ثانیه است."),
            "graph_add_variable": ("awaiting_variable_name", "نام متغیر موقت را بفرست؛ فقط حروف، عدد و زیرخط و بدون فاصله."),
            "graph_add_state": ("awaiting_variable_name", "نام متغیر حافظهٔ مکالمه را بفرست؛ مقدار آن برای همین گفتگو ذخیره می‌شود."),
            "graph_add_condition": ("awaiting_condition_match", "متن دقیقی را بفرست که پیام کاربر باید با آن برابر باشد."),
            "graph_add_condition_contains": ("awaiting_condition_match", "عبارتی را بفرست که اگر داخل پیام کاربر بود، شرط برقرار شود."),
            "graph_delete_state": ("awaiting_variable_name", "نام متغیر ذخیره‌شده‌ای را بفرست که باید از حافظهٔ این گفتگو پاک شود."),
        }
        if button_id == "graph_back":
            self._cancel_builder(chat_id)
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return
        if button_id in prompts:
            step, prompt = prompts[button_id]
            payload = {}
            if button_id == "graph_add_state":
                payload["target"] = "conversation"
            elif button_id == "graph_delete_state":
                payload["target"] = "delete_conversation"
            elif button_id == "graph_add_condition_contains":
                payload["operator"] = "contains"
            self._set_builder_step(chat_id, owner_id, step, payload)
            await self._send(chat_id, screen("افزودن بلوک", prompt, icon="✍️"),
                             keypad=graph_builder_keypad())
            return
        if button_id == "graph_preview":
            try:
                definition = self.graphs.get_draft(bot_id, owner_id)
                labels = {
                    "trigger.message": "🔔 دریافت پیام",
                    "message.send_text": "📝 ارسال پاسخ",
                    "data.set_variable": "🧠 متغیر موقت",
                    "data.set_conversation": "💾 ذخیره در حافظه",
                    "data.delete_conversation": "🧹 حذف از حافظه",
                    "logic.condition": "🔀 شرط",
                    "flow.delay": "⏱ مکث",
                    "flow.end": "🏁 پایان",
                }
                lines = []
                for index, node in enumerate(definition.nodes, start=1):
                    detail = labels.get(node.kind, node.kind)
                    if node.kind == "message.send_text":
                        detail += ": " + str(node.config.get("text", ""))[:100]
                    elif node.kind == "logic.condition":
                        detail += f": {node.config.get('variable')} {node.config.get('operator')} {node.config.get('value')}"
                    lines.append(f"{index}. {detail}")
                await self._send(
                    chat_id,
                    screen("پیش‌نمایش بلوک‌ها", "\n".join(lines), icon="🔍",
                           footer="نمایش بر اساس ترتیب ذخیره‌سازی است؛ شاخه‌ها با خروجی true و false متصل‌اند."),
                    keypad=graph_builder_keypad(),
                )
            except GraphRepositoryError as exc:
                await self._send(chat_id, error_screen("خطا در خواندن گراف", str(exc)),
                                 keypad=graph_builder_keypad())
            return
        if button_id == "graph_publish":
            try:
                version = self.graphs.publish(bot_id, owner_id)
            except GraphValidationError as exc:
                await self._send(
                    chat_id,
                    error_screen("گراف قابل انتشار نیست", str(exc),
                                 ),
                    keypad=graph_builder_keypad(),
                )
                return
            except GraphRepositoryError as exc:
                await self._send(chat_id, warning("انتشار انجام نشد", str(exc)),
                                 keypad=graph_builder_keypad())
                return
            self._cancel_builder(chat_id)
            await self._send(
                chat_id,
                success(
                    "نسخه منتشر شد",
                    f"نسخهٔ {version} با موفقیت اعتبارسنجی و منتشر شد.\n"
                    "ربات هنوز غیرفعال است؛ برای شروع اجرا، از منوی مدیریت آن را فعال کن.",
                ),
            )
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return
        await self._show_graph_builder(chat_id)

    async def _handle_builder_input(self, chat_id: str, owner_id: str, text: str, session) -> None:
        bot_id = session["bot_id"]
        step = session["step"]
        payload = dict(session["payload"])
        value = clean_text(text)
        if not value:
            await self._send(chat_id, warning("ورودی خالی است", "یک مقدار معتبر بفرست."),
                             keypad=graph_builder_keypad())
            return
        try:
            if step == "awaiting_reply":
                self.graphs.append_action(
                    bot_id, owner_id, "message.send_text", {"text": value}
                )
                await self._builder_done(chat_id, "بلوک ارسال پاسخ به گراف اضافه و ذخیره شد.")
                return

            if step == "awaiting_delay":
                try:
                    seconds = Decimal(value)
                except InvalidOperation:
                    raise ValueError("مدت مکث باید عددی باشد.")
                if not seconds.is_finite() or seconds < 0 or seconds > 5:
                    raise ValueError("مدت مکث باید بین ۰ تا ۵ ثانیه باشد.")
                self.graphs.append_action(
                    bot_id, owner_id, "flow.delay", {"seconds": float(seconds)}
                )
                await self._builder_done(chat_id, "بلوک مکث به گراف اضافه شد.")
                return

            if step == "awaiting_variable_name":
                if (
                    not value.isidentifier()
                    or len(value) > 64
                    or value in {"message_text", "chat_id", "sender_id", "message_id"}
                ):
                    raise ValueError("نام متغیر معتبر نیست یا رزرو شده است.")
                payload["name"] = value
                if payload.get("target") == "delete_conversation":
                    self.graphs.append_action(
                        bot_id, owner_id, "data.delete_conversation", {"key": value}
                    )
                    await self._builder_done(chat_id, "متغیر از حافظهٔ همین گفتگو حذف شد.")
                    return
                self._set_builder_step(
                    chat_id, owner_id, "awaiting_variable_value", payload
                )
                label = "مقدار پایدار متغیر را" if payload.get("target") == "conversation" else "مقدار متغیر موقت را"
                await self._send(
                    chat_id,
                    screen("تنظیم متغیر", f"{label} بفرست. می‌توانی از {{message_text}} استفاده کنی.",
                           icon="🧠"),
                    keypad=graph_builder_keypad(),
                )
                return

            if step == "awaiting_variable_value":
                name = payload.get("name")
                if not isinstance(name, str):
                    raise ValueError("جلسهٔ ویرایشگر ناقص است؛ دوباره شروع کن.")
                if payload.get("target") == "conversation":
                    self.graphs.append_action(
                        bot_id, owner_id, "data.set_conversation",
                        {"key": name, "value": value, "ttl_seconds": 604800},
                    )
                    message = "متغیر مکالمه ذخیره می‌شود و تا ۷ روز برای همین گفتگو باقی می‌ماند."
                else:
                    self.graphs.append_action(
                        bot_id, owner_id, "data.set_variable",
                        {"name": name, "value": value},
                    )
                    message = "متغیر موقت به گراف اضافه شد؛ فقط در همین اجرای پیام وجود دارد."
                await self._builder_done(chat_id, message)
                return

            if step == "awaiting_condition_match":
                payload["match"] = value
                self._set_builder_step(
                    chat_id, owner_id, "awaiting_condition_true", payload
                )
                await self._send(
                    chat_id,
                    screen("شاخهٔ درست", "متنی را بفرست که وقتی پیام کاربر دقیقاً برابر مقدار شرط بود، ربات ارسال کند.",
                           icon="🔀"),
                    keypad=graph_builder_keypad(),
                )
                return

            if step == "awaiting_condition_true":
                payload["true_text"] = value
                self._set_builder_step(
                    chat_id, owner_id, "awaiting_condition_false", payload
                )
                await self._send(
                    chat_id,
                    screen("شاخهٔ نادرست", "متن پاسخی را بفرست که وقتی شرط برقرار نبود ارسال شود.",
                           icon="🔀"),
                    keypad=graph_builder_keypad(),
                )
                return

            if step == "awaiting_condition_false":
                self.graphs.append_condition(
                    bot_id, owner_id, "message_text",
                    str(payload.get("operator", "eq")),
                    str(payload.get("match", "")),
                    str(payload.get("true_text", "")), value,
                )
                await self._builder_done(chat_id, "بلوک شرط به همراه دو شاخهٔ پاسخ به گراف اضافه شد.")
                return

        except (ValueError, GraphRepositoryError, GraphValidationError) as exc:
            await self._send(
                chat_id,
                error_screen("بلوک اضافه نشد", str(exc)),
                keypad=graph_builder_keypad(),
            )
            return

        await self._show_graph_builder(chat_id)

    async def _builder_done(self, chat_id: str, message: str) -> None:
        session = self._get_builder_session(chat_id)
        if session is None:
            return
        self._set_builder_step(chat_id, session["owner_user_id"], "menu", {})
        await self._send(chat_id, success("ذخیره شد", message))
        await self._show_graph_builder(chat_id)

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
        await self._send(
            chat_id,
            screen(
                f"مدیریت ربات: {bot['display_name']}",
                f"وضعیت: {status}\nنسخهٔ منتشرشده: {bot['active_version'] or 'ندارد'}\n\n"
                "از این بخش می‌توانی نام، وضعیت و منطق ربات را مدیریت کنی.",
                icon="🤖",
            ),
            keypad=management_keypad(bot["status"]),
        )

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

        with managed_connection(self.database_path) as connection:
            published = connection.execute(
                """SELECT 1 FROM bot_versions
                   WHERE bot_id=? AND version=? AND version_status='published'""",
                (bot_id, bot["active_version"]),
            ).fetchone() if bot["active_version"] is not None else None
        if published is None:
            await self._send(
                chat_id,
                "این ربات هنوز نسخهٔ منتشرشده ندارد؛ ابتدا باید منطق ربات ساخته و منتشر شود، سپس می‌توان آن را فعال کرد.",
                keypad=management_keypad("disabled"),
            )
            return

        with transaction(self.database_path) as connection:
            connection.execute(
                """UPDATE bots SET status='active', updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND owner_user_id=? AND status='disabled'""",
                (bot_id, owner_id),
            )
        try:
            if self.on_bot_enabled is not None:
                await self.on_bot_enabled(bot_id)
        except Exception:
            logger.exception("Could not load runtime for enabled bot")
            with transaction(self.database_path) as connection:
                connection.execute(
                    "UPDATE bots SET status='disabled', updated_at=CURRENT_TIMESTAMP WHERE bot_id=?",
                    (bot_id,),
                )
            await self._send(chat_id, "فعال‌سازی انجام نشد؛ ربات به وضعیت غیرفعال برگشت. اعتبارنامه یا گراف منتشرشده را بررسی کن.")
            await self._show_bot_management(chat_id, owner_id, bot_id)
            return

        await self._send(chat_id, "ربات فعال شد و به چرخهٔ اجرا اضافه شد.")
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
                "ساخت ربات اختصاصی و استفاده از الگوهای آماده، دو مسیر اصلی پلتفرم هستند.",
                icon="🚀",
                footer="ساخت، آزمایش و انتشار ربات‌های روبیکا",
            ),
            with_menu=True,
        )
