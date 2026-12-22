package com.azrael.nexora.graph;

import org.json.JSONArray;
import org.json.JSONObject;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Internal variable/type contract used by the visual editor and graph validator. */
public final class VariableRegistry {
    private static final Pattern TEMPLATE =
            Pattern.compile("\\{\\{\\s*([A-Za-z_][A-Za-z0-9_.]*)\\s*\\}\\}");
    private static final Pattern NUMERIC_TEMPLATE =
            Pattern.compile("\\{\\{\\s*((?:(?:user|bot|template)\\.)?[A-Za-z_][A-Za-z0-9_]*)\\s*\\}\\}");
    private static final Set<String> TYPES = set(
            "any", "text", "number", "boolean", "file_ref", "file_info", "file_list"
    );
    private static final Set<String> SYSTEM_NAMES = set(
            "message_text", "button_id", "chat_id", "sender_id", "message_id",
            "store_found", "store_id", "store_count", "store_page", "store_pages", "store_total"
    );

    public static final class Definition {
        public final String name;
        public final String valueType;
        public final String scope;
        public final String label;

        Definition(String name, String valueType, String scope, String label) {
            this.name = name;
            this.valueType = valueType;
            this.scope = scope;
            this.label = label;
        }
    }

    private final Map<String, Definition> definitions = new LinkedHashMap<>();

    private VariableRegistry() { }

    private static Set<String> set(String... values) {
        Set<String> result = new HashSet<>();
        java.util.Collections.addAll(result, values);
        return result;
    }

    private static String qualified(String name, String scope) {
        String value = name == null ? "" : name.trim();
        if ("user".equals(scope)) return value.startsWith("user.") ? value : "user." + value;
        if ("bot".equals(scope)) return value.startsWith("bot.") ? value : "bot." + value;
        if ("template".equals(scope)) return value.startsWith("template.") ? value : "template." + value;
        return value;
    }

    private static boolean validName(String name) {
        if (name == null || name.isEmpty()) return false;
        String base = name.startsWith("user.") ? name.substring(5)
                : (name.startsWith("bot.") ? name.substring(4)
                : (name.startsWith("template.") ? name.substring(9) : name));
        return base.matches("[A-Za-z_][A-Za-z0-9_]*");
    }

    private void add(String rawName, String type, String scope, String label,
                     String nodeId, boolean declaration, boolean strict) {
        String name = qualified(rawName, scope);
        if (!validName(name) || !TYPES.contains(type))
            throw new IllegalStateException(nodeId + ": تعریف متغیر معتبر نیست: " + rawName);
        if (SYSTEM_NAMES.contains(name) && !"system".equals(scope))
            throw new IllegalStateException("نام متغیر سیستمی قابل استفاده مجدد نیست: " + name);

        Definition previous = definitions.get(name);
        if (previous != null) {
            if (strict && !"system".equals(previous.scope) && !"system".equals(scope)
                    && !previous.scope.equals(scope))
                throw new IllegalStateException("متغیر «" + name + "» دو محدودهٔ متفاوت دارد.");
            if (strict && !previous.valueType.equals(type)
                    && !"any".equals(previous.valueType) && !"any".equals(type))
                throw new IllegalStateException("نوع متغیر «" + name + "» در بلوک‌ها یکسان نیست.");
            // Multiple reachable blocks may initialize or update the same variable
            // on separate branches. A repeated assignment is not a duplicate symbol.
            if ("any".equals(previous.valueType) && !"any".equals(type))
                definitions.put(name, new Definition(name, type, scope, label));
            return;
        }
        definitions.put(name, new Definition(name, type, scope, label));
        // Any supported writer establishes the symbol, independent of its
        // runtime "only if unset" behavior.
    }

    private static String outputTypeForInput(String inputType) {
        return "number".equals(inputType) ? "number" : "text";
    }

    private static String variableLabel(String kind, String name, String type) {
        String typeLabel;
        switch (type) {
            case "number": typeLabel = "عدد"; break;
            case "boolean": typeLabel = "درست/نادرست"; break;
            case "file_ref": typeLabel = "ارجاع فایل"; break;
            case "file_info": typeLabel = "اطلاعات فایل"; break;
            case "file_list": typeLabel = "فهرست فایل"; break;
            case "any": typeLabel = "سیستمی"; break;
            default: typeLabel = "متن";
        }
        return kind + ": " + name + " · " + typeLabel;
    }

