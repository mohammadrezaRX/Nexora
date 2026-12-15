import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from src.engine.graph_repository import SQLiteGraphRepository
from src.engine.nxb_package import HEADER, NxbPackageError, decode_nxb, import_nxb_to_draft, import_nxb_bytes_to_draft
from src.storage.database import initialize_database, transaction
from src.storage.file_store import SQLiteFileStore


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
    def test_contract_v2_remains_supported(self):
        document = sample_document()
        document["engineContractVersion"] = 2
        graph = decode_nxb(make_package(document))
        self.assertEqual(graph.entry_node_id, "start")

    def test_contract_v3_imports_input_capture_branch_graph(self):
        document = {
            "format": "NEXORA",
            "schemaVersion": 1,
            "engineContractVersion": 3,
            "entryNodeId": "start",
            "nodes": [
                {"id": "start", "kind": "trigger.message", "config": {}},
                {"id": "capture", "kind": "input.capture", "config": {
                    "variable": "full_name",
                    "prompt": "نام را وارد کن",
                    "ttl_seconds": 86400,
                    "input_type": "text",
                    "min_length": 2,
                    "max_length": 80,
                    "invalid_message": "نام معتبر نیست",
                }},
                {"id": "ok", "kind": "flow.end", "config": {}},
                {"id": "wait", "kind": "flow.end", "config": {}},
                {"id": "invalid", "kind": "flow.end", "config": {}},
            ],
            "edges": [
                {"from": "start", "output": "next", "to": "capture"},
                {"from": "capture", "output": "captured", "to": "ok"},
                {"from": "capture", "output": "waiting", "to": "wait"},
                {"from": "capture", "output": "invalid", "to": "invalid"},
            ],
            "layout": [],
        }
        graph = decode_nxb(make_package(document))
        self.assertEqual(graph.nodes[1].kind, "input.capture")
        self.assertEqual(len(graph.edges), 4)

    def test_contract_v4_imports_keypad_graph(self):
        document = {
            "format": "NEXORA",
            "schemaVersion": 1,
            "engineContractVersion": 4,
            "entryNodeId": "start",
            "nodes": [
                {"id": "start", "kind": "trigger.message", "config": {}},
                {"id": "keypad", "kind": "message.send_keypad", "config": {
                    "text": "انتخاب کن",
                    "rows": [["شروع", "راهنما"], ["پشتیبانی"]],
                }},
                {"id": "remove", "kind": "message.remove_keypad", "config": {}},
                {"id": "end", "kind": "flow.end", "config": {}},
            ],
            "edges": [
                {"from": "start", "output": "next", "to": "keypad"},
                {"from": "keypad", "output": "next", "to": "remove"},
                {"from": "remove", "output": "next", "to": "end"},
            ],
            "layout": [],
        }
        graph = decode_nxb(make_package(document))
        self.assertEqual(graph.nodes[1].kind, "message.send_keypad")
        self.assertEqual(graph.nodes[2].kind, "message.remove_keypad")
        self.assertEqual(graph.nodes[1].config["rows"], [["شروع", "راهنما"], ["پشتیبانی"]])

    def test_contract_v5_preserves_custom_button_ids_for_callback_routing(self):
        document = {
            "format": "NEXORA",
            "schemaVersion": 1,
            "engineContractVersion": 5,
            "entryNodeId": "start",
            "nodes": [
                {"id": "start", "kind": "trigger.message", "config": {}},
                {"id": "check", "kind": "logic.condition", "config": {
                    "variable": "button_id", "operator": "eq", "value": "login_button",
                }},
                {"id": "keypad", "kind": "message.send_keypad", "config": {
                    "text": "انتخاب کن",
                    "rows": [["ورود", "راهنما"], ["پشتیبانی"]],
                    "button_ids": [["login_button", "help_page"], ["support_request"]],
                }},
                {"id": "login", "kind": "message.send_text", "config": {"text": "login route"}},
                {"id": "end", "kind": "flow.end", "config": {}},
            ],
            "edges": [
                {"from": "start", "output": "next", "to": "check"},
                {"from": "check", "output": "true", "to": "login"},
                {"from": "check", "output": "false", "to": "keypad"},
                {"from": "login", "output": "next", "to": "end"},
                {"from": "keypad", "output": "next", "to": "end"},
            ],
            "layout": [],
        }

        graph = decode_nxb(make_package(document))
        keypad = next(node for node in graph.nodes if node.kind == "message.send_keypad")
        condition = next(node for node in graph.nodes if node.kind == "logic.condition")
        self.assertEqual(keypad.config["button_ids"], [
            ["login_button", "help_page"], ["support_request"],
        ])
        self.assertEqual(condition.config["variable"], "button_id")
        self.assertEqual(condition.config["value"], "login_button")

    def test_contract_v5_rejects_duplicate_button_ids_in_package(self):
        document = {
            "format": "NEXORA",
            "schemaVersion": 1,
            "engineContractVersion": 5,
            "entryNodeId": "start",
            "nodes": [
                {"id": "start", "kind": "trigger.message", "config": {}},
                {"id": "keypad", "kind": "message.send_keypad", "config": {
                    "text": "انتخاب کن",
                    "rows": [["ورود", "ورود دوم"]],
                    "button_ids": [["same_id", "same_id"]],
                }},
                {"id": "end", "kind": "flow.end", "config": {}},
            ],
            "edges": [
                {"from": "start", "output": "next", "to": "keypad"},
                {"from": "keypad", "output": "next", "to": "end"},
            ],
            "layout": [],
        }
        with self.assertRaises(NxbPackageError):
            decode_nxb(make_package(document))

    def test_contract_v7_supports_generic_structured_store_block(self):
        document = {
            "format": "NEXORA",
            "schemaVersion": 1,
            "engineContractVersion": 7,
            "entryNodeId": "start",
            "nodes": [
                {"id": "start", "kind": "trigger.message", "config": {}},
                {"id": "save", "kind": "data.store", "config": {
                    "operation": "create",
                    "collection": "support_requests",
                    "scope": "user",
                    "fields": {"subject": "{{message_text}}", "status": "open"},
                    "id_variable": "request_id",
                    "field_variables": {},
                    "record_id": "",
                    "id_prefix": "NX-",
                    "result_variable": "",
                    "limit": 50,
                }},
                {"id": "end", "kind": "flow.end", "config": {}},
            ],
            "edges": [
                {"from": "start", "output": "next", "to": "save"},
                {"from": "save", "output": "success", "to": "end"},
            ],
            "layout": [],
        }
        graph = decode_nxb(make_package(document))
        self.assertEqual(graph.nodes[1].kind, "data.store")
        self.assertEqual(graph.nodes[1].config["collection"], "support_requests")

    def test_valid_package_decodes_to_engine_graph(self):
        graph = decode_nxb(make_package(sample_document()))
        self.assertEqual(graph.entry_node_id, "start")
        self.assertEqual(len(graph.nodes), 3)
        self.assertEqual(graph.nodes[1].config["text"], "سلام")

    def test_project_assets_decode_with_verified_hash(self):
        document = sample_document()
        content = b"small-project-asset"
        digest = hashlib.sha256(content).hexdigest()
        document["projectFiles"] = [{
            "assetId": digest,
            "filename": "guide.txt",
            "mimeType": "text/plain",
            "sha256": digest,
            "dataBase64": base64.b64encode(content).decode("ascii"),
        }]
        decoded = decode_nxb(make_package(document))
        self.assertEqual(len(decoded.assets), 1)
        self.assertEqual(decoded.assets[0].data, content)
        self.assertEqual(decoded.assets[0].filename, "guide.txt")

    def test_project_asset_checksum_mismatch_is_rejected(self):
        document = sample_document()
        content = b"project-asset"
        digest = hashlib.sha256(content).hexdigest()
        document["projectFiles"] = [{
            "assetId": digest,
            "filename": "guide.txt",
            "mimeType": "text/plain",
            "sha256": "0" * 64,
            "dataBase64": base64.b64encode(content).decode("ascii"),
        }]
        with self.assertRaises(NxbPackageError):
            decode_nxb(make_package(document))

    def test_file_project_node_must_reference_packaged_asset(self):
        document = sample_document()
        document["nodes"].insert(1, {
            "id": "project_file", "kind": "file.project",
            "config": {"asset_id": "a" * 64, "variable": "logo"},
        })
        document["edges"] = [
            {"from": "start", "output": "next", "to": "project_file"},
            {"from": "project_file", "output": "success", "to": "reply"},
            {"from": "project_file", "output": "not_found", "to": "finish"},
            {"from": "reply", "output": "next", "to": "finish"},
        ]
        with self.assertRaises(NxbPackageError):
            decode_nxb(make_package(document))

    def test_import_persists_project_assets_to_bot_file_store(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "bot.sqlite3"
            initialize_database(database)
            with transaction(database) as connection:
                connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
                connection.execute("""INSERT INTO bots
                    (bot_id, owner_user_id, display_name, platform_bot_id, status)
                    VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'disabled')""")
            content = b"project-logo-bytes"
            digest = hashlib.sha256(content).hexdigest()
            document = sample_document()
            document["projectFiles"] = [{
                "assetId": digest, "filename": "logo.bin",
                "mimeType": "application/octet-stream", "sha256": digest,
                "dataBase64": base64.b64encode(content).decode("ascii"),
            }]
            repository = SQLiteGraphRepository(database)
            imported = import_nxb_bytes_to_draft(
                make_package(document), repository, "bot-a", "owner"
            )
            self.assertEqual(imported.assets[0].asset_id, digest)
            store = SQLiteFileStore(database)
            items = store.list_files("bot-a", "bot", None)
            self.assertEqual(len(items), 1)
            metadata = store.get_metadata("bot-a", items[0]["file_id"])
            self.assertEqual(store.read_bytes(metadata), content)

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


    def test_import_history_is_recorded_and_only_imported_draft_can_be_published(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "bot.sqlite3"
            package = make_package(sample_document())
            initialize_database(database)
            with transaction(database) as connection:
                connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
                connection.execute(
                    """INSERT INTO bots
                       (bot_id, owner_user_id, display_name, platform_bot_id, status)
                       VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'disabled')"""
                )
            repository = SQLiteGraphRepository(database)

            imported = import_nxb_bytes_to_draft(
                package, repository, "bot-a", "owner", file_name="flow.nxb"
            )
            pending = repository.pending_nxb_import("bot-a", "owner")
            self.assertIsNotNone(pending)
            self.assertEqual(pending["version"], imported.version)
            self.assertEqual(pending["file_name"], "flow.nxb")
            self.assertEqual(pending["package_size"], len(package))
            self.assertEqual(pending["node_count"], 3)
            self.assertEqual(pending["edge_count"], 2)
            self.assertEqual(pending["package_sha256"], hashlib.sha256(package).hexdigest())

            published_version = repository.publish_imported_draft(
                "bot-a", "owner", imported.version
            )
            self.assertEqual(published_version, imported.version)
            self.assertIsNone(repository.pending_nxb_import("bot-a", "owner"))
            with transaction(database) as connection:
                bot = connection.execute(
                    "SELECT status, active_version FROM bots WHERE bot_id='bot-a'"
                ).fetchone()
                version = connection.execute(
                    "SELECT version_status FROM bot_versions WHERE bot_id='bot-a' AND version=?",
                    (imported.version,),
                ).fetchone()
                audit = connection.execute(
                    "SELECT file_name, published_at FROM nxb_imports WHERE bot_id='bot-a' AND version=?",
                    (imported.version,),
                ).fetchone()
            self.assertEqual(bot["status"], "disabled")
            self.assertEqual(bot["active_version"], imported.version)
            self.assertEqual(version["version_status"], "published")
            self.assertEqual(audit["file_name"], "flow.nxb")
            self.assertIsNotNone(audit["published_at"])

    def test_nxb_import_requires_disabled_bot(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "bot.sqlite3"
            initialize_database(database)
            with transaction(database) as connection:
                connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
                connection.execute(
                    """INSERT INTO bots
                       (bot_id, owner_user_id, display_name, platform_bot_id, status)
                       VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'active')"""
                )
                connection.execute(
                    """INSERT INTO bot_versions (bot_id, version, entry_node_id, version_status)
                       VALUES ('bot-a', 1, 'start', 'published')"""
                )
                connection.execute("UPDATE bots SET active_version=1 WHERE bot_id='bot-a'")
            repository = SQLiteGraphRepository(database)
            with self.assertRaises(RuntimeError):
                import_nxb_bytes_to_draft(
                    make_package(sample_document()), repository, "bot-a", "owner"
                )

    def test_import_does_not_create_history_when_package_is_invalid(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "bot.sqlite3"
            initialize_database(database)
            with transaction(database) as connection:
                connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
                connection.execute(
                    """INSERT INTO bots
                       (bot_id, owner_user_id, display_name, platform_bot_id, status)
                       VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'disabled')"""
                )
            repository = SQLiteGraphRepository(database)
            with self.assertRaises(NxbPackageError):
                import_nxb_bytes_to_draft(b"not an NXB", repository, "bot-a", "owner")
            with transaction(database) as connection:
                count = connection.execute("SELECT COUNT(*) FROM nxb_imports").fetchone()[0]
            self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
