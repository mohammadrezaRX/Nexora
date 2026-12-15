import tempfile
import unittest
from pathlib import Path

from src.engine.models import BotDefinition, Edge, Node
from src.engine.runtime import BotEngine
from src.storage.data_store import DataStoreError, SQLiteDataStore
from src.storage.database import initialize_database, transaction


class Sender:
    def __init__(self):
        self.messages = []

    async def send_text(self, bot_id, chat_id, text):
        self.messages.append((bot_id, chat_id, text))
        return f"message-{len(self.messages)}"


def make_graph(nodes, edges):
    return BotDefinition(
        bot_id="foundation-bot",
        version=1,
        entry_node_id="start",
        nodes=tuple(nodes),
        edges=tuple(edges),
    )


class StructuredDataStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "data.sqlite3"
        initialize_database(self.db)
        with transaction(self.db) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
            connection.execute(
                """INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id)
                   VALUES ('bot-a', 'owner', 'Demo', 'platform-a')"""
            )
            connection.execute(
                """INSERT INTO bots (bot_id, owner_user_id, display_name, platform_bot_id)
                   VALUES ('bot-b', 'owner', 'Demo', 'platform-b')"""
            )
        self.store = SQLiteDataStore(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def test_create_generates_unique_id_and_crud_preserves_structured_fields(self):
        first = self.store.create(
            "bot-a", "user", "user-1", "support_requests",
            {"subject": "Login", "status": "open", "metadata": {"priority": 2}},
            id_prefix="NX-",
        )
        second = self.store.create(
            "bot-a", "user", "user-1", "support_requests",
            {"subject": "Payment", "status": "open"},
        )
        self.assertTrue(first["id"].startswith("NX-"))
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(len(first["id"]), len("NX-") + 32)
        loaded = self.store.get("bot-a", "user", "user-1", "support_requests", first["id"])
        self.assertEqual(loaded["fields"]["metadata"]["priority"], 2)
        updated = self.store.update(
            "bot-a", "user", "user-1", "support_requests", first["id"],
            {"status": "resolved", "metadata": {"priority": 1}},
        )
        self.assertEqual(updated["fields"]["subject"], "Login")
        self.assertEqual(updated["fields"]["status"], "resolved")
        self.assertEqual(len(self.store.list("bot-a", "user", "user-1", "support_requests")), 2)
        self.assertTrue(self.store.delete("bot-a", "user", "user-1", "support_requests", first["id"]))
        self.assertIsNone(self.store.get("bot-a", "user", "user-1", "support_requests", first["id"]))

    def test_data_is_isolated_by_bot_scope_and_owner(self):
        saved = self.store.create(
            "bot-a", "user", "user-1", "orders", {"total": 12}
        )
        self.assertIsNone(self.store.get("bot-a", "user", "user-2", "orders", saved["id"]))
        self.assertIsNone(self.store.get("bot-b", "user", "user-1", "orders", saved["id"]))
        self.assertIsNone(self.store.get("bot-a", "conversation", "chat-1", "orders", saved["id"]))
        bot_record = self.store.create("bot-a", "bot", "ignored", "settings", {"mode": "safe"})
        self.assertEqual(
            self.store.get("bot-a", "bot", "another-id", "settings", bot_record["id"])["fields"]["mode"],
            "safe",
        )

    def test_rejects_duplicate_explicit_ids_and_unsafe_nested_data(self):
        self.store.create("bot-a", "conversation", "chat-1", "items", {"name": "one"}, record_id="same")
        with self.assertRaises(DataStoreError):
            self.store.create("bot-a", "conversation", "chat-1", "items", {"name": "two"}, record_id="same")
        with self.assertRaises(DataStoreError):
            self.store.create("bot-a", "conversation", "chat-1", "items", {"bad field": 1})
        with self.assertRaises(DataStoreError):
            self.store.create("bot-a", "conversation", "chat-1", "items", {"nested": float("nan")})


class FoundationPrimitiveRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_structured_data_block_creates_then_reads_a_record(self):
        sender = Sender()
        from src.storage.data_store import InMemoryDataStore
        store = InMemoryDataStore()
        definition = make_graph(
            [
                Node("start", "trigger.message"),
                Node("create", "data.store", {
                    "operation": "create", "collection": "support_requests",
                    "scope": "user", "fields": {
                        "subject": "{{message_text}}", "status": "open",
                        "details": {"source": "rubika"},
                    },
                    "id_variable": "new_request_id", "field_variables": {},
                }),
                Node("get", "data.store", {
                    "operation": "get", "collection": "support_requests",
                    "scope": "user", "record_id": "{{new_request_id}}",
                    "fields": {}, "field_variables": {"status": "loaded_status"},
                    "result_variable": "loaded_request",
                }),
                Node("reply", "message.send_text", {"text": "ID={{new_request_id}} STATUS={{loaded_status}}"}),
                Node("end", "flow.end"),
                Node("missing", "flow.end"),
            ],
            [
                Edge("start", "next", "create"),
                Edge("create", "success", "get"),
                Edge("create", "not_found", "missing"),
                Edge("get", "success", "reply"),
                Edge("get", "not_found", "missing"),
                Edge("reply", "next", "end"),
            ],
        )
        result = await BotEngine(sender, data_store=store).execute(
            definition, chat_id="group-1", sender_id="user-1", message_text="Cannot sign in",
        )
        self.assertEqual(result.status, "succeeded", result)
        self.assertIn("STATUS=open", sender.messages[0][2])
        record_id = sender.messages[0][2].split(" ")[0].split("=", 1)[1]
        self.assertEqual(len(record_id), 32)

    async def test_solar_hijri_calendar_conversion_and_blocks(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        self.assertEqual(BotEngine._gregorian_to_jalali(2026, 12, 15), (1405, 9, 24))
        self.assertEqual(BotEngine._gregorian_to_jalali(2025, 3, 20), (1403, 12, 30))
        self.assertEqual(BotEngine._gregorian_to_jalali(2025, 3, 21), (1404, 1, 1))
        self.assertEqual(BotEngine._jalali_to_gregorian(1405, 9, 24), (2026, 12, 15))
        with self.assertRaises(ValueError):
            BotEngine._jalali_to_gregorian(1404, 12, 30)

        zone = ZoneInfo("Asia/Tehran")
        parsed = BotEngine._parse_datetime(
            "1405-09-24T12:30:45+03:30", zone, "jalali"
        )
        self.assertEqual(parsed, datetime(2026, 12, 15, 12, 30, 45, tzinfo=zone))
        formatted = BotEngine._format_datetime(
            parsed, "%Y-%m-%d %B %H:%M:%S", "jalali"
        )
        self.assertEqual(formatted, "1405-09-24 آذر 12:30:45")

        sender = Sender()
        definition = make_graph(
            [
                Node("start", "trigger.message"),
                Node("now", "time.now", {
                    "timezone": "Asia/Tehran", "calendar": "jalali",
                    "result_variable": "current_jalali",
                }),
                Node("format", "time.format", {
                    "value": "2026-12-15T12:30:45+03:30",
                    "format": "%Y-%m-%d %B %H:%M:%S",
                    "timezone": "Asia/Tehran", "calendar": "jalali",
                    "result_variable": "jalali_date",
                }),
                Node("diff", "time.diff", {
                    "start": "1405-09-24T12:00:00+03:30",
                    "end": "1405-09-25T12:00:00+03:30",
                    "unit": "days", "timezone": "Asia/Tehran",
                    "calendar": "jalali", "result_variable": "jalali_delta",
                }),
                Node("reply", "message.send_text", {
                    "text": "{{current_jalali}}/{{jalali_date}}/{{jalali_delta}}",
                }),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "now"),
                Edge("now", "next", "format"),
                Edge("format", "next", "diff"),
                Edge("diff", "next", "reply"),
                Edge("reply", "next", "end"),
            ],
        )
        result = await BotEngine(sender).execute(
            definition, chat_id="chat-1", sender_id="user-1", message_text="date",
        )
        self.assertEqual(result.status, "succeeded", result)
        current, converted, delta = sender.messages[0][2].split("/")
        self.assertRegex(current, r"^14\\d{2}-\\d{2}-\\d{2}T")
        self.assertEqual(converted, "1405-09-24 آذر 12:30:45")
        self.assertEqual(delta, "1")


    async def test_time_and_generation_blocks(self):
        sender = Sender()
        definition = make_graph(
            [
                Node("start", "trigger.message"),
                Node("now", "time.now", {"timezone": "Asia/Tehran", "result_variable": "current_time"}),
                Node("year", "time.format", {
                    "value": "{{current_time}}", "format": "%Y",
                    "timezone": "Asia/Tehran", "result_variable": "current_year",
                }),
                Node("diff", "time.diff", {
                    "start": "2026-01-01T00:00:00+00:00",
                    "end": "2026-01-03T00:00:00+00:00",
                    "unit": "days", "timezone": "UTC", "result_variable": "days_between",
                }),
                Node("id", "value.generate", {
                    "mode": "uuid", "prefix": "NX-", "result_variable": "request_id",
                }),
                Node("random", "value.generate", {
                    "mode": "random_integer", "minimum": 7, "maximum": 7,
                    "result_variable": "sample_number",
                }),
                Node("reply", "message.send_text", {
                    "text": "{{current_year}}/{{days_between}}/{{request_id}}/{{sample_number}}",
                }),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "now"),
                Edge("now", "next", "year"),
                Edge("year", "next", "diff"),
                Edge("diff", "next", "id"),
                Edge("id", "next", "random"),
                Edge("random", "next", "reply"),
                Edge("reply", "next", "end"),
            ],
        )
        result = await BotEngine(sender).execute(
            definition, chat_id="chat-1", sender_id="user-1", message_text="start",
        )
        self.assertEqual(result.status, "succeeded", result)
        year, delta, generated_id, sample = sender.messages[0][2].split("/")
        self.assertEqual(year, "2026")
        self.assertEqual(delta, "2")
        self.assertTrue(generated_id.startswith("NX-"))
        self.assertEqual(len(generated_id), 35)
        self.assertEqual(sample, "7")


if __name__ == "__main__":
    unittest.main()
