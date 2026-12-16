"""NEXORA Binary Package (NXB1) reader and safe draft importer.

Binary layout (big-endian):
    4 bytes  magic: NXB1
    2 bytes  package schema version
    4 bytes  UTF-8 JSON payload length
    32 bytes SHA-256 digest of the payload
    N bytes  UTF-8 JSON payload
"""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import re
import hmac
import json
import struct
from pathlib import Path
from typing import BinaryIO

from src.engine.graph_repository import SQLiteGraphRepository
from src.engine.models import BotDefinition, Edge, Node, ProjectAsset
from src.engine.validation import validate_definition
from src.engine.template_customization import (
    TemplateCustomizationError, validate_schema, validate_customization_graph,
)
from src.storage.file_store import SQLiteFileStore


MAGIC = b"NXB1"
PACKAGE_SCHEMA_VERSION = 1
ENGINE_CONTRACT_VERSION = 9
SUPPORTED_ENGINE_CONTRACT_VERSIONS = frozenset({2, 3, 4, 5, 6, 7, 8, 9})
HEADER = struct.Struct(">4sHI32s")
MAX_PACKAGE_BYTES = 2 * 1024 * 1024
MAX_EDGES = 1000
MAX_PROJECT_ASSETS = 32
MAX_PROJECT_ASSET_BYTES = 256 * 1024
MAX_TOTAL_PROJECT_ASSET_BYTES = 512 * 1024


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
    raw_customization = document.get("templateCustomization")
    customization_payload = None
    if raw_customization is not None:
        try:
            if isinstance(raw_customization, dict) and raw_customization.get("format") == "NEXORA":
                customization_payload = {"graph": validate_customization_graph(raw_customization)}
            else:
                # Read older schema-only customization manifests from NXB v8.
                customization_payload = {"schema": validate_schema(raw_customization)}
        except TemplateCustomizationError as exc:
            raise NxbPackageError(f"Customization manifest is invalid: {exc}") from None
    if not raw_nodes or len(raw_nodes) + (1 if customization_payload is not None else 0) > 500 or len(raw_edges) > MAX_EDGES:
        raise NxbPackageError("NXB graph exceeds its structural limits.")
    if any(isinstance(item, dict) and item.get("kind") == "template.customization" for item in raw_nodes):
        raise NxbPackageError("Customization declarations must use the NXB manifest, not runtime node entries.")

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

    if customization_payload is not None:
        nodes.append(Node(
            node_id="__template_customization__",
            kind="template.customization",
            config=customization_payload,
        ))

    for item in raw_edges:
        if not isinstance(item, dict):
            raise NxbPackageError("NXB edge entry must be an object.")
        source = item.get("from")
        output = item.get("output")
        target = item.get("to")
        if not all(isinstance(value, str) and value for value in (source, output, target)):
            raise NxbPackageError("NXB edge contains an invalid reference.")
        edges.append(Edge(source_node_id=source, output_key=output, target_node_id=target))

    raw_assets = document.get("projectFiles", [])
    if not isinstance(raw_assets, list) or len(raw_assets) > MAX_PROJECT_ASSETS:
        raise NxbPackageError("Project file list is invalid or too large.")
    assets: list[ProjectAsset] = []
    total_asset_bytes = 0
    seen_asset_ids: set[str] = set()
    for item in raw_assets:
        if not isinstance(item, dict):
            raise NxbPackageError("Project file entry must be an object.")
        asset_id = item.get("assetId")
        filename = item.get("filename")
        mime_type = item.get("mimeType")
        sha256 = item.get("sha256")
        encoded = item.get("dataBase64")
        if not isinstance(asset_id, str) or not re.fullmatch(r"[a-f0-9]{64}", asset_id):
            raise NxbPackageError("Project file ID is invalid.")
        if asset_id in seen_asset_ids:
            raise NxbPackageError("Duplicate project file ID.")
        seen_asset_ids.add(asset_id)
        if not isinstance(filename, str) or not filename or len(filename) > 120 or "/" in filename or "\\" in filename:
            raise NxbPackageError("Project filename is invalid.")
        if not isinstance(mime_type, str) or not mime_type or len(mime_type) > 128:
            raise NxbPackageError("Project file MIME type is invalid.")
        if not isinstance(sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", sha256):
            raise NxbPackageError("Project file checksum is invalid.")
        if not isinstance(encoded, str) or len(encoded) > ((MAX_PROJECT_ASSET_BYTES + 2) // 3) * 4 + 8:
            raise NxbPackageError("Project file payload is invalid or too large.")
        try:
            asset_data = base64.b64decode(encoded, validate=True)
        except (ValueError, base64.binascii.Error):
            raise NxbPackageError("Project file payload is not valid base64.") from None
        if not asset_data or len(asset_data) > MAX_PROJECT_ASSET_BYTES:
            raise NxbPackageError("Project file exceeds the per-file size limit.")
        total_asset_bytes += len(asset_data)
        if total_asset_bytes > MAX_TOTAL_PROJECT_ASSET_BYTES:
            raise NxbPackageError("Project files exceed the total asset size limit.")
        actual_hash = hashlib.sha256(asset_data).hexdigest()
        if actual_hash != sha256 or actual_hash != asset_id:
            raise NxbPackageError("Project file checksum does not match its content.")
        assets.append(ProjectAsset(asset_id, filename, mime_type, sha256, asset_data))

    asset_ids = {asset.asset_id for asset in assets}
    for item in raw_nodes:
        if item.get("kind") == "file.project":
            config = item.get("config", {})
            asset_id = config.get("asset_id") if isinstance(config, dict) else None
            if asset_id not in asset_ids:
                raise NxbPackageError("A file.project block references an asset missing from the package.")

    definition = BotDefinition(
        bot_id="nxb-package-validation",
        version=1,
        entry_node_id=entry_id,
        nodes=tuple(nodes),
        edges=tuple(edges),
        assets=tuple(assets),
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
        assets=package_graph.assets,
    )
    validate_definition(imported, repository.registry)
    repository.save_imported_draft(
        imported,
        owner_id,
        file_name=file_name,
        package_sha256=hashlib.sha256(data).hexdigest(),
        package_size=len(data),
    )
    asset_store = SQLiteFileStore(repository.database_path)
    existing_hashes = {
        item["sha256"]
        for item in asset_store.list_files(bot_id, "bot", None, limit=100)
    }
    for asset in imported.assets:
        if asset.sha256 in existing_hashes:
            continue
        asset_store.save_bytes(
            bot_id, "bot", None, asset.filename, asset.mime_type, asset.data
        )
        existing_hashes.add(asset.sha256)
    return imported
