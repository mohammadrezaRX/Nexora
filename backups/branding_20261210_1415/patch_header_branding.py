from pathlib import Path
p = Path(r"D:\NEXORA\app\src\main\java\com\azrael\nexora\MainActivity.java")
s = p.read_text(encoding="utf-8")
old_icon = 'getResources().getIdentifier("ic_nexora_mark", "drawable", getPackageName())'
new_icon = 'getResources().getIdentifier("ic_launcher", "drawable", getPackageName())'
old_name = 'text("نکسورا", 19, colorText(), true)'
new_name = 'text("Nexora", 19, colorText(), true)'
assert old_icon in s
assert old_name in s
s = s.replace(old_icon, new_icon, 1).replace(old_name, new_name, 1)
p.write_text(s, encoding="utf-8")
print("HEADER_BRANDING_PATCH_OK")
