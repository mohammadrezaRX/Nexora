from pathlib import Path
import re, json

ROOT = Path(r"D:\Rubika Bot Builder")
NX = Path(r"D:\NEXORA")
def read(p): return p.read_text(encoding="utf-8-sig")
def write(p,s): p.write_text(s,encoding="utf-8")
def rep(s,old,new,label):
    if old not in s: raise RuntimeError("PATCH ANCHOR NOT FOUND: "+label)
    return s.replace(old,new,1)

# --- Persistent per-user state, without changing existing schema keys or old chat values.
p=ROOT/"src/storage/conversation_state.py"
s=read(p)
s += '''

    @staticmethod
    def _user_scope_id(sender_id: str) -> str:
        if not isinstance(sender_id, str) or not sender_id or len(sender_id) > 128:
            raise ConversationStateError("User scope requires a valid sender ID.")
        return "__nexora_user__:" + sender_id

    def load_user(self, bot_id: str, sender_id: str) -> dict:
        """Load values private to one sender, separate from shared group-chat state."""
        return self.load(bot_id, self._user_scope_id(sender_id))

    def set_user(
        self, bot_id: str, sender_id: str, key: str, value,
        ttl_seconds: int | None = 86400,
    ) -> None:
        self.set(bot_id, self._user_scope_id(sender_id), key, value, ttl_seconds)

    def delete_user(self, bot_id: str, sender_id: str, key: str) -> None:
        self.delete(bot_id, self._user_scope_id(sender_id), key)
'''
write(p,s)

# --- Safe runtime file storage. Actual bytes never enter project JSON or visible variables.
(ROOT/"src/storage/file_store.py").write_text('''"""Scoped, opaque file storage for bot runtime attachments."""
from __future__ import annotations

import hashlib
import mimetypes
import os
import re
import uuid
from pathlib import Path
from typing import Any

from src.storage.database import managed_connection, transaction

MAX_FILE_BYTES = 3 * 1024 * 1024
_ALLOWED_SCOPES = {"bot", "chat", "user"}


class FileStoreError(ValueError):
    pass


class SQLiteFileStore:
    def __init__(self, database_path: Path, storage_root: Path | None = None) -> None:
        self.database_path = Path(database_path)
        self.storage_root = Path(storage_root or (self.database_path.parent / "files"))
        self.storage_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _scope(scope: str, owner_id: str | None) -> tuple[str, str]:
        if scope not in _ALLOWED_SCOPES:
            raise FileStoreError("Unsupported file ownership scope.")
        if scope == "bot":
            return scope, "*"
        if not isinstance(owner_id, str) or not owner_id or len(owner_id) > 128:
            raise FileStoreError("File owner is missing or invalid.")
        return scope, owner_id

    @staticmethod
    def _filename(value: str | None) -> str:
        raw = str(value or "upload.bin").replace("\\\\", "/").split("/")[-1]
        raw = "".join(ch for ch in raw if ch.isalnum() or ch in "._- ")[:120].strip(" .")
        return raw or "upload.bin"

    def save_bytes(
        self, bot_id: str, scope: str, owner_id: str | None,
        filename: str, mime_type: str | None, data: bytes,
    ) -> dict[str, Any]:
        scope, owner_id = self._scope(scope, owner_id)
        if not isinstance(bot_id, str) or not bot_id or len(bot_id) > 128:
            raise FileStoreError("Bot ID is invalid.")
        if not isinstance(data, bytes) or not data or len(data) > MAX_FILE_BYTES:
            raise FileStoreError("File is empty or exceeds the 3 MiB limit.")
        safe_name = self._filename(filename)
        media_type = str(mime_type or mimetypes.guess_type(safe_name)[0] or "application/octet-stream")[:128]
        file_id = uuid.uuid4().hex
        relative = Path(file_id[:2]) / (file_id + ".blob")
        destination = self.storage_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(".tmp")
        digest = hashlib.sha256(data).hexdigest()
        try:
            temporary.write_bytes(data)
            os.replace(temporary, destination)
            with transaction(self.database_path) as connection:
                connection.execute(
                    """INSERT INTO bot_files
                       (file_id,bot_id,scope_type,scope_id,filename,mime_type,byte_size,sha256,storage_key)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (file_id,bot_id,scope,owner_id,safe_name,media_type,len(data),digest,relative.as_posix()),
                )
        except Exception:
            temporary.unlink(missing_ok=True)
            destination.unlink(missing_ok=True)
            raise
        return {
            "file_id": file_id, "ref": "file://" + file_id, "filename": safe_name,
            "mime_type": media_type, "size": len(data), "sha256": digest,
            "scope": scope, "owner_id": owner_id,
        }

    def get_metadata(
        self, bot_id: str, file_id: str, *, user_id: str | None = None,
        chat_id: str | None = None,
    ) -> dict[str, Any] | None:
        if not isinstance(file_id, str) or not re.fullmatch(r"[a-f0-9]{32}", file_id):
            return None
        with managed_connection(self.database_path) as connection:
            row = connection.execute(
                "SELECT * FROM bot_files WHERE bot_id=? AND file_id=?",
                (bot_id,file_id),
            ).fetchone()
        if row is None:
            return None
        allowed = (
            row["scope_type"] == "bot"
            or (row["scope_type"] == "user" and user_id and row["scope_id"] == user_id)
            or (row["scope_type"] == "chat" and chat_id and row["scope_id"] == chat_id)
        )
        if not allowed:
            return None
        return dict(row)

    def read_bytes(self, metadata: dict[str, Any]) -> bytes:
        key = Path(str(metadata.get("storage_key", "")))
        if key.is_absolute() or ".." in key.parts:
            raise FileStoreError("Stored file reference is invalid.")
        path = self.storage_root / key
        data = path.read_bytes()
        if len(data) != int(metadata["byte_size"]):
            raise FileStoreError("Stored file size does not match metadata.")
        return data

    def delete(
        self, bot_id: str, file_id: str, *, user_id: str | None = None,
        chat_id: str | None = None,
    ) -> bool:
        metadata = self.get_metadata(bot_id,file_id,user_id=user_id,chat_id=chat_id)
        if metadata is None:
            return False
        with transaction(self.database_path) as connection:
            connection.execute(
                "DELETE FROM bot_files WHERE bot_id=? AND file_id=?",
                (bot_id,file_id),
            )
        key = Path(metadata["storage_key"])
        path = self.storage_root / key
        path.unlink(missing_ok=True)
        return True

    def exists(self, bot_id: str, file_id: str, *, user_id: str | None = None,
               chat_id: str | None = None) -> bool:
        return self.get_metadata(bot_id,file_id,user_id=user_id,chat_id=chat_id) is not None

    def list_files(self, bot_id: str, scope: str, owner_id: str | None,
                   *, limit: int = 100) -> list[dict[str, Any]]:
        scope, owner_id = self._scope(scope,owner_id)
        if not 1 <= limit <= 100:
            raise FileStoreError("File listing limit is invalid.")
        with managed_connection(self.database_path) as connection:
            rows = connection.execute(
                """SELECT file_id,filename,mime_type,byte_size,sha256,scope_type,scope_id,created_at
                   FROM bot_files WHERE bot_id=? AND scope_type=? AND scope_id=?
                   ORDER BY created_at DESC LIMIT ?""",
                (bot_id,scope,owner_id,limit),
            ).fetchall()
        return [dict(row) for row in rows]
''',encoding="utf-8")

