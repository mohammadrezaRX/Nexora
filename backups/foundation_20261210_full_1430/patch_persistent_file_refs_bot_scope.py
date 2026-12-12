from pathlib import Path
rt=Path(r"D:\Rubika Bot Builder")
nx=Path(r"D:\NEXORA")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# --- Bot-scoped variable cache and durable variable helpers.
p=rt/"src/engine/runtime.py"
s=rd(p)
s=rep(s,'''    user_variables: dict[str, Any] = field(default_factory=dict)
    loop_counters: dict[str, int] = field(default_factory=dict)''','''    user_variables: dict[str, Any] = field(default_factory=dict)
    bot_variables: dict[str, Any] = field(default_factory=dict)
    loop_counters: dict[str, int] = field(default_factory=dict)''',"bot context field")
# Load bot scoped state before user scoped state.
anchor='''        user_variables: dict[str, Any] = {}
        if sender_id and self.conversation_store is not None:
'''
botload='''        bot_variables: dict[str, Any] = {}
        if self.conversation_store is not None:
            try:
                bot_variables = await asyncio.to_thread(
                    self.conversation_store.load, definition.bot_id, "__nexora_bot_scope__"
                )
            except Exception as exc:
                logger.warning("Could not load bot state (%s)", type(exc).__name__)

'''
s=rep(s,anchor,botload+anchor,"load bot-scoped values")
s=rep(s,'''            user_variables=user_variables,
            incoming_file_id=incoming_file_id,''','''            user_variables=user_variables,
            bot_variables=bot_variables,
            incoming_file_id=incoming_file_id,''',"context bot values")
# Add common namespace helpers just before the node dispatcher.
anchor='''    async def _execute_node(self, node: Node, context: ExecutionContext) -> str | None:
'''
helpers='''    @staticmethod
    def _variable_value(context: ExecutionContext, name: str):
        if name.startswith("user."):
            return context.user_variables.get(name[5:])
        if name.startswith("bot."):
            return context.bot_variables.get(name[4:])
        return context.variables.get(name)

    async def _set_variable_value(
        self, context: ExecutionContext, name: str, value: Any, scope: str,
    ) -> None:
        if scope == "user":
            if not context.sender_id or self.conversation_store is None:
                raise RuntimeError("User-scoped variables require persistent user storage.")
            key = name[5:] if name.startswith("user.") else name
            await asyncio.to_thread(
                self.conversation_store.set_user, context.bot_id, context.sender_id, key, value, None
            )
            context.user_variables[key] = value
        elif scope == "bot":
            if self.conversation_store is None:
                raise RuntimeError("Bot-scoped variables require persistent storage.")
            key = name[4:] if name.startswith("bot.") else name
            await asyncio.to_thread(
                self.conversation_store.set, context.bot_id, "__nexora_bot_scope__", key, value, None
            )
            context.bot_variables[key] = value
        elif scope == "conversation":
            if self.conversation_store is None:
                raise RuntimeError("Conversation state storage is not configured.")
            await asyncio.to_thread(
                self.conversation_store.set, context.bot_id, context.chat_id, name, value, None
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

'''
s=rep(s,anchor,helpers+anchor,"insert variable helpers")
# Replace set variable scope implementation.
start=s.index('        if node.kind == "data.set_variable":')
end=s.index('        if node.kind == "data.set_conversation":',start)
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
            current = (
                context.user_variables if scope == "user" else
                context.bot_variables if scope == "bot" else context.variables
            )
            if only_if_unset and name in current:
                return "next"
            await self._set_variable_value(context, name, value, scope)
            return "next"

'''
s=s[:start]+new+s[end:]
# Replace delete implementation and preserve old default.
start=s.index('        if node.kind == "data.delete_conversation":')
end=s.index('        if node.kind in {"message.send_text", "message.send_keypad"}:',start)
new='''        if node.kind == "data.delete_conversation":
            key = str(config["key"])
            scope = str(config.get("scope", "conversation"))
            await self._delete_variable_value(context, key, scope)
            return "next"

'''
s=s[:start]+new+s[end:]
# Conditions and while use unified namespace helpers.
s=rep(s,'''            if variable_name.startswith("user."):
                key = variable_name[5:]
                exists = key in context.user_variables
                left = context.user_variables.get(key)
            else:
                key = variable_name
                exists = key in context.variables
                left = context.variables.get(key)
''','''            left = self._variable_value(context, variable_name)
            exists = left is not None or (
                variable_name[5:] in context.user_variables if variable_name.startswith("user.")
                else variable_name[4:] in context.bot_variables if variable_name.startswith("bot.")
                else variable_name in context.variables
            )
''',"condition namespace")
s=rep(s,'''            if variable_name.startswith("user."):
                key = variable_name[5:]
                exists = key in context.user_variables
                left = context.user_variables.get(key)
            else:
                exists = variable_name in context.variables
                left = context.variables.get(variable_name)
''','''            left = self._variable_value(context, variable_name)
            exists = left is not None or (
                variable_name[5:] in context.user_variables if variable_name.startswith("user.")
                else variable_name[4:] in context.bot_variables if variable_name.startswith("bot.")
                else variable_name in context.variables
            )
