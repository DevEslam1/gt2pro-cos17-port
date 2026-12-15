#!/usr/bin/env python3
"""Stage 113 — map GT2 Pro vibrator_type 8151 -> 8116 waveform table.

Live logcat showed vendor.oplus.hardware.vibrator-service reading
/sys/class/qcom-haptics/vibrator_type = 8151 and mapping it to VibratorType 0,
causing EffectManager::loadEffect(0) to load 0 effects so every O-Haptics /
OplusPrebakedSegment call failed with:
  findEffect not find effect id <N> in def style!
  ioctl EVIOCSFF failed, errno = -22

A single 4-byte branch patch at file offset 0x101b8 redirects `w3 == 8151`
(`b.eq 0x101fc`) to `0x10188` (`mov w1, #5; b 0x101fc`), loading the 88
def_style + 22 soft_style qcom-hv-haptic waveforms from vibrator_effect.json.

Run:   python3 v2/scripts/stage113_vibrator_8151_fix.py
Check: python3 v2/scripts/stage113_vibrator_8151_fix.py --check
Then:  python3 v2/scripts/stage90_package.py --skip-zip --parts odm
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"
BIN_REL = "odm/bin/hw/vendor.oplus.hardware.vibrator-service"

PATCH_OFF = 0x101B8
ORIG_BYTES = bytes.fromhex("20020054")  # b.eq 0x101fc (VibratorType = 0)
NEW_BYTES = bytes.fromhex("80feff54")   # b.eq 0x10188 (mov w1, #5 -> 8116 table)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    tree = args.tree.resolve()
    bin_path = tree / BIN_REL
    if not bin_path.is_file():
        raise SystemExit(f"missing vibrator service binary: {bin_path}")

    data = bytearray(bin_path.read_bytes())
    cur = bytes(data[PATCH_OFF : PATCH_OFF + 4])

    print("== stage113_vibrator_8151_fix ==")
    if cur == NEW_BYTES:
        print(f"  [ok  ] {BIN_REL} @ 0x{PATCH_OFF:x} already patched ({NEW_BYTES.hex()})")
    elif args.check:
        raise SystemExit(
            f"check failed: {BIN_REL} @ 0x{PATCH_OFF:x} is {cur.hex()}, expected {NEW_BYTES.hex()}"
        )
    elif cur == ORIG_BYTES:
        data[PATCH_OFF : PATCH_OFF + 4] = NEW_BYTES
        bin_path.write_bytes(data)
        os.chmod(bin_path, 0o755)
        print(f"  [pat ] {BIN_REL} @ 0x{PATCH_OFF:x}: {ORIG_BYTES.hex()} -> {NEW_BYTES.hex()}")
    else:
        raise SystemExit(
            f"unexpected bytes at {BIN_REL} @ 0x{PATCH_OFF:x}: {cur.hex()}"
        )

    if args.check:
        print("check mode: all assertions passed")
        return

    if tree == TREE_DEFAULT.resolve():
        state_path = ROM / "v2/STATE.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["stages"]["113_vibrator_8151_fix"] = (
            "done (4B branch patch @ 0x101b8 in odm/bin/hw/vendor.oplus.hardware.vibrator-service "
            "mapping qcom-haptics vibrator_type 8151 -> VibratorType 5 [8116 waveforms]; "
            "live-verified custom FIFO playback + O-Haptics; v2/scripts/stage113_vibrator_8151_fix.py)"
        )
        state_path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print("  [json] updated v2/STATE.json")


if __name__ == "__main__":
    main()