(ROOT/"src/storage/migrations/012_runtime_files.sql").write_text('''CREATE TABLE bot_files (
    file_id TEXT PRIMARY KEY,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    scope_type TEXT NOT NULL CHECK(scope_type IN ('bot','chat','user')),
    scope_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    byte_size INTEGER NOT NULL CHECK(byte_size > 0 AND byte_size <= 3145728),
    sha256 TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_bot_files_scope
    ON bot_files(bot_id,scope_type,scope_id,created_at DESC);
''',encoding="utf-8")

# --- Registry: add explicit scope, once gate, bounded loops, retry and generic file blocks.
p=ROOT/"src/engine/registry.py"
s=read(p)
s=rep(s,'''    "is_empty", "not_empty", "gt", "gte", "lt", "lte",
})''','''    "is_empty", "not_empty", "gt", "gte", "lt", "lte",
    "exists", "not_exists", "is_true", "is_false",
})''',"condition operators")
s=rep(s,'''    registry.register(BlockSpec(
        kind="flow.end", required_config=frozenset(), outputs=frozenset(),
    ))''','''    registry.register(BlockSpec(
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
    ))''',"registry file+flow specs")
# input.capture doesn't require max_attempts, compatibility maintained; new UI supplies it.
write(p,s)

# --- Runtime validator: typed variables, new operators, bounded loops, File and Once.
p=ROOT/"src/engine/validation.py"
s=read(p)
# Extend custom validation at end of _validate_node_config, before validate_definition.
marker='''

def validate_definition(
'''
extra='''

    elif node.kind == "flow.repeat":
        iterations = config.get("iterations")
        if isinstance(iterations, bool) or not isinstance(iterations, int) or not 1 <= iterations <= 100:
            raise GraphValidationError(f"Node {node.node_id} repeat count must be between 1 and 100.")

    elif node.kind == "flow.while":
        variable = config.get("variable")
        operator = config.get("operator")
        maximum = config.get("max_iterations")
        if not isinstance(variable, str) or not variable or not isinstance(operator, str) or operator not in CONDITION_OPERATORS:
            raise GraphValidationError(f"Node {node.node_id} has an invalid loop condition.")
        if isinstance(maximum, bool) or not isinstance(maximum, int) or not 1 <= maximum <= 100:
            raise GraphValidationError(f"Node {node.node_id} loop safety limit must be between 1 and 100.")
        if not isinstance(config.get("value"), (str, int, float, bool)):
            raise GraphValidationError(f"Node {node.node_id} has an invalid loop comparison value.")

    elif node.kind == "flow.once":
        if config.get("scope") not in {"user", "conversation"}:
            raise GraphValidationError(f"Node {node.node_id} once scope must be user or conversation.")
        interval = config.get("interval_seconds")
        if isinstance(interval, bool) or not isinstance(interval, int) or not 0 <= interval <= 2592000:
            raise GraphValidationError(f"Node {node.node_id} interval must be between zero and 30 days.")

    elif node.kind == "file.receive":
        variable = config.get("variable")
        scope = config.get("scope")
        maximum = config.get("max_bytes")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file variable.")
        if scope not in {"user", "conversation", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file scope.")
        if isinstance(maximum, bool) or not isinstance(maximum, int) or not 1 <= maximum <= 3145728:
            raise GraphValidationError(f"Node {node.node_id} file size limit must be at most 3 MiB.")

    elif node.kind in {"file.inspect", "file.exists", "file.delete"}:
        variable = config.get("file_variable")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file reference variable.")
        if node.kind == "file.inspect":
            result = config.get("result_variable")
            if not isinstance(result, str) or not result.isidentifier() or len(result) > 64:
                raise GraphValidationError(f"Node {node.node_id} has an invalid file metadata variable.")

    elif node.kind == "file.list":
        if config.get("scope") not in {"user", "conversation", "bot"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file listing scope.")
        result = config.get("result_variable")
        if not isinstance(result, str) or not result.isidentifier() or len(result) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file list variable.")
'''
assert marker in s
s=s.replace(marker,extra+marker,1)
# optional set-variable scope and type validation after existing data.set_variable validator section
old='''        if not isinstance(config.get("value"), (str, int, float, bool)):
            raise GraphValidationError(
                f"Node {node.node_id} variable value must be scalar text or number."
            )
'''
new=old+'''        if config.get("scope", "temporary") not in {"temporary", "conversation", "user"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid variable scope.")
        if config.get("value_type", "text") not in {"text", "number", "boolean"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid variable type.")
        if type(config.get("only_if_unset", False)) is not bool:
            raise GraphValidationError(f"Node {node.node_id} has an invalid initialization setting.")
'''
s=rep(s,old,new,"set variable scope validation")
# optional scope on delete block
old='''    elif node.kind == "data.delete_conversation":
        key = config.get("key")
'''
new='''    elif node.kind == "data.delete_conversation":
        if config.get("scope", "conversation") not in {"conversation", "user"}:
            raise GraphValidationError(f"Node {node.node_id} has an invalid delete scope.")
        key = config.get("key")
'''
s=rep(s,old,new,"delete user scope")
# input attempts validation (optional for backward compatibility)
insert='''        if input_type not in {"text", "number", "choice"}:
            raise GraphValidationError(f"Node {node.node_id} uses an unsupported input type.")
'''
s=rep(s,insert,insert+'''        attempts = config.get("max_attempts", 1)
        if isinstance(attempts, bool) or not isinstance(attempts, int) or not 1 <= attempts <= 10:
            raise GraphValidationError(f"Node {node.node_id} max attempts must be between 1 and 10.")
''',"input attempts")
# allow cycle only if a cycle explicitly passes through bounded loop node.
old='''    # V1 intentionally rejects cycles. Future loop blocks must have explicit limits.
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
'''
new='''    # Cycles are permitted only when the cycle includes an explicit bounded loop node.
    visiting: list[str] = []
    visited: set[str] = set()

    def visit(node_id: str) -> None:
        if node_id in visiting:
            cycle = visiting[visiting.index(node_id):]
            if not any(nodes[item].kind in {"flow.repeat", "flow.while"} for item in cycle):
                raise GraphValidationError("A graph cycle must pass through an explicit bounded loop block.")
            return
        if node_id in visited:
            return
        visiting.append(node_id)
        for target_id in adjacency[node_id]:
            visit(target_id)
        visiting.pop()
        visited.add(node_id)

    visit(definition.entry_node_id)
'''
s=rep(s,old,new,"bounded cycles")
write(p,s)

