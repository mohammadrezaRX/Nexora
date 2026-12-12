"""Connect a pending bot draft using a hidden local token prompt (Windows only)."""

from __future__ import annotations

import asyncio
import getpass
from pathlib import Path

from src.app.bot_connection import BotConnectionService, BotConnectionError
from src.security.credential_vault import WindowsDPAPIVault
from src.security.secrets import load_central_bot_token
from src.rubika.client import RubikaClient
from src.storage.database import initialize_database, managed_connection


ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = ROOT / "data" / "botbuilder.sqlite3"
VAULT_PATH = ROOT / "data" / "secrets"


def choose_pending_draft() -> str | None:
    with managed_connection(DATABASE_PATH) as connection:
        rows = connection.execute(
            """SELECT chat_id, owner_user_id, display_name, updated_at
               FROM bot_creation_sessions WHERE step = 'awaiting_token'
               ORDER BY updated_at"""
        ).fetchall()
    if not rows:
        print("No pending bot drafts are waiting for token connection.")
        return None

    print("Pending bot drafts (no credentials are displayed):")
    for index, row in enumerate(rows, start=1):
        print(f"{index}. name={row['display_name']!r} | chat={row['chat_id']} | owner={row['owner_user_id']}")
    choice = input("Select draft number (blank to cancel): ").strip()
    if not choice:
        return None
    if not choice.isdigit() or not 1 <= int(choice) <= len(rows):
        print("Invalid selection.")
        return None
    return rows[int(choice) - 1]["chat_id"]


async def main() -> None:
    if __import__("sys").platform != "win32":
        raise SystemExit("This development credential handoff currently requires Windows DPAPI.")
    initialize_database(DATABASE_PATH)
    chat_id = choose_pending_draft()
    if chat_id is None:
        return
    token = getpass.getpass("Paste the bot token (input hidden): ").strip()
    if not token:
        print("No token entered; draft remains unchanged.")
        return

    service = BotConnectionService(DATABASE_PATH, WindowsDPAPIVault(VAULT_PATH))
    try:
        bot = await service.connect_pending_draft(chat_id, token)
    except BotConnectionError as exc:
        print(f"Connection failed: {exc}")
        return
    finally:
        token = ""

    username = f"@{bot.username}" if bot.username else "(username unavailable)"
    print("Bot token validated and encrypted successfully.")
    print(f"Bot: {bot.display_name} | {username}")
    print("Status: disabled — configure and publish its block graph before runtime activation.")
    try:
        central_token = load_central_bot_token(ROOT / "token.bot")
        central_client = RubikaClient(central_token)
        await central_client.send_message(
            chat_id,
            f"اتصال ربات «{bot.display_name}» با موفقیت اعتبارسنجی و ثبت شد.\n"
            f"شناسه: {bot.platform_bot_id}\n"
            "وضعیت فعلی: غیرفعال؛ ابتدا باید منطق بلوکی آن ساخته و منتشر شود.",
        )
        print("Central chat was notified.")
    except Exception:
        print("Bot was connected, but the central chat notification could not be delivered.")


if __name__ == "__main__":
    asyncio.run(main())
