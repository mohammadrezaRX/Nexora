from pathlib import Path
p=Path(r"D:\NEXORA\app\src\main\java\com\azrael\nexora\graph\GraphCanvasView.java")
s=p.read_text(encoding="utf-8-sig")
s=s.replace('''            case "file.receive": return new String[] {"success", "failed"};
            case "file.inspect":''','''            case "file.receive": return new String[] {"success", "failed"};
            case "file.project": return new String[] {"success", "not_found"};
            case "file.send": return new String[] {"sent", "failed"};
            case "file.inspect":''',1)
s=s.replace('''            case "file.receive": return 0xFF70C7FF;
            case "file.inspect":''','''            case "file.receive": return 0xFF70C7FF;
            case "file.project": return 0xFF70C7FF;
            case "file.send": return 0xFF70C7FF;
            case "file.inspect":''',1)
s=s.replace('''            case "file.receive": return "دریافت و ذخیره فایل";
            case "file.inspect":''','''            case "file.receive": return "دریافت و ذخیره فایل";
            case "file.project": return "انتخاب فایل پروژه";
            case "file.send": return "ارسال فایل";
            case "file.inspect":''',1)
p.write_text(s,encoding="utf-8")
print("CANVAS_FILE_PROJECT_SEND_OK")
