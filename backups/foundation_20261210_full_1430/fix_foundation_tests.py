from pathlib import Path
p=Path(r"D:\Rubika Bot Builder\tests\test_foundation_features.py")
s=p.read_text(encoding="utf-8-sig")
s=s.replace('''        self.assertEqual(result.status, "succeeded")
        self.assertEqual([m[2] for m in sender.messages], ["one pass"])''','''        self.assertEqual(result.status, "succeeded",
                         f"status={result.status} error={result.error_code} node={result.failed_node_id} trace={result.trace}")
        self.assertEqual([m[2] for m in sender.messages], ["one pass"])''',1)
s=s.replace('''            with sqlite3.connect(db) as connection:
                connection.execute("""''','''            connection = sqlite3.connect(db)
            try:
                connection.execute("""''',1)
s=s.replace('''                    )
                """)
            store = SQLiteFileStore(db, root / "objects")''','''                    )
                """)
            finally:
                connection.close()
            store = SQLiteFileStore(db, root / "objects")''',1)
p.write_text(s,encoding="utf-8")
print("TEST_DIAGNOSTICS_FIXED")
