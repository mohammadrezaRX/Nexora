package com.azrael.nexora;

import com.azrael.nexora.graph.GraphDocument;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

public final class EditorModeActivity extends Activity {
    private static final int BG = 0xFF080D17;
    private static final int CARD = 0xFF142235;
    private static final int BORDER = 0xFF263F56;
    private static final int TEXT = 0xFFEEF7FF;
    private static final int MUTED = 0xFF91A9BD;
    private static final int CYAN = 0xFF69D8EF;
    private static final int AMBER = 0xFFFFC45C;
    private static final int BLUE = 0xFF75B9FF;
    private static final int PURPLE = NexoraVisuals.PRO_VIOLET;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        buildScreen();
    }

    private void buildScreen() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackground(NexoraVisuals.backdrop(this, CYAN));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, -1));

        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(20), dp(28), dp(20), dp(24));
        content.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        scroll.addView(content);

        TextView brand = text("NEXORA", 27, TEXT, true);
        brand.setLetterSpacing(0.14f);
        brand.setShadowLayer(dp(12), 0, 0, 0x666ADCF2);
        content.addView(brand);
        TextView subtitle = text("BOT DEVELOPMENT STUDIO", 10, CYAN, true);
        subtitle.setLetterSpacing(0.16f);
        content.addView(subtitle);

        View divider = new View(this);
        GradientDrawable dividerGlow = new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,
                new int[] {0x006ADCF2, 0xAA6ADCF2, 0x006ADCF2});
        dividerGlow.setCornerRadius(dp(1));
        divider.setBackground(dividerGlow);
        LinearLayout.LayoutParams dividerParams = new LinearLayout.LayoutParams(-1, dp(1));
        dividerParams.topMargin = dp(22);
        dividerParams.bottomMargin = dp(22);
        content.addView(divider, dividerParams);

        content.addView(text("روش ساخت ربات را انتخاب کن", 23, TEXT, true));
        TextView intro = text("یک پروژه، سه سطح از سادگی تا کنترل کامل. می‌توانی ساخت را در ویرایشگر حرفه‌ای ادامه بدهی.", 13, MUTED, false);
        intro.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams introParams = new LinearLayout.LayoutParams(-1, -2);
        introParams.topMargin = dp(8);
        introParams.bottomMargin = dp(22);
        content.addView(intro, introParams);

        content.addView(editorCard(
                "FAST EDITOR", "ساخت سریع", "برای ربات‌های سبک و پاسخ‌گوی دکمه‌ای",
                "متن منو، عنوان دکمه‌ها و پاسخ هرکدام را وارد کن؛ پاسخ پیش‌فرض هم قابل تنظیم است.",
                "ورود به Fast", AMBER, true,
                v -> startActivity(new Intent(this, FastEditorActivity.class))));

        LinearLayout.LayoutParams simpleParams = new LinearLayout.LayoutParams(-1, -2);
        simpleParams.topMargin = dp(12);
        content.addView(editorCard(
                "SIMPLE EDITOR", "ساخت ساده", "امکانات بیشتر، بدون پیچیدگی گراف",
                "رابط این سطح در مرحلهٔ طراحی است؛ مشخصاتش را پیش از پیاده‌سازی نهایی می‌کنیم.",
                "در حال طراحی", BLUE, false,
                v -> Toast.makeText(this, "ویرایشگر ساده در مرحلهٔ طراحی است.", Toast.LENGTH_SHORT).show()), simpleParams);

        LinearLayout.LayoutParams proParams = new LinearLayout.LayoutParams(-1, -2);
        proParams.topMargin = dp(12);
        content.addView(editorCard(
                "PROFESSIONAL EDITOR", "ساخت حرفه‌ای", "برای کنترل کامل منطق ربات",
                "ویرایشگر گراف و بلوک‌ها؛ مناسب جریان‌های پیچیده، شرط‌ها، متغیرها و مخزن داده.",
                "ورود به Professional", PURPLE, true,
                v -> startActivity(new Intent(this, MainActivity.class))), proParams);

        LinearLayout sampleParams = new LinearLayout(this);
        TextView sampleHeading = text("ابزارهای تخصصی", 16, TEXT, true);
        LinearLayout.LayoutParams sampleHeadingParams = new LinearLayout.LayoutParams(-1, -2);
        sampleHeadingParams.topMargin = dp(26);
        sampleHeadingParams.bottomMargin = dp(10);
        content.addView(sampleHeading, sampleHeadingParams);

        content.addView(editorCard(
                "مدیریت گروه", "مدیریت گروه", "ساخت ربات برای رسیدگی به پیام‌های گروه",
                "قابلیت‌هایی مثل حذف پیوندهای تبلیغاتی، جلوگیری از پیام‌های پیاپی، تنظیم قوانین و ثبت تخلف‌ها را روشن و تنظیم کن.",
                "ساخت ربات مدیریت گروه", NexoraVisuals.GROUP_TEAL, true,
                v -> startActivity(new Intent(this, GroupManagerActivity.class))), new LinearLayout.LayoutParams(-1, -2));

        TextView footer = text("هر سه ویرایشگر از موتور اجرایی مشترک Nexora استفاده می‌کنند.", 11, MUTED, false);
        footer.setGravity(Gravity.CENTER);
        footer.setLineSpacing(dp(2), 1f);
        LinearLayout.LayoutParams footerParams = new LinearLayout.LayoutParams(-1, -2);
        footerParams.topMargin = dp(24);
        content.addView(footer, footerParams);

        setContentView(root);
        NexoraMotion.revealChildren(content);
    }

    private void openGroupManagementSample() {
        try {
            GraphDocument graph = GraphDocument.createGroupManagementBlueprint();
            Intent intent = new Intent(this, MainActivity.class);
            intent.putExtra(MainActivity.EXTRA_PROJECT_JSON, graph.toProjectJson().toString());
            intent.putExtra(MainActivity.EXTRA_PROJECT_NAME, "مدیریت گروه");
            startActivity(intent);
        } catch (Exception error) {
            Toast.makeText(this, "ساخت نمونهٔ مدیریت گروه انجام نشد: " + error.getMessage(),
                    Toast.LENGTH_LONG).show();
        }
    }

    private View editorCard(String eyebrow, String title, String subtitle, String description,
                            String action, int accent, boolean enabled, View.OnClickListener listener) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(16), dp(16), dp(16));
        card.setBackground(NexoraVisuals.panel(this, CARD, accent, 18));
        card.setElevation(dp(5));
        card.setAlpha(enabled ? 1f : 0.72f);
        card.setClickable(enabled);
        card.setFocusable(enabled);
        if (enabled) {
            card.setOnClickListener(listener);
            NexoraMotion.press(card);
        }

        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        ImageView modeIcon = new ImageView(this);
        int iconResource = accent == AMBER ? R.drawable.ic_mode_fast
                : accent == BLUE ? R.drawable.ic_mode_simple
                : accent == PURPLE ? R.drawable.ic_mode_pro : R.drawable.ic_mode_group;
        modeIcon.setImageResource(iconResource);
        modeIcon.setBackground(NexoraVisuals.sweepBadge(this, accent));
        modeIcon.setPadding(dp(6), dp(6), dp(6), dp(6));
        top.addView(modeIcon, new LinearLayout.LayoutParams(dp(34), dp(34)));
        TextView code = text(eyebrow, 10, accent, true);
        code.setLetterSpacing(0.10f);
        LinearLayout.LayoutParams codeParams = new LinearLayout.LayoutParams(0, -2, 1f);
        codeParams.setMarginStart(dp(8));
        top.addView(code, codeParams);
        top.addView(text(enabled ? "آماده" : "در دست طراحی", 10, enabled ? accent : MUTED, true));
        card.addView(top);

        TextView heading = text(title, 20, TEXT, true);
        LinearLayout.LayoutParams headingParams = new LinearLayout.LayoutParams(-1, -2);
        headingParams.topMargin = dp(12);
        card.addView(heading, headingParams);
        TextView sub = text(subtitle, 12, accent, true);
        LinearLayout.LayoutParams subParams = new LinearLayout.LayoutParams(-1, -2);
        subParams.topMargin = dp(4);
        card.addView(sub, subParams);

        TextView body = text(description, 12, MUTED, false);
        body.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams bodyParams = new LinearLayout.LayoutParams(-1, -2);
        bodyParams.topMargin = dp(10);
        card.addView(body, bodyParams);

        TextView cta = text(action + (enabled ? "   ›" : ""), 12, enabled ? TEXT : MUTED, true);
        cta.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
        cta.setPadding(dp(12), 0, dp(12), 0);
        cta.setBackground(enabled ? NexoraVisuals.actionButton(this, accent)
                : NexoraVisuals.panel(this, 0xFF172536, BORDER, 11));
        LinearLayout.LayoutParams ctaParams = new LinearLayout.LayoutParams(-1, dp(42));
        ctaParams.topMargin = dp(15);
        card.addView(cta, ctaParams);
        return card;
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
        return NexoraVisuals.panel(this, color, stroke, radius);
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
