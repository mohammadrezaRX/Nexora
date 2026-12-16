"""Transactional SQLite repository and draft/publish services for bot graphs."""

from __future__ import annotations

import json
import uuid
from collections import Counter

from src.engine.models import BotDefinition, Edge, Node
from src.engine.registry import build_builtin_registry
from src.engine.validation import GraphValidationError, validate_definition
from src.storage.database import managed_connection, transaction


class GraphRepositoryError(RuntimeError):
    """A graph operation could not be completed."""


class SQLiteGraphRepository:
    def __init__(self, database_path):
        self.database_path = database_path
        self.registry = build_builtin_registry()

    @staticmethod
    def _load(connection, bot_id: str, version: int) -> BotDefinition:
        version_row = connection.execute(
            """SELECT entry_node_id FROM bot_versions
               WHERE bot_id=? AND version=?""",
            (bot_id, version),
        ).fetchone()
        if version_row is None:
            raise GraphRepositoryError("Graph version was not found.")
        nodes = connection.execute(
            """SELECT node_id, node_kind, config_json FROM bot_nodes
               WHERE bot_id=? AND version=? ORDER BY rowid""",
            (bot_id, version),
        ).fetchall()
        edges = connection.execute(
            """SELECT source_node_id, output_key, target_node_id FROM bot_edges
               WHERE bot_id=? AND version=? ORDER BY rowid""",
            (bot_id, version),
        ).fetchall()
        try:
            parsed_nodes = tuple(
                Node(row["node_id"], row["node_kind"], json.loads(row["config_json"]))
                for row in nodes
            )
            parsed_edges = tuple(
                Edge(row["source_node_id"], row["output_key"], row["target_node_id"])
                for row in edges
            )
        except (TypeError, ValueError, json.JSONDecodeError):
            raise GraphRepositoryError("Stored graph data is malformed.") from None
        return BotDefinition(
            bot_id=bot_id,
            version=version,
            entry_node_id=version_row["entry_node_id"],
            nodes=parsed_nodes,
            edges=parsed_edges,
        )

    def get_published(self, bot_id: str, owner_id: str) -> BotDefinition:
        """Return the active published graph only when it belongs to this owner."""
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT b.active_version FROM bots AS b
                   JOIN bot_versions AS v
                     ON v.bot_id=b.bot_id AND v.version=b.active_version
                   WHERE b.bot_id=? AND b.owner_user_id=? AND b.status='active'
                     AND b.active_version IS NOT NULL AND v.version_status='published'""",
                (bot_id, owner_id),
            ).fetchone()
            if row is None:
                raise GraphRepositoryError("No active published graph exists for this owner.")
            return self._load(connection, bot_id, int(row["active_version"]))

    def get_draft(self, bot_id: str, owner_id: str) -> BotDefinition:
        with managed_connection(self.database_path) as connection:
            bot = connection.execute(
                """SELECT bot_id FROM bots
                   WHERE bot_id=? AND owner_user_id=? AND status!='deleted'""",
                (bot_id, owner_id),
            ).fetchone()
            if bot is None:
                raise GraphRepositoryError("Bot was not found for this owner.")
            row = connection.execute(
                """SELECT version FROM bot_versions
                   WHERE bot_id=? AND version_status='draft'
                   ORDER BY version DESC LIMIT 1""",
                (bot_id,),
            ).fetchone()
            if row is None:
                raise GraphRepositoryError("No draft exists. Create a draft before editing.")
            return self._load(connection, bot_id, row["version"])

    def ensure_draft(self, bot_id: str, owner_id: str) -> BotDefinition:
        """Return the existing draft or clone the active published graph into a new version."""
        with transaction(self.database_path) as connection:
            bot = connection.execute(
                """SELECT bot_id, active_version, status FROM bots
                   WHERE bot_id=? AND owner_user_id=? AND status!='deleted'""",
                (bot_id, owner_id),
            ).fetchone()
            if bot is None:
                raise GraphRepositoryError("Bot was not found for this owner.")
            if bot["status"] == "active":
                raise GraphRepositoryError("Disable the bot before editing its graph.")
            draft = connection.execute(
                """SELECT version FROM bot_versions
                   WHERE bot_id=? AND version_status='draft'
                   ORDER BY version DESC LIMIT 1""",
                (bot_id,),
            ).fetchone()
            if draft is not None:
                return self._load(connection, bot_id, draft["version"])

            latest = connection.execute(
                "SELECT COALESCE(MAX(version), 0) AS version FROM bot_versions WHERE bot_id=?",
                (bot_id,),
            ).fetchone()["version"]
            source_version = bot["active_version"]
            if source_version is None:
                source = connection.execute(
                    """SELECT version FROM bot_versions WHERE bot_id=?
                       ORDER BY version DESC LIMIT 1""",
                    (bot_id,),
                ).fetchone()
                source_version = source["version"] if source else None

            new_version = latest + 1
            if source_version is None:
                entry_id = "trigger_message"
                end_id = "flow_end"
                connection.execute(
                    """INSERT INTO bot_versions (bot_id, version, entry_node_id, version_status)
                       VALUES (?, ?, ?, 'draft')""",
                    (bot_id, new_version, entry_id),
                )
                connection.executemany(
                    """INSERT INTO bot_nodes (bot_id, version, node_id, node_kind, config_json)
                       VALUES (?, ?, ?, ?, '{}')""",
                    (
                        (bot_id, new_version, entry_id, "trigger.message"),
                        (bot_id, new_version, end_id, "flow.end"),
                    ),
                )
                connection.execute(
                    """INSERT INTO bot_edges
                       (bot_id, version, source_node_id, output_key, target_node_id)
                       VALUES (?, ?, ?, 'next', ?)""",
                    (bot_id, new_version, entry_id, end_id),
                )
            else:
                source = self._load(connection, bot_id, source_version)
                connection.execute(
                    """INSERT INTO bot_versions (bot_id, version, entry_node_id, version_status)
                       VALUES (?, ?, ?, 'draft')""",
                    (bot_id, new_version, source.entry_node_id),
                )
                connection.executemany(
                    """INSERT INTO bot_nodes (bot_id, version, node_id, node_kind, config_json)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        (bot_id, new_version, node.node_id, node.kind,
                         json.dumps(node.config, ensure_ascii=False, separators=(",", ":")))
                        for node in source.nodes
                    ),
                )
                connection.executemany(
                    """INSERT INTO bot_edges
                       (bot_id, version, source_node_id, output_key, target_node_id)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        (bot_id, new_version, edge.source_node_id, edge.output_key, edge.target_node_id)
                        for edge in source.edges
                    ),
                )
            return self._load(connection, bot_id, new_version)

    def save_draft(self, definition: BotDefinition, owner_id: str) -> None:
        with transaction(self.database_path) as connection:
            bot = connection.execute(
                """SELECT status FROM bots
                   WHERE bot_id=? AND owner_user_id=? AND status!='deleted'""",
                (definition.bot_id, owner_id),
            ).fetchone()
            if bot is None:
                raise GraphRepositoryError("Bot was not found for this owner.")
            if bot["status"] == "active":
                raise GraphRepositoryError("Disable the bot before editing its graph.")
            version = connection.execute(
                """SELECT version_status FROM bot_versions
                   WHERE bot_id=? AND version=?""",
                (definition.bot_id, definition.version),
            ).fetchone()
            if version is None or version["version_status"] != "draft":
                raise GraphRepositoryError("Only a draft version can be edited.")
            connection.execute(
                "UPDATE bot_versions SET entry_node_id=? WHERE bot_id=? AND version=?",
                (definition.entry_node_id, definition.bot_id, definition.version),
            )
            connection.execute(
                "DELETE FROM bot_nodes WHERE bot_id=? AND version=?",
                (definition.bot_id, definition.version),
            )
            connection.executemany(
                """INSERT INTO bot_nodes (bot_id, version, node_id, node_kind, config_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    (definition.bot_id, definition.version, node.node_id, node.kind,
                     json.dumps(node.config, ensure_ascii=False, separators=(",", ":")))
                    for node in definition.nodes
                ),
            )
            connection.executemany(
                """INSERT INTO bot_edges
                   (bot_id, version, source_node_id, output_key, target_node_id)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    (definition.bot_id, definition.version, edge.source_node_id,
                     edge.output_key, edge.target_node_id)
                    for edge in definition.edges
                ),
            )

    def append_action(self, bot_id: str, owner_id: str, kind: str, config: dict) -> BotDefinition:
        definition = self.get_draft(bot_id, owner_id)
        validate_definition(definition, self.registry)
        nodes = list(definition.nodes)
        edges = list(definition.edges)
        terminals = [node for node in nodes if node.kind == "flow.end"]
        if not terminals:
            raise GraphRepositoryError("The graph has no flow.end node.")
        for terminal in terminals:
            inbound = [edge for edge in edges if edge.target_node_id == terminal.node_id]
            if not inbound:
                raise GraphRepositoryError("A terminal block has no incoming connection.")
            node_id = "node_" + uuid.uuid4().hex[:12]
            action = Node(node_id, kind, dict(config))
            nodes.append(action)
            edges = [
                Edge(edge.source_node_id, edge.output_key, node_id)
                if edge.target_node_id == terminal.node_id else edge
                for edge in edges
            ]
            edges.append(Edge(node_id, "next", terminal.node_id))
        updated = BotDefinition(
            definition.bot_id, definition.version, definition.entry_node_id,
            tuple(nodes), tuple(edges),
        )
        validate_definition(updated, self.registry)
        self.save_draft(updated, owner_id)
        return updated

    def append_condition(
        self, bot_id: str, owner_id: str, variable: str, operator: str,
        value: str, true_text: str, false_text: str,
    ) -> BotDefinition:
        definition = self.get_draft(bot_id, owner_id)
        validate_definition(definition, self.registry)
        nodes = [node for node in definition.nodes if node.kind != "flow.end"]
        edges = list(definition.edges)
        terminals = [node for node in definition.nodes if node.kind == "flow.end"]
        if not terminals:
            raise GraphRepositoryError("The graph has no terminal block.")
        for terminal in terminals:
            inbound = [edge for edge in edges if edge.target_node_id == terminal.node_id]
            if not inbound:
                raise GraphRepositoryError("A terminal block has no incoming connection.")
            condition_id = "condition_" + uuid.uuid4().hex[:10]
            yes_id = "yes_" + uuid.uuid4().hex[:10]
            no_id = "no_" + uuid.uuid4().hex[:10]
            yes_end = "end_yes_" + uuid.uuid4().hex[:8]
            no_end = "end_no_" + uuid.uuid4().hex[:8]
            nodes.extend((
                Node(condition_id, "logic.condition", {
                    "variable": variable, "operator": operator, "value": value,
                }),
                Node(yes_id, "message.send_text", {"text": true_text}),
                Node(no_id, "message.send_text", {"text": false_text}),
                Node(yes_end, "flow.end"),
                Node(no_end, "flow.end"),
            ))
            edges = [
                Edge(edge.source_node_id, edge.output_key, condition_id)
                if edge.target_node_id == terminal.node_id else edge
                for edge in edges
            ]
            edges.extend((
                Edge(condition_id, "true", yes_id),
                Edge(condition_id, "false", no_id),
                Edge(yes_id, "next", yes_end),
                Edge(no_id, "next", no_end),
            ))
        updated = BotDefinition(
            definition.bot_id, definition.version, definition.entry_node_id,
            tuple(nodes), tuple(edges),
        )
        validate_definition(updated, self.registry)
        self.save_draft(updated, owner_id)
        return updated

    def save_imported_draft(
        self,
        definition: BotDefinition,
        owner_id: str,
        *,
        file_name: str,
        package_sha256: str,
        package_size: int,
    ) -> None:
        """Atomically replace a disabled bot's draft and record its NXB provenance."""
        validate_definition(definition, self.registry)
        safe_name = str(file_name or "upload.nxb").replace(chr(92), "/").rsplit("/", 1)[-1][:255]
        if not safe_name.lower().endswith(".nxb"):
            raise GraphRepositoryError("The imported filename must end in .nxb.")
        if len(package_sha256) != 64 or any(ch not in "0123456789abcdef" for ch in package_sha256.lower()):
            raise GraphRepositoryError("The NXB checksum is invalid.")
        if package_size <= 0:
            raise GraphRepositoryError("The NXB package size is invalid.")

        with transaction(self.database_path) as connection:
            bot = connection.execute(
                """SELECT status FROM bots
                   WHERE bot_id=? AND owner_user_id=? AND status!='deleted'""",
                (definition.bot_id, owner_id),
            ).fetchone()
            if bot is None:
                raise GraphRepositoryError("Bot was not found for this owner.")
            if bot["status"] != "disabled":
                raise GraphRepositoryError("Disable the bot before importing an NXB package.")
            version = connection.execute(
                """SELECT version_status FROM bot_versions
                   WHERE bot_id=? AND version=?""",
                (definition.bot_id, definition.version),
            ).fetchone()
            if version is None or version["version_status"] != "draft":
                raise GraphRepositoryError("The target version is no longer a draft.")

            connection.execute(
                "UPDATE bot_versions SET entry_node_id=? WHERE bot_id=? AND version=?",
                (definition.entry_node_id, definition.bot_id, definition.version),
            )
            connection.execute(
                "DELETE FROM bot_nodes WHERE bot_id=? AND version=?",
                (definition.bot_id, definition.version),
            )
            connection.executemany(
                """INSERT INTO bot_nodes (bot_id, version, node_id, node_kind, config_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    (definition.bot_id, definition.version, node.node_id, node.kind,
                     json.dumps(node.config, ensure_ascii=False, separators=(",", ":")))
                    for node in definition.nodes
                ),
            )
            connection.executemany(
                """INSERT INTO bot_edges
                   (bot_id, version, source_node_id, output_key, target_node_id)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    (definition.bot_id, definition.version, edge.source_node_id,
                     edge.output_key, edge.target_node_id)
                    for edge in definition.edges
                ),
            )
            connection.execute(
                """INSERT INTO nxb_imports
                   (bot_id, version, owner_user_id, file_name, package_sha256,
                    package_size, node_count, edge_count)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    definition.bot_id, definition.version, owner_id, safe_name,
                    package_sha256.lower(), package_size, len(definition.nodes),
                    len(definition.edges),
                ),
            )

    def pending_nxb_import(self, bot_id: str, owner_id: str):
        """Return the newest imported NXB draft, never a legacy/non-NXB draft."""
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                """SELECT i.import_id, i.version, i.file_name, i.package_sha256,
                          i.package_size, i.node_count, i.edge_count, i.imported_at
                   FROM nxb_imports AS i
                   JOIN bot_versions AS v
                     ON v.bot_id=i.bot_id AND v.version=i.version
                   JOIN bots AS b ON b.bot_id=i.bot_id
                   WHERE i.bot_id=? AND i.owner_user_id=?
                     AND b.owner_user_id=? AND b.status='disabled'
                     AND v.version_status='draft' AND i.published_at IS NULL
                   ORDER BY i.imported_at DESC, i.import_id DESC
                   LIMIT 1""",
                (bot_id, owner_id, owner_id),
            ).fetchone()
            return dict(row) if row is not None else None

    def publish_imported_draft(self, bot_id: str, owner_id: str, version: int | None = None) -> int:
        """Validate and atomically publish only a recorded NXB import for a disabled bot."""
        with transaction(self.database_path) as connection:
            bot = connection.execute(
                """SELECT status FROM bots
                   WHERE bot_id=? AND owner_user_id=? AND status!='deleted'""",
                (bot_id, owner_id),
            ).fetchone()
            if bot is None:
                raise GraphRepositoryError("Bot was not found for this owner.")
            if bot["status"] != "disabled":
                raise GraphRepositoryError("Disable the bot before publishing an NXB import.")

            if version is None:
                import_row = connection.execute(
                    """SELECT i.import_id, i.version FROM nxb_imports AS i
                       JOIN bot_versions AS v
                         ON v.bot_id=i.bot_id AND v.version=i.version
                       WHERE i.bot_id=? AND i.owner_user_id=?
                         AND v.version_status='draft' AND i.published_at IS NULL
                       ORDER BY i.imported_at DESC, i.import_id DESC LIMIT 1""",
                    (bot_id, owner_id),
                ).fetchone()
            else:
                import_row = connection.execute(
                    """SELECT i.import_id, i.version FROM nxb_imports AS i
                       JOIN bot_versions AS v
                         ON v.bot_id=i.bot_id AND v.version=i.version
                       WHERE i.bot_id=? AND i.owner_user_id=? AND i.version=?
                         AND v.version_status='draft' AND i.published_at IS NULL
                       ORDER BY i.imported_at DESC, i.import_id DESC LIMIT 1""",
                    (bot_id, owner_id, version),
                ).fetchone()
            if import_row is None:
                raise GraphRepositoryError("No unpublished NXB draft exists for this bot.")

            target_version = int(import_row["version"])
            published_import_id = int(import_row["import_id"])
            definition = self._load(connection, bot_id, target_version)
            validate_definition(definition, self.registry)

            connection.execute(
                """UPDATE bot_versions SET version_status='archived'
                   WHERE bot_id=? AND version_status='published'""",
                (bot_id,),
            )
            version_cursor = connection.execute(
                """UPDATE bot_versions SET version_status='published'
                   WHERE bot_id=? AND version=? AND version_status='draft'""",
                (bot_id, target_version),
            )
            if version_cursor.rowcount != 1:
                raise GraphRepositoryError("The imported NXB draft changed before it could be published.")
            bot_cursor = connection.execute(
                """UPDATE bots SET active_version=?, updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND owner_user_id=? AND status='disabled'""",
                (target_version, bot_id, owner_id),
            )
            if bot_cursor.rowcount != 1:
                raise GraphRepositoryError("The bot changed state before NXB publication could finish.")
            connection.execute(
                """UPDATE nxb_imports SET published_at=CURRENT_TIMESTAMP
                   WHERE import_id=? AND bot_id=? AND owner_user_id=? AND version=?
                     AND published_at IS NULL""",
                (published_import_id, bot_id, owner_id, target_version),
            )
            return target_version

    def rollback_imported_publish(
        self,
        bot_id: str,
        owner_id: str,
        published_version: int,
        previous_version: int | None,
    ) -> None:
        """Restore the prior published graph after an NXB runtime activation failure."""
        with transaction(self.database_path) as connection:
            bot = connection.execute(
                """SELECT status, active_version FROM bots
                   WHERE bot_id=? AND owner_user_id=? AND status!='deleted'""",
                (bot_id, owner_id),
            ).fetchone()
            if bot is None or bot["status"] != "disabled":
                raise GraphRepositoryError("The bot must be disabled before rolling back NXB publication.")
            if bot["active_version"] != published_version:
                raise GraphRepositoryError("The published version changed; refusing an unsafe rollback.")
            imported = connection.execute(
                """SELECT import_id FROM nxb_imports
                   WHERE bot_id=? AND owner_user_id=? AND version=? AND published_at IS NOT NULL
                   ORDER BY import_id DESC LIMIT 1""",
                (bot_id, owner_id, published_version),
            ).fetchone()
            if imported is None:
                raise GraphRepositoryError("The target version is not a recorded NXB publication.")
            published_import_id = int(imported["import_id"])

            connection.execute(
                """UPDATE bot_versions SET version_status='draft'
                   WHERE bot_id=? AND version=? AND version_status='published'""",
                (bot_id, published_version),
            )
            if previous_version is not None:
                previous = connection.execute(
                    """SELECT version_status FROM bot_versions
                       WHERE bot_id=? AND version=?""",
                    (bot_id, previous_version),
                ).fetchone()
                if previous is None or previous["version_status"] != "archived":
                    raise GraphRepositoryError("The previous published version cannot be restored.")
                connection.execute(
                    """UPDATE bot_versions SET version_status='published'
                       WHERE bot_id=? AND version=?""",
                    (bot_id, previous_version),
                )
            connection.execute(
                """UPDATE bots SET active_version=?, updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND owner_user_id=? AND status='disabled'""",
                (previous_version, bot_id, owner_id),
            )
            connection.execute(
                "UPDATE nxb_imports SET published_at=NULL WHERE import_id=?",
                (published_import_id,),
            )

    def publish(self, bot_id: str, owner_id: str) -> int:
        with transaction(self.database_path) as connection:
            bot = connection.execute(
                """SELECT status FROM bots
                   WHERE bot_id=? AND owner_user_id=? AND status!='deleted'""",
                (bot_id, owner_id),
            ).fetchone()
            if bot is None:
                raise GraphRepositoryError("Bot was not found for this owner.")
            if bot["status"] == "active":
                raise GraphRepositoryError("Disable the bot before publishing a new version.")
            draft = connection.execute(
                """SELECT version FROM bot_versions
                   WHERE bot_id=? AND version_status='draft'
                   ORDER BY version DESC LIMIT 1""",
                (bot_id,),
            ).fetchone()
            if draft is None:
                raise GraphRepositoryError("There is no draft to publish.")
            definition = self._load(connection, bot_id, draft["version"])
            validate_definition(definition, self.registry)
            connection.execute(
                """UPDATE bot_versions SET version_status='archived'
                   WHERE bot_id=? AND version_status='published'""",
                (bot_id,),
            )
            connection.execute(
                """UPDATE bot_versions SET version_status='published'
                   WHERE bot_id=? AND version=? AND version_status='draft'""",
                (bot_id, definition.version),
            )
            connection.execute(
                """UPDATE bots SET active_version=?, updated_at=CURRENT_TIMESTAMP
                   WHERE bot_id=? AND owner_user_id=?""",
                (definition.version, bot_id, owner_id),
            )
            return definition.version

    def summary(self, definition: BotDefinition) -> str:
        counts = Counter(node.kind for node in definition.nodes)
        labels = {
            "trigger.message": "شروع با پیام",
            "message.send_text": "ارسال پیام",
            "data.set_variable": "ساخت متغیر موقت",
            "data.set_conversation": "ذخیرهٔ متغیر مکالمه",
            "data.delete_conversation": "حذف متغیر مکالمه",
            "logic.condition": "شرط",
            "flow.delay": "مکث",
            "flow.end": "پایان",
        }
        lines = [f"نسخهٔ پیش‌نویس: {definition.version}", f"تعداد بلوک‌ها: {len(definition.nodes)}", ""]
        for kind, count in sorted(counts.items()):
            lines.append(f"• {labels.get(kind, kind)}: {count}")
        lines.extend(("", "ترتیب و اتصال شاخه‌ها در اعتبارسنجی نهایی بررسی می‌شود."))
        return "\n".join(lines)
