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
import java.security.MessageDigest;
import java.util.Locale;
import android.util.Base64;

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

    private static final class InsertionPoint {
        final String sourceId;
        final String outputKey;
        final String previousTargetId;
        final float x;
        final float y;

        InsertionPoint(String sourceId, String outputKey, String previousTargetId,
                       float x, float y) {
            this.sourceId = sourceId;
            this.outputKey = outputKey;
            this.previousTargetId = previousTargetId;
            this.x = x;
            this.y = y;
        }
    }

    private static final class Snapshot {
        final List<Node> nodes;
        final List<Edge> edges;
        final Map<Node, float[]> positions = new HashMap<>();
        final String insertionTargetId;
        final String insertionOutputKey;

        Snapshot(GraphDocument graph) {
            nodes = new ArrayList<>(graph.nodes);
            edges = new ArrayList<>(graph.edges);
            insertionTargetId = graph.insertionTargetId;
            insertionOutputKey = graph.insertionOutputKey;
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
            graph.insertionTargetId = insertionTargetId;
            graph.insertionOutputKey = insertionOutputKey;
        }
    }
    public final List<Node> nodes = new ArrayList<>();
    public final List<Edge> edges = new ArrayList<>();
    public final JSONArray projectFiles = new JSONArray();
    public final String entryNodeId = "trigger_message";
    private String insertionTargetId;
    private String insertionOutputKey;

    public void setInsertionTarget(String nodeId) {
        insertionTargetId = nodeId;
        insertionOutputKey = null;
    }

    public void setInsertionTarget(String nodeId, String outputKey) {
        Node node = nodeId == null ? null : findNode(nodeId);
        if (node == null) throw new IllegalArgumentException("بلوک انتخاب‌شده دیگر وجود ندارد.");
        if (!supportsOutput(node.kind, outputKey))
            throw new IllegalArgumentException("خروجی انتخاب‌شده برای این بلوک معتبر نیست.");
        insertionTargetId = nodeId;
        insertionOutputKey = outputKey;
    }

    private static String[] outputsFor(String kind) {
        switch (kind) {
            case "logic.condition": return new String[] {"true", "false"};
            case "input.capture": return new String[] {"captured", "waiting", "invalid", "exhausted"};
            case "flow.repeat":
            case "flow.while": return new String[] {"body", "done"};
            case "flow.once": return new String[] {"proceed", "skipped"};
            case "file.receive":
            case "file.list": return new String[] {"success", "failed"};
            case "file.project":
            case "file.inspect": return new String[] {"success", "not_found"};
            case "support.ticket_lookup": return new String[] {"found", "not_found"};
            case "file.send": return new String[] {"sent", "failed"};
            case "file.exists": return new String[] {"exists", "missing"};
            case "file.delete": return new String[] {"deleted", "not_found"};
            case "support.ticket_update": return new String[] {"updated", "not_found"};
            case "support.handoff": return new String[] {"sent", "unconfigured"};
            case "data.record": return new String[] {"success", "not_found"};
            case "flow.end": return new String[0];
            default: return new String[] {"next"};
        }
    }

    private static boolean supportsOutput(String kind, String output) {
        if (kind == null || output == null) return false;
        for (String candidate : outputsFor(kind))
            if (candidate.equals(output)) return true;
        return false;
    }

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

    private static String sha256(byte[] bytes) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(bytes);
        StringBuilder out = new StringBuilder(64);
        for (byte value : digest) out.append(String.format(Locale.ROOT, "%02x", value & 0xff));
        return out.toString();
    }

    public JSONObject addProjectFile(String filename, String mimeType, byte[] bytes) throws Exception {
        if (bytes == null || bytes.length == 0 || bytes.length > 256 * 1024)
            throw new IllegalArgumentException("هر فایل پروژه باید بین ۱ بایت تا ۲۵۶ کیلوبایت باشد.");
        String safeName = filename == null ? "file.bin" : filename.replace('\\', '/');
        int slash = safeName.lastIndexOf('/');
        if (slash >= 0) safeName = safeName.substring(slash + 1);
        safeName = safeName.replaceAll("[^A-Za-z0-9._ -]", "_").trim();
        if (safeName.isEmpty()) safeName = "file.bin";
        if (safeName.length() > 120) safeName = safeName.substring(0, 120);
        String hash = sha256(bytes);
        long total = 0;
        for (int i = 0; i < projectFiles.length(); i++) {
            JSONObject old = projectFiles.optJSONObject(i);
            if (old == null) continue;
            total += old.optLong("size", 0);
            if (hash.equals(old.optString("assetId"))) return old;
        }
        if (projectFiles.length() >= 32 || total + bytes.length > 512 * 1024)
            throw new IllegalArgumentException("حداکثر ۳۲ فایل و مجموعاً ۵۱۲ کیلوبایت برای فایل‌های پروژه مجاز است.");
        JSONObject asset = new JSONObject();
        asset.put("assetId", hash);
        asset.put("filename", safeName);
        asset.put("mimeType", mimeType == null || mimeType.isEmpty()
                ? "application/octet-stream" : mimeType.substring(0, Math.min(128, mimeType.length())));
        asset.put("size", bytes.length);
        asset.put("sha256", hash);
        asset.put("dataBase64", Base64.encodeToString(bytes, Base64.NO_WRAP));
        projectFiles.put(asset);
        return asset;
    }

    public void removeProjectFile(String assetId) {
        for (int i = projectFiles.length() - 1; i >= 0; i--) {
            JSONObject item = projectFiles.optJSONObject(i);
            if (item != null && assetId.equals(item.optString("assetId"))) {
                JSONArray replacement = new JSONArray();
                for (int j = 0; j < projectFiles.length(); j++)
                    if (j != i) replacement.put(projectFiles.opt(j));
                while (projectFiles.length() > 0) projectFiles.remove(projectFiles.length() - 1);
                for (int j = 0; j < replacement.length(); j++) projectFiles.put(replacement.opt(j));
                return;
            }
        }
    }

    private void loadProjectFiles(JSONArray rawFiles) throws Exception {
        if (rawFiles == null) return;
        if (rawFiles.length() > 32) throw new IllegalArgumentException("تعداد فایل‌های پروژه بیشتر از حد مجاز است.");
        long total = 0;
        Set<String> seen = new HashSet<>();
        for (int i = 0; i < rawFiles.length(); i++) {
            JSONObject item = rawFiles.optJSONObject(i);
            if (item == null) throw new IllegalArgumentException("تعریف یکی از فایل‌های پروژه معتبر نیست.");
            String assetId = item.optString("assetId");
            String filename = item.optString("filename");
            String sha = item.optString("sha256");
            String encoded = item.optString("dataBase64");
            if (!assetId.matches("[a-f0-9]{64}") || !sha.equals(assetId) || !seen.add(assetId)
                    || filename.isEmpty() || filename.length() > 120 || encoded.isEmpty())
                throw new IllegalArgumentException("شناسه یا نام فایل پروژه معتبر نیست.");
            byte[] bytes;
            try { bytes = Base64.decode(encoded, Base64.NO_WRAP); }
            catch (IllegalArgumentException error) { throw new IllegalArgumentException("محتوای فایل پروژه خراب است."); }
            if (bytes.length == 0 || bytes.length > 256 * 1024 || !sha256(bytes).equals(sha))
                throw new IllegalArgumentException("اندازه یا checksum فایل پروژه معتبر نیست.");
            total += bytes.length;
            if (total > 512 * 1024) throw new IllegalArgumentException("مجموع فایل‌های پروژه از ۵۱۲ کیلوبایت بیشتر است.");
            projectFiles.put(new JSONObject(item.toString()));
        }
    }

    private static String id(String prefix) {
        return prefix + "_" + UUID.randomUUID().toString().replace("-", "").substring(0, 10);
    }

    private float[] nextFreePosition() {
        int index = Math.max(0, nodes.size() - 2);
        return new float[] {
                360f + (index % 4) * 250f,
                48f + (index / 4) * 190f
        };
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
                || "input.capture".equals(kind) || "support.ticket_lookup".equals(kind)
                || "support.ticket_update".equals(kind) || "support.handoff".equals(kind)
                || "flow.end".equals(kind)) {
            throw new IllegalArgumentException("این نوع بلوک را نمی‌توان به‌صورت عادی اضافه کرد.");
        }

        InsertionPoint point = resolveInsertionPoint();
        Node action = addNode(id("node"), kind, copyConfig(config), point.x, point.y);
        Node previous = attachAtInsertionPoint(point, action, 174f);
        connectNextOrEnd(action, previous);
        setInsertionAfter(action);
        GraphValidator.validate(this);
        return action;
    }

    public Node addBranchAction(String kind, JSONObject config, String[] outputKeys) {
        if (kind == null || config == null || outputKeys == null || outputKeys.length < 2)
            throw new IllegalArgumentException("تنظیمات بلوک شاخه‌ای معتبر نیست.");
        String[] expected;
        switch (kind) {
            case "input.capture": expected = new String[] {"captured", "waiting", "invalid", "exhausted"}; break;
            case "flow.repeat": expected = new String[] {"body", "done"}; break;
            case "flow.while": expected = new String[] {"body", "done"}; break;
            case "flow.once": expected = new String[] {"proceed", "skipped"}; break;
            case "file.receive": expected = new String[] {"success", "failed"}; break;
            case "file.project": expected = new String[] {"success", "not_found"}; break;
            case "file.send": expected = new String[] {"sent", "failed"}; break;
            case "file.inspect": expected = new String[] {"success", "not_found"}; break;
            case "file.exists": expected = new String[] {"exists", "missing"}; break;
            case "file.delete": expected = new String[] {"deleted", "not_found"}; break;
            case "file.list": expected = new String[] {"success", "failed"}; break;
            case "data.record": expected = new String[] {"success", "not_found"}; break;
            case "support.ticket_lookup": expected = new String[] {"found", "not_found"}; break;
            case "support.ticket_update": expected = new String[] {"updated", "not_found"}; break;
            case "support.handoff": expected = new String[] {"sent", "unconfigured"}; break;
            default: throw new IllegalArgumentException("این بلوک خروجی شاخه‌ای ندارد.");
        }
        if (outputKeys.length != expected.length)
            throw new IllegalArgumentException("تعداد خروجی‌های بلوک صحیح نیست.");
        for (int i = 0; i < expected.length; i++) {
            if (!expected[i].equals(outputKeys[i]))
                throw new IllegalArgumentException("ترتیب خروجی‌های بلوک صحیح نیست.");
        }

        Snapshot snapshot = new Snapshot(this);
        try {
            InsertionPoint point = resolveInsertionPoint();
            Node branch = addNode(id("branch"), kind, copyConfig(config), point.x, point.y);
            Node previous = attachAtInsertionPoint(point, branch, 174f);
            String continuation = continuationOutput(kind, expected);
            float center = (expected.length - 1) / 2f;
            for (int i = 0; i < expected.length; i++) {
                String output = expected[i];
                if (output.equals(continuation) && previous != null) {
                    edges.add(new Edge(branch.id, output, previous.id));
                } else {
                    float x = branch.x + (i - center) * 190f;
                    Node end = addNode(id("end_branch"), "flow.end", new JSONObject(),
                            x, branch.y + 174f);
                    edges.add(new Edge(branch.id, output, end.id));
                }
            }
            setInsertionAfter(branch);
            GraphValidator.validate(this);
            return branch;
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }

    private static String continuationOutput(String kind, String[] outputs) {
        switch (kind) {
            case "flow.repeat":
            case "flow.while": return "done";
            case "input.capture": return "captured";
            case "flow.once": return "proceed";
            case "file.receive":
            case "file.list": return "success";
            case "file.project":
            case "file.inspect": return "success";
            case "file.send": return "sent";
            case "file.exists": return "exists";
            case "file.delete": return "deleted";
            case "data.record": return "success";
            case "support.ticket_lookup": return "found";
            case "support.ticket_update": return "updated";
            case "support.handoff": return "sent";
            default: return outputs[0];
        }
    }

    public Node addSingleCondition(JSONObject conditionConfig, String trueText, String falseText) {
        Snapshot snapshot = new Snapshot(this);
        try {
            InsertionPoint point = resolveInsertionPoint();
            Node condition = addNode(id("condition"), "logic.condition",
                    copyConfig(conditionConfig), point.x, point.y);
            Node yes = addNode(id("yes"), "message.send_text", messageConfig(trueText),
                    point.x - 164f, point.y + 174f);
            Node no = addNode(id("no"), "message.send_text", messageConfig(falseText),
                    point.x + 164f, point.y + 174f);
            Node previous = attachAtInsertionPoint(point, condition, 348f);

            boolean inverted = conditionConfig.optBoolean("editor_negate", false);
            String passOutput = inverted ? "false" : "true";
            String failOutput = inverted ? "true" : "false";
            edges.add(new Edge(condition.id, passOutput, yes.id));
            edges.add(new Edge(condition.id, failOutput, no.id));
            connectNextOrEnd(yes, previous);
            connectNextOrEnd(no, null);

            setInsertionAfter(condition);
            GraphValidator.validate(this);
            return condition;
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }

    public Node addCondition() {
        JSONObject condition = conditionConfig("message_text", "eq", "سلام");
        return addSingleCondition(condition,
                "شرط برقرار است.", "شرط برقرار نیست.");
    }

    private JSONObject conditionConfig(String variable, String operator, String value) {
        JSONObject condition = new JSONObject();
        try {
            condition.put("variable", variable);
            condition.put("operator", operator);
            condition.put("value", value);
        } catch (Exception ignored) { }
        return condition;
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
        try {
            if (!"AND".equals(mode) && !"OR".equals(mode))
                throw new IllegalArgumentException("تنظیمات گروه شرط معتبر نیست.");
            if (conditions == null || conditions.size() < 2 || conditions.size() > 8)
                throw new IllegalArgumentException("تنظیمات گروه شرط معتبر نیست.");
            for (JSONObject condition : conditions) {
                if (condition == null)
                    throw new IllegalArgumentException("تنظیمات گروه شرط معتبر نیست.");
            }

            InsertionPoint point = resolveInsertionPoint();
            List<Node> conditionNodes = new ArrayList<>();
            for (int i = 0; i < conditions.size(); i++) {
                conditionNodes.add(addNode(id("condition"), "logic.condition",
                        copyConfig(conditions.get(i)), point.x, point.y + i * 166f));
            }

            float branchY = point.y + conditions.size() * 166f + 22f;
            Node yes = addNode(id("yes"), "message.send_text", messageConfig(trueText),
                    point.x - 164f, branchY);
            Node no = addNode(id("no"), "message.send_text", messageConfig(falseText),
                    point.x + 164f, branchY);
            float downstreamShift = branchY + 172f - point.y;
            Node previous = attachAtInsertionPoint(point, conditionNodes.get(0), downstreamShift);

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

            connectNextOrEnd(yes, previous);
            connectNextOrEnd(no, null);
            setInsertionAfter(conditionNodes.get(0));
            GraphValidator.validate(this);
            return conditionNodes.get(0);
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }

    private List<Edge> inboundTo(String nodeId) {
        List<Edge> result = new ArrayList<>();
        for (Edge edge : edges) if (edge.to.equals(nodeId)) result.add(edge);
        return result;
    }

    public void reconnect(String sourceId, String output, String targetId) {
        Node source = findNode(sourceId);
        Node target = findNode(targetId);
        if (source == null || target == null)
            throw new IllegalArgumentException("مبدأ یا مقصد اتصال پیدا نشد.");
        if (!supportsOutput(source.kind, output))
            throw new IllegalArgumentException("خروجی انتخاب‌شده معتبر نیست.");
        if ("trigger.message".equals(target.kind))
            throw new IllegalArgumentException("اتصال به بلوک شروع مجاز نیست.");

        Snapshot snapshot = new Snapshot(this);
        for (int i = edges.size() - 1; i >= 0; i--) {
            Edge edge = edges.get(i);
            if (edge.from.equals(sourceId) && edge.output.equals(output)) edges.remove(i);
        }
        edges.add(new Edge(sourceId, output, targetId));
        try {
            // Disconnected blocks remain in the editable project as drafts.
            // Only reachable blocks are validated for execution/export.
            GraphValidator.validate(this);
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }

    public boolean disconnectOutput(String sourceId, String output) {
        Node source = findNode(sourceId);
        if (source == null) throw new IllegalArgumentException("بلوک مبدأ پیدا نشد.");
        if (!supportsOutput(source.kind, output))
            throw new IllegalArgumentException("خروجی انتخاب‌شده معتبر نیست.");

        List<Edge> oldEdges = new ArrayList<>(edges);
        boolean removed = false;
        for (int i = edges.size() - 1; i >= 0; i--) {
            Edge edge = edges.get(i);
            if (edge.from.equals(sourceId) && edge.output.equals(output)) {
                edges.remove(i);
                removed = true;
            }
        }
        if (!removed) return false;
        try {
            GraphValidator.validate(this);
            return true;
        } catch (RuntimeException error) {
            edges.clear();
            edges.addAll(oldEdges);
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

    private Set<String> reachableNodeIds() {
        Set<String> reachable = new HashSet<>();
        ArrayDeque<String> pending = new ArrayDeque<>();
        pending.push(entryNodeId);
        while (!pending.isEmpty()) {
            String current = pending.pop();
            if (!reachable.add(current)) continue;
            for (Edge edge : edges) if (edge.from.equals(current)) pending.push(edge.to);
        }
        return reachable;
    }

    public Set<String> unreachableNodeIds() {
        Set<String> reachable = reachableNodeIds();
        Set<String> unreachable = new HashSet<>();
        for (Node node : nodes) {
            if (!reachable.contains(node.id)) unreachable.add(node.id);
        }
        return unreachable;
    }

    private InsertionPoint resolveInsertionPoint() {
        Node selected = insertionTargetId == null ? null : findNode(insertionTargetId);
        if (insertionTargetId != null && selected == null) {
            insertionTargetId = null;
            insertionOutputKey = null;
        }

        if (selected == null) {
            Set<String> reachable = reachableNodeIds();
            InsertionPoint candidate = null;
            for (Node node : nodes) {
                if (!"flow.end".equals(node.kind) || !reachable.contains(node.id)) continue;
                List<Edge> incoming = inboundTo(node.id);
                if (incoming.isEmpty()) continue;
                if (incoming.size() != 1) {
                    throw new IllegalStateException("برای افزودن بلوک، یک خروجی مشخص از گراف را انتخاب کن.");
                }
                if (candidate != null) {
                    throw new IllegalStateException("گراف چند مسیر پایانی دارد؛ محل دقیق درج بلوک را انتخاب کن.");
                }
                candidate = insertionPointFromEdge(incoming.get(0), node);
            }
            if (candidate == null)
                throw new IllegalStateException("برای افزودن بلوک، ابتدا یک بلوک یا خروجی مسیر را انتخاب کن.");
            return candidate;
        }

        if ("flow.end".equals(selected.kind)) {
            List<Edge> incoming = inboundTo(selected.id);
            if (incoming.size() != 1)
                throw new IllegalStateException("برای درج قبل از این پایان، ابتدا مسیر ورودی مشخصی انتخاب کن.");
            return insertionPointFromEdge(incoming.get(0), selected);
        }

        String output = insertionOutputKey;
        if (output == null) {
            String[] options = outputsFor(selected.kind);
            if (options.length != 1) {
                throw new IllegalStateException("برای این بلوک چند خروجی وجود دارد؛ روی خروجی دلخواه آن بزن.");
            }
            output = options[0];
        }
        if (!supportsOutput(selected.kind, output))
            throw new IllegalStateException("خروجی انتخاب‌شده برای درج بلوک معتبر نیست.");

        Edge previousEdge = null;
        for (Edge edge : edges) {
            if (edge.from.equals(selected.id) && edge.output.equals(output)) {
                previousEdge = edge;
                break;
            }
        }
        Node previous = previousEdge == null ? null : findNode(previousEdge.to);
        String[] options = outputsFor(selected.kind);
        int index = 0;
        for (int i = 0; i < options.length; i++) if (options[i].equals(output)) index = i;
        float fraction = options.length == 1 ? 0.5f
                : (options.length == 2 ? (index == 0 ? 0.30f : 0.70f)
                : 0.14f + index * (0.72f / (options.length - 1)));
        float x = previous != null ? previous.x : selected.x + 260f * fraction - 130f;
        return new InsertionPoint(selected.id, output,
                previous == null ? null : previous.id, x, selected.y + 174f);
    }

    private InsertionPoint insertionPointFromEdge(Edge edge, Node target) {
        Node source = findNode(edge.from);
        if (source == null || target == null)
            throw new IllegalStateException("اتصال انتخاب‌شده دیگر معتبر نیست.");
        return new InsertionPoint(source.id, edge.output, target.id,
                target.x, source.y + 174f);
    }

    private Node attachAtInsertionPoint(InsertionPoint point, Node inserted,
                                        float downstreamShift) {
        Node source = findNode(point.sourceId);
        if (source == null)
            throw new IllegalStateException("بلوک مبدأ درج دیگر وجود ندارد.");
        Node previous = point.previousTargetId == null
                ? null : findNode(point.previousTargetId);
        if (point.previousTargetId != null && previous == null)
            throw new IllegalStateException("بلوک بعدی مسیر درج دیگر وجود ندارد.");

        if (previous != null) {
            shiftDownstream(previous.id, source.id, downstreamShift);
        }
        for (int i = edges.size() - 1; i >= 0; i--) {
            Edge edge = edges.get(i);
            if (edge.from.equals(point.sourceId) && edge.output.equals(point.outputKey))
                edges.remove(i);
        }
        edges.add(new Edge(point.sourceId, point.outputKey, inserted.id));
        return previous;
    }

    private void shiftDownstream(String startId, String stopId, float distance) {
        if (distance <= 0f) return;
        ArrayDeque<String> pending = new ArrayDeque<>();
        Set<String> visited = new HashSet<>();
        pending.add(startId);
        while (!pending.isEmpty()) {
            String currentId = pending.removeFirst();
            if (currentId.equals(stopId) || !visited.add(currentId)) continue;
            Node current = findNode(currentId);
            if (current == null) continue;
            current.y += distance;

            // Do not walk through a loop header: its other branch is a separate layout region.
            if ("trigger.message".equals(current.kind)
                    || "flow.repeat".equals(current.kind)
                    || "flow.while".equals(current.kind)) continue;
            for (Edge edge : edges) {
                if (edge.from.equals(currentId)) pending.addLast(edge.to);
            }
        }
    }

    private void connectNextOrEnd(Node source, Node previous) {
        if (previous != null) {
            edges.add(new Edge(source.id, "next", previous.id));
        } else {
            Node end = addNode(id("end_insert"), "flow.end", new JSONObject(),
                    source.x, source.y + 174f);
            edges.add(new Edge(source.id, "next", end.id));
        }
    }

    private void setInsertionAfter(Node node) {
        insertionTargetId = node.id;
        insertionOutputKey = null;
    }

    public Node findNode(String id) {
        for (Node node : nodes) if (node.id.equals(id)) return node;
        return null;
    }

    private static JSONObject config(Object... pairs) {
        JSONObject value = new JSONObject();
        try {
            for (int i = 0; i + 1 < pairs.length; i += 2)
                value.put(String.valueOf(pairs[i]), pairs[i + 1]);
        } catch (Exception ignored) { }
        return value;
    }

    private static void connect(GraphDocument graph, String from, String output, String to) {
        graph.edges.add(new Edge(from, output, to));
    }

    public static GraphDocument createSupportBlueprint() {
        GraphDocument graph = new GraphDocument();
        graph.nodes.clear();
        graph.edges.clear();

        graph.addNode("trigger_message", "trigger.message", new JSONObject(), 520, 30);

        graph.addNode("menu_input", "input.capture", config(
                "variable", "support_menu",
                "prompt", "سلام! به مرکز پشتیبانی خوش آمدی.\n\n1) ثبت درخواست جدید\n2) پیگیری درخواست قبلی\n3) ارتباط با پشتیبان انسانی\n\nفقط شماره گزینه را بفرست.",
                "ttl_seconds", 2592000,
                "input_type", "choice",
                "choices", new org.json.JSONArray().put("1").put("2").put("3"),
                "min_length", 1, "max_length", 1,
                "invalid_message", "لطفاً فقط یکی از گزینه‌های ۱، ۲ یا ۳ را انتخاب کن."
        ), 520, 200);

        graph.addNode("condition_new", "logic.condition",
                config("variable", "support_menu", "operator", "eq", "value", "1"), 520, 390);
        graph.addNode("condition_followup", "logic.condition",
                config("variable", "support_menu", "operator", "eq", "value", "2"), 520, 570);
        graph.addNode("condition_human", "logic.condition",
                config("variable", "support_menu", "operator", "eq", "value", "3"), 520, 750);

        graph.addNode("subject_input", "input.capture", config(
                "variable", "ticket_subject",
                "prompt", "موضوع درخواست را در یک جمله بنویس.",
                "ttl_seconds", 2592000, "input_type", "text",
                "min_length", 3, "max_length", 160,
                "invalid_message", "موضوع باید بین ۳ تا ۱۶۰ نویسه باشد."
        ), 90, 970);
        graph.addNode("description_input", "input.capture", config(
                "variable", "ticket_description",
                "prompt", "حالا مشکل را با جزئیات توضیح بده.",
                "ttl_seconds", 2592000, "input_type", "text",
                "min_length", 5, "max_length", 3000,
                "invalid_message", "شرح درخواست باید بین ۵ تا ۳۰۰۰ نویسه باشد."
        ), 90, 1160);
        graph.addNode("ticket_create", "support.ticket_create", config(
                "subject_variable", "ticket_subject",
                "description_variable", "ticket_description",
                "category", "general"
        ), 90, 1350);
        graph.addNode("ticket_created_reply", "message.send_text", config(
                "text", "درخواستت با موفقیت ثبت شد.\nشناسه پیگیری: {{ticket_id}}\nوضعیت: {{ticket_status_label}}\nاین شناسه را برای پیگیری نگه دار."
        ), 90, 1530);
        graph.addNode("ticket_created_end", "flow.end", new JSONObject(), 90, 1700);

        graph.addNode("ticket_id_input", "input.capture", config(
                "variable", "ticket_id_query",
                "prompt", "شناسه پیگیری درخواست را بفرست. نمونه: NX-12AB34CD56",
                "ttl_seconds", 2592000, "input_type", "text",
                "min_length", 5, "max_length", 32,
                "invalid_message", "شناسه پیگیری معتبر نیست؛ دوباره آن را بررسی کن."
        ), 520, 970);
        graph.addNode("ticket_lookup", "support.ticket_lookup",
                config("ticket_id_variable", "ticket_id_query"), 520, 1160);
        graph.addNode("ticket_found_reply", "message.send_text", config(
                "text", "درخواست پیدا شد.\nشناسه: {{ticket_id}}\nموضوع: {{ticket_subject}}\nدسته‌بندی: {{ticket_category}}\nوضعیت: {{ticket_status_label}}\nثبت: {{ticket_created_at}}\nتاریخچه: {{ticket_history}}"
        ), 350, 1360);
        graph.addNode("ticket_found_end", "flow.end", new JSONObject(), 350, 1550);
        graph.addNode("ticket_missing_reply", "message.send_text", config(
                "text", "درخواستی با این شناسه در گفتگوهای شما پیدا نشد. شناسه را بررسی کن یا درخواست جدید ثبت کن."
        ), 700, 1360);
        graph.addNode("ticket_missing_end", "flow.end", new JSONObject(), 700, 1550);

        graph.addNode("contact_input", "input.capture", config(
                "variable", "contact_message",
                "prompt", "پیامت برای پشتیبان انسانی را بنویس.",
                "ttl_seconds", 2592000, "input_type", "text",
                "min_length", 5, "max_length", 2000,
                "invalid_message", "پیام باید بین ۵ تا ۲۰۰۰ نویسه باشد."
        ), 950, 970);
        graph.addNode("contact_ticket_create", "support.ticket_create", config(
                "subject_variable", "contact_subject",
                "subject", "ارتباط با پشتیبانی",
                "description_variable", "contact_message",
                "category", "human_support"
        ), 950, 1160);
        graph.addNode("operator_handoff", "support.handoff",
                config("operator_chat_id", "", "operator_sender_id", ""), 950, 1350);
        graph.addNode("handoff_reply", "message.send_text", config(
                "text", "درخواست ارتباط با پشتیبان ثبت شد. شناسه پیگیری: {{ticket_id}}\nبه‌زودی بررسی می‌شود."
        ), 800, 1540);
        graph.addNode("handoff_end", "flow.end", new JSONObject(), 800, 1730);
        graph.addNode("handoff_unconfigured_reply", "message.send_text", config(
                "text", "درخواستت ثبت شد، اما مقصد اپراتور هنوز در تنظیمات این بلوک تعیین نشده است. شناسه پیگیری: {{ticket_id}}"
        ), 1110, 1540);
        graph.addNode("handoff_unconfigured_end", "flow.end", new JSONObject(), 1110, 1730);

        graph.addNode("menu_error_reply", "message.send_text", config(
                "text", "گزینه انتخاب‌شده معتبر نیست. برای شروع دوباره یک پیام بفرست و یکی از گزینه‌های ۱، ۲ یا ۳ را انتخاب کن."
        ), 520, 950);
        graph.addNode("menu_error_end", "flow.end", new JSONObject(), 520, 1130);

        String[] branchNodes = {
                "menu_wait_end", "menu_invalid_end", "subject_wait_end", "subject_invalid_end",
                "description_wait_end", "description_invalid_end", "ticket_id_wait_end",
                "ticket_id_invalid_end", "contact_wait_end", "contact_invalid_end"
        };
        float[] branchX = {1280, 1440, 10, 170, 10, 170, 520, 680, 950, 1110};
        float[] branchY = {390, 390, 970, 970, 1160, 1160, 970, 970, 970, 970};
        for (int i = 0; i < branchNodes.length; i++)
            graph.addNode(branchNodes[i], "flow.end", new JSONObject(), branchX[i], branchY[i]);

        connect(graph, "trigger_message", "next", "menu_input");
        connect(graph, "menu_input", "captured", "condition_new");
        connect(graph, "menu_input", "waiting", "menu_wait_end");
        connect(graph, "menu_input", "invalid", "menu_invalid_end");
        connect(graph, "condition_new", "true", "subject_input");
        connect(graph, "condition_new", "false", "condition_followup");
        connect(graph, "condition_followup", "true", "ticket_id_input");
        connect(graph, "condition_followup", "false", "condition_human");
        connect(graph, "condition_human", "true", "contact_input");
        connect(graph, "condition_human", "false", "menu_error_reply");
        connect(graph, "menu_error_reply", "next", "menu_error_end");

        connect(graph, "subject_input", "captured", "description_input");
        connect(graph, "subject_input", "waiting", "subject_wait_end");
        connect(graph, "subject_input", "invalid", "subject_invalid_end");
        connect(graph, "description_input", "captured", "ticket_create");
        connect(graph, "description_input", "waiting", "description_wait_end");
        connect(graph, "description_input", "invalid", "description_invalid_end");
        connect(graph, "ticket_create", "next", "ticket_created_reply");
        connect(graph, "ticket_created_reply", "next", "ticket_created_end");

        connect(graph, "ticket_id_input", "captured", "ticket_lookup");
        connect(graph, "ticket_id_input", "waiting", "ticket_id_wait_end");
        connect(graph, "ticket_id_input", "invalid", "ticket_id_invalid_end");
        connect(graph, "ticket_lookup", "found", "ticket_found_reply");
        connect(graph, "ticket_lookup", "not_found", "ticket_missing_reply");
        connect(graph, "ticket_found_reply", "next", "ticket_found_end");
        connect(graph, "ticket_missing_reply", "next", "ticket_missing_end");

        connect(graph, "contact_input", "captured", "contact_ticket_create");
        connect(graph, "contact_input", "waiting", "contact_wait_end");
        connect(graph, "contact_input", "invalid", "contact_invalid_end");
        connect(graph, "contact_ticket_create", "next", "operator_handoff");
        connect(graph, "operator_handoff", "sent", "handoff_reply");
        connect(graph, "operator_handoff", "unconfigured", "handoff_unconfigured_reply");
        connect(graph, "handoff_reply", "next", "handoff_end");
        connect(graph, "handoff_unconfigured_reply", "next", "handoff_unconfigured_end");

        GraphValidator.validate(graph);
        return graph;
    }

    public static GraphDocument fromProjectJson(JSONObject root) throws Exception {
        if (!"NEXORA".equals(root.optString("format"))
                || root.optInt("schemaVersion", -1) != 1
                || (root.optInt("engineContractVersion", -1) != 2
                && root.optInt("engineContractVersion", -1) != 3
                && root.optInt("engineContractVersion", -1) != 4
                && root.optInt("engineContractVersion", -1) != 5
                && root.optInt("engineContractVersion", -1) != 6)) {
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
        graph.loadProjectFiles(root.optJSONArray("projectFiles"));
        GraphValidator.validate(graph);
        return graph;
    }

    public JSONObject toProjectJson() throws Exception {
        return serializeJson(false);
    }

    public JSONObject toPackageJson() throws Exception {
        return serializeJson(true);
    }

    private JSONObject serializeJson(boolean executableOnly) throws Exception {
        Set<String> included = executableOnly ? reachableNodeIds() : null;
        JSONObject root = new JSONObject();
        root.put("format", "NEXORA");
        root.put("schemaVersion", 1);
        root.put("engineContractVersion", 6);
        root.put("entryNodeId", entryNodeId);

        JSONArray nodeArray = new JSONArray();
        JSONArray layoutArray = new JSONArray();
        for (Node node : nodes) {
            if (executableOnly && !included.contains(node.id)) continue;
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
            if (executableOnly && (!included.contains(edge.from) || !included.contains(edge.to))) continue;
            JSONObject item = new JSONObject();
            item.put("from", edge.from);
            item.put("output", edge.output);
            item.put("to", edge.to);
            edgeArray.put(item);
        }

        root.put("nodes", nodeArray);
        root.put("edges", edgeArray);
        root.put("layout", layoutArray);
        root.put("projectFiles", new JSONArray(projectFiles.toString()));
        return root;
    }
}