    private static void addSupportOutputs(VariableRegistry registry, GraphDocument.Node node, boolean strict) {
        String id = node.id;
        switch (node.kind) {
            case "support.ticket_create":
                registry.add("ticket_id", "text", "temporary", "شناسه درخواست", id, false, strict);
                registry.add("ticket_status", "text", "temporary", "وضعیت درخواست", id, false, strict);
                registry.add("ticket_found", "boolean", "temporary", "نتیجه درخواست", id, false, strict);
                break;
            case "support.ticket_lookup":
                for (String name : new String[] {"ticket_id", "ticket_subject", "ticket_description",
                        "ticket_category", "ticket_status", "ticket_status_label", "ticket_created_at",
                        "ticket_updated_at", "ticket_history"})
                    registry.add(name, "text", "temporary", "اطلاعات درخواست", id, false, strict);
                registry.add("ticket_found", "boolean", "temporary", "نتیجه درخواست", id, false, strict);
                break;
            case "support.ticket_update":
                registry.add("ticket_status", "text", "temporary", "وضعیت درخواست", id, false, strict);
                registry.add("ticket_status_label", "text", "temporary", "وضعیت درخواست", id, false, strict);
                break;
            case "support.handoff":
                registry.add("handoff_status", "text", "temporary", "وضعیت ارجاع", id, false, strict);
                break;
        }
    }

    private static VariableRegistry build(Collection<GraphDocument.Node> nodes, boolean strict) {
        VariableRegistry registry = new VariableRegistry();
        for (String name : SYSTEM_NAMES)
            registry.add(name, "any", "system", "متغیر سیستمی: " + name, "system", false, strict);

        for (GraphDocument.Node node : nodes) {
            JSONObject config = node.config;
            switch (node.kind) {
                case "data.set_variable": {
                    String scope = config.optString("scope", "temporary");
                    String type = config.optString("value_type", "text");
                    String name = config.optString("name");
                    registry.add(name, type, scope,
                            variableLabel("متغیر", ("user".equals(scope) ? "user." :
                                    ("bot".equals(scope) ? "bot." : "")) + name, type),
                            node.id, config.optBoolean("only_if_unset", true), strict);
                    if (strict) validateLiteral(config.optString("value"), type, node.id);
                    break;
                }
                case "data.set_conversation":
                    registry.add(config.optString("key"), "text", "conversation",
                            variableLabel("حافظه گفتگو", config.optString("key"), "text"),
                            node.id, true, strict);
                    break;
                case "input.capture": {
                    String type = outputTypeForInput(config.optString("input_type", "text"));
                    registry.add(config.optString("variable"), type, "conversation",
                            variableLabel("ورودی کاربر", config.optString("variable"), type),
                            node.id, true, strict);
                    break;
                }
                case "time.now":
                case "time.format":
                case "time.diff": {
                    String result = config.optString("result_variable");
                    String type = "time.diff".equals(node.kind) ? "number" : "text";
                    registry.add(result, type, "temporary",
                            variableLabel("خروجی زمان", result, type), node.id, false, strict);
                    break;
                }
                case "value.generate": {
                    String result = config.optString("result_variable");
                    String mode = config.optString("mode", "uuid");
                    String type = mode.startsWith("random_") ? "number" : "text";
                    registry.add(result, type, "temporary",
                            variableLabel("مقدار تولیدشده", result, type), node.id, false, strict);
                    break;
                }
                case "data.store": {
                    String idName = config.optString("id_variable");
                    if (!idName.isEmpty())
                        registry.add(idName, "text", "temporary",
                                variableLabel("شناسه اطلاعات", idName, "text"), node.id, false, strict);
                    String resultName = config.optString("result_variable");
                    if (!resultName.isEmpty())
                        registry.add(resultName, "any", "temporary",
                                variableLabel("اطلاعات ذخیره‌شده", resultName, "any"), node.id, false, strict);
                    JSONObject mappings = config.optJSONObject("field_variables");
                    if (mappings != null) {
                        java.util.Iterator<String> keys = mappings.keys();
                        while (keys.hasNext()) {
                            String target = mappings.optString(keys.next());
                            if (!target.isEmpty())
                                registry.add(target, "any", "temporary",
                                        variableLabel("فیلد ذخیره‌شده", target, "any"), node.id, false, strict);
                        }
                    }
                    break;
                }
                case "file.receive": {
                    String scope = config.optString("scope", "conversation");
                    String name = config.optString("variable");
                    registry.add(name, "file_ref", scope,
                            variableLabel("فایل دریافتی", qualified(name, scope), "file_ref"),
                            node.id, false, strict);
                    break;
                }
                case "file.project":
                    registry.add(config.optString("variable"), "file_ref", "bot",
                            variableLabel("فایل پروژه", "bot." + config.optString("variable"), "file_ref"),
                            node.id, false, strict);
                    break;
                case "file.list": {
                    String scope = config.optString("scope", "conversation");
                    String name = config.optString("result_variable");
                    registry.add(name, "file_list", scope,
                            variableLabel("فهرست فایل", qualified(name, scope), "file_list"),
                            node.id, false, strict);
                    break;
                }
                case "file.inspect":
                    registry.add(config.optString("result_variable"), "file_info", "temporary",
                            variableLabel("اطلاعات فایل", config.optString("result_variable"), "file_info"),
                            node.id, false, strict);
                    break;
                case "file.send":
                case "file.exists":
                case "file.delete": {
                    String rawName = config.optString("file_variable");
                    String scope = rawName.startsWith("user.") ? "user"
                            : (rawName.startsWith("bot.") ? "bot" : "conversation");
                    registry.add(rawName, "file_ref", scope,
                            variableLabel("ارجاع فایل", rawName, "file_ref"),
                            node.id, false, strict);
                    break;
                }
                case "template.customization": {
                    JSONObject innerGraph = config.optJSONObject("graph");
                    JSONArray innerNodes = innerGraph == null ? null : innerGraph.optJSONArray("nodes");
                    if (innerNodes != null) {
                        for (int i = 0; i < innerNodes.length(); i++) {
                            JSONObject inner = innerNodes.optJSONObject(i);
                            if (inner == null || !"template.output".equals(inner.optString("kind"))) continue;
                            JSONObject output = inner.optJSONObject("config");
                            if (output == null) continue;
                            String key = output.optString("key", "");
                            if (!key.isEmpty())
                                registry.add("template." + key, "text", "template",
                                        variableLabel("خروجی شخصی‌سازی", "template." + key, "text"),
                                        node.id, false, strict);
                        }
                    } else {
                        // Backward compatibility for the original schema-only manifest.
                        JSONObject schema = config.optJSONObject("schema");
                        JSONArray fields = schema == null ? null : schema.optJSONArray("fields");
                        if (fields != null) {
                            for (int i = 0; i < fields.length(); i++) {
                                JSONObject item = fields.optJSONObject(i);
                                if (item == null) continue;
                                String key = item.optString("key", "");
                                if (!key.isEmpty())
                                    registry.add("template." + key, "any", "template",
                                            variableLabel("تنظیم قالب", "template." + key, "any"),
                                            node.id, true, strict);
                            }
                        }
                    }
                    break;
                }
                case "data.record": {
                    registry.add("record_found", "boolean", "temporary", "نتیجه رکورد", node.id, false, strict);
                    registry.add("record_id", "text", "temporary", "شناسه رکورد", node.id, false, strict);
                    String result = config.optString("result_variable");
                    if (!result.isEmpty())
                        registry.add(result, "any", "temporary", "خروجی قدیمی", node.id, false, strict);
                    JSONObject mappings = config.optJSONObject("field_variables");
                    if (mappings != null) {
                        java.util.Iterator<String> keys = mappings.keys();
                        while (keys.hasNext()) {
                            String target = mappings.optString(keys.next());
                            if (!target.isEmpty())
                                registry.add(target, "any", "temporary", "خروجی قدیمی", node.id, false, strict);
                        }
                    }
                    break;
                }
                default:
                    addSupportOutputs(registry, node, strict);
                    break;
            }
        }
        return registry;
    }

