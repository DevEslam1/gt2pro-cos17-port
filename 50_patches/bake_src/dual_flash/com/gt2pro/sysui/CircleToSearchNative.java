package com.gt2pro.sysui;

import android.content.ContentResolver;
import android.content.Context;
import android.os.IBinder;
import android.provider.Settings;
import android.util.Log;
import android.view.View;

import java.lang.reflect.Field;
import java.lang.reflect.Method;

/**
 * Native ROM implementation of Circle to Search (long-press navigation handle)
 * directly inside ColorOS SystemUI without LSPosed.
 */
public final class CircleToSearchNative {
    private static final String TAG = "GT2ProCTS";

    private static final String SECURE_PRESS_HOLD_NAV_HANDLE = "search_press_hold_nav_handle_enabled";
    private static final String SECURE_CIRCLE_NAVI = "circle_to_search_enable_navi";
    private static final int ENTRYPOINT_LONG_PRESS_NAV_HANDLE = 1;

    private static volatile Context sNavBarContext;

    private CircleToSearchNative() {}

    /**
     * Hook helper for OplusNavigationHandle.shouldHandlePress().
     * Enables the long-press pill animation & callback on CN donor builds when
     * touching inside the gesture handle outside keyguard, respecting user toggles.
     */
    public static boolean shouldHandlePress(Object navHandle, boolean stockResult) {
        if (navHandle instanceof View) {
            Context viewCtx = ((View) navHandle).getContext();
            if (viewCtx != null) {
                sNavBarContext = viewCtx;
            }
        }
        if (stockResult) {
            return true;
        }
        if (navHandle == null) {
            return false;
        }
        try {
            boolean inGestureXRange = getBooleanField(navHandle, "inGestureXRange", true);
            boolean isKeyguardShowing = getBooleanField(navHandle, "isKeyguardShowing", false);
            if (!inGestureXRange || isKeyguardShowing) {
                return false;
            }
            Context ctx = resolveContext(navHandle);
            return isCircleToSearchEnabled(ctx);
        } catch (Throwable t) {
            Log.w(TAG, "shouldHandlePress check failed", t);
            return false;
        }
    }

    /**
     * Hook helper for GestureHomeHandleEventController.onLongClick().
     * Returns true if Circle to Search was invoked (so ColorOS OCR/Breeno
     * listeners should not double-trigger), false to fall through to stock logic.
     */
    public static boolean onHomeHandleLongClick(Object controller) {
        try {
            if (getStaticBooleanField(controller,
                    "com.oplus.systemui.navigationbar.gesture.otherbusiness.GestureHomeHandleEventController",
                    "isKeyguardShowing", false)) {
                return false;
            }
            Context ctx = resolveContext(null);
            if (ctx == null) {
                Log.w(TAG, "onHomeHandleLongClick: no Context");
                return false;
            }
            if (!isCircleToSearchEnabled(ctx)) {
                return false;
            }
            return invokeContextualSearch(ctx);
        } catch (Throwable t) {
            Log.e(TAG, "onHomeHandleLongClick error", t);
            return false;
        }
    }

    private static boolean isCircleToSearchEnabled(Context ctx) {
        if (ctx == null) {
            return true;
        }
        try {
            ContentResolver cr = ctx.getContentResolver();
            int pressHold = Settings.Secure.getInt(cr, SECURE_PRESS_HOLD_NAV_HANDLE, 1);
            int navi = Settings.Secure.getInt(cr, SECURE_CIRCLE_NAVI, 1);
            return pressHold != 0 && navi != 0;
        } catch (Throwable t) {
            return true;
        }
    }

    private static boolean invokeContextualSearch(Context ctx) {
        try {
            Object csm = ctx.getSystemService("contextual_search");
            if (csm != null) {
                Method m = csm.getClass().getMethod("startContextualSearch", int.class);
                m.invoke(csm, ENTRYPOINT_LONG_PRESS_NAV_HANDLE);
                Log.i(TAG, "Triggered ContextualSearch via ContextualSearchManager");
                return true;
            }
        } catch (Throwable t) {
            Throwable cause = t.getCause() != null ? t.getCause() : t;
            Log.w(TAG, "ContextualSearchManager.startContextualSearch failed: " + cause);
        }

        try {
            Class<?> smCls = Class.forName("android.os.ServiceManager");
            Method getService = smCls.getMethod("getService", String.class);
            Object binderObj = getService.invoke(null, "contextual_search");
            if (binderObj instanceof IBinder) {
                Class<?> stubCls = Class.forName("android.app.contextualsearch.IContextualSearchManager$Stub");
                Method asInterface = stubCls.getMethod("asInterface", IBinder.class);
                Object svc = asInterface.invoke(null, (IBinder) binderObj);
                if (svc != null) {
                    for (Method m : svc.getClass().getMethods()) {
                        if (!"startContextualSearch".equals(m.getName())) {
                            continue;
                        }
                        Class<?>[] params = m.getParameterTypes();
                        if (params.length == 2 && params[0] == int.class) {
                            m.invoke(svc, ENTRYPOINT_LONG_PRESS_NAV_HANDLE, null);
                            Log.i(TAG, "Triggered ContextualSearch via IContextualSearchManager (2-arg)");
                            return true;
                        }
                        if (params.length == 1 && params[0] == int.class) {
                            m.invoke(svc, ENTRYPOINT_LONG_PRESS_NAV_HANDLE);
                            Log.i(TAG, "Triggered ContextualSearch via IContextualSearchManager (1-arg)");
                            return true;
                        }
                    }
                }
            }
        } catch (Throwable t) {
            Throwable cause = t.getCause() != null ? t.getCause() : t;
            Log.e(TAG, "IContextualSearchManager binder fallback failed: " + cause);
        }
        return false;
    }

    private static Context resolveContext(Object navHandle) {
        if (navHandle instanceof View) {
            Context c = ((View) navHandle).getContext();
            if (c != null) {
                sNavBarContext = c;
                return c;
            }
        }
        Context cached = sNavBarContext;
        if (cached != null) {
            return cached;
        }
        try {
            Class<?> atCls = Class.forName("android.app.ActivityThread");
            Method currentApp = atCls.getMethod("currentApplication");
            Object app = currentApp.invoke(null);
            if (app instanceof Context) {
                sNavBarContext = (Context) app;
                return (Context) app;
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    private static boolean getBooleanField(Object target, String fieldName, boolean fallback) {
        Class<?> cls = target.getClass();
        while (cls != null) {
            try {
                Field f = cls.getDeclaredField(fieldName);
                f.setAccessible(true);
                return f.getBoolean(target);
            } catch (NoSuchFieldException ignored) {
                cls = cls.getSuperclass();
            } catch (Throwable t) {
                return fallback;
            }
        }
        return fallback;
    }

    private static boolean getStaticBooleanField(Object instance, String className,
            String fieldName, boolean fallback) {
        try {
            Class<?> cls = instance != null ? instance.getClass() : Class.forName(className);
            Field f = cls.getDeclaredField(fieldName);
            f.setAccessible(true);
            return f.getBoolean(null);
        } catch (Throwable t) {
            return fallback;
        }
    }
}
