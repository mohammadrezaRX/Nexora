from pathlib import Path
p=Path(r"D:\NEXORA\backups\foundation_20261210_full_1430\patch_main_activity_full.py")
s=p.read_text(encoding="utf-8-sig")
start=s.index('    import re\n', s.index('old='))
end=s.index('\n\n# Extend input capture edit form', start)
replacement='''    record_end = s.find("() -> addRecord());")
    if record_end < 0: raise RuntimeError("Could not locate legacy record drawer action")
    record_start = s.rfind("        addDrawerItem(items,", 0, record_end)
    line_end = s.find("\\\\n", record_end)
    s = s[:record_start] + "        // data.record is not part of the current Nexora creator foundation.\\\\n" + s[line_end+1:]'''
s=s[:start]+replacement+s[end:]
p.write_text(s,encoding="utf-8")
print("PATCH_SCRIPT_REGEX_FIXED")
