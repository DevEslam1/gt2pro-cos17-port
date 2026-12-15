package com.gt2pro.dolbybridge;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.PowerManager;
import android.util.Log;

public final class RebootReceiver extends BroadcastReceiver {
    private static final String TAG = "DolbyServiceBridge";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (context == null || intent == null) {
            return;
        }
        String reason = intent.getStringExtra("reason");
        if (!"recovery".equals(reason) && !"bootloader".equals(reason)) {
            return;
        }
        try {
            PowerManager pm = (PowerManager) context.getSystemService(Context.POWER_SERVICE);
            if (pm != null) {
                Log.i(TAG, "RebootReceiver -> PowerManager.reboot(" + reason + ")");
                pm.reboot(reason);
            }
        } catch (Throwable t) {
            Log.e(TAG, "PowerManager.reboot(" + reason + ") failed", t);
        }
    }
}
