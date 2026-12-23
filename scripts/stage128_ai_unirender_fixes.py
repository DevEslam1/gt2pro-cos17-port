#!/usr/bin/env python3
"""Stage 128 — enable disabled AI packages (AIMemory / AIPaint) and disable
donor UniRender composition for smoother / cooler Snapdragon 8 Gen 1 rendering.

Changes applied:
1. `my_stock/etc/config/app_v2.xml`:
   Removes `<disable pkg="com.oplus.aimemory" .../>` and
   `<disable pkg="com.oplus.aipaint" .../>` so AI Mind Space and AI Paint
   are no longer forced disabled at priority 10.
2. `my_stock/etc/extension/com.oplus.app-features.xml`:
   Adds `<app_feature name="com.oplus.aipaint.function_switch" args="boolean:true"/>`
   if absent.
3. `my_product/build.prop`:
   Sets `ro.oplus.sys.unirender.composeuni.enable=0` (disables donor UniRender
   composition path; keeps `anim_level=1`, `upgrade_anim_level=1`, and blur intact).

Already present / intentionally left safe:
- Battery Health is already enabled via `os.charge.settings.batterysettings.batteryhealth`
  in `my_product/etc/extension/feature_com.android.battery.xml`.
- `vendor/build.prop` already has `persist.vendor.oplus.widevine.licenses=1` and
  `drm.service.enabled=true` (no destructive L1->L3 downgrade).
- `my_manifest/build.prop` `ro.product.model=RMX3301` and `EUEX_all` region
  (`stage50` / `stage123`) are preserved so carrier profiles & Play Store identity
  stay intact.
- Ad-blocking and Advanced Reboot excluded per user request.

Usage:
    python3 v2/scripts/stage128_ai_unirender_fixes.py
    python3 v2/scripts/stage128_ai_unirender_fixes.py --check
"""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"

APP_V2_REL = "my_stock/etc/config/app_v2.xml"
MY_STOCK_FEAT_REL = "my_stock/etc/extension/com.oplus.app-features.xml"
MY_PRODUCT_PROP_REL = "my_product/build.prop"

UNBLOCK_PKGS: tuple[str, ...] = (
    "com.oplus.aimemory",
    "com.oplus.aipaint",
)

AIPAINT_FEAT = "com.oplus.aipaint.function_switch"
UNIRENDER_PROP = "ro.oplus.sys.unirender.composeuni.enable"


def patch_app_v2(tree: Path, check_only: bool) -> int:
    p = tree / APP_V2_REL
    assert p.is_file(), f"missing {p}"
    text = p.read_text(encoding="utf-8")
    kept: list[str] = []
    removed = 0
    for line in text.splitlines(keepends=True):
        if "<disable " in line and any(f'pkg="{pkg}"' in line for pkg in UNBLOCK_PKGS):
            removed += 1
            continue
        kept.append(line)
    new_text = "".join(kept)
    ET.fromstring(new_text)
    if check_only:
        if removed:
            raise SystemExit(f"AI package(s) still disabled in {APP_V2_REL}")
        print(f"  [OK] {APP_V2_REL}: {', '.join(UNBLOCK_PKGS)} unblocked")
        return 0
    if removed:
        p.write_text(new_text, encoding="utf-8", newline="\n")
        print(f"  [DONE] {APP_V2_REL}: removed {removed} disable entry/entries")
    else:
        print(f"  [SKIP] {APP_V2_REL}: already unblocked")
    return removed


def patch_my_stock_features(tree: Path, check_only: bool) -> bool:
    p = tree / MY_STOCK_FEAT_REL
    assert p.is_file(), f"missing {p}"
    text = p.read_text(encoding="utf-8")
    entry_true = f'<app_feature name="{AIPAINT_FEAT}" args="boolean:true"/>'
    if check_only:
        if f'name="{AIPAINT_FEAT}"' not in text or 'args="boolean:true"' not in text:
            raise SystemExit(f"{AIPAINT_FEAT}=true missing in {MY_STOCK_FEAT_REL}")
        ET.fromstring(text)
        print(f"  [OK] {AIPAINT_FEAT}=true")
        return False
    if f'name="{AIPAINT_FEAT}"' in text:
        new_text = re.sub(
            rf'<app_feature\s+name="{re.escape(AIPAINT_FEAT)}"[^/]*/>',
            entry_true,
            text,
        )
        if new_text == text:
            print(f"  [SKIP] {AIPAINT_FEAT} already true")
            return False
    else:
        close_tag = "</extend_features>"
        assert close_tag in text, f"{close_tag} not found in {MY_STOCK_FEAT_REL}"
        idx = text.rfind(close_tag)
        new_text = text[:idx] + f"\t{entry_true}\n" + text[idx:]
    ET.fromstring(new_text)
    p.write_text(new_text, encoding="utf-8", newline="\n")
    print(f"  [DONE] {MY_STOCK_FEAT_REL}: set {AIPAINT_FEAT}=true")
    return True


def patch_my_product_prop(tree: Path, check_only: bool) -> bool:
    p = tree / MY_PRODUCT_PROP_REL
    assert p.is_file(), f"missing {p}"
    text = p.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    found_idx = None
    for i, line in enumerate(lines):
        if line.strip().startswith(f"{UNIRENDER_PROP}="):
            found_idx = i
            break
    target = f"{UNIRENDER_PROP}=0\n"
    if check_only:
        if found_idx is None or lines[found_idx].strip() != f"{UNIRENDER_PROP}=0":
            raise SystemExit(f"{UNIRENDER_PROP} is not 0 in {MY_PRODUCT_PROP_REL}")
        print(f"  [OK] {UNIRENDER_PROP}=0")
        return False
    if found_idx is not None:
        if lines[found_idx].strip() == f"{UNIRENDER_PROP}=0":
            print(f"  [SKIP] {UNIRENDER_PROP} already 0")
            return False
        lines[found_idx] = target
    else:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(target)
    p.write_text("".join(lines), encoding="utf-8", newline="\n")
    print(f"  [DONE] {MY_PRODUCT_PROP_REL}: set {UNIRENDER_PROP}=0")
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()

    print("== stage128_ai_unirender_fixes ==")
    patch_app_v2(tree, check_only=args.check)
    patch_my_stock_features(tree, check_only=args.check)
    patch_my_product_prop(tree, check_only=args.check)

    if args.check:
        print("stage128 --check PASS")
        return

    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["128_ai_unirender_fixes"] = (
        "done (my_stock app_v2.xml unblocked com.oplus.aimemory and com.oplus.aipaint; "
        "added com.oplus.aipaint.function_switch=true; "
        "my_product build.prop set ro.oplus.sys.unirender.composeuni.enable=0)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("stage128 applied and STATE.json updated.")


if __name__ == "__main__":
    main()
