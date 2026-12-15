package com.gt2pro.sysui;

import android.content.Context;
import android.content.Intent;
import android.graphics.RectF;
import android.provider.Settings;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;

import java.lang.ref.WeakReference;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.WeakHashMap;

/**
 * Native OplusGlobalActionsDialog + OplusShutdownView hook helper for pixel-aligned
 * Recovery / Fastboot dual-slider power menu with centered Emergency SOS.
 */
public final class PowerMenuNative {
    private static final String TAG = "PowerMenuNative";
    private static final String SLIDER_TAG = "gt2pro_advanced_reboot_slider";
    private static WeakReference<Object> sDialogRef = new WeakReference<>(null);
    private static final WeakHashMap<View, SliderBundle> sBundles = new WeakHashMap<>();

    private static final class SliderBundle {
        final AdvancedRebootSliderView slider;
        final View[] lottieViews;

        SliderBundle(AdvancedRebootSliderView slider, View[] lottieViews) {
            this.slider = slider;
            this.lottieViews = lottieViews;
        }
    }

    private PowerMenuNative() {}

    public static void onDialogShow(Object dialog) {
        sDialogRef = new WeakReference<>(dialog);
        resetSlider(dialog);
    }

    public static void onDialogDismiss(Object dialog) {
        resetSlider(dialog);
    }

    public static void attachSliderFromAction(Object action) {
        if (action == null) return;
        Object dialog = getField(action, "this$0");
        if (dialog != null) {
            attachSlider(dialog);
        }
    }

