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
            "message_text", "chat_id", "sender_id", "message_id", "button_id"
    );
    private static final Set<String> KINDS = values(
            "trigger.message", "message.send_text", "message.send_keypad", "message.remove_keypad", "data.set_variable",
            "data.set_conversation", "data.delete_conversation", "data.record",
            "logic.condition", "flow.delay", "input.capture",
            "support.ticket_create", "support.ticket_lookup",
            "support.ticket_update", "support.handoff", "flow.end"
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

        Set<String> reachable = new HashSet<>();
        ArrayDeque<String> pending = new ArrayDeque<>();
        pending.push(graph.entryNodeId);
        while (!pending.isEmpty()) {
            String current = pending.pop();
            if (!reachable.add(current)) continue;
            for (GraphDocument.Edge edge : graph.edges)
                if (edge.from.equals(current)) pending.push(edge.to);
        }

        Map<String, GraphDocument.Node> nodes = new HashMap<>();
        Map<String, Set<String>> outputs = new HashMap<>();
        Map<String, Set<String>> adjacency = new HashMap<>();
        int triggers = 0;

        Set<String> declaredVariables = new HashSet<>();
        for (GraphDocument.Node node : graph.nodes) {
            String declaredName = null;
            if ("data.set_variable".equals(node.kind)) declaredName = node.config.optString("name", "").trim();
            else if ("data.set_conversation".equals(node.kind)) declaredName = node.config.optString("key", "").trim();
            else if ("input.capture".equals(node.kind)) declaredName = node.config.optString("variable", "").trim();
            if (declaredName != null && !declaredName.isEmpty() && !declaredVariables.add(declaredName))
                throw new IllegalStateException("نام متغیر تکراری است: " + declaredName);
        }

        for (GraphDocument.Node node : graph.nodes) {
            if (!reachable.contains(node.id)) continue;
            if (nodes.put(node.id, node) != null)
                throw new IllegalStateException("در پروژه بلوک تکراری وجود دارد.");
            if (!KINDS.contains(node.kind))
                throw new IllegalStateException("یکی از بلوک‌ها با این نسخه سازگار نیست.");
            if ("trigger.message".equals(node.kind)) triggers++;
            outputs.put(node.id, new HashSet<>());
            adjacency.put(node.id, new HashSet<>());

            if ("message.send_keypad".equals(node.kind)) {
                String prompt = node.config.optString("text");
                org.json.JSONArray rows = node.config.optJSONArray("rows");
                if (prompt.trim().isEmpty() || prompt.length() > MAX_MESSAGE_CHARS
                        || rows == null || rows.length() < 1 || rows.length() > 8)
                    throw new IllegalStateException("متن یا ردیف‌های صفحه‌کلید معتبر نیست.");
                int total = 0;
                for (int row = 0; row < rows.length(); row++) {
                    org.json.JSONArray buttons = rows.optJSONArray(row);
                    if (buttons == null || buttons.length() < 1 || buttons.length() > 4)
                        throw new IllegalStateException("هر ردیف صفحه‌کلید باید یک تا چهار دکمه داشته باشد.");
                    total += buttons.length();
                    for (int col = 0; col < buttons.length(); col++) {
                        String value = buttons.optString(col, "").trim();
                        if (value.isEmpty() || value.length() > 64)
                            throw new IllegalStateException("متن دکمه صفحه‌کلید باید بین ۱ تا ۶۴ نویسه باشد.");
                    }
                }
                if (total > 20) throw new IllegalStateException("تعداد دکمه‌ها نمی‌تواند بیشتر از ۲۰ باشد.");
                org.json.JSONArray buttonIds = node.config.optJSONArray("button_ids");
                if (buttonIds != null) {
                    if (buttonIds.length() != rows.length())
                        throw new IllegalStateException("تعداد ردیف‌های شناسه دکمه با صفحه‌کلید هماهنگ نیست.");
                    Set<String> uniqueButtonIds = new HashSet<>();
                    for (int row = 0; row < rows.length(); row++) {
                        org.json.JSONArray rowIds = buttonIds.optJSONArray(row);
                        org.json.JSONArray rowButtons = rows.optJSONArray(row);
                        if (rowIds == null || rowIds.length() != rowButtons.length())
                            throw new IllegalStateException("برای هر دکمه باید یک شناسه تعریف شود.");
                        for (int col = 0; col < rowIds.length(); col++) {
                            String id = rowIds.optString(col, "").trim();
                            if (!identifier(id) || id.length() > 64 || !uniqueButtonIds.add(id))
                                throw new IllegalStateException("شناسه دکمه نامعتبر یا تکراری است: " + id);
                        }
                    }
                }
            } else if ("message.send_text".equals(node.kind)) {
                String text = node.config.optString("text");
                if (text.trim().isEmpty() || text.length() > MAX_MESSAGE_CHARS)
                    throw new IllegalStateException("متن پیام خالی یا بیش از حد طولانی است.");
            } else if ("data.set_variable".equals(node.kind)) {
                String name = node.config.optString("name");
                if (!identifier(name) || RESERVED.contains(name)
                        || !scalar(node.config.opt("value"), false))
                    throw new IllegalStateException("نام یا مقدار متغیر موقت معتبر نیست.");
            } else if ("data.set_conversation".equals(node.kind)) {
                String key = node.config.optString("key");
                Object ttl = node.config.opt("ttl_seconds");
                if (!identifier(key) || key.length() > 64 || RESERVED.contains(key)
                        || !scalar(node.config.opt("value"), true)
                        || !(ttl instanceof Number)
                        || (((Number) ttl).doubleValue() != -1
                        && (((Number) ttl).doubleValue() < 1
                        || ((Number) ttl).doubleValue() > 2592000))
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
            } else if ("input.capture".equals(node.kind)) {
                String inputSource = node.config.optString("input_source", "text");
                if (!"text".equals(inputSource) && !"button_id".equals(inputSource))
                    throw new IllegalStateException("منبع دریافت پاسخ معتبر نیست.");
                String variable = node.config.optString("variable");
                String prompt = node.config.optString("prompt");
                String invalid = node.config.optString("invalid_message");
                String inputType = node.config.optString("input_type");
                int minimum = node.config.optInt("min_length", -1);
                int maximum = node.config.optInt("max_length", -1);
                int ttl = node.config.optInt("ttl_seconds", -1);
                boolean sendPrompt = node.config.optBoolean("send_prompt", true);
                if (!identifier(variable) || RESERVED.contains(variable)
                        || variable.length() > 64 || (sendPrompt && prompt.trim().isEmpty())
                        || prompt.length() > 2000 || invalid.trim().isEmpty()
                        || invalid.length() > 500 || (ttl != -1 && (ttl < 60 || ttl > 2592000))
                        || minimum < 0 || maximum < minimum || maximum > 4096
                        || !("text".equals(inputType) || "number".equals(inputType)
                        || "choice".equals(inputType)))
                    throw new IllegalStateException("تنظیمات دریافت ورودی معتبر نیست.");
                if ("choice".equals(inputType)) {
                    org.json.JSONArray choices = node.config.optJSONArray("choices");
                    if (choices == null || choices.length() < 2 || choices.length() > 12)
                        throw new IllegalStateException("گزینه‌های ورودی باید بین دو تا دوازده مورد باشند.");
                    Set<String> unique = new HashSet<>();
                    for (int i = 0; i < choices.length(); i++) {
                        String choice = choices.optString(i);
                        if (choice.trim().isEmpty() || choice.length() > 60 || !unique.add(choice))
                            throw new IllegalStateException("گزینه‌های ورودی باید یکتا و معتبر باشند.");
                    }
                }
                if ("number".equals(inputType)) {
                    double lower = node.config.optDouble("minimum_value", Double.NEGATIVE_INFINITY);
                    double upper = node.config.optDouble("maximum_value", Double.POSITIVE_INFINITY);
                    if (Double.isNaN(lower) || Double.isNaN(upper) || lower > upper)
                        throw new IllegalStateException("محدوده عددی ورودی معتبر نیست.");
                }
            } else if ("data.record".equals(node.kind)) {
                String operation = node.config.optString("operation");
                String collection = node.config.optString("collection");
                String recordId = node.config.optString("record_id");
                org.json.JSONObject fields = node.config.optJSONObject("fields");
                org.json.JSONObject mappings = node.config.optJSONObject("field_variables");
                String resultVariable = node.config.optString("result_variable", "");
                if (!values("upsert", "get", "update", "delete", "list").contains(operation)
                        || !identifier(collection) || collection.length() > 64
                        || recordId.length() > 128 || (!"list".equals(operation) && recordId.trim().isEmpty())
                        || fields == null || fields.length() > 32
                        || mappings == null || mappings.length() > 32
                        || (!resultVariable.isEmpty() && (!identifier(resultVariable)
                        || RESERVED.contains(resultVariable) || resultVariable.length() > 64)))
                    throw new IllegalStateException("تنظیمات مجموعه و رکورد معتبر نیست.");
                java.util.Iterator<String> fieldKeys = fields.keys();
                while (fieldKeys.hasNext()) {
                    String key = fieldKeys.next();
                    if (!identifier(key) || key.length() > 64 || !scalar(fields.opt(key), false))
                        throw new IllegalStateException("نام یا مقدار یکی از فیلدهای رکورد معتبر نیست.");
                }
                java.util.Iterator<String> mappingKeys = mappings.keys();
                while (mappingKeys.hasNext()) {
                    String key = mappingKeys.next();
                    String target = mappings.optString(key, "");
                    if (!identifier(key) || key.length() > 64 || !identifier(target)
                            || target.length() > 64 || RESERVED.contains(target))
                        throw new IllegalStateException("نگاشت متغیر فیلد رکورد معتبر نیست.");
                }
                if (fields.toString().length() > 16384)
                    throw new IllegalStateException("حجم فیلدهای رکورد از ۱۶ کیلوبایت بیشتر است.");
            } else if ("support.ticket_create".equals(node.kind)) {
                String subject = node.config.optString("subject_variable");
                String description = node.config.optString("description_variable");
                if (!identifier(subject) || !identifier(description)
                        || RESERVED.contains(subject) || RESERVED.contains(description)
                        || subject.length() > 64 || description.length() > 64
                        || (node.config.has("subject") && node.config.optString("subject").length() > 160))
                    throw new IllegalStateException("تنظیمات ثبت درخواست معتبر نیست.");
                if (node.config.has("category") && node.config.optString("category").length() > 64)
                    throw new IllegalStateException("دسته‌بندی درخواست معتبر نیست.");
            } else if ("support.ticket_lookup".equals(node.kind)
                    || "support.ticket_update".equals(node.kind)) {
                String ticketId = node.config.optString("ticket_id_variable");
                if (!identifier(ticketId) || ticketId.length() > 64)
                    throw new IllegalStateException("متغیر شناسه درخواست معتبر نیست.");
                if ("support.ticket_update".equals(node.kind)) {
                    String status = node.config.optString("status");
                    if (!values("open", "waiting_operator", "in_progress", "resolved", "closed").contains(status))
                        throw new IllegalStateException("وضعیت درخواست معتبر نیست.");
                }
            } else if ("support.handoff".equals(node.kind)) {
                String operatorChat = node.config.optString("operator_chat_id");
                String operatorSender = node.config.optString("operator_sender_id");
                if (operatorChat.length() > 128 || operatorSender.length() > 128
                        || operatorChat.trim().isEmpty() != operatorSender.trim().isEmpty())
                    throw new IllegalStateException("شناسه گفتگو و شناسه کاربری اپراتور باید هر دو معتبر باشند.");
            }
        }

        if (triggers != 1 || !nodes.containsKey(graph.entryNodeId)
                || !"trigger.message".equals(nodes.get(graph.entryNodeId).kind))
            throw new IllegalStateException("ربات باید دقیقاً یک نقطه شروع داشته باشد.");

        for (GraphDocument.Edge edge : graph.edges) {
            if (!reachable.contains(edge.from) || !reachable.contains(edge.to)) continue;
            if (!nodes.containsKey(edge.from) || !nodes.containsKey(edge.to))
                throw new IllegalStateException("یکی از اتصال‌ها به بلوک ناموجود اشاره می‌کند.");
            GraphDocument.Node source = nodes.get(edge.from);
            Set<String> allowed;
            if ("logic.condition".equals(source.kind)) allowed = values("true", "false");
            else if ("input.capture".equals(source.kind)) allowed = values("captured", "waiting", "invalid");
            else if ("support.ticket_lookup".equals(source.kind)) allowed = values("found", "not_found");
            else if ("support.ticket_update".equals(source.kind)) allowed = values("updated", "not_found");
            else if ("support.handoff".equals(source.kind)) allowed = values("sent", "unconfigured");
            else if ("data.record".equals(source.kind)) allowed = values("success", "not_found");
            else allowed = "flow.end".equals(source.kind)
                    ? Collections.emptySet() : Collections.singleton("next");
            if (!allowed.contains(edge.output) || !outputs.get(edge.from).add(edge.output))
                throw new IllegalStateException("یکی از اتصال‌ها اشتباه یا تکراری است.");
            adjacency.get(edge.from).add(edge.to);
        }

        for (GraphDocument.Node node : nodes.values()) {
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