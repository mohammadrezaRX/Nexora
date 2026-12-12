from pathlib import Path
import re
NX=Path(r"D:\NEXORA")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# Java input capture UI: max attempts and the exhausted branch.
p=NX/"app/src/main/java/com/azrael/nexora/MainActivity.java"
s=rd(p)
s=rep(s,'''        EditText invalid = addField(fields, "پیام راهنمای ورودی نامعتبر", "مقدار واردشده معتبر نیست؛ دوباره تلاش کن.");
        addVariableInsertionRow(fields, invalid);''','''        EditText invalid = addField(fields, "پیام راهنمای ورودی نامعتبر", "مقدار واردشده معتبر نیست؛ دوباره تلاش کن.");
        addVariableInsertionRow(fields, invalid);
        Spinner attempts = spinner(new String[] {"یک تلاش", "دو تلاش", "سه تلاش", "پنج تلاش", "ده تلاش"});
        fields.addView(text("حداکثر تلاش برای پاسخ معتبر", 11, colorMuted(), true));
        fields.addView(attempts, spinnerParams());''',"input attempts widget")
s=rep(s,'''            config.put("invalid_message", invalid.getText().toString().trim());
            if (source.getSelectedItemPosition() == 0''','''            config.put("invalid_message", invalid.getText().toString().trim());
            config.put("max_attempts", new int[] {1,2,3,5,10}[
                    Math.max(0, Math.min(attempts.getSelectedItemPosition(), 4))]);
            if (source.getSelectedItemPosition() == 0''',"input attempts config")
s=rep(s,'''            graph.addBranchAction("input.capture", config,
                    new String[] {"captured", "waiting", "invalid"});''','''            graph.addBranchAction("input.capture", config,
                    new String[] {"captured", "waiting", "invalid", "exhausted"});''',"input branch outputs")

