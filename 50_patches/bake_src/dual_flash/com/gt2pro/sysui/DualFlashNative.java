package com.gt2pro.sysui;

import android.content.BroadcastReceiver;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ClipDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;

import java.io.FileOutputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Locale;
import java.util.Set;
import java.util.WeakHashMap;

/**
 * Native ROM implementation of GT2 Pro dual PM8350C rear flash control
 * (Flash 1 / Flash 2 / Both, default Both, 1..100% smooth dimming, QS panel UI,
 * screen-off V gesture and power-key turn-off integration) directly inside SystemUI.
 *
 * Writes directly to the SELinux-labeled (vendor_sysfs_gt2pro_flash) PM8350C
 * LED brightness sysfs nodes, eliminating gt2pro_flashd, system_server bridge,
 * and LSPosed completely.
 */
public final class DualFlashNative {
    private static final String TAG = "GT2ProDualFlash";

    private static final String PROGRESS_RENDER_IMMEDIATE_CLASS =
            "com.oplus.systemui.qs.detail.flashlight.ProgressRenderMode$Immediate";

    private static final String GLOBAL_FLASH_MODE = "gt2pro_flash_mode";
    private static final String GLOBAL_FLASH_LEVEL = "gt2pro_flash_level";
    private static final String SECURE_FLASHLIGHT_ENABLED = "flashlight_enabled";
    private static final String FLASH_PANEL_TAG = "gt2pro_dual_flash_panel";

    private static final String ACTION_STOP_LOCK_FLASHLIGHT = "oplus.intent.action.STOP_LOCK_FLASHLIGHT";
    private static final String ACTION_GESTURE_CLOSE_FLASH = "com.oplus.flashlight.ACTION_CLOSE";

    private static final int FLASH_MODE_1 = 1;
    private static final int FLASH_MODE_2 = 2;
    private static final int FLASH_MODE_BOTH = 3;

    private static final int MIN_MA = 15;
    private static final int MAX_MA = 400;

    private static final String LED_BASE =
            "/sys/devices/platform/soc/c42d000.qcom,spmi/spmi-0/0-02/c42d000.qcom,spmi:qcom,pm8350c@2:qcom,flash_led@ee00/leds/";

    private static final String[] SWITCH_PATHS = {
            LED_BASE + "led:switch_0/brightness", // Flash 1: torch_0 + torch_3
            LED_BASE + "led:switch_1/brightness", // Flash 2: torch_1 + torch_2
            LED_BASE + "led:switch_2/brightness", // Both:    torch_0..3
    };

    private static final String[] TORCH_PATHS = {
            LED_BASE + "led:torch_0/brightness",
            LED_BASE + "led:torch_1/brightness",
            LED_BASE + "led:torch_2/brightness",
            LED_BASE + "led:torch_3/brightness",
    };

    private static final Object sLedLock = new Object();
    private static int sLedEnabled = -1;
    private static int sLedMode = -1;
    private static int sLedMa = -1;

    private static volatile Context sUiContext;
    private static volatile Object sFlashController;
    private static volatile boolean sFlashEnabled = false;
    private static volatile boolean sFlashAvailable = true;
    private static volatile int sFlashMode = FLASH_MODE_BOTH;
    private static volatile int sFlashLevel = 80;
    private static volatile boolean sFlashPrefsLoaded = false;
    private static volatile boolean sCamCallbackRegistered = false;
    private static volatile boolean sPowerStopReceiverRegistered = false;

    private static volatile boolean sExternalTorchActive = false;
    private static volatile String sExternalTorchCamId;

    private static final Object sFlashIpcLock = new Object();
    private static volatile Handler sFlashIpcHandler;
    private static volatile Handler sMainHandler;
    private static final Set<String> sRearFlashCamIds = Collections.synchronizedSet(new HashSet<String>());
    private static final WeakHashMap<Object, Boolean> sFlashTiles = new WeakHashMap<>();
    private static final WeakHashMap<View, FlashPanelHolder> sFlashPanels = new WeakHashMap<>();

    private static final Runnable sPendingLevelSaveRunnable = new Runnable() {
        @Override
        public void run() {
            Context ctx = getBestUiContext();
            if (ctx == null) return;
            try {
                Settings.Global.putInt(ctx.getContentResolver(), GLOBAL_FLASH_LEVEL, sFlashLevel);
            } catch (Throwable ignored) {
            }
        }
    };

    private static final Runnable sPendingLedWriteRunnable = new Runnable() {
        @Override
        public void run() {
            writeLedStateNow(sFlashEnabled, sFlashMode, sFlashLevel, false);
        }
    };

    private DualFlashNative() {}

    // ==================== Entrypoints called from SystemUI smali hooks ====================

    public static void onControllerInit(Object ctrl) {
        if (ctrl == null) return;
        sFlashController = ctrl;
        cacheContextFrom(ctrl);
        ensureFlashPrefsLoaded();
        unlockControllerState(ctrl);
        registerCameraAvailabilityWatcher(ctrl);
        registerPowerStopReceiver();
        refreshAllFlashTiles();
    }

    public static boolean isAvailable() {
        return sFlashAvailable;
    }

    public static boolean isEnabled() {
        return sFlashEnabled;
    }

    public static int getFlashLevel() {
        ensureFlashPrefsLoaded();
        return sFlashLevel;
    }

