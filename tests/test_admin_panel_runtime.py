import json
import tempfile
import unittest
from pathlib import Path

from src.app.bot_runtime import ActiveBotRuntime
from src.rubika.models import RubikaUpdate
from src.security.admin_protocol import format_admin_command, parse_admin_command
from src.storage.database import initialize_database, transaction


class FakeVault:
    def __init__(self):
        self.items = {}

    def load(self, credential_id):
        return self.items[credential_id]


class FakeClient:
    def __init__(self, token):
        self.token = token
        self.sent = []

    async def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text, kwargs))
        return f"message-{len(self.sent)}"


class AdminPanelRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "admin-runtime.sqlite3"
        initialize_database(self.database)
        self.vault = FakeVault()
        self.vault.items["admin-credential"] = "rubika-token"
        self.clients = []

        def client_factory(token):
            client = FakeClient(token)
            self.clients.append(client)
            return client

        with transaction(self.database) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('owner-a')")
            connection.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id,
                    status, active_version, credential_id)
                   VALUES ('bot-a', 'owner-a', 'Bot A', 'platform-bot-a',
                           'active', 1, 'admin-credential')"""
            )
            connection.execute(
                """INSERT INTO bot_versions
                   (bot_id, version, entry_node_id, version_status)
                   VALUES ('bot-a', 1, 'start', 'published')"""
            )
            connection.executemany(
                """INSERT INTO bot_nodes
                   (bot_id, version, node_id, node_kind, config_json)
                   VALUES ('bot-a', 1, ?, ?, ?)""",
                [
                    ("start", "trigger.message", json.dumps({
                        "admin": {
                            "enabled": True,
                            "features": ["accounts", "permissions", "owner_transfer"],
                        }
                    })),
                    ("check_permission", "logic.condition", json.dumps({
                        "condition_type": "permission",
                        "permission": "support.reply",
                    })),
                    ("allowed", "message.send_text", json.dumps({"text": "allowed"})),
                    ("denied", "message.send_text", json.dumps({"text": "denied"})),
                    ("allowed_end", "flow.end", "{}"),
                    ("denied_end", "flow.end", "{}"),
                ],
            )
            connection.executemany(
                """INSERT INTO bot_edges
                   (bot_id, version, source_node_id, output_key, target_node_id)
                   VALUES ('bot-a', 1, ?, ?, ?)""",
                [
                    ("start", "next", "check_permission"),
                    ("check_permission", "true", "allowed"),
                    ("check_permission", "false", "denied"),
                    ("allowed", "next", "allowed_end"),
                    ("denied", "next", "denied_end"),
                ],
            )

        self.runtime = ActiveBotRuntime(self.database, self.vault, client_factory=client_factory)
        self.assertEqual(self.runtime.load(), ("bot-a",))
        self.client = self.clients[0]
        self.old_code = "A9bC_0123456789-abcdefghijkLMNOPQ"
        self.runtime.admin_credential_store.set_code("bot-a", self.old_code)
        self.assertIn(
            "support.reply",
            [item["permission_key"] for item in self.runtime.access_control_store.list_permissions("bot-a")],
        )

    async def asyncTearDown(self):
        self.temp.cleanup()

    async def send(self, sender_id, text="", button_id=None):
        message = {"sender_id": sender_id, "text": text}
        if button_id:
            message["aux_data"] = {"button_id": button_id}
        update = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": sender_id,
            "new_message": message,
        })
        await self.runtime("bot-a", update)

    async def test_published_start_block_disables_saved_owner_trigger_code(self):
        self.assertTrue(self.runtime.admin_credential_store.verify_code("bot-a", self.old_code))
        with transaction(self.database) as connection:
            connection.execute(
                "UPDATE bot_nodes SET config_json=? "
                "WHERE bot_id='bot-a' AND version=1 AND node_id='start'",
                (json.dumps({"admin": {"enabled": False, "features": []}}),),
            )
        self.assertEqual(self.runtime.load("bot-a"), ("bot-a",))
        self.assertFalse(self.runtime.admin_credential_store.verify_code("bot-a", self.old_code))

    async def test_complete_admin_account_permission_and_two_party_transfer(self):
        # Owner authenticates and opens the real menu in a private chat.
        await self.send("owner-a", format_admin_command("ADMIN", "OPEN", self.old_code))
        self.assertIn("احراز هویت مالک موفق بود", self.client.sent[-1][1])
        self.assertIn("nxadmin:accounts", str(self.client.sent[-1][2]))

        # Add an account from the account-management menu.
        await self.send("owner-a", button_id="nxadmin:accounts")
        await self.send("owner-a", button_id="nxadmin:account:add")
        await self.send("owner-a", text="staff-1")
        self.assertIsNotNone(self.runtime.access_control_store.get_account("bot-a", "staff-1"))
        self.assertEqual(
            self.runtime.admin_panel_store.get_session("bot-a", "owner-a", "owner-a")["step"],
            "accounts",
        )

        # A normal message after a completed form must not be interpreted as a second account ID.
        await self.send("owner-a", text="سلام")
        self.assertIsNone(self.runtime.access_control_store.get_account("bot-a", "سلام"))

        # Grant and revoke a graph permission by selecting a key from the panel.
        await self.send("owner-a", button_id="nxadmin:permissions")
        await self.send("owner-a", button_id="nxadmin:permission:grant")
        await self.send("owner-a", text="staff-1")
        await self.send("owner-a", button_id="nxadmin:grantperm:0")
        self.assertTrue(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))
        await self.send("owner-a", button_id="nxadmin:permission:revoke")
        await self.send("owner-a", text="staff-1")
        await self.send("owner-a", button_id="nxadmin:revokeperm:0")
        self.assertFalse(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))

        # Create a role, grant it the graph permission, and assign it to the account.
        await self.send("owner-a", button_id="nxadmin:roles")
        await self.send("owner-a", button_id="nxadmin:role:create")
        await self.send("owner-a", text="support_agent")
        self.assertIsNotNone(self.runtime.access_control_store.get_role("bot-a", "support_agent"))

        await self.send("owner-a", button_id="nxadmin:role:grant")
        await self.send("owner-a", button_id="nxadmin:rolepick:0")
        await self.send("owner-a", button_id="nxadmin:roleperm:0")
        await self.send("owner-a", button_id="nxadmin:role:assign")
        await self.send("owner-a", text="staff-1")
        await self.send("owner-a", button_id="nxadmin:assignrole:0")
        self.assertTrue(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))
        self.assertEqual(
            self.runtime.admin_panel_store.get_session("bot-a", "owner-a", "owner-a")["step"],
            "roles",
        )
        await self.send("staff-1", text="hello")
        self.assertEqual(self.client.sent[-1][1], "allowed")

        # Role unassignment removes inherited permission; reassignment restores it.
        await self.send("owner-a", button_id="nxadmin:role:unassign")
        await self.send("owner-a", text="staff-1")
        await self.send("owner-a", button_id="nxadmin:assignrole:0")
        self.assertFalse(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))
        await self.send("owner-a", button_id="nxadmin:role:assign")
        await self.send("owner-a", text="staff-1")
        await self.send("owner-a", button_id="nxadmin:assignrole:0")
        self.assertTrue(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))

        # Revoking a permission from the role removes it for every assigned account.
        await self.send("owner-a", button_id="nxadmin:role:revoke")
        await self.send("owner-a", button_id="nxadmin:rolepick:0")
        await self.send("owner-a", button_id="nxadmin:roleperm:0")
        self.assertFalse(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))
        await self.send("owner-a", button_id="nxadmin:role:grant")
        await self.send("owner-a", button_id="nxadmin:rolepick:0")
        await self.send("owner-a", button_id="nxadmin:roleperm:0")
        self.assertTrue(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))

        # Account deactivation blocks both direct and inherited permission checks.
        await self.send("owner-a", button_id="nxadmin:accounts")
        await self.send("owner-a", button_id="nxadmin:account:toggle")
        await self.send("owner-a", text="staff-1")
        self.assertFalse(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))
        await self.send("owner-a", button_id="nxadmin:account:toggle")
        await self.send("owner-a", text="staff-1")
        self.assertTrue(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))

        # Removing the account revokes direct and inherited access through cascades.
        await self.send("owner-a", button_id="nxadmin:accounts")
        await self.send("owner-a", button_id="nxadmin:account:remove")
        await self.send("owner-a", text="staff-1")
        self.assertIsNone(self.runtime.access_control_store.get_account("bot-a", "staff-1"))
        self.assertFalse(self.runtime.access_control_store.has_permission(
            "bot-a", "staff-1", "support.reply"
        ))
        await self.send("staff-1", text="hello")
        self.assertEqual(self.client.sent[-1][1], "denied")

        # The old owner requests transfer. Only the addressed account can accept.
        await self.send("owner-a", button_id="nxadmin:transfer")
        await self.send("owner-a", text="owner-b")
        transfer_message = self.client.sent[-1][1]
        transfer_command = next(line for line in transfer_message.splitlines() if line.startswith("[[[NX|"))
        token = parse_admin_command(transfer_command).payload

        await self.send("not-owner-b", format_admin_command("OWNER", "ACCEPT", token))
        with transaction(self.database) as connection:
            current_owner = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id='bot-a'"
            ).fetchone()["owner_user_id"]
        self.assertEqual(current_owner, "owner-a")

        await self.send("owner-b", format_admin_command("OWNER", "ACCEPT", token))
        with transaction(self.database) as connection:
            current_owner = connection.execute(
                "SELECT owner_user_id FROM bots WHERE bot_id='bot-a'"
            ).fetchone()["owner_user_id"]
        self.assertEqual(current_owner, "owner-b")
        self.assertEqual(self.runtime.engines["bot-a"].owner_user_id, "owner-b")

        new_code_message = self.client.sent[-1][1]
        new_code_command = next(line for line in new_code_message.splitlines() if line.startswith("[[[NX|"))
        new_code = parse_admin_command(new_code_command).payload
        self.assertTrue(self.runtime.admin_credential_store.verify_code("bot-a", new_code))
        self.assertFalse(self.runtime.admin_credential_store.verify_code("bot-a", self.old_code))

        # The new owner can open the same panel using the rotated code.
        await self.send("owner-b", format_admin_command("ADMIN", "OPEN", new_code))
        self.assertIn("احراز هویت مالک موفق بود", self.client.sent[-1][1])


if __name__ == "__main__":
    unittest.main()