    public static String[][] choices(Collection<GraphDocument.Node> nodes) {
        VariableRegistry registry = build(nodes, false);
        List<String> codes = new ArrayList<>();
        List<String> labels = new ArrayList<>();
        for (Definition item : registry.definitions.values()) {
            codes.add(item.name);
            labels.add(item.label);
        }
        return new String[][] {codes.toArray(new String[0]), labels.toArray(new String[0])};
    }

    public static void validate(Collection<GraphDocument.Node> nodes) {
        VariableRegistry registry = build(nodes, true);
        for (GraphDocument.Node node : nodes) {
            JSONObject config = node.config;
            if ("logic.condition".equals(node.kind)) {
                registry.validateCondition(config.optString("variable"),
                        config.optString("operator"), node.id);
            } else if ("flow.while".equals(node.kind)) {
                registry.validateCondition(config.optString("variable"),
                        config.optString("operator"), node.id);
            } else if ("data.modify_variable".equals(node.kind)) {
                String name = config.optString("name");
                String scope = config.optString("scope", "temporary");
                String operation = config.optString("operation", "");
                if ("delete".equals(operation)) {
                    Definition definition = registry.get(name);
                    if (definition == null)
                        throw new IllegalStateException(node.id + ": متغیر برای حذف تعریف نشده است.");
                    if (!scope.equals(definition.scope))
                        throw new IllegalStateException(node.id + ": محدودهٔ حذف با محدودهٔ متغیر یکسان نیست.");
                } else {
                    registry.require(name, "number", node.id);
                    Definition definition = registry.get(name);
                    if (definition == null || !scope.equals(definition.scope))
                        throw new IllegalStateException(node.id + ": محدودهٔ عملیات با محدودهٔ متغیر یکسان نیست.");
                    registry.validateNumericOperand(config.optString("value", ""), node.id);
                }
            } else if ("file.send".equals(node.kind) || "file.inspect".equals(node.kind)
                    || "file.exists".equals(node.kind) || "file.delete".equals(node.kind)) {
                registry.require(config.optString("file_variable"), "file_ref", node.id);
            } else if ("support.ticket_create".equals(node.kind)) {
                registry.require(config.optString("subject_variable"), "text", node.id);
                registry.require(config.optString("description_variable"), "text", node.id);
            }

            for (String field : new String[] {"text", "value", "prompt", "invalid_message",
                    "subject", "description"}) {
                String value = config.optString(field, "");
                if (value.contains("{{")) registry.validateTemplate(value, node.id);
            }
        }
    }

