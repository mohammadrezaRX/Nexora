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
            graph.insertionTargetId = insertionTargetId;
            graph.insertionOutputKey = insertionOutputKey;
            for (Map.Entry<Node, float[]> item : positions.entrySet()) {
                item.getKey().x = item.getValue()[0];
                item.getKey().y = item.getValue()[1];
            }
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
            case "group.slow_mode": return new String[] {"allowed", "limited"};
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
            case "data.store": return new String[] {"success", "not_found"};
            case "template.customization":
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

    private String continuationOutput(String kind) {
        switch (kind) {
            case "flow.repeat":
            case "flow.while": return "done";
            case "flow.once": return "proceed";
            case "logic.condition":
            case "flow.end": return null;
            default:
                String[] outputs = outputsFor(kind);
                return outputs.length == 0 ? null : outputs[0];
        }
    }

    private String defaultInsertionOutput(Node node) {
        if (node == null) return null;
        // Selecting a node means "continue its primary path". If that output is
        // already connected, insertion splits the existing edge instead of failing.
        String preferred = continuationOutput(node.kind);
        if (preferred != null && supportsOutput(node.kind, preferred)) return preferred;
        for (String output : outputsFor(node.kind)) {
            boolean occupied = false;
            for (Edge edge : edges) {
                if (edge.from.equals(node.id) && edge.output.equals(output)) {
                    occupied = true;
                    break;
                }
            }
            if (!occupied) return output;
        }
        return null;
    }

    public GraphDocument() {
        Node trigger = addNode(entryNodeId, "trigger.message", new JSONObject(), 48, 48);
        insertionTargetId = trigger.id;
    }

    private Node addNode(String id, String kind, JSONObject config, float x, float y) {
        Node node = new Node(id, kind, config, x, y);
        nodes.add(node);
        return node;
    }

    /** Adds a developer-only container holding an isolated customization graph. */
    public Node addTemplateCustomizationNode(JSONObject innerGraph) {
        for (Node node : nodes) {
            if ("template.customization".equals(node.kind))
                throw new IllegalStateException("هر ربات فقط یک محفظهٔ شخصی‌سازی می‌تواند داشته باشد.");
        }
        JSONObject config = new JSONObject();
        try { config.put("graph", new JSONObject(innerGraph.toString())); }
        catch (Exception error) { throw new IllegalArgumentException("گراف داخلی شخصی‌سازی معتبر نیست."); }
        float[] position = nextFreePosition();
        Node declaration = addNode(id("template"), "template.customization",
                config, position[0] + 260f, position[1]);
        GraphValidator.validate(this);
        return declaration;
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

    private boolean isInsideLoopBody(String candidateId) {
        for (Node loop : nodes) {
            if (!"flow.repeat".equals(loop.kind) && !"flow.while".equals(loop.kind)) continue;
            ArrayDeque<String> pending = new ArrayDeque<>();
            Set<String> visited = new HashSet<>();
            for (Edge edge : edges)
                if (edge.from.equals(loop.id) && "body".equals(edge.output)) pending.push(edge.to);
            while (!pending.isEmpty()) {
                String current = pending.pop();
                if (current.equals(loop.id) || !visited.add(current)) continue;
                if (current.equals(candidateId)) return true;
                for (Edge edge : edges)
                    if (edge.from.equals(current)) pending.push(edge.to);
            }
        }
        return false;
    }

    public Node addEndAtCursor() {
        Snapshot snapshot = new Snapshot(this);
        try {
            Node source = insertionTargetId == null ? null : findNode(insertionTargetId);
            if (source == null) {
                float[] position = nextFreePosition();
                Node detached = addNode(id("end"), "flow.end",
                        config("editor_explicit", true), position[0], position[1]);
                insertionTargetId = detached.id;
                insertionOutputKey = null;
                GraphValidator.validate(this);
                return detached;
            }
            if ("flow.end".equals(source.kind))
                throw new IllegalStateException("این مسیر از قبل پایان دارد.");
            String output = insertionOutputKey == null
                    ? defaultInsertionOutput(source) : insertionOutputKey;
            if (output == null || !supportsOutput(source.kind, output))
                throw new IllegalStateException("برای قراردادن پایان، یک خروجی آزاد انتخاب کن.");
            if ((("flow.repeat".equals(source.kind) || "flow.while".equals(source.kind))
                    && "body".equals(output)) || isInsideLoopBody(source.id))
                throw new IllegalStateException("داخل بدنهٔ حلقه پایان قرار نده؛ آخرین بلوک بدنه را به ورودی حلقه وصل کن و پایان را در مسیر خروج بگذار.");
            for (int i = edges.size() - 1; i >= 0; i--) {
                Edge edge = edges.get(i);
                if (edge.from.equals(source.id) && edge.output.equals(output)) {
                    Node existingTarget = findNode(edge.to);
                    if (existingTarget != null && "flow.end".equals(existingTarget.kind)) {
                        insertionTargetId = existingTarget.id;
                        insertionOutputKey = null;
                        return existingTarget;
                    }
                    edges.remove(i);
                }
            }
            Node end = addNode(id("end"), "flow.end",
                    config("editor_explicit", true), source.x, source.y + 174f);
            edges.add(new Edge(source.id, output, end.id));
            GraphValidator.validate(this);
            insertionTargetId = end.id;
            insertionOutputKey = null;
            return end;
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }

    private Node addActionInternal(String kind, JSONObject config) {
        if ("trigger.message".equals(kind) || "logic.condition".equals(kind)
                || "input.capture".equals(kind) || "support.ticket_lookup".equals(kind)
                || "support.ticket_update".equals(kind) || "support.handoff".equals(kind)
                || "flow.end".equals(kind)) {
            throw new IllegalArgumentException("این نوع بلوک را نمی‌توان به‌صورت عادی اضافه کرد.");
        }
        Node insertedAtCursor = insertActionAtCursor(kind, config);
        if (insertedAtCursor != null) return insertedAtCursor;

        float[] position = nextFreePosition();
        Node detached = addNode(id("node"), kind, copyConfig(config), position[0], position[1]);
        GraphValidator.validate(this);
        insertionTargetId = detached.id;
        insertionOutputKey = null;
        return detached;
    }

    private void shiftDownstreamLayout(String rootId, String protectedNodeId, float deltaY) {
        if (rootId == null || rootId.equals(protectedNodeId)) return;
        ArrayDeque<String> pending = new ArrayDeque<>();
        Set<String> visited = new HashSet<>();
        pending.add(rootId);
        while (!pending.isEmpty()) {
            String currentId = pending.removeFirst();
            if (currentId.equals(protectedNodeId) || !visited.add(currentId)) continue;
            Node current = findNode(currentId);
            if (current == null) continue;
            current.y += deltaY;
            for (Edge edge : edges) {
                if (edge.from.equals(currentId) && !edge.to.equals(protectedNodeId)) {
                    pending.addLast(edge.to);
                }
            }
        }
    }

    /**
     * An explicit end node may be reached by several independent branches.
     * Inserting before it without choosing one incoming edge would silently
     * merge those routes, changing the bot's behavior.
     */
    private List<Edge> requireSingleIncomingEnd(Node end) {
        List<Edge> incoming = inboundTo(end.id);
        if (incoming.isEmpty())
            throw new IllegalStateException("این پایان هنوز به مسیری وصل نیست.");
        if (incoming.size() != 1)
            throw new IllegalStateException("این پایان چند ورودی دارد؛ برای جلوگیری از ادغام ناخواستهٔ شاخه‌ها، اتصال دقیق موردنظر را انتخاب کن و بلوک را روی همان اتصال درج کن.");
        return incoming;
    }

    private Node insertActionAtCursor(String kind, JSONObject config) {
        if (insertionTargetId == null) return null;
        Node source = findNode(insertionTargetId);
        if (source == null) {
            insertionTargetId = null;
            insertionOutputKey = null;
            return null;
        }

        if ("flow.end".equals(source.kind)) {
            List<Edge> incoming = requireSingleIncomingEnd(source);
            if (incoming.isEmpty())
                throw new IllegalStateException("این پایان هنوز به مسیری وصل نیست.");
            float insertY = source.y;
            source.y += 174f;
            Node action = addNode(id("node"), kind, copyConfig(config), source.x, insertY);
            for (Edge edge : incoming) {
                edges.remove(edge);
                edges.add(new Edge(edge.from, edge.output, action.id));
            }
            edges.add(new Edge(action.id, "next", source.id));
            GraphValidator.validate(this);
            insertionTargetId = action.id;
            insertionOutputKey = null;
            return action;
        }

        String output = insertionOutputKey;
        if (output == null) output = defaultInsertionOutput(source);
        if (output == null)
            throw new IllegalStateException("این بلوک خروجی آزاد ندارد؛ یک خروجی دیگر انتخاب کن یا بلوک را در محل دیگری درج کن.");
        if (!supportsOutput(source.kind, output))
            throw new IllegalStateException("خروجی انتخاب‌شده برای این بلوک معتبر نیست.");

        Edge previous = null;
        for (Edge edge : edges) {
            if (edge.from.equals(source.id) && edge.output.equals(output)) {
                previous = edge;
                break;
            }
        }
        Node downstream = previous == null ? null : findNode(previous.to);
        if (previous != null && downstream == null)
            throw new IllegalStateException("مقصد اتصال انتخاب‌شده پیدا نشد.");
        if (previous != null) {
            shiftDownstreamLayout(downstream.id, source.id, 174f);
            edges.remove(previous);
        }

        Node action = addNode(id("node"), kind, copyConfig(config),
                source.x, source.y + 174f);
        edges.add(new Edge(source.id, output, action.id));
        if (downstream != null) edges.add(new Edge(action.id, "next", downstream.id));

        GraphValidator.validate(this);
        insertionTargetId = action.id;
        insertionOutputKey = null;
        return action;
    }

    private Node insertBranchAtCursor(String kind, JSONObject config, String[] outputKeys) {
        if (insertionTargetId == null) return null;
        Node source = findNode(insertionTargetId);
        if (source == null) {
            insertionTargetId = null;
            insertionOutputKey = null;
            return null;
        }

        Edge previous = null;
        Node downstream = null;
        String sourceOutput;
        if ("flow.end".equals(source.kind)) {
            List<Edge> incoming = requireSingleIncomingEnd(source);
            if (incoming.isEmpty())
                throw new IllegalStateException("این پایان هنوز به مسیری وصل نیست.");
            float insertY = source.y;
            source.y += 174f;
            Node branch = addNode(id("branch"), kind, copyConfig(config), source.x, insertY);
            for (Edge edge : incoming) {
                edges.remove(edge);
                edges.add(new Edge(edge.from, edge.output, branch.id));
            }
            String continuation = continuationOutput(kind);
            if (continuation != null)
                edges.add(new Edge(branch.id, continuation, source.id));
            GraphValidator.validate(this);
            insertionTargetId = branch.id;
            insertionOutputKey = null;
            return branch;
        }

        sourceOutput = insertionOutputKey;
        if (sourceOutput == null) sourceOutput = defaultInsertionOutput(source);
        if (sourceOutput == null)
            throw new IllegalStateException("این بلوک خروجی آزادی ندارد؛ یک اتصال یا خروجی دیگر انتخاب کن.");
        if (!supportsOutput(source.kind, sourceOutput))
            throw new IllegalStateException("خروجی انتخاب‌شده برای این بلوک معتبر نیست.");

        for (Edge edge : edges) {
            if (edge.from.equals(source.id) && edge.output.equals(sourceOutput)) {
                previous = edge;
                break;
            }
        }
        downstream = previous == null ? null : findNode(previous.to);
        if (previous != null && downstream == null)
            throw new IllegalStateException("مقصد اتصال انتخاب‌شده پیدا نشد.");
        if (previous != null) {
            shiftDownstreamLayout(downstream.id, source.id, 174f);
            edges.remove(previous);
        }

        Node branch = addNode(id("branch"), kind, copyConfig(config),
                source.x, source.y + 174f);
        edges.add(new Edge(source.id, sourceOutput, branch.id));
        String continuation = continuationOutput(kind);
        if (downstream != null && continuation != null)
            edges.add(new Edge(branch.id, continuation, downstream.id));

        GraphValidator.validate(this);
        insertionTargetId = branch.id;
        insertionOutputKey = null;
        return branch;
    }

    public Node addBranchAction(String kind, JSONObject config, String[] outputKeys) {
        if (kind == null || config == null || outputKeys == null || outputKeys.length < 2)
            throw new IllegalArgumentException("تنظیمات بلوک شاخه‌ای معتبر نیست.");
        String[] expected;
        switch (kind) {
            case "logic.condition": expected = new String[] {"true", "false"}; break;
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
            case "data.store": expected = new String[] {"success", "not_found"}; break;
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

        if (insertionTargetId != null) {
            Snapshot cursorSnapshot = new Snapshot(this);
            try {
                Node insertedAtCursor = insertBranchAtCursor(kind, config, expected);
                if (insertedAtCursor != null) return insertedAtCursor;
            } catch (RuntimeException error) {
                cursorSnapshot.restore(this);
                throw error;
            }
        }

        Snapshot snapshot = new Snapshot(this);
        try {
            float[] position = nextFreePosition();
            Node detached = addNode(id("branch"), kind, copyConfig(config), position[0], position[1]);
            GraphValidator.validate(this);
            insertionTargetId = detached.id;
            insertionOutputKey = null;
            return detached;
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }


    private Node insertConditionAtCursor(JSONObject conditionConfig, String trueText, String falseText) {
        if (insertionTargetId == null) return null;
        Node source = findNode(insertionTargetId);
        if (source == null) {
            insertionTargetId = null;
            insertionOutputKey = null;
            return null;
        }

        Node downstream;
        String sourceOutput = null;
        float conditionX = source.x;
        float conditionY;
        if ("flow.end".equals(source.kind)) {
            List<Edge> incoming = requireSingleIncomingEnd(source);
            if (incoming.isEmpty()) {
                throw new IllegalStateException("برای افزودن شرط، ابتدا یک مسیر متصل را انتخاب کن.");
            }
            conditionY = source.y;
            source.y += 174f;
            downstream = source;
            GraphDocument.Node condition = addNode(id("condition"), "logic.condition",
                    copyConfig(conditionConfig), conditionX, conditionY);
            for (Edge edge : incoming) {
                edges.remove(edge);
                edges.add(new Edge(edge.from, edge.output, condition.id));
            }
            return finishInsertedCondition(condition, downstream, trueText, falseText, conditionConfig);
        }

        sourceOutput = insertionOutputKey;
        if (sourceOutput == null) sourceOutput = defaultInsertionOutput(source);
        if (sourceOutput == null)
            throw new IllegalStateException("این بلوک خروجی آزادی ندارد؛ یک خروجی دیگر انتخاب کن.");
        if (!supportsOutput(source.kind, sourceOutput)) {
            throw new IllegalStateException("خروجی انتخاب‌شده برای شرط معتبر نیست.");
        }

        Edge previous = null;
        for (Edge edge : edges) {
            if (edge.from.equals(source.id) && edge.output.equals(sourceOutput)) {
                previous = edge;
                break;
            }
        }
        downstream = previous == null ? null : findNode(previous.to);
        if (previous != null && downstream == null) {
            throw new IllegalStateException("مقصد اتصال انتخاب‌شده پیدا نشد.");
        }
        if (previous != null) {
            shiftDownstreamLayout(downstream.id, source.id, 174f);
            edges.remove(previous);
        }

        conditionY = source.y + 174f;
        GraphDocument.Node condition = addNode(id("condition"), "logic.condition",
                copyConfig(conditionConfig), conditionX, conditionY);
        edges.add(new Edge(source.id, sourceOutput, condition.id));
        return finishInsertedCondition(condition, downstream, trueText, falseText, conditionConfig);
    }

    private Node finishInsertedCondition(
            Node condition, Node downstream, String trueText, String falseText,
            JSONObject conditionConfig) {
        Node yes = addNode(id("yes"), "message.send_text",
                messageConfig(trueText), condition.x - 164f, condition.y + 174f);
        Node no = addNode(id("no"), "message.send_text",
                messageConfig(falseText), condition.x + 164f, condition.y + 174f);

        boolean inverted = conditionConfig.optBoolean("editor_negate", false);
        edges.add(new Edge(condition.id, inverted ? "false" : "true", yes.id));
        edges.add(new Edge(condition.id, inverted ? "true" : "false", no.id));
        if (downstream != null) edges.add(new Edge(yes.id, "next", downstream.id));

        GraphValidator.validate(this);
        insertionTargetId = condition.id;
        insertionOutputKey = null;
        return condition;
    }

    public Node addSingleCondition(JSONObject conditionConfig, String trueText, String falseText) {
        Snapshot snapshot = new Snapshot(this);
        try { return addSingleConditionInternal(conditionConfig, trueText, falseText); }
        catch (RuntimeException error) { snapshot.restore(this); throw error; }
    }

    private Node addSingleConditionInternal(JSONObject conditionConfig, String trueText, String falseText) {
        Node insertedAtCursor = insertConditionAtCursor(conditionConfig, trueText, falseText);
        if (insertedAtCursor != null) return insertedAtCursor;

        float[] position = nextFreePosition();
        Node condition = addNode(id("condition"), "logic.condition",
                copyConfig(conditionConfig), position[0], position[1]);
        Node yes = addNode(id("yes"), "message.send_text", messageConfig(trueText),
                position[0] - 164f, position[1] + 174f);
        Node no = addNode(id("no"), "message.send_text", messageConfig(falseText),
                position[0] + 164f, position[1] + 174f);
        boolean inverted = conditionConfig.optBoolean("editor_negate", false);
        edges.add(new Edge(condition.id, inverted ? "false" : "true", yes.id));
        edges.add(new Edge(condition.id, inverted ? "true" : "false", no.id));
        GraphValidator.validate(this);
        insertionTargetId = condition.id;
        insertionOutputKey = null;
        return condition;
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


    private Node insertConditionGroupAtCursor(
            String mode, List<JSONObject> conditions, String trueText, String falseText) {
        if (insertionTargetId == null) return null;
        Node source = findNode(insertionTargetId);
        if (source == null) {
            insertionTargetId = null;
            insertionOutputKey = null;
            return null;
        }

        Node downstream;
        String sourceOutput = null;
        float conditionX = source.x;
        float conditionY;
        float branchY;
        float downstreamShift = conditions.size() * 166f + 22f;

        if ("flow.end".equals(source.kind)) {
            List<Edge> incoming = requireSingleIncomingEnd(source);
            if (incoming.isEmpty()) {
                throw new IllegalStateException("برای افزودن گروه شرط، ابتدا یک مسیر متصل را انتخاب کن.");
            }
            conditionY = source.y;
            branchY = conditionY + conditions.size() * 166f + 22f;
            source.y = branchY;
            downstream = source;
        } else {
            sourceOutput = insertionOutputKey;
            if (sourceOutput == null) sourceOutput = defaultInsertionOutput(source);
            if (sourceOutput == null)
                throw new IllegalStateException("این بلوک خروجی آزادی ندارد؛ یک خروجی دیگر انتخاب کن.");
            if (!supportsOutput(source.kind, sourceOutput)) {
                throw new IllegalStateException("خروجی انتخاب‌شده برای گروه شرط معتبر نیست.");
            }

            Edge previous = null;
            for (Edge edge : edges) {
                if (edge.from.equals(source.id) && edge.output.equals(sourceOutput)) {
                    previous = edge;
                    break;
                }
            }
            downstream = previous == null ? null : findNode(previous.to);
            if (previous != null && downstream == null) {
                throw new IllegalStateException("مقصد اتصال انتخاب‌شده پیدا نشد.");
            }
            if (previous != null) {
                shiftDownstreamLayout(downstream.id, source.id, downstreamShift);
                edges.remove(previous);
            }
            conditionY = source.y + 174f;
            branchY = conditionY + conditions.size() * 166f + 22f;
        }

        List<Node> conditionNodes = new ArrayList<>();
        for (int i = 0; i < conditions.size(); i++) {
            Node condition = addNode(id("condition"), "logic.condition",
                    copyConfig(conditions.get(i)), conditionX, conditionY + i * 166f);
            conditionNodes.add(condition);
        }

        if ("flow.end".equals(source.kind)) {
            for (Edge edge : inboundTo(source.id)) {
                edges.remove(edge);
                edges.add(new Edge(edge.from, edge.output, conditionNodes.get(0).id));
            }
        } else {
            edges.add(new Edge(source.id, sourceOutput, conditionNodes.get(0).id));
        }

        Node yes = addNode(id("yes"), "message.send_text",
                messageConfig(trueText), conditionX - 164f, branchY);
        Node no = addNode(id("no"), "message.send_text",
                messageConfig(falseText), conditionX + 164f, branchY);
        // Both result paths remain open for the user to extend or connect.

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

        if (downstream != null) edges.add(new Edge(yes.id, "next", downstream.id));

        GraphValidator.validate(this);
        insertionTargetId = conditionNodes.get(0).id;
        insertionOutputKey = null;
        return conditionNodes.get(0);
    }

    private Node addConditionGroupInternal(String mode, List<JSONObject> conditions,
                                           String trueText, String falseText) {
        if (!"AND".equals(mode) && !"OR".equals(mode))
            throw new IllegalArgumentException("تنظیمات گروه شرط معتبر نیست.");
        if (conditions == null || conditions.size() < 2 || conditions.size() > 8)
            throw new IllegalArgumentException("تنظیمات گروه شرط معتبر نیست.");
        for (JSONObject condition : conditions)
            if (condition == null) throw new IllegalArgumentException("تنظیمات گروه شرط معتبر نیست.");

        Node insertedAtCursor = insertConditionGroupAtCursor(mode, conditions, trueText, falseText);
        if (insertedAtCursor != null) return insertedAtCursor;

        float[] position = nextFreePosition();
        List<Node> conditionNodes = new ArrayList<>();
        for (int i = 0; i < conditions.size(); i++) {
            conditionNodes.add(addNode(id("condition"), "logic.condition",
                    copyConfig(conditions.get(i)), position[0], position[1] + i * 166f));
        }
        float branchY = position[1] + conditions.size() * 166f + 22f;
        Node yes = addNode(id("yes"), "message.send_text",
                messageConfig(trueText), position[0] - 164f, branchY);
        Node no = addNode(id("no"), "message.send_text",
                messageConfig(falseText), position[0] + 164f, branchY);

        for (int i = 0; i < conditionNodes.size(); i++) {
            Node condition = conditionNodes.get(i);
            boolean inverted = conditions.get(i).optBoolean("editor_negate", false);
            String passOutput = inverted ? "false" : "true";
            String failOutput = inverted ? "true" : "false";
            Node next = i + 1 < conditionNodes.size() ? conditionNodes.get(i + 1) : null;
            if ("AND".equals(mode)) {
                edges.add(new Edge(condition.id, passOutput, next == null ? yes.id : next.id));
                edges.add(new Edge(condition.id, failOutput, no.id));
            } else {
                edges.add(new Edge(condition.id, passOutput, yes.id));
                edges.add(new Edge(condition.id, failOutput, next == null ? no.id : next.id));
            }
        }
        GraphValidator.validate(this);
        insertionTargetId = conditionNodes.get(0).id;
        insertionOutputKey = null;
        return conditionNodes.get(0);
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
        if ("flow.end".equals(target.kind)
                && ((("flow.repeat".equals(source.kind) || "flow.while".equals(source.kind))
                && "body".equals(output)) || isInsideLoopBody(source.id)))
            throw new IllegalArgumentException("بدنهٔ حلقه پایان ندارد؛ مسیر بدنه را به ورودی حلقه برگردان و پایان را در خروجی حلقه قرار بده.");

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
        if (nodeId.equals(entryNodeId) || "trigger.message".equals(node.kind))
            throw new IllegalArgumentException("بلوک شروع ربات قابل حذف نیست.");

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

        // A deleted linear action can preserve its continuation. Branches without a
        // single unambiguous continuation intentionally leave their incoming ports open.
        Edge continuation = null;
        String preferred = continuationOutput(node.kind);
        if (preferred != null) {
            for (Edge edge : outbound)
                if (preferred.equals(edge.output)) { continuation = edge; break; }
        }
        if (continuation == null && outbound.size() == 1
                && outputsFor(node.kind).length <= 1
                && !"logic.condition".equals(node.kind)) continuation = outbound.get(0);
        if (continuation != null) {
            for (Edge incoming : inbound)
                edges.add(new Edge(incoming.from, incoming.output, continuation.to));
        }

        try {
            GraphValidator.validateStructure(this);
        } catch (RuntimeException error) {
            nodes.clear();
            nodes.addAll(oldNodes);
            edges.clear();
            edges.addAll(oldEdges);
            throw new IllegalStateException("حذف این بلوک ساختار مسیرها را نامعتبر می‌کند؛ تغییری اعمال نشد.");
        }
        if (nodeId.equals(insertionTargetId) || findNode(insertionTargetId) == null)
            selectDefaultInsertionTarget();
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
            // Developer customization containers are declarations stored in NXB,
            // not executable nodes in the main message flow.
            if (!reachable.contains(node.id) && !"template.customization".equals(node.kind))
                unreachable.add(node.id);
        }
        return unreachable;
    }

    public Node duplicateNode(String nodeId) {
        Node source = findNode(nodeId);
        if (source == null) throw new IllegalArgumentException("بلوک پیدا نشد.");
        if ("trigger.message".equals(source.kind))
            throw new IllegalArgumentException("بلوک شروع ربات قابل تکثیر نیست.");

        Snapshot snapshot = new Snapshot(this);
        try {
            Node duplicate = addNode(id("copy"), source.kind, copyConfig(source.config),
                    source.x + 300f, source.y + 40f);
            GraphValidator.validate(this);
            insertionTargetId = duplicate.id;
            insertionOutputKey = null;
            return duplicate;
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }

    private List<Node> requireLayoutSelection(List<String> nodeIds, int minimum) {
        List<Node> selectedNodes = new ArrayList<>();
        Set<String> unique = new HashSet<>();
        if (nodeIds != null) {
            for (String nodeId : nodeIds) {
                if (nodeId == null || !unique.add(nodeId)) continue;
                Node node = findNode(nodeId);
                if (node != null) selectedNodes.add(node);
            }
        }
        if (selectedNodes.size() < minimum)
            throw new IllegalArgumentException("برای این عملیات دست‌کم " + minimum + " بلوک را انتخاب کن.");
        return selectedNodes;
    }

    /** Align the selected nodes using the editor's fixed card dimensions. */
    public int alignNodes(List<String> nodeIds, String alignment) {
        Snapshot snapshot = new Snapshot(this);
        try {
            List<Node> selectedNodes = requireLayoutSelection(nodeIds, 2);
            float minX = Float.MAX_VALUE, minY = Float.MAX_VALUE;
            float maxX = -Float.MAX_VALUE, maxY = -Float.MAX_VALUE;
            for (Node node : selectedNodes) {
                minX = Math.min(minX, node.x);
                minY = Math.min(minY, node.y);
                maxX = Math.max(maxX, node.x + 260f);
                maxY = Math.max(maxY, node.y + 112f);
            }
            float centerX = (minX + maxX) * 0.5f;
            float centerY = (minY + maxY) * 0.5f;
            for (Node node : selectedNodes) {
                switch (alignment) {
                    case "left": node.x = minX; break;
                    case "center_x": node.x = centerX - 130f; break;
                    case "right": node.x = maxX - 260f; break;
                    case "top": node.y = minY; break;
                    case "center_y": node.y = centerY - 56f; break;
                    case "bottom": node.y = maxY - 112f; break;
                    default: throw new IllegalArgumentException("نوع تراز انتخاب‌شده معتبر نیست.");
                }
            }
            GraphValidator.validate(this);
            return selectedNodes.size();
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }

    /** Distribute selected nodes evenly while keeping the outer nodes fixed. */
    public int distributeNodes(List<String> nodeIds, String axis) {
        Snapshot snapshot = new Snapshot(this);
        try {
            List<Node> selectedNodes = requireLayoutSelection(nodeIds, 3);
            final boolean horizontal;
            if ("horizontal".equals(axis)) horizontal = true;
            else if ("vertical".equals(axis)) horizontal = false;
            else throw new IllegalArgumentException("جهت توزیع فاصله معتبر نیست.");

            selectedNodes.sort((left, right) -> Float.compare(
                    horizontal ? left.x : left.y, horizontal ? right.x : right.y));
            float first = horizontal ? selectedNodes.get(0).x : selectedNodes.get(0).y;
            Node lastNode = selectedNodes.get(selectedNodes.size() - 1);
            float last = horizontal ? lastNode.x : lastNode.y;
            float itemExtent = horizontal ? 260f : 112f;
            float minimumSpan = itemExtent * (selectedNodes.size() - 1);
            if (last - first + 0.001f < minimumSpan)
                throw new IllegalArgumentException(horizontal
                        ? "فاصلهٔ دو بلوک کناری برای توزیع افقی کافی نیست؛ ابتدا آن‌ها را کمی از هم دور کن."
                        : "فاصلهٔ دو بلوک کناری برای توزیع عمودی کافی نیست؛ ابتدا آن‌ها را کمی از هم دور کن.");

            float step = (last - first) / (selectedNodes.size() - 1);
            for (int i = 1; i < selectedNodes.size() - 1; i++) {
                Node node = selectedNodes.get(i);
                if (horizontal) node.x = first + step * i;
                else node.y = first + step * i;
            }
            GraphValidator.validate(this);
            return selectedNodes.size();
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }

    /**
     * Duplicate a selected set as an independent draft group. Internal edges
     * between selected nodes are preserved, while edges crossing the selection
     * boundary are omitted. The copied group is never attached to the trigger.
     */
    public List<Node> duplicateNodes(List<String> nodeIds) {
        if (nodeIds == null || nodeIds.isEmpty())
            throw new IllegalArgumentException("ابتدا بلوک‌هایی را برای تکثیر انتخاب کن.");
        Snapshot snapshot = new Snapshot(this);
        try {
            List<Node> copies = new ArrayList<>();
            Map<String, String> remap = new HashMap<>();
            Set<String> unique = new HashSet<>();
            for (String nodeId : nodeIds) {
                if (nodeId == null || !unique.add(nodeId)) continue;
                Node source = findNode(nodeId);
                if (source == null || "trigger.message".equals(source.kind)) continue;
                Node copy = addNode(id("copy"), source.kind, copyConfig(source.config),
                        source.x + 300f, source.y + 40f);
                copies.add(copy);
                remap.put(source.id, copy.id);
            }
            if (copies.isEmpty())
                throw new IllegalArgumentException("هیچ بلوک قابل‌تکثیری در انتخاب وجود ندارد.");

            List<Edge> copiedEdges = new ArrayList<>();
            for (Edge edge : edges) {
                String copiedFrom = remap.get(edge.from);
                String copiedTo = remap.get(edge.to);
                if (copiedFrom != null && copiedTo != null)
                    copiedEdges.add(new Edge(copiedFrom, edge.output, copiedTo));
            }
            edges.addAll(copiedEdges);
            GraphValidator.validate(this);
            insertionTargetId = copies.get(copies.size() - 1).id;
            insertionOutputKey = null;
            return copies;
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw error;
        }
    }

    /**
     * Delete a selected set as one transaction. Each node is removed using
     * the same path-preserving rules as single-node deletion. The start trigger
     * is protected and simply ignored when it is part of a marquee selection.
     */
    public int deleteNodes(List<String> nodeIds) {
        if (nodeIds == null || nodeIds.isEmpty()) return 0;
        Snapshot snapshot = new Snapshot(this);
        try {
            Set<String> unique = new HashSet<>();
            int deleted = 0;
            for (String nodeId : nodeIds) {
                if (nodeId == null || !unique.add(nodeId)) continue;
                Node node = findNode(nodeId);
                if (node == null || "trigger.message".equals(node.kind)
                        || entryNodeId.equals(node.id)) continue;
                deleteNode(nodeId);
                deleted++;
            }
            if (deleted == 0) return 0;
            GraphValidator.validateStructure(this);
            if (insertionTargetId == null || findNode(insertionTargetId) == null)
                selectDefaultInsertionTarget();
            return deleted;
        } catch (RuntimeException error) {
            snapshot.restore(this);
            throw new IllegalStateException("حذف گروهی انجام نشد؛ برای حفظ ساختار مسیرها همهٔ تغییرات برگردانده شدند: "
                    + (error.getMessage() == null ? "خطای اعتبارسنجی گراف" : error.getMessage()));
        }
    }

    public void setInsertionBeforeNode(String nodeId) {
        Node target = findNode(nodeId);
        if (target == null) throw new IllegalArgumentException("بلوک مقصد پیدا نشد.");
        if ("trigger.message".equals(target.kind))
            throw new IllegalArgumentException("نمی‌توان قبل از بلوک شروع چیزی قرار داد.");
        List<Edge> incoming = inboundTo(target.id);
        if (incoming.size() != 1)
            throw new IllegalArgumentException(incoming.isEmpty()
                    ? "این بلوک ورودی ندارد؛ آن را به یک مسیر وصل کن."
                    : "این بلوک چند ورودی دارد؛ برای درج دقیق، یکی از اتصال‌های ورودی را انتخاب کن.");
        Edge edge = incoming.get(0);
        setInsertionTarget(edge.from, edge.output);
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

    private void normalizeLegacyEndNodes() {
        Set<String> legacyEnds = new HashSet<>();
        for (Node node : nodes) {
            if ("flow.end".equals(node.kind)
                    && !node.config.optBoolean("editor_explicit", false))
                legacyEnds.add(node.id);
        }
        if (legacyEnds.isEmpty()) return;
        for (int i = edges.size() - 1; i >= 0; i--) {
            Edge edge = edges.get(i);
            if (legacyEnds.contains(edge.from) || legacyEnds.contains(edge.to))
                edges.remove(i);
        }
        for (int i = nodes.size() - 1; i >= 0; i--)
            if (legacyEnds.contains(nodes.get(i).id)) nodes.remove(i);
    }

    public static GraphDocument createSupportBlueprint() {
        GraphDocument graph = new GraphDocument();
        graph.nodes.clear();
        graph.edges.clear();

        graph.addNode("trigger_message", "trigger.message", new JSONObject(), 520, 30);

        // Owner-facing customization is deliberately limited to the four pieces
        // of copy that should vary between support bots. All flow logic remains
        // in the ready-made template.
        GraphDocument customization = new GraphDocument();
        customization.addAction("template.form_field", config(
                "key", "brand_name",
                "label", "نام مجموعه",
                "type", "text",
                "required", true,
                "description", "نامی که در پیام خوش‌آمدگویی نمایش داده می‌شود.",
                "placeholder", "مثلاً فروشگاه آفتاب",
                "default", "مرکز پشتیبانی",
                "min_length", 2,
                "max_length", 64
        ));
        customization.addAction("template.form_field", config(
                "key", "welcome_note",
                "label", "متن خوش‌آمدگویی",
                "type", "textarea",
                "required", true,
                "description", "توضیح کوتاهی که پیش از نمایش گزینه‌ها برای کاربر فرستاده می‌شود.",
                "placeholder", "چطور می‌توانیم کمکت کنیم؟",
                "default", "برای ثبت درخواست تازه یا پیگیری درخواست قبلی، یکی از گزینه‌های زیر را انتخاب کن.",
                "min_length", 5,
                "max_length", 280
        ));
        customization.addAction("template.form_field", config(
                "key", "response_time",
                "label", "زمان معمول پاسخ‌گویی",
                "type", "text",
                "required", true,
                "description", "زمان مورد انتظار را واقع‌بینانه بنویس.",
                "placeholder", "مثلاً در اولین فرصت کاری",
                "default", "در اولین فرصت",
                "min_length", 2,
                "max_length", 80
        ));
        customization.addAction("template.form_field", config(
                "key", "ticket_note",
                "label", "توضیح بعد از ثبت درخواست",
                "type", "textarea",
                "required", true,
                "description", "یادآوری کوتاهی که همراه کد پیگیری برای کاربر نمایش داده می‌شود.",
                "placeholder", "کد پیگیری را نگه دار.",
                "default", "این شناسه را نگه دار؛ برای پیگیری درخواستت به آن نیاز داری.",
                "min_length", 5,
                "max_length", 200
        ));
        customization.addAction("template.output", config(
                "key", "welcome_message",
                "value", "🌿 سلام!\nبه پشتیبانی {{form.brand_name}} خوش آمدی.\n\n{{form.welcome_note}}\n\n⏱ زمان معمول پاسخ‌گویی: {{form.response_time}}\n\n👇 برای ادامه، یکی از دکمه‌های زیر را انتخاب کن."
        ));
        customization.addAction("template.output", config(
                "key", "ticket_note",
                "value", "{{form.ticket_note}}"
        ));
        JSONObject customizationJson;
        try {
            customizationJson = customization.toProjectJson();
            customizationJson.put("customizationTitle", "شخصی‌سازی پیام‌های پشتیبانی");
            customizationJson.put("customizationDescription",
                    "نام مجموعه، متن خوش‌آمدگویی و پیام‌های پیش‌فرض را متناسب با کسب‌وکارت تنظیم کن.");
        } catch (Exception error) {
            throw new IllegalStateException("ذخیره تنظیمات فرم پشتیبانی ممکن نشد.", error);
        }

        graph.addNode("menu_keypad", "message.send_keypad", config(
                "text", "{{template.welcome_message}}",
                "rows", new org.json.JSONArray().put(
                        new org.json.JSONArray()
                                .put("📝 ثبت درخواست")
                                .put("🔎 پیگیری درخواست")
                ),
                "button_ids", new org.json.JSONArray().put(
                        new org.json.JSONArray()
                                .put("support_new")
                                .put("support_followup")
                )
        ), 520, 200);

        graph.addNode("menu_input", "input.capture", config(
                "variable", "support_menu",
                "prompt", "{{template.welcome_message}}",
                "send_prompt", false,
                "input_source", "button_id",
                "ttl_seconds", 2592000,
                "input_type", "choice",
                "choices", new org.json.JSONArray()
                        .put("support_new").put("support_followup"),
                "min_length", 1, "max_length", 64,
                "invalid_message", "⚠️ لطفاً یکی از دکمه‌های منو را انتخاب کن."
        ), 520, 390);

        graph.addNode("condition_new", "logic.condition",
                config("variable", "support_menu", "operator", "eq", "value", "support_new"), 520, 580);
        graph.addNode("condition_followup", "logic.condition",
                config("variable", "support_menu", "operator", "eq", "value", "support_followup"), 520, 760);
        graph.addNode("remove_keypad_new", "message.remove_keypad", new JSONObject(), 90, 800);
        graph.addNode("remove_keypad_followup", "message.remove_keypad", new JSONObject(), 520, 950);
        graph.addNode("subject_input", "input.capture", config(
                "variable", "ticket_subject",
                "prompt", "📝 موضوع درخواستت را در یک جمله بنویس.\nمثلاً: مشکل در ورود به حساب",
                "ttl_seconds", 2592000, "input_type", "text",
                "min_length", 3, "max_length", 120,
                "invalid_message", "عنوان باید حداقل ۳ نویسه باشد. لطفاً دوباره بنویس."
        ), 90, 970);
        graph.addNode("description_input", "input.capture", config(
                "variable", "ticket_description",
                "prompt", "✍️ حالا مشکل را کمی دقیق‌تر توضیح بده.\nهر جزئیاتی که به بررسی بهتر کمک می‌کند بنویس.",
                "ttl_seconds", 2592000, "input_type", "text",
                "min_length", 5, "max_length", 3000,
                "invalid_message", "شرح درخواست خیلی کوتاه است؛ لطفاً حداقل ۵ نویسه بنویس."
        ), 90, 1160);
        graph.addNode("ticket_create", "support.ticket_create", config(
                "subject_variable", "ticket_subject",
                "description_variable", "ticket_description",
                "category", "general"
        ), 90, 1350);

        graph.addNode("ticket_id_input", "input.capture", config(
                "variable", "ticket_id_query",
                "prompt", "🔎 کد پیگیری درخواستت را ارسال کن.\nنمونه: NX-12AB34CD56",
                "ttl_seconds", 2592000, "input_type", "text",
                "min_length", 5, "max_length", 32,
                "invalid_message", "کد پیگیری معتبر نیست. آن را دقیقاً از پیام ثبت درخواست کپی کن."
        ), 520, 1140);
        graph.addNode("ticket_lookup", "support.ticket_lookup",
                config("ticket_id_variable", "ticket_id_query"), 520, 1330);
        graph.addNode("ticket_found_reply", "message.send_text", config(
                "text", "🔎 نتیجهٔ پیگیری درخواست\n\n🆔 کد: {{ticket_id}}\n📌 موضوع: {{ticket_subject}}\n📍 وضعیت: {{ticket_status_label}}\n🕒 زمان ثبت: {{ticket_created_at}}\n\n📚 آخرین تغییرات:\n{{ticket_history}}\n\nپاسخ پشتیبان در همین گفت‌وگو برایت ارسال می‌شود."
        ), 350, 1530);
        graph.addNode("ticket_missing_reply", "message.send_text", config(
                "text", "⚠️ درخواستی با این کد در این گفت‌وگو پیدا نشد.\n\nکد را بررسی کن و دوباره بفرست؛ توجه داشته باش که هر درخواست فقط در گفت‌وگوی ثبت‌شدهٔ خودش قابل پیگیری است."
        ), 720, 1530);

        // Every newly created ticket is delivered to the shared support conversation.
        graph.addNode("operator_handoff", "support.handoff",
                config("operator_chat_id", "", "operator_sender_id", ""), 520, 1760);
        graph.addNode("ticket_created_reply", "message.send_text", config(
                "text", "✅ درخواستت با موفقیت برای پشتیبانی ارسال شد.\n\n🆔 کد پیگیری: {{ticket_id}}\n📌 موضوع: {{ticket_subject}}\n📍 وضعیت: در انتظار پشتیبان\n\n{{template.ticket_note}}"
        ), 350, 1960);
        graph.addNode("ticket_unconfigured_reply", "message.send_text", config(
                "text", "✅ درخواستت ثبت شد.\n\n🆔 کد پیگیری: {{ticket_id}}\n📌 موضوع: {{ticket_subject}}\n\n⚠️ مقصد پشتیبانی هنوز در تنظیمات NEXORA تعریف نشده است. مدیر ربات باید گفت‌وگوی پشتیبانی و شناسه‌های اپراتورهای مجاز را تنظیم کند."
        ), 720, 1960);

        graph.addNode("menu_error_reply", "message.send_text", config(
                "text", "گزینه انتخاب‌شده معتبر نیست. گفت‌وگو را دوباره شروع کن تا منوی پشتیبانی نمایش داده شود."
        ), 520, 1150);

        String[] branchNodes = {
                "menu_wait_end", "menu_invalid_end", "subject_wait_end", "subject_invalid_end",
                "description_wait_end", "description_invalid_end", "ticket_id_wait_end",
                "ticket_id_invalid_end", "ticket_found_end", "ticket_missing_end",
                "ticket_created_end", "ticket_unconfigured_end", "menu_error_end"
        };
        float[] branchX = {1280, 1440, 10, 170, 10, 170, 520, 680,
                350, 720, 350, 720, 520};
        float[] branchY = {390, 390, 970, 970, 1160, 1160, 970, 970,
                1550, 1550, 1930, 1930, 1130};
        for (int i = 0; i < branchNodes.length; i++)
            graph.addNode(branchNodes[i], "flow.end", new JSONObject(), branchX[i], branchY[i]);

        connect(graph, "trigger_message", "next", "menu_keypad");
        connect(graph, "menu_keypad", "next", "menu_input");
        connect(graph, "menu_input", "captured", "condition_new");
        connect(graph, "menu_input", "waiting", "menu_wait_end");
        connect(graph, "menu_input", "invalid", "menu_invalid_end");
        connect(graph, "condition_new", "true", "remove_keypad_new");
        connect(graph, "remove_keypad_new", "next", "subject_input");
        connect(graph, "condition_new", "false", "condition_followup");
        connect(graph, "condition_followup", "true", "remove_keypad_followup");
        connect(graph, "remove_keypad_followup", "next", "ticket_id_input");
        connect(graph, "condition_followup", "false", "menu_error_reply");
        connect(graph, "menu_error_reply", "next", "menu_error_end");

        connect(graph, "subject_input", "captured", "description_input");
        connect(graph, "subject_input", "waiting", "subject_wait_end");
        connect(graph, "subject_input", "invalid", "subject_invalid_end");
        connect(graph, "description_input", "captured", "ticket_create");
        connect(graph, "description_input", "waiting", "description_wait_end");
        connect(graph, "description_input", "invalid", "description_invalid_end");
        connect(graph, "ticket_create", "next", "operator_handoff");

        connect(graph, "ticket_id_input", "captured", "ticket_lookup");
        connect(graph, "ticket_id_input", "waiting", "ticket_id_wait_end");
        connect(graph, "ticket_id_input", "invalid", "ticket_id_invalid_end");
        connect(graph, "ticket_lookup", "found", "ticket_found_reply");
        connect(graph, "ticket_lookup", "not_found", "ticket_missing_reply");
        connect(graph, "ticket_found_reply", "next", "ticket_found_end");
        connect(graph, "ticket_missing_reply", "next", "ticket_missing_end");

        connect(graph, "operator_handoff", "sent", "ticket_created_reply");
        connect(graph, "operator_handoff", "unconfigured", "ticket_unconfigured_reply");
        connect(graph, "ticket_created_reply", "next", "ticket_created_end");
        connect(graph, "ticket_unconfigured_reply", "next", "ticket_unconfigured_end");

        graph.addTemplateCustomizationNode(customizationJson);
        graph.normalizeLegacyEndNodes();
        GraphValidator.validate(graph);
        return graph;
    }

    /**
     * Ready-to-edit starter for a small group moderation bot.
     * It answers help/rules commands, then removes links posted by non-admins.
     * More advanced moderation actions are available as individual blocks.
     */
    public static GraphDocument createGroupManagementBlueprint() {
        return createGroupManagementBlueprint(new JSONObject());
    }

    /** Creates the group starter graph with the dedicated editor's saved moderation settings. */
    public static GraphDocument createGroupManagementBlueprint(JSONObject moderationConfig) {

        GraphDocument graph = new GraphDocument();
        graph.nodes.clear();
        graph.edges.clear();

        graph.addNode("trigger_message", "trigger.message", new JSONObject(), 520, 30);

        graph.addNode("check_rules", "logic.condition",
                config("variable", "message_text", "operator", "eq", "value", "/rules"),
                520, 180);
        graph.addNode("reply_rules", "message.send_text", messageConfig(
                "📌 قوانین گروه\n\n"
                + "۱. احترام به اعضا الزامی است.\n"
                + "۲. ارسال لینک تبلیغاتی و ناشناس مجاز نیست.\n"
                + "۳. از ارسال پیام تکراری و مزاحمت خودداری کن.\n\n"
                + "برای راهنما، دستور /help را بفرست."
        ), 170, 360);
        graph.addNode("check_help", "logic.condition",
                config("variable", "message_text", "operator", "eq", "value", "/help"),
                520, 390);
        graph.addNode("reply_help", "message.send_text", messageConfig(
                "🤖 ربات مدیریت گروه فعال است.\n\n"
                + "/rules — مشاهده قوانین گروه\n"
                + "/help — راهنمای ربات\n\n"
                + "پیام‌های دارای لینک توسط ربات بررسی می‌شوند. "
                + "مدیران گروه از این فیلتر مستثنا هستند."
        ), 170, 570);
        graph.addNode("check_admin", "group.check_admin", new JSONObject(), 520, 610);
        graph.addNode("check_https", "logic.condition",
                config("variable", "message_text", "operator", "contains", "value", "https://"),
                520, 830);
        graph.addNode("check_http", "logic.condition",
                config("variable", "message_text", "operator", "contains", "value", "http://"),
                850, 1020);
        graph.addNode("delete_link", "group.delete_message", new JSONObject(), 520, 1230);
        graph.addNode("warn_link", "message.send_text", messageConfig(
                "⚠️ پیام شما به دلیل وجود لینک حذف شد.\n"
                + "لطفاً قوانین گروه را رعایت کن. برای مشاهده قوانین /rules را بفرست."
        ), 520, 1430);

        graph.addNode("end_rules", "flow.end", new JSONObject(), 170, 550);
        graph.addNode("end_help", "flow.end", new JSONObject(), 170, 750);
        graph.addNode("end_admin", "flow.end", new JSONObject(), 850, 820);
        graph.addNode("end_clean", "flow.end", new JSONObject(), 1180, 1230);
        graph.addNode("end_warning", "flow.end", new JSONObject(), 520, 1640);
        graph.addNode("end_default", "flow.end", new JSONObject(), 1180, 750);

        // Run the configured moderation module before command handling.
        graph.addNode("moderate_messages", "group.moderate_message",
                moderationConfig == null ? new JSONObject() : copyConfig(moderationConfig),
                900, 180);
        connect(graph, "trigger_message", "next", "moderate_messages");
        connect(graph, "moderate_messages", "next", "check_rules");
        connect(graph, "check_rules", "true", "reply_rules");
        connect(graph, "check_rules", "false", "check_help");
        connect(graph, "reply_rules", "next", "end_rules");

        connect(graph, "check_help", "true", "reply_help");
        connect(graph, "check_help", "false", "end_default");
        connect(graph, "reply_help", "next", "end_help");

        // Administrators are never moderated by this automatic link filter.
        connect(graph, "check_admin", "true", "end_admin");
        connect(graph, "check_admin", "false", "check_https");
        connect(graph, "check_https", "true", "delete_link");
        connect(graph, "check_https", "false", "check_http");
        connect(graph, "check_http", "true", "delete_link");
        connect(graph, "check_http", "false", "end_clean");
        connect(graph, "delete_link", "next", "warn_link");
        connect(graph, "warn_link", "next", "end_warning");

        // The composite Engine module now owns link/keyword/duplicate/slow-mode
        // moderation. Remove the legacy link-filter chain to prevent double deletion.
        java.util.Set<String> legacyModerationNodes = new java.util.HashSet<>(
                java.util.Arrays.asList("check_admin", "check_https", "check_http",
                        "delete_link", "warn_link", "end_admin", "end_clean", "end_warning"));
        graph.nodes.removeIf(node -> legacyModerationNodes.contains(node.id));
        graph.edges.removeIf(edge -> legacyModerationNodes.contains(edge.from)
                || legacyModerationNodes.contains(edge.to));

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
                && root.optInt("engineContractVersion", -1) != 6
                && root.optInt("engineContractVersion", -1) != 7
                && root.optInt("engineContractVersion", -1) != 8
                && root.optInt("engineContractVersion", -1) != 9)) {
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
        // Older editor versions generated flow.end after every branch. Those
        // nodes had no explicit user intent; open outputs already terminate naturally.
        graph.normalizeLegacyEndNodes();
        graph.loadProjectFiles(root.optJSONArray("projectFiles"));
        GraphValidator.validate(graph);
        graph.selectDefaultInsertionTarget();
        return graph;
    }

    private void selectDefaultInsertionTarget() {
        insertionTargetId = null;
        insertionOutputKey = null;
        for (int i = nodes.size() - 1; i >= 0; i--) {
            Node node = nodes.get(i);
            if ("flow.end".equals(node.kind) && !inboundTo(node.id).isEmpty()) {
                insertionTargetId = node.id;
                return;
            }
        }
        Set<String> reachable = reachableNodeIds();
        for (int i = nodes.size() - 1; i >= 0; i--) {
            Node node = nodes.get(i);
            if (!reachable.contains(node.id) || "flow.end".equals(node.kind)) continue;
            String output = defaultInsertionOutput(node);
            if (output != null) {
                insertionTargetId = node.id;
                insertionOutputKey = output;
                return;
            }
        }
        insertionTargetId = entryNodeId;
        insertionOutputKey = "next";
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
        root.put("engineContractVersion", 9);
        root.put("entryNodeId", entryNodeId);
        root.put("capabilities", GraphCapabilityRegistry.detect(nodes, included));
        if (executableOnly) {
            for (Node node : nodes) {
                if (!"template.customization".equals(node.kind)) continue;
                if (node.config.has("graph")) {
                    root.put("templateCustomization", new JSONObject(
                            node.config.getJSONObject("graph").toString()));
                } else {
                    // Preserve old projects that still use a flat form manifest.
                    root.put("templateCustomization", new JSONObject(
                            node.config.getJSONObject("schema").toString()));
                }
                break;
            }
        }

        JSONArray nodeArray = new JSONArray();
        JSONArray layoutArray = new JSONArray();
        for (Node node : nodes) {
            if (executableOnly && !included.contains(node.id)) continue;
            JSONObject item = new JSONObject();
            item.put("id", node.id);
            item.put("kind", node.kind);
            JSONObject serializedConfig = new JSONObject(node.config.toString());
            if (executableOnly && "flow.end".equals(node.kind))
                serializedConfig.remove("editor_explicit");
            item.put("config", serializedConfig);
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