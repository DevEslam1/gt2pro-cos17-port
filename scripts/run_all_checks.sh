#!/usr/bin/env bash
# run_all_checks.sh — Run --check on every stage script that supports it, in stage order.
#
# Usage:
#   bash v2/scripts/run_all_checks.sh            # summary + failures
#   bash v2/scripts/run_all_checks.sh -v         # also print each stage's output
#
# Exit code: 0 if every check passed, 1 otherwise.
# Scripts without --check support are syntax-compiled (py_compile) and reported
# as SKIP so coverage gaps stay visible instead of silently passing.
set -uo pipefail

BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERBOSE=0
[ "${1:-}" = "-v" ] && VERBOSE=1

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
    echo "ERROR: python3 not found (set PYTHON=... to override)" >&2
    exit 1
fi

TMPDIR="${TMPDIR:-/var/tmp}"
export TMPDIR

# Stages that must never be re-run (superseded or destructive one-shots).
# - stage87/89/99: SystemUI.apk must stay pristine O=Oplus on 17.0.2+ (no in-place DEX edits).
# - stage96: GT2ProTweaks.apk was removed and superseded by stage117 / ColorLab.
# They are still listed, but skipped entirely.
SKIP_STAGES="stage105_vendorlibs_bootfix stage107_a17_libs stage108_a17_soname stage00_inputs stage87_fingerprint_hbm stage89_fp_brightness_zero stage96_privapp_bridge stage99_native_dual_flash"

pass=0
fail=0
skip=0
nocheck=0
failed_names=()

mapfile -t scripts < <(ls "$BASE"/stage*.py | sort -t e -k3 -n)

for s in "${scripts[@]}"; do
    name="$(basename "$s" .py)"
    skipit=0
    for sk in $SKIP_STAGES; do
        [ "$name" = "$sk" ] && skipit=1
    done
    if [ "$skipit" -eq 1 ]; then
        echo "SKIP     $name (superseded / one-shot)"
        skip=$((skip + 1))
        continue
    fi

    if grep -q '"--check"' "$s"; then
        out="$(TMPDIR="$TMPDIR" "$PY" "$s" --check 2>&1)"
        rc=$?
        if [ $rc -eq 0 ]; then
            echo "PASS     $name"
            pass=$((pass + 1))
            [ $VERBOSE -eq 1 ] && [ -n "$out" ] && echo "$out" | tail -3 | sed 's/^/    /'
        else
            echo "FAIL     $name  (exit $rc)"
            echo "$out" | tail -15 | sed 's/^/    | /'
            fail=$((fail + 1))
            failed_names+=("$name")
        fi
    else
        if out="$("$PY" -m py_compile "$s" 2>&1)"; then
            echo "SYNTAX   $name (no --check support — add one)"
            nocheck=$((nocheck + 1))
        else
            echo "FAIL     $name (syntax error)"
            echo "$out" | tail -10 | sed 's/^/    | /'
            fail=$((fail + 1))
            failed_names+=("$name")
        fi
    fi
done

echo "----------------------------------------"
echo "Checks: $pass passed, $fail failed, $skip skipped, $nocheck without --check"
if [ $fail -gt 0 ]; then
    echo "Failed stages: ${failed_names[*]}"
    exit 1
fi
exit 0
