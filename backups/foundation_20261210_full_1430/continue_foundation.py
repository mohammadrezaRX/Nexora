from pathlib import Path
import re

ROOT=Path(r"D:\Rubika Bot Builder")
NX=Path(r"D:\NEXORA")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# Runtime interpreter.
p=ROOT/"src/engine/runtime.py"
s=rd(p)
s=re.sub(r'_PLACEHOLDER\s*=\s*re\.compile\(.*\)',
         r'_PLACEHOLDER = re.compile(r"{{\\s*((?:user\\.)?[A-Za-z_][A-Za-z0-9_]*)\\s*}}")',s,count=1)
assert "user\\." in s or "user\\\\." in s
s=rep(s,'    variables: dict[str, Any] = field(default_factory=dict)\n',
'''    variables: dict[str, Any] = field(default_factory=dict)
    user_variables: dict[str, Any] = field(default_factory=dict)
    loop_counters: dict[str, int] = field(default_factory=dict)
    incoming_file_id: str | None = None
    incoming_file_name: str | None = None
    incoming_mime_type: str | None = None
''',"context fields")
s=rep(s,'        generic_record_store=None,\n    ) -> None:',
'''        generic_record_store=None,
        file_store=None,
        file_downloader=None,
    ) -> None:''',"constructor args")
s=rep(s,'        self.generic_record_store = generic_record_store\n',
'''        self.generic_record_store = generic_record_store
        self.file_store = file_store
        self.file_downloader = file_downloader
''',"constructor fields")
s=rep(s,'        update_id: str | None = None,\n    ) -> ExecutionResult:',
'''        update_id: str | None = None,
        incoming_file_id: str | None = None,
        incoming_file_name: str | None = None,
        incoming_mime_type: str | None = None,
    ) -> ExecutionResult:''',"execute args")
s=rep(s,'''        trace: list[ExecutionStep] = []
        active_input_id = variables.get("__active_input_node")''','''        user_variables: dict[str, Any] = {}
        if sender_id and self.conversation_store is not None:
            try:
                user_variables = await asyncio.to_thread(
                    self.conversation_store.load_user, definition.bot_id, sender_id
                )
            except Exception as exc:
                logger.warning("Could not load user state (%s)", type(exc).__name__)

        trace: list[ExecutionStep] = []
        active_input_id = variables.get("__active_input_node")''',"load user vars")
s=rep(s,'''            button_id=button_id,
            variables=variables,
        )''','''            button_id=button_id,
            variables=variables,
            user_variables=user_variables,
            incoming_file_id=incoming_file_id,
            incoming_file_name=incoming_file_name,
            incoming_mime_type=incoming_mime_type,
        )''',"context creation")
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
                number = self._to_decimal(value)
                value = int(number) if number == number.to_integral_value() else float(number)
            elif value_type == "boolean":
                normalized = value.strip().lower()
                if normalized not in {"true", "false", "1", "0"}:
                    raise ValueError("Boolean variable must be true or false.")
                value = normalized in {"true", "1"}
            only_if_unset = bool(config.get("only_if_unset", False))
            if scope == "user":
                if not context.sender_id or self.conversation_store is None:
                    raise RuntimeError("User-scoped variables require persistent user storage.")
                if only_if_unset and name in context.user_variables:
                    return "next"
                await asyncio.to_thread(
                    self.conversation_store.set_user, context.bot_id,
                    context.sender_id, name, value, None,
                )
                context.user_variables[name] = value
            elif scope == "conversation":
                if self.conversation_store is None:
                    raise RuntimeError("Conversation state storage is not configured.")
                if only_if_unset and name in context.variables:
                    return "next"
                await asyncio.to_thread(
                    self.conversation_store.set, context.bot_id, context.chat_id,
                    name, value, None,
                )
                context.variables[name] = value
            else:
                if only_if_unset and name in context.variables:
                    return "next"
                context.variables[name] = value
            return "next"
'''
s=rep(s,old,new,"set variable runtime")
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

'''
s=s[:start]+condition+s[end:]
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
'''
s=rep(s,old,new,"input retries")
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
                context.bot_id, context.chat_id, "__input_attempts_" + node.node_id,
            )
            context.variables[variable] = candidate
'''
s=rep(s,old,new,"input success clear counter")
# Place loop and file handlers before compatibility support implementation.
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
            data = await self.file_downloader(
                context.bot_id, context.incoming_file_id, int(config["max_bytes"])
            )
            scope = str(config["scope"])
            store_scope = {"conversation": "chat"}.get(scope, scope)
            owner_id = context.sender_id if scope == "user" else context.chat_id if scope == "conversation" else None
            stored = await asyncio.to_thread(
                self.file_store.save_bytes, context.bot_id, store_scope, owner_id,
                context.incoming_file_name or "upload.bin", context.incoming_mime_type, data,
            )
            context.variables[str(config["variable"])] = stored["ref"]
            return "success"

        if node.kind in {"file.inspect", "file.exists", "file.delete"}:
            if self.file_store is None:
                raise RuntimeError("Runtime file storage is not configured.")
            reference = str(context.variables.get(str(config["file_variable"]), ""))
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
                    context.variables[str(config["file_variable"])] = ""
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
            context.variables[str(config["result_variable"])] = [
                "file://" + item["file_id"] for item in items
            ]
            return "success"

