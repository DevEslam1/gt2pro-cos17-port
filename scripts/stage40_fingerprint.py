#!/usr/bin/env python3
"""Stage 40 — fingerprint / face: feature declarations + HAL presence.

Audit outcome (v2/docs/REMAINING_AUDIT.md):

  * Fingerprint: feature declared (my_product
    android.hardware.fingerprint.xml, stock-identical); HAL services and
    fpsensor/sidefp shims are COS17 builds — fingerprint unlock was
    device-verified on the old port, deliberately left untouched.
  * Face unlock was BROKEN in the port tree: the donor
    `com.oppo.features_allnet_android.xml` ships
    `android.hardware.biometrics.face` commented out, and unlike GT2
    stock the port had no other active declaration. PackageManager
    therefore never advertised FEATURE_FACE and face enrolment stayed
    hidden. GT2 stock declares it (active) in
    `com.oppo.features_allnet_common_216AC.xml`.
  * `android.software.live_wallpaper` was likewise missing (GT2 declares
    it in `realme_product_rom_feature_common.xml`; the port lacked the
    file entirely).

Fix: restore both GT2 project files verbatim into
`my_product/etc/permissions/` (0644). AOD / lockscreen extras remain
deleted per user request — this stage touches only feature declarations.

Usage:
    python3 v2/scripts/stage40_fingerprint.py [--tree v2/30_tree] [--gt2 ...] [--check]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DEFAULT_TREE = ROM / "v2/30_tree"
DEFAULT_GT2 = ROM / "work/unpacked/gt2"

RESTORE = (
    "my_product/etc/permissions/com.oppo.features_allnet_common_216AC.xml",
    "my_product/etc/permissions/realme_product_rom_feature_common.xml",
)
REQUIRED_FEATURES = (
    "android.hardware.biometrics.face",
    "android.hardware.fingerprint",
    "android.software.live_wallpaper",
)
HAL_FILES = (
    "odm/bin/hw/vendor.oplus.hardware.biometrics.fingerprint@2.1-service",
    "odm/bin/hw/vendor.oplus.hardware.biometrics.face@1.0-service",
    "odm/lib64/hw/fpsensor_fingerprint.default.so",
)


def active_features(tree: Path) -> set[str]:
    feats: set[str] = set()
    for base in ("my_product", "odm", "vendor", "system_ext", "product"):
        d = tree / base / "etc" / "permissions"
        if not d.is_dir():
            continue
        for p in d.rglob("*.xml"):
            t = re.sub(r"<!--.*?-->", "", p.read_text(errors="ignore"), flags=re.S)
            feats |= set(re.findall(r'<feature name="([^"]+)"', t))
    return feats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    ap.add_argument("--gt2", type=Path, default=DEFAULT_GT2)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree, gt2 = args.tree.resolve(), args.gt2.resolve()

    changes: list[str] = []
    print("== stage40_fingerprint ==")
    print(f"tree: {tree}  check={args.check}")
    for rel in HAL_FILES:
        if not (tree / rel).is_file():
            raise SystemExit(f"HAL file missing: {rel}")

    for rel in RESTORE:
        src, dst = gt2 / rel, tree / rel
        if not src.is_file():
            raise SystemExit(f"GT2 stock file missing: {src}")
        same = dst.is_file() and dst.read_bytes() == src.read_bytes()
        if args.check:
            if not same:
                raise SystemExit(f"check failed: {rel} != GT2 stock")
            continue
        if not same:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            changes.append(f"restored {rel}")
        os.chmod(dst, 0o644)

    feats = active_features(tree)
    for f in REQUIRED_FEATURES:
        if f not in feats:
            raise SystemExit(f"check failed: feature not declared active: {f}")
    print("features OK:", ", ".join(REQUIRED_FEATURES))
    for c in changes or ["no changes (already applied)"]:
        print(" -", c)
    if args.check:
        print("check mode: all assertions passed")
        return
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["40_fingerprint_aod"] = (
        "done (face+live_wallpaper features restored via GT2 216AC files; "
        "fingerprint HAL left as device-verified COS17 builds; AOD/lockscreen "
        "extras stay deleted per user request; v2/scripts/stage40_fingerprint.py)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