    public static void setFlashlight(Object ctrl, boolean enable) {
        if (ctrl != null) {
            sFlashController = ctrl;
            cacheContextFrom(ctrl);
        }
        applyDualFlashState(ctrl, enable, sFlashMode, sFlashLevel, false, false, false);
        if (!enable) {
            turnOffExternalTorchIfActive(ctrl);
        }
    }

    public static void setLevel(Object ctrl, int level) {
        if (ctrl != null) {
            sFlashController = ctrl;
            cacheContextFrom(ctrl);
        }
        int clamped = Math.max(1, Math.min(100, level));
        applyDualFlashState(ctrl, sFlashEnabled, sFlashMode, clamped, true, true, false);
    }

    public static void setFlashlightLevel(Object ctrl, int level) {
        if (ctrl != null) {
            sFlashController = ctrl;
            cacheContextFrom(ctrl);
        }
        if (level <= 0) {
            applyDualFlashState(ctrl, false, sFlashMode, sFlashLevel, false, false, false);
            turnOffExternalTorchIfActive(ctrl);
        } else {
            int clamped = Math.max(1, Math.min(100, level));
            applyDualFlashState(ctrl, true, sFlashMode, clamped, true, false, false);
        }
    }

    /**
     * Called by FlashlightControllerImpl$2.onTorchModeChanged(String cameraId, boolean enabled).
     * Bridges screen-off gestures (V gesture / OplusGestureUI FlashLightService) and external
     * torch toggles directly to the dual LED sysfs nodes using the default BOTH mode (3), while
     * keeping CameraManager torch state untouched so gesture & power-key off stay in sync.
     */
    public static void onExternalTorchChanged(Object ctrl, String camId, boolean enabled) {
        if (camId != null && !sRearFlashCamIds.isEmpty() && !sRearFlashCamIds.contains(camId)) {
            return;
        }
        if (ctrl != null) {
            sFlashController = ctrl;
            cacheContextFrom(ctrl);
        }
        ensureFlashPrefsLoaded();
        sFlashAvailable = true;
        if (enabled) {
            sExternalTorchActive = true;
            if (camId != null) {
                sExternalTorchCamId = camId;
            }
            // Force a clean switch reset over CameraManager's single-LED turn-on so BOTH LEDs engage cleanly.
            applyDualFlashState(ctrl, true, sFlashMode, sFlashLevel, false, false, true);
        } else {
            sExternalTorchActive = false;
            if (sFlashEnabled) {
                applyDualFlashState(ctrl, false, sFlashMode, sFlashLevel, false, false, false);
            } else {
                dispatchControllerAvailability(ctrl, true);
                refreshAllFlashTiles();
            }
        }
    }

    public static void onTorchUnavailable(Object ctrl, String camId) {
        if (camId != null && !sRearFlashCamIds.isEmpty() && !sRearFlashCamIds.contains(camId)) {
            return;
        }
        if (ctrl != null) {
            sFlashController = ctrl;
            cacheContextFrom(ctrl);
        }
        boolean wasActive = sFlashEnabled || sExternalTorchActive || (sLedEnabled == 1);
        sFlashAvailable = false;
        sExternalTorchActive = false;
        sFlashEnabled = false;
        if (wasActive) {
            getFlashIpcHandler().removeCallbacks(sPendingLedWriteRunnable);
            getFlashIpcHandler().post(new Runnable() {
                @Override
                public void run() {
                    writeLedStateNow(false, sFlashMode, sFlashLevel, true);
                }
            });
        } else {
            synchronized (sLedLock) {
                sLedEnabled = 0;
                sLedMa = 0;
            }
        }
        Object target = sFlashController != null ? sFlashController : ctrl;
        if (target != null) {
            try {
                setObjectField(target, "mFlashlightEnabled", Boolean.FALSE);
            } catch (Throwable ignored) {
            }
            dispatchControllerAvailability(target, false);
        }
        refreshAllFlashTiles();
        syncAllFlashPanels(false, sFlashMode, sFlashLevel);
    }

    public static int mapToLevel(float v) {
        if (v <= 0.0f) return 0;
        return Math.max(1, Math.min(100, (int) Math.ceil(v * 100.0f)));
    }

    public static Object mapFromLevel(int level) {
        int clamped = Math.max(0, Math.min(100, level));
        float v = clamped <= 0 ? 0.0f : Math.max(0.01f, Math.min(1.0f, clamped / 100.0f));
        try {
            ClassLoader cl = sFlashController != null
                    ? sFlashController.getClass().getClassLoader()
                    : DualFlashNative.class.getClassLoader();
            Class<?> pairCls = Class.forName("kotlin.Pair", false, cl);
            Constructor<?> ctor = pairCls.getConstructor(Object.class, Object.class);
            return ctor.newInstance(Float.valueOf(0.0f), Float.valueOf(v));
        } catch (Throwable t) {
            Log.w(TAG, "mapFromLevel kotlin.Pair fallback failed", t);
            return null;
        }
    }

    public static void afterTileUpdateState(Object tile, Object state) {
        if (tile == null) return;
        synchronized (sFlashTiles) {
            sFlashTiles.put(tile, Boolean.TRUE);
        }
        cacheContextFrom(tile);
        if (state == null) return;
        try {
            ensureFlashPrefsLoaded();
            setObjectField(state, "dualTarget", Boolean.TRUE);
            setObjectField(state, "value", Boolean.valueOf(sFlashEnabled));
            setIntField(state, "state", sFlashAvailable ? (sFlashEnabled ? 2 : 1) : 0);
            Context ctx = getTileContext(tile);
            String sub = formatModeSubtitle(ctx, sFlashEnabled, sFlashMode, sFlashLevel);
            setObjectField(state, "secondaryLabel", sub);
        } catch (Throwable ignored) {
        }
    }

