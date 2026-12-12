package com.azrael.nexora;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.AdapterView;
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
import com.azrael.nexora.graph.NxbCompiler;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

public final class MainActivity extends Activity {
    private static final int CREATE_PACKAGE = 4101;
    private static final int SAVE_PROJECT = 4102;
    private static final int OPEN_PROJECT = 4103;
    private static final String PREFS = "nexora_preferences";
    private static final String DARK_MODE = "dark_mode";

    private GraphDocument graph;
    private GraphCanvasView canvas;
    private TextView status;
    private FrameLayout rootFrame;
    private LinearLayout drawer;
    private View drawerScrim;
    private boolean darkMode;

    private static final String[] VARIABLE_LABELS = {
            "متن پیام", "شناسه گفتگو", "شناسه فرستنده", "شناسه پیام"
    };
    private static final String[] VARIABLE_CODES = {
            "message_text", "chat_id", "sender_id", "message_id"
    };
    private static final String[] OPERATOR_LABELS = {
            "برابر است با", "برابر نیست با", "شامل می‌شود", "شامل نمی‌شود",
            "شروع می‌شود با", "پایان می‌یابد با", "خالی است", "خالی نیست",
            "بزرگ‌تر از", "بزرگ‌تر یا برابر", "کوچک‌تر از", "کوچک‌تر یا برابر"
    };
    private static final String[] OPERATOR_CODES = {
            "eq", "ne", "contains", "not_contains", "starts_with", "ends_with",
            "is_empty", "not_empty", "gt", "gte", "lt", "lte"
    };

    private interface ConfigSaver { void save() throws Exception; }

    private static final class ConditionForm {
        Spinner variable;
        EditText customVariable;
        Spinner operator;
        EditText value;
        CheckBox negate;
        LinearLayout container;
    }

    @Override
    protected void onCreate(Bundle state) {
        darkMode = getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(DARK_MODE, false);
        setTheme(darkMode ? android.R.style.Theme_Material_NoActionBar : android.R.style.Theme_Material_Light_NoActionBar);
        super.onCreate(state);

        graph = new GraphDocument();
        if (state != null) {
            String saved = state.getString("graph_json");
            if (saved != null) {
                try { graph = GraphDocument.fromProjectJson(new JSONObject(saved)); }
                catch (Exception ignored) { graph = new GraphDocument(); }
            }
        }
        buildScreen();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        try { outState.putString("graph_json", graph.toPackageJson().toString()); }
        catch (Exception ignored) { }
        super.onSaveInstanceState(outState);
    }

    private void buildScreen() {
        rootFrame = new FrameLayout(this);
        rootFrame.setBackgroundColor(colorBackground());
        rootFrame.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(colorBackground());
        rootFrame.addView(page, new FrameLayout.LayoutParams(-1, -1));

        page.addView(buildHeader(), new LinearLayout.LayoutParams(-1, dp(62)));

        FrameLayout workArea = new FrameLayout(this);
        workArea.setBackgroundColor(colorBackground());
        page.addView(workArea, new LinearLayout.LayoutParams(-1, 0, 1f));

        canvas = new GraphCanvasView(this, graph);
        canvas.setDarkMode(darkMode);
        canvas.setSelectionListener(node -> {
            status.setText("«" + label(node.kind) + "» انتخاب شد؛ برای تنظیم، دوبار لمس کن.");
        });
        canvas.setConnectionListener((success, message) -> {
            status.setText(message == null ? "اتصال انجام نشد." : message);
            if (success) canvas.invalidate();
        });
        canvas.setNodeActionListener(this::showNodeMenu);
        workArea.addView(canvas, new FrameLayout.LayoutParams(-1, -1));
        workArea.addView(buildZoomControls(), frameEndTop());

        status = new TextView(this);
        status.setText("برای جابه‌جایی، بلوک را بکش؛ برای اتصال، نقطه پایین را به ورودی بلوک مقصد بکش.");
        status.setTextColor(colorMuted());
        status.setTextSize(11);
        status.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
        status.setPadding(dp(14), dp(5), dp(14), dp(5));
        status.setBackgroundColor(colorSurface());
        page.addView(status, new LinearLayout.LayoutParams(-1, dp(40)));

        page.addView(buildBottomBar(), new LinearLayout.LayoutParams(-1, dp(58)));

        drawerScrim = new View(this);
        drawerScrim.setBackgroundColor(0x88000000);
        drawerScrim.setVisibility(View.GONE);
        drawerScrim.setOnClickListener(v -> closeDrawer());
        rootFrame.addView(drawerScrim, new FrameLayout.LayoutParams(-1, -1));

        drawer = buildDrawer();
        int drawerWidth = Math.min(dp(360),
                (int) (getResources().getDisplayMetrics().widthPixels * 0.86f));
        FrameLayout.LayoutParams drawerParams =
                new FrameLayout.LayoutParams(drawerWidth, -1, Gravity.END);
        drawerParams.setMargins(0, 0, 0, 0);
        drawer.setVisibility(View.GONE);
        rootFrame.addView(drawer, drawerParams);

        setContentView(rootFrame);
        getWindow().setStatusBarColor(colorBackground());
        getWindow().setNavigationBarColor(colorBackground());
        getWindow().getDecorView().setSystemUiVisibility(
                darkMode ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        canvas.post(() -> canvas.fitToContent());
    }

    private View buildHeader() {
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(16), dp(6), dp(12), dp(4));
        header.setBackgroundColor(colorSurface());

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        TextView title = text("نکسورا", 19, colorText(), true);
        TextView subtitle = text("ویرایشگر دیداری ربات", 10, colorMuted(), false);
        titles.addView(title);
        titles.addView(subtitle);
        header.addView(titles, new LinearLayout.LayoutParams(0, -2, 1f));

        Button settings = button("تنظیمات", false);
        settings.setOnClickListener(v -> showSettings());
        header.addView(settings, new LinearLayout.LayoutParams(-2, dp(42)));
        return header;
    }

