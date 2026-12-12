import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from src.engine.graph_repository import SQLiteGraphRepository
from src.engine.nxb_package import HEADER, NxbPackageError, decode_nxb, import_nxb_to_draft, import_nxb_bytes_to_draft
from src.storage.database import initialize_database, transaction


def make_package(document):
    payload = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return HEADER.pack(b"NXB1", 1, len(payload), digest) + payload


def sample_document():
    return {
        "format": "NEXORA",
        "schemaVersion": 1,
        "engineContractVersion": 2,
        "entryNodeId": "start",
        "nodes": [
            {"id": "start", "kind": "trigger.message", "config": {}},
            {"id": "reply", "kind": "message.send_text", "config": {"text": "سلام"}},
            {"id": "finish", "kind": "flow.end", "config": {}},
        ],
        "edges": [
            {"from": "start", "output": "next", "to": "reply"},
            {"from": "reply", "output": "next", "to": "finish"},
        ],
        "layout": [],
    }


class NxbPackageTests(unittest.TestCase):
    def test_valid_package_decodes_to_engine_graph(self):
        graph = decode_nxb(make_package(sample_document()))
        self.assertEqual(graph.entry_node_id, "start")
        self.assertEqual(len(graph.nodes), 3)
        self.assertEqual(graph.nodes[1].config["text"], "سلام")

    def test_checksum_mismatch_is_rejected(self):
        package = bytearray(make_package(sample_document()))
        package[-1] ^= 1
        with self.assertRaises(NxbPackageError):
            decode_nxb(bytes(package))

    def test_unknown_engine_contract_is_rejected(self):
        document = sample_document()
        document["engineContractVersion"] = 99
        with self.assertRaises(NxbPackageError):
            decode_nxb(make_package(document))

    def test_invalid_graph_is_rejected(self):
        document = sample_document()
        document["edges"].pop()
        with self.assertRaises(NxbPackageError):
            decode_nxb(make_package(document))

    def test_bytes_import_uses_same_validation_and_draft_path(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "bot.sqlite3"
            initialize_database(database)
            with transaction(database) as connection:
                connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
                connection.execute("""INSERT INTO bots
                    (bot_id, owner_user_id, display_name, platform_bot_id, status)
                    VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'disabled')""")
            repository = SQLiteGraphRepository(database)
            imported = import_nxb_bytes_to_draft(make_package(sample_document()), repository, "bot-a", "owner")
            self.assertEqual(len(imported.nodes), 3)
            self.assertEqual(len(repository.get_draft("bot-a", "owner").nodes), 3)

    def test_import_saves_only_a_draft_for_disabled_owner_bot(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            database = root / "bot.sqlite3"
            package = root / "demo.nxb"
            initialize_database(database)
            with transaction(database) as connection:
                connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
                connection.execute(
                    """INSERT INTO bots
                       (bot_id, owner_user_id, display_name, platform_bot_id, status)
                       VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'disabled')"""
                )
            package.write_bytes(make_package(sample_document()))
            repository = SQLiteGraphRepository(database)

            imported = import_nxb_to_draft(package, repository, "bot-a", "owner")
            saved = repository.get_draft("bot-a", "owner")
            self.assertEqual(imported.version, 1)
            self.assertEqual(saved.entry_node_id, "start")
            self.assertEqual(len(saved.nodes), 3)
            with transaction(database) as connection:
                bot = connection.execute(
                    "SELECT status, active_version FROM bots WHERE bot_id='bot-a'"
                ).fetchone()
                version = connection.execute(
                    "SELECT version_status FROM bot_versions WHERE bot_id='bot-a' AND version=1"
                ).fetchone()
            self.assertEqual(bot["status"], "disabled")
            self.assertIsNone(bot["active_version"])
            self.assertEqual(version["version_status"], "draft")


if __name__ == "__main__":
    unittest.main()
