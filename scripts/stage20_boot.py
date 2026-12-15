#!/usr/bin/env python3
"""Stage 20 — boot: kernel/vendor module compatibility (WildCustom 5.10.236).

Audit summary (v2/docs/REMAINING_AUDIT.md):

  * WildCustom kernel release: 5.10.236-android12-WildCustom-v3.3-HZ250.
    GT2 stock modules vermagic: 5.10.226-gki-... This is NOT a problem:
    in this kernel source (`src/kernel_platform/common/kernel/module.c`,
    `same_magic()`), with CONFIG_MODVERSIONS=y the version prefix is
    ignored and only the flags suffix is compared; the real ABI gate is
    per-symbol CRCs. ACK 5.10 KMI is frozen, and the old port already
    KMI-verified all 377 stock vendor_dlkm modules against WildCustom
    (0 CRC mismatches, 0 unresolved) and ran on this device.
  * `vendor_boot` + `vendor_dlkm` must come from the SAME module set.
    Full CRC closure against the shipped v3.3 kernel's `vmlinux.symvers`
    (45,848 imports checked): GT2 stock ramdisk (456 modules) +
    stock dlkm (373) resolve with 0 unresolved / 0 mismatches.
    The device_backup vendor_boot (5.10.236-built) FAILS this check
    against stock dlkm: touch-panel `tp_*` symbols exported by its
    236-built `oplus_bsp_tp_comon` have different CRCs than the
    226-built dlkm tp drivers expect (63 mismatches) — touch would
    not load. Stock vendor_boot is therefore flashed.
  * `vendor_dlkm`: GT2 stock modules are correct, but stock
    `modules.load` lists 380 entries with 3 duplicates
    (qca_cld3_qca6490/6750/kiwi). Rebuilt here with a deduplicated
    377-entry load list, stock ext2 UUID preserved, SELinux xattr intact.
    Output: `v2/50_patches/vendor_dlkm.img` (stage90 prefers it).
  * `dtbo`: handled by stage60. `odm_dlkm`: stock, same KMI logic.

Usage:
    python3 v2/scripts/stage20_boot.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
STOCK_VDLKM = ROM / "v2/20_target/images/vendor_dlkm.img"
PATCHED_VDLKM = ROM / "v2/50_patches/vendor_dlkm.img"
STOCK_VB = ROM / "v2/20_target/images/vendor_boot.img"
STOCK_VB_SHA256_PREFIX = "f51dd9549470"  # GT2 stock vendor_boot (stage20 CRC set)
KERNEL_MODULE_C = (
    ROM / "kernels/wild-510/src/kernel_platform/common/kernel/module.c")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def ext2_uuid(img: Path) -> str:
    out = subprocess.run(["dumpe2fs", "-h", str(img)], capture_output=True,
                         text=True).stdout
    for line in out.splitlines():
        if line.startswith("Filesystem UUID:"):
            return line.split(":", 1)[1].strip()
    raise SystemExit(f"cannot read UUID: {img}")


def load_list(img: Path, td: Path) -> list[str]:
    dump = td / "modules.load"
    subprocess.run(["debugfs", "-R", f"dump /lib/modules/modules.load {dump}",
                    str(img)], check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    return [l.strip() for l in dump.read_text().splitlines() if l.strip()]


def ko_files(img: Path) -> set[str]:
    out = subprocess.run(["debugfs", "-R", "ls -l /lib/modules", str(img)],
                         check=True, capture_output=True, text=True).stdout
    return {l.split()[-1] for l in out.splitlines()
            if l.strip() and l.split()[-1].endswith(".ko")}


def build() -> None:
    if not KERNEL_MODULE_C.is_file() or "same_magic" not in KERNEL_MODULE_C.read_text(errors="ignore"):
        raise SystemExit(f"kernel source check failed: {KERNEL_MODULE_C}")
    if sha256(STOCK_VB)[:len(STOCK_VB_SHA256_PREFIX)] != STOCK_VB_SHA256_PREFIX:
        raise SystemExit("stock vendor_boot hash mismatch")
    stock_uuid = ext2_uuid(STOCK_VDLKM)
    ko = ko_files(STOCK_VDLKM)

    with tempfile.TemporaryDirectory(prefix="stage20_") as td_s:
        td = Path(td_s)
        orig = load_list(STOCK_VDLKM, td)
        dedup = list(dict.fromkeys(orig))
        assert set(dedup) == ko, "modules.load set != .ko set"
        print(f"stock modules.load: {len(orig)} entries, {len(dedup)} unique, "
              f"{len(ko)} .ko files")
        PATCHED_VDLKM.parent.mkdir(parents=True, exist_ok=True)
        work = td / "vendor_dlkm.img"
        shutil.copyfile(STOCK_VDLKM, work)
        if len(orig) != len(dedup):
            new_load = td / "modules.load.dedup"
            new_load.write_text("\n".join(dedup) + "\n", encoding="utf-8")
            cmds = td / "cmds.txt"
            cmds.write_text("\n".join([
                "rm /lib/modules/modules.load",
                f"write {new_load} /lib/modules/modules.load",
                "set_inode_field /lib/modules/modules.load mode 0100644",
                "set_inode_field /lib/modules/modules.load uid 0",
                "set_inode_field /lib/modules/modules.load gid 0",
                'ea_set /lib/modules/modules.load security.selinux '
                '"u:object_r:vendor_file:s0\\000"',
                "",
            ]), encoding="utf-8")
            subprocess.run(["debugfs", "-w", "-f", str(cmds), str(work)],
                           check=True, capture_output=True, text=True)
        subprocess.run(["e2fsck", "-fn", str(work)], check=True,
                       capture_output=True, text=True)
        assert ext2_uuid(work) == stock_uuid
        ea = subprocess.run(
            ["debugfs", "-R", "ea_get /lib/modules/modules.load security.selinux",
             str(work)], check=True, capture_output=True, text=True).stdout
        assert "u:object_r:vendor_file:s0" in ea, ea
        shutil.copyfile(work, PATCHED_VDLKM)
    print(f"patched vendor_dlkm: {PATCHED_VDLKM} sha {sha256(PATCHED_VDLKM)[:16]} "
          f"uuid {stock_uuid}")


def check() -> None:
    if not PATCHED_VDLKM.is_file():
        raise SystemExit("check failed: patched vendor_dlkm missing")
    if sha256(STOCK_VB)[:len(STOCK_VB_SHA256_PREFIX)] != STOCK_VB_SHA256_PREFIX:
        raise SystemExit("check failed: stock vendor_boot hash mismatch")
    with tempfile.TemporaryDirectory() as td_s:
        lines = load_list(PATCHED_VDLKM, Path(td_s))
    ko = ko_files(PATCHED_VDLKM)
    assert len(lines) == len(set(lines)) and set(lines) == ko and len(ko) == 373, \
        f"load={len(lines)} uniq={len(set(lines))} ko={len(ko)}"
    assert ext2_uuid(PATCHED_VDLKM) == ext2_uuid(STOCK_VDLKM)
    subprocess.run(["e2fsck", "-fn", str(PATCHED_VDLKM)], check=True,
                   capture_output=True, text=True)
    print(f"check OK: vendor_dlkm deduped, vendor_boot stock "
          f"{STOCK_VB_SHA256_PREFIX}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage20_boot ==")
    if args.check:
        check()
        return
    build()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["20_boot"] = (
        "done (WildCustom 5.10.236 KMI-compatible with stock modules via "
        "modversions; vendor_boot=GT2 stock (CRC-closed with stock dlkm, "
        "45,848 imports 0/0 vs v3.3 symvers); vendor_dlkm="
        "stock modules deduped 380->377 in v2/50_patches/vendor_dlkm.img; "
        "v2/scripts/stage20_boot.py)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
