#!/usr/bin/env python3
"""Stage 120: Wi-Fi latency/stall INI optimization + Dolby double-chain/leveler audio fix.

1. Delegates Wi-Fi WCNSS_qcom_cfg.ini optimization to stage88 (--ini-only), keeping
   stage117 (GT2ProTweaks removal) untouched:
     - Bumps #OplusVersion=2099123103 so odm/bin/init.oplus.wifi.sh refreshes
       stale /mnt/vendor/persist/wlan/WCNSS_qcom_cfg.ini on boot.
     - Relaxes aggressive sleep/beacon/TWT/roam settings causing multi-second stalls:
       gRuntimePMDelay=5000, gEnableModulatedDTIM=1, gMaxLIModulatedDTIM=1,
       enable_mod_dtim_on_system_suspend=0, bcast_twt=0, enable_twt=0,
       gNeighborLookupThreshold=82, gper_roam_enabled=0, gper_roam_low_rate_th=50,
       gEnableNUDTracking=0.
2. Eliminates low-volume audio auto-ramping / over-amplification:
     - Rebuilds stage100 libaudiox_dolby_bridge.so as a transparent pass-through
       so AudioxService (Effect ID 19) stops running a second Movie-mode
       libswdap_v3_6.so chain on top of DolbyBridgeService (Effect ID 11).
     - Restores GT2 Pro stock odm/etc/dolby/multimedia_dolby_dax_default.xml
       (replacing inflated volume-leveler-amount/volmax-boost edits) and
       disables volume-leveler-enable/mi-dv-leveler-steering across all profiles.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
STOCK_ODM_IMG = ROM / "v2/20_target/images/odm.img"
EXTRACT_EROFS = ROM / "tools/bin/extract.erofs"

DAX_XML = TREE / "odm/etc/dolby/multimedia_dolby_dax_default.xml"
DAX_BACKUP = ROM / "v2/50_patches/multimedia_dolby_dax_default.xml.pre120"

STAGE88 = ROM / "v2/scripts/stage88_bake_tweaks.py"
STAGE100 = ROM / "v2/scripts/stage100_native_dolby_bridge.py"
STAGE117 = ROM / "v2/scripts/stage117_remove_tweaks_and_relax_watch.py"


def _extract_stock_dax_xml() -> bytes:
    assert STOCK_ODM_IMG.is_file(), f"missing {STOCK_ODM_IMG}"
    assert EXTRACT_EROFS.is_file(), f"missing {EXTRACT_EROFS}"
    with tempfile.TemporaryDirectory(prefix="stage120_") as td_s:
        td = Path(td_s)
        subprocess.run(
            [str(EXTRACT_EROFS), "-i", str(STOCK_ODM_IMG), "-o", str(td), "-x"],
            check=True,
            capture_output=True,
        )
        for cand in (
            td / "odm/etc/dolby/multimedia_dolby_dax_default.xml",
            td / "etc/dolby/multimedia_dolby_dax_default.xml",
        ):
            if cand.is_file():
                return cand.read_bytes()
    raise FileNotFoundError("etc/dolby/multimedia_dolby_dax_default.xml not found in stock odm.img")


def patch_dax_xml() -> str:
    assert DAX_XML.is_file(), f"missing {DAX_XML}"
    if not DAX_BACKUP.is_file():
        DAX_BACKUP.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DAX_XML, DAX_BACKUP)
        print(f"  backed up {DAX_XML.relative_to(ROM)} -> {DAX_BACKUP.relative_to(ROM)}")

    stock_bytes = _extract_stock_dax_xml()
    root = ET.fromstring(stock_bytes)

    changed = 0
    for tag, target in (
        ("volume-leveler-enable", "false"),
        ("volume-leveler-amount", "0"),
        ("mi-dv-leveler-steering-enable", "false"),
    ):
        for el in root.iter(tag):
            if el.attrib.get("value") != target:
                el.set("value", target)
                changed += 1

    ET.indent(root, space="  ")
    out = "<?xml version='1.0' encoding='utf-8'?>\n" + ET.tostring(root, encoding="unicode") + "\n"
    cur = DAX_XML.read_text(encoding="utf-8", errors="replace")
    if out == cur:
        return f"already patched ({changed} leveler tags neutralized from stock)"
    DAX_XML.write_text(out, encoding="utf-8", newline="\n")
    return f"restored stock tuning + disabled leveler ({changed} tags updated)"


def check() -> None:
    for script, args in (
        (STAGE88, ["--ini-only", "--check"]),
        (STAGE100, ["--check"]),
        (STAGE117, ["--check"]),
    ):
        subprocess.run([sys.executable, str(script), *args], check=True)

    assert DAX_XML.is_file(), f"missing {DAX_XML}"
    root = ET.parse(DAX_XML).getroot()
    for el in root.iter("volume-leveler-enable"):
        assert el.attrib.get("value") == "false", f"volume-leveler-enable still {el.attrib}"
    for el in root.iter("volume-leveler-amount"):
        assert el.attrib.get("value") == "0", f"volume-leveler-amount still {el.attrib}"
    for el in root.iter("mi-dv-leveler-steering-enable"):
        assert el.attrib.get("value") == "false", f"mi-dv-leveler-steering-enable still {el.attrib}"
    print("check OK: Wi-Fi INIs, pass-through AudioX bridge, stage117, and leveler-free stock DAX XML verified")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage120_wifi_and_audio_fix ==")
    if args.check:
        check()
        return

    subprocess.run([sys.executable, str(STAGE88), "--ini-only"], check=True)
    subprocess.run([sys.executable, str(STAGE100)], check=True)
    print(f"  dax xml: {patch_dax_xml()}")
    check()

    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["120_wifi_and_audio_fix"] = (
        "done (Wi-Fi WCNSS_qcom_cfg.ini tuned + #OplusVersion=2099123103 for persist refresh; "
        "Audiox Dolby Bridge pass-through prevents duplicate Movie-mode libswdap_v3_6 processing; "
        "GT2 stock multimedia_dolby_dax_default.xml restored with volume-leveler disabled)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
