#!/system/bin/sh
# GT2Pro ROM runtime fixups (oneshot, started by init at boot_completed).
# Baked into the ROM by stage88 - replaces the KSU module's service.sh
# one-shot duties: Gemini corner-swipe assist, super-size prop sync,
# stale CACT carrierconfig cleanup, scheduler/ostats tweaks, saved-DPI
# prop apply, AudioxService start (Dolby effect center).
export PATH="/data/adb/ksu/bin:/data/adb/ap/bin:$PATH"
STATE_DIR="/data/local/tmp/gt2pro_tweaks"
CUSTOM_DPI_FILE="$STATE_DIR/custom_dpi"

get_setting() {
    cmd settings get "$1" "$2" 2>/dev/null || settings get "$1" "$2" 2>/dev/null
}

put_setting() {
    cmd settings put "$1" "$2" "$3" >/dev/null 2>&1 || settings put "$1" "$2" "$3" >/dev/null 2>&1
}

del_setting() {
    cmd settings delete "$1" "$2" >/dev/null 2>&1 || settings delete "$1" "$2" >/dev/null 2>&1
}

sanitize_adj() {
    ADJ=$(get_setting system screen_auto_brightness_adj)
    case "$ADJ" in ''|null) return 0 ;; esac
    awk -v a="$ADJ" 'BEGIN{exit !(a > 10 || a < -10)}' 2>/dev/null || return 0
    put_setting system screen_auto_brightness_adj 0
}

# Swipe diagonally from a bottom screen corner -> launch Gemini (assistant)
apply_gemini_corner_swipe() {
    pm path com.google.android.googlequicksearchbox >/dev/null 2>&1 || return 0
    GEMINI_GSA_VIS="com.google.android.googlequicksearchbox/com.google.android.voiceinteraction.GoogleVoiceInteractionService"
    CUR_ASSIST=$(get_setting secure assistant)
    case "$CUR_ASSIST" in
        ""|null|*googlequicksearchbox*)
            [ "$CUR_ASSIST" = "$GEMINI_GSA_VIS" ] || put_setting secure assistant "$GEMINI_GSA_VIS"
            [ "$(get_setting secure voice_interaction_service)" = "$GEMINI_GSA_VIS" ] || put_setting secure voice_interaction_service "$GEMINI_GSA_VIS"
            ;;
    esac
    for K in assist_touch_gesture_enabled assist_gesture_enabled search_all_entrypoints_enabled; do
        [ "$(get_setting secure $K)" = "1" ] || put_setting secure "$K" 1
    done
    for K in search_press_hold_nav_handle_enabled circle_to_search_enable_navi; do
        CUR_CTS=$(get_setting secure "$K")
        case "$CUR_CTS" in ""|null) put_setting secure "$K" 1 ;; esac
    done
}

sync_super_layout_size() {
    command -v lpdump >/dev/null 2>&1 || return 0
    output=$(lpdump 2>/dev/null | grep sectors | awk '!/-cow/ && !/scratch/ {gsub("\\(", "", $6); sum += $6} END {print sum}' 2>/dev/null)
    case "$output" in
        ''|*[!0-9]*) return 0 ;;
    esac
    [ "$output" -gt 0 ] 2>/dev/null || return 0
    result=""
    if command -v bc >/dev/null 2>&1; then
        result=$(printf '%s * 512\n' "$output" | bc 2>/dev/null | tr -dc '0-9')
    fi
    if [ -z "$result" ]; then
        result=$((output * 512))
    fi
    [ -n "$result" ] && [ "$result" -gt 0 ] 2>/dev/null || return 0
    if command -v resetprop >/dev/null 2>&1; then
        resetprop -n ro.oplus.storage.super_size "$result" >/dev/null 2>&1 || true
    else
        setprop ro.oplus.storage.super_size "$result" >/dev/null 2>&1 || true
    fi
}

clear_stale_caict_carrierconfig() {
    for cc in /data/user_de/0/com.android.phone/files/carrierconfig-*.xml; do
        if [ -f "$cc" ] && grep -qE "bd-caict|ortc-signal-cn" "$cc" 2>/dev/null; then
            rm -f "$cc" >/dev/null 2>&1 || true
        fi
    done
}

sanitize_adj

# display_color_mode clamp (boot-time; the dpi watcher keeps polling)
if [ "$(get_setting system display_color_mode)" = "256" ]; then
    put_setting system display_color_mode 0
    del_setting system color_space_adjustment
    del_setting system oplus_last_color_mode
fi

apply_gemini_corner_swipe
sync_super_layout_size
clear_stale_caict_carrierconfig

