package com.azrael.nexora.graph;

import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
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
            "message_text", "chat_id", "sender_id", "message_id", "button_id",
            "store_found", "store_id", "store_count", "store_page", "store_pages", "store_total"
    );
    private static final Set<String> KINDS = values(
            "trigger.message", "message.send_text", "message.send_keypad", "message.remove_keypad", "data.set_variable",
            "data.modify_variable", "data.set_conversation", "data.delete_conversation", "data.record",
            "logic.condition", "flow.delay", "input.capture",
            "flow.repeat", "flow.while", "flow.once",
            "file.receive", "file.project", "file.send", "file.inspect",
            "file.exists", "file.delete", "file.list",
            "support.ticket_create", "support.ticket_lookup",
            "support.ticket_update", "support.handoff", "group.moderate_message", "group.slow_mode", "group.check_admin", "group.delete_message",
            "group.ban_member", "group.unban_member", "group.get_member", "group.member_count",
            "group.get_administrators", "time.now", "time.format", "time.diff",
            "value.generate", "data.store", "template.form_field", "template.output", "flow.end"
    );
    private static final Set<String> OPERATORS = values(
            "eq", "ne", "contains", "not_contains", "starts_with", "ends_with",
            "is_empty", "not_empty", "gt", "gte", "lt", "lte",
            "exists", "not_exists", "is_true", "is_false"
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

    private static boolean validJsonValue(Object value, int depth) {
        if (depth > 6) return false;
        if (value == null || value == JSONObject.NULL
                || value instanceof String || value instanceof Boolean || value instanceof Integer
                || value instanceof Long || value instanceof Short || value instanceof Byte) return true;
        if (value instanceof Number) {
            double number = ((Number) value).doubleValue();
            return !Double.isNaN(number) && !Double.isInfinite(number);
        }
        if (value instanceof org.json.JSONArray) {
            org.json.JSONArray array = (org.json.JSONArray) value;
            if (array.length() > 128) return false;
            for (int i = 0; i < array.length(); i++)
                if (!validJsonValue(array.opt(i), depth + 1)) return false;
            return true;
        }
        if (value instanceof JSONObject) {
            JSONObject object = (JSONObject) value;
            if (object.length() > 32) return false;
            java.util.Iterator<String> keys = object.keys();
            while (keys.hasNext()) {
                String key = keys.next();
                if (!identifier(key) || key.length() > 64
                        || !validJsonValue(object.opt(key), depth + 1)) return false;
            }
            return true;
        }
        return false;
    }


    private static void validateVariableRetention(JSONObject config) {
        if (!config.has("ttl_seconds")) return;
        Object raw = config.opt("ttl_seconds");
        if (!(raw instanceof Number)) {
            throw new IllegalStateException("مدت نگهداری متغیر معتبر نیست.");
        }
        double seconds = ((Number) raw).doubleValue();
        if (Double.isNaN(seconds) || Double.isInfinite(seconds)
                || seconds != Math.rint(seconds)
                || (seconds != -1 && (seconds < 1 || seconds > 2592000))) {
            throw new IllegalStateException("مدت نگهداری باید بدون انقضا یا بین ۱ تا ۳۰ روز باشد.");
        }
    }

    private static boolean variableValueTypeInvalid(String value, String type) {
        if (value != null && value.contains("{{")) return false;
        if ("number".equals(type)) {
            try { new java.math.BigDecimal(value == null ? "" : value.trim()); return false; }
            catch (RuntimeException error) { return true; }
        }
        if ("boolean".equals(type)) {
            String normalized = value == null ? "" : value.trim().toLowerCase(java.util.Locale.ROOT);
            return !values("true", "false", "1", "0").contains(normalized);
        }
        return false;
    }

    public static void validate(GraphDocument graph) {
        validate(graph, true);
    }

    /**
     * Validates node configuration and graph structure without enforcing
     * variable declarations, references, types or scopes. This is used for
     * editor operations such as deleting a broken block: semantic problems
     * must not prevent a user from repairing the graph.
     */
    public static void validateStructure(GraphDocument graph) {
        validate(graph, false);
    }

    private static void validate(GraphDocument graph, boolean validateVariables) {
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

        for (GraphDocument.Node node : graph.nodes) {
            if ("trigger.message".equals(node.kind)) triggers++;
            if (!reachable.contains(node.id)) continue;
            if (nodes.put(node.id, node) != null)
                throw new IllegalStateException("در پروژه بلوک تکراری وجود دارد.");
            if (!KINDS.contains(node.kind))
                throw new IllegalStateException("یکی از بلوک‌ها با این نسخه سازگار نیست.");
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
                String scope = node.config.optString("scope", "temporary");
                String valueType = node.config.optString("value_type", "text");
                if (!identifier(name) || RESERVED.contains(name)
                        || !scalar(node.config.opt("value"), false)
                        || !values("temporary", "conversation", "user", "bot").contains(scope)
                        || !values("text", "number", "boolean").contains(valueType)
                        || (node.config.has("only_if_unset")
                        && !(node.config.opt("only_if_unset") instanceof Boolean)))
                    throw new IllegalStateException("نام، مقدار یا محدوده متغیر معتبر نیست.");
                String variableValue = node.config.optString("value", "");
                if (variableValueTypeInvalid(variableValue, valueType))
                    throw new IllegalStateException("مقدار ثابت با نوع متغیر سازگار نیست.");
                validateVariableRetention(node.config);
            } else if ("data.modify_variable".equals(node.kind)) {
                String name = node.config.optString("name", "").trim();
                String scope = node.config.optString("scope", "temporary");
                String operation = node.config.optString("operation", "");
                Object rawValue = node.config.opt("value");
                boolean validName = identifier(name)
                        || (name.startsWith("user.") && identifier(name.substring(5)))
                        || (name.startsWith("bot.") && identifier(name.substring(4)));
                if (!validName || name.length() > 64 || RESERVED.contains(name)
                        || !values("temporary", "conversation", "user", "bot").contains(scope)
                        || !values("set", "increment", "decrement", "add", "subtract", "multiply", "divide", "delete").contains(operation)
                        || !(rawValue instanceof String || rawValue instanceof Number)
                        || rawValue instanceof Boolean)
                    throw new IllegalStateException("تنظیمات عملیات متغیر معتبر نیست.");
                String value = String.valueOf(rawValue);
                if (!"delete".equals(operation) && !value.contains("{{")) {
                    try {
                        new java.math.BigDecimal(value.trim());
                    } catch (RuntimeException error) {
                        throw new IllegalStateException("مقدار عملیات باید عددی باشد.");
                    }
                }
                validateVariableRetention(node.config);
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
                String scope = node.config.optString("scope", "conversation");
                if (!identifier(key) || key.length() > 64 || RESERVED.contains(key)
                        || !values("conversation", "user", "bot").contains(scope))
                    throw new IllegalStateException("نام یا محدوده حافظه برای پاک کردن معتبر نیست.");
            } else if ("time.now".equals(node.kind) || "time.format".equals(node.kind)
                    || "time.diff".equals(node.kind)) {
                String result = node.config.optString("result_variable");
                String timezone = node.config.optString("timezone", "Asia/Tehran");
                String calendar = node.config.optString("calendar", "gregorian");
                if (!identifier(result) || result.length() > 64 || RESERVED.contains(result)
                        || timezone.trim().isEmpty() || timezone.length() > 64
                        || !values("gregorian", "jalali").contains(calendar))
                    throw new IllegalStateException("تنظیمات تقویم یا منطقه زمانی معتبر نیست.");
                if ("time.format".equals(node.kind)) {
                    String value = node.config.optString("value");
                    String pattern = node.config.optString("format");
                    if (value.trim().isEmpty() || value.length() > 256
                            || pattern.trim().isEmpty() || pattern.length() > 64)
                        throw new IllegalStateException("مقدار یا قالب تاریخ معتبر نیست.");
                } else if ("time.diff".equals(node.kind)) {
                    String start = node.config.optString("start");
                    String end = node.config.optString("end");
                    if (start.trim().isEmpty() || end.trim().isEmpty()
                            || start.length() > 256 || end.length() > 256
                            || !values("seconds", "minutes", "hours", "days").contains(node.config.optString("unit")))
                        throw new IllegalStateException("تنظیمات اختلاف زمانی معتبر نیست.");
                }
            } else if ("value.generate".equals(node.kind)) {
                String result = node.config.optString("result_variable");
                String mode = node.config.optString("mode");
                if (!identifier(result) || result.length() > 64 || RESERVED.contains(result))
                    throw new IllegalStateException("نام متغیر خروجی معتبر نیست.");
                if ("uuid".equals(mode)) {
                    String prefix = node.config.optString("prefix", "");
                    if (!prefix.matches("[A-Za-z0-9_-]{0,20}"))
                        throw new IllegalStateException("پیشوند شناسه معتبر نیست.");
                } else if ("random_integer".equals(mode)) {
                    Object minimum = node.config.opt("minimum");
                    Object maximum = node.config.opt("maximum");
                    if (!(minimum instanceof Number) || minimum instanceof Boolean
                            || !(maximum instanceof Number) || maximum instanceof Boolean
                            || ((Number) maximum).longValue() < ((Number) minimum).longValue()
                            || ((Number) maximum).longValue() - ((Number) minimum).longValue() > 1000000000000000L)
                        throw new IllegalStateException("بازه عدد تصادفی معتبر نیست.");
                } else if ("random_decimal".equals(mode)) {
                    double minimum = node.config.optDouble("minimum", Double.NaN);
                    double maximum = node.config.optDouble("maximum", Double.NaN);
                    int places = node.config.optInt("decimal_places", 2);
                    if (Double.isNaN(minimum) || Double.isInfinite(minimum)
                            || Double.isNaN(maximum) || Double.isInfinite(maximum)
                            || maximum < minimum || places < 0 || places > 8)
                        throw new IllegalStateException("بازه یا دقت عدد تصادفی معتبر نیست.");
                } else {
                    throw new IllegalStateException("نوع تولید مقدار معتبر نیست.");
                }
            } else if ("data.store".equals(node.kind)) {
                String operation = node.config.optString("operation");
                String collection = node.config.optString("collection");
                String scope = node.config.optString("scope");
                String recordId = node.config.optString("record_id", "");
                JSONObject dataFields = node.config.optJSONObject("fields");
                JSONObject mappings = node.config.optJSONObject("field_variables");
                if (!values("create", "get", "update", "delete", "list").contains(operation)
                        || !identifier(collection) || collection.length() > 64
                        || !values("conversation", "user", "bot").contains(scope)
                        || recordId.length() > 128
                        || (!"create".equals(operation) && !"list".equals(operation) && recordId.trim().isEmpty())
                        || dataFields == null || dataFields.length() > 32
                        || (mappings != null && mappings.length() > 32))
                    throw new IllegalStateException("تنظیمات ذخیره‌سازی اطلاعات معتبر نیست.");
                JSONObject fieldTypes = node.config.optJSONObject("field_types");
                if (fieldTypes != null) {
                    if (fieldTypes.length() > 32)
                        throw new IllegalStateException("تعداد نوع‌های فیلد بیش از حد مجاز است.");
                    java.util.Iterator<String> typeKeys = fieldTypes.keys();
                    while (typeKeys.hasNext()) {
                        String fieldName = typeKeys.next();
                        String fieldType = fieldTypes.optString(fieldName, "");
                        if (!dataFields.has(fieldName)
                                || !values("text", "number", "boolean").contains(fieldType))
                            throw new IllegalStateException("نوع یکی از فیلدهای مخزن داده معتبر نیست.");
                    }
                }
                if (!validJsonValue(dataFields, 0) || dataFields.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8).length > 16384)
                    throw new IllegalStateException("فیلدهای اطلاعات باید ساختار معتبر و حداکثر ۱۶ کیلوبایت باشند.");
                String prefix = node.config.optString("id_prefix", "");
                if (!prefix.matches("[A-Za-z0-9_-]{0,20}"))
                    throw new IllegalStateException("پیشوند شناسه معتبر نیست.");
                for (String key : new String[] {"id_variable", "result_variable"}) {
                    String name = node.config.optString(key, "");
                    if (!name.isEmpty() && (!identifier(name) || name.length() > 64 || RESERVED.contains(name)))
                        throw new IllegalStateException("نام متغیر خروجی ذخیره‌سازی معتبر نیست.");
                }
                if (mappings != null) {
                    java.util.Iterator<String> mapKeys = mappings.keys();
                    while (mapKeys.hasNext()) {
                        String source = mapKeys.next();
                        String target = mappings.optString(source, "");
                        if (!identifier(source) || source.length() > 64 || !identifier(target)
                                || target.length() > 64 || RESERVED.contains(target))
                            throw new IllegalStateException("نگاشت فیلد به متغیر معتبر نیست.");
                    }
                }
                int itemsPerMessage = node.config.optInt("items_per_message",
                        node.config.optInt("page_size", node.config.optInt("limit", 5)));
                int startPage = node.config.optInt("start_page", 1);
                if (itemsPerMessage < 1 || itemsPerMessage > 100 || startPage < 1 || startPage > 1000000)
                    throw new IllegalStateException("تعداد جایگاه در هر پیام مخزن داده معتبر نیست.");
                for (String key : new String[] {"category_field", "filter_field"}) {
                    String fieldName = node.config.optString(key, "");
                    if (!fieldName.isEmpty() && (!identifier(fieldName) || fieldName.length() > 64))
                        throw new IllegalStateException("نام فیلد دسته‌بندی یا فیلتر معتبر نیست.");
                }
                if (!values("eq", "ne", "contains").contains(node.config.optString("filter_operator", "eq"))
                        || !values("created_at", "updated_at", "id").contains(node.config.optString("sort_by", "updated_at"))
                        || !values("asc", "desc").contains(node.config.optString("sort_order", "desc")))
                    throw new IllegalStateException("تنظیمات فیلتر یا مرتب‌سازی مخزن داده معتبر نیست.");
                for (String key : new String[] {"display_template", "page_footer", "empty_template"}) {
                    String value = node.config.optString(key, "");
                    if (value.length() > 3500)
                        throw new IllegalStateException("قالب نمایش مخزن داده بیش از حد طولانی است.");
                }
                for (String key : new String[] {"previous_label", "next_label"}) {
                    String value = node.config.optString(key, "");
                    if (value.length() > 64)
                        throw new IllegalStateException("عنوان دکمه پیمایش بیش از حد طولانی است.");
                }
            } else if ("template.form_field".equals(node.kind)) {
                String key = node.config.optString("key", "");
                String label = node.config.optString("label", "");
                String type = node.config.optString("type", "");
                Object required = node.config.opt("required");
                if (!key.matches("[a-z][a-z0-9_]{0,47}") || key.length() > 48
                        || label.trim().isEmpty()
                        || label.length() > 80
                        || !values("text", "textarea", "number", "boolean", "select", "multiselect").contains(type)
                        || (required != null && !(required instanceof Boolean)))
                    throw new IllegalStateException("تنظیمات فیلد فرم شخصی‌سازی معتبر نیست.");
                if ("select".equals(type) || "multiselect".equals(type)) {
                    org.json.JSONArray options = node.config.optJSONArray("options");
                    if (options == null || options.length() < 2 || options.length() > 20)
                        throw new IllegalStateException("گزینه‌های فیلد باید بین ۲ تا ۲۰ مورد باشند.");
                }
            } else if ("template.output".equals(node.kind)) {
                String key = node.config.optString("key", "");
                String value = node.config.optString("value", "");
                if (!key.matches("[a-z][a-z0-9_]{0,47}") || value.length() > 4096)
                    throw new IllegalStateException("تنظیمات خروجی شخصی‌سازی معتبر نیست.");
            } else if ("logic.condition".equals(node.kind)) {
                String conditionType = node.config.optString("condition_type", "variable");
                if ("permission".equals(conditionType)) {
                    String permission = node.config.optString("permission");
                    if (permission.length() > 128
                            || !permission.matches("[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*"))
                        throw new IllegalStateException("نام Permission معتبر نیست.");
                } else if ("variable".equals(conditionType)) {
                    String variable = node.config.optString("variable");
                    String op = node.config.optString("operator");
                    boolean validVariable = identifier(variable)
                            || (variable.startsWith("user.") && identifier(variable.substring(5)))
                            || (variable.startsWith("bot.") && identifier(variable.substring(4)))
                            || (variable.startsWith("template.") && identifier(variable.substring(9)))
                            || (variable.startsWith("form.") && identifier(variable.substring(5)));
                    if (!validVariable || !OPERATORS.contains(op)
                            || (!values("exists", "not_exists", "is_true", "is_false",
                            "is_empty", "not_empty").contains(op)
                            && !scalar(node.config.opt("value"), false)))
                        throw new IllegalStateException("تنظیمات یکی از شرط‌ها معتبر نیست.");
                } else {
                    throw new IllegalStateException("نوع شرط معتبر نیست.");
                }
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
            } else if ("flow.repeat".equals(node.kind)) {
                int count = node.config.optInt("iterations", -1);
                if (count < 1 || count > 100)
                    throw new IllegalStateException("تعداد تکرار باید بین ۱ تا ۱۰۰ باشد.");
            } else if ("flow.while".equals(node.kind)) {
                String variable = node.config.optString("variable");
                int limit = node.config.optInt("max_iterations", -1);
                if (!(identifier(variable) || (variable.startsWith("user.") && identifier(variable.substring(5)))
                        || (variable.startsWith("bot.") && identifier(variable.substring(4))))
                        || !OPERATORS.contains(node.config.optString("operator"))
                        || limit < 1 || limit > 100)
                    throw new IllegalStateException("تنظیمات حلقه While معتبر نیست.");
            } else if ("flow.once".equals(node.kind)) {
                int interval = node.config.optInt("interval_seconds", -1);
                if (!values("user", "conversation", "bot").contains(node.config.optString("scope"))
                        || interval < 0 || interval > 2592000)
                    throw new IllegalStateException("تنظیمات اجرای یک‌باره معتبر نیست.");
            } else if ("file.project".equals(node.kind)) {
                String assetId = node.config.optString("asset_id");
                String variable = node.config.optString("variable");
                if (!assetId.matches("[a-f0-9]{64}") || !identifier(variable))
                    throw new IllegalStateException("تنظیمات فایل پروژه معتبر نیست.");
            } else if ("file.send".equals(node.kind)) {
                String fileVariable = node.config.optString("file_variable");
                boolean validFileVariable = identifier(fileVariable)
                        || (fileVariable.startsWith("user.") && identifier(fileVariable.substring(5)))
                        || (fileVariable.startsWith("bot.") && identifier(fileVariable.substring(4)));
                if (!validFileVariable)
                    throw new IllegalStateException("متغیر فایل برای ارسال معتبر نیست.");
            } else if ("file.receive".equals(node.kind)) {
                String variable = node.config.optString("variable");
                int maxBytes = node.config.optInt("max_bytes", -1);
                if (!identifier(variable) || !values("user", "conversation", "bot").contains(node.config.optString("scope"))
                        || maxBytes < 1 || maxBytes > 3145728)
                    throw new IllegalStateException("تنظیمات دریافت فایل معتبر نیست.");
            } else if ("file.inspect".equals(node.kind) || "file.exists".equals(node.kind)
                    || "file.delete".equals(node.kind)) {
                String fileVariable = node.config.optString("file_variable");
                boolean validFileVariable = identifier(fileVariable)
                        || (fileVariable.startsWith("user.") && identifier(fileVariable.substring(5)))
                        || (fileVariable.startsWith("bot.") && identifier(fileVariable.substring(4)));
                if (!validFileVariable
                        || ("file.inspect".equals(node.kind)
                        && !identifier(node.config.optString("result_variable"))))
                    throw new IllegalStateException("متغیر ارجاع فایل معتبر نیست.");
            } else if ("file.list".equals(node.kind)) {
                if (!values("user", "conversation", "bot").contains(node.config.optString("scope"))
                        || !identifier(node.config.optString("result_variable")))
                    throw new IllegalStateException("تنظیمات فهرست فایل معتبر نیست.");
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
                Set<String> authorizedIds = new HashSet<>();
                boolean invalidOperatorIds = false;
                if (!operatorSender.trim().isEmpty()) {
                    String[] rawIds = operatorSender.split("[,،;\\r\\n]+");
                    for (String rawId : rawIds) {
                        String id = rawId.trim();
                        if (id.isEmpty()) continue;
                        if (id.length() > 128 || !authorizedIds.add(id))
                            invalidOperatorIds = true;
                        if (authorizedIds.size() > 20) invalidOperatorIds = true;
                    }
                    if (authorizedIds.isEmpty()) invalidOperatorIds = true;
                }
                if (operatorChat.length() > 128 || operatorSender.length() > 2600
                        || operatorChat.trim().isEmpty() != operatorSender.trim().isEmpty()
                        || invalidOperatorIds)
                    throw new IllegalStateException("شناسه گفت‌وگوی پشتیبانی یا فهرست اپراتورهای مجاز معتبر نیست.");
            }
        }

        for (GraphDocument.Node node : nodes.values()) {
            JSONObject config = node.config;
            if ("group.moderate_message".equals(node.kind)) {
                String[] booleanKeys = {"link_filter", "keyword_filter", "log_activity"};
                for (String key : booleanKeys) {
                    if (config.has(key) && !(config.opt(key) instanceof Boolean))
                        throw new IllegalStateException("تنظیم «" + key + "» معتبر نیست.");
                }
                String[] numericKeys = {"slow_mode_seconds", "flood_window_seconds", "flood_max_messages", "duplicate_window_seconds", "max_repeats", "warning_limit", "report_retention_days"};
                int[] limits = {3600, 120, 100, 3600, 100, 100, 365};
                for (int i = 0; i < numericKeys.length; i++) {
                    int value = config.optInt(numericKeys[i], i == 2 ? 5 : i == 4 ? 3 : i == 6 ? 30 : 0);
                    if (value < (i == 2 ? 2 : i == 4 || i == 6 ? 1 : 0) || value > limits[i])
                        throw new IllegalStateException("مقدار «" + numericKeys[i] + "» معتبر نیست.");
                }
                String action = config.optString("warning_action", "warn");
                if (!"warn".equals(action) && !"ban".equals(action))
                    throw new IllegalStateException("اقدام سیستم اخطار معتبر نیست.");
                if (config.optString("keywords", "").length() > 8000
                        || config.optString("warning_text", "").length() > MAX_MESSAGE_CHARS)
                    throw new IllegalStateException("متن تنظیمات مدیریت گروه بیش از حد طولانی است.");
            } else if ("group.slow_mode".equals(node.kind)) {
                int seconds = config.optInt("seconds", -1);
                if (seconds < 1 || seconds > 3600)
                    throw new IllegalStateException("مدت محدودیت سرعت باید بین ۱ تا ۳۶۰۰ ثانیه باشد.");
            } else if ("group.check_admin".equals(node.kind)) {
                String userId = config.optString("user_id", "");
                if (!userId.isEmpty() && userId.length() > 256)
                    throw new IllegalStateException("شناسه کاربر برای بررسی مدیر گروه معتبر نیست.");
            } else if ("group.delete_message".equals(node.kind)) {
                String messageId = config.optString("message_id", "");
                if (!messageId.isEmpty() && messageId.length() > 256)
                    throw new IllegalStateException("شناسه پیام برای حذف معتبر نیست.");
            } else if ("group.ban_member".equals(node.kind)
                    || "group.unban_member".equals(node.kind)) {
                String userId = config.optString("user_id", "").trim();
                if (userId.isEmpty() || userId.length() > 256)
                    throw new IllegalStateException("شناسه عضو گروه برای مسدودسازی یا آزادسازی معتبر نیست.");
            } else if ("group.get_member".equals(node.kind)) {
                String userId = config.optString("user_id", "").trim();
                String result = config.optString("result_variable", "").trim();
                if (userId.isEmpty() || userId.length() > 256
                        || !identifier(result) || result.length() > 64 || RESERVED.contains(result))
                    throw new IllegalStateException("تنظیمات دریافت اطلاعات عضو گروه معتبر نیست.");
            } else if ("group.member_count".equals(node.kind)
                    || "group.get_administrators".equals(node.kind)) {
                String result = config.optString("result_variable", "").trim();
                if (!identifier(result) || result.length() > 64 || RESERVED.contains(result))
                    throw new IllegalStateException("نام متغیر نتیجه اطلاعات گروه معتبر نیست.");
            }
        }

        for (GraphDocument.Node node : nodes.values()) {
            if (!"file.project".equals(node.kind)) continue;
            String assetId = node.config.optString("asset_id");
            boolean found = false;
            for (int i = 0; i < graph.projectFiles.length(); i++) {
                org.json.JSONObject asset = graph.projectFiles.optJSONObject(i);
                if (asset != null && assetId.equals(asset.optString("assetId"))) {
                    found = true;
                    break;
                }
            }
            if (!found)
                throw new IllegalStateException("یکی از بلوک‌ها به فایل پروژه‌ای ناموجود اشاره می‌کند.");
        }

        boolean customizationWorkflow = false;
        for (GraphDocument.Node node : nodes.values()) {
            if ("template.form_field".equals(node.kind) || "template.output".equals(node.kind)) {
                customizationWorkflow = true;
                break;
            }
        }
        // Form.* references belong to the isolated nested workflow namespace.
        // Its complete symbol validation is performed by BotEngine when packaging.
        if (validateVariables && !customizationWorkflow) {
            List<GraphDocument.Node> symbolNodes = new ArrayList<>(nodes.values());
            // The customization container is intentionally disconnected from the
            // executable graph, but its declared outputs are visible to main-flow text.
            for (GraphDocument.Node candidate : graph.nodes) {
                if ("template.customization".equals(candidate.kind))
                    symbolNodes.add(candidate);
            }
            VariableRegistry.validate(symbolNodes);
        }

        if (triggers != 1 || !nodes.containsKey(graph.entryNodeId)
                || !"trigger.message".equals(nodes.get(graph.entryNodeId).kind))
            throw new IllegalStateException("ربات باید دقیقاً یک نقطه شروع داشته باشد.");

        for (GraphDocument.Edge edge : graph.edges) {
            if (edge.to.equals(graph.entryNodeId))
                throw new IllegalStateException("نقطه شروع نمی‌تواند ورودی اتصال داشته باشد.");
            if (!reachable.contains(edge.from) || !reachable.contains(edge.to)) continue;
            if (!nodes.containsKey(edge.from) || !nodes.containsKey(edge.to))
                throw new IllegalStateException("یکی از اتصال‌ها به بلوک ناموجود اشاره می‌کند.");
            GraphDocument.Node source = nodes.get(edge.from);
            Set<String> allowed;
            if ("logic.condition".equals(source.kind)) allowed = values("true", "false");
            else if ("input.capture".equals(source.kind)) allowed = values("captured", "waiting", "invalid", "exhausted");
            else if ("flow.repeat".equals(source.kind) || "flow.while".equals(source.kind)) allowed = values("body", "done");
            else if ("flow.once".equals(source.kind)) allowed = values("proceed", "skipped");
            else if ("file.receive".equals(source.kind) || "file.list".equals(source.kind)) allowed = values("success", "failed");
            else if ("file.project".equals(source.kind)) allowed = values("success", "not_found");
            else if ("file.send".equals(source.kind)) allowed = values("sent", "failed");
            else if ("file.inspect".equals(source.kind)) allowed = values("success", "not_found");
            else if ("file.exists".equals(source.kind)) allowed = values("exists", "missing");
            else if ("file.delete".equals(source.kind)) allowed = values("deleted", "not_found");
            else if ("support.ticket_lookup".equals(source.kind)) allowed = values("found", "not_found");
            else if ("support.ticket_update".equals(source.kind)) allowed = values("updated", "not_found");
            else if ("support.handoff".equals(source.kind)) allowed = values("sent", "unconfigured");
            else if ("group.check_admin".equals(source.kind)) allowed = values("true", "false");
            else if ("group.slow_mode".equals(source.kind)) allowed = values("allowed", "limited");
            else if ("data.record".equals(source.kind)) allowed = values("success", "not_found");
            else if ("data.store".equals(source.kind)) allowed = values("success", "not_found");
            else allowed = "flow.end".equals(source.kind)
                    ? Collections.emptySet() : Collections.singleton("next");
            if (!allowed.contains(edge.output) || !outputs.get(edge.from).add(edge.output))
                throw new IllegalStateException("یکی از اتصال‌ها اشتباه یا تکراری است.");
            adjacency.get(edge.from).add(edge.to);
        }

        // Outputs may remain unconnected: reaching an unconnected output is a natural path end.
        // The editor warns about detached nodes; the package compiler exports only entry-reachable nodes.

        Set<String> visited = new HashSet<>();
        visit(graph.entryNodeId, adjacency, nodes, new ArrayList<>(), visited);
    }

    private static void visit(String id, Map<String, Set<String>> adjacency,
                              Map<String, GraphDocument.Node> nodes,
                              java.util.List<String> stack, Set<String> visited) {
        int cycleAt = stack.indexOf(id);
        if (cycleAt >= 0) {
            boolean bounded = false;
            for (int i = cycleAt; i < stack.size(); i++) {
                String kind = nodes.get(stack.get(i)).kind;
                if ("flow.repeat".equals(kind) || "flow.while".equals(kind)) {
                    bounded = true;
                    break;
                }
            }
            if (!bounded)
                throw new IllegalStateException("هر حلقه باید از بلوک Repeat یا While محدود عبور کند.");
            return;
        }
        if (visited.contains(id)) return;
        stack.add(id);
        for (String next : adjacency.get(id)) visit(next, adjacency, nodes, stack, visited);
        stack.remove(stack.size() - 1);
        visited.add(id);
    }
}