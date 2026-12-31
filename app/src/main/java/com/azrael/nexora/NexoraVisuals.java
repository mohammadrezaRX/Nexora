package com.azrael.nexora;

import android.app.AlertDialog;
import android.app.Dialog;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffColorFilter;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.ListView;
import android.widget.TextView;

/**
 * Lightweight native surface system for Nexora.
 *
 * Cards, nested panels, fields, list rows and dialogs share the same material
 * language while retaining each workspace's accent. No external rendering
 * or blur dependency is used.
 */
public final class NexoraVisuals {
    public static final int BRAND_CYAN = 0xFF6ADCF2;
    public static final int FAST_AMBER = 0xFFFFC45C;
    public static final int SIMPLE_BLUE = 0xFF75B9FF;
    public static final int PRO_VIOLET = 0xFFC58CF4;
    public static final int GROUP_TEAL = 0xFF52D6C7;
    public static final int MANAGEMENT_MINT = 0xFF66DDB2;

    private static final Object TEXTURE_LOCK = new Object();
    private static Bitmap cachedGrainTile;
    private static Bitmap cachedCircuitTile;

    private NexoraVisuals() { }

    public static Drawable backdrop(Context context, int accent) {
        return new BackdropDrawable(context, accent);
    }

    /** Reusable raised card with a restrained accent halo and layered edge. */
    public static Drawable card(Context context, int base, int accent, int radiusDp) {
        return new GlowSurfaceDrawable(context, base, accent, radiusDp, 0x32, radiusDp >= 22);
    }

    /** Nested panel for compact sections and grouped editor controls. */
    public static Drawable panelSurface(Context context, int base, int accent, int radiusDp) {
        return new GlowSurfaceDrawable(context, base, accent, radiusDp, 0x1E, false);
    }

