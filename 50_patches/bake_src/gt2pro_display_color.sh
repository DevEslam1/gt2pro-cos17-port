#!/system/bin/sh
# GT2Pro ROM display color / KCAL-style controls daemon (stage125, init service
# shell domain). Reads Settings.Global gt2pro_color_enabled and
# gt2pro_color_matrix (16 column-major floats built by the DisplayColor app)
# and applies them to the compositor through SurfaceFlinger transaction 1015.
# No kernel or display HAL changes are involved; stage97 Direct Backlight and
# the Oplus color modes stay untouched.
ENABLED_KEY="gt2pro_color_enabled"
MATRIX_KEY="gt2pro_color_matrix"
IDENTITY="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"
LAST="off"
export PATH="/system/bin:/system/xbin:/data/adb/ksu/bin:/data/adb/ap/bin:$PATH"

log_msg() {
    if command -v log >/dev/null 2>&1; then
        log -t gt2pro_display_color "$*" >/dev/null 2>&1 || true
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
    service call "$@" >/dev/null 2>&1
}

while [ "$(getprop sys.boot_completed 2>/dev/null)" != "1" ]; do
    sleep 1
done

TICKS=0
while true; do
    enabled=$(get_setting "$ENABLED_KEY")
    case "$enabled" in
        1)
            matrix=$(get_setting "$MATRIX_KEY")
            if [ "$matrix" != "$LAST" ] || [ "$TICKS" -ge 12 ]; then
                if ! apply_matrix "$matrix"; then
                    matrix="$IDENTITY"
                    apply_matrix "$matrix" || true
                fi
                if [ "$matrix" != "$LAST" ]; then
                    log_msg "applied matrix: $matrix"
                    LAST="$matrix"
                fi
                TICKS=0
            else
                TICKS=$((TICKS + 1))
            fi
            sleep 5
            ;;
        *)
            if [ "$LAST" != "off" ]; then
                apply_matrix "$IDENTITY" || true
                log_msg "disabled (identity matrix)"
                LAST="off"
            fi
            TICKS=0
            sleep 15
            ;;
    esac
done
