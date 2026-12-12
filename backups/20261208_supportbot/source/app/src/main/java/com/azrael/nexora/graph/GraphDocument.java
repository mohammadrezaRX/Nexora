package com.azrael.nexora.graph;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

public final class GraphDocument {
    public static final class Node {
        public final String id;
        public final String kind;
        public final JSONObject config;
        public float x;
        public float y;

        Node(String id, String kind, JSONObject config, float x, float y) {
            this.id = id;
            this.kind = kind;
            this.config = config;
            this.x = x;
            this.y = y;
        }
    }

    public static final class Edge {
        public final String from;
        public final String output;
        public final String to;

        Edge(String from, String output, String to) {
            this.from = from;
            this.output = output;
            this.to = to;
        }
    }

    private static final class Snapshot {
        final List<Node> nodes;
        final List<Edge> edges;
        final Map<Node, float[]> positions = new HashMap<>();

        Snapshot(GraphDocument graph) {
            nodes = new ArrayList<>(graph.nodes);
            edges = new ArrayList<>(graph.edges);
            for (Node node : graph.nodes) positions.put(node, new float[] {node.x, node.y});
        }

        void restore(GraphDocument graph) {
            graph.nodes.clear();
            graph.nodes.addAll(nodes);
            graph.edges.clear();
            graph.edges.addAll(edges);
            for (Map.Entry<Node, float[]> item : positions.entrySet()) {
                item.getKey().x = item.getValue()[0];
                item.getKey().y = item.getValue()[1];
            }
        }
    }
    public final List<Node> nodes = new ArrayList<>();
    public final List<Edge> edges = new ArrayList<>();
    public final String entryNodeId = "trigger_message";

    public GraphDocument() {
        Node trigger = addNode(entryNodeId, "trigger.message", new JSONObject(), 48, 48);
        Node end = addNode("flow_end", "flow.end", new JSONObject(), 48, 220);
        edges.add(new Edge(trigger.id, "next", end.id));
    }

    private Node addNode(String id, String kind, JSONObject config, float x, float y) {
        Node node = new Node(id, kind, config, x, y);
        nodes.add(node);
        return node;
    }

    private static JSONObject copyConfig(JSONObject source) {
        JSONObject copy = new JSONObject();
        if (source == null) return copy;
        java.util.Iterator<String> keys = source.keys();
        while (keys.hasNext()) {
            String key = keys.next();
            try { copy.put(key, source.opt(key)); } catch (Exception ignored) { }
        }
        return copy;
    }

    private static String id(String prefix) {
        return prefix + "_" + UUID.randomUUID().toString().replace("-", "").substring(0, 10);
    }

    private static JSONObject messageConfig(String text) {
        JSONObject config = new JSONObject();
        try { config.put("text", text == null ? "" : text); }
        catch (Exception ignored) { }
        return config;
    }

    public Node addAction(String kind, JSONObject config) {
        Snapshot snapshot = new Snapshot(this);
        try { return addActionInternal(kind, config); }
        catch (RuntimeException error) { snapshot.restore(this); throw error; }
    }

    private Node addActionInternal(String kind, JSONObject config) {
        if ("trigger.message".equals(kind) || "logic.condition".equals(kind)
                || "flow.end".equals(kind)) {
            throw new IllegalArgumentException("این نوع بلوک را نمی‌توان به‌صورت عادی اضافه کرد.");
        }
        List<Node> terminals = terminals();
        if (terminals.isEmpty()) return null;

        Node first = null;
        for (Node terminal : terminals) {
            List<Edge> inbound = inboundTo(terminal.id);
            if (inbound.isEmpty()) continue;
            Node action = addNode(id("node"), kind, copyConfig(config), terminal.x, terminal.y);
            if (first == null) first = action;
            edges.removeAll(inbound);
            for (Edge edge : inbound) edges.add(new Edge(edge.from, edge.output, action.id));
            edges.add(new Edge(action.id, "next", terminal.id));
            terminal.y += 172;
        }
        GraphValidator.validate(this);
        return first;
    }