# --- Runtime interpreter: user-scope variables, existence semantics, bounded loops, once and runtime files.
p=ROOT/"src/engine/runtime.py"
s=read(p)
s=rep(s,'_PLACEHOLDER = re.compile(r"{{\\\\s*([A-Za-z_][A-Za-z0-9_]*)\\\\s*}}")',
        '_PLACEHOLDER = re.compile(r"{{\\\\s*((?:user\\\\.)?[A-Za-z_][A-Za-z0-9_]*)\\\\s*}}")',"placeholder regex")
s=rep(s,'''    variables: dict[str, Any] = field(default_factory=dict)
''','''    variables: dict[str, Any] = field(default_factory=dict)
    user_variables: dict[str, Any] = field(default_factory=dict)
    loop_counters: dict[str, int] = field(default_factory=dict)
    incoming_file_id: str | None = None
    incoming_file_name: str | None = None
    incoming_mime_type: str | None = None
''',"execution context")
s=rep(s,'''        generic_record_store=None,
    ) -> None:''','''        generic_record_store=None,
        file_store=None,
        file_downloader=None,
    ) -> None:''',"engine constructor args")
s=rep(s,'''        self.generic_record_store = generic_record_store

    async def execute(''','''        self.generic_record_store = generic_record_store
        self.file_store = file_store
        self.file_downloader = file_downloader

    async def execute(''',"engine constructor fields")
s=rep(s,'''        update_id: str | None = None,
    ) -> ExecutionResult:''','''        update_id: str | None = None,
        incoming_file_id: str | None = None,
        incoming_file_name: str | None = None,
        incoming_mime_type: str | None = None,
    ) -> ExecutionResult:''',"execute file args")
