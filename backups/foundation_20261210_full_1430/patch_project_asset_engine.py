from pathlib import Path
import base64, hashlib, re

ROOT=Path(r"D:\Rubika Bot Builder")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# Immutable asset model carried by NXB packages.
p=ROOT/"src/engine/models.py"
s=rd(p)
s=rep(s,'''@dataclass(frozen=True, slots=True)
class BotDefinition:
''','''@dataclass(frozen=True, slots=True)
class ProjectAsset:
    asset_id: str
    filename: str
    mime_type: str
    sha256: str
    data: bytes


@dataclass(frozen=True, slots=True)
class BotDefinition:
''',"project asset model")
s=rep(s,'''    edges: tuple[Edge, ...]


@dataclass(frozen=True, slots=True)
class ExecutionStep:''','''    edges: tuple[Edge, ...]
    assets: tuple[ProjectAsset, ...] = ()


@dataclass(frozen=True, slots=True)
class ExecutionStep:''',"definition assets")
wr(p,s)

# NXB JSON asset decoder and draft persistence.
p=ROOT/"src/engine/nxb_package.py"
s=rd(p)
s=rep(s,"import hashlib\n","import base64\nimport hashlib\nimport mimetypes\n", "package base64 import")
s=rep(s,"from src.engine.models import BotDefinition, Edge, Node","from src.engine.models import BotDefinition, Edge, Node, ProjectAsset","project asset import")
s=rep(s,"from src.engine.validation import validate_definition","from src.engine.validation import validate_definition\nfrom src.storage.file_store import SQLiteFileStore","file store import")
s=rep(s,"MAX_EDGES = 1000","MAX_EDGES = 1000\nMAX_PROJECT_ASSETS = 32\nMAX_PROJECT_ASSET_BYTES = 256 * 1024\nMAX_TOTAL_PROJECT_ASSET_BYTES = 512 * 1024","asset bounds")
marker='''    definition = BotDefinition(
        bot_id="nxb-package-validation",
        version=1,
        entry_node_id=entry_id,
        nodes=tuple(nodes),
        edges=tuple(edges),
    )
'''
replacement='''    raw_assets = document.get("projectFiles", [])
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
        if not isinstance(filename, str) or not filename or len(filename) > 120 or "/" in filename or "\\\\" in filename:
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

    definition = BotDefinition(
        bot_id="nxb-package-validation",
        version=1,
        entry_node_id=entry_id,
        nodes=tuple(nodes),
        edges=tuple(edges),
        assets=tuple(assets),
    )
'''
assert marker in s
s=s.replace(marker,replacement,1)
s=rep(s,'''        nodes=package_graph.nodes,
        edges=package_graph.edges,
    )
    validate_definition(imported, repository.registry)
    repository.save_imported_draft(''','''        nodes=package_graph.nodes,
        edges=package_graph.edges,
        assets=package_graph.assets,
    )
    validate_definition(imported, repository.registry)
    repository.save_imported_draft(''',"assets preserve on import")
s=rep(s,'''        package_size=len(data),
    )
    return imported
''','''        package_size=len(data),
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
''',"persist packaged files")
wr(p,s)

# Runtime registry: project file selector and file send.
p=ROOT/"src/engine/registry.py"
s=rd(p)
s=rep(s,'''    registry.register(BlockSpec(
        kind="file.receive", required_config=frozenset({"variable", "scope", "max_bytes"}),
        outputs=frozenset({"success", "failed"}),
    ))''','''    registry.register(BlockSpec(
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
    ))''',"file project/send registry")
wr(p,s)

# Runtime validation for new blocks.
p=ROOT/"src/engine/validation.py"
s=rd(p)
marker='''    elif node.kind == "file.inspect":
'''
extra='''    elif node.kind == "file.project":
        asset_id = config.get("asset_id")
        variable = config.get("variable")
        if not isinstance(asset_id, str) or not re.fullmatch(r"[a-f0-9]{64}", asset_id):
            raise GraphValidationError(f"Node {node.node_id} has an invalid project asset ID.")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid project file variable.")

    elif node.kind == "file.send":
        variable = config.get("file_variable")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file variable.")
'''
assert marker in s
s=s.replace(marker,extra+marker,1)
wr(p,s)

# Runtime adds file_sender injection and project/send handlers.
p=ROOT/"src/engine/runtime.py"
s=rd(p)
s=rep(s,'''        file_store=None,
        file_downloader=None,
    ) -> None:''','''        file_store=None,
        file_downloader=None,
        file_sender=None,
    ) -> None:''',"file sender ctor param")
s=rep(s,'''        self.file_store = file_store
        self.file_downloader = file_downloader
''','''        self.file_store = file_store
        self.file_downloader = file_downloader
        self.file_sender = file_sender
''',"file sender property")
marker='''        if node.kind in {"file.inspect", "file.exists", "file.delete"}:
'''
extra='''        if node.kind == "file.project":
            if self.file_store is None:
                raise RuntimeError("Project file storage is not configured.")
            asset_id = str(config["asset_id"])
            items = await asyncio.to_thread(
                self.file_store.list_files, context.bot_id, "bot", None, limit=100,
            )
            metadata = next((item for item in items if item.get("sha256") == asset_id), None)
            if metadata is None:
                return "not_found"
            context.variables[str(config["variable"])] = "file://" + metadata["file_id"]
            return "success"

        if node.kind == "file.send":
            if self.file_store is None or self.file_sender is None:
                raise RuntimeError("File sending is not configured.")
            reference = str(context.variables.get(str(config["file_variable"]), ""))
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

'''
s=rep(s,marker,extra+marker,"runtime project/send")
# Do not convert a temporary download failure into a hard execution crash; use the failed branch.
old='''            data = await self.file_downloader(
                context.bot_id, context.incoming_file_id, int(config["max_bytes"])
            )
            scope = str(config["scope"])
'''
new='''            try:
                data = await self.file_downloader(
                    context.bot_id, context.incoming_file_id, int(config["max_bytes"])
                )
            except Exception as exc:
                logger.warning("Incoming file download failed for bot %s (%s)", context.bot_id, type(exc).__name__)
                return "failed"
            scope = str(config["scope"])
'''
s=rep(s,old,new,"file receive failed route")
wr(p,s)

print("PROJECT_ASSET_ENGINE_PATCH_OK")