    public Node addSingleCondition(JSONObject conditionConfig, String trueText, String falseText) {
        Snapshot snapshot = new Snapshot(this);
        try { return addSingleConditionInternal(conditionConfig, trueText, falseText); }
        catch (RuntimeException error) { snapshot.restore(this); throw error; }
    }

    private Node addSingleConditionInternal(JSONObject conditionConfig, String trueText, String falseText) {
        List<Node> terminals = terminals();
        if (terminals.isEmpty()) return null;
        Node first = null;

        for (Node terminal : terminals) {
            List<Edge> inbound = inboundTo(terminal.id);
            if (inbound.isEmpty()) continue;

            Node condition = addNode(id("condition"), "logic.condition",
                    copyConfig(conditionConfig), terminal.x, terminal.y);
            Node yes = addNode(id("yes"), "message.send_text", messageConfig(trueText),
                    terminal.x - 164, terminal.y + 174);
            Node no = addNode(id("no"), "message.send_text", messageConfig(falseText),
                    terminal.x + 164, terminal.y + 174);
            Node yesEnd = addNode(id("end_yes"), "flow.end", new JSONObject(),
                    yes.x, yes.y + 166);
            Node noEnd = addNode(id("end_no"), "flow.end", new JSONObject(),
                    no.x, no.y + 166);

            edges.removeAll(inbound);
            nodes.remove(terminal);
            for (Edge edge : inbound) edges.add(new Edge(edge.from, edge.output, condition.id));
            boolean inverted = conditionConfig.optBoolean("editor_negate", false);
            edges.add(new Edge(condition.id, inverted ? "false" : "true", yes.id));
            edges.add(new Edge(condition.id, inverted ? "true" : "false", no.id));
            edges.add(new Edge(yes.id, "next", yesEnd.id));
            edges.add(new Edge(no.id, "next", noEnd.id));
            if (first == null) first = condition;
        }
        GraphValidator.validate(this);
        return first;
    }

    public Node addCondition() {
        JSONObject condition = conditionConfig("message_text", "eq", "سلام");
        return addSingleCondition(condition,
                "شرط برقرار است.", "شرط برقرار نیست.");
    }

    private JSONObject conditionConfig(String variable, String operator, String value) {
        JSONObject config = new JSONObject();
        try {
            config.put("variable", variable);
            config.put("operator", operator);
            config.put("value", value);
        } catch (Exception ignored) { }
        return config;
    }

    public Node addConditionGroup(String mode, JSONObject firstConfig, JSONObject secondConfig,
                                  String trueText, String falseText) {
        List<JSONObject> conditions = new ArrayList<>();
        conditions.add(firstConfig);
        conditions.add(secondConfig);
        return addConditionGroup(mode, conditions, trueText, falseText);
    }

    public Node addConditionGroup(String mode, List<JSONObject> conditions,
                                  String trueText, String falseText) {
        Snapshot snapshot = new Snapshot(this);
        try { return addConditionGroupInternal(mode, conditions, trueText, falseText); }
        catch (RuntimeException error) { snapshot.restore(this); throw error; }
    }

