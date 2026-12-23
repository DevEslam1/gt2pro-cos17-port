package com.gt2pro.chargelimit;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.graphics.Insets;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final int REQ_NOTIFICATIONS = 42;
    private static final int[] OPTIONS = {80, 85, 90, 0};
    private static final String[] LABELS = {"80%", "85%", "90%", "Off (no limit)"};

    private final RadioButton[] buttons = new RadioButton[OPTIONS.length];
    private RadioGroup group;
    private TextView batteryView;
    private boolean suppressSelection;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("Charge Limit");

        float density = getResources().getDisplayMetrics().density;
        int pad = Math.round(24 * density);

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
        title.setText("Battery charge limit");
        title.setTextSize(24);
        title.setPadding(0, 0, 0, Math.round(8 * density));
        root.addView(title);

        batteryView = new TextView(this);
        batteryView.setTextSize(16);
        batteryView.setPadding(0, 0, 0, Math.round(20 * density));
        root.addView(batteryView);

        group = new RadioGroup(this);
        group.setOrientation(LinearLayout.VERTICAL);
        for (int i = 0; i < OPTIONS.length; i++) {
            RadioButton rb = new RadioButton(this);
            rb.setId(View.generateViewId());
            rb.setTag(Integer.valueOf(OPTIONS[i]));
            rb.setText(LABELS[i]);
            rb.setTextSize(18);
            rb.setPadding(0, Math.round(10 * density), 0, Math.round(10 * density));
            buttons[i] = rb;
            group.addView(rb);
        }
        root.addView(group);

        TextView note = new TextView(this);
        note.setText("Charging stops at the selected level and resumes automatically when the "
                + "battery drops 5% below it (for example 75% for an 80% limit). The limit is "
                + "enforced by the kernel charging driver. Turning it Off restores normal charging.");
        note.setTextSize(14);
        note.setPadding(0, Math.round(20 * density), 0, 0);
        root.addView(note);

        group.setOnCheckedChangeListener((g, checkedId) -> {
            if (suppressSelection) {
                return;
            }
            View selected = g.findViewById(checkedId);
            if (selected == null || !(selected.getTag() instanceof Integer)) {
                return;
            }
            applyLimit((Integer) selected.getTag());
        });

        setContentView(scroll);
        refreshSelection();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshSelection();
    }

    private void refreshSelection() {
        int limit = ChargeLimitStore.getLimit(this);
        suppressSelection = true;
        for (int i = 0; i < OPTIONS.length; i++) {
            buttons[i].setChecked(OPTIONS[i] == limit);
        }
        suppressSelection = false;

        BatteryManager bm = getSystemService(BatteryManager.class);
        int pct = -1;
        if (bm != null) {
            pct = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
        }
        if (pct >= 0) {
            batteryView.setText("Current battery: " + pct + "%");
        } else {
            batteryView.setText("Current battery level unavailable");
        }
    }

    private void applyLimit(int limit) {
        boolean ok = ChargeLimitStore.setLimit(this, limit);
        if (!ok) {
            Toast.makeText(this, "Could not save charge limit", Toast.LENGTH_SHORT).show();
            refreshSelection();
            return;
        }
        if (limit > 0) {
            Toast.makeText(this, "Charge limit set to " + limit + "%", Toast.LENGTH_SHORT).show();
            if (Build.VERSION.SDK_INT >= 33
                    && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(
                        new String[]{Manifest.permission.POST_NOTIFICATIONS},
                        REQ_NOTIFICATIONS);
            }
        } else {
            Toast.makeText(this, "Charge limit turned off", Toast.LENGTH_SHORT).show();
        }
    }

    @Override
    public void onRequestPermissionsResult(
            int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_NOTIFICATIONS) {
            ChargeLimitStore.syncNotification(this);
        }
    }
}