# Load user vars separately.
s=rep(s,'''        context = ExecutionContext(
            bot_id=definition.bot_id,
            chat_id=chat_id,
            message_text=message_text,
            sender_id=sender_id,
            message_id=message_id,
            button_id=button_id,
            variables=variables,
        )
''','''        user_variables: dict[str, Any] = {}
        if sender_id and self.conversation_store is not None:
            try:
                user_variables = await asyncio.to_thread(
                    self.conversation_store.load_user, definition.bot_id, sender_id
                )
            except Exception as exc:
                logger.warning("Could not load user state (%s)", type(exc).__name__)

        context = ExecutionContext(
            bot_id=definition.bot_id,
            chat_id=chat_id,
            message_text=message_text,
            sender_id=sender_id,
            message_id=message_id,
            button_id=button_id,
            variables=variables,
            user_variables=user_variables,
            incoming_file_id=incoming_file_id,
            incoming_file_name=incoming_file_name,
            incoming_mime_type=incoming_mime_type,
        )
''',"context construction")
# Variable set block.
old='''        if node.kind == "data.set_variable":
            name = str(config["name"])
            if not name or not name.isidentifier():
                raise ValueError("Invalid variable name.")
            context.variables[name] = self._render(str(config["value"]), context)
            return "next"
'''
new='''        if node.kind == "data.set_variable":
            name = str(config["name"])
            if not name or not name.isidentifier():
                raise ValueError("Invalid variable name.")
            scope = str(config.get("scope", "temporary"))
            value = self._render(str(config["value"]), context)
            value_type = str(config.get("value_type", "text"))
            if value_type == "number":
                value = self._to_decimal(value)
                if value == value.to_integral_value():
                    value = int(value)
                else:
                    value = float(value)
            elif value_type == "boolean":
                normalized = value.strip().lower()
                if normalized not in {"true", "false", "1", "0"}:
                    raise ValueError("Boolean variable must be true or false.")
                value = normalized in {"true", "1"}
            if scope == "user":
                if not context.sender_id or self.conversation_store is None:
                    raise RuntimeError("User-scoped variables require persistent user storage.")
                if config.get("only_if_unset") and name in context.user_variables:
                    return "next"
                await asyncio.to_thread(
                    self.conversation_store.set_user, context.bot_id,
                    context.sender_id, name, value, None,
                )
                context.user_variables[name] = value
            elif scope == "conversation":
                if self.conversation_store is None:
                    raise RuntimeError("Conversation state storage is not configured.")
                if config.get("only_if_unset") and name in context.variables:
                    return "next"
                await asyncio.to_thread(
                    self.conversation_store.set, context.bot_id, context.chat_id,
                    name, value, None,
                )
                context.variables[name] = value
            else:
                if config.get("only_if_unset") and name in context.variables:
                    return "next"
                context.variables[name] = value
            return "next"
'''
s=rep(s,old,new,"typed scoped set_variable")
# Delete conversation scoped/user scoped.
old='''        if node.kind == "data.delete_conversation":
            if self.conversation_store is None:
                raise RuntimeError("Conversation state storage is not configured.")
            key = str(config["key"])
            await asyncio.to_thread(
                self.conversation_store.delete, context.bot_id, context.chat_id, key
            )
            context.variables.pop(key, None)
            return "next"
'''
new='''        if node.kind == "data.delete_conversation":
            if self.conversation_store is None:
                raise RuntimeError("Persistent state storage is not configured.")
            key = str(config["key"])
            if config.get("scope", "conversation") == "user":
                if not context.sender_id:
                    raise RuntimeError("User-scoped deletion requires a sender ID.")
                await asyncio.to_thread(
                    self.conversation_store.delete_user, context.bot_id, context.sender_id, key
                )
                context.user_variables.pop(key, None)
            else:
                await asyncio.to_thread(
                    self.conversation_store.delete, context.bot_id, context.chat_id, key
                )
                context.variables.pop(key, None)
            return "next"
'''
s=rep(s,old,new,"delete scoped state")
# Condition block full replacement.
start=s.index('        if node.kind == "logic.condition":')
end=s.index('        if node.kind == "input.capture":',start)
condition='''        if node.kind == "logic.condition":
            variable_name = str(config["variable"])
            if variable_name.startswith("user."):
                key = variable_name[5:]
                exists = key in context.user_variables
                left = context.user_variables.get(key)
            else:
                key = variable_name
                exists = key in context.variables
                left = context.variables.get(key)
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
                matched = (not exists) or left is None or (isinstance(left, str) and not left.strip())
            elif operator == "not_empty":
                matched = exists and left is not None and (not isinstance(left, str) or bool(left.strip()))
            else:
                if not exists:
                    raise ValueError("Condition references an undefined variable; use exists/not_exists to test it.")
                raw_right = config.get("value", "")
                right = self._render(str(raw_right), context) if isinstance(raw_right, str) else raw_right
                if operator in {"gt", "gte", "lt", "lte"}:
                    left_number = self._to_decimal(str(left))
                    right_number = self._to_decimal(str(right))
                    matched = {
                        "gt": left_number > right_number,
                        "gte": left_number >= right_number,
                        "lt": left_number < right_number,
                        "lte": left_number <= right_number,
                    }[operator]
                else:
                    left_text = str(left)
                    right_text = str(right)
                    if operator == "eq": matched = left == right or left_text == right_text
                    elif operator == "ne": matched = not (left == right or left_text == right_text)
                    elif operator == "contains": matched = right_text in left_text
                    elif operator == "not_contains": matched = right_text not in left_text
                    elif operator == "starts_with": matched = left_text.startswith(right_text)
                    elif operator == "ends_with": matched = left_text.endswith(right_text)
                    else: raise ValueError("Unsupported condition operator.")
            return "true" if matched else "false"

'''
s=s[:start]+condition+s[end:]
# Input capture attempts logic; replace invalid branch.
old='''            if not valid:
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
'''
new='''            attempts_key = "__input_attempts_" + node.node_id
            if not valid:
                attempts = int(context.variables.get(attempts_key, 0)) + 1
                maximum_attempts = int(config.get("max_attempts", 1))
                invalid_message = self._normalize_message_text(
                    self._render(str(config["invalid_message"]), context)
                ) or "مقدار واردشده معتبر نیست؛ دوباره تلاش کن."
                try:
                    await asyncio.wait_for(
                        self.sender.send_text(context.bot_id, context.chat_id, invalid_message),
                        timeout=self.send_timeout_seconds,
                    )
                    if attempts < maximum_attempts and config.get("send_prompt", True):
                        prompt = self._normalize_message_text(self._render(str(config["prompt"]), context))
                        if prompt:
                            await asyncio.wait_for(
                                self.sender.send_text(context.bot_id, context.chat_id, prompt),
                                timeout=self.send_timeout_seconds,
                            )
                except TimeoutError:
                    raise BlockTimeoutError from None
                if attempts < maximum_attempts:
                    await asyncio.to_thread(
                        self.conversation_store.set, context.bot_id, context.chat_id,
                        attempts_key, attempts, storage_ttl,
                    )
                    context.variables[attempts_key] = attempts
                    return "waiting"
                for key_to_clear in (pending_key, active_key, attempts_key):
                    await asyncio.to_thread(
                        self.conversation_store.delete, context.bot_id, context.chat_id, key_to_clear
                    )
                    context.variables.pop(key_to_clear, None)
                return "exhausted"
'''
s=rep(s,old,new,"input retry attempts")
# Clear attempt count on success.
old='''            await asyncio.to_thread(
                self.conversation_store.delete,
                context.bot_id, context.chat_id, active_key,
            )
            context.variables[variable] = candidate
'''
new='''            await asyncio.to_thread(
                self.conversation_store.delete,
                context.bot_id, context.chat_id, active_key,
            )
            await asyncio.to_thread(
                self.conversation_store.delete,
                context.bot_id, context.chat_id, attempts_key,
            )
            context.variables[variable] = candidate
'''
s=rep(s,old,new,"clear attempts on input success")
# Insert flow and file node handlers before support compatibility.
marker='''        if node.kind == "support.ticket_create":
'''
block='''        if node.kind == "flow.repeat":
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
            if variable_name.startswith("user."):
                key = variable_name[5:]
                exists = key in context.user_variables
                left = context.user_variables.get(key)
            else:
                exists = variable_name in context.variables
                left = context.variables.get(variable_name)
            if not exists:
                raise ValueError("While condition references an undefined variable.")
            operator = str(config["operator"])
            right_raw = config.get("value", "")
            right = self._render(str(right_raw), context) if isinstance(right_raw, str) else right_raw
            if operator in {"gt", "gte", "lt", "lte"}:
                a, b = self._to_decimal(str(left)), self._to_decimal(str(right))
                matched = {"gt": a>b, "gte": a>=b, "lt": a<b, "lte": a<=b}[operator]
            else:
                a, b = str(left), str(right)
                matched = {
                    "eq": a == b, "ne": a != b, "contains": b in a,
                    "not_contains": b not in a, "starts_with": a.startswith(b),
                    "ends_with": a.endswith(b), "is_empty": not a.strip(),
                    "not_empty": bool(a.strip()),
                }.get(operator)
                if matched is None:
                    raise ValueError("Unsupported while condition operator.")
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
            maximum = int(config["max_bytes"])
            data = await self.file_downloader(context.bot_id, context.incoming_file_id, maximum)
            scope = str(config["scope"])
            owner_id = (
                context.sender_id if scope == "user"
                else context.chat_id if scope == "conversation" else None
            )
            stored = await asyncio.to_thread(
                self.file_store.save_bytes, context.bot_id, 
                "chat" if scope == "conversation" else scope,
                owner_id, context.incoming_file_name or "upload.bin",
                context.incoming_mime_type, data,
            )
            context.variables[str(config["variable"])] = stored["ref"]
            return "success"

        if node.kind in {"file.inspect", "file.exists", "file.delete"}:
            if self.file_store is None:
                raise RuntimeError("Runtime file storage is not configured.")
            ref = str(context.variables.get(str(config["file_variable"]), ""))
            file_id = ref[7:] if ref.startswith("file://") else ""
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
                return "deleted" if deleted else "not_found"
            if metadata is None:
                return "not_found"
            safe_metadata = {
                "file_id": metadata["file_id"], "filename": metadata["filename"],
                "mime_type": metadata["mime_type"], "size": metadata["byte_size"],
                "sha256": metadata["sha256"],
            }
            context.variables[str(config["result_variable"])] = safe_metadata
            return "success"

        if node.kind == "file.list":
            if self.file_store is None:
                raise RuntimeError("Runtime file storage is not configured.")
            scope = str(config["scope"])
            owner_id = (
                context.sender_id if scope == "user"
                else context.chat_id if scope == "chat" else None
            )
            items = await asyncio.to_thread(
                self.file_store.list_files, context.bot_id, scope, owner_id, limit=100,
            )
            context.variables[str(config["result_variable"])] = [
                "file://" + item["file_id"] for item in items
            ]
            return "success"

'''
s=rep(s,marker,block+marker,"runtime flow and file blocks")
# Placeholder renderer resolves user namespace.
old='''            key = match.group(1)
            value = context.variables.get(key, "")
            return str(value)
'''
new='''            key = match.group(1)
            if key.startswith("user."):
                value = context.user_variables.get(key[5:], "")
            else:
                value = context.variables.get(key, "")
            return str(value)
'''
s=rep(s,old,new,"render user variables")
write(p,s)

