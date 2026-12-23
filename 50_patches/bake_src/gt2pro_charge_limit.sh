#!/system/bin/sh
# GT2Pro ROM manual charge limit daemon (stage124, init service shell domain).
# Reads Settings.Global key gt2pro_charge_limit (0/80/85/90) written by the
# privileged ChargeLimit app/tile and applies it through the existing Oplus
# kernel sysfs interface /sys/class/oplus_chg/common/chg_up_limit:
#   enable,limit,force,recharge,callname
# Kernel stops charging above limit / at limit after 5 updates and resumes only
# below recharge; recharge = limit - 5 enables automatic stop/resume.
SYSFS="/sys/class/oplus_chg/common/chg_up_limit"
KEY="gt2pro_charge_limit"
LAST=""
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

is_applied() {
    payload="$1"
    cur=$(cat "$SYSFS" 2>/dev/null | tr -d '\r\n')
    [ -n "$cur" ] || return 1
    # The kernel keeps stale bytes after a shorter payload in its show buffer.
    # Only the first five comma-separated fields matter for the parsed state.
    cur5=$(printf '%s' "$cur" | cut -d, -f1-5)
    [ "$cur5" = "$payload" ]
}

apply_limit() {
    limit=$(get_desired)
    case "$limit" in
        80|85|90)
            recharge=$((limit - 5))
            payload="1,$limit,0,$recharge,0"
            ;;
        *)
            limit=0
            payload="0,0,0,0,0"
            ;;
    esac

    if [ "$payload" = "$LAST" ] && is_applied "$payload"; then
        return 0
    fi
    [ -e "$SYSFS" ] || return 1
    if printf '%s' "$payload" > "$SYSFS" 2>/dev/null; then
        if [ "$LAST" != "$payload" ]; then
            log_msg "applied limit=$limit payload=$payload"
        fi
        LAST="$payload"
        return 0
    fi
    return 1
}

while [ "$(getprop sys.boot_completed 2>/dev/null)" != "1" ]; do
    sleep 1
done

while true; do
    apply_limit || true
    # Poll fast when plugged in, relax when unplugged to save idle wakeups.
    online=$(cat /sys/class/power_supply/usb/online 2>/dev/null | tr -d ' \r\n')
    if [ "$online" = "1" ]; then
        sleep 5
    else
        sleep 30
    fi
done
