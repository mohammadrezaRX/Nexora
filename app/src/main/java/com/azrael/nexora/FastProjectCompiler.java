package com.azrael.nexora;

import com.azrael.nexora.graph.GraphDocument;
import com.azrael.nexora.graph.GraphValidator;
import com.azrael.nexora.graph.NxbCompiler;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.OutputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Adapter between Fast's compact menu/reply model and Nexora's shared
 * Professional project contract. Graph details never enter the Fast UI.
 */
public final class FastProjectCompiler {
    private static final int MAX_BUTTONS = 20;
    private static final int MAX_TEXT = 4096;
    private static final int MAX_LABEL = 64;

    private FastProjectCompiler() { }

    public static JSONObject toProjectJson(FastProject project) throws Exception {
        if (project == null) throw new IllegalArgumentException("پروژهٔ Fast معتبر نیست.");

        String name = required(project.projectName, "نام ربات را وارد کن.", 64);
        String welcome = required(project.welcomeText, "پیام شروع را وارد کن.", MAX_TEXT);
        String fallback = required(project.fallbackText,
                "پاسخ پیام‌های دیگر را وارد کن.", MAX_TEXT);

        if (project.buttons.isEmpty() || project.buttons.size() > MAX_BUTTONS) {
            throw new IllegalArgumentException("تعداد گزینه‌ها باید بین ۱ تا ۲۰ باشد.");
        }

        JSONArray rows = new JSONArray();
        JSONArray buttonIds = new JSONArray();
        List<String> codes = new ArrayList<>();
        Set<String> uniqueLabels = new HashSet<>();

        for (int start = 0; start < project.buttons.size(); start += 4) {
            JSONArray row = new JSONArray();
            JSONArray idRow = new JSONArray();
            for (int i = start; i < Math.min(start + 4, project.buttons.size()); i++) {
                FastProject.ButtonReply item = project.buttons.get(i);
                if (item == null) throw new IllegalArgumentException("یکی از گزینه‌ها معتبر نیست.");
                String label = required(item.label, "عنوان گزینهٔ " + (i + 1) + " را وارد کن.", MAX_LABEL);
                if (!uniqueLabels.add(label.toLowerCase(Locale.ROOT))) {
                    throw new IllegalArgumentException("عنوان گزینه‌ها نباید تکراری باشد: «" + label + "»");
                }
                String response = required(item.response,
                        "پاسخ گزینهٔ «" + label + "» را وارد کن.", MAX_TEXT);
                String id = "fast_choice_" + (i + 1);
                row.put(label);
                idRow.put(id);
                codes.add(id);
            }
            rows.put(row);
            buttonIds.put(idRow);
        }

        JSONArray nodes = new JSONArray();
        JSONArray edges = new JSONArray();
        JSONArray layout = new JSONArray();
        addNode(nodes, layout, "trigger_message", "trigger.message",
                new JSONObject(), 520, 35);

        for (int i = 0; i < project.buttons.size(); i++) {
            int y = 160 + i * 205;
            JSONObject condition = new JSONObject();
            condition.put("variable", "button_id");
            condition.put("operator", "eq");
            condition.put("value", codes.get(i));
            addNode(nodes, layout, "fast_condition_" + (i + 1),
                    "logic.condition", condition, 520, y);

            JSONObject response = new JSONObject();
            response.put("text", project.buttons.get(i).response.trim());
            addNode(nodes, layout, "fast_reply_" + (i + 1),
                    "message.send_text", response, 150, y + 100);
        }

        int lastY = 160 + (project.buttons.size() - 1) * 205;
        JSONObject fallbackConfig = new JSONObject();
        fallbackConfig.put("text", fallback);
        addNode(nodes, layout, "fast_fallback", "message.send_text",
                fallbackConfig, 910, lastY + 100);

        JSONObject keypadConfig = new JSONObject();
        keypadConfig.put("text", welcome);
        keypadConfig.put("rows", rows);
        keypadConfig.put("button_ids", buttonIds);
        addNode(nodes, layout, "fast_menu_keypad", "message.send_keypad",
                keypadConfig, 520, lastY + 330);

        addEdge(edges, "trigger_message", "next", "fast_condition_1");
        for (int i = 0; i < project.buttons.size(); i++) {
            String conditionId = "fast_condition_" + (i + 1);
            String replyId = "fast_reply_" + (i + 1);
            String falseTarget = i + 1 < project.buttons.size()
                    ? "fast_condition_" + (i + 2) : "fast_fallback";
            addEdge(edges, conditionId, "true", replyId);
            addEdge(edges, conditionId, "false", falseTarget);
            addEdge(edges, replyId, "next", "fast_menu_keypad");
        }
        addEdge(edges, "fast_fallback", "next", "fast_menu_keypad");

        JSONObject root = new JSONObject();
        root.put("format", "NEXORA");
        root.put("schemaVersion", 1);
        root.put("engineContractVersion", 9);
        root.put("entryNodeId", "trigger_message");
        root.put("nodes", nodes);
        root.put("edges", edges);
        root.put("layout", layout);
        root.put("projectFiles", new JSONArray());
        root.put("projectName", name);
        root.put("editorMode", "fast");

        GraphDocument validated = GraphDocument.fromProjectJson(root);
        JSONObject normalized = validated.toProjectJson();
        normalized.put("projectName", name);
        normalized.put("editorMode", "fast");
        return normalized;
    }

