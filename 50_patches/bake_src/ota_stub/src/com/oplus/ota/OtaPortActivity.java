package com.oplus.ota;

import android.app.Activity;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

public final class OtaPortActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("ColorOS 17.0.1.201 Port");

        float dp = getResources().getDisplayMetrics().density;
        int pad = Math.round(24 * dp);

        ScrollView scroll = new ScrollView(this);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(pad, pad, pad, pad);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        scroll.addView(root, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(pad, pad, pad, pad);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(0x18888888);
        bg.setCornerRadius(20 * dp);
        card.setBackground(bg);

        TextView title = new TextView(this);
        title.setText("ColorOS 17.0.1.201 Port");
        title.setTextSize(22f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        card.addView(title);

        TextView sub = new TextView(this);
        sub.setText("Realme GT 2 Pro (RMX3301 / 216AC)");
        sub.setTextSize(14f);
        sub.setPadding(0, Math.round(6 * dp), 0, Math.round(18 * dp));
        card.addView(sub);

        String info = "Maintainer: Dev_Eslam\n"
                + "Donor Base: OnePlus 16 (PYB110_17.0.1.201)\n"
                + "Android: " + Build.VERSION.RELEASE + " (SDK " + Build.VERSION.SDK_INT + ")\n"
                + "Build ID: " + Build.DISPLAY + "\n"
                + "Kernel: WildCustom v3.3 (5.10.236)\n"
                + "Mode: Native Port (Zero LSPosed Modules)";

        TextView body = new TextView(this);
        body.setText(info);
        body.setTextSize(14f);
        body.setLineSpacing(6 * dp, 1.0f);
        card.addView(body);

        Button closeBtn = new Button(this);
        closeBtn.setText("OK");
        LinearLayout.LayoutParams btnLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        btnLp.topMargin = Math.round(20 * dp);
        closeBtn.setLayoutParams(btnLp);
        closeBtn.setOnClickListener(v -> finish());
        card.addView(closeBtn);

        root.addView(card, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(scroll);
    }
}
