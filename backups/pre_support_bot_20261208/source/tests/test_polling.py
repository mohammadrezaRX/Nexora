import asyncio
import tempfile
import unittest
from pathlib import Path

from src.rubika.client import UpdatesPage
from src.rubika.models import RubikaUpdate
from src.rubika.polling import PollingCoordinator
from src.storage.database import initialize_database
from src.storage.update_state import SQLiteUpdateStateStore


class FakeClient:
    def __init__(self) -> None:
        self.calls = 0
        self.update = {
            "type": "NewMessage",
            "chat_id": "chat-1",
            "new_message": {"message_id": "message-1", "text": "hello"},
        }

    async def get_updates(self, *, offset_id=None, limit=100):
        self.calls += 1
        if offset_id is None:
            return UpdatesPage(updates=(self.update,), next_offset_id="offset-1")
        return UpdatesPage(updates=(), next_offset_id="offset-1")


class MultiUpdateClient(FakeClient):
    def __init__(self) -> None:
        super().__init__()
        self.update = {
            "type": "NewMessage",
            "chat_id": "chat-1",
            "new_message": {"message_id": "message-1", "text": "first"},
        }
        self.second_update = {
            "type": "NewMessage",
            "chat_id": "chat-1",
            "new_message": {"message_id": "message-2", "text": "second"},
        }

    async def get_updates(self, *, offset_id=None, limit=100):
        self.calls += 1
        if offset_id is None:
            return UpdatesPage(
                updates=(self.update, self.second_update),
                next_offset_id="offset-after-two",
            )
        return UpdatesPage(updates=(), next_offset_id="offset-after-two")


class ImmediateRepollClient(FakeClient):
    def __init__(self) -> None:
        super().__init__()
        self.second_call = asyncio.Event()

    async def get_updates(self, *, offset_id=None, limit=100):
        result = await super().get_updates(offset_id=offset_id, limit=limit)
        if self.calls >= 2:
            self.second_call.set()
        return result


class PollingTests(unittest.IsolatedAsyncioTestCase):
    async def _make_store(self, directory: str) -> SQLiteUpdateStateStore:
        database_path = Path(directory) / "polling.sqlite3"
        initialize_database(database_path)
        return SQLiteUpdateStateStore(database_path)

    async def test_polling_processes_update_and_persists_offset(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = await self._make_store(directory)
            received: list[tuple[str, str]] = []
            processed = asyncio.Event()

            async def handler(bot_id: str, update: RubikaUpdate) -> None:
                received.append((bot_id, update.chat_id))
                processed.set()

            client = FakeClient()
            coordinator = PollingCoordinator(
                store,
                handler,
                poll_interval_seconds=0.01,
                max_idle_interval_seconds=0.04,
            )
            coordinator.register_bot("central-bot", client)

            await coordinator.start()
            await asyncio.wait_for(processed.wait(), timeout=1.0)
            await coordinator.stop()

            self.assertEqual(received, [("central-bot", "chat-1")])
            self.assertEqual(store.load_offset("central-bot"), "offset-1")

    async def test_two_updates_in_one_page_are_handled_in_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = await self._make_store(directory)
            received: list[str] = []
            processed = asyncio.Event()

            async def handler(bot_id: str, update: RubikaUpdate) -> None:
                received.append(update.new_message["text"])
                if len(received) == 2:
                    processed.set()

            client = MultiUpdateClient()
            coordinator = PollingCoordinator(
                store,
                handler,
                poll_interval_seconds=0.01,
                max_idle_interval_seconds=0.04,
            )
            coordinator.register_bot("central-bot", client)

            await coordinator.start()
            try:
                await asyncio.wait_for(processed.wait(), timeout=1.0)
            finally:
                await coordinator.stop()

            self.assertEqual(received, ["first", "second"])
            self.assertEqual(store.load_offset("central-bot"), "offset-after-two")

    async def test_successful_update_triggers_immediate_next_poll(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = await self._make_store(directory)

            async def handler(bot_id: str, update: RubikaUpdate) -> None:
                return None

            client = ImmediateRepollClient()
            coordinator = PollingCoordinator(
                store,
                handler,
                poll_interval_seconds=1.0,
                max_idle_interval_seconds=3.0,
            )
            coordinator.register_bot("central-bot", client)

            await coordinator.start()
            try:
                # The second getUpdates call must happen without the 1s idle delay.
                await asyncio.wait_for(client.second_call.wait(), timeout=0.5)
            finally:
                await coordinator.stop()

            self.assertGreaterEqual(client.calls, 2)

    async def test_failed_handler_does_not_advance_offset(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = await self._make_store(directory)

            async def failing_handler(bot_id: str, update: RubikaUpdate) -> None:
                raise RuntimeError("handler failed")

            coordinator = PollingCoordinator(
                store,
                failing_handler,
                poll_interval_seconds=0.01,
                max_idle_interval_seconds=0.04,
            )
            coordinator.register_bot("central-bot", FakeClient())

            await coordinator.start()
            await asyncio.sleep(0.05)
            await coordinator.stop()

            self.assertIsNone(store.load_offset("central-bot"))

    async def test_bot_can_be_registered_and_unregistered_while_polling(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = await self._make_store(directory)
            handled = asyncio.Event()

            async def handler(bot_id: str, update: RubikaUpdate) -> None:
                if bot_id == "dynamic-bot":
                    handled.set()

            central = FakeClient()
            dynamic = FakeClient()
            coordinator = PollingCoordinator(
                store,
                handler,
                poll_interval_seconds=0.01,
                max_idle_interval_seconds=0.04,
            )
            coordinator.register_bot("central", central)
            await coordinator.start()
            try:
                coordinator.register_bot("dynamic-bot", dynamic)
                await asyncio.wait_for(handled.wait(), timeout=1.0)
                await coordinator.unregister_bot("dynamic-bot")
                calls_after_unregister = dynamic.calls
                await asyncio.sleep(0.05)
                self.assertEqual(dynamic.calls, calls_after_unregister)
            finally:
                await coordinator.stop()

    def test_idle_polling_configuration_is_validated(self) -> None:
        async def handler(bot_id: str, update: RubikaUpdate) -> None:
            return None

        with self.assertRaises(ValueError):
            PollingCoordinator(
                object(),
                handler,
                poll_interval_seconds=2.0,
                max_idle_interval_seconds=1.0,
            )


if __name__ == "__main__":
    unittest.main()
