package com.android.internal.util.gt2pro;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;

import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;

/**
 * Per-app device identity spoofing inside framework.jar (no LSPosed required).
 * Instrumentation.newApplication calls set(context) before Application loads:
 * - Google Photos: Pixel XL (original-quality backup + Build.VERSION + IPackageManager feature overrides)
 * - Netflix: Pixel 6 (Widevine L1 whitelist)
 * - App Market, SAU, AIUnit & Gallery (com.heytap.market / com.oplus.sau / com.oplus.aiunit / com.coloros.gallery3d): Donor OnePlus 16 (PYB110 / OP64E1L1)
 * - Games: high-FPS gaming device profiles (RedMagic Nova, ROG6, Lenovo Y700, etc.)
 * - Runtime user overrides (non-system apps only):
 *     Settings.Global "gt2pro_app_identity" = "pkg=profile;pkg=real"
 *     Settings.Global "gt2pro_app_identity_custom_<pkg>" = "brand|manufacturer|device|product|model"
 */
public final class Gt2AppIdentity implements InvocationHandler {
    private static final String TAG = "Gt2AppIdentity";

    // BRAND, MANUFACTURER, DEVICE, PRODUCT, MODEL, FINGERPRINT, ID, TYPE, TAGS, BOARD, HARDWARE, DISPLAY (null = keep real value)
    private static final String[] PIXEL_6 = {
        "google", "Google", "oriole", "oriole", "Pixel 6",
        "google/oriole/oriole:13/TQ3A.230805.001/10316531:user/release-keys"
    };
    private static final String[] PIXEL_XL = {
        "google", "Google", "marlin", "marlin", "Pixel XL",
        "google/marlin/marlin:10/QP1A.191005.007.A3/5972272:user/release-keys",
        "QP1A.191005.007.A3", "user", "release-keys", "marlin", "marlin", "QP1A.191005.007.A3"
    };
    private static final String[] DONOR_OP16 = {
        "OnePlus", "OnePlus", "OP64E1L1", "PYB110", "PYB110", null
    };
    private static final String[] REDMAGIC_NOVA = { "nubia", "nubia", "NP03J", "NP03J", "NP03J", null };
    private static final String[] ROG6 = { "asus", "asus", "AI2201", null, "ASUS_AI2201", null };
    private static final String[] ROG6D = { "asus", "asus", "AI2203_C", null, "ASUS_AI2203_C", null };
    private static final String[] LENOVO_Y700 = { null, "lenovo", null, null, "Lenovo TB-9707F", null };
    private static final String[] OP8P = { null, "OnePlus", null, null, "IN2020", null };
    private static final String[] OP9P = { null, "OnePlus", null, null, "LE2123", null };
    private static final String[] MI11TP = { null, "Xiaomi", null, null, "2107113SI", null };
    private static final String[] MI13P = { "Xiaomi", "Xiaomi", null, null, "2210132C", null };
    private static final String[] POCO_F5 = { null, "Xiaomi", null, null, "23049PCD8G", null };
    private static final String[] BS4 = { null, "blackshark", null, null, "2SM-X706B", null };
    private static final String[] S24U = { "samsung", "samsung", null, null, "SM-S928B", null };

    private static final Object[][] GAMES = {
        { REDMAGIC_NOVA, new String[] {
            "com.netease.dfjsna",
            "com.tencent.ig",
            "com.pubg.imobile", "com.pubg.krmobile", "com.rekoo.pubgm", "com.tencent.tmgp.pubgmhd",
            "com.vng.pubgmobile",
            "com.tencent.tmgp.dfm",
        } },
        { ROG6, new String[] {
            "com.ea.gp.fifamobile", "com.gameloft.android.ANMP.GloftA9HM",
            "com.madfingergames.legends", "com.pearlabyss.blackdesertm", "com.pearlabyss.blackdesertm.gl"
        } },
        { ROG6D, new String[] { "com.proxima.dfm" } },
        { LENOVO_Y700, new String[] {
            "com.activision.callofduty.shooter", "com.garena.game.codm",
            "com.tencent.tmgp.kr.codm", "com.vng.codmvn"
        } },
        { OP8P, new String[] {
            "com.netease.lztgglobal", "com.riotgames.league.wildrift",
            "com.riotgames.league.wildrifttw", "com.riotgames.league.wildriftvn",
            "com.riotgames.league.teamfighttactics", "com.riotgames.league.teamfighttacticstw",
            "com.riotgames.league.teamfighttacticsvn"
        } },
        { OP9P, new String[] { "com.epicgames.fortnite", "com.epicgames.portal", "com.tencent.lolm" } },
        { MI11TP, new String[] {
            "com.ea.gp.apexlegendsmobilefps", "com.levelinfinite.hotta.gp",
            "com.supercell.clashofclans", "com.vng.mlbbvn"
        } },
        { MI13P, new String[] { "com.levelinfinite.sgameGlobal", "com.tencent.tmgp.sgame" } },
        { POCO_F5, new String[] { "com.dts.freefiremax", "com.dts.freefireth", "com.mobile.legends" } },
        { BS4, new String[] { "com.proximabeta.mf.uamo" } },
        { S24U, new String[] { "com.blizzard.diablo.immortal" } },
    };

