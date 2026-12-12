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
    button_id: str | None = None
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
        support_store=None,
        generic_record_store=None,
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
        self.support_store = support_store
        self.generic_record_store = generic_record_store

    async def execute(
        self,
        definition: BotDefinition,
        *,
        chat_id: str,
        message_text: str,
        sender_id: str | None = None,
        message_id: str | None = None,
        button_id: str | None = None,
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
            "button_id": button_id or "",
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
            button_id=button_id,
            variables=variables,
        )

        trace: list[ExecutionStep] = []
        active_input_id = variables.get("__active_input_node")
        resume_node = nodes.get(active_input_id) if isinstance(active_input_id, str) else None
        current_id: str | None = (
            resume_node.node_id
            if resume_node is not None and resume_node.kind == "input.capture"
            else definition.entry_node_id
        )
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
            storage_ttl = None if ttl_seconds == -1 else ttl_seconds
            await asyncio.to_thread(
                self.conversation_store.set,
                context.bot_id, context.chat_id, key, value, storage_ttl,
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

        if node.kind in {"message.send_text", "message.send_keypad"}:
            text = self._normalize_message_text(self._render(str(config["text"]), context))
            if not text or len(text) > MAX_MESSAGE_CHARS:
                raise ValueError("Message text is empty or too long after variable substitution.")
            try:
                if node.kind == "message.send_keypad":
                    sender_method = getattr(self.sender, "send_keypad", None)
                    if sender_method is None:
                        raise RuntimeError("The configured message sender does not support reply keypads.")
                    await asyncio.wait_for(
                        sender_method(context.bot_id, context.chat_id, text, config["rows"], config.get("button_ids")),
                        timeout=self.send_timeout_seconds,
                    )
                else:
                    await asyncio.wait_for(
                        self.sender.send_text(context.bot_id, context.chat_id, text),
                        timeout=self.send_timeout_seconds,
                    )
            except TimeoutError:
                raise BlockTimeoutError from None
            return "next"

        if node.kind == "message.remove_keypad":
            sender_method = getattr(self.sender, "remove_keypad", None)
            if sender_method is None:
                raise RuntimeError("The configured message sender does not support keypad removal.")
            try:
                await asyncio.wait_for(
                    sender_method(context.bot_id, context.chat_id),
                    timeout=self.send_timeout_seconds,
                )
            except TimeoutError:
                raise BlockTimeoutError from None
            return "next"

        if node.kind == "data.record":
            if self.generic_record_store is None:
                raise RuntimeError("Generic record storage is not configured.")
            operation = str(config["operation"])
            collection = str(config["collection"])
            record_id = self._render(str(config.get("record_id", "")), context).strip()
            raw_fields = config.get("fields", {})
            fields = {
                str(key): self._render(value, context) if isinstance(value, str) else value
                for key, value in raw_fields.items()
            }
            if operation == "upsert":
                record = await asyncio.to_thread(self.generic_record_store.upsert,
                    context.bot_id, context.chat_id, collection, record_id, fields)
            elif operation == "get":
                record = await asyncio.to_thread(self.generic_record_store.get,
                    context.bot_id, context.chat_id, collection, record_id)
            elif operation == "update":
                record = await asyncio.to_thread(self.generic_record_store.update,
                    context.bot_id, context.chat_id, collection, record_id, fields)
            elif operation == "delete":
                deleted = await asyncio.to_thread(self.generic_record_store.delete,
                    context.bot_id, context.chat_id, collection, record_id)
                record = {"record_id": record_id, "fields": {}} if deleted else None
            elif operation == "list":
                records = await asyncio.to_thread(self.generic_record_store.list,
                    context.bot_id, context.chat_id, collection)
                record = {"record_id": "", "fields": {}, "records": records} if records else None
            else:
                raise ValueError("Unsupported generic record operation.")

            if record is None:
                context.variables["record_found"] = False
                return "not_found"
            context.variables["record_found"] = True
            context.variables["record_id"] = record.get("record_id", record_id)
            result_variable = str(config.get("result_variable", "")).strip()
            if result_variable:
                context.variables[result_variable] = record.get("records", record)
            record_fields = record.get("fields", {})
            for source_name, target_name in config.get("field_variables", {}).items():
                context.variables[target_name] = record_fields.get(source_name, "")
            return "success"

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

        if node.kind == "input.capture":
            if self.conversation_store is None:
                raise RuntimeError("Input capture requires persistent conversation storage.")
            variable = str(config["variable"])
            ttl_seconds = int(config["ttl_seconds"])
            storage_ttl = None if ttl_seconds == -1 else ttl_seconds
            pending_key = "__await_" + node.node_id
            active_key = "__active_input_node"
            is_pending = context.variables.get(pending_key) is True

            if not is_pending:
                await asyncio.to_thread(
                    self.conversation_store.set,
                    context.bot_id, context.chat_id, pending_key, True, storage_ttl,
                )
                await asyncio.to_thread(
                    self.conversation_store.set,
                    context.bot_id, context.chat_id, active_key, node.node_id, storage_ttl,
                )
                context.variables[pending_key] = True
                context.variables[active_key] = node.node_id
                if config.get("send_prompt", True):
                    prompt = self._normalize_message_text(
                        self._render(str(config["prompt"]), context)
                    )
                    if not prompt or len(prompt) > MAX_MESSAGE_CHARS:
                        raise ValueError("Input prompt is empty or too long.")
                    try:
                        await asyncio.wait_for(
                            self.sender.send_text(context.bot_id, context.chat_id, prompt),
                            timeout=self.send_timeout_seconds,
                        )
                    except TimeoutError:
                        raise BlockTimeoutError from None
                return "waiting"

            input_source = str(config.get("input_source", "text"))
            raw_candidate = context.button_id if input_source == "button_id" else context.message_text
            candidate = self._normalize_message_text(raw_candidate or "")
            minimum = int(config["min_length"])
            maximum = int(config["max_length"])
            valid = minimum <= len(candidate) <= maximum
            input_type = str(config["input_type"])

            if input_type == "number" and valid:
                try:
                    number = Decimal(candidate)
                    valid = number.is_finite()
                    lower = config.get("minimum_value")
                    upper = config.get("maximum_value")
                    if lower is not None:
                        valid = valid and number >= Decimal(str(lower))
                    if upper is not None:
                        valid = valid and number <= Decimal(str(upper))
                except (InvalidOperation, ValueError):
                    valid = False
            elif input_type == "choice" and valid:
                choices = config.get("choices", [])
                valid = candidate in choices

            if not valid:
                invalid_message = self._normalize_message_text(
                    self._render(str(config["invalid_message"]), context)
                )
                if not invalid_message:
                    invalid_message = "مقدار واردشده معتبر نیست؛ دوباره تلاش کن."
                try:
                    await asyncio.wait_for(
                        self.sender.send_text(context.bot_id, context.chat_id, invalid_message),
                        timeout=self.send_timeout_seconds,
                    )
                except TimeoutError:
                    raise BlockTimeoutError from None
                return "invalid"

            await asyncio.to_thread(
                self.conversation_store.set,
                context.bot_id, context.chat_id, variable, candidate, storage_ttl,
            )
            await asyncio.to_thread(
                self.conversation_store.delete,
                context.bot_id, context.chat_id, pending_key,
            )
            await asyncio.to_thread(
                self.conversation_store.delete,
                context.bot_id, context.chat_id, active_key,
            )
            context.variables[variable] = candidate
            context.variables.pop(pending_key, None)
            context.variables.pop(active_key, None)
            return "captured"

        if node.kind == "support.ticket_create":
            if self.support_store is None:
                raise RuntimeError("Support ticket storage is not configured.")
            subject_key = str(config["subject_variable"])
            description_key = str(config["description_variable"])
            subject_value = context.variables.get(subject_key)
            if subject_value is None or not str(subject_value).strip():
                subject_value = config.get("subject", "")
            subject = self._render(str(subject_value), context).strip()
            description = str(context.variables.get(description_key, "")).strip()
            category_key = config.get("category_variable")
            category = (
                str(context.variables.get(str(category_key), "general"))
                if category_key else str(config.get("category", "general"))
            )
            ticket = await asyncio.to_thread(
                self.support_store.create,
                context.bot_id, context.chat_id, subject, description, category,
            )
            status_labels = {
                "open": "باز",
                "waiting_operator": "در انتظار پشتیبان",
                "in_progress": "در حال بررسی",
                "resolved": "حل‌شده",
                "closed": "بسته‌شده",
            }
            context.variables.update({
                "ticket_id": ticket["ticket_id"],
                "ticket_subject": ticket["subject"],
                "ticket_description": ticket["description"],
                "ticket_category": ticket["category"],
                "ticket_status": ticket["status"],
                "ticket_status_label": status_labels.get(ticket["status"], ticket["status"]),
                "ticket_created_at": ticket["created_at"],
            })
            if self.conversation_store is not None:
                await asyncio.to_thread(
                    self.conversation_store.set,
                    context.bot_id, context.chat_id, "last_ticket_id",
                    ticket["ticket_id"], 2592000,
                )
            return "next"

        if node.kind == "support.ticket_lookup":
            if self.support_store is None:
                raise RuntimeError("Support ticket storage is not configured.")
            ticket_key = str(config["ticket_id_variable"])
            ticket_id = str(context.variables.get(ticket_key, "")).strip()
            ticket = await asyncio.to_thread(
                self.support_store.get, context.bot_id, context.chat_id, ticket_id,
            )
            if ticket is None:
                context.variables["ticket_found"] = False
                return "not_found"
            status_labels = {
                "open": "باز",
                "waiting_operator": "در انتظار پشتیبان",
                "in_progress": "در حال بررسی",
                "resolved": "حل‌شده",
                "closed": "بسته‌شده",
            }
            context.variables.update({
                "ticket_id": ticket["ticket_id"],
                "ticket_subject": ticket["subject"],
                "ticket_description": ticket["description"],
                "ticket_category": ticket["category"],
                "ticket_status": ticket["status"],
                "ticket_status_label": status_labels.get(ticket["status"], ticket["status"]),
                "ticket_created_at": ticket["created_at"],
                "ticket_updated_at": ticket["updated_at"],
                "ticket_found": True,
            })
            events = await asyncio.to_thread(
                self.support_store.events,
                context.bot_id, context.chat_id, ticket["ticket_id"], 5,
            )
            context.variables["ticket_history"] = "\n".join(
                f"{item['event_type']}: {str(item['note'])[:240]}"
                for item in reversed(events)
            )
            return "found"

        if node.kind == "support.ticket_update":
            if self.support_store is None:
                raise RuntimeError("Support ticket storage is not configured.")
            ticket_key = str(config["ticket_id_variable"])
            ticket_id = str(context.variables.get(ticket_key, "")).strip()
            updated = await asyncio.to_thread(
                self.support_store.update_status,
                context.bot_id, context.chat_id, ticket_id, str(config["status"]),
                actor_type="system", note="وضعیت درخواست توسط گراف تغییر کرد.",
            )
            if updated:
                labels = {
                    "open": "باز",
                    "waiting_operator": "در انتظار پشتیبان",
                    "in_progress": "در حال بررسی",
                    "resolved": "حل‌شده",
                    "closed": "بسته‌شده",
                }
                context.variables["ticket_status"] = str(config["status"])
                context.variables["ticket_status_label"] = labels.get(
                    str(config["status"]), str(config["status"])
                )
            return "updated" if updated else "not_found"

        if node.kind == "support.handoff":
            if self.support_store is None:
                raise RuntimeError("Support ticket storage is not configured.")
            operator_chat_id = str(config.get("operator_chat_id", "")).strip()
            operator_sender_id = str(config.get("operator_sender_id", "")).strip()
            ticket_id = str(context.variables.get("ticket_id", "")).strip()
            if not operator_chat_id or not operator_sender_id or not ticket_id:
                context.variables["handoff_status"] = "unconfigured"
                return "unconfigured"
            ticket = await asyncio.to_thread(
                self.support_store.get, context.bot_id, context.chat_id, ticket_id,
            )
            if ticket is None:
                raise ValueError("The support ticket does not exist for this chat.")
            operator_message = (
                "درخواست پشتیبانی جدید\n"
                f"شناسه: {ticket['ticket_id']}\n"
                f"عنوان: {ticket['subject']}\n"
                f"شرح: {ticket['description']}\n"
                f"شناسه گفتگو: {context.chat_id}\n"
                f"برای پاسخ: /reply {ticket['ticket_id']} متن پاسخ\n"
                f"برای بستن درخواست: /resolve {ticket['ticket_id']}"
            )
            try:
                await asyncio.wait_for(
                    self.sender.send_text(context.bot_id, operator_chat_id, operator_message),
                    timeout=self.send_timeout_seconds,
                )
            except TimeoutError:
                raise BlockTimeoutError from None
            assigned = await asyncio.to_thread(
                self.support_store.assign_operator,
                context.bot_id, context.chat_id, ticket_id,
                operator_chat_id, operator_sender_id,
            )
            if not assigned:
                raise ValueError("The support ticket could not be assigned.")
            context.variables["ticket_status"] = "waiting_operator"
            context.variables["handoff_status"] = "sent"
            return "sent"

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
