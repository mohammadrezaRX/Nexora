import unittest

from src.engine.models import BotDefinition, Edge, Node
from src.engine.registry import build_builtin_registry
from src.engine.validation import GraphValidationError, validate_definition
from src.engine.variables import VariableRegistry, VariableSchemaError


def definition(nodes, edges=()):
    return BotDefinition(
        bot_id="variables-test", version=1, entry_node_id="start",
        nodes=tuple(nodes), edges=tuple(edges),
    )


class VariableRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_builtin_registry()

    def test_boolean_variable_can_feed_boolean_condition(self):
        graph = definition(
            [
                Node("start", "trigger.message"),
                Node("set", "data.set_variable", {
                    "name": "logged_in", "value": "false", "value_type": "boolean",
                    "scope": "user", "only_if_unset": True,
                }),
                Node("check", "logic.condition", {
                    "variable": "user.logged_in", "operator": "is_true", "value": "",
                }),
                Node("yes", "flow.end"),
                Node("no", "flow.end"),
            ],
            [
                Edge("start", "next", "set"), Edge("set", "next", "check"),
                Edge("check", "true", "yes"), Edge("check", "false", "no"),
            ],
        )
        validate_definition(graph, self.registry)

    def test_undefined_condition_variable_is_rejected(self):
        graph = definition(
            [
                Node("start", "trigger.message"),
                Node("check", "logic.condition", {
                    "variable": "not_declared", "operator": "eq", "value": "x",
                }),
                Node("yes", "flow.end"), Node("no", "flow.end"),
            ],
            [
                Edge("start", "next", "check"),
                Edge("check", "true", "yes"), Edge("check", "false", "no"),
            ],
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(graph, self.registry)

    def test_type_incompatible_condition_is_rejected(self):
        graph = definition(
            [
                Node("start", "trigger.message"),
                Node("set", "data.set_variable", {
                    "name": "customer_name", "value": "Sara", "value_type": "text",
                    "scope": "temporary", "only_if_unset": True,
                }),
                Node("check", "logic.condition", {
                    "variable": "customer_name", "operator": "gt", "value": "3",
                }),
                Node("yes", "flow.end"), Node("no", "flow.end"),
            ],
            [
                Edge("start", "next", "set"), Edge("set", "next", "check"),
                Edge("check", "true", "yes"), Edge("check", "false", "no"),
            ],
        )
        with self.assertRaises(GraphValidationError):
            validate_definition(graph, self.registry)

    def test_same_leaf_name_can_exist_in_user_and_bot_scopes(self):
        nodes = [
            Node("user_init", "data.set_variable", {
                "name": "status", "value": "true", "value_type": "boolean",
                "scope": "user", "only_if_unset": True,
            }),
            Node("bot_init", "data.set_variable", {
                "name": "status", "value": "false", "value_type": "boolean",
                "scope": "bot", "only_if_unset": True,
            }),
        ]
        variables = VariableRegistry.from_nodes(nodes)
        self.assertEqual(variables.get("user.status").value_type, "boolean")
        self.assertEqual(variables.get("bot.status").value_type, "boolean")

    def test_duplicate_declaration_in_same_scope_is_rejected(self):
        nodes = [
            Node("first", "data.set_variable", {
                "name": "login", "value": "false", "value_type": "boolean",
                "scope": "user", "only_if_unset": True,
            }),
            Node("second", "data.set_variable", {
                "name": "login", "value": "true", "value_type": "boolean",
                "scope": "user", "only_if_unset": True,
            }),
        ]
        with self.assertRaises(VariableSchemaError):
            VariableRegistry.from_nodes(nodes)

    def test_variable_type_cannot_change_between_assignments(self):
        nodes = [
            Node("first", "data.set_variable", {
                "name": "score", "value": "1", "value_type": "number",
                "scope": "temporary", "only_if_unset": True,
            }),
            Node("second", "data.set_variable", {
                "name": "score", "value": "high", "value_type": "text",
                "scope": "temporary", "only_if_unset": False,
            }),
        ]
        with self.assertRaises(VariableSchemaError):
            VariableRegistry.from_nodes(nodes)

    def test_template_can_reference_a_persisted_variable_not_declared_in_this_graph(self):
        graph = definition(
            [
                Node("start", "trigger.message"),
                Node("reply", "message.send_text", {"text": "سلام {{nickname}}"}),
                Node("end", "flow.end"),
            ],
            [Edge("start", "next", "reply"), Edge("reply", "next", "end")],
        )
        validate_definition(graph, self.registry)

    def test_persisted_user_file_reference_is_typed_without_local_declaration(self):
        graph = definition(
            [
                Node("start", "trigger.message"),
                Node("send", "file.send", {"file_variable": "user.avatar"}),
                Node("ok", "flow.end"), Node("bad", "flow.end"),
            ],
            [
                Edge("start", "next", "send"),
                Edge("send", "sent", "ok"), Edge("send", "failed", "bad"),
            ],
        )
        validate_definition(graph, self.registry)

    def test_exist_check_can_probe_an_uncreated_variable(self):
        graph = definition(
            [
                Node("start", "trigger.message"),
                Node("check", "logic.condition", {
                    "variable": "optional_flag", "operator": "not_exists", "value": "",
                }),
                Node("yes", "flow.end"), Node("no", "flow.end"),
            ],
            [
                Edge("start", "next", "check"),
                Edge("check", "true", "yes"), Edge("check", "false", "no"),
            ],
        )
        validate_definition(graph, self.registry)


if __name__ == "__main__":
    unittest.main()