    public static void onDetailInflate(Object detailObj) {
        if (detailObj instanceof ViewGroup) {
            attachOrUpdateFlashPanel((ViewGroup) detailObj);
        }
    }

    public static void onDetailRebuild(Object detailObj) {
        if (detailObj instanceof ViewGroup) {
            attachOrUpdateFlashPanel((ViewGroup) detailObj);
        }
    }

    public static void onDetailRenderSwitch(Object detailObj, boolean on) {
        if (detailObj instanceof ViewGroup) {
            syncFlashPanel((ViewGroup) detailObj, on, sFlashMode, sFlashLevel);
        }
    }

    public static void onDetailApplyProgress(Object detailObj, float v) {
        if (detailObj instanceof ViewGroup) {
            FlashPanelHolder holder;
            synchronized (sFlashPanels) {
                holder = sFlashPanels.get((View) detailObj);
            }
            if (holder != null && !holder.draggingSlider) {
                if (v > 0.0f) {
                    int lvl = Math.max(1, Math.min(100, Math.round(v * 100.0f)));
                    holder.sync(true, sFlashMode, lvl);
                } else {
                    holder.sync(false, sFlashMode, sFlashLevel);
                }
            }
        }
    }

    // ==================== Core state, direct sysfs LED writes & receivers ====================

    private static synchronized void ensureFlashPrefsLoaded() {
        if (sFlashPrefsLoaded) return;
        Context ctx = getBestUiContext();
        if (ctx == null) return;
        try {
            ContentResolver cr = ctx.getContentResolver();
            int mode = Settings.Global.getInt(cr, GLOBAL_FLASH_MODE, FLASH_MODE_BOTH);
            int level = Settings.Global.getInt(cr, GLOBAL_FLASH_LEVEL, 80);
            if (mode < FLASH_MODE_1 || mode > FLASH_MODE_BOTH) mode = FLASH_MODE_BOTH;
            if (level < 1 || level > 100) level = 80;
            sFlashMode = mode;
            sFlashLevel = level;
            sFlashPrefsLoaded = true;
        } catch (Throwable ignored) {
        }
    }

    private static void unlockControllerState(Object ctrl) {
        if (ctrl == null) return;
        try {
            setObjectField(ctrl, "mHasFlashlight", Boolean.TRUE);
            setObjectField(ctrl, "mTorchAvailable", Boolean.valueOf(sFlashAvailable));
            setObjectField(ctrl, "mLevelAdjustSupport", Boolean.TRUE);
            setIntField(ctrl, "mDefaultLevel", sFlashLevel);
            setIntField(ctrl, "mMemoryFlashlightLevel", sFlashLevel);
            setIntField(ctrl, "mFlashlightLevel", sFlashLevel);
            Object maxAtomic = getStaticObjectField(ctrl.getClass(), "mStrengthMaxLevel");
            if (maxAtomic instanceof java.util.concurrent.atomic.AtomicInteger) {
                ((java.util.concurrent.atomic.AtomicInteger) maxAtomic).set(100);
            }
        } catch (Throwable ignored) {
        }
    }

    private static void registerCameraAvailabilityWatcher(final Object ctrl) {
        if (sCamCallbackRegistered || ctrl == null) return;
        try {
            Object cmObj = getObjectField(ctrl, "mCameraManager");
            if (!(cmObj instanceof CameraManager)) return;
            final CameraManager cm = (CameraManager) cmObj;
            for (String id : cm.getCameraIdList()) {
                CameraCharacteristics cc = cm.getCameraCharacteristics(id);
                Boolean hasFlash = cc.get(CameraCharacteristics.FLASH_INFO_AVAILABLE);
                Integer facing = cc.get(CameraCharacteristics.LENS_FACING);
                if (Boolean.TRUE.equals(hasFlash)
                        && (facing == null || facing == CameraCharacteristics.LENS_FACING_BACK)) {
                    sRearFlashCamIds.add(id);
                }
            }
            if (sRearFlashCamIds.isEmpty()) {
                sRearFlashCamIds.add("0");
            }
            cm.registerAvailabilityCallback(new CameraManager.AvailabilityCallback() {
                @Override
                public void onCameraUnavailable(String cameraId) {
                    if (!sRearFlashCamIds.contains(cameraId)) return;
                    sFlashAvailable = false;
                    Object target = sFlashController != null ? sFlashController : ctrl;
                    if (sFlashEnabled) {
                        applyDualFlashState(target, false, sFlashMode, sFlashLevel, false, false, false);
                    } else {
                        dispatchControllerAvailability(target, false);
                    }
                    refreshAllFlashTiles();
                }

                @Override
                public void onCameraAvailable(String cameraId) {
                    if (!sRearFlashCamIds.contains(cameraId)) return;
                    sFlashAvailable = true;
                    Object target = sFlashController != null ? sFlashController : ctrl;
                    dispatchControllerAvailability(target, true);
                    refreshAllFlashTiles();
                }
            }, getFlashIpcHandler());
            sCamCallbackRegistered = true;
        } catch (Throwable t) {
            Log.w(TAG, "AvailabilityCallback registration warning", t);
        }
    }

