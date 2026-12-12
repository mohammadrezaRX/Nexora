from pathlib import Path
p=Path(r"D:\NEXORA\app\src\main\java\com\azrael\nexora\graph\GraphValidator.java")
s=p.read_text(encoding="utf-8-sig")
old='''                if (!values("user", "conversation").contains(node.config.optString("scope"))
                        || interval < 0 || interval > 2592000)'''
new='''                if (!values("user", "conversation", "bot").contains(node.config.optString("scope"))
                        || interval < 0 || interval > 2592000)'''
assert old in s
p.write_text(s.replace(old,new,1),encoding="utf-8")
print("JAVA_ONCE_BOT_SCOPE_VALIDATION_OK")
