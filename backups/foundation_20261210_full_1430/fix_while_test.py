from pathlib import Path
p=Path(r"D:\Rubika Bot Builder\tests\test_foundation_features.py")
s=p.read_text(encoding="utf-8-sig")
old='''Node("update", "data.set_variable", {"name": "counter", "value": "3", "value_type": "number"}),'''
new='''Node("update", "data.set_variable", {
                    "name": "counter", "value": "3", "value_type": "number",
                    "only_if_unset": False,
                }),'''
assert old in s
p.write_text(s.replace(old,new,1),encoding="utf-8")
print("WHILE_ASSIGNMENT_TEST_FIXED")