# --- Runtime adapter: pass attachment metadata and safe downloader/store.
p=ROOT/"src/app/bot_runtime.py"
s=read(p)
s=rep(s,'from src.storage.record_store import SQLiteGenericRecordStore',
        'from src.storage.record_store import SQLiteGenericRecordStore\\nfrom src.storage.file_store import SQLiteFileStore',"file store import")
s=rep(s,'''        self.generic_record_store = SQLiteGenericRecordStore(database_path)
        self.clients''','''        self.generic_record_store = SQLiteGenericRecordStore(database_path)
        self.file_store = SQLiteFileStore(database_path)
        self.clients''',"file store constructor")
s=rep(s,'''                generic_record_store=self.generic_record_store,
            )''','''                generic_record_store=self.generic_record_store,
                file_store=self.file_store,
                file_downloader=self._download_file,
            )''',"engine file injection")
# Add downloader utility before unload method.
marker='''    def unload(self, bot_id: str) -> None:
'''
method='''    async def _download_file(self, bot_id: str, file_id: str, max_bytes: int) -> bytes:
        client = self.clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.download_file(file_id, max_bytes=max_bytes)

'''
s=rep(s,marker,method+marker,"download helper")
# Parse input attachments and keep events even if no text/button.
old='''        if not text.strip() and button_id is None:
            return

        client = self.clients.get(bot_id)
'''
new='''        attachment = (
            message.get("file") or message.get("document") or message.get("photo")
            or message.get("video") or message.get("audio") or message.get("voice")
        )
        if not isinstance(attachment, dict):
            attachment = {}
        incoming_file_id = message.get("file_id") or attachment.get("file_id")
        if not isinstance(incoming_file_id, str) or not incoming_file_id.strip():
            incoming_file_id = None
        incoming_file_name = message.get("file_name") or attachment.get("file_name") or attachment.get("name")
        incoming_mime_type = message.get("mime_type") or attachment.get("mime_type")
        if not isinstance(incoming_file_name, str): incoming_file_name = None
        if not isinstance(incoming_mime_type, str): incoming_mime_type = None
        if not text.strip() and button_id is None and incoming_file_id is None:
            return

        client = self.clients.get(bot_id)
'''
s=rep(s,old,new,"incoming media parsing")
s=rep(s,'''                button_id=button_id,
                update_id=update.deduplication_key,
            )''','''                button_id=button_id,
                update_id=update.deduplication_key,
                incoming_file_id=incoming_file_id,
                incoming_file_name=incoming_file_name,
                incoming_mime_type=incoming_mime_type,
            )''',"pass incoming media")
write(p,s)

# --- Java graph model and validation contracts.
p=NX/"app/src/main/java/com/azrael/nexora/graph/GraphDocument.java"
s=read(p)
s=rep(s,'''            case "input.capture": expected = new String[] {"captured", "waiting", "invalid"}; break;''',
'''            case "input.capture": expected = new String[] {"captured", "waiting", "invalid", "exhausted"}; break;
            case "flow.repeat": expected = new String[] {"body", "done"}; break;
            case "flow.while": expected = new String[] {"body", "done"}; break;
            case "flow.once": expected = new String[] {"proceed", "skipped"}; break;
            case "file.receive": expected = new String[] {"success", "failed"}; break;
            case "file.inspect": expected = new String[] {"success", "not_found"}; break;
            case "file.exists": expected = new String[] {"exists", "missing"}; break;
            case "file.delete": expected = new String[] {"deleted", "not_found"}; break;
            case "file.list": expected = new String[] {"success", "failed"}; break;''',"Java branch output keys")
write(p,s)

p=NX/"app/src/main/java/com/azrael/nexora/graph/GraphValidator.java"
s=read(p)
s=rep(s,'''            "logic.condition", "flow.delay", "input.capture",
            "support.ticket_create"''','''            "logic.condition", "flow.delay", "input.capture",
            "flow.repeat", "flow.while", "flow.once",
            "file.receive", "file.inspect", "file.exists", "file.delete", "file.list",
            "support.ticket_create"''',"Java validator kinds")
s=rep(s,'''            "is_empty", "not_empty", "gt", "gte", "lt", "lte"
    );''','''            "is_empty", "not_empty", "gt", "gte", "lt", "lte",
            "exists", "not_exists", "is_true", "is_false"
    );''',"Java condition operators")
