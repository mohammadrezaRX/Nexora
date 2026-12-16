"""Per-bot owner-supplied settings for NXB customization manifests."""

from __future__ import annotations

import json

from src.engine.template_customization import (
    default_values, normalize_values, schema_hash, validate_schema,
    validate_value,
)
from src.storage.database import managed_connection, transaction


class SQLiteTemplateSettingsStore:
    """Stores owner configuration separately from the immutable NXB graph."""

    def __init__(self, database_path):
        self.database_path = database_path

    def load_values(self, bot_id: str, raw_schema: dict) -> dict:
        schema = validate_schema(raw_schema)
        values = default_values(schema)
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                "SELECT values_json FROM bot_template_settings WHERE bot_id=?",
                (bot_id,),
            ).fetchone()
        if row is None:
            return values
        try:
            stored = json.loads(row["values_json"])
        except (TypeError, json.JSONDecodeError):
            return values
        if not isinstance(stored, dict):
            return values
        allowed = {field["key"]: field for field in schema["fields"]}
        for key, value in stored.items():
            field = allowed.get(key)
            if field is None:
                continue
            try:
                values[key] = validate_value(field, value)
            except ValueError:
                continue
        return values

    def save_values(self, bot_id: str, raw_schema: dict, raw_values: dict) -> dict:
        schema = validate_schema(raw_schema)
        values = normalize_values(schema, raw_values, allow_partial=False)
        encoded = json.dumps(values, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if len(encoded.encode("utf-8")) > 32768:
            raise ValueError("حجم تنظیمات شخصی‌سازی بیش از حد مجاز است.")
        digest = schema_hash(schema)
        with transaction(self.database_path) as connection:
            connection.execute(
                """INSERT INTO bot_template_settings (bot_id, schema_hash, values_json)
                   VALUES (?, ?, ?)
                   ON CONFLICT(bot_id) DO UPDATE SET
                     schema_hash=excluded.schema_hash,
                     values_json=excluded.values_json,
                     updated_at=CURRENT_TIMESTAMP""",
                (bot_id, digest, encoded),
            )
        return values
