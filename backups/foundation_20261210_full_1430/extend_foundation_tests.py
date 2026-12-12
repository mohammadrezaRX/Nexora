from pathlib import Path
p=Path(r"D:\Rubika Bot Builder\tests\test_foundation_features.py")
s=p.read_text(encoding="utf-8-sig")
old='''        result = await BotEngine(
            sender, file_store=files, file_downloader=downloader
        ).execute(
'''
new='''        state = State()
        result = await BotEngine(
            sender, conversation_store=state, file_store=files, file_downloader=downloader
        ).execute(
'''
assert old in s
s=s.replace(old,new,1)
s=s.replace('''        self.assertEqual(sender.messages[0][2], "file://0123456789abcdef0123456789abcdef")


if __name__ == "__main__":''','''        self.assertEqual(sender.messages[0][2], "file://0123456789abcdef0123456789abcdef")
        self.assertEqual(
            state.load_user("foundation-bot", "user-1")["uploaded"],
            "file://0123456789abcdef0123456789abcdef",
        )

    async def test_bot_scoped_variable_is_shared_but_separate_from_user_state(self):
        state = State()
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("init", "data.set_variable", {
                    "name": "maintenance", "value": "false", "value_type": "boolean",
                    "scope": "bot", "only_if_unset": True,
                }),
                Node("check", "logic.condition", {
                    "variable": "bot.maintenance", "operator": "is_false", "value": "",
                }),
                Node("yes", "message.send_text", {"text": "available"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "init"),
                Edge("init", "next", "check"),
                Edge("check", "true", "yes"),
                Edge("yes", "next", "end"),
            ],
        )
        result = await BotEngine(sender, conversation_store=state).execute(
            definition, chat_id="group", sender_id="user-a", message_text=""
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[-1][2], "available")

    async def test_file_send_uses_persisted_user_reference_and_owner_scope(self):
        class FakeFiles:
            def __init__(self):
                self.read = []
            def get_metadata(self, bot_id, file_id, *, user_id=None, chat_id=None):
                self.read.append((bot_id, file_id, user_id, chat_id))
                if user_id != "u1":
                    return None
                return {
                    "file_id": file_id, "filename": "avatar.png",
                    "mime_type": "image/png", "byte_size": 4,
                    "storage_key": "ab/file.blob",
                }
            def read_bytes(self, metadata):
                return b"data"
        class FakeSender:
            def __init__(self): self.sent = []
            async def __call__(self, bot_id, chat_id, filename, mime, data):
                self.sent.append((bot_id, chat_id, filename, mime, data))
        class FileState(State):
            pass
        files = FakeFiles()
        state = FileState()
        state.set_user("foundation-bot", "u1", "avatar", "file://0123456789abcdef0123456789abcdef", None)
        sender = FakeSender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("send", "file.send", {"file_variable": "user.avatar"}),
                Node("ok", "flow.end"),
                Node("bad", "flow.end"),
            ],
            [
                Edge("start", "next", "send"),
                Edge("send", "sent", "ok"),
                Edge("send", "failed", "bad"),
            ],
        )
        result = await BotEngine(
            Sender(), conversation_store=state, file_store=files, file_sender=sender,
        ).execute(definition, chat_id="chat", sender_id="u1", message_text="")
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.sent, [("foundation-bot", "chat", "avatar.png", "image/png", b"data")])
        self.assertEqual(files.read[0], (
            "foundation-bot", "0123456789abcdef0123456789abcdef", "u1", "chat"
        ))


if __name__ == "__main__":''',1)
p.write_text(s,encoding="utf-8")
print("ADDED_USER_PERSISTENCE_AND_FILE_SEND_TESTS")
