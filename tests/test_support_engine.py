import tempfile
import unittest
from pathlib import Path

from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine
from src.storage.conversation_state import SQLiteConversationStateStore
from src.storage.database import initialize_database, transaction
from src.storage.support_tickets import SQLiteSupportTicketStore


class FakeSender:
    def __init__(self):
        self.messages = []

    async def send_text(self, bot_id, chat_id, text):
        self.messages.append((bot_id, chat_id, text))
        return f"message-{len(self.messages)}"


class SupportEngineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "support.sqlite3"
        initialize_database(self.db)
        with transaction(self.db) as con:
            con.execute("INSERT INTO users (user_id) VALUES ('owner')")
            con.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id, status)
                   VALUES ('bot-a', 'owner', 'Support', 'platform-a', 'disabled')"""
            )
        self.sender = FakeSender()
        self.conversation = SQLiteConversationStateStore(self.db)
        self.tickets = SQLiteSupportTicketStore(self.db)
        self.engine = BotEngine(
            self.sender,
            conversation_store=self.conversation,
            support_store=self.tickets,
        )

    async def asyncTearDown(self):
        self.temp.cleanup()

    async def test_input_capture_waits_and_resumes_after_next_message(self):
        definition = BotDefinition(
            "bot-a", 1, "start",
            (
                Node("start", "trigger.message"),
                Node("capture", "input.capture", {
                    "variable": "customer_name",
                    "prompt": "نامت را وارد کن",
                    "ttl_seconds": 3600,
                    "input_type": "text",
                    "min_length": 2,
                    "max_length": 80,
                    "invalid_message": "نام معتبر نیست؛ دوباره تلاش کن.",
                }),
                Node("reply", "message.send_text", {"text": "سلام {{customer_name}}"}),
                Node("waiting", "flow.end"),
                Node("invalid", "flow.end"),
                Node("finish", "flow.end"),
            ),
            (
                Edge("start", "next", "capture"),
                Edge("capture", "captured", "reply"),
                Edge("capture", "waiting", "waiting"),
                Edge("capture", "invalid", "invalid"),
                Edge("reply", "next", "finish"),
            ),
        )

        first = await self.engine.execute(
            definition, chat_id="chat-a", message_text="شروع"
        )
        self.assertEqual(first.status, "succeeded")
        self.assertEqual(self.sender.messages[-1][2], "نامت را وارد کن")
        self.assertEqual(
            self.conversation.load("bot-a", "chat-a")["__active_input_node"],
            "capture",
        )

        restarted_engine = BotEngine(
            self.sender,
            conversation_store=self.conversation,
            support_store=self.tickets,
        )
        second = await restarted_engine.execute(
            definition, chat_id="chat-a", message_text="علی"
        )
        self.assertEqual(second.status, "succeeded")
        self.assertEqual(self.sender.messages[-1][2], "سلام علی")
        stored = self.conversation.load("bot-a", "chat-a")
        self.assertEqual(stored["customer_name"], "علی")
        self.assertNotIn("__active_input_node", stored)
        self.assertNotIn("__await_capture", stored)

    async def test_invalid_input_keeps_wait_state_for_retry(self):
        definition = BotDefinition(
            "bot-a", 1, "start",
            (
                Node("start", "trigger.message"),
                Node("capture", "input.capture", {
                    "variable": "age",
                    "prompt": "سن را وارد کن",
                    "ttl_seconds": 3600,
                    "input_type": "number",
                    "min_length": 1,
                    "max_length": 3,
                    "minimum_value": 1,
                    "maximum_value": 120,
                    "invalid_message": "یک عدد معتبر وارد کن.",
                }),
                Node("ok", "flow.end"),
                Node("wait", "flow.end"),
                Node("bad", "flow.end"),
            ),
            (
                Edge("start", "next", "capture"),
                Edge("capture", "captured", "ok"),
                Edge("capture", "waiting", "wait"),
                Edge("capture", "invalid", "bad"),
            ),
        )
        await self.engine.execute(definition, chat_id="chat-a", message_text="شروع")
        result = await self.engine.execute(
            definition, chat_id="chat-a", message_text="بیست"
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(self.sender.messages[-1][2], "یک عدد معتبر وارد کن.")
        stored = self.conversation.load("bot-a", "chat-a")
        self.assertEqual(stored["__active_input_node"], "capture")
        self.assertTrue(stored["__await_capture"])
        self.assertNotIn("age", stored)

    async def test_tickets_are_isolated_by_bot_and_chat(self):
        ticket = self.tickets.create(
            "bot-a", "chat-a", "مشکل ورود", "نمی‌توانم وارد حساب شوم"
        )
        self.assertTrue(ticket["ticket_id"].startswith("NX-"))
        self.assertEqual(
            self.tickets.get("bot-a", "chat-a", ticket["ticket_id"])["status"],
            "open",
        )
        self.assertIsNone(self.tickets.get("bot-a", "chat-b", ticket["ticket_id"]))
        self.assertIsNone(self.tickets.get("other-bot", "chat-a", ticket["ticket_id"]))
        self.assertTrue(self.tickets.update_status(
            "bot-a", "chat-a", ticket["ticket_id"], "in_progress",
            actor_type="operator", note="در حال بررسی",
        ))
        self.assertEqual(
            self.tickets.get("bot-a", "chat-a", ticket["ticket_id"])["status"],
            "in_progress",
        )

    async def test_ticket_lookup_exposes_localized_status_and_recent_history(self):
        ticket = self.tickets.create(
            "bot-a", "chat-a", "مشکل پرداخت", "رسید پرداخت ثبت نمی‌شود"
        )
        self.tickets.update_status(
            "bot-a", "chat-a", ticket["ticket_id"], "in_progress",
            actor_type="operator", note="در حال بررسی توسط پشتیبان",
        )
        definition = BotDefinition(
            "bot-a", 1, "start",
            (
                Node("start", "trigger.message"),
                Node("save_id", "data.set_variable", {
                    "name": "ticket_id_query", "value": ticket["ticket_id"],
                }),
                Node("lookup", "support.ticket_lookup", {
                    "ticket_id_variable": "ticket_id_query",
                }),
                Node("reply", "message.send_text", {
                    "text": "{{ticket_status_label}}|{{ticket_history}}",
                }),
                Node("finish", "flow.end"),
                Node("missing", "flow.end"),
            ),
            (
                Edge("start", "next", "save_id"),
                Edge("save_id", "next", "lookup"),
                Edge("lookup", "found", "reply"),
                Edge("lookup", "not_found", "missing"),
                Edge("reply", "next", "finish"),
            ),
        )
        result = await self.engine.execute(
            definition, chat_id="chat-a", message_text="پیگیری"
        )
        self.assertEqual(result.status, "succeeded")
        message = self.sender.messages[-1][2]
        self.assertTrue(message.startswith("در حال بررسی|"))
        self.assertIn("درخواست جدید ثبت شد", message)
        self.assertIn("در حال بررسی توسط پشتیبان", message)

    async def test_new_support_ticket_is_forwarded_to_configured_operator(self):
        definition = BotDefinition(
            "bot-a", 1, "start",
            (
                Node("start", "trigger.message"),
                Node("subject", "data.set_variable", {
                    "name": "subject_input", "value": "مشکل ورود به حساب",
                }),
                Node("description", "data.set_variable", {
                    "name": "description_input", "value": "کد تأیید برای من ارسال نمی‌شود.",
                }),
                Node("create", "support.ticket_create", {
                    "subject_variable": "subject_input",
                    "description_variable": "description_input",
                    "category": "general",
                }),
                Node("handoff", "support.handoff", {
                    "operator_chat_id": "operator-chat",
                    "operator_sender_id": "operator-user",
                }),
                Node("sent", "message.send_text", {
                    "text": "درخواست {{ticket_id}} برای پشتیبان ارسال شد.",
                }),
                Node("unconfigured", "message.send_text", {
                    "text": "مقصد اپراتور تنظیم نشده است.",
                }),
                Node("end", "flow.end"),
            ),
            (
                Edge("start", "next", "subject"),
                Edge("subject", "next", "description"),
                Edge("description", "next", "create"),
                Edge("create", "next", "handoff"),
                Edge("handoff", "sent", "sent"),
                Edge("handoff", "unconfigured", "unconfigured"),
                Edge("sent", "next", "end"),
                Edge("unconfigured", "next", "end"),
            ),
        )

        result = await self.engine.execute(
            definition, chat_id="customer-chat", message_text="ثبت درخواست"
        )

        self.assertEqual(result.status, "succeeded", result)
        ticket_id = self.conversation.load("bot-a", "customer-chat")["last_ticket_id"]
        saved = self.tickets.get("bot-a", "customer-chat", ticket_id)
        self.assertEqual(saved["status"], "waiting_operator")
        operator_messages = [
            message for message in self.sender.messages if message[1] == "operator-chat"
        ]
        self.assertEqual(len(operator_messages), 1)
        self.assertIn(ticket_id, operator_messages[0][2])
        self.assertIn("کد تأیید", operator_messages[0][2])
        self.assertIn(
            f"درخواست {ticket_id} برای پشتیبان ارسال شد.",
            [message[2] for message in self.sender.messages if message[1] == "customer-chat"],
        )

    async def test_all_configured_operators_can_reply_in_shared_support_chat(self):
        ticket = self.tickets.create(
            "bot-a", "customer-chat", "مشکل ورود", "کد تأیید ارسال نمی‌شود"
        )
        self.assertTrue(self.tickets.assign_operator(
            "bot-a", "customer-chat", ticket["ticket_id"],
            "support-group", "operator-one\\noperator-two",
        ))
        self.assertTrue(self.tickets.is_operator_chat("bot-a", "support-group"))
        self.assertFalse(self.tickets.is_operator_chat("bot-a", "customer-chat"))

        self.assertIsNotNone(self.tickets.get_for_operator(
            "bot-a", "support-group", "operator-two", ticket["ticket_id"],
        ))
        self.assertIsNone(self.tickets.get_for_operator(
            "bot-a", "support-group", "unauthorized-user", ticket["ticket_id"],
        ))
        self.assertIsNone(self.tickets.add_operator_reply(
            "bot-a", "support-group", "unauthorized-user",
            ticket["ticket_id"], "نباید پذیرفته شود",
        ))

        reply = self.tickets.add_operator_reply(
            "bot-a", "support-group", "operator-two",
            ticket["ticket_id"], "در حال بررسی است.",
        )
        self.assertIsNotNone(reply)
        self.assertEqual(
            self.tickets.get("bot-a", "customer-chat", ticket["ticket_id"])["status"],
            "in_progress",
        )

        self.assertIsNone(self.tickets.resolve_for_operator(
            "bot-a", "support-group", "unauthorized-user", ticket["ticket_id"],
        ))
        resolved = self.tickets.resolve_for_operator(
            "bot-a", "support-group", "operator-one", ticket["ticket_id"],
        )
        self.assertIsNotNone(resolved)
        self.assertEqual(
            self.tickets.get("bot-a", "customer-chat", ticket["ticket_id"])["status"],
            "resolved",
        )

    async def test_ticket_create_runtime_exposes_ticket_variables(self):
        definition = BotDefinition(
            "bot-a", 1, "start",
            (
                Node("start", "trigger.message"),
                Node("subject", "data.set_variable", {
                    "name": "subject_input", "value": "مشکل پرداخت",
                }),
                Node("description", "data.set_variable", {
                    "name": "description_input", "value": "پرداخت ثبت نمی‌شود",
                }),
                Node("create", "support.ticket_create", {
                    "subject_variable": "subject_input",
                    "description_variable": "description_input",
                    "category": "payment",
                }),
                Node("reply", "message.send_text", {
                    "text": "درخواست ثبت شد: {{ticket_id}} / {{ticket_status}}",
                }),
                Node("end", "flow.end"),
            ),
            (
                Edge("start", "next", "subject"),
                Edge("subject", "next", "description"),
                Edge("description", "next", "create"),
                Edge("create", "next", "reply"),
                Edge("reply", "next", "end"),
            ),
        )
        result = await self.engine.execute(
            definition, chat_id="chat-a", message_text="ثبت"
        )
        self.assertEqual(result.status, "succeeded")
        self.assertIn("درخواست ثبت شد: NX-", self.sender.messages[-1][2])
        self.assertIn("/ open", self.sender.messages[-1][2])
        last = self.conversation.load("bot-a", "chat-a")["last_ticket_id"]
        saved = self.tickets.get("bot-a", "chat-a", last)
        self.assertEqual(saved["category"], "payment")


if __name__ == "__main__":
    unittest.main()
