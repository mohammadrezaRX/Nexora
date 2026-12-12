"""Safe, allow-listed interpreter for version-1 bot graphs."""

from __future__ import annotations

import asyncio
import logging
import re
import time
import unicodedata
import uuid
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

from src.engine.models import BotDefinition, ExecutionStep, Node
from src.engine.registry import (
    BlockRegistry,
    MAX_DELAY_SECONDS,
    MAX_MESSAGE_CHARS,
    build_builtin_registry,
)
from src.engine.validation import validate_definition


logger = logging.getLogger(__name__)
_PLACEHOLDER = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_]*)\s*}}")


class TextSender(Protocol):
    async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
        """Send a text message and return the platform message ID."""


class BlockTimeoutError(TimeoutError):
    """A single block exceeded its own I/O timeout."""


@dataclass(slots=True)
class ExecutionContext:
    bot_id: str
    chat_id: str
    message_text: str
    sender_id: str | None = None
    message_id: str | None = None
    variables: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    status: str
    steps: int
    error_code: str | None = None
    failed_node_id: str | None = None
    execution_id: str | None = None
    trace: tuple[ExecutionStep, ...] = ()


class BotEngine:
    def __init__(
        self,
        sender: TextSender,
        registry: BlockRegistry | None = None,
        *,
        max_steps: int = 500,
        send_timeout_seconds: float = 10.0,
        max_execution_seconds: float = 30.0,
        max_delay_seconds: float = MAX_DELAY_SECONDS,
        recorder=None,
        conversation_store=None,
    ) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be positive.")
        if send_timeout_seconds <= 0 or max_execution_seconds <= 0:
            raise ValueError("Execution time limits must be positive.")
        if max_delay_seconds < 0 or max_delay_seconds > MAX_DELAY_SECONDS:
            raise ValueError(f"max_delay_seconds must be between 0 and {MAX_DELAY_SECONDS}.")

        self.sender = sender
        self.registry = registry or build_builtin_registry()
        self.max_steps = max_steps
        self.send_timeout_seconds = send_timeout_seconds
        self.max_execution_seconds = max_execution_seconds
        self.max_delay_seconds = max_delay_seconds
        self.recorder = recorder
        self.conversation_store = conversation_store

    async def execute(
        self,
        definition: BotDefinition,
        *,
        chat_id: str,
        message_text: str,
        sender_id: str | None = None,
        message_id: str | None = None,
        update_id: str | None = None,
    ) -> ExecutionResult:
        try:
            validate_definition(definition, self.registry)
        except Exception as exc:
            logger.warning(
                "Rejected invalid graph for bot %s version %s (%s)",
                definition.bot_id, definition.version, type(exc).__name__,
            )
            return ExecutionResult(
                status="failed",
                steps=0,
                error_code="INVALID_GRAPH",
                failed_node_id=None,
            )

        execution_id = uuid.uuid4().hex
        recording_started = False
        if self.recorder is not None:
            try:
                await asyncio.to_thread(
                    self.recorder.start_execution,
                    execution_id,
                    definition.bot_id,
                    definition.version,
                    chat_id,
                    update_id,
                )
                recording_started = True
            except Exception as exc:
                logger.warning("Could not start execution record (%s)", type(exc).__name__)

        nodes = {node.node_id: node for node in definition.nodes}
        edges = {
            (edge.source_node_id, edge.output_key): edge.target_node_id
            for edge in definition.edges
        }
        variables = {}
        if self.conversation_store is not None:
            try:
                stored_variables = await asyncio.to_thread(
                    self.conversation_store.load, definition.bot_id, chat_id
                )
                if isinstance(stored_variables, dict):
                    variables.update(stored_variables)
            except Exception as exc:
                logger.warning(
                    "Could not load conversation state for bot %s (%s)",
                    definition.bot_id, type(exc).__name__,
                )
        variables.update({
            "message_text": message_text,
            "chat_id": chat_id,
        })
        if sender_id is not None:
            variables["sender_id"] = sender_id
        if message_id is not None:
            variables["message_id"] = message_id

        context = ExecutionContext(
            bot_id=definition.bot_id,
            chat_id=chat_id,
            message_text=message_text,
            sender_id=sender_id,
            message_id=message_id,
            variables=variables,
        )

        trace: list[ExecutionStep] = []
        current_id: str | None = definition.entry_node_id
        status = "succeeded"
        error_code = None
        failed_node_id = None
        steps = 0
        execution_started = time.monotonic()

        while current_id is not None:
            if steps >= self.max_steps:
                status = "limited"
                error_code = "STEP_LIMIT"
                break

            elapsed = time.monotonic() - execution_started
            remaining = self.max_execution_seconds - elapsed
            if remaining <= 0:
                status = "limited"
                error_code = "EXECUTION_TIMEOUT"
                failed_node_id = current_id
                break

            node = nodes[current_id]
            steps += 1
            step_started = time.perf_counter()
            try:
                output = await asyncio.wait_for(
                    self._execute_node(node, context),
                    timeout=remaining,
                )
                step_status = "succeeded"
                step_error = None
            except asyncio.CancelledError:
                trace.append(ExecutionStep(
                    step_index=steps,
                    node_id=node.node_id,
                    node_kind=node.kind,
                    status="failed",
                    duration_ms=max(0.0, (time.perf_counter() - step_started) * 1000.0),
                    error_code="EXECUTION_CANCELLED",
                ))
                if recording_started:
                    try:
                        await asyncio.shield(asyncio.to_thread(
                            self.recorder.finish_execution,
                            execution_id,
                            "failed",
                            "EXECUTION_CANCELLED",
                            tuple(trace),
                        ))
                    except Exception as exc:
                        logger.warning(
                            "Could not finish cancelled execution record (%s)",
                            type(exc).__name__,
                        )
                raise
            except BlockTimeoutError:
                status = "failed"
                error_code = "BLOCK_TIMEOUT"
                failed_node_id = node.node_id
                step_status = "failed"
                step_error = error_code
                output = None
            except TimeoutError:
                status = "limited"
                error_code = "EXECUTION_TIMEOUT"
                failed_node_id = node.node_id
                step_status = "limited"
                step_error = error_code
                output = None
            except Exception:
                status = "failed"
                error_code = "BLOCK_EXECUTION_FAILED"
                failed_node_id = node.node_id
                step_status = "failed"
                step_error = error_code
                output = None

            trace.append(ExecutionStep(
                step_index=steps,
                node_id=node.node_id,
                node_kind=node.kind,
                status=step_status,
                duration_ms=max(0.0, (time.perf_counter() - step_started) * 1000.0),
                error_code=step_error,
            ))

            if status != "succeeded":
                break
            current_id = edges.get((node.node_id, output)) if output is not None else None

        result = ExecutionResult(
            status=status,
            steps=steps,
            error_code=error_code,
            failed_node_id=failed_node_id,
            execution_id=execution_id,
            trace=tuple(trace),
        )

        if recording_started:
            try:
                await asyncio.to_thread(
                    self.recorder.finish_execution,
                    execution_id,
                    result.status,
                    result.error_code,
                    result.trace,
                )
            except Exception as exc:
                logger.warning("Could not finish execution record (%s)", type(exc).__name__)

        return result

    async def _execute_node(self, node: Node, context: ExecutionContext) -> str | None:
        config = node.config

        if node.kind == "trigger.message":
            return "next"

        if node.kind == "data.set_variable":
            name = str(config["name"])
            if not name or not name.isidentifier():
                raise ValueError("Invalid variable name.")
            context.variables[name] = self._render(str(config["value"]), context)
            return "next"

        if node.kind == "data.set_conversation":
            if self.conversation_store is None:
                raise RuntimeError("Conversation state storage is not configured.")
            key = str(config["key"])
            value = self._render(str(config["value"]), context)
            ttl_seconds = int(config["ttl_seconds"])
            await asyncio.to_thread(
                self.conversation_store.set,
                context.bot_id, context.chat_id, key, value, ttl_seconds,
            )
            context.variables[key] = value
            return "next"

        if node.kind == "data.delete_conversation":
            if self.conversation_store is None:
                raise RuntimeError("Conversation state storage is not configured.")
            key = str(config["key"])
            await asyncio.to_thread(
                self.conversation_store.delete, context.bot_id, context.chat_id, key
            )
            context.variables.pop(key, None)
            return "next"

        if node.kind == "message.send_text":
            text = self._render(str(config["text"]), context)
            text = self._normalize_message_text(text)
            if not text or len(text) > MAX_MESSAGE_CHARS:
                raise ValueError("Message text is empty or too long after variable substitution.")
            try:
                await asyncio.wait_for(
                    self.sender.send_text(context.bot_id, context.chat_id, text),
                    timeout=self.send_timeout_seconds,
                )
            except TimeoutError:
                raise BlockTimeoutError from None
            return "next"

        if node.kind == "logic.condition":
            left = str(context.variables.get(str(config["variable"]), ""))
            right = self._render(str(config["value"]), context)
            operator = str(config["operator"])

            if operator == "eq":
                matched = left == right
            elif operator == "ne":
                matched = left != right
            elif operator == "contains":
                matched = right in left
            elif operator == "not_contains":
                matched = right not in left
            elif operator == "starts_with":
                matched = left.startswith(right)
            elif operator == "ends_with":
                matched = left.endswith(right)
            elif operator == "is_empty":
                matched = not left.strip()
            elif operator == "not_empty":
                matched = bool(left.strip())
            elif operator in {"gt", "gte", "lt", "lte"}:
                left_number = self._to_decimal(left)
                right_number = self._to_decimal(right)
                if operator == "gt":
                    matched = left_number > right_number
                elif operator == "gte":
                    matched = left_number >= right_number
                elif operator == "lt":
                    matched = left_number < right_number
                else:
                    matched = left_number <= right_number
            else:
                raise ValueError("Unsupported condition operator.")

            return "true" if matched else "false"

        if node.kind == "flow.delay":
            try:
                seconds = Decimal(str(config["seconds"]))
            except (InvalidOperation, ValueError):
                raise ValueError("Delay must be numeric.") from None
            if (
                not seconds.is_finite()
                or seconds < 0
                or seconds > Decimal(str(self.max_delay_seconds))
            ):
                raise ValueError("Delay is outside the configured safety limit.")
            await asyncio.sleep(float(seconds))
            return "next"

        if node.kind == "flow.end":
            return None

        raise ValueError("Block type has no runtime implementation.")

    @staticmethod
    def _to_decimal(value: str) -> Decimal:
        try:
            number = Decimal(value.strip())
        except (InvalidOperation, ValueError):
            raise ValueError("Numeric condition received a non-numeric value.") from None
        if not number.is_finite():
            raise ValueError("Numeric condition received a non-finite value.")
        return number

    @staticmethod
    def _normalize_message_text(value: str) -> str:
        value = unicodedata.normalize("NFC", value)
        value = value.replace("\r\n", "\n").replace("\r", "\n")
        value = "".join(
            char for char in value
            if char in "\n\t" or (ord(char) >= 32 and ord(char) != 127)
        )
        return value.strip()

    @staticmethod
    def _render(template: str, context: ExecutionContext) -> str:
        def replace(match: re.Match[str]) -> str:
            key = match.group(1)
            value = context.variables.get(key, "")
            return str(value)

        return _PLACEHOLDER.sub(replace, template)
