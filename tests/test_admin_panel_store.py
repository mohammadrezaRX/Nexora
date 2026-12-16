import tempfile
import unittest
from pathlib import Path

from src.storage.admin_panel import AdminPanelStore
from src.storage.database import initialize_database, managed_connection, transaction


class AdminPanelStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "panel.sqlite3"
        initialize_database(self.database)
        with transaction(self.database) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('owner-a')")
            connection.execute(
                "INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id, status) "
                "VALUES ('bot-a', 'owner-a', 'Bot A', 'platform-a', 'active')"
            )
        self.store = AdminPanelStore(self.database)

    def tearDown(self):
        self.temp.cleanup()

    def test_admin_sessions_are_scoped_by_bot_chat_owner_and_expire(self):
        self.store.set_session("bot-a", "owner-a", "owner-a", step="menu",
                               payload={"features": ["accounts"]})
        self.assertEqual(
            self.store.get_session("bot-a", "owner-a", "owner-a"),
            {"step": "menu", "payload": {"features": ["accounts"]}},
        )
        self.assertIsNone(self.store.get_session("bot-a", "owner-a", "someone-else"))
        with transaction(self.database) as connection:
            connection.execute(
                "UPDATE bot_admin_sessions SET expires_at=datetime('now', '-1 minute') "
                "WHERE bot_id='bot-a' AND chat_id='owner-a'"
            )
        self.assertIsNone(self.store.get_session("bot-a", "owner-a", "owner-a"))
        with managed_connection(self.database) as connection:
            count = connection.execute("SELECT COUNT(*) FROM bot_admin_sessions").fetchone()[0]
        self.assertEqual(count, 0)

    def test_owner_transfer_requires_target_identity_and_one_time_token(self):
        token = self.store.create_transfer_request("bot-a", "owner-a", "owner-b")
        self.assertIsNone(self.store.accept_transfer("bot-a", "wrong-user", token))
        with managed_connection(self.database) as connection:
            current = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id='bot-a'"
            ).fetchone()["owner_user_id"]
        self.assertEqual(current, "owner-a")

        self.assertEqual(self.store.accept_transfer("bot-a", "owner-b", token), "owner-a")
        self.assertIsNone(self.store.accept_transfer("bot-a", "owner-b", token))
        with managed_connection(self.database) as connection:
            current = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id='bot-a'"
            ).fetchone()["owner_user_id"]
        self.assertEqual(current, "owner-b")

    def test_only_latest_transfer_request_can_be_accepted(self):
        first = self.store.create_transfer_request("bot-a", "owner-a", "owner-b")
        second = self.store.create_transfer_request("bot-a", "owner-a", "owner-c")
        self.assertIsNone(self.store.accept_transfer("bot-a", "owner-b", first))
        self.assertEqual(self.store.accept_transfer("bot-a", "owner-c", second), "owner-a")


if __name__ == "__main__":
    unittest.main()
