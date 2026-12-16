import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine
from src.storage.file_store import SQLiteFileStore


class Sender:
    def __init__(self):
        self.messages = []

    async def send_text(self, bot_id, chat_id, text):
        self.messages.append((bot_id, chat_id, text))
        return f"m-{len(self.messages)}"


class State:
    def __init__(self):
        self.conversations = {}
        self.users = {}

    def load(self, bot_id, chat_id):
        return dict(self.conversations.get((bot_id, chat_id), {}))

    def set(self, bot_id, chat_id, key, value, ttl_seconds):
        self.conversations.setdefault((bot_id, chat_id), {})[key] = value

    def delete(self, bot_id, chat_id, key):
        self.conversations.setdefault((bot_id, chat_id), {}).pop(key, None)

    def load_user(self, bot_id, sender_id):
        return dict(self.users.get((bot_id, sender_id), {}))

    def set_user(self, bot_id, sender_id, key, value, ttl_seconds):
        self.users.setdefault((bot_id, sender_id), {})[key] = value

    def delete_user(self, bot_id, sender_id, key):
        self.users.setdefault((bot_id, sender_id), {}).pop(key, None)


def graph(nodes, edges):
    return BotDefinition(
        bot_id="foundation-bot", version=1, entry_node_id="start",
        nodes=tuple(nodes), edges=tuple(edges),
    )


class FoundationRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_user_variable_is_private_and_initializes_only_once(self):
        state = State()
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("init", "data.set_variable", {
                    "name": "login", "value": "false", "value_type": "boolean",
                    "scope": "user", "only_if_unset": True,
                }),
                Node("check", "logic.condition", {
                    "variable": "user.login", "operator": "is_true", "value": "",
                }),
                Node("yes", "message.send_text", {"text": "logged-in"}),
                Node("no", "message.send_text", {"text": "guest"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "init"),
                Edge("init", "next", "check"),
                Edge("check", "true", "yes"),
                Edge("check", "false", "no"),
                Edge("yes", "next", "end"),
                Edge("no", "next", "end"),
            ],
        )
        engine = BotEngine(sender, conversation_store=state)
        first = await engine.execute(definition, chat_id="group-1", sender_id="user-1", message_text="hi")
        self.assertEqual(first.status, "succeeded")
        self.assertEqual(sender.messages[-1][2], "guest")
        state.set_user("foundation-bot", "user-1", "login", True, None)
        second = await engine.execute(definition, chat_id="group-1", sender_id="user-1", message_text="hi")
        third = await engine.execute(definition, chat_id="group-1", sender_id="user-2", message_text="hi")
        self.assertEqual(second.status, "succeeded")
        self.assertEqual(sender.messages[-2][2], "logged-in")
        self.assertEqual(third.status, "succeeded")
        self.assertEqual(sender.messages[-1][2], "guest")

    async def test_user_login_flag_can_be_reassigned_after_initialization(self):
        state = State()
        state.set_user("foundation-bot", "user-1", "login", False, None)
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("set", "data.set_variable", {
                    "name": "login", "value": "true", "value_type": "boolean",
                    "scope": "user", "only_if_unset": False,
                }),
                Node("check", "logic.condition", {
                    "variable": "user.login", "operator": "is_true", "value": "",
                }),
                Node("yes", "message.send_text", {"text": "welcome"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "set"),
                Edge("set", "next", "check"),
                Edge("check", "true", "yes"),
                Edge("yes", "next", "end"),
            ],
        )
        result = await BotEngine(sender, conversation_store=state).execute(
            definition, chat_id="group", sender_id="user-1", message_text=""
        )
        self.assertEqual(result.status, "succeeded")
        self.assertTrue(state.load_user("foundation-bot", "user-1")["login"])
        self.assertEqual(sender.messages[-1][2], "welcome")

    async def test_repeat_runs_exact_bounded_number_of_times(self):
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("repeat", "flow.repeat", {"iterations": 3}),
                Node("body", "message.send_text", {"text": "tick"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "repeat"),
                Edge("repeat", "body", "body"),
                Edge("repeat", "done", "end"),
                Edge("body", "next", "repeat"),
            ],
        )
        result = await BotEngine(sender).execute(definition, chat_id="chat", message_text="")
        self.assertEqual(result.status, "succeeded")
        self.assertEqual([m[2] for m in sender.messages], ["tick", "tick", "tick"])

    async def test_while_exits_when_condition_becomes_false(self):
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("init", "data.set_variable", {"name": "counter", "value": "0", "value_type": "number"}),
                Node("loop", "flow.while", {
                    "variable": "counter", "operator": "lt", "value": 3, "max_iterations": 5,
                }),
                Node("body", "message.send_text", {"text": "one pass"}),
                Node("update", "data.set_variable", {
                    "name": "counter", "value": "3", "value_type": "number",
                    "only_if_unset": False,
                }),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "init"),
                Edge("init", "next", "loop"),
                Edge("loop", "body", "body"),
                Edge("loop", "done", "end"),
                Edge("body", "next", "update"),
                Edge("update", "next", "loop"),
            ],
        )
        result = await BotEngine(sender).execute(definition, chat_id="chat", message_text="")
        self.assertEqual(result.status, "succeeded",
                         f"status={result.status} error={result.error_code} node={result.failed_node_id} trace={result.trace}")
        self.assertEqual([m[2] for m in sender.messages], ["one pass"])

    async def test_repeat_runs_nested_loops_and_returns_to_outer_loop(self):
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("outer", "flow.repeat", {"iterations": 2}),
                Node("inner", "flow.repeat", {"iterations": 3}),
                Node("tick", "message.send_text", {"text": "tick"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "outer"),
                Edge("outer", "body", "inner"),
                Edge("outer", "done", "end"),
                Edge("inner", "body", "tick"),
                Edge("inner", "done", "outer"),
                Edge("tick", "next", "inner"),
            ],
        )
        result = await BotEngine(sender).execute(definition, chat_id="nested", message_text="")
        self.assertEqual(result.status, "succeeded",
                         f"status={result.status} error={result.error_code} node={result.failed_node_id}")
        self.assertEqual([item[2] for item in sender.messages], ["tick"] * 6)
        self.assertEqual(
            sum(step.node_id == "inner" for step in result.trace), 8,
            "The inner loop should be checked once for each pass plus its terminal check.",
        )

    async def test_variable_increment_inside_repeat_updates_counter(self):
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("init", "data.set_variable", {
                    "name": "counter", "value": "0", "value_type": "number",
                    "scope": "temporary", "only_if_unset": True,
                }),
                Node("repeat", "flow.repeat", {"iterations": 3}),
                Node("increment", "data.modify_variable", {
                    "name": "counter", "operation": "increment", "value": "1",
                    "scope": "temporary",
                }),
                Node("show", "message.send_text", {"text": "{{counter}}"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "init"),
                Edge("init", "next", "repeat"),
                Edge("repeat", "body", "increment"),
                Edge("repeat", "done", "show"),
                Edge("increment", "next", "repeat"),
                Edge("show", "next", "end"),
            ],
        )
        result = await BotEngine(sender).execute(definition, chat_id="counter", message_text="")
        self.assertEqual(result.status, "succeeded",
                         f"status={result.status} error={result.error_code} node={result.failed_node_id}")
        self.assertEqual([item[2] for item in sender.messages], ["3"])
        self.assertEqual(
            sum(step.node_id == "repeat" for step in result.trace), 4,
            "A three-pass Repeat is entered a fourth time to take the done output.",
        )

    async def test_while_and_counter_operations_repeat_until_condition_is_false(self):
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("init", "data.set_variable", {
                    "name": "counter", "value": "0", "value_type": "number",
                    "scope": "temporary", "only_if_unset": True,
                }),
                Node("loop", "flow.while", {
                    "variable": "counter", "operator": "lt", "value": "3",
                    "max_iterations": 5,
                }),
                Node("increment", "data.modify_variable", {
                    "name": "counter", "operation": "increment", "value": "1",
                    "scope": "temporary",
                }),
                Node("done", "message.send_text", {"text": "count={{counter}}"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "init"),
                Edge("init", "next", "loop"),
                Edge("loop", "body", "increment"),
                Edge("loop", "done", "done"),
                Edge("increment", "next", "loop"),
                Edge("done", "next", "end"),
            ],
        )
        result = await BotEngine(sender).execute(definition, chat_id="while-counter", message_text="")
        self.assertEqual(result.status, "succeeded",
                         f"status={result.status} error={result.error_code} node={result.failed_node_id}")
        self.assertEqual([item[2] for item in sender.messages], ["count=3"])
        self.assertEqual(sum(step.node_id == "loop" for step in result.trace), 4)

    async def test_numeric_variable_operation_can_use_another_number_variable(self):
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("counter", "data.set_variable", {
                    "name": "counter", "value": "4", "value_type": "number",
                    "scope": "temporary", "only_if_unset": True,
                }),
                Node("step", "data.set_variable", {
                    "name": "step", "value": "3", "value_type": "number",
                    "scope": "temporary", "only_if_unset": True,
                }),
                Node("add", "data.modify_variable", {
                    "name": "counter", "operation": "add", "value": "{{step}}",
                    "scope": "temporary",
                }),
                Node("show", "message.send_text", {"text": "{{counter}}"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "counter"),
                Edge("counter", "next", "step"),
                Edge("step", "next", "add"),
                Edge("add", "next", "show"),
                Edge("show", "next", "end"),
            ],
        )
        result = await BotEngine(sender).execute(
            definition, chat_id="numeric-template", message_text=""
        )
        self.assertEqual(result.status, "succeeded",
                         f"status={result.status} error={result.error_code} node={result.failed_node_id}")
        self.assertEqual([item[2] for item in sender.messages], ["7"])

    async def test_numeric_variable_operation_persists_across_preview_turns(self):
        state = State()
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("init", "data.set_variable", {
                    "name": "score", "value": "0", "value_type": "number",
                    "scope": "conversation", "only_if_unset": True,
                }),
                Node("add", "data.modify_variable", {
                    "name": "score", "operation": "add", "value": "2",
                    "scope": "conversation",
                }),
                Node("show", "message.send_text", {"text": "{{score}}"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "init"),
                Edge("init", "next", "add"),
                Edge("add", "next", "show"),
                Edge("show", "next", "end"),
            ],
        )
        engine = BotEngine(sender, conversation_store=state)
        first = await engine.execute(definition, chat_id="persistent", message_text="")
        second = await engine.execute(definition, chat_id="persistent", message_text="")
        self.assertEqual((first.status, second.status), ("succeeded", "succeeded"))
        self.assertEqual([item[2] for item in sender.messages], ["2", "4"])
        self.assertEqual(state.load("foundation-bot", "persistent")["score"], 4)

    async def test_variable_operation_rejects_division_by_zero(self):
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("init", "data.set_variable", {
                    "name": "counter", "value": "8", "value_type": "number",
                    "only_if_unset": True,
                }),
                Node("divide", "data.modify_variable", {
                    "name": "counter", "operation": "divide", "value": "0",
                    "scope": "temporary",
                }),
            ],
            [
                Edge("start", "next", "init"),
                Edge("init", "next", "divide"),
            ],
        )
        result = await BotEngine(sender).execute(definition, chat_id="divide", message_text="")
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.failed_node_id, "divide")
        self.assertEqual(result.error_code, "BLOCK_EXECUTION_FAILED")

    async def test_once_gate_is_per_user_and_persists(self):
        state = State()
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("gate", "flow.once", {"scope": "user", "interval_seconds": 0}),
                Node("first", "message.send_text", {"text": "first"}),
                Node("skip", "message.send_text", {"text": "skip"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "gate"),
                Edge("gate", "proceed", "first"),
                Edge("gate", "skipped", "skip"),
                Edge("first", "next", "end"),
                Edge("skip", "next", "end"),
            ],
        )
        engine = BotEngine(sender, conversation_store=state)
        for user in ("u1", "u1", "u2"):
            result = await engine.execute(definition, chat_id="group", sender_id=user, message_text="")
            self.assertEqual(result.status, "succeeded")
        self.assertEqual([m[2] for m in sender.messages], ["first", "skip", "first"])

    async def test_input_capture_retries_then_emits_exhausted(self):
        state = State()
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("capture", "input.capture", {
                    "variable": "age", "prompt": "send a number", "send_prompt": True,
                    "ttl_seconds": 3600, "input_type": "number", "min_length": 1,
                    "max_length": 3, "minimum_value": 1, "maximum_value": 99,
                    "invalid_message": "invalid", "max_attempts": 2,
                }),
                Node("ok", "flow.end"),
                Node("waiting", "flow.end"),
                Node("invalid", "flow.end"),
                Node("exhausted", "message.send_text", {"text": "no more tries"}),
            ],
            [
                Edge("start", "next", "capture"),
                Edge("capture", "captured", "ok"),
                Edge("capture", "waiting", "waiting"),
                Edge("capture", "invalid", "invalid"),
                Edge("capture", "exhausted", "exhausted"),
            ],
        )
        engine = BotEngine(sender, conversation_store=state)
        for value in ("start", "bad", "bad"):
            result = await engine.execute(definition, chat_id="chat", message_text=value)
            self.assertEqual(result.status, "succeeded")
        self.assertIn("no more tries", [m[2] for m in sender.messages])
        stored = state.load("foundation-bot", "chat")
        self.assertNotIn("__active_input_node", stored)
        self.assertNotIn("__input_attempts_capture", stored)

    async def test_runtime_file_store_enforces_owner_and_bot_isolation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            db = root / "files.sqlite3"
            connection = sqlite3.connect(db)
            try:
                connection.execute("""
                    CREATE TABLE bot_files (
                        file_id TEXT PRIMARY KEY, bot_id TEXT NOT NULL,
                        scope_type TEXT NOT NULL, scope_id TEXT NOT NULL,
                        filename TEXT NOT NULL, mime_type TEXT NOT NULL,
                        byte_size INTEGER NOT NULL, sha256 TEXT NOT NULL,
                        storage_key TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                """)
            finally:
                connection.close()
            store = SQLiteFileStore(db, root / "objects")
            saved = store.save_bytes(
                "bot-a", "user", "user-a", "../avatar.png", "image/png", b"png-data"
            )
            self.assertEqual(saved["filename"], "avatar.png")
            file_id = saved["file_id"]
            self.assertIsNotNone(store.get_metadata("bot-a", file_id, user_id="user-a"))
            self.assertIsNone(store.get_metadata("bot-a", file_id, user_id="user-b"))
            self.assertIsNone(store.get_metadata("bot-b", file_id, user_id="user-a"))
            metadata = store.get_metadata("bot-a", file_id, user_id="user-a")
            self.assertEqual(store.read_bytes(metadata), b"png-data")
            self.assertTrue(store.delete("bot-a", file_id, user_id="user-a"))
            self.assertFalse(store.exists("bot-a", file_id, user_id="user-a"))

    async def test_file_receive_uses_runtime_reference_not_local_path(self):
        class FakeFiles:
            def __init__(self): self.saved = None
            def save_bytes(self, bot, scope, owner, name, mime, data):
                self.saved = (bot, scope, owner, name, mime, data)
                return {"ref": "file://0123456789abcdef0123456789abcdef"}
        files = FakeFiles()
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("receive", "file.receive", {
                    "variable": "uploaded", "scope": "user", "max_bytes": 1000,
                }),
                Node("reply", "message.send_text", {"text": "{{user.uploaded}}"}),
                Node("fail", "flow.end"),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "receive"),
                Edge("receive", "success", "reply"),
                Edge("receive", "failed", "fail"),
                Edge("reply", "next", "end"),
            ],
        )
        async def downloader(bot_id, file_id, max_bytes):
            self.assertEqual((bot_id, file_id, max_bytes), ("foundation-bot", "platform-file", 1000))
            return b"data"
        state = State()
        result = await BotEngine(
            sender, conversation_store=state, file_store=files, file_downloader=downloader
        ).execute(
            definition, chat_id="chat", sender_id="user-1", message_text="",
            incoming_file_id="platform-file", incoming_file_name="image.png",
            incoming_mime_type="image/png",
        )
        self.assertEqual(result.status, "succeeded",
                         f"status={result.status}, code={result.error_code}, node={result.failed_node_id}, trace={result.trace}")
        self.assertEqual(files.saved, ("foundation-bot", "user", "user-1", "image.png", "image/png", b"data"))
        self.assertEqual(sender.messages[0][2], "file://0123456789abcdef0123456789abcdef")
        self.assertEqual(
            state.load_user("foundation-bot", "user-1")["uploaded"],
            "file://0123456789abcdef0123456789abcdef",
        )

    async def test_button_id_event_routes_through_condition(self):
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("condition", "logic.condition", {
                    "variable": "button_id", "operator": "eq", "value": "login_button",
                }),
                Node("yes", "message.send_text", {"text": "login route"}),
                Node("no", "message.send_text", {"text": "other route"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "condition"),
                Edge("condition", "true", "yes"),
                Edge("condition", "false", "no"),
                Edge("yes", "next", "end"),
                Edge("no", "next", "end"),
            ],
        )
        result = await BotEngine(sender).execute(
            definition, chat_id="chat", sender_id="user", message_text="",
            button_id="login_button",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "login route")

    async def test_bot_scoped_variable_is_shared_but_separate_from_user_state(self):
        state = State()
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("init", "data.set_variable", {
                    "name": "maintenance", "value": "false", "value_type": "boolean",
                    "scope": "bot", "only_if_unset": True,
                }),
                Node("check", "logic.condition", {
                    "variable": "bot.maintenance", "operator": "is_false", "value": "",
                }),
                Node("yes", "message.send_text", {"text": "available"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "init"),
                Edge("init", "next", "check"),
                Edge("check", "true", "yes"),
                Edge("yes", "next", "end"),
            ],
        )
        result = await BotEngine(sender, conversation_store=state).execute(
            definition, chat_id="group", sender_id="user-a", message_text=""
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[-1][2], "available")

    async def test_file_send_uses_persisted_user_reference_and_owner_scope(self):
        class FakeFiles:
            def __init__(self):
                self.read = []
            def get_metadata(self, bot_id, file_id, *, user_id=None, chat_id=None):
                self.read.append((bot_id, file_id, user_id, chat_id))
                if user_id != "u1":
                    return None
                return {
                    "file_id": file_id, "filename": "avatar.png",
                    "mime_type": "image/png", "byte_size": 4,
                    "storage_key": "ab/file.blob",
                }
            def read_bytes(self, metadata):
                return b"data"
        class FakeSender:
            def __init__(self): self.sent = []
            async def __call__(self, bot_id, chat_id, filename, mime, data):
                self.sent.append((bot_id, chat_id, filename, mime, data))
        class FileState(State):
            pass
        files = FakeFiles()
        state = FileState()
        state.set_user("foundation-bot", "u1", "avatar", "file://0123456789abcdef0123456789abcdef", None)
        sender = FakeSender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("send", "file.send", {"file_variable": "user.avatar"}),
                Node("ok", "flow.end"),
                Node("bad", "flow.end"),
            ],
            [
                Edge("start", "next", "send"),
                Edge("send", "sent", "ok"),
                Edge("send", "failed", "bad"),
            ],
        )
        result = await BotEngine(
            Sender(), conversation_store=state, file_store=files, file_sender=sender,
        ).execute(definition, chat_id="chat", sender_id="u1", message_text="")
        self.assertEqual(result.status, "succeeded",
                         f"status={result.status}, code={result.error_code}, node={result.failed_node_id}, trace={result.trace}")
        self.assertEqual(sender.sent, [("foundation-bot", "chat", "avatar.png", "image/png", b"data")])
        self.assertEqual(files.read[0], (
            "foundation-bot", "0123456789abcdef0123456789abcdef", "u1", "chat"
        ))


if __name__ == "__main__":
    unittest.main()