# Add file/flow authoring forms.
marker='''    private void addDelay() {'''
new_funcs='''    private void addFileReceive() {
        LinearLayout fields = formContainer();
        EditText variable = addField(fields, "نام متغیر فایل", "user_avatar");
        Spinner scope = spinner(new String[] {"کاربر", "گفتگو", "کل ربات"});
        fields.addView(text("مالکیت فایل", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        Spinner size = spinner(new String[] {"۱ مگابایت", "۲ مگابایت", "۳ مگابایت"});
        fields.addView(text("حداکثر اندازه", 11, colorMuted(), true));
        fields.addView(size, spinnerParams());
        showFormDialog("دریافت فایل", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("variable", variable.getText().toString().trim());
            c.put("scope", new String[] {"user","conversation","bot"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 2))]);
            c.put("max_bytes", new int[] {1048576,2097152,3145728}[
                    Math.max(0, Math.min(size.getSelectedItemPosition(), 2))]);
            graph.addBranchAction("file.receive", c, new String[] {"success","failed"});
            changed("بلوک دریافت فایل اضافه شد.");
        });
    }

    private void addFileInspect() {
        LinearLayout fields = formContainer();
        VariablePicker file = addVariablePicker(fields, "متغیر حاوی فایل", "user_avatar");
        EditText result = addField(fields, "متغیر نتیجه اطلاعات فایل", "file_info");
        showFormDialog("اطلاعات فایل", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("file_variable", selectedVariable(file));
            c.put("result_variable", result.getText().toString().trim());
            graph.addBranchAction("file.inspect", c, new String[] {"success","not_found"});
            changed("بلوک اطلاعات فایل اضافه شد.");
        });
    }

    private void addFileExists() {
        LinearLayout fields = formContainer();
        VariablePicker file = addVariablePicker(fields, "متغیر حاوی فایل", "user_avatar");
        showFormDialog("بررسی وجود فایل", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("file_variable", selectedVariable(file));
            graph.addBranchAction("file.exists", c, new String[] {"exists","missing"});
            changed("بلوک بررسی فایل اضافه شد.");
        });
    }

    private void addFileDelete() {
        LinearLayout fields = formContainer();
        VariablePicker file = addVariablePicker(fields, "متغیر حاوی فایل", "user_avatar");
        showFormDialog("حذف فایل", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("file_variable", selectedVariable(file));
            graph.addBranchAction("file.delete", c, new String[] {"deleted","not_found"});
            changed("بلوک حذف فایل اضافه شد.");
        });
    }

    private void addFileList() {
        LinearLayout fields = formContainer();
        Spinner scope = spinner(new String[] {"کاربر", "گفتگو", "کل ربات"});
        fields.addView(text("محدوده فهرست", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        EditText result = addField(fields, "متغیر فهرست فایل‌ها", "my_files");
        showFormDialog("فهرست فایل‌ها", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("scope", new String[] {"user","conversation","bot"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 2))]);
            c.put("result_variable", result.getText().toString().trim());
            graph.addBranchAction("file.list", c, new String[] {"success","failed"});
            changed("بلوک فهرست فایل اضافه شد.");
        });
    }

    private void addRepeat() {
        LinearLayout fields = formContainer();
        EditText count = addField(fields, "تعداد تکرار (۱ تا ۱۰۰)", "3");
        showFormDialog("تکرار محدود", fields, () -> {
            int iterations = Integer.parseInt(count.getText().toString().trim());
            if (iterations < 1 || iterations > 100)
                throw new IllegalArgumentException("تعداد تکرار باید بین ۱ تا ۱۰۰ باشد.");
            JSONObject c = new JSONObject();
            c.put("iterations", iterations);
            graph.addBranchAction("flow.repeat", c, new String[] {"body","done"});
            changed("حلقه Repeat اضافه شد؛ مسیر body را به بلوک Repeat برگردان تا تکرار شود.");
        });
    }

    private void addWhile() {
        LinearLayout fields = formContainer();
        VariablePicker variable = addVariablePicker(fields, "متغیر شرط", "message_text");
        Spinner operator = spinner(OPERATOR_LABELS);
        fields.addView(text("عملگر", 11, colorMuted(), true));
        fields.addView(operator, spinnerParams());
        EditText value = addField(fields, "مقدار مقایسه", "");
        EditText limit = addField(fields, "حداکثر تکرار ایمن (۱ تا ۱۰۰)", "20");
        showFormDialog("حلقه While", fields, () -> {
            int maximum = Integer.parseInt(limit.getText().toString().trim());
            if (maximum < 1 || maximum > 100)
                throw new IllegalArgumentException("حداکثر تکرار باید بین ۱ تا ۱۰۰ باشد.");
            JSONObject c = new JSONObject();
            c.put("variable", selectedVariable(variable));
            c.put("operator", OPERATOR_CODES[Math.max(0, Math.min(operator.getSelectedItemPosition(), OPERATOR_CODES.length-1))]);
            c.put("value", value.getText().toString());
            c.put("max_iterations", maximum);
            graph.addBranchAction("flow.while", c, new String[] {"body","done"});
            changed("حلقه While اضافه شد؛ مسیر body را پس از هر تکرار به خود حلقه متصل کن.");
        });
    }

    private void addOnce() {
        LinearLayout fields = formContainer();
        Spinner scope = spinner(new String[] {"برای هر کاربر", "برای هر گفتگو"});
        fields.addView(text("محدوده اجرا", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        Spinner interval = spinner(new String[] {"فقط یک‌بار", "پس از ۱ ساعت", "پس از ۲۴ ساعت", "پس از ۷ روز"});
        fields.addView(text("اجازه اجرای مجدد", 11, colorMuted(), true));
        fields.addView(interval, spinnerParams());
        showFormDialog("اجرای یک‌باره / دوره‌ای", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("scope", scope.getSelectedItemPosition() == 0 ? "user" : "conversation");
            c.put("interval_seconds", new int[] {0,3600,86400,604800}[
                    Math.max(0, Math.min(interval.getSelectedItemPosition(), 3))]);
            graph.addBranchAction("flow.once", c, new String[] {"proceed","skipped"});
            changed("دروازه اجرای یک‌باره اضافه شد؛ بررسی هنگام دریافت تعامل انجام می‌شود، نه تایمر مستقل.");
        });
    }

'''
s=rep(s,marker,new_funcs+marker,"new editor forms")

# Namespace support and typed condition operators in creator.
s=rep(s,'''    private static final String[] OPERATOR_LABELS = {
            "برابر است با", "برابر نیست با", "شامل می‌شود", "شامل نمی‌شود",
            "شروع می‌شود با", "پایان می‌یابد با", "خالی است", "خالی نیست",
            "بزرگ‌تر از", "بزرگ‌تر یا برابر", "کوچک‌تر از", "کوچک‌تر یا برابر"
    };
    private static final String[] OPERATOR_CODES = {
            "eq", "ne", "contains", "not_contains", "starts_with", "ends_with",
            "is_empty", "not_empty", "gt", "gte", "lt", "lte"
    };''','''    private static final String[] OPERATOR_LABELS = {
            "برابر است با", "برابر نیست با", "شامل می‌شود", "شامل نمی‌شود",
            "شروع می‌شود با", "پایان می‌یابد با", "خالی است", "خالی نیست",
            "بزرگ‌تر از", "بزرگ‌تر یا برابر", "کوچک‌تر از", "کوچک‌تر یا برابر",
            "وجود دارد", "وجود ندارد", "درست است", "نادرست است"
    };
    private static final String[] OPERATOR_CODES = {
            "eq", "ne", "contains", "not_contains", "starts_with", "ends_with",
            "is_empty", "not_empty", "gt", "gte", "lt", "lte",
            "exists", "not_exists", "is_true", "is_false"
    };''',"typed condition operator menus")
