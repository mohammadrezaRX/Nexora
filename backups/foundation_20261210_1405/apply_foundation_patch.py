from pathlib import Path

root = Path(r"D:\NEXORA\app\src\main\java\com\azrael\nexora\graph")
doc_path = root / "GraphDocument.java"
validator_path = root / "GraphValidator.java"
engine_validator = Path(r"D:\Rubika Bot Builder\src\engine\validation.py")

doc = doc_path.read_text(encoding="utf-8")
old = '''        if (terminals.isEmpty()) return null;

        Node first = null;
        for (Node terminal : terminals) {'''
new = '''        if (terminals.isEmpty()) {
            float[] position = nextFreePosition();
            Node detached = addNode(id("node"), kind, copyConfig(config), position[0], position[1]);
            GraphValidator.validate(this);
            return detached;
        }

        Node first = null;
        for (Node terminal : terminals) {'''
assert old in doc
doc = doc.replace(old, new, 1)

old = '''            List<Node> terminals = terminals();
            if (terminals.isEmpty()) return null;
            Node first = null;'''
new = '''            List<Node> terminals = terminals();
            if (terminals.isEmpty()) {
                float[] position = nextFreePosition();
                Node detached = addNode(id("branch"), kind, copyConfig(config), position[0], position[1]);
                GraphValidator.validate(this);
                return detached;
            }
            Node first = null;'''
assert old in doc
doc = doc.replace(old, new, 1)

old = '''        List<Node> terminals = terminals();
        if (terminals.isEmpty()) return null;
        Node first = null;

        for (Node terminal : terminals) {'''
new = '''        List<Node> terminals = terminals();
        if (terminals.isEmpty()) {
            float[] position = nextFreePosition();
            Node detached = addNode(id("condition"), "logic.condition",
                    copyConfig(conditionConfig), position[0], position[1]);
            GraphValidator.validate(this);
            return detached;
        }
        Node first = null;

        for (Node terminal : terminals) {'''
assert old in doc
doc = doc.replace(old, new, 1)

old = '''        List<Node> terminals = terminals();
        if (terminals.isEmpty()) return null;
        Node first = null;

        for (Node terminal : terminals) {'''
new = '''        List<Node> terminals = terminals();
        if (terminals.isEmpty()) {
            float[] position = nextFreePosition();
            Node firstDetached = null;
            for (int i = 0; i < conditions.size(); i++) {
                Node condition = addNode(id("condition"), "logic.condition",
                        copyConfig(conditions.get(i)), position[0], position[1] + i * 166f);
                if (firstDetached == null) firstDetached = condition;
            }
            GraphValidator.validate(this);
            return firstDetached;
        }
        Node first = null;

        for (Node terminal : terminals) {'''
assert old in doc
doc = doc.replace(old, new, 1)

old = '''        if (insertionTargetId == null || findNode(insertionTargetId) == null) {
            insertionTargetId = null;
            result.subList(1, result.size()).clear();
            return result;
        }'''
new = '''        if (insertionTargetId == null || findNode(insertionTargetId) == null) {
            insertionTargetId = null;
            return new ArrayList<>();
        }'''
assert old in doc
doc = doc.replace(old, new, 1)

# Position unconnected blocks in a predictable free-canvas grid.
anchor = '''    private static String id(String prefix) {
        return prefix + "_" + UUID.randomUUID().toString().replace("-", "").substring(0, 10);
    }
'''
addition = '''    private static String id(String prefix) {
        return prefix + "_" + UUID.randomUUID().toString().replace("-", "").substring(0, 10);
    }

    private float[] nextFreePosition() {
        int index = Math.max(0, nodes.size() - 2);
        return new float[] {
                360f + (index % 4) * 250f,
                48f + (index / 4) * 190f
        };
    }
'''
assert anchor in doc
doc = doc.replace(anchor, addition, 1)
doc_path.write_text(doc, encoding="utf-8")

validator = validator_path.read_text(encoding="utf-8")
old = '''        for (GraphDocument.Node node : nodes.values()) {
            Set<String> required;
            if ("logic.condition".equals(node.kind)) {
                required = values("true", "false");
            } else if ("data.record".equals(node.kind)) {
                required = values("success", "not_found");
            } else if ("support.ticket_lookup".equals(node.kind)) {
                required = values("found", "not_found");
            } else if ("support.ticket_update".equals(node.kind)) {
                required = values("updated", "not_found");
            } else if ("support.handoff".equals(node.kind)) {
                required = values("sent", "unconfigured");
            } else if ("input.capture".equals(node.kind)) {
                required = values("captured", "waiting", "invalid");
            } else {
                required = ("flow.end".equals(node.kind))
                        ? Collections.emptySet() : Collections.singleton("next");
            }
            if (!outputs.get(node.id).containsAll(required))
                throw new IllegalStateException("همه خروجی‌های یک بلوک باید به مسیر دیگری وصل باشند.");
        }

'''
assert old in validator
validator = validator.replace(old, '''        // Outputs may remain unconnected: reaching an unconnected output is a natural path end.
        // The editor warns about detached nodes; the package compiler exports only entry-reachable nodes.

''', 1)
validator_path.write_text(validator, encoding="utf-8")

engine = engine_validator.read_text(encoding="utf-8")
old = '''    for node in definition.nodes:
        spec = registry.get(node.kind)
        missing_outputs = spec.required_outputs.difference(connected_outputs[node.node_id])
        if missing_outputs:
            names = ", ".join(sorted(missing_outputs))
            raise GraphValidationError(
                f"Node {node.node_id} is missing required connections: {names}"
            )

'''
assert old in engine
engine = engine.replace(old, '''    # Unconnected outputs are valid natural termination points.
    # Only output keys and edge references are validated above.

''', 1)
engine_validator.write_text(engine, encoding="utf-8")

# Correct project reader compatibility with the current writer/engine contract.
old = '''                && root.optInt("engineContractVersion", -1) != 4)) {'''
new = '''                && root.optInt("engineContractVersion", -1) != 4
                && root.optInt("engineContractVersion", -1) != 5)) {'''
assert old in doc
doc = doc.replace(old, new, 1)
doc_path.write_text(doc, encoding="utf-8")

print("PATCH_OK")
print("Changed: GraphDocument.java (free insertion + contract v5 reader)")
print("Changed: GraphValidator.java (natural path endings)")
print("Changed: engine/validation.py (natural path endings)")
