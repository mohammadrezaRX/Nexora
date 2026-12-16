import asyncio
import hashlib
import json
import unittest

from src.engine.models import BotDefinition, Edge, Node
from src.engine.nxb_package import HEADER, decode_nxb
from src.engine.runtime import BotEngine, ExecutionContext
from src.engine.template_customization import (
    TemplateCustomizationError,
    customization_graph_from_nodes,
    schema_from_nodes,
    validate_customization_graph,
)


def customization_graph():
    return {
        "format": "NEXORA",
        "schemaVersion": 1,
        "engineContractVersion": 9,
        "customizationTitle": "تنظیمات پیام خوش‌آمد",
        "customizationDescription": "پیام را با اطلاعات دلخواه مالک ربات تنظیم کن.",
        "entryNodeId": "start",
        "nodes": [
            {"id": "start", "kind": "trigger.message", "config": {}},
            {"id": "name", "kind": "template.form_field", "config": {
                "key": "name", "label": "نام مخاطب", "type": "text",
                "required": True, "description": "", "placeholder": "نام را بنویس",
                "default": "", "min_length": 1, "max_length": 80,
            }},
            {"id": "tone", "kind": "template.form_field", "config": {
                "key": "tone", "label": "لحن پیام", "type": "select",
                "required": True, "description": "", "placeholder": "",
                "default": "formal", "options": [
                    {"value": "formal", "label": "رسمی"},
                    {"value": "casual", "label": "دوستانه"},
                ],
            }},
            {"id": "prefix", "kind": "data.set_variable", "config": {
                "name": "greeting_prefix", "scope": "temporary",
                "value_type": "text", "value": "سلام",
            }},
            {"id": "tone_condition", "kind": "logic.condition", "config": {
                "condition_type": "variable", "variable": "form.tone",
                "operator": "eq", "value": "formal",
            }},
            {"id": "formal_output", "kind": "template.output", "config": {
                "key": "welcome_message",
                "value": "{{greeting_prefix}} جناب {{form.name}}، خوش آمدید.",
            }},
            {"id": "casual_output", "kind": "template.output", "config": {
                "key": "welcome_message",
                "value": "سلام {{form.name}}! خوش اومدی.",
            }},
        ],
        "edges": [
            {"from": "start", "output": "next", "to": "name"},
            {"from": "name", "output": "next", "to": "tone"},
            {"from": "tone", "output": "next", "to": "prefix"},
            {"from": "prefix", "output": "next", "to": "tone_condition"},
            {"from": "tone_condition", "output": "true", "to": "formal_output"},
            {"from": "tone_condition", "output": "false", "to": "casual_output"},
        ],
        "layout": [],
    }


def make_package(document):
    payload = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return HEADER.pack(b"NXB1", 1, len(payload), digest) + payload


class Sender:
    def __init__(self):
        self.messages = []

    async def send_text(self, bot_id, chat_id, text):
        self.messages.append((bot_id, chat_id, text))
        return f"message-{len(self.messages)}"


class Settings:
    def __init__(self, values):
        self.values = values

    def load_values(self, bot_id, schema):
        return dict(self.values)


