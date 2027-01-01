package com.azrael.nexora;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Iterator;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class TestLabActivity extends Activity {
    public static final String EXTRA_NXB_PATH = "nexora.testlab.nxb_path";
    public static final String EXTRA_FAST_MODE = "nexora.testlab.fast_mode";
    public static final String EXTRA_TRACE_NODE_ID = "nexora.testlab.trace_node_id";

    private static final String PREFS = "nexora_test_lab";
    private static final String PREF_HOST = "preview_host";
    private static final String PREF_TOKEN = "preview_token";
    private static final int MAX_SNAPSHOT_BYTES = 2 * 1024 * 1024 + 42;
    private static final int MAX_RESPONSE_BYTES = 512 * 1024;

    private static final int BG = 0xFF070B13;
    private static final int SURFACE = 0xFF0B1220;
    private static final int CARD = 0xFF101B2B;
    private static final int BORDER = 0xFF25465D;
    private static final int TEXT = 0xFFEAF8FF;
    private static final int MUTED = 0xFF8DA8BA;
    private int accentColor = NexoraVisuals.BRAND_CYAN;
    private static final int USER_BUBBLE = 0xFF123047;
    private static final int BOT_BUBBLE = 0xFF142131;

    private final ExecutorService network = Executors.newSingleThreadExecutor();
    private final Object lifecycleLock = new Object();

    private File snapshotFile;
    private byte[] snapshot;
    private String baseUrl;
    private String bearerToken;
    private String sessionId;

    private LinearLayout root;
    private LinearLayout transcript;
    private ScrollView transcriptScroll;
    private LinearLayout keypadPanel;
    private EditText composer;
    private Button sendButton;
    private TextView connectionStatus;
    private ProgressBar progress;
    private boolean connected;
    private boolean busy;
    private boolean fastMode;
    private volatile boolean destroyed;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        getWindow().getDecorView().setSystemUiVisibility(0);
        fastMode = getIntent().getBooleanExtra(EXTRA_FAST_MODE, false);
        accentColor = fastMode ? NexoraVisuals.FAST_AMBER : NexoraVisuals.PRO_VIOLET;

        try {
            snapshotFile = resolveSnapshotFile(getIntent().getStringExtra(EXTRA_NXB_PATH));
            snapshot = readLimited(snapshotFile, MAX_SNAPSHOT_BYTES);
            if (snapshot.length < 42) {
                throw new IllegalArgumentException("بستهٔ آزمایشی ناقص است.");
            }
        } catch (Exception error) {
            Toast.makeText(this, "بازکردن محیط آزمایش ممکن نشد: " + error.getMessage(),
                    Toast.LENGTH_LONG).show();
            finish();
            return;
        }

        baseUrl = getPreferences().getString(PREF_HOST, "http://127.0.0.1:8765");
        bearerToken = getPreferences().getString(PREF_TOKEN, "");

        buildScreen();
        addSystemMessage(fastMode
                ? "این یک گفت‌وگوی آزمایشی است؛ پیام‌ها فقط در همین محیط نمایش داده می‌شوند و به روبیکا ارسال نمی‌شوند."
                : "این محیط فقط Preview محلی است. گراف از یک snapshot آزمایشی اجرا می‌شود؛ هیچ پیام واقعی به روبیکا ارسال نمی‌شود.");
        if (bearerToken.isEmpty()) {
            showConnectionSettings(true);
        } else {
            connectPreview();
        }
    }

    private void buildScreen() {
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        root.setBackground(NexoraVisuals.backdrop(this, accentColor));

        LinearLayout header = new LinearLayout(this);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(12), dp(8), dp(12), dp(8));
        header.setBackground(NexoraVisuals.header(this, accentColor));

        Button back = makeButton("بازگشت", false);
        back.setOnClickListener(v -> finish());
        header.addView(back, new LinearLayout.LayoutParams(-2, dp(42)));

        LinearLayout titleBox = new LinearLayout(this);
        titleBox.setOrientation(LinearLayout.VERTICAL);
        titleBox.setPadding(dp(10), 0, dp(10), 0);
        TextView title = makeText("آزمایش ربات", 17, TEXT, true);
        TextView subtitle = makeText(fastMode ? "Fast · گفت‌وگوی آزمایشی" : "Test Lab · BotEngine Preview", 10, MUTED, false);
        titleBox.addView(title);
        titleBox.addView(subtitle);
        header.addView(titleBox, new LinearLayout.LayoutParams(0, -2, 1f));

        Button reset = makeButton("پاک‌سازی", false);
        reset.setOnClickListener(v -> resetPreview());
        header.addView(reset, new LinearLayout.LayoutParams(-2, dp(42)));

        Button settings = makeButton("اتصال", false);
        settings.setOnClickListener(v -> showConnectionSettings(false));
        LinearLayout.LayoutParams settingParams = new LinearLayout.LayoutParams(-2, dp(42));
        settingParams.setMargins(dp(5), 0, 0, 0);
        header.addView(settings, settingParams);
        root.addView(header, new LinearLayout.LayoutParams(-1, dp(64)));

        LinearLayout statusRow = new LinearLayout(this);
        statusRow.setGravity(Gravity.CENTER_VERTICAL);
        statusRow.setPadding(dp(14), dp(5), dp(14), dp(5));
        connectionStatus = makeText("در انتظار اتصال به Preview محلی…", 11, MUTED, false);
        statusRow.addView(connectionStatus, new LinearLayout.LayoutParams(0, -2, 1f));
        progress = new ProgressBar(this);
        progress.setIndeterminate(true);
        progress.setVisibility(View.GONE);
        statusRow.addView(progress, new LinearLayout.LayoutParams(dp(20), dp(20)));
        root.addView(statusRow, new LinearLayout.LayoutParams(-1, dp(34)));

        transcriptScroll = new ScrollView(this);
        transcriptScroll.setFillViewport(true);
        transcriptScroll.setClipToPadding(false);
        transcriptScroll.setPadding(dp(10), dp(8), dp(10), dp(8));
        transcript = new LinearLayout(this);
        transcript.setOrientation(LinearLayout.VERTICAL);
        transcript.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        transcriptScroll.addView(transcript, new ScrollView.LayoutParams(-1, -2));
        root.addView(transcriptScroll, new LinearLayout.LayoutParams(-1, 0, 1f));

        LinearLayout composerBar = new LinearLayout(this);
        composerBar.setGravity(Gravity.CENTER_VERTICAL);
        composerBar.setPadding(dp(8), dp(7), dp(8), dp(7));
        composerBar.setBackground(NexoraVisuals.header(this, accentColor));

        composer = new EditText(this);
        composer.setSingleLine(false);
        composer.setMaxLines(3);
        composer.setTextSize(14);
        composer.setTextColor(TEXT);
        composer.setHintTextColor(MUTED);
        composer.setHint("پیام آزمایشی را بنویس…");
        composer.setInputType(InputType.TYPE_CLASS_TEXT
                | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
                | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        composer.setPadding(dp(12), dp(8), dp(12), dp(8));
        composer.setBackground(shape(CARD, BORDER, 14));
        composer.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);
        LinearLayout.LayoutParams inputParams = new LinearLayout.LayoutParams(0, dp(48), 1f);
        inputParams.setMargins(0, 0, dp(6), 0);
        composerBar.addView(composer, inputParams);

        sendButton = makeButton("ارسال", true);
        sendButton.setOnClickListener(v -> sendText());
        composerBar.addView(sendButton, new LinearLayout.LayoutParams(dp(74), dp(48)));
        root.addView(composerBar, new LinearLayout.LayoutParams(-1, dp(64)));

        setContentView(root);
        NexoraMotion.revealChildren(root);
        setComposerEnabled(false);
    }

    private void adoptOrDisposeSession(String candidate, String host, String token) {
        boolean dispose;
        synchronized (lifecycleLock) {
            dispose = destroyed;
            if (!dispose) sessionId = candidate;
        }
        if (dispose) {
            try { deleteSession(host, token, candidate); }
            catch (Exception ignored) { }
        }
    }

    private void connectPreview() {
        if (snapshot == null || snapshot.length == 0) return;
        final String host;
        final String token;
        try {
            host = validateLocalBaseUrl(baseUrl);
            token = validateToken(bearerToken);
        } catch (Exception error) {
            updateStatus(error.getMessage(), false);
            showConnectionSettings(true);
            return;
        }

        connected = false;
        setComposerEnabled(false);
        updateStatus("در حال ساخت نشست Preview…", true);
        final byte[] packageSnapshot = snapshot;

        network.execute(() -> {
            String newSession = null;
            String failure = null;
            try {
                JSONObject response = postPackage(host, token, packageSnapshot);
                newSession = response.getString("session_id");
            } catch (Exception error) {
                failure = safeMessage(error);
            }
            final String resultSession = newSession;
            final String errorMessage = failure;
            if (resultSession != null) adoptOrDisposeSession(resultSession, host, token);
            runOnUiThread(() -> {
                if (destroyed) return;
                if (errorMessage != null) {
                    updateStatus("اتصال ناموفق", false);
                    addSystemMessage("اتصال به سرویس Preview برقرار نشد: " + errorMessage);
                    showConnectionSettings(false);
                    return;
                }
                connected = true;
                updateStatus(fastMode ? "ربات آمادهٔ آزمایش است" : "Preview آماده است · نشست مستقل و آفلاین", false);
                setComposerEnabled(true);
                addSystemMessage(fastMode
                        ? "ربات آماده است. گزینه‌های منو را انتخاب کن یا یک پیام دیگر بفرست."
                        : "snapshot پروژه با موفقیت بارگذاری شد. حالا می‌توانی پیام آزمایشی بفرستی.");
            });
        });
    }

    private void sendText() {
        if (!connected || busy) return;
        String value = composer.getText().toString();
        if (value.trim().isEmpty()) return;
        composer.setText("");
        addBubble("شما", value, true);
        submitTurn(value, null);
    }

    private void sendButton(String label, String buttonId) {
        if (!connected || busy || buttonId == null || buttonId.isEmpty()) return;
        if (fastMode) addBubble("شما", label, true);
        else addBubble("شما · " + label, "شناسه: " + buttonId, true);
        submitTurn("", buttonId);
    }

    private void submitTurn(String text, String buttonId) {
        if (!connected || sessionId == null || busy) return;
        busy = true;
        setComposerEnabled(false);
        updateStatus(fastMode ? "در حال آماده‌سازی پاسخ…" : "در حال اجرای گراف…", true);
        String currentSession = sessionId;
        String host = baseUrl;
        String token = bearerToken;

        network.execute(() -> {
            JSONObject response = null;
            String failure = null;
            try {
                JSONObject payload = new JSONObject();
                payload.put("text", text);
                if (buttonId != null) payload.put("button_id", buttonId);
                response = postJson(host, token,
                        "/v1/sessions/" + currentSession + "/messages", payload);
            } catch (Exception error) {
                failure = safeMessage(error);
            }
            JSONObject result = response;
            String errorMessage = failure;
            runOnUiThread(() -> {
                if (destroyed) return;
                busy = false;
                setComposerEnabled(connected);
                if (errorMessage != null) {
                    updateStatus("خطای اجرای Preview", false);
                    addSystemMessage("اجرای آزمایشی انجام نشد: " + errorMessage);
                    return;
                }
                renderTurn(result);
                updateStatus(fastMode ? "آمادهٔ پیام بعدی" : "Preview آماده است", false);
            });
        });
    }

    private void renderTurn(JSONObject turn) {
        JSONArray outputs = turn.optJSONArray("output_events");
        if (outputs != null) {
            for (int i = 0; i < outputs.length(); i++) {
                JSONObject event = outputs.optJSONObject(i);
                if (event != null) renderOutputEvent(event);
            }
        }
        JSONObject result = turn.optJSONObject("result");
        if (!fastMode && result != null) renderTrace(result);
        JSONObject variables = turn.optJSONObject("variables");
        if (!fastMode && variables != null) renderVariableSnapshot(variables);
        scrollToBottom();
    }

    private void renderOutputEvent(JSONObject event) {
        String kind = event.optString("kind", "");
        String text = event.optString("text", "");
        if ("text".equals(kind)) {
            addBubble("ربات", text, false);
        } else if ("keypad".equals(kind)) {
            if (!text.isEmpty()) addBubble("ربات", text, false);
            showPreviewKeypad(event.optJSONArray("rows"), event.optJSONArray("button_ids"));
        } else if ("keypad_removed".equals(kind)) {
            removePreviewKeypad();
            addSystemMessage("صفحه‌کلید آزمایشی حذف شد.");
        }
    }

    private void showPreviewKeypad(JSONArray rows, JSONArray ids) {
        removePreviewKeypad();
        if (rows == null || rows.length() == 0) return;

        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(8), dp(8), dp(8), dp(8));
        panel.setBackground(shape(CARD, BORDER, 14));

        for (int rowIndex = 0; rowIndex < rows.length(); rowIndex++) {
            JSONArray labels = rows.optJSONArray(rowIndex);
            JSONArray rowIds = ids == null ? null : ids.optJSONArray(rowIndex);
            if (labels == null) continue;

            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER);
            for (int column = 0; column < labels.length(); column++) {
                String label = labels.optString(column, "");
                String buttonId = rowIds != null && column < rowIds.length()
                        ? rowIds.optString(column, null) : null;
                Button button = makeButton(label, true);
                button.setTextSize(12);
                button.setEnabled(buttonId != null && !buttonId.isEmpty());
                button.setAlpha(button.isEnabled() ? 1f : 0.45f);
                button.setOnClickListener(v -> sendButton(label, buttonId));
                LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, dp(42), 1f);
                params.setMargins(dp(3), dp(2), dp(3), dp(2));
                row.addView(button, params);
            }
            panel.addView(row, new LinearLayout.LayoutParams(-1, -2));
        }

        keypadPanel = panel;
        LinearLayout.LayoutParams panelParams = new LinearLayout.LayoutParams(-1, -2);
        panelParams.setMargins(dp(3), dp(4), dp(3), dp(8));
        transcript.addView(panel, panelParams);
        scrollToBottom();
    }

    private void removePreviewKeypad() {
        if (keypadPanel != null && keypadPanel.getParent() == transcript) {
            transcript.removeView(keypadPanel);
        }
        keypadPanel = null;
    }

    private void renderTrace(JSONObject result) {
        String status = result.optString("status", "unknown");
        int statusColor = "succeeded".equals(status) ? accentColor : 0xFFFFB66D;
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(10), dp(8), dp(10), dp(8));
        panel.setBackground(shape(SURFACE, BORDER, 12));

        TextView heading = makeText(
                "ردیابی اجرا · " + status + " · " + result.optInt("steps") + " گام",
                11, statusColor, true);
        panel.addView(heading);

        JSONArray trace = result.optJSONArray("trace");
        if (trace != null) {
            for (int i = 0; i < trace.length(); i++) {
                JSONObject step = trace.optJSONObject(i);
                if (step == null) continue;
                String node = step.optString("node_id", "?");
                String kind = step.optString("node_kind", "?");
                String state = step.optString("status", "?");
                LinearLayout traceRow = new LinearLayout(this);
                traceRow.setGravity(Gravity.CENTER_VERTICAL);
                traceRow.setPadding(dp(5), dp(3), dp(5), dp(3));
                TextView line = makeText(
                        (i + 1) + ". " + node + "  ·  " + kind + "  ·  " + state,
                        10, MUTED, false);
                line.setTextDirection(View.TEXT_DIRECTION_LTR);
                traceRow.addView(line, new LinearLayout.LayoutParams(0, -2, 1f));
                Button locate = makeButton("روی گراف", false);
                locate.setTextSize(9);
                locate.setMinHeight(dp(32));
                locate.setOnClickListener(v -> returnToGraphNode(node));
                traceRow.addView(locate, new LinearLayout.LayoutParams(-2, dp(32)));
                panel.addView(traceRow);
            }
        }
        String errorCode = result.optString("error_code", "");
        if (!errorCode.isEmpty() && !"null".equals(errorCode)) {
            panel.addView(makeText("کد خطا: " + errorCode, 10, 0xFFFFB66D, true));
        }

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(dp(3), dp(5), dp(3), dp(8));
        transcript.addView(panel, params);
        scrollToBottom();
    }

    private void returnToGraphNode(String nodeId) {
        if (nodeId == null || nodeId.trim().isEmpty()) return;
        Intent result = new Intent();
        result.putExtra(EXTRA_TRACE_NODE_ID, nodeId);
        setResult(RESULT_OK, result);
        finish();
    }

    private void renderVariableSnapshot(JSONObject snapshot) {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(11), dp(9), dp(11), dp(9));
        panel.setBackground(shape(SURFACE, BORDER, 13));
        panel.addView(makeText("وضعیت متغیرها · پس از این اجرا", 11, accentColor, true));

        String[][] groups = {
                {"execution", "اجرای جاری"},
                {"conversation", "حافظه گفتگو"},
                {"user", "حافظه کاربر"},
                {"bot", "حافظه ربات"}
        };
        boolean any = false;
        for (String[] group : groups) {
            JSONObject values = snapshot.optJSONObject(group[0]);
            if (values == null) continue;
            LinearLayout section = new LinearLayout(this);
            section.setOrientation(LinearLayout.VERTICAL);
            section.setPadding(dp(7), dp(6), dp(7), dp(3));
            section.addView(makeText(group[1], 10, MUTED, true));
            int shown = 0;
            Iterator<String> keys = values.keys();
            while (keys.hasNext() && shown < 30) {
                String key = keys.next();
                if (key.startsWith("__")) continue;
                if ("execution".equals(group[0]) && (
                        "message_text".equals(key) || "chat_id".equals(key)
                        || "sender_id".equals(key) || "message_id".equals(key)
                        || "button_id".equals(key))) continue;
                Object raw = values.opt(key);
                String value = raw == null || raw == JSONObject.NULL ? "null" : String.valueOf(raw);
                if (value.length() > 100) value = value.substring(0, 97) + "…";
                LinearLayout row = new LinearLayout(this);
                row.setGravity(Gravity.CENTER_VERTICAL);
                TextView name = makeText(key, 10, TEXT, true);
                name.setTextDirection(View.TEXT_DIRECTION_LTR);
                row.addView(name, new LinearLayout.LayoutParams(0, -2, 1f));
                TextView val = makeText(value, 10, accentColor, false);
                val.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);
                val.setGravity(Gravity.LEFT | Gravity.CENTER_VERTICAL);
                row.addView(val, new LinearLayout.LayoutParams(0, -2, 1f));
                section.addView(row);
                shown++;
                any = true;
            }
            if (shown == 0) section.addView(makeText("مقداری ثبت نشده", 10, MUTED, false));
            panel.addView(section);
        }
        if (!any) panel.addView(makeText("هنوز متغیری مقداردهی نشده است.", 10, MUTED, false));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(dp(3), dp(5), dp(3), dp(8));
        transcript.addView(panel, params);
    }

    private void resetPreview() {
        if (!connected || sessionId == null || busy) return;
        busy = true;
        setComposerEnabled(false);
        updateStatus("در حال پاک‌سازی نشست…", true);
        String currentSession = sessionId;
        String host = baseUrl;
        String token = bearerToken;
        network.execute(() -> {
            String failure = null;
            try {
                postJson(host, token, "/v1/sessions/" + currentSession + "/reset",
                        new JSONObject(), false);
            } catch (Exception error) {
                failure = safeMessage(error);
            }
            String errorMessage = failure;
            runOnUiThread(() -> {
                if (destroyed) return;
                busy = false;
                if (errorMessage != null) {
                    updateStatus("پاک‌سازی انجام نشد", false);
                    addSystemMessage(errorMessage);
                } else {
                    transcript.removeAllViews();
                    keypadPanel = null;
                    addSystemMessage("نشست آزمایشی پاک شد. حافظه، پیام‌ها و رد اجرا از ابتدا شروع شدند.");
                    updateStatus(fastMode ? "آمادهٔ پیام بعدی" : "Preview آماده است", false);
                }
                setComposerEnabled(connected);
            });
        });
    }

    private void showConnectionSettings(boolean required) {
        LinearLayout fields = new LinearLayout(this);
        fields.setOrientation(LinearLayout.VERTICAL);
        fields.setPadding(dp(14), dp(11), dp(14), dp(11));
        fields.setBackground(NexoraVisuals.panelSurface(this, SURFACE, accentColor, 15));

        TextView hostLabel = makeText("نشانی سرویس محلی", 12, TEXT, true);
        fields.addView(hostLabel);
        EditText hostInput = new EditText(this);
        hostInput.setSingleLine(true);
        hostInput.setText(baseUrl);
        hostInput.setHint("http://127.0.0.1:8765");
        hostInput.setTextColor(TEXT);
        hostInput.setHintTextColor(MUTED);
        hostInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        hostInput.setTextDirection(View.TEXT_DIRECTION_LTR);
        hostInput.setBackground(NexoraVisuals.field(this, CARD, accentColor, 10));
        hostInput.setPadding(dp(10), dp(7), dp(10), dp(7));
        LinearLayout.LayoutParams hostParams = new LinearLayout.LayoutParams(-1, dp(46));
        hostParams.topMargin = dp(5);
        hostParams.bottomMargin = dp(12);
        fields.addView(hostInput, hostParams);

        fields.addView(makeText("توکن دسترسی (Bearer token)", 12, TEXT, true));
        EditText tokenInput = new EditText(this);
        tokenInput.setSingleLine(true);
        tokenInput.setText(bearerToken);
        tokenInput.setHint("توکنی که سرویس Preview نشان می‌دهد");
        tokenInput.setTextColor(TEXT);
        tokenInput.setHintTextColor(MUTED);
        tokenInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        tokenInput.setTextDirection(View.TEXT_DIRECTION_LTR);
        tokenInput.setBackground(NexoraVisuals.field(this, CARD, accentColor, 10));
        tokenInput.setPadding(dp(10), dp(7), dp(10), dp(7));
        fields.addView(tokenInput, new LinearLayout.LayoutParams(-1, dp(46)));

        fields.addView(makeText(
                "برای همین دستگاه از 127.0.0.1 استفاده کن. برای اتصال LAN، IP خصوصی کارت Wi-Fi رایانه را وارد کن و سرویس را با همان IP و گزینهٔ --allow-lan اجرا کن؛ نمونه: --host 192.168.1.10 --allow-lan. نشانی عمومی و 0.0.0.0 پذیرفته نمی‌شوند.",
                10, MUTED, false));

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(required ? "تنظیم اتصال Preview" : "تنظیم سرویس آزمایش")
                .setView(fields)
                .setPositiveButton("ذخیره و اتصال", null)
                .setNegativeButton(required ? "بستن" : "لغو", (d, which) -> {
                    if (required && !connected) finish();
                })
                .create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE)
                .setOnClickListener(v -> {
                    try {
                        String checkedHost = validateLocalBaseUrl(
                                hostInput.getText().toString());
                        String checkedToken = validateToken(
                                tokenInput.getText().toString());
                        baseUrl = checkedHost;
                        bearerToken = checkedToken;
                        getPreferences().edit()
                                .putString(PREF_HOST, baseUrl)
                                .putString(PREF_TOKEN, bearerToken)
                                .apply();
                        dialog.dismiss();
                        reconnectPreview();
                    } catch (Exception error) {
                        Toast.makeText(this, error.getMessage(), Toast.LENGTH_LONG).show();
                    }
                }));
        dialog.show();
        NexoraMotion.animateDialog(dialog, accentColor);
        Window window = dialog.getWindow();
        if (window != null) {
            NexoraVisuals.styleDialog(dialog, accentColor);
            window.setLayout(Math.min(getResources().getDisplayMetrics().widthPixels - dp(28),
                    dp(480)), ViewGroup.LayoutParams.WRAP_CONTENT);
        }
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(accentColor);
        dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setTextColor(MUTED);
    }

    private void reconnectPreview() {
        connected = false;
        setComposerEnabled(false);
        String oldSession = sessionId;
        sessionId = null;
        updateStatus("در حال اتصال مجدد…", true);
        String host = baseUrl;
        String token = bearerToken;
        byte[] packageSnapshot = snapshot;

        network.execute(() -> {
            if (oldSession != null) {
                try { deleteSession(host, token, oldSession); }
                catch (Exception ignored) { }
            }
            String newSession = null;
            String failure = null;
            try {
                newSession = postPackage(host, token, packageSnapshot).getString("session_id");
            } catch (Exception error) {
                failure = safeMessage(error);
            }
            String resultSession = newSession;
            String errorMessage = failure;
            if (resultSession != null) adoptOrDisposeSession(resultSession, host, token);
            runOnUiThread(() -> {
                if (destroyed) return;
                if (errorMessage != null) {
                    updateStatus("اتصال ناموفق", false);
                    addSystemMessage("اتصال به سرویس Preview برقرار نشد: " + errorMessage);
                } else {
                    connected = true;
                    updateStatus("Preview آماده است · نشست تازه", false);
                    setComposerEnabled(true);
                    transcript.removeAllViews();
                    keypadPanel = null;
                    addSystemMessage("نشست تازه از snapshot فعلی ساخته شد. حافظهٔ نشست قبلی منتقل نشده است.");
                }
            });
        });
    }

    private JSONObject postPackage(String host, String token, byte[] packageBytes)
            throws Exception {
        HttpURLConnection connection = openConnection(host + "/v1/sessions", token, "POST");
        connection.setDoOutput(true);
        connection.setRequestProperty("Content-Type", "application/octet-stream");
        connection.setFixedLengthStreamingMode(packageBytes.length);
        try {
            try (OutputStream output = connection.getOutputStream()) {
                output.write(packageBytes);
            }
            return readJsonResponse(connection);
        } finally {
            connection.disconnect();
        }
    }

    private JSONObject postJson(String host, String token, String path, JSONObject payload)
            throws Exception {
        return postJson(host, token, path, payload, true);
    }

    private JSONObject postJson(String host, String token, String path,
                                 JSONObject payload, boolean sendBody) throws Exception {
        HttpURLConnection connection = openConnection(host + path, token, "POST");
        try {
            if (sendBody) {
                byte[] body = payload.toString().getBytes(StandardCharsets.UTF_8);
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                connection.setFixedLengthStreamingMode(body.length);
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(body);
                }
            }
            return readJsonResponse(connection);
        } finally {
            connection.disconnect();
        }
    }

    private void deleteSession(String host, String token, String id) throws Exception {
        HttpURLConnection connection = openConnection(
                host + "/v1/sessions/" + id, token, "DELETE");
        try {
            readJsonResponse(connection);
        } finally {
            connection.disconnect();
        }
    }

    private HttpURLConnection openConnection(String address, String token, String method)
            throws Exception {
        URL url = new URL(address);
        HttpURLConnection connection = (HttpURLConnection) url.openConnection();
        connection.setRequestMethod(method);
        connection.setConnectTimeout(12000);
        connection.setReadTimeout(45000);
        connection.setUseCaches(false);
        connection.setDoInput(true);
        connection.setRequestProperty("Authorization", "Bearer " + token);
        connection.setRequestProperty("Accept", "application/json");
        return connection;
    }

    private JSONObject readJsonResponse(HttpURLConnection connection) throws Exception {
        int status = connection.getResponseCode();
        InputStream input = status >= 400
                ? connection.getErrorStream() : connection.getInputStream();
        if (input == null) throw new IllegalStateException("سرویس پاسخ خالی برگرداند.");
        byte[] bytes;
        try (InputStream stream = input) {
            bytes = readLimited(stream, MAX_RESPONSE_BYTES);
        }
        JSONObject response = new JSONObject(new String(bytes, StandardCharsets.UTF_8));
        if (status < 200 || status >= 300) {
            String message = response.optString("message", "HTTP " + status);
            throw new java.io.IOException(message);
        }
        return response;
    }

    private static String validateLocalBaseUrl(String raw) throws Exception {
        String value = raw == null ? "" : raw.trim();
        URI uri = new URI(value);
        if (!"http".equalsIgnoreCase(uri.getScheme())
                || uri.getHost() == null
                || uri.getRawUserInfo() != null
                || uri.getRawQuery() != null
                || uri.getRawFragment() != null
                || (uri.getPath() != null && !uri.getPath().isEmpty()
                    && !"/".equals(uri.getPath()))) {
            throw new IllegalArgumentException("نشانی باید یک آدرس HTTP محلی بدون مسیر اضافی باشد.");
        }
        int port = uri.getPort();
        if (port == 0 || port > 65535) {
            throw new IllegalArgumentException("شمارهٔ درگاه معتبر نیست.");
        }

        String host = uri.getHost();
        InetAddress[] addresses;
        if ("localhost".equalsIgnoreCase(host)) {
            addresses = InetAddress.getAllByName("localhost");
        } else {
            if (!host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")) {
                throw new IllegalArgumentException("فقط localhost یا IP خصوصی IPv4 مجاز است.");
            }
            addresses = InetAddress.getAllByName(host);
        }
        if (addresses.length == 0) {
            throw new IllegalArgumentException("نشانی محلی پیدا نشد.");
        }
        for (InetAddress address : addresses) {
            if (!(address.isLoopbackAddress()
                    || address.isSiteLocalAddress()
                    || address.isLinkLocalAddress())) {
                throw new IllegalArgumentException("اتصال به نشانی عمومی اینترنت مجاز نیست.");
            }
        }
        return "http://" + host + (port > 0 ? ":" + port : "");
    }

    private static String validateToken(String raw) {
        String token = raw == null ? "" : raw.trim();
        if (token.length() < 32 || token.indexOf('\n') >= 0 || token.indexOf('\r') >= 0) {
            throw new IllegalArgumentException("توکن باید دست‌کم ۳۲ نویسه داشته باشد.");
        }
        return token;
    }

    private File resolveSnapshotFile(String path) throws Exception {
        if (path == null || path.trim().isEmpty()) {
            throw new IllegalArgumentException("snapshot گراف پیدا نشد.");
        }
        File cache = getCacheDir().getCanonicalFile();
        File candidate = new File(path).getCanonicalFile();
        if (!cache.equals(candidate.getParentFile())
                || !candidate.getName().startsWith("nexora-preview-")
                || !candidate.getName().endsWith(".nxb")
                || !candidate.isFile()) {
            throw new IllegalArgumentException("فایل snapshot معتبر نیست.");
        }
        return candidate;
    }

    private static byte[] readLimited(File file, int maximum) throws Exception {
        try (InputStream input = new FileInputStream(file)) {
            return readLimited(input, maximum);
        }
    }

    private static byte[] readLimited(InputStream input, int maximum) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int total = 0;
        int count;
        while ((count = input.read(buffer)) != -1) {
            total += count;
            if (total > maximum) {
                throw new IllegalArgumentException("حجم snapshot از محدودیت مجاز بیشتر است.");
            }
            bytes.write(buffer, 0, count);
        }
        return bytes.toByteArray();
    }

    private void addBubble(String sender, String message, boolean fromUser) {
        LinearLayout bubble = new LinearLayout(this);
        bubble.setOrientation(LinearLayout.VERTICAL);
        bubble.setPadding(dp(12), dp(8), dp(12), dp(8));
        bubble.setBackground(shape(fromUser ? USER_BUBBLE : BOT_BUBBLE,
                fromUser ? 0xFF28617A : BORDER, 15));

        TextView who = makeText(sender, 10, fromUser ? accentColor : MUTED, true);
        bubble.addView(who);
        TextView body = makeText(message, 13, TEXT, false);
        body.setPadding(0, dp(3), 0, 0);
        body.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);
        bubble.addView(body);

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                Math.min((int) (getResources().getDisplayMetrics().widthPixels * 0.82f), dp(520)),
                -2);
        params.gravity = fromUser ? Gravity.START : Gravity.END;
        params.setMargins(dp(3), dp(4), dp(3), dp(4));
        transcript.addView(bubble, params);
        NexoraMotion.animateIn(bubble);
        scrollToBottom();
    }

    private void addSystemMessage(String message) {
        TextView system = makeText(message, 10, MUTED, false);
        system.setGravity(Gravity.CENTER);
        system.setPadding(dp(12), dp(8), dp(12), dp(8));
        system.setBackground(shape(SURFACE, BORDER, 12));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(dp(4), dp(5), dp(4), dp(5));
        transcript.addView(system, params);
        NexoraMotion.animateIn(system);
        scrollToBottom();
    }

    private TextView makeText(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setTypeface(Typeface.create("sans-serif", bold ? Typeface.BOLD : Typeface.NORMAL));
        view.setGravity(Gravity.CENTER_VERTICAL);
        return view;
    }

    private Button makeButton(String value, boolean primary) {
        Button button = new Button(this);
        button.setText(value);
        button.setTextSize(11);
        button.setAllCaps(false);
        button.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        button.setMinHeight(dp(40));
        button.setPadding(dp(8), dp(3), dp(8), dp(3));
        button.setTextColor(primary ? 0xFF07131F : TEXT);
        button.setBackground(primary ? NexoraVisuals.actionButton(this, accentColor)
                : NexoraVisuals.secondaryButton(this, CARD, accentColor));
        button.setElevation(dp(primary ? 3 : 1));
        button.setStateListAnimator(null);
        NexoraMotion.press(button);
        return button;
    }

    private GradientDrawable shape(int fill, int stroke, int radius) {
        return NexoraVisuals.panel(this, fill, accentColor, radius);
    }

    private int dp(float value) {
        return (int) (value * getResources().getDisplayMetrics().density + 0.5f);
    }

    private void scrollToBottom() {
        transcriptScroll.post(() -> transcriptScroll.fullScroll(View.FOCUS_DOWN));
    }

    private void updateStatus(String value, boolean showProgress) {
        if (connectionStatus != null) connectionStatus.setText(value);
        if (progress != null) progress.setVisibility(showProgress ? View.VISIBLE : View.GONE);
    }

    private void setComposerEnabled(boolean enabled) {
        if (composer != null) composer.setEnabled(enabled);
        if (sendButton != null) sendButton.setEnabled(enabled);
        if (sendButton != null) sendButton.setAlpha(enabled ? 1f : 0.5f);
    }

    private android.content.SharedPreferences getPreferences() {
        return getSharedPreferences(PREFS, MODE_PRIVATE);
    }

    private static String safeMessage(Exception error) {
        String message = error.getMessage();
        if (message == null || message.trim().isEmpty()) {
            return "خطای ارتباط با سرویس محلی.";
        }
        return message.length() > 240 ? message.substring(0, 240) : message;
    }

    @Override
    protected void onDestroy() {
        final String oldSession;
        synchronized (lifecycleLock) {
            destroyed = true;
            oldSession = sessionId;
            sessionId = null;
        }
        final String host = baseUrl;
        final String token = bearerToken;
        if (oldSession != null && !network.isShutdown()) {
            network.execute(() -> {
                try { deleteSession(host, token, oldSession); }
                catch (Exception ignored) { }
            });
        }
        network.shutdown();
        if (isFinishing() && !isChangingConfigurations()
                && snapshotFile != null && snapshotFile.exists()) {
            // The NXB snapshot is private to this preview launch and is removed on exit.
            //noinspection ResultOfMethodCallIgnored
            snapshotFile.delete();
        }
        super.onDestroy();
    }
}