'''
s=rep(s,marker,block+marker,"flow+file execution")
# Render user.foo placeholders.
s=rep(s,'''            key = match.group(1)
            value = context.variables.get(key, "")
            return str(value)
''','''            key = match.group(1)
            value = (
                context.user_variables.get(key[5:], "")
                if key.startswith("user.") else context.variables.get(key, "")
            )
            return str(value)
''',"user placeholder resolve")
wr(p,s)

# Registry: input.capture supports new exhausted branch; legacy edges remain valid.
p=ROOT/"src/engine/registry.py"
s=rd(p)
s=rep(s,'''        outputs=frozenset({"captured", "waiting", "invalid"}),
        required_outputs=frozenset({"captured", "waiting", "invalid"}),''','''        outputs=frozenset({"captured", "waiting", "invalid", "exhausted"}),
        required_outputs=frozenset(),''',"capture outputs")
wr(p,s)

# Adapter: pass file store + downloader to each bot engine and metadata from incoming messages.
p=ROOT/"src/app/bot_runtime.py"
s=rd(p)
if "from src.storage.file_store import SQLiteFileStore" not in s:
    s=rep(s,'from src.storage.record_store import SQLiteGenericRecordStore',
            'from src.storage.record_store import SQLiteGenericRecordStore\nfrom src.storage.file_store import SQLiteFileStore',"file store import")
s=rep(s,'''        self.generic_record_store = SQLiteGenericRecordStore(database_path)
        self.clients''','''        self.generic_record_store = SQLiteGenericRecordStore(database_path)
        self.file_store = SQLiteFileStore(database_path)
        self.clients''',"file store object")
s=rep(s,'''                generic_record_store=self.generic_record_store,
            )''','''                generic_record_store=self.generic_record_store,
                file_store=self.file_store,
                file_downloader=self._download_file,
            )''',"inject file storage")
if "async def _download_file(" not in s:
    s=rep(s,'''    def unload(self, bot_id: str) -> None:''','''    async def _download_file(self, bot_id: str, file_id: str, max_bytes: int) -> bytes:
        client = self.clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.download_file(file_id, max_bytes=max_bytes)

    def unload(self, bot_id: str) -> None:''',"file downloader")
# Add attachment extraction in the update path.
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
            )''',"pass file metadata")
wr(p,s)

# Java model: branch output maps.
p=NX/"app/src/main/java/com/azrael/nexora/graph/GraphDocument.java"
s=rd(p)
s=rep(s,'''            case "input.capture": expected = new String[] {"captured", "waiting", "invalid"}; break;''','''            case "input.capture": expected = new String[] {"captured", "waiting", "invalid", "exhausted"}; break;
            case "flow.repeat": expected = new String[] {"body", "done"}; break;
            case "flow.while": expected = new String[] {"body", "done"}; break;
            case "flow.once": expected = new String[] {"proceed", "skipped"}; break;
            case "file.receive": expected = new String[] {"success", "failed"}; break;
            case "file.inspect": expected = new String[] {"success", "not_found"}; break;
            case "file.exists": expected = new String[] {"exists", "missing"}; break;
            case "file.delete": expected = new String[] {"deleted", "not_found"}; break;
            case "file.list": expected = new String[] {"success", "failed"}; break;''',"Java branch maps")
wr(p,s)

p=NX/"app/src/main/java/com/azrael/nexora/graph/GraphValidator.java"
s=rd(p)
s=rep(s,'''            "logic.condition", "flow.delay", "input.capture",
            "support.ticket_create"''','''            "logic.condition", "flow.delay", "input.capture",
            "flow.repeat", "flow.while", "flow.once",
            "file.receive", "file.inspect", "file.exists", "file.delete", "file.list",
            "support.ticket_create"''',"Java kind allowlist")
s=rep(s,'''            "is_empty", "not_empty", "gt", "gte", "lt", "lte"
    );''','''            "is_empty", "not_empty", "gt", "gte", "lt", "lte",
            "exists", "not_exists", "is_true", "is_false"
    );''',"Java operators")