class TemplateCustomizationWorkflowTests(unittest.TestCase):
    def test_graph_schema_is_extracted_from_form_field_nodes(self):
        nested = customization_graph()
        validated = validate_customization_graph(nested)
        self.assertEqual(validated["entryNodeId"], "start")

        declaration = Node(
            "customization", "template.customization", {"graph": nested}
        )
        schema = schema_from_nodes((declaration,))
        self.assertEqual(schema["title"], "تنظیمات پیام خوش‌آمد")
        self.assertEqual([field["key"] for field in schema["fields"]], ["name", "tone"])
        self.assertEqual(schema["fields"][1]["default"], "formal")
        self.assertEqual(customization_graph_from_nodes((declaration,))["nodes"][-1]["kind"],
                         "template.output")

    def test_workflow_evaluates_form_conditions_and_local_variables(self):
        async def run():
            sender = Sender()
            engine = BotEngine(sender)
            context = ExecutionContext(
                bot_id="bot-1",
                chat_id="chat-1",
                message_text="",
                variables={"main_only": "keep"},
                form_variables={"name": "Ada", "tone": "formal"},
            )
            await engine._execute_template_workflow(customization_graph(), context)
            self.assertEqual(
                context.template_variables["welcome_message"],
                "سلام جناب Ada، خوش آمدید.",
            )
            self.assertEqual(context.variables, {"main_only": "keep"})
            self.assertEqual(context.form_variables, {})
            self.assertEqual(sender.messages, [])

        asyncio.run(run())

    def test_workflow_uses_alternate_branch_for_casual_tone(self):
        async def run():
            engine = BotEngine(Sender())
            context = ExecutionContext(
                bot_id="bot-1",
                chat_id="chat-1",
                message_text="",
                form_variables={"name": "Ada", "tone": "casual"},
            )
            await engine._execute_template_workflow(customization_graph(), context)
            self.assertEqual(
                context.template_variables["welcome_message"],
                "سلام Ada! خوش اومدی.",
            )

        asyncio.run(run())

    def test_full_bot_execution_renders_customization_output_in_main_graph(self):
        async def run():
            nested = customization_graph()
            definition = BotDefinition(
                bot_id="bot-1",
                version=1,
                entry_node_id="start",
                nodes=(
                    Node("start", "trigger.message"),
                    Node("welcome", "message.send_text", {
                        "text": "{{template.welcome_message}}"
                    }),
                    Node("end", "flow.end"),
                    Node("customization", "template.customization", {"graph": nested}),
                ),
                edges=(
                    Edge("start", "next", "welcome"),
                    Edge("welcome", "next", "end"),
                ),
            )
            sender = Sender()
            engine = BotEngine(
                sender,
                template_settings_store=Settings({"name": "Ada", "tone": "formal"}),
            )
            result = await engine.execute(
                definition, chat_id="chat-1", message_text=""
            )
            self.assertEqual(result.status, "succeeded", result)
            self.assertEqual(
                [item[2] for item in sender.messages],
                ["سلام جناب Ada، خوش آمدید."],
            )

        asyncio.run(run())

    def test_nxb_manifest_imports_nested_customization_as_internal_container(self):
        document = {
            "format": "NEXORA",
            "schemaVersion": 1,
            "engineContractVersion": 9,
            "entryNodeId": "start",
            "nodes": [
                {"id": "start", "kind": "trigger.message", "config": {}},
                {"id": "welcome", "kind": "message.send_text",
                 "config": {"text": "{{template.welcome_message}}"}},
                {"id": "end", "kind": "flow.end", "config": {}},
            ],
            "edges": [
                {"from": "start", "output": "next", "to": "welcome"},
                {"from": "welcome", "output": "next", "to": "end"},
            ],
            "templateCustomization": customization_graph(),
            "layout": [],
        }
        definition = decode_nxb(make_package(document))
        nested = customization_graph_from_nodes(definition.nodes)
        self.assertIsNotNone(nested)
        self.assertTrue(any(
            node.kind == "template.customization" for node in definition.nodes
        ))

    def test_side_effectful_blocks_are_rejected_from_inner_graph(self):
        graph = customization_graph()
        graph["nodes"].append({
            "id": "send", "kind": "message.send_text", "config": {"text": "unsafe"}
        })
        with self.assertRaises(TemplateCustomizationError):
            validate_customization_graph(graph)

    def test_cycles_and_disconnected_nodes_are_rejected(self):
        cyclic = customization_graph()
        cyclic["edges"].append({
            "from": "formal_output", "output": "next", "to": "tone"
        })
        with self.assertRaises(TemplateCustomizationError):
            validate_customization_graph(cyclic)

        disconnected = customization_graph()
        disconnected["nodes"].append({
            "id": "unused", "kind": "flow.end", "config": {}
        })
        with self.assertRaises(TemplateCustomizationError):
            validate_customization_graph(disconnected)

    def test_legacy_flat_schema_manifest_remains_supported(self):
        legacy = {
            "version": 1,
            "title": "قدیمی",
            "fields": [{
                "key": "name", "label": "نام", "type": "text",
                "required": False, "default": "", "min_length": 0, "max_length": 80,
            }],
        }
        declaration = Node("customization", "template.customization", {"schema": legacy})
        schema = schema_from_nodes((declaration,))
        self.assertEqual(schema["title"], "قدیمی")


if __name__ == "__main__":
    unittest.main()
