from pathlib import Path
rt=Path(r"D:\Rubika Bot Builder")
nx=Path(r"D:\NEXORA")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# Validation accepts scoped file variables.
p=rt/"src/engine/validation.py"
s=rd(p)
s=rep(s,'''    elif node.kind == "file.send":
        variable = config.get("file_variable")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file variable.")
''','''    elif node.kind == "file.send":
        variable = config.get("file_variable")
        valid = (
            isinstance(variable, str) and len(variable) <= 64
            and (variable.isidentifier()
                 or (variable.startswith("user.") and variable[5:].isidentifier())
                 or (variable.startswith("bot.") and variable[4:].isidentifier()))
        )
        if not valid:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file variable.")
''',"file send namespace validator")
old='''    elif node.kind in {"file.inspect", "file.exists", "file.delete"}:
        variable = config.get("file_variable")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file reference variable.")
'''
new='''    elif node.kind in {"file.inspect", "file.exists", "file.delete"}:
        variable = config.get("file_variable")
        valid = (
            isinstance(variable, str) and len(variable) <= 64
            and (variable.isidentifier()
                 or (variable.startswith("user.") and variable[5:].isidentifier())
                 or (variable.startswith("bot.") and variable[4:].isidentifier()))
        )
        if not valid:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file reference variable.")
'''
s=rep(s,old,new,"file inspect namespace validator")
wr(p,s)

# Java validator: allow user.foo / bot.foo file refs.
p=nx/"app/src/main/java/com/azrael/nexora/graph/GraphValidator.java"
s=rd(p)
old='''            } else if ("file.send".equals(node.kind)) {
                if (!identifier(node.config.optString("file_variable")))
                    throw new IllegalStateException("متغیر فایل برای ارسال معتبر نیست.");
'''
new='''            } else if ("file.send".equals(node.kind)) {
                String fileVariable = node.config.optString("file_variable");
                boolean validFileVariable = identifier(fileVariable)
                        || (fileVariable.startsWith("user.") && identifier(fileVariable.substring(5)))
                        || (fileVariable.startsWith("bot.") && identifier(fileVariable.substring(4)));
                if (!validFileVariable)
                    throw new IllegalStateException("متغیر فایل برای ارسال معتبر نیست.");
'''
s=rep(s,old,new,"Java file.send scope")
old='''                if (!identifier(node.config.optString("file_variable"))
                        || ("file.inspect".equals(node.kind)
                        && !identifier(node.config.optString("result_variable"))))
                    throw new IllegalStateException("متغیر ارجاع فایل معتبر نیست.");
'''
new='''                String fileVariable = node.config.optString("file_variable");
                boolean validFileVariable = identifier(fileVariable)
                        || (fileVariable.startsWith("user.") && identifier(fileVariable.substring(5)))
                        || (fileVariable.startsWith("bot.") && identifier(fileVariable.substring(4)));
                if (!validFileVariable
                        || ("file.inspect".equals(node.kind)
                        && !identifier(node.config.optString("result_variable"))))
                    throw new IllegalStateException("متغیر ارجاع فایل معتبر نیست.");
'''
s=rep(s,old,new,"Java file inspect namespace")
wr(p,s)

# File manager variable chooser includes references produced by file receive/list and project file.
p=nx/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=rd(p)
old='''            } else if ("input.capture".equals(node.kind)) {
                name = node.config.optString("variable");
                display = "پاسخ کاربر: " + name;
            }
'''
new='''            } else if ("input.capture".equals(node.kind)) {
                name = node.config.optString("variable");
                display = "پاسخ کاربر: " + name;
            } else if ("file.receive".equals(node.kind) || "file.list".equals(node.kind)) {
                name = node.config.optString(
                        "variable", node.config.optString("result_variable"));
                String scope = node.config.optString("scope", "conversation");
                if ("user".equals(scope)) name = "user." + name;
                else if ("bot".equals(scope)) name = "bot." + name;
                display = "ارجاع فایل: " + name;
            } else if ("file.project".equals(node.kind)) {
                name = "bot." + node.config.optString("variable");
                display = "فایل پروژه: " + name;
            }
'''
s=rep(s,old,new,"file variables in picker")
wr(p,s)

# Update test template to use the scoped variable syntax.
p=rt/"tests/test_foundation_features.py"
s=rd(p)
s=rep(s,'''Node("reply", "message.send_text", {"text": "{{uploaded}}"}),''','''Node("reply", "message.send_text", {"text": "{{user.uploaded}}"}),''',"user file template")
wr(p,s)

print("FILE_SCOPE_VALIDATION_AND_PICKER_OK")
