from pathlib import Path
rt=Path(r"D:\Rubika Bot Builder")
nx=Path(r"D:\NEXORA")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# --- Bot-scoped variables share the same persistent state table under a reserved namespace.
p=rt/"src/engine/runtime.py"
s=rd(p)
s=rep(s,'''    user_variables: dict[str, Any] = field(default_factory=dict)
    loop_counters: dict[str, int] = field(default_factory=dict)''','''    user_variables: dict[str, Any] = field(default_factory=dict)
    bot_variables: dict[str, Any] = field(default_factory=dict)
    loop_counters: dict[str, int] = field(default_factory=dict)''',"bot context field")
s=rep(s,'''        user_variables: dict[str, Any] = {}
        if sender_id and self.conversation_store is not None:''','''        bot_variables: dict[str, Any] = {}
        if self.conversation_store is not None:
            try:
                bot_variables = await asyncio.to_thread(
                    self.conversation_store.load, definition.bot_id, "__nexora_bot_scope__"
                )
            except Exception as exc:
                logger.warning("Could not load bot state (%s)", type(exc).__name__)

        user_variables: dict[str, Any] = {}
        if sender_id and self.conversation_store is not None:''',"load bot variables")
s=rep(s,'''            user_variables=user_variables,
            incoming_file_id=incoming_file_id,''','''            user_variables=user_variables,
            bot_variables=bot_variables,
            incoming_file_id=incoming_file_id,''',"context bot variable init")
s=rep(s,'''        if node.kind == "data.set_variable":
            name = str(config["name"])''','''        if node.kind == "data.set_variable":
            name = str(config["name"])''',"variable block anchor")
# Add bot branch ahead of temporary else branch.
s=rep(s,'''            else:
                if only_if_unset and name in context.variables:
                    return "next"
                context.variables[name] = value
            return "next"
''','''            elif scope == "bot":
                if self.conversation_store is None:
                    raise RuntimeError("Persistent bot state storage is not configured.")
                if only_if_unset and name in context.bot_variables:
                    return "next"
                await asyncio.to_thread(
                    self.conversation_store.set, context.bot_id,
                    "__nexora_bot_scope__", name, value, None,
                )
                context.bot_variables[name] = value
            else:
                if only_if_unset and name in context.variables:
                    return "next"
                context.variables[name] = value
            return "next"
''',"bot variable assignment")
# Delete support for bot scope.
s=rep(s,'''            if config.get("scope", "conversation") == "user":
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
''','''            delete_scope = config.get("scope", "conversation")
            if delete_scope == "user":
                if not context.sender_id:
                    raise RuntimeError("User-scoped deletion requires a sender ID.")
                await asyncio.to_thread(
                    self.conversation_store.delete_user, context.bot_id, context.sender_id, key
                )
                context.user_variables.pop(key, None)
            elif delete_scope == "bot":
                await asyncio.to_thread(
                    self.conversation_store.delete, context.bot_id, "__nexora_bot_scope__", key
                )
                context.bot_variables.pop(key, None)
            else:
                await asyncio.to_thread(
                    self.conversation_store.delete, context.bot_id, context.chat_id, key
                )
                context.variables.pop(key, None)
''',"bot variable delete")
# Prefixes in conditions and while.
s=rep(s,'''            if variable_name.startswith("user."):
                key = variable_name[5:]
                exists = key in context.user_variables
                left = context.user_variables.get(key)
            else:
                key = variable_name
                exists = key in context.variables
                left = context.variables.get(key)
''','''            if variable_name.startswith("user."):
                key = variable_name[5:]
                exists = key in context.user_variables
                left = context.user_variables.get(key)
            elif variable_name.startswith("bot."):
                key = variable_name[4:]
                exists = key in context.bot_variables
                left = context.bot_variables.get(key)
            else:
                key = variable_name
                exists = key in context.variables
                left = context.variables.get(key)
''',"condition bot namespace")
s=rep(s,'''            if variable_name.startswith("user."):
                key = variable_name[5:]
                exists = key in context.user_variables
                left = context.user_variables.get(key)
            else:
                exists = variable_name in context.variables
                left = context.variables.get(variable_name)
''','''            if variable_name.startswith("user."):
                key = variable_name[5:]
                exists = key in context.user_variables
                left = context.user_variables.get(key)
            elif variable_name.startswith("bot."):
                key = variable_name[4:]
                exists = key in context.bot_variables
                left = context.bot_variables.get(key)
            else:
                exists = variable_name in context.variables
                left = context.variables.get(variable_name)
''',"while bot namespace")
# Render {{bot.foo}}.
s=s.replace(r'(?:user\.)?',r'(?:(?:user|bot)\.)?',1)
s=rep(s,'''                context.user_variables.get(key[5:], "")
                if key.startswith("user.") else context.variables.get(key, "")
''','''                context.user_variables.get(key[5:], "")
                if key.startswith("user.") else
                context.bot_variables.get(key[4:], "")
                if key.startswith("bot.") else context.variables.get(key, "")
''',"render bot namespace")

# File variable references resolve by namespace and persist to the chosen scope.
def resolve_file_var(context, variable_name):
    if variable_name.startswith("user."):
        key = variable_name[5:]
        return context.user_variables.get(key, "")
    if variable_name.startswith("bot."):
        key = variable_name[4:]
        return context.bot_variables.get(key, "")
    return context.variables.get(variable_name, "")

