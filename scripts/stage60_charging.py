#!/usr/bin/env python3
"""Stage 60 — charging: VOOC / SuperVOOC / PPS / PD / QC / DCP + smart charging.

Audit outcome (see v2/docs/CHARGING_AUDIT.md):

  * `odm/etc/charge.cfg` is byte-identical to GT2 stock — untouched.
  * The donor V12 HAL is the correct COS17 client and parses the GT2
    thermal table from `/odm/firmware/fastchg/216AC/` (live-verified).
  * The donor-only fastchg tables (smart_chg OCV, soh, fuel-gauge, eis,
    si-loss, bms-heating, dchg-ctrl) are battery-model specific to the
    OnePlus 16 cell. GT2 stock never shipped them and the HAL falls back
    exactly like it does on stock — they must NOT be copied over.
  * The "fast at first, then drops hard" feel comes from cliff thermal
    steps (VOOC 3200->2200 mA in one degree, PD/QC 1800->1200 mA) and
    from the kernel warm-zone / screen-on LED current limits in dtbo.
    The previous build lost the dtbo warm-limit patch while keeping the
    raised HAL table, an untested inconsistent pair.

What this stage enforces (idempotent):

  1. `charging_thermal_config_default.txt` (flat + `216AC/` copies):
     GT2 endpoints kept (VOOC/SVOOC/PPS stock, PD/QC/DCP raised), but
     every >500 mA cliff is split into ~500 mA steps, the same smoothed
     shape the donor uses for SVOOC/UFCS. SDP/CDP unchanged.
  2. `feature_com.android.battery.xml`: battery-health + life-mode
     features restored; `smartchargeswitch.open` (smart charge switch
     default-open) and `longchargeprotection.ai` (HAL AiLongCharge)
     stay absent, so smart/AI charging defaults OFF. No wireless
     feature (GT2 has no coil).
  3. `dtbo.img`: warm-zone limits patch (pd/qc warm 700->1200 mA,
     generic warm 700->1100 mA, led-on warm 300->500 mA, led input
     1200->1500 mA), thresholds untouched, AVB hash footer re-attached
     and verified. Output: `v2/50_patches/dtbo.img`; stage90 prefers it.

Usage:
    python3 v2/scripts/stage60_charging.py [--check] [--tree v2/30_tree]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"
STOCK_DTBO = ROM / "v2/20_target/images/dtbo.img"
PATCHED_DTBO = ROM / "v2/50_patches/dtbo.img"
AVBTOOL = ROM / "tools/bin/avbtool.py"
WORK = ROM / "work"

# reuse the proven FDT parser/verifier from the previous powerbank patch
sys.path.insert(0, str(WORK))
import fix_powerbank_charging_speed as fx  # noqa: E402

HEADER = [
    "PROJECT:=216AC",
    "CHARGE_TYPE_SET:=VOOC,SVOOC,PPS,PD,QC,DCP,SDP,CDP",
    "CHARGE_SCENARIO_SET:=SCREENOFF",
    "SCREENOFF_START",
]

# final (smoothed) sections; endpoints == GT2 stock (VOOC/SVOOC/PPS/SDP/CDP)
# or the previously raised values (PD/QC/DCP)
TARGET_SECTIONS: dict[str, list[str]] = {
    "VOOC_THERMAL_CONTROL": ["360,3200,10", "370,2700,10", "380,2200,10"],
    "SVOOC_THERMAL_CONTROL": [
        "370,5000,10", "375,4500,10", "380,4000,10", "385,3500,10",
        "390,3000,10", "400,2500,10", "410,2000,10",
    ],
    "PPS_THERMAL_CONTROL": ["390,3000,10", "400,2500,10", "410,2000,10"],
    "PD_THERMAL_CONTROL": ["410,1800,10", "420,1500,10", "430,1200,10"],
    "QC_THERMAL_CONTROL": ["410,1800,10", "420,1500,10", "430,1200,10"],
    "DCP_THERMAL_CONTROL": ["410,1600,10", "420,1400,10", "430,1200,10"],
    "SDP_THERMAL_CONTROL": ["400,500,10"],
    "CDP_THERMAL_CONTROL": ["410,1000,10"],
}
SECTION_ORDER = list(TARGET_SECTIONS)

# accepted pre-existing bodies (stock / powerbank-raised / already smoothed)
ACCEPTED: dict[str, list[list[str]]] = {
    "VOOC_THERMAL_CONTROL": [
        ["360,3200,10", "380,2200,10"], TARGET_SECTIONS["VOOC_THERMAL_CONTROL"]],
    "SVOOC_THERMAL_CONTROL": [
        ["370,5000,10", "380,4000,10", "390,3000,10", "410,2000,10"],
        TARGET_SECTIONS["SVOOC_THERMAL_CONTROL"]],
    "PPS_THERMAL_CONTROL": [
        ["390,3000,10", "410,2000,10"], TARGET_SECTIONS["PPS_THERMAL_CONTROL"]],
    "PD_THERMAL_CONTROL": [
        ["400,1500,10", "410,1000,10"], ["410,1800,10", "430,1200,10"],
        TARGET_SECTIONS["PD_THERMAL_CONTROL"]],
    "QC_THERMAL_CONTROL": [
        ["400,1500,10", "410,1000,10"], ["410,1800,10", "430,1200,10"],
        TARGET_SECTIONS["QC_THERMAL_CONTROL"]],
    "DCP_THERMAL_CONTROL": [
        ["390,1500,10", "410,1000,10"], ["410,1600,10", "430,1200,10"],
        TARGET_SECTIONS["DCP_THERMAL_CONTROL"]],
    "SDP_THERMAL_CONTROL": [["400,500,10"]],
    "CDP_THERMAL_CONTROL": [["410,1000,10"]],
}

BATTERY_XML_REL = "my_product/etc/extension/feature_com.android.battery.xml"
BATTERY_XML_TEXT = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    "\n"
    "<extend_features>\n"
    '    <app_feature name="com.oplus.battery.life.mode.notificate" args="int:1"/>\n'
    '    <app_feature name="os.charge.settings.batterysettings.batteryhealth"/>\n'
    '    <app_feature name="com.oplus.battery.support.smart_refresh" />\n'
    '    <app_feature name="com.oplus.battery.speed_charge_mode" args="boolean:true"/>\n'
    "</extend_features>\n"
)
FORBIDDEN_FEATURES = (
    "os.charge.settings.smartchargeswitch.open",
    "os.charge.settings.longchargeprotection.ai",
    "oplus.power.onwirelesscharger.support",
)


def render_thermal() -> str:
    lines = list(HEADER)
    for sec in SECTION_ORDER:
        lines.append(f"{sec}_START")
        lines.extend(TARGET_SECTIONS[sec])
        lines.append(f"{sec}_END")
    lines.append("SCREENOFF_END")
    return "\n".join(lines) + "\n"


def check_thermal_text(text: str, label: str) -> None:
    if "\r" in text:
        raise SystemExit(f"{label}: CR detected")
    lines = text.splitlines()
    if lines[:4] != HEADER or lines[-1] != "SCREENOFF_END":
        raise SystemExit(f"{label}: header/footer mismatch")
    for sec in SECTION_ORDER:
        s = lines.index(f"{sec}_START")
        e = lines.index(f"{sec}_END", s)
        body = lines[s + 1:e]
        if body not in ACCEPTED[sec]:
            raise SystemExit(f"{label}: unexpected {sec} body: {body}")


def patch_thermal(path: Path, changes: list[str], check: bool) -> None:
    if not path.is_file():
        raise SystemExit(f"missing thermal config: {path}")
    text = path.read_text(encoding="utf-8")
    check_thermal_text(text, str(path))
    target = render_thermal()
    if check:
        if text != target:
            raise SystemExit(f"check failed: {path} not smoothed")
        return
    if text != target:
        path.write_text(target, encoding="utf-8")
        changes.append(f"smoothed {path.name} under {path.parent.name}")
    os.chmod(path, 0o644)


def patch_battery_xml(path: Path, changes: list[str], check: bool) -> None:
    if check:
        if not path.is_file() or path.read_text(encoding="utf-8") != BATTERY_XML_TEXT:
            raise SystemExit("check failed: battery feature xml mismatch")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file() or path.read_text(encoding="utf-8") != BATTERY_XML_TEXT:
        path.write_text(BATTERY_XML_TEXT, encoding="utf-8")
        changes.append("battery.xml: health+life-mode restored, smart/AI charge default OFF")
    os.chmod(path, 0o644)
    # self-verify XML + feature set
    root = ET.parse(path).getroot()
    assert root.tag == "extend_features"
    names = {e.attrib.get("name") for e in root.findall("app_feature")}
    assert names == {
        "com.oplus.battery.life.mode.notificate",
        "os.charge.settings.batterysettings.batteryhealth",
        "com.oplus.battery.support.smart_refresh",
        "com.oplus.battery.speed_charge_mode",
    }, names
    for bad in FORBIDDEN_FEATURES:
        assert bad not in names


def dtbo_values(blob: bytes) -> tuple[dict[str, int], dict[str, int]]:
    _total_size, dt_sz = fx.parse_dtbo_header(blob)
    fdt = bytes(blob[fx.DTBO_ENTRY_OFFSET:fx.DTBO_ENTRY_OFFSET + dt_sz])
    props = fx.parse_fdt_node_props(fdt, "/fragment@42/__overlay__")
    vals = {n: struct.unpack(">I", props[n][2])[0] for n in fx.DTBO_PATCHES if n in props}
    thr = {n: struct.unpack(">I", props[n][2])[0]
           for n in fx.DTBO_UNCHANGED_THRESHOLDS if n in props}
    return vals, thr


def patch_dtbo(changes: list[str], check: bool) -> None:
    if check:
        if not PATCHED_DTBO.is_file():
            raise SystemExit(f"check failed: patched dtbo missing: {PATCHED_DTBO}")
        fx.verify_dtbo_image(PATCHED_DTBO)
        return
    if PATCHED_DTBO.is_file():
        try:
            fx.verify_dtbo_image(PATCHED_DTBO)
            print("  dtbo: already patched (AVB verified)")
            return
        except (subprocess.CalledProcessError, AssertionError, OSError, struct.error):
            pass
    stock = STOCK_DTBO.read_bytes()
    payload = bytearray(stock[:fx.DTBO_TOTAL_SIZE])
    fx.parse_dtbo_header(bytes(payload))
    fdt = bytes(payload[fx.DTBO_ENTRY_OFFSET:fx.DTBO_ENTRY_OFFSET + fx.DTBO_ENTRY_SIZE])
    props = fx.parse_fdt_node_props(fdt, "/fragment@42/__overlay__")
    for pname, (orig, new) in fx.DTBO_PATCHES.items():
        plen, off, raw = props[pname]
        assert plen == 4, pname
        cur = struct.unpack(">I", raw)[0]
        assert cur == orig, f"{pname}: stock value {cur} != expected {orig}"
        struct.pack_into(">I", payload, fx.DTBO_ENTRY_OFFSET + off, new)
    for pname, exp in fx.DTBO_UNCHANGED_THRESHOLDS.items():
        cur = struct.unpack(">I", props[pname][2])[0]
        assert cur == exp, f"{pname}: threshold changed {cur} != {exp}"
    patched = bytes(payload)

    if PATCHED_DTBO.is_file() and \
            PATCHED_DTBO.read_bytes()[:fx.DTBO_TOTAL_SIZE] == patched:
        fx.verify_dtbo_image(PATCHED_DTBO)
        print("  dtbo: already patched (AVB verified)")
        return

    PATCHED_DTBO.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="stage60_dtbo_") as td:
        staged = Path(td) / "dtbo.img"
        staged.write_bytes(patched)
        subprocess.run(
            ["python3", str(AVBTOOL), "add_hash_footer",
             "--image", str(staged),
             "--partition_name", "dtbo",
             "--partition_size", str(fx.DTBO_PARTITION_SIZE),
             "--hash_algorithm", "sha256",
             "--prop", fx.DTBO_FINGERPRINT_PROP],
            check=True, capture_output=True, text=True)
        fx.verify_dtbo_image(staged)
        shutil.copyfile(staged, PATCHED_DTBO)
    os.chmod(PATCHED_DTBO, 0o644)
    sha = hashlib.sha256(PATCHED_DTBO.read_bytes()).hexdigest()
    changes.append(f"dtbo warm limits patched -> {PATCHED_DTBO.relative_to(ROM)} sha {sha[:12]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()
    if not (tree / "odm/firmware/fastchg").is_dir():
        raise SystemExit(f"tree fastchg dir missing: {tree}")

    changes: list[str] = []
    print("== stage60_charging ==")
    print(f"tree: {tree}  check={args.check}")
    for rel in ("odm/firmware/fastchg/charging_thermal_config_default.txt",
                "odm/firmware/fastchg/216AC/charging_thermal_config_default.txt"):
        patch_thermal(tree / rel, changes, args.check)
    patch_battery_xml(tree / BATTERY_XML_REL, changes, args.check)
    patch_dtbo(changes, args.check)

    for c in changes or ["no changes (already applied)"]:
        print(" -", c)
    if args.check:
        print("check mode: all assertions passed")
    else:
        import json
        state_path = ROM / "v2/STATE.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["stages"]["60_charging"] = (
            "done (thermal cliffs smoothed ~500mA steps; smart/AI charge "
            "default OFF; speed_charge_mode enabled; dtbo warm-limit patch "
            "restored+AVB verified; v2/scripts/stage60_charging.py, "
            "v2/docs/CHARGING_AUDIT.md)")
        state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")


if __name__ == "__main__":
    main()
