import asyncio
import unittest

from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine
from src.security.admin_protocol import format_admin_command


class FakeSender:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str, str]] = []
        self.keypads: list[tuple[str, str, list, list]] = []

    async def send_keypad(self, bot_id: str, chat_id: str, text: str, rows: list, button_ids: list | None = None) -> str:
        self.keypads.append((bot_id, chat_id, rows, button_ids or []))
        self.messages.append((bot_id, chat_id, text))
        return f"keypad-{len(self.keypads)}"

    async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
        self.messages.append((bot_id, chat_id, text))
        return f"message-{len(self.messages)}"


def condition_graph(operator: str, value: str, variable: str = "message_text") -> BotDefinition:
    return BotDefinition(
        bot_id="bot-1",
        version=1,
        entry_node_id="start",
        nodes=(
            Node("start", "trigger.message"),
            Node("check", "logic.condition", {
                "variable": variable,
                "operator": operator,
                "value": value,
            }),
            Node("yes", "message.send_text", {"text": "yes"}),
            Node("no", "message.send_text", {"text": "no"}),
            Node("end", "flow.end"),
        ),
        edges=(
            Edge("start", "next", "check"),
            Edge("check", "true", "yes"),
            Edge("check", "false", "no"),
            Edge("yes", "next", "end"),
            Edge("no", "next", "end"),
        ),
    )