    private static void registerPowerStopReceiver() {
        if (sPowerStopReceiverRegistered) return;
        Context ctx = getBestUiContext();
        if (ctx == null) return;
        try {
            IntentFilter filter = new IntentFilter();
            filter.addAction(ACTION_STOP_LOCK_FLASHLIGHT);
            filter.addAction(ACTION_GESTURE_CLOSE_FLASH);
            BroadcastReceiver rx = new BroadcastReceiver() {
                @Override
                public void onReceive(Context context, Intent intent) {
                    if (sFlashEnabled || sExternalTorchActive) {
                        Object ctrl = sFlashController;
                        applyDualFlashState(ctrl, false, sFlashMode, sFlashLevel, false, false, false);
                        turnOffExternalTorchIfActive(ctrl);
                    }
                }
            };
            ctx.registerReceiver(rx, filter, Context.RECEIVER_EXPORTED);
            sPowerStopReceiverRegistered = true;
        } catch (Throwable t) {
            Log.w(TAG, "PowerStopReceiver registration warning", t);
        }
    }

    private static void turnOffExternalTorchIfActive(Object ctrl) {
        if (!sExternalTorchActive) return;
        final String camId = sExternalTorchCamId;
        sExternalTorchActive = false;
        if (camId == null) return;
        try {
            Object target = ctrl != null ? ctrl : sFlashController;
            CameraManager cm = null;
            if (target != null) {
                Object cmObj = getObjectField(target, "mCameraManager");
                if (cmObj instanceof CameraManager) {
                    cm = (CameraManager) cmObj;
                }
            }
            if (cm == null) {
                Context ctx = getBestUiContext();
                if (ctx != null) {
                    cm = ctx.getSystemService(CameraManager.class);
                }
            }
            if (cm != null) {
                cm.setTorchMode(camId, false);
            }
        } catch (Throwable ignored) {
        }
    }

    private static void dispatchControllerAvailability(Object ctrl, boolean avail) {
        if (ctrl == null) return;
        try {
            setObjectField(ctrl, "mTorchAvailable", Boolean.valueOf(avail));
            callMethod(ctrl, "dispatchListeners", Integer.valueOf(0), Boolean.valueOf(avail));
        } catch (Throwable ignored) {
        }
    }

    private static void applyDualFlashState(
            Object ctrl,
            boolean enabled,
            int mode,
            int level,
            boolean saveLevel,
            boolean coalesceIpc,
            boolean forceReset) {
        ensureFlashPrefsLoaded();
        if (mode < FLASH_MODE_1 || mode > FLASH_MODE_BOTH) mode = FLASH_MODE_BOTH;
        if (level < 1) level = 1;
        if (level > 100) level = 100;

        boolean effectiveEnabled = enabled && sFlashAvailable;
        boolean enabledChanged = (sFlashEnabled != effectiveEnabled);
        boolean modeChanged = (sFlashMode != mode);
        boolean levelChanged = (sFlashLevel != level);

        sFlashEnabled = effectiveEnabled;
        sFlashMode = mode;
        sFlashLevel = level;

        Object targetCtrl = ctrl != null ? ctrl : sFlashController;
        if (targetCtrl != null) {
            try {
                setObjectField(targetCtrl, "mFlashlightEnabled", Boolean.valueOf(effectiveEnabled));
                setIntField(targetCtrl, "mFlashlightLevel", level);
                setIntField(targetCtrl, "mMemoryFlashlightLevel", level);
                setObjectField(targetCtrl, "mLevelAdjustSupport", Boolean.TRUE);
                if (enabledChanged) {
                    callMethod(targetCtrl, "dispatchListeners", Integer.valueOf(1), Boolean.valueOf(effectiveEnabled));
                }
                if (levelChanged || effectiveEnabled) {
                    callMethod(targetCtrl, "dispatchIntValueListeners", Integer.valueOf(2), Integer.valueOf(level));
                }
            } catch (Throwable ignored) {
            }
        }

        Handler ipc = getFlashIpcHandler();
        if (saveLevel && levelChanged) {
            ipc.removeCallbacks(sPendingLevelSaveRunnable);
            ipc.postDelayed(sPendingLevelSaveRunnable, coalesceIpc ? 120L : 0L);
        }
        if (modeChanged) {
            final int persistMode = mode;
            ipc.post(new Runnable() {
                @Override
                public void run() {
                    Context ctx = getBestUiContext();
                    if (ctx == null) return;
                    try {
                        Settings.Global.putInt(ctx.getContentResolver(), GLOBAL_FLASH_MODE, persistMode);
                    } catch (Throwable ignored) {
                    }
                }
            });
        }

        ipc.removeCallbacks(sPendingLedWriteRunnable);
        if (coalesceIpc && !forceReset) {
            ipc.postDelayed(sPendingLedWriteRunnable, 18L);
        } else {
            final boolean fOn = effectiveEnabled;
            final int fMode = mode;
            final int fLevel = level;
            final boolean fForce = forceReset;
            ipc.post(new Runnable() {
                @Override
                public void run() {
                    writeLedStateNow(fOn, fMode, fLevel, fForce);
                }
            });
        }

        refreshAllFlashTiles();
        syncAllFlashPanels(effectiveEnabled, mode, level);
    }

