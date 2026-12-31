package com.azrael.nexora;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;

/**
 * Lightweight, dependency-free visual language for Nexora.
 * Keeps the original midnight/cyan identity while giving each workspace
 * a restrained accent color. All artwork is drawn natively by Android.
 */
public final class NexoraVisuals {
    public static final int BRAND_CYAN = 0xFF6ADCF2;
    public static final int FAST_AMBER = 0xFFFFC45C;
    public static final int SIMPLE_BLUE = 0xFF75B9FF;
    public static final int PRO_VIOLET = 0xFFC58CF4;
    public static final int GROUP_TEAL = 0xFF52D6C7;

    private NexoraVisuals() { }

    public static Drawable backdrop(Context context, int accent) {
        return new BackdropDrawable(context, accent);
    }

    public static GradientDrawable panel(Context context, int base, int accent, int radiusDp) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[] {
                        blend(base, accent, 0.16f),
                        blend(base, accent, 0.08f),
                        blend(base, 0xFF07111F, 0.08f)
                });
        shape.setCornerRadius(dp(context, radiusDp));
        shape.setStroke(dp(context, 1), withAlpha(accent, 0x68));
        return shape;
    }

    public static GradientDrawable header(Context context, int accent) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[] {
                        blend(0xFF142235, accent, 0.20f),
                        0xFF0D1726,
                        0xFF0A1422
                });
        shape.setCornerRadius(dp(context, 16));
        shape.setStroke(dp(context, 1), withAlpha(accent, 0x58));
        return shape;
    }

    public static GradientDrawable actionButton(Context context, int accent) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[] {
                        blend(accent, 0xFFFFFFFF, 0.22f),
                        accent,
                        blend(accent, 0xFF152236, 0.20f)
                });
        shape.setCornerRadius(dp(context, 12));
        shape.setStroke(dp(context, 1), withAlpha(blend(accent, 0xFFFFFFFF, 0.42f), 0xD8));
        return shape;
    }

    public static Drawable sweepBadge(Context context, int accent) {
        return new SweepBadgeDrawable(context, accent);
    }

    public static int withAlpha(int color, int alpha) {
        return (color & 0x00FFFFFF) | ((alpha & 0xFF) << 24);
    }

    private static int blend(int from, int to, float amount) {
        float t = Math.max(0f, Math.min(1f, amount));
        int a = Math.round(((from >>> 24) & 255) * (1f - t) + ((to >>> 24) & 255) * t);
        int r = Math.round(((from >>> 16) & 255) * (1f - t) + ((to >>> 16) & 255) * t);
        int g = Math.round(((from >>> 8) & 255) * (1f - t) + ((to >>> 8) & 255) * t);
        int b = Math.round((from & 255) * (1f - t) + (to & 255) * t);
        return (a << 24) | (r << 16) | (g << 8) | b;
    }

    private static int dp(Context context, float value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }

    private static final class BackdropDrawable extends Drawable {
        private final Context context;
        private final int accent;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF ring = new RectF();
        private Shader linear;
        private Shader upperGlow;
        private Shader lowerGlow;
        private Shader sweep;

        BackdropDrawable(Context context, int accent) {
            this.context = context.getApplicationContext();
            this.accent = accent;
            paint.setDither(true);
        }

        @Override protected void onBoundsChange(Rect bounds) {
            float width = Math.max(1, bounds.width());
            float height = Math.max(1, bounds.height());
            float radius = Math.max(width, height) * 0.92f;
            linear = new LinearGradient(bounds.left, bounds.top, bounds.right, bounds.bottom,
                    new int[] {0xFF080D17, 0xFF0C1726, 0xFF101B2B}, null,
                    Shader.TileMode.CLAMP);
            upperGlow = new RadialGradient(
                    bounds.left + width * 0.86f, bounds.top + height * 0.08f, radius,
                    new int[] {withAlpha(accent, 0x34), withAlpha(accent, 0x12), 0x00080D17},
                    new float[] {0f, 0.42f, 1f}, Shader.TileMode.CLAMP);
            lowerGlow = new RadialGradient(
                    bounds.left + width * 0.08f, bounds.top + height * 0.90f, radius * 0.76f,
                    new int[] {0x1463E7FF, 0x08080D17, 0x00080D17},
                    new float[] {0f, 0.48f, 1f}, Shader.TileMode.CLAMP);
            sweep = new SweepGradient(bounds.left + width * 0.84f,
                    bounds.top + height * 0.12f,
                    new int[] {0x00000000, withAlpha(accent, 0x20), 0x00000000,
                            0x1263E7FF, 0x00000000},
                    new float[] {0f, 0.18f, 0.46f, 0.72f, 1f});
        }

        @Override public void draw(Canvas canvas) {
            Rect bounds = getBounds();
            if (bounds.isEmpty()) return;
            int save = canvas.save();
            canvas.clipRect(bounds);
            paint.setStyle(Paint.Style.FILL);
            paint.setShader(linear);
            canvas.drawRect(bounds, paint);
            paint.setShader(upperGlow);
            canvas.drawRect(bounds, paint);
            paint.setShader(lowerGlow);
            canvas.drawRect(bounds, paint);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(Math.max(1f, dp(context, 1.1f)));
            paint.setShader(sweep);
            float radius = Math.max(bounds.width(), bounds.height()) * 0.35f;
            float cx = bounds.left + bounds.width() * 0.84f;
            float cy = bounds.top + bounds.height() * 0.12f;
            ring.set(cx - radius, cy - radius, cx + radius, cy + radius);
            canvas.drawArc(ring, 205f, 112f, false, paint);
            paint.setShader(null);
            paint.setStyle(Paint.Style.FILL);
            canvas.restoreToCount(save);
        }

        @Override public void setAlpha(int alpha) { paint.setAlpha(alpha); invalidateSelf(); }
        @Override public void setColorFilter(ColorFilter filter) { paint.setColorFilter(filter); invalidateSelf(); }
        @Override public int getOpacity() { return android.graphics.PixelFormat.TRANSLUCENT; }
    }

    private static final class SweepBadgeDrawable extends Drawable {
        private final Context context;
        private final int accent;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF boundsF = new RectF();

        SweepBadgeDrawable(Context context, int accent) {
            this.context = context.getApplicationContext();
            this.accent = accent;
        }

        @Override public void draw(Canvas canvas) {
            Rect b = getBounds();
            if (b.isEmpty()) return;
            float cx = b.exactCenterX();
            float cy = b.exactCenterY();
            float radius = Math.max(1f, Math.min(b.width(), b.height()) * 0.5f);
            int save = canvas.save();
            paint.setStyle(Paint.Style.FILL);
            paint.setShader(new RadialGradient(cx, cy, radius,
                    new int[] {withAlpha(accent, 0x36), 0xFF132238},
                    null, Shader.TileMode.CLAMP));
            canvas.drawCircle(cx, cy, radius, paint);
            paint.setShader(null);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(Math.max(1f, dp(context, 1.5f)));
            paint.setShader(new SweepGradient(cx, cy,
                    new int[] {withAlpha(accent, 0x20), withAlpha(accent, 0xF0),
                            withAlpha(0xFF63E7FF, 0xB0), withAlpha(accent, 0x20)},
                    null));
            boundsF.set(cx - radius + dp(context, 2), cy - radius + dp(context, 2),
                    cx + radius - dp(context, 2), cy + radius - dp(context, 2));
            canvas.drawArc(boundsF, 0f, 360f, false, paint);
            paint.setShader(null);
            paint.setStyle(Paint.Style.FILL);
            canvas.restoreToCount(save);
        }

        @Override public void setAlpha(int alpha) { paint.setAlpha(alpha); invalidateSelf(); }
        @Override public void setColorFilter(ColorFilter filter) { paint.setColorFilter(filter); invalidateSelf(); }
        @Override public int getOpacity() { return android.graphics.PixelFormat.TRANSLUCENT; }
    }
}
