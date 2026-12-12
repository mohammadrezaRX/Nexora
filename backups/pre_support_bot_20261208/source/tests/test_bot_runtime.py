import json
import tempfile
import unittest
from pathlib import Path

from src.app.bot_runtime import ActiveBotRuntime
from src.rubika.models import RubikaUpdate
from src.storage.database import initialize_database, managed_connection, transaction


class FakeVault:
    def __init__(self):
        self.items = {}

    def load(self, credential_id):
        if credential_id not in self.items:
            from src.security.credential_vault import CredentialVaultError
            raise CredentialVaultError("missing")
        return self.items[credential_id]


class FakeClient:
    def __init__(self, token):
        self.token = token
        self.sent = []

    async def send_message(self, chat_id, text):
        self.sent.append((chat_id, text))
        return "message-id"


class BotRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "runtime.sqlite3"
        initialize_database(self.db)
        self.vault = FakeVault()
        self.clients = []

        def client_factory(token):
            client = FakeClient(token)
            self.clients.append(client)
            return client

        self.runtime = ActiveBotRuntime(
            self.db,
            self.vault,
            client_factory=client_factory,
        )

    async def asyncTearDown(self):
        self.temp.cleanup()

    def add_bot(self, *, bot_id, status, version_status, credential_id="cred-1"):
        with transaction(self.db) as con:
            con.execute("INSERT INTO users (user_id) VALUES (?)", (f"owner-{bot_id}",))
            con.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id,
                    status, active_version, credential_id)
                   VALUES (?, ?, ?, ?, ?, 1, ?)""",
                (bot_id, f"owner-{bot_id}", bot_id, f"platform-{bot_id}", status, credential_id),
            )
            con.execute(
                """INSERT INTO bot_versions
                   (bot_id, version, entry_node_id, version_status)
                   VALUES (?, 1, 'trigger', ?)""",
                (bot_id, version_status),
            )
            nodes = [
                ("trigger", "trigger.message", {}),
                ("reply", "message.send_text", {"text": "reply: {{message_text}}"}),
                ("end", "flow.end", {}),
            ]
            for node_id, kind, config in nodes:
                con.execute(
                    """INSERT INTO bot_nodes
                       (bot_id, version, node_id, node_kind, config_json)
                       VALUES (?, 1, ?, ?, ?)""",
                    (bot_id, node_id, kind, json.dumps(config)),
                )
            con.executemany(
                """INSERT INTO bot_edges
                   (bot_id, version, source_node_id, output_key, target_node_id)
                   VALUES (?, 1, ?, 'next', ?)""",
                ((bot_id, "trigger", "reply"), (bot_id, "reply", "end")),
            )

    async def test_only_active_published_bots_are_loaded_and_dispatched(self):
        self.vault.items["cred-1"] = "secret-token"
        self.add_bot(bot_id="active-bot", status="active", version_status="published")
        self.add_bot(
            bot_id="disabled-bot",
            status="disabled",
            version_status="published",
            credential_id="cred-2",
        )
        self.add_bot(
            bot_id="draft-bot",
            status="active",
            version_status="draft",
            credential_id="cred-3",
        )

        loaded = self.runtime.load()
        self.assertEqual(loaded, ("active-bot",))
        self.assertEqual(len(self.clients), 1)
        self.assertEqual(self.clients[0].token, "secret-token")

        update = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": "chat-1",
            "new_message": {"sender_id": "user-1", "text": "hello"},
        })
        await self.runtime("active-bot", update)
        self.assertEqual(self.clients[0].sent, [("chat-1", "reply: hello")])

        with managed_connection(self.db) as con:
            execution = con.execute(
                """SELECT execution_id, status, chat_id, update_id
                   FROM executions WHERE bot_id='active-bot'"""
            ).fetchone()
            trace = con.execute(
                """SELECT node_id, node_kind, step_status
                   FROM execution_steps WHERE execution_id=?
                   ORDER BY step_index""",
                (execution["execution_id"],),
            ).fetchall()
            execution_columns = {
                row["name"] for row in con.execute("PRAGMA table_info(executions)")
            }
        self.assertEqual(execution["status"], "succeeded")
        self.assertEqual(execution["chat_id"], "chat-1")
        self.assertTrue(execution["update_id"])
        self.assertEqual([row["node_kind"] for row in trace], [
            "trigger.message", "message.send_text", "flow.end"
        ])
        self.assertNotIn("message_text", execution_columns)
        self.assertNotIn("text", execution_columns)

    async def test_bot_own_messages_are_ignored(self):
        self.vault.items["cred-1"] = "secret-token"
        self.add_bot(bot_id="active-bot", status="active", version_status="published")
        self.runtime.load()
        update = RubikaUpdate.from_api({
            "type": "NewMessage",
            "chat_id": "chat-1",
            "new_message": {"sender_id": "platform-active-bot", "text": "echo"},
        })
        await self.runtime("active-bot", update)
        self.assertEqual(self.clients[0].sent, [])

    async def test_missing_credential_skips_only_that_bot(self):
        self.add_bot(bot_id="active-bot", status="active", version_status="published")
        loaded = self.runtime.load()
        self.assertEqual(loaded, ())
        self.assertEqual(self.clients, [])


if __name__ == "__main__":
    unittest.main()
