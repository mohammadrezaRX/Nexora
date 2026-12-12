"""Immutable domain models for bot graphs and execution traces."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Node:
    node_id: str
    kind: str
    config: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Edge:
    source_node_id: str
    output_key: str
    target_node_id: str


@dataclass(frozen=True, slots=True)
class ProjectAsset:
    asset_id: str
    filename: str
    mime_type: str
    sha256: str
    data: bytes


@dataclass(frozen=True, slots=True)
class BotDefinition:
    bot_id: str
    version: int
    entry_node_id: str
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]
    assets: tuple[ProjectAsset, ...] = ()


@dataclass(frozen=True, slots=True)
class ExecutionStep:
    """Safe execution trace metadata; never stores user message or variable values."""

    step_index: int
    node_id: str
    node_kind: str
    status: str
    duration_ms: float
    error_code: str | None = None
