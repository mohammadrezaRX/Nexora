import unittest

from src.engine.models import BotDefinition, Edge, Node
from src.engine.registry import build_builtin_registry
from src.engine.validation import GraphValidationError, validate_definition


class GraphValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = build_builtin_registry()

    def valid_graph(self) -> BotDefinition:
        return BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("reply", "message.send_text", {"text": "Hello"}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "reply"),
                Edge("reply", "next", "end"),
            ),
        )

    def test_valid_graph_passes(self) -> None:
        validate_definition(self.valid_graph(), self.registry)

    def test_unknown_block_is_rejected(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(Node("start", "trigger.unknown"),),
            edges=(),
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(definition, self.registry)

    def test_missing_condition_branch_is_rejected(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("check", "logic.condition", {
                    "variable": "text",
                    "operator": "eq",
                    "value": "hello",
                }),
                Node("yes", "flow.end"),
                Node("no", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "check"),
                Edge("check", "true", "yes"),
            ),
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(definition, self.registry)

    def test_cycle_is_rejected(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("reply", "message.send_text", {"text": "Hello"}),
            ),
            edges=(
                Edge("start", "next", "reply"),
                Edge("reply", "next", "start"),
            ),
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(definition, self.registry)

    def test_unsupported_condition_operator_is_rejected_before_publish(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("check", "logic.condition", {
                    "variable": "message_text",
                    "operator": "run_code",
                    "value": "x",
                }),
                Node("yes", "flow.end"),
                Node("no", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "check"),
                Edge("check", "true", "yes"),
                Edge("check", "false", "no"),
            ),
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(definition, self.registry)

    def test_delay_above_five_seconds_is_rejected(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("wait", "flow.delay", {"seconds": 5.01}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "wait"),
                Edge("wait", "next", "end"),
            ),
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(definition, self.registry)

    def test_non_object_node_config_is_rejected(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(Node("start", "trigger.message", []),),
            edges=(),
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(definition, self.registry)


    def test_keypad_graph_passes_validation(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("keypad", "message.send_keypad", {
                    "text": "انتخاب کن",
                    "rows": [["شروع", "راهنما"], ["پشتیبانی"]],
                }),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "keypad"),
                Edge("keypad", "next", "end"),
            ),
        )
        validate_definition(definition, self.registry)

    def test_keypad_button_ids_must_be_unique_and_aligned(self) -> None:
        for button_ids in (
            [["start", "start"], ["support"]],
            [["start"], ["support"]],
        ):
            with self.subTest(button_ids=button_ids):
                definition = BotDefinition(
                    bot_id="bot-1",
                    version=1,
                    entry_node_id="start",
                    nodes=(
                        Node("start", "trigger.message"),
                        Node("keypad", "message.send_keypad", {
                            "text": "select",
                            "rows": [["a", "b"], ["c"]],
                            "button_ids": button_ids,
                        }),
                    ),
                    edges=(Edge("start", "next", "keypad"),),
                )
                with self.assertRaises(GraphValidationError):
                    validate_definition(definition, self.registry)

    def test_duplicate_variable_names_are_rejected(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("first", "data.set_variable", {"name": "choice", "value": "a"}),
                Node("second", "data.set_variable", {"name": "choice", "value": "b"}),
                Node("end", "flow.end"),
            ),
            edges=(
                Edge("start", "next", "first"),
                Edge("first", "next", "second"),
                Edge("second", "next", "end"),
            ),
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(definition, self.registry)

    def test_reserved_button_id_variable_cannot_be_overwritten(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1",
            version=1,
            entry_node_id="start",
            nodes=(
                Node("start", "trigger.message"),
                Node("set", "data.set_variable", {"name": "button_id", "value": "fake"}),
                Node("end", "flow.end"),
            ),
            edges=(Edge("start", "next", "set"), Edge("set", "next", "end")),
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(definition, self.registry)

    def test_keypad_rejects_empty_or_oversized_rows(self) -> None:
        for rows in ([], [[""]], [["a", "b", "c", "d", "e"]], [["x" * 65]]):
            with self.subTest(rows=rows):
                definition = BotDefinition(
                    bot_id="bot-1",
                    version=1,
                    entry_node_id="start",
                    nodes=(
                        Node("start", "trigger.message"),
                        Node("keypad", "message.send_keypad", {
                            "text": "select", "rows": rows,
                        }),
                    ),
                    edges=(Edge("start", "next", "keypad"),),
                )
                with self.assertRaises(GraphValidationError):
                    validate_definition(definition, self.registry)


    def test_permanent_conversation_ttl_is_valid(self) -> None:
        definition = BotDefinition(
            bot_id="bot-1", version=1, entry_node_id="start",
            nodes=(Node("start", "trigger.message"),
                   Node("save", "data.set_conversation", {"key": "permanent_note", "value": "keep", "ttl_seconds": -1}),
                   Node("end", "flow.end")),
            edges=(Edge("start", "next", "save"), Edge("save", "next", "end")),
        )
        validate_definition(definition, self.registry)


if __name__ == "__main__":
    unittest.main()