    private Node addConditionGroupInternal(String mode, List<JSONObject> conditions,
                                           String trueText, String falseText) {
        if (!"AND".equals(mode) && !"OR".equals(mode))
            throw new IllegalArgumentException("\u062a\u0646\u0638\u06cc\u0645\u0627\u062a \u06af\u0631\u0648\u0647 \u0634\u0631\u0637 \u0645\u0639\u062a\u0628\u0631 \u0646\u06cc\u0633\u062a.");
        if (conditions == null || conditions.size() < 2 || conditions.size() > 8)
            throw new IllegalArgumentException("\u062a\u0646\u0638\u06cc\u0645\u0627\u062a \u06af\u0631\u0648\u0647 \u0634\u0631\u0637 \u0645\u0639\u062a\u0628\u0631 \u0646\u06cc\u0633\u062a.");

        for (JSONObject condition : conditions) {
            if (condition == null)
                throw new IllegalArgumentException("\u062a\u0646\u0638\u06cc\u0645\u0627\u062a \u06af\u0631\u0648\u0647 \u0634\u0631\u0637 \u0645\u0639\u062a\u0628\u0631 \u0646\u06cc\u0633\u062a.");
        }

        List<Node> terminals = terminals();
        if (terminals.isEmpty()) return null;
        Node first = null;

        for (Node terminal : terminals) {
            List<Edge> inbound = inboundTo(terminal.id);
            if (inbound.isEmpty()) continue;

            List<Node> conditionNodes = new ArrayList<>();
            for (int i = 0; i < conditions.size(); i++) {
                Node condition = addNode(id("condition"), "logic.condition",
                        copyConfig(conditions.get(i)), terminal.x,
                        terminal.y + i * 166f);
                conditionNodes.add(condition);
            }

            float branchY = terminal.y + conditions.size() * 166f + 22f;
            Node yes = addNode(id("yes"), "message.send_text", messageConfig(trueText),
                    terminal.x - 164, branchY);
            Node no = addNode(id("no"), "message.send_text", messageConfig(falseText),
                    terminal.x + 164, branchY);
            Node yesEnd = addNode(id("end_yes"), "flow.end", new JSONObject(),
                    yes.x, yes.y + 166);
            Node noEnd = addNode(id("end_no"), "flow.end", new JSONObject(),
                    no.x, no.y + 166);

            edges.removeAll(inbound);
            nodes.remove(terminal);
            for (Edge edge : inbound)
                edges.add(new Edge(edge.from, edge.output, conditionNodes.get(0).id));

            for (int i = 0; i < conditionNodes.size(); i++) {
                Node condition = conditionNodes.get(i);
                boolean inverted = conditions.get(i).optBoolean("editor_negate", false);
                String passOutput = inverted ? "false" : "true";
                String failOutput = inverted ? "true" : "false";
                Node next = i + 1 < conditionNodes.size() ? conditionNodes.get(i + 1) : null;

                if ("AND".equals(mode)) {
                    edges.add(new Edge(condition.id, passOutput,
                            next == null ? yes.id : next.id));
                    edges.add(new Edge(condition.id, failOutput, no.id));
                } else {
                    edges.add(new Edge(condition.id, passOutput, yes.id));
                    edges.add(new Edge(condition.id, failOutput,
                            next == null ? no.id : next.id));
                }
            }

            edges.add(new Edge(yes.id, "next", yesEnd.id));
            edges.add(new Edge(no.id, "next", noEnd.id));
            if (first == null) first = conditionNodes.get(0);
        }
        GraphValidator.validate(this);
        return first;
    }

    private List<Edge> inboundTo(String nodeId) {
        List<Edge> result = new ArrayList<>();
        for (Edge edge : edges) if (edge.to.equals(nodeId)) result.add(edge);
        return result;
    }

    public void reconnect(String sourceId, String output, String targetId) {
        List<Edge> backup = new ArrayList<>(edges);
        for (int i = edges.size() - 1; i >= 0; i--) {
            Edge edge = edges.get(i);
            if (edge.from.equals(sourceId) && edge.output.equals(output)) edges.remove(i);
        }
        edges.add(new Edge(sourceId, output, targetId));
        try {
            GraphValidator.validate(this);
        } catch (RuntimeException error) {
            edges.clear();
            edges.addAll(backup);
            throw error;
        }
    }

