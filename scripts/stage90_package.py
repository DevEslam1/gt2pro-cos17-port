#!/usr/bin/env python3
"""Stage 90 — package: rebuild EROFS images and the flashable ROM zip.

Inputs
    v2/30_tree                         repacked partition trees
    v2/10_donor/images                 unmodified donor images
    v2/20_target/images                GT2 stock images
    work/out/{META-INF,bin}            installer payload (reused)

Outputs
    v2/40_out/images/*.img             every image the installer flashes
    v2/40_out/SHA256SUMS
    ColorOS17.0.1.201_RMX3301_GT2Pro_Port_v2.1.zip

Usage
    python3 v2/scripts/stage90_package.py [--skip-repack] [--skip-zip] [--parts a,b]
    python3 v2/scripts/stage90_package.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
DONOR_CFG = ROM / "work/unpacked/op16/config"
GT2_CFG = ROM / "work/unpacked/gt2/config"
DONOR_IMGS = ROM / "v2/10_donor/images"
TARGET_IMGS = ROM / "v2/20_target/images"
PATCHED_DTBO = ROM / "v2/50_patches/dtbo.img"  # stage60 warm-limit patch, if present
PATCHED_VB = ROM / "v2/50_patches/vendor_boot.img"  # stage119 Adreno 730 UV, if present
PATCHED_VDLKM = ROM / "v2/50_patches/vendor_dlkm.img"  # stage20 modules.load dedupe
PATCHED_SYSTEM = ROM / "v2/50_patches/system.img"  # stage31 color-mode dex patch
BACKUP_VB = ROM / "kernels/wild-510/device_backup/vendor_boot_a.img"  # stage20
OUT = ROM / "v2/40_out"
OUT_IMGS = OUT / "images"
INSTALLER = ROM / "work/out"
ZIP = ROM / "releases/ColorOS17.0.1.201_RMX3301_GT2Pro_Port_v2.2.zip"

MKFS = ROM / "tools/bin/mkfs.erofs"
FSCK = ROM / "tools/bin/fsck.erofs"
DUMP = ROM / "tools/bin/dump.erofs"

WILD_BOOT = ROM / "kernels/wild-510/out/boot_wild_custom_v3.4_hz250.img"
OFOX_RECOVERY = ROM / "inputs/recovery/OrangeFox-R12.1_A17_ColorOS-ferrarri.img"

SUPER_SIZE = 11274289152
SUPER_GROUP_LIMIT = 11270094848

# partition -> (uuid, compression level). UUIDs are the ones the previous
# validated builds used so super/dynamic partition identities stay stable.
REPACK = {
    "my_manifest": "f8bd73a9-f60a-4400-9cda-a47b9a98abb3",
    "my_region": "478fea98-db3d-6754-4fbe-b79306560db4",
    "my_carrier": "0f58f16a-1324-53ae-a19f-ac13b4eb4fbd",
    "system_ext": "479c68dd-7417-970c-dcc7-28885fdc05a2",
    "my_product": "816ad0af-373e-437c-8cf5-33b8a1c5b494",
    "my_stock": "42930fc4-4277-d28a-933d-424035c30bce",
    "product": "76054855-cd89-5656-840f-544158ec714b",
    "odm": "747cfd94-2ecb-4f73-a515-2f4bd8c22fa5",
    "vendor": "48a6bc91-ec4d-e875-26bd-a31b14733b47",
}

STUBS = {
    "my_preload": "90d7d636-20aa-4ac1-890c-8201f5370a4b",
    "my_company": "ed4dbf46-34b7-4f39-8874-9c3fe9aeda1f",
}

UNMODIFIED_DONOR = ("my_bigball", "my_engineering", "my_heytap", "system")
TARGET_COPY = ("vendor_dlkm", "odm_dlkm")

LOGICAL_PARTS = [
    "my_bigball", "my_carrier", "my_company", "my_engineering", "my_heytap",
    "my_manifest", "my_preload", "my_product", "my_region", "my_stock",
    "odm", "odm_dlkm", "product", "system", "system_ext", "vendor",
    "vendor_dlkm",
]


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


def run(cmd: list[str], quiet: bool = True) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write(res.stdout[-4000:] + res.stderr[-4000:])
        raise SystemExit(f"command failed ({res.returncode}): {' '.join(cmd)}")


def img_uuid(img: Path) -> str:
    out = subprocess.run([str(DUMP), "-s", str(img)], capture_output=True,
                         text=True).stdout
    m = re.search(r"Filesystem UUID:\s+([0-9a-f-]+)", out)
    if not m:
        raise SystemExit(f"cannot read UUID from {img}")
    return m.group(1)


def repack_part(part: str, uuid: str) -> Path:
    sys.path.insert(0, str(ROM / "v2/scripts"))
    from erofs_util import rebuild_erofs_configs
    root = TREE / part
    if not root.is_dir():
        raise SystemExit(f"missing tree partition: {root}")
    n_fs, n_fc = rebuild_erofs_configs(part, root, DONOR_CFG, GT2_CFG,
                                       TREE / "config", base_cfg=TREE / "config")
    img = OUT_IMGS / f"{part}.img"
    run([
        str(MKFS), "-d2", "-zlz4hc,12", "-C", "16384", "-T", "1230768000",
        "-U", uuid,
        f"--fs-config-file={TREE / 'config' / f'{part}_fs_config'}",
        f"--file-contexts={TREE / 'config' / f'{part}_file_contexts'}",
        str(img), str(root),
    ])
    run([str(FSCK), str(img)])
    if img_uuid(img) != uuid:
        raise SystemExit(f"UUID mismatch for {part}")
    print(f"  [EROFS] {part:<12} {img.stat().st_size:>13,} B  "
          f"({img.stat().st_size / 1024 ** 2:8.1f} MiB)  cfg {n_fs}/{n_fc}")
    return img


def make_stub(part: str, uuid: str) -> Path:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        (tmp / "empty").mkdir()
        fs = tmp / "fs_config"
        fc = tmp / "file_contexts"
        fs.write_text("/ 0 0 0755\n", encoding="utf-8")
        fc.write_text("/ u:object_r:system_file:s0\n", encoding="utf-8")
        img = OUT_IMGS / f"{part}.img"
        run([
            str(MKFS), "-d2", "-zlz4hc,12", "-C", "16384", "-T", "1230768000",
            "-U", uuid, f"--fs-config-file={fs}", f"--file-contexts={fc}",
            str(img), str(tmp / "empty"),
        ])
        run([str(FSCK), str(img)])
        if img_uuid(img) != uuid:
            raise SystemExit(f"stub UUID mismatch: {part}")
    print(f"  [STUB ] {part:<12} {img.stat().st_size:>13,} B")
    return img


def copy_img(src: Path, name: str) -> Path:
    if not src.is_file():
        raise SystemExit(f"missing image: {src}")
    dst = OUT_IMGS / f"{name}.img"
    if not dst.is_file() or sha256(dst) != sha256(src):
        shutil.copy2(src, dst)
    print(f"  [COPY ] {name:<12} {dst.stat().st_size:>13,} B  sha {sha256(dst)[:12]}")
    return dst


def check_budget() -> None:
    total = 0
    for part in LOGICAL_PARTS:
        p = OUT_IMGS / f"{part}.img"
        if not p.is_file():
            raise SystemExit(f"missing logical image: {p}")
        total += (p.stat().st_size + 4095) // 4096 * 4096
    head = (SUPER_GROUP_LIMIT - total) / 1024 ** 2
    print(f"  [SUPER] {total:,} / {SUPER_GROUP_LIMIT:,} B  headroom {head:+.1f} MiB")
    if total > SUPER_GROUP_LIMIT:
        raise SystemExit(f"super budget exceeded by {(-head):.1f} MiB")


_dtbo_src = PATCHED_DTBO if PATCHED_DTBO.is_file() else TARGET_IMGS / "dtbo.img"
_dtbo_label = "GT2 stock + charging warm patch (stage60)" if PATCHED_DTBO.is_file() else "GT2 stock"
_vb_src = PATCHED_VB if PATCHED_VB.is_file() else TARGET_IMGS / "vendor_boot.img"
_vb_label = "GT2 stock + Adreno 730 Step-1 UV (stage119)" if PATCHED_VB.is_file() else "GT2 stock (CRC-verified set, stage20)"
PHYSICAL = {
    "boot": (WILD_BOOT, "WildCustom v3.4 HZ250"),
    "vendor_boot": (_vb_src, _vb_label),
    "dtbo": (_dtbo_src, _dtbo_label),
    "recovery": (OFOX_RECOVERY, "OrangeFox R12.1 A17"),
    "vbmeta": (TARGET_IMGS / "vbmeta.img", "GT2 stock"),
    "vbmeta_system": (TARGET_IMGS / "vbmeta_system.img", "GT2 stock"),
    "vbmeta_vendor": (TARGET_IMGS / "vbmeta_vendor.img", "GT2 stock"),
}


def assemble_zip() -> Path:
    tmp = ZIP.with_suffix(".zip.tmp")
    if tmp.exists():
        tmp.unlink()
    zstd_bin = shutil.which("zstd")
    md5_lines: list[str] = []
    with tempfile.TemporaryDirectory(prefix="zip_zst_") as zst_td:
        zst_dir = Path(zst_td)
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED,
                             compresslevel=9, allowZip64=True) as zf:
            for rel in ("META-INF/com/google/android/update-binary",
                        "META-INF/com/google/android/updater-script"):
                zf.write(INSTALLER / rel, rel)
            for f in sorted((INSTALLER / "bin/android").iterdir()):
                if f.is_file():
                    zf.write(f, f"bin/android/{f.name}")
            all_imgs = [f"{n}.img" for n in PHYSICAL] + [f"{p}.img" for p in LOGICAL_PARTS]
            for img_name in all_imgs:
                src_img = OUT_IMGS / img_name
                if zstd_bin:
                    zst_path = zst_dir / f"{img_name}.zst"
                    run([zstd_bin, "-T0", "-19", "-q", "-f", str(src_img), "-o", str(zst_path)])
                    md5_lines.append(f"{md5_file(zst_path)}  images/{img_name}.zst\n")
                    zf.write(zst_path, f"images/{img_name}.zst", compress_type=zipfile.ZIP_STORED)
                    zst_path.unlink()
                else:
                    md5_lines.append(f"{md5_file(src_img)}  images/{img_name}\n")
                    zf.write(src_img, f"images/{img_name}", compress_type=zipfile.ZIP_STORED)
            zf.writestr("MD5SUMS", "".join(md5_lines))
    os.replace(tmp, ZIP)
    with zipfile.ZipFile(ZIP) as zf:
        bad = zf.testzip()
        if bad:
            raise SystemExit(f"zip corrupt at {bad}")
        names = zf.namelist()
    print(f"  [ZIP  ] {ZIP.name} {ZIP.stat().st_size:,} B "
          f"({ZIP.stat().st_size / 1024 ** 3:.3f} GiB, {len(names)} entries)")
    return ZIP


def check() -> None:
    """Verify SHA256SUMS, 40_out/images/boot.img and the ZIP's boot.img.zst."""
    if not WILD_BOOT.is_file():
        raise SystemExit(f"check failed: missing kernel boot image: {WILD_BOOT}")
    expected_boot = sha256(WILD_BOOT)

    sums_path = OUT / "SHA256SUMS"
    if not sums_path.is_file():
        raise SystemExit(f"check failed: missing {sums_path}")
    entries = []
    for raw in sums_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise SystemExit(f"check failed: malformed SHA256SUMS line: {raw!r}")
        digest, rel = parts[0], parts[1].strip()
        path = ROM / rel
        if not path.is_file():
            # Released archives are archived into releases/<basename>; accept that
            # location so the checksum manifest can still be verified end to end.
            alt = ROM / "releases" / Path(rel).name
            if alt.is_file():
                path = alt
            else:
                raise SystemExit(f"check failed: SHA256SUMS entry missing: {rel}")
        actual = sha256(path)
        if actual != digest:
            raise SystemExit(
                f"check failed: SHA256SUMS mismatch for {rel}: "
                f"recorded={digest} actual={actual}")
        entries.append(rel)

    out_boot = OUT_IMGS / "boot.img"
    if not out_boot.is_file():
        raise SystemExit(f"check failed: missing {out_boot}")
    if sha256(out_boot) != expected_boot:
        raise SystemExit(
            f"check failed: 40_out boot.img {sha256(out_boot)} != "
            f"{WILD_BOOT.name} {expected_boot}")
    boot_rel = str(out_boot.relative_to(ROM))
    if boot_rel not in entries:
        raise SystemExit(f"check failed: {boot_rel} missing from SHA256SUMS")
    if not ZIP.is_file():
        raise SystemExit(f"check failed: missing ZIP: {ZIP}")
    zip_rel = str(ZIP.relative_to(ROM))
    zip_in_sums = zip_rel in entries or any(
        Path(rel).name == ZIP.name for rel in entries)
    if not zip_in_sums:
        print(f"note: {ZIP.name} not listed in SHA256SUMS — verify it manually")

    with zipfile.ZipFile(ZIP) as zf:
        bad = zf.testzip()
        if bad:
            raise SystemExit(f"check failed: ZIP corrupt at {bad}")
        names = zf.namelist()
        zst_name = "images/boot.img.zst"
        with tempfile.TemporaryDirectory(prefix="stage90_check_") as td_s:
            td = Path(td_s)
            if zst_name in names:
                zst_path = td / "boot.img.zst"
                with zf.open(zst_name) as src, zst_path.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
                img_path = td / "boot.img"
                run([shutil.which("zstd") or "zstd", "-d", "-q", "-f",
                     str(zst_path), "-o", str(img_path)])
            elif "images/boot.img" in names:
                img_path = td / "boot.img"
                with zf.open("images/boot.img") as src, img_path.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
            else:
                raise SystemExit("check failed: images/boot.img(.zst) missing from ZIP")
            zip_boot_sha = sha256(img_path)
            if zip_boot_sha != expected_boot:
                raise SystemExit(
                    f"check failed: ZIP boot image {zip_boot_sha} != "
                    f"{WILD_BOOT.name} {expected_boot}")

    print(f"check OK: {len(entries)} SHA256SUMS entries verified; "
          f"boot.img == {WILD_BOOT.name} == images/boot.img.zst "
          f"({expected_boot[:16]}...); ZIP testzip OK ({len(names)} entries)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--skip-repack", action="store_true")
    ap.add_argument("--skip-zip", action="store_true")
    ap.add_argument("--parts", default="", help="comma separated repack subset")
    args = ap.parse_args()

    if args.check:
        print("== stage90_package --check ==")
        check()
        return

    OUT_IMGS.mkdir(parents=True, exist_ok=True)
    wanted = [p for p in args.parts.split(",") if p] or list(REPACK)

    print("== stage90_package ==")
    if not args.skip_repack:
        for part in wanted:
            uuid = REPACK[part]
            img = OUT_IMGS / f"{part}.img"
            if img.is_file() and img_uuid(img) != uuid:
                img.unlink()
            repack_part(part, uuid)
        for part, uuid in STUBS.items():
            make_stub(part, uuid)

    for part in UNMODIFIED_DONOR:
        src = PATCHED_SYSTEM if part == "system" and PATCHED_SYSTEM.is_file() \
            else DONOR_IMGS / f"{part}.img"
        copy_img(src, part)
    for part in TARGET_COPY:
        src = PATCHED_VDLKM if part == "vendor_dlkm" and PATCHED_VDLKM.is_file() \
            else TARGET_IMGS / f"{part}.img"
        copy_img(src, part)
    for name, (src, label) in PHYSICAL.items():
        if not src.is_file():
            raise SystemExit(f"missing physical image {name}: {src}")
        dst = OUT_IMGS / f"{name}.img"
        if not dst.is_file() or sha256(dst) != sha256(src):
            shutil.copy2(src, dst)
        print(f"  [PHYS ] {name:<12} {dst.stat().st_size:>13,} B  {label}")

    check_budget()

    def rel(path: Path) -> str:
        return str(path.relative_to(ROM))

    sums = "".join(
        f"{sha256(OUT_IMGS / f'{p}.img')}  {rel(OUT_IMGS / f'{p}.img')}\n"
        for p in LOGICAL_PARTS)
    sums += "".join(
        f"{sha256(OUT_IMGS / f'{n}.img')}  {rel(OUT_IMGS / f'{n}.img')}\n"
        for n in PHYSICAL)
    (OUT / "SHA256SUMS").write_text(sums, encoding="utf-8")

    if not args.skip_zip:
        print("\n== assembling zip ==")
        assemble_zip()
        with (OUT / "SHA256SUMS").open("a", encoding="utf-8") as fh:
            fh.write(f"{sha256(ZIP)}  {ZIP.relative_to(ROM)}\n")

    state = json.loads((ROM / "v2/STATE.json").read_text(encoding="utf-8"))
    state["stages"]["90_package"] = (
        f"built ({ZIP.name}, {ZIP.stat().st_size:,} B)" if ZIP.is_file()
        else "images_only")
    (ROM / "v2/STATE.json").write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\ndone.")


if __name__ == "__main__":
    main()
