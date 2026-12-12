import tempfile
import unittest
from pathlib import Path

from src.engine.graph_repository import GraphRepositoryError, SQLiteGraphRepository
from src.engine.validation import GraphValidationError, validate_definition
from src.engine.registry import build_builtin_registry
from src.storage.database import initialize_database, managed_connection, transaction


class GraphRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "graphs.sqlite3"
        initialize_database(self.db)
        with transaction(self.db) as con:
            con.execute("INSERT INTO users (user_id) VALUES ('owner')")
            con.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id, status)
                   VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'disabled')"""
            )
            con.execute(
                """INSERT INTO bot_versions (bot_id, version, entry_node_id, version_status)
                   VALUES ('bot-a', 1, 'trigger', 'draft')"""
            )
            con.executemany(
                """INSERT INTO bot_nodes (bot_id, version, node_id, node_kind, config_json)
                   VALUES ('bot-a', 1, ?, ?, '{}')""",
                (("trigger", "trigger.message"), ("end", "flow.end")),
            )
            con.execute(
                """INSERT INTO bot_edges
                   (bot_id, version, source_node_id, output_key, target_node_id)
                   VALUES ('bot-a', 1, 'trigger', 'next', 'end')"""
            )
        self.repo = SQLiteGraphRepository(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def test_append_reply_saves_valid_graph(self):
        self.repo.ensure_draft("bot-a", "owner")
        graph = self.repo.append_action(
            "bot-a", "owner", "message.send_text", {"text": "سلام"}
        )
        validate_definition(graph, build_builtin_registry())
        self.assertEqual(len([n for n in graph.nodes if n.kind == "message.send_text"]), 1)
        self.assertEqual(len(graph.edges), 2)

    def test_condition_creates_two_reachable_branches_and_can_append_after_them(self):
        self.repo.ensure_draft("bot-a", "owner")
        self.repo.append_condition(
            "bot-a", "owner", "message_text", "eq", "سلام", "درود", "متوجه نشدم"
        )
        graph = self.repo.append_action(
            "bot-a", "owner", "message.send_text", {"text": "پایان شاخه"}
        )
        validate_definition(graph, build_builtin_registry())
        condition = next(n for n in graph.nodes if n.kind == "logic.condition")
        outputs = {
            edge.output_key for edge in graph.edges
            if edge.source_node_id == condition.node_id
        }
        self.assertEqual(outputs, {"true", "false"})
        self.assertEqual(len([n for n in graph.nodes if n.kind == "flow.end"]), 2)
        self.assertEqual(len([n for n in graph.nodes if n.config.get("text") == "پایان شاخه"]), 2)

    def test_publish_updates_active_version_and_next_edit_clones_published_graph(self):
        self.repo.ensure_draft("bot-a", "owner")
        self.repo.append_action("bot-a", "owner", "message.send_text", {"text": "v1"})
        version = self.repo.publish("bot-a", "owner")
        self.assertEqual(version, 1)
        next_draft = self.repo.ensure_draft("bot-a", "owner")
        self.assertEqual(next_draft.version, 2)
        self.assertTrue(any(node.config.get("text") == "v1" for node in next_draft.nodes))
        with managed_connection(self.db) as con:
            bot = con.execute("SELECT active_version FROM bots WHERE bot_id='bot-a'").fetchone()
            rows = con.execute(
                "SELECT version, version_status FROM bot_versions WHERE bot_id='bot-a' ORDER BY version"
            ).fetchall()
        self.assertEqual(bot["active_version"], 1)
        self.assertEqual([(r["version"], r["version_status"]) for r in rows],
                         [(1, "published"), (2, "draft")])

    def test_owner_isolation_prevents_edit_and_publish(self):
        self.repo.ensure_draft("bot-a", "owner")
        with self.assertRaises(GraphRepositoryError):
            self.repo.get_draft("bot-a", "intruder")
        with self.assertRaises(GraphRepositoryError):
            self.repo.publish("bot-a", "intruder")

    def test_invalid_draft_cannot_be_published(self):
        draft = self.repo.ensure_draft("bot-a", "owner")
        invalid = type(draft)(
            draft.bot_id, draft.version, "missing", draft.nodes, draft.edges
        )
        self.repo.save_draft(invalid, "owner")
        with self.assertRaises(GraphValidationError):
            self.repo.publish("bot-a", "owner")
        with managed_connection(self.db) as con:
            bot = con.execute("SELECT active_version FROM bots WHERE bot_id='bot-a'").fetchone()
            status = con.execute(
                "SELECT version_status FROM bot_versions WHERE bot_id='bot-a' AND version=1"
            ).fetchone()
        self.assertIsNone(bot["active_version"])
        self.assertEqual(status["version_status"], "draft")


if __name__ == "__main__":
    unittest.main()
