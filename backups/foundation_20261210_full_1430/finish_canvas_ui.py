from pathlib import Path
NX=Path(r"D:\NEXORA")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# Canvas ports, labels, colors and titles.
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
            case "file.list": return new String[] {"success", "failed"};''',"canvas output keys")
s=rep(s,'''            case "invalid": return "نامعتبر";
            case "found": return "پیدا شد";''','''            case "invalid": return "نامعتبر";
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
            case "found": return "پیدا شد";''',"canvas output labels")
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
            case "support.ticket_create":''',"canvas colors")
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
            case "support.ticket_create":''',"canvas titles")
wr(p,s)

# MainActivity fixes / metadata / legacy selector cleanup.
p=NX/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=rd(p)
s=rep(s,'''                boolean needsValue = !values("is_empty", "not_empty", "exists", "not_exists", "is_true", "is_false").contains(selectedOperator);''','''                boolean needsValue = !("is_empty".equals(selectedOperator)
                        || "not_empty".equals(selectedOperator) || "exists".equals(selectedOperator)
                        || "not_exists".equals(selectedOperator) || "is_true".equals(selectedOperator)
                        || "is_false".equals(selectedOperator));''',"operator value visibility")
s=rep(s,'''                choice.setOnClickListener(v -> {
                    setSelection(position);
                    if (getOnItemSelectedListener() != null) {
                        // setSelection dispatches the normal Spinner selection callback.
                    }
                });''','''                choice.setOnClickListener(v -> setSelection(position));''',"visual spinner callback")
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
# Remove the residual data.record result/field variables from the new creator variable picker.
start=s.find('''        // Retired Support and generic-record variables are intentionally not offered to new projects.''')
if start!=-1:
    end=s.find('''        return new String[][] {codes.toArray(new String[0]), labels.toArray(new String[0])};''',start)
    assert end!=-1
    s=s[:start]+s[end:]
wr(p,s)
print("CANVAS_EDITOR_CONTRACTS_OK")
