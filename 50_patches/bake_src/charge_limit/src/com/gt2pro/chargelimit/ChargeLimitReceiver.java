package com.gt2pro.chargelimit;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class ChargeLimitReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent != null ? intent.getAction() : null;
        if (ChargeLimitStore.ACTION_LIMIT_OFF.equals(action)) {
            ChargeLimitStore.setLimit(context, 0);
        } else if (Intent.ACTION_BOOT_COMPLETED.equals(action)
                || Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
            ChargeLimitStore.syncNotification(context);
        }
    }
}
