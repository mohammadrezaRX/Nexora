package com.azrael.nexora;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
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
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Live bot management UI. All changes go through the authenticated Management API. */
public final class BotManagementActivity extends Activity {
    private static final int ACCENT = 0xFF66DDB2;
    private static final String PREFS = "nexora_management";
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());
    private LinearLayout content;
    private EditText serverField, tokenField;
    private String baseUrl = "", token = "", botId = "";
    private JSONObject snapshot;
    private JSONArray bots = new JSONArray();

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(0xFF080D17);
        getWindow().setNavigationBarColor(0xFF080D17);
        buildConnectionScreen();
    }

    private void buildConnectionScreen() {
        LinearLayout root = root();
        addText(root, "مدیریت ربات‌ها", 22, true);
        addText(root, "اتصال به سرویس مدیریت Engine", 13, false);
        serverField = field("نشانی سرویس، مثلاً http://127.0.0.1:8766",
                getPreferences(MODE_PRIVATE).getString("server", "http://127.0.0.1:8766"));
        tokenField = field("کلید مدیریت (Bearer Token)",
                getPreferences(MODE_PRIVATE).getString("token", ""));
        tokenField.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        root.addView(serverField);
        root.addView(tokenField);
        Button connect = button("اتصال و دریافت ربات‌ها", true);
        root.addView(connect);
        connect.setOnClickListener(v -> connect());
        addText(root, "این کلید فقط برای سرویس مدیریت محلی است. آن را در اختیار دیگران قرار نده.", 11, false);
        setRoot(root);
    }

    private void connect() {
        String address = serverField.getText().toString().trim();
        String secret = tokenField.getText().toString().trim();
        if (!(address.startsWith("http://") || address.startsWith("https://")) || secret.length() < 32) {
            toast("نشانی سرویس یا کلید مدیریت معتبر نیست.");
            return;
        }
        baseUrl = address.replaceAll("/+$", "");
        token = secret;
        getPreferences(MODE_PRIVATE).edit().putString("server", baseUrl).putString("token", token).apply();
        request("GET", "/v1/bots", null, result -> {
            bots = result.optJSONArray("bots");
            if (bots == null) bots = new JSONArray();
            if (bots.length() == 0) { toast("هنوز رباتی در دیتابیس وجود ندارد."); return; }
            String[] labels = new String[bots.length()];
            for (int i = 0; i < bots.length(); i++) {
                JSONObject bot = bots.optJSONObject(i);
                labels[i] = bot.optString("display_name", "ربات") + "  ·  " + bot.optString("status");
            }
            AlertDialog dialog = new AlertDialog.Builder(this).setTitle("انتخاب ربات")
                    .setItems(labels, (d, which) -> {
                        JSONObject selected = bots.optJSONObject(which);
                        if (selected != null) {
                            botId = selected.optString("bot_id");
                            loadBot();
                        }
                    }).setNegativeButton("بستن", null).create();
            dialog.show();
            NexoraMotion.animateDialog(dialog, ACCENT);
        });
    }

    private void loadBot() {
        request("GET", "/v1/bots/" + encode(botId) + "/management", null, result -> {
            snapshot = result;
            renderDashboard();
        });
    }

    private void renderDashboard() {
        LinearLayout root = root();
        JSONObject bot = snapshot.optJSONObject("bot");
        addText(root, bot == null ? "مدیریت ربات" : bot.optString("display_name"), 22, true);
        addText(root, "شناسه: " + botId + "   ·   وضعیت: " + (bot == null ? "" : bot.optString("status")), 11, false);
        String ownerId = bot == null ? "" : bot.optString("owner_user_id", "");
        addText(root, "مالک فعلی: " + (ownerId.isEmpty() ? "نامشخص" : ownerId), 11, false);
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        Button switchBot = button("تعویض ربات", false);
        Button refresh = button("به‌روزرسانی", false);
        actions.addView(switchBot, new LinearLayout.LayoutParams(0, -2, 1));
        actions.addView(refresh, new LinearLayout.LayoutParams(0, -2, 1));
        root.addView(actions);
        switchBot.setOnClickListener(v -> buildConnectionScreen());
        refresh.setOnClickListener(v -> loadBot());
        Button transferOwner = button("انتقال مالکیت ربات", false);
        root.addView(transferOwner);
        transferOwner.setOnClickListener(v -> prompt(
                "شناسه کاربری مالک جدید", "شناسه روبیکا / Nexora کاربر مقصد",
                this::confirmOwnershipTransfer));

        JSONArray capabilities = snapshot.optJSONArray("capabilities");
        addText(root, "بخش‌های فعال", 16, true);
        if (capabilities != null) for (int i=0;i<capabilities.length();i++) {
            JSONObject item = capabilities.optJSONObject(i);
            if (item != null && item.optBoolean("is_active"))
                addText(root, "• " + capabilityTitle(item.optString("capability_key")), 12, false);
        }

        addText(root, "اکانت‌ها", 18, true);
        Button addAccount = button("＋ افزودن اکانت روبیکا", true);
        root.addView(addAccount);
        addAccount.setOnClickListener(v -> prompt("شناسه کاربری روبیکا", "ID کاربر", value ->
                mutate("POST", "/accounts", json("platform_user_id", value), this::loadBot)));
        JSONArray accounts = snapshot.optJSONArray("accounts");
        if (accounts != null) for (int i=0;i<accounts.length();i++) {
            JSONObject account = accounts.optJSONObject(i);
            if (account == null) continue;
            String userId = account.optString("platform_user_id");
            LinearLayout card = card();
            String displayName = account.optString("display_name", "");
            addText(card, (displayName.isEmpty() ? userId : displayName + "  ·  " + userId)
                    + (account.optBoolean("is_active") ? "  ·  فعال" : "  ·  غیرفعال"), 14, true);
            addText(card, "Role: " + join(account.optJSONArray("roles")) , 11, false);
            addText(card, "Permission: " + join(account.optJSONArray("permissions")), 11, false);
            LinearLayout row = new LinearLayout(this);
            Button toggle = button(account.optBoolean("is_active") ? "غیرفعال‌کردن" : "فعال‌کردن", false);
            Button assign = button("مدیریت Roleها", false);
            Button remove = button("حذف", false);
            row.addView(toggle, new LinearLayout.LayoutParams(0,-2,1));
            row.addView(assign, new LinearLayout.LayoutParams(0,-2,1));
            row.addView(remove, new LinearLayout.LayoutParams(0,-2,1));
            Button directPermission = button("مدیریت دسترسی مستقیم", false);
            card.addView(row);
            card.addView(directPermission);
            root.addView(card);
            boolean active = account.optBoolean("is_active");
            directPermission.setOnClickListener(v -> chooseDirectPermission(userId));
            toggle.setOnClickListener(v -> mutate("PATCH", "/accounts/" + encode(userId),
                    json("is_active", !active), this::loadBot));
            assign.setOnClickListener(v -> chooseRole(userId));
            remove.setOnClickListener(v -> confirmAction("این اکانت و تخصیص‌های آن حذف شود؟", "حذف",
                    () -> mutate("DELETE", "/accounts/" + encode(userId), null, this::loadBot)));
        }

        addText(root, "Permissionها", 18, true);
        Button addPermission = button("＋ تعریف Permission", true);
        root.addView(addPermission);
        addPermission.setOnClickListener(v -> prompt("کلید Permission", "مثلاً support.reply", value ->
                mutate("POST", "/permissions", json("permission_key", value), this::loadBot)));
        JSONArray permissions = snapshot.optJSONArray("permissions");
        if (permissions != null) for (int i=0;i<permissions.length();i++) {
            JSONObject item = permissions.optJSONObject(i);
            if (item == null) continue;
            LinearLayout row = card();
            addText(row, item.optString("permission_key"), 13, true);
            Button delete = button("حذف Permission", false);
            row.addView(delete);
            String key = item.optString("permission_key");
            delete.setOnClickListener(v -> confirmAction(
                    "Permission حذف شود؟ تخصیص‌های وابسته نیز حذف می‌شوند.", "حذف",
                    () -> mutate("DELETE", "/permissions/" + encode(key), null, this::loadBot)));
            root.addView(row);
        }

        addText(root, "Roleها", 18, true);
        Button addRole = button("＋ ساخت Role", true);
        root.addView(addRole);
        addRole.setOnClickListener(v -> prompt("کلید Role", "مثلاً support_agent", value ->
                mutate("POST", "/roles", json("role_key", value), this::loadBot)));
        JSONArray roles = snapshot.optJSONArray("roles");
        if (roles != null) for (int i=0;i<roles.length();i++) {
            JSONObject item = roles.optJSONObject(i);
            if (item == null) continue;
            LinearLayout row = card();
            String key = item.optString("role_key");
            addText(row, key + "  ·  " + join(item.optJSONArray("permissions")), 13, true);
            Button permission = button("مدیریت Permissionها", false);
            Button delete = button("حذف Role", false);
            row.addView(permission);
            row.addView(delete);
            permission.setOnClickListener(v -> choosePermissionForRole(key));
            delete.setOnClickListener(v -> confirmAction("Role حذف شود؟", "حذف",
                    () -> mutate("DELETE", "/roles/" + encode(key), null, this::loadBot)));
            root.addView(row);
        }
        Button back = button("بازگشت به اتصال", false);
        root.addView(back);
        back.setOnClickListener(v -> buildConnectionScreen());
        setRoot(root);
    }

    private void confirmOwnershipTransfer(String newOwnerId) {
        JSONObject bot = snapshot == null ? null : snapshot.optJSONObject("bot");
        String currentOwnerId = bot == null ? "" : bot.optString("owner_user_id", "");
        if (currentOwnerId.isEmpty()) {
            toast("شناسه مالک فعلی از Engine دریافت نشد.");
            return;
        }
        if (currentOwnerId.equals(newOwnerId)) {
            toast("مالک جدید با مالک فعلی یکسان است.");
            return;
        }
        prompt("تأیید نهایی انتقال", "برای تأیید، شناسه دقیق ربات را وارد کن: " + botId, confirmation -> {
            if (!botId.equals(confirmation)) {
                toast("شناسه ربات مطابقت ندارد؛ انتقال انجام نشد.");
                return;
            }
            AlertDialog confirmationDialog = new AlertDialog.Builder(this)
                    .setTitle("انتقال مالکیت ربات")
                    .setMessage("مالکیت «" + (bot == null ? botId : bot.optString("display_name", botId))
                            + "» از «" + currentOwnerId + "» به «" + newOwnerId
                            + "» منتقل شود؟ این عملیات فقط با اقدام مدیریتی بعدی قابل بازگشت است.")
                    .setNegativeButton("انصراف", null)
                    .setPositiveButton("تأیید و انتقال", (dialog, which) ->
                            mutate("POST", "/ownership", json(
                                    "current_owner_user_id", currentOwnerId,
                                    "new_owner_user_id", newOwnerId,
                                    "confirmation_bot_id", botId
                            ), this::loadBot))
                    .create();
            confirmationDialog.show();
            NexoraMotion.animateDialog(confirmationDialog, ACCENT);
        });
    }

    private void chooseRole(String userId) {
        JSONArray roles = snapshot.optJSONArray("roles");
        if (roles == null || roles.length() == 0) { toast("ابتدا یک Role بساز."); return; }
        JSONArray accounts = snapshot.optJSONArray("accounts");
        JSONArray current = new JSONArray();
        if (accounts != null) for (int i=0;i<accounts.length();i++) {
            JSONObject account = accounts.optJSONObject(i);
            if (account != null && userId.equals(account.optString("platform_user_id"))) {
                current = account.optJSONArray("roles");
                if (current == null) current = new JSONArray();
                break;
            }
        }
        String[] keys = new String[roles.length()];
        String[] labels = new String[roles.length()];
        boolean[] assigned = new boolean[roles.length()];
        for (int i=0;i<roles.length();i++) {
            keys[i] = roles.optJSONObject(i).optString("role_key");
            assigned[i] = contains(current, keys[i]);
            labels[i] = (assigned[i] ? "− لغو Role: " : "+ اختصاص Role: ") + keys[i];
        }
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Roleهای اکانت " + userId).setItems(labels, (d,which) ->
            mutate("POST", "/accounts/" + encode(userId) + "/roles",
                    json("role_key", keys[which], "enabled", !assigned[which]), this::loadBot))
            .setNegativeButton("لغو", null).create();
        dialog.show();
        NexoraMotion.animateDialog(dialog, ACCENT);
    }

    private void choosePermissionForRole(String roleKey) {
        JSONArray permissions = snapshot.optJSONArray("permissions");
        if (permissions == null || permissions.length() == 0) { toast("ابتدا یک Permission بساز."); return; }
        JSONArray roles = snapshot.optJSONArray("roles");
        JSONArray current = new JSONArray();
        if (roles != null) for (int i=0;i<roles.length();i++) {
            JSONObject role = roles.optJSONObject(i);
            if (role != null && roleKey.equals(role.optString("role_key"))) {
                current = role.optJSONArray("permissions");
                if (current == null) current = new JSONArray();
                break;
            }
        }
        String[] keys = new String[permissions.length()];
        String[] labels = new String[permissions.length()];
        boolean[] assigned = new boolean[permissions.length()];
        for (int i=0;i<permissions.length();i++) {
            keys[i] = permissions.optJSONObject(i).optString("permission_key");
            assigned[i] = contains(current, keys[i]);
            labels[i] = (assigned[i] ? "− حذف: " : "+ افزودن: ") + keys[i];
        }
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Permissionهای Role: " + roleKey).setItems(labels, (d,which) ->
                mutate("POST", "/roles/" + encode(roleKey) + "/permissions",
                        json("permission_key", keys[which], "enabled", !assigned[which]), this::loadBot))
                .setNegativeButton("لغو", null).create();
        dialog.show();
        NexoraMotion.animateDialog(dialog, ACCENT);
    }

    private void chooseDirectPermission(String userId) {
        JSONArray permissions = snapshot.optJSONArray("permissions");
        if (permissions == null || permissions.length() == 0) { toast("ابتدا یک Permission بساز."); return; }
        JSONArray accounts = snapshot.optJSONArray("accounts");
        JSONArray current = new JSONArray();
        if (accounts != null) for (int i=0;i<accounts.length();i++) {
            JSONObject account = accounts.optJSONObject(i);
            if (account != null && userId.equals(account.optString("platform_user_id"))) {
                current = account.optJSONArray("direct_permissions");
                if (current == null) current = new JSONArray();
                break;
            }
        }
        String[] keys = new String[permissions.length()];
        String[] labels = new String[permissions.length()];
        boolean[] assigned = new boolean[permissions.length()];
        for (int i=0;i<permissions.length();i++) {
            keys[i] = permissions.optJSONObject(i).optString("permission_key");
            assigned[i] = contains(current, keys[i]);
            labels[i] = (assigned[i] ? "− لغو مستقیم: " : "+ اعطای مستقیم: ") + keys[i];
        }
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Permissionهای مستقیم " + userId)
                .setItems(labels, (d,which) -> mutate("POST", "/accounts/" + encode(userId) + "/permissions",
                        json("permission_key", keys[which], "enabled", !assigned[which]), this::loadBot))
                .setNegativeButton("لغو", null).create();
        dialog.show();
        NexoraMotion.animateDialog(dialog, ACCENT);
    }

    private boolean contains(JSONArray values, String expected) {
        if (values == null) return false;
        for (int i=0;i<values.length();i++) if (expected.equals(values.optString(i))) return true;
        return false;
    }

    private void confirmAction(String message, String positiveLabel, Runnable action) {
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setMessage(message)
                .setNegativeButton("لغو", null)
                .setPositiveButton(positiveLabel, (d, which) -> action.run())
                .create();
        dialog.show();
        NexoraMotion.animateDialog(dialog, ACCENT);
    }

    private interface ValueAction { void run(String value); }
    private void prompt(String title, String hint, ValueAction action) {
        EditText input = field(hint, "");
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle(title).setView(input)
                .setNegativeButton("لغو", null).setPositiveButton("ثبت", (d,w) -> {
                    String value = input.getText().toString().trim();
                    if (value.isEmpty()) toast("مقدار خالی است.");
                    else action.run(value);
                }).create();
        dialog.show();
        NexoraMotion.animateDialog(dialog, ACCENT);
    }

    private void mutate(String method, String path, JSONObject body, Runnable done) {
        request(method, "/v1/bots/" + encode(botId) + path, body, result -> {
            toast("تغییرات ذخیره شد.");
            done.run();
        });
    }

    private interface ResponseAction { void onResult(JSONObject result); }
    private void request(String method, String path, JSONObject body, ResponseAction action) {
        worker.execute(() -> {
            HttpURLConnection connection = null;
            try {
                URL url = new URL(baseUrl + path);
                connection = (HttpURLConnection) url.openConnection();
                connection.setRequestMethod(method);
                connection.setConnectTimeout(7000);
                connection.setReadTimeout(10000);
                connection.setRequestProperty("Authorization", "Bearer " + token);
                connection.setRequestProperty("Accept", "application/json");
                if (body != null) {
                    connection.setDoOutput(true);
                    connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                    byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                    try (OutputStream out = connection.getOutputStream()) { out.write(bytes); }
                }
                int status = connection.getResponseCode();
                InputStream stream = status >= 400 ? connection.getErrorStream() : connection.getInputStream();
                ByteArrayOutputStream output = new ByteArrayOutputStream();
                if (stream != null) {
                    try (InputStream in = stream) {
                        byte[] buffer = new byte[4096]; int count;
                        while ((count = in.read(buffer)) != -1) output.write(buffer,0,count);
                    }
                }
                JSONObject result = output.size() == 0 ? new JSONObject()
                        : new JSONObject(output.toString("UTF-8"));
                if (status < 200 || status >= 300)
                    throw new IllegalStateException(result.optString("message", "HTTP " + status));
                main.post(() -> action.onResult(result));
            } catch (Exception error) {
                main.post(() -> toast("ارتباط مدیریت ناموفق بود: " + error.getMessage()));
            } finally { if (connection != null) connection.disconnect(); }
        });
    }

    private JSONObject json(Object... pairs) {
        JSONObject value = new JSONObject();
        try { for (int i=0;i+1<pairs.length;i+=2) value.put(String.valueOf(pairs[i]), pairs[i+1]); }
        catch (Exception ignored) { }
        return value;
    }
    private String join(JSONArray values) {
        if (values == null || values.length() == 0) return "—";
        StringBuilder out = new StringBuilder();
        for (int i=0;i<values.length();i++) { if (i>0) out.append("، "); out.append(values.optString(i)); }
        return out.toString();
    }
    private String capabilityTitle(String key) {
        switch (key) {
            case "access_control": return "اکانت‌ها و دسترسی‌ها";
            case "data_records": return "داده‌های ربات";
            case "support_tickets": return "درخواست‌های پشتیبانی";
            case "files": return "فایل‌ها";
            default: return key;
        }
    }
    private String encode(String value) {
        try { return java.net.URLEncoder.encode(value, "UTF-8").replace("+", "%20"); }
        catch (Exception ignored) { return value; }
    }

    private LinearLayout root() {
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(LinearLayout.VERTICAL);
        view.setPadding(dp(18), dp(18), dp(18), dp(20));
        view.setBackground(NexoraVisuals.backdrop(this, ACCENT));
        content = view;
        return view;
    }
    private void setRoot(LinearLayout view) {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.addView(view);
        setContentView(scroll);
        NexoraMotion.revealChildren(view);
    }
    private LinearLayout card() {
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(LinearLayout.VERTICAL);
        view.setPadding(dp(12), dp(10), dp(12), dp(10));
        view.setBackground(NexoraVisuals.card(this, 0xFF142235, ACCENT, 14));
        view.setElevation(dp(3));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(8);
        view.setLayoutParams(params);
        return view;
    }
    private void addText(LinearLayout parent, String value, int size, boolean bold) {
        TextView text = new TextView(this);
        text.setText(value); text.setTextSize(size); text.setTextColor(bold ? 0xFFEAF7FF : 0xFF9FB5C8);
        text.setTypeface(null, bold ? android.graphics.Typeface.BOLD : android.graphics.Typeface.NORMAL);
        text.setPadding(0, dp(7), 0, dp(7));
        parent.addView(text);
    }
    private EditText field(String hint, String value) {
        EditText input = new EditText(this);
        input.setSingleLine(true); input.setText(value); input.setHint(hint);
        input.setTextColor(0xFFEAF7FF); input.setHintTextColor(0xFF7890A5);
        input.setPadding(dp(12), dp(9), dp(12), dp(9));
        GradientDrawable fieldSurface = NexoraVisuals.field(this, 0xFF142235, ACCENT, 11);
        input.setBackground(fieldSurface);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(10);
        input.setLayoutParams(params);
        return input;
    }
    private Button button(String label, boolean primary) {
        Button button = new Button(this);
        button.setText(label); button.setTextSize(12); button.setAllCaps(false);
        button.setTextColor(primary ? 0xFF092019 : 0xFFEAF7FF);
        button.setBackground(primary ? NexoraVisuals.actionButton(this, ACCENT)
                : NexoraVisuals.secondaryButton(this, 0xFF20344A, ACCENT));
        button.setElevation(dp(primary ? 3 : 1));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(dp(2), dp(4), dp(2), dp(4));
        button.setLayoutParams(params);
        NexoraMotion.press(button);
        return button;
    }
    private int dp(float value) { return (int)(value * getResources().getDisplayMetrics().density + 0.5f); }
    private void toast(String message) { Toast.makeText(this, message, Toast.LENGTH_LONG).show(); }
    @Override protected void onDestroy() { super.onDestroy(); worker.shutdownNow(); }
}
