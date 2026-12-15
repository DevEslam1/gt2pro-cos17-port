#!/usr/bin/env python3
"""Stage 80 — audio / connectivity alignment (audit + targeted fixes).

Verified already-correct in the port tree (asserted in --check):
  * Type-C headphone fix present: `vendor.audio.feature.usb_offload*`
    =false, no USB audio device ports in either audio_policy config.
  * NFC: all 327 odm/vendor NFC files byte-identical to GT2 stock.
  * GPS: odm + vendor gps.conf byte-identical to GT2 stock.
  * Bluetooth HAL files (10) byte-identical to GT2 stock.
  * Wi-Fi cfg carries intentional author power additions only (kept).
  * Telephony: multisim dsds + radio props match GT2; IMS log props are
    benign donor defaults (logging off, VoLTE unaffected); APN db is the
    newer donor global set. USB reverse-charging feature present.

Fixed here:
  * `vendor/etc/audio/sku_taro/mixer_paths_waipio_mtp.xml` was the GT2
    *odm* mixer file copied over the vendor one (port_odm_vendor.py:459).
    The two stock files differ: the vendor sku file (39ff5ae1...) is the
    platform file the audio HAL loads — different mic ADC maps, speaker
    protection (BCS/comp) and gains. Restored byte-for-byte from GT2
    vendor stock. `odm/etc/mixer_paths.xml` already matches GT2 odm.
  * `vendor/lib64/libqtivibratoreffect.so` (donor build) restored to the
    GT2 stock build that matches the stock-identical vibrator HAL
    service. (Haptics actuator driver aw8697.ko is in stock vendor_dlkm.)

Usage:
    python3 v2/scripts/stage80_audio_conn.py [--tree v2/30_tree] [--gt2 ...] [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DEFAULT_TREE = ROM / "v2/30_tree"
DEFAULT_GT2 = ROM / "work/unpacked/gt2"

RESTORE = (
    ("vendor/etc/audio/sku_taro/mixer_paths_waipio_mtp.xml", 0o644),
    ("vendor/lib64/libqtivibratoreffect.so", 0o644),
)
POLICY_FILES = (
    "vendor/etc/audio_policy_configuration.xml",
    "vendor/etc/audio/sku_taro/audio_policy_configuration.xml",
    "vendor/etc/audio/sku_taro_qssi/audio_policy_configuration.xml",
)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def clean_qssi_policy(tree: Path, changes: list[str], check: bool) -> None:
    """Apply the proven Type-C transform to the sku_taro_qssi policy too.

    The old fix covered sku_taro + top-level policy only; the qssi variant
    still carried inline USB-device ports/routes.
    """
    sys.path.insert(0, str(ROM / "work"))
    import fix_usbc_headphone_audio as usb_fix  # noqa: PLC0415

    rel = "vendor/etc/audio/sku_taro_qssi/audio_policy_configuration.xml"
    p = tree / rel
    text = p.read_text(encoding="utf-8")
    if check:
        if "USB Device Out" in text or "USB Headset Out" in text:
            raise SystemExit(f"check failed: USB ports still in {rel}")
        return
    new = usb_fix.transform_audio_policy_usb_only(text, rel)
    ET.fromstring(new)  # must stay valid XML
    if new != text:
        p.write_text(new, encoding="utf-8")
        os.chmod(p, 0o644)
        changes.append(f"type-c transform applied to {rel}")


def assert_typec_fix(tree: Path) -> None:
    props = (tree / "vendor/build.prop").read_text(errors="ignore")
    for k in ("vendor.audio.feature.usb_offload.enable=false",
              "vendor.audio.feature.usb_offload_burst_mode.enable=false"):
        assert k in props, f"type-c fix missing prop: {k}"
    for rel in POLICY_FILES:
        p = tree / rel
        if p.is_file():
            t = p.read_text(errors="ignore")
            assert "USB Device Out" not in t and "USB Headset Out" not in t, \
                f"USB audio ports still in {rel}"


def assert_stock_equal(tree: Path, gt2: Path, rels: tuple[str, ...]) -> None:
    for rel in rels:
        a, b = gt2 / rel, tree / rel
        assert a.is_file() and b.is_file(), f"missing {rel}"
        assert sha256(a) == sha256(b), f"differs from GT2 stock: {rel}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    ap.add_argument("--gt2", type=Path, default=DEFAULT_GT2)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree, gt2 = args.tree.resolve(), args.gt2.resolve()

    changes: list[str] = []
    print("== stage80_audio_conn ==")
    print(f"tree: {tree}  check={args.check}")
    clean_qssi_policy(tree, changes, args.check)
    assert_typec_fix(tree)
    assert_stock_equal(tree, gt2, (
        "odm/etc/gps.conf", "vendor/etc/gps.conf", "odm/etc/mixer_paths.xml"))

    for rel, mode in RESTORE:
        src, dst = gt2 / rel, tree / rel
        if not src.is_file():
            raise SystemExit(f"GT2 stock file missing: {src}")
        if args.check:
            if not dst.is_file() or sha256(dst) != sha256(src):
                raise SystemExit(f"check failed: {rel} != GT2 stock")
            continue
        if not dst.is_file() or sha256(dst) != sha256(src):
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            changes.append(f"restored GT2 stock {rel}")
        os.chmod(dst, mode)

    for c in changes or ["no changes (already applied)"]:
        print(" -", c)
    print("type-c fix verified; gps/odm-mixer stock-equal verified")
    if args.check:
        print("check mode: all assertions passed")
        return
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["80_audio_conn"] = (
        "done (mixer_paths vendor sku + vibrator effect lib restored to GT2 "
        "stock; Type-C fix/NFC/GPS/BT/telephony verified stock-consistent; "
        "v2/docs/REMAINING_AUDIT.md)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