    private View buildZoomControls() {
        LinearLayout controls = new LinearLayout(this);
        controls.setOrientation(LinearLayout.VERTICAL);
        controls.setPadding(dp(4), dp(4), dp(4), dp(4));
        controls.setBackground(roundRect(colorSurface(), colorBorder(), 18));
        controls.setElevation(dp(5));

        Button plus = compactButton("+");
        plus.setOnClickListener(v -> canvas.zoomIn());
        controls.addView(plus, new LinearLayout.LayoutParams(dp(42), dp(42)));
        Button minus = compactButton("−");
        minus.setOnClickListener(v -> canvas.zoomOut());
        controls.addView(minus, new LinearLayout.LayoutParams(dp(42), dp(42)));
        Button fit = compactButton("مرکز");
        fit.setText("\u0647\u0645\u0647");
        fit.setTextSize(10);
        fit.setOnClickListener(v -> canvas.fitToContent());
        controls.addView(fit, new LinearLayout.LayoutParams(dp(42), dp(38)));

        return controls;
    }

    private FrameLayout.LayoutParams frameEndTop() {
        FrameLayout.LayoutParams params =
                new FrameLayout.LayoutParams(-2, -2, Gravity.END | Gravity.TOP);
        params.setMargins(0, dp(12), dp(10), 0);
        return params;
    }

