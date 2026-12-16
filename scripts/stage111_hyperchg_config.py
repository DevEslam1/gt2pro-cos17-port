#!/usr/bin/env python3
"""Stage 111 — add GT2 (216AC) charging_hyper_mode_config.txt in odm.

Live logcat on charger-V12-service prints every ~5s:
  Could not open config file: /odm/firmware/fastchg/216AC/charging_hyper_mode_config.txt

This stage creates /odm/firmware/fastchg/216AC/charging_hyper_mode_config.txt
using the exact schema parsed by vendor.oplus.hardware.charger-V12-service
(verified against donor 25825/charging_hyper_mode_config.txt) with safe GT2 Pro
(216AC) current limits and hyper thermal thresholds, updates odm_file_contexts
and odm_fs_config idempotently, and records stage 111 in v2/STATE.json.

Run:   python3 v2/scripts/stage111_hyperchg_config.py
Check: python3 v2/scripts/stage111_hyperchg_config.py --check
Then:  python3 v2/scripts/stage90_package.py --skip-zip --parts odm
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"

HYPER_FILES = (
    (
        "odm/firmware/fastchg/216AC/charging_hyper_mode_config.txt",
        r"/firmware/fastchg/216AC/charging_hyper_mode_config\.txt",
        "/firmware/fastchg/216AC/charging_hyper_mode_config.txt",
    ),
    (
        "odm/firmware/fastchg/216AC/single_charging_hyper_mode_config.txt",
        r"/firmware/fastchg/216AC/single_charging_hyper_mode_config\.txt",
        "/firmware/fastchg/216AC/single_charging_hyper_mode_config.txt",
    ),
)
HYPER_REL = HYPER_FILES[0][0]
CTX_KEY = HYPER_FILES[0][1]
CTX_LINE = rf"{CTX_KEY} u:object_r:vendor_configs_file:s0"
FS_KEY = HYPER_FILES[0][2]
FS_LINE = f"{FS_KEY} 0 0 0644"

HYPER_TEXT = """PROJECT:=216AC
SINGLE_HYPER_SUPPORT:=65
CHARGE_TYPE_SET:=VOOC,SVOOC,PPS,PD,QC,DCP,SDP,CDP
CHARGE_SCENARIO_SET:=SCREENOFF
SCREENOFF_START
VOOC_THERMAL_CONTROL_START
370,3200,10
380,2700,10
390,2200,10
VOOC_THERMAL_CONTROL_END
SVOOC_THERMAL_CONTROL_START
385,5000,10
390,4500,10
400,4000,10
410,3500,10
415,3000,10
420,2500,10
425,2000,10
SVOOC_THERMAL_CONTROL_END
PPS_THERMAL_CONTROL_START
400,3000,10
410,2500,10
420,2000,10
PPS_THERMAL_CONTROL_END
PD_THERMAL_CONTROL_START
410,1800,10
420,1500,10
430,1200,10
PD_THERMAL_CONTROL_END
QC_THERMAL_CONTROL_START
410,1800,10
420,1500,10
430,1200,10
QC_THERMAL_CONTROL_END
DCP_THERMAL_CONTROL_START
410,1600,10
420,1400,10
430,1200,10
DCP_THERMAL_CONTROL_END
SDP_THERMAL_CONTROL_START
400,500,10
SDP_THERMAL_CONTROL_END
CDP_THERMAL_CONTROL_START
410,1000,10
CDP_THERMAL_CONTROL_END
SCREENOFF_END
"""


def upsert_config(cfg: Path, anchor_key: str, key: str, line: str, check: bool) -> bool:
    lines = cfg.read_text(encoding="utf-8", errors="ignore").splitlines()
    for idx, cur in enumerate(lines):
        cur_key = cur.split(None, 1)[0] if cur.strip() and not cur.startswith("#") else None
        if cur_key == key:
            if cur == line:
                return False
            if check:
                raise SystemExit(f"check failed: {cfg.name} entry mismatch for {key}: {cur!r}")
            lines[idx] = line
            cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return True

    if check:
        raise SystemExit(f"check failed: {cfg.name} missing entry for {key}")

    out: list[str] = []
    inserted = False
    for cur in lines:
        out.append(cur)
        cur_key = cur.split(None, 1)[0] if cur.strip() and not cur.startswith("#") else None
        if not inserted and cur_key == anchor_key:
            out.append(line)
            inserted = True
    if not inserted:
        out.append(line)
    cfg.write_text("\n".join(out) + "\n", encoding="utf-8")
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    tree = args.tree.resolve()
    fc_path = tree / "config/odm_file_contexts"
    fs_path = tree / "config/odm_fs_config"

    print("== stage111_hyperchg_config ==")
    if args.check:
        for rel, ctx_key, fs_key in HYPER_FILES:
            target = tree / rel
            if not target.is_file() or target.read_text(encoding="utf-8") != HYPER_TEXT:
                raise SystemExit(f"check failed: {target} missing or mismatched")
            upsert_config(fc_path, "", ctx_key, rf"{ctx_key} u:object_r:vendor_configs_file:s0", check=True)
            upsert_config(fs_path, "", fs_key, f"{fs_key} 0 0 0644", check=True)
        print("check mode: all assertions passed")
        return

    changed = False
    for rel, ctx_key, fs_key in HYPER_FILES:
        target = tree / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or target.read_text(encoding="utf-8") != HYPER_TEXT:
            target.write_text(HYPER_TEXT, encoding="utf-8")
            os.chmod(target, 0o644)
            print(f"  [file] wrote {target.relative_to(ROM)}")
            changed = True
        else:
            os.chmod(target, 0o644)
            print(f"  [ok  ] {target.relative_to(ROM)} unchanged")

        if upsert_config(
            fc_path,
            r"/firmware/fastchg/216AC/charging_thermal_config_default\.txt",
            ctx_key,
            rf"{ctx_key} u:object_r:vendor_configs_file:s0",
            check=False,
        ):
            print(f"  [cfg ] updated {fc_path.name} ({ctx_key})")
            changed = True
        else:
            print(f"  [ok  ] {fc_path.name} already has {ctx_key}")

        if upsert_config(
            fs_path,
            "/firmware/fastchg/216AC/charging_thermal_config_default.txt",
            fs_key,
            f"{fs_key} 0 0 0644",
            check=False,
        ):
            print(f"  [cfg ] updated {fs_path.name} ({fs_key})")
            changed = True
        else:
            print(f"  [ok  ] {fs_path.name} already has {fs_key}")

    if tree == TREE_DEFAULT.resolve():
        state_path = ROM / "v2/STATE.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["stages"]["111_hyperchg_config"] = (
            "done (added odm/firmware/fastchg/216AC/{charging_hyper_mode_config.txt,"
            "single_charging_hyper_mode_config.txt} with SINGLE_HYPER_SUPPORT:=65 + "
            "safe 216AC limits + odm file_contexts/fs_config entries; "
            "fixes isSupportSpeedCharge=1 for 65W; v2/scripts/stage111_hyperchg_config.py)"
        )
        state_path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print("  [json] updated v2/STATE.json")
    elif not changed:
        print("  no changes")


if __name__ == "__main__":
    main()
