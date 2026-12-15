#!/usr/bin/env python3
"""Stage 112 — GT Mode thermal smoothing (odm) and ZRAM lz4 preference (vendor).

1. Smooths GT Mode thermal CPU/GPU frequency ceilings (indices 1..9 / 1..3) in
   odm/etc/temperature_profile/sys_thermal_control_config_gt.xml using
   live-verified SM8450 OPP values while leaving safety indices (CPU 0, 10..13;
   GPU 0, 4) and normal mode (sys_thermal_control_config.xml) untouched.
2. Prefers lz4 over zstdn in vendor/bin/init.kernel.post_boot-taro.sh
   select_zram_comp_algorithm() for lower decompression latency (retaining the
   exact lz4 fallback line expected by stage85_perf.py --check).

Run:   python3 v2/scripts/stage112_gt_thermal_and_zram_lz4.py
Check: python3 v2/scripts/stage112_gt_thermal_and_zram_lz4.py --check
Then:  python3 v2/scripts/stage90_package.py --skip-zip --parts odm,vendor
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"

GT_XML_REL = "odm/etc/temperature_profile/sys_thermal_control_config_gt.xml"
POST_BOOT_REL = "vendor/bin/init.kernel.post_boot-taro.sh"

CPU_LEVEL_UPDATES: dict[str, tuple[str, str]] = {
    "1": ("1785600,2342400,2284800", "1785600,2419200,2630400"),
    "2": ("1075200,1766400,2284800", "1478400,2112000,2515200"),
    "3": ("1785600,2227200,2054400", "1785600,2342400,2400000"),
    "4": ("1075200,1766400,2054400", "1478400,1996800,2284800"),
    "5": ("1075200,1651200,2054400", "1363200,1881600,2169600"),
    "6": ("1785600,2112000,1728000", "1785600,2227200,2054400"),
    "7": ("1478400,1996800,1612800", "1574400,2112000,1958400"),
    "8": ("1478400,1881600,1497600", "1574400,1996800,1843200"),
    "9": ("1478400,1651200,1497600", "1478400,1766400,1612800"),
}

GPU_LEVEL_UPDATES: dict[str, tuple[str, str]] = {
    "1": ("640000000", "734000000"),
    "2": ("599000000", "640000000"),
    "3": ("492000000", "545000000"),
}

OLD_ZRAM_FUNC = (
    "function select_zram_comp_algorithm() {\n"
    "\tif [ -r /sys/block/zram0/comp_algorithm ]; then\n"
    "\t\tcomp_avail=`cat /sys/block/zram0/comp_algorithm`\n"
    '\t\tcase " $comp_avail " in\n'
    '\t\t\t*" [zstdn] "*|*" zstdn "*) echo zstdn > /sys/block/zram0/comp_algorithm ;;\n'
    '\t\t\t*" [zstd] "*|*" zstd "*) echo zstd > /sys/block/zram0/comp_algorithm ;;\n'
    "\t\t\t*) echo lz4 > /sys/block/zram0/comp_algorithm ;;\n"
    "\t\tesac\n"
    "\tfi\n"
    "}"
)

NEW_ZRAM_FUNC = (
    "function select_zram_comp_algorithm() {\n"
    "\tif [ -r /sys/block/zram0/comp_algorithm ]; then\n"
    "\t\tcomp_avail=`cat /sys/block/zram0/comp_algorithm`\n"
    '\t\tcase " $comp_avail " in\n'
    '\t\t\t*" [lz4] "*|*" lz4 "*) echo lz4 > /sys/block/zram0/comp_algorithm ;;\n'
    '\t\t\t*" [zstdn] "*|*" zstdn "*) echo zstdn > /sys/block/zram0/comp_algorithm ;;\n'
    "\t\t\t*) echo lz4 > /sys/block/zram0/comp_algorithm ;;\n"
    "\t\tesac\n"
    "\tfi\n"
    "}"
)


def patch_config_block(
    text: str,
    config_name: str,
    attr_name: str,
    updates: dict[str, tuple[str, str]],
    check: bool,
) -> tuple[str, int]:
    block_re = re.compile(
        rf'(<config\s+name="{re.escape(config_name)}">)(.*?)(</config>)',
        re.DOTALL,
    )
    matches = list(block_re.finditer(text))
    if len(matches) != 1:
        raise SystemExit(
            f"expected exactly 1 <config name=\"{config_name}\"> block, found {len(matches)}"
        )

    match = matches[0]
    body = match.group(2)
    modified = 0

    for idx, (old_val, new_val) in updates.items():
        level_re = re.compile(
            rf'(<level\s+index="{re.escape(idx)}"[^>]*?\b{re.escape(attr_name)}=")([^"]+)(")',
        )
        level_matches = list(level_re.finditer(body))
        if len(level_matches) != 1:
            raise SystemExit(
                f"{config_name} index={idx}: expected 1 match, found {len(level_matches)}"
            )
        lm = level_matches[0]
        cur_val = lm.group(2)
        if cur_val == new_val:
            continue
        if check:
            raise SystemExit(
                f"check failed: {config_name} index={idx} {attr_name}={cur_val!r} != {new_val!r}"
            )
        if cur_val != old_val:
            raise SystemExit(
                f"{config_name} index={idx}: unexpected {attr_name}={cur_val!r} "
                f"(expected {old_val!r} or {new_val!r})"
            )
        body = body[: lm.start(2)] + new_val + body[lm.end(2) :]
        modified += 1

    if modified == 0:
        return text, 0
    return text[: match.start(2)] + body + text[match.end(2) :], modified


def patch_gt_thermal(path: Path, changes: list[str], check: bool) -> None:
    if not path.is_file():
        raise SystemExit(f"missing GT thermal config: {path}")
    text = path.read_text(encoding="utf-8")
    text, cpu_n = patch_config_block(
        text, "thermal_cpulevel", "maxCpuFreq", CPU_LEVEL_UPDATES, check
    )
    text, gpu_n = patch_config_block(
        text, "thermal_gpulevel", "maxGpuFreq", GPU_LEVEL_UPDATES, check
    )
    if check:
        ET.parse(path)
        return
    if cpu_n or gpu_n:
        path.write_text(text, encoding="utf-8")
        os.chmod(path, 0o644)
        changes.append(
            f"smoothed {GT_XML_REL} (cpu levels updated={cpu_n}, gpu levels updated={gpu_n})"
        )
    ET.parse(path)


def patch_zram_algo(path: Path, changes: list[str], check: bool) -> None:
    if not path.is_file():
        raise SystemExit(f"missing post_boot script: {path}")
    text = path.read_text(encoding="utf-8")
    if NEW_ZRAM_FUNC in text:
        if check:
            res = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
            if res.returncode != 0:
                raise SystemExit(f"check failed: bash -n error: {res.stderr}")
        return
    if check:
        raise SystemExit("check failed: select_zram_comp_algorithm() does not prefer lz4")
    if OLD_ZRAM_FUNC not in text:
        raise SystemExit("unexpected select_zram_comp_algorithm() shape in post_boot script")
    if text.count(OLD_ZRAM_FUNC) != 1:
        raise SystemExit("expected exactly 1 select_zram_comp_algorithm() definition")
    updated = text.replace(OLD_ZRAM_FUNC, NEW_ZRAM_FUNC, 1)
    mode = os.stat(path).st_mode & 0o777
    path.write_text(updated, encoding="utf-8")
    os.chmod(path, mode)
    res = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"bash -n failed after edit: {res.stderr}")
    changes.append(f"updated {POST_BOOT_REL}: select_zram_comp_algorithm() prefers lz4")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    tree = args.tree.resolve()
    changes: list[str] = []
    print("== stage112_gt_thermal_and_zram_lz4 ==")
    print(f"tree: {tree}  check={args.check}")

    patch_gt_thermal(tree / GT_XML_REL, changes, args.check)
    patch_zram_algo(tree / POST_BOOT_REL, changes, args.check)

    for c in changes or ["no changes (already applied)"]:
        print(" -", c)

    if args.check:
        print("check mode: all assertions passed")
        return

    if tree == TREE_DEFAULT.resolve():
        state_path = ROM / "v2/STATE.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["stages"]["112_gt_thermal_and_zram_lz4"] = (
            "done (smoothed GT Mode thermal_cpulevel 1..9 & thermal_gpulevel 1..3 in "
            "odm/etc/temperature_profile/sys_thermal_control_config_gt.xml with live OPPs, "
            "safety/normal profiles untouched; updated vendor/bin/init.kernel.post_boot-taro.sh "
            "select_zram_comp_algorithm() to prefer lz4 over zstdn; "
            "v2/scripts/stage112_gt_thermal_and_zram_lz4.py)"
        )
        state_path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print("  [json] updated v2/STATE.json")


if __name__ == "__main__":
    main()