    private View buildBottomBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER);
        bar.setPadding(dp(6), dp(5), dp(6), dp(5));
        bar.setBackgroundColor(colorSurface());

        addBottomAction(bar, "بلوک‌ها", () -> openDrawer());
        addBottomAction(bar, "ذخیره", () -> saveProject());
        addBottomAction(bar, "باز کردن", () -> openProject());
        addBottomAction(bar, "خروجی", () -> exportPackage());
        return bar;
    }

    private void addBottomAction(LinearLayout bar, String title, Runnable action) {
        Button b = button(title, "بلوک‌ها".equals(title));
        b.setTextSize(12);
        b.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -1, 1f);
        params.setMargins(dp(3), 0, dp(3), 0);
        bar.addView(b, params);
    }

    private LinearLayout buildDrawer() {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(14), dp(14), dp(14), dp(10));
        panel.setBackgroundColor(colorSurface());
        panel.setElevation(dp(14));

        LinearLayout heading = new LinearLayout(this);
        heading.setGravity(Gravity.CENTER_VERTICAL);
        heading.setOrientation(LinearLayout.HORIZONTAL);
        TextView title = text("افزودن بلوک", 18, colorText(), true);
        heading.addView(title, new LinearLayout.LayoutParams(0, -2, 1f));
        Button close = button("بستن", false);
        close.setOnClickListener(v -> closeDrawer());
        heading.addView(close);
        panel.addView(heading);

        TextView hint = text("یک بخش را انتخاب کن تا به مسیر ربات اضافه شود.", 11,
                colorMuted(), false);
        hint.setPadding(0, dp(5), 0, dp(12));
        panel.addView(hint);

        ScrollView scroll = new ScrollView(this);
        LinearLayout items = new LinearLayout(this);
        items.setOrientation(LinearLayout.VERTICAL);
        addDrawerSection(items, "پیام و پاسخ");
        addDrawerItem(items, "ارسال پیام", "یک پیام متنی برای کاربر می‌فرستد.",
                () -> addText());
        addDrawerSection(items, "تصمیم‌گیری");
        addDrawerItem(items, "بررسی یک شرط", "مثلاً برابر بودن یا شامل شدن یک واژه.",
                () -> addCondition());
        addDrawerItem(items, "ترکیب دو شرط", "همه شرط‌ها یا دست‌کم یکی از آن‌ها برقرار باشد.",
                () -> addConditionGroup());
        addDrawerSection(items, "اطلاعات و حافظه");
        addDrawerItem(items, "ذخیره یک مقدار", "یک مقدار موقت برای ادامه مسیر نگه می‌دارد.",
                () -> addVariable());
        addDrawerItem(items, "نگهداری در حافظه", "اطلاعات را برای پیام‌های بعدی نگه می‌دارد.",
                () -> addConversation());
        addDrawerItem(items, "پاک کردن از حافظه", "یک مقدار ذخیره‌شده را پاک می‌کند.",
                () -> addConversationDelete());
        addDrawerSection(items, "کنترل مسیر");
        addDrawerItem(items, "مکث کوتاه", "اجرای این مسیر را چند لحظه متوقف می‌کند.",
                () -> addDelay());

        scroll.addView(items);
        panel.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        return panel;
    }

    private void addDrawerSection(LinearLayout parent, String title) {
        TextView section = text(title, 12, colorAccent(), true);
        section.setPadding(dp(4), dp(13), dp(4), dp(5));
        parent.addView(section);
    }

    private void addDrawerItem(LinearLayout parent, String title, String detail, Runnable action) {
        LinearLayout item = new LinearLayout(this);
        item.setOrientation(LinearLayout.VERTICAL);
        item.setPadding(dp(12), dp(10), dp(12), dp(10));
        item.setBackground(roundRect(colorCard(), colorBorder(), 14));
        item.setClickable(true);
        item.setFocusable(true);
        TextView name = text(title, 14, colorText(), true);
        TextView description = text(detail, 10, colorMuted(), false);
        description.setPadding(0, dp(3), 0, 0);
        item.addView(name);
        item.addView(description);
        item.setOnClickListener(v -> {
            closeDrawer();
            action.run();
        });
        LinearLayout.LayoutParams params =
                new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(7);
        parent.addView(item, params);
    }

    private void openDrawer() {
        drawerScrim.setVisibility(View.VISIBLE);
        drawer.setVisibility(View.VISIBLE);
    }

    private void closeDrawer() {
        if (drawerScrim != null) drawerScrim.setVisibility(View.GONE);
        if (drawer != null) drawer.setVisibility(View.GONE);
    }

    private void showSettings() {
        String[] options = {
                darkMode ? "فعال کردن حالت روشن" : "فعال کردن حالت شب",
                "ذخیره پروژه", "باز کردن پروژه", "گرفتن خروجی برای موتور ربات"
        };
        new AlertDialog.Builder(this)
                .setTitle("تنظیمات")
                .setItems(options, (dialog, which) -> {
                    if (which == 0) toggleTheme();
                    else if (which == 1) saveProject();
                    else if (which == 2) openProject();
                    else exportPackage();
                })
                .setNegativeButton("بستن", null)
                .show();
    }

    private void toggleTheme() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putBoolean(DARK_MODE, !darkMode).apply();
        recreate();
    }

    private void showNodeMenu(GraphDocument.Node node) {
        if (node == null) return;
        if ("trigger.message".equals(node.kind)) {
            toast("این بلوک، نقطه شروع ربات است و قابل حذف نیست.");
            return;
        }
        if ("flow.end".equals(node.kind)) {
            toast("\u0628\u0644\u0648\u06a9 \u067e\u0627\u06cc\u0627\u0646 \u0645\u0633\u06cc\u0631 \u0633\u0627\u062e\u062a\u0627\u0631\u06cc \u0627\u0633\u062a \u0648 \u0642\u0627\u0628\u0644 \u062d\u0630\u0641 \u0646\u06cc\u0633\u062a.");
            return;
        }
String[] actions = {"ویرایش بلوک", "حذف بلوک"};
        new AlertDialog.Builder(this)
                .setTitle(label(node.kind))
                .setItems(actions, (dialog, which) -> {
                    if (which == 0) editNode(node);
                    else confirmDelete(node);
                })
                .setNegativeButton("انصراف", null)
                .show();
    }

    private void confirmDelete(GraphDocument.Node node) {
        new AlertDialog.Builder(this)
                .setTitle("حذف بلوک")
                .setMessage("این بلوک از گراف حذف شود؟ مسیرهای وابسته‌ای که دیگر به شروع ربات راه ندارند نیز پاک می‌شوند.")
                .setNegativeButton("بازگشت", null)
                .setPositiveButton("حذف", (dialog, which) -> {
                    try {
                        graph.deleteNode(node.id);
                        changed("بلوک حذف شد و مسیرهای بدون استفاده پاک‌سازی شدند.");
                    } catch (Exception error) {
                        toast(error.getMessage());
                    }
                })
                .show();
    }

    private void addText() {
        JSONObject config = new JSONObject();
        try { config.put("text", "سلام!"); } catch (Exception ignored) { }
        addAction("message.send_text", config, "بلوک ارسال پیام اضافه شد.");
    }

    private void addCondition() {
        LinearLayout fields = formContainer();
        ConditionForm condition = createConditionForm(fields, "شرط", null);
        EditText yes = addField(fields, "پاسخ در صورت برقرار بودن شرط", "شرط برقرار است.");
        EditText no = addField(fields, "پاسخ در صورت برقرار نبودن شرط", "شرط برقرار نیست.");
        showFormDialog("ساخت شرط", fields, () -> {
            graph.addSingleCondition(conditionConfig(condition), yes.getText().toString(),
                    no.getText().toString());
            GraphValidator.validate(graph);
            changed("شرط با دو مسیر «بله» و «خیر» اضافه شد.");
        });
    }

    private void addConditionGroup() {
        LinearLayout fields = formContainer();
        fields.addView(text("\u0631\u0648\u0634\u0020\u062a\u0631\u06a9\u06cc\u0628\u0020\u0634\u0631\u0637\u200c\u0647\u0627", 12, colorMuted(), true));
        Spinner mode = spinner(new String[] {
                "\u0647\u0645\u0647\u0020\u0634\u0631\u0637\u200c\u0647\u0627\u0020\u0628\u0631\u0642\u0631\u0627\u0631\u0020\u0628\u0627\u0634\u0646\u062f",
                "\u062f\u0633\u062a\u200c\u06a9\u0645\u0020\u06cc\u06a9\u06cc\u0020\u0627\u0632\u0020\u0634\u0631\u0637\u200c\u0647\u0627\u0020\u0628\u0631\u0642\u0631\u0627\u0631\u0020\u0628\u0627\u0634\u062f"
        });
        fields.addView(mode, spinnerParams());

        LinearLayout conditionList = formContainer();
        fields.addView(conditionList);
        List<ConditionForm> conditions = new ArrayList<>();
        conditions.add(createConditionForm(conditionList, "\u0634\u0631\u0637\u0020\u06f1", null));
        conditions.add(createConditionForm(conditionList, "\u0634\u0631\u0637\u0020\u06f2", null));

        LinearLayout controls = new LinearLayout(this);
        controls.setOrientation(LinearLayout.HORIZONTAL);
        Button add = button("\u0627\u0641\u0632\u0648\u062f\u0646\u0020\u0634\u0631\u0637", false);
        Button remove = button("\u062d\u0630\u0641\u0020\u0634\u0631\u0637\u0020\u0622\u062e\u0631", false);
        LinearLayout.LayoutParams controlParams = new LinearLayout.LayoutParams(0, dp(44), 1f);
        controlParams.setMargins(dp(3), dp(4), dp(3), dp(8));
        controls.addView(add, controlParams);
        controls.addView(remove, controlParams);
        fields.addView(controls);

        add.setOnClickListener(v -> {
            if (conditions.size() >= 8) {
                toast("\u062f\u0631\u0020\u0647\u0631\u0020\u06af\u0631\u0648\u0647\u0020\u062d\u062f\u0627\u06a9\u062b\u0631\u0020\u0647\u0634\u062a\u0020\u0634\u0631\u0637\u0020\u0645\u06cc\u200c\u062a\u0648\u0627\u0646\u0020\u06af\u0630\u0627\u0634\u062a\u002e");
                return;
            }
            int number = conditions.size() + 1;
            conditions.add(createConditionForm(conditionList, "\u0634\u0631\u0637\u0020" + number, null));
        });
        remove.setOnClickListener(v -> {
            if (conditions.size() <= 2) {
                toast("\u06af\u0631\u0648\u0647\u0020\u0634\u0631\u0637\u0020\u0628\u0627\u06cc\u062f\u0020\u062f\u0633\u062a\u200c\u06a9\u0645\u0020\u062f\u0648\u0020\u0634\u0631\u0637\u0020\u062f\u0627\u0634\u062a\u0647\u0020\u0628\u0627\u0634\u062f\u002e");
                return;
            }
            ConditionForm last = conditions.remove(conditions.size() - 1);
            conditionList.removeView(last.container);
        });

        EditText yes = addField(fields, "\u067e\u0627\u0633\u062e\u0020\u062f\u0631\u0020\u0635\u0648\u0631\u062a\u0020\u0628\u0631\u0642\u0631\u0627\u0631\u0020\u0628\u0648\u062f\u0646\u0020\u06af\u0631\u0648\u0647",
                "\u0634\u0631\u0637\u200c\u0647\u0627\u0020\u0628\u0631\u0642\u0631\u0627\u0631\u0646\u062f\u002e");
        EditText no = addField(fields, "\u067e\u0627\u0633\u062e\u0020\u062f\u0631\u0020\u0635\u0648\u0631\u062a\u0020\u0628\u0631\u0642\u0631\u0627\u0631\u0020\u0646\u0628\u0648\u062f\u0646\u0020\u06af\u0631\u0648\u0647",
                "\u0634\u0631\u0637\u200c\u0647\u0627\u0020\u0628\u0631\u0642\u0631\u0627\u0631\u0020\u0646\u06cc\u0633\u062a\u0646\u062f\u002e");

        showFormDialog("\u0633\u0627\u062e\u062a\u0020\u06af\u0631\u0648\u0647\u0020\u0634\u0631\u0637", fields, () -> {
            List<JSONObject> configs = new ArrayList<>();
            for (ConditionForm condition : conditions)
                configs.add(conditionConfig(condition));
            String combination = mode.getSelectedItemPosition() == 0 ? "AND" : "OR";
            graph.addConditionGroup(combination, configs,
                    yes.getText().toString(), no.getText().toString());
            GraphValidator.validate(graph);
            changed("\u06af\u0631\u0648\u0647\u0020\u0634\u0631\u0637\u0020\u0628\u0627\u0020" + conditions.size()
                    + "\u0020\u0634\u0631\u0637\u0020\u0648\u0020\u062f\u0648\u0020\u0634\u0627\u062e\u0647\u0020\u0633\u0627\u062e\u062a\u0647\u0020\u0634\u062f\u002e");
        });
    }
    private ConditionForm createConditionForm(LinearLayout parent, String title,
                                               JSONObject existing) {
        ConditionForm form = new ConditionForm();
        LinearLayout section = formContainer();
        section.setPadding(dp(12), dp(8), dp(12), dp(8));
        section.setBackground(roundRect(colorCard(), colorBorder(), 14));
        form.container = section;

        TextView heading = text(title, 14, colorText(), true);
        heading.setPadding(0, dp(2), 0, dp(7));
        section.addView(heading);

        section.addView(text("\u06a9\u062f\u0627\u0645\u0020\u0628\u062e\u0634\u0020\u0628\u0631\u0631\u0633\u06cc\u0020\u0634\u0648\u062f\u061f", 11, colorMuted(), false));
        form.variable = spinner(VARIABLE_LABELS);
        section.addView(form.variable, spinnerParams());

        form.customVariable = addField(section,
                "\u06cc\u0627\u0020\u0646\u0627\u0645\u0020\u0645\u062a\u063a\u06cc\u0631\u0020\u062f\u0644\u062e\u0648\u0627\u0647\u0020\u0028\u0628\u0627\u0020\u062d\u0631\u0648\u0641\u0020\u0644\u0627\u062a\u06cc\u0646\u0029", "");
        section.addView(text("\u0686\u0647\u0020\u0686\u06cc\u0632\u06cc\u0020\u0628\u0631\u0631\u0633\u06cc\u0020\u0634\u0648\u062f\u061f", 11, colorMuted(), false));
        form.operator = spinner(OPERATOR_LABELS);
        section.addView(form.operator, spinnerParams());

        String currentValue = existing == null ? "\u0633\u0644\u0627\u0645" : existing.optString("value");
        form.value = addField(section, "\u0645\u0642\u062f\u0627\u0631\u06cc\u0020\u06a9\u0647\u0020\u0628\u0627\u06cc\u062f\u0020\u0628\u0631\u0631\u0633\u06cc\u0020\u0634\u0648\u062f", currentValue);
        form.negate = new CheckBox(this);
        form.negate.setText("\u0646\u062a\u06cc\u062c\u0647\u0020\u0627\u06cc\u0646\u0020\u0634\u0631\u0637\u0020\u0628\u0631\u0639\u06a9\u0633\u0020\u0634\u0648\u062f");
        form.negate.setTextSize(12);
        form.negate.setTextColor(colorText());
        form.negate.setButtonTintList(ColorStateList.valueOf(colorAccent()));
        form.negate.setChecked(existing != null
                && existing.optBoolean("editor_negate", false));
        section.addView(form.negate);

        form.operator.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parentView, View view,
                                                 int position, long id) {
                boolean needsValue = position != 6 && position != 7;
                form.value.setEnabled(needsValue);
                form.value.setAlpha(needsValue ? 1f : 0.45f);
            }
            @Override public void onNothingSelected(AdapterView<?> parentView) { }
        });

        if (existing != null) {
            String currentVariable = existing.optString("variable", "message_text");
            int variableIndex = indexOf(VARIABLE_CODES, currentVariable);
            if (variableIndex >= 0) form.variable.setSelection(variableIndex);
            else form.customVariable.setText(currentVariable);
            int operatorIndex = indexOf(OPERATOR_CODES, existing.optString("operator", "eq"));
            if (operatorIndex >= 0) form.operator.setSelection(operatorIndex);
        }

        LinearLayout.LayoutParams sectionParams =
                new LinearLayout.LayoutParams(-1, -2);
        sectionParams.bottomMargin = dp(8);
        parent.addView(section, sectionParams);
        return form;
    }

    private JSONObject conditionConfig(ConditionForm form) throws Exception {
        String variable = form.customVariable.getText().toString().trim();
        if (variable.isEmpty())
            variable = VARIABLE_CODES[Math.max(0, form.variable.getSelectedItemPosition())];
        String operator = OPERATOR_CODES[Math.max(0, form.operator.getSelectedItemPosition())];
        String value = ("is_empty".equals(operator) || "not_empty".equals(operator))
                ? "" : form.value.getText().toString();
        JSONObject config = new JSONObject();
        config.put("variable", variable);
        config.put("operator", operator);
        config.put("value", value);
        config.put("editor_negate", form.negate.isChecked());
        return config;
    }
    private void addVariable() {
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام متغیر (با حروف لاتین)", "");
        EditText value = addField(fields, "\u0645\u0642\u062f\u0627\u0631\u06cc \u06a9\u0647 \u0630\u062e\u06cc\u0631\u0647 \u0645\u06cc\u200c\u0634\u0648\u062f", "1");
        showFormDialog("ساخت متغیر", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("name", name.getText().toString().trim());
            config.put("value", value.getText().toString());
            addAction("data.set_variable", config, "متغیر اضافه شد.");
        });
    }

    private void addConversation() {
        LinearLayout fields = formContainer();
        EditText key = addField(fields, "نام حافظه (با حروف لاتین)", "");
        EditText value = addField(fields, "مقداری که نگهداری می‌شود", "\u0633\u0644\u0627\u0645");
        EditText days = addField(fields, "مدت نگهداری به روز", "7");
        showFormDialog("نگهداری در حافظه", fields, () -> {
            int dayCount = Integer.parseInt(days.getText().toString().trim());
            if (dayCount < 1 || dayCount > 30)
                throw new IllegalArgumentException("مدت نگهداری باید بین یک تا سی روز باشد.");
            JSONObject config = new JSONObject();
            config.put("key", key.getText().toString().trim());
            config.put("value", value.getText().toString());
            config.put("ttl_seconds", dayCount * 86400);
            addAction("data.set_conversation", config, "بلوک نگهداری در حافظه اضافه شد.");
        });
    }

    private void addConversationDelete() {
        LinearLayout fields = formContainer();
        EditText key = addField(fields, "نام حافظه برای پاک کردن", "");
        showFormDialog("پاک کردن از حافظه", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("key", key.getText().toString().trim());
            addAction("data.delete_conversation", config, "بلوک پاک کردن حافظه اضافه شد.");
        });
    }

    private void addDelay() {
        LinearLayout fields = formContainer();
        EditText seconds = addField(fields, "مدت مکث به ثانیه (صفر تا پنج)", "1");
        showFormDialog("افزودن مکث", fields, () -> {
            double value = Double.parseDouble(seconds.getText().toString().trim());
            if (Double.isNaN(value) || value < 0 || value > 5)
                throw new IllegalArgumentException("مدت مکث باید بین صفر تا پنج ثانیه باشد.");
            JSONObject config = new JSONObject();
            config.put("seconds", value);
            addAction("flow.delay", config, "بلوک مکث اضافه شد.");
        });
    }

    private void addAction(String kind, JSONObject config, String message) {
        try {
            graph.addAction(kind, config);
            GraphValidator.validate(graph);
            changed(message);
        } catch (Exception error) {
            toast(error.getMessage());
        }
    }

    private void editNode(GraphDocument.Node node) {
        if (node == null || "trigger.message".equals(node.kind)) return;
        LinearLayout fields = formContainer();

        if ("message.send_text".equals(node.kind)) {
            EditText input = addMultilineField(fields, "متن پیام", node.config.optString("text"));
            showFormDialog("ویرایش پیام", fields, () -> updateConfig(node, () -> {
                node.config.put("text", input.getText().toString());
            }));
        } else if ("logic.condition".equals(node.kind)) {
            ConditionForm form = createConditionForm(fields, "تنظیم شرط", node.config);
            showFormDialog("ویرایش شرط", fields, () -> {
                JSONObject value = conditionConfig(form);
                updateConfig(node, () -> {
                    node.config.put("variable", value.getString("variable"));
                    node.config.put("operator", value.getString("operator"));
                    node.config.put("value", value.get("value"));
                    graph.setConditionNegate(node.id, form.negate.isChecked());
                });
            });
        } else if ("data.set_variable".equals(node.kind)) {
            EditText name = addField(fields, "نام متغیر (با حروف لاتین)",
                    node.config.optString("name"));
            EditText value = addField(fields, "مقدار", node.config.optString("value"));
            showFormDialog("ویرایش متغیر", fields, () -> updateConfig(node, () -> {
                node.config.put("name", name.getText().toString().trim());
                node.config.put("value", value.getText().toString());
            }));
        } else if ("data.set_conversation".equals(node.kind)) {
            EditText key = addField(fields, "نام حافظه (با حروف لاتین)",
                    node.config.optString("key"));
            EditText value = addField(fields, "مقدار", node.config.optString("value"));
            EditText days = addField(fields, "مدت نگهداری به روز",
                    String.valueOf(Math.max(1, node.config.optInt("ttl_seconds", 604800) / 86400)));
            showFormDialog("ویرایش حافظه", fields, () -> {
                int count = Integer.parseInt(days.getText().toString().trim());
                if (count < 1 || count > 30)
                    throw new IllegalArgumentException("مدت نگهداری باید بین یک تا سی روز باشد.");
                updateConfig(node, () -> {
                    node.config.put("key", key.getText().toString().trim());
                    node.config.put("value", value.getText().toString());
                    node.config.put("ttl_seconds", count * 86400);
                });
            });
        } else if ("data.delete_conversation".equals(node.kind)) {
            EditText key = addField(fields, "نام حافظه برای پاک کردن",
                    node.config.optString("key"));
            showFormDialog("ویرایش پاک کردن حافظه", fields, () -> updateConfig(node, () -> {
                node.config.put("key", key.getText().toString().trim());
            }));
        } else if ("flow.delay".equals(node.kind)) {
            EditText seconds = addField(fields, "مدت مکث به ثانیه",
                    String.valueOf(node.config.optDouble("seconds", 1)));
            showFormDialog("ویرایش مکث", fields, () -> {
                double count = Double.parseDouble(seconds.getText().toString().trim());
                if (Double.isNaN(count) || count < 0 || count > 5)
                    throw new IllegalArgumentException("مدت مکث باید بین صفر تا پنج ثانیه باشد.");
                updateConfig(node, () -> node.config.put("seconds", count));
            });
        } else {
            toast("این بلوک تنظیمی ندارد.");
        }
    }

    private interface Change { void apply() throws Exception; }

    private void updateConfig(GraphDocument.Node node, Change change) throws Exception {
        JSONObject backup = new JSONObject(node.config.toString());
        try {
            change.apply();
            GraphValidator.validate(graph);
            changed("تنظیمات بلوک ذخیره شد.");
        } catch (Exception error) {
            replaceJson(node.config, backup);
            throw error;
        }
    }

    private void replaceJson(JSONObject target, JSONObject source) {
        List<String> keys = new ArrayList<>();
        Iterator<String> iterator = target.keys();
        while (iterator.hasNext()) keys.add(iterator.next());
        for (String key : keys) target.remove(key);
        Iterator<String> sourceKeys = source.keys();
        while (sourceKeys.hasNext()) {
            String key = sourceKeys.next();
            try { target.put(key, source.opt(key)); } catch (Exception ignored) { }
        }
    }

    private LinearLayout formContainer() {
        LinearLayout fields = new LinearLayout(this);
        fields.setOrientation(LinearLayout.VERTICAL);
        fields.setPadding(dp(18), dp(8), dp(18), dp(8));
        return fields;
    }

    private EditText addField(LinearLayout parent, String hint, String value) {
        EditText input = new EditText(this);
        input.setText(value);
        input.setHint(hint);
        input.setSingleLine(true);
        input.setTextSize(14);
        input.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG_RTL);
        input.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        input.setTextColor(colorText());
        input.setHintTextColor(colorMuted());
        input.setPadding(dp(10), dp(7), dp(10), dp(7));
        input.setBackgroundTintList(ColorStateList.valueOf(colorAccent()));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(50));
        params.bottomMargin = dp(7);
        parent.addView(input, params);
        return input;
    }

    private EditText addMultilineField(LinearLayout parent, String hint, String value) {
        EditText input = new EditText(this);
        input.setText(value);
        input.setHint(hint);
        input.setSingleLine(false);
        input.setMinLines(3);
        input.setMaxLines(6);
        input.setTextSize(14);
        input.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG_RTL);
        input.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        input.setGravity(Gravity.TOP | Gravity.RIGHT);
        input.setTextColor(colorText());
        input.setHintTextColor(colorMuted());
        input.setPadding(dp(10), dp(8), dp(10), dp(8));
        input.setBackgroundTintList(ColorStateList.valueOf(colorAccent()));
        parent.addView(input, new LinearLayout.LayoutParams(-1, dp(112)));
        return input;
    }

    private Spinner spinner(String[] options) {
        Spinner spinner = new Spinner(this);
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, options);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        spinner.setAdapter(adapter);
        return spinner;
    }

    private LinearLayout.LayoutParams spinnerParams() {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(48));
        params.bottomMargin = dp(7);
        return params;
    }

    private int indexOf(String[] values, String value) {
        for (int i = 0; i < values.length; i++) if (values[i].equals(value)) return i;
        return -1;
    }

    private void showFormDialog(String title, View body, ConfigSaver saver) {
        ScrollView scroll = new ScrollView(this);

        scroll.setFillViewport(false);

        scroll.addView(body);

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(title)
                .setView(scroll)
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
    }

    private void changed(String message) {
        if (canvas != null) {
            canvas.clearSelection();
            canvas.invalidate();
        }
        if (status != null) status.setText(message);
    }

    private void saveProject() {
        try {
            GraphValidator.validate(graph);
            Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("application/json");
            intent.putExtra(Intent.EXTRA_TITLE, "پروژه ربات.nexproj");
            startActivityForResult(intent, SAVE_PROJECT);
        } catch (Exception error) {
            toast(error.getMessage());
        }
    }

    private void openProject() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("application/json");
        startActivityForResult(intent, OPEN_PROJECT);
    }

    private byte[] readLimited(InputStream input) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int total = 0;
        int count;
        while ((count = input.read(buffer)) != -1) {
            total += count;
            if (total > 2 * 1024 * 1024)
                throw new IllegalArgumentException("حجم پروژه از محدودیت مجاز بیشتر است.");
            bytes.write(buffer, 0, count);
        }
        return bytes.toByteArray();
    }

    private void exportPackage() {
        try {
            GraphValidator.validate(graph);
            Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("application/vnd.nexora.package");
            intent.putExtra(Intent.EXTRA_TITLE, "بسته ربات.nxb");
            startActivityForResult(intent, CREATE_PACKAGE);
        } catch (Exception error) {
            toast(error.getMessage());
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null) return;
        Uri uri = data.getData();
        if (uri == null) return;

        if (requestCode == CREATE_PACKAGE) {
            try (OutputStream output = getContentResolver().openOutputStream(uri)) {
                if (output == null) throw new IllegalStateException("امکان نوشتن فایل وجود ندارد.");
                NxbCompiler.write(graph, output);
                toast("بسته ربات ساخته شد.");
            } catch (Exception error) {
                toast("ساخت خروجی انجام نشد: " + error.getMessage());
            }
        } else if (requestCode == SAVE_PROJECT) {
            try (OutputStream output = getContentResolver().openOutputStream(uri)) {
                if (output == null) throw new IllegalStateException("امکان نوشتن فایل وجود ندارد.");
                String json = graph.toPackageJson().toString(2);
                output.write(json.getBytes(StandardCharsets.UTF_8));
                toast("پروژه ذخیره شد.");
            } catch (Exception error) {
                toast("ذخیره پروژه انجام نشد: " + error.getMessage());
            }
        } else if (requestCode == OPEN_PROJECT) {
            try (InputStream input = getContentResolver().openInputStream(uri)) {
                if (input == null) throw new IllegalStateException("امکان خواندن فایل وجود ندارد.");
                JSONObject document = new JSONObject(
                        new String(readLimited(input), StandardCharsets.UTF_8));
                graph = GraphDocument.fromProjectJson(document);
                buildScreen();
                toast("پروژه باز شد.");
            } catch (Exception error) {
                toast("باز کردن پروژه انجام نشد: " + error.getMessage());
            }
        }
    }

    private String label(String kind) {
        switch (kind) {
            case "logic.condition": return "بررسی شرط";
            case "message.send_text": return "ارسال پیام";
            case "data.set_variable": return "ساخت متغیر";
            case "data.set_conversation": return "نگهداری در حافظه";
            case "data.delete_conversation": return "پاک کردن حافظه";
            case "flow.delay": return "مکث کوتاه";
            case "trigger.message": return "شروع ربات";
            default: return "پایان مسیر";
        }
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return view;
    }

    private Button button(String value, boolean primary) {
        Button button = new Button(this);
        button.setText(value);
        button.setTextSize(13);
        button.setAllCaps(false);
        button.setMinHeight(dp(42));
        button.setPadding(dp(10), dp(4), dp(10), dp(4));
        button.setTextColor(primary ? Color.WHITE : colorText());
        button.setBackground(roundRect(primary ? colorAccent() : colorButton(),
                primary ? colorAccent() : colorBorder(), 13));
        return button;
    }

    private Button compactButton(String value) {
        Button button = button(value, false);
        button.setTextSize(16);
        button.setMinHeight(dp(38));
        button.setPadding(0, 0, 0, 0);
        return button;
    }

    private GradientDrawable roundRect(int fill, int stroke, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(radius));
        shape.setStroke(dp(1), stroke);
        return shape;
    }

    private int colorBackground() { return darkMode ? 0xFF121722 : 0xFFF3F5FA; }
    private int colorSurface() { return darkMode ? 0xFF1B2432 : 0xFFFFFFFF; }
    private int colorCard() { return darkMode ? 0xFF222E40 : 0xFFF8FAFD; }
    private int colorButton() { return darkMode ? 0xFF2A374A : 0xFFE9EEF7; }
    private int colorBorder() { return darkMode ? 0xFF37465D : 0xFFDCE3EF; }
    private int colorText() { return darkMode ? 0xFFF1F4FA : 0xFF1B2940; }
    private int colorMuted() { return darkMode ? 0xFF9EACC2 : 0xFF6D7A90; }
    private int colorAccent() { return darkMode ? 0xFF7899F7 : 0xFF4568D5; }

    private int dp(float value) {
        return (int) (value * getResources().getDisplayMetrics().density + 0.5f);
    }

    private void toast(String message) {
        Toast.makeText(this, message == null ? "خطای نامشخص" : message,
                Toast.LENGTH_LONG).show();
    }

    @Override
    public void onBackPressed() {
        if (drawer != null && drawer.getVisibility() == View.VISIBLE) {
            closeDrawer();
            return;
        }
        super.onBackPressed();
    }
}