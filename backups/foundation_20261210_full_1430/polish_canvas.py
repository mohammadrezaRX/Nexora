from pathlib import Path
NX=Path(r"D:\NEXORA")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# Java validator import for bounded-cycle traversal.
p=NX/"app/src/main/java/com/azrael/nexora/graph/GraphValidator.java"
s=rd(p)
if "import java.util.ArrayList;" not in s:
    s=s.replace("import java.util.ArrayDeque;","import java.util.ArrayDeque;\nimport java.util.ArrayList;",1)
wr(p,s)

# Canvas ports and titles for new execution + file blocks.
p=NX/"app/src/main/java/com/azrael/nexora/graph/GraphCanvasView.java"
s=rd(p)
s=rep(s,'''            case "logic.condition": return new String[] {"true", "false"};
            case "input.capture": return new String[] {"captured", "waiting", "invalid"};''','''            case "logic.condition": return new String[] {"true", "false"};
            case "input.capture": return new String[] {"captured", "waiting", "invalid", "exhausted"};
            case "flow.repeat": return new String[] {"body", "done"};
            case "flow.while": return new String[] {"body", "done"};
            case "flow.once": return new String[] {"proceed", "skipped"};
            case "file.receive": return new String[] {"success", "failed"};
            case "file.inspect": return new String[] {"success", "not_found"};
            case "file.exists": return new String[] {"exists", "missing"};
            case "file.delete": return new String[] {"deleted", "not_found"};
            case "file.list": return new String[] {"success", "failed"};''',"canvas output ports")
s=rep(s,'''            case "input.capture": return 0xFF67D9EC;
            case "support.ticket_create":''','''            case "input.capture": return 0xFF67D9EC;
            case "flow.repeat": return 0xFF9B8CFF;
            case "flow.while": return 0xFF9B8CFF;
            case "flow.once": return 0xFF67D9EC;
            case "file.receive": return 0xFF70C7FF;
            case "file.inspect": return 0xFF70C7FF;
            case "file.exists": return 0xFF70C7FF;
            case "file.delete": return 0xFFFF829C;
            case "file.list": return 0xFF70C7FF;
            case "support.ticket_create":''',"canvas node colors")
s=rep(s,'''            case "input.capture": return "دریافت پاسخ کاربر";
            case "support.ticket_create":''','''            case "input.capture": return "دریافت پاسخ کاربر";
            case "flow.repeat": return "تکرار محدود";
            case "flow.while": return "حلقه شرطی";
            case "flow.once": return "اجرای یک‌باره";
            case "file.receive": return "دریافت و ذخیره فایل";
            case "file.inspect": return "اطلاعات فایل";
            case "file.exists": return "بررسی فایل";
            case "file.delete": return "حذف فایل";
            case "file.list": return "فهرست فایل‌ها";
            case "support.ticket_create":''',"canvas node titles")
# New output labels.
s=rep(s,'''            case "invalid": return "نامعتبر";
            default: return output;''','''            case "invalid": return "نامعتبر";
            case "exhausted": return "اتمام تلاش";
            case "body": return "تکرار";
            case "done": return "پایان";
            case "proceed": return "اجرا";
            case "skipped": return "رد شد";
            case "success": return "موفق";
            case "failed": return "ناموفق";
            case "exists": return "موجود";
            case "missing": return "ناموجود";
            case "deleted": return "حذف شد";
            default: return output;''',"canvas output labels")
wr(p,s)

# MainActivity fixes and labels.
p=NX/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=rd(p)
s=rep(s,'''                boolean needsValue = !values("is_empty", "not_empty", "exists", "not_exists", "is_true", "is_false").contains(selectedOperator);''','''                boolean needsValue = !("is_empty".equals(selectedOperator)
                        || "not_empty".equals(selectedOperator) || "exists".equals(selectedOperator)
                        || "not_exists".equals(selectedOperator) || "is_true".equals(selectedOperator)
                        || "is_false".equals(selectedOperator));''',"unary operator UI")
s=rep(s,'''                    if (getOnItemSelectedListener() != null) {
                        // setSelection dispatches the normal Spinner selection callback.
                    }
''','',"remove spinner listener reference")
s=rep(s,'''            case "input.capture": return "دریافت پاسخ کاربر";
            case "logic.condition":''','''            case "input.capture": return "دریافت پاسخ کاربر";
            case "flow.repeat": return "تکرار محدود";
            case "flow.while": return "حلقه شرطی";
            case "flow.once": return "اجرای یک‌باره";
            case "file.receive": return "دریافت فایل";
            case "file.inspect": return "اطلاعات فایل";
            case "file.exists": return "بررسی فایل";
            case "file.delete": return "حذف فایل";
            case "file.list": return "فهرست فایل‌ها";
            case "logic.condition":''',"editor labels")
wr(p,s)

print("CANVAS_AND_EDITOR_POLISH_OK")
