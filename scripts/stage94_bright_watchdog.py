#!/usr/bin/env python3
"""Stage 94 — stuck-black panel watchdog in gt2pro_dpi_watch.sh.

Captured failures (2026-12-13):
1. 17:38:25 (probe3 anomaly dump): FP-from-AOD wake -> SDM
   SetDisplayState ON right after a queued DOZE_SUSPEND
   (pending_power_state_=3). DisplayPower requests BRIGHT,
   DisplayPowerState backlight=2296->3020 and screen_brightness is
   normal (3020), yet the panel backlight stays at the AOD level
   (sfcur=1) until a power cycle.
2. 17:55:23 (live capture): same FP wake leaves display policy=DIM
   (mScreenBrightness=8.0) while PowerManager wakefulness=Awake,
   panel at the dim level. Legit timeout-DIM reaches OFF in ~7s,
   so DIM+Awake sustained 4 confirms (~12s) is the stuck variant.
3. 20:06 (live): brief-lit then collapse — screen_brightness
   itself falls to ~38 with sfcur=1 (setting collapsed flavor).

In all variants the panel ignores DPC brightness commits; every
wake (even watchdog power cycles) can re-land stuck. Rejected
heals (tested live): settings rewrites alone, `cmd display
set-brightness` (corrupts adj), backlight sysfs from the shell
domain (SELinux denied read+write).

Working heal (verified live 20:06): the GT2ProTweaks system_server
bridge writes the panel backlight node directly when the watchdog
sets Settings.Global gt2pro_panel_fix — panel applied the value
(sfcur 1->16 held, screen faintly visible instead of absolute
black; sb recovered afterwards). The bridge code is baked via
stage96 (rebuilt priv-app). Watchdog v7 heal sequence:
restore collapsed sb from last-good, trigger panel fix, verify
via SF current; power-cycle (KEYCODE_POWER, 10s) only as fallback,
followed by another panel fix.

Detection (v7 broadenings over v5/v6):
- SF ratio fail (current*20<sb) on 2 checks for BRIGHT/DOZE with
  Awake, or BRIGHT with Dozing (legit AOD is DOZE+Dozing).
  Overall sb gate lowered to >=100 (ratio alone protects dark
  room: healthy current ~= sb*0.07-0.09).
- DIM + Awake sustained 4 confirms.
Panel-applied brightness comes from `dumpsys SurfaceFlinger`
"current brightness:" (shell domain cannot read the sysfs node;
SF value verified == node value on device).

Also fixes the DPI STATE_DIR: /data/adb/gt2pro_tweaks is
unwritable from the shell-domain service (dir cannot be created),
so custom_dpi persistence never worked in the ROM service; it
moves to /data/local/tmp/gt2pro_tweaks (global setting relay
unchanged).

NOTE: stage88 regenerates gt2pro_dpi_watch.sh from the module
service.sh — re-run stage94 after any stage88 re-run.

Usage:
    python3 v2/scripts/stage94_bright_watchdog.py [--check]
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
WATCH = ROM / "v2/30_tree/system_ext/bin/gt2pro_dpi_watch.sh"
BACKUP = ROM / "v2/50_patches/gt2pro_dpi_watch.sh.pre94"

MARKER = "# stage94: stuck-black panel watchdog"

FUNC_BLOCK = MARKER + """
# Captured failures: FP-from-AOD wake can leave the panel ignoring
# DPC brightness commits (sfcur=1 while settings normal), stuck
# DIM at 8.0, DOZE/BRIGHT-vs-wakefulness mismatches, or with
# screen_brightness itself collapsed (~38). Every wake can
# re-land stuck. Primary heal: system_server bridge writes the
# panel backlight node directly on gt2pro_panel_fix (verified
# live); power cycle is only a fallback. The shell SELinux domain
# cannot read/write the backlight sysfs node, so panel-applied
# brightness comes from dumpsys SurfaceFlinger "current
# brightness:" (SDM driver line, equals the sysfs node on device).
# Healthy sb->current ratio is ~0.07-0.09; stuck means
# current*20 < sb. Legit AOD is policy=DOZE + Dozing; legit
# timeout-DIM reaches OFF within ~7s.
BW_LOG="/data/local/tmp/gt2pro_bright_watch.log"
BW_DWELL=0
BW_DWELL_D=0
BW_SKIP=0
BW_LAST_GOOD=0
BW_FIX_SEQ=$(get_setting global gt2pro_panel_fix | tr -dc '0-9')
case "$BW_FIX_SEQ" in ''|*[!0-9]*) BW_FIX_SEQ=0 ;; esac

bw_log() {
    [ -f "$BW_LOG" ] && [ "$(wc -c < "$BW_LOG" 2>/dev/null)" -gt 200000 ] 2>/dev/null && : > "$BW_LOG" 2>/dev/null
    printf '%s stage94 %s\\n' "$(date +%H:%M:%S 2>/dev/null)" "$1" >> "$BW_LOG" 2>/dev/null
}

