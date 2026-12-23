package com.gt2pro.chargelimit;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.drawable.Icon;
import android.os.Build;
import android.provider.Settings;
import android.service.quicksettings.TileService;

/** Shared state/notification helper for the charge-limit app and daemon. */
final class ChargeLimitStore {
    static final String KEY = "gt2pro_charge_limit";
    static final String ACTION_LIMIT_OFF = "com.gt2pro.chargelimit.action.LIMIT_OFF";
    static final String CHANNEL_ID = "charge_limit";
    static final int NOTIFICATION_ID = 1001;

    private ChargeLimitStore() {
    }

    static boolean isAllowed(int value) {
        return value == 80 || value == 85 || value == 90;
    }

    static int getLimit(Context context) {
        try {
            String raw = Settings.Global.getString(context.getContentResolver(), KEY);
            if (raw == null) {
                return 0;
            }
            int value = Integer.parseInt(raw.trim());
            return isAllowed(value) ? value : 0;
        } catch (Throwable ignored) {
            return 0;
        }
    }

    static int nextLimit(Context context) {
        int current = getLimit(context);
        if (current == 80) {
            return 85;
        }
        if (current == 85) {
            return 90;
        }
        if (current == 90) {
            return 0;
        }
        return 80;
    }

    static int rechargeFor(int limit) {
        return Math.max(0, limit - 5);
    }

    static boolean setLimit(Context context, int limit) {
        if (limit != 0 && !isAllowed(limit)) {
            return false;
        }
        boolean ok;
        try {
            ok = Settings.Global.putString(
                    context.getContentResolver(), KEY, String.valueOf(limit));
        } catch (Throwable ignored) {
            return false;
        }
        if (!ok) {
            return false;
        }
        syncNotification(context);
        requestTileUpdate(context);
        return true;
    }

    private static void requestTileUpdate(Context context) {
        try {
            TileService.requestListeningState(
                    context, new ComponentName(context, ChargeTileService.class));
        } catch (Throwable ignored) {
        }
    }

    private static boolean canPostNotifications(Context context) {
        if (Build.VERSION.SDK_INT >= 33) {
            return context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                    == PackageManager.PERMISSION_GRANTED;
        }
        return true;
    }

    static void syncNotification(Context context) {
        NotificationManager nm = (NotificationManager)
                context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) {
            return;
        }
        int limit = getLimit(context);
        if (limit == 0) {
            nm.cancel(NOTIFICATION_ID);
            return;
        }
        if (!canPostNotifications(context)) {
            return;
        }
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel channel = new NotificationChannel(
                    CHANNEL_ID, "Charge limit", NotificationManager.IMPORTANCE_LOW);
            channel.setDescription("Battery charge limit status");
            channel.setShowBadge(false);
            nm.createNotificationChannel(channel);
        }

        Intent open = new Intent(context, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent openPi = PendingIntent.getActivity(
                context, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        Intent off = new Intent(context, ChargeLimitReceiver.class)
                .setAction(ACTION_LIMIT_OFF);
        PendingIntent offPi = PendingIntent.getBroadcast(
                context, 1, off,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        Notification.Builder builder = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(context, CHANNEL_ID)
                : new Notification.Builder(context);
        builder.setSmallIcon(R.drawable.ic_charge_limit)
                .setContentTitle("Charge limit: " + limit + "%")
                .setContentText("Charging stops at " + limit + "% and resumes below "
                        + rechargeFor(limit) + "%")
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setCategory(Notification.CATEGORY_STATUS)
                .setContentIntent(openPi)
                .addAction(new Notification.Action.Builder(
                        Icon.createWithResource(context, R.drawable.ic_charge_limit),
                        "Turn off", offPi).build());
        nm.notify(NOTIFICATION_ID, builder.build());
    }
}
