"""Declarative, safe owner-facing customization schemas embedded in NXB packages."""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

MAX_FIELDS = 24
MAX_OPTIONS = 20
FIELD_TYPES = frozenset({"text", "textarea", "number", "boolean", "select", "multiselect"})
KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
RESERVED_KEYS = frozenset({
    "message_text", "button_id", "chat_id", "sender_id", "message_id",
    "store_found", "store_id", "store_count",
})


class TemplateCustomizationError(ValueError):
    """Invalid customization manifest or owner-supplied setting."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def validate_schema(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise TemplateCustomizationError("Customization manifest must be an object.")
    if raw.get("version") != 1:
        raise TemplateCustomizationError("Unsupported customization schema version.")
    title = raw.get("title", "تنظیمات ربات")
    description = raw.get("description", "")
    fields = raw.get("fields")
    if not isinstance(title, str) or not title.strip() or len(title) > 80:
        raise TemplateCustomizationError("عنوان فرم شخصی‌سازی معتبر نیست.")
    if not isinstance(description, str) or len(description) > 300:
        raise TemplateCustomizationError("توضیحات فرم شخصی‌سازی معتبر نیست.")
    if not isinstance(fields, list) or not 1 <= len(fields) <= MAX_FIELDS:
        raise TemplateCustomizationError(f"فرم باید بین ۱ تا {MAX_FIELDS} فیلد داشته باشد.")

    clean_fields: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(fields, start=1):
        if not isinstance(item, dict):
            raise TemplateCustomizationError(f"تعریف فیلد {index} معتبر نیست.")
        key = item.get("key")
        label = item.get("label")
        kind = item.get("type")
        required = item.get("required", False)
        field_description = item.get("description", "")
        placeholder = item.get("placeholder", "")
        if not isinstance(key, str) or not KEY_PATTERN.fullmatch(key) or key in RESERVED_KEYS:
            raise TemplateCustomizationError(f"شناسهٔ فیلد {index} معتبر یا مجاز نیست.")
        if key in seen:
            raise TemplateCustomizationError(f"شناسهٔ فیلد تکراری است: {key}")
        seen.add(key)
        if not isinstance(label, str) or not label.strip() or len(label) > 80:
            raise TemplateCustomizationError(f"عنوان فیلد «{key}» معتبر نیست.")
        if kind not in FIELD_TYPES:
            raise TemplateCustomizationError(f"نوع فیلد «{key}» پشتیبانی نمی‌شود.")
        if type(required) is not bool:
            raise TemplateCustomizationError(f"تنظیم اجباری‌بودن فیلد «{key}» معتبر نیست.")
        if not isinstance(field_description, str) or len(field_description) > 200:
            raise TemplateCustomizationError(f"توضیحات فیلد «{key}» بیش از حد طولانی است.")
        if not isinstance(placeholder, str) or len(placeholder) > 120:
            raise TemplateCustomizationError(f"راهنمای فیلد «{key}» معتبر نیست.")

        field: dict[str, Any] = {
            "key": key, "label": label.strip(), "type": kind,
            "required": required, "description": field_description,
            "placeholder": placeholder,
        }
        default = item.get("default")
        if kind in {"text", "textarea"}:
            minimum = item.get("min_length", 0)
            maximum = item.get("max_length", 500 if kind == "textarea" else 160)
            if (isinstance(minimum, bool) or not isinstance(minimum, int)
                    or isinstance(maximum, bool) or not isinstance(maximum, int)
                    or minimum < 0 or maximum < 1 or maximum > 2000 or minimum > maximum):
                raise TemplateCustomizationError(f"محدودهٔ طول فیلد «{key}» معتبر نیست.")
            if default is None:
                default = ""
            if not isinstance(default, str) or len(default) > maximum or len(default) < minimum:
                raise TemplateCustomizationError(f"مقدار پیش‌فرض فیلد «{key}» معتبر نیست.")
            field.update({"min_length": minimum, "max_length": maximum, "default": default})
        elif kind == "number":
            minimum = item.get("min")
            maximum = item.get("max")
            if minimum is not None and not _is_number(minimum):
                raise TemplateCustomizationError(f"حداقل عدد فیلد «{key}» معتبر نیست.")
            if maximum is not None and not _is_number(maximum):
                raise TemplateCustomizationError(f"حداکثر عدد فیلد «{key}» معتبر نیست.")
            if minimum is not None and maximum is not None and minimum > maximum:
                raise TemplateCustomizationError(f"بازهٔ عددی فیلد «{key}» برعکس است.")
            if default is None:
                default = minimum if minimum is not None else 0
            if not _is_number(default):
                raise TemplateCustomizationError(f"مقدار پیش‌فرض عددی فیلد «{key}» معتبر نیست.")
            if minimum is not None and default < minimum or maximum is not None and default > maximum:
                raise TemplateCustomizationError(f"مقدار پیش‌فرض فیلد «{key}» خارج از بازه است.")
            field.update({"min": minimum, "max": maximum, "default": default})
        elif kind == "boolean":
            if default is None:
                default = False
            if type(default) is not bool:
                raise TemplateCustomizationError(f"مقدار پیش‌فرض فیلد «{key}» باید درست یا نادرست باشد.")
            field["default"] = default
        else:
            options = item.get("options")
            if not isinstance(options, list) or not 2 <= len(options) <= MAX_OPTIONS:
                raise TemplateCustomizationError(f"فیلد «{key}» باید بین ۲ تا {MAX_OPTIONS} گزینه داشته باشد.")
            cleaned_options = []
            values: set[str] = set()
            for option in options:
                if not isinstance(option, dict):
                    raise TemplateCustomizationError(f"گزینه‌ای در فیلد «{key}» معتبر نیست.")
                value, option_label = option.get("value"), option.get("label")
                if (not isinstance(value, str) or not value.strip() or len(value) > 80
                        or not isinstance(option_label, str) or not option_label.strip()
                        or len(option_label) > 80 or value in values):
                    raise TemplateCustomizationError(f"گزینه‌ای در فیلد «{key}» تکراری یا نامعتبر است.")
                values.add(value)
                cleaned_options.append({"value": value, "label": option_label})
            if kind == "select":
                if default is None:
                    default = cleaned_options[0]["value"]
                if not isinstance(default, str) or default not in values:
                    raise TemplateCustomizationError(f"مقدار پیش‌فرض انتخاب فیلد «{key}» در گزینه‌ها نیست.")
            else:
                if default is None:
                    default = []
                if (not isinstance(default, list) or len(default) > MAX_OPTIONS
                        or any(not isinstance(value, str) or value not in values for value in default)
                        or len(default) != len(set(default))):
                    raise TemplateCustomizationError(f"مقدار پیش‌فرض فهرست «{key}» معتبر نیست.")
            field.update({"options": cleaned_options, "default": default})
        clean_fields.append(field)

    return {"version": 1, "title": title.strip(), "description": description, "fields": clean_fields}


def schema_from_nodes(nodes) -> dict[str, Any] | None:
    declarations = [node for node in nodes if getattr(node, "kind", "") == "template.customization"]
    if len(declarations) > 1:
        raise TemplateCustomizationError("هر ربات فقط می‌تواند یک بلوک فرم شخصی‌سازی داشته باشد.")
    if not declarations:
        return None
    config = getattr(declarations[0], "config", {}) or {}
    return validate_schema(config.get("schema"))


def schema_hash(schema: dict[str, Any]) -> str:
    normalized = validate_schema(schema)
    encoded = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_value(field: dict[str, Any], value: Any) -> Any:
    kind = field["type"]
    key = field["key"]
    if kind in {"text", "textarea"}:
        if not isinstance(value, str):
            raise TemplateCustomizationError(f"مقدار «{field['label']}» باید متن باشد.")
        if len(value) < field["min_length"] or len(value) > field["max_length"]:
            raise TemplateCustomizationError(
                f"طول «{field['label']}» باید بین {field['min_length']} و {field['max_length']} نویسه باشد."
            )
        return value
    if kind == "number":
        if not _is_number(value):
            raise TemplateCustomizationError(f"مقدار «{field['label']}» باید عدد معتبر باشد.")
        if field["min"] is not None and value < field["min"]:
            raise TemplateCustomizationError(f"مقدار «{field['label']}» از حداقل کمتر است.")
        if field["max"] is not None and value > field["max"]:
            raise TemplateCustomizationError(f"مقدار «{field['label']}» از حداکثر بیشتر است.")
        return int(value) if float(value).is_integer() else float(value)
    if kind == "boolean":
        if type(value) is not bool:
            raise TemplateCustomizationError(f"مقدار «{field['label']}» باید درست یا نادرست باشد.")
        return value
    options = {option["value"] for option in field["options"]}
    if kind == "select":
        if not isinstance(value, str) or value not in options:
            raise TemplateCustomizationError(f"یکی از گزینه‌های معتبر «{field['label']}» را انتخاب کن.")
        return value
    if (not isinstance(value, list) or len(value) > MAX_OPTIONS
            or any(not isinstance(item, str) or item not in options for item in value)
            or len(value) != len(set(value))):
        raise TemplateCustomizationError(f"گزینه‌های انتخاب‌شده برای «{field['label']}» معتبر نیستند.")
    return value


def default_values(schema: dict[str, Any]) -> dict[str, Any]:
    normalized = validate_schema(schema)
    return {field["key"]: field["default"] for field in normalized["fields"]}


def normalize_values(schema: dict[str, Any], raw_values: Any, *, allow_partial: bool = True) -> dict[str, Any]:
    normalized = validate_schema(schema)
    if not isinstance(raw_values, dict):
        raise TemplateCustomizationError("مقادیر شخصی‌سازی باید یک شیء باشند.")
    fields = {field["key"]: field for field in normalized["fields"]}
    if set(raw_values) - set(fields):
        raise TemplateCustomizationError("مقادیر شامل فیلد ناشناخته هستند.")
    result = default_values(normalized)
    for key, value in raw_values.items():
        field = fields[key]
        if value is None and not field["required"]:
            continue
        result[key] = validate_value(field, value)
    if not allow_partial:
        for field in normalized["fields"]:
            value = result[field["key"]]
            empty = value is None or value == "" or value == []
            if field["required"] and empty:
                raise TemplateCustomizationError(f"فیلد «{field['label']}» اجباری است.")
    return result


def parse_owner_input(field: dict[str, Any], raw: str) -> Any:
    value = raw.strip()
    if not value and not field["required"]:
        return field["default"]
    kind = field["type"]
    if kind in {"text", "textarea"}:
        return validate_value(field, raw)
    if kind == "number":
        try:
            number = float(value)
        except ValueError:
            raise TemplateCustomizationError("لطفاً یک عدد معتبر وارد کن.") from None
        if not math.isfinite(number):
            raise TemplateCustomizationError("عدد واردشده معتبر نیست.")
        return validate_value(field, number)
    if kind == "boolean":
        normalized = value.casefold()
        if normalized in {"true", "1", "yes", "y", "بله", "آره", "درست"}:
            return True
        if normalized in {"false", "0", "no", "n", "خیر", "نه", "نادرست"}:
            return False
        raise TemplateCustomizationError("برای این فیلد «بله» یا «خیر» بفرست.")
    options = field["options"]
    by_value = {item["value"].casefold(): item["value"] for item in options}
    by_label = {item["label"].casefold(): item["value"] for item in options}
    if kind == "select":
        selected = by_value.get(value.casefold(), by_label.get(value.casefold()))
        if selected is None:
            labels = "، ".join(item["label"] for item in options)
            raise TemplateCustomizationError(f"یکی از این گزینه‌ها را بفرست: {labels}")
        return selected
    tokens = [part.strip() for part in re.split(r"[,،]", raw) if part.strip()]
    selected = []
    for token in tokens:
        item = by_value.get(token.casefold(), by_label.get(token.casefold()))
        if item is None:
            raise TemplateCustomizationError("یکی از گزینه‌های فهرست معتبر نیست.")
        if item not in selected:
            selected.append(item)
    return validate_value(field, selected)
