package com.azrael.nexora;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.ClipData;
import android.database.Cursor;
import android.provider.OpenableColumns;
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
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import com.azrael.nexora.graph.GraphCanvasView;
import com.azrael.nexora.graph.GraphDocument;
import com.azrael.nexora.graph.GraphHistory;
import com.azrael.nexora.graph.GraphValidator;
import com.azrael.nexora.graph.NxbCompiler;
import com.azrael.nexora.graph.VariableRegistry;

import org.json.JSONObject;
import org.json.JSONArray;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

public final class MainActivity extends Activity {
    public static final String EXTRA_PROJECT_JSON = "com.azrael.nexora.extra.PROJECT_JSON";
    public static final String EXTRA_PROJECT_NAME = "com.azrael.nexora.extra.PROJECT_NAME";
    private static final int CREATE_PACKAGE = 4101;
    private static final int SAVE_PROJECT = 4102;
    private static final int OPEN_PROJECT = 4103;
    private static final int SAVE_SUPPORT_PROJECT = 4104;
    private static final int CREATE_SUPPORT_PACKAGE = 4105;
    private static final int IMPORT_PROJECT_FILES = 4110;
    private static final int OPEN_TEST_LAB = 4112;
    private static final int EDIT_TEMPLATE_CUSTOMIZATION = 4113;
    private static final String PREFS = "nexora_preferences";
    private static final String DARK_MODE = "dark_mode";
    private static final String OPERATOR_CHAT = "support_operator_chat";
    private static final String OPERATOR_SENDER = "support_operator_sender";

    private GraphDocument graph;
    private GraphCanvasView canvas;
    private TextView status;
    private FrameLayout rootFrame;
    private LinearLayout drawer;
    private View drawerScrim;
    private boolean darkMode;
    private Typeface bundledTypeface;
    private Uri supportProjectUri;
    private Button undoButton;
    private Button redoButton;
    private Button groupActionsButton;
    private final GraphHistory history = new GraphHistory(50);
    private String currentProjectName = "";
    private String templateContainerToEdit = "";

    private static final String[] VARIABLE_LABELS = {
            "متن پیام", "گزینه صفحه‌کلید", "شناسه گفتگو",
            "شناسه فرستنده", "شناسه پیام"
    };
    private static final String[] VARIABLE_CODES = {
            "message_text", "button_id", "chat_id", "sender_id", "message_id"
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
    private static final String[] WHILE_OPERATOR_LABELS = {
            "برابر است با", "برابر نیست با", "شامل می‌شود", "شامل نمی‌شود",
            "شروع می‌شود با", "پایان می‌یابد با", "خالی است", "خالی نیست",
            "بزرگ‌تر از", "بزرگ‌تر یا برابر", "کوچک‌تر از", "کوچک‌تر یا برابر",
            "درست است", "نادرست است"
    };
    private static final String[] WHILE_OPERATOR_CODES = {
            "eq", "ne", "contains", "not_contains", "starts_with", "ends_with",
            "is_empty", "not_empty", "gt", "gte", "lt", "lte", "is_true", "is_false"
    };
    private static final String[] BASIC_OPERATOR_LABELS = {"برابر باشد", "شامل این عبارت باشد"};
    private static final String[] BASIC_OPERATOR_CODES = {"eq", "contains"};
    private static final String[] RETENTION_LABELS = {
            "یک روز", "سه روز", "هفت روز", "چهارده روز", "سی روز", "بدون انقضا"
    };
    private static final int[] RETENTION_SECONDS = {
            86400, 259200, 604800, 1209600, 2592000, -1
    };

    private interface ConfigSaver { void save() throws Exception; }

    private static final class ConditionForm {
        Button variableButton;
        String[] variableCodes;
        String[] variableLabels;
        String selectedVariable;
        Spinner conditionType;
        EditText permissionKey;
        Spinner operator;
        String[] operatorCodes;
        EditText value;
        Spinner buttonChoice;
        String[] buttonChoiceCodes;
        CheckBox negate;
        LinearLayout container;
    }

    private static final class VariablePicker {
        Spinner spinner;
        EditText custom;
        String[] codes;
    }

    private static final class ButtonValuePicker {
        Spinner spinner;
        TextView label;
        String[] codes;
    }

    private static final class KeypadCellForm {
        LinearLayout view;
        TextView heading;
        EditText label;
        EditText id;
        Button remove;
    }

    private static final class KeypadRowForm {
        LinearLayout view;
        LinearLayout cells;
        TextView heading;
        Button remove;
        Button add;
        List<KeypadCellForm> buttons = new ArrayList<>();
    }

    private static final class KeypadEditorForm {
        EditText message;
        LinearLayout rowsContainer;
        TextView countSummary;
        Button addRow;
        List<KeypadRowForm> rows = new ArrayList<>();
    }

    @Override
    protected void onCreate(Bundle state) {
        darkMode = getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(DARK_MODE, true);
        int themeId = getResources().getIdentifier(
                darkMode ? "AppThemeDark" : "AppThemeLight", "style", getPackageName());
        setTheme(themeId != 0 ? themeId : (darkMode
                ? android.R.style.Theme_Material_NoActionBar
                : android.R.style.Theme_Material_Light_NoActionBar));
        super.onCreate(state);

        graph = new GraphDocument();
        String saved = state == null ? getIntent().getStringExtra(EXTRA_PROJECT_JSON)
                : state.getString("graph_json");
        if (saved == null || saved.trim().isEmpty()) saved = readAutosave();
        if (state == null) currentProjectName = getIntent().getStringExtra(EXTRA_PROJECT_NAME) == null
                ? "" : getIntent().getStringExtra(EXTRA_PROJECT_NAME);
        else currentProjectName = state.getString("project_name", "");
        if (saved != null) {
            try { graph = GraphDocument.fromProjectJson(new JSONObject(saved)); }
            catch (Exception error) {
                graph = new GraphDocument();
                new File(getFilesDir(), "autosave.nexproj").delete();
            }
        }
        buildScreen();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        try { outState.putString("graph_json", graph.toProjectJson().toString()); }
        catch (Exception ignored) { }
        outState.putString("project_name", currentProjectName);
        super.onSaveInstanceState(outState);
    }

    private void buildScreen() {
        rootFrame = new FrameLayout(this);
        rootFrame.setBackgroundColor(colorBackground());
        rootFrame.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackground(gradientRect(colorBackground(), colorSurface(), 0, 0));
        rootFrame.addView(page, new FrameLayout.LayoutParams(-1, -1));

        page.addView(buildHeader(), new LinearLayout.LayoutParams(-1, dp(62)));

        FrameLayout workArea = new FrameLayout(this);
        workArea.setBackgroundColor(colorBackground());
        page.addView(workArea, new LinearLayout.LayoutParams(-1, 0, 1f));

        canvas = new GraphCanvasView(this, graph);
        canvas.setDarkMode(darkMode);
        canvas.setUnreachableNodeIds(graph.unreachableNodeIds());
        canvas.setSelectionListener(node -> {
            if (node == null) {
                status.setText("یک بلوک یا خروجی را برای تعیین محل درج انتخاب کن.");
                return;
            }
            graph.setInsertionTarget(node.id);
            status.setText("«" + label(node.kind) + "» انتخاب شد؛ بلوک جدید بلافاصله پس از همین نقطه درج می‌شود.");
        });
        canvas.setOutputSelectionListener((node, output) -> {
            try {
                graph.setInsertionTarget(node.id, output);
                status.setText("خروجی «" + branchOutputLabel(output)
                        + "» انتخاب شد؛ بلوک بعدی در ادامهٔ همین شاخه قرار می‌گیرد.");
            } catch (RuntimeException error) {
                status.setText(error.getMessage());
            }
        });
        canvas.setEdgeSelectionListener((source, output, target) -> {
            try {
                graph.setInsertionTarget(source.id, output);
                status.setText("مسیر «" + branchOutputLabel(output)
                        + "» انتخاب شد؛ حالا از بخش «بلوک‌ها» بلوک موردنظر را اضافه کن.");
            } catch (RuntimeException error) {
                status.setText(error.getMessage());
            }
        });
        canvas.setConnectionListener((success, message) -> {
            if (success) changed(message == null ? "اتصال گراف تغییر کرد." : message);
            else status.setText(message == null ? "اتصال انجام نشد." : message);
        });
        canvas.setGraphChangedListener(() -> changedPreservingCanvasSelection("موقعیت بلوک تغییر کرد."));
        canvas.setMultiSelectionListener(count -> {
            if (groupActionsButton != null)
                groupActionsButton.setVisibility(count > 0 ? View.VISIBLE : View.GONE);
            if (status == null) return;
            status.setText(count > 0
                    ? count + " بلوک انتخاب شده‌اند؛ یکی از آن‌ها را بکش تا گروه با هم جابه‌جا شود. برای تکثیر یا حذف، «عملیات» را بزن."
                    : "انتخاب گروهی پاک شد.");
        });
        canvas.setNodeActionListener(this::showNodeMenu);
        workArea.addView(canvas, new FrameLayout.LayoutParams(-1, -1));
        workArea.addView(buildZoomControls(), frameEndTop());

        status = new TextView(this);
        status.setText("برای افزودن بعد از یک بلوک، آن را لمس کن؛ برای درج بین دو بلوک، اتصال را لمس کن؛ برای شاخه‌ها خروجی دلخواه را انتخاب کن. بلوک‌ها را هم می‌توانی بکشانی و به هم وصل کنی.");
        status.setTextColor(colorMuted());
        status.setTextSize(11);
        status.setMaxLines(2);
        status.setEllipsize(android.text.TextUtils.TruncateAt.END);
        status.setLineSpacing(dp(1), 1f);
        status.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
        status.setPadding(dp(14), dp(5), dp(14), dp(5));
        status.setBackground(roundRect(colorCard(), colorBorder(), 12));
        LinearLayout.LayoutParams statusParams = new LinearLayout.LayoutParams(-1, dp(40));
        statusParams.setMargins(dp(10), dp(5), dp(10), dp(5));
        page.addView(status, statusParams);
        refreshGraphDiagnostics();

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
        String initialSnapshot = captureGraphSnapshot();
        history.reset(initialSnapshot);
        saveAutosave(initialSnapshot);
        updateHistoryButtons();
    }
    private View buildHeader() {
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(14), dp(7), dp(12), dp(7));
        header.setBackground(gradientRect(colorSurface(), colorCard(), 0, 0));

        ImageView brand = new ImageView(this);
        int brandResource = getResources().getIdentifier("logo", "drawable", getPackageName());
        if (brandResource != 0) brand.setImageResource(brandResource);
        brand.setScaleType(ImageView.ScaleType.FIT_CENTER);
        brand.setPadding(0, 0, 0, 0);
        brand.setBackgroundColor(Color.TRANSPARENT);
        LinearLayout.LayoutParams brandParams = new LinearLayout.LayoutParams(dp(42), dp(42));
        brandParams.setMarginEnd(dp(10));
        header.addView(brand, brandParams);

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        titles.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = text("Nexora", 18, colorText(), true);
        TextView subtitle = text(
                currentProjectName == null || currentProjectName.trim().isEmpty()
                        ? "ویرایشگر گرافی" : currentProjectName,
                10, colorMuted(), false);
        titles.addView(title);
        LinearLayout.LayoutParams subtitleParams = new LinearLayout.LayoutParams(-2, -2);
        subtitleParams.topMargin = dp(1);
        titles.addView(subtitle, subtitleParams);
        header.addView(titles, new LinearLayout.LayoutParams(0, -2, 1f));

        LinearLayout historyControls = new LinearLayout(this);
        historyControls.setOrientation(LinearLayout.HORIZONTAL);
        historyControls.setGravity(Gravity.CENTER);
        historyControls.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        historyControls.setPadding(dp(3), dp(3), dp(3), dp(3));
        historyControls.setBackground(roundRect(colorButton(), colorBorder(), 13));

        undoButton = compactButton("↶");
        undoButton.setTextSize(20);
        undoButton.setContentDescription("بازگردانی تغییر قبلی");
        undoButton.setOnClickListener(v -> undoGraph());
        historyControls.addView(undoButton, new LinearLayout.LayoutParams(dp(36), dp(36)));

        redoButton = compactButton("↷");
        redoButton.setTextSize(20);
        redoButton.setContentDescription("اجرای دوباره تغییر");
        redoButton.setOnClickListener(v -> redoGraph());
        LinearLayout.LayoutParams redoParams = new LinearLayout.LayoutParams(dp(36), dp(36));
        redoParams.leftMargin = dp(3);
        historyControls.addView(redoButton, redoParams);

        LinearLayout.LayoutParams historyParams = new LinearLayout.LayoutParams(-2, dp(44));
        historyParams.setMargins(dp(4), 0, dp(5), 0);
        header.addView(historyControls, historyParams);

        View settings = iconButton("ic_settings", "تنظیمات", () -> showSettings());
        LinearLayout.LayoutParams settingsParams =
                new LinearLayout.LayoutParams(dp(40), dp(40));
        settingsParams.setMargins(dp(5), 0, 0, 0);
        header.addView(settings, settingsParams);
        return header;
    }
    private View buildZoomControls() {
        LinearLayout controls = new LinearLayout(this);
        controls.setOrientation(LinearLayout.VERTICAL);
        controls.setGravity(Gravity.CENTER);
        controls.setPadding(dp(5), dp(5), dp(5), dp(5));
        controls.setBackground(roundRect(colorSurface(), colorBorder(), 17));
        controls.setElevation(dp(7));

        View plus = iconButton("ic_zoom_in", "بزرگ‌نمایی", () -> canvas.zoomIn());
        controls.addView(plus, new LinearLayout.LayoutParams(dp(40), dp(40)));

        View divider = new View(this);
        divider.setBackgroundColor(colorBorder());
        LinearLayout.LayoutParams dividerParams = new LinearLayout.LayoutParams(dp(24), dp(1));
        dividerParams.setMargins(0, dp(3), 0, dp(3));
        controls.addView(divider, dividerParams);

        View minus = iconButton("ic_zoom_out", "کوچک‌نمایی", () -> canvas.zoomOut());
        controls.addView(minus, new LinearLayout.LayoutParams(dp(40), dp(40)));

        Button fit = compactButton("همه");
        fit.setTextSize(10);
        fit.setOnClickListener(v -> canvas.fitToContent());
        LinearLayout.LayoutParams fitParams = new LinearLayout.LayoutParams(dp(40), dp(34));
        fitParams.topMargin = dp(3);
        controls.addView(fit, fitParams);

        groupActionsButton = compactButton("عملیات");
        groupActionsButton.setTextSize(8.5f);
        groupActionsButton.setContentDescription("تکثیر یا حذف گروه بلوک‌های انتخاب‌شده");
        groupActionsButton.setBackground(roundRect(colorButton(), colorBorder(), 11));
        LinearLayout.LayoutParams actionsParams = new LinearLayout.LayoutParams(dp(48), dp(34));
        actionsParams.topMargin = dp(4);
        controls.addView(groupActionsButton, actionsParams);
        groupActionsButton.setVisibility(View.GONE);
        groupActionsButton.setOnClickListener(v -> showSelectedGroupActions());

        return controls;
    }

    private void showSelectedGroupActions() {
        if (canvas == null || graph == null) return;
        List<String> selectedIds = canvas.getSelectedNodeIds();
        if (selectedIds.isEmpty()) {
            if (groupActionsButton != null) groupActionsButton.setVisibility(View.GONE);
            return;
        }

        List<String> actions = new ArrayList<>();
        List<String> labels = new ArrayList<>();
        actions.add("duplicate"); labels.add("تکثیر گروه");
        actions.add("delete"); labels.add("حذف گروه");
        actions.add("finish"); labels.add("پایان انتخاب");

        showStyledChoiceDialog(selectedIds.size() + " بلوک انتخاب شده",
                labels.toArray(new String[0]), which -> {
                    String action = actions.get(which);
                    try {
                        if ("duplicate".equals(action)) {
                            List<GraphDocument.Node> copies = graph.duplicateNodes(selectedIds);
                            List<String> copyIds = new ArrayList<>();
                            for (GraphDocument.Node copy : copies) copyIds.add(copy.id);
                            changed(copies.size() + " بلوک با حفظ اتصال‌های داخلی تکثیر شد؛ گروه جدید از مسیر شروع جداست.");
                            if (canvas != null) {
                                canvas.setSelectedNodeIds(copyIds);
                                if (!copies.isEmpty()) canvas.focusNode(copies.get(0).id);
                            }
                        } else if ("delete".equals(action)) {
                            new AlertDialog.Builder(this)
                                    .setTitle("حذف گروه")
                                    .setMessage("تعداد " + selectedIds.size()
                                            + " بلوک انتخاب شده است. این عملیات فقط در صورت معتبرماندن ساختار مسیرها انجام می‌شود.")
                                    .setNegativeButton("لغو", null)
                                    .setPositiveButton("حذف گروه", (dialog, selected) -> {
                                        try {
                                            int deleted = graph.deleteNodes(selectedIds);
                                            if (deleted > 0) changed(deleted + " بلوک انتخاب‌شده حذف شد.");
                                            else toast("در انتخاب، بلوک قابل‌حذفی وجود نداشت.");
                                        } catch (Exception error) {
                                            toast("حذف گروه انجام نشد: " + error.getMessage());
                                        }
                                    }).show();
                        } else {
                            if (canvas != null) canvas.clearSelection();
                        }
                    } catch (Exception error) {
                        toast("عملیات گروهی انجام نشد: " + error.getMessage());
                    }
                });
    }

