package com.azrael.nexora;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.os.Bundle;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import com.azrael.nexora.graph.GraphCanvasView;
import com.azrael.nexora.graph.GraphDocument;
import com.azrael.nexora.graph.GraphValidator;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Independent visual editor embedded in a developer-only customization container.
 * The graph is returned to the parent editor as an NXB customization manifest.
 */
public final class TemplateCustomizationActivity extends Activity {
    public static final String EXTRA_GRAPH_JSON = "nexora.template.graph";
    public static final String EXTRA_RESULT_GRAPH_JSON = "nexora.template.result_graph";

    private GraphDocument graph;
    private GraphCanvasView canvas;
    private TextView status;
    private EditText titleField;
    private EditText descriptionField;
    private boolean darkMode = true;

    private interface ConfigSaver { void save() throws Exception; }

    private static final String[] FIELD_TYPE_LABELS = {
            "متن کوتاه", "متن چندخطی", "عدد", "بله / خیر", "انتخاب یک گزینه", "انتخاب چند گزینه"
    };
    private static final String[] FIELD_TYPE_CODES = {
            "text", "textarea", "number", "boolean", "select", "multiselect"
    };
    private static final String[] OPERATOR_LABELS = {
            "برابر است با", "برابر نیست با", "شامل می‌شود", "شامل نمی‌شود",
            "شروع می‌شود با", "پایان می‌یابد با", "خالی است", "خالی نیست",
            "بزرگ‌تر از", "بزرگ‌تر یا برابر", "کوچک‌تر از", "کوچک‌تر یا برابر",
            "وجود دارد", "وجود ندارد", "درست است", "نادرست است"
    };
    private static final String[] OPERATOR_CODES = {
            "eq", "ne", "contains", "not_contains", "starts_with", "ends_with",
            "is_empty", "not_empty", "gt", "gte", "lt", "lte",
            "exists", "not_exists", "is_true", "is_false"
    };

    /** A fresh customization container starts with only its independent Start node. */
    public static JSONObject createDefaultGraphJson() throws Exception {
        GraphDocument starter = new GraphDocument();
        GraphValidator.validate(starter);
        JSONObject document = starter.toProjectJson();
        document.put("customizationTitle", "تنظیمات ربات");
        document.put("customizationDescription", "");
        return document;
    }

    @Override
    protected void onCreate(Bundle state) {
        darkMode = getSharedPreferences("nexora_preferences", MODE_PRIVATE)
                .getBoolean("dark_mode", true);
        int themeId = getResources().getIdentifier(
                darkMode ? "AppThemeDark" : "AppThemeLight", "style", getPackageName());
        setTheme(themeId != 0 ? themeId : (darkMode
                ? android.R.style.Theme_Material_NoActionBar
                : android.R.style.Theme_Material_Light_NoActionBar));
        super.onCreate(state);

        try {
            graph = new GraphDocument();
            String raw = state == null ? getIntent().getStringExtra(EXTRA_GRAPH_JSON)
                    : state.getString("template_graph_json");
            if (raw != null && !raw.trim().isEmpty())
                graph = GraphDocument.fromProjectJson(new JSONObject(raw));
        } catch (Exception error) {
            graph = new GraphDocument();
            toast("گراف شخصی‌سازی باز نشد: " + error.getMessage());
        }
        buildScreen();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        try { outState.putString("template_graph_json", graph.toProjectJson().toString()); }
        catch (Exception ignored) { }
        super.onSaveInstanceState(outState);
    }