bw_sf_current() {
    dumpsys SurfaceFlinger 2>/dev/null | grep -m1 "current brightness:" | grep -oE "[0-9]+$" | head -n 1
}

bw_reset() {
    BW_DWELL=0
    BW_DWELL_D=0
}

# returns 0=stuck (ratio fail), 1=healthy, 2=unknown (no SF value)
bw_is_stuck_sf() {
    BW_CUR=$(bw_sf_current)
    case "$BW_CUR" in ''|*[!0-9]*) return 2 ;; esac
    if [ $((BW_CUR * 20)) -lt "$BW_SB" ] 2>/dev/null; then
        return 0
    fi
    return 1
}

bw_panel_fix() {
    BW_FIX_SEQ=$((BW_FIX_SEQ + 1))
    put_setting global gt2pro_panel_fix "$BW_FIX_SEQ"
}

# shared BRIGHT/DOZE handling; caller sets BW_POL/BW_WAKE context
bw_check_sf() {
    BW_DWELL_D=0
    bw_is_stuck_sf
    BW_RC=$?
    BW_SKIP=1
    if [ "$BW_RC" -eq 0 ]; then
        BW_DWELL=$((BW_DWELL + 1))
        [ "$BW_DWELL" -ge 2 ] || return 0
        bw_heal
    elif [ "$BW_RC" -eq 1 ]; then
        BW_DWELL=0
        [ "$BW_SB" -ge 200 ] 2>/dev/null && BW_LAST_GOOD=$BW_SB
    else
        BW_DWELL=0
    fi
}

bw_heal() {
    bw_log "stuck-black sfcur=$BW_CUR sb=$BW_SB wake=$BW_WAKE policy=$BW_POL lastgood=$BW_LAST_GOOD"
    if [ "$BW_LAST_GOOD" -gt 0 ] && [ "$BW_SB" -lt $((BW_LAST_GOOD / 2)) ] 2>/dev/null; then
        put_setting system screen_brightness "$BW_LAST_GOOD"
        BW_SB=$BW_LAST_GOOD
        bw_log "restored sb to last-good $BW_LAST_GOOD"
    fi
    bw_panel_fix
    sleep 2
    BW_CUR=$(bw_sf_current)
    case "$BW_CUR" in
        ''|*[!0-9]*) ;;
        *) if [ $((BW_CUR * 20)) -ge "$BW_SB" ] 2>/dev/null; then
               bw_log "heal ok via panel fix sfcur=$BW_CUR sb=$BW_SB"
               bw_reset
               BW_SKIP=2
               return 0
           fi ;;
    esac
    BW_WAKE=$(dumpsys power 2>/dev/null | grep -m1 -oE 'mWakefulness=[A-Za-z]+' | cut -d= -f2-)
    bw_log "heal via sleep/wake cycle recheck wake=$BW_WAKE"
    input keyevent 26
    sleep 10
    input keyevent 26
    sleep 2
    bw_panel_fix
    bw_log "heal sleep/wake + panel fix sent"
    bw_reset
    BW_SKIP=2
}

bright_watchdog() {
    BW_SB=$(get_setting system screen_brightness | tr -dc '0-9')
    if [ -z "$BW_SB" ] || [ "$BW_SB" -lt 100 ] 2>/dev/null; then
        bw_reset
        return 0
    fi
    if [ "$BW_SKIP" -gt 0 ] 2>/dev/null; then
        BW_SKIP=$((BW_SKIP - 1))
        return 0
    fi
    BW_WAKE=$(dumpsys power 2>/dev/null | grep -m1 -oE 'mWakefulness=[A-Za-z]+' | cut -d= -f2-)
    case "$BW_WAKE" in
        Awake)
            BW_POL=$(dumpsys display 2>/dev/null | grep -m1 'mPowerRequest' | grep -m1 -oE 'policy=[A-Z]+' | cut -d= -f2-)
            case "$BW_POL" in
                BRIGHT|DOZE)
                    bw_check_sf
                    ;;
                DIM)
                    BW_DWELL=0
                    BW_DWELL_D=$((BW_DWELL_D + 1))
                    [ "$BW_DWELL_D" -ge 4 ] || return 0
                    BW_CUR=$(bw_sf_current)
                    bw_heal
                    ;;
                *)
                    bw_reset
                    BW_SKIP=3
                    ;;
            esac
            ;;
        Dozing)
            BW_POL=$(dumpsys display 2>/dev/null | grep -m1 'mPowerRequest' | grep -m1 -oE 'policy=[A-Z]+' | cut -d= -f2-)
            if [ "$BW_POL" = "BRIGHT" ]; then
                bw_check_sf
            else
                bw_reset
                BW_SKIP=3
            fi
            ;;
        *)
            bw_reset
            BW_SKIP=3
            ;;
    esac
}

