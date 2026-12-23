package com.gt2pro.displaycolor;

import android.app.Activity;
import android.graphics.Insets;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    private interface ValueListener {
        void onValue(int value);
    }

    private static final class Slider {
        SeekBar bar;
        TextView value;
    }

    private boolean suppress;
    private Switch enableSwitch;
    private TextView statusView;

    private int red;
    private int green;
    private int blue;
    private int saturation;
    private int gamma;
    private int temp;

    private Slider redSlider;
    private Slider greenSlider;
    private Slider blueSlider;
    private Slider satSlider;
    private Slider gammaSlider;
    private Slider tempSlider;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("Display Color");

        float density = getResources().getDisplayMetrics().density;
        int pad = Math.round(20 * density);

        ScrollView scroll = new ScrollView(this);
        scroll.setOnApplyWindowInsetsListener((v, insets) -> {
            Insets bars = insets.getInsets(WindowInsets.Type.systemBars());
            v.setPadding(0, bars.top, 0, bars.bottom);
            return insets;
        });

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(pad, pad, pad, pad);
        scroll.addView(root);

        TextView title = new TextView(this);
        title.setText("Display color controls");
        title.setTextSize(24);
        root.addView(title);

        TextView note = new TextView(this);
        note.setText("KCAL-style RGB gain, gamma, saturation and color temperature applied "
                + "as a compositor color transform. Works alongside Oplus color modes and the "
                + "Direct Backlight path without touching the kernel. Changes apply within about "
                + "2 seconds and persist across reboots.");
        note.setTextSize(13);
        note.setPadding(0, Math.round(6 * density), 0, Math.round(16 * density));
        root.addView(note);

        enableSwitch = new Switch(this);
        enableSwitch.setText("Enable custom color transform");
        enableSwitch.setTextSize(17);
        enableSwitch.setPadding(0, Math.round(4 * density), 0, Math.round(12 * density));
        root.addView(enableSwitch);

        redSlider = addSlider(root, density, "Red gain", DisplayColorStore.MIN_GAIN,
                DisplayColorStore.MAX_GAIN, 1, v -> {
                    red = v;
                    redSlider.value.setText(v + "%");
                    saveIfReady();
                });
        greenSlider = addSlider(root, density, "Green gain", DisplayColorStore.MIN_GAIN,
                DisplayColorStore.MAX_GAIN, 1, v -> {
                    green = v;
                    greenSlider.value.setText(v + "%");
                    saveIfReady();
                });
        blueSlider = addSlider(root, density, "Blue gain", DisplayColorStore.MIN_GAIN,
                DisplayColorStore.MAX_GAIN, 1, v -> {
                    blue = v;
                    blueSlider.value.setText(v + "%");
                    saveIfReady();
                });
        satSlider = addSlider(root, density, "Saturation", DisplayColorStore.MIN_SATURATION,
                DisplayColorStore.MAX_SATURATION, 1, v -> {
                    saturation = v;
                    satSlider.value.setText(v + "%");
                    saveIfReady();
                });
        gammaSlider = addSlider(root, density, "Gamma / mid-tone (100% = neutral)",
                DisplayColorStore.MIN_GAMMA, DisplayColorStore.MAX_GAMMA, 1, v -> {
                    gamma = v;
                    gammaSlider.value.setText(v + "%");
                    saveIfReady();
                });
        tempSlider = addSlider(root, density, "Color temperature", DisplayColorStore.MIN_TEMP,
                DisplayColorStore.MAX_TEMP, DisplayColorStore.TEMP_STEP, v -> {
                    temp = v;
                    tempSlider.value.setText(v + " K");
                    saveIfReady();
                });

        Button reset = new Button(this);
        reset.setText("Reset to defaults");
        reset.setAllCaps(false);
        reset.setPadding(0, Math.round(12 * density), 0, Math.round(12 * density));
        reset.setOnClickListener(v -> resetDefaults());
        root.addView(reset);

        statusView = new TextView(this);
        statusView.setTextSize(13);
        statusView.setPadding(0, Math.round(12 * density), 0, 0);
        root.addView(statusView);

        enableSwitch.setOnCheckedChangeListener((buttonView, isChecked) -> {
            if (!suppress) {
                save();
            }
        });

        setContentView(scroll);
        refreshFromSettings();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshFromSettings();
    }

    private Slider addSlider(LinearLayout root, float density, String label,
                             int min, int max, int step, ValueListener listener) {
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setPadding(0, Math.round(8 * density), 0, 0);

        TextView labelView = new TextView(this);
        labelView.setText(label);
        labelView.setTextSize(15);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        header.addView(labelView, lp);

        TextView valueView = new TextView(this);
        valueView.setTextSize(15);
        valueView.setGravity(Gravity.END);
        header.addView(valueView);
        root.addView(header);

        SeekBar bar = new SeekBar(this);
        int steps = (max - min) / step;
        bar.setMax(steps);
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                listener.onValue(min + progress * step);
            }

            @Override
            public void onStartTrackingTouch(SeekBar seekBar) {
            }

            @Override
            public void onStopTrackingTouch(SeekBar seekBar) {
            }
        });
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        root.addView(bar, blp);

        Slider holder = new Slider();
        holder.bar = bar;
        holder.value = valueView;
        return holder;
    }

    private void refreshFromSettings() {
        suppress = true;
        boolean enabled = DisplayColorStore.isEnabled(this);
        red = DisplayColorStore.getRed(this);
        green = DisplayColorStore.getGreen(this);
        blue = DisplayColorStore.getBlue(this);
        saturation = DisplayColorStore.getSaturation(this);
        gamma = DisplayColorStore.getGamma(this);
        temp = DisplayColorStore.getTemp(this);

        enableSwitch.setChecked(enabled);
        redSlider.bar.setProgress(red - DisplayColorStore.MIN_GAIN);
        greenSlider.bar.setProgress(green - DisplayColorStore.MIN_GAIN);
        blueSlider.bar.setProgress(blue - DisplayColorStore.MIN_GAIN);
        satSlider.bar.setProgress(saturation - DisplayColorStore.MIN_SATURATION);
        gammaSlider.bar.setProgress(gamma - DisplayColorStore.MIN_GAMMA);
        tempSlider.bar.setProgress((temp - DisplayColorStore.MIN_TEMP)
                / DisplayColorStore.TEMP_STEP);
        redSlider.value.setText(red + "%");
        greenSlider.value.setText(green + "%");
        blueSlider.value.setText(blue + "%");
        satSlider.value.setText(saturation + "%");
        gammaSlider.value.setText(gamma + "%");
        tempSlider.value.setText(temp + " K");
        statusView.setText(enabled
                ? "Custom color transform is enabled."
                : "Custom color transform is off (neutral matrix).");
        suppress = false;
    }

    private void saveIfReady() {
        if (!suppress) {
            save();
        }
    }

    private void save() {
        boolean enabled = enableSwitch.isChecked();
        boolean ok = DisplayColorStore.save(this, enabled, red, green, blue,
                saturation, gamma, temp);
        statusView.setText(ok
                ? (enabled ? "Applied within about 2 seconds."
                           : "Disabled; neutral matrix restored.")
                : "Could not write settings (WRITE_SECURE_SETTINGS missing)");
    }

    private void resetDefaults() {
        suppress = true;
        enableSwitch.setChecked(false);
        red = DisplayColorStore.DEF_RED;
        green = DisplayColorStore.DEF_GREEN;
        blue = DisplayColorStore.DEF_BLUE;
        saturation = DisplayColorStore.DEF_SATURATION;
        gamma = DisplayColorStore.DEF_GAMMA;
        temp = DisplayColorStore.DEF_TEMP;
        redSlider.bar.setProgress(red - DisplayColorStore.MIN_GAIN);
        greenSlider.bar.setProgress(green - DisplayColorStore.MIN_GAIN);
        blueSlider.bar.setProgress(blue - DisplayColorStore.MIN_GAIN);
        satSlider.bar.setProgress(saturation - DisplayColorStore.MIN_SATURATION);
        gammaSlider.bar.setProgress(gamma - DisplayColorStore.MIN_GAMMA);
        tempSlider.bar.setProgress((temp - DisplayColorStore.MIN_TEMP)
                / DisplayColorStore.TEMP_STEP);
        redSlider.value.setText(red + "%");
        greenSlider.value.setText(green + "%");
        blueSlider.value.setText(blue + "%");
        satSlider.value.setText(saturation + "%");
        gammaSlider.value.setText(gamma + "%");
        tempSlider.value.setText(temp + " K");
        suppress = false;
        save();
        Toast.makeText(this, "Display color reset to defaults", Toast.LENGTH_SHORT).show();
    }
}
