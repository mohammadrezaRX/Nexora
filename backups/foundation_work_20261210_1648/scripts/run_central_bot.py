"""Start the central bot and any eligible customer bots locally.

This script is explicit/manual; it is never auto-started by the application.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from src.app.bot_runtime import ActiveBotRuntime, UpdateRouter
from src.app.central_controller import CentralBotController
from src.rubika.client import RubikaClient
from src.rubika.polling import PollingCoordinator
from src.security.credential_vault import WindowsDPAPIVault
from src.security.secrets import load_central_bot_token
from src.storage.database import initialize_database
from src.storage.update_state import SQLiteUpdateStateStore


ROOT = Path(__file__).resolve().parents[1]
TOKEN_PATH = ROOT / "token.bot"
DATABASE_PATH = ROOT / "data" / "botbuilder.sqlite3"
VAULT_PATH = ROOT / "data" / "secrets"


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    initialize_database(DATABASE_PATH)
    token = load_central_bot_token(TOKEN_PATH)
    central_client = RubikaClient(token)
    bot_info = await central_client.get_me()

    platform_bot_id = bot_info.get("bot_id")
    username = bot_info.get("username") or "(username unavailable)"
    if not isinstance(platform_bot_id, str) or not platform_bot_id:
        raise RuntimeError("Rubika did not return a valid central bot ID.")

    central_runtime_id = f"central:{platform_bot_id}"
    central_controller = CentralBotController(central_client, DATABASE_PATH)

    vault = WindowsDPAPIVault(VAULT_PATH)
    customer_runtime = ActiveBotRuntime(
        DATABASE_PATH,
        vault,
    )
    customer_bot_ids = customer_runtime.load()
    router = UpdateRouter(
        central_runtime_id,
        central_controller,
        customer_runtime,
    )

    state_store = SQLiteUpdateStateStore(DATABASE_PATH)
    polling = PollingCoordinator(
        state_store,
        router,
        # Keep idle response latency bounded while avoiding an aggressive
        # tight loop against Rubika's polling endpoint.
        poll_interval_seconds=0.35,
        max_idle_interval_seconds=0.9,
        idle_backoff_factor=1.7,
        update_limit=100,
        max_concurrent_requests=5,
    )
    polling.register_bot(central_runtime_id, central_client)
    for bot_id in customer_bot_ids:
        polling.register_bot(bot_id, customer_runtime.clients[bot_id])

    async def on_bot_disabled(bot_id: str) -> None:
        await polling.unregister_bot(bot_id)
        customer_runtime.unload(bot_id)

    async def on_bot_enabled(bot_id: str) -> None:
        loaded = customer_runtime.load(bot_id)
        if bot_id not in loaded:
            raise RuntimeError("The bot could not be loaded; check its credential and published graph.")
        polling.register_bot(bot_id, customer_runtime.clients[bot_id])

    async def on_bot_deleted(bot_id: str, credential_id: str | None) -> None:
        await polling.unregister_bot(bot_id)
        customer_runtime.unload(bot_id)
        if credential_id:
            vault.delete(credential_id)

    central_controller.on_bot_disabled = on_bot_disabled
    central_controller.on_bot_enabled = on_bot_enabled
    central_controller.on_bot_deleted = on_bot_deleted

    print(f"Central bot ready: {username}")
    print(f"Eligible customer bots loaded: {len(customer_bot_ids)}")
    print("Starting responsive polling (idle interval: 0.35s to 0.9s). Press Ctrl+C to stop.")
    await polling.start()
    try:
        await polling.wait()
    finally:
        await polling.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot polling stopped.")
