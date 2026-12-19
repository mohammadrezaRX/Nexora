import json
import tempfile
import unittest
from pathlib import Path

from src.app.bot_runtime import ActiveBotRuntime, RubikaTextSender
from src.rubika.models import RubikaUpdate
from src.storage.database import initialize_database, managed_connection, transaction


class FakeVault:
    def __init__(self):
        self.items = {}

    def load(self, credential_id):
        if credential_id not in self.items:
            from src.security.credential_vault import CredentialVaultError
            raise CredentialVaultError("missing")
        return self.items[credential_id]


class FakeClient:
    def __init__(self, token):
        self.token = token
        self.sent = []
        self.keypads = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text))
        if kwargs:
            self.keypads.append((chat_id, text, kwargs))
        return "message-id"


class RubikaTextSenderKeypadTests(unittest.IsolatedAsyncioTestCase):
    async def test_sender_builds_rubika_reply_keypad_payload(self):
        class Client:
            def __init__(self):
                self.sent = []
                self.removed = []

            async def send_message(self, chat_id, text, **kwargs):
                self.sent.append((chat_id, text, kwargs))
                return "message-keypad"

            async def remove_chat_keypad(self, chat_id):
                self.removed.append(chat_id)

        client = Client()
        sender = RubikaTextSender({"bot-1": client})
        message_id = await sender.send_keypad(
            "bot-1", "chat-1", "انتخاب کن",
            [["شروع", "راهنما"], ["پشتیبانی"]],
            [["start_action", "help_page"], ["support_request"]],
        )
        self.assertEqual(message_id, "message-keypad")
        self.assertEqual(client.sent[0][0:2], ("chat-1", "انتخاب کن"))
        payload = client.sent[0][2]
        self.assertEqual(payload["chat_keypad_type"], "New")
        self.assertEqual(payload["chat_keypad"]["rows"][0]["buttons"], [
            {"id": "start_action", "type": "Simple", "button_text": "شروع"},
            {"id": "help_page", "type": "Simple", "button_text": "راهنما"},
        ])
        self.assertEqual(payload["chat_keypad"]["rows"][1]["buttons"][0], {
            "id": "support_request", "type": "Simple", "button_text": "پشتیبانی",
        })
        await sender.remove_keypad("bot-1", "chat-1")
        self.assertEqual(client.removed, ["chat-1"])

    async def test_sender_keeps_legacy_fallback_ids_when_ids_are_absent(self):
        class Client:
            def __init__(self):
                self.sent = []

            async def send_message(self, chat_id, text, **kwargs):
                self.sent.append((chat_id, text, kwargs))
                return "message-keypad"

        client = Client()
        sender = RubikaTextSender({"bot-1": client})
        await sender.send_keypad("bot-1", "chat-1", "انتخاب کن", [["قدیمی"]])
        buttons = client.sent[0][2]["chat_keypad"]["rows"][0]["buttons"]
        self.assertEqual(buttons[0]["id"], "nx_0_0")

    async def test_sender_builds_inline_keypad_payload_without_touching_chat_keypad(self):
        class Client:
            def __init__(self):
                self.sent = []

            async def send_message(self, chat_id, text, **kwargs):
                self.sent.append((chat_id, text, kwargs))
                return "inline-message"

        client = Client()
        sender = RubikaTextSender({"bot-1": client})
        result = await sender.send_inline_keypad(
            "bot-1", "chat-1", "فهرست",
            [["◀ صفحه قبل", "صفحه بعد ▶"]],
            [["previous-page", "next-page"]],
        )
        self.assertEqual(result, "inline-message")
        kwargs = client.sent[0][2]
        self.assertEqual(kwargs["inline_keypad"]["rows"][0]["buttons"], [
            {"id": "previous-page", "type": "Simple", "button_text": "◀ صفحه قبل"},
            {"id": "next-page", "type": "Simple", "button_text": "صفحه بعد ▶"},
        ])
        self.assertNotIn("chat_keypad", kwargs)
        self.assertNotIn("chat_keypad_type", kwargs)


