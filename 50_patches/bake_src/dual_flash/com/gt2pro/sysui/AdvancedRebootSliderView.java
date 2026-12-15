package com.gt2pro.sysui;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextPaint;
import android.util.TypedValue;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.animation.DecelerateInterpolator;

import java.lang.reflect.Field;
import java.util.HashMap;
import java.util.Map;

/**
 * Native side-by-side Recovery (up/left) & Fastboot (down/right) slider matching
 * OplusShutdownView geometry, frosted pill paint, thumb size, and typography pixel-for-pixel.
 */
public final class AdvancedRebootSliderView extends View {
    public interface Callback {
        void onRebootRequested(String reason);
    }

    private static final int RECOVERY_GREEN = 0xFF53C635;
    private static final int FASTBOOT_BLUE = 0xFF2F88FF;
    private static final float TRIGGER_RATIO = 0.78f;

    private static final Map<String, Field> sFieldCache = new HashMap<>();

    private final View mStockShutdownView;
    private final Runnable mOnDismiss;
    private final Callback mCallback;
    private final int mTouchSlop;

    private final Paint mFallbackPillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mFallbackThumbPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mGradientPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mIconPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mStrokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final TextPaint mFallbackTextPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);

    private final RectF mPillRect = new RectF();
    private final RectF mHotZone = new RectF();
    private final Path mClipPath = new Path();
    private final Path mIconPath = new Path();

    private float mPillRadius = 0f;
    private float mThumbBaseRadius = 0f;
    private float mMaxTravel = 1f;
    private float mDragOffset = 0f;
    private float mDownDragOffset = 0f;
    private float mDownX = 0f;
    private float mDownY = 0f;
    private float mThumbScale = 1f;
    private float mArrowPhase = 0f;
    private boolean mDragging = false;
    private boolean mThresholdCrossed = false;
    private boolean mTriggered = false;
    private boolean mPortraitNow = true;

    private ValueAnimator mReturnAnimator;
    private ValueAnimator mArrowAnimator;

    public AdvancedRebootSliderView(
            Context context,
            View stockShutdownView,
            Runnable onDismiss,
            Callback callback) {
        super(context);
        mStockShutdownView = stockShutdownView;
        mOnDismiss = onDismiss;
        mCallback = callback;
        mTouchSlop = ViewConfiguration.get(context).getScaledTouchSlop();

        mFallbackPillPaint.setColor(0x52888888);
        mFallbackPillPaint.setStyle(Paint.Style.FILL);

        mFallbackThumbPaint.setColor(0xFFEAEAEA);
        mFallbackThumbPaint.setStyle(Paint.Style.FILL);

        mFallbackTextPaint.setColor(Color.WHITE);
        mFallbackTextPaint.setTextSize(dp(14f));
        mFallbackTextPaint.setTypeface(Typeface.DEFAULT);

        mIconPaint.setStyle(Paint.Style.FILL);
        mStrokePaint.setStyle(Paint.Style.STROKE);
        mStrokePaint.setStrokeCap(Paint.Cap.ROUND);
        mStrokePaint.setStrokeJoin(Paint.Join.ROUND);

        startArrowAnimation();
    }

    public static int computeShiftX(Context ctx, int viewWidth) {
        int px64 = Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, 64f, ctx.getResources().getDisplayMetrics()));
        int pct17 = Math.round(viewWidth * 0.17f);
        return Math.min(px64, pct17);
    }

    private float dp(float v) {
        return v * getResources().getDisplayMetrics().density;
    }

    public void resetState() {
        if (mReturnAnimator != null) {
            mReturnAnimator.cancel();
            mReturnAnimator = null;
        }
        mDragOffset = 0f;
        mDragging = false;
        mThresholdCrossed = false;
        mTriggered = false;
        mThumbScale = 1f;
        invalidate();
    }

    private void startArrowAnimation() {
        if (mArrowAnimator != null) return;
        mArrowAnimator = ValueAnimator.ofFloat(0f, 1f);
        mArrowAnimator.setDuration(1500L);
        mArrowAnimator.setRepeatCount(ValueAnimator.INFINITE);
        mArrowAnimator.addUpdateListener(anim -> {
            mArrowPhase = (float) anim.getAnimatedValue();
            if (mStockShutdownView == null || mStockShutdownView.isAttachedToWindow()) {
                invalidate();
            }
        });
        mArrowAnimator.start();
    }

    @Override
    protected void onDetachedFromWindow() {
        if (mArrowAnimator != null) {
            mArrowAnimator.cancel();
            mArrowAnimator = null;
        }
        if (mReturnAnimator != null) {
            mReturnAnimator.cancel();
            mReturnAnimator = null;
        }
        super.onDetachedFromWindow();
    }

    private boolean updateGeometryFromStock() {
        if (mStockShutdownView == null) return false;
        int stockW = mStockShutdownView.getWidth();
        int stockH = mStockShutdownView.getHeight();
        if (stockW <= 0 || stockH <= 0) return false;

        boolean portrait = getBooleanField(mStockShutdownView, "mIsPortrait", stockW <= stockH);
        mPortraitNow = portrait;

        Object barRectObj = getObjectField(mStockShutdownView, "mBarRectF");
        if (!(barRectObj instanceof RectF)) return false;
        RectF stockBar = (RectF) barRectObj;
        if (stockBar.width() <= 0f || stockBar.height() <= 0f) return false;

        float ox = mStockShutdownView.getLeft() - getLeft();
        float oy = mStockShutdownView.getTop() - getTop();

        if (portrait) {
            int shiftX = computeShiftX(getContext(), stockW);
            float dx = shiftX * 2f;
            mPillRect.set(
                    stockBar.left + ox + dx,
                    stockBar.top + oy,
                    stockBar.right + ox + dx,
                    stockBar.bottom + oy);
        } else {
            float barW = stockBar.width();
            float barH = stockBar.height();
            float cx = stockBar.centerX() + ox;
            float top = stockBar.bottom + oy + dp(26f);
            mPillRect.set(cx - barW * 0.5f, top, cx + barW * 0.5f, top + barH);
        }

        int barRadius = getIntField(mStockShutdownView, "mBarRadius", 0);
        mPillRadius = barRadius > 0
                ? barRadius
                : Math.min(mPillRect.width(), mPillRect.height()) * 0.5f;

        int handlerW = getIntField(mStockShutdownView, "mHandlerWidth", 0);
        mThumbBaseRadius = handlerW > 0
                ? handlerW * 0.5f
                : Math.min(mPillRect.width(), mPillRect.height()) * 0.34f;

        if (portrait) {
            mMaxTravel = Math.max(1f, (mPillRect.height() * 0.5f) - mThumbBaseRadius - dp(6f));
        } else {
            mMaxTravel = Math.max(1f, (mPillRect.width() * 0.5f) - mThumbBaseRadius - dp(6f));
        }

        mHotZone.set(
                mPillRect.left - dp(16f),
                mPillRect.top - dp(12f),
                mPillRect.right + dp(16f),
                mPillRect.bottom + dp(12f));
        return true;
    }

    @Override
    public boolean onTouchEvent(MotionEvent ev) {
        if (mTriggered) return true;
        updateGeometryFromStock();
        int action = ev.getActionMasked();
        float x = ev.getX();
        float y = ev.getY();

        switch (action) {
            case MotionEvent.ACTION_DOWN:
                if (!mHotZone.contains(x, y)) return false;
                if (mReturnAnimator != null) {
                    mReturnAnimator.cancel();
                }
                mDownX = x;
                mDownY = y;
                mDownDragOffset = mDragOffset;
                mDragging = false;
                mThresholdCrossed = false;
                mThumbScale = 1.08f;
                if (getParent() != null) {
                    getParent().requestDisallowInterceptTouchEvent(true);
                }
                invalidate();
                return true;

            case MotionEvent.ACTION_MOVE: {
                float delta = mPortraitNow ? (y - mDownY) : (x - mDownX);
                if (!mDragging && Math.abs(delta) > mTouchSlop) {
                    mDragging = true;
                }
                float clamped = Math.max(-mMaxTravel, Math.min(mMaxTravel, mDownDragOffset + delta));
                mDragOffset = clamped;
                float ratio = Math.abs(clamped) / Math.max(1f, mMaxTravel);
                boolean crossed = ratio >= TRIGGER_RATIO;
                if (crossed && !mThresholdCrossed) {
                    performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
                }
                mThresholdCrossed = crossed;
                invalidate();
                return true;
            }

            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL: {
                mThumbScale = 1f;
                float ratio = Math.abs(mDragOffset) / Math.max(1f, mMaxTravel);
                if (action == MotionEvent.ACTION_UP && ratio >= TRIGGER_RATIO) {
                    mTriggered = true;
                    String reason = mDragOffset < 0f ? "recovery" : "bootloader";
                    performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
                    if (mOnDismiss != null) {
                        post(mOnDismiss);
                    }
                    if (mCallback != null) {
                        postDelayed(() -> mCallback.onRebootRequested(reason), 120L);
                    }
                    return true;
                }
                animateReturn();
                return true;
            }
        }
        return false;
    }

    private void animateReturn() {
        if (mReturnAnimator != null) mReturnAnimator.cancel();
        mReturnAnimator = ValueAnimator.ofFloat(mDragOffset, 0f);
        mReturnAnimator.setDuration(220L);
        mReturnAnimator.setInterpolator(new DecelerateInterpolator());
        mReturnAnimator.addUpdateListener(anim -> {
            mDragOffset = (float) anim.getAnimatedValue();
            invalidate();
        });
        mReturnAnimator.start();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        if (!updateGeometryFromStock()) return;

        float barAlpha = getFloatField(mStockShutdownView, "mBarAlpha", 1f);
        if (barAlpha <= 0.01f) return;

        Paint pillPaint = getPaintField(mStockShutdownView, "mBarPaint", mFallbackPillPaint);
        Paint thumbPaint = getPaintField(mStockShutdownView, "mHandlerPaint", mFallbackThumbPaint);
        TextPaint textPaint = getTextPaintField(mStockShutdownView, "mTextOnBarPaint", mFallbackTextPaint);

        // 1. Exact stock frosted-glass pill background
        mClipPath.reset();
        mClipPath.addRoundRect(mPillRect, mPillRadius, mPillRadius, Path.Direction.CW);
        canvas.save();
        canvas.clipPath(mClipPath);
        canvas.drawRoundRect(mPillRect, mPillRadius, mPillRadius, pillPaint);

        // Subtle directional glow while dragging
        float ratio = Math.min(1f, Math.abs(mDragOffset) / Math.max(1f, mMaxTravel));
        if (ratio > 0.03f) {
            int color = mDragOffset < 0f ? RECOVERY_GREEN : FASTBOOT_BLUE;
            int alpha = Math.round(150f * ratio * barAlpha);
            int cEdge = (alpha << 24) | (color & 0x00FFFFFF);
            int cMid = color & 0x00FFFFFF;
            Shader shader;
            if (mPortraitNow) {
                shader = mDragOffset < 0f
                        ? new LinearGradient(0f, mPillRect.top, 0f, mPillRect.centerY(), cEdge, cMid, Shader.TileMode.CLAMP)
                        : new LinearGradient(0f, mPillRect.bottom, 0f, mPillRect.centerY(), cEdge, cMid, Shader.TileMode.CLAMP);
            } else {
                shader = mDragOffset < 0f
                        ? new LinearGradient(mPillRect.left, 0f, mPillRect.centerX(), 0f, cEdge, cMid, Shader.TileMode.CLAMP)
                        : new LinearGradient(mPillRect.right, 0f, mPillRect.centerX(), 0f, cEdge, cMid, Shader.TileMode.CLAMP);
            }
            mGradientPaint.setShader(shader);
            canvas.drawRect(mPillRect, mGradientPaint);
        }
        canvas.restore();

        float cx = mPillRect.centerX();
        float cy = mPillRect.centerY();
        float handlerScale = getFloatField(mStockShutdownView, "mHandlerScale", 1f);
        float thumbR = mThumbBaseRadius * handlerScale * mThumbScale;

        int iconAlpha = Math.round(230f * barAlpha);
        float chevAlphaScale = Math.max(0f, 1f - ratio * 1.4f) * barAlpha;

        // 2. Icons inside pill endpoints + subtle animated chevrons (same style as stock Lottie)
        if (mPortraitNow) {
            float endInset = mPillRect.width() * 0.5f;
            float recY = mPillRect.top + endInset * 0.72f;
            float fbY = mPillRect.bottom - endInset * 0.72f;
            drawRecoveryGlyph(canvas, cx, recY, iconAlpha);
            drawFastbootGlyph(canvas, cx, fbY, iconAlpha);
            drawChevronsPortrait(canvas, cx, cy, chevAlphaScale);

            // Clean stock thumb circle
            canvas.drawCircle(cx, cy + mDragOffset, thumbR, thumbPaint);
        } else {
            float endInset = mPillRect.height() * 0.5f;
            float recX = mPillRect.left + endInset * 0.72f;
            float fbX = mPillRect.right - endInset * 0.72f;
            drawRecoveryGlyph(canvas, recX, cy, iconAlpha);
            drawFastbootGlyph(canvas, fbX, cy, iconAlpha);
            canvas.drawCircle(cx + mDragOffset, cy, thumbR, thumbPaint);
        }

        // 3. Labels above & below pill matching OplusShutdownView exact text paint & offsets
        drawBarLabels(canvas, textPaint);
    }

    private void drawRecoveryGlyph(Canvas canvas, float cx, float cy, int alpha) {
        float r = dp(9.5f);
        mStrokePaint.setColor((alpha << 24) | 0x00FFFFFF);
        mStrokePaint.setStrokeWidth(dp(1.9f));
        RectF arc = new RectF(cx - r, cy - r, cx + r, cy + r);
        canvas.drawArc(arc, -70f, 290f, false, mStrokePaint);
        // Arrow head on arc end
        float ax = cx + (float) (r * Math.cos(Math.toRadians(-70.0)));
        float ay = cy + (float) (r * Math.sin(Math.toRadians(-70.0)));
        mIconPath.reset();
        mIconPath.moveTo(ax - dp(4.5f), ay - dp(0.5f));
        mIconPath.lineTo(ax + dp(0.5f), ay + dp(0.5f));
        mIconPath.lineTo(ax - dp(0.5f), ay - dp(5f));
        canvas.drawPath(mIconPath, mStrokePaint);
    }

    private void drawFastbootGlyph(Canvas canvas, float cx, float cy, int alpha) {
        mIconPath.reset();
        mIconPath.moveTo(cx + dp(1.8f), cy - dp(9.5f));
        mIconPath.lineTo(cx - dp(5.5f), cy + dp(0.8f));
        mIconPath.lineTo(cx + dp(0.2f), cy + dp(0.8f));
        mIconPath.lineTo(cx - dp(1.8f), cy + dp(9.5f));
        mIconPath.lineTo(cx + dp(5.5f), cy - dp(0.8f));
        mIconPath.lineTo(cx - dp(0.2f), cy - dp(0.8f));
        mIconPath.close();
        mIconPaint.setColor((alpha << 24) | 0x00FFFFFF);
        canvas.drawPath(mIconPath, mIconPaint);
    }

    private void drawChevronsPortrait(Canvas canvas, float cx, float cy, float alphaScale) {
        if (alphaScale <= 0.02f) return;
        float w = dp(4.2f);
        float h = dp(2.8f);
        mStrokePaint.setStrokeWidth(dp(1.6f));
        for (int i = 0; i < 2; i++) {
            float pulse = 0.16f + 0.34f * (float) Math.sin((mArrowPhase + i * 0.35f) * Math.PI);
            int a = Math.round(Math.max(0f, Math.min(1f, pulse * alphaScale)) * 255f);
            mStrokePaint.setColor((a << 24) | 0x00FFFFFF);

            float uy = cy - mThumbBaseRadius - dp(16f) - i * dp(7f);
            mIconPath.reset();
            mIconPath.moveTo(cx - w, uy + h);
            mIconPath.lineTo(cx, uy);
            mIconPath.lineTo(cx + w, uy + h);
            canvas.drawPath(mIconPath, mStrokePaint);

            float dy = cy + mThumbBaseRadius + dp(16f) + i * dp(7f);
            mIconPath.reset();
            mIconPath.moveTo(cx - w, dy - h);
            mIconPath.lineTo(cx, dy);
            mIconPath.lineTo(cx + w, dy - h);
            canvas.drawPath(mIconPath, mStrokePaint);
        }
    }

    @SuppressWarnings("deprecation")
    private void drawBarLabels(Canvas canvas, TextPaint stockTextPaint) {
        float textAlpha = getFloatField(mStockShutdownView, "mRebootTextAlpha", 1f);
        int a = Math.round(textAlpha * 255f) / 2;
        if (a <= 2) return;

        TextPaint tp = new TextPaint(stockTextPaint);
        tp.setAlpha(a);

        int layoutW = Math.max(Math.round(dp(140f)), Math.round(mPillRect.width() + dp(48f)));
        int offset = getIntField(mStockShutdownView, "mRebootTextOffset", Math.round(dp(40f)));
        int textH = getIntField(mStockShutdownView, "mRebootTextHeight", Math.round(dp(20f)));

        if (mPortraitNow) {
            StaticLayout topL = StaticLayout.Builder.obtain("Recovery", 0, 8, tp, layoutW)
                    .setAlignment(Layout.Alignment.ALIGN_CENTER).build();
            canvas.save();
            canvas.translate(mPillRect.centerX() - topL.getWidth() * 0.5f, mPillRect.top - offset);
            topL.draw(canvas);
            canvas.restore();

            StaticLayout botL = StaticLayout.Builder.obtain("Fastboot", 0, 8, tp, layoutW)
                    .setAlignment(Layout.Alignment.ALIGN_CENTER).build();
            canvas.save();
            canvas.translate(mPillRect.centerX() - botL.getWidth() * 0.5f, mPillRect.bottom + offset - textH);
            botL.draw(canvas);
            canvas.restore();
        } else {
            StaticLayout leftL = StaticLayout.Builder.obtain("Recovery", 0, 8, tp, layoutW)
                    .setAlignment(Layout.Alignment.ALIGN_CENTER).build();
            canvas.save();
            canvas.translate(mPillRect.left - leftL.getWidth() - dp(10f), mPillRect.centerY() - leftL.getHeight() * 0.5f);
            leftL.draw(canvas);
            canvas.restore();

            StaticLayout rightL = StaticLayout.Builder.obtain("Fastboot", 0, 8, tp, layoutW)
                    .setAlignment(Layout.Alignment.ALIGN_CENTER).build();
            canvas.save();
            canvas.translate(mPillRect.right + dp(10f), mPillRect.centerY() - rightL.getHeight() * 0.5f);
            rightL.draw(canvas);
            canvas.restore();
        }
    }

    private static Field resolveField(Class<?> cls, String name) {
        String key = cls.getName() + "#" + name;
        Field cached = sFieldCache.get(key);
        if (cached != null) return cached;
        Class<?> c = cls;
        while (c != null) {
            try {
                Field f = c.getDeclaredField(name);
                f.setAccessible(true);
                sFieldCache.put(key, f);
                return f;
            } catch (NoSuchFieldException ignored) {
                c = c.getSuperclass();
            } catch (Throwable t) {
                return null;
            }
        }
        return null;
    }

    private static Object getObjectField(Object obj, String name) {
        if (obj == null) return null;
        try {
            Field f = resolveField(obj.getClass(), name);
            return f != null ? f.get(obj) : null;
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static int getIntField(Object obj, String name, int def) {
        if (obj == null) return def;
        try {
            Field f = resolveField(obj.getClass(), name);
            return f != null ? f.getInt(obj) : def;
        } catch (Throwable ignored) {
            return def;
        }
    }

    private static float getFloatField(Object obj, String name, float def) {
        if (obj == null) return def;
        try {
            Field f = resolveField(obj.getClass(), name);
            return f != null ? f.getFloat(obj) : def;
        } catch (Throwable ignored) {
            return def;
        }
    }

    private static boolean getBooleanField(Object obj, String name, boolean def) {
        if (obj == null) return def;
        try {
            Field f = resolveField(obj.getClass(), name);
            return f != null ? f.getBoolean(obj) : def;
        } catch (Throwable ignored) {
            return def;
        }
    }

    private static Paint getPaintField(Object obj, String name, Paint def) {
        Object o = getObjectField(obj, name);
        return (o instanceof Paint) ? (Paint) o : def;
    }

    private static TextPaint getTextPaintField(Object obj, String name, TextPaint def) {
        Object o = getObjectField(obj, name);
        return (o instanceof TextPaint) ? (TextPaint) o : def;
    }
}
