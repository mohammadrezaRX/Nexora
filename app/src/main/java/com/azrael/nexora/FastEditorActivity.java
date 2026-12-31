package com.azrael.nexora;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

public final class FastEditorActivity extends Activity {
    private static final int SAVE_PROJECT = 6201;
    private static final int OPEN_TEST_LAB = 6202;
    private static final int OPEN_PROJECT = 6203;
    private static final int MAX_PROJECT_BYTES = 2 * 1024 * 1024;
    private static final int BG = 0xFF080D17;
    private static final int SURFACE = 0xFF101A29;
    private static final int CARD = 0xFF142235;
    private static final int BORDER = 0xFF263F56;
    private static final int TEXT = 0xFFEEF7FF;
    private static final int MUTED = 0xFF91A9BD;
    private static final int CYAN = 0xFF69D8EF;
    private static final int AMBER = 0xFFFFC45C;
    private static final int RED = 0xFFFF7B85;

    private static final class ButtonDraft {
        String label = "";
        String response = "";
    }

    private final List<ButtonDraft> buttons = new ArrayList<>();
    private EditText projectNameField;
    private EditText welcomeField;
    private EditText fallbackField;
    private LinearLayout buttonContainer;
    private TextView buttonCount;
    private ScrollView scroll;
    private String pendingProjectJson = "";

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);

        String projectName = state == null ? "ربات سریع من" : state.getString("project_name", "ربات سریع من");
        String welcome = state == null ? "سلام! برای ادامه یکی از گزینه‌ها را انتخاب کن." : state.getString("welcome", "");
        String fallback = state == null ? "متوجه پیام نشدم. لطفاً یکی از دکمه‌های منو را انتخاب کن." : state.getString("fallback", "");
        ArrayList<String> labels = state == null ? null : state.getStringArrayList("button_labels");
        ArrayList<String> replies = state == null ? null : state.getStringArrayList("button_replies");

        if (labels != null && !labels.isEmpty()) {
            for (int i = 0; i < labels.size(); i++) {
                ButtonDraft draft = new ButtonDraft();
                draft.label = labels.get(i);
                draft.response = replies != null && i < replies.size() ? replies.get(i) : "";
                buttons.add(draft);
            }
        } else {
            buttons.add(new ButtonDraft());
        }
        buildScreen(projectName, welcome, fallback);
    }

    @Override protected void onSaveInstanceState(Bundle outState) {
        outState.putString("project_name", value(projectNameField));
        outState.putString("welcome", value(welcomeField));
        outState.putString("fallback", value(fallbackField));
        ArrayList<String> labels = new ArrayList<>();
        ArrayList<String> replies = new ArrayList<>();
        for (ButtonDraft draft : buttons) {
            labels.add(draft.label);
            replies.add(draft.response);
        }
        outState.putStringArrayList("button_labels", labels);
        outState.putStringArrayList("button_replies", replies);
        super.onSaveInstanceState(outState);
    }

    private void buildScreen(String projectName, String welcome, String fallback) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackground(NexoraVisuals.backdrop(this, AMBER));
        root.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);

        LinearLayout header = new LinearLayout(this);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(16), dp(8), dp(16), dp(8));
        header.setBackground(NexoraVisuals.header(this, AMBER));
        TextView title = text("ساخت سریع ربات", 16, TEXT, true);
        title.setLetterSpacing(0.08f);
        header.addView(title, new LinearLayout.LayoutParams(0, dp(48), 1f));
        Button close = smallButton("بازگشت", false);
        close.setOnClickListener(v -> finish());
        header.addView(close);
        root.addView(header);

        scroll = new ScrollView(this);
        scroll.setFillViewport(false);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));

        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(18), dp(16), dp(22));
        scroll.addView(content);

        content.addView(text("رباتت را سریع بساز", 23, TEXT, true));
        TextView description = text("پیام شروع را بنویس، گزینه‌ها را اضافه کن و پاسخ هر گزینه را مشخص کن. بقیهٔ کارها خودکار انجام می‌شود.", 12, MUTED, false);
        description.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams descriptionParams = new LinearLayout.LayoutParams(-1, -2);
        descriptionParams.topMargin = dp(7);
        descriptionParams.bottomMargin = dp(18);
        content.addView(description, descriptionParams);

        content.addView(sectionTitle("نام ربات"));
        projectNameField = input("مثلاً ربات فروشگاه", projectName, false);
        projectNameField.setFilters(new InputFilter[] { new InputFilter.LengthFilter(64) });
        addGap(content, 7);
        content.addView(projectNameField);

        addSectionGap(content);
        content.addView(sectionTitle("پیام شروع"));
        addGap(content, 4);
        content.addView(text("اولین پیامی که همراه گزینه‌های منو برای کاربر فرستاده می‌شود.", 11, MUTED, false));
        addGap(content, 7);
        welcomeField = input("متن معرفی و راهنمای انتخاب دکمه", welcome, true);
        welcomeField.setMinLines(3);
        welcomeField.setMaxLines(5);
        content.addView(welcomeField);

        addSectionGap(content);
        LinearLayout buttonHeader = new LinearLayout(this);
        buttonHeader.setGravity(Gravity.CENTER_VERTICAL);
        buttonHeader.addView(sectionTitle("گزینه‌های منو"), new LinearLayout.LayoutParams(0, -2, 1f));
        buttonCount = text("", 11, MUTED, true);
        buttonHeader.addView(buttonCount);
        content.addView(buttonHeader);

        TextView buttonsHint = text("هر گزینه‌ای که کاربر انتخاب کند، پاسخ مخصوص خودش را می‌فرستد.", 11, MUTED, false);
        buttonsHint.setLineSpacing(dp(2), 1f);
        addGap(content, 5);
        content.addView(buttonsHint);

        buttonContainer = new LinearLayout(this);
        buttonContainer.setOrientation(LinearLayout.VERTICAL);
        addGap(content, 8);
        content.addView(buttonContainer);
        renderButtonCards();

        Button add = smallButton("＋ افزودن گزینه", false);
        add.setOnClickListener(v -> addButton());
        LinearLayout.LayoutParams addParams = new LinearLayout.LayoutParams(-1, dp(46));
        addParams.topMargin = dp(10);
        content.addView(add, addParams);

        addSectionGap(content);
        content.addView(sectionTitle("پاسخ به پیام‌های دیگر"));
        TextView fallbackHint = text("اگر کاربر به‌جای انتخاب گزینه، پیام دیگری بفرستد، این پاسخ نمایش داده می‌شود.", 11, MUTED, false);
        fallbackHint.setLineSpacing(dp(2), 1f);
        addGap(content, 5);
        content.addView(fallbackHint);
        addGap(content, 7);
        fallbackField = input("متن پاسخ برای پیام‌های دیگر", fallback, true);
        fallbackField.setMinLines(3);
        fallbackField.setMaxLines(5);
        content.addView(fallbackField);

        LinearLayout footer = new LinearLayout(this);
        footer.setOrientation(LinearLayout.VERTICAL);
        footer.setPadding(dp(12), dp(9), dp(12), dp(9));
        footer.setBackground(NexoraVisuals.header(this, AMBER));

        Button test = smallButton("▶  آزمایش ربات", true);
        test.setOnClickListener(v -> openTestLab());
        footer.addView(test, new LinearLayout.LayoutParams(-1, dp(46)));

        LinearLayout actions = new LinearLayout(this);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams actionsParams = new LinearLayout.LayoutParams(-1, dp(46));
        actionsParams.topMargin = dp(7);
        footer.addView(actions, actionsParams);

        Button open = smallButton("بازکردن", false);
        open.setOnClickListener(v -> openProject());
        actions.addView(open, new LinearLayout.LayoutParams(0, dp(46), 1f));

        Button save = smallButton("ذخیره", false);
        save.setOnClickListener(v -> saveProject());
        LinearLayout.LayoutParams saveParams = new LinearLayout.LayoutParams(0, dp(46), 1f);
        saveParams.setMargins(dp(6), 0, dp(6), 0);
        actions.addView(save, saveParams);

        Button professional = smallButton("حرفه‌ای  ›", false);
        professional.setOnClickListener(v -> openProfessional());
        actions.addView(professional, new LinearLayout.LayoutParams(0, dp(46), 1f));

        root.addView(footer);

        setContentView(root);
        NexoraMotion.revealChildren(root);
    }

    private void renderButtonCards() {
        if (buttonContainer == null) return;
        buttonContainer.removeAllViews();
        for (int i = 0; i < buttons.size(); i++) {
            final int index = i;
            ButtonDraft draft = buttons.get(i);
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setPadding(dp(12), dp(11), dp(12), dp(12));
            card.setBackground(NexoraVisuals.card(this, CARD, AMBER, 14));
            card.setElevation(dp(3));

            LinearLayout header = new LinearLayout(this);
            header.setGravity(Gravity.CENTER_VERTICAL);
            header.addView(text("گزینه " + (i + 1), 13, AMBER, true),
                    new LinearLayout.LayoutParams(0, dp(34), 1f));
            Button remove = smallButton("حذف", false);
            remove.setTextColor(RED);
            remove.setEnabled(buttons.size() > 1);
            remove.setAlpha(buttons.size() > 1 ? 1f : 0.45f);
            remove.setOnClickListener(v -> removeButton(index));
            header.addView(remove);
            card.addView(header);

            addGap(card, 4);
            card.addView(text("عنوان گزینه", 11, MUTED, true));
            EditText label = input("مثلاً مشاهده محصولات", draft.label, false);
            label.setFilters(new InputFilter[] { new InputFilter.LengthFilter(64) });
            LinearLayout.LayoutParams fieldParams = new LinearLayout.LayoutParams(-1, dp(48));
            fieldParams.topMargin = dp(5);
            card.addView(label, fieldParams);
            label.addTextChangedListener(watcher(value -> draft.label = value));

            TextView responseTitle = text("پاسخ این گزینه", 11, MUTED, true);
            LinearLayout.LayoutParams responseTitleParams = new LinearLayout.LayoutParams(-1, -2);
            responseTitleParams.topMargin = dp(11);
            card.addView(responseTitle, responseTitleParams);
            EditText response = input("پیامی که بعد از انتخاب این دکمه ارسال می‌شود", draft.response, true);
            response.setMinLines(2);
            response.setMaxLines(4);
            response.setFilters(new InputFilter[] { new InputFilter.LengthFilter(4096) });
            LinearLayout.LayoutParams responseParams = new LinearLayout.LayoutParams(-1, -2);
            responseParams.topMargin = dp(5);
            card.addView(response, responseParams);
            response.addTextChangedListener(watcher(value -> draft.response = value));

            LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(-1, -2);
            if (i > 0) cardParams.topMargin = dp(9);
            buttonContainer.addView(card, cardParams);
            NexoraMotion.animateIn(card);
        }
        if (buttonCount != null) buttonCount.setText(buttons.size() + " / ۲۰");
    }

    private interface TextUpdate { void update(String value); }

    private TextWatcher watcher(TextUpdate update) {
        return new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                update.update(s == null ? "" : s.toString());
            }
            @Override public void afterTextChanged(Editable s) { }
        };
    }

    private void addButton() {
        if (buttons.size() >= 20) {
            toast("حداکثر ۲۰ دکمه در این نسخه مجاز است.");
            return;
        }
        buttons.add(new ButtonDraft());
        renderButtonCards();
        scroll.post(() -> scroll.smoothScrollTo(0, buttonContainer.getBottom()));
    }

    private void removeButton(int index) {
        if (buttons.size() <= 1) {
            toast("حداقل یک دکمه باید باقی بماند.");
            return;
        }
        if (index < 0 || index >= buttons.size()) return;
        buttons.remove(index);
        renderButtonCards();
    }

    private void openTestLab() {
        File snapshotFile = null;
        try {
            FastProject project = buildFastProject();
            snapshotFile = File.createTempFile("nexora-preview-", ".nxb", getCacheDir());
            try (OutputStream output = new FileOutputStream(snapshotFile)) {
                FastProjectCompiler.writeNxb(project, output);
            }

            Intent intent = new Intent(this, TestLabActivity.class);
            intent.putExtra(TestLabActivity.EXTRA_NXB_PATH, snapshotFile.getAbsolutePath());
            intent.putExtra(TestLabActivity.EXTRA_FAST_MODE, true);
            startActivityForResult(intent, OPEN_TEST_LAB);
        } catch (Exception error) {
            if (snapshotFile != null) {
                //noinspection ResultOfMethodCallIgnored
                snapshotFile.delete();
            }
            toast("آماده‌سازی آزمایش انجام نشد: " + error.getMessage());
        }
    }

    private void openProject() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("application/json");
        startActivityForResult(intent, OPEN_PROJECT);
    }

    private void saveProject() {
        try {
            JSONObject project = buildProjectJson();
            pendingProjectJson = project.toString(2);
            Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            intent.setType("application/json");
            intent.putExtra(Intent.EXTRA_TITLE, safeFileName(value(projectNameField)) + ".nexproj");
            startActivityForResult(intent, SAVE_PROJECT);
        } catch (Exception error) {
            toast(error.getMessage());
        }
    }

    private void openProfessional() {
        try {
            JSONObject project = buildProjectJson();
            Intent intent = new Intent(this, MainActivity.class);
            intent.putExtra(MainActivity.EXTRA_PROJECT_JSON, project.toString());
            intent.putExtra(MainActivity.EXTRA_PROJECT_NAME, value(projectNameField).trim());
            startActivity(intent);
            finish();
        } catch (Exception error) {
            toast(error.getMessage());
        }
    }

    private FastProject buildFastProject() {
        List<FastProject.ButtonReply> items = new ArrayList<>();
        for (ButtonDraft draft : buttons) {
            items.add(new FastProject.ButtonReply(draft.label, draft.response));
        }
        return new FastProject(value(projectNameField), value(welcomeField),
                value(fallbackField), items);
    }

    private JSONObject buildProjectJson() throws Exception {
        return FastProjectCompiler.toProjectJson(buildFastProject());
    }

    private void applyProject(FastProject project) {
        projectNameField.setText(project.projectName);
        welcomeField.setText(project.welcomeText);
        fallbackField.setText(project.fallbackText);
        buttons.clear();
        for (FastProject.ButtonReply item : project.buttons) {
            ButtonDraft draft = new ButtonDraft();
            draft.label = item.label;
            draft.response = item.response;
            buttons.add(draft);
        }
        renderButtonCards();
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();

        if (requestCode == OPEN_PROJECT) {
            try (InputStream input = getContentResolver().openInputStream(uri)) {
                if (input == null) throw new IllegalStateException("خواندن فایل پروژه ممکن نیست.");
                byte[] bytes = readLimited(input, MAX_PROJECT_BYTES);
                JSONObject root = new JSONObject(new String(bytes, StandardCharsets.UTF_8));
                FastProject project = FastProjectCompiler.fromProjectJson(root);
                applyProject(project);
                toast("پروژهٔ Fast باز شد.");
            } catch (Exception error) {
                toast("بازکردن پروژه انجام نشد: " + error.getMessage());
            }
            return;
        }

        if (requestCode != SAVE_PROJECT) return;
        try (OutputStream output = getContentResolver().openOutputStream(uri)) {
            if (output == null) throw new IllegalStateException("امکان نوشتن فایل پروژه وجود ندارد.");
            output.write(pendingProjectJson.getBytes(StandardCharsets.UTF_8));
            output.flush();
            toast("پروژه ذخیره شد.");
        } catch (Exception error) {
            toast("ذخیره پروژه انجام نشد: " + error.getMessage());
        } finally {
            pendingProjectJson = "";
        }
    }

    private byte[] readLimited(InputStream input, int maximum) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int total = 0;
        int count;
        while ((count = input.read(buffer)) != -1) {
            total += count;
            if (total > maximum) throw new IllegalArgumentException("حجم پروژه از حد مجاز بیشتر است.");
            bytes.write(buffer, 0, count);
        }
        return bytes.toByteArray();
    }

    private String safeFileName(String raw) {
        String value = raw == null ? "" : raw.trim();
        StringBuilder safe = new StringBuilder();
        for (int i = 0; i < value.length() && safe.length() < 64; i++) {
            char ch = value.charAt(i);
            safe.append("/\\:*?\"<>|".indexOf(ch) >= 0 ? '_' : ch);
        }
        String result = safe.toString().trim();
        return result.isEmpty() ? "Nexora-Fast-Project" : result;
    }

    private EditText input(String hint, String value, boolean multiline) {
        EditText edit = new EditText(this);
        edit.setText(value == null ? "" : value);
        edit.setHint(hint);
        edit.setHintTextColor(0xFF71879A);
        edit.setTextColor(TEXT);
        edit.setTextSize(13);
        edit.setPadding(dp(12), dp(9), dp(12), dp(9));
        edit.setBackground(NexoraVisuals.field(this, SURFACE, AMBER, 11));
        edit.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        edit.setGravity(Gravity.RIGHT | (multiline ? Gravity.TOP : Gravity.CENTER_VERTICAL));
        if (multiline) {
            edit.setSingleLine(false);
            edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE
                    | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        } else {
            edit.setSingleLine(true);
            edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        }
        return edit;
    }

    private Button smallButton(String label, boolean primary) {
        Button button = new Button(this);
        button.setText(label);
        button.setTextSize(12);
        button.setAllCaps(false);
        button.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        button.setTextColor(primary ? 0xFF241A08 : TEXT);
        button.setBackground(primary ? NexoraVisuals.actionButton(this, AMBER)
                : NexoraVisuals.secondaryButton(this, 0xFF1D3449, AMBER));
        button.setElevation(dp(primary ? 3 : 1));
        button.setMinHeight(dp(42));
        button.setPadding(dp(9), 0, dp(9), 0);
        NexoraMotion.press(button);
        return button;
    }

    private TextView sectionTitle(String value) {
        return text(value, 15, TEXT, true);
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setTypeface(Typeface.DEFAULT, bold ? Typeface.BOLD : Typeface.NORMAL);
        view.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        view.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        return view;
    }

    private GradientDrawable panel(int color, int stroke, int radius) {
        return NexoraVisuals.panel(this, color, AMBER, radius);
    }

    private void addGap(LinearLayout parent, int height) {
        View gap = new View(this);
        parent.addView(gap, new LinearLayout.LayoutParams(1, dp(height)));
    }

    private void addSectionGap(LinearLayout parent) {
        View gap = new View(this);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(1));
        params.topMargin = dp(19);
        params.bottomMargin = dp(17);
        GradientDrawable divider = new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,
                new int[] {0x00FFC45C, 0x665C492B, 0x00FFC45C});
        gap.setBackground(divider);
        parent.addView(gap, params);
    }

    private String value(EditText field) {
        return field == null || field.getText() == null ? "" : field.getText().toString();
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }
}