    private static void writeLedStateNow(boolean enabled, int mode, int level, boolean forceReset) {
        synchronized (sLedLock) {
            if (forceReset) {
                sLedEnabled = -1;
            }
            if (mode < FLASH_MODE_1 || mode > FLASH_MODE_BOTH) mode = FLASH_MODE_BOTH;
            if (level < 1) level = 1;
            if (level > 100) level = 100;

            if (!enabled) {
                if (sLedEnabled != 0) {
                    for (String sw : SWITCH_PATHS) writeSysfs(sw, "0");
                    for (String tr : TORCH_PATHS) writeSysfs(tr, "0");
                    sLedEnabled = 0;
                    sLedMa = 0;
                }
                sLedMode = mode;
            } else {
                int targetMa = MIN_MA + ((level - 1) * (MAX_MA - MIN_MA)) / 99;
                if (!(sLedEnabled == 1 && sLedMode == mode && sLedMa == targetMa)) {
                    boolean needSwitchReset = (sLedEnabled != 1 || sLedMode != mode);
                    if (needSwitchReset) {
                        for (String sw : SWITCH_PATHS) writeSysfs(sw, "0");
                        for (String tr : TORCH_PATHS) writeSysfs(tr, "0");
                    }
                    String maStr = Integer.toString(targetMa);
                    if (mode == FLASH_MODE_1) {
                        writeSysfs(TORCH_PATHS[0], maStr);
                        writeSysfs(TORCH_PATHS[3], maStr);
                        if (needSwitchReset) writeSysfs(SWITCH_PATHS[0], "1");
                    } else if (mode == FLASH_MODE_2) {
                        writeSysfs(TORCH_PATHS[1], maStr);
                        writeSysfs(TORCH_PATHS[2], maStr);
                        if (needSwitchReset) writeSysfs(SWITCH_PATHS[1], "1");
                    } else {
                        for (String tr : TORCH_PATHS) writeSysfs(tr, maStr);
                        if (needSwitchReset) writeSysfs(SWITCH_PATHS[2], "1");
                    }
                    sLedEnabled = 1;
                    sLedMode = mode;
                    sLedMa = targetMa;
                }
            }
        }

        Context ctx = getBestUiContext();
        if (ctx != null) {
            try {
                Settings.Secure.putInt(ctx.getContentResolver(), SECURE_FLASHLIGHT_ENABLED, enabled ? 1 : 0);
            } catch (Throwable ignored) {
            }
        }
    }

    private static void writeSysfs(String path, String value) {
        try (FileOutputStream fos = new FileOutputStream(path, false)) {
            fos.write(value.getBytes(StandardCharsets.US_ASCII));
            fos.flush();
        } catch (Throwable t) {
            Log.w(TAG, "writeSysfs failed (" + path + "=" + value + "): " + t.getMessage());
        }
    }

    private static Handler getFlashIpcHandler() {
        Handler h = sFlashIpcHandler;
        if (h == null) {
            synchronized (sFlashIpcLock) {
                h = sFlashIpcHandler;
                if (h == null) {
                    HandlerThread ht = new HandlerThread("gt2pro_flash_ui_ipc");
                    ht.start();
                    h = new Handler(ht.getLooper());
                    sFlashIpcHandler = h;
                }
            }
        }
        return h;
    }

    private static Handler getMainHandler() {
        Handler h = sMainHandler;
        if (h == null) {
            h = new Handler(Looper.getMainLooper());
            sMainHandler = h;
        }
        return h;
    }

    private static void cacheContextFrom(Object obj) {
        if (sUiContext != null || obj == null) return;
        try {
            if (obj instanceof View) {
                Context c = ((View) obj).getContext();
                if (c != null) {
                    sUiContext = c.getApplicationContext() != null ? c.getApplicationContext() : c;
                    return;
                }
            }
            Object cObj = getObjectField(obj, "mContext");
            if (cObj instanceof Context) {
                Context c = (Context) cObj;
                sUiContext = c.getApplicationContext() != null ? c.getApplicationContext() : c;
            }
        } catch (Throwable ignored) {
        }
    }

    private static Context getBestUiContext() {
        if (sUiContext != null) return sUiContext;
        try {
            Class<?> atCls = Class.forName("android.app.ActivityThread");
            Method m = atCls.getMethod("currentApplication");
            Object app = m.invoke(null);
            if (app instanceof Context) {
                Context c = ((Context) app).getApplicationContext();
                sUiContext = c != null ? c : (Context) app;
                return sUiContext;
            }
        } catch (Throwable ignored) {
        }
        return null;
    }

    private static Context getTileContext(Object tile) {
        try {
            Object ctx = getObjectField(tile, "mContext");
            if (ctx instanceof Context) return (Context) ctx;
        } catch (Throwable ignored) {
        }
        return getBestUiContext();
    }

    // ==================== QS Tile & Detail Panel UI ====================

    private static boolean isArabicLocale(Context ctx) {
        try {
            Locale loc = ctx != null
                    ? ctx.getResources().getConfiguration().getLocales().get(0)
                    : Locale.getDefault();
            return loc != null && "ar".equalsIgnoreCase(loc.getLanguage());
        } catch (Throwable ignored) {
            return false;
        }
    }

    private static String getModeName(Context ctx, int mode) {
        boolean ar = isArabicLocale(ctx);
        if (mode == FLASH_MODE_1) return ar ? "فلاش 1" : "Flash 1";
        if (mode == FLASH_MODE_2) return ar ? "فلاش 2" : "Flash 2";
        return ar ? "الاثنان" : "Both";
    }