''',"while namespace")
# flow.once add bot scope; validate scope elsewhere.
s=rep(s,'''            if scope == "user":
                if not context.sender_id:
                    raise RuntimeError("User-scoped run-once requires a sender ID.")
                stored = await asyncio.to_thread(
                    self.conversation_store.load_user, context.bot_id, context.sender_id
                )
                previous = stored.get(key)
            else:
                previous = context.variables.get(key)
''','''            if scope == "user":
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
''',"once bot read")
s=rep(s,'''            if scope == "user":
                await asyncio.to_thread(
                    self.conversation_store.set_user, context.bot_id, context.sender_id, key, now, None
                )
                context.user_variables[key] = now
            else:
                await asyncio.to_thread(
                    self.conversation_store.set, context.bot_id, context.chat_id, key, now, None
                )
                context.variables[key] = now
''','''            if scope == "user":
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
''',"once bot write")
# Persist receive file variable with requested scope.
s=rep(s,'''            context.variables[str(config["variable"])] = stored["ref"]
            return "success"
''','''            await self._set_variable_value(
                context, str(config["variable"]), stored["ref"],
                "conversation" if scope == "conversation" else scope,
            )
            return "success"
''',"file receive persist ref")
# Project-file references persist at bot scope.
s=rep(s,'''            context.variables[str(config["variable"])] = "file://" + metadata["file_id"]
            return "success"
''','''            await self._set_variable_value(
                context, "bot." + str(config["variable"]), "file://" + metadata["file_id"], "bot"
            )
            return "success"
''',"file project persist ref")
# file.send and inspect resolve file variable from namespace
s=rep(s,'''            reference = str(context.variables.get(str(config["file_variable"]), ""))
            file_id = reference[7:] if reference.startswith("file://") else ""
''','''            reference = str(self._variable_value(context, str(config["file_variable"])) or "")
            file_id = reference[7:] if reference.startswith("file://") else ""
''',"first file variable resolve")
s=rep(s,'''            reference = str(context.variables.get(str(config["file_variable"]), ""))
            file_id = reference[7:] if reference.startswith("file://") else ""
''','''            reference = str(self._variable_value(context, str(config["file_variable"])) or "")
            file_id = reference[7:] if reference.startswith("file://") else ""
''',"second file variable resolve")
# Clear ref from correct persistent scope when deleted.
s=rep(s,'''                if deleted:
                    context.variables[str(config["file_variable"])] = ""
                return "deleted" if deleted else "not_found"
''','''                if deleted:
                    await self._delete_variable_value(
                        context, str(config["file_variable"]),
                        "user" if str(config["file_variable"]).startswith("user.")
                        else "bot" if str(config["file_variable"]).startswith("bot.") else "conversation",
                    )
                return "deleted" if deleted else "not_found"
''',"delete file variable scope")
# Persist file listing output based on scope.
s=rep(s,'''            context.variables[str(config["result_variable"])] = [
                "file://" + item["file_id"] for item in items
            ]
            return "success"
''','''            await self._set_variable_value(
                context, str(config["result_variable"]),
                ["file://" + item["file_id"] for item in items],
                "conversation" if scope == "conversation" else scope,
            )
            return "success"
''',"file list persistence")
# render user and bot namespaces
s=rep(s,'''            value = (
                context.user_variables.get(key[5:], "")
                if key.startswith("user.") else context.variables.get(key, "")
            )''','''            value = (
                context.user_variables.get(key[5:], "")
                if key.startswith("user.") else
                context.bot_variables.get(key[4:], "")
                if key.startswith("bot.") else context.variables.get(key, "")
            )''',"render bot namespace")
# regex
s=s.replace('(?:user\\\\.)?', '(?:(?:user|bot)\\\\.)?', 1)
p.write_text(s,encoding="utf-8")

# Expand Python validator scopes and namespaced references.
p=rt/"src/engine/validation.py"
s=rd(p)
s=s.replace('{"temporary", "conversation", "user"}','{"temporary", "conversation", "user", "bot"}')
s=s.replace('{"conversation", "user"}','{"conversation", "user", "bot"}')
# flow once is only set {user, conversation}
s=s.replace('{"user", "conversation"}','{"user", "conversation", "bot"}')
# Ensure flow while accepts optional namespace syntax; existing check accepts any string, fine.
wr(p,s)

# SendFile must send the media type as required by the bot API request.
p=rt/"src/rubika/client.py"
s=rd(p)
s=rep(s,'''        sent = await self.call("sendFile", {
            "chat_id": chat_id,
            "file_id": uploaded["file_id"],
        })''','''        sent = await self.call("sendFile", {
            "chat_id": chat_id,
            "file_id": uploaded["file_id"],
            "type": "File",
        })''',"Rubika sendFile type")
wr(p,s)

# Android scopes, selectors and labels.
p=nx/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=rd(p)
# Variable setter form.
start=s.index("    private void addVariable() {")
end=s.index("    private void addConversation() {",start)
new_method='''    private void addVariable() {
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام متغیر؛ مثال: login", "");
        EditText value = addField(fields, "مقدار اولیه یا مقدار جدید", "false");
        Spinner type = spinner(new String[] {"متن", "عدد", "درست / نادرست"});
        fields.addView(text("نوع مقدار", 11, colorMuted(), true));
        fields.addView(type, spinnerParams());
        Spinner scope = spinner(new String[] {"فقط اجرای جاری", "حافظه گفتگو", "حافظه اختصاصی کاربر", "حافظه کل ربات"});
        fields.addView(text("محدوده متغیر", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        CheckBox initialize = new CheckBox(this);
        initialize.setText("فقط اگر مقدار هنوز تعیین نشده است (مقدار اولیه)");
        initialize.setTextColor(colorText());
        initialize.setChecked(true);
        initialize.setButtonTintList(ColorStateList.valueOf(colorAccent()));
        fields.addView(initialize);
        addVariableInsertionRow(fields, value);
        showFormDialog("تعریف یا مقداردهی متغیر", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("name", name.getText().toString().trim());
            config.put("value", value.getText().toString());
            config.put("value_type", new String[] {"text", "number", "boolean"}[
                    Math.max(0, Math.min(type.getSelectedItemPosition(), 2))]);
            config.put("scope", new String[] {"temporary", "conversation", "user", "bot"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 3))]);
            config.put("only_if_unset", initialize.isChecked());
            addAction("data.set_variable", config, "متغیر اضافه شد.");
        });
    }

