#!/usr/bin/env python3
"""Stage 95 — register fingerprint style overlays via /product/overlay.

The COS17 donor framework's OverlayManagerService scan list does
include /product/overlay but NOT /my_product/overlay (services
dex strings contain only "/product/overlay"; verified on device:
22 SystemUIFingerprintRes_*.apk files sit in /my_product/overlay
yet `cmd overlay list` shows none of them, while
/product/overlay/SystemUIResCommon_Sys.apk registers fine).
Settings' FingerprintAnimStyleAdapter builds its list from
OverlayManager.getOverlayInfosForTarget("com.android.systemui")
filtered by meta-data (Press packages carry fingerprint_icon/
anim/sound), so with no registered overlays the styles page is
empty ("mOverlayStyles is empty"). Manually installing one Press
apk from /data/app made its style appear (verified on device).

Fix: move all SystemUIFingerprintRes_*.apk from my_product/overlay
to product/overlay (original Oplus signatures kept — they match
the recorded SystemUI signature lineage, unlike the stage87 local
SystemUI resign key which PMS rejects for overlays), and move
their fs_config/file_contexts entries accordingly. Repack
product.img (stage90 --parts product) and flash product.

Usage:
    python3 v2/scripts/stage95_fingerprint_overlays.py [--check]
"""
from __future__ import annotations

import argparse
import glob
import shutil
import sys
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
SRC_DIR = TREE / "my_product/overlay"
DST_DIR = TREE / "product/overlay"
MP_FS = TREE / "config/my_product_fs_config"
MP_FC = TREE / "config/my_product_file_contexts"
PR_FS = TREE / "config/product_fs_config"
PR_FC = TREE / "config/product_file_contexts"
PATTERN = "SystemUIFingerprintRes_*.apk"


def names_in(directory: Path) -> list[str]:
    return sorted(p.name for p in directory.glob(PATTERN))


def fs_line(name: str) -> str:
    return f"/overlay/{name} 0 0 0644"


def fc_line(name: str) -> str:
    return f"/overlay/{name.replace('.', chr(92) + '.')} u:object_r:system_file:s0"


def is_done(names: list[str]) -> bool:
    if not names:
        return False
    mp_fs = MP_FS.read_text(encoding="utf-8")
    mp_fc = MP_FC.read_text(encoding="utf-8")
    pr_fs = PR_FS.read_text(encoding="utf-8")
    pr_fc = PR_FC.read_text(encoding="utf-8")
    return all(
        fs_line(n) in pr_fs.splitlines()
        and fc_line(n) in pr_fc.splitlines()
        and not any(l.startswith(f"/overlay/{n} ") for l in mp_fs.splitlines())
        and not any(l.startswith(f"/overlay/{n.replace('.', chr(92) + '.')} ") for l in mp_fc.splitlines())
        for n in names)


def strip_lines(path: Path, names: list[str]) -> int:
    lines = path.read_text(encoding="utf-8").splitlines()
    prefixes = {f"/overlay/{n} " for n in names} | {f"/overlay/{n.replace('.', chr(92) + '.')} " for n in names}
    kept = [l for l in lines if not any(l.startswith(p) for p in prefixes)]
    removed = len(lines) - len(kept)
    if removed:
        path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    return removed


def append_lines(path: Path, new_lines: list[str]) -> None:
    text = path.read_text(encoding="utf-8")
    have = set(text.splitlines())
    missing = [l for l in new_lines if l not in have]
    if missing:
        if not text.endswith("\n"):
            text += "\n"
        path.write_text(text + "\n".join(missing) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    src_names = names_in(SRC_DIR)
    dst_names = names_in(DST_DIR)
    all_names = sorted(set(src_names) | set(dst_names))
    done = is_done(all_names) and not src_names

    if args.check:
        print(f"stage95: my_product={len(src_names)} product={len(dst_names)} done={done}")
        sys.exit(0 if done else 1)
    if done:
        print(f"stage95 already applied: {len(dst_names)} overlays in product/overlay")
        return

    assert all_names, "no fingerprint overlays found in either location"
    assert not (set(src_names) & set(dst_names)), "overlays in both locations — resolve manually"

    for cfg in (MP_FS, MP_FC, PR_FS, PR_FC):
        bak = cfg.with_suffix(cfg.suffix + ".pre95")
        if not bak.is_file():
            shutil.copy2(cfg, bak)
            print(f"backup: {bak}")

    for name in src_names:
        shutil.move(str(SRC_DIR / name), str(DST_DIR / name))
        print(f"moved: {name}")
    strip_lines(MP_FS, all_names)
    strip_lines(MP_FC, all_names)
    append_lines(PR_FS, [fs_line(n) for n in all_names])
    append_lines(PR_FC, [fc_line(n) for n in all_names])

    assert is_done(all_names) and not names_in(SRC_DIR)
    print(f"stage95 done: {len(all_names)} overlays now in product/overlay")


if __name__ == "__main__":
    main()
