import tempfile
import unittest
from pathlib import Path

from src.storage.conversation_state import ConversationStateError, SQLiteConversationStateStore
from src.storage.database import initialize_database, transaction


class ConversationStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "state.sqlite3"
        initialize_database(self.db)
        with transaction(self.db) as con:
            con.execute("INSERT INTO users (user_id) VALUES ('owner')")
            con.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id, status)
                   VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'disabled')"""
            )
            con.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id, status)
                   VALUES ('bot-b', 'owner', 'Demo 2', 'platform-b', 'disabled')"""
            )
        self.store = SQLiteConversationStateStore(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def test_state_is_persisted_per_bot_and_chat(self):
        self.store.set("bot-a", "chat-a", "name", "آرمان", 3600)
        self.assertEqual(self.store.load("bot-a", "chat-a"), {"name": "آرمان"})
        self.assertEqual(self.store.load("bot-a", "chat-b"), {})
        self.assertEqual(self.store.load("bot-b", "chat-a"), {})

    def test_delete_removes_only_selected_key(self):
        self.store.set("bot-a", "chat-a", "name", "A", 3600)
        self.store.set("bot-a", "chat-a", "level", 3, 3600)
        self.store.delete("bot-a", "chat-a", "name")
        self.assertEqual(self.store.load("bot-a", "chat-a"), {"level": 3})

    def test_invalid_key_and_ttl_are_rejected(self):
        with self.assertRaises(ConversationStateError):
            self.store.set("bot-a", "chat-a", "not valid", "x", 3600)
        with self.assertRaises(ConversationStateError):
            self.store.set("bot-a", "chat-a", "key", "x", 0)

    def test_non_finite_numbers_are_rejected(self):
        with self.assertRaises(ConversationStateError):
            self.store.set("bot-a", "chat-a", "key", float("nan"), 3600)


    def test_permanent_state_is_kept_until_explicit_delete(self):
        self.store.set("bot-a", "chat-a", "permanent_note", "keep", None)
        self.assertEqual(self.store.load("bot-a", "chat-a"), {"permanent_note": "keep"})
        self.store.delete("bot-a", "chat-a", "permanent_note")
        self.assertEqual(self.store.load("bot-a", "chat-a"), {})


if __name__ == "__main__":
    unittest.main()
