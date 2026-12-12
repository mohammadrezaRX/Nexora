from pathlib import Path
rt=Path(r"D:\Rubika Bot Builder")
nx=Path(r"D:\NEXORA")
p=nx/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=p.read_text(encoding="utf-8-sig")
start=s.index("    private void addVariable() {")
end=s.index("    private void addConversation() {",start)
new='''    private void addVariable() {
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام متغیر؛ مثال: login", "");
        EditText value = addField(fields, "مقدار اولیه یا مقدار جدید", "false");
        Spinner type = spinner(new String[] {"متن", "عدد", "درست / نادرست"});
        fields.addView(text("نوع مقدار", 11, colorMuted(), true));
        fields.addView(type, spinnerParams());
        Spinner scope = spinner(new String[] {"فقط اجرای جاری", "حافظه گفتگو", "حافظه اختصاصی کاربر", "حافظه کل ربات"});
        fields.addView(text("محدوده متغیر", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        Spinner operation = spinner(new String[] {
                "تنظیم یا تغییر مقدار",
                "فقط اگر متغیر وجود نداشت، مقداردهی اولیه کن"
        });
        fields.addView(text("رفتار مقداردهی", 11, colorMuted(), true));
        fields.addView(operation, spinnerParams());
        addVariableInsertionRow(fields, value);
        showFormDialog("تعریف یا مقداردهی متغیر", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("name", name.getText().toString().trim());
            config.put("value", value.getText().toString());
            config.put("value_type", new String[] {"text", "number", "boolean"}[
                    Math.max(0, Math.min(type.getSelectedItemPosition(), 2))]);
            config.put("scope", new String[] {"temporary", "conversation", "user", "bot"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 3))]);
            config.put("only_if_unset", operation.getSelectedItemPosition() == 1);
            addAction("data.set_variable", config, "متغیر اضافه شد.");
        });
    }

'''
s=s[:start]+new+s[end:]
p.write_text(s,encoding="utf-8")

# Make runtime file receive translate storage failures into the Failed branch.
p=rt/"src/engine/runtime.py"
s=p.read_text(encoding="utf-8-sig")
old='''            stored = await asyncio.to_thread(
                self.file_store.save_bytes, context.bot_id, store_scope, owner_id,
                context.incoming_file_name or "upload.bin", context.incoming_mime_type, data,
            )
            await self._set_variable_value(
'''
new='''            try:
                stored = await asyncio.to_thread(
                    self.file_store.save_bytes, context.bot_id, store_scope, owner_id,
                    context.incoming_file_name or "upload.bin", context.incoming_mime_type, data,
                )
            except Exception as exc:
                logger.warning("Incoming file storage failed for bot %s (%s)", context.bot_id, type(exc).__name__)
                return "failed"
            await self._set_variable_value(
'''
assert old in s
p.write_text(s.replace(old,new,1),encoding="utf-8")

# Test that a user-scoped login flag can be explicitly reassigned from False to True.
p=rt/"tests/test_foundation_features.py"
s=p.read_text(encoding="utf-8-sig")
anchor='''    async def test_repeat_runs_exact_bounded_number_of_times(self):'''
test='''    async def test_user_login_flag_can_be_reassigned_after_initialization(self):
        state = State()
        state.set_user("foundation-bot", "user-1", "login", False, None)
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("set", "data.set_variable", {
                    "name": "login", "value": "true", "value_type": "boolean",
                    "scope": "user", "only_if_unset": False,
                }),
                Node("check", "logic.condition", {
                    "variable": "user.login", "operator": "is_true", "value": "",
                }),
                Node("yes", "message.send_text", {"text": "welcome"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "set"),
                Edge("set", "next", "check"),
                Edge("check", "true", "yes"),
                Edge("yes", "next", "end"),
            ],
        )
        result = await BotEngine(sender, conversation_store=state).execute(
            definition, chat_id="group", sender_id="user-1", message_text=""
        )
        self.assertEqual(result.status, "succeeded")
        self.assertTrue(state.load_user("foundation-bot", "user-1")["login"])
        self.assertEqual(sender.messages[-1][2], "welcome")

'''
assert anchor in s
p.write_text(s.replace(anchor,test+anchor,1),encoding="utf-8")
print("LOGIN_ASSIGNMENT_DEFAULT_AND_FILE_FAILURE_ROUTE_OK")