# condition supports namespaced user.variable
s=rep(s,'''                if (!identifier(variable) || !OPERATORS.contains(op)
                        || !scalar(node.config.opt("value"), false))''','''                boolean validVariable = identifier(variable)
                        || (variable.startsWith("user.") && identifier(variable.substring(5)));
                if (!validVariable || !OPERATORS.contains(op)
                        || (!values("exists", "not_exists", "is_true", "is_false",
                        "is_empty", "not_empty").contains(op)
                        && !scalar(node.config.opt("value"), false)))''',"Java condition validation")
# typed variable optional config
s=rep(s,'''                if (!identifier(name) || RESERVED.contains(name)
                        || !scalar(node.config.opt("value"), false))
                    throw new IllegalStateException("نام یا مقدار متغیر موقت معتبر نیست.");''','''                String scope = node.config.optString("scope", "temporary");
                String valueType = node.config.optString("value_type", "text");
                if (!identifier(name) || RESERVED.contains(name)
                        || !scalar(node.config.opt("value"), false)
                        || !values("temporary", "conversation", "user").contains(scope)
                        || !values("text", "number", "boolean").contains(valueType)
                        || (node.config.has("only_if_unset")
                        && !(node.config.opt("only_if_unset") instanceof Boolean)))
                    throw new IllegalStateException("نام، مقدار یا محدوده متغیر معتبر نیست.");''',"Java variable validation")
# optional scope on memory deletion
s=rep(s,'''                if (!identifier(key) || key.length() > 64 || RESERVED.contains(key))
                    throw new IllegalStateException("نام حافظه برای پاک کردن معتبر نیست.");''','''                String scope = node.config.optString("scope", "conversation");
                if (!identifier(key) || key.length() > 64 || RESERVED.contains(key)
                        || !values("conversation", "user").contains(scope))
                    throw new IllegalStateException("نام یا محدوده حافظه برای پاک کردن معتبر نیست.");''',"Java delete scope")
# optional input attempts
s=rep(s,'''                        || !( "text".equals(inputType)''','''                        || !( "text".equals(inputType)''',"noop")
# Add extra validators before closing loop's support blocks.
marker='''            } else if ("support.ticket_create".equals(node.kind)) {'''
extra='''            } else if ("flow.repeat".equals(node.kind)) {
                int count = node.config.optInt("iterations", -1);
                if (count < 1 || count > 100)
                    throw new IllegalStateException("تعداد تکرار باید بین ۱ تا ۱۰۰ باشد.");
            } else if ("flow.while".equals(node.kind)) {
                String variable = node.config.optString("variable");
                int limit = node.config.optInt("max_iterations", -1);
                if (!(identifier(variable) || (variable.startsWith("user.") && identifier(variable.substring(5))))
                        || !OPERATORS.contains(node.config.optString("operator"))
                        || limit < 1 || limit > 100)
                    throw new IllegalStateException("تنظیمات حلقه While معتبر نیست.");
            } else if ("flow.once".equals(node.kind)) {
                int interval = node.config.optInt("interval_seconds", -1);
                if (!values("user", "conversation").contains(node.config.optString("scope"))
                        || interval < 0 || interval > 2592000)
                    throw new IllegalStateException("تنظیمات اجرای یک‌باره معتبر نیست.");
            } else if ("file.receive".equals(node.kind)) {
                String variable = node.config.optString("variable");
                int maxBytes = node.config.optInt("max_bytes", -1);
                if (!identifier(variable) || !values("user", "conversation", "bot").contains(node.config.optString("scope"))
                        || maxBytes < 1 || maxBytes > 3145728)
                    throw new IllegalStateException("تنظیمات دریافت فایل معتبر نیست.");
            } else if ("file.inspect".equals(node.kind) || "file.exists".equals(node.kind)
                    || "file.delete".equals(node.kind)) {
                if (!identifier(node.config.optString("file_variable"))
                        || ("file.inspect".equals(node.kind)
                        && !identifier(node.config.optString("result_variable"))))
                    throw new IllegalStateException("متغیر ارجاع فایل معتبر نیست.");
            } else if ("file.list".equals(node.kind)) {
                if (!values("user", "conversation", "bot").contains(node.config.optString("scope"))
                        || !identifier(node.config.optString("result_variable")))
                    throw new IllegalStateException("تنظیمات فهرست فایل معتبر نیست.");
'''
assert marker in s
s=s.replace(marker,extra+marker,1)
# Expand input output keys.
s=rep(s,'''            else if ("input.capture".equals(source.kind)) allowed = values("captured", "waiting", "invalid");''',
'''            else if ("input.capture".equals(source.kind)) allowed = values("captured", "waiting", "invalid", "exhausted");
            else if ("flow.repeat".equals(source.kind) || "flow.while".equals(source.kind)) allowed = values("body", "done");
            else if ("flow.once".equals(source.kind)) allowed = values("proceed", "skipped");
            else if ("file.receive".equals(source.kind) || "file.list".equals(source.kind)) allowed = values("success", "failed");
            else if ("file.inspect".equals(source.kind)) allowed = values("success", "not_found");
            else if ("file.exists".equals(source.kind)) allowed = values("exists", "missing");
            else if ("file.delete".equals(source.kind)) allowed = values("deleted", "not_found");''',"Java output validation")
write(p,s)

