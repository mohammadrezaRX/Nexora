"""NEXORA Binary Package (NXB1) reader and safe draft importer.

Binary layout (big-endian):
    4 bytes  magic: NXB1
    2 bytes  package schema version
    4 bytes  UTF-8 JSON payload length
    32 bytes SHA-256 digest of the payload
    N bytes  UTF-8 JSON payload
"""

from __future__ import annotations

import hashlib
import hmac
import json
import struct
from pathlib import Path
from typing import BinaryIO

from src.engine.graph_repository import SQLiteGraphRepository
from src.engine.models import BotDefinition, Edge, Node
from src.engine.validation import validate_definition


MAGIC = b"NXB1"
PACKAGE_SCHEMA_VERSION = 1
ENGINE_CONTRACT_VERSION = 5
SUPPORTED_ENGINE_CONTRACT_VERSIONS = frozenset({2, 3, 4, 5})
HEADER = struct.Struct(">4sHI32s")
MAX_PACKAGE_BYTES = 2 * 1024 * 1024
MAX_EDGES = 1000


class NxbPackageError(ValueError):
    """The NXB package is malformed, unsupported, or invalid."""


def decode_nxb(data: bytes) -> BotDefinition:
    if not isinstance(data, bytes) or len(data) < HEADER.size:
        raise NxbPackageError("NXB package is incomplete.")

    magic, schema_version, payload_size, expected_digest = HEADER.unpack_from(data)
    if magic != MAGIC:
        raise NxbPackageError("NXB magic header is invalid.")
    if schema_version != PACKAGE_SCHEMA_VERSION:
        raise NxbPackageError("Unsupported NXB package schema version.")
    if payload_size > MAX_PACKAGE_BYTES:
        raise NxbPackageError("NXB payload exceeds the package size limit.")
    if len(data) != HEADER.size + payload_size:
        raise NxbPackageError("NXB payload length does not match the header.")

    payload = data[HEADER.size:]
    actual_digest = hashlib.sha256(payload).digest()
    if not hmac.compare_digest(actual_digest, expected_digest):
        raise NxbPackageError("NXB checksum verification failed.")

    try:
        document = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise NxbPackageError("NXB payload is not valid UTF-8 JSON.") from None

    if not isinstance(document, dict):
        raise NxbPackageError("NXB root must be a JSON object.")
    if document.get("format") != "NEXORA":
        raise NxbPackageError("Unknown package format.")
    if type(document.get("schemaVersion")) is not int:
        raise NxbPackageError("Package schema version is missing.")
    if document["schemaVersion"] != PACKAGE_SCHEMA_VERSION:
        raise NxbPackageError("JSON schema version does not match the header.")
    engine_contract = document.get("engineContractVersion")
    if type(engine_contract) is not int or engine_contract not in SUPPORTED_ENGINE_CONTRACT_VERSIONS:
        raise NxbPackageError("This package targets an unsupported engine contract.")

    raw_nodes = document.get("nodes")
    raw_edges = document.get("edges")
    entry_id = document.get("entryNodeId")
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
        raise NxbPackageError("NXB nodes and edges must be arrays.")
    if not isinstance(entry_id, str) or not entry_id:
        raise NxbPackageError("NXB entry node ID is invalid.")
    if not raw_nodes or len(raw_nodes) > 500 or len(raw_edges) > MAX_EDGES:
        raise NxbPackageError("NXB graph exceeds its structural limits.")

    nodes: list[Node] = []
    edges: list[Edge] = []
    for item in raw_nodes:
        if not isinstance(item, dict):
            raise NxbPackageError("NXB node entry must be an object.")
        node_id = item.get("id")
        kind = item.get("kind")
        config = item.get("config", {})
        if not isinstance(node_id, str) or not node_id:
            raise NxbPackageError("NXB node ID is invalid.")
        if not isinstance(kind, str) or not isinstance(config, dict):
            raise NxbPackageError("NXB node type or config is invalid.")
        nodes.append(Node(node_id=node_id, kind=kind, config=config))

    for item in raw_edges:
        if not isinstance(item, dict):
            raise NxbPackageError("NXB edge entry must be an object.")
        source = item.get("from")
        output = item.get("output")
        target = item.get("to")
        if not all(isinstance(value, str) and value for value in (source, output, target)):
            raise NxbPackageError("NXB edge contains an invalid reference.")
        edges.append(Edge(source_node_id=source, output_key=output, target_node_id=target))

    definition = BotDefinition(
        bot_id="nxb-package-validation",
        version=1,
        entry_node_id=entry_id,
        nodes=tuple(nodes),
        edges=tuple(edges),
    )
    try:
        from src.engine.registry import build_builtin_registry
        validate_definition(definition, build_builtin_registry())
    except Exception as exc:
        raise NxbPackageError(f"Graph validation failed: {exc}") from None
    return definition


def read_nxb(path: str | Path) -> BotDefinition:
    package_path = Path(path)
    try:
        size = package_path.stat().st_size
        if size > HEADER.size + MAX_PACKAGE_BYTES:
            raise NxbPackageError("NXB package exceeds the file size limit.")
        data = package_path.read_bytes()
    except OSError as exc:
        raise NxbPackageError(f"Cannot read NXB package: {exc}") from None
    return decode_nxb(data)


def import_nxb_to_draft(
    package_path: str | Path,
    repository: SQLiteGraphRepository,
    bot_id: str,
    owner_id: str,
) -> BotDefinition:
    """Import a validated package into a disabled bot's draft; never publish or activate."""
    package_path = Path(package_path)
    try:
        size = package_path.stat().st_size
        if size > HEADER.size + MAX_PACKAGE_BYTES:
            raise NxbPackageError("NXB package exceeds the file size limit.")
        data = package_path.read_bytes()
    except OSError as exc:
        raise NxbPackageError(f"Cannot read NXB package: {exc}") from None
    return import_nxb_bytes_to_draft(
        data, repository, bot_id, owner_id, file_name=package_path.name
    )


def import_nxb_bytes_to_draft(
    data: bytes,
    repository: SQLiteGraphRepository,
    bot_id: str,
    owner_id: str,
    *,
    file_name: str = "upload.nxb",
) -> BotDefinition:
    """Validate, persist and audit an NXB package as a disabled bot's draft."""
    safe_name = str(file_name or "").replace(chr(92), "/").rsplit("/", 1)[-1][:255]
    if not safe_name.lower().endswith(".nxb"):
        raise NxbPackageError("The uploaded filename must end in .nxb.")
    package_graph = decode_nxb(data)
    draft = repository.ensure_draft(bot_id, owner_id)
    imported = BotDefinition(
        bot_id=bot_id,
        version=draft.version,
        entry_node_id=package_graph.entry_node_id,
        nodes=package_graph.nodes,
        edges=package_graph.edges,
    )
    validate_definition(imported, repository.registry)
    repository.save_imported_draft(
        imported,
        owner_id,
        file_name=file_name,
        package_sha256=hashlib.sha256(data).hexdigest(),
        package_size=len(data),
    )
    return imported