"""

LOOP_ANCHOR_OLD = "DPI_TICK=0\nwhile true; do\n    if ! is_screen_on; then"
LOOP_ANCHOR_NEW = "DPI_TICK=0\nwhile true; do\n    bright_watchdog\n    if ! is_screen_on; then"
CE_ANCHOR_OLD = "    enforce_saved_dpi\n    WAIT_COUNT=$((WAIT_COUNT + 1))"
CE_ANCHOR_NEW = "    enforce_saved_dpi\n    bright_watchdog\n    WAIT_COUNT=$((WAIT_COUNT + 1))"
SETTLE_ANCHOR_OLD = "    enforce_saved_dpi\n    sleep 2\n    SETTLE=$((SETTLE + 1))"
SETTLE_ANCHOR_NEW = "    enforce_saved_dpi\n    bright_watchdog\n    sleep 2\n    SETTLE=$((SETTLE + 1))"
DEF_ANCHOR = "set_user_density_prop() {"


def block_span(text: str) -> tuple[int, int]:
    start = text.index(MARKER)
    ends = []
    for anchor in (DEF_ANCHOR, "DPI_TICK=0"):
        idx = text.find(anchor, start)
        if idx > start:
            ends.append(idx)
    assert ends, "stage94 block end not found"
    return start, min(ends)


def state_of(text: str) -> str:
    if MARKER not in text:
        return "pristine"
    start, end = block_span(text)
    block = text[start:end]
    if "gt2pro_panel_fix" in block and "BW_LAST_GOOD" in block:
        return "v7"
    if "bw_is_stuck_sf" in block:
        return "v6"
    if "keyevent 224" in block:
        return "v5"
    if "bw_sf_current" in block:
        return "v4"
    if "BW_DWELL_D" in block:
        return "v2/v3"
    return "v1"


def add_loop_calls(text: str) -> str:
    if "bright_watchdog\n    if ! is_screen_on" not in text:
        assert text.count(LOOP_ANCHOR_OLD) == 1, "steady anchor not unique"
        text = text.replace(LOOP_ANCHOR_OLD, LOOP_ANCHOR_NEW, 1)
    if "bright_watchdog\n    WAIT_COUNT" not in text:
        assert text.count(CE_ANCHOR_OLD) == 1, "CE-wait anchor not unique"
        text = text.replace(CE_ANCHOR_OLD, CE_ANCHOR_NEW, 1)
    if "bright_watchdog\n    sleep 2\n    SETTLE" not in text:
        assert text.count(SETTLE_ANCHOR_OLD) == 1, "settle anchor not unique"
        text = text.replace(SETTLE_ANCHOR_OLD, SETTLE_ANCHOR_NEW, 1)
    return text


def patch(text: str) -> str:
    if state_of(text) != "pristine":
        start, end = block_span(text)
        text = text[:start] + text[end:]
    assert text.count(DEF_ANCHOR) == 1, "definition anchor not unique"
    text = text.replace(DEF_ANCHOR, FUNC_BLOCK + DEF_ANCHOR, 1)
    text = text.replace('STATE_DIR="/data/adb/gt2pro_tweaks"',
                        'STATE_DIR="/data/local/tmp/gt2pro_tweaks"')
    return add_loop_calls(text)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    text = WATCH.read_text(encoding="utf-8")
    st = state_of(text)
    calls = text.count("    bright_watchdog\n")
    state_dir_ok = 'STATE_DIR="/data/local/tmp/gt2pro_tweaks"' in text
    if args.check:
        print(f"stage94 state: {st} (call sites: {calls}, state_dir_fixed: {state_dir_ok})")
        sys.exit(0 if st == "v7" and calls >= 3 and state_dir_ok else 1)
    if st == "v7" and calls >= 3 and state_dir_ok:
        print(f"stage94 v7 already applied: {WATCH}")
        return

    new = patch(text)
    assert state_of(new) == "v7"
    assert 'STATE_DIR="/data/local/tmp/gt2pro_tweaks"' in new
    assert new.count("    bright_watchdog\n") >= 3, "watchdog call sites missing"
    assert "bright_watchdog\n    if ! is_screen_on" in new
    assert "bright_watchdog\n    WAIT_COUNT" in new
    assert "bright_watchdog\n    sleep 2\n    SETTLE" in new
    assert new.index("bright_watchdog() {") < new.index("bright_watchdog\n    WAIT_COUNT")
    if not BACKUP.is_file():
        shutil.copy2(WATCH, BACKUP)
        print(f"backup: {BACKUP}")
    WATCH.write_text(new, encoding="utf-8")
    print(f"patched ({st} -> v7): {WATCH} ({len(new)} bytes)")


if __name__ == "__main__":
    main()
