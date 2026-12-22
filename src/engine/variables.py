"""Central variable and value-type schema shared by graph validation and Preview.

This is an internal engine contract. Creator-facing editing remains entirely visual.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Iterable

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TEMPLATE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\}\}")
NUMERIC_TEMPLATE = re.compile(
    r"\{\{\s*((?:(?:user|bot|template)\.)?[A-Za-z_][A-Za-z0-9_]*)\s*\}\}"
)

VARIABLE_TYPES = frozenset({
    "any", "text", "number", "boolean", "file_ref", "file_info", "file_list",
})
VARIABLE_SCOPES = frozenset({"system", "temporary", "conversation", "user", "bot", "template"})
SYSTEM_VARIABLES = {
    "message_text": "any",
    "button_id": "any",
    "chat_id": "any",
    "sender_id": "any",
    "message_id": "any",
    "store_found": "boolean",
    "store_id": "text",
    "store_count": "number",
    "store_page": "number",
    "store_pages": "number",
    "store_total": "number",
}


class VariableSchemaError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class VariableDefinition:
    name: str
    value_type: str
    scope: str
    source_node_id: str
    built_in: bool = False


class VariableRegistry:
    """A graph-local symbol table with scope and type contracts."""

    def __init__(self) -> None:
        self.definitions: dict[str, VariableDefinition] = {}
        self._declarations: set[str] = set()

    @staticmethod
    def _key(name: str, scope: str) -> str:
        value = name.strip()
        if scope == "user":
            return value if value.startswith("user.") else "user." + value
        if scope == "bot":
            return value if value.startswith("bot.") else "bot." + value
        if scope == "template":
            return value if value.startswith("template.") else "template." + value
        return value

    def add(
        self, name: str, value_type: str, scope: str, source_node_id: str,
        *, declaration: bool = False, built_in: bool = False,
    ) -> None:
        if not isinstance(name, str) or not name.strip():
            raise VariableSchemaError(f"{source_node_id}: نام متغیر خالی است.")
        if value_type not in VARIABLE_TYPES:
            raise VariableSchemaError(f"{source_node_id}: نوع متغیر ناشناخته است: {value_type}")
        if scope not in VARIABLE_SCOPES:
            raise VariableSchemaError(f"{source_node_id}: محدوده متغیر ناشناخته است: {scope}")

        key = self._key(name, scope)
        base = (key[5:] if key.startswith("user.") else key[4:] if key.startswith("bot.")
                else key[9:] if key.startswith("template.") else key)
        if not IDENTIFIER.fullmatch(base):
            raise VariableSchemaError(f"{source_node_id}: نام متغیر معتبر نیست: {name}")
        if key in SYSTEM_VARIABLES and not built_in:
            raise VariableSchemaError(f"{source_node_id}: نام متغیر سیستمی قابل استفاده مجدد نیست: {key}")

        previous = self.definitions.get(key)
        if previous is not None:
            if previous.scope != scope and previous.scope != "system" and scope != "system":
                raise VariableSchemaError(
                    f"متغیر «{key}» با دو محدودهٔ متفاوت تعریف شده است."
                )
            if (previous.value_type != value_type
                    and previous.value_type != "any" and value_type != "any"):
                raise VariableSchemaError(
                    f"نوع متغیر «{key}» یکسان نیست: {previous.value_type} و {value_type}."
                )
            if declaration and key in self._declarations:
                raise VariableSchemaError(f"تعریف اولیهٔ متغیر «{key}» تکراری است.")
            if declaration:
                self._declarations.add(key)
            if previous.value_type == "any" and value_type != "any":
                self.definitions[key] = VariableDefinition(
                    key, value_type, scope, source_node_id, built_in
                )
            return

        self.definitions[key] = VariableDefinition(
            key, value_type, scope, source_node_id, built_in
        )
        if declaration:
            self._declarations.add(key)

    @classmethod
    def from_nodes(cls, nodes: Iterable[object]) -> "VariableRegistry":
        registry = cls()
        for name, value_type in SYSTEM_VARIABLES.items():
            registry.add(name, value_type, "system", "system", built_in=True)

        for node in nodes:
            kind = getattr(node, "kind", "")
            config = getattr(node, "config", {}) or {}
            node_id = getattr(node, "node_id", "?")

            if kind == "data.set_variable":
                scope = str(config.get("scope", "temporary"))
                value_type = str(config.get("value_type", "text"))
                registry.add(
                    str(config.get("name", "")), value_type, scope, node_id,
                    declaration=bool(config.get("only_if_unset", True)),
                )
            elif kind == "data.modify_variable":
                # A modifying operation references an existing number; it does not declare one.
                continue
            elif kind == "data.set_conversation":
                registry.add(
                    str(config.get("key", "")), "text", "conversation", node_id,
                    declaration=True,
                )
            elif kind == "input.capture":
                input_type = str(config.get("input_type", "text"))
                value_type = "number" if input_type == "number" else "text"
                registry.add(
                    str(config.get("variable", "")), value_type, "conversation", node_id,
                    declaration=True,
                )
            elif kind in {"time.now", "time.format", "time.diff"}:
                result_name = str(config.get("result_variable", "")).strip()
                value_type = "number" if kind == "time.diff" else "text"
                registry.add(result_name, value_type, "temporary", node_id)
            elif kind == "value.generate":
                result_name = str(config.get("result_variable", "")).strip()
                mode = str(config.get("mode", "uuid"))
                value_type = "number" if mode in {"random_integer", "random_decimal"} else "text"
                registry.add(result_name, value_type, "temporary", node_id)
            elif kind == "group.get_member":
                registry.add(
                    str(config.get("result_variable", "")).strip(), "any", "temporary", node_id,
                )
            elif kind == "group.member_count":
                registry.add(
                    str(config.get("result_variable", "")).strip(), "number", "temporary", node_id,
                )
            elif kind == "group.get_administrators":
                registry.add(
                    str(config.get("result_variable", "")).strip(), "any", "temporary", node_id,
                )
            elif kind == "template.customization":
                from src.engine.template_customization import (
                    validate_schema, customization_graph_from_nodes,
                )
                if "graph" in config:
                    workflow = customization_graph_from_nodes((node,))
                    for item in workflow["nodes"]:
                        if item["kind"] == "template.output":
                            registry.add(
                                item["config"]["key"], "text", "template", node_id,
                                declaration=False,
                            )
                else:
                    # Compatibility for schema-only NXB v8 packages.
                    schema = validate_schema(config.get("schema"))
                    for item in schema["fields"]:
                        kind_to_type = {
                            "text": "text", "textarea": "text", "number": "number",
                            "boolean": "boolean", "select": "text", "multiselect": "any",
                        }
                        registry.add(
                            item["key"], kind_to_type[item["type"]], "template", node_id,
                            declaration=True,
                        )
            elif kind == "data.store":
                # store_found/store_id/store_count are built-in system variables.
                id_name = str(config.get("id_variable", "")).strip()
                if id_name:
                    registry.add(id_name, "text", "temporary", node_id)
                result_name = str(config.get("result_variable", "")).strip()
                if result_name:
                    registry.add(result_name, "any", "temporary", node_id)
                for target in (config.get("field_variables") or {}).values():
                    if isinstance(target, str) and target.strip():
                        registry.add(target, "any", "temporary", node_id)
            elif kind == "file.receive":
                registry.add(
                    str(config.get("variable", "")), "file_ref",
                    str(config.get("scope", "conversation")), node_id,
                )
            elif kind == "file.project":
                registry.add(
                    str(config.get("variable", "")), "file_ref", "bot", node_id,
                )
            elif kind == "file.list":
                registry.add(
                    str(config.get("result_variable", "")), "file_list",
                    str(config.get("scope", "conversation")), node_id,
                )
            elif kind == "file.inspect":
                registry.add(
                    str(config.get("result_variable", "")), "file_info", "temporary", node_id,
                )
            elif kind in {"file.send", "file.exists", "file.delete"}:
                raw_name = str(config.get("file_variable", "")).strip()
                scope = "user" if raw_name.startswith("user.") else (
                    "bot" if raw_name.startswith("bot.") else "conversation"
                )
                registry.add(
                    raw_name, "file_ref", scope, node_id,
                )
            elif kind == "support.ticket_create":
                for name, value_type in (
                    ("ticket_id", "text"), ("ticket_status", "text"),
                    ("ticket_found", "boolean"),
                ):
                    registry.add(name, value_type, "temporary", node_id)
            elif kind == "support.ticket_lookup":
                for name, value_type in (
                    ("ticket_id", "text"), ("ticket_subject", "text"),
                    ("ticket_description", "text"), ("ticket_category", "text"),
                    ("ticket_status", "text"), ("ticket_status_label", "text"),
                    ("ticket_created_at", "text"), ("ticket_updated_at", "text"),
                    ("ticket_history", "text"), ("ticket_found", "boolean"),
                ):
                    registry.add(name, value_type, "temporary", node_id)
            elif kind == "support.ticket_update":
                registry.add("ticket_status", "text", "temporary", node_id)
                registry.add("ticket_status_label", "text", "temporary", node_id)
            elif kind == "support.handoff":
                registry.add("handoff_status", "text", "temporary", node_id)
            elif kind == "data.record":
                # Internal compatibility only; generic records are not a creator-facing
                # foundation and their dynamic values intentionally retain type=any.
                registry.add("record_found", "boolean", "temporary", node_id)
                registry.add("record_id", "text", "temporary", node_id)
                result_name = str(config.get("result_variable", "")).strip()
                if result_name:
                    registry.add(result_name, "any", "temporary", node_id)
                for target in (config.get("field_variables") or {}).values():
                    if isinstance(target, str) and target.strip():
                        registry.add(target, "any", "temporary", node_id)

        return registry

    def get(self, name: str) -> VariableDefinition | None:
        return self.definitions.get(name)

    def require(self, name: str, *, expected: set[str] | None = None) -> VariableDefinition:
        definition = self.get(name)
        if definition is None:
            raise VariableSchemaError(f"متغیر «{name}» تعریف نشده است.")
        if expected and definition.value_type not in expected and definition.value_type != "any":
            expected_text = "، ".join(sorted(expected))
            raise VariableSchemaError(
                f"نوع متغیر «{name}» برابر {definition.value_type} است؛ نوع موردنیاز: {expected_text}."
            )
        return definition

    @staticmethod
    def _compatible(value_type: str, operator: str) -> bool:
        if operator in {"exists", "not_exists", "eq", "ne", "is_empty", "not_empty"}:
            return True
        if value_type == "any":
            return True
        if value_type == "number":
            return operator in {"gt", "gte", "lt", "lte"}
        if value_type == "boolean":
            return operator in {"is_true", "is_false"}
        if value_type == "text":
            return operator in {"contains", "not_contains", "starts_with", "ends_with"}
        return False

    def validate_numeric_operand(self, value: object, node_id: str) -> None:
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise VariableSchemaError(f"{node_id}: مقدار عملیات باید عدد یا متغیر عددی باشد.")
        candidate = str(value).strip()
        match = NUMERIC_TEMPLATE.fullmatch(candidate)
        if match:
            definition = self.get(match.group(1))
            if definition is not None and definition.value_type not in {"number", "any"}:
                raise VariableSchemaError(
                    f"{node_id}: مقدار «{match.group(1)}» عددی نیست."
                )
            return
        if "{{" in candidate or "}}" in candidate:
            raise VariableSchemaError(
                f"{node_id}: مقدار عملیات باید یک عدد ثابت یا یک ارجاع متغیر کامل باشد."
            )
        try:
            number = Decimal(candidate)
        except (InvalidOperation, ValueError):
            raise VariableSchemaError(
                f"{node_id}: مقدار عملیات باید عددی باشد."
            ) from None
        if not number.is_finite():
            raise VariableSchemaError(
                f"{node_id}: مقدار عملیات باید عددی متناهی باشد."
            )

    def validate_condition(self, name: str, operator: str, node_id: str) -> None:
        definition = self.get(name)
        if definition is None:
            if operator in {"exists", "not_exists"}:
                return
            raise VariableSchemaError(f"{node_id}: متغیر شرط «{name}» تعریف نشده است.")
        if not self._compatible(definition.value_type, operator):
            raise VariableSchemaError(
                f"{node_id}: عملگر «{operator}» با نوع {definition.value_type} متغیر «{name}» سازگار نیست."
            )

    def validate_template(self, value: str, node_id: str) -> None:
        # A template can refer to persistent values from an earlier message,
        # graph version, or a file receive operation. The runtime resolves the
        # actual value; this pass only keeps the template syntax centralized.
        for _match in TEMPLATE.finditer(value):
            pass

    def validate_references(self, nodes: Iterable[object]) -> None:
        for node in nodes:
            kind = getattr(node, "kind", "")
            config = getattr(node, "config", {}) or {}
            node_id = getattr(node, "node_id", "?")

            if kind == "logic.condition":
                if config.get("condition_type", "variable") != "permission":
                    self.validate_condition(
                        str(config.get("variable", "")),
                        str(config.get("operator", "")), node_id,
                    )
            elif kind == "flow.while":
                self.validate_condition(
                    str(config.get("variable", "")),
                    str(config.get("operator", "")), node_id,
                )
            elif kind == "data.modify_variable":
                operation = str(config.get("operation", ""))
                definition = self.require(
                    str(config.get("name", "")),
                    expected=None if operation == "delete" else {"number"},
                )
                expected_scope = str(config.get("scope", ""))
                if definition.scope != expected_scope:
                    raise VariableSchemaError(
                        f"{node_id}: محدودهٔ عملیات با محدودهٔ متغیر «{definition.name}» یکسان نیست."
                    )
                if operation != "delete":
                    self.validate_numeric_operand(config.get("value"), node_id)
            elif kind in {"file.send", "file.inspect", "file.exists", "file.delete"}:
                self.require(str(config.get("file_variable", "")), expected={"file_ref"})
            elif kind == "support.ticket_create":
                self.require(str(config.get("subject_variable", "")), expected={"text"})
                self.require(str(config.get("description_variable", "")), expected={"text"})

            # Validate explicit variable templates in user-facing text/value fields.
            for field in ("text", "value", "prompt", "invalid_message", "subject", "description"):
                value = config.get(field)
                if isinstance(value, str) and "{{" in value:
                    self.validate_template(value, node_id)

    @staticmethod
    def validate_literal_value(value: object, value_type: str, node_id: str) -> None:
        if not isinstance(value, str) or "{{" in value:
            return
        if value_type == "number":
            try:
                number = Decimal(value.strip())
            except (InvalidOperation, ValueError):
                raise VariableSchemaError(f"{node_id}: مقدار متغیر عددی معتبر نیست.") from None
            if not number.is_finite():
                raise VariableSchemaError(f"{node_id}: مقدار متغیر عددی باید متناهی باشد.")
        elif value_type == "boolean" and value.strip().lower() not in {"true", "false", "1", "0"}:
            raise VariableSchemaError(f"{node_id}: مقدار منطقی باید true یا false باشد.")
