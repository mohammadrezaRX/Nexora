"""Structural and configuration validation for user-authored bot graphs."""

from __future__ import annotations

from collections import defaultdict
import re
from decimal import Decimal, InvalidOperation

from src.engine.models import BotDefinition
from src.engine.template_customization import (
    TemplateCustomizationError, validate_schema, validate_customization_graph,
)
from src.engine.variables import VariableRegistry, VariableSchemaError
from src.engine.registry import (
    BlockRegistry,
    CONDITION_OPERATORS,
    MAX_DELAY_SECONDS,
    MAX_MESSAGE_CHARS,
    UnknownBlockTypeError,
)


class GraphValidationError(ValueError):
    pass


MAX_GRAPH_NODES = 500


def _validate_node_config(node) -> None:
    config = node.config

    if node.kind == "template.customization":
        try:
            if "graph" in config:
                validate_customization_graph(config.get("graph"))
            else:
                validate_schema(config.get("schema"))
        except TemplateCustomizationError as exc:
            raise GraphValidationError(str(exc)) from None

    elif node.kind == "message.send_keypad":
        text = config.get("text")
        rows = config.get("rows")
        button_ids = config.get("button_ids")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_MESSAGE_CHARS:
            raise GraphValidationError(f"Node {node.node_id} has invalid keypad message text.")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 8:
            raise GraphValidationError(f"Node {node.node_id} must define 1 to 8 keypad rows.")
        total = 0
        for row in rows:
            if not isinstance(row, list) or not 1 <= len(row) <= 4:
                raise GraphValidationError(f"Node {node.node_id} has an invalid keypad row.")
            total += len(row)
            if any(not isinstance(button, str) or not button.strip() or len(button) > 64 for button in row):
                raise GraphValidationError(f"Node {node.node_id} has an invalid keypad button.")
        if total > 20:
            raise GraphValidationError(f"Node {node.node_id} exceeds the 20-button keypad limit.")
        if button_ids is not None:
            if not isinstance(button_ids, list) or len(button_ids) != len(rows):
                raise GraphValidationError(f"Node {node.node_id} has invalid keypad button IDs.")
            flat_ids: list[str] = []
            for row, ids in zip(rows, button_ids):
                if not isinstance(ids, list) or len(ids) != len(row):
                    raise GraphValidationError(f"Node {node.node_id} must define one ID per keypad button.")
                flat_ids.extend(ids)
            if any(not isinstance(item, str) or not item.isascii() or not item.isidentifier() or len(item) > 64 for item in flat_ids):
                raise GraphValidationError(f"Node {node.node_id} has an invalid keypad button ID.")
            if len(flat_ids) != len(set(flat_ids)):
                raise GraphValidationError(f"Node {node.node_id} has duplicate keypad button IDs.")

    elif node.kind == "message.send_text":
        text = config.get("text")
        if not isinstance(text, str) or not text.strip():
            raise GraphValidationError(
                f"Node {node.node_id} must have non-empty text."
            )
        if len(text) > MAX_MESSAGE_CHARS:
            raise GraphValidationError(
                f"Node {node.node_id} text exceeds {MAX_MESSAGE_CHARS} characters."
            )

    elif node.kind == "data.set_variable":
        name = config.get("name")
        if (
            not isinstance(name, str) or not name.isidentifier() or len(name) > 64
            or name in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}
        ):
            raise GraphValidationError(
                f"Node {node.node_id} has an invalid or reserved variable name."
            )
        if not isinstance(config.get("value"), (str, int, float, bool)):
            raise GraphValidationError(
                f"Node {node.node_id} variable value must be scalar text or number."
            )
        if config.get("scope", "temporary") not in {"temporary", "conversation", "user", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid variable scope.")
        if config.get("value_type", "text") not in {"text", "number", "boolean"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid variable type.")
        if type(config.get("only_if_unset", False)) is not bool:
            raise GraphValidationError(f"Node {node.node_id} has an invalid initialization setting.")
        ttl_seconds = config.get("ttl_seconds", -1)
        if (
            type(ttl_seconds) is not int
            or (ttl_seconds != -1 and not 1 <= ttl_seconds <= 2_592_000)
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid variable retention period.")

    elif node.kind == "data.modify_variable":
        name = config.get("name")
        scope = config.get("scope")
        operation = config.get("operation")
        value = config.get("value")
        valid_name = (
            isinstance(name, str)
            and (
                name.isidentifier()
                or (name.startswith("user.") and name[5:].isidentifier())
                or (name.startswith("bot.") and name[4:].isidentifier())
            )
            and len(name) <= 64
            and name not in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}
        )
        if not valid_name:
            raise GraphValidationError(f"Node {node.node_id} has an invalid variable target.")
        if scope not in {"temporary", "conversation", "user", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid variable scope.")
        if operation not in {"set", "increment", "decrement", "add", "subtract", "multiply", "divide", "delete"}:
            raise GraphValidationError(f"Node {node.node_id} has an unsupported variable operation.")
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise GraphValidationError(f"Node {node.node_id} operation value must be numeric.")
        if operation == "delete":
            pass
        elif isinstance(value, str) and ("{{" in value or "}}" in value):
            # VariableRegistry performs the strict single-variable-template and type check.
            pass
        elif isinstance(value, float):
            import math
            if not math.isfinite(value):
                raise GraphValidationError(f"Node {node.node_id} operation value must be finite.")
        else:
            try:
                number = Decimal(str(value).strip())
            except (InvalidOperation, ValueError):
                raise GraphValidationError(f"Node {node.node_id} operation value must be numeric.") from None
            if not number.is_finite():
                raise GraphValidationError(f"Node {node.node_id} operation value must be finite.")
        ttl_seconds = config.get("ttl_seconds", -1)
        if (
            type(ttl_seconds) is not int
            or (ttl_seconds != -1 and not 1 <= ttl_seconds <= 2_592_000)
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid variable retention period.")

    elif node.kind == "data.set_conversation":
        key = config.get("key")
        if (
            not isinstance(key, str)
            or not key.isidentifier()
            or len(key) > 64
            or key in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}
        ):
            raise GraphValidationError(
                f"Node {node.node_id} has an invalid or reserved conversation key."
            )
        if not isinstance(config.get("value"), (str, int, float, bool, type(None))):
            raise GraphValidationError(
                f"Node {node.node_id} conversation value must be scalar."
            )
        if isinstance(config.get("value"), float):
            import math
            if not math.isfinite(config["value"]):
                raise GraphValidationError(
                    f"Node {node.node_id} conversation value must be finite."
                )
        ttl = config.get("ttl_seconds")
        if isinstance(ttl, bool) or not isinstance(ttl, int) or not (ttl == -1 or 1 <= ttl <= 2592000):
            raise GraphValidationError(
                f"Node {node.node_id} TTL must be -1 (never expire) or between 1 second and 30 days."
            )

    elif node.kind == "data.delete_conversation":
        if config.get("scope", "conversation") not in {"conversation", "user", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid delete scope.")
        key = config.get("key")
        if (
            not isinstance(key, str)
            or not key.isidentifier()
            or len(key) > 64
            or key in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}
        ):
            raise GraphValidationError(
                f"Node {node.node_id} has an invalid or reserved conversation key."
            )

    elif node.kind == "data.record":
        operation = config.get("operation")
        collection = config.get("collection")
        record_id = config.get("record_id")
        fields = config.get("fields")
        field_variables = config.get("field_variables")
        result_variable = config.get("result_variable")
        if operation not in {"upsert", "get", "update", "delete", "list"}:
            raise GraphValidationError(f"Node {node.node_id} uses an unsupported record operation.")
        if not isinstance(collection, str) or not collection.isascii() or not collection.isidentifier() or len(collection) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid record collection.")
        if not isinstance(record_id, str) or len(record_id) > 128 or (operation != "list" and not record_id.strip()):
            raise GraphValidationError(f"Node {node.node_id} has an invalid record ID.")
        if not isinstance(fields, dict) or len(fields) > 32:
            raise GraphValidationError(f"Node {node.node_id} must define at most 32 record fields.")
        for field_name, field_value in fields.items():
            if not isinstance(field_name, str) or not field_name.isascii() or not field_name.isidentifier() or len(field_name) > 64:
                raise GraphValidationError(f"Node {node.node_id} has an invalid record field name.")
            if not isinstance(field_value, (str, int, float, bool)):
                raise GraphValidationError(f"Node {node.node_id} record fields must be scalar values.")
            if isinstance(field_value, float):
                import math
                if not math.isfinite(field_value):
                    raise GraphValidationError(f"Node {node.node_id} record fields must be finite.")
        if len(__import__("json").dumps(fields, ensure_ascii=False)) > 16384:
            raise GraphValidationError(f"Node {node.node_id} record data exceeds 16 KB.")
        if not isinstance(field_variables, dict) or len(field_variables) > 32:
            raise GraphValidationError(f"Node {node.node_id} has invalid record field mappings.")
        for source_name, target_name in field_variables.items():
            if (not isinstance(source_name, str) or not source_name.isascii()
                    or not source_name.isidentifier() or len(source_name) > 64
                    or not isinstance(target_name, str) or not target_name.isascii()
                    or not target_name.isidentifier() or len(target_name) > 64
                    or target_name in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}):
                raise GraphValidationError(f"Node {node.node_id} has an invalid record field mapping.")
        if result_variable and (
            not isinstance(result_variable, str) or not result_variable.isascii()
            or not result_variable.isidentifier() or len(result_variable) > 64
            or result_variable in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid result variable.")


    elif node.kind == "data.store":
        operation = config.get("operation")
        collection = config.get("collection")
        scope = config.get("scope")
        record_id = config.get("record_id", "")
        fields = config.get("fields")
        if operation not in {"create", "get", "update", "delete", "list"}:
            raise GraphValidationError(f"Node {node.node_id} uses an unsupported data operation.")
        if not isinstance(collection, str) or not collection.isascii() or not collection.isidentifier() or len(collection) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid data collection.")
        if scope not in {"conversation", "user", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid data scope.")
        if not isinstance(record_id, str) or len(record_id) > 128:
            raise GraphValidationError(f"Node {node.node_id} has an invalid data record ID.")
        if operation in {"get", "update", "delete"} and not record_id.strip():
            raise GraphValidationError(f"Node {node.node_id} requires a data record ID.")
        if not isinstance(fields, dict) or len(fields) > 32:
            raise GraphValidationError(f"Node {node.node_id} must define at most 32 data fields.")
        for field_name in fields:
            if not isinstance(field_name, str) or not field_name.isascii() or not field_name.isidentifier() or len(field_name) > 64:
                raise GraphValidationError(f"Node {node.node_id} has an invalid data field name.")
        field_types = config.get("field_types", {})
        if not isinstance(field_types, dict) or len(field_types) > 32:
            raise GraphValidationError(f"Node {node.node_id} has invalid data field types.")
        for field_name, field_type in field_types.items():
            if (not isinstance(field_name, str) or field_name not in fields
                    or not isinstance(field_type, str)
                    or field_type not in {"text", "number", "boolean"}):
                raise GraphValidationError(f"Node {node.node_id} has an unsupported data field type.")
        try:
            encoded_fields = __import__("json").dumps(fields, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError):
            raise GraphValidationError(f"Node {node.node_id} has invalid JSON-compatible data fields.") from None
        if len(encoded_fields.encode("utf-8")) > 16384:
            raise GraphValidationError(f"Node {node.node_id} data fields exceed 16 KB.")
        prefix = config.get("id_prefix", "")
        if not isinstance(prefix, str) or not re.fullmatch(r"[A-Za-z0-9_-]{0,20}", prefix):
            raise GraphValidationError(f"Node {node.node_id} has an invalid data ID prefix.")
        reserved = {
            "message_text", "chat_id", "sender_id", "message_id", "button_id",
            "store_found", "store_id", "store_count", "store_page", "store_pages", "store_total",
        }
        for key in ("id_variable", "result_variable"):
            name = config.get(key, "")
            if name and (
                not isinstance(name, str) or not name.isascii() or not name.isidentifier()
                or len(name) > 64 or name in reserved
            ):
                raise GraphValidationError(f"Node {node.node_id} has an invalid data output variable.")
        mappings = config.get("field_variables", {})
        if not isinstance(mappings, dict) or len(mappings) > 32:
            raise GraphValidationError(f"Node {node.node_id} has invalid data field mappings.")
        for source_name, target_name in mappings.items():
            if (
                not isinstance(source_name, str) or not source_name.isascii() or not source_name.isidentifier()
                or len(source_name) > 64 or not isinstance(target_name, str) or not target_name.isascii()
                or not target_name.isidentifier() or len(target_name) > 64 or target_name in reserved
            ):
                raise GraphValidationError(f"Node {node.node_id} has an invalid data field mapping.")
        items_per_message = config.get("items_per_message", config.get("page_size", config.get("limit", 5)))
        start_page = config.get("start_page", 1)
        if type(items_per_message) is not int or not 1 <= items_per_message <= 100:
            raise GraphValidationError(f"Node {node.node_id} has an invalid number of items per message.")
        if type(start_page) is not int or not 1 <= start_page <= 1000000:
            raise GraphValidationError(f"Node {node.node_id} has an invalid starting page.")
        for key in ("category_field", "filter_field"):
            field_name = config.get(key, "")
            if field_name and (
                not isinstance(field_name, str) or not field_name.isascii()
                or not field_name.isidentifier() or len(field_name) > 64
            ):
                raise GraphValidationError(f"Node {node.node_id} has an invalid data filter field.")
        if config.get("filter_operator", "eq") not in {"eq", "ne", "contains"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid data filter operator.")
        if config.get("sort_by", "updated_at") not in {"created_at", "updated_at", "id"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid data sort field.")
        if config.get("sort_order", "desc") not in {"asc", "desc"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid data sort order.")
        for key in ("display_template", "page_footer", "empty_template"):
            value = config.get(key, "")
            if not isinstance(value, str) or len(value) > 3500:
                raise GraphValidationError(f"Node {node.node_id} has an invalid display template.")
        for key in ("previous_label", "next_label"):
            value = config.get(key, "")
            if not isinstance(value, str) or len(value) > 64:
                raise GraphValidationError(f"Node {node.node_id} has an invalid page navigation label.")
        if "inline_navigation" in config and not isinstance(config["inline_navigation"], bool):
            raise GraphValidationError(f"Node {node.node_id} has an invalid inline navigation setting.")

    elif node.kind in {"time.now", "time.format", "time.diff"}:
        result_name = config.get("result_variable")
        if not isinstance(result_name, str) or not result_name.isidentifier() or len(result_name) > 64 or result_name in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid time result variable.")
        timezone_name = config.get("timezone", "Asia/Tehran")
        calendar = config.get("calendar", "gregorian")
        if not isinstance(timezone_name, str) or not timezone_name or len(timezone_name) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid timezone.")
        if calendar not in {"gregorian", "jalali"}:
            raise GraphValidationError(f"Node {node.node_id} has an unsupported calendar.")
        try:
            from zoneinfo import ZoneInfo
            ZoneInfo(timezone_name)
        except Exception:
            raise GraphValidationError(f"Node {node.node_id} has an unknown timezone.") from None
        if node.kind == "time.format":
            value, pattern = config.get("value"), config.get("format")
            if not isinstance(value, (str, int, float)) or isinstance(value, bool) or not str(value).strip():
                raise GraphValidationError(f"Node {node.node_id} has an invalid date/time input.")
            if not isinstance(pattern, str) or not pattern or len(pattern) > 64:
                raise GraphValidationError(f"Node {node.node_id} has an invalid date format.")
        elif node.kind == "time.diff":
            for key in ("start", "end"):
                value = config.get(key)
                if not isinstance(value, (str, int, float)) or isinstance(value, bool) or not str(value).strip():
                    raise GraphValidationError(f"Node {node.node_id} has an invalid {key} date/time.")
            if config.get("unit") not in {"seconds", "minutes", "hours", "days"}:
                raise GraphValidationError(f"Node {node.node_id} has an invalid time-difference unit.")

    elif node.kind == "value.generate":
        result_name = config.get("result_variable")
        if not isinstance(result_name, str) or not result_name.isidentifier() or len(result_name) > 64 or result_name in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid generated-value variable.")
        mode = config.get("mode")
        if mode == "uuid":
            prefix = config.get("prefix", "")
            if not isinstance(prefix, str) or not re.fullmatch(r"[A-Za-z0-9_-]{0,20}", prefix):
                raise GraphValidationError(f"Node {node.node_id} has an invalid ID prefix.")
        elif mode == "random_integer":
            minimum, maximum = config.get("minimum"), config.get("maximum")
            if (isinstance(minimum, bool) or not isinstance(minimum, int)
                    or isinstance(maximum, bool) or not isinstance(maximum, int)
                    or maximum < minimum or maximum - minimum > 10**15):
                raise GraphValidationError(f"Node {node.node_id} has an invalid integer range.")
        elif mode == "random_decimal":
            try:
                minimum = Decimal(str(config.get("minimum")))
                maximum = Decimal(str(config.get("maximum")))
            except (InvalidOperation, ValueError):
                raise GraphValidationError(f"Node {node.node_id} has an invalid decimal range.") from None
            places = config.get("decimal_places", 2)
            if (not minimum.is_finite() or not maximum.is_finite() or maximum < minimum
                    or isinstance(places, bool) or not isinstance(places, int) or not 0 <= places <= 8):
                raise GraphValidationError(f"Node {node.node_id} has an invalid decimal range or precision.")
        else:
            raise GraphValidationError(f"Node {node.node_id} uses an unsupported value-generation mode.")

    elif node.kind == "data.store":
        operation = config.get("operation")
        collection = config.get("collection")
        scope = config.get("scope")
        fields = config.get("fields")
        if operation not in {"create", "get", "update", "delete", "list"}:
            raise GraphValidationError(f"Node {node.node_id} uses an unsupported data-store operation.")
        if not isinstance(collection, str) or not collection.isascii() or not collection.isidentifier() or len(collection) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid collection name.")
        if scope not in {"conversation", "user", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid data-store scope.")
        record_id = config.get("record_id", "")
        if not isinstance(record_id, str) or len(record_id) > 128 or (operation not in {"create", "list"} and not record_id.strip()):
            raise GraphValidationError(f"Node {node.node_id} has an invalid record ID.")
        if not isinstance(fields, dict) or len(fields) > 32:
            raise GraphValidationError(f"Node {node.node_id} must define an object with at most 32 fields.")
        try:
            import json
            encoded = json.dumps(fields, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError):
            raise GraphValidationError(f"Node {node.node_id} data fields are not JSON-compatible.") from None
        if len(encoded.encode("utf-8")) > 16_384:
            raise GraphValidationError(f"Node {node.node_id} data exceeds 16 KB.")
        def valid_field_tree(value, depth=0):
            if depth > 6:
                return False
            if value is None or isinstance(value, (str, bool, int)):
                return True
            if isinstance(value, float):
                import math
                return math.isfinite(value)
            if isinstance(value, list):
                return len(value) <= 128 and all(valid_field_tree(item, depth + 1) for item in value)
            if isinstance(value, dict):
                return len(value) <= 32 and all(
                    isinstance(key, str) and key.isascii() and key.isidentifier() and len(key) <= 64
                    and valid_field_tree(item, depth + 1) for key, item in value.items()
                )
            return False
        if not valid_field_tree(fields):
            raise GraphValidationError(f"Node {node.node_id} contains an invalid nested field.")
        id_prefix = config.get("id_prefix", "")
        if not isinstance(id_prefix, str) or not re.fullmatch(r"[A-Za-z0-9_-]{0,20}", id_prefix):
            raise GraphValidationError(f"Node {node.node_id} has an invalid generated-ID prefix.")
        for key in ("id_variable", "result_variable"):
            name = config.get(key, "")
            if name and (not isinstance(name, str) or not name.isidentifier() or len(name) > 64 or name in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}):
                raise GraphValidationError(f"Node {node.node_id} has an invalid {key}.")
        field_variables = config.get("field_variables", {})
        if not isinstance(field_variables, dict) or len(field_variables) > 32:
            raise GraphValidationError(f"Node {node.node_id} has invalid field mappings.")
        for source_name, target_name in field_variables.items():
            if (not isinstance(source_name, str) or not source_name.isascii() or not source_name.isidentifier()
                    or not isinstance(target_name, str) or not target_name.isascii()
                    or not target_name.isidentifier() or len(target_name) > 64 or target_name in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}):
                raise GraphValidationError(f"Node {node.node_id} has an invalid field mapping.")
        limit = config.get("limit", 50)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise GraphValidationError(f"Node {node.node_id} list limit must be between 1 and 100.")

    elif node.kind == "logic.condition":
        condition_type = config.get("condition_type", "variable")
        if condition_type == "permission":
            permission = config.get("permission")
            if (
                not isinstance(permission, str)
                or len(permission) > 128
                or re.fullmatch(r"[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*", permission) is None
            ):
                raise GraphValidationError(
                    f"Node {node.node_id} has an invalid permission key."
                )
        elif condition_type == "variable":
            variable = config.get("variable")
            operator = config.get("operator")
            if not isinstance(variable, str) or not variable:
                raise GraphValidationError(
                    f"Node {node.node_id} must name a variable to compare."
                )
            if not isinstance(operator, str) or operator not in CONDITION_OPERATORS:
                raise GraphValidationError(
                    f"Node {node.node_id} uses an unsupported condition operator."
                )
            if not isinstance(config.get("value"), (str, int, float, bool)):
                raise GraphValidationError(
                    f"Node {node.node_id} comparison value must be scalar."
                )
        else:
            raise GraphValidationError(
                f"Node {node.node_id} uses an unsupported condition type."
            )

    elif node.kind == "flow.delay":
        try:
            seconds = Decimal(str(config.get("seconds")))
        except (InvalidOperation, ValueError):
            raise GraphValidationError(
                f"Node {node.node_id} delay must be a number."
            ) from None
        if not seconds.is_finite() or seconds < 0 or seconds > Decimal(str(MAX_DELAY_SECONDS)):
            raise GraphValidationError(
                f"Node {node.node_id} delay must be between 0 and {MAX_DELAY_SECONDS} seconds."
            )

    elif node.kind == "input.capture":
        variable = config.get("variable")
        prompt = config.get("prompt")
        invalid_message = config.get("invalid_message")
        input_type = config.get("input_type")
        send_prompt = config.get("send_prompt", True)
        ttl = config.get("ttl_seconds")
        minimum = config.get("min_length")
        maximum = config.get("max_length")
        if (
            not isinstance(variable, str) or not variable.isidentifier()
            or len(variable) > 64
            or variable in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid input variable.")
        if type(send_prompt) is not bool:
            raise GraphValidationError(f"Node {node.node_id} has an invalid prompt setting.")
        if not isinstance(prompt, str) or (send_prompt and not prompt.strip()) or len(prompt) > 2000:
            raise GraphValidationError(f"Node {node.node_id} has an invalid input prompt.")
        if not isinstance(invalid_message, str) or not invalid_message.strip() or len(invalid_message) > 500:
            raise GraphValidationError(f"Node {node.node_id} has an invalid validation message.")
        if input_type not in {"text", "number", "choice"}:
            raise GraphValidationError(f"Node {node.node_id} uses an unsupported input type.")
        attempts = config.get("max_attempts", 1)
        if isinstance(attempts, bool) or not isinstance(attempts, int) or not 1 <= attempts <= 10:
            raise GraphValidationError(f"Node {node.node_id} max attempts must be between 1 and 10.")
        input_source = config.get("input_source", "text")
        if input_source not in {"text", "button_id"}:
            raise GraphValidationError(f"Node {node.node_id} uses an unsupported input source.")
        if isinstance(ttl, bool) or not isinstance(ttl, int) or (ttl != -1 and not 60 <= ttl <= 2592000):
            raise GraphValidationError(f"Node {node.node_id} input TTL must be between 60 seconds and 30 days.")
        if (
            isinstance(minimum, bool) or not isinstance(minimum, int)
            or isinstance(maximum, bool) or not isinstance(maximum, int)
            or not 0 <= minimum <= maximum <= 4096
        ):
            raise GraphValidationError(f"Node {node.node_id} has invalid input length limits.")
        if input_type == "choice":
            choices = config.get("choices")
            if (
                not isinstance(choices, list) or not 2 <= len(choices) <= 12
                or any(not isinstance(item, str) or not item.strip() or len(item) > 60 for item in choices)
                or len(set(choices)) != len(choices)
            ):
                raise GraphValidationError(f"Node {node.node_id} must define 2 to 12 unique text choices.")
        if input_type == "number":
            for key in ("minimum_value", "maximum_value"):
                raw = config.get(key)
                if raw is not None:
                    try:
                        number = Decimal(str(raw))
                    except (InvalidOperation, ValueError):
                        raise GraphValidationError(f"Node {node.node_id} has an invalid numeric bound.") from None
                    if not number.is_finite():
                        raise GraphValidationError(f"Node {node.node_id} has a non-finite numeric bound.")

    elif node.kind == "support.ticket_create":
        for key in ("subject_variable", "description_variable"):
            name = config.get(key)
            if (
                not isinstance(name, str) or not name.isidentifier()
                or len(name) > 64
                or name in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}
            ):
                raise GraphValidationError(f"Node {node.node_id} has an invalid {key}.")
        category_variable = config.get("category_variable")
        if category_variable is not None and (
            not isinstance(category_variable, str) or not category_variable.isidentifier()
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid category variable.")

    elif node.kind in {"support.ticket_lookup", "support.ticket_update"}:
        name = config.get("ticket_id_variable")
        if (
            not isinstance(name, str) or not name.isidentifier()
            or len(name) > 64
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid ticket ID variable.")
        if node.kind == "support.ticket_update":
            if config.get("status") not in {"open", "waiting_operator", "in_progress", "resolved", "closed"}:
                raise GraphValidationError(f"Node {node.node_id} has an unsupported ticket status.")

    elif node.kind == "support.handoff":
        operator_chat_id = config.get("operator_chat_id")
        operator_sender_id = config.get("operator_sender_id")
        parsed_operator_ids = (
            [item.strip() for item in re.split(r"[,،;\r\n]+", operator_sender_id) if item.strip()]
            if isinstance(operator_sender_id, str) else []
        )
        invalid_operator_ids = (
            not parsed_operator_ids
            or len(parsed_operator_ids) > 20
            or any(len(item) > 128 for item in parsed_operator_ids)
            or len(set(parsed_operator_ids)) != len(parsed_operator_ids)
        ) if isinstance(operator_sender_id, str) and operator_sender_id.strip() else False
        if (
            not isinstance(operator_chat_id, str) or len(operator_chat_id) > 128
            or not isinstance(operator_sender_id, str) or len(operator_sender_id) > 2600
            or bool(operator_chat_id.strip()) != bool(operator_sender_id.strip())
            or invalid_operator_ids
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid operator destination or authorized sender list.")


    elif node.kind == "group.moderate_message":
        for key in ("link_filter", "keyword_filter", "exempt_admins", "log_activity", "allow_member_lookup", "allow_admin_list", "allow_member_count", "allow_ban", "allow_unban", "allow_delete"):
            if not isinstance(config.get(key, key in {"exempt_admins", "log_activity"}), bool):
                raise GraphValidationError(f"Node {node.node_id} has invalid {key} setting.")
        for key, maximum in (("slow_mode_seconds", 3600), ("flood_window_seconds", 120),
                             ("flood_max_messages", 100), ("duplicate_window_seconds", 3600),
                             ("max_repeats", 100), ("warning_limit", 100), ("report_retention_days", 365)):
            value = config.get(key, 5 if key == "flood_max_messages" else 3 if key == "max_repeats" else 30 if key == "report_retention_days" else 0)
            minimum = 2 if key == "flood_max_messages" else 1 if key in {"max_repeats", "report_retention_days"} else 0
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise GraphValidationError(f"Node {node.node_id} has invalid {key} setting.")
        keywords = config.get("keywords", "")
        if not isinstance(keywords, str) or len(keywords) > 8000:
            raise GraphValidationError(f"Node {node.node_id} has invalid keyword list.")
        warning_text = config.get("warning_text", "")
        if not isinstance(warning_text, str) or len(warning_text) > MAX_MESSAGE_CHARS:
            raise GraphValidationError(f"Node {node.node_id} has invalid warning text.")
        if config.get("warning_action", "warn") not in {"warn", "ban"}:
            raise GraphValidationError(f"Node {node.node_id} has invalid warning action.")

    elif node.kind == "group.slow_mode":
        seconds = config.get("seconds")
        if isinstance(seconds, bool) or not isinstance(seconds, int) or not 1 <= seconds <= 3600:
            raise GraphValidationError(f"Node {node.node_id} has an invalid slow-mode duration.")
        if not isinstance(config.get("exempt_admins", True), bool):
            raise GraphValidationError(f"Node {node.node_id} has an invalid admin exemption setting.")

    elif node.kind == "group.check_admin":
        user_id = config.get("user_id")
        if user_id is not None and (
            not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 256
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid group-admin user ID.")

    elif node.kind == "group.delete_message":
        message_id = config.get("message_id")
        if message_id is not None and (
            not isinstance(message_id, str) or not message_id.strip() or len(message_id) > 256
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid message ID.")

    elif node.kind in {"group.ban_member", "group.unban_member"}:
        user_id = config.get("user_id")
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 256:
            raise GraphValidationError(f"Node {node.node_id} has an invalid group member ID.")

    elif node.kind == "group.get_member":
        user_id = config.get("user_id")
        result_variable = config.get("result_variable")
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 256:
            raise GraphValidationError(f"Node {node.node_id} has an invalid group member ID.")
        if (
            not isinstance(result_variable, str) or not result_variable.isidentifier()
            or len(result_variable) > 64
            or result_variable in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid result variable.")

    elif node.kind in {"group.member_count", "group.get_administrators"}:
        result_variable = config.get("result_variable")
        if (
            not isinstance(result_variable, str) or not result_variable.isidentifier()
            or len(result_variable) > 64
            or result_variable in {"message_text", "chat_id", "sender_id", "message_id", "button_id"}
        ):
            raise GraphValidationError(f"Node {node.node_id} has an invalid result variable.")

    elif node.kind == "flow.repeat":
        iterations = config.get("iterations")
        if isinstance(iterations, bool) or not isinstance(iterations, int) or not 1 <= iterations <= 100:
            raise GraphValidationError(f"Node {node.node_id} repeat count must be between 1 and 100.")

    elif node.kind == "flow.while":
        variable = config.get("variable")
        operator = config.get("operator")
        maximum = config.get("max_iterations")
        if not isinstance(variable, str) or not variable or not isinstance(operator, str) or operator not in CONDITION_OPERATORS:
            raise GraphValidationError(f"Node {node.node_id} has an invalid loop condition.")
        if isinstance(maximum, bool) or not isinstance(maximum, int) or not 1 <= maximum <= 100:
            raise GraphValidationError(f"Node {node.node_id} loop safety limit must be between 1 and 100.")
        if not isinstance(config.get("value"), (str, int, float, bool)):
            raise GraphValidationError(f"Node {node.node_id} has an invalid loop comparison value.")

    elif node.kind == "flow.once":
        if config.get("scope") not in {"user", "conversation", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} once scope must be user or conversation.")
        interval = config.get("interval_seconds")
        if isinstance(interval, bool) or not isinstance(interval, int) or not 0 <= interval <= 2592000:
            raise GraphValidationError(f"Node {node.node_id} interval must be between zero and 30 days.")

    elif node.kind == "file.project":
        asset_id = config.get("asset_id")
        variable = config.get("variable")
        if not isinstance(asset_id, str) or not re.fullmatch(r"[a-f0-9]{64}", asset_id):
            raise GraphValidationError(f"Node {node.node_id} has an invalid project asset ID.")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid project file variable.")

    elif node.kind == "file.send":
        variable = config.get("file_variable")
        valid = (
            isinstance(variable, str) and len(variable) <= 64
            and (variable.isidentifier()
                 or (variable.startswith("user.") and variable[5:].isidentifier())
                 or (variable.startswith("bot.") and variable[4:].isidentifier()))
        )
        if not valid:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file variable.")

    elif node.kind == "file.receive":
        variable = config.get("variable")
        scope = config.get("scope")
        maximum = config.get("max_bytes")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file variable.")
        if scope not in {"user", "conversation", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file scope.")
        if isinstance(maximum, bool) or not isinstance(maximum, int) or not 1 <= maximum <= 3145728:
            raise GraphValidationError(f"Node {node.node_id} file size limit must be at most 3 MiB.")

    elif node.kind in {"file.inspect", "file.exists", "file.delete"}:
        variable = config.get("file_variable")
        valid = (
            isinstance(variable, str) and len(variable) <= 64
            and (variable.isidentifier()
                 or (variable.startswith("user.") and variable[5:].isidentifier())
                 or (variable.startswith("bot.") and variable[4:].isidentifier()))
        )
        if not valid:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file reference variable.")
        if node.kind == "file.inspect":
            result = config.get("result_variable")
            if not isinstance(result, str) or not result.isidentifier() or len(result) > 64:
                raise GraphValidationError(f"Node {node.node_id} has an invalid file metadata variable.")

    elif node.kind == "file.list":
        if config.get("scope") not in {"user", "conversation", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file listing scope.")
        result = config.get("result_variable")
        if not isinstance(result, str) or not result.isidentifier() or len(result) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file list variable.")


def validate_definition(
    definition: BotDefinition,
    registry: BlockRegistry,
    *,
    require_all_reachable: bool = True,
) -> None:
    if not definition.bot_id:
        raise GraphValidationError("Bot ID cannot be empty.")
    if definition.version < 1:
        raise GraphValidationError("Definition version must be positive.")
    if not definition.nodes:
        raise GraphValidationError("A bot graph must contain at least one node.")
    if len(definition.nodes) > MAX_GRAPH_NODES:
        raise GraphValidationError(f"Graph exceeds the {MAX_GRAPH_NODES}-node limit.")

    nodes = {}
    for node in definition.nodes:
        if not node.node_id:
            raise GraphValidationError("Node ID cannot be empty.")
        if node.node_id in nodes:
            raise GraphValidationError(f"Duplicate node ID: {node.node_id}")
        nodes[node.node_id] = node

    if definition.entry_node_id not in nodes:
        raise GraphValidationError("Entry node does not exist.")

    try:
        entry_spec = registry.get(nodes[definition.entry_node_id].kind)
    except UnknownBlockTypeError as exc:
        raise GraphValidationError(str(exc)) from None
    if not entry_spec.kind.startswith("trigger."):
        raise GraphValidationError("Entry node must be a trigger block.")

    adjacency: dict[str, list[str]] = defaultdict(list)
    connected_outputs: dict[str, set[str]] = defaultdict(set)

    for node in definition.nodes:
        if not isinstance(node.config, dict):
            raise GraphValidationError(
                f"Node {node.node_id} config must be an object."
            )
        try:
            spec = registry.get(node.kind)
        except UnknownBlockTypeError as exc:
            raise GraphValidationError(str(exc)) from None

        missing_config = spec.required_config.difference(node.config)
        if missing_config:
            names = ", ".join(sorted(missing_config))
            raise GraphValidationError(
                f"Node {node.node_id} ({node.kind}) is missing config: {names}"
            )
        _validate_node_config(node)

    try:
        variable_registry = VariableRegistry.from_nodes(definition.nodes)
        variable_registry.validate_references(definition.nodes)
        for node in definition.nodes:
            if node.kind == "data.set_variable":
                VariableRegistry.validate_literal_value(
                    node.config.get("value"),
                    str(node.config.get("value_type", "text")),
                    node.node_id,
                )
    except VariableSchemaError as exc:
        raise GraphValidationError(str(exc)) from None

    for edge in definition.edges:
        if edge.source_node_id not in nodes:
            raise GraphValidationError(f"Edge source does not exist: {edge.source_node_id}")
        if edge.target_node_id not in nodes:
            raise GraphValidationError(f"Edge target does not exist: {edge.target_node_id}")

        source = nodes[edge.source_node_id]
        target = nodes[edge.target_node_id]
        if source.kind == "template.customization" or target.kind == "template.customization":
            raise GraphValidationError("Customization declaration blocks cannot be connected to the runtime graph.")
        spec = registry.get(source.kind)
        if edge.output_key not in spec.outputs:
            raise GraphValidationError(
                f"Invalid output '{edge.output_key}' for node {source.node_id}."
            )
        if edge.output_key in connected_outputs[source.node_id]:
            raise GraphValidationError(
                f"Output '{edge.output_key}' is connected more than once on {source.node_id}."
            )

        connected_outputs[source.node_id].add(edge.output_key)
        adjacency[edge.source_node_id].append(edge.target_node_id)

    # Unconnected outputs are valid natural termination points.
    # Only output keys and edge references are validated above.

    if require_all_reachable:
        reachable: set[str] = set()
        pending = [definition.entry_node_id]
        while pending:
            current = pending.pop()
            if current in reachable:
                continue
            reachable.add(current)
            pending.extend(adjacency[current])

        unreachable = {
            node_id for node_id in set(nodes).difference(reachable)
            if nodes[node_id].kind != "template.customization"
        }
        if unreachable:
            names = ", ".join(sorted(unreachable))
            raise GraphValidationError(f"Unreachable nodes: {names}")

    # Cycles are permitted only when the cycle includes an explicit bounded loop node.
    visiting: list[str] = []
    visited: set[str] = set()

    def visit(node_id: str) -> None:
        if node_id in visiting:
            cycle = visiting[visiting.index(node_id):]
            if not any(nodes[item].kind in {"flow.repeat", "flow.while"} for item in cycle):
                raise GraphValidationError("A graph cycle must pass through an explicit bounded loop block.")
            return
        if node_id in visited:
            return
        visiting.append(node_id)
        for target_id in adjacency[node_id]:
            visit(target_id)
        visiting.pop()
        visited.add(node_id)

    visit(definition.entry_node_id)
