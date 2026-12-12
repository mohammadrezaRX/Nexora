package com.azrael.nexora.graph;

import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

public final class GraphValidator {
    private static final int MAX_NODES = 500;
    private static final int MAX_MESSAGE_CHARS = 4096;
    private static final Set<String> RESERVED = values(
            "message_text", "chat_id", "sender_id", "message_id"
    );
    private static final Set<String> KINDS = values(
            "trigger.message", "message.send_text", "data.set_variable",
            "data.set_conversation", "data.delete_conversation",
            "logic.condition", "flow.delay", "flow.end"
    );
    private static final Set<String> OPERATORS = values(
            "eq", "ne", "contains", "not_contains", "starts_with", "ends_with",
            "is_empty", "not_empty", "gt", "gte", "lt", "lte"
    );

    private GraphValidator() { }

    private static Set<String> values(String... items) {
        Set<String> result = new HashSet<>();
        result.addAll(Arrays.asList(items));
        return result;
    }

    private static boolean identifier(String value) {
        return value != null && value.matches("[A-Za-z_][A-Za-z0-9_]*");
    }

    private static boolean scalar(Object value, boolean allowNull) {
        if (value == null || value == JSONObject.NULL) return allowNull;
        return value instanceof String || value instanceof Number || value instanceof Boolean;
    }

    public static void validate(GraphDocument graph) {
        if (graph.nodes.isEmpty() || graph.nodes.size() > MAX_NODES)
            throw new IllegalStateException("تعداد بلوک‌های ربات معتبر نیست.");

        Map<String, GraphDocument.Node> nodes = new HashMap<>();
        Map<String, Set<String>> outputs = new HashMap<>();
        Map<String, Set<String>> adjacency = new HashMap<>();
        int triggers = 0;

        for (GraphDocument.Node node : graph.nodes) {
            if (nodes.put(node.id, node) != null)
                throw new IllegalStateException("در پروژه بلوک تکراری وجود دارد.");
            if (!KINDS.contains(node.kind))
                throw new IllegalStateException("یکی از بلوک‌ها با این نسخه سازگار نیست.");
            if ("trigger.message".equals(node.kind)) triggers++;
            outputs.put(node.id, new HashSet<>());
            adjacency.put(node.id, new HashSet<>());

            if ("message.send_text".equals(node.kind)) {
                String text = node.config.optString("text");
                if (text.trim().isEmpty() || text.length() > MAX_MESSAGE_CHARS)
                    throw new IllegalStateException("متن پیام خالی یا بیش از حد طولانی است.");
            } else if ("data.set_variable".equals(node.kind)) {
                String name = node.config.optString("name");
                if (!identifier(name) || !scalar(node.config.opt("value"), false))
                    throw new IllegalStateException("نام یا مقدار متغیر موقت معتبر نیست.");
            } else if ("data.set_conversation".equals(node.kind)) {
                String key = node.config.optString("key");
                Object ttl = node.config.opt("ttl_seconds");
                if (!identifier(key) || key.length() > 64 || RESERVED.contains(key)
                        || !scalar(node.config.opt("value"), true)
                        || !(ttl instanceof Number)
                        || ((Number) ttl).doubleValue() < 1
                        || ((Number) ttl).doubleValue() > 2592000
                        || ((Number) ttl).doubleValue() % 1 != 0)
                    throw new IllegalStateException("نام، مقدار یا زمان نگهداری حافظه معتبر نیست.");
            } else if ("data.delete_conversation".equals(node.kind)) {
                String key = node.config.optString("key");
                if (!identifier(key) || key.length() > 64 || RESERVED.contains(key))
                    throw new IllegalStateException("نام حافظه برای پاک کردن معتبر نیست.");
            } else if ("logic.condition".equals(node.kind)) {
                String variable = node.config.optString("variable");
                String op = node.config.optString("operator");
                if (!identifier(variable) || !OPERATORS.contains(op)
                        || !scalar(node.config.opt("value"), false))
                    throw new IllegalStateException("تنظیمات یکی از شرط‌ها معتبر نیست.");
            } else if ("flow.delay".equals(node.kind)) {
                Object raw = node.config.opt("seconds");
                if (!(raw instanceof Number))
                    throw new IllegalStateException("زمان مکث باید عددی باشد.");
                double seconds = ((Number) raw).doubleValue();
                if (Double.isNaN(seconds) || Double.isInfinite(seconds)
                        || seconds < 0 || seconds > 5)
                    throw new IllegalStateException("زمان مکث باید بین صفر تا پنج ثانیه باشد.");
            }
        }

        if (triggers != 1 || !nodes.containsKey(graph.entryNodeId)
                || !"trigger.message".equals(nodes.get(graph.entryNodeId).kind))
            throw new IllegalStateException("ربات باید دقیقاً یک نقطه شروع داشته باشد.");

        for (GraphDocument.Edge edge : graph.edges) {
            if (!nodes.containsKey(edge.from) || !nodes.containsKey(edge.to))
                throw new IllegalStateException("یکی از اتصال‌ها به بلوک ناموجود اشاره می‌کند.");
            GraphDocument.Node source = nodes.get(edge.from);
            Set<String> allowed = "logic.condition".equals(source.kind)
                    ? values("true", "false")
                    : ("flow.end".equals(source.kind)
                    ? Collections.emptySet() : Collections.singleton("next"));
            if (!allowed.contains(edge.output) || !outputs.get(edge.from).add(edge.output))
                throw new IllegalStateException("یکی از اتصال‌ها اشتباه یا تکراری است.");
            adjacency.get(edge.from).add(edge.to);
        }

        for (GraphDocument.Node node : graph.nodes) {
            Set<String> required = "trigger.message".equals(node.kind)
                    || "message.send_text".equals(node.kind)
                    || "data.set_variable".equals(node.kind)
                    || "data.set_conversation".equals(node.kind)
                    || "data.delete_conversation".equals(node.kind)
                    || "logic.condition".equals(node.kind)
                    || "flow.delay".equals(node.kind)
                    ? ("logic.condition".equals(node.kind)
                    ? values("true", "false") : Collections.singleton("next"))
                    : Collections.emptySet();
            if (!outputs.get(node.id).containsAll(required))
                throw new IllegalStateException("همه خروجی‌های یک بلوک باید به مسیر دیگری وصل باشند.");
        }

        Set<String> reachable = new HashSet<>();
        ArrayDeque<String> pending = new ArrayDeque<>();
        pending.push(graph.entryNodeId);
        while (!pending.isEmpty()) {
            String current = pending.pop();
            if (reachable.add(current)) pending.addAll(adjacency.get(current));
        }
        if (reachable.size() != nodes.size())
            throw new IllegalStateException("همه بلوک‌ها باید به شروع ربات متصل باشند.");

        Set<String> visiting = new HashSet<>();
        Set<String> visited = new HashSet<>();
        visit(graph.entryNodeId, adjacency, visiting, visited);
    }

    private static void visit(String id, Map<String, Set<String>> adjacency,
                              Set<String> visiting, Set<String> visited) {
        if (visiting.contains(id))
            throw new IllegalStateException("اتصال حلقه‌ای در مسیرها مجاز نیست.");
        if (visited.contains(id)) return;
        visiting.add(id);
        for (String next : adjacency.get(id)) visit(next, adjacency, visiting, visited);
        visiting.remove(id);
        visited.add(id);
    }
}