"""Create or upgrade the local SQLite database."""


from pathlib import Path

from src.storage.database import initialize_database


ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = ROOT / "data" / "botbuilder.sqlite3"


if __name__ == "__main__":
    initialize_database(DATABASE_PATH)
    print(f"Database initialized: {DATABASE_PATH.name}")
