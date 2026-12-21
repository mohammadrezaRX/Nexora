import tempfile
import unittest
from pathlib import Path

from src.storage.database import initialize_database, transaction
from src.storage.record_store import GenericRecordError, SQLiteGenericRecordStore


class GenericRecordStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "records.sqlite3"
        initialize_database(self.db)
        with transaction(self.db) as con:
            con.execute("INSERT INTO users (user_id) VALUES ('owner')")
            for bot_id, platform_id in (("bot-a", "platform-a"), ("bot-b", "platform-b")):
                con.execute(
                    """INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id)
                       VALUES (?, 'owner', 'Demo', ?)""",
                    (bot_id, platform_id),
                )
        self.store = SQLiteGenericRecordStore(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def test_upsert_get_update_delete_and_list(self):
        created = self.store.upsert("bot-a", "chat-a", "tickets", "T-1", {"status": "open", "priority": 2})
        self.assertEqual(created["fields"]["status"], "open")
        updated = self.store.update("bot-a", "chat-a", "tickets", "T-1", {"status": "closed"})
        self.assertEqual(updated["fields"], {"status": "closed", "priority": 2})
        self.assertEqual(self.store.get("bot-a", "chat-a", "tickets", "T-1")["fields"]["priority"], 2)
        self.assertEqual(len(self.store.list("bot-a", "chat-a", "tickets")), 1)
        self.assertTrue(self.store.delete("bot-a", "chat-a", "tickets", "T-1"))
        self.assertFalse(self.store.delete("bot-a", "chat-a", "tickets", "T-1"))
        self.assertIsNone(self.store.get("bot-a", "chat-a", "tickets", "T-1"))

    def test_records_are_isolated_by_bot_chat_and_collection(self):
        self.store.upsert("bot-a", "chat-a", "orders", "1", {"total": 10})
        self.assertIsNone(self.store.get("bot-b", "chat-a", "orders", "1"))
        self.assertIsNone(self.store.get("bot-a", "chat-b", "orders", "1"))
        self.assertIsNone(self.store.get("bot-a", "chat-a", "members", "1"))

    def test_invalid_collection_field_and_size_are_rejected(self):
        with self.assertRaises(GenericRecordError):
            self.store.upsert("bot-a", "chat-a", "bad collection", "1", {})
        with self.assertRaises(GenericRecordError):
            self.store.upsert("bot-a", "chat-a", "items", "1", {"bad field": 1})
        with self.assertRaises(GenericRecordError):
            self.store.upsert("bot-a", "chat-a", "items", "1", {"x": "x" * 17000})

    def test_prune_older_than_days_removes_expired_group_activity(self):
        self.store.upsert("bot-a", "chat-a", "group_activity", "old", {"event": "message"})
        self.store.upsert("bot-a", "chat-a", "group_activity", "new", {"event": "message"})
        with transaction(self.db) as con:
            con.execute(
                """UPDATE generic_records SET created_at=datetime('now', '-40 days')
                   WHERE bot_id='bot-a' AND chat_id='chat-a'
                     AND collection='group_activity' AND record_id='old'"""
            )
        removed = self.store.prune_older_than_days("bot-a", "chat-a", "group_activity", 30)
        self.assertEqual(removed, 1)
        self.assertIsNone(self.store.get("bot-a", "chat-a", "group_activity", "old"))
        self.assertIsNotNone(self.store.get("bot-a", "chat-a", "group_activity", "new"))

    def test_update_missing_record_returns_none(self):
        self.assertIsNone(self.store.update("bot-a", "chat-a", "orders", "missing", {"status": "x"}))


if __name__ == "__main__":
    unittest.main()
