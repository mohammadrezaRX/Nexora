import tempfile
import unittest
from pathlib import Path

from src.storage.admin_panel import AdminPanelStore
from src.storage.admin_credentials import SQLiteAdminCredentialStore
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
        self.credentials = SQLiteAdminCredentialStore(self.database)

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

    def test_owner_transfer_requires_target_identity_and_rotates_code(self):
        old_code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        new_code = "N3wC0de_0123456789-abcdefghijkLMNOPQR"
        self.credentials.set_code("bot-a", old_code)
        token = self.store.create_transfer_request("bot-a", "owner-a", "owner-b")

        self.assertIsNone(self.credentials.accept_owner_transfer(
            "bot-a", "wrong-user", token, new_code
        ))
        with managed_connection(self.database) as connection:
            current = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id='bot-a'"
            ).fetchone()["owner_user_id"]
        self.assertEqual(current, "owner-a")
        self.assertTrue(self.credentials.verify_code("bot-a", old_code))

        self.assertEqual(
            self.credentials.accept_owner_transfer("bot-a", "owner-b", token, new_code),
            "owner-a",
        )
        self.assertIsNone(self.credentials.accept_owner_transfer(
            "bot-a", "owner-b", token, new_code
        ))
        with managed_connection(self.database) as connection:
            current = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id='bot-a'"
            ).fetchone()["owner_user_id"]
        self.assertEqual(current, "owner-b")
        self.assertFalse(self.credentials.verify_code("bot-a", old_code))
        self.assertTrue(self.credentials.verify_code("bot-a", new_code))

    def test_only_latest_transfer_request_can_be_accepted(self):
        first = self.store.create_transfer_request("bot-a", "owner-a", "owner-b")
        second = self.store.create_transfer_request("bot-a", "owner-a", "owner-c")
        code = "N3wC0de_0123456789-abcdefghijkLMNOPQR"
        self.assertIsNone(self.credentials.accept_owner_transfer(
            "bot-a", "owner-b", first, code
        ))
        self.assertEqual(
            self.credentials.accept_owner_transfer("bot-a", "owner-c", second, code),
            "owner-a",
        )


if __name__ == "__main__":
    unittest.main()