    /** A standard gradient panel, kept as GradientDrawable for existing callers. */
    public static GradientDrawable panel(Context context, int base, int accent, int radiusDp) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[] {
                        blend(base, 0xFFFFFFFF, 0.055f),
                        blend(base, accent, 0.075f),
                        blend(base, 0xFF07111F, 0.09f)
                });
        shape.setCornerRadius(dp(context, radiusDp));
        shape.setStroke(dp(context, 1), withAlpha(accent, 0x70));
        return shape;
    }

    /** Dark, inset surface made specifically for text and numeric inputs. */
    public static GradientDrawable field(Context context, int base, int accent, int radiusDp) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[] {
                        blend(base, 0xFF26394D, 0.20f),
                        blend(base, 0xFF07111F, 0.08f)
                });
        shape.setCornerRadius(dp(context, radiusDp));
        shape.setStroke(dp(context, 1), withAlpha(accent, 0x58));
        return shape;
    }

    /** Press/focus selector for rows inside pickers and compact lists. */
    public static Drawable listItem(Context context, int accent) {
        StateListDrawable states = new StateListDrawable();
        states.addState(new int[] { android.R.attr.state_pressed },
                panel(context, 0xFF1B3046, accent, 10));
        states.addState(new int[] { android.R.attr.state_focused },
                panel(context, 0xFF192D42, accent, 10));
        states.addState(new int[] { android.R.attr.state_selected },
                panel(context, 0xFF182E41, accent, 10));
        states.addState(new int[] { },
                panel(context, 0xFF111F30, accent, 10));
        return states;
    }

    /** Small accent chip used for state labels and metadata. */
    public static GradientDrawable chip(Context context, int accent, boolean active) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.LEFT_RIGHT,
                new int[] {
                        withAlpha(accent, active ? 0x30 : 0x1D),
                        withAlpha(accent, active ? 0x16 : 0x0D)
                });
        shape.setCornerRadius(dp(context, 24));
        shape.setStroke(dp(context, 1), withAlpha(accent, active ? 0x9A : 0x52));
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
        shape.setStroke(dp(context, 1), withAlpha(accent, 0x68));
        return shape;
    }

    public static GradientDrawable actionButton(Context context, int accent) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[] {
                        blend(accent, 0xFFFFFFFF, 0.30f),
                        blend(accent, 0xFFFFFFFF, 0.08f),
                        blend(accent, 0xFF101B2B, 0.20f)
                });
        // Primary actions are deliberately pill-shaped and visibly brighter than panels.
        shape.setCornerRadius(dp(context, 19));
        shape.setStroke(dp(context, 1), withAlpha(blend(accent, 0xFFFFFFFF, 0.56f), 0xEA));
        return shape;
    }

    /** Secondary button: an outlined, softly tinted control, not another panel card. */
    public static GradientDrawable secondaryButton(Context context, int base, int accent) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.LEFT_RIGHT,
                new int[] {
                        blend(base, accent, 0.17f),
                        blend(base, accent, 0.075f),
                        blend(base, 0xFF050B13, 0.055f)
                });
        shape.setCornerRadius(dp(context, 20));
        shape.setStroke(dp(context, 1), withAlpha(blend(accent, 0xFFFFFFFF, 0.12f), 0x86));
        return shape;
    }

    /** Extra-rounded surface for tiny utility/compact actions. */
    public static GradientDrawable compactButton(Context context, int base, int accent) {
        GradientDrawable shape = new GradientDrawable(
                GradientDrawable.Orientation.LEFT_RIGHT,
                new int[] {
                        blend(base, accent, 0.20f),
                        blend(base, accent, 0.10f)
                });
        shape.setCornerRadius(dp(context, 24));
        shape.setStroke(dp(context, 1), withAlpha(accent, 0x78));
        return shape;
    }

    public static Drawable sweepBadge(Context context, int accent) {
        return new SweepBadgeDrawable(context, accent);
    }

    /**
     * Apply the shared modal frame after a dialog is shown. Native list rows
     * receive a selector and divider that match the current workspace.
     */
    public static void styleDialog(Dialog dialog, int accent) {
        if (dialog == null) return;
        Window window = dialog.getWindow();
        if (window == null) return;
        Context context = dialog.getContext();
        window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        window.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
        WindowManager.LayoutParams attributes = window.getAttributes();
        attributes.dimAmount = 0.62f;
        window.setAttributes(attributes);

        View decor = window.getDecorView();
        decor.setBackground(new GlowSurfaceDrawable(context, 0xFF101D2D, accent, 21, 0x3A, false));
        decor.setElevation(dp(context, 18));

        if (dialog instanceof AlertDialog) {
            AlertDialog alert = (AlertDialog) dialog;
            int titleId = context.getResources().getIdentifier("alertTitle", "id", "android");
            TextView title = titleId == 0 ? null : alert.findViewById(titleId);
            TextView message = alert.findViewById(android.R.id.message);
            if (title != null) {
                title.setTextColor(0xFFF0F8FF);
                title.setTextSize(17f);
            }
            if (message != null) {
                message.setTextColor(0xFFB8C9D8);
                message.setTextSize(13f);
                message.setLineSpacing(dp(context, 2), 1f);
            }
            tintDialogButton(alert, AlertDialog.BUTTON_POSITIVE, accent);
            tintDialogButton(alert, AlertDialog.BUTTON_NEGATIVE, 0xFFB8C9D8);
            tintDialogButton(alert, AlertDialog.BUTTON_NEUTRAL, accent);

            ListView list = alert.getListView();
            if (list != null) {
                list.setBackgroundColor(Color.TRANSPARENT);
                list.setDivider(new ColorDrawable(withAlpha(accent, 0x32)));
                list.setDividerHeight(dp(context, 1));
                list.setSelector(listItem(context, accent));
                list.setCacheColorHint(Color.TRANSPARENT);
                list.setOnHierarchyChangeListener(new ViewGroup.OnHierarchyChangeListener() {
                    @Override public void onChildViewAdded(View parent, View child) {
                        styleListText(child, context);
                    }
                    @Override public void onChildViewRemoved(View parent, View child) { }
                });
                list.post(() -> {
                    for (int i = 0; i < list.getChildCount(); i++) {
                        styleListText(list.getChildAt(i), context);
                    }
                });
            }
        }
    }

    private static void tintDialogButton(AlertDialog dialog, int which, int color) {
        TextView button = dialog.getButton(which);
        if (button != null) {
            button.setTextColor(color);
            button.setAllCaps(false);
        }
    }

    private static void styleListText(View view, Context context) {
        if (view instanceof TextView) {
            TextView text = (TextView) view;
            text.setTextColor(0xFFEAF4FD);
            text.setTextSize(13f);
            text.setPadding(dp(context, 14), dp(context, 11),
                    dp(context, 14), dp(context, 11));
        } else if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                styleListText(group.getChildAt(i), context);
            }
        }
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

    /** A subtle layered card surface; all expensive shader setup happens on resize. */
    private static final class GlowSurfaceDrawable extends Drawable {
        private final float density;
        private final int accent;
        private final int glowAlpha;
        private final boolean drawSweepAccent;
        private final float radius;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF shape = new RectF();
        private final RectF inner = new RectF();
        private Shader fill;
        private Shader ambient;
        private Shader edgeSweep;
        private int drawableAlpha = 255;
        private ColorFilter colorFilter;

        GlowSurfaceDrawable(Context context, int base, int accent, int radiusDp,
                            int glowAlpha, boolean drawSweepAccent) {
            density = context.getResources().getDisplayMetrics().density;
            this.accent = accent;
            this.glowAlpha = glowAlpha;
            this.drawSweepAccent = drawSweepAccent;
            radius = radiusDp * density;
            paint.setDither(true);
            this.base = base;
        }

        private final int base;

        @Override protected void onBoundsChange(Rect bounds) {
            float left = bounds.left + density;
            float top = bounds.top + density;
            float right = bounds.right - density;
            float bottom = bounds.bottom - density;
            shape.set(left, top, right, bottom);
            inner.set(left + density * 1.35f, top + density * 1.35f,
                    right - density * 1.35f, bottom - density * 1.35f);
            float width = Math.max(1f, shape.width());
            float height = Math.max(1f, shape.height());
            fill = new LinearGradient(shape.left, shape.top, shape.right, shape.bottom,
                    new int[] {
                            blend(base, 0xFFFFFFFF, 0.075f),
                            blend(base, accent, 0.075f),
                            blend(base, 0xFF050B13, 0.14f)
                    }, new float[] {0f, 0.48f, 1f}, Shader.TileMode.CLAMP);
            float glowRadius = Math.max(width, height) * 0.92f;
            ambient = new RadialGradient(
                    shape.right - width * 0.12f, shape.top + height * 0.07f,
                    glowRadius,
                    new int[] {
                            withAlpha(accent, glowAlpha),
                            withAlpha(accent, 0x12),
                            0x00080D17
                    },
                    new float[] {0f, 0.48f, 1f}, Shader.TileMode.CLAMP);
            edgeSweep = drawSweepAccent ? new SweepGradient(shape.centerX(), shape.centerY(),
                    new int[] {
                            withAlpha(accent, 0x35),
                            withAlpha(0xFFFFFFFF, 0x22),
                            withAlpha(accent, 0x86),
                            withAlpha(accent, 0x35)
                    }, null) : null;
        }

        @Override public void draw(Canvas canvas) {
            if (shape.isEmpty()) return;
            int save = canvas.save();
            paint.setStyle(Paint.Style.FILL);
            paint.setShader(fill);
            paint.setAlpha(drawableAlpha);
            paint.setColorFilter(colorFilter);
            canvas.drawRoundRect(shape, radius, radius, paint);

            paint.setShader(ambient);
            paint.setAlpha(drawableAlpha);
            canvas.drawRoundRect(shape, radius, radius, paint);

            paint.setShader(null);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(Math.max(1f, density));
            paint.setColor(withAlpha(accent, 0x8A));
            paint.setAlpha(drawableAlpha);
            canvas.drawRoundRect(shape, radius, radius, paint);

            paint.setStrokeWidth(Math.max(1f, density * 0.65f));
            paint.setColor(0x30FFFFFF);
            paint.setShader(null);
            paint.setAlpha(drawableAlpha);
            canvas.drawRoundRect(inner, Math.max(1f, radius - density),
                    Math.max(1f, radius - density), paint);

            paint.setStyle(Paint.Style.FILL);
            paint.setShader(null);
            paint.setColor(withAlpha(accent, 0x42));
            paint.setAlpha(drawableAlpha);
            float railWidth = Math.max(1f, density * 1.6f);
            RectF rail = new RectF(shape.left + density, shape.top + radius * 0.78f,
                    shape.left + density + railWidth, shape.bottom - radius * 0.78f);
            if (rail.height() > 0) canvas.drawRoundRect(rail, railWidth, railWidth, paint);

            // The orbital highlight is reserved for a few large feature cards.
            // Compact controls, nested panels and dialogs remain clean and distinct.
            if (drawSweepAccent && edgeSweep != null) {
                paint.setShader(edgeSweep);
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeWidth(Math.max(1f, density * 0.8f));
                paint.setAlpha(drawableAlpha);
                canvas.drawArc(shape, 204f, 94f, false, paint);
            }

            paint.setShader(null);
            paint.setStyle(Paint.Style.FILL);
            paint.setColorFilter(null);
            canvas.restoreToCount(save);
        }

        @Override public void setAlpha(int alpha) {
            drawableAlpha = Math.max(0, Math.min(255, alpha));
            invalidateSelf();
        }

        @Override public void setColorFilter(ColorFilter filter) {
            colorFilter = filter;
            invalidateSelf();
        }

        @Override public int getOpacity() { return android.graphics.PixelFormat.TRANSLUCENT; }
    }


    /** Decode the existing compact grain tile once and share it across backdrops. */
    private static Bitmap grainTile(Context context) {
        synchronized (TEXTURE_LOCK) {
            if (cachedGrainTile == null || cachedGrainTile.isRecycled()) {
                cachedGrainTile = BitmapFactory.decodeResource(
                        context.getResources(), R.drawable.grain_tile);
            }
            return cachedGrainTile;
        }
    }

    /** Rasterize the imported repeatable Hero Patterns vector once for efficient tiling. */
    private static Bitmap circuitTile(Context context) {
        synchronized (TEXTURE_LOCK) {
            if (cachedCircuitTile == null || cachedCircuitTile.isRecycled()) {
                Drawable drawable = context.getDrawable(R.drawable.nexora_circuit_pattern);
                if (drawable == null) return null;
                cachedCircuitTile = Bitmap.createBitmap(304, 304, Bitmap.Config.ARGB_8888);
                Canvas tileCanvas = new Canvas(cachedCircuitTile);
                drawable.setBounds(0, 0, 304, 304);
                drawable.draw(tileCanvas);
            }
            return cachedCircuitTile;
        }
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
        private final Shader grainTexture;
        private final Shader circuitTexture;
        private final ColorFilter circuitTint;
        private int drawableAlpha = 255;
        private ColorFilter drawableColorFilter;

        BackdropDrawable(Context context, int accent) {
            this.context = context.getApplicationContext();
            this.accent = accent;
            Bitmap grain = grainTile(this.context);
            Bitmap circuit = circuitTile(this.context);
            grainTexture = grain == null ? null
                    : new BitmapShader(grain, Shader.TileMode.REPEAT, Shader.TileMode.REPEAT);
            circuitTexture = circuit == null ? null
                    : new BitmapShader(circuit, Shader.TileMode.REPEAT, Shader.TileMode.REPEAT);
            circuitTint = new PorterDuffColorFilter(accent, PorterDuff.Mode.SRC_IN);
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
            paint.setAlpha(drawableAlpha);
            paint.setColorFilter(drawableColorFilter);
            canvas.drawRect(bounds, paint);

            // Imported bitmap grain adds a restrained material finish without replacing gradients.
            if (grainTexture != null) {
                paint.setStyle(Paint.Style.FILL);
                paint.setShader(grainTexture);
                paint.setColorFilter(drawableColorFilter);
                paint.setAlpha(Math.round(drawableAlpha * 0.045f));
                canvas.drawRect(bounds, paint);
            }

            // One Hero Patterns circuit tile is tinted with each workspace accent.
            if (circuitTexture != null) {
                paint.setStyle(Paint.Style.FILL);
                paint.setShader(circuitTexture);
                paint.setColorFilter(circuitTint);
                paint.setAlpha(Math.round(drawableAlpha * 0.075f));
                canvas.drawRect(bounds, paint);
            }

            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(Math.max(1f, dp(context, 1.1f)));
            paint.setAlpha(drawableAlpha);
            paint.setColorFilter(drawableColorFilter);
            paint.setShader(sweep);
            float radius = Math.max(bounds.width(), bounds.height()) * 0.35f;
            float cx = bounds.left + bounds.width() * 0.84f;
            float cy = bounds.top + bounds.height() * 0.12f;
            ring.set(cx - radius, cy - radius, cx + radius, cy + radius);
            canvas.drawArc(ring, 205f, 112f, false, paint);
            paint.setShader(null);
            paint.setColorFilter(drawableColorFilter);
            paint.setAlpha(drawableAlpha);
            paint.setStyle(Paint.Style.FILL);
            canvas.restoreToCount(save);
        }

        @Override public void setAlpha(int alpha) {
            drawableAlpha = Math.max(0, Math.min(255, alpha));
            invalidateSelf();
        }
        @Override public void setColorFilter(ColorFilter filter) {
            drawableColorFilter = filter;
            invalidateSelf();
        }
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
