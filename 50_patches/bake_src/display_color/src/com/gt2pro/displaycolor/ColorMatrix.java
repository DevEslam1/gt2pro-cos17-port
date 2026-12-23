package com.gt2pro.displaycolor;

import java.util.Locale;

/**
 * Builds a 4x4 column-major color matrix for SurfaceFlinger transaction 1015.
 *
 * Matrix combines:
 *   - color temperature (Tanner Helland approximation, 6500 K neutral)
 *   - per-channel RGB gains (KCAL-style direct multipliers)
 *   - gamma / mid-tone brightness approximation (2^(1 - gamma))
 *   - saturation around Rec.709 luma weights
 *
 * SurfaceFlinger reads the 16 floats as mat4 columns: m[col][row].
 * Out = Sat(saturation) * Diag(dr, dg, db) * In, with alpha identity.
 */
final class ColorMatrix {
    static final String IDENTITY =
            "1.000000 0.000000 0.000000 0.000000 "
            + "0.000000 1.000000 0.000000 0.000000 "
            + "0.000000 0.000000 1.000000 0.000000 "
            + "0.000000 0.000000 0.000000 1.000000";

    private ColorMatrix() {
    }

    static String build(int redPct, int greenPct, int bluePct,
                        int saturationPct, int gammaPct, int kelvin) {
        double[] k = kelvinToRgb(kelvin);
        double[] base = kelvinToRgb(6500);
        double kr = k[0] / base[0];
        double kg = k[1] / base[1];
        double kb = k[2] / base[2];
        if (kelvin <= 6500) {
            kr = clamp(kr, 0.0, 2.0);
            kg = clamp(kg, 0.0, 2.0);
            kb = clamp(kb, 0.0, 2.0);
        } else {
            // Amplify the cool side so high Kelvin shifts clearly toward blue.
            double amp = 2.5;
            kr = clamp(1.0 - (1.0 - kr) * amp, 0.0, 1.0);
            kg = clamp(1.0 - (1.0 - kg) * amp, 0.0, 1.0);
            kb = clamp(kb, 0.0, 2.0);
        }

        // gammaPct 100 => neutral. Lower brightens mid-tones, higher darkens.
        double gammaScale = Math.pow(2.0, 1.0 - (gammaPct / 100.0));
        double dr = clamp((redPct / 100.0) * kr * gammaScale, 0.0, 4.0);
        double dg = clamp((greenPct / 100.0) * kg * gammaScale, 0.0, 4.0);
        double db = clamp((bluePct / 100.0) * kb * gammaScale, 0.0, 4.0);

        double s = saturationPct / 100.0;
        double lr = 0.2126;
        double lg = 0.7152;
        double lb = 0.0722;

        // Saturation matrix S (row-major)
        double s00 = lr * (1.0 - s) + s;
        double s01 = lg * (1.0 - s);
        double s02 = lb * (1.0 - s);
        double s10 = lr * (1.0 - s);
        double s11 = lg * (1.0 - s) + s;
        double s12 = lb * (1.0 - s);
        double s20 = lr * (1.0 - s);
        double s21 = lg * (1.0 - s);
        double s22 = lb * (1.0 - s) + s;

        // A = S * Diag(dr, dg, db)
        double a00 = s00 * dr;
        double a01 = s01 * dg;
        double a02 = s02 * db;
        double a10 = s10 * dr;
        double a11 = s11 * dg;
        double a12 = s12 * db;
        double a20 = s20 * dr;
        double a21 = s21 * dg;
        double a22 = s22 * db;

        return String.format(Locale.US,
                "%.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f "
                + "%.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f",
                a00, a10, a20, 0.0,
                a01, a11, a21, 0.0,
                a02, a12, a22, 0.0,
                0.0, 0.0, 0.0, 1.0);
    }

    private static double[] kelvinToRgb(int kelvin) {
        double t = kelvin / 100.0;
        double r;
        if (t <= 66.0) {
            r = 1.0;
        } else {
            r = 329.698727446 * Math.pow(t - 60.0, -0.1332047592);
            r = clamp(r, 0.0, 255.0) / 255.0;
        }
        double g;
        if (t <= 66.0) {
            g = 99.4708025861 * Math.log(t) - 161.1195681661;
        } else {
            g = 288.1221695283 * Math.pow(t - 60.0, -0.0755148492);
        }
        g = clamp(g, 0.0, 255.0) / 255.0;
        double b;
        if (t >= 66.0) {
            b = 1.0;
        } else if (t <= 19.0) {
            b = 0.0;
        } else {
            b = 138.5177312231 * Math.log(t - 10.0) - 305.0447927307;
            b = clamp(b, 0.0, 255.0) / 255.0;
        }
        return new double[]{r, g, b};
    }

    private static double clamp(double v, double lo, double hi) {
        return Math.max(lo, Math.min(hi, v));
    }
}