    public static void writeNxb(FastProject project, OutputStream output) throws Exception {
        GraphDocument graph = GraphDocument.fromProjectJson(toProjectJson(project));
        GraphValidator.validate(graph);
        NxbCompiler.write(graph, output);
    }

    public static FastProject fromProjectJson(JSONObject root) throws Exception {
        if (root == null || !"fast".equals(root.optString("editorMode"))) {
            throw new IllegalArgumentException("این فایل، پروژهٔ Fast نیست.");
        }

        // Reuse the same project schema and validation rules as Professional.
        GraphDocument.fromProjectJson(root);

        JSONArray rawNodes = root.optJSONArray("nodes");
        JSONArray rawEdges = root.optJSONArray("edges");
        if (rawNodes == null || rawEdges == null) throw new IllegalArgumentException("ساختار پروژه معتبر نیست.");
        Map<String, JSONObject> nodes = new HashMap<>();
        for (int i = 0; i < rawNodes.length(); i++) {
            JSONObject node = rawNodes.optJSONObject(i);
            if (node == null) throw new IllegalArgumentException("یکی از بخش‌های پروژه معتبر نیست.");
            nodes.put(node.optString("id"), node);
        }

        JSONObject keypadNode = nodes.get("fast_menu_keypad");
        JSONObject fallbackNode = nodes.get("fast_fallback");
        if (keypadNode == null || fallbackNode == null
                || !"message.send_keypad".equals(keypadNode.optString("kind"))
                || !"message.send_text".equals(fallbackNode.optString("kind"))) {
            throw new IllegalArgumentException("این پروژه با قالب Fast سازگار نیست.");
        }

        JSONObject keypad = keypadNode.optJSONObject("config");
        JSONObject fallbackConfig = fallbackNode.optJSONObject("config");
        if (keypad == null || fallbackConfig == null) {
            throw new IllegalArgumentException("تنظیمات منو یا پاسخ پیش‌فرض پیدا نشد.");
        }
        String welcome = keypad.optString("text", "");
        String fallback = fallbackConfig.optString("text", "");
        JSONArray rows = keypad.optJSONArray("rows");
        JSONArray ids = keypad.optJSONArray("button_ids");
        if (rows == null || ids == null || rows.length() != ids.length()) {
            throw new IllegalArgumentException("دکمه‌های منو ناقص هستند.");
        }

        List<FastProject.ButtonReply> buttons = new ArrayList<>();
        Set<String> uniqueLabels = new HashSet<>();
        for (int row = 0; row < rows.length(); row++) {
            JSONArray labels = rows.optJSONArray(row);
            JSONArray rowIds = ids.optJSONArray(row);
            if (labels == null || rowIds == null || labels.length() != rowIds.length()) {
                throw new IllegalArgumentException("ساختار یکی از ردیف‌های منو معتبر نیست.");
            }
            for (int column = 0; column < labels.length(); column++) {
                int index = buttons.size() + 1;
                if (index > MAX_BUTTONS) {
                    throw new IllegalArgumentException("تعداد گزینه‌ها از حد مجاز بیشتر است.");
                }
                String id = rowIds.optString(column, "");
                if (!("fast_choice_" + index).equals(id)) {
                    throw new IllegalArgumentException("شناسهٔ گزینه‌ها با قالب Fast سازگار نیست.");
                }
                JSONObject replyNode = nodes.get("fast_reply_" + index);
                if (replyNode == null || !"message.send_text".equals(replyNode.optString("kind"))) {
                    throw new IllegalArgumentException("پاسخ گزینهٔ " + index + " پیدا نشد.");
                }
                JSONObject replyConfig = replyNode.optJSONObject("config");
                if (replyConfig == null) throw new IllegalArgumentException("پاسخ یکی از گزینه‌ها ناقص است.");
                String label = labels.optString(column, "");
                if (!uniqueLabels.add(label.trim().toLowerCase(Locale.ROOT))) {
                    throw new IllegalArgumentException("عنوان گزینه‌ها نباید تکراری باشد.");
                }
                buttons.add(new FastProject.ButtonReply(
                        label, replyConfig.optString("text", "")));
            }
        }

        if (buttons.isEmpty() || rawNodes.length() != 2 * buttons.size() + 3
                || rawEdges.length() != 3 * buttons.size() + 2) {
            throw new IllegalArgumentException("ساختار این پروژه با الگوی Fast مطابقت ندارد.");
        }

        for (int i = 1; i <= buttons.size(); i++) {
            JSONObject conditionNode = nodes.get("fast_condition_" + i);
            JSONObject replyNode = nodes.get("fast_reply_" + i);
            if (conditionNode == null || replyNode == null
                    || !"logic.condition".equals(conditionNode.optString("kind"))) {
                throw new IllegalArgumentException("منطق یکی از گزینه‌ها معتبر نیست.");
            }
            JSONObject condition = conditionNode.optJSONObject("config");
            if (condition == null || !"button_id".equals(condition.optString("variable"))
                    || !"eq".equals(condition.optString("operator"))
                    || !("fast_choice_" + i).equals(condition.optString("value"))) {
                throw new IllegalArgumentException("اتصال یکی از گزینه‌ها با پاسخ آن هماهنگ نیست.");
            }
            String nextCondition = i < buttons.size()
                    ? "fast_condition_" + (i + 1) : "fast_fallback";
            requireEdge(rawEdges, "fast_condition_" + i, "true", "fast_reply_" + i);
            requireEdge(rawEdges, "fast_condition_" + i, "false", nextCondition);
            requireEdge(rawEdges, "fast_reply_" + i, "next", "fast_menu_keypad");
        }
        requireEdge(rawEdges, "trigger_message", "next", "fast_condition_1");
        requireEdge(rawEdges, "fast_fallback", "next", "fast_menu_keypad");

        FastProject project = new FastProject(root.optString("projectName", "ربات سریع من"),
                welcome, fallback, buttons);
        // Re-run Fast-specific limits and duplicate-label checks before editing.
        toProjectJson(project);
        return project;
    }

