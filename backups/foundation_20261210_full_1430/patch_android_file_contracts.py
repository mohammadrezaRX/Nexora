from pathlib import Path
NX=Path(r"D:\NEXORA")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# Java validator: allow and validate project-file and send-file nodes.
p=NX/"app/src/main/java/com/azrael/nexora/graph/GraphValidator.java"
s=rd(p)
if "import java.util.ArrayList;" not in s:
    s=s.replace("import java.util.ArrayDeque;","import java.util.ArrayDeque;\nimport java.util.ArrayList;",1)
s=rep(s,'''            "file.receive", "file.inspect", "file.exists", "file.delete", "file.list",
            "support.ticket_create"''','''            "file.receive", "file.project", "file.send", "file.inspect",
            "file.exists", "file.delete", "file.list",
            "support.ticket_create"''',"Java file kinds")
marker='''            } else if ("file.receive".equals(node.kind)) {'''
extra='''            } else if ("file.project".equals(node.kind)) {
                String assetId = node.config.optString("asset_id");
                String variable = node.config.optString("variable");
                if (!assetId.matches("[a-f0-9]{64}") || !identifier(variable))
                    throw new IllegalStateException("تنظیمات فایل پروژه معتبر نیست.");
            } else if ("file.send".equals(node.kind)) {
                if (!identifier(node.config.optString("file_variable")))
                    throw new IllegalStateException("متغیر فایل برای ارسال معتبر نیست.");
'''
s=rep(s,marker,extra+marker,"Java project/send checks")
s=rep(s,'''            else if ("file.receive".equals(source.kind) || "file.list".equals(source.kind)) allowed = values("success", "failed");
            else if ("file.inspect".equals(source.kind)) allowed = values("success", "not_found");''','''            else if ("file.receive".equals(source.kind) || "file.list".equals(source.kind)) allowed = values("success", "failed");
            else if ("file.project".equals(source.kind)) allowed = values("success", "not_found");
            else if ("file.send".equals(source.kind)) allowed = values("sent", "failed");
            else if ("file.inspect".equals(source.kind)) allowed = values("success", "not_found");''',"Java file outputs")
wr(p,s)

# GraphDocument's branch-output contract.
p=NX/"app/src/main/java/com/azrael/nexora/graph/GraphDocument.java"
s=rd(p)
s=rep(s,'''            case "file.receive": expected = new String[] {"success", "failed"}; break;
            case "file.inspect":''','''            case "file.receive": expected = new String[] {"success", "failed"}; break;
            case "file.project": expected = new String[] {"success", "not_found"}; break;
            case "file.send": expected = new String[] {"sent", "failed"}; break;
            case "file.inspect":''',"GraphDocument file branch map")
wr(p,s)

# GraphCanvas output ports, labels, colors and titles.
p=NX/"app/src/main/java/com/azrael/nexora/graph/GraphCanvasView.java"
s=rd(p)
s=rep(s,'''            case "input.capture": return new String[] {"captured", "waiting", "invalid"};
            case "support.ticket_lookup":''','''            case "input.capture": return new String[] {"captured", "waiting", "invalid", "exhausted"};
            case "flow.repeat": return new String[] {"body", "done"};
            case "flow.while": return new String[] {"body", "done"};
            case "flow.once": return new String[] {"proceed", "skipped"};
            case "file.receive": return new String[] {"success", "failed"};
            case "file.project": return new String[] {"success", "not_found"};
            case "file.send": return new String[] {"sent", "failed"};
            case "file.inspect": return new String[] {"success", "not_found"};
            case "file.exists": return new String[] {"exists", "missing"};
            case "file.delete": return new String[] {"deleted", "not_found"};
            case "file.list": return new String[] {"success", "failed"};
            case "support.ticket_lookup":''',"Canvas ports")
s=rep(s,'''            case "invalid": return "نامعتبر";
            case "found": return "پیدا شد";''','''            case "invalid": return "نامعتبر";
            case "exhausted": return "اتمام تلاش";
            case "body": return "تکرار";
            case "done": return "پایان";
            case "proceed": return "اجرا";
            case "skipped": return "رد شد";
            case "success": return "موفق";
            case "failed": return "ناموفق";
            case "sent": return "ارسال شد";
            case "exists": return "موجود";
            case "missing": return "ناموجود";
            case "deleted": return "حذف شد";
            case "found": return "پیدا شد";''',"Canvas labels")
s=rep(s,'''            case "input.capture": return 0xFF67D9EC;
            case "support.ticket_create":''','''            case "input.capture": return 0xFF67D9EC;
            case "flow.repeat": return 0xFF9B8CFF;
            case "flow.while": return 0xFF9B8CFF;
            case "flow.once": return 0xFF67D9EC;
            case "file.receive": return 0xFF70C7FF;
            case "file.project": return 0xFF70C7FF;
            case "file.send": return 0xFF70C7FF;
            case "file.inspect": return 0xFF70C7FF;
            case "file.exists": return 0xFF70C7FF;
            case "file.delete": return 0xFFFF829C;
            case "file.list": return 0xFF70C7FF;
            case "support.ticket_create":''',"Canvas colors")
s=rep(s,'''            case "input.capture": return "دریافت پاسخ کاربر";
            case "support.ticket_create":''','''            case "input.capture": return "دریافت پاسخ کاربر";
            case "flow.repeat": return "تکرار محدود";
            case "flow.while": return "حلقه شرطی";
            case "flow.once": return "اجرای یک‌باره";
            case "file.receive": return "دریافت و ذخیره فایل";
            case "file.project": return "انتخاب فایل پروژه";
            case "file.send": return "ارسال فایل";
            case "file.inspect": return "اطلاعات فایل";
            case "file.exists": return "بررسی فایل";
            case "file.delete": return "حذف فایل";
            case "file.list": return "فهرست فایل‌ها";
            case "support.ticket_create":''',"Canvas titles")
wr(p,s)

# MainActivity visible labels.
p=NX/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=rd(p)
s=rep(s,'''            case "file.receive": return "دریافت فایل";
            case "file.inspect":''','''            case "file.receive": return "دریافت فایل";
            case "file.project": return "انتخاب فایل پروژه";
            case "file.send": return "ارسال فایل";
            case "file.inspect":''',"Activity labels")
wr(p,s)
print("ANDROID_FILE_BLOCK_CONTRACTS_OK")
