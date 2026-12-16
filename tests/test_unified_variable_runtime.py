import tempfile
import unittest
from pathlib import Path

from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine
from src.engine.registry import build_builtin_registry
from src.engine.validation import validate_definition
from src.storage.conversation_state import SQLiteConversationStateStore
from src.storage.database import initialize_database, transaction


class RecordingSender:
    def __init__(self):
        self.messages = []

    async def send_text(self, bot_id, chat_id, text):
        self.messages.append(text)
        return f"message-{len(self.messages)}"


class UnifiedVariableRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "variables.sqlite3"
        initialize_database(self.database)
        with transaction(self.database) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
            connection.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id, status)
                   VALUES ('bot-variables', 'owner', 'Variables', 'platform-variables', 'disabled')"""
            )
        self.store = SQLiteConversationStateStore(self.database)
        self.sender = RecordingSender()
        self.engine = BotEngine(self.sender, conversation_store=self.store)

    async def asyncTearDown(self):
        self.temp.cleanup()

    def assert_graph_valid(self, graph):
        try:
            validate_definition(graph, build_builtin_registry())
        except Exception as error:
            self.fail(f"Graph validation failed: {type(error).__name__}: {error}")

    async def execute_with_diagnostics(self, graph):
        original = self.engine._execute_node

        async def traced(node, context):
            try:
                return await original(node, context)
            except Exception as error:
                print(f"DEBUG node={node.node_id} kind={node.kind}: {type(error).__name__}: {error}")
                raise

        self.engine._execute_node = traced
        return await self.engine.execute(
            graph, chat_id="chat-variables", message_text="start"
        )

    async def test_persistent_number_variable_supports_ttl_and_arithmetic(self):
        graph = BotDefinition(
            bot_id="bot-variables",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("define", "data.set_variable", {
                    "name": "counter",
                    "value": "1",
                    "value_type": "number",
                    "scope": "conversation",
                    "only_if_unset": False,
                    "ttl_seconds": 3600,
                }),
                Node("increment", "data.modify_variable", {
                    "name": "counter",
                    "operation": "increment",
                    "value": "2",
                    "scope": "conversation",
                    "ttl_seconds": 1800,
                }),
                Node("reply", "message.send_text", {"text": "{{counter}}"}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "define"),
                Edge("define", "next", "increment"),
                Edge("increment", "next", "reply"),
                Edge("reply", "next", "end"),
            ),
        )

        self.assert_graph_valid(graph)
        result = await self.execute_with_diagnostics(graph)

        self.assertEqual(
            result.status, "succeeded",
            f"failed_node={result.failed_node_id} code={result.error_code} trace={result.trace}",
        )
        self.assertEqual(self.sender.messages, ["3"])
        self.assertEqual(
            self.store.load("bot-variables", "chat-variables")["counter"], 3
        )

    async def test_delete_operation_removes_a_text_variable(self):
        graph = BotDefinition(
            bot_id="bot-variables",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("define", "data.set_variable", {
                    "name": "display_name",
                    "value": "Nexora",
                    "value_type": "text",
                    "scope": "conversation",
                    "only_if_unset": False,
                    "ttl_seconds": -1,
                }),
                Node("delete", "data.modify_variable", {
                    "name": "display_name",
                    "operation": "delete",
                    "value": "0",
                    "scope": "conversation",
                    "ttl_seconds": -1,
                }),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "define"),
                Edge("define", "next", "delete"),
                Edge("delete", "next", "end"),
            ),
        )

        self.assert_graph_valid(graph)
        result = await self.execute_with_diagnostics(graph)

        self.assertEqual(
            result.status, "succeeded",
            f"failed_node={result.failed_node_id} code={result.error_code} trace={result.trace}",
        )
        self.assertNotIn(
            "display_name", self.store.load("bot-variables", "chat-variables")
        )

    async def test_delete_operation_removes_a_temporary_variable(self):
        graph = BotDefinition(
            bot_id="bot-variables",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("define", "data.set_variable", {
                    "name": "temporary_note",
                    "value": "hello",
                    "value_type": "text",
                    "scope": "temporary",
                    "only_if_unset": False,
                }),
                Node("delete", "data.modify_variable", {
                    "name": "temporary_note",
                    "operation": "delete",
                    "value": "0",
                    "scope": "temporary",
                }),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "define"),
                Edge("define", "next", "delete"),
                Edge("delete", "next", "end"),
            ),
        )

        self.assert_graph_valid(graph)
        result = await self.execute_with_diagnostics(graph)

        self.assertEqual(
            result.status, "succeeded",
            f"failed_node={result.failed_node_id} code={result.error_code} trace={result.trace}",
        )
        self.assertNotIn("temporary_note", self.engine.last_variable_snapshot["execution"])


if __name__ == "__main__":
    unittest.main()
