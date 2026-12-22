"""Allow-listed block types and their contracts."""

from __future__ import annotations

from dataclasses import dataclass


class UnknownBlockTypeError(ValueError):
    pass


CONDITION_OPERATORS = frozenset({
    "eq", "ne", "contains", "not_contains", "starts_with", "ends_with",
    "is_empty", "not_empty", "gt", "gte", "lt", "lte",
    "exists", "not_exists", "is_true", "is_false",
})

MAX_DELAY_SECONDS = 5.0
MAX_MESSAGE_CHARS = 4096


@dataclass(frozen=True, slots=True)
class BlockSpec:
    kind: str
    required_config: frozenset[str]
    outputs: frozenset[str]
    required_outputs: frozenset[str] = frozenset()


class BlockRegistry:
    def __init__(self) -> None:
        self._specs: dict[str, BlockSpec] = {}

    def register(self, spec: BlockSpec) -> None:
        if spec.kind in self._specs:
            raise ValueError(f"Block type already registered: {spec.kind}")
        self._specs[spec.kind] = spec

    def get(self, kind: str) -> BlockSpec:
        try:
            return self._specs[kind]
        except KeyError:
            raise UnknownBlockTypeError(f"Unknown block type: {kind}") from None

    def kinds(self) -> frozenset[str]:
        return frozenset(self._specs)


def build_builtin_registry() -> BlockRegistry:
    registry = BlockRegistry()
    registry.register(BlockSpec(
        kind="trigger.message", required_config=frozenset(),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="message.send_text", required_config=frozenset({"text"}),
        outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="message.send_keypad", required_config=frozenset({"text", "rows"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="message.remove_keypad", required_config=frozenset(),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="data.set_variable", required_config=frozenset({"name", "value"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="data.modify_variable",
        required_config=frozenset({"name", "operation", "value", "scope"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="data.set_conversation",
        required_config=frozenset({"key", "value", "ttl_seconds"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="data.delete_conversation", required_config=frozenset({"key"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="data.record",
        required_config=frozenset({"operation", "collection", "record_id", "fields", "field_variables", "result_variable"}),
        outputs=frozenset({"success", "not_found"}),
        required_outputs=frozenset({"success", "not_found"}),
    ))
    registry.register(BlockSpec(
        kind="time.now", required_config=frozenset({"result_variable"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="time.format",
        required_config=frozenset({"value", "format", "result_variable"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="time.diff",
        required_config=frozenset({"start", "end", "unit", "result_variable"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="value.generate",
        required_config=frozenset({"mode", "result_variable"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="data.store",
        required_config=frozenset({"operation", "collection", "scope", "fields"}),
        outputs=frozenset({"success", "not_found"}),
        required_outputs=frozenset({"success", "not_found"}),
    ))
    registry.register(BlockSpec(
        kind="template.customization", required_config=frozenset(),
        outputs=frozenset(),
    ))
    registry.register(BlockSpec(
        kind="template.form_field", required_config=frozenset(),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="template.output", required_config=frozenset({"key", "value"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="logic.condition",
        required_config=frozenset(),
        outputs=frozenset({"true", "false"}),
        required_outputs=frozenset({"true", "false"}),
    ))
    registry.register(BlockSpec(
        kind="flow.delay", required_config=frozenset({"seconds"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="input.capture",
        required_config=frozenset({
            "variable", "prompt", "ttl_seconds", "input_type",
            "min_length", "max_length", "invalid_message",
        }),
        outputs=frozenset({"captured", "waiting", "invalid", "exhausted"}),
        required_outputs=frozenset(),
    ))
    registry.register(BlockSpec(
        kind="support.ticket_create",
        required_config=frozenset({"subject_variable", "description_variable"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="support.ticket_lookup",
        required_config=frozenset({"ticket_id_variable"}),
        outputs=frozenset({"found", "not_found"}),
        required_outputs=frozenset({"found", "not_found"}),
    ))
    registry.register(BlockSpec(
        kind="support.ticket_update",
        required_config=frozenset({"ticket_id_variable", "status"}),
        outputs=frozenset({"updated", "not_found"}),
        required_outputs=frozenset({"updated", "not_found"}),
    ))
    registry.register(BlockSpec(
        kind="support.handoff",
        required_config=frozenset({"operator_chat_id", "operator_sender_id"}),
        outputs=frozenset({"sent", "unconfigured"}),
        required_outputs=frozenset({"sent", "unconfigured"}),
    ))
    registry.register(BlockSpec(
        kind="group.moderate_message", required_config=frozenset(),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="group.slow_mode", required_config=frozenset({"seconds"}),
        outputs=frozenset({"allowed", "limited"}),
        required_outputs=frozenset({"allowed", "limited"}),
    ))
    registry.register(BlockSpec(
        kind="group.check_admin", required_config=frozenset(),
        outputs=frozenset({"true", "false"}),
        required_outputs=frozenset({"true", "false"}),
    ))
    registry.register(BlockSpec(
        kind="group.delete_message", required_config=frozenset(),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="group.ban_member", required_config=frozenset({"user_id"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="group.unban_member", required_config=frozenset({"user_id"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="group.get_member",
        required_config=frozenset({"user_id", "result_variable"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="group.member_count", required_config=frozenset({"result_variable"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="group.get_administrators", required_config=frozenset({"result_variable"}),
        outputs=frozenset({"next"}), required_outputs=frozenset({"next"}),
    ))
    registry.register(BlockSpec(
        kind="flow.repeat", required_config=frozenset({"iterations"}),
        outputs=frozenset({"body", "done"}),
    ))
    registry.register(BlockSpec(
        kind="flow.while", required_config=frozenset({"variable", "operator", "value", "max_iterations"}),
        outputs=frozenset({"body", "done"}),
    ))
    registry.register(BlockSpec(
        kind="flow.once", required_config=frozenset({"scope", "interval_seconds"}),
        outputs=frozenset({"proceed", "skipped"}),
    ))
    registry.register(BlockSpec(
        kind="file.receive", required_config=frozenset({"variable", "scope", "max_bytes"}),
        outputs=frozenset({"success", "failed"}),
    ))
    registry.register(BlockSpec(
        kind="file.project", required_config=frozenset({"asset_id", "variable"}),
        outputs=frozenset({"success", "not_found"}),
    ))
    registry.register(BlockSpec(
        kind="file.send", required_config=frozenset({"file_variable"}),
        outputs=frozenset({"sent", "failed"}),
    ))
    registry.register(BlockSpec(
        kind="file.inspect", required_config=frozenset({"file_variable", "result_variable"}),
        outputs=frozenset({"success", "not_found"}),
    ))
    registry.register(BlockSpec(
        kind="file.exists", required_config=frozenset({"file_variable"}),
        outputs=frozenset({"exists", "missing"}),
    ))
    registry.register(BlockSpec(
        kind="file.delete", required_config=frozenset({"file_variable"}),
        outputs=frozenset({"deleted", "not_found"}),
    ))
    registry.register(BlockSpec(
        kind="file.list", required_config=frozenset({"scope", "result_variable"}),
        outputs=frozenset({"success", "failed"}),
    ))
    registry.register(BlockSpec(
        kind="flow.end", required_config=frozenset(), outputs=frozenset(),
    ))
    return registry
