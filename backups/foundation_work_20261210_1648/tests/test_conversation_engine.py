import tempfile
import unittest
from pathlib import Path

from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine
from src.storage.conversation_state import SQLiteConversationStateStore
from src.storage.database import initialize_database, transaction


class FakeSender:
    def __init__(self):
        self.messages = []

    async def send_text(self, bot_id, chat_id, text):
        self.messages.append((bot_id, chat_id, text))
        return f"message-{len(self.messages)}"


class ConversationEngineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "engine.sqlite3"
        initialize_database(self.db)
        with transaction(self.db) as con:
            con.execute("INSERT INTO users (user_id) VALUES ('owner')")
            con.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id, status)
                   VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'disabled')"""
            )
        self.store = SQLiteConversationStateStore(self.db)
        self.sender = FakeSender()
        self.engine = BotEngine(self.sender, conversation_store=self.store)

    async def asyncTearDown(self):
        self.temp.cleanup()

    async def test_conversation_variable_survives_messages_but_isolated_by_chat(self):
        first = BotDefinition(
            "bot-a", 1, "trigger",
            (
                Node("trigger", "trigger.message"),
                Node("save", "data.set_conversation", {
                    "key": "nickname", "value": "{{message_text}}", "ttl_seconds": 3600,
                }),
                Node("reply", "message.send_text", {"text": "ذخیره شد: {{nickname}}"}),
                Node("end", "flow.end"),
            ),
            (
                Edge("trigger", "next", "save"),
                Edge("save", "next", "reply"),
                Edge("reply", "next", "end"),
            ),
        )
        result = await self.engine.execute(first, chat_id="chat-a", message_text="آرمان")
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(self.sender.messages[-1][2], "ذخیره شد: آرمان")

        followup = BotDefinition(
            "bot-a", 1, "trigger",
            (
                Node("trigger", "trigger.message"),
                Node("reply", "message.send_text", {"text": "سلام {{nickname}}"}),
                Node("end", "flow.end"),
            ),
            (Edge("trigger", "next", "reply"), Edge("reply", "next", "end")),
        )
        await self.engine.execute(followup, chat_id="chat-a", message_text="بعدی")
        await self.engine.execute(followup, chat_id="chat-b", message_text="بعدی")
        self.assertEqual(self.sender.messages[-2][2], "سلام آرمان")
        self.assertEqual(self.sender.messages[-1][2], "سلام")

    async def test_invalid_graph_returns_controlled_failure_instead_of_raising(self):
        invalid = BotDefinition(
            "bot-a", 1, "missing",
            (Node("trigger", "trigger.message"),),
            (),
        )
        result = await self.engine.execute(invalid, chat_id="chat-a", message_text="hi")
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_code, "INVALID_GRAPH")
        self.assertEqual(result.steps, 0)


if __name__ == "__main__":
    unittest.main()