# --- Android authoring: hide retired Support/Record blocks; add file/loop/once blocks; expose scoped variables.
p=NX/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=read(p)
old='''        addDrawerSection(items, "قالب‌های آمادهٔ پشتیبانی (اختیاری)");
        addDrawerItem(items, "ثبت درخواست", "عنوان و شرح درخواست کاربر را در پایگاه داده ثبت می‌کند.",
                () -> addTicketCreate());
        addDrawerItem(items, "پیگیری درخواست", "با شناسه تیکت، وضعیت همان کاربر را بررسی می‌کند.",
                () -> addTicketLookup());
        addDrawerItem(items, "تغییر وضعیت درخواست", "وضعیت درخواست را به‌روزرسانی می‌کند.",
                () -> addTicketUpdate());
        addDrawerItem(items, "ارجاع به پشتیبان انسانی", "جزئیات تیکت را برای مقصد اپراتور ارسال می‌کند.",
                () -> addHandoff());
'''
s=rep(s,old,"        // Legacy Support blocks remain import-compatible but are no longer offered to new projects.\\n","hide support UI")
old='''        addDrawerItem(items, "مدیریت رکورد",
                "ساخت، خواندن، ویرایش، حذف و فهرست رکوردهای اختصاصی.",
                () -> addRecord());
'''
if old in s: s=s.replace(old,"        // data.record is excluded from the new creator surface.\\n",1)
# Add file and execution sections.
old='''        addDrawerSection(items, "کنترل مسیر");
        addDrawerItem(items, "مکث کوتاه", "اجرای این مسیر را چند لحظه متوقف می‌کند.",
                () -> addDelay());
'''
new='''        addDrawerSection(items, "فایل‌ها");
        addDrawerItem(items, "دریافت و ذخیره فایل", "فایل پیام کاربر را با مالکیت کاربر، گفتگو یا ربات ذخیره می‌کند.",
                () -> addFileReceive());
        addDrawerItem(items, "اطلاعات فایل", "نام، نوع، اندازه و شناسه فایل را در متغیر نتیجه قرار می‌دهد.",
                () -> addFileInspect());
        addDrawerItem(items, "بررسی وجود فایل", "بررسی می‌کند ارجاع فایل هنوز معتبر است یا نه.",
                () -> addFileExists());
        addDrawerItem(items, "حذف فایل", "فایل ذخیره‌شده را با کنترل مالکیت حذف می‌کند.",
                () -> addFileDelete());
        addDrawerItem(items, "فهرست فایل‌ها", "شناسه فایل‌های مجاز در محدوده انتخابی را می‌گیرد.",
                () -> addFileList());
        addDrawerSection(items, "کنترل مسیر");
        addDrawerItem(items, "تکرار محدود", "یک مسیر را تعداد مشخصی بار اجرا می‌کند.",
                () -> addRepeat());
        addDrawerItem(items, "تا وقتی شرط برقرار است", "حلقه شرطی با سقف تکرار ایمن.",
                () -> addWhile());
        addDrawerItem(items, "فقط بار اول / بعد از بازه", "اجازه عبور فقط در اولین اجرا یا پس از سپری‌شدن بازه.",
                () -> addOnce());
        addDrawerItem(items, "مکث کوتاه", "اجرای این مسیر را چند لحظه متوقف می‌کند.",
                () -> addDelay());
'''
s=rep(s,old,new,"new block menu")
# Replace set variable UI method.
start=s.index('    private void addVariable() {')
end=s.index('    private void addConversation() {',start)
new_method='''    private void addVariable() {
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام متغیر؛ مثال: login", "");
        EditText value = addField(fields, "مقداری که ذخیره می‌شود", "false");
        Spinner type = spinner(new String[] {"متن", "عدد", "درست / نادرست"});
        fields.addView(text("نوع مقدار", 11, colorMuted(), true));
        fields.addView(type, spinnerParams());
        Spinner scope = spinner(new String[] {"فقط اجرای جاری", "حافظه گفتگو", "حافظه اختصاصی کاربر"});
        fields.addView(text("محدوده متغیر", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        CheckBox initialize = new CheckBox(this);
        initialize.setText("فقط اگر مقدار هنوز تعیین نشده است (مقدار اولیه)");
        initialize.setTextColor(colorText());
        initialize.setButtonTintList(ColorStateList.valueOf(colorAccent()));
        fields.addView(initialize);
        addVariableInsertionRow(fields, value);
        showFormDialog("تعریف یا مقداردهی متغیر", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("name", name.getText().toString().trim());
            config.put("value", value.getText().toString());
            config.put("value_type", new String[] {"text","number","boolean"}[
                    Math.max(0, Math.min(type.getSelectedItemPosition(), 2))]);
            config.put("scope", new String[] {"temporary","conversation","user"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 2))]);
            config.put("only_if_unset", initialize.isChecked());
            addAction("data.set_variable", config, "تعریف متغیر اضافه شد.");
        });
    }

'''
s=s[:start]+new_method+s[end:]
# Add scope option to delete-memory form.
s=rep(s,'''        EditText key = addField(fields, "نام حافظه برای پاک کردن", "");
        showFormDialog("پاک کردن از حافظه", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("key", key.getText().toString().trim());
''','''        EditText key = addField(fields, "نام حافظه برای پاک کردن", "");
        Spinner scope = spinner(new String[] {"حافظه گفتگو", "حافظه کاربر"});
        fields.addView(text("محدوده", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        showFormDialog("پاک کردن از حافظه", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("key", key.getText().toString().trim());
            config.put("scope", scope.getSelectedItemPosition() == 1 ? "user" : "conversation");
''',"delete conversation form")
# add max_attempts to input capture just before show form config.
needle='''        Spinner source = spinner(new String[] {"متن پیام کاربر", "شناسه دکمه انتخاب‌شده"});'''
s=rep(s,needle,needle+'''
        Spinner attempts = spinner(new String[] {"یک تلاش", "دو تلاش", "سه تلاش", "پنج تلاش", "ده تلاش"});
        fields.addView(text("حداکثر تلاش برای پاسخ معتبر", 11, colorMuted(), true));
        fields.addView(attempts, spinnerParams());
''',"input attempts UI")
# config assignment near input config: insert after invalid_message assignment
s=rep(s,'''            config.put("invalid_message", invalid.getText().toString());
            config.put("send_prompt", sendPrompt.isChecked());''','''            config.put("invalid_message", invalid.getText().toString());
            config.put("max_attempts", new int[] {1,2,3,5,10}[
                    Math.max(0, Math.min(attempts.getSelectedItemPosition(), 4))]);
            config.put("send_prompt", sendPrompt.isChecked());''',"input attempts config")