    public void setConditionNegate(String nodeId, boolean negate) throws Exception {
        Node node = findNode(nodeId);
        if (node == null || !"logic.condition".equals(node.kind))
            throw new IllegalArgumentException("\u0628\u0644\u0648\u06a9 \u0634\u0631\u0637 \u067e\u06cc\u062f\u0627 \u0646\u0634\u062f.");

        Snapshot snapshot = new Snapshot(this);
        boolean previous = node.config.optBoolean("editor_negate", false);
        if (previous != negate) {
            for (int i = 0; i < edges.size(); i++) {
                Edge edge = edges.get(i);
                if (!edge.from.equals(nodeId)) continue;
                String output = "true".equals(edge.output) ? "false"
                        : ("false".equals(edge.output) ? "true" : edge.output);
                edges.set(i, new Edge(edge.from, output, edge.to));
            }
        }

        try {
            node.config.put("editor_negate", negate);
            GraphValidator.validate(this);
        } catch (Exception error) {
            snapshot.restore(this);
            try { node.config.put("editor_negate", previous); }
            catch (Exception ignored) { }
            throw error;
        }
    }
    public void deleteNode(String nodeId) {
        Node node = findNode(nodeId);
        if (node == null) throw new IllegalArgumentException("بلوک پیدا نشد.");
        if (nodeId.equals(entryNodeId) || "trigger.message".equals(node.kind)) {
            throw new IllegalArgumentException("بلوک شروع ربات قابل حذف نیست.");
        }

        List<Node> oldNodes = new ArrayList<>(nodes);
        List<Edge> oldEdges = new ArrayList<>(edges);
        List<Edge> inbound = inboundTo(nodeId);
        List<Edge> outbound = new ArrayList<>();
        for (Edge edge : edges) if (edge.from.equals(nodeId)) outbound.add(edge);

        nodes.remove(node);
        for (int i = edges.size() - 1; i >= 0; i--) {
            Edge edge = edges.get(i);
            if (edge.from.equals(nodeId) || edge.to.equals(nodeId)) edges.remove(i);
        }

        if ("logic.condition".equals(node.kind) || outbound.isEmpty()) {
            int index = 0;
            for (Edge incoming : inbound) {
                Node end = addNode(id("end_removed"), "flow.end", new JSONObject(),
                        node.x + (index++ * 24), node.y + 170);
                edges.add(new Edge(incoming.from, incoming.output, end.id));
            }
        } else {
            Edge continuation = null;
            for (Edge edge : outbound) {
                if ("next".equals(edge.output)) { continuation = edge; break; }
            }
            if (continuation != null) {
                for (Edge incoming : inbound)
                    edges.add(new Edge(incoming.from, incoming.output, continuation.to));
            } else {
                int index = 0;
                for (Edge incoming : inbound) {
                    Node end = addNode(id("end_removed"), "flow.end", new JSONObject(),
                            node.x + (index++ * 24), node.y + 170);
                    edges.add(new Edge(incoming.from, incoming.output, end.id));
                }
            }
        }

        pruneUnreachableNodes();
        try {
            GraphValidator.validate(this);
        } catch (RuntimeException error) {
            nodes.clear();
            nodes.addAll(oldNodes);
            edges.clear();
            edges.addAll(oldEdges);
            throw new IllegalStateException("حذف این بلوک ساختار مسیرها را نامعتبر می‌کند؛ تغییری اعمال نشد.");
        }
    }

    private void pruneUnreachableNodes() {
        java.util.Set<String> reachable = new HashSet<>();
        ArrayDeque<String> pending = new ArrayDeque<>();
        pending.push(entryNodeId);
        while (!pending.isEmpty()) {
            String current = pending.pop();
            if (!reachable.add(current)) continue;
            for (Edge edge : edges) if (edge.from.equals(current)) pending.push(edge.to);
        }
        for (int i = nodes.size() - 1; i >= 0; i--)
            if (!reachable.contains(nodes.get(i).id)) nodes.remove(i);
        for (int i = edges.size() - 1; i >= 0; i--) {
            Edge edge = edges.get(i);
            if (!reachable.contains(edge.from) || !reachable.contains(edge.to)) edges.remove(i);
        }
    }

    private List<Node> terminals() {
        List<Node> result = new ArrayList<>();
        for (Node node : nodes) if ("flow.end".equals(node.kind)) result.add(node);
        return result;
    }

    public Node findNode(String id) {
        for (Node node : nodes) if (node.id.equals(id)) return node;
        return null;
    }

