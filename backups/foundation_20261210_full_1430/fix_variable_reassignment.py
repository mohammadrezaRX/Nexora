from pathlib import Path
rt=Path(r"D:\Rubika Bot Builder\src\engine\validation.py")
s=rt.read_text(encoding="utf-8-sig")
old='''    declared_variables: set[str] = set()
    for node in definition.nodes:
        key = (
            node.config.get("name") if node.kind == "data.set_variable"
            else node.config.get("key") if node.kind == "data.set_conversation"
            else node.config.get("variable") if node.kind == "input.capture"
            else None
        )
        if isinstance(key, str) and key.strip():
            name = key.strip()
            if name in declared_variables:
                raise GraphValidationError(f"Duplicate variable name: {name}")
            declared_variables.add(name)

'''
assert old in s
s=s.replace(old,'''    # Assignments to the same variable are intentional (e.g. increment/update inside loops).
    # Variable declarations are tracked by the editor's typed variable catalog, not by assignment count.

''',1)
rt.write_text(s,encoding="utf-8")

java=Path(r"D:\NEXORA\app\src\main\java\com\azrael\nexora\graph\GraphValidator.java")
s=java.read_text(encoding="utf-8-sig")
old='''        Set<String> declaredVariables = new HashSet<>();
        for (GraphDocument.Node node : graph.nodes) {
            String declaredName = null;
            if ("data.set_variable".equals(node.kind)) declaredName = node.config.optString("name", "").trim();
            else if ("data.set_conversation".equals(node.kind)) declaredName = node.config.optString("key", "").trim();
            else if ("input.capture".equals(node.kind)) declaredName = node.config.optString("variable", "").trim();
            if (declaredName != null && !declaredName.isEmpty() && !declaredVariables.add(declaredName))
                throw new IllegalStateException("نام متغیر تکراری است: " + declaredName);
        }

'''
assert old in s
s=s.replace(old,'''        // A variable may be assigned more than once; assignments are not declarations.

''',1)
java.write_text(s,encoding="utf-8")
print("REASSIGNMENT_VALIDATION_FIXED")