s=rep(s,'''        String key = name == null ? "" : name.trim();
        if (!key.matches("[A-Za-z_][A-Za-z0-9_]*") || key.length() > 64) {''','''        String key = name == null ? "" : name.trim();
        if (!(key.matches("[A-Za-z_][A-Za-z0-9_]*")
                || key.matches("user\\\\.[A-Za-z_][A-Za-z0-9_]*")) || key.length() > 64) {''',"variable namespace token")
# available user vars in variable chooser
s=rep(s,'''            if ("data.set_variable".equals(node.kind)) {
                name = node.config.optString("name");
                display = "متغیر موقت: " + name;
''','''            if ("data.set_variable".equals(node.kind)) {
                name = node.config.optString("name");
                if ("user".equals(node.config.optString("scope", "temporary"))) {
                    name = "user." + name;
                    display = "متغیر پایدار کاربر: " + name;
                } else {
                    display = "متغیر: " + name;
                }
''',"user variable picker")
# condition value omitted for unary operators.
s=rep(s,'''        String value = ("is_empty".equals(operator) || "not_empty".equals(operator))
                ? "" : form.value.getText().toString();''','''        String value = ("is_empty".equals(operator) || "not_empty".equals(operator)
                || "exists".equals(operator) || "not_exists".equals(operator)
                || "is_true".equals(operator) || "is_false".equals(operator))
                ? "" : form.value.getText().toString();''',"unary condition UI")
s=rep(s,'''                boolean needsValue = !"is_empty".equals(selectedOperator) && !"not_empty".equals(selectedOperator);''','''                boolean needsValue = !values("is_empty", "not_empty", "exists", "not_exists", "is_true", "is_false").contains(selectedOperator);''',"unary condition value visibility")

# Remove legacy support/record synthetic variables from user picker if the previous script did not.
start=s.find('''        String[] ticketCodes = {''')
if start!=-1:
    end=s.find('''        for (GraphDocument.Node node : graph.nodes) {''',start)
    s=s[:start]+'''        // Retired Support and generic-record variables are intentionally not offered to new projects.
'''+s[end:]

# Custom visual selector: keep Spinner compatibility in existing forms, but render choices in Nexora-styled cards.
old='''    private Spinner spinner(String[] options) {
        Spinner spinner = new Spinner(this);
        ArrayAdapter<String> adapter = new ArrayAdapter<String>(
'''
new='''    private final class VisualSpinner extends Spinner {
        private String[] labels = new String[0];
        VisualSpinner() { super(MainActivity.this); }
        void setLabels(String[] values) { labels = values == null ? new String[0] : values.clone(); }
        @Override public boolean performClick() {
            LinearLayout options = new LinearLayout(MainActivity.this);
            options.setOrientation(LinearLayout.VERTICAL);
            options.setPadding(dp(8), dp(8), dp(8), dp(8));
            for (int i = 0; i < labels.length; i++) {
                final int position = i;
                TextView choice = text(labels[i], 13,
                        i == getSelectedItemPosition() ? colorAccent() : colorText(), true);
                choice.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
                choice.setPadding(dp(14), dp(12), dp(14), dp(12));
                choice.setBackground(gradientRect(colorCard(), colorSurface(), 12, colorBorder()));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
                lp.bottomMargin = dp(5);
                options.addView(choice, lp);
                choice.setOnClickListener(v -> {
                    setSelection(position);
                    if (getOnItemSelectedListener() != null) {
                        // setSelection dispatches the normal Spinner selection callback.
                    }
                });
            }
            ScrollView scroll = new ScrollView(MainActivity.this);
            scroll.addView(options);
            AlertDialog dialog = new AlertDialog.Builder(MainActivity.this)
                    .setTitle("انتخاب گزینه")
                    .setView(scroll)
                    .setNegativeButton("بستن", null)
                    .create();
            for (int i = 0; i < options.getChildCount(); i++) {
                final int position = i;
                options.getChildAt(i).setOnClickListener(v -> {
                    setSelection(position);
                    dialog.dismiss();
                });
            }
            dialog.show();
            if (dialog.getWindow() != null)
                dialog.getWindow().setBackgroundDrawable(
                        gradientRect(colorSurface(), colorCard(), 18, colorBorder()));
            return true;
        }
    }

    private Spinner spinner(String[] options) {
        VisualSpinner spinner = new VisualSpinner();
        spinner.setLabels(options);
        ArrayAdapter<String> adapter = new ArrayAdapter<String>(
'''
s=rep(s,old,new,"visual spinner subclass")
wr(p,s)


print("ANDROID_FOUNDATION_FORMS_OK")
