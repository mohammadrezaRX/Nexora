"""Validate the central bot token without printing or persisting it."""

from __future__ import annotations

import asyncio
from pathlib import Path

from src.rubika.client import RubikaAPIError, RubikaClient
from src.security.secrets import SecretConfigurationError, load_central_bot_token


ROOT = Path(__file__).resolve().parents[1]
TOKEN_PATH = ROOT / "token.bot"


async def main() -> int:
    try:
        token = load_central_bot_token(TOKEN_PATH)
        client = RubikaClient(token)
        bot = await client.get_me()
    except (SecretConfigurationError, RubikaAPIError, ValueError) as exc:
        print(f"Connection check failed: {exc}")
        return 1

    name = bot.get("name") or bot.get("first_name") or "(name not provided)"
    username = bot.get("username") or "(username not provided)"
    bot_id = bot.get("bot_id") or bot.get("id") or "(id not provided)"

    print("Rubika API connection: OK")
    print(f"Bot name: {name}")
    print(f"Username: {username}")
    print(f"Bot ID: {bot_id}")
    print("Token: [not displayed]")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
