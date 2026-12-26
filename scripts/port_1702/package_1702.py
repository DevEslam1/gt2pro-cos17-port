#!/usr/bin/env python3
"""Repack EROFS images and assemble ColorOS17.0.2.302_RMX3301_GT2Pro_Port_v2.3.zip on Data."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

CPU_THREADS = max(1, os.cpu_count() or 8)

ROM = Path("/run/media/eslam/linux/rom")
sys.path.insert(0, str(ROM / "v2/scripts"))
from erofs_util import rebuild_erofs_configs

TREE = Path("/run/media/eslam/Data/op16_1702_port/tree")
DONOR_IMGS = Path("/run/media/eslam/Data/op16_1702_images")
PATCHED_SYS = Path("/run/media/eslam/Data/op16_1702_port/patches/system.img")
OUT_IMGS = Path("/run/media/eslam/Data/op16_1702_port/out_images")
V2_IMGS = ROM / "v2/40_out/images"
DONOR_CFG = TREE / "config"
GT2_CFG = ROM / "work/unpacked/gt2/config"
INSTALLER = ROM / "work/out"
ZIP = Path("/run/media/eslam/Data/ColorOS17.0.2.302_RMX3301_GT2Pro_Port_v2.3.zip")

MKFS = ROM / "tools/bin/mkfs.erofs"
FSCK = ROM / "tools/bin/fsck.erofs"
DUMP = ROM / "tools/bin/dump.erofs"
SUPER_GROUP_LIMIT = 11270094848

REPACK = {
    "my_manifest": "f8bd73a9-f60a-4400-9cda-a47b9a98abb3",
    "my_region": "478fea98-db3d-6754-4fbe-b79306560db4",
    "my_carrier": "0f58f16a-1324-53ae-a19f-ac13b4eb4fbd",
    "system_ext": "479c68dd-7417-970c-dcc7-28885fdc05a2",
    "my_product": "816ad0af-373e-437c-8cf5-33b8a1c5b494",
    "my_stock": "42930fc4-4277-d28a-933d-424035c30bce",
    "product": "76054855-cd89-5656-840f-544158ec714b",
}

REUSE_V2_LOGICAL = ("odm", "vendor", "my_preload", "my_company", "vendor_dlkm", "odm_dlkm")
UNMODIFIED_DONOR = ("my_bigball", "my_engineering", "my_heytap")
PHYSICAL = ("boot", "vendor_boot", "dtbo", "recovery", "vbmeta", "vbmeta_system", "vbmeta_vendor")

LOGICAL_PARTS = [
    "my_bigball", "my_carrier", "my_company", "my_engineering", "my_heytap",
    "my_manifest", "my_preload", "my_product", "my_region", "my_stock",
    "odm", "odm_dlkm", "product", "system", "system_ext", "vendor",
    "vendor_dlkm",
]


def run(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write(res.stdout[-3000:] + res.stderr[-3000:])
        raise SystemExit(f"command failed ({res.returncode}): {' '.join(cmd)}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def img_uuid(img: Path) -> str:
    out = subprocess.run([str(DUMP), "-s", str(img)], capture_output=True, text=True).stdout
    m = re.search(r"Filesystem UUID:\s+([0-9a-f-]+)", out)
    if not m:
        raise SystemExit(f"cannot read UUID from {img}")
    return m.group(1)


def preflight_sanity() -> None:
    """Fail fast if any known 17.0.2 boot/crash-loop blocker is present."""
    assert (TREE / "system_ext/apex/com.android.vndk.v32.apex").is_file(), (
        "missing system_ext/apex/com.android.vndk.v32.apex (causes Realme logo hang)"
    )
    assert (TREE / "my_product/app/com.oplus.gpudrivers.sm8450.api31").is_dir(), (
        "missing SM8450 GPU driver APK in my_product/app/"
    )
    assert not (TREE / "my_product/apex/com.oplus.camera.app.apex").exists(), (
        "donor com.oplus.camera.app.apex still present in my_product/apex/"
    )
    mp_prop = (TREE / "my_product/build.prop").read_text(encoding="utf-8", errors="replace")
    assert "bluetooth.profile.bap.broadcast.source.enabled=false" in mp_prop, (
        "BAP broadcast source still enabled (causes broadcaster.cc:1532 crash-loop)"
    )
    pc_txt = (TREE / "system_ext/etc/selinux/system_ext_property_contexts").read_text(encoding="utf-8")
    assert "sys.persist.browser_swipeup_anim.enable" in pc_txt, (
        "missing sys.persist.browser_swipeup_anim.enable in system_ext_property_contexts"
    )
    print("  [PREFLIGHT] all 5 17.0.2 regression gates PASS")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-repack", action="store_true",
                    help="Skip mkfs.erofs and zip existing out_images/ directly")
    args = ap.parse_args()

    OUT_IMGS.mkdir(parents=True, exist_ok=True)
    preflight_sanity()
    img_map: dict[str, Path] = {}
    if not args.skip_repack:
        repack_conc = min(4, len(REPACK), max(1, CPU_THREADS // 2))
        mkfs_workers = max(2, CPU_THREADS // repack_conc)
        print(f"== [1/3] Repacking 7 modified 17.0.2.302 EROFS partitions ({repack_conc} parallel × {mkfs_workers} workers) ==")

        def _repack_one(part: str, uuid: str) -> tuple[str, Path, int, int]:
            root = TREE / part
            n_fs, n_fc = rebuild_erofs_configs(part, root, DONOR_CFG, GT2_CFG,
                                               TREE / "config", base_cfg=TREE / "config")
            img = OUT_IMGS / f"{part}.img"
            run([
                str(MKFS), "-d2", "-zlz4hc,12", "-C", "16384", "-T", "1230768000",
                f"--workers={mkfs_workers}",
                "-U", uuid,
                f"--fs-config-file={TREE / 'config' / f'{part}_fs_config'}",
                f"--file-contexts={TREE / 'config' / f'{part}_file_contexts'}",
                str(img), str(root),
            ])
            run([str(FSCK), str(img)])
            assert img_uuid(img) == uuid, f"UUID mismatch for {part}"
            return part, img, n_fs, n_fc

        with ThreadPoolExecutor(max_workers=repack_conc) as pool:
            futs = [pool.submit(_repack_one, p, u) for p, u in REPACK.items()]
            for fut in as_completed(futs):
                part, img, n_fs, n_fc = fut.result()
                img_map[part] = img
                print(f"  [EROFS] {part:<12} {img.stat().st_size:>13,} B ({img.stat().st_size / 1024**2:7.1f} MiB) cfg {n_fs}/{n_fc}")
    else:
        print("== [1/3] Skipping repack (--skip-repack) ==")
        for part in REPACK:
            img_map[part] = OUT_IMGS / f"{part}.img"

    img_map["system"] = PATCHED_SYS
    for p in UNMODIFIED_DONOR:
        img_map[p] = DONOR_IMGS / f"{p}.img"
    for p in REUSE_V2_LOGICAL:
        img_map[p] = V2_IMGS / f"{p}.img"
    for p in PHYSICAL:
        img_map[p] = V2_IMGS / f"{p}.img"

    # Verify Super budget
    print("== [2/3] Checking Super budget ==")
    total = 0
    for part in LOGICAL_PARTS:
        p = img_map[part]
        assert p.is_file(), f"missing {part}: {p}"
        total += (p.stat().st_size + 4095) // 4096 * 4096
    head = (SUPER_GROUP_LIMIT - total) / 1024**2
    print(f"  [SUPER] {total:,} / {SUPER_GROUP_LIMIT:,} B  headroom {head:+.1f} MiB")
    assert total <= SUPER_GROUP_LIMIT, f"super budget exceeded by {-head:.1f} MiB"

    # Assemble flashable ZIP on Data
    print("== [3/3] Assembling flashable ZIP ==")
    tmp_zip = ZIP.with_suffix(".zip.tmp")
    if tmp_zip.exists():
        tmp_zip.unlink()
    zstd_bin = shutil.which("zstd")
    assert zstd_bin, "zstd binary not found"
    md5_lines: list[str] = []
    with tempfile.TemporaryDirectory(prefix="zst1702_", dir="/run/media/eslam/Data/op16_1702_port") as ztd:
        zst_dir = Path(ztd)
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED,
                             compresslevel=9, allowZip64=True) as zf:
            for rel in ("META-INF/com/google/android/update-binary",
                        "META-INF/com/google/android/updater-script"):
                zf.write(INSTALLER / rel, rel)
            for f in sorted((INSTALLER / "bin/android").iterdir()):
                if f.is_file():
                    zf.write(f, f"bin/android/{f.name}")
            post_hook = Path(__file__).resolve().parent / "post_flash_setup.sh"
            if post_hook.is_file():
                zf.write(post_hook, "scripts/post_flash_setup.sh")
            all_parts = list(PHYSICAL) + list(LOGICAL_PARTS)
            for name in all_parts:
                src_img = img_map[name]
                zst_path = zst_dir / f"{name}.img.zst"
                run([zstd_bin, "-T0", "-19", "-q", "-f", str(src_img), "-o", str(zst_path)])
                md5_lines.append(f"{md5_file(zst_path)}  images/{name}.img.zst\n")
                zf.write(zst_path, f"images/{name}.img.zst", compress_type=zipfile.ZIP_STORED)
                zst_path.unlink()
                print(f"  [ZST  ] {name:<14} added")
            zf.writestr("MD5SUMS", "".join(md5_lines))
    os.replace(tmp_zip, ZIP)
    with zipfile.ZipFile(ZIP) as zf:
        bad = zf.testzip()
        assert bad is None, f"zip corrupt at {bad}"
        n_entries = len(zf.namelist())
    digest = sha256(ZIP)
    print(f"\n[DONE] {ZIP}")
    print(f"  Size   : {ZIP.stat().st_size:,} B ({ZIP.stat().st_size / 1024**3:.3f} GiB)")
    print(f"  Entries: {n_entries} (testzip PASS)")
    print(f"  SHA-256: {digest}")


if __name__ == "__main__":
    main()
