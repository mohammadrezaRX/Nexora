package com.azrael.nexora;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import com.azrael.nexora.graph.GraphDocument;

/**
 * Group-focused editor shell. It intentionally has a different information
 * architecture from the chatbot editors: modules and policies first, graph
 * editing only as an advanced escape hatch.
 */
public final class GroupManagerActivity extends Activity {
    private static final int BG = 0xFF080D17, CARD = 0xFF142235;
    private static final int BORDER = 0xFF263F56, TEXT = 0xFFEEF7FF;
    private static final int MUTED = 0xFF91A9BD, ACCENT = 0xFFFF9A78;
    private LinearLayout content;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        buildScreen();
    }

    private void buildScreen() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(BG);
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(18), dp(24), dp(18), dp(28));
        content.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        scroll.addView(content);
        content.addView(text("NEXORA  /  GROUP MANAGER", 11, ACCENT, true));
        TextView heading = text("مدیریت گروه", 27, TEXT, true);
        LinearLayout.LayoutParams hp = params(-1, -2); hp.topMargin = dp(8);
        content.addView(heading, hp);
        TextView intro = text("ابزارهای مدیریتی گروه را از اینجا تنظیم کن. این محیط مستقل از ویرایشگرهای چت‌بات طراحی شده است.", 13, MUTED, false);
        intro.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams ip = params(-1, -2); ip.topMargin = dp(7); ip.bottomMargin = dp(20);
        content.addView(intro, ip);

        section("نظارت و ضداسپم", "قوانین خودکار برای کنترل پیام‌های گروه");
        module("فیلتر لینک", "حذف پیام‌های دارای لینک از اعضای عادی", true, false);
        module("Slow Mode", "محدودکردن فاصلهٔ ارسال پیام هر عضو", false, true);
        module("پیام تکراری", "شناسایی پیام‌های تکراری و پشت‌سرهم", false, true);
        module("فیلتر کلمات", "مدیریت واژه‌ها و عبارت‌های ممنوع", false, true);

        section("اعضا و دسترسی", "ابزارهای مربوط به اعضای گروه");
        module("ورود و خروج اعضا", "پیام خوش‌آمدگویی و ثبت رویدادهای خروج", false, true);
        module("اطلاعات اعضا", "دریافت اطلاعات عضو و فهرست مدیران", false, true);

        section("اقدامات مدیریتی", "واکنش مدیرگروه به تخلف‌ها");
        module("اخطارها", "ثبت اخطار و تعیین سیاست تکرار تخلف", false, true);
        module("حذف پیام و مسدودسازی", "ابزارهای مدیریتی با انتخاب هدف مشخص", false, true);

        section("قوانین و گزارش‌ها", "اطلاعات قابل مشاهده برای اعضا و مدیران");
        module("قوانین گروه", "نمایش قوانین و راهنمای گروه", true, false);
        module("گزارش فعالیت", "ثبت و مرور رویدادهای مدیریتی", false, true);

        TextView advanced = text("حالت پیشرفته", 18, TEXT, true);
        LinearLayout.LayoutParams ap = params(-1, -2); ap.topMargin = dp(22);
        content.addView(advanced, ap);
        TextView note = text("برای ساخت منطق سفارشی و اتصال شرط‌ها و بلوک‌ها، می‌توانی وارد گراف حرفه‌ای شوی. این بخش همچنان از همان Nexora Engine استفاده می‌کند.", 12, MUTED, false);
        note.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams np = params(-1, -2); np.topMargin = dp(6);
        content.addView(note, np);
        content.addView(actionButton("ورود به ویرایشگر گراف حرفه‌ای", true, v -> openGraph()));
        content.addView(actionButton("بازگشت به انتخاب ویرایشگر", false, v -> finish()));
        setContentView(scroll);
    }

    private void section(String title, String subtitle) {
        TextView h = text(title, 17, TEXT, true);
        LinearLayout.LayoutParams p = params(-1, -2); p.topMargin = dp(18); p.bottomMargin = dp(3);
        content.addView(h, p);
        content.addView(text(subtitle, 11, MUTED, false));
    }

    private void module(String title, String description, boolean enabled, boolean planned) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(13), dp(11), dp(13), dp(11));
        card.setBackground(panel(CARD, BORDER, 14));
        LinearLayout.LayoutParams cp = params(-1, -2); cp.topMargin = dp(8);
        content.addView(card, cp);
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setOrientation(LinearLayout.HORIZONTAL);
        TextView name = text(title, 14, TEXT, true);
        row.addView(name, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView status = text(planned ? "در توسعه" : (enabled ? "فعال در نمونه" : "غیرفعال"), 10,
                planned ? MUTED : ACCENT, true);
        row.addView(status);
        card.addView(row);
        TextView desc = text(description, 11, MUTED, false);
        LinearLayout.LayoutParams dpv = params(-1, -2); dpv.topMargin = dp(5);
        card.addView(desc, dpv);
    }

    private View actionButton(String label, boolean primary, View.OnClickListener listener) {
        TextView button = text(label + "   ›", 13, primary ? 0xFF07131C : TEXT, true);
        button.setGravity(Gravity.CENTER);
        button.setPadding(dp(12), dp(5), dp(12), dp(5));
        button.setBackground(panel(primary ? ACCENT : CARD, primary ? ACCENT : BORDER, 12));
        button.setOnClickListener(listener);
        LinearLayout.LayoutParams p = params(-1, dp(48)); p.topMargin = dp(10);
        button.setLayoutParams(p);
        return button;
    }

    private void openGraph() {
        try {
            GraphDocument graph = GraphDocument.createGroupManagementBlueprint();
            Intent intent = new Intent(this, MainActivity.class);
            intent.putExtra(MainActivity.EXTRA_PROJECT_JSON, graph.toProjectJson().toString());
            intent.putExtra(MainActivity.EXTRA_PROJECT_NAME, "مدیریت گروه");
            startActivity(intent);
        } catch (Exception error) {
            Toast.makeText(this, "بازکردن گراف انجام نشد: " + error.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value); view.setTextSize(size); view.setTextColor(color);
        view.setTypeface(Typeface.create("sans-serif", bold ? Typeface.BOLD : Typeface.NORMAL));
        view.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        view.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        return view;
    }
    private LinearLayout.LayoutParams params(int w, int h) { return new LinearLayout.LayoutParams(w, h); }
    private GradientDrawable panel(int fill, int stroke, int radius) {
        GradientDrawable d = new GradientDrawable(); d.setColor(fill); d.setCornerRadius(dp(radius));
        if (stroke != 0) d.setStroke(dp(1), stroke); return d;
    }
    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
