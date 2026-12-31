#!/system/bin/sh
# GT 2 Pro ColorOS 17 — Zero-Manual-ADB Post-Flash Setup Hook
# Place in /data/adb/service.d/99_gt2pro_postflash.sh (chmod 0755)
# Runs ONCE per ROM build ID after boot_completed=1.

LOG="/data/local/tmp/gt2pro_postflash.log"
MARKER="/data/local/tmp/.gt2pro_postflash_done"

# Wait for boot completion (max 180s)
i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ "$i" -lt 90 ]; do
    sleep 2
    i=$((i + 1))
done

BUILD_ID="$(getprop ro.build.display.ota)"
[ -z "$BUILD_ID" ] && BUILD_ID="$(getprop ro.build.display.id)"
[ -z "$BUILD_ID" ] && BUILD_ID="unknown"

if [ -f "$MARKER" ] && [ "$(cat "$MARKER" 2>/dev/null)" = "$BUILD_ID" ]; then
    exit 0
fi

{
    echo "=== GT2Pro Post-Flash Setup ($(date)) ==="
    echo "Build: $BUILD_ID"

    # 1. Pre-compile ColorOS 17.0.2 Camera & core UI packages with speed profile
    for pkg in com.oplus.camera com.android.systemui com.android.launcher com.android.settings; do
        if pm path "$pkg" >/dev/null 2>&1; then
            echo "[1/4] Compiling $pkg (speed)..."
            cmd package compile -m speed -f "$pkg" 2>&1
        fi
    done

    # 2. Disable Privacy Sandbox adservices once per build (reversible via: pm enable com.android.adservices.api)
    echo "[2/4] Disabling com.android.adservices.api (Privacy Sandbox ads)..."
    pm disable-user --user 0 com.android.adservices.api 2>/dev/null || true

    # 3. Apply Egypt Wi-Fi regulatory code & dual-SIM 5G NR mode (33)
    settings put global wifi_country_code EG 2>/dev/null || true
    settings put global preferred_network_mode1 33 2>/dev/null || true
    settings put global preferred_network_mode2 33 2>/dev/null || true

    # 4. Log SystemUI SELinux domain sanity check (should be u:r:platform_app)
    SUI_LINE="$(ps -AZ | grep 'com.android.systemui$' | head -n 1)"
    echo "[4/4] SystemUI: ${SUI_LINE:-not running}"

    echo "$BUILD_ID" > "$MARKER"
    echo "=== Done ==="
} > "$LOG" 2>&1
