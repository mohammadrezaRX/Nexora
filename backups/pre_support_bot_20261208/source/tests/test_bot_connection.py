import tempfile
import unittest
from pathlib import Path

from src.app.bot_connection import BotConnectionError, BotConnectionService
from src.security.credential_vault import WindowsDPAPIVault, UnsupportedCredentialPlatform
from src.storage.database import initialize_database, managed_connection, transaction


class FakeVault:
    def __init__(self):
        self.items = {}

    def save(self, key, value):
        self.items[key] = value

    def delete(self, key):
        self.items.pop(key, None)


class FakeClient:
    identity = {"bot_id": "platform-123", "username": "sample_bot"}
    failure = None

    def __init__(self, token):
        self.token = token

    async def get_me(self):
        if self.failure:
            raise self.failure
        return self.identity


class BotConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "test.sqlite3"
        initialize_database(self.db)
        self.vault = FakeVault()
        self.service = BotConnectionService(self.db, self.vault, FakeClient)
        FakeClient.identity = {"bot_id": "platform-123", "username": "sample_bot"}
        FakeClient.failure = None
        self.add_draft("chat-1", "user-1", "My test bot")

    async def asyncTearDown(self):
        self.temp.cleanup()

    def add_draft(self, chat, owner, name):
        with transaction(self.db) as con:
            con.execute("""INSERT INTO bot_creation_sessions
                (chat_id, owner_user_id, step, display_name)
                VALUES (?, ?, 'awaiting_token', ?)""", (chat, owner, name))

    async def test_valid_token_creates_disabled_bot_and_initial_graph(self):
        result = await self.service.connect_pending_draft("chat-1", "valid-token")
        self.assertEqual(result.platform_bot_id, "platform-123")
        self.assertEqual(result.username, "sample_bot")
        self.assertEqual(self.vault.items[next(iter(self.vault.items))], "valid-token")
        self.assertNotIn(b"valid-token", self.db.read_bytes())
        with managed_connection(self.db) as con:
            bot = con.execute("SELECT * FROM bots WHERE bot_id=?", (result.bot_id,)).fetchone()
            version = con.execute("SELECT * FROM bot_versions WHERE bot_id=?", (result.bot_id,)).fetchone()
            nodes = con.execute("SELECT node_kind FROM bot_nodes WHERE bot_id=?", (result.bot_id,)).fetchall()
            edge = con.execute("SELECT * FROM bot_edges WHERE bot_id=?", (result.bot_id,)).fetchone()
            draft = con.execute("SELECT 1 FROM bot_creation_sessions WHERE chat_id='chat-1'").fetchone()
        self.assertEqual(bot["status"], "disabled")
        self.assertTrue(bot["credential_id"])
        self.assertEqual(version["version_status"], "draft")
        self.assertEqual({row["node_kind"] for row in nodes}, {"trigger.message", "flow.end"})
        self.assertEqual(edge["output_key"], "next")
        self.assertIsNone(draft)

    async def test_invalid_api_token_keeps_draft_and_saves_no_secret(self):
        from src.rubika.client import RubikaAPIError
        FakeClient.failure = RubikaAPIError("Rubika rejected the API request; verify the token and API status.")
        with self.assertRaises(BotConnectionError):
            await self.service.connect_pending_draft("chat-1", "bad-token")
        self.assertEqual(self.vault.items, {})
        with managed_connection(self.db) as con:
            self.assertIsNotNone(con.execute("SELECT 1 FROM bot_creation_sessions WHERE chat_id='chat-1'").fetchone())

    async def test_duplicate_platform_bot_is_rejected_and_vault_entry_removed(self):
        await self.service.connect_pending_draft("chat-1", "token-one")
        self.add_draft("chat-2", "user-2", "Duplicate bot")
        with self.assertRaises(BotConnectionError):
            await self.service.connect_pending_draft("chat-2", "token-two")
        self.assertEqual(len(self.vault.items), 1)
        with managed_connection(self.db) as con:
            self.assertIsNotNone(con.execute("SELECT 1 FROM bot_creation_sessions WHERE chat_id='chat-2'").fetchone())

    async def test_same_owner_duplicate_explains_existing_bot_and_status(self):
        await self.service.connect_pending_draft("chat-1", "token-one")
        self.add_draft("chat-2", "user-1", "Another name")
        with self.assertRaisesRegex(BotConnectionError, "My test bot.*غیرفعال"):
            await self.service.connect_pending_draft("chat-2", "token-two")
        self.assertEqual(len(self.vault.items), 1)
        with managed_connection(self.db) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM bots").fetchone()[0], 1)
            self.assertIsNotNone(con.execute(
                "SELECT 1 FROM bot_creation_sessions WHERE chat_id='chat-2'"
            ).fetchone())

    async def test_owner_cannot_register_an_eleventh_bot(self):
        with transaction(self.db) as con:
            con.execute("INSERT INTO users (user_id) VALUES ('user-1')")
            for index in range(10):
                con.execute(
                    """INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id, status)
                       VALUES (?, 'user-1', ?, ?, 'disabled')""",
                    (f"existing-{index}", f"Bot {index}", f"platform-{index}"),
                )
        with self.assertRaisesRegex(BotConnectionError, "۱۰ ربات"):
            await self.service.connect_pending_draft("chat-1", "valid-token")
        with managed_connection(self.db) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM bots WHERE owner_user_id='user-1'").fetchone()[0], 10)

    async def test_unknown_or_wrong_stage_draft_is_rejected(self):
        with self.assertRaises(BotConnectionError):
            await self.service.connect_pending_draft("missing", "token")


class WindowsVaultTests(unittest.TestCase):
    def test_dpapi_round_trip_or_explicitly_reports_unsupported_platform(self):
        with tempfile.TemporaryDirectory() as directory:
            vault = WindowsDPAPIVault(Path(directory))
            if __import__("sys").platform != "win32":
                with self.assertRaises(UnsupportedCredentialPlatform):
                    vault.save("12345678-1234-1234-1234-123456789abc", "secret")
            else:
                key = "12345678-1234-1234-1234-123456789abc"
                vault.save(key, "secret-value")
                self.assertEqual(vault.load(key), "secret-value")
                self.assertNotEqual(vault._path(key).read_bytes(), b"secret-value")
                vault.delete(key)
                self.assertFalse(vault._path(key).exists())


if __name__ == "__main__":
    unittest.main()
