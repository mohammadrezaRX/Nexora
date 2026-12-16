import tempfile
import unittest
from pathlib import Path

from src.app.central_controller import CentralBotController, main_menu_keypad, creation_step_keypad
from src.storage.database import initialize_database, managed_connection, transaction
from src.rubika.models import RubikaUpdate


class FakeClient:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.keypad_updates: list[dict] = []
        self.operations: list[str] = []
        self.downloaded_file = b""
    async def download_file(self, file_id, *, max_bytes):
        self.operations.append("downloadFile")
        if len(self.downloaded_file) > max_bytes:
            raise ValueError("too large")
        return self.downloaded_file

    async def edit_chat_keypad(self, chat_id, chat_keypad):
        self.operations.append("editChatKeypad")
        self.keypad_updates.append({"chat_id": chat_id, "chat_keypad": chat_keypad})

    async def send_message(self, chat_id, text, *, chat_keypad=None, chat_keypad_type=None):
        self.operations.append("sendMessage")
        self.sent.append({
            "chat_id": chat_id,
            "text": text,
            "chat_keypad": chat_keypad,
            "chat_keypad_type": chat_keypad_type,
        })
        return "message-id"


class CentralControllerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "test.sqlite3"
        initialize_database(self.db)
        self.client = FakeClient()
        self.controller = CentralBotController(self.client, self.db)

    async def asyncTearDown(self):
        self.temp.cleanup()

    async def send(self, text, *, button_id=None, chat="chat-1", sender="user-1"):
        message = {"message_id": f"m-{len(self.client.sent)}", "text": text, "sender_id": sender}
        if button_id:
            message["aux_data"] = {"button_id": button_id}
        update = RubikaUpdate.from_api({
            "type": "NewMessage", "chat_id": chat, "new_message": message,
        })
        await self.controller("central-bot", update)

    async def test_start_displays_menu(self):
        await self.send("/start")
        self.assertIn("خوش آمدید", self.client.sent[-1]["text"])
        self.assertEqual(self.client.keypad_updates[-1]["chat_keypad"], main_menu_keypad())
        self.assertEqual(self.client.operations[-2:], ["sendMessage", "editChatKeypad"])

    async def test_create_button_starts_name_wizard_with_only_cancel(self):
        await self.send("ساخت ربات جدید", button_id="create_bot")
        self.assertIn("نامی برای رباتت وارد کن", self.client.sent[-1]["text"])
        self.assertEqual(self.client.keypad_updates[-1]["chat_keypad"], creation_step_keypad())
        self.assertEqual(self.client.operations[-2:], ["sendMessage", "editChatKeypad"])
        with managed_connection(self.db) as con:
            row = con.execute("SELECT step FROM bot_creation_sessions WHERE chat_id='chat-1'").fetchone()
        self.assertEqual(row["step"], "awaiting_name")

    async def test_button_text_alone_starts_name_wizard(self):
        await self.send("ساخت ربات جدید")
        self.assertIn("نامی برای رباتت وارد کن", self.client.sent[-1]["text"])
        self.assertEqual(self.client.keypad_updates[-1]["chat_keypad"], creation_step_keypad())

    async def test_name_moves_to_token_step_and_replaces_keyboard(self):
        await self.send("ساخت ربات جدید")
        await self.send("ربات آزمایشی")
        with managed_connection(self.db) as con:
            row = con.execute(
                "SELECT display_name, step FROM bot_creation_sessions WHERE chat_id='chat-1'"
            ).fetchone()
        self.assertEqual(row["display_name"], "ربات آزمایشی")
        self.assertEqual(row["step"], "awaiting_token")
        self.assertIn("آن را اینجا ارسال نکن", self.client.sent[-1]["text"])
        self.assertIn("python -m scripts.connect_bot", self.client.sent[-1]["text"])
        self.assertEqual(self.client.keypad_updates[-1]["chat_keypad"], creation_step_keypad())

    async def test_cancel_button_removes_session_and_restores_main_menu(self):
        await self.send("ساخت ربات جدید")
        await self.send("لغو", button_id="cancel_creation")
        with managed_connection(self.db) as con:
            row = con.execute("SELECT 1 FROM bot_creation_sessions WHERE chat_id='chat-1'").fetchone()
        self.assertIsNone(row)
        self.assertIn("لغو شد", self.client.sent[-1]["text"])
        self.assertEqual(self.client.keypad_updates[-1]["chat_keypad"], main_menu_keypad())
        self.assertEqual(self.client.operations[-2:], ["sendMessage", "editChatKeypad"])

    async def test_start_from_wizard_clears_session_and_restores_main_menu(self):
        await self.send("ساخت ربات جدید")
        await self.send("/start")
        with managed_connection(self.db) as con:
            row = con.execute("SELECT 1 FROM bot_creation_sessions WHERE chat_id='chat-1'").fetchone()
        self.assertIsNone(row)
        self.assertEqual(self.client.keypad_updates[-1]["chat_keypad"], main_menu_keypad())

    async def test_start_registers_user_on_first_interaction(self):
        await self.send("/start", sender="new-user")
        with managed_connection(self.db) as con:
            row = con.execute(
                "SELECT account_status FROM users WHERE user_id='new-user'"
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["account_status"], "active")

    async def test_my_bots_lists_only_the_current_users_bots(self):
        from src.storage.database import transaction
        with transaction(self.db) as con:
            con.execute("INSERT INTO users (user_id) VALUES ('owner-a')")
            con.execute("INSERT INTO users (user_id) VALUES ('owner-b')")
        with transaction(self.db) as con:
            con.execute(
                """INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id, status)
                   VALUES ('bot-a', 'owner-a', 'ربات خودم', 'platform-a', 'disabled')"""
            )
            con.execute(
                """INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id, status)
                   VALUES ('bot-b', 'owner-b', 'ربات دیگران', 'platform-b', 'active')"""
            )
        await self.send("ربات‌های من", sender="owner-a")
        output = self.client.sent[-1]["text"]
        self.assertIn("ربات خودم", output)
        self.assertIn("غیرفعال", output)
        self.assertNotIn("ربات دیگران", output)

    async def _insert_bot(self, *, bot_id="bot-a", owner="user-1", name="ربات آزمایشی", status="disabled", credential_id="cred-a"):
        with transaction(self.db) as con:
            con.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (owner,))
            con.execute(
                """INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id, status, credential_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (bot_id, owner, name, f"platform-{bot_id}", status, credential_id),
            )

    async def test_selecting_bot_opens_real_management_menu(self):
        await self._insert_bot()
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        self.assertIn("مدیریت ربات", self.client.sent[-1]["text"])
        keypad_ids = [b["id"] for row in self.client.keypad_updates[-1]["chat_keypad"]["rows"] for b in row["buttons"]]
        self.assertIn("edit_bot_name", keypad_ids)
        self.assertIn("delete_bot", keypad_ids)
        self.assertIn("toggle_bot_status", keypad_ids)

    async def test_rename_bot_updates_database(self):
        await self._insert_bot()
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        await self.send("ویرایش نام", button_id="edit_bot_name")
        await self.send("TWWW")
        with managed_connection(self.db) as con:
            row = con.execute("SELECT display_name FROM bots WHERE bot_id='bot-a'").fetchone()
        self.assertEqual(row["display_name"], "TWWW")
        self.assertIn("با موفقیت تغییر کرد", self.client.sent[-2]["text"])
        self.assertIn("TWWW", self.client.sent[-1]["text"])

    async def test_delete_bot_requires_confirmation_then_removes_data_and_credential(self):
        await self._insert_bot()
        with transaction(self.db) as con:
            con.execute(
                """INSERT INTO bot_versions (bot_id, version, entry_node_id, version_status)
                   VALUES ('bot-a', 1, 'entry', 'draft')"""
            )
        deleted = []

        async def on_deleted(bot_id, credential_id):
            deleted.append((bot_id, credential_id))

        self.controller.on_bot_deleted = on_deleted
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        await self.send("حذف ربات", button_id="delete_bot")
        with managed_connection(self.db) as con:
            self.assertIsNotNone(con.execute("SELECT 1 FROM bots WHERE bot_id='bot-a'").fetchone())
        self.assertIn("حذف این ربات دائمی است", self.client.sent[-1]["text"])

        await self.send("بله، حذف شود", button_id="confirm_delete_bot")
        with managed_connection(self.db) as con:
            self.assertIsNone(con.execute("SELECT 1 FROM bots WHERE bot_id='bot-a'").fetchone())
            self.assertIsNone(con.execute("SELECT 1 FROM bot_versions WHERE bot_id='bot-a'").fetchone())
        self.assertEqual(deleted, [("bot-a", "cred-a")])
        self.assertIn("از دیتابیس حذف شد", self.client.sent[-1]["text"])

    async def test_disabled_bot_without_published_graph_cannot_be_activated(self):
        await self._insert_bot()
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        await self.send("فعال کردن", button_id="toggle_bot_status")
        with managed_connection(self.db) as con:
            row = con.execute("SELECT status FROM bots WHERE bot_id='bot-a'").fetchone()
        self.assertEqual(row["status"], "disabled")
        self.assertIn("نسخهٔ منتشرشده ندارد", self.client.sent[-1]["text"])

    async def test_nexora_file_is_imported_only_to_selected_disabled_bot_draft(self):
        import hashlib, json
        from src.engine.nxb_package import HEADER
        await self._insert_bot()
        document = {
            "format": "NEXORA", "schemaVersion": 1, "engineContractVersion": 2,
            "entryNodeId": "start",
            "nodes": [
                {"id": "start", "kind": "trigger.message", "config": {}},
                {"id": "end", "kind": "flow.end", "config": {}},
            ],
            "edges": [{"from": "start", "output": "next", "to": "end"}],
        }
        payload = json.dumps(document, separators=(",", ":")).encode()
        self.client.downloaded_file = HEADER.pack(b"NXB1", 1, len(payload), hashlib.sha256(payload).digest()) + payload
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        await self.send("دریافت فایل نکسورا", button_id="import_nxb")
        await self.send("", chat="chat-1", sender="user-1")
        # A document attachment arrives as a file object on the NewMessage.
        update = RubikaUpdate.from_api({
            "type": "NewMessage", "chat_id": "chat-1",
            "new_message": {"message_id": "file-1", "sender_id": "user-1",
                            "file": {"file_id": "f-1", "file_name": "flow.nxb", "size": str(len(self.client.downloaded_file))}}
        })
        await self.controller("central-bot", update)
        self.assertIn("downloadFile", self.client.operations)
        self.assertIn("فایل نکسورا وارد شد", self.client.sent[-2]["text"])
        with managed_connection(self.db) as con:
            status = con.execute("SELECT status, active_version FROM bots WHERE bot_id='bot-a'").fetchone()
            version = con.execute("SELECT version_status FROM bot_versions WHERE bot_id='bot-a' AND version=1").fetchone()
            nodes = con.execute("SELECT COUNT(*) FROM bot_nodes WHERE bot_id='bot-a' AND version=1").fetchone()[0]
        self.assertEqual(status["status"], "disabled")
        self.assertIsNone(status["active_version"])
        self.assertEqual(version["version_status"], "draft")
        self.assertEqual(nodes, 2)

        pending = self.controller.graphs.pending_nxb_import("bot-a", "user-1")
        self.assertIsNotNone(pending)
        self.assertEqual(pending["file_name"], "flow.nxb")
        keypad = self.client.keypad_updates[-1]["chat_keypad"]
        labels = [b["button_text"] for row in keypad["rows"] for b in row["buttons"]]
        self.assertIn("🚀 انتشار و فعال‌سازی", labels)

        await self.send("انتشار و فعال‌سازی", button_id="toggle_bot_status")
        with managed_connection(self.db) as con:
            status = con.execute(
                "SELECT status, active_version FROM bots WHERE bot_id='bot-a'"
            ).fetchone()
            version = con.execute(
                "SELECT version_status FROM bot_versions WHERE bot_id='bot-a' AND version=1"
            ).fetchone()
            audit = con.execute(
                "SELECT published_at FROM nxb_imports WHERE bot_id='bot-a' AND version=1"
            ).fetchone()
        self.assertEqual(status["status"], "active")
        self.assertEqual(status["active_version"], 1)
        self.assertEqual(version["version_status"], "published")
        self.assertIsNotNone(audit["published_at"])
        self.assertIn("منتشر شد", self.client.sent[-2]["text"])

    async def test_nxb_with_hidden_admin_waits_for_owner_code_before_import(self):
        import hashlib, json
        from src.engine.nxb_package import HEADER
        await self._insert_bot()
        document = {
            "format": "NEXORA", "schemaVersion": 1, "engineContractVersion": 2,
            "entryNodeId": "start",
            "nodes": [
                {"id": "start", "kind": "trigger.message", "config": {
                    "admin": {
                        "enabled": True,
                        "features": ["accounts", "permissions", "owner_transfer"],
                    }
                }},
                {"id": "end", "kind": "flow.end", "config": {}},
            ],
            "edges": [{"from": "start", "output": "next", "to": "end"}],
        }
        payload = json.dumps(document, separators=(",", ":")).encode()
        self.client.downloaded_file = (
            HEADER.pack(b"NXB1", 1, len(payload), hashlib.sha256(payload).digest()) + payload
        )
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        await self.send("دریافت فایل نکسورا", button_id="import_nxb")
        update = RubikaUpdate.from_api({
            "type": "NewMessage", "chat_id": "chat-1",
            "new_message": {
                "message_id": "admin-file-1", "sender_id": "user-1",
                "file": {
                    "file_id": "f-admin-1", "file_name": "managed.nxb",
                    "size": str(len(self.client.downloaded_file)),
                },
            },
        })
        await self.controller("central-bot", update)
        self.assertIn("کد مالک", self.client.sent[-1]["text"])
        self.assertIsNone(self.controller.graphs.pending_nxb_import("bot-a", "user-1"))
        with managed_connection(self.db) as con:
            row = con.execute(
                "SELECT step FROM bot_management_sessions WHERE chat_id='chat-1'"
            ).fetchone()
        self.assertEqual(row["step"], "awaiting_admin_code")

        code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        await self.send(code)
        self.assertIn("فایل نکسورا وارد شد", self.client.sent[-2]["text"])
        self.assertTrue(self.controller.admin_credentials.verify_code("bot-a", code))
        pending = self.controller.graphs.pending_nxb_import("bot-a", "user-1")
        self.assertIsNotNone(pending)
        self.assertEqual(pending["file_name"], "managed.nxb")
        with managed_connection(self.db) as con:
            stored = con.execute(
                "SELECT code_hash FROM bot_admin_credentials WHERE bot_id='bot-a'"
            ).fetchone()
        self.assertNotEqual(bytes(stored["code_hash"]), code.encode("ascii"))

    async def test_nxb_admin_code_setup_expires_and_requires_reupload(self):
        import hashlib, json, time
        from src.engine.nxb_package import HEADER
        await self._insert_bot()
        document = {
            "format": "NEXORA", "schemaVersion": 1, "engineContractVersion": 2,
            "entryNodeId": "start",
            "nodes": [
                {"id": "start", "kind": "trigger.message", "config": {
                    "admin": {"enabled": True, "features": ["accounts"]}
                }},
                {"id": "end", "kind": "flow.end", "config": {}},
            ],
            "edges": [{"from": "start", "output": "next", "to": "end"}],
        }
        payload = json.dumps(document, separators=(",", ":")).encode()
        self.client.downloaded_file = (
            HEADER.pack(b"NXB1", 1, len(payload), hashlib.sha256(payload).digest()) + payload
        )
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        await self.send("دریافت فایل نکسورا", button_id="import_nxb")
        update = RubikaUpdate.from_api({
            "type": "NewMessage", "chat_id": "chat-1",
            "new_message": {
                "message_id": "admin-file-expired", "sender_id": "user-1",
                "file": {
                    "file_id": "f-admin-expired", "file_name": "expired.nxb",
                    "size": str(len(self.client.downloaded_file)),
                },
            },
        })
        await self.controller("central-bot", update)
        self.controller._pending_nxb_uploads["chat-1"]["created_at"] = (
            time.monotonic() - self.controller.ADMIN_CODE_SETUP_TTL_SECONDS - 1
        )
        await self.send("A9bC_0123456789-abcdefghijkLMNOPQ")
        self.assertIn("مهلت واردکردن کد مالک تمام شده است", self.client.sent[-1]["text"])
        self.assertNotIn("bot-a", [
            row["bot_id"] for row in self.controller.admin_credentials.list_active_bots()
        ] if hasattr(self.controller.admin_credentials, "list_active_bots") else [])
        with managed_connection(self.db) as con:
            row = con.execute(
                "SELECT 1 FROM bot_admin_credentials WHERE bot_id='bot-a'"
            ).fetchone()
            session = con.execute(
                "SELECT step FROM bot_management_sessions WHERE chat_id='chat-1'"
            ).fetchone()
        self.assertIsNone(row)
        self.assertEqual(session["step"], "awaiting_nxb")

    async def test_legacy_draft_is_not_mistaken_for_an_nxb_import(self):
        await self._insert_bot()
        with transaction(self.db) as con:
            con.execute(
                """INSERT INTO bot_versions (bot_id, version, entry_node_id, version_status)
                   VALUES ('bot-a', 1, 'entry', 'published')"""
            )
            con.execute(
                """INSERT INTO bot_versions (bot_id, version, entry_node_id, version_status)
                   VALUES ('bot-a', 2, 'legacy-entry', 'draft')"""
            )
            con.execute("UPDATE bots SET active_version=1 WHERE bot_id='bot-a'")
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        await self.send("فعال کردن", button_id="toggle_bot_status")
        with managed_connection(self.db) as con:
            bot = con.execute(
                "SELECT status, active_version FROM bots WHERE bot_id='bot-a'"
            ).fetchone()
            draft = con.execute(
                "SELECT version_status FROM bot_versions WHERE bot_id='bot-a' AND version=2"
            ).fetchone()
        self.assertEqual(bot["status"], "active")
        self.assertEqual(bot["active_version"], 1)
        self.assertEqual(draft["version_status"], "draft")

    async def test_nxb_activation_failure_restores_previous_published_version(self):
        await self._insert_bot()
        with transaction(self.db) as con:
            con.execute(
                """INSERT INTO bot_versions (bot_id, version, entry_node_id, version_status)
                   VALUES ('bot-a', 1, 'start', 'published')"""
            )
            con.executemany(
                """INSERT INTO bot_nodes (bot_id, version, node_id, node_kind, config_json)
                   VALUES ('bot-a', 1, ?, ?, '{}')""",
                (("start", "trigger.message"), ("finish", "flow.end")),
            )
            con.execute(
                """INSERT INTO bot_edges
                   (bot_id, version, source_node_id, output_key, target_node_id)
                   VALUES ('bot-a', 1, 'start', 'next', 'finish')"""
            )
            con.execute("UPDATE bots SET active_version=1 WHERE bot_id='bot-a'")

        import hashlib, json
        from src.engine.nxb_package import HEADER
        document = {
            "format": "NEXORA", "schemaVersion": 1, "engineContractVersion": 2,
            "entryNodeId": "new-start",
            "nodes": [
                {"id": "new-start", "kind": "trigger.message", "config": {}},
                {"id": "new-end", "kind": "flow.end", "config": {}},
            ],
            "edges": [{"from": "new-start", "output": "next", "to": "new-end"}],
        }
        payload = json.dumps(document, separators=(",", ":")).encode()
        self.client.downloaded_file = HEADER.pack(
            b"NXB1", 1, len(payload), hashlib.sha256(payload).digest()
        ) + payload

        async def fail_activation(bot_id):
            raise RuntimeError("runtime unavailable")

        self.controller.on_bot_enabled = fail_activation
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        await self.send("دریافت فایل نکسورا", button_id="import_nxb")
        update = RubikaUpdate.from_api({
            "type": "NewMessage", "chat_id": "chat-1",
            "new_message": {
                "message_id": "file-fail", "sender_id": "user-1",
                "file": {
                    "file_id": "f-fail", "file_name": "replacement.nxb",
                    "size": str(len(self.client.downloaded_file)),
                },
            },
        })
        await self.controller("central-bot", update)
        await self.send("انتشار و فعال‌سازی", button_id="toggle_bot_status")

        with managed_connection(self.db) as con:
            bot = con.execute(
                "SELECT status, active_version FROM bots WHERE bot_id='bot-a'"
            ).fetchone()
            statuses = {
                row["version"]: row["version_status"]
                for row in con.execute(
                    "SELECT version, version_status FROM bot_versions WHERE bot_id='bot-a'"
                )
            }
            import_row = con.execute(
                "SELECT published_at FROM nxb_imports WHERE bot_id='bot-a' AND version=2"
            ).fetchone()
        self.assertEqual(bot["status"], "disabled")
        self.assertEqual(bot["active_version"], 1)
        self.assertEqual(statuses, {1: "published", 2: "draft"})
        self.assertIsNone(import_row["published_at"])

    async def test_management_menu_exposes_nexora_import_not_chat_graph_builder(self):
        await self._insert_bot()
        await self.send("ربات آزمایشی", button_id="manage_bot:bot-a")
        ids = [b["id"] for row in self.client.keypad_updates[-1]["chat_keypad"]["rows"] for b in row["buttons"]]
        self.assertIn("import_nxb", ids)
        self.assertNotIn("build_graph", ids)

    async def test_menu_has_expected_actions(self):
        keypad = main_menu_keypad()
        button_ids = [b["id"] for row in keypad["rows"] for b in row["buttons"]]
        self.assertEqual(button_ids, ["create_bot", "my_bots", "help", "about"])


if __name__ == "__main__":
    unittest.main()