class RuntimeTests(unittest.IsolatedAsyncioTestCase):

    async def test_admin_trigger_requires_owner_id_and_valid_code(self) -> None:
        class Credentials:
            def verify_code(self, bot_id, code):
                return bot_id == "bot-1" and code == "A9bC_0123456789-abcdefghijkLMNOPQ"

        sender = FakeSender()
        graph = BotDefinition(
            bot_id="bot-1", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message", {"admin": {"enabled": True, "features": ["accounts"]}}),
                Node("reply", "message.send_text", {"text": "ordinary flow"}),
                Node("end", "flow.end"),
            ),
            edges=(Edge("start", "next", "reply"), Edge("reply", "next", "end")),
        )
        engine = BotEngine(sender, owner_user_id="owner-1", admin_credential_store=Credentials())
        command = format_admin_command("ADMIN", "OPEN", "A9bC_0123456789-abcdefghijkLMNOPQ")

        denied = await engine.execute(
            graph, chat_id="chat-1", message_text=command, sender_id="someone-else",
        )
        self.assertEqual(denied.status, "admin_command_ignored")
        self.assertEqual(sender.messages, [])

        opened = await engine.execute(
            graph, chat_id="chat-1", message_text=command, sender_id="owner-1",
        )
        self.assertEqual(opened.status, "admin_opened")
        self.assertEqual(sender.keypads[0][2], [["بستن پنل"]])
        self.assertEqual(sender.keypads[0][3], [["nxadmin:close"]])

    async def test_admin_trigger_rejects_wrong_code_and_owner_can_close_panel(self) -> None:
        class Credentials:
            def verify_code(self, bot_id, code):
                return False

        sender = FakeSender()
        graph = BotDefinition(
            bot_id="bot-1", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message", {"admin": {"enabled": True}}),
                Node("reply", "message.send_text", {"text": "ordinary flow"}),
                Node("end", "flow.end"),
            ),
            edges=(Edge("start", "next", "reply"), Edge("reply", "next", "end")),
        )
        engine = BotEngine(sender, owner_user_id="owner-1", admin_credential_store=Credentials())
        rejected = await engine.execute(
            graph, chat_id="chat-1",
            message_text=format_admin_command("ADMIN", "OPEN", "A9bC_0123456789-abcdefghijkLMNOPQ"),
            sender_id="owner-1",
        )
        self.assertEqual(rejected.status, "admin_rejected")
        self.assertIn("کد مدیریت معتبر نیست", sender.messages[0][2])

        closed = await engine.execute(
            graph, chat_id="chat-1", message_text="", sender_id="owner-1",
            button_id="nxadmin:close",
        )
        self.assertEqual(closed.status, "admin_closed")
        self.assertIn("پنل مدیریت بسته شد", sender.messages[-1][2])

    async def test_generic_record_block_upserts_then_reads_fields(self) -> None:
        class Records:
            def __init__(self): self.rows = {}
            def upsert(self, bot, chat, collection, record_id, fields):
                key = (bot, chat, collection, record_id)
                self.rows[key] = {"record_id": record_id, "fields": dict(fields)}
                return self.rows[key]
            def get(self, bot, chat, collection, record_id):
                return self.rows.get((bot, chat, collection, record_id))

        sender = FakeSender()
        records = Records()
        graph = BotDefinition(
            bot_id="bot-1", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("save", "data.record", {"operation": "upsert", "collection": "tickets",
                    "record_id": "{{message_text}}", "fields": {"status": "open", "subject": "hello"},
                    "field_variables": {}, "result_variable": "saved_record"}),
                Node("read", "data.record", {"operation": "get", "collection": "tickets",
                    "record_id": "{{message_text}}", "fields": {},
                    "field_variables": {"status": "ticket_status"}, "result_variable": "loaded_record"}),
                Node("reply", "message.send_text", {"text": "{{ticket_status}}"}),
                Node("end", "flow.end"), Node("missing", "flow.end"),
            ),
            edges=(Edge("start", "next", "save"),
                Edge("save", "success", "read"), Edge("save", "not_found", "missing"),
                Edge("read", "success", "reply"), Edge("read", "not_found", "missing"),
                Edge("reply", "next", "end")),
        )
        result = await BotEngine(sender, generic_record_store=records).execute(
            graph, chat_id="chat-1", message_text="T-1")
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "open")

    async def test_variable_substitution_and_message(self) -> None:
        sender = FakeSender()
        engine = BotEngine(sender)
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("set", "data.set_variable", {"name": "greeting", "value": "سلام"}),
                Node("reply", "message.send_text", {"text": "{{greeting}} {{message_text}} / {{sender_id}}"}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "set"),
                Edge("set", "next", "reply"),
                Edge("reply", "next", "end"),
            ),
        )

        result = await engine.execute(
            definition,
            chat_id="chat-1",
            message_text="دنیا",
            sender_id="user-1",
        )

        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages, [("bot-1", "chat-1", "سلام دنیا / user-1")])
        self.assertEqual(result.steps, 4)
        self.assertEqual(len(result.trace), 4)
        self.assertEqual(result.trace[-1].node_kind, "flow.end")
        self.assertIsNotNone(result.execution_id)

    async def test_condition_selects_true_branch(self) -> None:
        sender = FakeSender()
        result = await BotEngine(sender).execute(
            condition_graph("eq", "hello"),
            chat_id="chat-1",
            message_text="hello",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "yes")

    async def test_condition_can_compare_button_id(self) -> None:
        sender = FakeSender()
        result = await BotEngine(sender).execute(
            condition_graph("eq", "support_request", variable="button_id"),
            chat_id="chat-1",
            message_text="",
            button_id="support_request",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "yes")

    async def test_string_condition_operators(self) -> None:
        cases = [
            ("starts_with", "hel", "hello", "yes"),
            ("ends_with", "llo", "hello", "yes"),
            ("contains", "ell", "hello", "yes"),
            ("not_contains", "xyz", "hello", "yes"),
            ("is_empty", "", "   ", "yes"),
            ("not_empty", "", "hello", "yes"),
        ]
        for operator, value, message, expected in cases:
            with self.subTest(operator=operator):
                sender = FakeSender()
                result = await BotEngine(sender).execute(
                    condition_graph(operator, value),
                    chat_id="chat-1",
                    message_text=message,
                )
                self.assertEqual(result.status, "succeeded")
                self.assertEqual(sender.messages[0][2], expected)

    async def test_numeric_condition_uses_decimal_comparison(self) -> None:
        sender = FakeSender()
        result = await BotEngine(sender).execute(
            condition_graph("gte", "10.1", "message_text"),
            chat_id="chat-1",
            message_text="10.10",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "yes")

    async def test_numeric_condition_rejects_non_numeric_input_safely(self) -> None:
        sender = FakeSender()
        result = await BotEngine(sender).execute(
            condition_graph("gt", "3", "message_text"),
            chat_id="chat-1",
            message_text="three",
        )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "BLOCK_EXECUTION_FAILED")
        self.assertEqual(result.failed_node_id, "check")

    async def test_delay_block_runs_and_is_included_in_trace(self) -> None:
        sender = FakeSender()
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("wait", "flow.delay", {"seconds": 0.001}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "wait"),
                Edge("wait", "next", "end"),
            ),
        )
        result = await BotEngine(sender).execute(
            definition,
            chat_id="chat-1",
            message_text="hello",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual([step.node_kind for step in result.trace], [
            "trigger.message", "flow.delay", "flow.end"
        ])

    async def test_execution_timeout_is_a_controlled_limited_result(self) -> None:
        sender = FakeSender()
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("wait", "flow.delay", {"seconds": 0.2}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "wait"),
                Edge("wait", "next", "end"),
            ),
        )
        result = await BotEngine(sender, max_execution_seconds=0.02).execute(
            definition,
            chat_id="chat-1",
            message_text="hello",
        )
        self.assertEqual(result.status, "limited")
        self.assertEqual(result.error_code, "EXECUTION_TIMEOUT")
        self.assertEqual(result.failed_node_id, "wait")
        self.assertEqual(result.trace[-1].status, "limited")

    async def test_sender_timeout_is_a_controlled_block_failure(self) -> None:
        class SlowSender:
            async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
                await asyncio.sleep(0.2)
                return "late"

        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("reply", "message.send_text", {"text": "hello"}),
            ),
            edges=(Edge("start", "next", "reply"),),
        )
        result = await BotEngine(SlowSender(), send_timeout_seconds=0.01).execute(
            definition,
            chat_id="chat-1",
            message_text="hi",
        )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "BLOCK_TIMEOUT")
        self.assertEqual(result.failed_node_id, "reply")

    async def test_sender_failure_is_contained_without_leaking_exception(self) -> None:
        class BrokenSender:
            async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
                raise RuntimeError("private transport detail")

        engine = BotEngine(BrokenSender())
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("reply", "message.send_text", {"text": "hello"}),
            ),
            edges=(Edge("start", "next", "reply"),),
        )

        result = await engine.execute(
            definition,
            chat_id="chat-1",
            message_text="hi",
        )

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "BLOCK_EXECUTION_FAILED")
        self.assertEqual(result.failed_node_id, "reply")


    async def test_empty_rendered_message_is_not_sent(self) -> None:
        sender = FakeSender()
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("reply", "message.send_text", {"text": "  {{missing_value}}  "}),
            ),
            edges=(Edge("start", "next", "reply"),),
        )
        result = await BotEngine(sender).execute(
            definition, chat_id="chat-1", message_text="hello"
        )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "BLOCK_EXECUTION_FAILED")
        self.assertEqual(sender.messages, [])

    async def test_cancelled_execution_is_recorded_before_cancellation_propagates(self) -> None:
        class Recorder:
            def __init__(self):
                self.started = []
                self.finished = []

            def start_execution(self, *args):
                self.started.append(args)

            def finish_execution(self, *args):
                self.finished.append(args)

        recorder = Recorder()
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("wait", "flow.delay", {"seconds": 2}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "wait"),
                Edge("wait", "next", "end"),
            ),
        )
        task = asyncio.create_task(
            BotEngine(FakeSender(), recorder=recorder).execute(
                definition, chat_id="chat-1", message_text="hello"
            )
        )
        await asyncio.sleep(0.02)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(len(recorder.started), 1)
        self.assertEqual(len(recorder.finished), 1)
        self.assertEqual(recorder.finished[0][1], "failed")
        self.assertEqual(recorder.finished[0][2], "EXECUTION_CANCELLED")

    async def test_message_normalization_preserves_newlines(self) -> None:
        self.assertEqual(
            BotEngine._normalize_message_text("first\r\nsecond\rthird"),
            "first\nsecond\nthird",
        )

    async def test_keypad_send_and_remove_blocks(self) -> None:
        class KeypadSender(FakeSender):
            def __init__(self):
                super().__init__()
                self.keypads = []
                self.removals = []

            async def send_keypad(self, bot_id, chat_id, text, rows, button_ids=None):
                self.keypads.append((bot_id, chat_id, text, rows, button_ids))
                return "keypad-message"

            async def remove_keypad(self, bot_id, chat_id):
                self.removals.append((bot_id, chat_id))

        sender = KeypadSender()
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("keypad", "message.send_keypad", {
                    "text": "انتخاب کن",
                    "rows": [["شروع", "راهنما"], ["پشتیبانی"]],
                    "button_ids": [["start_action", "help_page"], ["support_request"]],
                }),
                Node("remove", "message.remove_keypad"),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "keypad"),
                Edge("keypad", "next", "remove"),
                Edge("remove", "next", "end"),
            ),
        )
        result = await BotEngine(sender).execute(
            definition, chat_id="chat-1", message_text="hello"
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.keypads, [
            ("bot-1", "chat-1", "انتخاب کن", [["شروع", "راهنما"], ["پشتیبانی"]],
             [["start_action", "help_page"], ["support_request"]])
        ])
        self.assertEqual(sender.removals, [("bot-1", "chat-1")])


    async def test_condition_right_hand_side_can_reference_another_variable(self) -> None:
        sender = FakeSender()
        definition = BotDefinition(
            bot_id="bot-1", version=1, entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("status", "data.set_variable", {"name": "ticket_status", "value": "resolved"}),
                Node("wanted", "data.set_variable", {"name": "wanted_status", "value": "resolved"}),
                Node("check", "logic.condition", {
                    "variable": "ticket_status", "operator": "eq", "value": "{{wanted_status}}",
                }),
                Node("yes", "message.send_text", {"text": "match"}),
                Node("no", "message.send_text", {"text": "different"}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "status"), Edge("status", "next", "wanted"),
                Edge("wanted", "next", "check"), Edge("check", "true", "yes"),
                Edge("check", "false", "no"), Edge("yes", "next", "end"),
                Edge("no", "next", "end"),
            ),
        )
        result = await BotEngine(sender).execute(definition, chat_id="chat-1", message_text="")
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "match")


    async def test_permanent_conversation_variable_uses_no_expiry(self) -> None:
        class Store:
            def __init__(self): self.values = {}; self.ttls = []
            def load(self, bot_id, chat_id): return dict(self.values)
            def set(self, bot_id, chat_id, key, value, ttl_seconds):
                self.values[key] = value; self.ttls.append(ttl_seconds)
            def delete(self, bot_id, chat_id, key): self.values.pop(key, None)

        store = Store()
        sender = FakeSender()
        definition = BotDefinition(
            bot_id="bot-1", version=1, entry_node_id="start",
            nodes=(Node("start", "trigger.message"),
                   Node("save", "data.set_conversation", {"key": "permanent_note", "value": "forever", "ttl_seconds": -1}),
                   Node("reply", "message.send_text", {"text": "{{permanent_note}}"}),
                   Node("end", "flow.end")),
            edges=(Edge("start", "next", "save"), Edge("save", "next", "reply"), Edge("reply", "next", "end")),
        )
        result = await BotEngine(sender, conversation_store=store).execute(
            definition, chat_id="chat-1", message_text=""
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(store.ttls, [None])
        self.assertEqual(sender.messages[0][2], "forever")


if __name__ == "__main__":
    unittest.main()
