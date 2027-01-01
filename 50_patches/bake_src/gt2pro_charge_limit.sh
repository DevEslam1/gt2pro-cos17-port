#!/system/bin/sh
# GT2Pro ROM manual charge limit daemon (stage124, init service shell domain).
# Reads Settings.Global key gt2pro_charge_limit (0 / 60..95 step 5) written by
# ColorLab and applies it through the existing Oplus kernel sysfs interface
# /sys/class/oplus_chg/common/chg_up_limit:
#   enable,limit,force,recharge,callname
# Kernel stops charging above limit / at limit after 5 updates and resumes only
# below recharge; recharge = limit - 5 enables automatic stop/resume.
#
# Wakeup profile (event-driven):
#   - Main loop sleeps in cheap 1s slices (builtin test only, no cmd spawn).
#   - ColorLab touches /data/local/tmp/colorlab_charge_now after every limit
#     change -> daemon applies within ~1s.
#   - Full Settings re-sync + sysfs readback self-heal runs every 30s while
#     charging / every 60s while unplugged (covers adb-side changes and
#     kernel-side payload resets without any per-second process spawns).
SYSFS="/sys/class/oplus_chg/common/chg_up_limit"
KEY="gt2pro_charge_limit"
NOW_FLAG="/data/local/tmp/colorlab_charge_now"
LAST=""
LAST_WARN=""
FORCE_NOW=0
FLAG_STUCK=0
SLICES=0
SYNC_EVERY=30
export PATH="/system/bin:/system/xbin:/data/adb/ksu/bin:/data/adb/ap/bin:$PATH"

log_msg() {
    if command -v log >/dev/null 2>&1; then
        log -t gt2pro_charge_limit "$*" >/dev/null 2>&1 || true
    fi
}

get_desired() {
    v=$(cmd settings get global "$KEY" 2>/dev/null)
    [ -z "$v" ] && v=$(settings get global "$KEY" 2>/dev/null)
    printf '%s' "$v" | tr -d ' \r\n'
}

read_sysfs5() {
    cur=$(cat "$SYSFS" 2>/dev/null | tr -d '\r\n')
    [ -n "$cur" ] || return 1
    # The kernel keeps stale bytes after a shorter payload in its show buffer.
    # Only the first five comma-separated fields matter for the parsed state.
    printf '%s' "$cur" | cut -d, -f1-5
}

is_applied() {
    payload="$1"
    cur5=$(read_sysfs5) || return 1
    [ "$cur5" = "$payload" ]
}

apply_limit() {
    limit=$(get_desired)
    case "$limit" in
        60|65|70|75|80|85|90|95)
            recharge=$((limit - 5))
            payload="1,$limit,0,$recharge,0"
            ;;
        *)
            limit=0
            payload="0,0,0,0,0"
            ;;
    esac

    if [ "$payload" = "$LAST" ] && is_applied "$payload"; then
        LAST_WARN=""
        return 0
    fi
    [ -e "$SYSFS" ] || return 1
    if printf '%s' "$payload" > "$SYSFS" 2>/dev/null; then
        actual=$(read_sysfs5 2>/dev/null || printf '')
        if [ "$actual" = "$payload" ]; then
            if [ "$LAST" != "$payload" ]; then
                log_msg "applied limit=$limit payload=$payload"
            fi
            LAST="$payload"
            LAST_WARN=""
            return 0
        else
            warn_key="$payload:$actual"
            if [ "$LAST_WARN" != "$warn_key" ]; then
                log_msg "WARN: readback mismatch limit=$limit expected=$payload actual=$actual"
                LAST_WARN="$warn_key"
            fi
            LAST=""
            return 1
        fi
    fi
    warn_key="write_fail:$payload"
    if [ "$LAST_WARN" != "$warn_key" ]; then
        log_msg "WARN: failed writing $payload to $SYSFS"
        LAST_WARN="$warn_key"
    fi
    return 1
}

# Cheap instant-apply path: ColorLab touches NOW_FLAG after setLimitInternal();
# we consume it here so the new limit lands within ~1s without touching
# `cmd settings` on every slice. Guarded against sticky/unremovable flags.
consume_flag() {
    if [ -e "$NOW_FLAG" ]; then
        rm -f "$NOW_FLAG" 2>/dev/null || true
        if [ -e "$NOW_FLAG" ]; then
            if [ "$FLAG_STUCK" -eq 0 ]; then
                FORCE_NOW=1
                FLAG_STUCK=1
                log_msg "WARN: could not remove $NOW_FLAG; pausing immediate triggers until cleared"
            fi
        else
            FORCE_NOW=1
            FLAG_STUCK=0
        fi
    else
        FLAG_STUCK=0
    fi
}

while [ "$(getprop sys.boot_completed 2>/dev/null)" != "1" ]; do
    sleep 1
done

while true; do
    consume_flag
    online=""
    if [ -r /sys/class/power_supply/usb/online ]; then
        read -r online < /sys/class/power_supply/usb/online 2>/dev/null || online=""
    fi
    if [ "$online" = "1" ]; then
        SYNC_EVERY=30
    else
        SYNC_EVERY=60
    fi
    if [ "$FORCE_NOW" -eq 1 ] || [ $((SLICES % SYNC_EVERY)) -eq 0 ]; then
        apply_limit || true
        FORCE_NOW=0
    fi
    sleep 1
    SLICES=$((SLICES + 1))
done
