from pathlib import Path
rt=Path(r"D:\Rubika Bot Builder\src\engine\validation.py")
s=rt.read_text(encoding="utf-8-sig")
old='''    # Assignments to the same variable are intentional (e.g. increment/update inside loops).
    # Variable declarations are tracked by the editor's typed variable catalog, not by assignment count.

'''
new='''    # Only initialization/declaration nodes reserve a variable name. Explicit assignments
    # (only_if_unset=false) may appear more than once, including inside bounded loops.
    declared_variables: set[str] = set()
    for node in definition.nodes:
        key = None
        if node.kind == "data.set_variable":
            if node.config.get("only_if_unset", True) is True:
                key = node.config.get("name")
        elif node.kind == "data.set_conversation":
            key = node.config.get("key")
        elif node.kind == "input.capture":
            key = node.config.get("variable")
        if isinstance(key, str) and key.strip():
            name = key.strip()
            if name in declared_variables:
                raise GraphValidationError(f"Duplicate variable declaration: {name}")
            declared_variables.add(name)

'''
assert old in s
rt.write_text(s.replace(old,new,1),encoding="utf-8")

java=Path(r"D:\NEXORA\app\src\main\java\com\azrael\nexora\graph\GraphValidator.java")
s=java.read_text(encoding="utf-8-sig")
old='''        // A variable may be assigned more than once; assignments are not declarations.

'''
new='''        Set<String> declaredVariables = new HashSet<>();
        for (GraphDocument.Node node : graph.nodes) {
            String declaredName = null;
            if ("data.set_variable".equals(node.kind)) {
                if (!node.config.has("only_if_unset") || node.config.optBoolean("only_if_unset", true))
                    declaredName = node.config.optString("name", "").trim();
            } else if ("data.set_conversation".equals(node.kind)) {
                declaredName = node.config.optString("key", "").trim();
            } else if ("input.capture".equals(node.kind)) {
                declaredName = node.config.optString("variable", "").trim();
            }
            if (declaredName != null && !declaredName.isEmpty() && !declaredVariables.add(declaredName))
                throw new IllegalStateException("تعریف اولیه با نام تکراری وجود دارد: " + declaredName);
        }

'''
assert old in s
java.write_text(s.replace(old,new,1),encoding="utf-8")
print("DECLARATION_ASSIGNMENT_RULE_OK")
