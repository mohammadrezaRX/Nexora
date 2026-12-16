import unittest
from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine
from src.engine.validation import GraphValidationError, validate_definition
from src.engine.registry import build_builtin_registry
from src.storage.access_control import InMemoryAccessControlStore

class FakeSender:
    def __init__(self): self.messages = []
    async def send_text(self, bot_id, chat_id, text):
        self.messages.append((bot_id, chat_id, text))
        return f"message-{len(self.messages)}"

def permission_graph(permission="support.reply"):
    return BotDefinition(
        bot_id="bot-a", version=1, entry_node_id="start",
        nodes=(Node("start", "trigger.message"),
               Node("check", "logic.condition", {"condition_type": "permission", "permission": permission}),
               Node("yes", "message.send_text", {"text": "allowed"}),
               Node("no", "message.send_text", {"text": "denied"}),
               Node("end", "flow.end")),
        edges=(Edge("start", "next", "check"), Edge("check", "true", "yes"),
               Edge("check", "false", "no"), Edge("yes", "next", "end"),
               Edge("no", "next", "end")))

class PermissionConditionTests(unittest.IsolatedAsyncioTestCase):
    async def test_permission_condition_uses_role(self):
        store = InMemoryAccessControlStore()
        store.add_account("bot-a", "staff-1")
        store.define_permission("bot-a", "support.reply")
        store.create_role("bot-a", "support_agent")
        store.grant_permission_to_role("bot-a", "support_agent", "support.reply")
        store.assign_role("bot-a", "staff-1", "support_agent")
        sender = FakeSender()
        result = await BotEngine(sender, access_control_store=store).execute(
            permission_graph(), chat_id="chat-1", message_text="hello", sender_id="staff-1")
        self.assertEqual(result.status, "succeeded")
        self.assertEqual([m[2] for m in sender.messages], ["allowed"])

    async def test_permission_check_fails_closed_for_inactive_or_unregistered_users(self):
        store = InMemoryAccessControlStore()
        store.add_account("bot-a", "staff-1")
        store.define_permission("bot-a", "support.reply")
        store.set_account_active("bot-a", "staff-1", False)
        sender = FakeSender()
        result = await BotEngine(sender, access_control_store=store).execute(
            permission_graph(), chat_id="chat-1", message_text="hello", sender_id="staff-1")
        self.assertEqual(result.status, "succeeded")
        self.assertEqual([m[2] for m in sender.messages], ["denied"])

    async def test_owner_has_permission_independently_of_account_grants(self):
        sender = FakeSender()
        result = await BotEngine(sender, owner_user_id="owner-a").execute(
            permission_graph(), chat_id="chat-1", message_text="hello", sender_id="owner-a")
        self.assertEqual(result.status, "succeeded")
        self.assertEqual([m[2] for m in sender.messages], ["allowed"])

    async def test_missing_store_or_sender_denies_access(self):
        for sender_id in (None, "staff-1"):
            sender = FakeSender()
            result = await BotEngine(sender).execute(
                permission_graph(), chat_id="chat-1", message_text="hello", sender_id=sender_id)
            self.assertEqual(result.status, "succeeded")
            self.assertEqual([m[2] for m in sender.messages], ["denied"])

    async def test_permission_condition_validation_and_legacy_conditions(self):
        validate_definition(permission_graph(), build_builtin_registry())
        with self.assertRaises(GraphValidationError):
            validate_definition(permission_graph("Bad Permission"), build_builtin_registry())
        source_graph = permission_graph()
        legacy_nodes = tuple(
            Node(node.node_id, node.kind,
                 {"variable": "message_text", "operator": "eq", "value": "hi"}
                 if node.node_id == "check" else node.config)
            for node in source_graph.nodes
        )
        old_graph = BotDefinition(
            bot_id=source_graph.bot_id, version=source_graph.version,
            entry_node_id=source_graph.entry_node_id,
            nodes=legacy_nodes, edges=source_graph.edges,
        )
        validate_definition(old_graph, build_builtin_registry())

if __name__ == "__main__":
    unittest.main()