    public static GraphDocument fromProjectJson(JSONObject root) throws Exception {
        if (!"NEXORA".equals(root.optString("format"))
                || root.optInt("schemaVersion", -1) != 1
                || root.optInt("engineContractVersion", -1) != 2) {
            throw new IllegalArgumentException("نسخه یا قالب پروژه پشتیبانی نمی‌شود.");
        }
        String entry = root.optString("entryNodeId");
        if (!"trigger_message".equals(entry)) {
            throw new IllegalArgumentException("نقطهٔ شروع پروژه معتبر نیست.");
        }

        JSONArray rawNodes = root.optJSONArray("nodes");
        JSONArray rawEdges = root.optJSONArray("edges");
        if (rawNodes == null || rawEdges == null
                || rawNodes.length() == 0 || rawNodes.length() > 500
                || rawEdges.length() > 1000) {
            throw new IllegalArgumentException("ساختار پروژه یا تعداد بلوک‌ها معتبر نیست.");
        }

        java.util.Map<String, float[]> positions = new java.util.HashMap<>();
        JSONArray layout = root.optJSONArray("layout");
        if (layout != null) {
            for (int i = 0; i < layout.length(); i++) {
                JSONObject item = layout.optJSONObject(i);
                if (item == null) continue;
                String nodeId = item.optString("nodeId");
                positions.put(nodeId, new float[] {
                        (float) item.optDouble("x", 48 + i * 24),
                        (float) item.optDouble("y", 48 + i * 140)
                });
            }
        }

        GraphDocument graph = new GraphDocument();
        graph.nodes.clear();
        graph.edges.clear();
        for (int i = 0; i < rawNodes.length(); i++) {
            JSONObject item = rawNodes.optJSONObject(i);
            if (item == null) throw new IllegalArgumentException("تعریف یک بلوک معتبر نیست.");
            String nodeId = item.optString("id");
            String kind = item.optString("kind");
            JSONObject config = item.optJSONObject("config");
            if (nodeId.isEmpty() || kind.isEmpty())
                throw new IllegalArgumentException("اطلاعات یک بلوک ناقص است.");
            float[] position = positions.get(nodeId);
            float x = position == null ? 48 : position[0];
            float y = position == null ? 48 + i * 140 : position[1];
            graph.addNode(nodeId, kind, config == null ? new JSONObject() : copyConfig(config), x, y);
        }

        for (int i = 0; i < rawEdges.length(); i++) {
            JSONObject item = rawEdges.optJSONObject(i);
            if (item == null) throw new IllegalArgumentException("تعریف یک اتصال معتبر نیست.");
            graph.edges.add(new Edge(item.optString("from"),
                    item.optString("output"), item.optString("to")));
        }
        GraphValidator.validate(graph);
        return graph;
    }

    public JSONObject toPackageJson() throws Exception {
        JSONObject root = new JSONObject();
        root.put("format", "NEXORA");
        root.put("schemaVersion", 1);
        root.put("engineContractVersion", 2);
        root.put("entryNodeId", entryNodeId);

        JSONArray nodeArray = new JSONArray();
        JSONArray layoutArray = new JSONArray();
        for (Node node : nodes) {
            JSONObject item = new JSONObject();
            item.put("id", node.id);
            item.put("kind", node.kind);
            item.put("config", new JSONObject(node.config.toString()));
            nodeArray.put(item);

            JSONObject layout = new JSONObject();
            layout.put("nodeId", node.id);
            layout.put("x", node.x);
            layout.put("y", node.y);
            layoutArray.put(layout);
        }

        JSONArray edgeArray = new JSONArray();
        for (Edge edge : edges) {
            JSONObject item = new JSONObject();
            item.put("from", edge.from);
            item.put("output", edge.output);
            item.put("to", edge.to);
            edgeArray.put(item);
        }

        root.put("nodes", nodeArray);
        root.put("edges", edgeArray);
        root.put("layout", layoutArray);
        return root;
    }
}