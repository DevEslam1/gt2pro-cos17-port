package com.gt2pro.displaycolor;

import android.content.Context;
import android.provider.Settings;

/** Reads/writes Settings.Global state consumed by gt2pro_display_color.sh. */
final class DisplayColorStore {
    static final String KEY_ENABLED = "gt2pro_color_enabled";
    static final String KEY_RED = "gt2pro_color_red";
    static final String KEY_GREEN = "gt2pro_color_green";
    static final String KEY_BLUE = "gt2pro_color_blue";
    static final String KEY_SATURATION = "gt2pro_color_saturation";
    static final String KEY_GAMMA = "gt2pro_color_gamma";
    static final String KEY_TEMP = "gt2pro_color_temp";
    static final String KEY_MATRIX = "gt2pro_color_matrix";

    static final int DEF_RED = 100;
    static final int DEF_GREEN = 100;
    static final int DEF_BLUE = 100;
    static final int DEF_SATURATION = 100;
    static final int DEF_GAMMA = 100;
    static final int DEF_TEMP = 6500;

    static final int MIN_GAIN = 0;
    static final int MAX_GAIN = 200;
    static final int MIN_SATURATION = 0;
    static final int MAX_SATURATION = 200;
    static final int MIN_GAMMA = 50;
    static final int MAX_GAMMA = 200;
    static final int MIN_TEMP = 3000;
    static final int MAX_TEMP = 8500;
    static final int TEMP_STEP = 100;

    private DisplayColorStore() {
    }

    static int getInt(Context context, String key, int def, int min, int max) {
        try {
            String raw = Settings.Global.getString(context.getContentResolver(), key);
            if (raw == null) {
                return def;
            }
            int value = Integer.parseInt(raw.trim());
            if (value < min) {
                return min;
            }
            if (value > max) {
                return max;
            }
            return value;
        } catch (Throwable ignored) {
            return def;
        }
    }

    static boolean isEnabled(Context context) {
        try {
            String raw = Settings.Global.getString(context.getContentResolver(), KEY_ENABLED);
            return raw != null && "1".equals(raw.trim());
        } catch (Throwable ignored) {
            return false;
        }
    }

    static int getRed(Context context) {
        return getInt(context, KEY_RED, DEF_RED, MIN_GAIN, MAX_GAIN);
    }

    static int getGreen(Context context) {
        return getInt(context, KEY_GREEN, DEF_GREEN, MIN_GAIN, MAX_GAIN);
    }

    static int getBlue(Context context) {
        return getInt(context, KEY_BLUE, DEF_BLUE, MIN_GAIN, MAX_GAIN);
    }

    static int getSaturation(Context context) {
        return getInt(context, KEY_SATURATION, DEF_SATURATION, MIN_SATURATION, MAX_SATURATION);
    }

    static int getGamma(Context context) {
        return getInt(context, KEY_GAMMA, DEF_GAMMA, MIN_GAMMA, MAX_GAMMA);
    }

    static int getTemp(Context context) {
        return getInt(context, KEY_TEMP, DEF_TEMP, MIN_TEMP, MAX_TEMP);
    }

    static boolean save(Context context, boolean enabled, int red, int green, int blue,
                        int saturation, int gamma, int temp) {
        red = clamp(red, MIN_GAIN, MAX_GAIN);
        green = clamp(green, MIN_GAIN, MAX_GAIN);
        blue = clamp(blue, MIN_GAIN, MAX_GAIN);
        saturation = clamp(saturation, MIN_SATURATION, MAX_SATURATION);
        gamma = clamp(gamma, MIN_GAMMA, MAX_GAMMA);
        temp = clamp(temp, MIN_TEMP, MAX_TEMP);
        String matrix = enabled
                ? ColorMatrix.build(red, green, blue, saturation, gamma, temp)
                : ColorMatrix.IDENTITY;
        try {
            boolean ok = Settings.Global.putString(context.getContentResolver(),
                    KEY_ENABLED, enabled ? "1" : "0");
            ok &= Settings.Global.putString(context.getContentResolver(),
                    KEY_RED, String.valueOf(red));
            ok &= Settings.Global.putString(context.getContentResolver(),
                    KEY_GREEN, String.valueOf(green));
            ok &= Settings.Global.putString(context.getContentResolver(),
                    KEY_BLUE, String.valueOf(blue));
            ok &= Settings.Global.putString(context.getContentResolver(),
                    KEY_SATURATION, String.valueOf(saturation));
            ok &= Settings.Global.putString(context.getContentResolver(),
                    KEY_GAMMA, String.valueOf(gamma));
            ok &= Settings.Global.putString(context.getContentResolver(),
                    KEY_TEMP, String.valueOf(temp));
            ok &= Settings.Global.putString(context.getContentResolver(),
                    KEY_MATRIX, matrix);
            return ok;
        } catch (Throwable ignored) {
            return false;
        }
    }

    private static int clamp(int v, int lo, int hi) {
        return Math.max(lo, Math.min(hi, v));
    }
}
