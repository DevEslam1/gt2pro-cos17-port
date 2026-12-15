#!/usr/bin/env python3
"""Stage 85 — performance audit fixes (CPU / GPU / RAM / Vulkan / ZRAM).

Audit outcome (v2/docs/PERFORMANCE_AUDIT.md) — most of the author's
perf tuning is intentional and kept (guarded WALT/uclamp sched tweaks,
SSG IO block, VM tuning, donor LMK thresholds for the COS17 lmkd
strategy, `ro.hwui.use_vulkan=false` from fix_video_skiagl: Adreno-12
Vulkan HWUI caused AV1 green-striping, NE2210-aligned).

Applied fixes:
  1. ZRAM algorithm selector recursion bug:
     `select_zram_comp_algorithm()` in post_boot recursed into itself
     when neither zstdn nor zstd was listed by
     /sys/block/zram0/comp_algorithm — an infinite loop that would
     stall the post-boot script (and the vendor.post_boot.parsed prop)
     on any future kernel/module combo without zstd. zstd IS present
     today (oplus_bsp_hybridswap_zram registers zstd/zstdn), but the
     fallback is now the stock `lz4` instead of recursion.
  2. Restore GT2-stock `debug.sf.disable_backpressure=1` in
     vendor/build.prop (smoothness tuning the donor dropped;
     stage30's display props are untouched, predict_hwc stays 0).

Usage:
    python3 v2/scripts/stage85_perf.py [--tree v2/30_tree] [--check]
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DEFAULT_TREE = ROM / "v2/30_tree"
POST_BOOT = "vendor/bin/init.kernel.post_boot-taro.sh"
BAD_LINE = "\t\t\t*) select_zram_comp_algorithm ;;"
GOOD_LINE = "\t\t\t*) echo lz4 > /sys/block/zram0/comp_algorithm ;;"
PROP = "debug.sf.disable_backpressure=1"


def fix_post_boot(path: Path, changes: list[str], check: bool) -> None:
    text = path.read_text(encoding="utf-8")
    if GOOD_LINE in text and BAD_LINE not in text:
        return
    if check:
        raise SystemExit("check failed: zram selector recursion still present")
    assert BAD_LINE in text, "unexpected post_boot zram selector shape"
    path.write_text(text.replace(BAD_LINE, GOOD_LINE), encoding="utf-8")
    changes.append("zram selector: recursion -> lz4 fallback")
    res = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def fix_prop(path: Path, changes: list[str], check: bool) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    hits = [i for i, l in enumerate(lines) if l.startswith("debug.sf.disable_backpressure=")]
    if check:
        if not hits or lines[hits[0]] != PROP:
            raise SystemExit("check failed: disable_backpressure != 1")
        return
    if hits:
        if lines[hits[0]] != PROP:
            lines[hits[0]] = PROP
            changes.append("debug.sf.disable_backpressure set to 1")
    else:
        lines.append(PROP)
        changes.append("debug.sf.disable_backpressure=1 added (GT2 stock)")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()
    print("== stage85_perf ==")
    print(f"tree: {tree}  check={args.check}")
    changes: list[str] = []
    fix_post_boot(tree / POST_BOOT, changes, args.check)
    fix_prop(tree / "vendor/build.prop", changes, args.check)
    # invariants that must survive (deliberate author/display decisions)
    props = (tree / "vendor/build.prop").read_text(errors="ignore")
    assert "ro.hwui.use_vulkan=false" in props, "skiagl decision lost"
    assert "debug.sf.predict_hwc_composition_strategy=0" in props, "stage30 decision lost"
    for c in changes or ["no changes (already applied)"]:
        print(" -", c)
    if args.check:
        print("check mode: all assertions passed")
        return
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["85_perf"] = (
        "done (zram selector recursion fixed -> lz4 fallback; "
        "disable_backpressure=1 restored; skiagl + predict_hwc=0 kept; "
        "v2/docs/PERFORMANCE_AUDIT.md)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