    private static void requireEdge(JSONArray edges, String from, String output, String to)
            throws Exception {
        for (int i = 0; i < edges.length(); i++) {
            JSONObject edge = edges.optJSONObject(i);
            if (edge != null && from.equals(edge.optString("from"))
                    && output.equals(edge.optString("output"))
                    && to.equals(edge.optString("to"))) return;
        }
        throw new IllegalArgumentException("مسیر یکی از پاسخ‌های ربات خراب یا ناقص است.");
    }

    private static String required(String value, String message, int maximum) {
        String result = value == null ? "" : value.trim();
        if (result.isEmpty()) throw new IllegalArgumentException(message);
        if (result.length() > maximum) {
            throw new IllegalArgumentException("متن واردشده از محدودیت مجاز طولانی‌تر است.");
        }
        return result;
    }

    private static void addNode(JSONArray nodes, JSONArray layout, String id, String kind,
                                JSONObject config, float x, float y) throws Exception {
        JSONObject node = new JSONObject();
        node.put("id", id);
        node.put("kind", kind);
        node.put("config", config);
        nodes.put(node);

        JSONObject position = new JSONObject();
        position.put("nodeId", id);
        position.put("x", x);
        position.put("y", y);
        layout.put(position);
    }

    private static void addEdge(JSONArray edges, String from, String output, String to)
            throws Exception {
        JSONObject edge = new JSONObject();
        edge.put("from", from);
        edge.put("output", output);
        edge.put("to", to);
        edges.put(edge);
    }
}