'''
s=s[:start]+new_method+s[end:]
# Delete memory includes bot scope.
s=rep(s,'''        EditText key = addField(fields, "نام حافظه برای پاک کردن", "");
        showFormDialog("پاک کردن از حافظه", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("key", key.getText().toString().trim());
            addAction("data.delete_conversation", config, "بلوک پاک کردن حافظه اضافه شد.");
''','''        EditText key = addField(fields, "نام حافظه برای پاک کردن", "");
        Spinner scope = spinner(new String[] {"حافظه گفتگو", "حافظه کاربر", "حافظه کل ربات"});
        fields.addView(text("محدوده", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        showFormDialog("پاک کردن از حافظه", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("key", key.getText().toString().trim());
            config.put("scope", new String[] {"conversation", "user", "bot"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 2))]);
            addAction("data.delete_conversation", config, "بلوک پاک کردن حافظه اضافه شد.");
''',"delete memory bot scope")
# variable picker supports bot.
s=s.replace('''                if ("user".equals(node.config.optString("scope", "temporary"))) {
                    name = "user." + name;
                    display = "متغیر پایدار کاربر: " + name;
                } else {
                    display = "متغیر: " + name;
                }''','''                String variableScope = node.config.optString("scope", "temporary");
                if ("user".equals(variableScope)) {
                    name = "user." + name;
                    display = "متغیر پایدار کاربر: " + name;
                } else if ("bot".equals(variableScope)) {
                    name = "bot." + name;
                    display = "متغیر پایدار ربات: " + name;
                } else {
                    display = "متغیر: " + name;
                }''',1)
s=s.replace('''key.matches("user\\\\.[A-Za-z_][A-Za-z0-9_]*")''','''(key.matches("user\\\\.[A-Za-z_][A-Za-z0-9_]*")
                || key.matches("bot\\\\.[A-Za-z_][A-Za-z0-9_]*"))''',1)
# Labels for new block types in editor status.
needle='''            case "input.capture": return "دریافت پاسخ کاربر";
            case "logic.condition":'''
if needle in s:
    s=s.replace(needle,'''            case "input.capture": return "دریافت پاسخ کاربر";
            case "flow.repeat": return "تکرار محدود";
            case "flow.while": return "حلقه شرطی";
            case "flow.once": return "اجرای یک‌باره";
            case "file.receive": return "دریافت فایل";
            case "file.project": return "انتخاب فایل پروژه";
            case "file.send": return "ارسال فایل";
            case "file.inspect": return "اطلاعات فایل";
            case "file.exists": return "بررسی فایل";
            case "file.delete": return "حذف فایل";
            case "file.list": return "فهرست فایل‌ها";
            case "logic.condition":''',1)
wr(p,s)

# Android GraphValidator bot scope validation and namespace.
p=nx/"app/src/main/java/com/azrael/nexora/graph/GraphValidator.java"
s=rd(p)
s=s.replace('values("temporary", "conversation", "user")','values("temporary", "conversation", "user", "bot")')
s=s.replace('values("conversation", "user")','values("conversation", "user", "bot")')
s=s.replace('variable.startsWith("user.") && identifier(variable.substring(5)))',
'''variable.startsWith("user.") && identifier(variable.substring(5)))
                        || (variable.startsWith("bot.") && identifier(variable.substring(4)))''')
s=s.replace('''!(identifier(variable) || (variable.startsWith("user.") && identifier(variable.substring(5))))''','''!(identifier(variable) || (variable.startsWith("user.") && identifier(variable.substring(5)))
                        || (variable.startsWith("bot.") && identifier(variable.substring(4))))''')
wr(p,s)

print("BOT_SCOPE_AND_FILE_REF_PERSISTENCE_OK")