class BotRuntimeTests(unittest.IsolatedAsyncioTestCase):
    # Exercise inline pagination and stale callback handling.
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "runtime.sqlite3"
        initialize_database(self.db)
        self.vault = FakeVault()
        self.clients = []

        def client_factory(token):
            client = FakeClient(token)
            self.clients.append(client)
            return client

        self.runtime = ActiveBotRuntime(
            self.db,
            self.vault,
            client_factory=client_factory,
        )

    async def asyncTearDown(self):
        self.temp.cleanup()

    def add_bot(self, *, bot_id, status, version_status, credential_id="cred-1"):
        with transaction(self.db) as con:
            con.execute("INSERT INTO users (user_id) VALUES (?)", (f"owner-{bot_id}",))
            con.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id,
                    status, active_version, credential_id)
                   VALUES (?, ?, ?, ?, ?, 1, ?)""",
                (bot_id, f"owner-{bot_id}", bot_id, f"platform-{bot_id}", status, credential_id),
            )
            con.execute(
                """INSERT INTO bot_versions
                   (bot_id, version, entry_node_id, version_status)
                   VALUES (?, 1, 'trigger', ?)""",
                (bot_id, version_status),
            )
            nodes = [
                ("trigger", "trigger.message", {}),
                ("reply", "message.send_text", {"text": "reply: {{message_text}}"}),
                ("end", "flow.end", {}),
            ]
            for node_id, kind, config in nodes:
                con.execute(
                    """INSERT INTO bot_nodes
                       (bot_id, version, node_id, node_kind, config_json)
                       VALUES (?, 1, ?, ?, ?)""",
                    (bot_id, node_id, kind, json.dumps(config)),
                )
            con.executemany(
                """INSERT INTO bot_edges
                   (bot_id, version, source_node_id, output_key, target_node_id)
                   VALUES (?, 1, ?, 'next', ?)""",
                ((bot_id, "trigger", "reply"), (bot_id, "reply", "end")),
            )

    async def test_only_active_published_bots_are_loaded_and_dispatched(self):
        self.vault.items["cred-1"] = "secret-token"
        self.add_bot(bot_id="active-bot", status="active", version_status="published")
        self.add_bot(
            bot_id="disabled-bot",
            status="disabled",
            version_status="published",
            credential_id="cred-2",
        )
        self.add_bot(
            bot_id="draft-bot",
            status="active",
            version_status="draft",
            credential_id="cred-3",
        )

        loaded = self.runtime.load()
        self.assertEqual(loaded, ("active-bot",))
        self.assertEqual(len(self.clients), 1)
        self.assertEqual(self.clients[0].token, "secret-token")

        update = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": "chat-1",
            "new_message": {"sender_id": "user-1", "text": "hello"},
        })
        await self.runtime("active-bot", update)
        self.assertEqual(self.clients[0].sent, [("chat-1", "reply: hello")])

        with managed_connection(self.db) as con:
            execution = con.execute(
                """SELECT execution_id, status, chat_id, update_id
                   FROM executions WHERE bot_id='active-bot'"""
            ).fetchone()
            trace = con.execute(
                """SELECT node_id, node_kind, step_status
                   FROM execution_steps WHERE execution_id=?
                   ORDER BY step_index""",
                (execution["execution_id"],),
            ).fetchall()
            execution_columns = {
                row["name"] for row in con.execute("PRAGMA table_info(executions)")
            }
        self.assertEqual(execution["status"], "succeeded")
        self.assertEqual(execution["chat_id"], "chat-1")
        self.assertTrue(execution["update_id"])
        self.assertEqual([row["node_kind"] for row in trace], [
            "trigger.message", "message.send_text", "flow.end"
        ])
        self.assertNotIn("message_text", execution_columns)
        self.assertNotIn("text", execution_columns)

    async def test_button_id_round_trip_routes_active_bot_execution(self):
        self.vault.items["cred-1"] = "secret-token"
        self.add_bot(bot_id="active-bot", status="active", version_status="published")

        # First inbound text displays the keypad. A later Rubika callback carries
        # its stable button ID in new_message.aux_data.button_id.
        nodes = [
            ("trigger", "trigger.message", {}),
            ("check_button", "logic.condition", {
                "variable": "button_id", "operator": "eq", "value": "login_button",
            }),
            ("keypad", "message.send_keypad", {
                "text": "انتخاب کن",
                "rows": [["ورود"]],
                "button_ids": [["login_button"]],
            }),
            ("login", "message.send_text", {"text": "login route"}),
            ("end", "flow.end", {}),
        ]
        edges = [
            ("trigger", "next", "check_button"),
            ("check_button", "true", "login"),
            ("check_button", "false", "keypad"),
            ("login", "next", "end"),
            ("keypad", "next", "end"),
        ]
        with transaction(self.db) as con:
            con.execute("DELETE FROM bot_edges WHERE bot_id='active-bot' AND version=1")
            con.execute("DELETE FROM bot_nodes WHERE bot_id='active-bot' AND version=1")
            con.executemany(
                """INSERT INTO bot_nodes
                   (bot_id, version, node_id, node_kind, config_json)
                   VALUES ('active-bot', 1, ?, ?, ?)""",
                [(node_id, kind, json.dumps(config, ensure_ascii=False))
                 for node_id, kind, config in nodes],
            )
            con.executemany(
                """INSERT INTO bot_edges
                   (bot_id, version, source_node_id, output_key, target_node_id)
                   VALUES ('active-bot', 1, ?, ?, ?)""",
                edges,
            )

        self.assertEqual(self.runtime.load(), ("active-bot",))
        client = self.clients[0]

        display_update = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": "chat-1",
            "new_message": {"sender_id": "user-1", "text": "شروع"},
        })
        await self.runtime("active-bot", display_update)

        self.assertEqual(client.sent, [("chat-1", "انتخاب کن")])
        self.assertEqual(client.keypads[0][2], {
            "chat_keypad": {"rows": [{"buttons": [{
                "id": "login_button", "type": "Simple", "button_text": "ورود",
            }]}]},
            "chat_keypad_type": "New",
        })

        callback_update = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": "chat-1",
            "new_message": {
                "sender_id": "user-1",
                "text": "",
                "aux_data": {"button_id": "login_button"},
            },
        })
        await self.runtime("active-bot", callback_update)

        self.assertEqual(client.sent, [
            ("chat-1", "انتخاب کن"),
            ("chat-1", "login route"),
        ])
        with managed_connection(self.db) as con:
            latest = con.execute(
                """SELECT execution_id, status FROM executions
                   WHERE bot_id='active-bot' ORDER BY rowid DESC LIMIT 1"""
            ).fetchone()
            trace = con.execute(
                """SELECT node_id, step_status FROM execution_steps
                   WHERE execution_id=? ORDER BY step_index""",
                (latest["execution_id"],),
            ).fetchall()
        self.assertEqual(latest["status"], "succeeded")
        self.assertEqual([row["node_id"] for row in trace], [
            "trigger", "check_button", "login", "end",
        ])
        self.assertTrue(all(row["step_status"] == "succeeded" for row in trace))

    async def test_bot_own_messages_are_ignored(self):
        self.vault.items["cred-1"] = "secret-token"
        self.add_bot(bot_id="active-bot", status="active", version_status="published")
        self.runtime.load()
        update = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": "chat-1",
            "new_message": {"sender_id": "platform-active-bot", "text": "echo"},
        })
        await self.runtime("active-bot", update)
        self.assertEqual(self.clients[0].sent, [])

    async def test_operator_can_reply_and_resolve_only_assigned_ticket(self):
        self.vault.items["cred-1"] = "secret-token"
        self.add_bot(bot_id="active-bot", status="active", version_status="published")
        self.runtime.load()
        ticket = self.runtime.support_store.create(
            "active-bot", "customer-chat", "مشکل ورود", "ورود به حساب انجام نمی‌شود"
        )
        self.assertTrue(self.runtime.support_store.assign_operator(
            "active-bot", "customer-chat", ticket["ticket_id"],
            "operator-chat", "operator-user"
        ))

        reply = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": "operator-chat",
            "new_message": {
                "sender_id": "operator-user",
                "text": f"/reply {ticket['ticket_id']} مشکل بررسی شد و راهنمای ورود ارسال شد.",
            },
        })
        await self.runtime("active-bot", reply)
        sent = self.clients[0].sent
        self.assertEqual(sent[0][0], "customer-chat")
        self.assertIn("پاسخ پشتیبان", sent[0][1])
        self.assertEqual(sent[1][0], "operator-chat")
        self.assertIn("ثبت شد", sent[1][1])
        self.assertEqual(
            self.runtime.support_store.get("active-bot", "customer-chat", ticket["ticket_id"])["status"],
            "in_progress",
        )

        resolve = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": "operator-chat",
            "new_message": {
                "sender_id": "operator-user",
                "text": f"/resolve {ticket['ticket_id']}",
            },
        })
        await self.runtime("active-bot", resolve)
        self.assertEqual(
            self.runtime.support_store.get("active-bot", "customer-chat", ticket["ticket_id"])["status"],
            "resolved",
        )
        self.assertIn("حل‌شده", self.clients[0].sent[-2][1])

    async def test_operator_cannot_reply_from_an_unassigned_chat(self):
        self.vault.items["cred-1"] = "secret-token"
        self.add_bot(bot_id="active-bot", status="active", version_status="published")
        self.runtime.load()
        ticket = self.runtime.support_store.create(
            "active-bot", "customer-chat", "درخواست", "شرح درخواست"
        )
        self.runtime.support_store.assign_operator(
            "active-bot", "customer-chat", ticket["ticket_id"],
            "real-operator-chat", "real-operator-user"
        )
        update = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": "other-chat",
            "new_message": {
                "sender_id": "other-user",
                "text": f"/reply {ticket['ticket_id']} پاسخ غیرمجاز",
            },
        })
        await self.runtime("active-bot", update)
        self.assertEqual(len(self.clients[0].sent), 1)
        self.assertEqual(self.clients[0].sent[0][0], "other-chat")
        self.assertIn("اختصاص ندارد", self.clients[0].sent[0][1])
        self.assertEqual(
            self.runtime.support_store.get("active-bot", "customer-chat", ticket["ticket_id"])["status"],
            "waiting_operator",
        )


    async def test_inline_keypad_page_navigation_resumes_data_store_node(self):
        self.vault.items["cred-1"] = "secret-token"
        self.add_bot(bot_id="active-bot", status="active", version_status="published")
        with transaction(self.db) as con:
            con.execute("DELETE FROM bot_edges WHERE bot_id='active-bot' AND version=1")
            con.execute("DELETE FROM bot_nodes WHERE bot_id='active-bot' AND version=1")
            nodes = [
                ("trigger", "trigger.message", {}),
                ("browse", "data.store", {
                    "operation": "list", "collection": "catalog", "scope": "bot",
                    "record_id": "", "id_prefix": "", "id_variable": "",
                    "result_variable": "browse_result", "fields": {}, "field_variables": {},
                    "page_size": 1, "start_page": 1, "category_field": "",
                    "category_value": "", "filter_field": "", "filter_operator": "eq",
                    "filter_value": "", "sort_by": "id", "sort_order": "asc",
                    "display_template": "{{record_id}}: {{name}}",
                    "page_footer": "صفحه {{store_page}} از {{store_pages}}",
                    "empty_template": "خالی", "inline_navigation": True,
                    "previous_label": "◀ قبل", "next_label": "بعد ▶",
                }),
                ("end", "flow.end", {}),
            ]
            con.executemany(
                """INSERT INTO bot_nodes
                   (bot_id, version, node_id, node_kind, config_json)
                   VALUES ('active-bot', 1, ?, ?, ?)""",
                [(node_id, kind, json.dumps(config, ensure_ascii=False))
                 for node_id, kind, config in nodes],
            )
            con.executemany(
                """INSERT INTO bot_edges
                   (bot_id, version, source_node_id, output_key, target_node_id)
                   VALUES ('active-bot', 1, ?, ?, ?)""",
                [("trigger", "next", "browse"), ("browse", "success", "end"),
                 ("browse", "not_found", "end")],
            )

        self.runtime.data_store.create(
            "active-bot", "bot", "active-bot", "catalog",
            {"name": "Alpha"}, record_id="item-1",
        )
        self.runtime.data_store.create(
            "active-bot", "bot", "active-bot", "catalog",
            {"name": "Beta"}, record_id="item-2",
        )
        self.runtime.load()
        client = self.clients[0]

        first = RubikaUpdate.from_api({
            "type": "NewMessage", "chat_id": "chat-1",
            "new_message": {"sender_id": "user-1", "text": "فهرست"},
        })
        await self.runtime("active-bot", first)
        self.assertIn("item-1: Alpha", client.sent[-1][1])
        self.assertEqual(client.keypads[-1][2]["inline_keypad"]["rows"][0]["buttons"][0]["button_text"], "بعد ▶")
        navigation_id = client.keypads[-1][2]["inline_keypad"]["rows"][0]["buttons"][0]["id"]

        next_page = RubikaUpdate.from_api({
            "type": "ReceiveInlineMessage",
            "inline_message": {
                "chat_id": "chat-1", "sender_id": "user-1",
                "message_id": "inline-click", "text": "بعد ▶",
                "aux_data": {"button_id": navigation_id},
            },
        })
        await self.runtime("active-bot", next_page)
        self.assertIn("item-2: Beta", client.sent[-1][1])
        self.assertIn("صفحه 2 از 2", client.sent[-1][1])

        with managed_connection(self.db) as con:
            execution = con.execute(
                "SELECT execution_id FROM executions WHERE bot_id='active-bot' ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            trace = con.execute(
                "SELECT node_id FROM execution_steps WHERE execution_id=? ORDER BY step_index",
                (execution["execution_id"],),
            ).fetchall()
        self.assertEqual([row["node_id"] for row in trace], ["browse", "end"])

        sent_before_stale_click = len(client.sent)
        stale_click = RubikaUpdate.from_api({
            "type": "ReceiveInlineMessage",
            "inline_message": {
                "chat_id": "chat-1", "sender_id": "user-1",
                "message_id": "old-inline-click", "text": "بعد ▶",
                "aux_data": {"button_id": navigation_id},
            },
        })
        await self.runtime("active-bot", stale_click)
        self.assertEqual(len(client.sent), sent_before_stale_click)

    async def test_missing_credential_skips_only_that_bot(self):
        self.add_bot(bot_id="active-bot", status="active", version_status="published")
        loaded = self.runtime.load()
        self.assertEqual(loaded, ())
        self.assertEqual(self.clients, [])


if __name__ == "__main__":
    unittest.main()