    private static String formatModeSubtitle(Context ctx, boolean on, int mode, int level) {
        String name = getModeName(ctx, mode);
        if (!sFlashAvailable) {
            return isArabicLocale(ctx) ? "قيد استخدام الكاميرا" : "In camera use";
        }
        if (on) {
            return name + " · " + level + "%";
        }
        return name;
    }

    private static void refreshAllFlashTiles() {
        getMainHandler().post(new Runnable() {
            @Override
            public void run() {
                synchronized (sFlashTiles) {
                    Iterator<Object> it = sFlashTiles.keySet().iterator();
                    while (it.hasNext()) {
                        Object tile = it.next();
                        if (tile == null) continue;
                        try {
                            callMethod(tile, "refreshState");
                        } catch (Throwable ignored) {
                        }
                    }
                }
            }
        });
    }

    private static void syncAllFlashPanels(final boolean enabled, final int mode, final int level) {
        getMainHandler().post(new Runnable() {
            @Override
            public void run() {
                synchronized (sFlashPanels) {
                    for (FlashPanelHolder holder : sFlashPanels.values()) {
                        if (holder != null && !holder.draggingSlider) {
                            holder.sync(enabled, mode, level);
                        }
                    }
                }
            }
        });
    }

    private static void syncFlashPanel(ViewGroup detailView, boolean enabled, int mode, int level) {
        FlashPanelHolder holder;
        synchronized (sFlashPanels) {
            holder = sFlashPanels.get(detailView);
        }
        if (holder != null && !holder.draggingSlider) {
            holder.sync(enabled, mode, level);
        }
    }

    private static void attachOrUpdateFlashPanel(final ViewGroup detailView) {
        if (detailView == null) return;
        cacheContextFrom(detailView);
        try {
            ensureFlashPrefsLoaded();

            FlashPanelHolder holder;
            View existing = detailView.findViewWithTag(FLASH_PANEL_TAG);
            synchronized (sFlashPanels) {
                holder = sFlashPanels.get(detailView);
            }

            if (existing != null && holder != null) {
                holder.updateOrientationLayout(detailView);
                holder.sync(sFlashEnabled, sFlashMode, sFlashLevel);
                return;
            }

            if (existing != null) {
                detailView.removeView(existing);
            }

            holder = new FlashPanelHolder(detailView);
            synchronized (sFlashPanels) {
                sFlashPanels.put(detailView, holder);
            }
            holder.sync(sFlashEnabled, sFlashMode, sFlashLevel);
        } catch (Throwable t) {
            Log.w(TAG, "attachOrUpdateFlashPanel error", t);
        }
    }

    private static final class FlashPanelHolder {
        final ViewGroup detailView;
        final LinearLayout root;
        final TextView titleView;
        final TextView percentBadge;
        final SeekBar seekBar;
        final TextView btnFlash1;
        final TextView btnBoth;
        final TextView btnFlash2;
        boolean draggingSlider = false;
        boolean internalUpdate = false;

