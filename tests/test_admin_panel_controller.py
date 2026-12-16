import tempfile
import unittest
from pathlib import Path

from src.app.admin_panel import AdminPanelController
from src.engine.models import BotDefinition, Node
from src.security.admin_protocol import format_admin_command, parse_admin_command
from src.storage.access_control import SQLiteAccessControlStore
from src.storage.admin_credentials import SQLiteAdminCredentialStore
from src.storage.admin_panel import AdminPanelStore
from src.storage.database import initialize_database, transaction


class FakeClient:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text, kwargs))
        return "message-id"


class FakeEngine:
    owner_user_id = "owner-a"


class AdminPanelControllerTests(unittest.IsolatedAsyncioTestCase):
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
        self.access = SQLiteAccessControlStore(self.database)
        self.sessions = AdminPanelStore(self.database)
        self.credentials = SQLiteAdminCredentialStore(self.database)
        self.panel = AdminPanelController(self.database, self.access, self.sessions, self.credentials)
        self.client = FakeClient()
        self.engine = FakeEngine()
        self.definition = BotDefinition(
            bot_id="bot-a", version=1, entry_node_id="start",
            nodes=(Node("start", "trigger.message", {
                "admin": {"enabled": True, "features": ["accounts", "permissions", "owner_transfer"]}
            }),),
            edges=(),
        )

    def tearDown(self):
        self.temp.cleanup()

    async def test_open_requires_private_owner_and_correct_code(self):
        code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        self.credentials.set_code("bot-a", code)
        command = parse_admin_command(format_admin_command("ADMIN", "OPEN", code))
        self.assertTrue(await self.panel.handle_command(
            "bot-a", "not-owner", "someone", command, self.definition, self.client, self.engine
        ))
        self.assertFalse(self.client.sent)

        self.assertTrue(await self.panel.handle_command(
            "bot-a", "owner-a", "owner-a", command, self.definition, self.client, self.engine
        ))
        self.assertEqual(self.client.sent[-1][0], "owner-a")
        keypad = self.client.sent[-1][2]["chat_keypad"]["rows"]
        self.assertIn("nxadmin:accounts", [
            button["id"] for row in keypad for button in row["buttons"]
        ])

    async def test_disabling_start_panel_invalidates_old_input_session(self):
        self.sessions.set_session(
            "bot-a", "owner-a", "owner-a", step="await_account_add",
        )
        disabled = BotDefinition(
            bot_id="bot-a", version=2, entry_node_id="start",
            nodes=(Node("start", "trigger.message", {
                "admin": {"enabled": False, "features": []}
            }),),
            edges=(),
        )
        handled = await self.panel.handle_update(
            "bot-a", "owner-a", "owner-a", "staff-1", None,
            disabled, self.client,
        )
        self.assertFalse(handled)
        self.assertIsNone(self.access.get_account("bot-a", "staff-1"))
        self.assertIsNone(self.sessions.get_session("bot-a", "owner-a", "owner-a"))

    async def test_owner_can_cancel_pending_transfer_before_target_accepts(self):
        old_code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        new_code = "N3wC0de_0123456789-abcdefghijkLMNOPQR"
        self.credentials.set_code("bot-a", old_code)
        token = self.sessions.create_transfer_request("bot-a", "owner-a", "owner-b")
        self.sessions.set_session(
            "bot-a", "owner-a", "owner-a", step="menu",
            payload={"features": ["accounts", "permissions", "owner_transfer"]},
        )
        handled = await self.panel.handle_update(
            "bot-a", "owner-a", "owner-a", "", "nxadmin:transfer:cancel",
            self.definition, self.client,
        )
        self.assertTrue(handled)
        self.assertIsNone(self.credentials.accept_owner_transfer(
            "bot-a", "owner-b", token, new_code
        ))
        self.assertEqual(self.panel.current_owner("bot-a"), "owner-a")
        self.assertTrue(self.credentials.verify_code("bot-a", old_code))

    async def test_future_command_module_can_register_without_parser_changes(self):
        async def ping(bot_id, chat_id, sender_id, command, definition, client, engine):
            await client.send_message(chat_id, "pong")
            return True

        self.panel.register_command("ADMIN", "PING", ping)
        command = parse_admin_command(format_admin_command("ADMIN", "PING", "module_payload"))
        self.assertTrue(await self.panel.handle_command(
            "bot-a", "other-user", "other-user", command,
            self.definition, self.client, self.engine,
        ))
        self.assertFalse(self.client.sent)
        self.assertTrue(await self.panel.handle_command(
            "bot-a", "owner-a", "owner-a", command,
            self.definition, self.client, self.engine,
        ))
        self.assertEqual(self.client.sent[-1][1], "pong")

    async def test_transfer_is_two_party_and_rotates_owner_code(self):
        self.credentials.set_code("bot-a", "A9bC_0123456789-abcdefghijkLMNOPQ")
        token = self.sessions.create_transfer_request("bot-a", "owner-a", "owner-b")
        command = parse_admin_command(format_admin_command("OWNER", "ACCEPT", token))
        self.assertTrue(await self.panel.handle_command(
            "bot-a", "owner-b", "owner-b", command, self.definition, self.client, self.engine
        ))
        self.assertEqual(self.engine.owner_user_id, "owner-b")
        self.assertTrue(self.credentials.verify_code(
            "bot-a", self._extract_new_code(self.client.sent[-1][1])
        ))
        self.assertFalse(self.credentials.verify_code(
            "bot-a", "A9bC_0123456789-abcdefghijkLMNOPQ"
        ))

    @staticmethod
    def _extract_new_code(message):
        parsed = parse_admin_command(message.split("کد جدید مالک:\n", 1)[1].split("\n", 1)[0])
        return parsed.payload


if __name__ == "__main__":
    unittest.main()