    private static void validateLiteral(String value, String type, String nodeId) {
        if (value.contains("{{")) return;
        try {
            if ("number".equals(type)) {
                if (!new BigDecimal(value.trim()).toString().isEmpty()) return;
            } else if ("boolean".equals(type)) {
                String normalized = value.trim().toLowerCase(java.util.Locale.ROOT);
                if (set("true", "false", "1", "0").contains(normalized)) return;
            } else {
                return;
            }
        } catch (RuntimeException ignored) { }
        throw new IllegalStateException(nodeId + ": مقدار ثابت با نوع متغیر سازگار نیست.");
    }

    private Definition get(String name) {
        return definitions.get(name);
    }

    private void require(String name, String expectedType, String nodeId) {
        Definition definition = get(name);
        if (definition == null)
            throw new IllegalStateException(nodeId + ": متغیر «" + name + "» تعریف نشده است.");
        if (!"any".equals(definition.valueType) && !expectedType.equals(definition.valueType))
            throw new IllegalStateException(nodeId + ": متغیر «" + name + "» از نوع " + definition.valueType
                    + " است، درحالی‌که " + expectedType + " لازم است.");
    }

    private void validateNumericOperand(String raw, String nodeId) {
        String value = raw == null ? "" : raw.trim();
        Matcher matcher = NUMERIC_TEMPLATE.matcher(value);
        if (matcher.matches()) {
            Definition definition = definitions.get(matcher.group(1));
            if (definition != null && !"number".equals(definition.valueType)
                    && !"any".equals(definition.valueType))
                throw new IllegalStateException(nodeId + ": مقدار ارجاع‌شده برای عملیات عددی نیست.");
            return;
        }
        if (value.contains("{{") || value.contains("}}"))
            throw new IllegalStateException(nodeId + ": مقدار عملیات باید عدد یا یک متغیر کامل باشد.");
        try {
            new BigDecimal(value);
        } catch (RuntimeException error) {
            throw new IllegalStateException(nodeId + ": مقدار عملیات باید عددی باشد.");
        }
    }

    private void validateCondition(String name, String operator, String nodeId) {
        Definition definition = get(name);
        if (definition == null) {
            if ("exists".equals(operator) || "not_exists".equals(operator)) return;
            throw new IllegalStateException(nodeId + ": متغیر شرط «" + name + "» تعریف نشده است.");
        }
        String type = definition.valueType;
        if ("any".equals(type) || "exists".equals(operator) || "not_exists".equals(operator)
                || "eq".equals(operator) || "ne".equals(operator)
                || "is_empty".equals(operator) || "not_empty".equals(operator)) return;
        boolean compatible =
                ("number".equals(type) && set("gt", "gte", "lt", "lte").contains(operator))
                || ("boolean".equals(type) && set("is_true", "is_false").contains(operator))
                || ("text".equals(type) && set("contains", "not_contains", "starts_with", "ends_with").contains(operator));
        if (!compatible)
            throw new IllegalStateException(nodeId + ": عملگر «" + operator + "» با نوع " + type
                    + " متغیر «" + name + "» سازگار نیست.");
    }

    private void validateTemplate(String value, String nodeId) {
        // Persistent values and opaque file references may be rendered in text.
        // Runtime owns actual value resolution for templates.
        TEMPLATE.matcher(value).find();
    }
}
