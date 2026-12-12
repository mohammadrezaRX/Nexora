"""Central coordinator with per-bot adaptive polling and ordered updates."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from typing import Awaitable, Callable, Protocol, Any

from src.rubika.client import RubikaClient
from src.rubika.models import RubikaUpdate


logger = logging.getLogger(__name__)
UpdateHandler = Callable[[str, RubikaUpdate], Awaitable[None]]


class UpdateStateStore(Protocol):
    def load_offset(self, bot_id: str) -> str | None: ...
    def save_offset(self, bot_id: str, next_offset_id: str) -> None: ...
    def is_processed(self, bot_id: str, update_key: str) -> bool: ...
    def mark_processed(self, bot_id: str, update_key: str) -> None: ...


@dataclass(frozen=True, slots=True)
class PollingBot:
    bot_id: str
    client: RubikaClient


class PollingCoordinator:
    def __init__(
        self,
        state_store: UpdateStateStore,
        update_handler: UpdateHandler,
        *,
        poll_interval_seconds: float = 1.0,
        max_idle_interval_seconds: float = 3.0,
        idle_backoff_factor: float = 1.7,
        update_limit: int = 100,
        max_concurrent_requests: int = 5,
        max_backoff_seconds: float = 60.0,
    ) -> None:
        if poll_interval_seconds <= 0:
            raise ValueError("Minimum polling interval must be positive.")
        if max_idle_interval_seconds < poll_interval_seconds:
            raise ValueError("Maximum idle interval cannot be below the minimum.")
        if idle_backoff_factor <= 1:
            raise ValueError("Idle backoff factor must be greater than 1.")
        if not 1 <= update_limit <= 100:
            raise ValueError("Update limit must be between 1 and 100.")
        if max_concurrent_requests < 1:
            raise ValueError("At least one concurrent request slot is required.")
        if max_backoff_seconds < poll_interval_seconds:
            raise ValueError("Maximum error backoff cannot be below the minimum interval.")

        self.state_store = state_store
        self.update_handler = update_handler
        self.poll_interval_seconds = poll_interval_seconds
        self.max_idle_interval_seconds = max_idle_interval_seconds
        self.idle_backoff_factor = idle_backoff_factor
        self.update_limit = update_limit
        self.max_concurrent_requests = max_concurrent_requests
        self.max_backoff_seconds = max_backoff_seconds
        self._bots: dict[str, PollingBot] = {}
        self._stop_event: asyncio.Event | None = None
        self._semaphore: asyncio.Semaphore | None = None
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def register_bot(self, bot_id: str, client: RubikaClient) -> None:
        if not bot_id:
            raise ValueError("Internal bot ID cannot be empty.")
        if bot_id in self._bots:
            raise ValueError("A poller is already registered for this bot.")
        bot = PollingBot(bot_id, client)
        self._bots[bot_id] = bot
        # New customer bots may be enabled while the coordinator is already running.
        if self._stop_event is not None and self._semaphore is not None:
            self._tasks[bot_id] = asyncio.create_task(
                self._poll_bot(bot, self._semaphore), name=f"poll:{bot_id}"
            )

    async def unregister_bot(self, bot_id: str) -> None:
        """Stop one bot's poller without affecting the central bot or other bots."""
        self._bots.pop(bot_id, None)
        task = self._tasks.pop(bot_id, None)
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def start(self) -> None:
        if self._stop_event is not None:
            raise RuntimeError("Polling coordinator is already running.")
        if not self._bots:
            raise RuntimeError("No bots have been registered.")

        self._stop_event = asyncio.Event()
        self._semaphore = asyncio.Semaphore(self.max_concurrent_requests)
        for bot in self._bots.values():
            self._tasks[bot.bot_id] = asyncio.create_task(
                self._poll_bot(bot, self._semaphore), name=f"poll:{bot.bot_id}"
            )

    async def wait(self) -> None:
        if self._stop_event is not None:
            await self._stop_event.wait()

    async def stop(self) -> None:
        if self._stop_event is None:
            return
        self._stop_event.set()
        tasks = tuple(self._tasks.values())
        self._tasks.clear()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._stop_event = None
        self._semaphore = None

    async def _poll_bot(
        self,
        bot: PollingBot,
        semaphore: asyncio.Semaphore,
    ) -> None:
        assert self._stop_event is not None
        stop_event = self._stop_event
        offset_id = self.state_store.load_offset(bot.bot_id)

        # Each bot adapts independently: active bots stay responsive while
        # idle bots gradually reduce their request frequency.
        idle_delay = self.poll_interval_seconds
        error_backoff = self.poll_interval_seconds

        while not stop_event.is_set():
            try:
                request_started = time.perf_counter()
                async with semaphore:
                    page = await bot.client.get_updates(
                        offset_id=offset_id,
                        limit=self.update_limit,
                    )
                request_elapsed = time.perf_counter() - request_started
                if page.updates:
                    logger.info(
                        "getUpdates received %d update(s) for bot %s in %.3fs",
                        len(page.updates), bot.bot_id, request_elapsed,
                    )
                elif request_elapsed >= 1.0:
                    logger.warning(
                        "Slow empty getUpdates for bot %s: %.3fs",
                        bot.bot_id, request_elapsed,
                    )

                newly_processed = 0
                for raw_update in page.updates:
                    try:
                        update = RubikaUpdate.from_api(raw_update)
                    except ValueError:
                        malformed_key = hashlib.sha256(
                            json.dumps(raw_update, sort_keys=True, ensure_ascii=False).encode("utf-8")
                        ).hexdigest()
                        if not self.state_store.is_processed(bot.bot_id, malformed_key):
                            logger.warning("Skipped malformed update for bot %s", bot.bot_id)
                            self.state_store.mark_processed(bot.bot_id, malformed_key)
                        continue

                    if update.event_type == "NewMessage" and update.new_message is not None:
                        raw_message_time = update.new_message.get("time")
                        try:
                            message_time = float(raw_message_time)
                            if message_time > 10_000_000_000:
                                message_time /= 1000.0
                            message_age = time.time() - message_time
                            logger.info(
                                "NewMessage server-timestamp age at receipt: %.3fs",
                                message_age,
                            )
                        except (TypeError, ValueError):
                            logger.info("NewMessage has no usable server timestamp")

                    update_key = update.deduplication_key
                    if self.state_store.is_processed(bot.bot_id, update_key):
                        continue

                    # A bot has one poll loop, preserving its update order.
                    # Failed handlers leave the page offset unchanged for retry.
                    handler_started = time.perf_counter()
                    await self.update_handler(bot.bot_id, update)
                    handler_elapsed = time.perf_counter() - handler_started
                    logger.info(
                        "Handled update type=%s for bot %s in %.3fs",
                        update.event_type, bot.bot_id, handler_elapsed,
                    )
                    self.state_store.mark_processed(bot.bot_id, update_key)
                    newly_processed += 1

                if page.next_offset_id is not None:
                    self.state_store.save_offset(bot.bot_id, page.next_offset_id)
                    offset_id = page.next_offset_id

                error_backoff = self.poll_interval_seconds

                if newly_processed:
                    # Drain a batch immediately; don't add a sleep after a
                    # received message or while more updates may be queued.
                    idle_delay = self.poll_interval_seconds
                    delay = 0.0
                else:
                    # Empty/duplicate-only responses gradually back off.
                    delay = idle_delay
                    idle_delay = min(
                        idle_delay * self.idle_backoff_factor,
                        self.max_idle_interval_seconds,
                    )

            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "Polling/handler failure for bot %s (%s)",
                    bot.bot_id,
                    type(exc).__name__,
                )
                delay = min(error_backoff, self.max_backoff_seconds)
                error_backoff = min(
                    max(error_backoff * 2, self.poll_interval_seconds),
                    self.max_backoff_seconds,
                )
                # After an error, return to the most responsive polling state.
                idle_delay = self.poll_interval_seconds

            if delay <= 0:
                continue

            try:
                await asyncio.wait_for(stop_event.wait(), timeout=delay)
            except TimeoutError:
                pass
