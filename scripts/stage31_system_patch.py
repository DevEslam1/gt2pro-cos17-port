#!/usr/bin/env python3
"""Stage 31 — bake the color-mode crash fix into the ROM (system partition).

Root cause (device-verified bootloop): OplusFeatureColorMode's static
QCOM_COLOR_MODE_CONFIGS maps mode 11 -> intent 303 and mode 12 -> 307.
The GT2 composer does not support those intents, so
ColorDisplayService.setColorModeInternal() throws
IllegalArgumentException("Invalid colorMode: 303") on the
"Color mode handler" thread and system_server dies in a loop whenever
`oplus_customize_color_mode` is persisted as 11 (dirty /data from the
old port, or any future writer).

ROM-side fix (fresh installs were already safe via stage30's
wcg_2.0_support removal -> default mode 1; this makes even a persisted
11/12 harmless): patch the two const/16 instructions in
framework/oplus-services.jar classes.dex (mode 11: 303 -> 256,
mode 12: 307 -> 256; mode 10's 301 is valid on GT2 and kept),
refresh the dex SHA1 signature + Adler32 checksum, rebuild the jar,
regenerate its fs-verity .fsv_meta (Android layout: version u32 +
256B descriptor + pad to 4K + Merkle tree top-level-first; SHA256,
no salt — algorithm verified byte-for-byte against the donor meta),
drop the stale oat (odex/vdex/art) so ART re-dexopts at first boot,
and repack system.erofs with the donor UUID/configs/timestamp and
--mount-point=/system (verified: rebuilt image path set == donor
path set minus the dropped oat files).

Output: v2/50_patches/system.img (stage90 prefers it over the stock
donor system image).

Usage:
    python3 v2/scripts/stage31_system_patch.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DONOR_SYSTEM = ROM / "v2/10_donor/images/system.img"
DONOR_CFG = ROM / "work/unpacked/op16/config"
PATCHED = ROM / "v2/50_patches/system.img"
EXTRACT = ROM / "tools/bin/extract.erofs"
FSCK = ROM / "tools/bin/fsck.erofs"
MKFS = ROM / "tools/bin/mkfs.erofs"
TMP = ROM / "v2/50_patches/.tmp"
TMP.mkdir(parents=True, exist_ok=True)

SYSTEM_UUID = "de94fb7d-eebd-5063-a40b-aca1a1c5bbe7"
SYSTEM_TS = "1793346101"

# const/16 sites in classes.dex <clinit> (dexdump-verified offsets):
# (offset, expect_bytes, new_int, label)
DEX_PATCHES = (
    (0x445634, bytes.fromhex("13032f01"), 256, "mode11 intent 303->256"),
    (0x44564c, bytes.fromhex("13013301"), 256, "mode12 intent 307->256"),
)
KEEP_MODE10_OFF = 0x44561C  # 301 stays untouched (valid on GT2)
BS = 4096


def run(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write(res.stdout[-3000:] + res.stderr[-3000:])
        raise SystemExit(f"command failed ({res.returncode}): {' '.join(cmd)}")


def extract_one(img: Path, rel: str, dst: Path) -> None:
    run([str(FSCK), f"--path=/{rel}", f"--extract={dst}", str(img)])


def merkle_tree(data: bytes) -> tuple[bytes, bytes]:
    """Return (root_hash, tree_bytes_top_first) per fs-verity (SHA256, no salt)."""
    nblocks = (len(data) + BS - 1) // BS
    blocks = [data[i * BS:(i + 1) * BS].ljust(BS, b"\0") for i in range(nblocks)]
    levels: list[list[bytes]] = []
    cur = blocks
    while True:
        hashes = [hashlib.sha256(b).digest() for b in cur]
        packed = [b"".join(hashes[i * 128:(i + 1) * 128]).ljust(BS, b"\0")
                  for i in range((len(hashes) + 127) // 128)]
        levels.append(packed)
        if len(packed) == 1:
            root = hashlib.sha256(packed[0]).digest()
            break
        cur = packed
    tree = b"".join(b for lvl in reversed(levels) for b in lvl)
    return root, tree


def build_meta(jar_bytes: bytes) -> bytes:
    root, tree = merkle_tree(jar_bytes)
    desc = struct.pack("<BBBBIQ", 1, 1, 12, 0, 0, len(jar_bytes))
    desc += root + bytes(32) + bytes(32) + bytes(144)  # root_hash[64], salt[32]=0, reserved
    assert len(desc) == 256, len(desc)
    header = struct.pack("<I", 1) + desc
    header += bytes(BS - len(header))
    return header + tree


def patch_dex(dex: bytes) -> bytes:
    b = bytearray(dex)
    assert bytes(b[KEEP_MODE10_OFF:KEEP_MODE10_OFF + 4]) == bytes.fromhex("13042d01"), \
        "mode10 (301) const pattern mismatch - dex layout changed?"
    for off, expect, new_int, label in DEX_PATCHES:
        assert bytes(b[off:off + 4]) == expect, \
            f"{label}: bytes at {off:#x} are {bytes(b[off:off+4]).hex()}, expected {expect.hex()}"
        b[off + 2:off + 4] = struct.pack("<H", new_int)
    b[12:32] = hashlib.sha1(bytes(b[32:])).digest()
    b[8:12] = struct.pack("<I", zlib.adler32(bytes(b[12:])) & 0xFFFFFFFF)
    return bytes(b)


def rebuild_jar(src_jar: Path, dst_jar: Path) -> None:
    zin = zipfile.ZipFile(src_jar)
    patched_dex = patch_dex(zin.read("classes.dex"))
    assert patched_dex[:4] == b"dex\n"
    with zipfile.ZipFile(dst_jar, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = patched_dex if info.filename == "classes.dex" else zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)
    zin.close()


def image_paths(img: Path) -> set[str]:
    res = subprocess.run([str(EXTRACT), "-i", str(img), "-p", "-s"],
                         capture_output=True, text=True)
    return set(re.findall(r"Extract:.*?\s(/[^ ]+)\s", res.stdout))


def build() -> None:
    with tempfile.TemporaryDirectory(prefix="stage31_", dir=str(TMP)) as td_s:
        td = Path(td_s)
        jar0 = td / "oplus-services.jar"
        meta0 = td / "oplus-services.jar.fsv_meta"
        extract_one(DONOR_SYSTEM, "system/framework/oplus-services.jar", jar0)
        extract_one(DONOR_SYSTEM, "system/framework/oplus-services.jar.fsv_meta", meta0)
        orig_jar = jar0.read_bytes()
        assert build_meta(orig_jar) == meta0.read_bytes(), \
            "fs-verity regeneration mismatch on original jar (oracle failed)"
        print("oracle OK: regenerated meta == donor meta for original jar")

        jar1 = td / "oplus-services.patched.jar"
        rebuild_jar(jar0, jar1)
        meta1 = build_meta(jar1.read_bytes())

        tree = td / "tree"
        tree.mkdir()
        run([str(EXTRACT), "-i", str(DONOR_SYSTEM), "-x", "-o", str(tree)])
        # donor image paths are /system/...; extracted tree mirrors them.
        # Partition-root source for mkfs = dir containing framework/ such
        # that image paths reproduce /system/... with donor configs.
        # Donor layout: extract root holds partition contents under system/
        # (bin symlink etc. at that level, framework under system/framework).
        if (tree / "system" / "system" / "framework").is_dir():
            src_root = tree / "system"
        elif (tree / "system" / "framework").is_dir():
            src_root = tree
        else:
            src_root = tree
        fw = src_root / "framework" if (src_root / "framework").is_dir() \
            else src_root / "system" / "framework"
        assert (fw / "oplus-services.jar").is_file(), f"jar not found under {fw}"
        shutil.copyfile(jar1, fw / "oplus-services.jar")
        (fw / "oplus-services.jar.fsv_meta").write_bytes(meta1)
        oat_dir = fw / "oat/arm64"
        removed = []
        for f in sorted(oat_dir.glob("oplus-services.*")):
            f.unlink()
            removed.append(f.name)
        print(f"removed stale oat: {removed}")

        tmp_img = td / "system.img"
        run([
            str(MKFS), "-d2", "-zlz4hc,12", "-C", "16384", "-T", SYSTEM_TS,
            "-U", SYSTEM_UUID,
            f"--fs-config-file={DONOR_CFG / 'system_fs_config'}",
            f"--file-contexts={DONOR_CFG / 'system_file_contexts'}",
            str(tmp_img), str(src_root),
        ])
        run([str(FSCK), str(tmp_img)])

        donor_paths = image_paths(DONOR_SYSTEM)
        new_paths = image_paths(tmp_img)
        oat_paths = {p for p in donor_paths
                     if "/framework/oat/arm64/oplus-services." in p}
        assert new_paths == donor_paths - oat_paths, \
            f"path mismatch: missing={sorted(donor_paths - oat_paths - new_paths)[:5]} " \
            f"extra={sorted(new_paths - donor_paths)[:5]}"
        print(f"path set OK: {len(new_paths)} entries (donor {len(donor_paths)} - oat {len(oat_paths)})")

        PATCHED.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tmp_img, PATCHED)
    print(f"patched system: {PATCHED} ({PATCHED.stat().st_size:,} B)")

    with tempfile.TemporaryDirectory(dir=str(TMP)) as td_s:
        td = Path(td_s)
        extract_one(PATCHED, "system/framework/oplus-services.jar", td / "j.jar")
        extract_one(PATCHED, "system/framework/oplus-services.jar.fsv_meta", td / "j.meta")
        jar_bytes = (td / "j.jar").read_bytes()
        dex = zipfile.ZipFile(td / "j.jar").read("classes.dex")
        assert struct.unpack_from("<H", dex, KEEP_MODE10_OFF + 2)[0] == 301
        for off, _exp, new_int, label in DEX_PATCHES:
            assert struct.unpack_from("<H", dex, off + 2)[0] == new_int, label
        root, _tree = merkle_tree(jar_bytes)
        meta = (td / "j.meta").read_bytes()
        assert meta[20:52] == root, "meta root mismatch after repack"
        assert struct.unpack_from("<Q", meta, 12)[0] == len(jar_bytes), "meta data_size mismatch"
    print("verify OK: 301 kept, 303/307 -> 256, meta root+size match, paths == donor-oat")


def check() -> None:
    if not PATCHED.is_file():
        raise SystemExit("check failed: patched system missing")
    with tempfile.TemporaryDirectory(dir=str(TMP)) as td_s:
        td = Path(td_s)
        extract_one(PATCHED, "system/framework/oplus-services.jar", td / "j.jar")
        dex = zipfile.ZipFile(td / "j.jar").read("classes.dex")
        assert struct.unpack_from("<H", dex, 0x445634 + 2)[0] == 256
        assert struct.unpack_from("<H", dex, 0x44564c + 2)[0] == 256
        assert struct.unpack_from("<H", dex, KEEP_MODE10_OFF + 2)[0] == 301
    print("check OK: system patch present (301 kept, 303/307 -> 256)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage31_system_patch ==")
    if args.check:
        check()
        return
    build()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["31_system_patch"] = (
        "done (oplus-services dex intents 303/307 -> 256 (301 kept), dex "
        "SHA1/Adler refreshed, fs-verity meta regenerated+oracle-verified, "
        "stale oat dropped, system.erofs repacked donor UUID/configs -> "
        "v2/50_patches/system.img)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
