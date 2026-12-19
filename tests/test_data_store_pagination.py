import tempfile
import unittest
from pathlib import Path

from src.storage.database import initialize_database, transaction
from src.storage.data_store import SQLiteDataStore, InMemoryDataStore


class DataStorePaginationTests(unittest.TestCase):
    # Each test owns a separate database and matching bot row.
    # SQLite database helpers require pathlib.Path.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "data.sqlite"
        initialize_database(self.db)
        with transaction(self.db) as connection:
            connection.execute("INSERT INTO users (user_id) VALUES ('owner-a')")
            connection.execute(
                """INSERT INTO bots
                   (bot_id, owner_user_id, display_name, platform_bot_id, status)
                   VALUES ('bot-a', 'owner-a', 'DataStore tests', 'platform-data-store', 'disabled')"""
            )
        self.store = SQLiteDataStore(self.db)
        self.scope = ("bot-a", "bot", "bot-a", "catalog")

    def tearDown(self):
        self.temp.cleanup()

    def add_items(self, count=100):
        for index in range(count):
            self.store.create(
                *self.scope,
                {"name": f"Item {index:03d}", "category": "books" if index % 2 == 0 else "games",
                 "status": "active" if index % 3 else "paused"},
                record_id=f"item-{index:03d}",
            )

    def test_five_slots_automatically_cover_all_records_and_leave_three_on_last_page(self):
        self.add_items(23)
        first = self.store.list_page(*self.scope, page=1, page_size=5, sort_by="id", sort_order="asc")
        last = self.store.list_page(*self.scope, page=5, page_size=5, sort_by="id", sort_order="asc")
        visited_ids = []
        for page_number in range(1, first["total_pages"] + 1):
            page = self.store.list_page(
                *self.scope, page=page_number, page_size=5, sort_by="id", sort_order="asc",
            )
            visited_ids.extend(item["id"] for item in page["records"])

        self.assertEqual(first["total_count"], 23)
        self.assertEqual(first["total_pages"], 5)
        self.assertEqual(len(first["records"]), 5)
        self.assertEqual([item["id"] for item in last["records"]],
                         ["item-020", "item-021", "item-022"])
        self.assertEqual(visited_ids, [f"item-{index:03d}" for index in range(23)])
        self.assertEqual(len(set(visited_ids)), 23)
        self.assertTrue(first["has_next"])
        self.assertFalse(first["has_previous"])
        self.assertTrue(last["has_previous"])
        self.assertFalse(last["has_next"])

    def test_category_and_field_filters_are_combined(self):
        self.add_items()
        page = self.store.list_page(
            *self.scope, page=1, page_size=20, category_field="category",
            category_value="books", filter_field="status", filter_operator="eq",
            filter_value="active", sort_by="id", sort_order="asc",
        )
        self.assertTrue(all(item["fields"]["category"] == "books" for item in page["records"]))
        self.assertTrue(all(item["fields"]["status"] == "active" for item in page["records"]))
        self.assertEqual(page["total_count"], 33)

    def test_contains_filter_and_out_of_range_page_are_safe(self):
        self.add_items(12)
        page = self.store.list_page(
            *self.scope, page=99, page_size=5, filter_field="name",
            filter_operator="contains", filter_value="Item 01", sort_by="id", sort_order="asc",
        )
        self.assertEqual(page["total_count"], 2)
        self.assertEqual(page["page"], 1)
        self.assertEqual([x["id"] for x in page["records"]], ["item-010", "item-011"])

    def test_empty_collection_has_zero_pages(self):
        result = self.store.list_page(*self.scope, page=1, page_size=10)
        self.assertEqual(result["records"], [])
        self.assertEqual(result["total_count"], 0)
        self.assertEqual(result["total_pages"], 0)
        self.assertFalse(result["has_next"])

    def test_in_memory_store_obeys_same_pagination_contract(self):
        store = InMemoryDataStore()
        for index in range(7):
            store.create("bot-a", "bot", "bot-a", "catalog",
                         {"category": "A" if index < 5 else "B"}, record_id=f"r-{index}")
        page = store.list_page("bot-a", "bot", "bot-a", "catalog",
                               page=2, page_size=2, category_field="category",
                               category_value="A", sort_by="id", sort_order="asc")
        self.assertEqual(page["total_count"], 5)
        self.assertEqual([x["id"] for x in page["records"]], ["r-2", "r-3"])


if __name__ == "__main__":
    unittest.main()