        FlashPanelHolder(final ViewGroup parent) {
            this.detailView = parent;
            final Context ctx = parent.getContext();
            final boolean ar = isArabicLocale(ctx);

            root = new LinearLayout(ctx);
            root.setTag(FLASH_PANEL_TAG);
            root.setOrientation(LinearLayout.VERTICAL);
            root.setClickable(true);
            root.setFocusable(true);
            root.setElevation(dp(ctx, 8));

            GradientDrawable cardBg = new GradientDrawable();
            cardBg.setColor(0xD81B1E24);
            cardBg.setCornerRadius(dp(ctx, 22));
            cardBg.setStroke(dp(ctx, 1), 0x33FFFFFF);
            root.setBackground(cardBg);

            LinearLayout header = new LinearLayout(ctx);
            header.setOrientation(LinearLayout.HORIZONTAL);
            header.setGravity(Gravity.CENTER_VERTICAL);

            titleView = new TextView(ctx);
            titleView.setText(ar ? "قوة الفلاش" : "Brightness");
            titleView.setTextColor(0xFFF2F4F8);
            titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
            titleView.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
            header.addView(titleView, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

            percentBadge = new TextView(ctx);
            percentBadge.setTextColor(0xFFFFD54F);
            percentBadge.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            percentBadge.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
            percentBadge.setPadding(dp(ctx, 10), dp(ctx, 3), dp(ctx, 10), dp(ctx, 3));
            GradientDrawable badgeBg = new GradientDrawable();
            badgeBg.setColor(0x2EFFD54F);
            badgeBg.setCornerRadius(dp(ctx, 10));
            badgeBg.setStroke(1, 0x44FFD54F);
            percentBadge.setBackground(badgeBg);
            header.addView(percentBadge, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            root.addView(header);

            seekBar = new SeekBar(ctx);
            seekBar.setMax(99);
            seekBar.setSplitTrack(false);
            styleSeekBar(ctx, seekBar);
            LinearLayout.LayoutParams sbLp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            sbLp.topMargin = dp(ctx, 8);
            sbLp.bottomMargin = dp(ctx, 10);
            root.addView(seekBar, sbLp);

            seekBar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
                @Override
                public void onStartTrackingTouch(SeekBar sb) {
                    draggingSlider = true;
                }

                @Override
                public void onProgressChanged(SeekBar sb, int progress, boolean fromUser) {
                    if (internalUpdate || !fromUser) return;
                    int lvl = Math.max(1, Math.min(100, progress + 1));
                    percentBadge.setText(lvl + "%");
                    applyDualFlashState(sFlashController, true, sFlashMode, lvl, true, true, false);
                    pushVisualProgressToCard(lvl / 100.0f);
                }

                @Override
                public void onStopTrackingTouch(SeekBar sb) {
                    draggingSlider = false;
                    int lvl = Math.max(1, Math.min(100, sb.getProgress() + 1));
                    applyDualFlashState(sFlashController, true, sFlashMode, lvl, true, false, false);
                }
            });

            LinearLayout segRow = new LinearLayout(ctx);
            segRow.setOrientation(LinearLayout.HORIZONTAL);
            segRow.setPadding(dp(ctx, 4), dp(ctx, 4), dp(ctx, 4), dp(ctx, 4));
            GradientDrawable segBg = new GradientDrawable();
            segBg.setColor(0x1EFFFFFF);
            segBg.setCornerRadius(dp(ctx, 15));
            segRow.setBackground(segBg);

            btnFlash1 = createModeButton(ctx, ar ? "فلاش 1" : "Flash 1", FLASH_MODE_1);
            btnBoth = createModeButton(ctx, ar ? "الاثنان" : "Both", FLASH_MODE_BOTH);
            btnFlash2 = createModeButton(ctx, ar ? "فلاش 2" : "Flash 2", FLASH_MODE_2);

            LinearLayout.LayoutParams btnLp1 = new LinearLayout.LayoutParams(0, dp(ctx, 34), 1f);
            LinearLayout.LayoutParams btnLp2 = new LinearLayout.LayoutParams(0, dp(ctx, 34), 1f);
            btnLp2.setMarginStart(dp(ctx, 4));
            LinearLayout.LayoutParams btnLp3 = new LinearLayout.LayoutParams(0, dp(ctx, 34), 1f);
            btnLp3.setMarginStart(dp(ctx, 4));

            segRow.addView(btnFlash1, btnLp1);
            segRow.addView(btnBoth, btnLp2);
            segRow.addView(btnFlash2, btnLp3);
            root.addView(segRow);

            parent.addView(root);
            updateOrientationLayout(parent);
        }