    public static void attachSlider(Object dialog) {
        if (dialog == null) return;
        sDialogRef = new WeakReference<>(dialog);
        try {
            Object ctrl = getField(dialog, "mShutdownViewControl");
            Object containerObj = getField(dialog, "mOplusShutdownViewContainer");
            Object shutdownObj = getField(dialog, "mOplusShutdownView");
            if (!(containerObj instanceof ViewGroup) && ctrl != null) {
                containerObj = getField(ctrl, "mOplusShutdownViewContainer");
            }
            if (!(shutdownObj instanceof View) && ctrl != null) {
                shutdownObj = getField(ctrl, "mOplusShutdownView");
            }
            if (!(containerObj instanceof ViewGroup) || !(shutdownObj instanceof View)) {
                return;
            }
            final ViewGroup container = (ViewGroup) containerObj;
            final View stockView = (View) shutdownObj;
            final Context ctx = container.getContext();
            if (ctx == null) return;

            View[] lottieViews = new View[]{
                    getViewField(ctrl, "mRebootAnimationView"),
                    getViewField(ctrl, "mArrowUpAnimationView"),
                    getViewField(ctrl, "mArrowDownAnimationView"),
                    getViewField(ctrl, "mShutDownAnimationView")
            };

            View existing = container.findViewWithTag(SLIDER_TAG);
            final AdvancedRebootSliderView slider;
            if (existing instanceof AdvancedRebootSliderView) {
                slider = (AdvancedRebootSliderView) existing;
                slider.resetState();
            } else {
                slider = new AdvancedRebootSliderView(
                        ctx,
                        stockView,
                        () -> dismissDialog(sDialogRef.get()),
                        reason -> triggerReboot(ctx, reason)
                );
                slider.setTag(SLIDER_TAG);
                container.addView(slider, new ViewGroup.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.MATCH_PARENT));
            }

            synchronized (sBundles) {
                sBundles.put(stockView, new SliderBundle(slider, lottieViews));
            }
            stockView.requestLayout();
            stockView.invalidate();
            Log.i(TAG, "Attached stock-matched AdvancedRebootSliderView");
        } catch (Throwable t) {
            Log.w(TAG, "attachSlider error", t);
        }
    }

    public static void onShutdownViewMeasure(View stockView) {
        if (stockView == null) return;
        SliderBundle bundle;
        synchronized (sBundles) {
            bundle = sBundles.get(stockView);
        }
        if (bundle == null) return;
        try {
            int w = stockView.getMeasuredWidth();
            int h = stockView.getMeasuredHeight();
            boolean isPortrait = getBooleanField(stockView, "mIsPortrait", w <= h);
            if (isPortrait && w > 0) {
                int shiftX = AdvancedRebootSliderView.computeShiftX(stockView.getContext(), w);
                setIntField(stockView, "mOplusShutdownViewWidth", w - 2 * shiftX);
                setLottieTranslationX(bundle.lottieViews, -shiftX);
            } else if (w > 0) {
                setIntField(stockView, "mOplusShutdownViewWidth", w);
                setLottieTranslationX(bundle.lottieViews, 0f);
            }
        } catch (Throwable t) {
            Log.w(TAG, "onShutdownViewMeasure error", t);
        }
    }

    public static void onShutdownViewDraw(View stockView) {
        if (stockView == null) return;
        SliderBundle bundle;
        synchronized (sBundles) {
            bundle = sBundles.get(stockView);
        }
        if (bundle == null) return;
        try {
            int w = stockView.getWidth();
            int h = stockView.getHeight();
            boolean isPortrait = getBooleanField(stockView, "mIsPortrait", w <= h);
            if (isPortrait && w > 0) {
                int shiftX = AdvancedRebootSliderView.computeShiftX(stockView.getContext(), w);
                setLottieTranslationX(bundle.lottieViews, -shiftX);
                Object rightRect = getField(stockView, "mDismissRightAreaRectF");
                if (rightRect instanceof RectF) {
                    ((RectF) rightRect).right = w;
                }
            } else if (w > 0) {
                setLottieTranslationX(bundle.lottieViews, 0f);
            }
            bundle.slider.invalidate();
        } catch (Throwable ignored) {
        }
    }

    private static void setLottieTranslationX(View[] views, float tx) {
        if (views == null) return;
        for (View v : views) {
            if (v != null && v.getTranslationX() != tx) {
                v.setTranslationX(tx);
            }
        }
    }

    private static void resetSlider(Object dialog) {
        if (dialog == null) return;
        try {
            Object ctrl = getField(dialog, "mShutdownViewControl");
            Object containerObj = getField(dialog, "mOplusShutdownViewContainer");
            if (!(containerObj instanceof ViewGroup) && ctrl != null) {
                containerObj = getField(ctrl, "mOplusShutdownViewContainer");
            }
            if (containerObj instanceof ViewGroup) {
                View v = ((ViewGroup) containerObj).findViewWithTag(SLIDER_TAG);
                if (v instanceof AdvancedRebootSliderView) {
                    ((AdvancedRebootSliderView) v).resetState();
                }
            }
        } catch (Throwable ignored) {
        }
    }

    private static void dismissDialog(Object dialog) {
        if (dialog == null) return;
        try {
            Method m = dialog.getClass().getMethod("dismissDialog");
            m.invoke(dialog);
        } catch (Throwable ignored) {
        }
    }

    public static void triggerReboot(Context ctx, String reason) {
        if (ctx == null || reason == null) return;
        try {
            Intent i = new Intent("com.gt2pro.dolbybridge.ACTION_REBOOT");
            i.setPackage("com.gt2pro.dolbybridge");
            i.putExtra("reason", reason);
            i.addFlags(Intent.FLAG_RECEIVER_FOREGROUND);
            ctx.sendBroadcast(i);
        } catch (Throwable t) {
            Log.w(TAG, "DolbyServiceBridge reboot broadcast failed", t);
        }
        try {
            Settings.Global.putString(ctx.getContentResolver(),
                    "gt2pro_reboot_req", reason + ":" + System.currentTimeMillis());
        } catch (Throwable t) {
            Log.w(TAG, "gt2pro_reboot_req write failed", t);
        }
    }

    private static View getViewField(Object obj, String name) {
        Object o = obj != null ? getField(obj, name) : null;
        return (o instanceof View) ? (View) o : null;
    }

    private static Object getField(Object obj, String name) {
        Class<?> c = obj.getClass();
        while (c != null) {
            try {
                Field f = c.getDeclaredField(name);
                f.setAccessible(true);
                return f.get(obj);
            } catch (NoSuchFieldException ignored) {
                c = c.getSuperclass();
            } catch (Throwable t) {
                return null;
            }
        }
        return null;
    }

    private static boolean getBooleanField(Object obj, String name, boolean def) {
        Class<?> c = obj.getClass();
        while (c != null) {
            try {
                Field f = c.getDeclaredField(name);
                f.setAccessible(true);
                return f.getBoolean(obj);
            } catch (NoSuchFieldException ignored) {
                c = c.getSuperclass();
            } catch (Throwable t) {
                return def;
            }
        }
        return def;
    }

    private static void setIntField(Object obj, String name, int val) {
        Class<?> c = obj.getClass();
        while (c != null) {
            try {
                Field f = c.getDeclaredField(name);
                f.setAccessible(true);
                f.setInt(obj, val);
                return;
            } catch (NoSuchFieldException ignored) {
                c = c.getSuperclass();
            } catch (Throwable t) {
                return;
            }
        }
    }
}
