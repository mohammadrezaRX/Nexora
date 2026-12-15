import tempfile
import unittest
from pathlib import Path
from src.storage.access_control import AccessControlError, SQLiteAccessControlStore
from src.storage.capability_store import SQLiteCapabilityStore
from src.storage.database import initialize_database, transaction

class AccessControlStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "nexora.sqlite3"
        initialize_database(self.database)
        with transaction(self.database) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
            for bot, platform in (("bot-a", "platform-a"), ("bot-b", "platform-b")):
                connection.execute(
                    "INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id) VALUES (?, 'owner', ?, ?)",
                    (bot, bot, platform))
        self.store = SQLiteAccessControlStore(self.database)

    def tearDown(self):
        self.temp.cleanup()

    def test_role_permissions_are_scoped_and_inactive_accounts_are_denied(self):
        self.store.add_account("bot-a", "48291573", display_name="Support")
        self.store.define_permission("bot-a", "support.reply")
        self.store.define_permission("bot-a", "support.close")
        self.store.create_role("bot-a", "support_agent", title="Support Agent")
        self.store.grant_permission_to_role("bot-a", "support_agent", "support.reply")
        self.store.assign_role("bot-a", "48291573", "support_agent")
        self.assertTrue(self.store.has_permission("bot-a", "48291573", "support.reply"))
        self.assertFalse(self.store.has_permission("bot-a", "48291573", "support.close"))
        self.assertFalse(self.store.has_permission("bot-b", "48291573", "support.reply"))
        self.assertFalse(self.store.has_permission("bot-a", None, "support.reply"))
        self.store.set_account_active("bot-a", "48291573", False)
        self.assertFalse(self.store.has_permission("bot-a", "48291573", "support.reply"))
        self.store.set_account_active("bot-a", "48291573", True)
        self.assertTrue(self.store.has_permission("bot-a", "48291573", "support.reply"))

    def test_direct_permission_and_account_deletion(self):
        self.store.add_account("bot-a", 19283746)
        self.store.define_permission("bot-a", "account.manage")
        self.store.grant_permission("bot-a", 19283746, "account.manage")
        self.assertTrue(self.store.has_permission("bot-a", "19283746", "account.manage"))
        self.assertTrue(self.store.remove_account("bot-a", "19283746"))
        self.assertFalse(self.store.has_permission("bot-a", "19283746", "account.manage"))

    def test_invalid_permission_and_missing_references_are_rejected(self):
        with self.assertRaises(AccessControlError):
            self.store.define_permission("bot-a", "Upper Case")
        with self.assertRaises(AccessControlError):
            self.store.grant_permission("bot-a", "missing", "unknown.permission")

    def test_removing_permission_cascades_role_assignments(self):
        self.store.add_account("bot-a", "user-1")
        self.store.define_permission("bot-a", "bot.manage")
        self.store.create_role("bot-a", "administrator")
        self.store.grant_permission_to_role("bot-a", "administrator", "bot.manage")
        self.store.assign_role("bot-a", "user-1", "administrator")
        self.store.remove_permission("bot-a", "bot.manage")
        self.assertFalse(self.store.has_permission("bot-a", "user-1", "bot.manage"))
        self.assertEqual(self.store.get_role("bot-a", "administrator")["permissions"], [])

    def test_account_listing_reports_roles_and_inherited_permissions(self):
        self.store.add_account("bot-a", "user-1")
        self.store.define_permission("bot-a", "support.reply")
        self.store.define_permission("bot-a", "support.close")
        self.store.grant_permission("bot-a", "user-1", "support.close")
        self.store.create_role("bot-a", "support_agent")
        self.store.grant_permission_to_role("bot-a", "support_agent", "support.reply")
        self.store.assign_role("bot-a", "user-1", "support_agent")
        account = self.store.list_accounts("bot-a")[0]
        self.assertEqual(account["roles"], ["support_agent"])
        self.assertEqual(account["permissions"], ["support.close", "support.reply"])
        self.assertEqual(account["direct_permissions"], ["support.close"])

    def test_removed_graph_capability_is_retained_but_marked_inactive(self):
        store = SQLiteCapabilityStore(self.database)
        store.sync("bot-a", ("access_control", "data_records"))
        store.sync("bot-a", ("access_control",))
        states = {item["capability_key"]: item["is_active"] for item in store.list_for_bot("bot-a")}
        self.assertEqual(states, {"access_control": True, "data_records": False})
        self.assertEqual([x["capability_key"] for x in store.list_for_bot("bot-a", include_inactive=False)],
                         ["access_control"])

if __name__ == "__main__":
    unittest.main()