    private View iconButton(String drawableName, String description, Runnable action) {
        ImageView icon = new ImageView(this);
        int resource = getResources().getIdentifier(drawableName, "drawable", getPackageName());
        if (resource != 0) icon.setImageResource(resource);
        icon.setColorFilter(colorAccent());
        icon.setPadding(dp(10), dp(10), dp(10), dp(10));
        icon.setScaleType(ImageView.ScaleType.FIT_CENTER);
        icon.setBackground(roundRect(colorCard(), colorBorder(), 12));
        icon.setContentDescription(description);
        icon.setOnClickListener(v -> action.run());
        return icon;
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
        bar.setPadding(dp(7), dp(5), dp(7), dp(5));
        bar.setBackground(gradientRect(colorSurface(), colorCard(), 18, colorBorder()));

        addBottomAction(bar, "بلوک‌ها", () -> openDrawer());
        addBottomAction(bar, "ذخیره", () -> saveProject());
        addBottomAction(bar, "باز کردن", () -> openProject());
        addBottomAction(bar, "آزمایش", () -> openTestLab());
        addBottomAction(bar, "خروجی", () -> exportPackage());
        return bar;
    }
    private void addBottomAction(LinearLayout bar, String title, Runnable action) {
        boolean primary = "بلوک‌ها".equals(title);
        LinearLayout item = new LinearLayout(this);
        item.setOrientation(LinearLayout.VERTICAL);
        item.setGravity(Gravity.CENTER);
        item.setPadding(dp(3), dp(3), dp(3), dp(3));
        int selectedFill = darkMode ? 0x263AC7E4 : 0x1A157FA4;
        item.setBackground(roundRect(primary ? selectedFill : colorSurface(),
                primary ? colorAccent() : colorBorder(), 13));

        ImageView icon = new ImageView(this);
        String drawableName = "ic_blocks";
        if ("ذخیره".equals(title)) drawableName = "ic_save";
        else if ("باز کردن".equals(title)) drawableName = "ic_open";
        else if ("آزمایش".equals(title)) drawableName = "ic_test";
        else if ("خروجی".equals(title)) drawableName = "ic_export";
        int resource = getResources().getIdentifier(drawableName, "drawable", getPackageName());
        if (resource != 0) icon.setImageResource(resource);
        icon.setColorFilter(primary ? colorAccent() : colorMuted());
        item.addView(icon, new LinearLayout.LayoutParams(dp(20), dp(20)));

        TextView caption = text(title, 10, primary ? colorAccent() : colorText(), true);
        caption.setGravity(Gravity.CENTER);
        caption.setPadding(0, dp(2), 0, 0);
        item.addView(caption);
        item.setContentDescription(title);
        item.setOnClickListener(v -> action.run());
        item.setOnTouchListener((view, event) -> {
            int actionType = event.getActionMasked();
            if (actionType == android.view.MotionEvent.ACTION_DOWN) {
                view.animate().scaleX(0.96f).scaleY(0.96f).alpha(0.82f).setDuration(75).start();
            } else if (actionType == android.view.MotionEvent.ACTION_UP
                    || actionType == android.view.MotionEvent.ACTION_CANCEL) {
                view.animate().scaleX(1f).scaleY(1f).alpha(1f).setDuration(130).start();
            }
            return false;
        });
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -1, 1f);
        params.setMargins(dp(3), 0, dp(3), 0);
        bar.addView(item, params);
    }
    private LinearLayout buildDrawer() {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(16), dp(16), dp(16), dp(12));
        panel.setBackground(gradientRect(colorSurface(), colorCard(), 24, colorBorder()));
        panel.setElevation(dp(20));

        LinearLayout heading = new LinearLayout(this);
        heading.setGravity(Gravity.CENTER_VERTICAL);
        heading.setOrientation(LinearLayout.HORIZONTAL);

        LinearLayout titleGroup = new LinearLayout(this);
        titleGroup.setOrientation(LinearLayout.VERTICAL);
        TextView title = text("کتابخانه بلوک‌ها", 18, colorText(), true);
        TextView subtitle = text("بلوک مناسب را پیدا و به گراف اضافه کن", 10, colorMuted(), false);
        titleGroup.addView(title);
        LinearLayout.LayoutParams subParams = new LinearLayout.LayoutParams(-2, -2);
        subParams.topMargin = dp(2);
        titleGroup.addView(subtitle, subParams);
        heading.addView(titleGroup, new LinearLayout.LayoutParams(0, -2, 1f));

        Button close = compactButton("×");
        close.setTextSize(22);
        close.setTextColor(colorMuted());
        close.setOnClickListener(v -> closeDrawer());
        heading.addView(close, new LinearLayout.LayoutParams(dp(38), dp(38)));
        panel.addView(heading);

        View accentLine = new View(this);
        accentLine.setBackgroundColor(colorAccent());
        LinearLayout.LayoutParams accentParams = new LinearLayout.LayoutParams(dp(42), dp(2));
        accentParams.topMargin = dp(12);
        accentParams.bottomMargin = dp(12);
        panel.addView(accentLine, accentParams);

        EditText search = new EditText(this);
        search.setSingleLine(true);
        search.setTextSize(13);
        search.setHint("جست‌وجوی بلوک‌ها...");
        search.setTextColor(colorText());
        search.setHintTextColor(colorMuted());
        search.setPadding(dp(14), dp(7), dp(14), dp(7));
        search.setBackground(roundRect(colorButton(), colorBorder(), 14));
        search.setCompoundDrawablePadding(dp(8));
        int searchIcon = getResources().getIdentifier("ic_blocks", "drawable", getPackageName());
        if (searchIcon != 0) {
            android.graphics.drawable.Drawable drawable = getDrawable(searchIcon);
            if (drawable != null) {
                drawable.setTint(colorMuted());
                search.setCompoundDrawablesRelativeWithIntrinsicBounds(drawable, null, null, null);
            }
        }
        LinearLayout.LayoutParams searchParams = new LinearLayout.LayoutParams(-1, dp(46));
        searchParams.bottomMargin = dp(10);
        panel.addView(search, searchParams);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(false);
        scroll.setClipToPadding(false);
        LinearLayout items = new LinearLayout(this);
        items.setOrientation(LinearLayout.VERTICAL);
        addDrawerSection(items, "قالب و شخصی‌سازی");
        addDrawerItem(items, "محفظهٔ شخصی‌سازی",
                "یک ویرایشگر مستقل با فرم مالک، شرط‌های داخلی و خروجی‌های قابل استفاده در پیام‌ها می‌سازد.",
                () -> addTemplateCustomization());
        addDrawerSection(items, "پیام و پاسخ");
        addDrawerItem(items, "ارسال پیام", "یک پیام متنی برای کاربر می‌فرستد.",
                () -> addText());
        addDrawerItem(items, "نمایش صفحه‌کلید", "پیام را همراه دکمه‌های قابل انتخاب در روبیکا می‌فرستد.",
                () -> addKeypad());
        addDrawerItem(items, "حذف صفحه‌کلید", "صفحه‌کلید فعال گفتگو را جمع می‌کند.",
                () -> addAction("message.remove_keypad", new JSONObject(), "بلوک حذف صفحه‌کلید اضافه شد."));
        addDrawerItem(items, "دریافت پاسخ کاربر", "سؤال می‌پرسد، منتظر پاسخ می‌ماند و مقدار را در متغیر ذخیره می‌کند.",
                () -> addInputCapture());
        addDrawerSection(items, "مدیریت گروه");
        addDrawerItem(items, "محدودیت سرعت پیام", "برای هر عضو فاصلهٔ زمانی بین پیام‌ها تعیین می‌کند و پیام‌های زودتر را حذف می‌کند.",
                () -> addGroupSlowMode());
        addDrawerItem(items, "بررسی مدیر گروه", "بررسی می‌کند فرستندهٔ پیام مدیر گروه است یا عضو عادی.",
                () -> addGroupAdminCheck());
        addDrawerItem(items, "حذف پیام جاری", "پیامی را که همین رویداد را ایجاد کرده حذف می‌کند.",
                () -> addGroupAction("group.delete_message", new JSONObject(), "بلوک حذف پیام گروه اضافه شد."));
        addDrawerItem(items, "مسدودسازی عضو", "عضو مشخص‌شده را از گروه مسدود می‌کند؛ ربات باید مجوز مدیریت اعضا داشته باشد.",
                () -> addGroupUserAction("group.ban_member", "مسدودسازی عضو"));
        addDrawerItem(items, "آزادسازی عضو", "مسدودیت عضو مشخص‌شده را برمی‌دارد.",
                () -> addGroupUserAction("group.unban_member", "آزادسازی عضو"));
        addDrawerItem(items, "اطلاعات عضو", "اطلاعات عضو و نقش او را در یک متغیر ذخیره می‌کند.",
                () -> addGroupMemberLookup());
        addDrawerItem(items, "تعداد اعضای گروه", "تعداد فعلی اعضای گروه را در متغیر ذخیره می‌کند.",
                () -> addGroupValueAction("group.member_count", "group_member_count", "تعداد اعضای گروه"));
        addDrawerItem(items, "فهرست مدیران گروه", "فهرست مدیران گروه را در یک متغیر ذخیره می‌کند.",
                () -> addGroupValueAction("group.get_administrators", "group_admins", "فهرست مدیران گروه"));
        addDrawerSection(items, "تصمیم‌گیری");
        addDrawerItem(items, "بررسی یک شرط", "مقایسه متغیر یا بررسی Permission اکانت فعلی.",
                () -> addCondition());
        addDrawerSection(items, "اطلاعات و حافظه");
        addDrawerItem(items, "متغیر", "تعریف، محاسبه، نگهداری یا حذف یک مقدار در یک ابزار واحد.",
                () -> addUnifiedVariable());
        addDrawerItem(items, "ذخیره‌سازی اطلاعات", "ساخت، خواندن، ویرایش، حذف یا فهرست‌کردن رکوردهای عمومی با شناسه یکتا.",
                () -> showDataStoreForm(null));
        addDrawerSection(items, "زمان و تاریخ");
        addDrawerItem(items, "تاریخ و زمان فعلی", "انتخاب تقویم میلادی یا شمسی از فهرست بازشونده.",
                () -> showTimeNowForm(null));
        addDrawerItem(items, "قالب‌بندی تاریخ و زمان", "استخراج سال، ماه، روز، ساعت یا ساخت متن تاریخ دلخواه.",
                () -> showTimeFormatForm(null));
        addDrawerItem(items, "اختلاف زمانی", "محاسبه فاصله میان دو زمان بر حسب ثانیه، دقیقه، ساعت یا روز.",
                () -> showTimeDiffForm(null));
        addDrawerSection(items, "تولید مقادیر");
        addDrawerItem(items, "شناسه یکتا و مقدار تصادفی", "تولید شناسه امن یا عدد تصادفی در بازه مشخص.",
                () -> showValueGenerateForm(null));
        addDrawerSection(items, "فایل‌ها");
        addDrawerItem(items, "مدیریت فایل‌های پروژه", "افزودن، مشاهده و حذف فایل‌های همراه پروژه.",
                () -> manageProjectFiles());
        addDrawerItem(items, "دریافت و ذخیره فایل", "فایل پیام کاربر را با مالکیت انتخاب‌شده ذخیره می‌کند.",
                () -> addFileReceive());
        addDrawerItem(items, "انتخاب فایل پروژه", "ارجاع به فایل بسته‌بندی‌شده همراه پروژه.",
                () -> addFileProject());
        addDrawerItem(items, "اطلاعات فایل", "خواندن نام، نوع و اندازه فایل.",
                () -> addFileInspect());
        addDrawerItem(items, "بررسی وجود فایل", "اعتبار ارجاع فایل را بررسی می‌کند.",
                () -> addFileExists());
        addDrawerItem(items, "حذف فایل", "حذف فایل ذخیره‌شده با کنترل مالکیت.",
                () -> addFileDelete());
        addDrawerItem(items, "فهرست فایل‌ها", "گرفتن فهرست فایل‌های مجاز در محدوده انتخابی.",
                () -> addFileList());
        addDrawerItem(items, "ارسال فایل", "ارسال فایل ذخیره‌شده در گفتگو.",
                () -> addFileSend());
        addDrawerSection(items, "کنترل مسیر");
        addDrawerItem(items, "تکرار محدود", "اجرای یک مسیر به تعداد مشخص و ایمن.",
                () -> addRepeat());
        addDrawerItem(items, "تا وقتی شرط برقرار است", "حلقه شرطی با سقف تکرار.",
                () -> addWhile());
        addDrawerItem(items, "فقط بار اول / پس از بازه", "اجرا در اولین تعامل یا پس از بازه زمانی.",
                () -> addOnce());
        addDrawerItem(items, "مکث کوتاه", "اجرای این مسیر را چند لحظه متوقف می‌کند.",
                () -> addDelay());
        addDrawerSection(items, "پایان مسیر");
        addDrawerItem(items, "پایان مسیر", "فقط در انتهای شاخه‌های واقعی قرار بده؛ بدنهٔ حلقه پایان جداگانه ندارد.",
                () -> addEnd());

        scroll.addView(items);
        scroll.setVerticalScrollBarEnabled(false);
        search.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                String query = s.toString().trim().toLowerCase(java.util.Locale.ROOT);
                for (int i = 0; i < items.getChildCount(); i++) {
                    View child = items.getChildAt(i);
                    Object tag = child.getTag();
                    if (tag instanceof String && !"drawer_section".equals(tag)) {
                        child.setVisibility(((String) tag).contains(query) ? View.VISIBLE : View.GONE);
                    }
                }
                // Keep category headings only when at least one item in that category matches.
                for (int i = 0; i < items.getChildCount(); i++) {
                    View child = items.getChildAt(i);
                    if (!"drawer_section".equals(child.getTag())) continue;
                    boolean hasMatch = query.isEmpty();
                    for (int j = i + 1; j < items.getChildCount(); j++) {
                        View candidate = items.getChildAt(j);
                        if ("drawer_section".equals(candidate.getTag())) break;
                        if (candidate.getVisibility() == View.VISIBLE) {
                            hasMatch = true;
                            break;
                        }
                    }
                    child.setVisibility(hasMatch ? View.VISIBLE : View.GONE);
                }
            }
            @Override public void afterTextChanged(android.text.Editable s) { }
        });
        panel.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        return panel;
    }
    private void addDrawerSection(LinearLayout parent, String title) {
        LinearLayout row = new LinearLayout(this);
        row.setTag("drawer_section");
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(2), dp(13), dp(2), dp(7));
        TextView section = text(title, 11, colorAccent(), true);
        row.addView(section, new LinearLayout.LayoutParams(-2, -2));
        View line = new View(this);
        line.setBackgroundColor(darkMode ? 0xFF21384B : 0xFFDCE6EF);
        LinearLayout.LayoutParams lineParams = new LinearLayout.LayoutParams(0, dp(1), 1f);
        lineParams.setMargins(dp(10), 0, dp(2), 0);
        row.addView(line, lineParams);
        parent.addView(row);
    }
    private void addDrawerItem(LinearLayout parent, String title, String detail, Runnable action) {
        LinearLayout item = new LinearLayout(this);
        item.setOrientation(LinearLayout.HORIZONTAL);
        item.setGravity(Gravity.CENTER_VERTICAL);
        item.setPadding(dp(10), dp(10), dp(10), dp(10));
        item.setMinimumHeight(dp(64));
        item.setBackground(gradientRect(colorCard(), colorSurface(), 16, colorBorder()));
        item.setElevation(dp(1));
        item.setClickable(true);
        item.setFocusable(true);
        item.setTag((title + " " + detail).toLowerCase(java.util.Locale.ROOT));

        int iconResource = getResources().getIdentifier(drawerDrawable(title), "drawable", getPackageName());
        View iconTile;
        if (iconResource != 0) {
            ImageView vector = new ImageView(this);
            vector.setImageResource(iconResource);
            vector.setScaleType(ImageView.ScaleType.FIT_CENTER);
            vector.setPadding(dp(9), dp(9), dp(9), dp(9));
            vector.setColorFilter(colorAccent());
            iconTile = vector;
        } else {
            TextView glyph = text(drawerGlyph(title), 18, colorAccent(), true);
            glyph.setGravity(Gravity.CENTER);
            iconTile = glyph;
        }
        iconTile.setBackground(roundRect(
                darkMode ? 0x243AC8E7 : 0x1A157FA4, colorBorder(), 12));
        LinearLayout.LayoutParams iconParams = new LinearLayout.LayoutParams(dp(42), dp(42));
        iconParams.setMarginEnd(dp(11));
        item.addView(iconTile, iconParams);

        LinearLayout labels = new LinearLayout(this);
        labels.setOrientation(LinearLayout.VERTICAL);
        TextView name = text(title, 12, colorText(), true);
        TextView description = text(detail, 10, colorMuted(), false);
        description.setMaxLines(2);
        description.setEllipsize(android.text.TextUtils.TruncateAt.END);
        description.setPadding(0, dp(3), 0, 0);
        labels.addView(name);
        labels.addView(description);
        item.addView(labels, new LinearLayout.LayoutParams(0, -2, 1f));

        TextView add = text("＋", 18, colorAccent(), true);
        add.setGravity(Gravity.CENTER);
        item.addView(add, new LinearLayout.LayoutParams(dp(26), dp(32)));

        item.setOnClickListener(v -> {
            closeDrawer();
            action.run();
        });
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(7);
        parent.addView(item, params);
    }

    private String drawerDrawable(String title) {
        if (title.contains("دریافت و ذخیره فایل")) return "ic_save";
        if (title.contains("ارسال فایل")) return "ic_export";
        if (title.contains("اطلاعات فایل") || title.contains("انتخاب فایل پروژه")
                || title.contains("فایل‌های پروژه")) return "ic_open";
        if (title.contains("فهرست فایل")) return "ic_blocks";
        if (title.contains("بررسی وجود فایل")) return "ic_logic";
        if (title.contains("حذف فایل")) return "ic_storage";
        if (title.contains("صفحه‌کلید")) return "ic_keypad";
        if (title.contains("پیام") || title.contains("دریافت پاسخ")) return "ic_message";
        if (title.contains("پشتیبان") || title.contains("درخواست")) return "ic_support";
        if (title.contains("پایان مسیر")) return "";
        if (title.contains("تکرار") || title.contains("تا وقتی") || title.contains("فقط بار اول")
                || title.contains("یک‌باره") || title.contains("مکث"))
            return "ic_flow";
        if (title.contains("شرط")) return "ic_logic";
        if (title.contains("متغیر") || title.contains("حافظه") || title.contains("مقدار")) return "ic_storage";
        return "ic_blocks";
    }

    private String drawerGlyph(String title) {
        if (title.contains("دریافت و ذخیره فایل")) return "↓";
        if (title.contains("ارسال فایل")) return "↑";
        if (title.contains("انتخاب فایل پروژه")) return "▱";
        if (title.contains("اطلاعات فایل")) return "⌕";
        if (title.contains("بررسی وجود فایل")) return "✓";
        if (title.contains("حذف فایل")) return "×";
        if (title.contains("فهرست فایل")) return "☷";
        if (title.contains("صفحه‌کلید")) return "▦";
        if (title.contains("پیام") || title.contains("دریافت پاسخ")) return "✉";
        if (title.contains("پشتیبان") || title.contains("درخواست")) return "◎";
        if (title.contains("تکرار")) return "⟳";
        if (title.contains("تا وقتی")) return "↻";
        if (title.contains("فقط بار اول") || title.contains("یک‌باره")) return "◷";
        if (title.contains("شرط")) return "◇";
        if (title.contains("متغیر") || title.contains("حافظه") || title.contains("مقدار")) return "▤";
        if (title.contains("پایان")) return "■";
        if (title.contains("مکث")) return "Ⅱ";
        return "✦";
    }

    private void openDrawer() {
        if (drawerScrim == null || drawer == null) return;
        drawerScrim.setAlpha(0f);
        drawerScrim.setVisibility(View.VISIBLE);
        drawerScrim.animate().alpha(1f).setDuration(190).start();
        drawer.setVisibility(View.VISIBLE);
        drawer.setAlpha(0f);
        drawer.setTranslationX(-Math.max(dp(40), drawer.getLayoutParams().width * 0.24f));
        drawer.animate().translationX(0f).alpha(1f).setDuration(230)
                .setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
    }

    private void closeDrawer() {
        if (drawerScrim != null) {
            drawerScrim.animate().alpha(0f).setDuration(150)
                    .withEndAction(() -> drawerScrim.setVisibility(View.GONE)).start();
        }
        if (drawer != null && drawer.getVisibility() == View.VISIBLE) {
            drawer.animate().translationX(-Math.max(dp(40), drawer.getLayoutParams().width * 0.24f))
                    .alpha(0f).setDuration(170)
                    .withEndAction(() -> {
                        drawer.setVisibility(View.GONE);
                        drawer.setTranslationX(0f);
                        drawer.setAlpha(1f);
                    }).start();
        }
    }

    private void showSettings() {
        String[] options = {
                darkMode ? "فعال کردن حالت روشن" : "فعال کردن حالت شب",
                "مدیریت پروژه‌ها", "ذخیره پروژه در فایل", "باز کردن پروژه از فایل",
                "گرفتن خروجی برای موتور ربات", "دسترسی اپراتورهای پشتیبانی",
                "ساخت قالب ربات پشتیبانی", "مدیریت ربات‌ها"
        };
        showStyledChoiceDialog("تنظیمات", options, which -> {
            if (which == 0) toggleTheme();
            else if (which == 1) showProjectManager();
            else if (which == 2) saveProject();
            else if (which == 3) openProject();
            else if (which == 4) exportPackage();
            else if (which == 5) showOperatorSettings();
            else if (which == 6) createSupportBlueprint();
            else startActivity(new Intent(this, BotManagementActivity.class));
        });
    }

    private File projectDirectory() {
        File directory = new File(getFilesDir(), "projects");
        if (!directory.exists() && !directory.mkdirs())
            throw new IllegalStateException("ساخت پوشه پروژه‌ها ممکن نشد.");
        return directory;
    }

    private String safeProjectName(String raw) {
        String value = raw == null ? "" : raw.trim();
        if (value.toLowerCase(java.util.Locale.ROOT).endsWith(".nexproj"))
            value = value.substring(0, value.length() - 8);
        StringBuilder safe = new StringBuilder();
        for (int i = 0; i < value.length() && safe.length() < 64; i++) {
            char ch = value.charAt(i);
            safe.append("/\\:*?\"<>|".indexOf(ch) >= 0 ? '_' : ch);
        }
        String result = safe.toString().trim();
        if (result.isEmpty() || ".".equals(result) || "..".equals(result))
            throw new IllegalArgumentException("نام پروژه معتبر نیست.");
        return result;
    }

    private void showProjectManager() {
        try {
            File[] files = projectDirectory().listFiles((directory, name) ->
                    name.toLowerCase(java.util.Locale.ROOT).endsWith(".nexproj"));
            if (files == null) files = new File[0];
            java.util.Arrays.sort(files, (left, right) ->
                    Long.compare(right.lastModified(), left.lastModified()));
            final File[] projects = files;
            String[] labels = new String[projects.length + 1];
            for (int i = 0; i < projects.length; i++) labels[i] = projects[i].getName();
            labels[projects.length] = "＋ ذخیره پروژه فعلی";
            showStyledChoiceDialog("پروژه‌های من", labels, which -> {
                if (which == projects.length) requestSaveLocalProject(currentProjectName);
                else showLocalProjectActions(projects[which]);
            });
        } catch (Exception error) {
            toast("مدیریت پروژه‌ها باز نشد: " + error.getMessage());
        }
    }

    private void requestSaveLocalProject(String initialName) {
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام پروژه", initialName == null || initialName.isEmpty()
                ? "پروژه جدید" : initialName);
        showFormDialog("ذخیره در پروژه‌های من", fields, () -> {
            String safe = safeProjectName(name.getText().toString());
            File destination = new File(projectDirectory(), safe + ".nexproj");
            if (destination.exists()) {
                new AlertDialog.Builder(this)
                        .setTitle("جایگزینی پروژه")
                        .setMessage("پروژه‌ای با این نام وجود دارد. جایگزین شود؟")
                        .setNegativeButton("لغو", null)
                        .setPositiveButton("جایگزینی", (dialog, which) -> writeLocalProject(destination, safe))
                        .show();
            } else {
                writeLocalProject(destination, safe);
            }
        });
    }

    private void writeLocalProject(File destination, String projectName) {
        try (OutputStream output = new FileOutputStream(destination)) {
            output.write(graph.toProjectJson().toString(2).getBytes(StandardCharsets.UTF_8));
            output.flush();
            currentProjectName = projectName;
            saveAutosave(captureGraphSnapshot());
            toast("پروژه در Nexora ذخیره شد.");
        } catch (Exception error) {
            toast("ذخیره پروژه انجام نشد: " + error.getMessage());
        }
    }

    private void showLocalProjectActions(File project) {
        showStyledChoiceDialog(project.getName(),
                new String[] {"باز کردن پروژه", "کپی پروژه", "تغییر نام", "حذف پروژه"},
                which -> {
                    if (which == 0) loadLocalProject(project);
                    else if (which == 1) copyLocalProject(project);
                    else if (which == 2) renameLocalProject(project);
                    else new AlertDialog.Builder(this)
                            .setTitle("حذف پروژه")
                            .setMessage("پروژه «" + project.getName() + "» حذف شود؟")
                            .setNegativeButton("بازگشت", null)
                            .setPositiveButton("حذف", (dialog, selected) -> {
                                if (project.delete()) {
                                    if (project.getName().equals(currentProjectName + ".nexproj"))
                                        currentProjectName = "";
                                    toast("پروژه حذف شد.");
                                } else toast("حذف پروژه انجام نشد.");
                                showProjectManager();
                            }).show();
                });
    }

    private void copyLocalProject(File project) {
        String baseName = project.getName().replaceFirst("(?i)\\.nexproj$", "");
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام نسخهٔ کپی", baseName + " - کپی");
        showFormDialog("کپی پروژه", fields, () -> {
            String safe = safeProjectName(name.getText().toString());
            File target = new File(projectDirectory(), safe + ".nexproj");
            if (target.exists())
                throw new IllegalArgumentException("پروژه‌ای با این نام وجود دارد.");
            try (InputStream input = new java.io.FileInputStream(project);
                 OutputStream output = new FileOutputStream(target)) {
                output.write(readLimited(input));
                output.flush();
            } catch (Exception error) {
                target.delete();
                throw new IllegalStateException("کپی پروژه انجام نشد: " + error.getMessage());
            }
            toast("یک کپی مستقل از پروژه ساخته شد.");
            showProjectManager();
        });
    }

    private void renameLocalProject(File project) {
        String oldName = project.getName();
        if (oldName.toLowerCase(java.util.Locale.ROOT).endsWith(".nexproj"))
            oldName = oldName.substring(0, oldName.length() - 8);
        final String originalProjectName = oldName;
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام جدید پروژه", originalProjectName);
        showFormDialog("تغییر نام پروژه", fields, () -> {
            String safe = safeProjectName(name.getText().toString());
            File target = new File(projectDirectory(), safe + ".nexproj");
            if (target.exists()) throw new IllegalArgumentException("پروژه‌ای با این نام وجود دارد.");
            if (!project.renameTo(target))
                throw new IllegalStateException("تغییر نام پروژه انجام نشد.");
            if (originalProjectName.equals(currentProjectName)) currentProjectName = safe;
            toast("نام پروژه تغییر کرد.");
        });
    }

    private void loadLocalProject(File project) {
        try (InputStream input = new java.io.FileInputStream(project)) {
            JSONObject document = new JSONObject(
                    new String(readLimited(input), StandardCharsets.UTF_8));
            graph = GraphDocument.fromProjectJson(document);
            currentProjectName = project.getName().replaceFirst("(?i)\\.nexproj$", "");
            project.setLastModified(System.currentTimeMillis());
            buildScreen();
            toast("پروژه باز شد.");
        } catch (Exception error) {
            toast("باز کردن پروژه انجام نشد: " + error.getMessage());
        }
    }

    private String normalizeOperatorSenderIds(String raw) {
        java.util.LinkedHashSet<String> ids = new java.util.LinkedHashSet<>();
        String value = raw == null ? "" : raw.trim();
        if (!value.isEmpty()) {
            for (String part : value.split("[,،;\\r\\n]+")) {
                String id = part.trim();
                if (id.isEmpty()) continue;
                if (id.length() > 128)
                    throw new IllegalArgumentException("هر شناسه اپراتور حداکثر ۱۲۸ نویسه است.");
                ids.add(id);
                if (ids.size() > 20)
                    throw new IllegalArgumentException("حداکثر ۲۰ اپراتور مجاز می‌توانند ثبت شوند.");
            }
        }
        StringBuilder normalized = new StringBuilder();
        for (String id : ids) {
            if (normalized.length() > 0) normalized.append(',');
            normalized.append(id);
        }
        return normalized.toString();
    }

    private void showOperatorSettings() {
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        LinearLayout fields = formContainer();
        EditText chat = addField(fields, "شناسه گفت‌وگوی مشترک پشتیبانی در روبیکا",
                prefs.getString(OPERATOR_CHAT, ""));
        EditText sender = addMultilineField(fields,
                "شناسه‌های کاربری اپراتورهای مجاز؛ هر شناسه در یک خط",
                prefs.getString(OPERATOR_SENDER, ""));
        fields.addView(text("همه درخواست‌های تازه به گفت‌وگوی بالا فرستاده می‌شوند. اعضای آن گفت‌وگو پیام‌ها را می‌بینند؛ فقط شناسه‌هایی که اینجا ثبت می‌کنی اجازه دارند با فرمان‌های بات پاسخ بدهند یا درخواست را ببندند. ابتدا بات را به گفت‌وگوی مشترک اضافه کن.", 11, colorMuted(), false));
        showFormDialog("دسترسی اپراتورهای پشتیبانی", fields, () -> {
            String chatId = chat.getText().toString().trim();
            String senderIds = normalizeOperatorSenderIds(sender.getText().toString());
            if (chatId.isEmpty() != senderIds.isEmpty())
                throw new IllegalArgumentException("شناسه گفت‌وگو و فهرست اپراتورهای مجاز باید با هم تنظیم شوند.");
            prefs.edit().putString(OPERATOR_CHAT, chatId)
                    .putString(OPERATOR_SENDER, senderIds).apply();
            toast(chatId.isEmpty() ? "دسترسی پشتیبانی پاک شد." : "دسترسی اپراتورها ذخیره شد.");
        });
    }

    private void toggleTheme() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putBoolean(DARK_MODE, !darkMode).apply();
        recreate();
    }

    private String branchOutputLabel(String output) {
        switch (output) {
            case "true": return "بله";
            case "false": return "خیر";
            case "captured": return "دریافت شد";
            case "waiting": return "انتظار";
            case "invalid": return "نامعتبر";
            case "exhausted": return "اتمام تلاش";
            case "body": return "بدنه";
            case "done": return "خروج";
            case "proceed": return "اجرا";
            case "skipped": return "رد شد";
            case "success": return "موفق";
            case "failed": return "ناموفق";
            case "sent": return "ارسال شد";
            case "unconfigured": return "بدون مقصد";
            case "found": return "پیدا شد";
            case "not_found": return "پیدا نشد";
            case "updated": return "به‌روزرسانی شد";
            case "exists": return "موجود";
            case "missing": return "ناموجود";
            case "deleted": return "حذف شد";
            default: return "ادامه";
        }
    }

    private interface ChoiceAction { void onChoose(int index); }

    private void showStyledChoiceDialog(String title, String[] choices, ChoiceAction action) {
        LinearLayout rows = new LinearLayout(this);
        rows.setOrientation(LinearLayout.VERTICAL);
        rows.setPadding(dp(9), dp(8), dp(9), dp(8));
        if (choices == null || choices.length == 0) {
            rows.addView(text("موردی برای نمایش وجود ندارد.", 12, colorMuted(), false));
        } else {
            for (int i = 0; i < choices.length; i++) {
                final int index = i;
                LinearLayout row = new LinearLayout(this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setPadding(dp(13), dp(11), dp(13), dp(11));
                row.setBackground(gradientRect(colorCard(), colorSurface(), 13, colorBorder()));
                TextView marker = text("›", 22, colorAccent(), true);
                marker.setGravity(Gravity.CENTER);
                row.addView(marker, new LinearLayout.LayoutParams(dp(28), dp(34)));
                TextView labelView = text(choices[i], 13, colorText(), true);
                row.addView(labelView, new LinearLayout.LayoutParams(0, -2, 1f));
                LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
                params.bottomMargin = dp(6);
                rows.addView(row, params);
                row.setOnClickListener(v -> {
                    if (action != null) action.onChoose(index);
                });
                row.setOnTouchListener((v, event) -> {
                    if (event.getActionMasked() == android.view.MotionEvent.ACTION_DOWN)
                        v.setAlpha(0.72f);
                    else if (event.getActionMasked() == android.view.MotionEvent.ACTION_UP
                            || event.getActionMasked() == android.view.MotionEvent.ACTION_CANCEL)
                        v.setAlpha(1f);
                    return false;
                });
            }
        }
        ScrollView scroll = new ScrollView(this);
        scroll.addView(rows);
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(title)
                .setView(scroll)
                .setNegativeButton("بستن", null)
                .create();
        if (choices != null && choices.length > 0) {
            for (int i = 0; i < rows.getChildCount(); i++) {
                final int index = i;
                rows.getChildAt(i).setOnClickListener(v -> {
                    dialog.dismiss();
                    if (action != null) action.onChoose(index);
                });
            }
        }
        dialog.show();
        if (dialog.getWindow() != null) {
            dialog.getWindow().setBackgroundDrawable(
                    gradientRect(colorSurface(), colorCard(), 18, colorBorder()));
            dialog.getWindow().setLayout(Math.min(
                    getResources().getDisplayMetrics().widthPixels - dp(28), dp(480)),
                    ViewGroup.LayoutParams.WRAP_CONTENT);
        }
        dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setTextColor(colorMuted());
    }

    private void showNodeMenu(GraphDocument.Node node) {
        if (node == null) return;
        if ("trigger.message".equals(node.kind)) {
            toast("این بلوک، نقطه شروع ربات است و قابل حذف نیست.");
            return;
        }
        boolean isEndNode = "flow.end".equals(node.kind);
        boolean customizationContainer = "template.customization".equals(node.kind);
        boolean hasEditableSettings = !isEndNode && !customizationContainer
                && !"message.remove_keypad".equals(node.kind) && !"data.record".equals(node.kind);
        LinearLayout rows = new LinearLayout(this);
        rows.setOrientation(LinearLayout.VERTICAL);
        rows.setPadding(dp(10), dp(10), dp(10), dp(4));
        ScrollView menuScroll = new ScrollView(this);
        menuScroll.setFillViewport(false);
        menuScroll.addView(rows);
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(label(node.kind))
                .setView(menuScroll)
                .setNegativeButton("انصراف", null)
                .create();
        List<GraphDocument.Edge> incomingEdges = new ArrayList<>();
        for (GraphDocument.Edge edge : graph.edges)
            if (edge.to.equals(node.id)) incomingEdges.add(edge);
        if (incomingEdges.size() == 1) {
            addNodeMenuOption(rows, "↧", "درج بلوک قبل از این",
                    "کتابخانه را باز می‌کند تا یک بلوک را دقیقاً قبل از این نقطه اضافه کنی.",
                    colorAccent(), () -> {
                        dialog.dismiss();
                        try {
                            graph.setInsertionBeforeNode(node.id);
                            status.setText("محل درج قبل از «" + label(node.kind) + "» انتخاب شد.");
                            openDrawer();
                        } catch (Exception error) {
                            toast(error.getMessage());
                        }
                    });
        } else if (incomingEdges.size() > 1) {
            for (GraphDocument.Edge edge : incomingEdges) {
                GraphDocument.Node from = graph.findNode(edge.from);
                if (from == null) continue;
                String optionTitle = "درج از ورودی «" + branchOutputLabel(edge.output) + "»";
                String optionDetail = "بعد از «" + label(from.kind) + "» و قبل از «" + label(node.kind) + "»";
                addNodeMenuOption(rows, "↧", optionTitle, optionDetail, colorAccent(), () -> {
                    dialog.dismiss();
                    graph.setInsertionTarget(edge.from, edge.output);
                    status.setText("مسیر ورودی انتخاب شد؛ بلوک را در این اتصال درج کن.");
                    openDrawer();
                });
            }
        }
        if (customizationContainer) {
            addNodeMenuOption(rows, "⚙", "باز کردن ویرایشگر داخلی",
                    "وارد گراف مستقل فرم، شرط‌ها و خروجی‌های شخصی‌سازی شو.",
                    colorAccent(), () -> {
                        dialog.dismiss();
                        openTemplateCustomization(node);
                    });
        } else {
            addNodeMenuOption(rows, "⧉", "تکثیر بلوک",
                    "یک نسخهٔ مستقل از این بلوک کنار نسخهٔ فعلی می‌سازد.",
                    colorAccent(), () -> {
                        dialog.dismiss();
                        try {
                            GraphDocument.Node duplicate = graph.duplicateNode(node.id);
                            changed("نسخهٔ مستقل بلوک ساخته شد؛ آن را به مسیر دلخواه وصل کن.");
                            if (canvas != null) canvas.focusNode(duplicate.id);
                        } catch (Exception error) {
                            toast(error.getMessage());
                        }
                    });
        }
        if (hasEditableSettings) {
            addNodeMenuOption(rows, "✎", "ویرایش بلوک",
                    "تنظیمات و رفتار این بلوک را تغییر بده.", colorAccent(),
                    () -> { dialog.dismiss(); editNode(node); });
        }
        addNodeMenuOption(rows, "×", "حذف بلوک",
                "این بلوک را حذف کن؛ اتصال‌های ورودیِ بدون ادامه باز می‌مانند.", 0xFFFF829C,
                () -> { dialog.dismiss(); confirmDelete(node); });
        dialog.show();
        if (dialog.getWindow() != null) {
            dialog.getWindow().setBackgroundDrawable(
                    gradientRect(colorSurface(), colorCard(), 18, colorBorder()));
            dialog.getWindow().setLayout(Math.min(
                    getResources().getDisplayMetrics().widthPixels - dp(28), dp(480)),
                    ViewGroup.LayoutParams.WRAP_CONTENT);
        }
        dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setTextColor(colorMuted());
    }

    private void addNodeMenuOption(LinearLayout parent, String glyph, String title,
                                   String subtitle, int accent, Runnable action) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(12), dp(10), dp(12), dp(10));
        row.setBackground(gradientRect(colorCard(), colorSurface(), 14, colorBorder()));
        TextView icon = text(glyph, 23, accent, true);
        icon.setGravity(Gravity.CENTER);
        row.addView(icon, new LinearLayout.LayoutParams(dp(42), dp(42)));
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(8), 0, 0, 0);
        content.addView(text(title, 13, colorText(), true));
        content.addView(text(subtitle, 10, colorMuted(), false));
        row.addView(content, new LinearLayout.LayoutParams(0, -2, 1f));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(7);
        parent.addView(row, params);
        row.setOnClickListener(v -> action.run());
    }

    private void confirmDelete(GraphDocument.Node node) {
        new AlertDialog.Builder(this)
                .setTitle("حذف بلوک")
                .setMessage("این بلوک از گراف حذف شود؟ بلوک‌های جداشده در صفحه باقی می‌مانند تا بتوانی دوباره آن‌ها را وصل کنی.")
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
        fields.addView(text("یک شرط بساز؛ در صورت نیاز با «افزودن شرط» آن را گسترش بده.", 12, colorMuted(), false));
        Spinner mode = spinner(new String[] {"همه شرط‌ها برقرار باشند (و)", "حداقل یکی برقرار باشد (یا)"});
        fields.addView(mode, spinnerParams());

        LinearLayout conditionList = formContainer();
        fields.addView(conditionList);
        List<ConditionForm> conditions = new ArrayList<>();
        conditions.add(createConditionForm(conditionList, "شرط ۱", null));

        LinearLayout controls = new LinearLayout(this);
        controls.setOrientation(LinearLayout.HORIZONTAL);
        Button add = button("＋ افزودن شرط", false);
        Button remove = button("− حذف آخرین", false);
        LinearLayout.LayoutParams controlParams = new LinearLayout.LayoutParams(0, dp(44), 1f);
        controlParams.setMargins(dp(3), dp(4), dp(3), dp(8));
        controls.addView(add, controlParams);
        controls.addView(remove, controlParams);
        fields.addView(controls);
        add.setOnClickListener(v -> {
            if (conditions.size() >= 8) { toast("حداکثر ۸ شرط می‌توانی اضافه کنی."); return; }
            conditions.add(createConditionForm(conditionList, "شرط " + (conditions.size() + 1), null));
        });
        remove.setOnClickListener(v -> {
            if (conditions.size() <= 1) { toast("حداقل یک شرط لازم است."); return; }
            ConditionForm last = conditions.remove(conditions.size() - 1);
            conditionList.removeView(last.container);
        });

        EditText yes = addField(fields, "اگر برقرار بود", "شرط برقرار است.");
        EditText no = addField(fields, "اگر برقرار نبود", "شرط برقرار نیست.");
        showFormDialog("ساخت شرط", fields, () -> {
            List<JSONObject> configs = new ArrayList<>();
            for (ConditionForm condition : conditions) configs.add(conditionConfig(condition));
            if (configs.size() == 1) {
                graph.addSingleCondition(configs.get(0), yes.getText().toString(), no.getText().toString());
            } else {
                graph.addConditionGroup(mode.getSelectedItemPosition() == 0 ? "AND" : "OR",
                        configs, yes.getText().toString(), no.getText().toString());
            }
            GraphValidator.validate(graph);
            changed("شرط اضافه شد؛ می‌توانی مسیر بله و خیر را جداگانه ادامه بدهی.");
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
        form.conditionType = spinner(new String[] {"مقایسه متغیر", "بررسی دسترسی"});
        section.addView(text("نوع شرط", 11, colorMuted(), false));
        section.addView(form.conditionType, spinnerParams());
        LinearLayout comparisonSection = new LinearLayout(this);
        comparisonSection.setOrientation(LinearLayout.VERTICAL);
        LinearLayout permissionSection = new LinearLayout(this);
        permissionSection.setOrientation(LinearLayout.VERTICAL);
        form.permissionKey = addField(permissionSection, "نام Permission",
                existing == null ? "support.reply" : existing.optString("permission", "support.reply"));
        permissionSection.addView(text("مثال: support.reply یا account.manage", 10, colorMuted(), false));

        comparisonSection.addView(text("\u06a9\u062f\u0627\u0645\u0020\u0628\u062e\u0634\u0020\u0628\u0631\u0631\u0633\u06cc\u0020\u0634\u0648\u062f\u061f", 11, colorMuted(), false));
        String[][] availableVariables = availableVariableChoices();
        form.variableCodes = availableVariables[0];
        form.variableLabels = availableVariables[1];
        form.selectedVariable = existing == null ? "message_text" : existing.optString("variable", "message_text");
        int selectedVariableIndex = indexOf(form.variableCodes, form.selectedVariable);
        if (selectedVariableIndex < 0) {
            form.variableCodes = java.util.Arrays.copyOf(form.variableCodes, form.variableCodes.length + 1);
            form.variableLabels = java.util.Arrays.copyOf(form.variableLabels, form.variableLabels.length + 1);
            form.variableCodes[form.variableCodes.length - 1] = form.selectedVariable;
            form.variableLabels[form.variableLabels.length - 1] = "متغیر فعلی: " + form.selectedVariable;
            selectedVariableIndex = form.variableCodes.length - 1;
        }
        final Runnable[] refreshConditionValueRef = new Runnable[] {null};
        form.variableButton = button(form.variableLabels[selectedVariableIndex] + "  ▾", false);
        form.variableButton.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
        form.variableButton.setOnClickListener(v -> {
            new AlertDialog.Builder(this)
                    .setTitle("انتخاب متغیر برای شرط")
                    .setItems(form.variableLabels, (dialog, which) -> {
                        form.selectedVariable = form.variableCodes[which];
                        form.variableButton.setText(form.variableLabels[which] + "  ▾");
                        if (refreshConditionValueRef[0] != null)
                            refreshConditionValueRef[0].run();
                    })
                    .setNeutralButton("متغیر سفارشی", (dialog, which) -> {
                        EditText custom = new EditText(this);
                        custom.setSingleLine(true);
                        custom.setHint("نام متغیر (لاتین)");
                        custom.setText(form.selectedVariable);
                        new AlertDialog.Builder(this)
                                .setTitle("انتخاب متغیر سفارشی")
                                .setView(custom)
                                .setNegativeButton("لغو", null)
                                .setPositiveButton("انتخاب", (d, w) -> {
                                    String value = custom.getText().toString().trim();
                                    if (!value.matches("[A-Za-z_][A-Za-z0-9_]*")) {
                                        toast("نام متغیر معتبر نیست.");
                                        return;
                                    }
                                    form.selectedVariable = value;
                                    form.variableButton.setText("متغیر سفارشی: " + value + "  ▾");
                                    if (refreshConditionValueRef[0] != null)
                                        refreshConditionValueRef[0].run();
                                }).show();
                    })
                    .setNegativeButton("بستن", null)
                    .show();
        });
        comparisonSection.addView(form.variableButton, spinnerParams());
        comparisonSection.addView(text("چه چیزی بررسی شود؟", 11, colorMuted(), false));
        form.operatorCodes = existing == null ? BASIC_OPERATOR_CODES : OPERATOR_CODES;
        form.operator = spinner(existing == null ? BASIC_OPERATOR_LABELS : OPERATOR_LABELS);
        comparisonSection.addView(form.operator, spinnerParams());

        String currentValue = existing == null ? "\u0633\u0644\u0627\u0645" : existing.optString("value");
        LinearLayout valueSection = new LinearLayout(this);
        valueSection.setOrientation(LinearLayout.VERTICAL);
        LinearLayout textComparisonSection = new LinearLayout(this);
        textComparisonSection.setOrientation(LinearLayout.VERTICAL);
        form.value = addField(textComparisonSection,
                "\u0645\u0642\u062f\u0627\u0631\u06cc\u0020\u06a9\u0647\u0020\u0628\u0627\u06cc\u062f\u0020\u0628\u0631\u0631\u0633\u06cc\u0020\u0634\u0648\u062f",
                currentValue);
        addVariableInsertionRow(textComparisonSection, form.value);
        valueSection.addView(textComparisonSection);
        String[][] buttonChoices = keypadButtonChoices(
                existing == null ? "" : existing.optString("value"));
        form.buttonChoiceCodes = buttonChoices[0];
        TextView buttonChoiceLabel = text("عنوان دکمه", 11, colorMuted(), true);
        valueSection.addView(buttonChoiceLabel);
        form.buttonChoice = spinner(buttonChoices[1]);
        int savedButtonIndex = indexOf(form.buttonChoiceCodes, currentValue);
        if (savedButtonIndex >= 0) form.buttonChoice.setSelection(savedButtonIndex);
        valueSection.addView(form.buttonChoice, spinnerParams());
        comparisonSection.addView(valueSection);
        form.negate = new CheckBox(this);
        form.negate.setText("\u0646\u062a\u06cc\u062c\u0647\u0020\u0627\u06cc\u0646\u0020\u0634\u0631\u0637\u0020\u0628\u0631\u0639\u06a9\u0633\u0020\u0634\u0648\u062f");
        form.negate.setTextSize(12);
        form.negate.setTextColor(colorText());
        form.negate.setButtonTintList(ColorStateList.valueOf(colorAccent()));
        form.negate.setChecked(existing != null
                && existing.optBoolean("editor_negate", false));
        comparisonSection.addView(form.negate);

        Runnable refreshConditionValue = () -> {
            int selected = Math.max(0, Math.min(form.operator.getSelectedItemPosition(), form.operatorCodes.length - 1));
            String selectedOperator = form.operatorCodes[selected];
            boolean needsValue = !("is_empty".equals(selectedOperator)
                    || "not_empty".equals(selectedOperator) || "exists".equals(selectedOperator)
                    || "not_exists".equals(selectedOperator) || "is_true".equals(selectedOperator)
                    || "is_false".equals(selectedOperator));
            boolean numeric = "gt".equals(selectedOperator) || "gte".equals(selectedOperator)
                    || "lt".equals(selectedOperator) || "lte".equals(selectedOperator);
            boolean buttonIdMode = "button_id".equals(form.selectedVariable);
            form.value.setInputType(numeric
                    ? android.text.InputType.TYPE_CLASS_NUMBER
                    | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED
                    | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
                    : android.text.InputType.TYPE_CLASS_TEXT
                    | android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
            valueSection.setVisibility(needsValue ? View.VISIBLE : View.GONE);
            textComparisonSection.setVisibility(
                    needsValue && !buttonIdMode ? View.VISIBLE : View.GONE);
            buttonChoiceLabel.setVisibility(
                    needsValue && buttonIdMode ? View.VISIBLE : View.GONE);
            form.buttonChoice.setVisibility(
                    needsValue && buttonIdMode ? View.VISIBLE : View.GONE);
        };
        refreshConditionValueRef[0] = refreshConditionValue;
        form.operator.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parentView, View view,
                                                 int position, long id) {
                refreshConditionValue.run();
            }
            @Override public void onNothingSelected(AdapterView<?> parentView) { }
        });

        if (existing != null) {
            String currentVariable = existing.optString("variable", "message_text");
            form.selectedVariable = currentVariable;
            int variableIndex = indexOf(form.variableCodes, currentVariable);
            String variableLabel = variableIndex >= 0
                    ? form.variableLabels[variableIndex] : "متغیر فعلی: " + currentVariable;
            form.variableButton.setText(variableLabel + "  ▾");
            int operatorIndex = indexOf(form.operatorCodes, existing.optString("operator", "eq"));
            if (operatorIndex >= 0) form.operator.setSelection(operatorIndex);
        }

        section.addView(comparisonSection);
        section.addView(permissionSection);
        form.conditionType.setSelection(existing != null
                && "permission".equals(existing.optString("condition_type", "variable")) ? 1 : 0);
        Runnable refreshConditionType = () -> {
            boolean permissionMode = form.conditionType.getSelectedItemPosition() == 1;
            comparisonSection.setVisibility(permissionMode ? View.GONE : View.VISIBLE);
            permissionSection.setVisibility(permissionMode ? View.VISIBLE : View.GONE);
        };
        form.conditionType.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parentView, View view,
                                                 int position, long id) {
                refreshConditionType.run();
            }
            @Override public void onNothingSelected(AdapterView<?> parentView) { }
        });
        refreshConditionType.run();

        LinearLayout.LayoutParams sectionParams =
                new LinearLayout.LayoutParams(-1, -2);
        sectionParams.bottomMargin = dp(8);
        parent.addView(section, sectionParams);
        form.operator.post(refreshConditionValue);
        return form;
    }

    private String[][] availableVariableChoices() {
        java.util.Set<String> unreachable = graph.unreachableNodeIds();
        List<GraphDocument.Node> executableNodes = new ArrayList<>();
        for (GraphDocument.Node node : graph.nodes) {
            if (!unreachable.contains(node.id)) executableNodes.add(node);
        }
        String[][] base = VariableRegistry.choices(executableNodes);
        java.util.LinkedHashMap<String, String> choices = new java.util.LinkedHashMap<>();
        for (int i = 0; i < base[0].length; i++) choices.put(base[0][i], base[1][i]);
        // Container declarations are deliberately detached from the main flow;
        // expose only their explicitly declared output variables to main-flow editors.
        for (GraphDocument.Node node : graph.nodes) {
            if (!"template.customization".equals(node.kind)) continue;
            org.json.JSONObject inner = node.config.optJSONObject("graph");
            org.json.JSONArray innerNodes = inner == null ? null : inner.optJSONArray("nodes");
            if (innerNodes == null) continue;
            for (int i = 0; i < innerNodes.length(); i++) {
                org.json.JSONObject item = innerNodes.optJSONObject(i);
                if (item == null || !"template.output".equals(item.optString("kind"))) continue;
                org.json.JSONObject config = item.optJSONObject("config");
                if (config == null) continue;
                String key = config.optString("key", "").trim();
                if (key.matches("[a-z][a-z0-9_]{0,47}"))
                    choices.put("template." + key, "خروجی شخصی‌سازی: " + key);
            }
        }
        return new String[][] {
                choices.keySet().toArray(new String[0]),
                choices.values().toArray(new String[0])
        };
    }

    /** Visible labels map to private button IDs; IDs are never shown in the picker. */
    private String[][] keypadButtonChoices(String currentId) {
        java.util.LinkedHashMap<String, String> choices = new java.util.LinkedHashMap<>();
        int keypadNumber = 0;
        java.util.Set<String> unreachable = graph.unreachableNodeIds();
        for (GraphDocument.Node node : graph.nodes) {
            if (!"message.send_keypad".equals(node.kind) || unreachable.contains(node.id)) continue;
            keypadNumber++;
            org.json.JSONArray rows = node.config.optJSONArray("rows");
            org.json.JSONArray ids = node.config.optJSONArray("button_ids");
            if (rows == null || ids == null) continue;
            for (int row = 0; row < rows.length() && row < ids.length(); row++) {
                org.json.JSONArray labels = rows.optJSONArray(row);
                org.json.JSONArray rowIds = ids.optJSONArray(row);
                if (labels == null || rowIds == null) continue;
                for (int col = 0; col < labels.length() && col < rowIds.length(); col++) {
                    String buttonId = rowIds.optString(col, "").trim();
                    String buttonText = labels.optString(col, "").trim();
                    if (buttonId.isEmpty() || buttonText.isEmpty()) continue;
                    String visible = "«" + buttonText + "» · صفحه‌کلید " + keypadNumber
                            + " · ردیف " + (row + 1);
                    choices.putIfAbsent(buttonId, visible);
                }
            }
        }
        if (currentId != null && !currentId.trim().isEmpty()
                && !choices.containsKey(currentId)) {
            choices.put(currentId, "دکمه قدیمی یا حذف‌شده (فقط برای حفظ شرط فعلی)");
        }
        if (choices.isEmpty()) {
            return new String[][] {
                    new String[] {""},
                    new String[] {"هنوز دکمه‌ای در صفحه‌کلیدها تعریف نشده است"}
            };
        }
        return new String[][] {
                choices.keySet().toArray(new String[0]),
                choices.values().toArray(new String[0])
        };
    }

    private void addVariableInsertionRow(LinearLayout parent, EditText target) {
        enableVariableAutocomplete(target);
        TextView hint = text("با نوشتن { فهرست متغیرها باز می‌شود؛ قالب نهایی مثل {{customer_name}} است.",
                10, colorMuted(), false);
        hint.setPadding(0, dp(2), 0, dp(5));
        parent.addView(hint);

        Button insert = button("＋ درج متغیر در متن", false);
        insert.setTextSize(11);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(40));
        params.bottomMargin = dp(8);
        parent.addView(insert, params);
        insert.setOnClickListener(v -> {
            String[][] choices = availableVariableChoices();
            AlertDialog chooser = new AlertDialog.Builder(this)
                    .setTitle("متغیر موردنظر را انتخاب کن")
                    .setItems(choices[1], (dialog, which) ->
                            insertVariableToken(target, choices[0][which]))
                    .setNeutralButton("نام دلخواه", (dialog, which) ->
                            promptCustomVariable(target))
                    .setNegativeButton("بستن", null)
                    .create();
            chooser.show();
            if (chooser.getWindow() != null)
                chooser.getWindow().setBackgroundDrawable(
                        gradientRect(colorSurface(), colorCard(), 18, colorBorder()));
        });
    }

    private void promptCustomVariable(EditText target) {
        LinearLayout fields = formContainer();
        EditText name = addField(fields, "نام متغیر بدون آکولاد؛ مثال: customer_name", "");
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("درج متغیر دلخواه")
                .setView(fields)
                .setNegativeButton("لغو", null)
                .setPositiveButton("درج", (d, which) ->
                        insertVariableToken(target, name.getText().toString().trim()))
                .create();
        dialog.show();
        if (dialog.getWindow() != null)
            dialog.getWindow().setBackgroundDrawable(
                    gradientRect(colorSurface(), colorCard(), 18, colorBorder()));
    }

    private void insertVariableToken(EditText target, String name) {
        String key = name == null ? "" : name.trim();
        if (!(key.matches("[A-Za-z_][A-Za-z0-9_]*")
                || key.matches("(?:user|bot|template)\\.[A-Za-z_][A-Za-z0-9_]*")) || key.length() > 64) {
            toast("نام متغیر باید با حرف لاتین یا _ شروع شود و فقط حروف، عدد و _ داشته باشد.");
            return;
        }
        android.text.Editable editable = target.getText();
        int start = target.getSelectionStart();
        int end = target.getSelectionEnd();
        start = Math.max(0, Math.min(start < 0 ? editable.length() : start, editable.length()));
        end = Math.max(start, Math.min(end < 0 ? start : end, editable.length()));
        String token = "{{" + key + "}}";
        editable.replace(start, end, token);
        target.setSelection(start + token.length());
        target.requestFocus();
    }

    private ButtonValuePicker addButtonValuePicker(LinearLayout parent, String currentId) {
        String[][] options = keypadButtonChoices(currentId);
        ButtonValuePicker picker = new ButtonValuePicker();
        picker.codes = options[0];
        picker.label = text("عنوان دکمه", 11, colorMuted(), true);
        picker.spinner = spinner(options[1]);
        int selected = indexOf(picker.codes, currentId == null ? "" : currentId);
        if (selected >= 0) picker.spinner.setSelection(selected);
        picker.label.setVisibility(View.GONE);
        picker.spinner.setVisibility(View.GONE);
        parent.addView(picker.label);
        parent.addView(picker.spinner, spinnerParams());
        return picker;
    }

    private String selectedButtonValue(ButtonValuePicker picker) {
        int position = picker.spinner.getSelectedItemPosition();
        if (position < 0 || position >= picker.codes.length || picker.codes[position].isEmpty())
            throw new IllegalArgumentException("ابتدا یک دکمه در صفحه‌کلید تعریف کن.");
        return picker.codes[position];
    }

    private VariablePicker addVariablePicker(
            LinearLayout parent, String title, String defaultValue) {
        String[][] choices = availableVariableChoices();
        VariablePicker picker = new VariablePicker();
        picker.codes = choices[0];
        parent.addView(text(title, 11, colorMuted(), true));
        picker.spinner = spinner(choices[1]);
        parent.addView(picker.spinner, spinnerParams());
        picker.custom = addField(parent, "نام دلخواه بدون آکولاد؛ مثال: customer_name", "");
        int selected = indexOf(picker.codes, defaultValue == null ? "" : defaultValue);
        if (selected >= 0) picker.spinner.setSelection(selected);
        else picker.custom.setText(defaultValue == null ? "" : defaultValue);
        return picker;
    }

    private String selectedVariable(VariablePicker picker) {
        String custom = picker.custom.getText().toString().trim();
        if (!custom.isEmpty()) return custom;
        int position = Math.max(0,
                Math.min(picker.spinner.getSelectedItemPosition(), picker.codes.length - 1));
        return picker.codes[position];
    }

    private JSONObject conditionConfig(ConditionForm form) throws Exception {
        JSONObject config = new JSONObject();
        boolean permissionMode = form.conditionType.getSelectedItemPosition() == 1;
        if (permissionMode) {
            String permission = form.permissionKey.getText().toString().trim();
            if (!permission.matches("[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*")
                    || permission.length() > 128) {
                throw new IllegalArgumentException("نام Permission معتبر نیست؛ نمونه: support.reply");
            }
            config.put("condition_type", "permission");
            config.put("permission", permission);
        } else {
            String variable = form.selectedVariable;
            if (variable == null || variable.trim().isEmpty())
                throw new IllegalArgumentException("ابتدا یک متغیر را انتخاب کن.");
            String operator = form.operatorCodes[Math.max(0,
                    Math.min(form.operator.getSelectedItemPosition(), form.operatorCodes.length - 1))];
            boolean needsValue = !("is_empty".equals(operator) || "not_empty".equals(operator)
                    || "exists".equals(operator) || "not_exists".equals(operator)
                    || "is_true".equals(operator) || "is_false".equals(operator));
            String value = "";
            if (needsValue && "button_id".equals(variable)) {
                int position = form.buttonChoice.getSelectedItemPosition();
                if (position < 0 || position >= form.buttonChoiceCodes.length
                        || form.buttonChoiceCodes[position].isEmpty()) {
                    throw new IllegalArgumentException("ابتدا یک دکمه در صفحه‌کلید تعریف کن.");
                }
                value = form.buttonChoiceCodes[position];
            } else if (needsValue) {
                value = form.value.getText().toString();
            }
            config.put("condition_type", "variable");
            config.put("variable", variable);
            config.put("operator", operator);
            config.put("value", value);
        }
        config.put("editor_negate", form.negate.isChecked());
        return config;
    }

    private void addUnifiedVariable() {
        LinearLayout fields = formContainer();
        String[] operationLabels = {
                "تعریف یا تنظیم مقدار", "افزایش", "کاهش", "جمع", "تفریق",
                "ضرب", "تقسیم", "حذف متغیر"
        };
        String[] operationCodes = {
                "set", "increment", "decrement", "add", "subtract",
                "multiply", "divide", "delete"
        };
        String[] scopeLabels = {
                "فقط اجرای جاری", "حافظه گفتگو", "حافظه اختصاصی کاربر", "حافظه کل ربات"
        };
        String[] scopeCodes = {"temporary", "conversation", "user", "bot"};
        String[] typeLabels = {"متن", "عدد", "درست / نادرست"};
        String[] typeCodes = {"text", "number", "boolean"};

        fields.addView(text("همهٔ کارهای مربوط به یک متغیر از همین بلوک مدیریت می‌شوند.", 11, colorMuted(), false));
        EditText name = addField(fields, "نام متغیر؛ مثال: counter", "");
        Spinner operation = spinner(operationLabels);
        fields.addView(text("عملیات", 11, colorMuted(), true));
        fields.addView(operation, spinnerParams());

        Spinner scope = spinner(scopeLabels);
        fields.addView(text("محدوده نگهداری", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());

        Spinner type = spinner(typeLabels);
        TextView typeLabel = text("نوع مقدار", 11, colorMuted(), true);
        fields.addView(typeLabel);
        fields.addView(type, spinnerParams());

        LinearLayout valueSection = new LinearLayout(this);
        valueSection.setOrientation(LinearLayout.VERTICAL);
        EditText value = addField(valueSection, "مقدار اولیه یا مقدار عملیات", "");
        addVariableInsertionRow(valueSection, value);
        fields.addView(valueSection);
        Spinner booleanValue = spinner(new String[] {"درست", "نادرست"});
        TextView booleanValueLabel = text("مقدار بولی", 11, colorMuted(), true);
        fields.addView(booleanValueLabel);
        fields.addView(booleanValue, spinnerParams());

        LinearLayout advanced = addAdvancedSection(fields, "تنظیمات پیشرفته",
                "مدت نگهداری حافظه و رفتار مقداردهی اولیه.");
        Spinner retention = retentionSpinner(-1);
        TextView retentionLabel = text("مدت نگهداری", 11, colorMuted(), true);
        advanced.addView(retentionLabel);
        advanced.addView(retention, spinnerParams());
        TextView retentionNote = text(
                "برای حافظه گفتگو، کاربر یا ربات؛ «بدون انقضا» تا حذف دستی نگه می‌دارد.",
                10, colorMuted(), false);
        advanced.addView(retentionNote);

        CheckBox onlyIfUnset = new CheckBox(this);
        onlyIfUnset.setText("فقط اگر متغیر وجود نداشت، مقداردهی اولیه کن");
        onlyIfUnset.setTextColor(colorText());
        onlyIfUnset.setChecked(false);
        advanced.addView(onlyIfUnset);

        Runnable refresh = () -> {
            int op = Math.max(0, Math.min(operation.getSelectedItemPosition(), operationCodes.length - 1));
            int selectedScope = Math.max(0, Math.min(scope.getSelectedItemPosition(), scopeCodes.length - 1));
            int selectedType = Math.max(0, Math.min(type.getSelectedItemPosition(), typeCodes.length - 1));
            boolean defining = op == 0;
            boolean deleting = op == operationCodes.length - 1;
            boolean persistent = selectedScope != 0;
            boolean booleanMode = defining && "boolean".equals(typeCodes[selectedType]);
            valueSection.setVisibility(!deleting && !booleanMode ? View.VISIBLE : View.GONE);
            booleanValueLabel.setVisibility(booleanMode ? View.VISIBLE : View.GONE);
            booleanValue.setVisibility(booleanMode ? View.VISIBLE : View.GONE);
            typeLabel.setVisibility(defining ? View.VISIBLE : View.GONE);
            type.setVisibility(defining ? View.VISIBLE : View.GONE);
            onlyIfUnset.setVisibility(defining ? View.VISIBLE : View.GONE);
            retentionLabel.setVisibility(persistent && !deleting ? View.VISIBLE : View.GONE);
            retention.setVisibility(persistent && !deleting ? View.VISIBLE : View.GONE);
            retentionNote.setVisibility(persistent && !deleting ? View.VISIBLE : View.GONE);
            setAdvancedSectionVisible(advanced, defining || (persistent && !deleting));

            if (defining && "number".equals(typeCodes[selectedType])) {
                value.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                        | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED
                        | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
                value.setHint("عدد اولیه یا مقدار جدید");
            } else if (defining) {
                value.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                        | android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
                value.setHint("مقدار اولیه یا مقدار جدید");
            } else if (!deleting) {
                value.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                        | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED
                        | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
                value.setHint("مقدار یا گام عددی؛ برای افزایش و کاهش معمولاً ۱");
            }
        };
        AdapterView.OnItemSelectedListener refreshListener = new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                refresh.run();
            }
            @Override public void onNothingSelected(AdapterView<?> parent) { }
        };
        operation.setOnItemSelectedListener(refreshListener);
        scope.setOnItemSelectedListener(refreshListener);
        type.setOnItemSelectedListener(refreshListener);
        refresh.run();

        showFormDialog("متغیر", fields, () -> {
            String rawName = name.getText().toString().trim();
            if (rawName.isEmpty()) throw new IllegalArgumentException("نام متغیر را وارد کن.");
            int opIndex = Math.max(0, Math.min(operation.getSelectedItemPosition(), operationCodes.length - 1));
            int scopeIndex = Math.max(0, Math.min(scope.getSelectedItemPosition(), scopeCodes.length - 1));
            int typeIndex = Math.max(0, Math.min(type.getSelectedItemPosition(), typeCodes.length - 1));
            String selectedScope = scopeCodes[scopeIndex];
            String baseName = rawName;
            if (rawName.startsWith("user.") || rawName.startsWith("bot.")) {
                String requestedScope = rawName.startsWith("user.") ? "user" : "bot";
                if (!requestedScope.equals(selectedScope)) {
                    throw new IllegalArgumentException("پیشوند نام متغیر با محدوده نگهداری انتخاب‌شده هماهنگ نیست.");
                }
                baseName = rawName.substring(rawName.indexOf('.') + 1);
            }
            if (!baseName.matches("[A-Za-z_][A-Za-z0-9_]*")) {
                throw new IllegalArgumentException("نام متغیر باید با حرف لاتین یا _ شروع شود.");
            }

            JSONObject config = new JSONObject();
            String opCode = operationCodes[opIndex];
            int ttl = selectedScope.equals("temporary") || "delete".equals(opCode)
                    ? -1 : selectedRetentionSeconds(retention);

            if ("set".equals(opCode)) {
                String selectedValue = "boolean".equals(typeCodes[typeIndex])
                        ? (booleanValue.getSelectedItemPosition() == 0 ? "true" : "false")
                        : value.getText().toString();
                config.put("name", baseName);
                config.put("value", selectedValue);
                config.put("value_type", typeCodes[typeIndex]);
                config.put("scope", selectedScope);
                config.put("only_if_unset", onlyIfUnset.isChecked());
                config.put("ttl_seconds", ttl);
                addAction("data.set_variable", config, "متغیر اضافه شد.");
            } else {
                String qualifiedName = ("user".equals(selectedScope) ? "user."
                        : ("bot".equals(selectedScope) ? "bot." : "")) + baseName;
                config.put("name", qualifiedName);
                config.put("operation", opCode);
                config.put("value", "delete".equals(opCode) ? "0" : value.getText().toString().trim());
                config.put("scope", selectedScope);
                config.put("ttl_seconds", ttl);
                addAction("data.modify_variable", config,
                        "delete".equals(opCode) ? "متغیر حذف شد." : "عملیات متغیر اضافه شد.");
            }
        });
    }

    private void addRepeat() {
        LinearLayout fields = formContainer();
        EditText count = addIntegerField(fields, "تعداد تکرار (۱ تا ۱۰۰)", "3");
        fields.addView(text("بدنهٔ حلقه پایان خودکار ندارد. آخرین بلوک بدنه را به ورودی حلقه وصل کن؛ خروجی «خروج» مسیر بعد از حلقه است.",
                10, colorMuted(), false));
        showFormDialog("تکرار محدود", fields, () -> {
            int iterations = Integer.parseInt(count.getText().toString().trim());
            if (iterations < 1 || iterations > 100)
                throw new IllegalArgumentException("تعداد تکرار باید بین ۱ تا ۱۰۰ باشد.");
            JSONObject c = new JSONObject();
            c.put("iterations", iterations);
            graph.addBranchAction("flow.repeat", c, new String[] {"body","done"});
            changed("حلقهٔ تکرار اضافه شد؛ مسیر بدنه را به ورودی حلقه برگردان تا تکرار شود.");
        });
    }

    private void addWhile() {
        LinearLayout fields = formContainer();
        VariablePicker variable = addVariablePicker(fields, "متغیر شرط", "message_text");
        Spinner operator = spinner(WHILE_OPERATOR_LABELS);
        fields.addView(text("عملگر", 11, colorMuted(), true));
        fields.addView(operator, spinnerParams());
        LinearLayout textValueSection = new LinearLayout(this);
        textValueSection.setOrientation(LinearLayout.VERTICAL);
        EditText value = addField(textValueSection, "مقدار مقایسه", "");
        addVariableInsertionRow(textValueSection, value);
        fields.addView(textValueSection);
        ButtonValuePicker buttonValue = addButtonValuePicker(fields, "");

        Runnable refreshWhileValue = () -> {
            String code = WHILE_OPERATOR_CODES[Math.max(0,
                    Math.min(operator.getSelectedItemPosition(), WHILE_OPERATOR_CODES.length - 1))];
            boolean needsValue = !("is_empty".equals(code) || "not_empty".equals(code)
                    || "is_true".equals(code) || "is_false".equals(code));
            boolean numeric = "gt".equals(code) || "gte".equals(code) || "lt".equals(code) || "lte".equals(code);
            boolean buttonMode = "button_id".equals(selectedVariable(variable));
            textValueSection.setVisibility(needsValue && !buttonMode ? View.VISIBLE : View.GONE);
            buttonValue.label.setVisibility(needsValue && buttonMode ? View.VISIBLE : View.GONE);
            buttonValue.spinner.setVisibility(needsValue && buttonMode ? View.VISIBLE : View.GONE);
            value.setInputType(numeric
                    ? android.text.InputType.TYPE_CLASS_NUMBER
                    | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED
                    | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
                    : android.text.InputType.TYPE_CLASS_TEXT
                    | android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        };
        operator.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                refreshWhileValue.run();
            }
            @Override public void onNothingSelected(AdapterView<?> parentView) { }
        });
        variable.spinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                refreshWhileValue.run();
            }
            @Override public void onNothingSelected(AdapterView<?> parentView) { }
        });
        variable.custom.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                refreshWhileValue.run();
            }
            @Override public void afterTextChanged(android.text.Editable s) { }
        });
        refreshWhileValue.run();
        EditText limit = addIntegerField(fields, "حداکثر تکرار ایمن (۱ تا ۱۰۰)", "20");
        fields.addView(text("بدنهٔ حلقه پایان خودکار ندارد. آخرین بلوک بدنه را به ورودی حلقه وصل کن؛ خروجی «خروج» مسیر بعد از حلقه است.",
                10, colorMuted(), false));
        showFormDialog("حلقهٔ شرطی", fields, () -> {
            int maximum = Integer.parseInt(limit.getText().toString().trim());
            if (maximum < 1 || maximum > 100)
                throw new IllegalArgumentException("حداکثر تکرار باید بین ۱ تا ۱۰۰ باشد.");
            String selected = selectedVariable(variable);
            JSONObject config = new JSONObject();
            config.put("variable", selected);
            config.put("operator", WHILE_OPERATOR_CODES[Math.max(0,
                    Math.min(operator.getSelectedItemPosition(), WHILE_OPERATOR_CODES.length - 1))]);
            config.put("value", "button_id".equals(selected)
                    ? selectedButtonValue(buttonValue) : value.getText().toString());
            config.put("max_iterations", maximum);
            graph.addBranchAction("flow.while", config, new String[] {"body","done"});
            changed("حلقهٔ شرطی اضافه شد؛ مسیر بدنه را پس از هر تکرار به ورودی حلقه وصل کن.");
        });
    }

    private void addOnce() {
        LinearLayout fields = formContainer();
        Spinner scope = spinner(new String[] {"برای هر کاربر", "برای هر گفتگو", "برای کل ربات"});
        fields.addView(text("محدوده اجرا", 11, colorMuted(), true));
        fields.addView(scope, spinnerParams());
        Spinner interval = spinner(new String[] {"فقط یک‌بار", "پس از ۱ ساعت", "پس از ۲۴ ساعت", "پس از ۷ روز"});
        fields.addView(text("اجازه اجرای مجدد", 11, colorMuted(), true));
        fields.addView(interval, spinnerParams());
        showFormDialog("اجرای یک‌باره / دوره‌ای", fields, () -> {
            JSONObject c = new JSONObject();
            c.put("scope", new String[] {"user", "conversation", "bot"}[
                    Math.max(0, Math.min(scope.getSelectedItemPosition(), 2))]);
            c.put("interval_seconds", new int[] {0,3600,86400,604800}[
                    Math.max(0, Math.min(interval.getSelectedItemPosition(), 3))]);
            graph.addBranchAction("flow.once", c, new String[] {"proceed","skipped"});
            changed("دروازه اجرای یک‌باره اضافه شد؛ بررسی هنگام دریافت تعامل انجام می‌شود، نه تایمر مستقل.");
        });
    }

    private void addEnd() {
        try {
            graph.addEndAtCursor();
            changed("پایان مسیر در خروجی انتخاب‌شده قرار گرفت.");
        } catch (Exception error) {
            toast(error.getMessage());
        }
    }

    private void savePrimitiveConfig(GraphDocument.Node existing, String kind,
                                     JSONObject config, String addedMessage) throws Exception {
        if (existing != null) {
            updateConfig(existing, () -> replaceJson(existing.config, config));
            return;
        }
        if ("data.store".equals(kind)) {
            graph.addBranchAction(kind, config, new String[] {"success", "not_found"});
        } else {
            graph.addAction(kind, config);
        }
        GraphValidator.validate(graph);
        changed(addedMessage);
    }

    private void showTimeNowForm(GraphDocument.Node existing) {
        LinearLayout fields = formContainer();
        String[] calendarLabels = {"میلادی", "شمسی"};
        String[] calendarCodes = {"gregorian", "jalali"};
        Spinner calendar = spinner(calendarLabels);
        calendar.setSelection(Math.max(0, indexOf(calendarCodes,
                existing == null ? "gregorian" : existing.config.optString("calendar", "gregorian"))));
        fields.addView(text("نوع تقویم", 11, colorMuted(), true));
        fields.addView(calendar, spinnerParams());
        EditText result = addField(fields, "نام متغیر خروجی", existing == null
                ? "current_time" : existing.config.optString("result_variable", "current_time"));
        EditText timezone = addField(fields, "منطقه زمانی", existing == null
                ? "Asia/Tehran" : existing.config.optString("timezone", "Asia/Tehran"));
        fields.addView(text("هر دو تقویم از یک بلوک استفاده می‌کنند؛ فقط این گزینه را تغییر بده. زمان به منطقهٔ انتخاب‌شده وابسته است.",
                10, colorMuted(), false));
        showFormDialog(existing == null ? "تاریخ و زمان فعلی" : "ویرایش تاریخ و زمان", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("result_variable", result.getText().toString().trim());
            config.put("timezone", timezone.getText().toString().trim());
            config.put("calendar", calendarCodes[Math.max(0,
                    Math.min(calendar.getSelectedItemPosition(), calendarCodes.length - 1))]);
            savePrimitiveConfig(existing, "time.now", config, "بلوک تاریخ و زمان اضافه شد.");
        });
    }

    private void showTimeFormatForm(GraphDocument.Node existing) {
        LinearLayout fields = formContainer();
        EditText input = addField(fields, "تاریخ، زمان یا متغیر ورودی",
                existing == null ? "{{current_time}}" : existing.config.optString("value"));
        addVariableInsertionRow(fields, input);
        EditText pattern = addField(fields, "قالب خروجی", existing == null
                ? "%Y-%m-%d %H:%M:%S" : existing.config.optString("format", "%Y-%m-%d %H:%M:%S"));
        fields.addView(text("نمونه‌ها: %Y سال، %m ماه، %d روز، %H ساعت، %M دقیقه، %S ثانیه. در تقویم شمسی، نام ماه نیز با %B قابل نمایش است.",
                10, colorMuted(), false));
        String[] calendarLabels = {"میلادی", "شمسی"};
        String[] calendarCodes = {"gregorian", "jalali"};
        Spinner calendar = spinner(calendarLabels);
        calendar.setSelection(Math.max(0, indexOf(calendarCodes,
                existing == null ? "gregorian" : existing.config.optString("calendar", "gregorian"))));
        fields.addView(text("تقویم خروجی", 11, colorMuted(), true));
        fields.addView(calendar, spinnerParams());
        EditText timezone = addField(fields, "منطقه زمانی", existing == null
                ? "Asia/Tehran" : existing.config.optString("timezone", "Asia/Tehran"));
        EditText result = addField(fields, "نام متغیر خروجی", existing == null
                ? "formatted_time" : existing.config.optString("result_variable", "formatted_time"));
        showFormDialog(existing == null ? "قالب‌بندی تاریخ و زمان" : "ویرایش قالب‌بندی زمان", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("value", input.getText().toString().trim());
            config.put("format", pattern.getText().toString());
            config.put("timezone", timezone.getText().toString().trim());
            config.put("calendar", calendarCodes[Math.max(0,
                    Math.min(calendar.getSelectedItemPosition(), calendarCodes.length - 1))]);
            config.put("result_variable", result.getText().toString().trim());
            savePrimitiveConfig(existing, "time.format", config, "بلوک قالب‌بندی تاریخ و زمان اضافه شد.");
        });
    }

    private void showTimeDiffForm(GraphDocument.Node existing) {
        LinearLayout fields = formContainer();
        EditText start = addField(fields, "زمان شروع (ISO 8601، Unix یا متغیر)",
                existing == null ? "" : existing.config.optString("start"));
        addVariableInsertionRow(fields, start);
        EditText end = addField(fields, "زمان پایان (ISO 8601، Unix یا متغیر)",
                existing == null ? "{{current_time}}" : existing.config.optString("end"));
        addVariableInsertionRow(fields, end);
        String[] unitLabels = {"ثانیه", "دقیقه", "ساعت", "روز"};
        String[] unitCodes = {"seconds", "minutes", "hours", "days"};
        Spinner unit = spinner(unitLabels);
        unit.setSelection(Math.max(0, indexOf(unitCodes,
                existing == null ? "hours" : existing.config.optString("unit", "hours"))));
        fields.addView(text("واحد نتیجه", 11, colorMuted(), true));
        fields.addView(unit, spinnerParams());
        String[] calendarLabels = {"میلادی", "شمسی"};
        String[] calendarCodes = {"gregorian", "jalali"};
        Spinner calendar = spinner(calendarLabels);
        calendar.setSelection(Math.max(0, indexOf(calendarCodes,
                existing == null ? "gregorian" : existing.config.optString("calendar", "gregorian"))));
        fields.addView(text("تقویم ورودی زمان‌ها", 11, colorMuted(), true));
        fields.addView(calendar, spinnerParams());
        EditText timezone = addField(fields, "منطقه زمانی برای زمان‌های بدون منطقه",
                existing == null ? "Asia/Tehran" : existing.config.optString("timezone", "Asia/Tehran"));
        EditText result = addField(fields, "نام متغیر خروجی عددی", existing == null
                ? "time_difference" : existing.config.optString("result_variable", "time_difference"));
        showFormDialog(existing == null ? "اختلاف زمانی" : "ویرایش اختلاف زمانی", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("start", start.getText().toString().trim());
            config.put("end", end.getText().toString().trim());
            config.put("unit", unitCodes[Math.max(0, Math.min(unit.getSelectedItemPosition(), unitCodes.length - 1))]);
            config.put("timezone", timezone.getText().toString().trim());
            config.put("calendar", calendarCodes[Math.max(0,
                    Math.min(calendar.getSelectedItemPosition(), calendarCodes.length - 1))]);
            config.put("result_variable", result.getText().toString().trim());
            savePrimitiveConfig(existing, "time.diff", config, "بلوک اختلاف زمانی اضافه شد.");
        });
    }

    private void showValueGenerateForm(GraphDocument.Node existing) {
        LinearLayout fields = formContainer();
        String[] modeLabels = {"شناسه یکتا", "عدد صحیح تصادفی", "عدد اعشاری تصادفی"};
        String[] modeCodes = {"uuid", "random_integer", "random_decimal"};
        Spinner mode = spinner(modeLabels);
        mode.setSelection(Math.max(0, indexOf(modeCodes,
                existing == null ? "uuid" : existing.config.optString("mode", "uuid"))));
        fields.addView(text("نوع مقدار", 11, colorMuted(), true));
        fields.addView(mode, spinnerParams());
        EditText result = addField(fields, "نام متغیر خروجی", existing == null
                ? "generated_value" : existing.config.optString("result_variable", "generated_value"));
        EditText prefix = addField(fields, "پیشوند شناسه (اختیاری)", existing == null
                ? "" : existing.config.optString("prefix", ""));
        EditText minimum = addDecimalField(fields, "کمترین مقدار", existing == null
                ? "1" : String.valueOf(existing.config.opt("minimum")));
        EditText maximum = addDecimalField(fields, "بیشترین مقدار", existing == null
                ? "100" : String.valueOf(existing.config.opt("maximum")));
        EditText decimals = addIntegerField(fields, "تعداد رقم اعشار (۰ تا ۸)", existing == null
                ? "2" : String.valueOf(existing.config.optInt("decimal_places", 2)));
        Runnable refresh = () -> {
            int selected = Math.max(0, Math.min(mode.getSelectedItemPosition(), modeCodes.length - 1));
            boolean uuidMode = "uuid".equals(modeCodes[selected]);
            boolean randomMode = !uuidMode;
            boolean decimalMode = "random_decimal".equals(modeCodes[selected]);
            setFieldVisibility(prefix, uuidMode ? View.VISIBLE : View.GONE);
            setFieldVisibility(minimum, randomMode ? View.VISIBLE : View.GONE);
            setFieldVisibility(maximum, randomMode ? View.VISIBLE : View.GONE);
            setFieldVisibility(decimals, decimalMode ? View.VISIBLE : View.GONE);
        };
        mode.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                refresh.run();
            }
            @Override public void onNothingSelected(AdapterView<?> parent) { }
        });
        refresh.run();
        showFormDialog(existing == null ? "تولید شناسه یا مقدار تصادفی" : "ویرایش تولید مقدار", fields, () -> {
            int selected = Math.max(0, Math.min(mode.getSelectedItemPosition(), modeCodes.length - 1));
            String selectedMode = modeCodes[selected];
            JSONObject config = new JSONObject();
            config.put("mode", selectedMode);
            config.put("result_variable", result.getText().toString().trim());
            if ("uuid".equals(selectedMode)) {
                config.put("prefix", prefix.getText().toString().trim());
            } else if ("random_integer".equals(selectedMode)) {
                config.put("minimum", Integer.parseInt(minimum.getText().toString().trim()));
                config.put("maximum", Integer.parseInt(maximum.getText().toString().trim()));
            } else {
                config.put("minimum", Double.parseDouble(minimum.getText().toString().trim()));
                config.put("maximum", Double.parseDouble(maximum.getText().toString().trim()));
                config.put("decimal_places", Integer.parseInt(decimals.getText().toString().trim()));
            }
            savePrimitiveConfig(existing, "value.generate", config, "بلوک تولید شناسه یا مقدار تصادفی اضافه شد.");
        });
    }

    private EditText[] addDataStorePairRow(LinearLayout parent, List<EditText[]> rows,
                                            String leftHint, String leftValue,
                                            String rightHint, String rightValue,
                                            boolean variableValue) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setPadding(dp(8), dp(6), dp(8), dp(6));
        row.setBackground(gradientRect(colorCard(), colorSurface(), 12, colorBorder()));
        EditText left = addField(row, leftHint, leftValue);
        EditText right = addField(row, rightHint, rightValue);
        if (variableValue) addVariableInsertionRow(row, right);
        Button remove = button("حذف این ردیف", false);
        remove.setTextSize(10);
        row.addView(remove, new LinearLayout.LayoutParams(-1, dp(36)));
        remove.setOnClickListener(v -> {
            EditText[] pair = (EditText[]) row.getTag();
            rows.remove(pair);
            parent.removeView(row);
        });
        EditText[] pair = new EditText[] {left, right};
        row.setTag(pair);
        rows.add(pair);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(7);
        parent.addView(row, params);
        return pair;
    }

    private static final class DataStoreFieldRow {
        final EditText name;
        final EditText value;
        final Spinner type;
        final Spinner booleanValue;

        DataStoreFieldRow(EditText name, EditText value, Spinner type, Spinner booleanValue) {
            this.name = name;
            this.value = value;
            this.type = type;
            this.booleanValue = booleanValue;
        }
    }

    private DataStoreFieldRow addDataStoreTypedFieldRow(
            LinearLayout parent, List<DataStoreFieldRow> rows,
            String fieldName, String fieldValue, String valueType, boolean booleanValue) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setPadding(dp(9), dp(7), dp(9), dp(7));
        row.setBackground(gradientRect(colorCard(), colorSurface(), 12, colorBorder()));

        EditText name = addField(row, "نام فیلد؛ مانند name یا price", fieldName);
        Spinner type = spinner(new String[] {"متن", "عدد", "درست / نادرست"});
        String[] typeCodes = {"text", "number", "boolean"};
        type.setSelection(Math.max(0, indexOf(typeCodes, valueType)));

        row.addView(text("نوع مقدار", 10, colorMuted(), true));
        row.addView(type, spinnerParams());

        LinearLayout textValueContainer = new LinearLayout(this);
        textValueContainer.setOrientation(LinearLayout.VERTICAL);
        EditText value = addField(textValueContainer, "مقدار یا متغیر؛ مانند {{message_text}}", fieldValue);
        addVariableInsertionRow(textValueContainer, value);
        row.addView(textValueContainer);

        Spinner booleanSpinner = spinner(new String[] {"درست", "نادرست"});
        booleanSpinner.setSelection(booleanValue ? 0 : 1);
        row.addView(booleanSpinner, spinnerParams());
        booleanSpinner.setVisibility("boolean".equals(valueType) ? View.VISIBLE : View.GONE);
        textValueContainer.setVisibility("boolean".equals(valueType) ? View.GONE : View.VISIBLE);

        type.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                boolean isBoolean = position == 2;
                textValueContainer.setVisibility(isBoolean ? View.GONE : View.VISIBLE);
                booleanSpinner.setVisibility(isBoolean ? View.VISIBLE : View.GONE);
            }
            @Override public void onNothingSelected(AdapterView<?> parentView) { }
        });

        Button remove = button("حذف این فیلد", false);
        remove.setTextSize(10);
        row.addView(remove, new LinearLayout.LayoutParams(-1, dp(36)));

        DataStoreFieldRow item = new DataStoreFieldRow(name, value, type, booleanSpinner);
        rows.add(item);
        remove.setOnClickListener(v -> {
            rows.remove(item);
            parent.removeView(row);
        });

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(8);
        parent.addView(row, params);
        return item;
    }

    private void showDataStoreForm(GraphDocument.Node existing) {
        LinearLayout fields = formContainer();
        String[] operationLabels = {"افزودن اطلاعات", "خواندن اطلاعات", "ویرایش اطلاعات", "حذف اطلاعات", "نمایش فهرست"};
        String[] operationCodes = {"create", "get", "update", "delete", "list"};
        String[] scopeLabels = {"همین گفتگو", "همین کاربر", "کل ربات"};
        String[] scopeCodes = {"conversation", "user", "bot"};
        String currentOperation = existing == null
                ? "create" : existing.config.optString("operation", "create");

        Spinner operation = spinner(operationLabels);
        operation.setSelection(Math.max(0, indexOf(operationCodes, currentOperation)));
        fields.addView(text("چه کاری انجام شود؟", 11, colorMuted(), true));
        fields.addView(operation, spinnerParams());

        EditText collection = addField(fields, "نام مجموعه؛ مثلاً products یا orders",
                existing == null ? "records" : existing.config.optString("collection"));
        fields.addView(text("بلوک‌هایی که با هم کار می‌کنند باید نام مجموعه یکسانی داشته باشند.",
                10, colorMuted(), false));

        LinearLayout recordIdContainer = new LinearLayout(this);
        recordIdContainer.setOrientation(LinearLayout.VERTICAL);
        fields.addView(recordIdContainer);
        EditText recordId = addField(recordIdContainer, "شناسه رکورد",
                existing == null ? "" : existing.config.optString("record_id"));
        addVariableInsertionRow(recordIdContainer, recordId);

        LinearLayout dataFieldsContainer = new LinearLayout(this);
        dataFieldsContainer.setOrientation(LinearLayout.VERTICAL);
        dataFieldsContainer.addView(text("فیلدهای اطلاعات؛ هر ردیف یک بخش از رکورد است.",
                10, colorMuted(), true));
        fields.addView(dataFieldsContainer);
        List<DataStoreFieldRow> dataRows = new ArrayList<>();
        JSONObject savedFields = existing == null ? null : existing.config.optJSONObject("fields");
        JSONObject savedTypes = existing == null ? null : existing.config.optJSONObject("field_types");
        if (savedFields != null && savedFields.length() > 0) {
            java.util.Iterator<String> keys = savedFields.keys();
            while (keys.hasNext()) {
                String key = keys.next();
                Object saved = savedFields.opt(key);
                String typeCode = savedTypes == null ? "" : savedTypes.optString(key, "");
                if (typeCode.isEmpty()) {
                    if (saved instanceof Boolean) typeCode = "boolean";
                    else if (saved instanceof Number) typeCode = "number";
                    else typeCode = "text";
                }
                boolean savedBoolean = saved instanceof Boolean
                        ? (Boolean) saved : !"false".equalsIgnoreCase(String.valueOf(saved));
                addDataStoreTypedFieldRow(dataFieldsContainer, dataRows, key,
                        "boolean".equals(typeCode) ? "" : (saved == null ? "" : String.valueOf(saved)),
                        typeCode, savedBoolean);
            }
        }
        if (dataRows.isEmpty() && existing == null) {
            addDataStoreTypedFieldRow(dataFieldsContainer, dataRows, "name",
                    "{{message_text}}", "text", false);
        }

        Button addFieldRow = button("＋ افزودن فیلد", false);
        fields.addView(addFieldRow, new LinearLayout.LayoutParams(-1, dp(42)));
        addFieldRow.setOnClickListener(v -> {
            if (dataRows.size() >= 32) {
                toast("حداکثر ۳۲ فیلد برای هر رکورد مجاز است.");
                return;
            }
            addDataStoreTypedFieldRow(dataFieldsContainer, dataRows, "", "", "text", false);
        });

        LinearLayout browseContainer = new LinearLayout(this);
        browseContainer.setOrientation(LinearLayout.VERTICAL);
        browseContainer.setPadding(dp(10), dp(10), dp(10), dp(8));
        browseContainer.setBackground(gradientRect(colorCard(), colorSurface(), 14, colorBorder()));
        fields.addView(text("تنظیم نمایش فهرست", 12, colorText(), true));
        fields.addView(browseContainer);

        EditText displayTemplate = addMultilineField(browseContainer,
                "قالب هر مورد؛ مثلاً نام: {{name}}",
                existing == null ? "نام: {{name}}" :
                        existing.config.optString("display_template", "نام: {{name}}"));
        addVariableInsertionRow(browseContainer, displayTemplate);
        EditText itemsPerMessage = addIntegerField(browseContainer, "تعداد جایگاه در هر پیام",
                existing == null ? "5" : String.valueOf(existing.config.optInt("items_per_message",
                        existing.config.optInt("page_size", existing.config.optInt("limit", 5)))));
        CheckBox inlineNavigation = new CheckBox(this);
        inlineNavigation.setText("فعال بودن دکمه‌های «قبلی» و «بعدی»");
        inlineNavigation.setTextColor(colorText());
        inlineNavigation.setChecked(existing == null || existing.config.optBoolean("inline_navigation", true));
        browseContainer.addView(inlineNavigation);

        LinearLayout advanced = addAdvancedSection(fields, "تنظیمات پیشرفته",
                "تنظیمات معمول را ساده نگه دار؛ گزینه‌های زیر فقط در صورت نیاز لازم‌اند.");
        Spinner scope = spinner(scopeLabels);
        scope.setSelection(Math.max(0, indexOf(scopeCodes,
                existing == null ? "conversation" : existing.config.optString("scope", "conversation"))));
        advanced.addView(text("محل نگهداری اطلاعات", 10, colorMuted(), true));
        advanced.addView(scope, spinnerParams());

        EditText customRecordId = addField(advanced, "شناسه دلخواه رکورد (اختیاری؛ خالی = خودکار)",
                existing != null && "create".equals(existing.config.optString("operation", ""))
                        ? existing.config.optString("record_id", "") : "");
        EditText prefix = addField(advanced, "پیشوند شناسه خودکار (اختیاری)",
                existing == null ? "" : existing.config.optString("id_prefix", ""));
        EditText idVariable = addField(advanced, "نام متغیر شناسه ساخته‌شده (اختیاری)",
                existing == null ? "" : existing.config.optString("id_variable", ""));
        EditText resultVariable = addField(advanced, "نام متغیر دریافت نتیجه (اختیاری)",
                existing == null ? "" : existing.config.optString("result_variable", ""));

        TextView mappingTitle = text("اتصال فیلدهای خوانده‌شده به متغیرها (اختیاری)",
                10, colorMuted(), false);
        advanced.addView(mappingTitle);
        LinearLayout mappingContainer = new LinearLayout(this);
        mappingContainer.setOrientation(LinearLayout.VERTICAL);
        advanced.addView(mappingContainer);
        List<EditText[]> mappingRows = new ArrayList<>();
        JSONObject savedMappings = existing == null ? null : existing.config.optJSONObject("field_variables");
        if (savedMappings != null) {
            java.util.Iterator<String> keys = savedMappings.keys();
            while (keys.hasNext()) {
                String key = keys.next();
                addDataStorePairRow(mappingContainer, mappingRows, "نام فیلد", key,
                        "نام متغیر مقصد", savedMappings.optString(key), false);
            }
        }
        Button addMappingRow = button("＋ افزودن اتصال متغیر", false);
        advanced.addView(addMappingRow, new LinearLayout.LayoutParams(-1, dp(40)));
        addMappingRow.setOnClickListener(v -> {
            if (mappingRows.size() >= 32) {
                toast("حداکثر ۳۲ اتصال مجاز است.");
                return;
            }
            addDataStorePairRow(mappingContainer, mappingRows, "نام فیلد", "",
                    "نام متغیر مقصد", "", false);
        });

        Runnable refresh = () -> {
            int selected = Math.max(0, Math.min(operation.getSelectedItemPosition(), operationCodes.length - 1));
            String code = operationCodes[selected];
            boolean create = "create".equals(code);
            boolean update = "update".equals(code);
            boolean get = "get".equals(code);
            boolean delete = "delete".equals(code);
            boolean list = "list".equals(code);
            boolean needsRecordId = get || update || delete;

            recordIdContainer.setVisibility(needsRecordId ? View.VISIBLE : View.GONE);
            dataFieldsContainer.setVisibility(create || update ? View.VISIBLE : View.GONE);
            addFieldRow.setVisibility(create || update ? View.VISIBLE : View.GONE);
            setFieldVisibility(itemsPerMessage, list ? View.VISIBLE : View.GONE);
            browseContainer.setVisibility(list ? View.VISIBLE : View.GONE);
            setFieldVisibility(customRecordId, create ? View.VISIBLE : View.GONE);
            setFieldVisibility(prefix, create ? View.VISIBLE : View.GONE);
            setFieldVisibility(idVariable, create ? View.VISIBLE : View.GONE);
            setFieldVisibility(resultVariable, !list ? View.VISIBLE : View.GONE);
            mappingTitle.setVisibility(get || update ? View.VISIBLE : View.GONE);
            mappingContainer.setVisibility(get || update ? View.VISIBLE : View.GONE);
            addMappingRow.setVisibility(get || update ? View.VISIBLE : View.GONE);
            setAdvancedSectionVisible(advanced, true);
        };
        operation.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                refresh.run();
            }
            @Override public void onNothingSelected(AdapterView<?> parentView) { }
        });
        refresh.run();

        showFormDialog(existing == null ? "مخزن داده" : "ویرایش مخزن داده", fields, () -> {
            int selected = Math.max(0, Math.min(operation.getSelectedItemPosition(), operationCodes.length - 1));
            String operationCode = operationCodes[selected];
            boolean writesFields = "create".equals(operationCode) || "update".equals(operationCode);
            JSONObject config = new JSONObject();
            int selectedScope = Math.max(0, Math.min(scope.getSelectedItemPosition(), scopeCodes.length - 1));
            config.put("operation", operationCode);
            config.put("collection", collection.getText().toString().trim());
            config.put("scope", scopeCodes[selectedScope]);
            config.put("record_id", "create".equals(operationCode)
                    ? customRecordId.getText().toString().trim()
                    : recordId.getText().toString().trim());
            config.put("id_prefix", prefix.getText().toString().trim());
            config.put("id_variable", idVariable.getText().toString().trim());
            config.put("result_variable", resultVariable.getText().toString().trim());
            config.put("items_per_message", Integer.parseInt(itemsPerMessage.getText().toString().trim()));
            config.put("display_template", displayTemplate.getText().toString());
            config.put("inline_navigation", inlineNavigation.isChecked());

            JSONObject fieldObject = new JSONObject();
            JSONObject fieldTypes = new JSONObject();
            if (writesFields) {
                String[] typeCodes = {"text", "number", "boolean"};
                for (DataStoreFieldRow row : dataRows) {
                    String key = row.name.getText().toString().trim();
                    if (key.isEmpty() && row.value.getText().toString().trim().isEmpty()) continue;
                    if (key.isEmpty()) throw new IllegalArgumentException("نام هر فیلد را وارد کن.");
                    int selectedType = Math.max(0, Math.min(row.type.getSelectedItemPosition(), typeCodes.length - 1));
                    String typeCode = typeCodes[selectedType];
                    Object value;
                    if ("boolean".equals(typeCode)) {
                        value = row.booleanValue.getSelectedItemPosition() == 0;
                    } else {
                        String raw = row.value.getText().toString();
                        if ("number".equals(typeCode) && raw.trim().isEmpty())
                            throw new IllegalArgumentException("مقدار عددی «" + key + "» را وارد کن.");
                        value = raw;
                    }
                    fieldObject.put(key, value);
                    fieldTypes.put(key, typeCode);
                }
            }
            config.put("fields", fieldObject);
            config.put("field_types", fieldTypes);

            JSONObject mappingObject = new JSONObject();
            for (EditText[] row : mappingRows) {
                String source = row[0].getText().toString().trim();
                String target = row[1].getText().toString().trim();
                if (source.isEmpty() && target.isEmpty()) continue;
                if (source.isEmpty() || target.isEmpty())
                    throw new IllegalArgumentException("نام فیلد و نام متغیر مقصد هر دو لازم‌اند.");
                mappingObject.put(source, target);
            }
            config.put("field_variables", mappingObject);
            savePrimitiveConfig(existing, "data.store", config,
                    "تنظیمات مخزن داده ذخیره شد.");
        });
    }

    private void addDelay() {
        LinearLayout fields = formContainer();
        EditText seconds = addDecimalField(fields, "مدت مکث به ثانیه (صفر تا پنج)", "1");
        showFormDialog("افزودن مکث", fields, () -> {
            double value = Double.parseDouble(seconds.getText().toString().trim());
            if (Double.isNaN(value) || value < 0 || value > 5)
                throw new IllegalArgumentException("مدت مکث باید بین صفر تا پنج ثانیه باشد.");
            JSONObject config = new JSONObject();
            config.put("seconds", value);
            addAction("flow.delay", config, "بلوک مکث اضافه شد.");
        });
    }

    private void addInputCapture() {
        LinearLayout fields = formContainer();
        EditText variable = addField(fields, "نام متغیر برای ذخیره پاسخ", "customer_input");
        EditText prompt = addMultilineField(fields, "متن راهنمای اختیاری", "لطفاً پاسخ خود را وارد کن.");
        addVariableInsertionRow(fields, prompt);

        CheckBox sendPrompt = new CheckBox(this);
        sendPrompt.setText("ارسال پیام راهنما (اگر قبلش صفحه‌کلید فرستادی، خاموشش کن)");
        sendPrompt.setTextColor(colorText());
        sendPrompt.setChecked(true);
        fields.addView(sendPrompt);
        sendPrompt.setOnCheckedChangeListener((button, checked) -> {
            prompt.setEnabled(checked);
            prompt.setAlpha(checked ? 1f : 0.45f);
        });

        fields.addView(text("متن دکمه به‌عنوان پاسخ دریافت می‌شود. برای شرط‌ها از متغیر سیستمی «شناسه دکمه» استفاده کن؛ شناسه داخلی به کاربر نمایش داده نمی‌شود.",
                10, colorMuted(), false));
        Spinner type = spinner(new String[] {"متن", "عدد", "انتخاب از فهرست"});
        TextView typeLabel = text("نوع ورودی", 11, colorMuted(), true);
        fields.addView(typeLabel);
        fields.addView(type, spinnerParams());

        LinearLayout advanced = addAdvancedSection(fields, "تنظیمات پیشرفته",
                "محدودیت ورودی، مدت نگهداری، گزینه‌ها و رفتار تلاش مجدد.");
        EditText minimum = addIntegerField(advanced, "حداقل تعداد نویسه", "1");
        EditText maximum = addIntegerField(advanced, "حداکثر تعداد نویسه", "500");
        EditText minimumValue = addDecimalField(advanced, "کمترین مقدار عددی (اختیاری)", "");
        EditText maximumValue = addDecimalField(advanced, "بیشترین مقدار عددی (اختیاری)", "");
        Spinner retention = retentionSpinner(604800);
        advanced.addView(text("مدت نگهداری پاسخ", 11, colorMuted(), true));
        advanced.addView(retention, spinnerParams());
        EditText choices = addField(advanced, "گزینه‌ها با ویرگول جدا شوند", "1, 2, 3");
        EditText invalid = addField(advanced, "پیام راهنمای ورودی نامعتبر", "مقدار واردشده معتبر نیست؛ دوباره تلاش کن.");
        addVariableInsertionRow(advanced, invalid);

        Runnable refreshInputFields = () -> {
            boolean numericMode = type.getSelectedItemPosition() == 1;
            sendPrompt.setEnabled(true);
            prompt.setEnabled(sendPrompt.isChecked());
            prompt.setAlpha(prompt.isEnabled() ? 1f : 0.45f);
            typeLabel.setVisibility(View.VISIBLE);
            type.setVisibility(View.VISIBLE);
            setFieldVisibility(minimum, View.VISIBLE);
            setFieldVisibility(maximum, View.VISIBLE);
            setFieldVisibility(minimumValue, numericMode ? View.VISIBLE : View.GONE);
            setFieldVisibility(maximumValue, numericMode ? View.VISIBLE : View.GONE);
            setFieldVisibility(choices, type.getSelectedItemPosition() == 2
                    ? View.VISIBLE : View.GONE);
        };
        type.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                refreshInputFields.run();
            }
            @Override public void onNothingSelected(AdapterView<?> parentView) { }
        });
        refreshInputFields.run();

        showFormDialog("دریافت پاسخ کاربر", fields, () -> {
            boolean numericMode = type.getSelectedItemPosition() == 1;
            int min = Integer.parseInt(minimum.getText().toString().trim());
            int max = Integer.parseInt(maximum.getText().toString().trim());
            JSONObject config = new JSONObject();
            config.put("variable", variable.getText().toString().trim());
            config.put("prompt", prompt.getText().toString().trim());
            config.put("send_prompt", sendPrompt.isChecked());
            config.put("input_source", "text");
            config.put("ttl_seconds", selectedRetentionSeconds(retention));
            config.put("input_type", numericMode ? "number"
                    : (type.getSelectedItemPosition() == 2 ? "choice" : "text"));
            config.put("min_length", min);
            config.put("max_length", max);
            config.put("invalid_message", invalid.getText().toString().trim());
            if (numericMode) {
                String lower = minimumValue.getText().toString().trim();
                String upper = maximumValue.getText().toString().trim();
                if (!lower.isEmpty()) config.put("minimum_value", Double.parseDouble(lower));
                if (!upper.isEmpty()) config.put("maximum_value", Double.parseDouble(upper));
            }
            if (type.getSelectedItemPosition() == 2) {
                org.json.JSONArray values = new org.json.JSONArray();
                for (String item : choices.getText().toString().split(",")) {
                    String option = item.trim();
                    if (!option.isEmpty()) values.put(option);
                }
                config.put("choices", values);
            }
            graph.addBranchAction("input.capture", config,
                    new String[] {"captured", "waiting", "invalid", "exhausted"});
            changed("بلوک دریافت پاسخ اضافه شد؛ خروجی‌های دریافت، انتظار و نامعتبر را به مسیرها وصل کن.");
        });
    }

    private void addTicketCreate() {
        LinearLayout fields = formContainer();
        VariablePicker subject = addVariablePicker(fields, "متغیر عنوان درخواست", "ticket_subject");
        VariablePicker description = addVariablePicker(fields, "متغیر شرح درخواست", "ticket_description");
        EditText fixedSubject = addField(fields, "عنوان ثابت اختیاری (برای درخواست‌های ثابت)", "");
        EditText category = addField(fields, "دسته‌بندی درخواست", "general");
        showFormDialog("ثبت درخواست پشتیبانی", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("subject_variable", selectedVariable(subject));
            config.put("description_variable", selectedVariable(description));
            String title = fixedSubject.getText().toString().trim();
            if (!title.isEmpty()) config.put("subject", title);
            config.put("category", category.getText().toString().trim());
            addAction("support.ticket_create", config, "بلوک ثبت درخواست اضافه شد.");
        });
    }

    private void addTicketLookup() {
        LinearLayout fields = formContainer();
        VariablePicker variable = addVariablePicker(
                fields, "متغیری که شناسه پیگیری را نگه می‌دارد", "ticket_id_query");
        showFormDialog("پیگیری درخواست", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("ticket_id_variable", selectedVariable(variable));
            graph.addBranchAction("support.ticket_lookup", config,
                    new String[] {"found", "not_found"});
            changed("بلوک پیگیری درخواست اضافه شد؛ دو خروجی پیدا شد و پیدا نشد را وصل کن.");
        });
    }

    private void addTicketUpdate() {
        LinearLayout fields = formContainer();
        VariablePicker variable = addVariablePicker(
                fields, "متغیر حاوی شناسه درخواست", "ticket_id");
        Spinner statusChoice = spinner(new String[] {
                "باز", "در انتظار اپراتور", "در حال بررسی", "حل‌شده", "بسته"
        });
        fields.addView(text("وضعیت جدید", 11, colorMuted(), true));
        fields.addView(statusChoice, spinnerParams());
        showFormDialog("تغییر وضعیت درخواست", fields, () -> {
            String[] statuses = {"open", "waiting_operator", "in_progress", "resolved", "closed"};
            JSONObject config = new JSONObject();
            config.put("ticket_id_variable", selectedVariable(variable));
            config.put("status", statuses[Math.max(0, statusChoice.getSelectedItemPosition())]);
            graph.addBranchAction("support.ticket_update", config,
                    new String[] {"updated", "not_found"});
            changed("بلوک تغییر وضعیت اضافه شد.");
        });
    }

    private void addKeypad() {
        LinearLayout fields = formContainer();
        KeypadEditorForm editor = createKeypadEditor(fields, null);
        showFormDialog("ساخت صفحه‌کلید روبیکا", fields, () -> {
            JSONObject config = collectKeypadConfig(editor);
            addAction("message.send_keypad", config,
                    "صفحه‌کلید ساخته شد؛ عنوان دکمه برای کاربر نمایش داده می‌شود و شناسه داخلی فقط در منطق شرط‌ها استفاده می‌شود.");
        });
    }

    private KeypadEditorForm createKeypadEditor(LinearLayout fields, JSONObject existing) {
        KeypadEditorForm editor = new KeypadEditorForm();
        String message = existing == null ? "یکی از گزینه‌ها را انتخاب کن:"
                : existing.optString("text", "");
        editor.message = addMultilineField(fields, "متن پیام همراه صفحه‌کلید", message);
        addVariableInsertionRow(fields, editor.message);
        fields.addView(text("عنوانی که اینجا می‌نویسی برای کاربر نمایش داده می‌شود. شناسه داخلی هر دکمه خودکار ساخته می‌شود و فقط برای منطق شرط‌ها در بسته نگه داشته می‌شود.",
                11, colorMuted(), false));

        editor.rowsContainer = new LinearLayout(this);
        editor.rowsContainer.setOrientation(LinearLayout.VERTICAL);
        fields.addView(editor.rowsContainer);

        org.json.JSONArray savedRows = existing == null ? null : existing.optJSONArray("rows");
        org.json.JSONArray savedIds = existing == null ? null : existing.optJSONArray("button_ids");
        if (savedRows != null && savedRows.length() > 0) {
            for (int i = 0; i < savedRows.length() && i < 8; i++) {
                org.json.JSONArray savedButtons = savedRows.optJSONArray(i);
                org.json.JSONArray rowIds = savedIds == null ? null : savedIds.optJSONArray(i);
                List<String> labels = new ArrayList<>();
                List<String> ids = new ArrayList<>();
                if (savedButtons != null) {
                    for (int j = 0; j < savedButtons.length() && j < 4; j++) {
                        labels.add(savedButtons.optString(j, ""));
                        ids.add(rowIds != null && j < rowIds.length()
                                ? rowIds.optString(j, "") : null);
                    }
                }
                appendKeypadRow(editor, labels, ids);
            }
        }
        if (editor.rows.isEmpty()) appendKeypadRow(editor, null, null);

        editor.countSummary = text("", 11, colorMuted(), true);
        editor.countSummary.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
        LinearLayout.LayoutParams summaryParams = new LinearLayout.LayoutParams(-1, dp(30));
        summaryParams.topMargin = dp(4);
        fields.addView(editor.countSummary, summaryParams);

        editor.addRow = button("＋ افزودن ردیف", false);
        LinearLayout.LayoutParams addRowParams = new LinearLayout.LayoutParams(-1, dp(44));
        addRowParams.topMargin = dp(6);
        fields.addView(editor.addRow, addRowParams);
        editor.addRow.setOnClickListener(v -> appendKeypadRow(editor, null, null));
        refreshKeypadEditor(editor);
        return editor;
    }

    private void appendKeypadRow(KeypadEditorForm editor, List<String> labels, List<String> ids) {
        if (editor.rows.size() >= 8) {
            toast("حداکثر ۸ ردیف مجاز است.");
            return;
        }
        KeypadRowForm row = new KeypadRowForm();
        row.view = new LinearLayout(this);
        row.view.setOrientation(LinearLayout.VERTICAL);
        row.view.setPadding(dp(8), dp(7), dp(8), dp(7));
        row.view.setBackground(roundRect(colorCard(), colorBorder(), 14));

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        row.heading = text("", 12, colorText(), true);
        header.addView(row.heading, new LinearLayout.LayoutParams(0, dp(34), 1f));
        row.remove = button("حذف ردیف", false);
        row.remove.setTextSize(10);
        row.remove.setOnClickListener(v -> {
            if (editor.rows.size() <= 1) {
                toast("صفحه‌کلید باید دست‌کم یک ردیف داشته باشد.");
                return;
            }
            editor.rows.remove(row);
            editor.rowsContainer.removeView(row.view);
            refreshKeypadEditor(editor);
        });
        header.addView(row.remove, new LinearLayout.LayoutParams(-2, dp(34)));
        row.view.addView(header);

        row.cells = new LinearLayout(this);
        row.cells.setOrientation(LinearLayout.HORIZONTAL);
        row.cells.setGravity(Gravity.CENTER_VERTICAL);
        row.cells.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        row.view.addView(row.cells, new LinearLayout.LayoutParams(-1, -2));

        row.add = button("＋ افزودن دکمه به این ردیف", false);
        row.add.setTextSize(11);
        LinearLayout.LayoutParams rowAddParams = new LinearLayout.LayoutParams(-1, dp(36));
        rowAddParams.topMargin = dp(5);
        row.view.addView(row.add, rowAddParams);
        row.add.setOnClickListener(v -> appendKeypadCell(editor, row, "", null));

        editor.rows.add(row);
        LinearLayout.LayoutParams rowParams = new LinearLayout.LayoutParams(-1, -2);
        rowParams.bottomMargin = dp(7);
        editor.rowsContainer.addView(row.view, rowParams);

        if (labels != null && !labels.isEmpty()) {
            for (int i = 0; i < labels.size() && i < 4; i++) {
                appendKeypadCell(editor, row, labels.get(i), ids != null && i < ids.size() ? ids.get(i) : null);
            }
        }
        if (row.buttons.isEmpty()) appendKeypadCell(editor, row, "", null);
        refreshKeypadEditor(editor);
    }

    private void appendKeypadCell(KeypadEditorForm editor, KeypadRowForm row,
                                  String labelValue, String idValue) {
        if (row.buttons.size() >= 4) {
            toast("هر ردیف حداکثر ۴ دکمه دارد.");
            return;
        }
        if (countKeypadCells(editor) >= 20) {
            toast("حداکثر ۲۰ دکمه در هر صفحه‌کلید مجاز است.");
            return;
        }

        KeypadCellForm cell = new KeypadCellForm();
        cell.view = new LinearLayout(this);
        cell.view.setOrientation(LinearLayout.VERTICAL);
        cell.view.setPadding(dp(5), dp(5), dp(5), dp(5));
        cell.view.setBackground(roundRect(colorSurface(), colorBorder(), 11));

        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        cell.heading = text("", 10, colorMuted(), true);
        top.addView(cell.heading, new LinearLayout.LayoutParams(0, dp(28), 1f));
        cell.remove = button("×", false);
        cell.remove.setTextSize(16);
        cell.remove.setTextColor(0xFFFF8294);
        cell.remove.setMinWidth(dp(32));
        cell.remove.setPadding(dp(4), 0, dp(4), 0);
        cell.remove.setOnClickListener(v -> {
            row.buttons.remove(cell);
            row.cells.removeView(cell.view);
            refreshKeypadEditor(editor);
        });
        top.addView(cell.remove, new LinearLayout.LayoutParams(dp(32), dp(28)));
        cell.view.addView(top);

        cell.label = new EditText(this);
        cell.label.setSingleLine(true);
        cell.label.setText(labelValue == null ? "" : labelValue);
        cell.label.setTextSize(12);
        cell.label.setHint("عنوان نمایشی");
        cell.label.setTextColor(colorText());
        cell.label.setHintTextColor(colorMuted());
        cell.label.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG_RTL);
        cell.label.setGravity(Gravity.CENTER);
        cell.label.setPadding(dp(5), dp(3), dp(5), dp(3));
        cell.label.setBackground(gradientRect(colorCard(), colorSurface(), 8, colorBorder()));
        cell.view.addView(cell.label, new LinearLayout.LayoutParams(-1, dp(38)));

        cell.id = new EditText(this);
        cell.id.setSingleLine(true);
        cell.id.setText(idValue == null || idValue.trim().isEmpty()
                ? nextKeypadId(editor, row) : idValue);
        // Keep the machine identifier in the form model and NXB package,
        // but never expose it as an editable or visible user-facing field.
        cell.id.setVisibility(View.GONE);

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1f);
        params.setMargins(dp(2), 0, dp(2), 0);
        row.cells.addView(cell.view, params);
        row.buttons.add(cell);
        refreshKeypadEditor(editor);
    }

    private String nextKeypadId(KeypadEditorForm editor, KeypadRowForm targetRow) {
        java.util.Set<String> used = new java.util.HashSet<>();
        for (GraphDocument.Node node : graph.nodes) {
            if (!"message.send_keypad".equals(node.kind)) continue;
            org.json.JSONArray rows = node.config.optJSONArray("button_ids");
            if (rows == null) continue;
            for (int i = 0; i < rows.length(); i++) {
                org.json.JSONArray ids = rows.optJSONArray(i);
                if (ids == null) continue;
                for (int j = 0; j < ids.length(); j++) {
                    String saved = ids.optString(j, "").trim();
                    if (!saved.isEmpty()) used.add(saved);
                }
            }
        }
        for (KeypadRowForm row : editor.rows) {
            for (KeypadCellForm cell : row.buttons) {
                String saved = cell.id.getText().toString().trim();
                if (!saved.isEmpty()) used.add(saved);
            }
        }
        int suffix = 1;
        String candidate;
        do {
            candidate = "nexora_btn_" + suffix++;
        } while (used.contains(candidate));
        return candidate;
    }

    private int countKeypadCells(KeypadEditorForm editor) {
        int count = 0;
        for (KeypadRowForm row : editor.rows) count += row.buttons.size();
        return count;
    }

    private void refreshKeypadEditor(KeypadEditorForm editor) {
        for (int i = 0; i < editor.rows.size(); i++) {
            KeypadRowForm row = editor.rows.get(i);
            row.heading.setText("ردیف " + (i + 1));
            row.remove.setEnabled(editor.rows.size() > 1);
            row.remove.setAlpha(editor.rows.size() > 1 ? 1f : 0.45f);
            row.add.setEnabled(row.buttons.size() < 4 && countKeypadCells(editor) < 20);
            row.add.setAlpha(row.add.isEnabled() ? 1f : 0.45f);
            for (int j = 0; j < row.buttons.size(); j++) {
                KeypadCellForm cell = row.buttons.get(j);
                cell.heading.setText("دکمه " + (j + 1));
                cell.remove.setEnabled(true);
                cell.remove.setAlpha(1f);
            }
        }
        int total = countKeypadCells(editor);
        if (editor.countSummary != null)
            editor.countSummary.setText(total + " از ۲۰ دکمه  •  " + editor.rows.size() + " از ۸ ردیف");
        if (editor.addRow != null) {
            editor.addRow.setEnabled(editor.rows.size() < 8);
            editor.addRow.setAlpha(editor.addRow.isEnabled() ? 1f : 0.45f);
        }
    }

    private JSONObject collectKeypadConfig(KeypadEditorForm editor) throws Exception {
        org.json.JSONArray rowArray = new org.json.JSONArray();
        org.json.JSONArray idsArray = new org.json.JSONArray();
        java.util.Set<String> uniqueIds = new java.util.HashSet<>();
        int total = 0;
        for (KeypadRowForm row : editor.rows) {
            org.json.JSONArray buttonArray = new org.json.JSONArray();
            org.json.JSONArray idArray = new org.json.JSONArray();
            for (KeypadCellForm cell : row.buttons) {
                String label = cell.label.getText().toString().trim();
                String buttonId = cell.id.getText().toString().trim();
                if (label.isEmpty()) continue;
                if (buttonId.isEmpty())
                    throw new IllegalArgumentException("برای هر دکمهٔ دارای عنوان، شناسه هم لازم است.");
                if (!buttonId.matches("[A-Za-z_][A-Za-z0-9_]*") || buttonId.length() > 64)
                    throw new IllegalArgumentException("شناسه باید با حرف لاتین یا _ شروع شود و فقط حروف، عدد و _ داشته باشد.");
                if (!uniqueIds.add(buttonId))
                    throw new IllegalArgumentException("شناسهٔ تکراری است: " + buttonId);
                buttonArray.put(label);
                idArray.put(buttonId);
            }
            if (buttonArray.length() > 0) {
                total += buttonArray.length();
                rowArray.put(buttonArray);
                idsArray.put(idArray);
            }
        }
        if (rowArray.length() < 1)
            throw new IllegalArgumentException("حداقل یک دکمه با عنوان لازم است.");
        if (rowArray.length() > 8 || total > 20)
            throw new IllegalArgumentException("حداکثر ۸ ردیف و ۲۰ دکمه مجاز است.");
        JSONObject config = new JSONObject();
        config.put("text", editor.message.getText().toString().trim());
        config.put("rows", rowArray);
        config.put("button_ids", idsArray);
        return config;
    }

    private void addHandoff() {
        LinearLayout fields = formContainer();
        SharedPreferences supportPrefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        EditText operator = addField(fields, "شناسه گفت‌وگوی مشترک پشتیبانی در روبیکا",
                supportPrefs.getString(OPERATOR_CHAT, ""));
        EditText operatorSender = addMultilineField(fields,
                "شناسه‌های اپراتورهای مجاز؛ هر شناسه در یک خط",
                supportPrefs.getString(OPERATOR_SENDER, ""));
        fields.addView(text("پیام هر تیکت به این گفت‌وگو ارسال می‌شود. فقط شناسه‌های ثبت‌شده اجازه پاسخ‌گویی و بستن درخواست را دارند.",
                11, colorMuted(), false));
        showFormDialog("ارجاع درخواست به پشتیبانی", fields, () -> {
            JSONObject config = new JSONObject();
            String chatId = operator.getText().toString().trim();
            String senderIds = normalizeOperatorSenderIds(operatorSender.getText().toString());
            if (chatId.isEmpty() != senderIds.isEmpty())
                throw new IllegalArgumentException("شناسه گفت‌وگو و اپراتورهای مجاز باید با هم تنظیم شوند.");
            config.put("operator_chat_id", chatId);
            config.put("operator_sender_id", senderIds);
            graph.addBranchAction("support.handoff", config,
                    new String[] {"sent", "unconfigured"});
            changed("اتصال به گفت‌وگوی پشتیبانی اضافه شد.");
        });
    }

    private void addGroupAction(String kind, JSONObject config, String message) {
        try {
            graph.addAction(kind, config);
            GraphValidator.validate(graph);
            changed(message);
        } catch (Exception error) {
            toast("افزودن عملیات مدیریت گروه انجام نشد: " + error.getMessage());
        }
    }

    private void addGroupSlowMode() {
        LinearLayout fields = formContainer();
        EditText seconds = addField(fields, "فاصلهٔ مجاز بین پیام‌ها (ثانیه، ۱ تا ۳۶۰۰)", "3");
        android.widget.CheckBox exempt = new android.widget.CheckBox(this);
        exempt.setText("مدیران از محدودیت معاف باشند");
        exempt.setChecked(true);
        fields.addView(exempt);
        fields.addView(text("پیام‌های زودتر از موعد حذف می‌شوند؛ برای هر پیام هشدار جداگانه ارسال نمی‌شود.", 10, colorMuted(), false));
        showFormDialog("محدودیت سرعت پیام", fields, () -> {
            int value = Integer.parseInt(seconds.getText().toString().trim());
            JSONObject config = new JSONObject();
            config.put("seconds", value);
            config.put("exempt_admins", exempt.isChecked());
            graph.addBranchAction("group.slow_mode", config, new String[] {"allowed", "limited"});
            GraphValidator.validate(graph);
            changed("بلوک محدودیت سرعت پیام با دو مسیر مجاز و محدود اضافه شد.");
        });
    }

    private void addGroupAdminCheck() {
        LinearLayout fields = formContainer();
        EditText userId = addField(fields, "شناسه کاربر (خالی = فرستنده پیام)", "");
        fields.addView(text("در صورت خالی‌بودن، مدیر بودن همان شخصی بررسی می‌شود که پیام را فرستاده است.", 10, colorMuted(), false));
        showFormDialog("بررسی مدیر گروه", fields, () -> {
            JSONObject config = new JSONObject();
            String id = userId.getText().toString().trim();
            if (!id.isEmpty()) config.put("user_id", id);
            graph.addBranchAction("group.check_admin", config, new String[] {"true", "false"});
            GraphValidator.validate(graph);
            changed("بلوک بررسی مدیر گروه با دو شاخهٔ مدیر و عضو اضافه شد.");
        });
    }

    private void addGroupUserAction(String kind, String title) {
        LinearLayout fields = formContainer();
        EditText userId = addField(fields, "شناسه کاربر برای مسدودسازی یا آزادسازی", "");
        fields.addView(text("شناسهٔ عضو هدف را وارد کن؛ این عملیات نباید به‌طور پیش‌فرض روی فرستنده اجرا شود.", 10, colorMuted(), false));
        showFormDialog(title, fields, () -> {
            JSONObject config = new JSONObject();
            config.put("user_id", userId.getText().toString().trim());
            addGroupAction(kind, config, title + " اضافه شد.");
        });
    }

    private void addGroupMemberLookup() {
        LinearLayout fields = formContainer();
        EditText userId = addField(fields, "شناسه کاربر", "{{sender_id}}");
        EditText result = addField(fields, "نام متغیر نتیجه", "group_member");
        showFormDialog("اطلاعات عضو گروه", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("user_id", userId.getText().toString().trim());
            config.put("result_variable", result.getText().toString().trim());
            addGroupAction("group.get_member", config, "بلوک دریافت اطلاعات عضو اضافه شد.");
        });
    }

    private void addGroupValueAction(String kind, String defaultName, String title) {
        LinearLayout fields = formContainer();
        EditText result = addField(fields, "نام متغیر نتیجه", defaultName);
        showFormDialog(title, fields, () -> {
            JSONObject config = new JSONObject();
            config.put("result_variable", result.getText().toString().trim());
            addGroupAction(kind, config, title + " اضافه شد.");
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

    private byte[] readProjectFile(InputStream input) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int total = 0;
        int count;
        while ((count = input.read(buffer)) != -1) {
            total += count;
            if (total > 256 * 1024)
                throw new IllegalArgumentException("هر فایل پروژه حداکثر ۲۵۶ کیلوبایت است.");
            bytes.write(buffer, 0, count);
        }
        return bytes.toByteArray();
    }

    private void importProjectFile(Uri fileUri) {
        try (InputStream input = getContentResolver().openInputStream(fileUri)) {
            if (input == null) throw new IllegalStateException("خواندن فایل ممکن نیست.");
            String filename = fileUri.getLastPathSegment();
            try (Cursor cursor = getContentResolver().query(
                    fileUri, new String[] {OpenableColumns.DISPLAY_NAME}, null, null, null)) {
                if (cursor != null && cursor.moveToFirst()) {
                    int column = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                    if (column >= 0) filename = cursor.getString(column);
                }
            }
            String mimeType = getContentResolver().getType(fileUri);
            JSONObject added = graph.addProjectFile(filename, mimeType, readProjectFile(input));
            changed("فایل به پروژه اضافه شد: " + added.optString("filename"));
        } catch (Exception error) {
            toast("افزودن فایل انجام نشد: " + error.getMessage());
        }
    }

    private void manageProjectFiles() {
        JSONArray files = graph.projectFiles;
        String[] labels = new String[files.length()];
        String[] ids = new String[files.length()];
        for (int i = 0; i < files.length(); i++) {
            JSONObject item = files.optJSONObject(i);
            if (item == null) continue;
            labels[i] = item.optString("filename", "file");
            ids[i] = item.optString("assetId");
        }
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("فایل‌های همراه پروژه")
                .setItems(labels, (d, which) -> new AlertDialog.Builder(this)
                        .setTitle("حذف فایل پروژه؟")
                        .setMessage(labels[which] + "\nبا حذف این فایل، ارجاع‌های آن در گراف دیگر قابل resolve نیستند.")
                        .setNegativeButton("لغو", null)
                        .setPositiveButton("حذف فایل", (confirm, selected) -> {
                            graph.removeProjectFile(ids[which]);
                            changed("فایل از پروژه حذف شد.");
                            manageProjectFiles();
                        }).show())
                .setPositiveButton("افزودن فایل", null)
                .setNegativeButton("بستن", null)
                .create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE)
                .setOnClickListener(v -> {
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                    intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                    startActivityForResult(intent, IMPORT_PROJECT_FILES);
                    dialog.dismiss();
                }));
        dialog.show();
        if (dialog.getWindow() != null)
            dialog.getWindow().setBackgroundDrawable(gradientRect(colorSurface(), colorCard(), 18, colorBorder()));
    }

    private void addFileReceive() {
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

    private void addFileProject() {
        if (graph.projectFiles.length() == 0) {
            toast("ابتدا از «مدیریت فایل‌های پروژه» یک فایل وارد کن.");
            return;
        }
        LinearLayout fields = formContainer();
        List<String> assetIds = new ArrayList<>();
        List<String> names = new ArrayList<>();
        for (int i = 0; i < graph.projectFiles.length(); i++) {
            JSONObject item = graph.projectFiles.optJSONObject(i);
            if (item == null) continue;
            assetIds.add(item.optString("assetId"));
            names.add(item.optString("filename"));
        }
        Spinner file = spinner(names.toArray(new String[0]));
        fields.addView(text("فایل پروژه", 11, colorMuted(), true));
        fields.addView(file, spinnerParams());
        EditText variable = addField(fields, "نام متغیر ارجاع فایل", "brand_image");
        showFormDialog("انتخاب فایل پروژه", fields, () -> {
            int index = Math.max(0, Math.min(file.getSelectedItemPosition(), assetIds.size() - 1));
            JSONObject config = new JSONObject();
            config.put("asset_id", assetIds.get(index));
            config.put("variable", variable.getText().toString().trim());
            graph.addBranchAction("file.project", config, new String[] {"success", "not_found"});
            changed("ارجاع فایل پروژه به گراف اضافه شد.");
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

    private void addFileSend() {
        LinearLayout fields = formContainer();
        VariablePicker file = addVariablePicker(fields, "متغیر ارجاع فایل", "user_avatar");
        showFormDialog("ارسال فایل", fields, () -> {
            JSONObject config = new JSONObject();
            config.put("file_variable", selectedVariable(file));
            graph.addBranchAction("file.send", config, new String[] {"sent", "failed"});
            changed("بلوک ارسال فایل اضافه شد.");
        });
    }

    private void editNode(GraphDocument.Node node) {
        if (node == null || "trigger.message".equals(node.kind)) return;
        LinearLayout fields = formContainer();

        if ("group.slow_mode".equals(node.kind)) {
            EditText seconds = addField(fields, "فاصلهٔ مجاز بین پیام‌ها (ثانیه)", String.valueOf(node.config.optInt("seconds", 3)));
            android.widget.CheckBox exempt = new android.widget.CheckBox(this);
            exempt.setText("معافیت مدیران");
            exempt.setChecked(node.config.optBoolean("exempt_admins", true));
            fields.addView(exempt);
            showFormDialog("ویرایش محدودیت سرعت پیام", fields, () -> updateConfig(node, () -> {
                node.config.put("seconds", Integer.parseInt(seconds.getText().toString().trim()));
                node.config.put("exempt_admins", exempt.isChecked());
            }));
        } else if ("group.check_admin".equals(node.kind)) {
            EditText userId = addField(fields, "شناسه کاربر (خالی = فرستنده پیام)",
                    node.config.optString("user_id", ""));
            fields.addView(text("در حالت پیش‌فرض نقش فرستندهٔ همین پیام بررسی می‌شود.", 10, colorMuted(), false));
            showFormDialog("ویرایش بررسی مدیر گروه", fields, () -> updateConfig(node, () -> {
                String id = userId.getText().toString().trim();
                if (id.isEmpty()) node.config.remove("user_id");
                else node.config.put("user_id", id);
            }));
        } else if ("group.delete_message".equals(node.kind)) {
            EditText messageId = addField(fields, "شناسه پیام (خالی = پیام جاری)",
                    node.config.optString("message_id", ""));
            showFormDialog("ویرایش حذف پیام گروه", fields, () -> updateConfig(node, () -> {
                String id = messageId.getText().toString().trim();
                if (id.isEmpty()) node.config.remove("message_id");
                else node.config.put("message_id", id);
            }));
        } else if ("group.ban_member".equals(node.kind)
                || "group.unban_member".equals(node.kind)) {
            EditText userId = addField(fields, "شناسه عضو گروه", node.config.optString("user_id", ""));
            showFormDialog("ویرایش عملیات عضو", fields, () -> updateConfig(node, () -> {
                node.config.put("user_id", userId.getText().toString().trim());
            }));
        } else if ("group.get_member".equals(node.kind)) {
            EditText userId = addField(fields, "شناسه عضو گروه", node.config.optString("user_id", "{{sender_id}}"));
            EditText result = addField(fields, "نام متغیر نتیجه",
                    node.config.optString("result_variable", "group_member"));
            showFormDialog("ویرایش اطلاعات عضو", fields, () -> updateConfig(node, () -> {
                node.config.put("user_id", userId.getText().toString().trim());
                node.config.put("result_variable", result.getText().toString().trim());
            }));
        } else if ("group.member_count".equals(node.kind)
                || "group.get_administrators".equals(node.kind)) {
            EditText result = addField(fields, "نام متغیر نتیجه",
                    node.config.optString("result_variable",
                            "group.member_count".equals(node.kind) ? "group_member_count" : "group_admins"));
            showFormDialog("ویرایش اطلاعات گروه", fields, () -> updateConfig(node, () -> {
                node.config.put("result_variable", result.getText().toString().trim());
            }));
        } else if ("message.send_text".equals(node.kind)) {
            EditText input = addMultilineField(fields, "متن پیام", node.config.optString("text"));
            addVariableInsertionRow(fields, input);
            showFormDialog("ویرایش پیام", fields, () -> updateConfig(node, () -> {
                node.config.put("text", input.getText().toString());
            }));
        } else if ("message.send_keypad".equals(node.kind)) {
            KeypadEditorForm editor = createKeypadEditor(fields, node.config);
            showFormDialog("ویرایش صفحه‌کلید", fields, () -> updateConfig(node, () -> {
                JSONObject config = collectKeypadConfig(editor);
                node.config.put("text", config.getString("text"));
                node.config.put("rows", config.getJSONArray("rows"));
                node.config.put("button_ids", config.getJSONArray("button_ids"));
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
        } else if ("time.now".equals(node.kind)) {
            showTimeNowForm(node);
        } else if ("time.format".equals(node.kind)) {
            showTimeFormatForm(node);
        } else if ("time.diff".equals(node.kind)) {
            showTimeDiffForm(node);
        } else if ("value.generate".equals(node.kind)) {
            showValueGenerateForm(node);
        } else if ("data.store".equals(node.kind)) {
            showDataStoreForm(node);
        } else if ("data.set_variable".equals(node.kind)) {
            EditText name = addField(fields, "نام متغیر (با حروف لاتین)",
                    node.config.optString("name"));
            String[] typeCodes = {"text", "number", "boolean"};
            Spinner valueType = spinner(new String[] {"متن", "عدد", "درست / نادرست"});
            int currentType = Math.max(0, indexOf(typeCodes,
                    node.config.optString("value_type", "text")));
            valueType.setSelection(currentType);
            fields.addView(text("نوع متغیر", 11, colorMuted(), true));
            fields.addView(valueType, spinnerParams());

            LinearLayout valueSection = new LinearLayout(this);
            valueSection.setOrientation(LinearLayout.VERTICAL);
            EditText value = addField(valueSection, "مقدار", node.config.optString("value"));
            addVariableInsertionRow(valueSection, value);
            fields.addView(valueSection);
            Spinner booleanValue = spinner(new String[] {"درست", "نادرست"});
            boolean savedBoolean = "true".equalsIgnoreCase(node.config.optString("value", "false"))
                    || "1".equals(node.config.optString("value", "false"));
            booleanValue.setSelection(savedBoolean ? 0 : 1);
            TextView booleanValueLabel = text("مقدار بولی", 11, colorMuted(), true);
            fields.addView(booleanValueLabel);
            fields.addView(booleanValue, spinnerParams());

            Runnable refreshValueType = () -> {
                int selectedType = Math.max(0, Math.min(valueType.getSelectedItemPosition(), typeCodes.length - 1));
                boolean booleanMode = "boolean".equals(typeCodes[selectedType]);
                valueSection.setVisibility(booleanMode ? View.GONE : View.VISIBLE);
                booleanValueLabel.setVisibility(booleanMode ? View.VISIBLE : View.GONE);
                booleanValue.setVisibility(booleanMode ? View.VISIBLE : View.GONE);
                value.setInputType("number".equals(typeCodes[selectedType])
                        ? android.text.InputType.TYPE_CLASS_NUMBER
                        | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED
                        | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
                        : android.text.InputType.TYPE_CLASS_TEXT
                        | android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
            };
            valueType.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                    refreshValueType.run();
                }
                @Override public void onNothingSelected(AdapterView<?> parentView) { }
            });
            refreshValueType.run();

            Spinner scope = spinner(new String[] {
                    "فقط اجرای جاری", "حافظه گفتگو", "حافظه اختصاصی کاربر", "حافظه کل ربات"
            });
            String[] scopeCodes = {"temporary", "conversation", "user", "bot"};
            scope.setSelection(Math.max(0, indexOf(scopeCodes,
                    node.config.optString("scope", "temporary"))));
            fields.addView(text("محدوده متغیر", 11, colorMuted(), true));
            fields.addView(scope, spinnerParams());

            LinearLayout advanced = addAdvancedSection(fields, "تنظیمات پیشرفته",
                    "مدت نگهداری متغیر و رفتار مقداردهی اولیه.");
            TextView retentionLabel = text("مدت نگهداری", 11, colorMuted(), true);
            advanced.addView(retentionLabel);
            Spinner retention = retentionSpinner(node.config.optInt("ttl_seconds", -1));
            advanced.addView(retention, spinnerParams());
            Runnable refreshVariableRetention = () -> {
                boolean persistent = !"temporary".equals(scopeCodes[Math.max(0,
                        Math.min(scope.getSelectedItemPosition(), scopeCodes.length - 1))]);
                retentionLabel.setVisibility(persistent ? View.VISIBLE : View.GONE);
                retention.setVisibility(persistent ? View.VISIBLE : View.GONE);
            };
            scope.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                    refreshVariableRetention.run();
                }
                @Override public void onNothingSelected(AdapterView<?> parentView) { }
            });
            refreshVariableRetention.run();

            CheckBox onlyIfUnset = new CheckBox(this);
            onlyIfUnset.setText("فقط اگر متغیر وجود نداشت، مقداردهی اولیه کن");
            onlyIfUnset.setTextColor(colorText());
            onlyIfUnset.setChecked(node.config.optBoolean("only_if_unset", false));
            advanced.addView(onlyIfUnset);

            showFormDialog("ویرایش متغیر", fields, () -> updateConfig(node, () -> {
                int selectedType = Math.max(0, Math.min(valueType.getSelectedItemPosition(), typeCodes.length - 1));
                node.config.put("name", name.getText().toString().trim());
                node.config.put("value", "boolean".equals(typeCodes[selectedType])
                        ? (booleanValue.getSelectedItemPosition() == 0 ? "true" : "false")
                        : value.getText().toString());
                node.config.put("value_type", typeCodes[selectedType]);
                node.config.put("scope", scopeCodes[Math.max(0,
                        Math.min(scope.getSelectedItemPosition(), scopeCodes.length - 1))]);
                node.config.put("only_if_unset", onlyIfUnset.isChecked());
                node.config.put("ttl_seconds", "temporary".equals(scopeCodes[Math.max(0,
                        Math.min(scope.getSelectedItemPosition(), scopeCodes.length - 1))])
                        ? -1 : selectedRetentionSeconds(retention));
            }));
        } else if ("data.set_conversation".equals(node.kind)) {
            EditText key = addField(fields, "نام حافظه (با حروف لاتین)",
                    node.config.optString("key"));
            EditText value = addField(fields, "مقدار", node.config.optString("value"));
            addVariableInsertionRow(fields, value);
            Spinner retention = retentionSpinner(node.config.optInt("ttl_seconds", 604800));
            fields.addView(text("مدت نگهداری", 11, colorMuted(), true));
            fields.addView(retention, spinnerParams());
            fields.addView(text("«بدون انقضا» فقط با بلوک پاک‌کردن حافظه حذف می‌شود.", 10, colorMuted(), false));
            showFormDialog("ویرایش حافظه", fields, () -> {
                updateConfig(node, () -> {
                    node.config.put("key", key.getText().toString().trim());
                    node.config.put("value", value.getText().toString());
                    node.config.put("ttl_seconds", selectedRetentionSeconds(retention));
                });
            });
        } else if ("data.delete_conversation".equals(node.kind)) {
            EditText key = addField(fields, "نام حافظه برای پاک کردن",
                    node.config.optString("key"));
            showFormDialog("ویرایش پاک کردن حافظه", fields, () -> updateConfig(node, () -> {
                node.config.put("key", key.getText().toString().trim());
            }));
        } else if ("data.record".equals(node.kind)) {
            new AlertDialog.Builder(this)
                    .setTitle("بلوک سازگاری قدیمی")
                    .setMessage("این بلوک فقط برای بازکردن پروژه‌های قدیمی نگه داشته شده است. تنظیمات ساختاری آن در ویرایشگر جدید نمایش داده نمی‌شود و در کتابخانهٔ بلوک‌های جدید هم قرار ندارد. برای تغییر رفتار، از بلوک‌های متغیر و حافظه استفاده کن.")
                    .setPositiveButton("متوجه شدم", null)
                    .show();
        } else if ("flow.repeat".equals(node.kind)) {
            EditText iterations = addIntegerField(fields, "تعداد تکرار (۱ تا ۱۰۰)",
                    String.valueOf(node.config.optInt("iterations", 3)));
            fields.addView(text("بدنهٔ حلقه پایان خودکار ندارد. آخرین بلوک بدنه را به ورودی حلقه وصل کن؛ خروجی خروج مسیر بعد از حلقه است.",
                    10, colorMuted(), false));
            showFormDialog("ویرایش حلقهٔ تکرار", fields, () -> {
                int count = Integer.parseInt(iterations.getText().toString().trim());
                if (count < 1 || count > 100)
                    throw new IllegalArgumentException("تعداد تکرار باید بین ۱ تا ۱۰۰ باشد.");
                updateConfig(node, () -> node.config.put("iterations", count));
            });
        } else if ("flow.while".equals(node.kind)) {
            VariablePicker variable = addVariablePicker(
                    fields, "متغیر شرط", node.config.optString("variable", "message_text"));
            String[] whileLabels = {
                    "برابر است با", "برابر نیست با", "شامل می‌شود", "شامل نمی‌شود",
                    "شروع می‌شود با", "پایان می‌یابد با", "خالی است", "خالی نیست",
                    "بزرگ‌تر از", "بزرگ‌تر یا برابر", "کوچک‌تر از", "کوچک‌تر یا برابر",
                    "درست است", "نادرست است"
            };
            String[] whileCodes = {
                    "eq", "ne", "contains", "not_contains", "starts_with", "ends_with",
                    "is_empty", "not_empty", "gt", "gte", "lt", "lte", "is_true", "is_false"
            };
            Spinner operator = spinner(whileLabels);
            operator.setSelection(Math.max(0, indexOf(whileCodes, node.config.optString("operator", "lt"))));
            fields.addView(text("عملگر شرط", 11, colorMuted(), true));
            fields.addView(operator, spinnerParams());
            LinearLayout textValueSection = new LinearLayout(this);
            textValueSection.setOrientation(LinearLayout.VERTICAL);
            EditText value = addField(textValueSection, "مقدار مقایسه", node.config.optString("value", ""));
            addVariableInsertionRow(textValueSection, value);
            fields.addView(textValueSection);
            ButtonValuePicker buttonValue = addButtonValuePicker(fields, node.config.optString("value", ""));
            Runnable refreshWhileValue = () -> {
                String code = whileCodes[Math.max(0, Math.min(operator.getSelectedItemPosition(), whileCodes.length - 1))];
                boolean needsValue = !("is_empty".equals(code) || "not_empty".equals(code)
                        || "is_true".equals(code) || "is_false".equals(code));
                boolean numeric = "gt".equals(code) || "gte".equals(code) || "lt".equals(code) || "lte".equals(code);
                boolean buttonMode = "button_id".equals(selectedVariable(variable));
                textValueSection.setVisibility(needsValue && !buttonMode ? View.VISIBLE : View.GONE);
                buttonValue.label.setVisibility(needsValue && buttonMode ? View.VISIBLE : View.GONE);
                buttonValue.spinner.setVisibility(needsValue && buttonMode ? View.VISIBLE : View.GONE);
                value.setInputType(numeric
                        ? android.text.InputType.TYPE_CLASS_NUMBER
                        | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED
                        | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
                        : android.text.InputType.TYPE_CLASS_TEXT
                        | android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
            };
            operator.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                    refreshWhileValue.run();
                }
                @Override public void onNothingSelected(AdapterView<?> parentView) { }
            });
            variable.spinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                    refreshWhileValue.run();
                }
                @Override public void onNothingSelected(AdapterView<?> parentView) { }
            });
            variable.custom.addTextChangedListener(new android.text.TextWatcher() {
                @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
                @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                    refreshWhileValue.run();
                }
                @Override public void afterTextChanged(android.text.Editable s) { }
            });
            refreshWhileValue.run();
            EditText maximum = addIntegerField(fields, "حداکثر تکرار ایمن (۱ تا ۱۰۰)",
                    String.valueOf(node.config.optInt("max_iterations", 20)));
            fields.addView(text("بدنه پایان خودکار ندارد. آخرین بلوک بدنه را به ورودی While وصل کن؛ خروجی خروج مسیر بعد از حلقه است.",
                    10, colorMuted(), false));
            showFormDialog("ویرایش حلقهٔ شرطی", fields, () -> {
                int limit = Integer.parseInt(maximum.getText().toString().trim());
                if (limit < 1 || limit > 100)
                    throw new IllegalArgumentException("حداکثر تکرار باید بین ۱ تا ۱۰۰ باشد.");
                String selected = selectedVariable(variable);
                if (selected == null || selected.trim().isEmpty())
                    throw new IllegalArgumentException("متغیر شرط را انتخاب کن.");
                updateConfig(node, () -> {
                    node.config.put("variable", selected);
                    node.config.put("operator", whileCodes[Math.max(0,
                            Math.min(operator.getSelectedItemPosition(), whileCodes.length - 1))]);
                    node.config.put("value", "button_id".equals(selected)
                            ? selectedButtonValue(buttonValue) : value.getText().toString());
                    node.config.put("max_iterations", limit);
                });
            });
        } else if ("flow.once".equals(node.kind)) {
            Spinner scope = spinner(new String[] {"برای هر کاربر", "برای هر گفتگو", "برای کل ربات"});
            String[] scopeCodes = {"user", "conversation", "bot"};
            scope.setSelection(Math.max(0, indexOf(scopeCodes,
                    node.config.optString("scope", "user"))));
            fields.addView(text("محدوده اجرای یک‌باره", 11, colorMuted(), true));
            fields.addView(scope, spinnerParams());
            EditText interval = addIntegerField(fields, "فاصله اجرای مجدد به ثانیه (۰ تا ۲۵۹۲۰۰۰)",
                    String.valueOf(node.config.optInt("interval_seconds", 0)));
            showFormDialog("ویرایش اجرای یک‌باره", fields, () -> {
                int seconds = Integer.parseInt(interval.getText().toString().trim());
                if (seconds < 0 || seconds > 2592000)
                    throw new IllegalArgumentException("فاصله باید بین صفر تا ۲۵۹۲۰۰۰ ثانیه باشد.");
                updateConfig(node, () -> {
                    node.config.put("scope", scopeCodes[Math.max(0,
                            Math.min(scope.getSelectedItemPosition(), scopeCodes.length - 1))]);
                    node.config.put("interval_seconds", seconds);
                });
            });
        } else if ("data.modify_variable".equals(node.kind)) {
            VariablePicker target = addVariablePicker(
                    fields, "متغیر عددی مقصد", node.config.optString("name", ""));
            String[] operationCodes = {"set", "increment", "decrement", "add", "subtract", "multiply", "divide", "delete"};
            String[] operationLabels = {"تنظیم مقدار", "افزایش", "کاهش", "جمع", "تفریق", "ضرب", "تقسیم", "حذف"};
            Spinner operation = spinner(operationLabels);
            operation.setSelection(Math.max(0, indexOf(operationCodes,
                    node.config.optString("operation", "increment"))));
            fields.addView(text("عملیات", 11, colorMuted(), true));
            fields.addView(operation, spinnerParams());
            LinearLayout valueSection = new LinearLayout(this);
            valueSection.setOrientation(LinearLayout.VERTICAL);
            EditText value = addDecimalField(valueSection, "مقدار یا گام عددی", node.config.optString("value", "1"));
            addVariableInsertionRow(valueSection, value);
            fields.addView(valueSection);
            Runnable refreshVariableOperation = () -> {
                boolean needsValue = !"delete".equals(operationCodes[Math.max(0,
                        Math.min(operation.getSelectedItemPosition(), operationCodes.length - 1))]);
                valueSection.setVisibility(needsValue ? View.VISIBLE : View.GONE);
            };
            operation.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                    refreshVariableOperation.run();
                }
                @Override public void onNothingSelected(AdapterView<?> parentView) { }
            });
            refreshVariableOperation.run();
            Spinner scope = spinner(new String[] {
                    "فقط اجرای جاری", "حافظه گفتگو", "حافظه اختصاصی کاربر", "حافظه کل ربات"
            });
            String[] scopeCodes = {"temporary", "conversation", "user", "bot"};
            scope.setSelection(Math.max(0, indexOf(scopeCodes,
                    node.config.optString("scope", "temporary"))));
            fields.addView(text("محدوده متغیر", 11, colorMuted(), true));
            fields.addView(scope, spinnerParams());
            LinearLayout advanced = addAdvancedSection(fields, "تنظیمات پیشرفته",
                    "مدت نگهداری مقدار در حافظهٔ گفتگو، کاربر یا ربات.");
            Spinner retention = retentionSpinner(node.config.optInt("ttl_seconds", -1));
            advanced.addView(text("مدت نگهداری", 11, colorMuted(), true));
            advanced.addView(retention, spinnerParams());
            showFormDialog("ویرایش عملیات متغیر", fields, () -> {
                String name = selectedVariable(target);
                String selectedScope = name.startsWith("user.") ? "user"
                        : (name.startsWith("bot.") ? "bot"
                        : scopeCodes[Math.max(0, Math.min(scope.getSelectedItemPosition(), 3))]);
                updateConfig(node, () -> {
                    node.config.put("name", name);
                    node.config.put("operation", operationCodes[Math.max(0,
                            Math.min(operation.getSelectedItemPosition(), operationCodes.length - 1))]);
                    node.config.put("value", "delete".equals(operationCodes[Math.max(0,
                            Math.min(operation.getSelectedItemPosition(), operationCodes.length - 1))])
                            ? "0" : value.getText().toString().trim());
                    node.config.put("scope", selectedScope);
                    node.config.put("ttl_seconds", "temporary".equals(selectedScope)
                            ? -1 : selectedRetentionSeconds(retention));
                });
            });
        } else if ("flow.delay".equals(node.kind)) {
            EditText seconds = addDecimalField(fields, "مدت مکث به ثانیه",
                    String.valueOf(node.config.optDouble("seconds", 1)));
            showFormDialog("ویرایش مکث", fields, () -> {
                double count = Double.parseDouble(seconds.getText().toString().trim());
                if (Double.isNaN(count) || count < 0 || count > 5)
                    throw new IllegalArgumentException("مدت مکث باید بین صفر تا پنج ثانیه باشد.");
                updateConfig(node, () -> node.config.put("seconds", count));
            });
        } else if ("input.capture".equals(node.kind)) {
            EditText variable = addField(fields, "نام متغیر پاسخ", node.config.optString("variable"));
            EditText prompt = addMultilineField(fields, "متن راهنمای اختیاری", node.config.optString("prompt"));
            addVariableInsertionRow(fields, prompt);
            CheckBox sendPrompt = new CheckBox(this);
            sendPrompt.setText("ارسال پیام راهنما");
            sendPrompt.setTextColor(colorText());
            sendPrompt.setChecked(node.config.optBoolean("send_prompt", true));
            fields.addView(sendPrompt);
            fields.addView(text("متن دکمه به‌عنوان پاسخ دریافت می‌شود. برای شرط‌ها از متغیر سیستمی «شناسه دکمه» استفاده کن؛ شناسه داخلی به کاربر نمایش داده نمی‌شود.",
                    10, colorMuted(), false));
            Spinner type = spinner(new String[] {"متن", "عدد", "انتخاب از فهرست"});
            String currentType = node.config.optString("input_type", "text");
            type.setSelection("number".equals(currentType) ? 1 : ("choice".equals(currentType) ? 2 : 0));
            TextView typeLabel = text("نوع ورودی", 11, colorMuted(), true);
            fields.addView(typeLabel);
            fields.addView(type, spinnerParams());

            LinearLayout advanced = addAdvancedSection(fields, "تنظیمات پیشرفته",
                    "محدودیت ورودی، مدت نگهداری، گزینه‌ها و رفتار تلاش مجدد.");
            EditText minimum = addIntegerField(advanced, "حداقل تعداد نویسه",
                    String.valueOf(node.config.optInt("min_length", 1)));
            EditText maximum = addIntegerField(advanced, "حداکثر تعداد نویسه",
                    String.valueOf(node.config.optInt("max_length", 500)));
            EditText minimumValue = addDecimalField(advanced, "کمترین مقدار عددی (اختیاری)",
                    node.config.has("minimum_value") ? node.config.optString("minimum_value") : "");
            EditText maximumValue = addDecimalField(advanced, "بیشترین مقدار عددی (اختیاری)",
                    node.config.has("maximum_value") ? node.config.optString("maximum_value") : "");
            Spinner retention = retentionSpinner(node.config.optInt("ttl_seconds", 604800));
            advanced.addView(text("مدت نگهداری پاسخ", 11, colorMuted(), true));
            advanced.addView(retention, spinnerParams());

            org.json.JSONArray existingChoices = node.config.optJSONArray("choices");
            StringBuilder choiceText = new StringBuilder();
            if (existingChoices != null) {
                for (int i = 0; i < existingChoices.length(); i++) {
                    if (i > 0) choiceText.append(", ");
                    choiceText.append(existingChoices.optString(i));
                }
            }
            EditText choices = addField(advanced, "گزینه‌ها با ویرگول جدا شوند", choiceText.toString());
            EditText invalid = addField(advanced, "پیام خطای ورودی", node.config.optString("invalid_message"));
            addVariableInsertionRow(advanced, invalid);

            sendPrompt.setOnCheckedChangeListener((button, checked) -> {
                prompt.setEnabled(checked);
                prompt.setAlpha(checked ? 1f : 0.45f);
            });
            Runnable refreshInputFields = () -> {
                boolean numericMode = type.getSelectedItemPosition() == 1;
                typeLabel.setVisibility(View.VISIBLE);
                type.setVisibility(View.VISIBLE);
                setFieldVisibility(minimum, View.VISIBLE);
                setFieldVisibility(maximum, View.VISIBLE);
                setFieldVisibility(minimumValue, numericMode ? View.VISIBLE : View.GONE);
                setFieldVisibility(maximumValue, numericMode ? View.VISIBLE : View.GONE);
                setFieldVisibility(choices, type.getSelectedItemPosition() == 2
                        ? View.VISIBLE : View.GONE);
                prompt.setEnabled(sendPrompt.isChecked());
                prompt.setAlpha(prompt.isEnabled() ? 1f : 0.45f);
            };
            type.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                @Override public void onItemSelected(AdapterView<?> parentView, View view, int position, long id) {
                    refreshInputFields.run();
                }
                @Override public void onNothingSelected(AdapterView<?> parentView) { }
            });
            refreshInputFields.run();
            showFormDialog("ویرایش دریافت ورودی", fields, () -> {
                boolean numericMode = type.getSelectedItemPosition() == 1;
                int min = numericMode
                        ? node.config.optInt("min_length", 1)
                        : Integer.parseInt(minimum.getText().toString().trim());
                int max = numericMode
                        ? node.config.optInt("max_length", 500)
                        : Integer.parseInt(maximum.getText().toString().trim());
                int retentionSeconds = selectedRetentionSeconds(retention);
                updateConfig(node, () -> {
                    node.config.put("variable", variable.getText().toString().trim());
                    node.config.put("prompt", prompt.getText().toString().trim());
                    node.config.put("send_prompt", sendPrompt.isChecked());
                    node.config.put("input_source", "text");
                    node.config.put("input_type", numericMode ? "number"
                            : (type.getSelectedItemPosition() == 2 ? "choice" : "text"));
                    node.config.put("min_length", min);
                    node.config.put("max_length", max);
                    node.config.put("ttl_seconds", retentionSeconds);
                    node.config.put("invalid_message", invalid.getText().toString().trim());
                    node.config.remove("minimum_value");
                    node.config.remove("maximum_value");
                    if (numericMode) {
                        String lower = minimumValue.getText().toString().trim();
                        String upper = maximumValue.getText().toString().trim();
                        if (!lower.isEmpty()) node.config.put("minimum_value", Double.parseDouble(lower));
                        if (!upper.isEmpty()) node.config.put("maximum_value", Double.parseDouble(upper));
                    }
                    node.config.remove("choices");
                    if (type.getSelectedItemPosition() == 2) {
                        org.json.JSONArray options = new org.json.JSONArray();
                        for (String item : choices.getText().toString().split(",")) {
                            String option = item.trim();
                            if (!option.isEmpty()) options.put(option);
                        }
                        node.config.put("choices", options);
                    }
                });
            });
        } else if ("file.receive".equals(node.kind)) {
            EditText variable = addField(fields, "نام متغیر فایل", node.config.optString("variable"));
            Spinner scope = spinner(new String[] {"کاربر", "گفتگو", "کل ربات"});
            String[] scopeCodes = {"user", "conversation", "bot"};
            scope.setSelection(Math.max(0, indexOf(scopeCodes, node.config.optString("scope", "user"))));
            fields.addView(text("مالکیت فایل", 11, colorMuted(), true));
            fields.addView(scope, spinnerParams());
            Spinner size = spinner(new String[] {"۱ مگابایت", "۲ مگابایت", "۳ مگابایت"});
            int currentBytes = node.config.optInt("max_bytes", 1048576);
            size.setSelection(currentBytes <= 1048576 ? 0 : (currentBytes <= 2097152 ? 1 : 2));
            fields.addView(text("حداکثر اندازه", 11, colorMuted(), true));
            fields.addView(size, spinnerParams());
            showFormDialog("ویرایش دریافت فایل", fields, () -> updateConfig(node, () -> {
                node.config.put("variable", variable.getText().toString().trim());
                node.config.put("scope", scopeCodes[Math.max(0,
                        Math.min(scope.getSelectedItemPosition(), scopeCodes.length - 1))]);
                node.config.put("max_bytes", new int[] {1048576, 2097152, 3145728}[
                        Math.max(0, Math.min(size.getSelectedItemPosition(), 2))]);
            }));
        } else if ("file.project".equals(node.kind)) {
            List<String> assetIds = new ArrayList<>();
            List<String> fileNames = new ArrayList<>();
            int selectedFile = -1;
            for (int i = 0; i < graph.projectFiles.length(); i++) {
                JSONObject asset = graph.projectFiles.optJSONObject(i);
                if (asset == null) continue;
                assetIds.add(asset.optString("assetId"));
                fileNames.add(asset.optString("filename", "فایل"));
                if (assetIds.get(assetIds.size() - 1).equals(node.config.optString("asset_id")))
                    selectedFile = assetIds.size() - 1;
            }
            if (assetIds.isEmpty()) {
                toast("برای ویرایش این بلوک، ابتدا یک فایل به پروژه اضافه کن.");
                return;
            }
            Spinner file = spinner(fileNames.toArray(new String[0]));
            file.setSelection(Math.max(0, selectedFile));
            fields.addView(text("فایل همراه پروژه", 11, colorMuted(), true));
            fields.addView(file, spinnerParams());
            if (selectedFile < 0)
                fields.addView(text("فایل قبلی در پروژه پیدا نشد؛ یک فایل معتبر انتخاب کن.", 10, 0xFFFFB36D, false));
            EditText variable = addField(fields, "نام متغیر ارجاع فایل",
                    node.config.optString("variable", "project_file"));
            showFormDialog("ویرایش فایل پروژه", fields, () -> updateConfig(node, () -> {
                int selected = Math.max(0, Math.min(file.getSelectedItemPosition(), assetIds.size() - 1));
                node.config.put("asset_id", assetIds.get(selected));
                node.config.put("variable", variable.getText().toString().trim());
            }));
        } else if ("file.send".equals(node.kind)) {
            VariablePicker file = addVariablePicker(fields, "متغیر ارجاع فایل",
                    node.config.optString("file_variable", "user_avatar"));
            showFormDialog("ویرایش ارسال فایل", fields, () -> updateConfig(node, () -> {
                node.config.put("file_variable", selectedVariable(file));
            }));
        } else if ("file.inspect".equals(node.kind)) {
            VariablePicker file = addVariablePicker(fields, "متغیر حاوی فایل",
                    node.config.optString("file_variable", "user_avatar"));
            EditText result = addField(fields, "متغیر نتیجه اطلاعات فایل",
                    node.config.optString("result_variable", "file_info"));
            showFormDialog("ویرایش اطلاعات فایل", fields, () -> updateConfig(node, () -> {
                node.config.put("file_variable", selectedVariable(file));
                node.config.put("result_variable", result.getText().toString().trim());
            }));
        } else if ("file.exists".equals(node.kind) || "file.delete".equals(node.kind)) {
            VariablePicker file = addVariablePicker(fields, "متغیر حاوی فایل",
                    node.config.optString("file_variable", "user_avatar"));
            showFormDialog("ویرایش " + ("file.exists".equals(node.kind) ? "بررسی فایل" : "حذف فایل"),
                    fields, () -> updateConfig(node, () -> {
                        node.config.put("file_variable", selectedVariable(file));
                    }));
        } else if ("file.list".equals(node.kind)) {
            Spinner scope = spinner(new String[] {"کاربر", "گفتگو", "کل ربات"});
            String[] scopeCodes = {"user", "conversation", "bot"};
            scope.setSelection(Math.max(0, indexOf(scopeCodes,
                    node.config.optString("scope", "user"))));
            fields.addView(text("محدوده فهرست", 11, colorMuted(), true));
            fields.addView(scope, spinnerParams());
            EditText result = addField(fields, "متغیر فهرست فایل‌ها",
                    node.config.optString("result_variable", "my_files"));
            showFormDialog("ویرایش فهرست فایل‌ها", fields, () -> updateConfig(node, () -> {
                node.config.put("scope", scopeCodes[Math.max(0,
                        Math.min(scope.getSelectedItemPosition(), scopeCodes.length - 1))]);
                node.config.put("result_variable", result.getText().toString().trim());
            }));
        } else if ("support.ticket_create".equals(node.kind)) {
            VariablePicker subject = addVariablePicker(fields, "متغیر عنوان", node.config.optString("subject_variable"));
            VariablePicker description = addVariablePicker(fields, "متغیر شرح", node.config.optString("description_variable"));
            EditText fixed = addField(fields, "عنوان ثابت اختیاری", node.config.optString("subject"));
            EditText category = addField(fields, "دسته‌بندی", node.config.optString("category", "general"));
            showFormDialog("ویرایش ثبت درخواست", fields, () -> updateConfig(node, () -> {
                node.config.put("subject_variable", selectedVariable(subject));
                node.config.put("description_variable", selectedVariable(description));
                String fixedTitle = fixed.getText().toString().trim();
                if (fixedTitle.isEmpty()) node.config.remove("subject");
                else node.config.put("subject", fixedTitle);
                node.config.put("category", category.getText().toString().trim());
            }));
        } else if ("support.ticket_lookup".equals(node.kind)) {
            VariablePicker variable = addVariablePicker(
                    fields, "متغیر شناسه پیگیری", node.config.optString("ticket_id_variable"));
            showFormDialog("ویرایش پیگیری درخواست", fields, () -> updateConfig(node, () -> {
                node.config.put("ticket_id_variable", selectedVariable(variable));
            }));
        } else if ("support.ticket_update".equals(node.kind)) {
            VariablePicker variable = addVariablePicker(
                    fields, "متغیر شناسه درخواست", node.config.optString("ticket_id_variable"));
            Spinner statusChoice = spinner(new String[] {"باز", "در انتظار اپراتور", "در حال بررسی", "حل‌شده", "بسته"});
            String[] statuses = {"open", "waiting_operator", "in_progress", "resolved", "closed"};
            int selectedStatus = indexOf(statuses, node.config.optString("status", "open"));
            statusChoice.setSelection(Math.max(0, selectedStatus));
            fields.addView(text("وضعیت جدید", 11, colorMuted(), true));
            fields.addView(statusChoice, spinnerParams());
            showFormDialog("ویرایش تغییر وضعیت", fields, () -> updateConfig(node, () -> {
                node.config.put("ticket_id_variable", selectedVariable(variable));
                node.config.put("status", statuses[Math.max(0, statusChoice.getSelectedItemPosition())]);
            }));
        } else if ("support.handoff".equals(node.kind)) {
            EditText operator = addField(fields, "شناسه گفتگوی اپراتور", node.config.optString("operator_chat_id"));
            EditText operatorSender = addField(fields, "شناسه کاربری مجاز برای پاسخ‌گویی", node.config.optString("operator_sender_id"));
            showFormDialog("ویرایش ارجاع به اپراتور", fields, () -> updateConfig(node, () -> {
                node.config.put("operator_chat_id", operator.getText().toString().trim());
                node.config.put("operator_sender_id", operatorSender.getText().toString().trim());
            }));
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
        fields.setPadding(dp(14), dp(12), dp(14), dp(12));
        fields.setBackground(roundRect(colorSurface(), colorBorder(), 16));
        return fields;
    }

    private EditText addField(LinearLayout parent, String hint, String value) {
        LinearLayout field = new LinearLayout(this);
        field.setOrientation(LinearLayout.VERTICAL);
        TextView label = text(hint, 10, colorMuted(), true);
        label.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        label.setPadding(dp(2), 0, dp(2), dp(4));
        LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(-1, -2);
        field.addView(label, labelParams);

        EditText input = new EditText(this);
        input.setId(View.generateViewId());
        label.setLabelFor(input.getId());
        input.setContentDescription(hint);
        input.setText(value);
        input.setHint("مقدار را وارد کن");
        input.setSingleLine(true);
        input.setTextSize(14);
        input.setTypeface(techTypeface(Typeface.NORMAL));
        input.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG_RTL);
        input.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        input.setTextColor(colorText());
        input.setHintTextColor(colorMuted());
        input.setPadding(dp(12), dp(7), dp(12), dp(7));
        input.setBackground(gradientRect(colorCard(), colorSurface(), 12, colorBorder()));
        field.addView(input, new LinearLayout.LayoutParams(-1, dp(46)));

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(8);
        parent.addView(field, params);
        return input;
    }

    private void setFieldVisibility(EditText input, int visibility) {
        if (input == null) return;
        View wrapper = input.getParent() instanceof View ? (View) input.getParent() : input;
        wrapper.setVisibility(visibility);
    }

    private EditText addIntegerField(LinearLayout parent, String hint, String value) {
        EditText input = addField(parent, hint, value);
        input.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED);
        input.setTextDirection(View.TEXT_DIRECTION_LTR);
        input.setGravity(Gravity.LEFT | Gravity.CENTER_VERTICAL);
        return input;
    }

    private EditText addDecimalField(LinearLayout parent, String hint, String value) {
        EditText input = addField(parent, hint, value);
        input.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED
                | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
        input.setTextDirection(View.TEXT_DIRECTION_LTR);
        input.setGravity(Gravity.LEFT | Gravity.CENTER_VERTICAL);
        return input;
    }

    private LinearLayout addAdvancedSection(LinearLayout parent, String title, String description) {
        Button toggle = button(title + "  ▾", false);
        toggle.setTextSize(11);
        toggle.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
        LinearLayout.LayoutParams toggleParams = new LinearLayout.LayoutParams(-1, dp(42));
        toggleParams.topMargin = dp(4);
        toggleParams.bottomMargin = dp(6);
        parent.addView(toggle, toggleParams);

        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(11), dp(10), dp(11), dp(9));
        content.setBackground(roundRect(colorCard(), colorBorder(), 14));
        content.setVisibility(View.GONE);
        content.setTag(toggle);
        if (description != null && !description.trim().isEmpty()) {
            TextView note = text(description, 10, colorMuted(), false);
            note.setPadding(dp(2), 0, dp(2), dp(7));
            content.addView(note);
        }
        LinearLayout.LayoutParams contentParams = new LinearLayout.LayoutParams(-1, -2);
        contentParams.bottomMargin = dp(8);
        parent.addView(content, contentParams);
        toggle.setOnClickListener(v -> {
            boolean expanded = content.getVisibility() != View.VISIBLE;
            content.setVisibility(expanded ? View.VISIBLE : View.GONE);
            toggle.setText(title + (expanded ? "  ▴" : "  ▾"));
        });
        return content;
    }

    private void setAdvancedSectionVisible(LinearLayout content, boolean visible) {
        if (content == null) return;
        Object tag = content.getTag();
        if (tag instanceof View) ((View) tag).setVisibility(visible ? View.VISIBLE : View.GONE);
        if (!visible) content.setVisibility(View.GONE);
    }

    private EditText addMultilineField(LinearLayout parent, String hint, String value) {
        LinearLayout field = new LinearLayout(this);
        field.setOrientation(LinearLayout.VERTICAL);
        TextView label = text(hint, 10, colorMuted(), true);
        label.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        label.setPadding(dp(2), 0, dp(2), dp(4));
        field.addView(label, new LinearLayout.LayoutParams(-1, -2));

        EditText input = new EditText(this);
        input.setId(View.generateViewId());
        label.setLabelFor(input.getId());
        input.setContentDescription(hint);
        input.setText(value);
        input.setHint("متن را وارد کن");
        input.setSingleLine(false);
        input.setMinLines(3);
        input.setMaxLines(6);
        input.setTextSize(14);
        input.setTypeface(techTypeface(Typeface.NORMAL));
        input.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG_RTL);
        input.setGravity(Gravity.TOP | Gravity.RIGHT);
        input.setTextColor(colorText());
        input.setHintTextColor(colorMuted());
        input.setPadding(dp(12), dp(9), dp(12), dp(9));
        input.setBackground(gradientRect(colorCard(), colorSurface(), 12, colorBorder()));
        field.addView(input, new LinearLayout.LayoutParams(-1, dp(112)));

        LinearLayout.LayoutParams fieldParams = new LinearLayout.LayoutParams(-1, -2);
        fieldParams.bottomMargin = dp(9);
        parent.addView(field, fieldParams);
        return input;
    }

    private Spinner retentionSpinner(int currentSeconds) {
        Spinner control = spinner(RETENTION_LABELS);
        int selected = 2;
        for (int i = 0; i < RETENTION_SECONDS.length; i++) {
            if (RETENTION_SECONDS[i] == currentSeconds) { selected = i; break; }
        }
        control.setSelection(selected);
        return control;
    }

    private int selectedRetentionSeconds(Spinner control) {
        int index = Math.max(0, Math.min(control.getSelectedItemPosition(), RETENTION_SECONDS.length - 1));
        return RETENTION_SECONDS[index];
    }

    private void enableVariableAutocomplete(EditText target) {
        final boolean[] chooserOpen = {false};
        target.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                int cursor = target.getSelectionStart();
                if (chooserOpen[0] || count == 0 || cursor <= 0 || cursor > s.length()
                        || s.charAt(cursor - 1) != '{') return;
                chooserOpen[0] = true;
                target.post(() -> {
                    String[][] choices = availableVariableChoices();
                    AlertDialog chooser = new AlertDialog.Builder(MainActivity.this)
                            .setTitle("متغیر موردنظر را انتخاب کن")
                            .setItems(choices[1], (dialog, which) -> {
                                target.setSelection(Math.max(0, cursor - 1), cursor);
                                insertVariableToken(target, choices[0][which]);
                            })
                            .setNeutralButton("نام دلخواه", (dialog, which) -> {
                                target.setSelection(Math.max(0, cursor - 1), cursor);
                                promptCustomVariable(target);
                            })
                            .setNegativeButton("ادامه نوشتن", null)
                            .create();
                    chooser.setOnDismissListener(dialog -> chooserOpen[0] = false);
                    chooser.show();
                    if (chooser.getWindow() != null)
                        chooser.getWindow().setBackgroundDrawable(
                                gradientRect(colorSurface(), colorCard(), 18, colorBorder()));
                });
            }
            @Override public void afterTextChanged(android.text.Editable s) { }
        });
    }

    private Typeface techTypeface(int style) {
        if (bundledTypeface == null) {
            try {
                bundledTypeface = Typeface.createFromAsset(getAssets(), "fonts/Vazirmatn-Regular.ttf");
            } catch (RuntimeException ignored) {
                bundledTypeface = Typeface.create("sans-serif-condensed", Typeface.NORMAL);
            }
        }
        return Typeface.create(bundledTypeface, style);
    }

    private final class VisualSpinner extends Spinner {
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
                choice.setOnClickListener(v -> setSelection(position));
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
                this, android.R.layout.simple_spinner_item, options) {
            @Override public View getView(int position, View convertView, ViewGroup parent) {
                TextView view = (TextView) super.getView(position, convertView, parent);
                view.setTextColor(colorText());
                view.setTextSize(13);
                view.setTypeface(techTypeface(Typeface.BOLD));
                view.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
                view.setPadding(dp(12), 0, dp(12), 0);
                return view;
            }
            @Override public View getDropDownView(int position, View convertView, ViewGroup parent) {
                TextView view = (TextView) super.getDropDownView(position, convertView, parent);
                view.setTextColor(colorText());
                view.setTextSize(13);
                view.setTypeface(techTypeface(Typeface.BOLD));
                view.setBackground(gradientRect(colorCard(), colorSurface(), 10, colorBorder()));
                view.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
                view.setMinHeight(dp(46));
                view.setPadding(dp(14), dp(10), dp(14), dp(10));
                return view;
            }
        };
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        spinner.setAdapter(adapter);
        spinner.setBackground(roundRect(colorCard(), colorBorder(), 12));
        spinner.setPadding(dp(8), 0, dp(8), 0);
        spinner.setPopupBackgroundDrawable(roundRect(colorSurface(), colorBorder(), 14));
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
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(12), dp(8), dp(12), dp(8));

        TextView feedback = text("", 11, 0xFFFFB36D, true);
        feedback.setPadding(dp(11), dp(9), dp(11), dp(9));
        feedback.setBackground(roundRect(darkMode ? 0x332D2115 : 0xFFFFF3DF,
                darkMode ? 0xFF70502D : 0xFFEACB98, 11));
        feedback.setVisibility(View.GONE);
        LinearLayout.LayoutParams feedbackParams = new LinearLayout.LayoutParams(-1, -2);
        feedbackParams.bottomMargin = dp(8);
        content.addView(feedback, feedbackParams);
        content.addView(body, new LinearLayout.LayoutParams(-1, -2));

        ScrollView scroll = new ScrollView(this) {
            @Override protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
                int screenHeight = getResources().getDisplayMetrics().heightPixels;
                int maximum = Math.max(dp(240), screenHeight - dp(170));
                int requested = MeasureSpec.getSize(heightMeasureSpec);
                int mode = MeasureSpec.getMode(heightMeasureSpec);
                if (mode == MeasureSpec.UNSPECIFIED || requested > maximum)
                    heightMeasureSpec = MeasureSpec.makeMeasureSpec(maximum, MeasureSpec.AT_MOST);
                super.onMeasure(widthMeasureSpec, heightMeasureSpec);
            }
        };
        scroll.setFillViewport(false);
        scroll.setClipToPadding(false);
        scroll.setVerticalScrollBarEnabled(true);
        scroll.setNestedScrollingEnabled(true);
        scroll.addView(content);

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(title)
                .setView(scroll)
                .setNegativeButton("لغو", null)
                .setPositiveButton("ذخیره", null)
                .create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE)
                .setOnClickListener(v -> {
                    feedback.setVisibility(View.GONE);
                    try {
                        saver.save();
                        dialog.dismiss();
                    } catch (Exception error) {
                        String message = error.getMessage();
                        feedback.setText("ذخیره انجام نشد: "
                                + (message == null || message.trim().isEmpty()
                                ? "مقادیر فرم را بررسی کن." : message));
                        feedback.setVisibility(View.VISIBLE);
                        scroll.post(() -> scroll.smoothScrollTo(0, 0));
                    }
                }));
        dialog.show();
        if (dialog.getWindow() != null) {
            View dialogSurface = dialog.getWindow().getDecorView();
            dialogSurface.setAlpha(0f);
            dialogSurface.setTranslationY(dp(9));
            dialogSurface.animate().alpha(1f).translationY(0f).setDuration(190)
                    .setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
            dialog.getWindow().setBackgroundDrawable(gradientRect(colorSurface(), colorCard(), 22, colorBorder()));
            android.view.WindowManager.LayoutParams window = dialog.getWindow().getAttributes();
            window.width = Math.min(getResources().getDisplayMetrics().widthPixels - dp(28), dp(520));
            window.dimAmount = 0.78f;
            dialog.getWindow().setAttributes(window);
            dialog.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            dialog.getWindow().setSoftInputMode(
                    android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE
                            | android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN);
            dialog.getWindow().setElevation(dp(18));
        }
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(colorAccent());
        dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setTextColor(colorMuted());
    }

    private String captureGraphSnapshot() {
        try {
            return graph == null ? null : graph.toProjectJson().toString();
        } catch (Exception error) {
            return null;
        }
    }


    private void updateHistoryButtons() {
        if (undoButton != null) {
            undoButton.setEnabled(history.canUndo());
            undoButton.setAlpha(history.canUndo() ? 1f : 0.38f);
        }
        if (redoButton != null) {
            redoButton.setEnabled(history.canRedo());
            redoButton.setAlpha(history.canRedo() ? 1f : 0.38f);
        }
    }

    private void undoGraph() {
        String target = history.peekUndo();
        if (target == null) return;
        String current = captureGraphSnapshot();
        if (!restoreHistorySnapshot(target, "آخرین تغییر بازگردانده شد.")) return;
        history.completeUndo(current);
        updateHistoryButtons();
    }

    private void redoGraph() {
        String target = history.peekRedo();
        if (target == null) return;
        String current = captureGraphSnapshot();
        if (!restoreHistorySnapshot(target, "تغییر دوباره اعمال شد.")) return;
        history.completeRedo(current);
        updateHistoryButtons();
    }

    private boolean restoreHistorySnapshot(String snapshot, String message) {
        try {
            GraphDocument restored = GraphDocument.fromProjectJson(new JSONObject(snapshot));
            graph = restored;
            if (canvas != null) {
                canvas.setGraph(graph);
                canvas.setUnreachableNodeIds(graph.unreachableNodeIds());
                // Preserve the user's zoom and pan during normal Undo/Redo.
                // Refit only when the restored graph is completely outside the viewport.
                canvas.post(() -> canvas.ensureContentVisible());
            }
            saveAutosave(snapshot);
            if (status != null) {
                int detached = restored.unreachableNodeIds().size();
                status.setText(message + (detached > 0
                        ? " · هشدار: " + detached + " بلوک جدا" : ""));
            }
            return true;
        } catch (Exception error) {
            toast("بازگردانی تغییر انجام نشد: " + error.getMessage());
            return false;
        }
    }

    private String readAutosave() {
        File file = new File(getFilesDir(), "autosave.nexproj");
        if (!file.isFile()) return null;
        try (InputStream input = new java.io.FileInputStream(file)) {
            return new String(readLimited(input), StandardCharsets.UTF_8);
        } catch (Exception error) {
            return null;
        }
    }

    private void saveAutosave(String snapshot) {
        if (snapshot == null) return;
        File file = new File(getFilesDir(), "autosave.nexproj");
        File temporary = new File(getFilesDir(), "autosave.nexproj.tmp");
        File backup = new File(getFilesDir(), "autosave.nexproj.bak");
        try (OutputStream output = new FileOutputStream(temporary)) {
            output.write(snapshot.getBytes(StandardCharsets.UTF_8));
            output.flush();
        } catch (Exception error) {
            toast("ذخیره خودکار انجام نشد: " + error.getMessage());
            return;
        }
        if (backup.exists() && !backup.delete()) {
            temporary.delete();
            toast("پاک‌سازی نسخهٔ موقت ذخیره خودکار انجام نشد.");
            return;
        }
        boolean hadPrevious = file.exists();
        if (hadPrevious && !file.renameTo(backup)) {
            temporary.delete();
            toast("نسخهٔ قبلی ذخیره خودکار قابل محافظت نیست.");
            return;
        }
        if (!temporary.renameTo(file)) {
            temporary.delete();
            if (hadPrevious) backup.renameTo(file);
            toast("ثبت فایل ذخیره خودکار انجام نشد؛ نسخهٔ قبلی حفظ شد.");
            return;
        }
        if (backup.exists()) backup.delete();
    }

    private void refreshGraphDiagnostics() {
        if (graph == null) return;
        java.util.Set<String> unreachable = graph.unreachableNodeIds();
        if (canvas != null) canvas.setUnreachableNodeIds(unreachable);
        if (status != null && !unreachable.isEmpty()) {
            status.setText("⚠ " + unreachable.size()
                    + " بلوک از مسیر شروع جداست؛ این بلوک‌ها در خروجی اجرایی وارد نمی‌شوند.");
        }
    }

    private void changedPreservingCanvasSelection(String message) {
        List<String> selectedIds = canvas == null
                ? new ArrayList<>() : canvas.getSelectedNodeIds();
        if (selectedIds.isEmpty() && canvas != null && canvas.getSelected() != null)
            selectedIds.add(canvas.getSelected().id);

        String current = captureGraphSnapshot();
        if (current != null) {
            history.record(current);
            saveAutosave(current);
        }
        updateHistoryButtons();
        if (canvas != null) {
            canvas.setUnreachableNodeIds(graph.unreachableNodeIds());
            canvas.setSelectedNodeIds(selectedIds);
            canvas.invalidate();
        }
        if (status != null) {
            status.animate().cancel();
            status.setAlpha(0.62f);
            int detached = graph.unreachableNodeIds().size();
            status.setText(message + (detached > 0
                    ? " · هشدار: " + detached + " بلوک جدا" : ""));
            status.animate().alpha(1f).setDuration(180)
                    .setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
        }
    }

    private void changed(String message) {
        String current = captureGraphSnapshot();
        if (current != null) {
            history.record(current);
            saveAutosave(current);
        }
        updateHistoryButtons();
        if (canvas != null) {
            canvas.setUnreachableNodeIds(graph.unreachableNodeIds());
            canvas.clearSelection();
            canvas.invalidate();
        }
        if (status != null) {
            status.animate().cancel();
            status.setAlpha(0.62f);
            int detached = graph.unreachableNodeIds().size();
            status.setText(message + (detached > 0
                    ? " · هشدار: " + detached + " بلوک جدا" : ""));
            status.animate().alpha(1f).setDuration(180)
                    .setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
        }
    }

    private void addTemplateCustomization() {
        GraphDocument.Node existing = null;
        for (GraphDocument.Node node : graph.nodes) {
            if ("template.customization".equals(node.kind)) {
                existing = node;
                break;
            }
        }
        if (existing != null) {
            openTemplateCustomization(existing);
            return;
        }
        try {
            JSONObject inner = TemplateCustomizationActivity.createDefaultGraphJson();
            GraphDocument.Node container = graph.addTemplateCustomizationNode(inner);
            GraphValidator.validate(graph);
            changed("محفظهٔ شخصی‌سازی اضافه شد؛ برای ساخت فرم و منطق آن، ویرایشگر داخلی را باز کن.");
            if (canvas != null) {
                canvas.focusNode(container.id);
                showNodeMenu(container);
            }
        } catch (Exception error) {
            toast("ساخت محفظهٔ شخصی‌سازی انجام نشد: " + error.getMessage());
        }
    }

    private JSONObject migrateLegacyCustomization(GraphDocument.Node container) throws Exception {
        JSONObject legacy = container.config.optJSONObject("schema");
        GraphDocument nested = new GraphDocument();
        if (legacy != null) {
            org.json.JSONArray fields = legacy.optJSONArray("fields");
            if (fields != null) {
                for (int i = 0; i < fields.length(); i++) {
                    JSONObject field = fields.optJSONObject(i);
                    if (field == null) continue;
                    nested.addAction("template.form_field", new JSONObject(field.toString()));

                    String key = field.optString("key", "").trim();
                    if (!key.matches("[a-z][a-z0-9_]{0,47}")) continue;
                    JSONObject output = new JSONObject();
                    output.put("key", key);
                    output.put("value", "{{form." + key + "}}");
                    nested.addAction("template.output", output);
                }
            }
        }
        JSONObject document = nested.toProjectJson();
        document.put("customizationTitle",
                legacy == null ? "تنظیمات ربات" : legacy.optString("title", "تنظیمات ربات"));
        document.put("customizationDescription",
                legacy == null ? "" : legacy.optString("description", ""));
        return document;
    }

    private void openTemplateCustomization(GraphDocument.Node container) {
        if (container == null || !"template.customization".equals(container.kind)) return;
        try {
            JSONObject inner = container.config.optJSONObject("graph");
            if (inner == null) {
                // Upgrade the original flat form manifest without losing existing owner fields.
                inner = migrateLegacyCustomization(container);
            }
            templateContainerToEdit = container.id;
            Intent intent = new Intent(this, TemplateCustomizationActivity.class);
            intent.putExtra(TemplateCustomizationActivity.EXTRA_GRAPH_JSON, inner.toString());
            startActivityForResult(intent, EDIT_TEMPLATE_CUSTOMIZATION);
        } catch (Exception error) {
            templateContainerToEdit = "";
            toast("باز کردن ویرایشگر داخلی انجام نشد: " + error.getMessage());
        }
    }

    private void createSupportBlueprint() {
        try {
            graph = GraphDocument.createSupportBlueprint();
            SharedPreferences supportPrefs = getSharedPreferences(PREFS, MODE_PRIVATE);
            String operatorChatId = supportPrefs.getString(OPERATOR_CHAT, "");
            String operatorSenderId = supportPrefs.getString(OPERATOR_SENDER, "");
            for (GraphDocument.Node node : graph.nodes) {
                if (!"support.handoff".equals(node.kind)) continue;
                node.config.put("operator_chat_id", operatorChatId);
                node.config.put("operator_sender_id", operatorSenderId);
            }
            GraphValidator.validate(graph);
            buildScreen();
            supportProjectUri = null;
            Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("application/json");
            intent.putExtra(Intent.EXTRA_TITLE, "NEXORA-Support.nexproj");
            startActivityForResult(intent, SAVE_SUPPORT_PROJECT);
        } catch (Exception error) {
            toast("ساخت قالب پشتیبانی انجام نشد: " + error.getMessage());
        }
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

    private void openTestLab() {
        File snapshotFile = null;
        try {
            GraphValidator.validate(graph);
            snapshotFile = File.createTempFile("nexora-preview-", ".nxb", getCacheDir());
            try (OutputStream output = new FileOutputStream(snapshotFile)) {
                NxbCompiler.write(graph, output);
            }

            Intent intent = new Intent(this, TestLabActivity.class);
            intent.putExtra(TestLabActivity.EXTRA_NXB_PATH, snapshotFile.getAbsolutePath());
            startActivityForResult(intent, OPEN_TEST_LAB);
        } catch (Exception error) {
            if (snapshotFile != null) {
                //noinspection ResultOfMethodCallIgnored
                snapshotFile.delete();
            }
            toast("بازکردن آزمایش محلی انجام نشد: " + error.getMessage());
        }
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
        if (requestCode == EDIT_TEMPLATE_CUSTOMIZATION) {
            if (resultCode != RESULT_OK || data == null) return;
            String json = data.getStringExtra(TemplateCustomizationActivity.EXTRA_RESULT_GRAPH_JSON);
            GraphDocument.Node container = graph.findNode(templateContainerToEdit);
            if (json == null || container == null) {
                toast("گراف شخصی‌سازی یا محفظهٔ والد پیدا نشد.");
                return;
            }
            try {
                JSONObject nested = new JSONObject(json);
                container.config.put("graph", nested);
                container.config.remove("schema");
                GraphValidator.validate(graph);
                changed("گراف داخلی شخصی‌سازی ذخیره شد.");
                if (canvas != null) canvas.focusNode(container.id);
            } catch (Exception error) {
                toast("ذخیرهٔ محفظه انجام نشد: " + error.getMessage());
            }
            templateContainerToEdit = "";
            return;
        }
        if (resultCode != RESULT_OK || data == null) return;
        if (requestCode == OPEN_TEST_LAB) {
            String nodeId = data.getStringExtra(TestLabActivity.EXTRA_TRACE_NODE_ID);
            if (nodeId != null && canvas != null) {
                canvas.focusNode(nodeId);
                status.setText("بلوک مربوط به مرحلهٔ انتخاب‌شده در Trace مشخص شد.");
            }
            return;
        }
        if (requestCode == IMPORT_PROJECT_FILES) {
            int imported = 0;
            ClipData clip = data.getClipData();
            if (clip != null) {
                for (int i = 0; i < clip.getItemCount(); i++) {
                    Uri selected = clip.getItemAt(i).getUri();
                    if (selected != null) {
                        importProjectFile(selected);
                        imported++;
                    }
                }
            } else if (data.getData() != null) {
                importProjectFile(data.getData());
                imported++;
            }
            if (imported == 0) toast("فایلی انتخاب نشد.");
            return;
        }
        Uri uri = data.getData();
        if (uri == null) return;

        if (requestCode == SAVE_SUPPORT_PROJECT) {
            supportProjectUri = uri;
            try (OutputStream output = getContentResolver().openOutputStream(uri)) {
                if (output == null) throw new IllegalStateException("امکان نوشتن فایل پروژه وجود ندارد.");
                String json = graph.toProjectJson().toString(2);
                output.write(json.getBytes(StandardCharsets.UTF_8));
            } catch (Exception error) {
                toast("ذخیره پروژه پشتیبانی انجام نشد: " + error.getMessage());
                return;
            }
            Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("application/vnd.nexora.package");
            intent.putExtra(Intent.EXTRA_TITLE, "NEXORA-Support.nxb");
            startActivityForResult(intent, CREATE_SUPPORT_PACKAGE);
            return;
        } else if (requestCode == CREATE_SUPPORT_PACKAGE) {
            if (supportProjectUri == null) {
                toast("فایل پروژه ذخیره‌شده پیدا نشد.");
                return;
            }
            try (InputStream input = getContentResolver().openInputStream(supportProjectUri);
                 OutputStream output = getContentResolver().openOutputStream(uri)) {
                if (input == null || output == null)
                    throw new IllegalStateException("خواندن پروژه یا نوشتن بسته ممکن نیست.");
                JSONObject savedDocument = new JSONObject(
                        new String(readLimited(input), StandardCharsets.UTF_8));
                GraphDocument savedGraph = GraphDocument.fromProjectJson(savedDocument);
                GraphValidator.validate(savedGraph);
                graph = savedGraph;
                buildScreen();
                NxbCompiler.write(savedGraph, output);
                toast("هر دو فایل از یک پروژه ذخیره‌شده ساخته شدند: NEXORA-Support.nexproj و NEXORA-Support.nxb");
                supportProjectUri = null;
            } catch (Exception error) {
                toast("ساخت بسته از پروژه ذخیره‌شده انجام نشد: " + error.getMessage());
            }
            return;
        } else if (requestCode == CREATE_PACKAGE) {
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
                String json = graph.toProjectJson().toString(2);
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
            case "message.send_keypad": return "نمایش صفحه‌کلید";
            case "message.remove_keypad": return "حذف صفحه‌کلید";
            case "support.ticket_create": return "ثبت درخواست";
            case "support.ticket_lookup": return "پیگیری درخواست";
            case "support.ticket_update": return "تغییر وضعیت درخواست";
            case "support.handoff": return "ارسال به گفت‌وگوی پشتیبانی";
            case "input.capture": return "دریافت پاسخ کاربر";
            case "flow.repeat": return "تکرار محدود";
            case "flow.while": return "حلقه شرطی";
            case "flow.once": return "اجرای یک‌باره";
            case "file.receive": return "دریافت فایل";
            case "file.project": return "انتخاب فایل پروژه";
            case "file.send": return "ارسال فایل";
            case "file.inspect": return "اطلاعات فایل";
            case "file.exists": return "بررسی فایل";
            case "file.delete": return "حذف فایل";
            case "file.list": return "فهرست فایل‌ها";
            case "logic.condition": return "بررسی شرط";
            case "message.send_text": return "ارسال پیام";
            case "data.set_variable": return "تنظیم متغیر";
            case "data.modify_variable": return "عملیات متغیر";
            case "data.set_conversation": return "ذخیره در حافظه";
            case "data.delete_conversation": return "حذف از حافظه";
            case "data.record": return "بلوک قدیمی";
            case "data.store": return "مخزن داده";
            case "time.now": return "تاریخ و زمان فعلی";
            case "time.format": return "قالب‌بندی تاریخ و زمان";
            case "time.diff": return "اختلاف زمانی";
            case "value.generate": return "تولید شناسه یا مقدار";
            case "flow.delay": return "مکث کوتاه";
            case "trigger.message": return "شروع ربات";
            case "template.customization": return "محفظهٔ شخصی‌سازی";
            case "template.form_field": return "فیلد فرم";
            case "template.output": return "خروجی شخصی‌سازی";
            default: return "پایان مسیر";
        }
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setTypeface(techTypeface(bold ? Typeface.BOLD : Typeface.NORMAL));
        view.setLetterSpacing(0.012f);
        return view;
    }
    private Button button(String value, boolean primary) {
        Button button = new Button(this);
        button.setText(value);
        button.setTextSize(12);
        button.setTypeface(techTypeface(Typeface.BOLD));
        button.setAllCaps(false);
        button.setMinHeight(dp(42));
        button.setPadding(dp(13), dp(5), dp(13), dp(5));
        button.setLetterSpacing(0.005f);
        button.setTextColor(primary ? 0xFF06131D : colorText());
        GradientDrawable surface = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                primary ? new int[] {0xFF83EAF8, 0xFF43BEDF}
                        : new int[] {colorButton(), colorSurface()});
        surface.setCornerRadius(dp(13));
        surface.setStroke(dp(primary ? 1.4f : 1f),
                primary ? 0xFF91F0FC : colorBorder());
        button.setBackground(surface);
        button.setElevation(dp(primary ? 2 : 0));
        button.setStateListAnimator(null);
        button.setOnTouchListener((view, event) -> {
            int action = event.getActionMasked();
            if (action == android.view.MotionEvent.ACTION_DOWN) {
                view.animate().scaleX(0.975f).scaleY(0.975f).alpha(0.88f).setDuration(75).start();
            } else if (action == android.view.MotionEvent.ACTION_UP
                    || action == android.view.MotionEvent.ACTION_CANCEL) {
                view.animate().scaleX(1f).scaleY(1f).alpha(1f).setDuration(130).start();
            }
            return false;
        });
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

    private GradientDrawable gradientRect(int top, int bottom, int radius, int stroke) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR, new int[] {top, bottom});
        shape.setCornerRadius(dp(radius));
        if (stroke != 0) shape.setStroke(dp(1), stroke);
        return shape;
    }

    private int shadeColor(int color, float factor) {
        int a = (color >>> 24) & 255;
        int r = Math.min(255, Math.round(((color >>> 16) & 255) * factor));
        int g = Math.min(255, Math.round(((color >>> 8) & 255) * factor));
        int b = Math.min(255, Math.round((color & 255) * factor));
        return (a << 24) | (r << 16) | (g << 8) | b;
    }
    private int colorBackground() { return darkMode ? 0xFF080D17 : 0xFFF2F6FB; }
    private int colorSurface() { return darkMode ? 0xFF0D1726 : 0xFFFFFFFF; }
    private int colorCard() { return darkMode ? 0xFF121F30 : 0xFFF9FBFE; }
    private int colorButton() { return darkMode ? 0xFF17283C : 0xFFEAF2FA; }
    private int colorBorder() { return darkMode ? 0xFF263F56 : 0xFFD7E2ED; }
    private int colorText() { return darkMode ? 0xFFEEF7FF : 0xFF17283B; }
    private int colorMuted() { return darkMode ? 0xFF91A9BD : 0xFF657D91; }
    private int colorAccent() { return darkMode ? 0xFF6ADCF2 : 0xFF167FA5; }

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
