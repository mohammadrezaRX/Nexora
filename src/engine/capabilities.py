"""Capability discovery for management sections derived from graph usage."""
from __future__ import annotations
from dataclasses import dataclass
from src.engine.models import BotDefinition

@dataclass(frozen=True, slots=True)
class CapabilitySpec:
    key: str
    title: str
    description: str

class CapabilityRegistry:
    """Maps graph blocks to management capabilities; extensible by block family."""
    def __init__(self) -> None:
        self._specs: dict[str, CapabilitySpec] = {}
        self._block_rules: dict[str, tuple[str, ...]] = {}
        self._condition_rules: dict[str, tuple[str, ...]] = {}

    def register(self, spec: CapabilitySpec) -> None:
        if not spec.key or spec.key in self._specs:
            raise ValueError(f"Duplicate or empty capability key: {spec.key}")
        self._specs[spec.key] = spec

    def bind_block(self, block_kind: str, *capability_keys: str) -> None:
        if not block_kind or not capability_keys:
            raise ValueError("A block binding requires a block kind and capabilities.")
        missing = set(capability_keys) - self._specs.keys()
        if missing: raise ValueError(f"Unknown capabilities: {', '.join(sorted(missing))}")
        self._block_rules[block_kind] = tuple(dict.fromkeys(capability_keys))

    def bind_condition(self, condition_type: str, *capability_keys: str) -> None:
        if not condition_type or not capability_keys:
            raise ValueError("A condition binding requires a type and capabilities.")
        missing = set(capability_keys) - self._specs.keys()
        if missing: raise ValueError(f"Unknown capabilities: {', '.join(sorted(missing))}")
        self._condition_rules[condition_type] = tuple(dict.fromkeys(capability_keys))

    def detect(self, definition: BotDefinition) -> tuple[str, ...]:
        found: set[str] = set()
        for node in definition.nodes:
            found.update(self._block_rules.get(node.kind, ()))
            if node.kind == "trigger.message":
                admin = node.config.get("admin", {})
                if isinstance(admin, dict) and admin.get("enabled") is True:
                    found.add("admin_panel")
                    features = admin.get("features", [])
                    if isinstance(features, list):
                        if "accounts" in features or "permissions" in features:
                            found.add("access_control")
                        if "owner_transfer" in features:
                            found.add("owner_management")
            if node.kind == "logic.condition":
                found.update(self._condition_rules.get(str(node.config.get("condition_type", "variable")), ()))
        return tuple(sorted(found))

    def catalog(self) -> tuple[CapabilitySpec, ...]:
        return tuple(self._specs[key] for key in sorted(self._specs))

def build_builtin_capability_registry() -> CapabilityRegistry:
    registry = CapabilityRegistry()
    for spec in (
        CapabilitySpec("access_control", "اکانت‌ها و دسترسی‌ها", "مدیریت اکانت‌های روبیکا، نقش‌ها و مجوزهای این ربات."),
        CapabilitySpec("admin_panel", "پنل مدیریت مخفی", "ورود مالک و مدیریت داخلی ربات از طریق فرمان اختصاصی."),
        CapabilitySpec("owner_management", "مدیریت مالکیت", "انتقال مالکیت ربات از طریق پنل امن مالک."),
        CapabilitySpec("data_records", "داده‌های ربات", "مدیریت رکوردهای ساختاریافته‌ای که گراف ذخیره می‌کند."),
        CapabilitySpec("support_tickets", "درخواست‌های پشتیبانی", "مشاهده و مدیریت داده‌های جریان پشتیبانی."),
        CapabilitySpec("files", "فایل‌های ربات", "مدیریت فایل‌هایی که بلوک‌های ربات دریافت یا نگهداری می‌کنند."),
    ):
        registry.register(spec)
    registry.bind_condition("permission", "access_control")
    for kind in ("data.store", "data.record"): registry.bind_block(kind, "data_records")
    for kind in ("support.ticket_create", "support.ticket_lookup", "support.ticket_update"):
        registry.bind_block(kind, "support_tickets")
    for kind in ("file.receive", "file.project", "file.send", "file.inspect", "file.exists", "file.delete", "file.list"):
        registry.bind_block(kind, "files")
    return registry

def detect_capabilities(definition: BotDefinition) -> tuple[str, ...]:
    return build_builtin_capability_registry().detect(definition)
