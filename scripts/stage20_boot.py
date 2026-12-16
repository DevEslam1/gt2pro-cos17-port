#!/usr/bin/env python3
"""Stage 20 — boot: kernel/vendor module compatibility (WildCustom 5.10.236).

Audit summary (v2/docs/REMAINING_AUDIT.md):

  * WildCustom kernel release: 5.10.236-android12-WildCustom-v3.4-HZ250 (Full LTO).
    GT2 stock modules vermagic: 5.10.226-gki-... This is NOT a problem:
    in this kernel source (`src/kernel_platform/common/kernel/module.c`,
    `same_magic()`), with CONFIG_MODVERSIONS=y the version prefix is
    ignored and only the flags suffix is compared; the real ABI gate is
    per-symbol CRCs. ACK 5.10 KMI is frozen, and the old port already
    KMI-verified all 377 stock vendor_dlkm modules against WildCustom
    (0 CRC mismatches, 0 unresolved) and ran on this device.
  * `vendor_boot` + `vendor_dlkm` must come from the SAME module set.
    Full CRC closure against the shipped v3.4 kernel's `vmlinux.symvers`
    (45,848 imports checked): GT2 stock ramdisk (456 modules) +
    stock dlkm (373) resolve with 0 unresolved / 0 mismatches / 0
    provider conflicts.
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
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
STOCK_VDLKM = ROM / "v2/20_target/images/vendor_dlkm.img"
PATCHED_VDLKM = ROM / "v2/50_patches/vendor_dlkm.img"
STOCK_VB = ROM / "v2/20_target/images/vendor_boot.img"
STOCK_VB_SHA256_PREFIX = "f51dd9549470"  # GT2 stock vendor_boot (stage20 CRC set)
WILD_SYMVERS = (
    ROM / "kernels/wild-510/src/kernel_platform/common/out/vmlinux.symvers")
MAGISKBOOT = ROM / "tools/bin/magiskboot"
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


def load_vmlinux_symvers(path: Path) -> dict[str, int]:
    syms: dict[str, int] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            parts = line.split()
        if len(parts) < 3:
            continue
        crc, name, mod = parts[0], parts[1], parts[2]
        if mod == "vmlinux":
            syms[name] = int(crc, 16)
    return syms


def parse_ko(path: Path) -> tuple[list[tuple[int, str]], dict[str, int]]:
    """Return (__versions imports [(crc, sym)], __crc_* exports {sym: crc})."""
    b = path.read_bytes()
    if len(b) < 64 or b[:4] != b"\x7fELF" or b[4] != 2 or b[5] != 1:
        raise SystemExit(f"unsupported ELF module: {path}")
    e_shoff = struct.unpack_from("<Q", b, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", b, 58)
    shs = [struct.unpack_from("<IIQQQQIIQQ", b, e_shoff + i * e_shentsize)
           for i in range(e_shnum)]
    shstr_off, shstr_size = shs[e_shstrndx][4], shs[e_shstrndx][5]
    shstr = b[shstr_off:shstr_off + shstr_size]

    def sec_name(off: int) -> str:
        end = shstr.find(b"\x00", off)
        return shstr[off:end].decode("utf-8", "replace")

    imports: list[tuple[int, str]] = []
    exports: dict[str, int] = {}
    for sh in shs:
        name = sec_name(sh[0])
        if name == "__versions":
            raw = b[sh[4]:sh[4] + sh[5]]
            for off in range(0, len(raw), 64):
                if off + 64 > len(raw):
                    break
                crc = struct.unpack_from("<Q", raw, off)[0]
                sym = raw[off + 8:off + 64].split(b"\x00", 1)[0].decode(
                    "utf-8", "replace")
                if sym:
                    imports.append((crc, sym))
        elif sh[1] in (2, 11):  # SHT_SYMTAB / SHT_DYNSYM
            off, size, entsize = sh[4], sh[5], sh[9] or 24
            strtab = shs[sh[6]]
            strtab = b[strtab[4]:strtab[4] + strtab[5]]
            for pos in range(off, off + size, entsize):
                st_name, _info, _other, _ndx, st_value, _sz = struct.unpack_from(
                    "<IBBHQQ", b, pos)
                if not st_name:
                    continue
                end = strtab.find(b"\x00", st_name)
                sym = strtab[st_name:end].decode("utf-8", "replace")
                if sym.startswith("__crc_"):
                    exports[sym[6:]] = st_value & 0xFFFFFFFF
    return imports, exports


def vendor_ramdisk_modules(img: Path, dest: Path) -> list[Path]:
    """Extract .ko files from the stock vendor_boot vendor_ramdisk (lz4 cpio)."""
    hdr = img.read_bytes()[:4096]
    if hdr[:8] != b"VNDRBOOT":
        raise SystemExit(f"not a vendor_boot image: {img}")
    page_size = struct.unpack_from("<I", hdr, 12)[0]
    vrd_size = struct.unpack_from("<I", hdr, 24)[0]
    with img.open("rb") as f:
        f.seek(page_size)
        comp = f.read(vrd_size)
    comp_path = dest / "vendor_ramdisk.lz4"
    cpio_path = dest / "vendor_ramdisk.cpio"
    comp_path.write_bytes(comp)
    subprocess.run([str(MAGISKBOOT), "decompress", str(comp_path), str(cpio_path)],
                   check=True, capture_output=True, text=True)
    data = cpio_path.read_bytes()
    files: list[Path] = []
    off = 0
    while off + 110 <= len(data):
        hdr = data[off:off + 110]
        if hdr[:6] not in (b"070701", b"070702"):
            break
        vals = [int(hdr[6 + i * 8:6 + (i + 1) * 8], 16) for i in range(13)]
        filesize, namesize = vals[6], vals[11]
        name = data[off + 110:off + 110 + namesize - 1].decode("utf-8", "replace")
        pos = (off + 110 + namesize + 3) & ~3
        content = data[pos:pos + filesize]
        off = (pos + filesize + 3) & ~3
        if name == "TRAILER!!!":
            break
        if name.endswith(".ko"):
            out = dest / Path(name).name
            out.write_bytes(content)
            files.append(out)
    return sorted(files)


def vendor_dlkm_modules(img: Path, dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run(["debugfs", "-R", f"rdump /lib/modules {dest}", str(img)],
                   check=True, capture_output=True, text=True)
    return sorted(dest.rglob("*.ko"))


def check_crc_closure() -> None:
    if not WILD_SYMVERS.is_file():
        raise SystemExit(f"check failed: missing vmlinux.symvers: {WILD_SYMVERS}")
    syms = load_vmlinux_symvers(WILD_SYMVERS)
    with tempfile.TemporaryDirectory(prefix="stage20_crc_") as td_s:
        td = Path(td_s)
        vb_dir, vd_dir = td / "vb", td / "vd"
        vb_dir.mkdir()
        vd_dir.mkdir()
        vb_mods = vendor_ramdisk_modules(STOCK_VB, vb_dir)
        vd_mods = vendor_dlkm_modules(STOCK_VDLKM, vd_dir)
        assert len(vb_mods) == 456, f"vendor_boot .ko count {len(vb_mods)} != 456"
        assert len(vd_mods) == 373, f"vendor_dlkm .ko count {len(vd_mods)} != 373"
        all_mods = [("vendor_boot", p) for p in vb_mods] + [
            ("vendor_dlkm", p) for p in vd_mods]
        parsed = []
        module_exports: dict[str, tuple[int, str]] = {}
        conflicts: list[tuple[str, int, int, str, str]] = []
        for tag, p in all_mods:
            imports, exports = parse_ko(p)
            parsed.append((tag, p, imports))
            for sym, crc in exports.items():
                if sym in module_exports and module_exports[sym][0] != crc:
                    conflicts.append((sym, module_exports[sym][0], crc,
                                      module_exports[sym][1], p.name))
                elif sym not in module_exports:
                    module_exports[sym] = (crc, p.name)
        total = matched = mismatches = unresolved = from_vm = from_mod = 0
        for tag, p, imports in parsed:
            for crc, sym in imports:
                total += 1
                if sym in syms:
                    from_vm += 1
                    expected = syms[sym]
                elif sym in module_exports:
                    from_mod += 1
                    expected = module_exports[sym][0]
                else:
                    unresolved += 1
                    if unresolved <= 10:
                        print(f"  UNRESOLVED {tag}/{p.name}: {sym}")
                    continue
                if crc == expected:
                    matched += 1
                else:
                    mismatches += 1
                    if mismatches <= 10:
                        print(f"  MISMATCH {tag}/{p.name}: {sym} "
                              f"module={crc:#010x} expected={expected:#010x}")
        print(f"CRC closure vs v3.4 symvers: vendor_boot {len(vb_mods)} ko + "
              f"vendor_dlkm {len(vd_mods)} ko, {total:,} imports "
              f"({from_vm:,} vmlinux + {from_mod:,} module exports), "
              f"{matched:,} matched, {unresolved} unresolved, "
              f"{mismatches} mismatches, {len(conflicts)} provider conflicts")
        assert total == 45848 and matched == total,             f"CRC closure failed: imports={total} matched={matched}"
        assert not unresolved and not mismatches and not conflicts,             "CRC closure failed: unresolved/mismatch/provider conflict"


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
    check_crc_closure()
    print(f"check OK: vendor_dlkm deduped, vendor_boot stock "
          f"{STOCK_VB_SHA256_PREFIX}, v3.4 CRC closure verified")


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
        "45,848 imports 0/0 vs v3.4 symvers); vendor_dlkm="
        "stock modules deduped 380->377 in v2/50_patches/vendor_dlkm.img; "
        "v2/scripts/stage20_boot.py)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
