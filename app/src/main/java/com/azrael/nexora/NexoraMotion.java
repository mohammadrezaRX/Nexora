package com.azrael.nexora;

import android.app.Dialog;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.DecelerateInterpolator;
import android.widget.Button;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.ProgressBar;

/**
 * Small, native motion language for Nexora.
 * Uses short property animations only; no external animation runtime or assets.
 */
public final class NexoraMotion {
    private static final DecelerateInterpolator ENTRY = new DecelerateInterpolator(1.55f);
    private static final DecelerateInterpolator PRESS = new DecelerateInterpolator(2.0f);

    private NexoraMotion() { }

    /** Stagger only the main visual children; inputs and controls remain stationary. */
    public static void revealChildren(ViewGroup group) {
        if (group == null) return;
        group.post(() -> {
            if (!group.isAttachedToWindow()) return;
            int sequence = 0;
            for (int i = 0; i < group.getChildCount(); i++) {
                View child = group.getChildAt(i);
                if (child == null || child.getVisibility() != View.VISIBLE || isControl(child)) continue;
                child.animate().cancel();
                float restingAlpha = child.getAlpha();
                child.setAlpha(0f);
                child.setTranslationY(dp(child, 11f));
                child.animate()
                        .alpha(restingAlpha)
                        .translationY(0f)
                        .setStartDelay(Math.min(sequence * 26L, 156L))
                        .setDuration(235L)
                        .setInterpolator(ENTRY)
                        .start();
                sequence++;
            }
        });
    }

    /** A restrained entrance for content added after the screen is already visible. */
    public static void animateIn(View view) {
        if (view == null) return;
        view.post(() -> {
            if (!view.isAttachedToWindow() || view.getVisibility() != View.VISIBLE) return;
            view.animate().cancel();
            float restingAlpha = view.getAlpha();
            view.setAlpha(0f);
            view.setTranslationY(dp(view, 8f));
            view.animate()
                    .alpha(restingAlpha)
                    .translationY(0f)
                    .setDuration(190L)
                    .setInterpolator(ENTRY)
                    .start();
        });
    }

    /** A compact fade-and-rise transition for modal surfaces. */
    public static void animateDialog(Dialog dialog) {
        animateDialog(dialog, NexoraVisuals.BRAND_CYAN);
    }

    /** Accent-aware modal styling and transition for workspace-specific dialogs. */
    public static void animateDialog(Dialog dialog, int accent) {
        if (dialog == null || dialog.getWindow() == null) return;
        NexoraVisuals.styleDialog(dialog, accent);
        View surface = dialog.getWindow().getDecorView();
        surface.animate().cancel();
        surface.setAlpha(0f);
        surface.setTranslationY(dp(surface, 9f));
        surface.animate()
                .alpha(1f)
                .translationY(0f)
                .setDuration(195L)
                .setInterpolator(ENTRY)
                .start();
    }

    /** Press feedback that never consumes touch events or interferes with click listeners. */
    public static void press(View view) {
        if (view == null) return;
        final float restingAlpha = view.getAlpha();
        view.setOnTouchListener((target, event) -> {
            if (!target.isEnabled()) return false;
            int action = event.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                target.animate().cancel();
                target.animate()
                        .scaleX(0.982f)
                        .scaleY(0.982f)
                        .alpha(0.91f)
                        .setDuration(75L)
                        .setInterpolator(PRESS)
                        .start();
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                target.animate().cancel();
                target.animate()
                        .scaleX(1f)
                        .scaleY(1f)
                        .alpha(restingAlpha)
                        .setDuration(145L)
                        .setInterpolator(ENTRY)
                        .start();
            }
            return false;
        });
    }

    private static boolean isControl(View view) {
        return view instanceof EditText
                || view instanceof Button
                || view instanceof CompoundButton
                || view instanceof ProgressBar;
    }

    private static float dp(View view, float value) {
        return value * view.getResources().getDisplayMetrics().density;
    }
}
