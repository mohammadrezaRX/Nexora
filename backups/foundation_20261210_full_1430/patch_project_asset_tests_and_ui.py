from pathlib import Path
rt=Path(r"D:\Rubika Bot Builder")
nx=Path(r"D:\NEXORA")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# Java: once gate bot scope, and validate graph refs against project file catalog.
p=nx/"app/src/main/java/com/azrael/nexora/graph/GraphValidator.java"
s=rd(p)
s=rep(s,'''if (!values("user", "conversation").contains(node.config.optString("scope"))''',
'''if (!values("user", "conversation", "bot").contains(node.config.optString("scope"))''',"Java once bot scope")
anchor='''        if (triggers != 1 || !nodes.containsKey(graph.entryNodeId)
'''
asset_check='''        for (GraphDocument.Node node : nodes.values()) {
            if (!"file.project".equals(node.kind)) continue;
            String assetId = node.config.optString("asset_id");
            boolean found = false;
            for (int i = 0; i < graph.projectFiles.length(); i++) {
                org.json.JSONObject asset = graph.projectFiles.optJSONObject(i);
                if (asset != null && assetId.equals(asset.optString("assetId"))) {
                    found = true;
                    break;
                }
            }
            if (!found)
                throw new IllegalStateException("یکی از بلوک‌ها به فایل پروژه‌ای ناموجود اشاره می‌کند.");
        }

'''
s=rep(s,anchor,asset_check+anchor,"Java file project existence")
wr(p,s)

# Python decoder: project-file block must reference an included package asset.
p=rt/"src/engine/nxb_package.py"
s=rd(p)
anchor='''    definition = BotDefinition(
        bot_id="nxb-package-validation",
'''
extra='''    asset_ids = {asset.asset_id for asset in assets}
    for item in raw_nodes:
        if item.get("kind") == "file.project":
            config = item.get("config", {})
            asset_id = config.get("asset_id") if isinstance(config, dict) else None
            if asset_id not in asset_ids:
                raise NxbPackageError("A file.project block references an asset missing from the package.")

'''
s=rep(s,anchor,extra+anchor,"NXB asset reference check")
wr(p,s)

# MainActivity once gate supports bot scope and variable picker hides retired record variables.
p=nx/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=rd(p)
s=rep(s,'''        Spinner scope = spinner(new String[] {"برای هر کاربر", "برای هر گفتگو"});''',
'''        Spinner scope = spinner(new String[] {"برای هر کاربر", "برای هر گفتگو", "برای کل ربات"});''',"once UI scope options")
s=rep(s,'''            c.put("scope", scope.getSelectedItemPosition() == 0 ? "user" : "conversation");''',
'''            c.put("scope", new String[] {"user", "conversation", "bot"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 2))]);''',"once UI scope value")
# Remove the legacy data.record output-variable exposure from the new selector surface.
comment='''        // Retired Support and generic-record variables are intentionally not offered to new projects.
'''
start=s.find(comment)
if start>=0:
    end=s.find('''        return new String[][] {codes.toArray(new String[0]), labels.toArray(new String[0])};''',start)
    if end<0: raise RuntimeError("variable picker return missing")
    s=s[:start]+s[end:]
# Ensure file inspector's metadata result is offered as a generated variable.
old='''            } else if ("file.project".equals(node.kind)) {
                name = "bot." + node.config.optString("variable");
                display = "فایل پروژه: " + name;
            }
'''
new='''            } else if ("file.project".equals(node.kind)) {
                name = "bot." + node.config.optString("variable");
                display = "فایل پروژه: " + name;
            } else if ("file.inspect".equals(node.kind)) {
                name = node.config.optString("result_variable");
                display = "اطلاعات فایل: " + name;
            }
'''
s=rep(s,old,new,"file inspect variable picker")
wr(p,s)