mkdir -p "$STATE_DIR" 2>/dev/null || true
if [ -f "$CUSTOM_DPI_FILE" ]; then
    SAVED_DPI=$(tr -dc '0-9' < "$CUSTOM_DPI_FILE" 2>/dev/null)
    if [ -n "$SAVED_DPI" ] && [ "$SAVED_DPI" -ge 200 ] && [ "$SAVED_DPI" -le 900 ] 2>/dev/null; then
        CUR_FORCED=$(get_setting secure display_density_forced)
        if [ "$CUR_FORCED" != "$SAVED_DPI" ]; then
            wm density "$SAVED_DPI" >/dev/null 2>&1 || true
        fi
        if [ "$(getprop persist.sys.display.user_density)" != "$SAVED_DPI" ]; then
            setprop persist.sys.display.user_density "$SAVED_DPI" 2>/dev/null || true
        fi
    fi
fi

if [ -e /proc/oplus_scheduler/sched_assist/lowend_plat_opt ]; then
    CUR_LOW=$(cat /proc/oplus_scheduler/sched_assist/lowend_plat_opt 2>/dev/null)
    CUR_LOW="${CUR_LOW#*=}"
    CUR_LOW=$(printf '%s' "$CUR_LOW" | tr -dc '0-9')
    if [ "$CUR_LOW" != "0" ]; then
        printf '0\n' > /proc/oplus_scheduler/sched_assist/lowend_plat_opt 2>/dev/null || true
    fi
fi
if [ -e /sys/devices/platform/soc/1d84000.ufshc/devfreq/1d84000.ufshc/min_freq ]; then
    chmod 0664 /sys/devices/platform/soc/1d84000.ufshc/devfreq/1d84000.ufshc/min_freq 2>/dev/null || true
fi
if [ "$(getprop init.svc.ostatsd)" = "running" ]; then
    stop ostatsd >/dev/null 2>&1 || true
fi
if [ "$(getprop init.svc.ostats_pullerd)" = "running" ]; then
    stop ostats_pullerd >/dev/null 2>&1 || true
fi

# Dolby effect center & native DAX 3.6 bridge
am startservice -n com.oplus.audio.effectcenter/.service.AudioxService >/dev/null 2>&1 || true
am startservice --user 0 -n com.gt2pro.dolbybridge/.DolbyBridgeService >/dev/null 2>&1 || true

# One-time AOT speed compilation for OplusCamera (replaces KSU module service.sh)
CAM_STAMP="$STATE_DIR/cam_speed_ver"
CAM_VER=$(dumpsys package com.oplus.camera 2>/dev/null | sed -n 's/.*versionName=\([^ ]*\).*/\1/p' | head -n 1)
if [ -n "$CAM_VER" ] && [ "$(cat "$CAM_STAMP" 2>/dev/null)" != "$CAM_VER" ]; then
    (cmd package compile -m speed com.oplus.camera >/dev/null 2>&1 && printf '%s\n' "$CAM_VER" > "$CAM_STAMP") &
fi

# Pin kswapd threads off Prime core (CPU 7 -> CPUs 0-6) so ZRAM/hybridswap reclaim does not stall UI/games
for c in /proc/[0-9]*/comm; do
    read -r n < "$c" 2>/dev/null || continue
    case "$n" in
        kswapd*)
            p=${c#/proc/}; p=${p%/comm}
            taskset -p 7f "$p" >/dev/null 2>&1 || true
            ;;
    esac
done

# One-time per ROM build: disable Privacy Sandbox adservices & AOT-compile core UI packages
# Run synchronously inside the oneshot service so init does not kill background children on exit
PIPA_STAMP="$STATE_DIR/pipa_adoptions_ver"
ROM_BUILD_ID="$(getprop ro.build.display.ota)"
[ -z "$ROM_BUILD_ID" ] && ROM_BUILD_ID="$(getprop ro.build.display.id)"
[ -z "$ROM_BUILD_ID" ] && ROM_BUILD_ID="unknown"
if [ "$(cat "$PIPA_STAMP" 2>/dev/null)" != "$ROM_BUILD_ID" ]; then
    pm disable-user --user 0 com.android.adservices.api >/dev/null 2>&1 || true
    for pkg in com.android.systemui com.android.launcher com.android.settings; do
        if pm path "$pkg" >/dev/null 2>&1; then
            cmd package compile -m speed -f "$pkg" >/dev/null 2>&1 || true
        fi
    done
    printf '%s\n' "$ROM_BUILD_ID" > "$PIPA_STAMP"
fi
