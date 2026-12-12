"""Ports used by the engine; adapters implement these contracts."""

from typing import Protocol

from src.engine.models import ExecutionStep


class MessageSender(Protocol):
    async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
        """Send a text message and return the platform message ID."""

    async def send_keypad(self, bot_id: str, chat_id: str, text: str, rows: list[list[str]]) -> str:
        """Send a text message with a Rubika reply keypad."""

    async def remove_keypad(self, bot_id: str, chat_id: str) -> None:
        """Remove the currently visible reply keypad."""


class BotDefinitionRepository(Protocol):
    async def load_definition(self, bot_id: str):
        """Load a validated, versioned bot definition."""


class ExecutionRecorder(Protocol):
    def start_execution(
        self,
        execution_id: str,
        bot_id: str,
        version: int,
        chat_id: str,
        update_id: str | None,
    ) -> None:
        """Persist the beginning of an execution."""

    def finish_execution(
        self,
        execution_id: str,
        status: str,
        error_code: str | None,
        steps: tuple[ExecutionStep, ...],
    ) -> None:
        """Persist the final result and its safe per-node trace."""
