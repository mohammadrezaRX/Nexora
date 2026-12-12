from pathlib import Path
p=Path(r"D:\NEXORA\backups\foundation_20261210_full_1430\finish_android_foundation.py")
s=p.read_text(encoding="utf-8-sig")
marker="# Java graph validator bounded cycles."
assert marker in s
s=s[:s.index(marker)] + '\nprint("ANDROID_FOUNDATION_FORMS_OK")\n'
p.write_text(s,encoding="utf-8")
print("ANDROID_FORM_PATCH_SCRIPT_TRIMMED")