    private void buildScreen() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(10), dp(8), dp(10), dp(8));
        root.setBackground(NexoraVisuals.backdrop(this, NexoraVisuals.GROUP_TEAL));

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(8), dp(6), dp(8), dp(6));
        header.setBackground(NexoraVisuals.header(this, NexoraVisuals.GROUP_TEAL));
        TextView heading = text("محفظهٔ شخصی‌سازی", 18, colorText(), true);
        header.addView(heading, new LinearLayout.LayoutParams(0, -2, 1f));
        Button save = button("ذخیره", true);
        save.setOnClickListener(v -> saveAndReturn());
        header.addView(save, new LinearLayout.LayoutParams(dp(96), dp(44)));
        Button cancel = button("بستن", false);
        LinearLayout.LayoutParams cancelParams = new LinearLayout.LayoutParams(dp(76), dp(44));
        cancelParams.setMarginStart(dp(6));
        header.addView(cancel, cancelParams);
        cancel.setOnClickListener(v -> confirmDiscard());
        root.addView(header);

        LinearLayout meta = new LinearLayout(this);
        meta.setOrientation(LinearLayout.VERTICAL);
        meta.setPadding(dp(10), dp(7), dp(10), dp(7));
        meta.setBackground(roundRect(colorCard(), colorBorder(), 14));
        titleField = field("عنوان فرمی که مالک ربات می‌بیند",
                getIntentGraphString("customizationTitle", "تنظیمات ربات"));
        descriptionField = field("توضیح کوتاه برای مالک ربات",
                getIntentGraphString("customizationDescription", ""));
        meta.addView(text("مشخصات فرم مالک", 12, colorAccent(), true));
        meta.addView(titleField);
        meta.addView(descriptionField);
        LinearLayout.LayoutParams metaParams = new LinearLayout.LayoutParams(-1, -2);
        metaParams.topMargin = dp(8);
        root.addView(meta, metaParams);

        status = text("این گراف شروع مستقل دارد. ورودی‌های فرم، شرط‌ها و خروجی‌های نهایی را اینجا بساز.", 11, colorMuted(), false);
        canvas = new GraphCanvasView(this, graph);
        canvas.setDarkMode(darkMode);
        canvas.setWorkspaceAccent(NexoraVisuals.GROUP_TEAL);
        canvas.setUnreachableNodeIds(graph.unreachableNodeIds());
        canvas.setSelectionListener(node -> {
            if (node == null) {
                status.setText("یک بلوک یا نقطهٔ شروع را برای تعیین محل درج انتخاب کن.");
                return;
            }
            graph.setInsertionTarget(node.id);
            status.setText("«" + label(node.kind) + "» انتخاب شد؛ بلوک بعدی در همین مسیر درج می‌شود.");
        });
        canvas.setOutputSelectionListener((node, output) -> {
            try {
                graph.setInsertionTarget(node.id, output);
                status.setText("خروجی «" + outputLabel(output) + "» انتخاب شد؛ بلوک بعدی در این شاخه درج می‌شود.");
            } catch (RuntimeException error) {
                status.setText(error.getMessage());
            }
        });
        canvas.setEdgeSelectionListener((source, output, target) -> {
            try {
                graph.setInsertionTarget(source.id, output);
                status.setText("مسیر «" + outputLabel(output) + "» انتخاب شد؛ بلوک بعدی در این اتصال درج می‌شود.");
            } catch (RuntimeException error) {
                status.setText(error.getMessage());
            }
        });
        canvas.setConnectionListener((success, message) -> {
            if (success) changed(message == null ? "اتصال گراف تغییر کرد." : message);
            else status.setText(message == null ? "اتصال انجام نشد." : message);
        });
        canvas.setGraphChangedListener(() -> changed("موقعیت بلوک تغییر کرد."));
        canvas.setNodeActionListener(this::showNodeMenu);
        LinearLayout.LayoutParams canvasParams = new LinearLayout.LayoutParams(-1, 0, 1f);
        canvasParams.topMargin = dp(8);
        canvasParams.bottomMargin = dp(8);
        root.addView(canvas, canvasParams);

        status.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
        status.setMaxLines(2);
        status.setPadding(dp(12), dp(6), dp(12), dp(6));
        status.setBackground(roundRect(colorCard(), colorBorder(), 12));
        root.addView(status, new LinearLayout.LayoutParams(-1, dp(42)));

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setPadding(0, dp(7), 0, 0);
        addActionButton(actions, "فیلد فرم", () -> addTemplateField());
        addActionButton(actions, "شرط", () -> addTemplateCondition());
        addActionButton(actions, "متغیر محلی", () -> addLocalVariable());
        addActionButton(actions, "خروجی", () -> addTemplateOutput());
        root.addView(actions, new LinearLayout.LayoutParams(-1, dp(58)));

        setContentView(root);
        NexoraMotion.revealChildren(root);
        getWindow().setStatusBarColor(colorBackground());
        getWindow().setNavigationBarColor(colorBackground());
        getWindow().getDecorView().setSystemUiVisibility(
                darkMode ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        canvas.post(() -> canvas.fitToContentAnimated());
        refreshDiagnostics("ویرایشگر داخلی آماده است.");
    }

    private String getIntentGraphString(String key, String fallback) {
        try {
            String raw = getIntent().getStringExtra(EXTRA_GRAPH_JSON);
            if (raw == null) return fallback;
            return new JSONObject(raw).optString(key, fallback);
        } catch (Exception ignored) {
            return fallback;
        }
    }

    private void addActionButton(LinearLayout bar, String title, Runnable action) {
        Button item = button(title, "فیلد فرم".equals(title) || "خروجی".equals(title));
        item.setTextSize(11);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -1, 1f);
        params.setMarginStart(dp(3));
        params.setMarginEnd(dp(3));
        bar.addView(item, params);
        item.setOnClickListener(v -> action.run());
    }

    private void addTemplateField() {
        showTemplateFieldForm(null);
    }

    private void showTemplateFieldForm(JSONObject existing) {
        LinearLayout fields = formContainer();
        EditText key = addField(fields, "شناسه داخلی فیلد (لاتین و snake_case)",
                existing == null ? "customer_name" : existing.optString("key"));
        EditText label = addField(fields, "عنوان نمایشی برای مالک ربات",
                existing == null ? "نام مشتری" : existing.optString("label"));
        Spinner type = spinner(FIELD_TYPE_LABELS);
        String existingType = existing == null ? "text" : existing.optString("type", "text");
        type.setSelection(Math.max(0, indexOf(FIELD_TYPE_CODES, existingType)));
        fields.addView(fieldLabel("نوع ورودی"));
        fields.addView(type, spinnerParams());

        CheckBox required = new CheckBox(this);
        required.setText("این فیلد اجباری است");
        required.setTextColor(colorText());
        required.setChecked(existing != null && existing.optBoolean("required", false));
        fields.addView(required);
        EditText description = addField(fields, "توضیح فیلد (اختیاری)",
                existing == null ? "" : existing.optString("description", ""));
        EditText placeholder = addField(fields, "متن راهنما (اختیاری)",
                existing == null ? "" : existing.optString("placeholder", ""));
        EditText defaultValue = addField(fields, "مقدار پیش‌فرض",
                existing == null ? "" : existing.optString("default", ""));
        EditText minLength = addField(fields, "حداقل طول متن (اختیاری)",
                existing == null ? "0" : String.valueOf(existing.optInt("min_length", 0)));
        EditText maxLength = addField(fields, "حداکثر طول متن",
                existing == null ? "160" : String.valueOf(existing.optInt("max_length", 160)));
        EditText minimum = addField(fields, "حداقل عدد (فقط نوع عدد، اختیاری)",
                existing == null || !existing.has("min") ? "" : String.valueOf(existing.opt("min")));
        EditText maximum = addField(fields, "حداکثر عدد (فقط نوع عدد، اختیاری)",
                existing == null || !existing.has("max") ? "" : String.valueOf(existing.opt("max")));
        EditText options = addMultilineField(fields, "گزینه‌ها؛ هر خط به‌شکل value|عنوان",
                optionsText(existing));
        TextView note = text("برای انتخابی‌ها حداقل دو گزینه وارد کن. مقدار سمت چپ در متغیر form.* ذخیره می‌شود.", 10, colorMuted(), false);
        fields.addView(note);

        Runnable refresh = () -> {
            String kind = FIELD_TYPE_CODES[Math.max(0,
                    Math.min(type.getSelectedItemPosition(), FIELD_TYPE_CODES.length - 1))];
            boolean textual = "text".equals(kind) || "textarea".equals(kind);
            boolean numeric = "number".equals(kind);
            boolean selectable = "select".equals(kind) || "multiselect".equals(kind);
            defaultValue.setVisibility("boolean".equals(kind) ? View.GONE : View.VISIBLE);
            minLength.setVisibility(textual ? View.VISIBLE : View.GONE);
            maxLength.setVisibility(textual ? View.VISIBLE : View.GONE);
            minimum.setVisibility(numeric ? View.VISIBLE : View.GONE);
            maximum.setVisibility(numeric ? View.VISIBLE : View.GONE);
            options.setVisibility(selectable ? View.VISIBLE : View.GONE);
            note.setVisibility(selectable ? View.VISIBLE : View.GONE);
            if ("textarea".equals(kind)) maxLength.setText(existing == null ? "500" : String.valueOf(existing.optInt("max_length", 500)));
            else if (textual && (maxLength.getText().toString().trim().isEmpty() || "500".equals(maxLength.getText().toString().trim())))
                maxLength.setText("160");
        };
        type.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) { refresh.run(); }
            @Override public void onNothingSelected(AdapterView<?> parent) { }
        });
        refresh.run();

        Spinner booleanDefault = spinner(new String[] {"نادرست", "درست"});
        if (existing != null && existing.optBoolean("default", false)) booleanDefault.setSelection(1);
        fields.addView(fieldLabel("مقدار پیش‌فرض بولی"));
        fields.addView(booleanDefault, spinnerParams());
        booleanDefault.setVisibility(View.GONE);
        type.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                refresh.run();
                booleanDefault.setVisibility("boolean".equals(FIELD_TYPE_CODES[position]) ? View.VISIBLE : View.GONE);
            }
            @Override public void onNothingSelected(AdapterView<?> parent) { }
        });
        refresh.run();

        showDialog(existing == null ? "افزودن فیلد فرم" : "ویرایش فیلد فرم", fields, () -> {
            JSONObject config = new JSONObject();
            String fieldKey = key.getText().toString().trim();
            String fieldLabel = label.getText().toString().trim();
            if (!fieldKey.matches("[a-z][a-z0-9_]{0,47}"))
                throw new IllegalArgumentException("شناسه باید با حرف کوچک شروع شود و فقط حروف کوچک، عدد و _ داشته باشد.");
            if (fieldLabel.isEmpty() || fieldLabel.length() > 80)
                throw new IllegalArgumentException("عنوان فیلد باید بین ۱ تا ۸۰ نویسه باشد.");
            String kind = FIELD_TYPE_CODES[Math.max(0, Math.min(type.getSelectedItemPosition(), FIELD_TYPE_CODES.length - 1))];
            config.put("key", fieldKey);
            config.put("label", fieldLabel);
            config.put("type", kind);
            config.put("required", required.isChecked());
            config.put("description", description.getText().toString().trim());
            config.put("placeholder", placeholder.getText().toString().trim());
            if ("text".equals(kind) || "textarea".equals(kind)) {
                int min = parseInteger(minLength.getText().toString(), 0, 0, 2000, "حداقل طول");
                int maxDefault = "textarea".equals(kind) ? 500 : 160;
                int max = parseInteger(maxLength.getText().toString(), maxDefault, 1, 2000, "حداکثر طول");
                if (min > max) throw new IllegalArgumentException("حداقل طول نباید از حداکثر بیشتر باشد.");
                String value = defaultValue.getText().toString();
                if (value.length() < min || value.length() > max)
                    throw new IllegalArgumentException("مقدار پیش‌فرض خارج از محدوده طول متن است.");
                config.put("min_length", min);
                config.put("max_length", max);
                config.put("default", value);
            } else if ("number".equals(kind)) {
                double min = optionalNumber(minimum.getText().toString(), Double.NaN, "حداقل عدد");
                double max = optionalNumber(maximum.getText().toString(), Double.NaN, "حداکثر عدد");
                double value = optionalNumber(defaultValue.getText().toString(), 0, "مقدار پیش‌فرض");
                if (!Double.isNaN(min)) config.put("min", min);
                if (!Double.isNaN(max)) config.put("max", max);
                if (!Double.isNaN(min) && !Double.isNaN(max) && min > max)
                    throw new IllegalArgumentException("حداقل عدد نباید از حداکثر بیشتر باشد.");
                if ((!Double.isNaN(min) && value < min) || (!Double.isNaN(max) && value > max))
                    throw new IllegalArgumentException("مقدار پیش‌فرض خارج از بازه است.");
                config.put("default", value);
            } else if ("boolean".equals(kind)) {
                config.put("default", booleanDefault.getSelectedItemPosition() == 1);
            } else {
                JSONArray parsed = parseOptions(options.getText().toString());
                config.put("options", parsed);
                if ("select".equals(kind)) {
                    String chosen = defaultValue.getText().toString().trim();
                    if (chosen.isEmpty()) chosen = parsed.optJSONObject(0).optString("value");
                    boolean found = false;
                    for (int i = 0; i < parsed.length(); i++)
                        if (chosen.equals(parsed.optJSONObject(i).optString("value"))) found = true;
                    if (!found) throw new IllegalArgumentException("مقدار پیش‌فرض باید یکی از valueهای گزینه‌ها باشد.");
                    config.put("default", chosen);
                } else {
                    JSONArray selected = new JSONArray();
                    String rawDefault = defaultValue.getText().toString().trim();
                    if (!rawDefault.isEmpty())
                        for (String part : rawDefault.split("[,،]")) {
                            String candidate = part.trim();
                            for (int i = 0; i < parsed.length(); i++)
                                if (candidate.equals(parsed.optJSONObject(i).optString("value")))
                                    selected.put(candidate);
                        }
                    config.put("default", selected);
                }
            }

            try {
                if (existing == null) graph.addAction("template.form_field", config);
                else replaceConfig(findExisting(existing), config);
                changed(existing == null ? "فیلد فرم اضافه شد." : "فیلد فرم ویرایش شد.");
            } catch (Exception error) {
                throw new IllegalArgumentException(error.getMessage());
            }
        });
    }

    private GraphDocument.Node findExisting(JSONObject config) {
        String key = config.optString("key");
        for (GraphDocument.Node node : graph.nodes)
            if ("template.form_field".equals(node.kind) && key.equals(node.config.optString("key")))
                return node;
        throw new IllegalArgumentException("فیلد فرم پیدا نشد.");
    }

    private void addTemplateCondition() {
        showConditionForm(null);
    }

    private void showConditionForm(GraphDocument.Node existing) {
        LinearLayout fields = formContainer();
        String[][] variables = variableChoices();
        if (variables[0].length == 0) {
            toast("ابتدا یک فیلد فرم یا متغیر محلی اضافه کن.");
            return;
        }
        Spinner variable = spinner(variables[1]);
        String currentVariable = existing == null ? variables[0][0]
                : existing.config.optString("variable", variables[0][0]);
        int selected = indexOf(variables[0], currentVariable);
        if (selected >= 0) variable.setSelection(selected);
        fields.addView(fieldLabel("متغیر مورد بررسی"));
        fields.addView(variable, spinnerParams());

        Spinner operator = spinner(OPERATOR_LABELS);
        String currentOperator = existing == null ? "eq" : existing.config.optString("operator", "eq");
        int opIndex = indexOf(OPERATOR_CODES, currentOperator);
        if (opIndex >= 0) operator.setSelection(opIndex);
        fields.addView(fieldLabel("نوع مقایسه"));
        fields.addView(operator, spinnerParams());
        EditText value = addField(fields, "مقداری که بررسی می‌شود",
                existing == null ? "" : existing.config.optString("value", ""));
        Runnable refresh = () -> {
            String op = OPERATOR_CODES[Math.max(0, Math.min(operator.getSelectedItemPosition(), OPERATOR_CODES.length - 1))];
            boolean requiresValue = !("is_empty".equals(op) || "not_empty".equals(op)
                    || "is_true".equals(op) || "is_false".equals(op)
                    || "exists".equals(op) || "not_exists".equals(op));
            value.setVisibility(requiresValue ? View.VISIBLE : View.GONE);
        };
        operator.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) { refresh.run(); }
            @Override public void onNothingSelected(AdapterView<?> parent) { }
        });
        refresh.run();
        showDialog(existing == null ? "ساخت شرط شخصی‌سازی" : "ویرایش شرط", fields, () -> {
            String variableName = variables[0][Math.max(0,
                    Math.min(variable.getSelectedItemPosition(), variables[0].length - 1))];
            String op = OPERATOR_CODES[Math.max(0, Math.min(operator.getSelectedItemPosition(), OPERATOR_CODES.length - 1))];
            JSONObject config = new JSONObject();
            config.put("condition_type", "variable");
            config.put("variable", variableName);
            config.put("operator", op);
            config.put("value", value.getText().toString());
            if (existing == null) graph.addBranchAction("logic.condition", config, new String[] {"true", "false"});
            else replaceConfig(existing, config);
            changed(existing == null ? "شرط اضافه شد؛ خروجی درست و نادرست را جداگانه ادامه بده." : "شرط ویرایش شد.");
        });
    }

    private void addLocalVariable() {
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام متغیر محلی (لاتین)", "customer_type");
        Spinner type = spinner(new String[] {"متن", "عدد", "درست / نادرست"});
        fields.addView(fieldLabel("نوع مقدار"));
        fields.addView(type, spinnerParams());
        EditText value = addMultilineField(fields, "مقدار آغازین", "");
        fields.addView(text("این متغیر فقط داخل همین محفظه وجود دارد و به حافظهٔ ربات یا گفتگو دسترسی ندارد.", 10, colorMuted(), false));
        showDialog("تعریف متغیر محلی", fields, () -> {
            String key = name.getText().toString().trim();
            if (!key.matches("[A-Za-z_][A-Za-z0-9_]{0,63}"))
                throw new IllegalArgumentException("نام متغیر معتبر نیست.");
            String[] types = {"text", "number", "boolean"};
            String valueType = types[Math.max(0, Math.min(type.getSelectedItemPosition(), 2))];
            Object rawValue;
            if ("number".equals(valueType)) rawValue = optionalNumber(value.getText().toString(), 0, "مقدار عددی");
            else if ("boolean".equals(valueType)) {
                String raw = value.getText().toString().trim().toLowerCase(java.util.Locale.ROOT);
                if (!"true".equals(raw) && !"false".equals(raw) && !"1".equals(raw) && !"0".equals(raw))
                    throw new IllegalArgumentException("برای مقدار بولی true یا false بنویس.");
                rawValue = "true".equals(raw) || "1".equals(raw);
            } else rawValue = value.getText().toString();
            JSONObject config = new JSONObject();
            config.put("name", key);
            config.put("value_type", valueType);
            config.put("scope", "temporary");
            config.put("value", rawValue);
            graph.addAction("data.set_variable", config);
            changed("متغیر محلی اضافه شد.");
        });
    }

    private void addTemplateOutput() {
        showOutputForm(null);
    }

    private void showOutputForm(GraphDocument.Node existing) {
        LinearLayout fields = formContainer();
        EditText key = addField(fields, "شناسه خروجی برای استفاده در گراف اصلی", "welcome_message");
        EditText value = addMultilineField(fields, "متن خروجی؛ از {{form.name}} و متغیرهای محلی استفاده کن", "");
        if (existing != null) {
            key.setText(existing.config.optString("key"));
            value.setText(existing.config.optString("value"));
        }
        showDialog(existing == null ? "تعریف خروجی شخصی‌سازی" : "ویرایش خروجی", fields, () -> {
            String outputKey = key.getText().toString().trim();
            if (!outputKey.matches("[a-z][a-z0-9_]{0,47}"))
                throw new IllegalArgumentException("شناسه خروجی باید با حرف کوچک شروع شود و فقط حروف کوچک، عدد و _ داشته باشد.");
            String outputText = value.getText().toString();
            if (outputText.trim().isEmpty() || outputText.length() > 4096)
                throw new IllegalArgumentException("متن خروجی باید بین ۱ تا ۴۰۹۶ نویسه باشد.");
            JSONObject config = new JSONObject();
            config.put("key", outputKey);
            config.put("value", outputText);
            if (existing == null) graph.addAction("template.output", config);
            else replaceConfig(existing, config);
            changed(existing == null ? "خروجی شخصی‌سازی اضافه شد." : "خروجی ویرایش شد.");
        });
    }

    private String[][] variableChoices() {
        LinkedHashMap<String, String> values = new LinkedHashMap<>();
        for (GraphDocument.Node node : graph.nodes) {
            if ("template.form_field".equals(node.kind)) {
                String key = node.config.optString("key");
                if (!key.isEmpty()) values.put("form." + key, "ورودی فرم: " + node.config.optString("label", key));
            } else if ("data.set_variable".equals(node.kind)) {
                String key = node.config.optString("name");
                if (!key.isEmpty()) values.put(key, "متغیر محلی: " + key);
            }
        }
        return new String[][] {
                values.keySet().toArray(new String[0]),
                values.values().toArray(new String[0])
        };
    }

    private void showNodeMenu(GraphDocument.Node node) {
        if (node == null) return;
        if ("trigger.message".equals(node.kind)) {
            toast("شروع داخلی محفظه قابل حذف نیست.");
            return;
        }
        List<String> options = new ArrayList<>();
        boolean editable = "template.form_field".equals(node.kind)
                || "template.output".equals(node.kind)
                || "logic.condition".equals(node.kind)
                || "data.set_variable".equals(node.kind);
        if (editable) options.add("ویرایش");
        options.add("حذف");
        options.add("لغو");
        String[] items = options.toArray(new String[0]);
        AlertDialog optionsDialog = new AlertDialog.Builder(this).setTitle(label(node.kind)).setItems(items, (dialog, which) -> {
            String selected = items[which];
            if ("لغو".equals(selected)) return;
            if ("حذف".equals(selected)) {
                try {
                    graph.deleteNode(node.id);
                    changed("بلوک حذف شد.");
                } catch (Exception error) { toast(error.getMessage()); }
            } else if ("template.form_field".equals(node.kind)) {
                showTemplateFieldForm(node.config);
            } else if ("template.output".equals(node.kind)) {
                showOutputForm(node);
            } else if ("logic.condition".equals(node.kind)) {
                showConditionForm(node);
            } else if ("data.set_variable".equals(node.kind)) {
                editLocalVariable(node);
            }
        }).create();
        optionsDialog.show();
        NexoraMotion.animateDialog(optionsDialog, colorAccent());
    }

    private void editLocalVariable(GraphDocument.Node node) {
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام متغیر", node.config.optString("name"));
        EditText value = addMultilineField(fields, "مقدار", node.config.optString("value"));
        String[] typeCodes = {"text", "number", "boolean"};
        Spinner type = spinner(new String[] {"متن", "عدد", "درست / نادرست"});
        type.setSelection(Math.max(0, indexOf(typeCodes, node.config.optString("value_type", "text"))));
        fields.addView(fieldLabel("نوع"));
        fields.addView(type, spinnerParams());
        showDialog("ویرایش متغیر محلی", fields, () -> {
            String key = name.getText().toString().trim();
            if (!key.matches("[A-Za-z_][A-Za-z0-9_]{0,63}"))
                throw new IllegalArgumentException("نام متغیر معتبر نیست.");
            String valueType = typeCodes[Math.max(0, Math.min(type.getSelectedItemPosition(), 2))];
            Object rawValue = value.getText().toString();
            if ("number".equals(valueType)) rawValue = optionalNumber(String.valueOf(rawValue), 0, "مقدار عددی");
            else if ("boolean".equals(valueType)) {
                String raw = String.valueOf(rawValue).trim().toLowerCase(java.util.Locale.ROOT);
                if (!"true".equals(raw) && !"false".equals(raw) && !"1".equals(raw) && !"0".equals(raw))
                    throw new IllegalArgumentException("مقدار بولی معتبر نیست.");
                rawValue = "true".equals(raw) || "1".equals(raw);
            }
            JSONObject config = new JSONObject();
            config.put("name", key);
            config.put("scope", "temporary");
            config.put("value_type", valueType);
            config.put("value", rawValue);
            replaceConfig(node, config);
            changed("متغیر محلی ویرایش شد.");
        });
    }

    private void replaceConfig(GraphDocument.Node node, JSONObject config) throws Exception {
        JSONObject old = new JSONObject(node.config.toString());
        try {
            List<String> keys = new ArrayList<>();
            java.util.Iterator<String> iterator = node.config.keys();
            while (iterator.hasNext()) keys.add(iterator.next());
            for (String key : keys) node.config.remove(key);
            java.util.Iterator<String> replacements = config.keys();
            while (replacements.hasNext()) {
                String key = replacements.next();
                node.config.put(key, config.opt(key));
            }
            GraphValidator.validate(graph);
        } catch (Exception error) {
            List<String> keys = new ArrayList<>();
            java.util.Iterator<String> iterator = node.config.keys();
            while (iterator.hasNext()) keys.add(iterator.next());
            for (String key : keys) node.config.remove(key);
            java.util.Iterator<String> replacements = old.keys();
            while (replacements.hasNext()) {
                String key = replacements.next();
                node.config.put(key, old.opt(key));
            }
            throw error;
        }
    }

    private void showDialog(String title, View body, ConfigSaver saver) {
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(title)
                .setView(body)
                .setNegativeButton("لغو", null)
                .setPositiveButton("ذخیره", null)
                .create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE)
                .setOnClickListener(v -> {
                    try {
                        saver.save();
                        dialog.dismiss();
                    } catch (Exception error) {
                        toast(error.getMessage());
                    }
                }));
        dialog.show();
        if (dialog.getWindow() != null) {
            NexoraVisuals.styleDialog(dialog, colorAccent());
            dialog.getWindow().setLayout(Math.min(
                    getResources().getDisplayMetrics().widthPixels - dp(28), dp(520)),
                    ViewGroup.LayoutParams.WRAP_CONTENT);
        }
        NexoraMotion.animateDialog(dialog, colorAccent());
    }

    private LinearLayout formContainer() {
        LinearLayout fields = new LinearLayout(this);
        fields.setOrientation(LinearLayout.VERTICAL);
        fields.setPadding(dp(12), dp(11), dp(12), dp(11));
        fields.setBackground(NexoraVisuals.panelSurface(this, colorSurface(), colorAccent(), 15));
        return fields;
    }

    private TextView fieldLabel(String value) {
        TextView label = text(value, 11, colorMuted(), true);
        label.setPadding(0, dp(5), 0, dp(4));
        return label;
    }

    private EditText field(String hint, String value) {
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setText(value == null ? "" : value);
        input.setHint(hint);
        input.setTextSize(13);
        input.setTextColor(colorText());
        input.setHintTextColor(colorMuted());
        input.setPadding(dp(11), dp(7), dp(11), dp(7));
        input.setBackground(NexoraVisuals.field(this, colorButton(), colorAccent(), 10));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(44));
        params.bottomMargin = dp(6);
        input.setLayoutParams(params);
        return input;
    }

    private EditText addField(LinearLayout parent, String hint, String value) {
        EditText input = field(hint, value);
        parent.addView(input);
        return input;
    }

    private EditText addMultilineField(LinearLayout parent, String hint, String value) {
        EditText input = new EditText(this);
        input.setText(value == null ? "" : value);
        input.setHint(hint);
        input.setTextSize(13);
        input.setMinLines(2);
        input.setMaxLines(5);
        input.setGravity(Gravity.TOP | Gravity.RIGHT);
        input.setTextColor(colorText());
        input.setHintTextColor(colorMuted());
        input.setPadding(dp(11), dp(8), dp(11), dp(8));
        input.setBackground(NexoraVisuals.field(this, colorButton(), colorAccent(), 10));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(7);
        parent.addView(input, params);
        return input;
    }

    private Spinner spinner(String[] options) {
        Spinner spinner = new Spinner(this);
        ArrayAdapter<String> adapter = new ArrayAdapter<String>(
                this, android.R.layout.simple_spinner_item, options) {
            @Override public View getView(int position, View convertView, ViewGroup parent) {
                TextView value = (TextView) super.getView(position, convertView, parent);
                value.setTextColor(colorText());
                value.setTextSize(13);
                value.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
                value.setPadding(dp(12), dp(4), dp(12), dp(4));
                return value;
            }
            @Override public View getDropDownView(int position, View convertView, ViewGroup parent) {
                TextView value = (TextView) super.getDropDownView(position, convertView, parent);
                value.setTextColor(colorText());
                value.setTextSize(13);
                value.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
                value.setMinHeight(dp(44));
                value.setPadding(dp(14), dp(9), dp(14), dp(9));
                value.setBackground(NexoraVisuals.listItem(TemplateCustomizationActivity.this, colorAccent()));
                return value;
            }
        };
        spinner.setAdapter(adapter);
        spinner.setBackground(NexoraVisuals.field(this, colorButton(), colorAccent(), 11));
        spinner.setPopupBackgroundDrawable(NexoraVisuals.card(this, colorSurface(), colorAccent(), 14));
        return spinner;
    }

    private LinearLayout.LayoutParams spinnerParams() {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(44));
        params.bottomMargin = dp(6);
        return params;
    }

    private JSONArray parseOptions(String raw) throws Exception {
        JSONArray result = new JSONArray();
        java.util.HashSet<String> seen = new java.util.HashSet<>();
        for (String line : raw.split("\\r?\\n")) {
            String value = line.trim();
            if (value.isEmpty()) continue;
            String[] parts = value.split("\\|", 2);
            String key = parts[0].trim();
            String label = parts.length > 1 ? parts[1].trim() : key;
            if (key.isEmpty() || key.length() > 80 || label.isEmpty() || label.length() > 80 || !seen.add(key))
                throw new IllegalArgumentException("گزینه‌های فرم باید دارای value و عنوان یکتا باشند.");
            JSONObject item = new JSONObject();
            item.put("value", key);
            item.put("label", label);
            result.put(item);
        }
        if (result.length() < 2 || result.length() > 20)
            throw new IllegalArgumentException("برای این فیلد باید بین ۲ تا ۲۰ گزینه تعریف کنی.");
        return result;
    }

    private String optionsText(JSONObject existing) {
        if (existing == null) return "iran|ایران\nother|سایر";
        JSONArray options = existing.optJSONArray("options");
        if (options == null) return "";
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < options.length(); i++) {
            JSONObject item = options.optJSONObject(i);
            if (item == null) continue;
            if (text.length() > 0) text.append('\n');
            text.append(item.optString("value")).append('|').append(item.optString("label"));
        }
        return text.toString();
    }

    private int parseInteger(String raw, int fallback, int min, int max, String name) {
        try {
            int value = Integer.parseInt(raw.trim());
            if (value < min || value > max) throw new NumberFormatException();
            return value;
        } catch (Exception error) {
            if (raw == null || raw.trim().isEmpty()) return fallback;
            throw new IllegalArgumentException(name + " معتبر نیست.");
        }
    }

    private double optionalNumber(String raw, double fallback, String name) {
        if (raw == null || raw.trim().isEmpty()) return fallback;
        try {
            double value = Double.parseDouble(raw.trim());
            if (Double.isNaN(value) || Double.isInfinite(value)) throw new NumberFormatException();
            return value;
        } catch (Exception error) {
            throw new IllegalArgumentException(name + " باید عدد معتبر باشد.");
        }
    }

    private int indexOf(String[] values, String value) {
        for (int i = 0; i < values.length; i++) if (values[i].equals(value)) return i;
        return -1;
    }

    private void changed(String message) {
        canvas.setUnreachableNodeIds(graph.unreachableNodeIds());
        canvas.invalidate();
        refreshDiagnostics(message);
    }

    private void refreshDiagnostics(String message) {
        int detached = graph.unreachableNodeIds().size();
        status.setText(message + (detached > 0
                ? " · هشدار: " + detached + " بلوک جدا" : ""));
    }

    private void saveAndReturn() {
        try {
            GraphValidator.validate(graph);
            if (!graph.unreachableNodeIds().isEmpty())
                throw new IllegalStateException("تمام بلوک‌های داخلی باید به شروع مستقل و یکی از مسیرهای شرط وصل باشند.");
            int fields = 0, outputs = 0;
            for (GraphDocument.Node node : graph.nodes) {
                if ("template.form_field".equals(node.kind)) fields++;
                if ("template.output".equals(node.kind)) outputs++;
            }
            if (fields < 1) throw new IllegalStateException("حداقل یک فیلد فرم لازم است.");
            if (outputs < 1) throw new IllegalStateException("حداقل یک بلوک خروجی لازم است.");
            JSONObject result = graph.toProjectJson();
            String title = titleField.getText().toString().trim();
            if (title.isEmpty() || title.length() > 80)
                throw new IllegalArgumentException("عنوان فرم باید بین ۱ تا ۸۰ نویسه باشد.");
            String description = descriptionField.getText().toString().trim();
            if (description.length() > 300)
                throw new IllegalArgumentException("توضیح فرم حداکثر ۳۰۰ نویسه است.");
            result.put("customizationTitle", title);
            result.put("customizationDescription", description);
            Intent data = new Intent();
            data.putExtra(EXTRA_RESULT_GRAPH_JSON, result.toString());
            setResult(RESULT_OK, data);
            finish();
        } catch (Exception error) {
            toast("ذخیره انجام نشد: " + error.getMessage());
        }
    }

    private void confirmDiscard() {
        AlertDialog confirmationDialog = new AlertDialog.Builder(this)
                .setTitle("بستن ویرایشگر")
                .setMessage("تغییرات ذخیره‌نشده کنار گذاشته شوند؟")
                .setNegativeButton("ادامه ویرایش", null)
                .setPositiveButton("بستن بدون ذخیره", (dialog, which) -> {
                    setResult(RESULT_CANCELED);
                    finish();
                }).create();
        confirmationDialog.show();
        NexoraMotion.animateDialog(confirmationDialog, colorAccent());
    }

    private String label(String kind) {
        switch (kind) {
            case "trigger.message": return "شروع مستقل";
            case "template.form_field": return "فیلد فرم";
            case "template.output": return "خروجی شخصی‌سازی";
            case "logic.condition": return "بررسی شرط";
            case "data.set_variable": return "متغیر محلی";
            case "flow.end": return "پایان مسیر";
            default: return kind;
        }
    }

    private String outputLabel(String output) {
        if ("true".equals(output)) return "درست";
        if ("false".equals(output)) return "نادرست";
        return output;
    }

    private void throwToast(String message) {
        toast(message);
    }

    private void toast(String message) {
        Toast.makeText(this, message == null ? "خطای نامشخص" : message,
                Toast.LENGTH_LONG).show();
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setTypeface(Typeface.create("sans-serif", bold ? Typeface.BOLD : Typeface.NORMAL));
        return view;
    }

    private Button button(String value, boolean primary) {
        Button button = new Button(this);
        button.setText(value);
        button.setTextSize(12);
        button.setAllCaps(false);
        button.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        button.setTextColor(primary ? 0xFF09201F : colorText());
        button.setPadding(dp(8), dp(4), dp(8), dp(4));
        button.setBackground(primary ? NexoraVisuals.actionButton(this, colorAccent())
                : NexoraVisuals.secondaryButton(this, colorButton(), colorAccent()));
        button.setElevation(dp(primary ? 3 : 1));
        button.setMinHeight(dp(40));
        NexoraMotion.press(button);
        return button;
    }

    private GradientDrawable roundRect(int fill, int stroke, int radius) {
        return NexoraVisuals.panel(this, fill, colorAccent(), radius);
    }

    private int colorBackground() { return darkMode ? 0xFF080D17 : 0xFFF2F6FB; }
    private int colorSurface() { return darkMode ? 0xFF0D1726 : 0xFFFFFFFF; }
    private int colorCard() { return darkMode ? 0xFF121F30 : 0xFFF9FBFE; }
    private int colorButton() { return darkMode ? 0xFF17283C : 0xFFEAF2FA; }
    private int colorBorder() { return darkMode ? 0xFF263F56 : 0xFFD7E2ED; }
    private int colorText() { return darkMode ? 0xFFEEF7FF : 0xFF17283B; }
    private int colorMuted() { return darkMode ? 0xFF91A9BD : 0xFF657D91; }
    private int colorAccent() { return darkMode ? NexoraVisuals.GROUP_TEAL : 0xFF167F75; }
    private int dp(float value) {
        return (int) (value * getResources().getDisplayMetrics().density + 0.5f);
    }

    @Override
    public void onBackPressed() {
        confirmDiscard();
    }
}
