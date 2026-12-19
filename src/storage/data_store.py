"""Generic structured data storage, independent of business workflows."""

from __future__ import annotations

import copy
import json
import math
import re
import uuid
from typing import Any

from src.storage.database import managed_connection, transaction

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_PREFIX = re.compile(r"^[A-Za-z0-9_-]{0,20}$")
MAX_FIELDS = 32
MAX_JSON_CHARS = 16_384
MAX_ID_CHARS = 128
MAX_DEPTH = 6


class DataStoreError(ValueError):
    """Invalid or unavailable structured data operation."""


def _validate_json_value(value: Any, depth: int = 0) -> None:
    if depth > MAX_DEPTH:
        raise DataStoreError("Structured data nesting is too deep.")
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise DataStoreError("Structured data cannot contain non-finite numbers.")
        return
    if isinstance(value, list):
        if len(value) > 128:
            raise DataStoreError("A structured list cannot contain more than 128 items.")
        for item in value:
            _validate_json_value(item, depth + 1)
        return
    if isinstance(value, dict):
        if len(value) > MAX_FIELDS:
            raise DataStoreError(f"A nested object cannot contain more than {MAX_FIELDS} fields.")
        for key, item in value.items():
            if not isinstance(key, str) or not _IDENTIFIER.fullmatch(key):
                raise DataStoreError("Structured field names must be valid identifiers.")
            _validate_json_value(item, depth + 1)
        return
    raise DataStoreError("Structured data must contain JSON-compatible values.")


def _encode_fields(fields: dict[str, Any]) -> str:
    if not isinstance(fields, dict) or len(fields) > MAX_FIELDS:
        raise DataStoreError(f"Data must be an object with at most {MAX_FIELDS} top-level fields.")
    _validate_json_value(fields)
    try:
        encoded = json.dumps(fields, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError):
        raise DataStoreError("Data could not be encoded as JSON.") from None
    if len(encoded.encode("utf-8")) > MAX_JSON_CHARS:
        raise DataStoreError("Structured data exceeds the 16 KB limit.")
    return encoded


def _scope_values(bot_id: str, scope: str, scope_id: str) -> tuple[str, str, str]:
    if not isinstance(bot_id, str) or not bot_id or len(bot_id) > 128:
        raise DataStoreError("Invalid bot scope.")
    if scope not in {"conversation", "user", "bot"}:
        raise DataStoreError("Scope must be conversation, user or bot.")
    if scope == "bot":
        scope_id = bot_id
    if not isinstance(scope_id, str) or not scope_id or len(scope_id) > 128:
        raise DataStoreError("The selected storage scope has no valid owner.")
    return {"conversation": "chat", "user": "user", "bot": "bot"}[scope], scope_id, bot_id


def _validate_collection(collection: str) -> None:
    if not isinstance(collection, str) or not _IDENTIFIER.fullmatch(collection):
        raise DataStoreError("Collection name must be a valid identifier (1-64 characters).")


def _validate_record_id(record_id: str) -> None:
    if not isinstance(record_id, str) or not record_id.strip() or len(record_id) > MAX_ID_CHARS:
        raise DataStoreError("Record ID must contain 1-128 characters.")


