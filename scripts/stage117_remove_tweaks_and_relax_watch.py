#!/usr/bin/env python3
"""Stage 117 — remove GT2ProTweaks priv-app and relax gt2pro_dpi_watch.sh polling.

1. Remove `system_ext/priv-app/GT2ProTweaks/` and its `system_ext_fs_config` /
   `system_ext_file_contexts` entries (dual-flash, DPI 480 persistence, and
   panel backlight fixes are already native in ROM / system frameworks).
2. In `system_ext/bin/gt2pro_dpi_watch.sh`:
   - Remove the dead `gt2pro_reboot_req` Global setting poll used by GT2ProTweaks.
   - Increase screen-on poll interval from `sleep 2` to `sleep 15` (7.5x fewer
     wakeups) and screen-off sleep from `sleep 30` to `sleep 60`, adjusting
     periodic `apply_runtime_fixes` from `TICK % 150` (300s) to `TICK % 20` (300s).

Run:   python3 v2/scripts/stage117_remove_tweaks_and_relax_watch.py
Check: python3 v2/scripts/stage117_remove_tweaks_and_relax_watch.py --check
Then:  python3 v2/scripts/stage90_package.py --skip-zip --parts system_ext
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"

TWEAKS_REL = "system_ext/priv-app/GT2ProTweaks"
WATCH_REL = "system_ext/bin/gt2pro_dpi_watch.sh"
FS_CFG_REL = "config/system_ext_fs_config"
FILE_CTX_REL = "config/system_ext_file_contexts"

OLD_REBOOT_BOOT = "# Clear any stale one-shot reboot request before starting loop\ndel_setting global gt2pro_reboot_req\n\n"
OLD_REBOOT_LOOP = (
    '    REQ=$(get_setting global gt2pro_reboot_req)\n'
    '    case "$REQ" in\n'
    '        bootloader:*)\n'
    '            del_setting global gt2pro_reboot_req\n'
    '            sync\n'
    '            reboot bootloader\n'
    '            exit 0\n'
    '            ;;\n'
    '        recovery:*)\n'
    '            del_setting global gt2pro_reboot_req\n'
    '            sync\n'
    '            reboot recovery\n'
    '            exit 0\n'
    '            ;;\n'
    '    esac\n\n'
)


def _strip_config_lines(path: Path, needles: tuple[str, ...]) -> int:
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = [ln for ln in lines if not any(n in ln for n in needles)]
    removed = len(lines) - len(kept)
    if removed:
        path.write_text("\n".join(kept) + "\n", encoding="utf-8", newline="\n")
    return removed


def _patch_watch(watch_path: Path) -> bool:
    orig = watch_path.read_text(encoding="utf-8")
    txt = orig.replace(OLD_REBOOT_BOOT, "").replace(OLD_REBOOT_LOOP, "")
    txt = re.sub(
        r"(if ! is_screen_on; then\n\s+TICK=0\n\s+)sleep 30\b",
        r"\g<1>sleep 60",
        txt,
        count=1,
    )
    txt = txt.replace(
        "if [ $((TICK % 150)) -eq 0 ]; then",
        "if [ $((TICK % 20)) -eq 0 ]; then",
        1,
    )
    txt = re.sub(
        r"(TICK=\$\(\(TICK \+ 1\)\)\n\s+)sleep 2\b",
        r"\g<1>sleep 15",
        txt,
        count=1,
    )
    if txt != orig:
        watch_path.write_text(txt, encoding="utf-8", newline="\n")
        return True
    return False


def check(tree: Path) -> None:
    tweaks_dir = tree / TWEAKS_REL
    assert not tweaks_dir.exists(), f"{tweaks_dir} still exists"
    fs_cfg = (tree / FS_CFG_REL).read_text(encoding="utf-8")
    f_ctx = (tree / FILE_CTX_REL).read_text(encoding="utf-8")
    assert "GT2ProTweaks" not in fs_cfg, "GT2ProTweaks still in system_ext_fs_config"
    assert "GT2ProTweaks" not in f_ctx, "GT2ProTweaks still in system_ext_file_contexts"

    watch = tree / WATCH_REL
    wtxt = watch.read_text(encoding="utf-8")
    assert 'STATE_DIR="/data/local/tmp/gt2pro_tweaks"' in wtxt
    assert "sync_dpi_persist()" in wtxt
    assert "gt2pro_reboot_req" not in wtxt, "gt2pro_reboot_req still present in gt2pro_dpi_watch.sh"
    assert "\n        sleep 60\n" in wtxt, "screen-off sleep 60 missing"
    assert "\n    sleep 15\n" in wtxt, "screen-on sleep 15 missing"
    assert "TICK % 20" in wtxt, "TICK % 20 missing"
    subprocess.run(["sh", "-n", str(watch)], check=True)
    print("  [ok  ] GT2ProTweaks removed; gt2pro_dpi_watch.sh relaxed (15s on / 60s off) + sh -n valid")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    tree = args.tree.resolve()
    print("== stage117_remove_tweaks_and_relax_watch ==")
    if args.check:
        check(tree)
        print("check mode: all assertions passed")
        return

    tweaks_dir = tree / TWEAKS_REL
    if tweaks_dir.exists():
        shutil.rmtree(tweaks_dir)
        print(f"  [del ] {TWEAKS_REL}")
    else:
        print(f"  [ok  ] {TWEAKS_REL} already absent")

    n_cfg = _strip_config_lines(tree / FS_CFG_REL, ("/priv-app/GT2ProTweaks",))
    n_ctx = _strip_config_lines(tree / FILE_CTX_REL, ("/priv-app/GT2ProTweaks",))
    print(f"  [cfg ] removed {n_cfg} fs_config + {n_ctx} file_contexts lines")

    changed = _patch_watch(tree / WATCH_REL)
    print(f"  [{'edit' if changed else 'ok  '}] {WATCH_REL}")

    check(tree)

    if tree == TREE_DEFAULT.resolve():
        state_path = ROM / "v2/STATE.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["stages"]["117_remove_tweaks_and_relax_watch"] = (
            "done (removed system_ext/priv-app/GT2ProTweaks + fs_config/file_contexts entries; "
            "removed dead gt2pro_reboot_req from gt2pro_dpi_watch.sh and relaxed loop sleep to "
            "15s screen-on / 60s screen-off; v2/scripts/stage117_remove_tweaks_and_relax_watch.py)"
        )
        state_path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print("  [json] updated v2/STATE.json")


if __name__ == "__main__":
    main()