        private TextView createModeButton(final Context ctx, String label, final int targetMode) {
            TextView tv = new TextView(ctx);
            tv.setText(label);
            tv.setGravity(Gravity.CENTER);
            tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            tv.setSingleLine(true);
            tv.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    v.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
                    applyDualFlashState(sFlashController, true, targetMode, sFlashLevel, false, false, false);
                    pushVisualProgressToCard(sFlashLevel / 100.0f);
                }
            });
            return tv;
        }

        void updateOrientationLayout(ViewGroup parent) {
            Context ctx = parent.getContext();
            boolean isLand = getBooleanFieldSafe(parent, "mIsLandscape", false);
            if (!isLand) {
                adjustSpacerHeight(parent, ctx, "top_spacer", dp(ctx, 14));
                adjustSpacerHeight(parent, ctx, "middle_spacer", dp(ctx, 18));
                adjustSpacerHeight(parent, ctx, "bottom_spacer", dp(ctx, 152));
            }
            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                    dp(ctx, isLand ? 300 : 328),
                    ViewGroup.LayoutParams.WRAP_CONTENT);
            lp.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
            lp.bottomMargin = dp(ctx, isLand ? 8 : 22);
            root.setPadding(dp(ctx, 16), dp(ctx, isLand ? 10 : 12), dp(ctx, 16), dp(ctx, isLand ? 10 : 12));
            root.setLayoutParams(lp);
            root.bringToFront();
        }

        private static void adjustSpacerHeight(ViewGroup parent, Context ctx, String idName, int heightPx) {
            try {
                int id = ctx.getResources().getIdentifier(idName, "id", "com.android.systemui");
                if (id == 0) return;
                View spacer = parent.findViewById(id);
                if (spacer != null && spacer.getLayoutParams() != null) {
                    ViewGroup.LayoutParams slp = spacer.getLayoutParams();
                    slp.height = heightPx;
                    spacer.setLayoutParams(slp);
                }
            } catch (Throwable ignored) {
            }
        }

        void sync(boolean enabled, int mode, int level) {
            internalUpdate = true;
            try {
                int clamped = Math.max(1, Math.min(100, level));
                if (seekBar.getProgress() != clamped - 1) {
                    seekBar.setProgress(clamped - 1);
                }
                percentBadge.setText(clamped + "%");
                percentBadge.setAlpha(enabled ? 1.0f : 0.6f);
                styleModePill(btnFlash1, mode == FLASH_MODE_1, enabled);
                styleModePill(btnBoth, mode == FLASH_MODE_BOTH, enabled);
                styleModePill(btnFlash2, mode == FLASH_MODE_2, enabled);
            } finally {
                internalUpdate = false;
            }
        }

        private void pushVisualProgressToCard(float v) {
            try {
                Class<?> modeCls = Class.forName(
                        PROGRESS_RENDER_IMMEDIATE_CLASS, false, detailView.getClass().getClassLoader());
                Object modeInst = getStaticObjectField(modeCls, "INSTANCE");
                if (modeInst != null) {
                    callMethod(detailView, "applyProgressToUi",
                            Float.valueOf(0.0f), Float.valueOf(v), modeInst);
                    callMethod(detailView, "renderSwitchState", Boolean.TRUE);
                }
            } catch (Throwable ignored) {
            }
        }

        private void styleModePill(TextView btn, boolean selected, boolean on) {
            Context ctx = btn.getContext();
            GradientDrawable bg = new GradientDrawable();
            bg.setCornerRadius(dp(ctx, 11));
            if (selected) {
                bg.setColor(on ? 0xFFF5B400 : 0x4DFFCA28);
                bg.setStroke(on ? 0 : 1, 0x80FFD54F);
                btn.setTextColor(on ? 0xFF14161A : 0xFFFFE082);
                btn.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
            } else {
                bg.setColor(Color.TRANSPARENT);
                btn.setTextColor(0xB8FFFFFF);
                btn.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
            }
            btn.setBackground(bg);
        }

        private static void styleSeekBar(Context ctx, SeekBar sb) {
            GradientDrawable trackBg = new GradientDrawable();
            trackBg.setColor(0x38FFFFFF);
            trackBg.setCornerRadius(dp(ctx, 5));

            GradientDrawable fillShape = new GradientDrawable(
                    GradientDrawable.Orientation.LEFT_RIGHT,
                    new int[]{0xFFFFB300, 0xFFFFE082});
            fillShape.setCornerRadius(dp(ctx, 5));
            ClipDrawable progressClip = new ClipDrawable(fillShape, Gravity.START, ClipDrawable.HORIZONTAL);

            LayerDrawable layer = new LayerDrawable(new Drawable[]{trackBg, progressClip});
            layer.setId(0, android.R.id.background);
            layer.setId(1, android.R.id.progress);
            sb.setProgressDrawable(layer);

            GradientDrawable thumb = new GradientDrawable();
            thumb.setShape(GradientDrawable.OVAL);
            thumb.setSize(dp(ctx, 20), dp(ctx, 20));
            thumb.setColor(0xFFFFFFFF);
            thumb.setStroke(dp(ctx, 2), 0xFFF5B400);
            sb.setThumb(thumb);
            sb.setThumbOffset(dp(ctx, 4));
            sb.setPadding(dp(ctx, 10), dp(ctx, 6), dp(ctx, 10), dp(ctx, 6));
            sb.setMinHeight(dp(ctx, 26));
        }

        private static int dp(Context ctx, int value) {
            return Math.round(TypedValue.applyDimension(
                    TypedValue.COMPLEX_UNIT_DIP, value, ctx.getResources().getDisplayMetrics()));
        }
    }

    // ==================== Lightweight reflection helpers ====================

    private static Field findField(Class<?> cls, String name) {
        Class<?> c = cls;
        while (c != null) {
            try {
                Field f = c.getDeclaredField(name);
                f.setAccessible(true);
                return f;
            } catch (NoSuchFieldException ignored) {
                c = c.getSuperclass();
            }
        }
        return null;
    }

    private static Object getObjectField(Object obj, String name) {
        if (obj == null) return null;
        try {
            Field f = findField(obj.getClass(), name);
            return f != null ? f.get(obj) : null;
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static void setObjectField(Object obj, String name, Object val) {
        if (obj == null) return;
        try {
            Field f = findField(obj.getClass(), name);
            if (f != null) f.set(obj, val);
        } catch (Throwable ignored) {
        }
    }

    private static void setIntField(Object obj, String name, int val) {
        if (obj == null) return;
        try {
            Field f = findField(obj.getClass(), name);
            if (f != null) f.setInt(obj, val);
        } catch (Throwable ignored) {
        }
    }

    private static Object getStaticObjectField(Class<?> cls, String name) {
        if (cls == null) return null;
        try {
            Field f = findField(cls, name);
            return f != null ? f.get(null) : null;
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static boolean getBooleanFieldSafe(Object obj, String field, boolean def) {
        Object val = getObjectField(obj, field);
        return val instanceof Boolean ? (Boolean) val : def;
    }

    private static Object callMethod(Object target, String name, Object... args) {
        if (target == null) return null;
        int argc = args == null ? 0 : args.length;
        Class<?> c = target.getClass();
        while (c != null) {
            for (Method m : c.getDeclaredMethods()) {
                if (!m.getName().equals(name)) continue;
                Class<?>[] pt = m.getParameterTypes();
                if (pt.length != argc) continue;
                if (paramsMatch(pt, args)) {
                    try {
                        m.setAccessible(true);
                        return m.invoke(target, args);
                    } catch (Throwable ignored) {
                    }
                }
            }
            c = c.getSuperclass();
        }
        return null;
    }

    private static boolean paramsMatch(Class<?>[] pt, Object[] args) {
        for (int i = 0; i < pt.length; i++) {
            Class<?> p = pt[i];
            Object a = args[i];
            if (a == null) {
                if (p.isPrimitive()) return false;
                continue;
            }
            Class<?> ac = a.getClass();
            if (p.isPrimitive()) {
                if (p == int.class && ac == Integer.class) continue;
                if (p == boolean.class && ac == Boolean.class) continue;
                if (p == float.class && ac == Float.class) continue;
                if (p == long.class && ac == Long.class) continue;
                if (p == double.class && ac == Double.class) continue;
                return false;
            }
            if (!p.isAssignableFrom(ac)) return false;
        }
        return true;
    }
}
