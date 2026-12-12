from pathlib import Path
p=Path(r"D:\Rubika Bot Builder\tests\test_foundation_features.py")
s=p.read_text(encoding="utf-8-sig")
s=s.replace('''        self.assertEqual(result.status, "succeeded")
        self.assertEqual(files.saved, ("foundation-bot", "user", "user-1", "image.png", "image/png", b"data"))''','''        self.assertEqual(result.status, "succeeded",
                         f"status={result.status}, code={result.error_code}, node={result.failed_node_id}, trace={result.trace}")
        self.assertEqual(files.saved, ("foundation-bot", "user", "user-1", "image.png", "image/png", b"data"))''',1)
s=s.replace('''        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.sent, [("foundation-bot", "chat", "avatar.png", "image/png", b"data")])''','''        self.assertEqual(result.status, "succeeded",
                         f"status={result.status}, code={result.error_code}, node={result.failed_node_id}, trace={result.trace}")
        self.assertEqual(sender.sent, [("foundation-bot", "chat", "avatar.png", "image/png", b"data")])''',1)
p.write_text(s,encoding="utf-8")
print("ADDED_TRACE_TO_FAILURE_ASSERTIONS")
