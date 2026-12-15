import tempfile
import unittest
from pathlib import Path

from src.storage.admin_credentials import (
    AdminCredentialError,
    SQLiteAdminCredentialStore,
)
from src.storage.database import initialize_database, transaction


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

    def test_deactivation_disables_existing_code(self):
        code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        self.store.set_code("bot-a", code)
        self.assertTrue(self.store.set_active("bot-a", False))
        self.assertFalse(self.store.verify_code("bot-a", code))


if __name__ == "__main__":
    unittest.main()
