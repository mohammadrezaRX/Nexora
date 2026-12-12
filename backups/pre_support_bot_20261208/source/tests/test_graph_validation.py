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


if __name__ == "__main__":
    unittest.main()