    private static final String[] FIELDS = {
        "BRAND", "MANUFACTURER", "DEVICE", "PRODUCT", "MODEL", "FINGERPRINT",
        "ID", "TYPE", "TAGS", "BOARD", "HARDWARE", "DISPLAY"
    };

    private final Object mOrigPm;

    private Gt2AppIdentity(Object origPm) {
        this.mOrigPm = origPm;
    }

    @Override
    public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
        if ("hasSystemFeature".equals(method.getName()) && args != null && args.length > 0 && args[0] instanceof String) {
            String f = (String) args[0];
            if ("com.google.android.feature.PIXEL_EXPERIENCE".equals(f)
                    || "com.google.android.apps.photos.NEXUS_PRELOAD".equals(f)
                    || "com.google.android.apps.photos.nexus_preload".equals(f)
                    || "com.google.android.apps.photos.PIXEL_PRELOAD".equals(f)
                    || "com.google.android.apps.photos.PIXEL_2016_PRELOAD".equals(f)) {
                return Boolean.TRUE;
            }
        }
        try {
            return method.invoke(mOrigPm, args);
        } catch (InvocationTargetException e) {
            throw e.getCause() != null ? e.getCause() : e;
        }
    }

    public static void set(Context context) {
        if (context == null) return;
        String pkg = context.getPackageName();
        if (pkg == null) return;
        String[] id;
        String choice = userChoice(context, pkg);
        if ("real".equals(choice)) {
            Log.i(TAG, pkg + " -> real device (user)");
            return;
        }
        if (choice != null && (id = "custom".equals(choice) ? custom(context, pkg) : profile(choice)) != null) {
            // user-selected override
        } else if ("com.netflix.mediaclient".equals(pkg)) {
            id = PIXEL_6;
        } else if ("com.google.android.apps.photos".equals(pkg)) {
            id = PIXEL_XL;
        } else if ("com.heytap.market".equals(pkg)
                || "com.oplus.sau".equals(pkg)
                || "com.oplus.aiunit".equals(pkg)
                || "com.coloros.gallery3d".equals(pkg)) {
            id = DONOR_OP16;
        } else {
            id = gameProfile(pkg);
            if (id == null) return;
        }
        int applied = 0;
        for (int i = 0; i < id.length && i < FIELDS.length; i++) {
            if (id[i] == null) continue;
            try {
                setStatic(Build.class.getDeclaredField(FIELDS[i]), id[i]);
                applied++;
            } catch (Throwable t) {
                Log.e(TAG, "cannot set Build." + FIELDS[i], t);
                return;
            }
        }
        Log.i(TAG, pkg + " -> " + Build.MODEL + " (" + applied + " fields)");
        if (id == PIXEL_XL) {
            applyPixelXlExtras(context);
        }
    }

    private static void applyPixelXlExtras(Context context) {
        int verApplied = 0;
        String[][] verStrings = {
            { "RELEASE", "10" },
            { "INCREMENTAL", "5972272" },
            { "SDK", "29" },
            { "SECURITY_PATCH", "2019-10-06" },
        };
        for (String[] kv : verStrings) {
            try {
                setStatic(Build.VERSION.class.getDeclaredField(kv[0]), kv[1]);
                verApplied++;
            } catch (Throwable t) {
                Log.w(TAG, "cannot set Build.VERSION." + kv[0], t);
            }
        }
        try {
            setStaticInt(Build.VERSION.class.getDeclaredField("DEVICE_INITIAL_SDK_INT"), 25);
            verApplied++;
        } catch (Throwable t) {
            Log.w(TAG, "cannot set Build.VERSION.DEVICE_INITIAL_SDK_INT", t);
        }
        boolean pmWrapped = false;
        try {
            Class<?> atCls = Class.forName("android.app.ActivityThread");
            Class<?> ipmCls = Class.forName("android.content.pm.IPackageManager");
            atCls.getDeclaredMethod("getPackageManager").invoke(null);
            Field sPmF = atCls.getDeclaredField("sPackageManager");
            sPmF.setAccessible(true);
            Object origPm = sPmF.get(null);
            if (origPm != null && !Proxy.isProxyClass(origPm.getClass())) {
                Object proxy = Proxy.newProxyInstance(
                        ipmCls.getClassLoader(),
                        new Class<?>[] { ipmCls },
                        new Gt2AppIdentity(origPm));
                sPmF.set(null, proxy);
                pmWrapped = true;
                try {
                    Object pm = context.getPackageManager();
                    if (pm != null) {
                        Field mPmF = pm.getClass().getDeclaredField("mPM");
                        mPmF.setAccessible(true);
                        Object cur = mPmF.get(pm);
                        if (cur == origPm) {
                            mPmF.set(pm, proxy);
                        }
                    }
                } catch (Throwable t) {
                    Log.w(TAG, "cannot update mPM", t);
                }
            } else if (origPm != null) {
                pmWrapped = true;
            }
        } catch (Throwable t) {
            Log.w(TAG, "cannot wrap sPackageManager", t);
        }
        Log.i(TAG, "Pixel XL extras: VERSION=" + verApplied + "/5, pmProxy=" + pmWrapped);
    }

    private static String userChoice(Context context, String pkg) {
        try {
            ApplicationInfo ai = context.getApplicationInfo();
            if (ai == null || (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0) return null;
            String v = Settings.Global.getString(context.getContentResolver(), "gt2pro_app_identity");
            if (v == null || v.isEmpty()) return null;
            String key = pkg + "=";
            for (String e : v.split(";")) {
                if (e.startsWith(key)) return e.substring(key.length()).trim();
            }
        } catch (Throwable t) {
            Log.w(TAG, "user choice: " + t);
        }
        return null;
    }

    private static String[] custom(Context context, String pkg) {
        try {
            String v = Settings.Global.getString(context.getContentResolver(), "gt2pro_app_identity_custom_" + pkg);
            if (v == null) return null;
            String[] p = v.split("\\|", -1);
            if (p.length != 5) return null;
            String[] id = new String[FIELDS.length];
            boolean any = false;
            for (int i = 0; i < 5; i++) {
                String f = p[i].trim();
                if (f.isEmpty()) continue;
                if (f.length() > 64 || !f.matches("[\\x20-\\x7e]+")) return null;
                id[i] = f;
                any = true;
            }
            return any ? id : null;
        } catch (Throwable t) {
            Log.w(TAG, "custom identity: " + t);
            return null;
        }
    }

    static String[] profile(String k) {
        switch (k) {
            case "pixel6": return PIXEL_6;
            case "pixelxl": return PIXEL_XL;
            case "donor":
            case "op16": return DONOR_OP16;
            case "rm_nova": return REDMAGIC_NOVA;
            case "rog6": return ROG6;
            case "rog6d": return ROG6D;
            case "y700": return LENOVO_Y700;
            case "op8p": return OP8P;
            case "op9p": return OP9P;
            case "mi11tp": return MI11TP;
            case "mi13p": return MI13P;
            case "pocof5": return POCO_F5;
            case "bs4": return BS4;
            case "s24u": return S24U;
            default: return null;
        }
    }

    private static String[] gameProfile(String pkg) {
        for (Object[] g : GAMES) {
            for (String p : (String[]) g[1]) {
                if (p.equals(pkg)) return (String[]) g[0];
            }
        }
        return null;
    }

    private static void setStatic(Field f, Object value) throws Exception {
        Class<?> u = Class.forName("sun.misc.Unsafe");
        Field theUnsafe = u.getDeclaredField("theUnsafe");
        theUnsafe.setAccessible(true);
        Object unsafe = theUnsafe.get(null);
        long offset = ((Number) Field.class.getDeclaredMethod("getOffset").invoke(f)).longValue();
        u.getMethod("putObjectVolatile", Object.class, long.class, Object.class)
                .invoke(unsafe, f.getDeclaringClass(), offset, value);
    }

    private static void setStaticInt(Field f, int value) throws Exception {
        Class<?> u = Class.forName("sun.misc.Unsafe");
        Field theUnsafe = u.getDeclaredField("theUnsafe");
        theUnsafe.setAccessible(true);
        Object unsafe = theUnsafe.get(null);
        long offset = ((Number) Field.class.getDeclaredMethod("getOffset").invoke(f)).longValue();
        u.getMethod("putIntVolatile", Object.class, long.class, int.class)
                .invoke(unsafe, f.getDeclaringClass(), offset, value);
    }
}
