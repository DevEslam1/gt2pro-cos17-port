#!/usr/bin/env python3
"""Stage 104 — bootfix for the stage103 logo hang.

The stage103 zip hung on the Realme logo. Two changes from stage103 are
suspects and both are reverted here to the exact pre-stage103 (known
booting) state, keeping every other stage103 plant (gameopt V2,
performance V5, gameinference service/policy, oplus vibrator):

  1. precompiled_sepolicy hashing: stage103 made the .sha256 side files
     MATCH the CILs, so init started using the Ubuntu-secilc-built
     precompiled policy instead of recompiling from CIL via secpolicyd
     (the path this ROM had always booted through, GT2-era hashes never
     matched). A policy-binary difference (missing policycap
     functionfs_seclabel / libsepol version skew) can make the kernel
     reject the policy -> init never proceeds -> logo hang.
     Fix: write the old GT2-era mismatched hash values everywhere
     (odm precompiled side files + system_ext/product partition side
     files, debug variants too). The rebuilt precompiled binaries stay
     in the image but are rejected, exactly as before stage103; the
     on-device secpolicyd compiles the tree CILs (including the
     stage103 gameinference block) at boot.

  2. odm libui.so: stage103 replaced it with the donor (A17) copy.
     Vendor display-composer and odm face services link libui from the
     odm-first search path; A17 libui is not symbol-compatible with
     those GT2-era binaries. Fix: restore the GT2 stock odm libui
     (lib64 + lib) byte-identical from work/unpacked/gt2.
     Trade-off: gameinference (donor binary) then resolves the GT2
     libui, whose dep android.hardware.graphics.common-V2-ndk_platform.so
     exists in neither GT2 stock nor donor images, so gameinference
     will fail to load until a compatible graphics-common lib is
     planted. Bootability wins; revisit gameinference loading after
     the device boots Android again.

Then rebuild: python3 v2/scripts/stage90_package.py --parts odm,system_ext,product
Flash (fastbootd): fastboot reboot fastboot; fastboot flash odm/system_ext/product ...
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
GT2_ODM = ROM / "work/unpacked/gt2/odm"

# GT2-era stored hash values (pre-stage103 odm side files)
HASHES = {
    "precompiled_sepolicy.plat_sepolicy_and_mapping.sha256":
        "dd71953f690e718ef8a56985ee6511c6f5872ff92f2fea31acfccc3858f49f42",
    "precompiled_sepolicy.system_ext_sepolicy_and_mapping.sha256":
        "377c0b2d0a7beb8461d744ee4114dee5cd765851d5319e54414a7599e4cc76a7",
    "precompiled_sepolicy.product_sepolicy_and_mapping.sha256":
        "3f7d8fdd6f7dbe092b4c3f47bd3730339a31e4a8659d3ee09cc871ff6cbf9309",
    "precompiled_sepolicy_debug.plat_sepolicy_and_mapping.sha256":
        "3e36a69da5c94bf0584a0efd14573f46226816936f97382ac9e3d1dcf1e04b25",
    "precompiled_sepolicy_debug.system_ext_sepolicy_and_mapping.sha256":
        "b6b6752e6a2289e2a427ff18b8631acb650599ad223258e45034f56ae4c2eaac",
    "precompiled_sepolicy_debug.product_sepolicy_and_mapping.sha256":
        "842c6699b3829520d7b79030780c08ea801a3296df5010e0490adf3743f7450c",
}

# Partition side files: also mismatched vs computed CIL hashes
SIDE_FILES = {
    TREE / "system_ext/etc/selinux/system_ext_sepolicy_and_mapping.sha256":
        "85259eeca6d7afcd6da6c6d3d55e1e3cbc27a0f08c37d72218d3a17b181f21da",
    TREE / "system_ext/etc/selinux/system_ext_sepolicy_and_mapping_debug.sha256":
        "b6b6752e6a2289e2a427ff18b8631acb650599ad223258e45034f56ae4c2eaac",
    TREE / "product/etc/selinux/product_sepolicy_and_mapping.sha256":
        "3f7d8fdd6f7dbe092b4c3f47bd3730339a31e4a8659d3ee09cc871ff6cbf9309",
    TREE / "product/etc/selinux/product_sepolicy_and_mapping_debug.sha256":
        "842c6699b3829520d7b79030780c08ea801a3296df5010e0490adf3743f7450c",
}


def main() -> None:
    print("== stage104_bootfix ==")
    # 1. restore GT2 odm libui (64/32-bit)
    for sub in ("lib64", "lib"):
        src = GT2_ODM / sub / "libui.so"
        dst = TREE / "odm" / sub / "libui.so"
        if not src.is_file():
            raise SystemExit(f"GT2 stock libui missing: {src}")
        shutil.copy2(src, dst)
        os.chmod(dst, 0o644)
        print(f"  [lib ] restored GT2 {sub}/libui.so ({dst.stat().st_size:,} B)")

    # 2. mismatched hashes -> secpolicyd CIL compile path (pre-stage103 behaviour)
    selinux_out = TREE / "odm/etc/selinux"
    for name, digest in HASHES.items():
        (selinux_out / name).write_text(digest + "\n", encoding="utf-8")
        print(f"  [sha ] odm {name} = {digest[:12]}... (legacy mismatch)")
    for path, digest in SIDE_FILES.items():
        path.write_text(digest + "\n", encoding="utf-8")
        print(f"  [sha ] {path.relative_to(ROM)} = {digest[:12]}... (legacy mismatch)")
    print("\ndone. Next: python3 v2/scripts/stage90_package.py --parts odm,system_ext,product")


if __name__ == "__main__":
    main()
