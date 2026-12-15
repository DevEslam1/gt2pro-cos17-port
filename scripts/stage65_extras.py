#!/usr/bin/env python3
"""Stage 65 — extras cleanup: Plus-Key settings + sensor stack alignment.

1. Extra (Plus) button settings — REVERTED (2026-12-12, on-device):
   Removing `ro.oplus.key.actionbutton` + the two
   `actionbutton_title_unified_show*` app-features broke the Settings
   homepage (search entry and other homepage items missing; the donor
   homepage controller assembly depends on them). Both are restored;
   hiding the entry is NOT done by removal anymore. Sensor cleanup
   below is unchanged.

2. Sensors (audit vs GT2 stock, see v2/docs/SENSORS_AUDIT.md):
   The whole vendor/odm sensor stack (multihal service, SSC configs,
   hals.conf, sensor_config.json, init rc files, permission features)
   is already byte-identical to GT2 stock. Three donor leftovers are
   aligned back to stock:
     * `odm/lib[64]/hw/sensors.dynamic_sensor_hal.so` — donor extra;
       GT2 stock ships no such file (its hals.conf lists it, the loader
       tolerates the absence and runs on sensors.ssc.so only).
     * `vendor/lib/sensors.ssc.so` (32-bit) — donor build; the 64-bit
       stack (sensors.qti + multihal are aarch64) already matches stock.
     * `odm/bin/oplus_sensor_ssr` — donor-platform sensor-subsystem
       restart tool; restore the GT2 build that matches init.oplus.sensor.rc.
   `fpsensor_fingerprint.default.so` differs from stock but fingerprint
   unlock was device-verified on the old port — deliberately untouched.

Usage:
    python3 v2/scripts/stage65_extras.py [--tree v2/30_tree] [--gt2 ...] [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DEFAULT_TREE = ROM / "v2/30_tree"
DEFAULT_GT2 = ROM / "work/unpacked/gt2"

ACTIONBUTTON_PROP = "ro.oplus.key.actionbutton"
ACTIONBUTTON_FEATURES = (
    "com.oplus.actionbutton_title_unified_show",
    "com.oplus.actionbutton_title_unified_show_ENABLE",
)
DYNAMIC_HAL = (
    "odm/lib/hw/sensors.dynamic_sensor_hal.so",
    "odm/lib64/hw/sensors.dynamic_sensor_hal.so",
)
RESTORE_FROM_GT2 = (
    ("vendor/lib/sensors.ssc.so", 0o644),
    ("odm/bin/oplus_sensor_ssr", 0o755),
)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def clean_build_prop(path: Path, changes: list[str], check: bool) -> None:
    text = path.read_text(encoding="utf-8")
    kept = [l for l in text.splitlines() if not l.startswith(ACTIONBUTTON_PROP + "=")]
    removed = len(text.splitlines()) - len(kept)
    if check:
        if removed:
            raise SystemExit(f"check failed: {ACTIONBUTTON_PROP} still in build.prop")
        return
    if removed:
        path.write_text("\n".join(kept) + "\n", encoding="utf-8")
        changes.append(f"removed {ACTIONBUTTON_PROP} from my_product/build.prop")
    assert ACTIONBUTTON_PROP not in path.read_text(encoding="utf-8")


def clean_app_features(path: Path, changes: list[str], check: bool) -> None:
    text = path.read_text(encoding="utf-8")
    kept = [l for l in text.splitlines()
            if not any(f in l for f in ACTIONBUTTON_FEATURES)]
    removed = len(text.splitlines()) - len(kept)
    if check:
        if removed or "actionbutton" in text.lower():
            raise SystemExit("check failed: actionbutton features still present")
        return
    if removed:
        path.write_text("\n".join(kept) + "\n", encoding="utf-8")
        changes.append(f"removed {removed} actionbutton feature line(s)")
    new = path.read_text(encoding="utf-8")
    assert "actionbutton" not in new.lower()
    ET.fromstring(new)  # must stay valid XML


def clean_sensor_extras(tree: Path, gt2: Path, changes: list[str], check: bool) -> None:
    for rel in DYNAMIC_HAL:
        p = tree / rel
        if check:
            if p.exists() or p.is_symlink():
                raise SystemExit(f"check failed: extra dynamic HAL present: {rel}")
            continue
        if p.is_symlink() or p.is_file():
            p.unlink()
            changes.append(f"removed extra {rel}")
    # config lines for the removed files
    for rel_cfg in ("config/odm_fs_config", "config/odm_file_contexts"):
        p = tree / rel_cfg
        if not p.is_file():
            continue
        lines = p.read_text(encoding="utf-8").splitlines()
        kept = [l for l in lines if "sensors.dynamic_sensor_hal" not in l
                and r"sensors\.dynamic_sensor_hal" not in l]
        if check:
            if len(kept) != len(lines):
                raise SystemExit(f"check failed: dynamic HAL config lines in {rel_cfg}")
            continue
        if len(kept) != len(lines):
            p.write_text("\n".join(kept) + "\n", encoding="utf-8")
            changes.append(f"stripped dynamic HAL entries from {rel_cfg}")
    for rel, mode in RESTORE_FROM_GT2:
        src = gt2 / rel
        dst = tree / rel
        if not src.is_file():
            raise SystemExit(f"GT2 stock file missing: {src}")
        if check:
            if not dst.is_file() or sha256(dst) != sha256(src):
                raise SystemExit(f"check failed: {rel} != GT2 stock")
            continue
        if not dst.is_file() or sha256(dst) != sha256(src):
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            changes.append(f"restored GT2 stock {rel}")
        os.chmod(dst, mode)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    ap.add_argument("--gt2", type=Path, default=DEFAULT_GT2)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()
    gt2 = args.gt2.resolve()
    if not (tree / "my_product/build.prop").is_file():
        raise SystemExit(f"tree not found: {tree}")

    changes: list[str] = []
    print("== stage65_extras ==")
    print(f"tree: {tree}  check={args.check}")
    # button removal REVERTED (see docstring): prop/features restored in tree
    if not args.check:
        print(" - button settings: restored (stage65 revert)")
    clean_sensor_extras(tree, gt2, changes, args.check)

    for c in changes or ["no changes (already applied)"]:
        print(" -", c)
    if args.check:
        print("check mode: all assertions passed")
    else:
        import json
        state_path = ROM / "v2/STATE.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["stages"]["65_extras"] = (
            "done (Plus-Key removal REVERTED: prop+app-features restored, homepage/search broke without them; "
            "dynamic HAL extra removed; sensors.ssc.so(32)+oplus_sensor_ssr restored "
            "to GT2 stock; v2/scripts/stage65_extras.py)")
        state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")


if __name__ == "__main__":
    main()
