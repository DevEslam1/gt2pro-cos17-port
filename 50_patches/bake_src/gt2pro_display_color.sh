#!/system/bin/sh
# GT2Pro ROM display color / KCAL-style controls daemon (stage125, init service
# shell domain). Reads Settings.Global gt2pro_color_enabled and
# gt2pro_color_matrix (16 column-major floats built by ColorLab) and applies
# them to the compositor through SurfaceFlinger transaction 1015.
# Watches /data/local/tmp/colorlab_color_now in 1s slices for instant apply.
ENABLED_KEY="gt2pro_color_enabled"
MATRIX_KEY="gt2pro_color_matrix"
NOW_FLAG="/data/local/tmp/colorlab_color_now"
IDENTITY="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"
LAST="off"
FORCE_NOW=0
export PATH="/system/bin:/system/xbin:/data/adb/ksu/bin:/data/adb/ap/bin:$PATH"

log_msg() {
    if command -v log >/dev/null 2>&1; then
        log -t gt2pro_display_color "$*" >/dev/null 2>&1 || true
    fi
}

log_warn() {
    if command -v log >/dev/null 2>&1; then
        log -t ColorLabColor "$*" >/dev/null 2>&1 || true
    fi
}

get_setting() {
    v=$(cmd settings get global "$1" 2>/dev/null)
    [ -z "$v" ] && v=$(settings get global "$1" 2>/dev/null)
    printf '%s' "$v" | tr -d '\r\n'
}

apply_matrix() {
    matrix="$1"
    set -- SurfaceFlinger 1015 i32 1
    count=0
    for v in $matrix; do
        case "$v" in
            ''|*[!0-9eE.+-]*) return 1 ;;
        esac
        set -- "$@" f "$v"
        count=$((count + 1))
    done
    [ "$count" -eq 16 ] || return 1
    out=$(service call "$@" 2>&1)
    rc=$?
    if [ "$rc" -ne 0 ]; then
        log_warn "WARN: service call SurfaceFlinger 1015 failed rc=$rc out=$out"
        return 1
    fi
    case "$out" in
        *Exception*|*Error*|*error:*|*FAILED*)
            log_warn "WARN: service call SurfaceFlinger 1015 parcel error: $out"
            return 1
            ;;
    esac
    return 0
}

wait_or_flag() {
    secs="$1"
    i=0
    while [ "$i" -lt "$secs" ]; do
        if [ -e "$NOW_FLAG" ]; then
            rm -f "$NOW_FLAG" 2>/dev/null || true
            FORCE_NOW=1
            return 0
        fi
        sleep 1
        i=$((i + 1))
    done
    return 0
}

while [ "$(getprop sys.boot_completed 2>/dev/null)" != "1" ]; do
    sleep 1
done

TICKS=0
while true; do
    if [ -e "$NOW_FLAG" ]; then
        rm -f "$NOW_FLAG" 2>/dev/null || true
        FORCE_NOW=1
    fi
    enabled=$(get_setting "$ENABLED_KEY")
    case "$enabled" in
        1)
            matrix=$(get_setting "$MATRIX_KEY")
            if [ "$FORCE_NOW" -eq 1 ] || [ "$matrix" != "$LAST" ] || [ "$TICKS" -ge 30 ]; then
                if ! apply_matrix "$matrix"; then
                    matrix="$IDENTITY"
                    apply_matrix "$matrix" || true
                fi
                if [ "$matrix" != "$LAST" ] || [ "$FORCE_NOW" -eq 1 ]; then
                    log_msg "applied matrix: $matrix"
                    LAST="$matrix"
                fi
                TICKS=0
                FORCE_NOW=0
            else
                TICKS=$((TICKS + 1))
            fi
            wait_or_flag 2
            ;;
        *)
            if [ "$FORCE_NOW" -eq 1 ] || [ "$LAST" != "off" ]; then
                apply_matrix "$IDENTITY" || true
                log_msg "disabled (identity matrix)"
                LAST="off"
                FORCE_NOW=0
            fi
            TICKS=0
            wait_or_flag 10
            ;;
    esac
done
