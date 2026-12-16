import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from src.engine.management_bridge import ManagementBridgeServer
from src.storage.database import transaction

TOKEN = "management-bridge-test-token-with-at-least-32-characters"


class ManagementBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "nexora.sqlite3"
        self.server = ManagementBridgeServer(token=TOKEN, database_path=self.database,
                                              host="127.0.0.1", port=0)
        with transaction(self.database) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
            connection.execute(
                "INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id, status) "
                "VALUES ('bot-a', 'owner', 'Support Bot', 'rubika-bot-a', 'active')")
        self.server.start()
        self.base = f"http://127.0.0.1:{self.server.address[1]}"

    def tearDown(self):
        self.server.close()
        self.temp.cleanup()

    def request(self, path, *, method="GET", data=None, token=TOKEN):
        headers = {"Authorization": f"Bearer {token}"}
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode()
        request = Request(self.base + path, data=body, headers=headers, method=method)
        with urlopen(request, timeout=5) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}

    def request_error(self, path, *, method="POST", data=None):
        headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
        body = json.dumps(data or {}).encode()
        request = Request(self.base + path, data=body, headers=headers, method=method)
        with self.assertRaises(HTTPError) as error:
            urlopen(request, timeout=5)
        raw = error.exception.read()
        return error.exception.code, json.loads(raw) if raw else {}

    def test_requires_admin_bearer_token(self):
        request = Request(self.base + "/v1/bots")
        with self.assertRaises(HTTPError) as error:
            urlopen(request, timeout=5)
        self.assertEqual(error.exception.code, 401)

    def test_lists_bots_and_management_snapshot(self):
        status, bots = self.request("/v1/bots")
        self.assertEqual(status, 200)
        self.assertEqual(bots["bots"][0]["bot_id"], "bot-a")
        status, snapshot = self.request("/v1/bots/bot-a/management")
        self.assertEqual(status, 200)
        self.assertEqual(snapshot["bot"]["display_name"], "Support Bot")
        self.assertEqual(snapshot["accounts"], [])

    def test_confirmed_ownership_transfer_updates_owner_and_audit_history(self):
        with transaction(self.database) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('new-owner')")
        _, before = self.request("/v1/bots/bot-a/management")
        self.assertEqual(before["bot"]["owner_user_id"], "owner")

        status, result = self.request(
            "/v1/bots/bot-a/ownership", method="POST",
            data={
                "current_owner_user_id": "owner",
                "new_owner_user_id": "new-owner",
                "confirmation_bot_id": "bot-a",
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(result["transferred"])
        self.assertEqual(result["previous_owner_user_id"], "owner")
        self.assertEqual(result["owner_user_id"], "new-owner")

        _, after = self.request("/v1/bots/bot-a/management")
        self.assertEqual(after["bot"]["owner_user_id"], "new-owner")
        _, bots = self.request("/v1/bots")
        self.assertEqual(bots["bots"][0]["owner_user_id"], "new-owner")
        with transaction(self.database) as connection:
            history = connection.execute(
                "SELECT previous_owner_user_id, new_owner_user_id "
                "FROM bot_ownership_transfers WHERE bot_id='bot-a'"
            ).fetchone()
        self.assertEqual(tuple(history), ("owner", "new-owner"))

    def test_ownership_transfer_rejects_bad_confirmation_stale_owner_and_inactive_recipient(self):
        with transaction(self.database) as connection:
            connection.execute(
                "INSERT INTO users (user_id, account_status) VALUES ('inactive-owner', 'suspended')"
            )
            connection.execute("INSERT INTO users (user_id) VALUES ('new-owner')")

        base = {
            "current_owner_user_id": "owner",
            "new_owner_user_id": "new-owner",
            "confirmation_bot_id": "wrong-bot",
        }
        status, _ = self.request_error("/v1/bots/bot-a/ownership", data=base)
        self.assertEqual(status, 400)

        inactive = dict(base, confirmation_bot_id="bot-a", new_owner_user_id="inactive-owner")
        status, _ = self.request_error("/v1/bots/bot-a/ownership", data=inactive)
        self.assertEqual(status, 404)

        stale = dict(base, confirmation_bot_id="bot-a", current_owner_user_id="someone-else")
        status, _ = self.request_error("/v1/bots/bot-a/ownership", data=stale)
        self.assertEqual(status, 409)

        same = dict(base, confirmation_bot_id="bot-a", new_owner_user_id="owner")
        status, _ = self.request_error("/v1/bots/bot-a/ownership", data=same)
        self.assertEqual(status, 400)

    def test_ownership_transfer_respects_recipient_bot_limit(self):
        with transaction(self.database) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('full-owner')")
            for index in range(10):
                connection.execute(
                    "INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id, status) "
                    "VALUES (?, 'full-owner', ?, ?, 'disabled')",
                    (f"owned-{index}", f"Owned {index}", f"platform-{index}"),
                )
        status, _ = self.request_error(
            "/v1/bots/bot-a/ownership",
            data={
                "current_owner_user_id": "owner",
                "new_owner_user_id": "full-owner",
                "confirmation_bot_id": "bot-a",
            },
        )
        self.assertEqual(status, 409)
        _, snapshot = self.request("/v1/bots/bot-a/management")
        self.assertEqual(snapshot["bot"]["owner_user_id"], "owner")

    def test_account_permission_and_role_lifecycle(self):
        self.request("/v1/bots/bot-a/permissions", method="POST",
                     data={"permission_key": "support.reply", "title": "پاسخ به تیکت"})
        self.request("/v1/bots/bot-a/roles", method="POST",
                     data={"role_key": "support_agent", "title": "پشتیبان"})
        self.request("/v1/bots/bot-a/roles/support_agent/permissions", method="POST",
                     data={"permission_key": "support.reply", "enabled": True})
        self.request("/v1/bots/bot-a/accounts", method="POST",
                     data={"platform_user_id": "48291573", "display_name": "Operator"})
        self.request("/v1/bots/bot-a/accounts/48291573/roles", method="POST",
                     data={"role_key": "support_agent", "enabled": True})
        _, snapshot = self.request("/v1/bots/bot-a/management")
        self.assertEqual(snapshot["accounts"][0]["permissions"], ["support.reply"])
        self.assertEqual(snapshot["accounts"][0]["roles"], ["support_agent"])
        self.assertEqual(snapshot["accounts"][0]["direct_permissions"], [])
        self.request("/v1/bots/bot-a/accounts/48291573/permissions", method="POST",
                     data={"permission_key": "support.reply", "enabled": True})
        _, snapshot = self.request("/v1/bots/bot-a/management")
        self.assertEqual(snapshot["accounts"][0]["direct_permissions"], ["support.reply"])
        self.request("/v1/bots/bot-a/accounts/48291573/permissions", method="POST",
                     data={"permission_key": "support.reply", "enabled": False})
        self.request("/v1/bots/bot-a/roles/support_agent/permissions", method="POST",
                     data={"permission_key": "support.reply", "enabled": False})
        _, snapshot = self.request("/v1/bots/bot-a/management")
        self.assertEqual(snapshot["roles"][0]["permissions"], [])
        self.request("/v1/bots/bot-a/accounts/48291573", method="PATCH",
                     data={"is_active": False})
        _, snapshot = self.request("/v1/bots/bot-a/management")
        self.assertFalse(snapshot["accounts"][0]["is_active"])
        self.request("/v1/bots/bot-a/accounts/48291573", method="DELETE")
        _, snapshot = self.request("/v1/bots/bot-a/management")
        self.assertEqual(snapshot["accounts"], [])

    def test_unknown_bot_and_invalid_permission_are_rejected(self):
        with self.assertRaises(HTTPError) as error:
            self.request("/v1/bots/not-a-bot/management")
        self.assertEqual(error.exception.code, 404)
        with self.assertRaises(HTTPError) as error:
            self.request("/v1/bots/bot-a/permissions", method="POST",
                         data={"permission_key": "Bad Permission"})
        self.assertEqual(error.exception.code, 400)

    def test_server_rejects_public_and_all_interface_binding(self):
        with self.assertRaises(ValueError):
            ManagementBridgeServer(token=TOKEN, database_path=self.database,
                                    host="0.0.0.0", allow_lan=True)
        with self.assertRaises(ValueError):
            ManagementBridgeServer(token=TOKEN, database_path=self.database,
                                    host="8.8.8.8", allow_lan=True)


if __name__ == "__main__":
    unittest.main()
