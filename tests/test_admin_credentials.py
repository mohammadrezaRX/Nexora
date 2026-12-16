import tempfile
import unittest
from pathlib import Path

from src.storage.admin_credentials import (
    AdminCredentialError,
    SQLiteAdminCredentialStore,
)
from src.storage.admin_panel import AdminPanelStore
from src.storage.database import initialize_database, managed_connection, transaction


class AdminCredentialStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "nexora.sqlite3"
        initialize_database(self.database)
        with transaction(self.database) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
            connection.execute(
                "INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id) "
                "VALUES ('bot-a', 'owner', 'Bot A', 'platform-a')"
            )
        self.store = SQLiteAdminCredentialStore(self.database)

    def tearDown(self):
        self.temp.cleanup()

    def test_code_is_hashed_and_verified_per_bot(self):
        code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        self.store.set_code("bot-a", code)
        self.assertTrue(self.store.verify_code("bot-a", code))
        self.assertFalse(self.store.verify_code("bot-a", code + "x"))
        with transaction(self.database) as connection:
            row = connection.execute(
                "SELECT code_hash, code_salt FROM bot_admin_credentials WHERE bot_id='bot-a'"
            ).fetchone()
        self.assertNotEqual(bytes(row["code_hash"]), code.encode("ascii"))
        self.assertEqual(len(bytes(row["code_salt"])), 16)

    def test_invalid_or_short_codes_are_rejected(self):
        with self.assertRaises(AdminCredentialError):
            self.store.set_code("bot-a", "short")
        with self.assertRaises(AdminCredentialError):
            self.store.set_code("bot-a", "x" * 32 + "!")

    def test_temporary_lockout_expires_and_owner_can_reauthenticate(self):
        code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        self.store.set_code("bot-a", code)
        for _ in range(5):
            self.assertFalse(self.store.verify_code("bot-a", "WrongCode_0123456789-abcdefghijkLMNOPQ"))
        self.assertFalse(self.store.verify_code("bot-a", code))
        with transaction(self.database) as connection:
            connection.execute(
                "UPDATE bot_admin_credentials SET locked_until=datetime('now', '-1 minute') "
                "WHERE bot_id='bot-a'"
            )
        self.assertTrue(self.store.verify_code("bot-a", code))

    def test_owner_transfer_changes_owner_and_rotates_code_atomically(self):
        old_code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        new_code = "N3wC0de_0123456789-abcdefghijkLMNOPQR"
        self.store.set_code("bot-a", old_code)
        panel = AdminPanelStore(self.database)
        token = panel.create_transfer_request("bot-a", "owner", "new-owner")

        self.assertIsNone(self.store.accept_owner_transfer(
            "bot-a", "wrong-owner", token, new_code
        ))
        with managed_connection(self.database) as connection:
            current_owner = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id='bot-a'"
            ).fetchone()["owner_user_id"]
        self.assertEqual(current_owner, "owner")
        self.assertTrue(self.store.verify_code("bot-a", old_code))

        self.assertEqual(
            self.store.accept_owner_transfer("bot-a", "new-owner", token, new_code),
            "owner",
        )
        with managed_connection(self.database) as connection:
            current_owner = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id='bot-a'"
            ).fetchone()["owner_user_id"]
        self.assertEqual(current_owner, "new-owner")
        self.assertFalse(self.store.verify_code("bot-a", old_code))
        self.assertTrue(self.store.verify_code("bot-a", new_code))
        self.assertIsNone(self.store.accept_owner_transfer(
            "bot-a", "new-owner", token, new_code
        ))

    def test_deactivation_disables_existing_code(self):
        code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        self.store.set_code("bot-a", code)
        self.assertTrue(self.store.set_active("bot-a", False))
        self.assertFalse(self.store.verify_code("bot-a", code))


if __name__ == "__main__":
    unittest.main()
