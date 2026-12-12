import tempfile
import unittest
from pathlib import Path

from src.storage.database import managed_connection, initialize_database


class DatabaseTests(unittest.TestCase):
    def test_initial_migration_creates_core_tables(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "test.sqlite3"

            initialize_database(database_path)
            initialize_database(database_path)

            with managed_connection(database_path) as connection:
                tables = {
                    row["name"]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }

            self.assertTrue({
                "users",
                "bots",
                "bot_versions",
                "bot_nodes",
                "bot_edges",
                "update_offsets",
                "processed_updates",
                "executions",
                "conversation_state",
                "templates",
                "template_versions",
                "bot_management_sessions",
                "execution_steps",
                "graph_builder_sessions",
                "nxb_imports",
                "schema_migrations",
            }.issubset(tables))

    def test_foreign_keys_are_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "test.sqlite3"
            initialize_database(database_path)

            with managed_connection(database_path) as connection:
                enabled = connection.execute("PRAGMA foreign_keys").fetchone()[0]

            self.assertEqual(enabled, 1)


if __name__ == "__main__":
    unittest.main()
