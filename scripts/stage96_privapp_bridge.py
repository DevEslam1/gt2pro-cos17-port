#!/usr/bin/env python3
"""Stage 96 — bake rebuilt GT2ProTweaks priv-app (LED + panel-fix bridge).

The ROM watchdog (stage94 v7) heals stuck-black panels by setting
Settings.Global gt2pro_panel_fix; the system_server bridge in
GT2ProTweaks writes the panel backlight node directly (shell
domain cannot). The same bridge now also writes the dual-LED
torch nodes itself, because the shell-domain flashd init service
cannot write /sys/class/leds/* (SELinux) — QS flash writes reached
the ctrl file but LEDs stayed 0; bridge-direct writes verified
on device (panel fix readback == written value).

This stage copies the freshly built priv-app (built by
work/gt2pro_tweaks_ksu/build.sh, signed with gt2pro_tweaks.p12)
into the ROM tree priv-app slot, verifying the signer certificate
matches the previously baked apk so LSPosed/PM updates stay-valid.

Usage:
    python3 v2/scripts/stage96_privapp_bridge.py [--check]
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
SRC = ROM / "work/gt2pro_tweaks_ksu/module/GT2ProTweaks.apk"
DST = ROM / "v2/30_tree/system_ext/priv-app/GT2ProTweaks/GT2ProTweaks.apk"
BACKUP = ROM / "v2/50_patches/GT2ProTweaks.apk.pre96"
APKSIGNER = ROM / "tools/android-build/build-tools/35.0.1/android-15/apksigner"


def signer_sha256(apk: Path) -> str:
    out = subprocess.run(
        [str(APKSIGNER), "verify", "--print-certs", str(apk)],
        capture_output=True, text=True)
    m = re.search(r"SHA-256 digest:\s*([0-9a-fA-F]+)", out.stdout)
    if not m:
        raise SystemExit(f"cannot read signer cert of {apk}: {out.stdout[-500:]} {out.stderr[-500:]}")
    return m.group(1).lower()


def has_panel_fix(apk: Path) -> bool:
    import zipfile
    with zipfile.ZipFile(apk) as zf:
        for name in zf.namelist():
            if name.endswith(".dex") and b"gt2pro_panel_fix" in zf.read(name):
                return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    if not SRC.is_file():
        print(f"built priv-app missing: {SRC} — run work/gt2pro_tweaks_ksu/build.sh first")
        sys.exit(1)
    if not DST.is_file():
        print(f"tree priv-app missing: {DST}")
        sys.exit(1)

    same_signer = signer_sha256(SRC) == signer_sha256(DST)
    baked = has_panel_fix(DST) and SRC.read_bytes() == DST.read_bytes()

    if args.check:
        print(f"stage96: signer_match={same_signer} baked_current={baked}")
        sys.exit(0 if same_signer and baked else 1)
    if baked:
        print(f"stage96 already applied: {DST}")
        return

    assert same_signer, "signer mismatch between built and baked priv-app — aborting"
    assert has_panel_fix(SRC), "built priv-app lacks gt2pro_panel_fix bridge — rebuild first"
    if not BACKUP.is_file():
        shutil.copy2(DST, BACKUP)
        print(f"backup: {BACKUP}")
    shutil.copy2(SRC, DST)
    assert DST.read_bytes() == SRC.read_bytes()
    print(f"baked: {DST} ({DST.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
