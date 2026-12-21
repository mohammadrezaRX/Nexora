"""Safe, allow-listed interpreter for version-1 bot graphs."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import secrets
import time
import unicodedata
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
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
from src.engine.template_customization import (
    default_values, schema_from_nodes, customization_graph_from_nodes,
)


logger = logging.getLogger(__name__)
_PLACEHOLDER = re.compile(r"{{\s*((?:(?:user|bot|template|form)\.)?[A-Za-z_][A-Za-z0-9_]*)\s*}}")


def _coerce_data_store_fields(fields: dict[str, Any], field_types: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(fields, dict):
        raise ValueError("فیلدهای مخزن داده باید یک مجموعه اطلاعات معتبر باشند.")
    if not isinstance(field_types, dict):
        raise ValueError("نوع فیلدهای مخزن داده معتبر نیست.")

    result = dict(fields)
    true_values = {"true", "1", "yes", "y", "on", "بله", "درست"}
    false_values = {"false", "0", "no", "n", "off", "خیر", "نه", "نادرست"}
    digit_map = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬", "01234567890123456789.,")

    for name, kind in field_types.items():
        if name not in result:
            raise ValueError(f"فیلد «{name}» برای تبدیل نوع وجود ندارد.")
        value = result[name]
        if kind == "text":
            if value is not None and not isinstance(value, str):
                result[name] = str(value)
        elif kind == "number":
            if isinstance(value, bool):
                raise ValueError(f"مقدار فیلد «{name}» باید عدد باشد.")
            if isinstance(value, (int, float)):
                number = Decimal(str(value))
            else:
                raw = str(value if value is not None else "").strip().translate(digit_map)
                raw = raw.replace(",", "")
                try:
                    number = Decimal(raw)
                except (InvalidOperation, ValueError):
                    raise ValueError(f"مقدار فیلد «{name}» باید عدد معتبر باشد.") from None
            if not number.is_finite():
                raise ValueError(f"مقدار فیلد «{name}» باید عدد محدود و معتبر باشد.")
            if number == number.to_integral_value():
                result[name] = int(number)
            else:
                converted = float(number)
                if not math.isfinite(converted):
                    raise ValueError(f"مقدار فیلد «{name}» خارج از محدودهٔ عددی پشتیبانی‌شده است.")
                result[name] = converted
        elif kind == "boolean":
            if isinstance(value, bool):
                result[name] = value
            elif isinstance(value, (int, float)) and value in (0, 1):
                result[name] = bool(value)
            else:
                normalized = str(value if value is not None else "").strip().casefold()
                if normalized in true_values:
                    result[name] = True
                elif normalized in false_values:
                    result[name] = False
                else:
                    raise ValueError(f"مقدار فیلد «{name}» باید درست یا نادرست باشد.")
        else:
            raise ValueError(f"نوع فیلد «{name}» پشتیبانی نمی‌شود.")
    return result



class TextSender(Protocol):
    async def send_text(self, bot_id: str, chat_id: str, text: str) -> str:
        """Send a text message and return the platform message ID."""

    async def is_chat_admin(self, bot_id: str, chat_id: str, user_id: str) -> bool: ...
    async def delete_message(self, bot_id: str, chat_id: str, message_id: str) -> None: ...
    async def ban_chat_member(self, bot_id: str, chat_id: str, user_id: str) -> None: ...
    async def unban_chat_member(self, bot_id: str, chat_id: str, user_id: str) -> None: ...
    async def get_chat_member(self, bot_id: str, chat_id: str, user_id: str) -> dict[str, Any]: ...
    async def get_chat_member_count(self, bot_id: str, chat_id: str) -> int: ...
    async def get_chat_administrators(self, bot_id: str, chat_id: str) -> list[dict[str, Any]]: ...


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
    user_variables: dict[str, Any] = field(default_factory=dict)
    bot_variables: dict[str, Any] = field(default_factory=dict)
    template_variables: dict[str, Any] = field(default_factory=dict)
    form_variables: dict[str, Any] = field(default_factory=dict)
    loop_counters: dict[str, int] = field(default_factory=dict)
    incoming_file_id: str | None = None
    incoming_file_name: str | None = None
    incoming_mime_type: str | None = None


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
        data_store=None,
        access_control_store=None,
        template_settings_store=None,
        file_store=None,
        file_downloader=None,
        file_sender=None,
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
        self.data_store = data_store
        self.access_control_store = access_control_store
        self.template_settings_store = template_settings_store
        self.file_store = file_store
        self.file_downloader = file_downloader
        self.file_sender = file_sender
        self.last_variable_snapshot: dict[str, dict[str, Any]] = {
            "execution": {}, "user": {}, "bot": {},
        }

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
        incoming_file_id: str | None = None,
        incoming_file_name: str | None = None,
        incoming_mime_type: str | None = None,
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

        bot_variables: dict[str, Any] = {}
        if self.conversation_store is not None:
            try:
                bot_variables = await asyncio.to_thread(
                    self.conversation_store.load, definition.bot_id, "__nexora_bot_scope__"
                )
            except Exception as exc:
                logger.warning("Could not load bot state (%s)", type(exc).__name__)

        user_variables: dict[str, Any] = {}
        if sender_id and self.conversation_store is not None:
            try:
                user_variables = await asyncio.to_thread(
                    self.conversation_store.load_user, definition.bot_id, sender_id
                )
            except Exception as exc:
                logger.warning("Could not load user state (%s)", type(exc).__name__)

        template_variables: dict[str, Any] = {}
        form_variables: dict[str, Any] = {}
        customization_graph = None
        try:
            customization_graph = customization_graph_from_nodes(definition.nodes)
            customization_schema = schema_from_nodes(definition.nodes)
            if customization_schema is not None:
                configured_values = (
                    await asyncio.to_thread(
                        self.template_settings_store.load_values,
                        definition.bot_id,
                        customization_schema,
                    )
                    if self.template_settings_store is not None
                    else default_values(customization_schema)
                )
                if customization_graph is not None:
                    form_variables = configured_values
                else:
                    # Legacy NXB v8 packages exposed the form values directly.
                    template_variables = configured_values
        except Exception as exc:
            logger.warning(
                "Could not load template settings for bot %s (%s)",
                definition.bot_id, type(exc).__name__,
            )

        context = ExecutionContext(
            bot_id=definition.bot_id,
            chat_id=chat_id,
            message_text=message_text,
            sender_id=sender_id,
            message_id=message_id,
            button_id=button_id,
            variables=variables,
            user_variables=user_variables,
            bot_variables=bot_variables,
            template_variables=template_variables,
            form_variables=form_variables,
            incoming_file_id=incoming_file_id,
            incoming_file_name=incoming_file_name,
            incoming_mime_type=incoming_mime_type,
        )
        if customization_graph is not None:
            try:
                await self._execute_template_workflow(customization_graph, context)
            except Exception as exc:
                logger.warning(
                    "Customization workflow failed closed for bot %s (%s)",
                    definition.bot_id, type(exc).__name__,
                )
                context.template_variables.clear()

        trace: list[ExecutionStep] = []
        active_input_id = variables.get("__active_input_node")
        resume_node = nodes.get(active_input_id) if isinstance(active_input_id, str) else None
        navigation_node_id = None
        if button_id and self.conversation_store is not None:
            raw_actions = variables.get("__store_nav_actions")
            if isinstance(raw_actions, str):
                try:
                    actions = json.loads(raw_actions)
                except (TypeError, json.JSONDecodeError):
                    actions = {}
                action = actions.get(button_id) if isinstance(actions, dict) else None
                if isinstance(action, dict):
                    candidate_id = action.get("node_id")
                    candidate_page = action.get("page")
                    candidate_node = nodes.get(candidate_id) if isinstance(candidate_id, str) else None
                    if (
                        candidate_node is not None
                        and candidate_node.kind == "data.store"
                        and candidate_node.config.get("operation") == "list"
                        and isinstance(candidate_page, int)
                        and not isinstance(candidate_page, bool)
                        and candidate_page >= 1
                    ):
                        navigation_node_id = candidate_id
                        variables["__store_requested_page"] = candidate_page
                        try:
                            await asyncio.to_thread(
                                self.conversation_store.delete,
                                definition.bot_id, chat_id, "__store_nav_actions",
                            )
                        except Exception as exc:
                            logger.warning(
                                "Could not consume data-store navigation action (%s)",
                                type(exc).__name__,
                            )
        # Old/foreign page buttons must never restart the bot's normal entry flow.
        stale_navigation_click = bool(
            button_id and button_id.startswith("ds_") and navigation_node_id is None
        )
        current_id: str | None = (
            None if stale_navigation_click else
            navigation_node_id
            if navigation_node_id is not None
            else resume_node.node_id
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

        self.last_variable_snapshot = {
            "execution": dict(context.variables),
            "user": dict(context.user_variables),
            "bot": dict(context.bot_variables),
            "template": dict(context.template_variables),
        }
        return result

    async def _execute_template_workflow(
        self, graph: dict[str, Any], parent_context: ExecutionContext,
    ) -> None:
        """Run the isolated customization graph before the main bot graph."""
        raw_nodes = graph["nodes"]
        raw_edges = graph["edges"]
        nodes = {
            item["id"]: Node(
                node_id=item["id"], kind=item["kind"], config=dict(item.get("config") or {})
            )
            for item in raw_nodes
        }
        edges = {
            (item["from"], item["output"]): item["to"]
            for item in raw_edges
        }
        # The child context is deliberately separate: local variables and form inputs
        # never leak into the live conversation or persistent user/bot state.
        context = ExecutionContext(
            bot_id=parent_context.bot_id,
            chat_id=parent_context.chat_id,
            message_text="",
            sender_id=parent_context.sender_id,
            variables={},
            template_variables={},
            form_variables=dict(parent_context.form_variables),
        )
        current_id = graph["entryNodeId"]
        steps = 0
        while current_id is not None:
            steps += 1
            if steps > 200:
                raise RuntimeError("Customization workflow exceeded its step limit.")
            node = nodes.get(current_id)
            if node is None:
                raise RuntimeError("Customization workflow references a missing node.")
            if node.kind == "trigger.message" or node.kind == "template.form_field":
                output = "next"
            elif node.kind in {"logic.condition", "data.set_variable"}:
                output = await self._execute_node(node, context)
            elif node.kind == "template.output":
                key = str(node.config["key"])
                value = self._render(str(node.config["value"]), context)
                context.template_variables[key] = self._normalize_message_text(value)
                output = "next"
            elif node.kind == "flow.end":
                output = None
            else:
                raise RuntimeError("A block is not permitted in the customization workflow.")
            current_id = edges.get((node.node_id, output)) if output is not None else None
        parent_context.template_variables = dict(context.template_variables)
        parent_context.form_variables.clear()

    @staticmethod
    def _variable_value(context: ExecutionContext, name: str):
        if name.startswith("user."):
            return context.user_variables.get(name[5:])
        if name.startswith("bot."):
            return context.bot_variables.get(name[4:])
        if name.startswith("template."):
            return context.template_variables.get(name[9:])
        if name.startswith("form."):
            return context.form_variables.get(name[5:])
        return context.variables.get(name)

    async def _set_variable_value(
        self, context: ExecutionContext, name: str, value: Any, scope: str,
        ttl_seconds: int | None = None,
    ) -> None:
        if scope == "user":
            if not context.sender_id or self.conversation_store is None:
                raise RuntimeError("User-scoped variables require persistent user storage.")
            key = name[5:] if name.startswith("user.") else name
            await asyncio.to_thread(
                self.conversation_store.set_user, context.bot_id, context.sender_id, key, value, ttl_seconds
            )
            context.user_variables[key] = value
        elif scope == "bot":
            if self.conversation_store is None:
                raise RuntimeError("Bot-scoped variables require persistent storage.")
            key = name[4:] if name.startswith("bot.") else name
            await asyncio.to_thread(
                self.conversation_store.set, context.bot_id, "__nexora_bot_scope__", key, value, ttl_seconds
            )
            context.bot_variables[key] = value
        elif scope == "conversation":
            if self.conversation_store is None:
                raise RuntimeError("Conversation state storage is not configured.")
            await asyncio.to_thread(
                self.conversation_store.set, context.bot_id, context.chat_id, name, value, ttl_seconds
            )
            context.variables[name] = value
        else:
            context.variables[name] = value

    async def _delete_variable_value(
        self, context: ExecutionContext, name: str, scope: str,
    ) -> None:
        if self.conversation_store is None and scope != "temporary":
            raise RuntimeError("Persistent state storage is not configured.")
        if scope == "user":
            if not context.sender_id:
                raise RuntimeError("User-scoped deletion requires a sender ID.")
            key = name[5:] if name.startswith("user.") else name
            await asyncio.to_thread(
                self.conversation_store.delete_user, context.bot_id, context.sender_id, key
            )
            context.user_variables.pop(key, None)
        elif scope == "bot":
            key = name[4:] if name.startswith("bot.") else name
            await asyncio.to_thread(
                self.conversation_store.delete, context.bot_id, "__nexora_bot_scope__", key
            )
            context.bot_variables.pop(key, None)
        elif scope == "conversation":
            await asyncio.to_thread(
                self.conversation_store.delete, context.bot_id, context.chat_id, name
            )
            context.variables.pop(name, None)
        else:
            context.variables.pop(name, None)

    async def _execute_node(self, node: Node, context: ExecutionContext) -> str | None:
        config = node.config

        if node.kind == "trigger.message":
            return "next"

        if node.kind == "data.set_variable":
            name = str(config["name"])
            if not name or not name.isidentifier():
                raise ValueError("Invalid variable name.")
            scope = str(config.get("scope", "temporary"))
            value = self._render(str(config["value"]), context)
            value_type = str(config.get("value_type", "text"))
            if value_type == "number":
                number = self._to_decimal(value)
                value = int(number) if number == number.to_integral_value() else float(number)
            elif value_type == "boolean":
                normalized = value.strip().lower()
                if normalized not in {"true", "false", "1", "0"}:
                    raise ValueError("Boolean variable must be true or false.")
                value = normalized in {"true", "1"}
            only_if_unset = bool(config.get("only_if_unset", False))
            current = (
                context.user_variables if scope == "user" else
                context.bot_variables if scope == "bot" else context.variables
            )
            if only_if_unset and name in current:
                return "next"
            ttl_value = int(config.get("ttl_seconds", -1))
            storage_ttl = None if ttl_value == -1 or scope == "temporary" else ttl_value
            await self._set_variable_value(context, name, value, scope, storage_ttl)
            return "next"

        if node.kind == "data.modify_variable":
            name = str(config["name"])
            scope = str(config["scope"])
            operation = str(config["operation"])
            if operation == "delete":
                await self._delete_variable_value(context, name, scope)
                return "next"
            current = self._variable_value(context, name)
            if current is None:
                raise ValueError(f"Variable '{name}' is not initialized.")
            try:
                left = Decimal(str(current))
                right_text = self._render(str(config.get("value", "1")), context)
                right = Decimal(right_text.strip())
            except (InvalidOperation, ValueError, TypeError):
                raise ValueError("Variable operation requires numeric operands.") from None
            if not left.is_finite() or not right.is_finite():
                raise ValueError("Variable operation requires finite numeric operands.")
            if operation == "set":
                result_value = right
            elif operation == "increment":
                result_value = left + right
            elif operation == "decrement":
                result_value = left - right
            elif operation == "add":
                result_value = left + right
            elif operation == "subtract":
                result_value = left - right
            elif operation == "multiply":
                result_value = left * right
            elif operation == "divide":
                if right == 0:
                    raise ValueError("Division by zero is not allowed.")
                result_value = left / right
            else:
                raise ValueError("Unsupported variable operation.")
            if not result_value.is_finite():
                raise ValueError("Variable operation produced a non-finite result.")
            if result_value == result_value.to_integral_value():
                stored_value: Any = int(result_value)
            else:
                stored_value = float(result_value)
                if not math.isfinite(stored_value):
                    raise ValueError("Variable operation result is outside the supported range.")
            ttl_value = int(config.get("ttl_seconds", -1))
            storage_ttl = None if ttl_value == -1 or scope == "temporary" else ttl_value
            await self._set_variable_value(context, name, stored_value, scope, storage_ttl)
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
            key = str(config["key"])
            scope = str(config.get("scope", "conversation"))
            await self._delete_variable_value(context, key, scope)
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

        if node.kind == "group.moderate_message":
            # Composite moderation module used by the dedicated Group Manager editor.
            # State is scoped by bot + sender; each key includes the current chat ID.
            if not context.sender_id:
                return "next"

            # Built-in group-owner commands are enabled only by their editor modules.
            command = str(context.message_text or "").strip().split()
            command_name = command[0].casefold() if command else ""
            member_commands = {
                "/count": bool(config.get("allow_member_count", False)),
                "/admins": bool(config.get("allow_admin_list", False)),
                "/member": bool(config.get("allow_member_lookup", False)),
                "/ban": bool(config.get("allow_ban", False)),
                "/unban": bool(config.get("allow_unban", False)),
                "/delete": bool(config.get("allow_delete", False)),
            }
            if command_name in member_commands and member_commands[command_name]:
                admin_method = getattr(self.sender, "is_chat_admin", None)
                try:
                    is_admin = bool(admin_method) and await asyncio.wait_for(
                        admin_method(context.bot_id, context.chat_id, context.sender_id),
                        timeout=self.send_timeout_seconds,
                    )
                except TimeoutError:
                    raise BlockTimeoutError from None
                except Exception as exc:
                    logger.warning("Group command permission lookup failed (%s)", type(exc).__name__)
                    is_admin = False
                if not is_admin:
                    await asyncio.wait_for(
                        self.sender.send_text(context.bot_id, context.chat_id, "این دستور فقط برای مدیران گروه فعال است."),
                        timeout=self.send_timeout_seconds,
                    )
                    return "next"
                target_id = command[1].strip() if len(command) > 1 else ""
                if command_name in {"/member", "/ban", "/unban"} and (not target_id or len(target_id) > 256):
                    await asyncio.wait_for(
                        self.sender.send_text(context.bot_id, context.chat_id, "شناسه عضو را پس از دستور وارد کن."),
                        timeout=self.send_timeout_seconds,
                    )
                    return "next"
                if command_name == "/count":
                    value = await asyncio.wait_for(
                        self.sender.get_chat_member_count(context.bot_id, context.chat_id),
                        timeout=self.send_timeout_seconds,
                    )
                    response_text = f"تعداد اعضای گروه: {value}"
                elif command_name == "/admins":
                    values = await asyncio.wait_for(
                        self.sender.get_chat_administrators(context.bot_id, context.chat_id),
                        timeout=self.send_timeout_seconds,
                    )
                    names = [str(item.get("user_id") or item.get("username") or "مدیر")
                             for item in values[:20] if isinstance(item, dict)]
                    response_text = "مدیران گروه:\n" + ("\n".join(names) if names else "فهرست خالی است.")
                elif command_name == "/member":
                    value = await asyncio.wait_for(
                        self.sender.get_chat_member(context.bot_id, context.chat_id, target_id),
                        timeout=self.send_timeout_seconds,
                    )
                    safe_fields = ("user_id", "status", "role", "username", "first_name")
                    safe_member = {key: value[key] for key in safe_fields if key in value}
                    response_text = "اطلاعات عضو:\\n" + json.dumps(safe_member, ensure_ascii=False, default=str)[:1200]
                elif command_name == "/ban":
                    await asyncio.wait_for(
                        self.sender.ban_chat_member(context.bot_id, context.chat_id, target_id),
                        timeout=self.send_timeout_seconds,
                    )
                    response_text = "عضو مسدود شد."
                elif command_name == "/unban":
                    await asyncio.wait_for(
                        self.sender.unban_chat_member(context.bot_id, context.chat_id, target_id),
                        timeout=self.send_timeout_seconds,
                    )
                    response_text = "مسدودیت عضو برداشته شد."
                else:
                    if not context.message_id:
                        response_text = "شناسه پیام برای حذف در دسترس نیست."
                    else:
                        await asyncio.wait_for(
                            self.sender.delete_message(context.bot_id, context.chat_id, context.message_id),
                            timeout=self.send_timeout_seconds,
                        )
                        response_text = "پیام حذف شد."
                await asyncio.wait_for(
                    self.sender.send_text(context.bot_id, context.chat_id, response_text),
                    timeout=self.send_timeout_seconds,
                )
                return "next"

            if bool(config.get("exempt_admins", True)):
                admin_method = getattr(self.sender, "is_chat_admin", None)
                if admin_method is not None:
                    try:
                        is_admin = await asyncio.wait_for(
                            admin_method(context.bot_id, context.chat_id, context.sender_id),
                            timeout=self.send_timeout_seconds,
                        )
                    except TimeoutError:
                        raise BlockTimeoutError from None
                    except Exception as exc:
                        logger.warning("Group moderation admin lookup unavailable for bot %s (%s)", context.bot_id, type(exc).__name__)
                        # Never apply automatic penalties when role lookup is uncertain.
                        return "next"
                    if is_admin is True:
                        return "next"

            text = unicodedata.normalize("NFKC", str(context.message_text or "")).casefold()
            violations: list[str] = []
            if bool(config.get("link_filter", False)) and re.search(r"(?:https?://|www\.)\S+", text):
                violations.append("link")

            raw_keywords = config.get("keywords", "")
            if bool(config.get("keyword_filter", False)) and isinstance(raw_keywords, str):
                keywords = [unicodedata.normalize("NFKC", item).strip().casefold()
                            for item in raw_keywords.splitlines() if item.strip()]
                if any(word in text for word in keywords):
                    violations.append("keyword")

            now = time.time()
            state_key = "__nx_group_state_" + context.chat_id
            state = context.user_variables.get(state_key)
            if not isinstance(state, dict):
                state = {}

            slow_seconds = int(config.get("slow_mode_seconds", 0) or 0)
            last_at = float(state.get("last_message_at", 0) or 0)
            if slow_seconds and last_at and now - last_at < slow_seconds:
                violations.append("slow_mode")
            state["last_message_at"] = now

            duplicate_window = int(config.get("duplicate_window_seconds", 0) or 0)
            max_repeats = int(config.get("max_repeats", 3) or 3)
            normalized_text = " ".join(text.split())
            previous_text = str(state.get("last_message_text", ""))
            previous_at = float(state.get("last_message_at_for_duplicate", 0) or 0)
            repeats = int(state.get("repeat_count", 0) or 0)
            if duplicate_window and normalized_text and normalized_text == previous_text and now - previous_at <= duplicate_window:
                repeats += 1
                if repeats >= max_repeats:
                    violations.append("duplicate")
            else:
                repeats = 1
            state["last_message_text"] = normalized_text[:2048]
            state["last_message_at_for_duplicate"] = now
            state["repeat_count"] = repeats

            warning_limit = int(config.get("warning_limit", 0) or 0)
            warning_key = "__nx_group_warnings_" + context.chat_id
            warnings = int(context.user_variables.get(warning_key, 0) or 0)
            if violations:
                warnings += 1
                await self._set_variable_value(context, state_key, state, "user", 2_592_000)
                if context.message_id:
                    delete_method = getattr(self.sender, "delete_message", None)
                    if delete_method is not None:
                        try:
                            await asyncio.wait_for(
                                delete_method(context.bot_id, context.chat_id, context.message_id),
                                timeout=self.send_timeout_seconds,
                            )
                        except TimeoutError:
                            raise BlockTimeoutError from None
                if warning_limit:
                    await self._set_variable_value(context, warning_key, warnings, "user", 2_592_000)
                    if warnings >= warning_limit and str(config.get("warning_action", "warn")) == "ban":
                        ban_method = getattr(self.sender, "ban_chat_member", None)
                        if ban_method is not None:
                            try:
                                await asyncio.wait_for(
                                    ban_method(context.bot_id, context.chat_id, context.sender_id),
                                    timeout=self.send_timeout_seconds,
                                )
                            except TimeoutError:
                                raise BlockTimeoutError from None
                    if warnings == warning_limit:
                        warning_text = str(config.get("warning_text", "")).strip()
                        if warning_text:
                            try:
                                await asyncio.wait_for(
                                    self.sender.send_text(context.bot_id, context.chat_id, warning_text),
                                    timeout=self.send_timeout_seconds,
                                )
                            except TimeoutError:
                                raise BlockTimeoutError from None
            else:
                await self._set_variable_value(context, state_key, state, "user", 2_592_000)

            if self.generic_record_store is not None and bool(config.get("log_activity", True)):
                try:
                    record_id = uuid.uuid4().hex
                    await asyncio.to_thread(
                        self.generic_record_store.upsert,
                        context.bot_id, context.chat_id, "group_activity", record_id,
                        {"sender_id": context.sender_id, "event": "moderation" if violations else "message",
                         "violations": ",".join(violations), "created_at": int(now)},
                    )
                    prune = getattr(self.generic_record_store, "prune_older_than_days", None)
                    if prune is not None:
                        await asyncio.to_thread(
                            prune, context.bot_id, context.chat_id, "group_activity",
                            int(config.get("report_retention_days", 30)),
                        )
                except Exception as exc:
                    logger.warning("Could not persist group activity record (%s)", type(exc).__name__)
            return "next"

        if node.kind == "group.slow_mode":
            if not context.sender_id:
                return "allowed"
            seconds = int(config["seconds"])
            if bool(config.get("exempt_admins", True)):
                admin_method = getattr(self.sender, "is_chat_admin", None)
                if admin_method is not None:
                    try:
                        is_admin = await asyncio.wait_for(
                            admin_method(context.bot_id, context.chat_id, context.sender_id),
                            timeout=self.send_timeout_seconds,
                        )
                    except TimeoutError:
                        raise BlockTimeoutError from None
                    except Exception as exc:
                        logger.warning("Slow-mode admin lookup failed closed for bot %s (%s)", context.bot_id, type(exc).__name__)
                        is_admin = False
                    if is_admin is True:
                        return "allowed"
            key = "__nexora_slow_mode_until_" + context.chat_id
            now = time.time()
            try:
                until = float(context.user_variables.get(key, 0) or 0)
            except (TypeError, ValueError):
                until = 0
            if now < until:
                if context.message_id:
                    delete_method = getattr(self.sender, "delete_message", None)
                    if delete_method is not None:
                        try:
                            await asyncio.wait_for(
                                delete_method(context.bot_id, context.chat_id, context.message_id),
                                timeout=self.send_timeout_seconds,
                            )
                        except TimeoutError:
                            raise BlockTimeoutError from None
                return "limited"
            await self._set_variable_value(context, key, now + seconds, "user", seconds + 2)
            return "allowed"

        if node.kind == "group.check_admin":
            user_id = self._render(
                str(config.get("user_id", "{{sender_id}}")), context
            ).strip() or str(context.sender_id or "")
            sender_method = getattr(self.sender, "is_chat_admin", None)
            if not user_id or sender_method is None:
                return "false"
            try:
                is_admin = await asyncio.wait_for(
                    sender_method(context.bot_id, context.chat_id, user_id),
                    timeout=self.send_timeout_seconds,
                )
            except TimeoutError:
                raise BlockTimeoutError from None
            except Exception as exc:
                # A failed role lookup must never grant administrative access.
                logger.warning(
                    "Group admin check failed closed for bot %s (%s)",
                    context.bot_id, type(exc).__name__,
                )
                return "false"
            return "true" if is_admin is True else "false"

        if node.kind == "group.delete_message":
            message_id = self._render(
                str(config.get("message_id", "{{message_id}}")), context
            ).strip() or str(context.message_id or "")
            if not message_id:
                raise ValueError("برای حذف پیام، شناسهٔ پیام در دسترس نیست.")
            sender_method = getattr(self.sender, "delete_message", None)
            if sender_method is None:
                raise RuntimeError("The configured sender does not support group message deletion.")
            try:
                await asyncio.wait_for(
                    sender_method(context.bot_id, context.chat_id, message_id),
                    timeout=self.send_timeout_seconds,
                )
            except TimeoutError:
                raise BlockTimeoutError from None
            return "next"

        if node.kind in {"group.ban_member", "group.unban_member"}:
            user_id = self._render(str(config["user_id"]), context).strip()
            if not user_id:
                raise ValueError("شناسهٔ عضو گروه خالی است.")
            method_name = "ban_chat_member" if node.kind == "group.ban_member" else "unban_chat_member"
            sender_method = getattr(self.sender, method_name, None)
            if sender_method is None:
                raise RuntimeError("The configured sender does not support group member moderation.")
            try:
                await asyncio.wait_for(
                    sender_method(context.bot_id, context.chat_id, user_id),
                    timeout=self.send_timeout_seconds,
                )
            except TimeoutError:
                raise BlockTimeoutError from None
            return "next"

        if node.kind == "group.get_member":
            user_id = self._render(str(config["user_id"]), context).strip()
            if not user_id:
                raise ValueError("شناسهٔ عضو گروه خالی است.")
            sender_method = getattr(self.sender, "get_chat_member", None)
            if sender_method is None:
                raise RuntimeError("The configured sender does not support group member lookup.")
            try:
                member = await asyncio.wait_for(
                    sender_method(context.bot_id, context.chat_id, user_id),
                    timeout=self.send_timeout_seconds,
                )
            except TimeoutError:
                raise BlockTimeoutError from None
            if not isinstance(member, dict):
                raise ValueError("اطلاعات عضو گروه معتبر نیست.")
            context.variables[str(config["result_variable"])] = json.dumps(
                member, ensure_ascii=False, separators=(",", ":"), default=str,
            )
            return "next"

        if node.kind == "group.member_count":
            sender_method = getattr(self.sender, "get_chat_member_count", None)
            if sender_method is None:
                raise RuntimeError("The configured sender does not support group member counts.")
            try:
                count = await asyncio.wait_for(
                    sender_method(context.bot_id, context.chat_id),
                    timeout=self.send_timeout_seconds,
                )
            except TimeoutError:
                raise BlockTimeoutError from None
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError("تعداد اعضای گروه معتبر نیست.")
            context.variables[str(config["result_variable"])] = count
            return "next"

        if node.kind == "group.get_administrators":
            sender_method = getattr(self.sender, "get_chat_administrators", None)
            if sender_method is None:
                raise RuntimeError("The configured sender does not support group administrator lookup.")
            try:
                admins = await asyncio.wait_for(
                    sender_method(context.bot_id, context.chat_id),
                    timeout=self.send_timeout_seconds,
                )
            except TimeoutError:
                raise BlockTimeoutError from None
            if not isinstance(admins, list):
                raise ValueError("فهرست مدیران گروه معتبر نیست.")
            context.variables[str(config["result_variable"])] = json.dumps(
                admins, ensure_ascii=False, separators=(",", ":"), default=str,
            )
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

        if node.kind == "time.now":
            zone_name = str(config.get("timezone", "Asia/Tehran"))
            try:
                zone = ZoneInfo(zone_name)
            except Exception:
                raise ValueError("منطقهٔ زمانی معتبر نیست.") from None
            current = datetime.now(zone)
            calendar = str(config.get("calendar", "gregorian"))
            value = (
                self._format_datetime(current, "%Y-%m-%dT%H:%M:%S%z", calendar)
                if calendar == "jalali" else current.isoformat(timespec="seconds")
            )
            context.variables[str(config["result_variable"])] = value
            return "next"

        if node.kind == "time.format":
            zone_name = str(config.get("timezone", "Asia/Tehran"))
            try:
                zone = ZoneInfo(zone_name)
            except Exception:
                raise ValueError("منطقهٔ زمانی معتبر نیست.") from None
            raw_value = self._render(str(config["value"]), context).strip()
            pattern = str(config["format"])
            calendar = str(config.get("calendar", "gregorian"))
            parsed = self._parse_datetime(raw_value, zone, calendar)
            try:
                formatted = self._format_datetime(parsed, pattern, calendar)
            except (ValueError, OverflowError):
                raise ValueError("قالب تاریخ یا زمان معتبر نیست.") from None
            context.variables[str(config["result_variable"])] = formatted
            return "next"

        if node.kind == "time.diff":
            zone_name = str(config.get("timezone", "Asia/Tehran"))
            try:
                zone = ZoneInfo(zone_name)
            except Exception:
                raise ValueError("منطقهٔ زمانی معتبر نیست.") from None
            calendar = str(config.get("calendar", "gregorian"))
            start = self._parse_datetime(self._render(str(config["start"]), context), zone, calendar)
            end = self._parse_datetime(self._render(str(config["end"]), context), zone, calendar)
            seconds = (end - start).total_seconds()
            unit = str(config["unit"])
            divisor = {"seconds": 1, "minutes": 60, "hours": 3600, "days": 86400}.get(unit)
            if divisor is None:
                raise ValueError("واحد اختلاف زمانی معتبر نیست.")
            value = seconds / divisor
            if value.is_integer():
                value = int(value)
            context.variables[str(config["result_variable"])] = value
            return "next"

        if node.kind == "value.generate":
            mode = str(config["mode"])
            result_name = str(config["result_variable"])
            if mode == "uuid":
                prefix = str(config.get("prefix", ""))
                if not re.fullmatch(r"[A-Za-z0-9_-]{0,20}", prefix):
                    raise ValueError("پیشوند شناسه معتبر نیست.")
                generated = prefix + uuid.uuid4().hex.upper()
            elif mode == "random_integer":
                minimum, maximum = config.get("minimum"), config.get("maximum")
                if (isinstance(minimum, bool) or not isinstance(minimum, int)
                        or isinstance(maximum, bool) or not isinstance(maximum, int)
                        or maximum < minimum or maximum - minimum > 10**15):
                    raise ValueError("بازهٔ عدد تصادفی معتبر نیست.")
                generated = minimum + secrets.randbelow(maximum - minimum + 1)
            elif mode == "random_decimal":
                try:
                    minimum = Decimal(str(config["minimum"]))
                    maximum = Decimal(str(config["maximum"]))
                    places = int(config.get("decimal_places", 2))
                except (InvalidOperation, ValueError, TypeError):
                    raise ValueError("بازهٔ عدد تصادفی معتبر نیست.") from None
                if (not minimum.is_finite() or not maximum.is_finite()
                        or maximum < minimum or not 0 <= places <= 8):
                    raise ValueError("بازه یا دقت عدد تصادفی معتبر نیست.")
                scale = Decimal(10) ** places
                low = int((minimum * scale).to_integral_value(rounding="ROUND_CEILING"))
                high = int((maximum * scale).to_integral_value(rounding="ROUND_FLOOR"))
                if high < low or high - low > 10**15:
                    raise ValueError("بازه با تعداد رقم اعشار انتخاب‌شده سازگار نیست.")
                generated_decimal = Decimal(low + secrets.randbelow(high - low + 1)) / scale
                generated = int(generated_decimal) if generated_decimal == generated_decimal.to_integral_value() else float(generated_decimal)
            else:
                raise ValueError("نوع تولید مقدار پشتیبانی نمی‌شود.")
            context.variables[result_name] = generated
            return "next"

        if node.kind == "data.store":
            if self.data_store is None:
                raise RuntimeError("Structured data storage is not configured.")
            operation = str(config["operation"])
            collection = str(config["collection"])
            scope = str(config["scope"])
            scope_id = (
                context.chat_id if scope == "conversation"
                else context.sender_id if scope == "user"
                else context.bot_id
            )
            if scope == "user" and not scope_id:
                raise ValueError("ذخیره‌سازی در محدودهٔ کاربر به شناسهٔ فرستنده نیاز دارد.")
            raw_fields = config.get("fields", {})
            def render_nested(value):
                if isinstance(value, str):
                    return self._render(value, context)
                if isinstance(value, list):
                    return [render_nested(item) for item in value]
                if isinstance(value, dict):
                    return {str(key): render_nested(item) for key, item in value.items()}
                return value
            fields = render_nested(raw_fields)
            fields = _coerce_data_store_fields(fields, config.get("field_types", {}))
            record_id = self._render(str(config.get("record_id", "")), context).strip()
            if operation == "create":
                record = await asyncio.to_thread(
                    self.data_store.create, context.bot_id, scope, scope_id, collection, fields,
                    record_id=record_id or None,
                    id_prefix=self._render(str(config.get("id_prefix", "")), context),
                )
            elif operation == "get":
                record = await asyncio.to_thread(
                    self.data_store.get, context.bot_id, scope, scope_id, collection, record_id,
                )
            elif operation == "update":
                record = await asyncio.to_thread(
                    self.data_store.update, context.bot_id, scope, scope_id, collection, record_id, fields,
                )
            elif operation == "delete":
                deleted = await asyncio.to_thread(
                    self.data_store.delete, context.bot_id, scope, scope_id, collection, record_id,
                )
                record = {"id": record_id, "collection": collection, "fields": {}} if deleted else None
            elif operation == "list":
                requested_page = context.variables.pop(
                    "__store_requested_page", config.get("start_page", 1)
                )
                items_per_message = int(config.get("items_per_message", config.get("page_size", config.get("limit", 5))))
                category_field = str(config.get("category_field", "")).strip()
                category_value = self._render(str(config.get("category_value", "")), context)
                filter_field = str(config.get("filter_field", "")).strip()
                filter_value = self._render(str(config.get("filter_value", "")), context)
                record = await asyncio.to_thread(
                    self.data_store.list_page,
                    context.bot_id, scope, scope_id, collection,
                    page=int(requested_page), page_size=items_per_message,
                    category_field=category_field,
                    category_value=category_value if category_field and category_value != "" else None,
                    filter_field=filter_field,
                    filter_operator=str(config.get("filter_operator", "eq")),
                    filter_value=filter_value if filter_field and filter_value != "" else None,
                    sort_by=str(config.get("sort_by", "updated_at")),
                    sort_order=str(config.get("sort_order", "desc")),
                )
                record["collection"] = collection
            else:
                raise ValueError("Unsupported structured data operation.")

            if record is None or (operation == "list" and not record.get("records")):
                context.variables["store_found"] = False
                if operation == "list":
                    context.variables.update({
                        "store_count": 0,
                        "store_page": int(record.get("page", 1)) if record else 1,
                        "store_pages": 0,
                        "store_total": 0,
                    })
                    if self.conversation_store is not None:
                        await asyncio.to_thread(
                            self.conversation_store.delete,
                            context.bot_id, context.chat_id, "__store_nav_actions",
                        )
                    empty_text = self._render(
                        str(config.get("empty_template", "موردی برای نمایش پیدا نشد.")), context,
                    )
                    try:
                        await asyncio.wait_for(
                            self.sender.send_text(context.bot_id, context.chat_id, empty_text),
                            timeout=self.send_timeout_seconds,
                        )
                    except TimeoutError:
                        raise BlockTimeoutError from None
                return "not_found"

            context.variables["store_found"] = True
            if operation == "list":
                context.variables.update({
                    "store_count": record["total_count"],
                    "store_page": record["page"],
                    "store_pages": record["total_pages"],
                    "store_total": record["total_count"],
                })
                display_template = str(config.get(
                    "display_template", "نام: {{name}}"
                )).strip()
                if not display_template:
                    display_template = "نام: {{name}}"
                rendered_records = []
                first_index = (record["page"] - 1) * record["page_size"] + 1
                for index, item in enumerate(record["records"], start=first_index):
                    values = dict(item.get("fields") or {})
                    values.update({
                        "id": item.get("id", ""),
                        "record_id": item.get("id", ""),
                        "created_at": item.get("created_at", ""),
                        "updated_at": item.get("updated_at", ""),
                        "store_page": record["page"],
                        "store_pages": record["total_pages"],
                        "store_total": record["total_count"],
                        "store_count": record["total_count"],
                        "index": index,
                    })
                    rendered_records.append(
                        self._render_data_record(display_template, context, values)
                    )
                body = "\n\n".join(rendered_records)
                footer_template = str(config.get("page_footer", "")).strip()
                if footer_template:
                    body += "\n\n" + self._render(footer_template, context)
                body = self._normalize_message_text(body)
                if len(body) > MAX_MESSAGE_CHARS:
                    body = body[:MAX_MESSAGE_CHARS - 1].rstrip() + "…"

                inline_enabled = bool(config.get("inline_navigation", True))
                inline_method = getattr(self.sender, "send_inline_keypad", None)
                buttons = []
                button_ids = []
                actions = {}
                if inline_enabled and inline_method is not None and self.conversation_store is not None:
                    button_row = []
                    id_row = []
                    if record["has_previous"]:
                        previous_id = "ds_" + secrets.token_urlsafe(8)
                        button_row.append(str(config.get("previous_label", "◀ قبلی"))[:64])
                        id_row.append(previous_id)
                        actions[previous_id] = {"node_id": node.node_id, "page": record["page"] - 1}
                    if record["has_next"]:
                        next_id = "ds_" + secrets.token_urlsafe(8)
                        button_row.append(str(config.get("next_label", "بعدی ▶"))[:64])
                        id_row.append(next_id)
                        actions[next_id] = {"node_id": node.node_id, "page": record["page"] + 1}
                    if button_row:
                        buttons = [button_row]
                        button_ids = [id_row]
                try:
                    if buttons:
                        await asyncio.to_thread(
                            self.conversation_store.set,
                            context.bot_id, context.chat_id, "__store_nav_actions",
                            json.dumps(actions, ensure_ascii=False, separators=(",", ":")), 2592000,
                        )
                        await asyncio.wait_for(
                            inline_method(
                                context.bot_id, context.chat_id, body, buttons, button_ids,
                            ),
                            timeout=self.send_timeout_seconds,
                        )
                    else:
                        if self.conversation_store is not None:
                            await asyncio.to_thread(
                                self.conversation_store.delete,
                                context.bot_id, context.chat_id, "__store_nav_actions",
                            )
                        await asyncio.wait_for(
                            self.sender.send_text(context.bot_id, context.chat_id, body),
                            timeout=self.send_timeout_seconds,
                        )
                except TimeoutError:
                    raise BlockTimeoutError from None
            else:
                stored_id = str(record.get("id", record_id))
                context.variables["store_id"] = stored_id
                id_variable = str(config.get("id_variable", "")).strip()
                if id_variable:
                    context.variables[id_variable] = stored_id
                record_fields = record.get("fields", {})
                for source_name, target_name in config.get("field_variables", {}).items():
                    context.variables[str(target_name)] = record_fields.get(str(source_name))
            result_variable = str(config.get("result_variable", "")).strip()
            if result_variable:
                context.variables[result_variable] = record
            return "success"

        if node.kind == "logic.condition":
            condition_type = str(config.get("condition_type", "variable"))
            if condition_type == "permission":
                matched = False
                if self.access_control_store is not None and context.sender_id:
                    try:
                        matched = await asyncio.to_thread(
                            self.access_control_store.has_permission,
                            context.bot_id,
                            context.sender_id,
                            str(config["permission"]),
                        )
                    except Exception as exc:
                        # Access checks fail closed: storage errors never grant permission.
                        logger.warning(
                            "Permission check failed closed for bot %s (%s)",
                            context.bot_id, type(exc).__name__,
                        )
                        matched = False
                return "true" if matched else "false"

            variable_name = str(config["variable"])
            left = self._variable_value(context, variable_name)
            exists = left is not None or (
                variable_name[5:] in context.user_variables if variable_name.startswith("user.")
                else variable_name[4:] in context.bot_variables if variable_name.startswith("bot.")
                else variable_name[9:] in context.template_variables if variable_name.startswith("template.")
                else variable_name[5:] in context.form_variables if variable_name.startswith("form.")
                else variable_name in context.variables
            )
            operator = str(config["operator"])
            if operator == "exists":
                matched = exists
            elif operator == "not_exists":
                matched = not exists
            elif operator == "is_true":
                matched = exists and left is True
            elif operator == "is_false":
                matched = exists and left is False
            elif operator == "is_empty":
                matched = not exists or left is None or (isinstance(left, str) and not left.strip())
            elif operator == "not_empty":
                matched = exists and left is not None and (not isinstance(left, str) or bool(left.strip()))
            else:
                if not exists:
                    raise ValueError("Condition references an undefined variable; use exists/not_exists to test it.")
                raw_right = config.get("value", "")
                right = self._render(str(raw_right), context) if isinstance(raw_right, str) else raw_right
                if operator in {"gt", "gte", "lt", "lte"}:
                    a, b = self._to_decimal(str(left)), self._to_decimal(str(right))
                    matched = {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[operator]
                else:
                    a, b = str(left), str(right)
                    if operator == "eq": matched = left == right or a == b
                    elif operator == "ne": matched = not (left == right or a == b)
                    elif operator == "contains": matched = b in a
                    elif operator == "not_contains": matched = b not in a
                    elif operator == "starts_with": matched = a.startswith(b)
                    elif operator == "ends_with": matched = a.endswith(b)
                    else: raise ValueError("Unsupported condition operator.")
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

            attempts_key = "__input_attempts_" + node.node_id
            if not valid:
                attempts = int(context.variables.get(attempts_key, 0)) + 1
                invalid_message = self._normalize_message_text(
                    self._render(str(config["invalid_message"]), context)
                ) or "مقدار واردشده معتبر نیست؛ دوباره تلاش کن."
                try:
                    await asyncio.wait_for(
                        self.sender.send_text(context.bot_id, context.chat_id, invalid_message),
                        timeout=self.send_timeout_seconds,
                    )
                except TimeoutError:
                    raise BlockTimeoutError from None
                # Old NXB graphs retain their old invalid branch behavior.
                if "max_attempts" not in config:
                    return "invalid"
                maximum_attempts = int(config["max_attempts"])
                if attempts < maximum_attempts:
                    await asyncio.to_thread(
                        self.conversation_store.set, context.bot_id, context.chat_id,
                        attempts_key, attempts, storage_ttl,
                    )
                    context.variables[attempts_key] = attempts
                    if config.get("send_prompt", True):
                        prompt = self._normalize_message_text(
                            self._render(str(config["prompt"]), context)
                        )
                        if prompt:
                            try:
                                await asyncio.wait_for(
                                    self.sender.send_text(context.bot_id, context.chat_id, prompt),
                                    timeout=self.send_timeout_seconds,
                                )
                            except TimeoutError:
                                raise BlockTimeoutError from None
                    return "waiting"
                for key_to_clear in (pending_key, active_key, attempts_key):
                    await asyncio.to_thread(
                        self.conversation_store.delete, context.bot_id, context.chat_id, key_to_clear
                    )
                    context.variables.pop(key_to_clear, None)
                return "exhausted"

            stored_candidate = candidate
            if input_type == "number":
                numeric = Decimal(candidate)
                if not numeric.is_finite():
                    raise ValueError("Captured number must be finite.")
                if numeric == numeric.to_integral_value():
                    stored_candidate = int(numeric)
                else:
                    converted = float(numeric)
                    if not math.isfinite(converted):
                        raise ValueError("Captured number is outside the supported range.")
                    stored_candidate = converted

            await asyncio.to_thread(
                self.conversation_store.set,
                context.bot_id, context.chat_id, variable, stored_candidate, storage_ttl,
            )
            await asyncio.to_thread(
                self.conversation_store.delete,
                context.bot_id, context.chat_id, pending_key,
            )
            await asyncio.to_thread(
                self.conversation_store.delete,
                context.bot_id, context.chat_id, active_key,
            )
            await asyncio.to_thread(
                self.conversation_store.delete,
                context.bot_id, context.chat_id, "__input_attempts_" + node.node_id,
            )
            context.variables[variable] = stored_candidate
            context.variables.pop(pending_key, None)
            context.variables.pop(active_key, None)
            return "captured"

        if node.kind == "flow.repeat":
            count = int(config["iterations"])
            completed = context.loop_counters.get(node.node_id, 0)
            if completed < count:
                context.loop_counters[node.node_id] = completed + 1
                return "body"
            context.loop_counters.pop(node.node_id, None)
            return "done"

        if node.kind == "flow.while":
            maximum = int(config["max_iterations"])
            completed = context.loop_counters.get(node.node_id, 0)
            if completed >= maximum:
                context.loop_counters.pop(node.node_id, None)
                return "done"
            variable_name = str(config["variable"])
            left = self._variable_value(context, variable_name)
            exists = left is not None or (
                variable_name[5:] in context.user_variables if variable_name.startswith("user.")
                else variable_name[4:] in context.bot_variables if variable_name.startswith("bot.")
                else variable_name in context.variables
            )
            if not exists:
                raise ValueError("While condition references an undefined variable.")
            operator = str(config["operator"])
            raw_right = config.get("value", "")
            right = self._render(str(raw_right), context) if isinstance(raw_right, str) else raw_right
            if operator in {"gt", "gte", "lt", "lte"}:
                a, b = self._to_decimal(str(left)), self._to_decimal(str(right))
                matched = {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[operator]
            else:
                a, b = str(left), str(right)
                comparisons = {
                    "eq": a == b, "ne": a != b, "contains": b in a,
                    "not_contains": b not in a, "starts_with": a.startswith(b),
                    "ends_with": a.endswith(b), "is_empty": not a.strip(),
                    "not_empty": bool(a.strip()),
                    "is_true": a.strip().lower() in {"true", "1"},
                    "is_false": a.strip().lower() in {"false", "0"},
                }
                if operator not in comparisons:
                    raise ValueError("Unsupported while condition operator.")
                matched = comparisons[operator]
            if not matched:
                context.loop_counters.pop(node.node_id, None)
                return "done"
            context.loop_counters[node.node_id] = completed + 1
            return "body"

        if node.kind == "flow.once":
            if self.conversation_store is None:
                raise RuntimeError("Run-once gate requires persistent state storage.")
            scope = str(config["scope"])
            key = "__once_" + node.node_id
            if scope == "user":
                if not context.sender_id:
                    raise RuntimeError("User-scoped run-once requires a sender ID.")
                stored = await asyncio.to_thread(
                    self.conversation_store.load_user, context.bot_id, context.sender_id
                )
                previous = stored.get(key)
            elif scope == "bot":
                stored = await asyncio.to_thread(
                    self.conversation_store.load, context.bot_id, "__nexora_bot_scope__"
                )
                previous = stored.get(key)
            else:
                previous = context.variables.get(key)
            now = int(time.time())
            interval = int(config["interval_seconds"])
            if previous is not None and (interval == 0 or now - int(previous) < interval):
                return "skipped"
            if scope == "user":
                await asyncio.to_thread(
                    self.conversation_store.set_user, context.bot_id, context.sender_id, key, now, None
                )
                context.user_variables[key] = now
            elif scope == "bot":
                await asyncio.to_thread(
                    self.conversation_store.set, context.bot_id, "__nexora_bot_scope__", key, now, None
                )
                context.bot_variables[key] = now
            else:
                await asyncio.to_thread(
                    self.conversation_store.set, context.bot_id, context.chat_id, key, now, None
                )
                context.variables[key] = now
            return "proceed"

        if node.kind == "file.receive":
            if self.file_store is None or self.file_downloader is None:
                raise RuntimeError("Runtime file storage is not configured.")
            if not context.incoming_file_id:
                return "failed"
            try:
                data = await self.file_downloader(
                    context.bot_id, context.incoming_file_id, int(config["max_bytes"])
                )
            except Exception as exc:
                logger.warning("Incoming file download failed for bot %s (%s)", context.bot_id, type(exc).__name__)
                return "failed"
            scope = str(config["scope"])
            store_scope = {"conversation": "chat"}.get(scope, scope)
            owner_id = context.sender_id if scope == "user" else context.chat_id if scope == "conversation" else None
            try:
                stored = await asyncio.to_thread(
                    self.file_store.save_bytes, context.bot_id, store_scope, owner_id,
                    context.incoming_file_name or "upload.bin", context.incoming_mime_type, data,
                )
            except Exception as exc:
                logger.warning("Incoming file storage failed for bot %s (%s)", context.bot_id, type(exc).__name__)
                return "failed"
            await self._set_variable_value(
                context, str(config["variable"]), stored["ref"],
                "conversation" if scope == "conversation" else scope,
            )
            return "success"

        if node.kind == "file.project":
            if self.file_store is None:
                raise RuntimeError("Project file storage is not configured.")
            asset_id = str(config["asset_id"])
            items = await asyncio.to_thread(
                self.file_store.list_files, context.bot_id, "bot", None, limit=100,
            )
            metadata = next((item for item in items if item.get("sha256") == asset_id), None)
            if metadata is None:
                return "not_found"
            await self._set_variable_value(
                context, "bot." + str(config["variable"]), "file://" + metadata["file_id"], "bot"
            )
            return "success"

        if node.kind == "file.send":
            if self.file_store is None or self.file_sender is None:
                raise RuntimeError("File sending is not configured.")
            reference = str(self._variable_value(context, str(config["file_variable"])) or "")
            file_id = reference[7:] if reference.startswith("file://") else ""
            metadata = await asyncio.to_thread(
                self.file_store.get_metadata, context.bot_id, file_id,
                user_id=context.sender_id, chat_id=context.chat_id,
            )
            if metadata is None:
                return "failed"
            data = await asyncio.to_thread(self.file_store.read_bytes, metadata)
            try:
                await self.file_sender(
                    context.bot_id, context.chat_id, metadata["filename"],
                    metadata["mime_type"], data,
                )
            except Exception as exc:
                logger.warning("File send failed for bot %s (%s)", context.bot_id, type(exc).__name__)
                return "failed"
            return "sent"

        if node.kind in {"file.inspect", "file.exists", "file.delete"}:
            if self.file_store is None:
                raise RuntimeError("Runtime file storage is not configured.")
            reference = str(self._variable_value(context, str(config["file_variable"])) or "")
            file_id = reference[7:] if reference.startswith("file://") else ""
            metadata = await asyncio.to_thread(
                self.file_store.get_metadata, context.bot_id, file_id,
                user_id=context.sender_id, chat_id=context.chat_id,
            )
            if node.kind == "file.exists":
                return "exists" if metadata else "missing"
            if node.kind == "file.delete":
                deleted = await asyncio.to_thread(
                    self.file_store.delete, context.bot_id, file_id,
                    user_id=context.sender_id, chat_id=context.chat_id,
                ) if metadata else False
                if deleted:
                    await self._delete_variable_value(
                        context, str(config["file_variable"]),
                        "user" if str(config["file_variable"]).startswith("user.")
                        else "bot" if str(config["file_variable"]).startswith("bot.") else "conversation",
                    )
                return "deleted" if deleted else "not_found"
            if metadata is None:
                return "not_found"
            context.variables[str(config["result_variable"])] = {
                "file_id": metadata["file_id"], "filename": metadata["filename"],
                "mime_type": metadata["mime_type"], "size": metadata["byte_size"],
                "sha256": metadata["sha256"],
            }
            return "success"

        if node.kind == "file.list":
            if self.file_store is None:
                raise RuntimeError("Runtime file storage is not configured.")
            scope = str(config["scope"])
            store_scope = {"conversation": "chat"}.get(scope, scope)
            owner_id = context.sender_id if scope == "user" else context.chat_id if scope == "conversation" else None
            items = await asyncio.to_thread(
                self.file_store.list_files, context.bot_id, store_scope, owner_id, limit=100,
            )
            await self._set_variable_value(
                context, str(config["result_variable"]),
                ["file://" + item["file_id"] for item in items],
                "conversation" if scope == "conversation" else scope,
            )
            return "success"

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
    def _gregorian_to_jalali(year: int, month: int, day: int) -> tuple[int, int, int]:
        """Convert a Gregorian date to the Solar Hijri calendar."""
        if not 1 <= month <= 12 or not 1 <= day <= 31:
            raise ValueError("تاریخ میلادی معتبر نیست.")
        month_days = [31, 29 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 28,
                      31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
        if day > month_days[month - 1]:
            raise ValueError("روز انتخاب‌شده در این ماه میلادی وجود ندارد.")
        cumulative = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
        adjusted_year = year + 1 if month > 2 else year
        days = (
            355666 + 365 * year + (adjusted_year + 3) // 4
            - (adjusted_year + 99) // 100 + (adjusted_year + 399) // 400
            + cumulative[month - 1] + day
        )
        jalali_year = -1595 + 33 * (days // 12053)
        days %= 12053
        jalali_year += 4 * (days // 1461)
        days %= 1461
        if days > 365:
            jalali_year += (days - 1) // 365
            days = (days - 1) % 365
        if days < 186:
            jalali_month = 1 + days // 31
            jalali_day = 1 + days % 31
        else:
            jalali_month = 7 + (days - 186) // 30
            jalali_day = 1 + (days - 186) % 30
        return jalali_year, jalali_month, jalali_day

    @staticmethod
    def _jalali_to_gregorian(year: int, month: int, day: int) -> tuple[int, int, int]:
        """Convert a Solar Hijri date to the Gregorian calendar, rejecting invalid dates."""
        if year < 1 or not 1 <= month <= 12 or not 1 <= day <= (31 if month <= 6 else 30):
            raise ValueError("تاریخ شمسی معتبر نیست.")
        adjusted_year = year + 1595
        days = -355668 + 365 * adjusted_year + (adjusted_year // 33) * 8 + ((adjusted_year % 33 + 3) // 4) + day
        days += (month - 1) * 31 if month < 7 else (month - 7) * 30 + 186
        gregorian_year = 400 * (days // 146097)
        days %= 146097
        if days > 36524:
            gregorian_year += 100 * ((days - 1) // 36524)
            days = (days - 1) % 36524
        gregorian_year += 4 * (days // 1461)
        days %= 1461
        if days > 365:
            gregorian_year += (days - 1) // 365
            days = (days - 1) % 365
        gregorian_day = days + 1
        leap = gregorian_year % 4 == 0 and (
            gregorian_year % 100 != 0 or gregorian_year % 400 == 0
        )
        month_lengths = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
        gregorian_month = 1
        while gregorian_month <= 12 and gregorian_day > month_lengths[gregorian_month - 1]:
            gregorian_day -= month_lengths[gregorian_month - 1]
            gregorian_month += 1
        if gregorian_month > 12:
            raise ValueError("تاریخ شمسی خارج از محدودهٔ پشتیبانی است.")
        converted = (gregorian_year, gregorian_month, gregorian_day)
        if BotEngine._gregorian_to_jalali(*converted) != (year, month, day):
            raise ValueError("روز انتخاب‌شده در این ماه شمسی وجود ندارد.")
        return converted

    @staticmethod
    def _format_datetime(value: datetime, pattern: str, calendar: str = "gregorian") -> str:
        if calendar == "gregorian":
            return value.strftime(pattern)
        if calendar != "jalali":
            raise ValueError("نوع تقویم پشتیبانی نمی‌شود.")
        year, month, day = BotEngine._gregorian_to_jalali(
            value.year, value.month, value.day
        )
        month_names = (
            "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
            "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
        )
        jalali_day_of_year = day + (month - 1) * 31 if month <= 7 else 186 + (month - 7) * 30 + day
        replacements = {
            "Y": f"{year:04d}", "y": f"{year % 100:02d}",
            "m": f"{month:02d}", "d": f"{day:02d}",
            "B": month_names[month - 1], "b": month_names[month - 1],
            "j": f"{jalali_day_of_year:03d}",
            "F": f"{year:04d}-{month:02d}-{day:02d}",
        }
        token = re.compile(r"%([A-Za-z%])")
        def replace(match):
            key = match.group(1)
            if key == "%":
                return "%"
            if key in replacements:
                return replacements[key]
            return value.strftime("%" + key)
        return token.sub(replace, pattern)

    @staticmethod
    def _parse_datetime(
        value, zone: ZoneInfo, calendar: str = "gregorian",
    ) -> datetime:
        if isinstance(value, bool):
            raise ValueError("مقدار تاریخ یا زمان معتبر نیست.")
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value), tz=zone)
        raw = str(value or "").strip()
        if not raw:
            raise ValueError("مقدار تاریخ یا زمان خالی است.")
        if calendar not in {"gregorian", "jalali"}:
            raise ValueError("نوع تقویم پشتیبانی نمی‌شود.")
        try:
            if re.fullmatch(r"-?\d+(?:\.\d+)?", raw):
                return datetime.fromtimestamp(float(raw), tz=zone)
            if calendar == "jalali":
                match = re.fullmatch(
                    r"(\d{1,4})[-/](\d{1,2})[-/](\d{1,2})(.*)", raw
                )
                if match:
                    gy, gm, gd = BotEngine._jalali_to_gregorian(
                        int(match.group(1)), int(match.group(2)), int(match.group(3))
                    )
                    suffix = match.group(4)
                    raw = f"{gy:04d}-{gm:02d}-{gd:02d}{suffix}"
            normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
            parsed = datetime.fromisoformat(normalized)
        except (ValueError, OverflowError, OSError):
            raise ValueError("تاریخ باید با قالب معتبر ISO 8601 یا تاریخ شمسی YYYY-MM-DD وارد شود.") from None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=zone)
        return parsed.astimezone(zone)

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
            value = (
                context.user_variables.get(key[5:], "")
                if key.startswith("user.") else
                context.bot_variables.get(key[4:], "")
                if key.startswith("bot.") else
                context.template_variables.get(key[9:], "")
                if key.startswith("template.") else
                context.form_variables.get(key[5:], "")
                if key.startswith("form.") else context.variables.get(key, "")
            )
            return str(value)

        return _PLACEHOLDER.sub(replace, template)

    @staticmethod
    def _render_data_record(template: str, context: ExecutionContext, fields: dict[str, Any]) -> str:
        def replace(match: re.Match[str]) -> str:
            key = match.group(1)
            if key in fields:
                value = fields[key]
            else:
                value = (
                    context.user_variables.get(key[5:], "")
                    if key.startswith("user.") else
                    context.bot_variables.get(key[4:], "")
                    if key.startswith("bot.") else
                    context.template_variables.get(key[9:], "")
                    if key.startswith("template.") else
                    context.form_variables.get(key[5:], "") if key.startswith("form.")
                    else context.variables.get(key, "")
                )
            if value is None:
                return ""
            if isinstance(value, (dict, list)):
                return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            return str(value)

        return _PLACEHOLDER.sub(replace, template)