class SQLiteDataStore:
    """Stores creator-defined structured records with bot and owner isolation."""

    def __init__(self, database_path):
        self.database_path = database_path

    @staticmethod
    def _decode(row) -> dict[str, Any] | None:
        if row is None:
            return None
        try:
            fields = json.loads(row["fields_json"])
        except (TypeError, json.JSONDecodeError):
            return None
        return {
            "id": row["record_id"],
            "collection": row["collection"],
            "fields": fields,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create(
        self, bot_id: str, scope: str, scope_id: str, collection: str,
        fields: dict[str, Any], *, record_id: str | None = None, id_prefix: str = "",
    ) -> dict[str, Any]:
        scope_type, owner_id, bot_id = _scope_values(bot_id, scope, scope_id)
        _validate_collection(collection)
        encoded = _encode_fields(fields)
        if not isinstance(id_prefix, str) or not _PREFIX.fullmatch(id_prefix):
            raise DataStoreError("ID prefix may contain up to 20 letters, digits, underscores or hyphens.")
        explicit_id = record_id is not None and str(record_id).strip() != ""
        if explicit_id:
            record_id = str(record_id).strip()
            _validate_record_id(record_id)
        else:
            record_id = ""
        with transaction(self.database_path) as connection:
            attempts = 1 if explicit_id else 4
            row = None
            for _ in range(attempts):
                candidate = record_id if explicit_id else id_prefix + uuid.uuid4().hex.upper()
                try:
                    connection.execute(
                        """INSERT INTO data_records
                           (bot_id, scope_type, scope_id, collection, record_id, fields_json)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (bot_id, scope_type, owner_id, collection, candidate, encoded),
                    )
                except Exception as exc:
                    import sqlite3
                    if isinstance(exc, sqlite3.IntegrityError):
                        if explicit_id:
                            raise DataStoreError("A record with this ID already exists.") from None
                        continue
                    raise
                row = connection.execute(
                    """SELECT record_id, collection, fields_json, created_at, updated_at
                       FROM data_records WHERE bot_id=? AND scope_type=? AND scope_id=?
                         AND collection=? AND record_id=?""",
                    (bot_id, scope_type, owner_id, collection, candidate),
                ).fetchone()
                break
            if row is None:
                raise DataStoreError("Could not generate a unique record ID.")
        return self._decode(row)

    def get(self, bot_id: str, scope: str, scope_id: str, collection: str, record_id: str):
        scope_type, owner_id, bot_id = _scope_values(bot_id, scope, scope_id)
        _validate_collection(collection)
        _validate_record_id(record_id)
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT record_id, collection, fields_json, created_at, updated_at
                   FROM data_records WHERE bot_id=? AND scope_type=? AND scope_id=?
                     AND collection=? AND record_id=?""",
                (bot_id, scope_type, owner_id, collection, record_id),
            ).fetchone()
        return self._decode(row)

    def update(
        self, bot_id: str, scope: str, scope_id: str, collection: str,
        record_id: str, fields: dict[str, Any],
    ):
        scope_type, owner_id, bot_id = _scope_values(bot_id, scope, scope_id)
        _validate_collection(collection)
        _validate_record_id(record_id)
        patch = json.loads(_encode_fields(fields))
        with transaction(self.database_path) as connection:
            row = connection.execute(
                """SELECT fields_json FROM data_records
                   WHERE bot_id=? AND scope_type=? AND scope_id=?
                     AND collection=? AND record_id=?""",
                (bot_id, scope_type, owner_id, collection, record_id),
            ).fetchone()
            if row is None:
                return None
            current = json.loads(row["fields_json"])
            current.update(patch)
            encoded = _encode_fields(current)
            connection.execute(
                """UPDATE data_records SET fields_json=?, updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND scope_type=? AND scope_id=?
                     AND collection=? AND record_id=?""",
                (encoded, bot_id, scope_type, owner_id, collection, record_id),
            )
            saved = connection.execute(
                """SELECT record_id, collection, fields_json, created_at, updated_at
                   FROM data_records WHERE bot_id=? AND scope_type=? AND scope_id=?
                     AND collection=? AND record_id=?""",
                (bot_id, scope_type, owner_id, collection, record_id),
            ).fetchone()
        return self._decode(saved)

    def delete(self, bot_id: str, scope: str, scope_id: str, collection: str, record_id: str) -> bool:
        scope_type, owner_id, bot_id = _scope_values(bot_id, scope, scope_id)
        _validate_collection(collection)
        _validate_record_id(record_id)
        with transaction(self.database_path) as connection:
            cursor = connection.execute(
                """DELETE FROM data_records WHERE bot_id=? AND scope_type=? AND scope_id=?
                   AND collection=? AND record_id=?""",
                (bot_id, scope_type, owner_id, collection, record_id),
            )
        return cursor.rowcount == 1

    def list_page(
        self, bot_id: str, scope: str, scope_id: str, collection: str, *,
        page: int = 1, page_size: int = 10,
        category_field: str = "", category_value: str | None = None,
        filter_field: str = "", filter_operator: str = "eq",
        filter_value: str | None = None,
        sort_by: str = "updated_at", sort_order: str = "desc",
    ) -> dict[str, Any]:
        """Return a stable page of records with optional category and field filters."""
        scope_type, owner_id, bot_id = _scope_values(bot_id, scope, scope_id)
        _validate_collection(collection)
        for name, value in (("page", page), ("page_size", page_size)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise DataStoreError(f"{name} must be an integer.")
        if page < 1:
            raise DataStoreError("Page must be at least 1.")
        if not 1 <= page_size <= 100:
            raise DataStoreError("Page size must be between 1 and 100.")
        for field_name in (category_field, filter_field):
            if field_name and (not isinstance(field_name, str) or not _IDENTIFIER.fullmatch(field_name)):
                raise DataStoreError("Filter field names must be valid identifiers.")
        if filter_operator not in {"eq", "ne", "contains"}:
            raise DataStoreError("Unsupported data filter operator.")
        if sort_by not in {"created_at", "updated_at", "id"}:
            raise DataStoreError("Unsupported data sort field.")
        if sort_order not in {"asc", "desc"}:
            raise DataStoreError("Sort order must be asc or desc.")

        clauses = ["bot_id=?", "scope_type=?", "scope_id=?", "collection=?"]
        params: list[Any] = [bot_id, scope_type, owner_id, collection]
        if category_field and category_value is not None:
            clauses.append("lower(COALESCE(CAST(json_extract(fields_json, ?) AS TEXT), '')) = lower(?)")
            params.extend((f"$.{category_field}", str(category_value)))
        if filter_field and filter_value is not None:
            json_path = f"$.{filter_field}"
            if filter_operator == "contains":
                clauses.append("instr(lower(COALESCE(CAST(json_extract(fields_json, ?) AS TEXT), '')), lower(?)) > 0")
            elif filter_operator == "ne":
                clauses.append("lower(COALESCE(CAST(json_extract(fields_json, ?) AS TEXT), '')) <> lower(?)")
            else:
                clauses.append("lower(COALESCE(CAST(json_extract(fields_json, ?) AS TEXT), '')) = lower(?)")
            params.extend((json_path, str(filter_value)))

        where_sql = " AND ".join(clauses)
        sort_column = "record_id" if sort_by == "id" else sort_by
        direction = "ASC" if sort_order == "asc" else "DESC"
        with managed_connection(self.database_path) as connection:
            total_count = int(connection.execute(
                f"SELECT COUNT(*) AS count FROM data_records WHERE {where_sql}", params,
            ).fetchone()["count"])
            total_pages = (total_count + page_size - 1) // page_size
            current_page = min(page, total_pages) if total_pages else 1
            offset = (current_page - 1) * page_size
            rows = connection.execute(
                f"""SELECT record_id, collection, fields_json, created_at, updated_at
                    FROM data_records WHERE {where_sql}
                    ORDER BY {sort_column} {direction}, record_id ASC
                    LIMIT ? OFFSET ?""",
                [*params, page_size, offset],
            ).fetchall()
        records = [item for row in rows if (item := self._decode(row)) is not None]
        return {
            "records": records, "page": current_page, "page_size": page_size,
            "total_count": total_count, "total_pages": total_pages,
            "has_previous": current_page > 1, "has_next": current_page < total_pages,
        }

    def list(
        self, bot_id: str, scope: str, scope_id: str, collection: str, limit: int = 50,
    ) -> list[dict[str, Any]]:
        scope_type, owner_id, bot_id = _scope_values(bot_id, scope, scope_id)
        _validate_collection(collection)
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise DataStoreError("List limit must be an integer.")
        limit = max(1, min(limit, 100))
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT record_id, collection, fields_json, created_at, updated_at
                   FROM data_records WHERE bot_id=? AND scope_type=? AND scope_id=?
                     AND collection=? ORDER BY updated_at DESC, record_id LIMIT ?""",
                (bot_id, scope_type, owner_id, collection, limit),
            ).fetchall()
        return [item for row in rows if (item := self._decode(row)) is not None]


class InMemoryDataStore:
    """Per-preview in-memory implementation of the same structured-data contract."""

    def __init__(self) -> None:
        self._records: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}

    def _key(self, bot_id: str, scope: str, scope_id: str, collection: str, record_id: str = ""):
        scope_type, owner_id, bot_id = _scope_values(bot_id, scope, scope_id)
        _validate_collection(collection)
        return bot_id, scope_type, owner_id, collection, record_id

    def create(self, bot_id, scope, scope_id, collection, fields, *, record_id=None, id_prefix=""):
        _encode_fields(fields)
        if not isinstance(id_prefix, str) or not _PREFIX.fullmatch(id_prefix):
            raise DataStoreError("Invalid ID prefix.")
        candidate = str(record_id).strip() if record_id is not None and str(record_id).strip() else ""
        if candidate:
            _validate_record_id(candidate)
        else:
            candidate = id_prefix + uuid.uuid4().hex.upper()
        key = self._key(bot_id, scope, scope_id, collection, candidate)
        if key in self._records:
            raise DataStoreError("A record with this ID already exists.")
        import datetime
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        record = {"id": candidate, "collection": collection, "fields": copy.deepcopy(fields),
                  "created_at": now, "updated_at": now}
        self._records[key] = record
        return copy.deepcopy(record)

    def get(self, bot_id, scope, scope_id, collection, record_id):
        _validate_record_id(record_id)
        item = self._records.get(self._key(bot_id, scope, scope_id, collection, record_id))
        return copy.deepcopy(item) if item else None

    def update(self, bot_id, scope, scope_id, collection, record_id, fields):
        _encode_fields(fields)
        key = self._key(bot_id, scope, scope_id, collection, record_id)
        current = self._records.get(key)
        if current is None:
            return None
        current["fields"].update(copy.deepcopy(fields))
        import datetime
        current["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        _encode_fields(current["fields"])
        return copy.deepcopy(current)

    def delete(self, bot_id, scope, scope_id, collection, record_id):
        key = self._key(bot_id, scope, scope_id, collection, record_id)
        return self._records.pop(key, None) is not None

    def list_page(
        self, bot_id, scope, scope_id, collection, *,
        page=1, page_size=10, category_field="", category_value=None,
        filter_field="", filter_operator="eq", filter_value=None,
        sort_by="updated_at", sort_order="desc",
    ):
        for name, value in (("page", page), ("page_size", page_size)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise DataStoreError(f"{name} must be an integer.")
        if page < 1 or not 1 <= page_size <= 100:
            raise DataStoreError("Invalid page or page size.")
        for field_name in (category_field, filter_field):
            if field_name and (not isinstance(field_name, str) or not _IDENTIFIER.fullmatch(field_name)):
                raise DataStoreError("Filter field names must be valid identifiers.")
        if filter_operator not in {"eq", "ne", "contains"}:
            raise DataStoreError("Unsupported data filter operator.")
        if sort_by not in {"created_at", "updated_at", "id"} or sort_order not in {"asc", "desc"}:
            raise DataStoreError("Unsupported data sort option.")

        prefix = self._key(bot_id, scope, scope_id, collection)
        values = [copy.deepcopy(value) for key, value in self._records.items()
                  if key[:4] == prefix[:4]]
        def field_text(item, name):
            value = item.get("fields", {}).get(name)
            if value is None:
                return ""
            if isinstance(value, (dict, list)):
                return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            return str(value)
        if category_field and category_value is not None:
            expected = str(category_value).casefold()
            values = [item for item in values if field_text(item, category_field).casefold() == expected]
        if filter_field and filter_value is not None:
            expected = str(filter_value).casefold()
            if filter_operator == "eq":
                values = [item for item in values if field_text(item, filter_field).casefold() == expected]
            elif filter_operator == "ne":
                values = [item for item in values if field_text(item, filter_field).casefold() != expected]
            else:
                values = [item for item in values if expected in field_text(item, filter_field).casefold()]

        key_name = "id" if sort_by == "id" else sort_by
        values.sort(key=lambda item: item["id"])
        values.sort(key=lambda item: str(item.get(key_name, "")), reverse=(sort_order == "desc"))
        total_count = len(values)
        total_pages = (total_count + page_size - 1) // page_size
        current_page = min(page, total_pages) if total_pages else 1
        start = (current_page - 1) * page_size
        records = values[start:start + page_size]
        return {
            "records": records, "page": current_page, "page_size": page_size,
            "total_count": total_count, "total_pages": total_pages,
            "has_previous": current_page > 1, "has_next": current_page < total_pages,
        }

    def list(self, bot_id, scope, scope_id, collection, limit=50):
        page_size = max(1, min(int(limit), 100))
        return self.list_page(
            bot_id, scope, scope_id, collection, page=1, page_size=page_size,
        )["records"]