def set_file_var(engine, context, variable_name, value, scope):
    if scope == "user":
        if not context.sender_id or engine.conversation_store is None:
            raise RuntimeError("User-scoped file variables require a sender ID.")
        key = variable_name[5:] if variable_name.startswith("user.") else variable_name
        engine.conversation_store.set_user(context.bot_id, context.sender_id, key, value, None)
        context.user_variables[key] = value
    elif scope == "bot":
        if engine.conversation_store is None:
            raise RuntimeError("Bot-scoped file variables require persistent state storage.")
        key = variable_name[4:] if variable_name.startswith("bot.") else variable_name
        engine.conversation_store.set(context.bot_id, "__nexora_bot_scope__", key, value, None)
        context.bot_variables[key] = value
    else:
        key = variable_name
        engine.conversation_store.set(context.bot_id, context.chat_id, key, value, None)
        context.variables[key] = value

# Store helper methods as BotEngine private methods.
anchor='''    async def _execute_node(self, node: Node, context: ExecutionContext) -> str:
'''
helper='''    @staticmethod
    def _file_variable_value(context: ExecutionContext, name: str):
        if name.startswith("user."):
            return context.user_variables.get(name[5:], "")
        if name.startswith("bot."):
            return context.bot_variables.get(name[4:], "")
        return context.variables.get(name, "")

    async def _set_file_variable(
        self, context: ExecutionContext, name: str, value: Any, scope: str,
    ) -> None:
        if self.conversation_store is None:
            raise RuntimeError("Persistent file-variable storage is not configured.")
        if scope == "user":
            if not context.sender_id:
                raise RuntimeError("User-scoped file variables require a sender ID.")
            key = name[5:] if name.startswith("user.") else name
            await asyncio.to_thread(
                self.conversation_store.set_user, context.bot_id, context.sender_id, key, value, None
            )
            context.user_variables[key] = value
        elif scope == "bot":
            key = name[4:] if name.startswith("bot.") else name
            await asyncio.to_thread(
                self.conversation_store.set, context.bot_id, "__nexora_bot_scope__", key, value, None
            )
            context.bot_variables[key] = value
        else:
            await asyncio.to_thread(
                self.conversation_store.set, context.bot_id, context.chat_id, name, value, None
            )
            context.variables[name] = value

'''
s=rep(s,anchor,helper+anchor,"file variable helper methods")
# Make file receive use persistent variable scope; file.project is a bot variable.
s=rep(s,'''            context.variables[str(config["variable"])] = stored["ref"]
            return "success"
''','''            await self._set_file_variable(
                context, str(config["variable"]), stored["ref"],
                "chat" if scope == "conversation" else scope,
            )
            return "success"
''',"persist file.receive variable")
s=rep(s,'''            context.variables[str(config["variable"])] = "file://" + metadata["file_id"]
            return "success"
''','''            await self._set_file_variable(
                context, "bot." + str(config["variable"]),
                "file://" + metadata["file_id"], "bot",
            )
            return "success"
''',"persist project file variable")
s=rep(s,'''            reference = str(context.variables.get(str(config["file_variable"]), ""))
''','''            reference = str(self._file_variable_value(
                context, str(config["file_variable"])
            ))
''',"resolve file.send variable")
s=rep(s,'''            reference = str(context.variables.get(str(config["file_variable"]), ""))
            file_id = reference[7:] if reference.startswith("file://") else ""
            metadata = await asyncio.to_thread(
                self.file_store.get_metadata, context.bot_id, file_id,
''','''            reference = str(self._file_variable_value(
                context, str(config["file_variable"])
            ))
            file_id = reference[7:] if reference.startswith("file://") else ""
            metadata = await asyncio.to_thread(
                self.file_store.get_metadata, context.bot_id, file_id,
''',"file inspect variable resolve")
s=rep(s,'''                if deleted:
                    context.variables[str(config["file_variable"])] = ""
                return "deleted" if deleted else "not_found"
''','''                if deleted:
                    variable_name = str(config["file_variable"])
                    if variable_name.startswith("user."):
                        context.user_variables.pop(variable_name[5:], None)
                    elif variable_name.startswith("bot."):
                        context.bot_variables.pop(variable_name[4:], None)
                    else:
                        context.variables.pop(variable_name, None)
                return "deleted" if deleted else "not_found"
''',"clear deleted file var")
# persist file list output in selected scope
s=rep(s,'''            context.variables[str(config["result_variable"])] = [
                "file://" + item["file_id"] for item in items
            ]
            return "success"
''','''            await self._set_file_variable(
                context, str(config["result_variable"]),
                ["file://" + item["file_id"] for item in items], scope,
            )
            return "success"
''',"persist file list variable")
wr(p,s)

# Typed scope validators include bot; namespaces include bot.
p=rt/"src/engine/validation.py"
s=rd(p)
s=s.replace('{"temporary", "conversation", "user"}','{"temporary", "conversation", "user", "bot"}')
s=s.replace('{"conversation", "user"}','{"conversation", "user", "bot"}')
s=s.replace('''or (variable.startswith("user.") and variable[5:].isidentifier())''','''or (variable.startswith("user.") and variable[5:].isidentifier())
            or (variable.startswith("bot.") and variable[4:].isidentifier())''')
# Another validation expression may use isinstance variable + startswith.
s=s.replace('''(variable.startswith("user.") and variable[5:].isidentifier())''','''(variable.startswith("user.") and variable[5:].isidentifier())
                or (variable.startswith("bot.") and variable[4:].isidentifier())''')
wr(p,s)

# Correct outgoing sendFile request: Rubika Bot API requires type=File.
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

print("BOT_SCOPE_AND_FILE_REFERENCE_PERSISTENCE_OK")
