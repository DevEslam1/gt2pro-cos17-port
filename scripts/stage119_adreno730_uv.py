#!/usr/bin/env python3
"""Stage 119 — Adreno 730 Step-1 Undervolt on GT2 stock vendor_boot.img.

Applies conservative, verified SM8450 RPMh ARC voltage corner reductions
(from KONABESS_ADRENO730_UV_GUIDE.md Step 1) in-place to `qcom,level`
inside the DTB(s) of GT2 stock `v2/20_target/images/vendor_boot.img`
(preserving all stock vendor_ramdisk 5.10.226 modules for 0 KMI mismatches
with vendor_dlkm) and re-signs the AVB hash footer into `v2/50_patches/vendor_boot.img`.

Run:   python3 v2/scripts/stage119_adreno730_uv.py
Check: python3 v2/scripts/stage119_adreno730_uv.py --check
Then:  python3 v2/scripts/stage90_package.py --skip-zip --parts vendor_boot
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
STOCK_VB = ROM / "v2/20_target/images/vendor_boot.img"
STOCK_VB_PREFIX = "f51dd9549470"
PATCHED_VB = ROM / "v2/50_patches/vendor_boot.img"
AVBTOOL = ROM / "tools/bin/avbtool.py"

VB_PARTITION_SIZE = 201326592
VB_FINGERPRINT_PROP = (
    "com.android.build.vendor_boot.fingerprint:"
    "qti/taro/taro:12/SKQ1.221119.001/1760406756147:user/release-keys"
)

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9

# Step-1 conservative daily UV targets keyed by qcom,gpu-freq (Hz): (stock_level, uv_level)
STEP1_UV_BY_FREQ: dict[int, tuple[int, int]] = {
    818000000: (384, 320),  # TURBO -> NOM_L1
    791000000: (320, 256),  # NOM_L1 -> NOM
    734000000: (256, 224),  # NOM -> SVS_L2
    640000000: (224, 192),  # SVS_L2 -> SVS_L1
    599000000: (192, 144),  # SVS_L1 -> SVS_L0
    545000000: (144, 128),  # SVS_L0 -> SVS
    492000000: (128, 96),   # SVS -> LOW_SVS_L2
    421000000: (80, 80),    # LOW_SVS_L1 (stock)
    350000000: (64, 64),    # LOW_SVS (stock)
    317000000: (64, 56),    # LOW_SVS -> LOW_SVS_D1
    285000000: (56, 56),    # LOW_SVS_D1 (stock, initial wakeup)
    220000000: (56, 48),    # LOW_SVS_D1 -> MIN_SVS
}


def align_up(val: int, align: int) -> int:
    return ((val + align - 1) // align) * align


def parse_vendor_boot_dtb_span(img: bytes) -> tuple[int, int]:
    magic, hdr_ver, page_sz, _k, _r, ramdisk_sz = struct.unpack_from("<8s5I", img, 0)
    assert magic == b"VNDRBOOT", f"Not a vendor_boot image: {magic!r}"
    assert hdr_ver in (3, 4), f"Unsupported vendor_boot header version: {hdr_ver}"
    off = 8 + 5 * 4 + 2048 + 4 + 16
    hdr_sz, dtb_sz, _dtb_addr = struct.unpack_from("<IIQ", img, off)
    dtb_off = align_up(hdr_sz, page_sz) + align_up(ramdisk_sz, page_sz)
    assert dtb_off + dtb_sz <= len(img), "DTB span out of bounds"
    return dtb_off, dtb_sz


def read_cstr(buf: bytes, off: int) -> str:
    end = buf.index(b"\x00", off)
    return buf[off:end].decode("ascii", "replace")


def scan_and_patch_dtb(dtb_blob: bytes, base_off: int, apply: bool) -> tuple[bytes, int, int]:
    buf = bytearray(dtb_blob)
    pos = 0
    patched_count = 0
    checked_count = 0
    while pos < len(buf):
        magic, totalsize, off_struct, off_strings = struct.unpack_from(">4I", buf, pos)
        assert magic == FDT_MAGIC, f"Bad FDT magic at +{pos}: {magic:#x}"
        fdt = buf[pos : pos + totalsize]
        p = off_struct
        stack: list[str] = []
        levels: dict[str, dict[str, tuple[int, int]]] = {}
        while True:
            tok = struct.unpack_from(">I", fdt, p)[0]
            p += 4
            if tok == FDT_BEGIN_NODE:
                end = fdt.index(b"\x00", p)
                name = fdt[p:end].decode("ascii", "replace")
                p = align_up(end + 1, 4)
                stack.append(name)
            elif tok == FDT_END_NODE:
                stack.pop()
            elif tok == FDT_PROP:
                plen, nameoff = struct.unpack_from(">II", fdt, p)
                p += 8
                pname = read_cstr(fdt, off_strings + nameoff)
                val_off = p
                p = align_up(p + plen, 4)
                if (
                    len(stack) >= 2
                    and stack[-2] == "qcom,gpu-pwrlevels"
                    and stack[-1].startswith("qcom,gpu-pwrlevel@")
                    and pname in ("qcom,gpu-freq", "qcom,level")
                    and plen == 4
                ):
                    val = struct.unpack_from(">I", fdt, val_off)[0]
                    levels.setdefault(stack[-1], {})[pname] = (val, pos + val_off)
            elif tok == FDT_NOP:
                continue
            elif tok == FDT_END:
                break
            else:
                raise AssertionError(f"Unknown FDT token {tok} at {p}")

        for _node, props in levels.items():
            if "qcom,gpu-freq" not in props or "qcom,level" not in props:
                continue
            freq = props["qcom,gpu-freq"][0]
            if freq not in STEP1_UV_BY_FREQ:
                continue
            stock_lvl, target_lvl = STEP1_UV_BY_FREQ[freq]
            cur_lvl, rel_off = props["qcom,level"]
            checked_count += 1
            if apply:
                assert cur_lvl in (stock_lvl, target_lvl), (
                    f"Unexpected level {cur_lvl} for freq {freq}"
                )
                if cur_lvl != target_lvl:
                    struct.pack_into(">I", buf, rel_off, target_lvl)
                    patched_count += 1
            else:
                assert cur_lvl == target_lvl, (
                    f"freq {freq} level={cur_lvl} != Step-1 target {target_lvl}"
                )
        pos += totalsize
    return bytes(buf), checked_count, patched_count


def verify_avb(img: Path) -> None:
    subprocess.run(
        ["python3", str(AVBTOOL), "verify_image", "--image", str(img)],
        check=True,
        capture_output=True,
        text=True,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    print("== stage119_adreno730_uv ==")
    print(f"target: {PATCHED_VB}  check={args.check}")

    if args.check:
        if not PATCHED_VB.is_file():
            raise SystemExit(f"check failed: missing {PATCHED_VB}")
        raw = PATCHED_VB.read_bytes()
        dtb_off, dtb_sz = parse_vendor_boot_dtb_span(raw)
        _, checked, _ = scan_and_patch_dtb(raw[dtb_off : dtb_off + dtb_sz], dtb_off, apply=False)
        verify_avb(PATCHED_VB)
        print(f"  [OK] {checked} GPU pwrlevel corners verified at Step-1 UV; AVB verified")
        print("check mode: all assertions passed")
        return

    assert STOCK_VB.is_file(), f"Missing stock vendor_boot: {STOCK_VB}"
    stock_sha = hashlib.sha256(STOCK_VB.read_bytes()).hexdigest()
    assert stock_sha.startswith(STOCK_VB_PREFIX), (
        f"Stock vendor_boot hash mismatch: {stock_sha[:12]} != {STOCK_VB_PREFIX}"
    )

    with tempfile.TemporaryDirectory(prefix="stage119_vb_") as td:
        staged = Path(td) / "vendor_boot.img"
        shutil.copyfile(STOCK_VB, staged)
        subprocess.run(
            ["python3", str(AVBTOOL), "erase_footer", "--image", str(staged)],
            check=True,
            capture_output=True,
            text=True,
        )
        raw = bytearray(staged.read_bytes())
        dtb_off, dtb_sz = parse_vendor_boot_dtb_span(raw)
        new_dtb, checked, patched = scan_and_patch_dtb(
            bytes(raw[dtb_off : dtb_off + dtb_sz]), dtb_off, apply=True
        )
        raw[dtb_off : dtb_off + dtb_sz] = new_dtb
        staged.write_bytes(raw)
        subprocess.run(
            [
                "python3",
                str(AVBTOOL),
                "add_hash_footer",
                "--image",
                str(staged),
                "--partition_name",
                "vendor_boot",
                "--partition_size",
                str(VB_PARTITION_SIZE),
                "--hash_algorithm",
                "sha256",
                "--prop",
                VB_FINGERPRINT_PROP,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        verify_avb(staged)
        PATCHED_VB.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(staged, PATCHED_VB)
        os.chmod(PATCHED_VB, 0o644)

    out_sha = hashlib.sha256(PATCHED_VB.read_bytes()).hexdigest()
    print(f" - patched {patched}/{checked} GPU pwrlevels (Step-1 UV) -> {PATCHED_VB.relative_to(ROM)}")
    print(f" - AVB verified, sha256 {out_sha[:12]}")


if __name__ == "__main__":
    main()