# Add a button-ID event test to the foundation runtime suite.
p=rt/"tests/test_foundation_features.py"
s=rd(p)
insert='''    async def test_button_id_event_routes_through_condition(self):
        sender = Sender()
        definition = graph(
            [
                Node("start", "trigger.message"),
                Node("condition", "logic.condition", {
                    "variable": "button_id", "operator": "eq", "value": "login_button",
                }),
                Node("yes", "message.send_text", {"text": "login route"}),
                Node("no", "message.send_text", {"text": "other route"}),
                Node("end", "flow.end"),
            ],
            [
                Edge("start", "next", "condition"),
                Edge("condition", "true", "yes"),
                Edge("condition", "false", "no"),
                Edge("yes", "next", "end"),
                Edge("no", "next", "end"),
            ],
        )
        result = await BotEngine(sender).execute(
            definition, chat_id="chat", sender_id="user", message_text="",
            button_id="login_button",
        )
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(sender.messages[0][2], "login route")

'''
anchor='''    async def test_bot_scoped_variable_is_shared_but_separate_from_user_state(self):'''
s=rep(s,anchor,insert+anchor,"button id event test")
wr(p,s)

# Add project asset decoder/import tests.
p=rt/"tests/test_nxb_package.py"
s=rd(p)
s=rep(s,'''import hashlib
import json
import tempfile''','''import base64
import hashlib
import json
import tempfile''',"asset test imports")
s=rep(s,'''from src.storage.database import initialize_database, transaction''',
'''from src.storage.database import initialize_database, transaction
from src.storage.file_store import SQLiteFileStore''',"asset file store test import")
anchor='''    def test_checksum_mismatch_is_rejected(self):'''
tests='''    def test_project_assets_decode_with_verified_hash(self):
        document = sample_document()
        content = b"small-project-asset"
        digest = hashlib.sha256(content).hexdigest()
        document["projectFiles"] = [{
            "assetId": digest,
            "filename": "guide.txt",
            "mimeType": "text/plain",
            "sha256": digest,
            "dataBase64": base64.b64encode(content).decode("ascii"),
        }]
        decoded = decode_nxb(make_package(document))
        self.assertEqual(len(decoded.assets), 1)
        self.assertEqual(decoded.assets[0].data, content)
        self.assertEqual(decoded.assets[0].filename, "guide.txt")

    def test_project_asset_checksum_mismatch_is_rejected(self):
        document = sample_document()
        content = b"project-asset"
        digest = hashlib.sha256(content).hexdigest()
        document["projectFiles"] = [{
            "assetId": digest,
            "filename": "guide.txt",
            "mimeType": "text/plain",
            "sha256": "0" * 64,
            "dataBase64": base64.b64encode(content).decode("ascii"),
        }]
        with self.assertRaises(NxbPackageError):
            decode_nxb(make_package(document))

    def test_file_project_node_must_reference_packaged_asset(self):
        document = sample_document()
        document["nodes"].insert(1, {
            "id": "project_file", "kind": "file.project",
            "config": {"asset_id": "a" * 64, "variable": "logo"},
        })
        document["edges"] = [
            {"from": "start", "output": "next", "to": "project_file"},
            {"from": "project_file", "output": "success", "to": "reply"},
            {"from": "project_file", "output": "not_found", "to": "finish"},
            {"from": "reply", "output": "next", "to": "finish"},
        ]
        with self.assertRaises(NxbPackageError):
            decode_nxb(make_package(document))

    def test_import_persists_project_assets_to_bot_file_store(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "bot.sqlite3"
            initialize_database(database)
            with transaction(database) as connection:
                connection.execute("INSERT INTO users (user_id) VALUES ('owner')")
                connection.execute("""INSERT INTO bots
                    (bot_id, owner_user_id, display_name, platform_bot_id, status)
                    VALUES ('bot-a', 'owner', 'Demo', 'platform-a', 'disabled')""")
            content = b"project-logo-bytes"
            digest = hashlib.sha256(content).hexdigest()
            document = sample_document()
            document["projectFiles"] = [{
                "assetId": digest, "filename": "logo.bin",
                "mimeType": "application/octet-stream", "sha256": digest,
                "dataBase64": base64.b64encode(content).decode("ascii"),
            }]
            repository = SQLiteGraphRepository(database)
            imported = import_nxb_bytes_to_draft(
                make_package(document), repository, "bot-a", "owner"
            )
            self.assertEqual(imported.assets[0].asset_id, digest)
            store = SQLiteFileStore(database)
            items = store.list_files("bot-a", "bot", None)
            self.assertEqual(len(items), 1)
            metadata = store.get_metadata("bot-a", items[0]["file_id"])
            self.assertEqual(store.read_bytes(metadata), content)

'''
s=rep(s,anchor,tests+anchor,"insert project asset tests")
wr(p,s)

print("ASSET_REFERENCES_AND_BUTTON_TESTS_ADDED")