s=rep(s,'''                if (!identifier(variable) || !OPERATORS.contains(op)
                        || !scalar(node.config.opt("value"), false))''','''                boolean validVariable = identifier(variable)
                        || (variable.startsWith("user.") && identifier(variable.substring(5)));
                if (!validVariable || !OPERATORS.contains(op)
                        || (!values("exists", "not_exists", "is_true", "is_false",
                        "is_empty", "not_empty").contains(op)
                        && !scalar(node.config.opt("value"), false)))''',"Java variable reference")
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
                    throw new IllegalStateException("نام، مقدار یا محدوده متغیر معتبر نیست.");''',"Java variable config")
s=rep(s,'''                if (!identifier(key) || key.length() > 64 || RESERVED.contains(key))
                    throw new IllegalStateException("نام حافظه برای پاک کردن معتبر نیست.");''','''                String scope = node.config.optString("scope", "conversation");
                if (!identifier(key) || key.length() > 64 || RESERVED.contains(key)
                        || !values("conversation", "user").contains(scope))
                    throw new IllegalStateException("نام یا محدوده حافظه برای پاک کردن معتبر نیست.");''',"Java delete scope")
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
s=rep(s,marker,extra+marker,"Java new block validators")
s=rep(s,'''            else if ("input.capture".equals(source.kind)) allowed = values("captured", "waiting", "invalid");''','''            else if ("input.capture".equals(source.kind)) allowed = values("captured", "waiting", "invalid", "exhausted");
            else if ("flow.repeat".equals(source.kind) || "flow.while".equals(source.kind)) allowed = values("body", "done");
            else if ("flow.once".equals(source.kind)) allowed = values("proceed", "skipped");
            else if ("file.receive".equals(source.kind) || "file.list".equals(source.kind)) allowed = values("success", "failed");
            else if ("file.inspect".equals(source.kind)) allowed = values("success", "not_found");
            else if ("file.exists".equals(source.kind)) allowed = values("exists", "missing");
            else if ("file.delete".equals(source.kind)) allowed = values("deleted", "not_found");''',"Java output allowlist")
wr(p,s)

# MainActivity: no longer show retired support/record blocks; add generic data/file/loop forms.
p=NX/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=rd(p)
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
s=rep(s,old,'        // Legacy Support nodes remain import-compatible but are no longer offered for new projects.\n',"hide support blocks")
old='''        addDrawerItem(items, "مدیریت رکورد",
                "ساخت، خواندن، ویرایش، حذف و فهرست رکوردهای اختصاصی.",
                () -> addRecord());
'''
if old in s: s=s.replace(old,'        // data.record is excluded from the new creator surface.\n',1)
old='''        addDrawerSection(items, "کنترل مسیر");
        addDrawerItem(items, "مکث کوتاه", "اجرای این مسیر را چند لحظه متوقف می‌کند.",
                () -> addDelay());
'''
new='''        addDrawerSection(items, "فایل‌ها");
        addDrawerItem(items, "دریافت و ذخیره فایل", "فایل پیام کاربر را با مالکیت کاربر، گفتگو یا ربات ذخیره می‌کند.",
                () -> addFileReceive());
        addDrawerItem(items, "اطلاعات فایل", "نام، نوع، اندازه و شناسه فایل را در متغیر نتیجه قرار می‌دهد.",
                () -> addFileInspect());
        addDrawerItem(items, "بررسی وجود فایل", "اعتبار ارجاع فایل را بررسی می‌کند.",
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
# Replace set variable form.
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
needle='''        Spinner source = spinner(new String[] {"متن پیام کاربر", "شناسه دکمه انتخاب‌شده"});'''
s=rep(s,needle,needle+'''
        Spinner attempts = spinner(new String[] {"یک تلاش", "دو تلاش", "سه تلاش", "پنج تلاش", "ده تلاش"});
        fields.addView(text("حداکثر تلاش برای پاسخ معتبر", 11, colorMuted(), true));
        fields.addView(attempts, spinnerParams());
''',"input attempts widget")
# Add config at the precise node config point.
s=rep(s,'''            config.put("invalid_message", invalid.getText().toString());
            config.put("send_prompt", sendPrompt.isChecked());''','''            config.put("invalid_message", invalid.getText().toString());
            config.put("max_attempts", new int[] {1,2,3,5,10}[
                    Math.max(0, Math.min(attempts.getSelectedItemPosition(), 4))]);
            config.put("send_prompt", sendPrompt.isChecked());''',"input attempts config")
# Existing addInputCapture outputs changed to include exhausted.
s=rep(s,'''            graph.addBranchAction("input.capture", config,
                    new String[] {"captured", "waiting", "invalid"});''','''            graph.addBranchAction("input.capture", config,
                    new String[] {"captured", "waiting", "invalid", "exhausted"});''',"input branch outputs")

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
s=rep(s,marker,new_funcs+marker,"file + flow forms")
# remove special system variables from support and record legacy feature lists in new creator.
start=s.find('''        String[] ticketCodes = {''')
if start!=-1:
    end=s.find('''        for (GraphDocument.Node node : graph.nodes) {''',start)
    s=s[:start]+'''        // Retired Support and generic-record variables are not offered to new projects.
'''+s[end:]
wr(p,s)

print("FOUNDATION_CONTINUATION_OK")
