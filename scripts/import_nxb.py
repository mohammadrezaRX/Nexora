"""Import a NEXORA .nxb package into an existing disabled bot's draft."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.engine.graph_repository import SQLiteGraphRepository
from src.engine.nxb_package import NxbPackageError, import_nxb_to_draft


ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = ROOT / "data" / "botbuilder.sqlite3"


def main() -> int:
    parser = argparse.ArgumentParser(description="Import a NEXORA NXB package into a bot draft.")
    parser.add_argument("--file", required=True, help="Path to the .nxb package")
    parser.add_argument("--bot-id", required=True, help="Internal bot ID from the local database")
    parser.add_argument("--owner-id", required=True, help="Owner user ID from the local database")
    args = parser.parse_args()

    repository = SQLiteGraphRepository(DATABASE_PATH)
    try:
        graph = import_nxb_to_draft(args.file, repository, args.bot_id, args.owner_id)
    except (NxbPackageError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"Import rejected: {exc}\n")

    print("NXB package imported into Draft.")
    print(f"Bot: {graph.bot_id}")
    print(f"Draft version: {graph.version}")
    print(f"Nodes: {len(graph.nodes)}")
    print(f"Edges: {len(graph.edges)}")
    print("The bot was not published or activated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
