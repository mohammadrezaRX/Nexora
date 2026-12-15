import asyncio
import unittest

from src.engine.models import BotDefinition, Edge, Node
from src.engine.test_lab import PreviewSessionManager


def simple_definition():
    return BotDefinition(
        bot_id="source_bot",
        version=7,
        entry_node_id="trigger",
        nodes=(
            Node("trigger", "trigger.message", {}),
            Node("reply", "message.send_text", {"text": "Preview response"}),
            Node("end", "flow.end", {}),
        ),
        edges=(
            Edge("trigger", "next", "reply"),
            Edge("reply", "next", "end"),
        ),
    )


class PreviewSessionTests(unittest.TestCase):
    def test_preview_uses_production_engine_and_records_trace(self):
        manager = PreviewSessionManager()
        session = manager.create(simple_definition())

        turn = asyncio.run(session.submit_message("hello"))

        self.assertEqual(turn.result.status, "succeeded")
        self.assertEqual(turn.result.steps, 3)
        self.assertEqual([event.text for event in turn.output_events], ["Preview response"])
        self.assertEqual(
            [step.node_id for step in turn.result.trace],
            ["trigger", "reply", "end"],
        )
        self.assertTrue(session.definition.bot_id.startswith("preview_"))

    def test_sessions_have_independent_state_and_identities(self):
        manager = PreviewSessionManager()
        first = manager.create(simple_definition())
        second = manager.create(simple_definition())

        self.assertNotEqual(first.session_id, second.session_id)
        self.assertNotEqual(first.definition.bot_id, second.definition.bot_id)
        first.state.set(first.definition.bot_id, first.chat_id, "flag", True)
        self.assertEqual(first.variable_snapshot()["conversation"]["flag"], True)
        self.assertNotIn("flag", second.variable_snapshot()["conversation"])

    def test_preview_structured_store_is_in_memory_and_session_local(self):
        manager = PreviewSessionManager()
        first = manager.create(simple_definition())
        second = manager.create(simple_definition())
        record = first.data_store.create(
            first.definition.bot_id, "user", "user-1", "support_requests",
            {"subject": "Login issue", "status": "open"},
        )
        self.assertIsNotNone(first.data_store.get(
            first.definition.bot_id, "user", "user-1", "support_requests", record["id"]
        ))
        self.assertIsNone(second.data_store.get(
            second.definition.bot_id, "user", "user-1", "support_requests", record["id"]
        ))
        self.assertTrue(hasattr(first.data_store, "_records"))
        self.assertFalse(hasattr(first.data_store, "database_path"))

    def test_reset_clears_messages_trace_and_scoped_state(self):
        manager = PreviewSessionManager()
        session = manager.create(simple_definition())
        asyncio.run(session.submit_message("hello"))
        session.state.set(session.definition.bot_id, session.chat_id, "flag", True)

        asyncio.run(session.reset())

        self.assertEqual(session.events, [])
        self.assertEqual(session.turns, [])
        self.assertEqual(session.variable_snapshot()["conversation"], {})

    def test_keypad_preview_preserves_ids_and_supports_button_round_trip(self):
        definition = BotDefinition(
            bot_id="source_bot", version=5, entry_node_id="trigger",
            nodes=(
                Node("trigger", "trigger.message", {}),
                Node("condition", "logic.condition", {
                    "variable": "button_id", "operator": "eq", "value": "login_action",
                }),
                Node("keypad", "message.send_keypad", {
                    "text": "انتخاب کن",
                    "rows": [["ورود", "راهنما"]],
                    "button_ids": [["login_action", "help_action"]],
                }),
                Node("login", "message.send_text", {"text": "login route"}),
                Node("end", "flow.end", {}),
            ),
            edges=(
                Edge("trigger", "next", "condition"),
                Edge("condition", "true", "login"),
                Edge("condition", "false", "keypad"),
                Edge("keypad", "next", "end"),
                Edge("login", "next", "end"),
            ),
        )
        session = PreviewSessionManager().create(definition)

        async def run_round_trip():
            display_turn = await session.submit_message("شروع")
            click_turn = await session.submit_message("", button_id="login_action")
            return display_turn, click_turn

        display_turn, click_turn = asyncio.run(run_round_trip())

        self.assertEqual(display_turn.result.status, "succeeded")
        self.assertEqual(len(display_turn.output_events), 1)
        keypad = display_turn.output_events[0]
        self.assertEqual(keypad.kind, "keypad")
        self.assertEqual(keypad.rows, (("ورود", "راهنما"),))
        self.assertEqual(keypad.button_ids, (("login_action", "help_action"),))
        self.assertEqual(click_turn.result.status, "succeeded")
        self.assertEqual([event.text for event in click_turn.output_events], ["login route"])

    def test_button_id_is_passed_to_the_same_runtime(self):
        definition = BotDefinition(
            bot_id="source_bot", version=1, entry_node_id="trigger",
            nodes=(
                Node("trigger", "trigger.message", {}),
                Node("condition", "logic.condition", {
                    "variable": "button_id", "operator": "eq", "value": "login"
                }),
                Node("yes", "message.send_text", {"text": "clicked"}),
                Node("no", "message.send_text", {"text": "other"}),
                Node("end", "flow.end", {}),
            ),
            edges=(
                Edge("trigger", "next", "condition"),
                Edge("condition", "true", "yes"),
                Edge("condition", "false", "no"),
                Edge("yes", "next", "end"),
                Edge("no", "next", "end"),
            ),
        )
        session = PreviewSessionManager().create(definition)

        turn = asyncio.run(session.submit_message("", button_id="login"))

        self.assertEqual(turn.result.status, "succeeded")
        self.assertEqual([event.text for event in turn.output_events], ["clicked"])


if __name__ == "__main__":
    unittest.main()