# add functions before addDelay() method
marker='''    private void addDelay() {'''
new_funcs='''    private void addFileReceive() {
        LinearLayout fields = formContainer();
        EditText variable = addField(fields, "نام متغیر فایل", "user_avatar");
        Spinner scope = spinner(new String[] {"کاربر", "گفتگو", "کل ربات"});
        fields.addView(text("مالکیت فایل", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        Spinner size = spinner(new String[] {"۱ مگابایت", "۲ مگابایت", "۳ مگابایت"});
        fields.addView(text("حداکثر اندازه", 11, colorMuted(), true));
        fields.addView(size, spinnerParams());
        showFormDialog("دریافت فایل", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("variable", variable.getText().toString().trim());
            c.put("scope", new String[] {"user","conversation","bot"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 2))]);
            c.put("max_bytes", new int[] {1048576,2097152,3145728}[
                    Math.max(0, Math.min(size.getSelectedItemPosition(), 2))]);
            graph.addBranchAction("file.receive", c, new String[] {"success","failed"});
            changed("بلوک دریافت فایل اضافه شد.");
        });
    }

    private void addFileInspect() {
        LinearLayout fields = formContainer();
        VariablePicker file = addVariablePicker(fields, "متغیر حاوی فایل", "user_avatar");
        EditText result = addField(fields, "متغیر نتیجه اطلاعات فایل", "file_info");
        showFormDialog("اطلاعات فایل", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("file_variable", selectedVariable(file));
            c.put("result_variable", result.getText().toString().trim());
            graph.addBranchAction("file.inspect", c, new String[] {"success","not_found"});
            changed("بلوک اطلاعات فایل اضافه شد.");
        });
    }

    private void addFileExists() {
        LinearLayout fields = formContainer();
        VariablePicker file = addVariablePicker(fields, "متغیر حاوی فایل", "user_avatar");
        showFormDialog("بررسی وجود فایل", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("file_variable", selectedVariable(file));
            graph.addBranchAction("file.exists", c, new String[] {"exists","missing"});
            changed("بلوک بررسی فایل اضافه شد.");
        });
    }

    private void addFileDelete() {
        LinearLayout fields = formContainer();
        VariablePicker file = addVariablePicker(fields, "متغیر حاوی فایل", "user_avatar");
        showFormDialog("حذف فایل", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("file_variable", selectedVariable(file));
            graph.addBranchAction("file.delete", c, new String[] {"deleted","not_found"});
            changed("بلوک حذف فایل اضافه شد.");
        });
    }

    private void addFileList() {
        LinearLayout fields = formContainer();
        Spinner scope = spinner(new String[] {"کاربر", "گفتگو", "کل ربات"});
        fields.addView(text("محدوده فهرست", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        EditText result = addField(fields, "متغیر فهرست فایل‌ها", "my_files");
        showFormDialog("فهرست فایل‌ها", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("scope", new String[] {"user","conversation","bot"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 2))]);
            c.put("result_variable", result.getText().toString().trim());
            graph.addBranchAction("file.list", c, new String[] {"success","failed"});
            changed("بلوک فهرست فایل اضافه شد.");
        });
    }

    private void addRepeat() {
        LinearLayout fields = formContainer();
        EditText count = addField(fields, "تعداد تکرار (۱ تا ۱۰۰)", "3");
        showFormDialog("تکرار محدود", fields, () -> {
            int iterations = Integer.parseInt(count.getText().toString().trim());
            if (iterations < 1 || iterations > 100)
                throw new IllegalArgumentException("تعداد تکرار باید بین ۱ تا ۱۰۰ باشد.");
            JSONObject c = new JSONObject();
            c.put("iterations", iterations);
            graph.addBranchAction("flow.repeat", c, new String[] {"body","done"});
            changed("حلقه Repeat اضافه شد؛ مسیر body را به بلوک Repeat برگردان تا تکرار شود.");
        });
    }

    private void addWhile() {
        LinearLayout fields = formContainer();
        VariablePicker variable = addVariablePicker(fields, "متغیر شرط", "message_text");
        Spinner operator = spinner(OPERATOR_LABELS);
        fields.addView(text("عملگر", 11, colorMuted(), true));
        fields.addView(operator, spinnerParams());
        EditText value = addField(fields, "مقدار مقایسه", "");
        EditText limit = addField(fields, "حداکثر تکرار ایمن (۱ تا ۱۰۰)", "20");
        showFormDialog("حلقه While", fields, () -> {
            int maximum = Integer.parseInt(limit.getText().toString().trim());
            if (maximum < 1 || maximum > 100)
                throw new IllegalArgumentException("حداکثر تکرار باید بین ۱ تا ۱۰۰ باشد.");
            JSONObject c = new JSONObject();
            c.put("variable", selectedVariable(variable));
            c.put("operator", OPERATOR_CODES[Math.max(0, Math.min(operator.getSelectedItemPosition(), OPERATOR_CODES.length-1))]);
            c.put("value", value.getText().toString());
            c.put("max_iterations", maximum);
            graph.addBranchAction("flow.while", c, new String[] {"body","done"});
            changed("حلقه While اضافه شد؛ مسیر body را پس از هر تکرار به خود حلقه متصل کن.");
        });
    }

    private void addOnce() {
        LinearLayout fields = formContainer();
        Spinner scope = spinner(new String[] {"برای هر کاربر", "برای هر گفتگو"});
        fields.addView(text("محدوده اجرا", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        Spinner interval = spinner(new String[] {"فقط یک‌بار", "پس از ۱ ساعت", "پس از ۲۴ ساعت", "پس از ۷ روز"});
        fields.addView(text("اجازه اجرای مجدد", 11, colorMuted(), true));
        fields.addView(interval, spinnerParams());
        showFormDialog("اجرای یک‌باره / دوره‌ای", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("scope", scope.getSelectedItemPosition() == 0 ? "user" : "conversation");
            c.put("interval_seconds", new int[] {0,3600,86400,604800}[
                    Math.max(0, Math.min(interval.getSelectedItemPosition(), 3))]);
            graph.addBranchAction("flow.once", c, new String[] {"proceed","skipped"});
            changed("دروازه اجرای یک‌باره اضافه شد؛ بررسی هنگام دریافت تعامل انجام می‌شود، نه تایمر مستقل.");
        });
    }

'''
s=rep(s,marker,new_funcs+marker,"new editor forms")
# remove ticket variables and record vars from the built-in selector; keep legacy vars only when legacy graph is present.
start=s.find('''        String[] ticketCodes = {''')
if start!=-1:
    end=s.find('''        for (GraphDocument.Node node : graph.nodes) {''',start)
    s=s[:start]+'''        // Retired Support and generic-record variables are intentionally not offered to new projects.
'''+s[end:]
# custom header name/icon already patched last turn.
write(p,s)

# --- Update bot runtime test helper: new event file args accepted; no API uploads guessed.
print("FOUNDATION_PATCH_COMPLETE")
