"""Structural and configuration validation for user-authored bot graphs."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation

from src.engine.models import BotDefinition
from src.engine.registry import (
    BlockRegistry,
    CONDITION_OPERATORS,
    MAX_DELAY_SECONDS,
    MAX_MESSAGE_CHARS,
    UnknownBlockTypeError,
)


class GraphValidationError(ValueError):
    pass


MAX_GRAPH_NODES = 500


def _validate_node_config(node) -> None:
    config = node.config

    if node.kind == "message.send_text":
        text = config.get("text")
        if not isinstance(text, str) or not text.strip():
            raise GraphValidationError(
                f"Node {node.node_id} must have non-empty text."
            )
        if len(text) > MAX_MESSAGE_CHARS:
            raise GraphValidationError(
                f"Node {node.node_id} text exceeds {MAX_MESSAGE_CHARS} characters."
            )

    elif node.kind == "data.set_variable":
        name = config.get("name")
        if not isinstance(name, str) or not name.isidentifier():
            raise GraphValidationError(
                f"Node {node.node_id} has an invalid variable name."
            )
        if not isinstance(config.get("value"), (str, int, float, bool)):
            raise GraphValidationError(
                f"Node {node.node_id} variable value must be scalar text or number."
            )

    elif node.kind == "data.set_conversation":
        key = config.get("key")
        if (
            not isinstance(key, str)
            or not key.isidentifier()
            or len(key) > 64
            or key in {"message_text", "chat_id", "sender_id", "message_id"}
        ):
            raise GraphValidationError(
                f"Node {node.node_id} has an invalid or reserved conversation key."
            )
        if not isinstance(config.get("value"), (str, int, float, bool, type(None))):
            raise GraphValidationError(
                f"Node {node.node_id} conversation value must be scalar."
            )
        if isinstance(config.get("value"), float):
            import math
            if not math.isfinite(config["value"]):
                raise GraphValidationError(
                    f"Node {node.node_id} conversation value must be finite."
                )
        ttl = config.get("ttl_seconds")
        if isinstance(ttl, bool) or not isinstance(ttl, int) or not 1 <= ttl <= 2592000:
            raise GraphValidationError(
                f"Node {node.node_id} TTL must be between 1 second and 30 days."
            )

    elif node.kind == "data.delete_conversation":
        key = config.get("key")
        if (
            not isinstance(key, str)
            or not key.isidentifier()
            or len(key) > 64
            or key in {"message_text", "chat_id", "sender_id", "message_id"}
        ):
            raise GraphValidationError(
                f"Node {node.node_id} has an invalid or reserved conversation key."
            )

    elif node.kind == "logic.condition":
        variable = config.get("variable")
        operator = config.get("operator")
        if not isinstance(variable, str) or not variable:
            raise GraphValidationError(
                f"Node {node.node_id} must name a variable to compare."
            )
        if not isinstance(operator, str) or operator not in CONDITION_OPERATORS:
            raise GraphValidationError(
                f"Node {node.node_id} uses an unsupported condition operator."
            )
        if not isinstance(config.get("value"), (str, int, float, bool)):
            raise GraphValidationError(
                f"Node {node.node_id} comparison value must be scalar."
            )

    elif node.kind == "flow.delay":
        try:
            seconds = Decimal(str(config.get("seconds")))
        except (InvalidOperation, ValueError):
            raise GraphValidationError(
                f"Node {node.node_id} delay must be a number."
            ) from None
        if not seconds.is_finite() or seconds < 0 or seconds > Decimal(str(MAX_DELAY_SECONDS)):
            raise GraphValidationError(
                f"Node {node.node_id} delay must be between 0 and {MAX_DELAY_SECONDS} seconds."
            )


def validate_definition(
    definition: BotDefinition,
    registry: BlockRegistry,
    *,
    require_all_reachable: bool = True,
) -> None:
    if not definition.bot_id:
        raise GraphValidationError("Bot ID cannot be empty.")
    if definition.version < 1:
        raise GraphValidationError("Definition version must be positive.")
    if not definition.nodes:
        raise GraphValidationError("A bot graph must contain at least one node.")
    if len(definition.nodes) > MAX_GRAPH_NODES:
        raise GraphValidationError(f"Graph exceeds the {MAX_GRAPH_NODES}-node limit.")

    nodes = {}
    for node in definition.nodes:
        if not node.node_id:
            raise GraphValidationError("Node ID cannot be empty.")
        if node.node_id in nodes:
            raise GraphValidationError(f"Duplicate node ID: {node.node_id}")
        nodes[node.node_id] = node

    if definition.entry_node_id not in nodes:
        raise GraphValidationError("Entry node does not exist.")

    try:
        entry_spec = registry.get(nodes[definition.entry_node_id].kind)
    except UnknownBlockTypeError as exc:
        raise GraphValidationError(str(exc)) from None
    if not entry_spec.kind.startswith("trigger."):
        raise GraphValidationError("Entry node must be a trigger block.")

    adjacency: dict[str, list[str]] = defaultdict(list)
    connected_outputs: dict[str, set[str]] = defaultdict(set)

    for node in definition.nodes:
        if not isinstance(node.config, dict):
            raise GraphValidationError(
                f"Node {node.node_id} config must be an object."
            )
        try:
            spec = registry.get(node.kind)
        except UnknownBlockTypeError as exc:
            raise GraphValidationError(str(exc)) from None

        missing_config = spec.required_config.difference(node.config)
        if missing_config:
            names = ", ".join(sorted(missing_config))
            raise GraphValidationError(
                f"Node {node.node_id} ({node.kind}) is missing config: {names}"
            )
        _validate_node_config(node)

    for edge in definition.edges:
        if edge.source_node_id not in nodes:
            raise GraphValidationError(f"Edge source does not exist: {edge.source_node_id}")
        if edge.target_node_id not in nodes:
            raise GraphValidationError(f"Edge target does not exist: {edge.target_node_id}")

        source = nodes[edge.source_node_id]
        spec = registry.get(source.kind)
        if edge.output_key not in spec.outputs:
            raise GraphValidationError(
                f"Invalid output '{edge.output_key}' for node {source.node_id}."
            )
        if edge.output_key in connected_outputs[source.node_id]:
            raise GraphValidationError(
                f"Output '{edge.output_key}' is connected more than once on {source.node_id}."
            )

        connected_outputs[source.node_id].add(edge.output_key)
        adjacency[edge.source_node_id].append(edge.target_node_id)

    for node in definition.nodes:
        spec = registry.get(node.kind)
        missing_outputs = spec.required_outputs.difference(connected_outputs[node.node_id])
        if missing_outputs:
            names = ", ".join(sorted(missing_outputs))
            raise GraphValidationError(
                f"Node {node.node_id} is missing required connections: {names}"
            )

    if require_all_reachable:
        reachable: set[str] = set()
        pending = [definition.entry_node_id]
        while pending:
            current = pending.pop()
            if current in reachable:
                continue
            reachable.add(current)
            pending.extend(adjacency[current])

        unreachable = set(nodes).difference(reachable)
        if unreachable:
            names = ", ".join(sorted(unreachable))
            raise GraphValidationError(f"Unreachable nodes: {names}")

    # V1 intentionally rejects cycles. Future loop blocks must have explicit limits.
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node_id: str) -> None:
        if node_id in visiting:
            raise GraphValidationError("Cycles are not allowed in graph version 1.")
        if node_id in visited:
            return
        visiting.add(node_id)
        for target_id in adjacency[node_id]:
            visit(target_id)
        visiting.remove(node_id)
        visited.add(node_id)

    visit(definition.entry_node_id)
