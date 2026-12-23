#!/usr/bin/env python3
"""Stage 129 — transplant the OplusCamera 7.006.123 (vc60000) stack from
ColorOS17.0.0.155_RMX3301_GT2Pro_Port.zip into v2/30_tree.

Replaces (backing up originals to v2/50_patches/pre129_camera/):
- my_product/app/OplusCamera/ (APK + prof + oat/arm64)
- Differing camera JNI libs in my_product/lib64/ (excluding Dolby libs)
- my_product/etc/camera/{calibrationCfg.xml,cdr_aging_set.json,
  engineer_camera_config,engineer_camera_config.json}
- product/framework/com.oplus.camera.unit.sdk{,.adapter}.jar + oat/arm64/

Also updates fs_config / file_contexts only if a new filename is added.

Usage:
    python3 v2/scripts/stage129_camera_155.py
    python3 v2/scripts/stage129_camera_155.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"
SRC_ZIP = Path("/run/media/eslam/Data/ColorOS17.0.0.155_RMX3301_GT2Pro_Port.zip")
BACKUP_DIR = ROM / "v2/50_patches/pre129_camera"
EXTRACT_EROFS = ROM / "tools/bin/extract.erofs"

EXPECTED_APK_MD5 = "048575fcf3723242f46981a6a4786ceb"
EXPECTED_APK_SIZE = 177503773

MP_APK = [
    "app/OplusCamera/OplusCamera.apk",
    "app/OplusCamera/OplusCamera.apk.prof",
    "app/OplusCamera/oat/arm64/OplusCamera.art",
    "app/OplusCamera/oat/arm64/OplusCamera.odex",
    "app/OplusCamera/oat/arm64/OplusCamera.vdex",
]

MP_CONFIGS = [
    "etc/camera/calibrationCfg.xml",
    "etc/camera/cdr_aging_set.json",
    "etc/camera/engineer_camera_config",
    "etc/camera/engineer_camera_config.json",
]

PD_FILES = [
    "framework/com.oplus.camera.unit.sdk.jar",
    "framework/com.oplus.camera.unit.sdk.adapter.jar",
    "framework/oat/arm64/com.oplus.camera.unit.sdk.odex",
    "framework/oat/arm64/com.oplus.camera.unit.sdk.vdex",
    "framework/oat/arm64/com.oplus.camera.unit.sdk.adapter.odex",
    "framework/oat/arm64/com.oplus.camera.unit.sdk.adapter.vdex",
]

CAMERA_LIB_RE = re.compile(
    r"camera|aps|arcsoft|algo|oplusstring|osense|offlinecamera|snpe|guide|"
    r"image|jni|videopro|media",
    re.I,
)


def md5_file(p: Path) -> str:
    h = hashlib.md5()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_part_from_zip(part: str, td: Path) -> Path:
    zst = td / f"{part}.img.zst"
    img = td / f"{part}.img"
    out = td / f"ex_{part}"
    with zipfile.ZipFile(SRC_ZIP) as z:
        with z.open(f"images/{part}.img.zst") as src, zst.open("wb") as dst:
            shutil.copyfileobj(src, dst, length=1 << 20)
    subprocess.run(["zstd", "-d", "-q", str(zst), "-o", str(img)], check=True)
    zst.unlink()
    subprocess.run([str(EXTRACT_EROFS), "-i", str(img), "-o", str(out), "-x"],
                   check=True, capture_output=True)
    img.unlink()
    root = out / part
    assert root.is_dir(), f"extracted {part} root missing: {root}"
    return root


def backup_and_copy(src: Path, dst: Path, rel_tag: str) -> None:
    if dst.is_file():
        bak = BACKUP_DIR / rel_tag
        if not bak.is_file():
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, bak)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o644)


def check(tree: Path) -> None:
    apk = tree / "my_product/app/OplusCamera/OplusCamera.apk"
    assert apk.is_file(), f"missing {apk}"
    sz = apk.stat().st_size
    md5 = md5_file(apk)
    assert sz == EXPECTED_APK_SIZE, f"APK size mismatch: {sz} != {EXPECTED_APK_SIZE}"
    assert md5 == EXPECTED_APK_MD5, f"APK md5 mismatch: {md5} != {EXPECTED_APK_MD5}"
    for rel in MP_CONFIGS:
        assert (tree / "my_product" / rel).is_file(), f"missing my_product/{rel}"
    for rel in PD_FILES[:2]:
        pd_j = tree / "product" / rel
        ov_j = tree / "my_product/product_overlay" / rel
        assert pd_j.is_file(), f"missing product/{rel}"
        assert ov_j.is_file(), f"missing my_product/product_overlay/{rel}"
        assert md5_file(pd_j) == md5_file(ov_j), (
            f"SDK jar mismatch between product/{rel} and my_product/product_overlay/{rel}"
        )
    print(f"  [OK] OplusCamera 7.006.123 verified ({sz:,} B, md5 {md5})")
    print("stage129 --check PASS")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()

    print("== stage129_camera_155 ==")
    if args.check:
        check(tree)
        return

    assert SRC_ZIP.is_file(), f"missing 155 source zip: {SRC_ZIP}"

    with tempfile.TemporaryDirectory(prefix="stage129_155_") as td_s:
        td = Path(td_s)
        print("  extracting my_product & product from 155 ZIP...")
        mp_src = extract_part_from_zip("my_product", td)
        pd_src = extract_part_from_zip("product", td)

        # 1. OplusCamera APK + prof + oat
        mp_dst = tree / "my_product"
        # Clean old oat first so no stale files remain
        oat_dir = mp_dst / "app/OplusCamera/oat/arm64"
        if oat_dir.is_dir():
            for f in list(oat_dir.iterdir()):
                bak = BACKUP_DIR / "my_product/app/OplusCamera/oat/arm64" / f.name
                if not bak.is_file():
                    bak.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, bak)
                f.unlink()
        for rel in MP_APK:
            s = mp_src / rel
            if s.is_file():
                backup_and_copy(s, mp_dst / rel, f"my_product/{rel}")
                print(f"  [COPY] my_product/{rel} ({s.stat().st_size:,} B)")

        # 2. Camera configs
        for rel in MP_CONFIGS:
            s = mp_src / rel
            if s.is_file():
                backup_and_copy(s, mp_dst / rel, f"my_product/{rel}")
                print(f"  [COPY] my_product/{rel}")

        # 3. Differing camera JNI libs in my_product/lib64 (skip Dolby)
        lib_src_dir = mp_src / "lib64"
        lib_dst_dir = mp_dst / "lib64"
        libs_copied = 0
        new_libs: list[str] = []
        if lib_src_dir.is_dir() and lib_dst_dir.is_dir():
            for s in sorted(lib_src_dir.iterdir()):
                if not s.is_file() or not s.name.endswith(".so"):
                    continue
                if "dolby" in s.name.lower():
                    continue
                if not CAMERA_LIB_RE.search(s.name):
                    continue
                d = lib_dst_dir / s.name
                if not d.is_file():
                    new_libs.append(s.name)
                    backup_and_copy(s, d, f"my_product/lib64/{s.name}")
                    libs_copied += 1
                    print(f"  [ADD ] my_product/lib64/{s.name} ({s.stat().st_size:,} B)")
                elif md5_file(s) != md5_file(d):
                    backup_and_copy(s, d, f"my_product/lib64/{s.name}")
                    libs_copied += 1
                    print(f"  [SWAP] my_product/lib64/{s.name} ({s.stat().st_size:,} B)")
        print(f"  [DONE] camera JNI libs updated: {libs_copied} (new: {len(new_libs)})")

        # 4. product/framework AND my_product/product_overlay/framework camera SDK jars + oat
        # (my_product/product_overlay overlays /product at runtime on ColorOS,
        #  so leaving old GT2 jars there shadows the 155 SDK jars and crashes
        #  with NoClassDefFoundError: com.oplus.ocs.camera.UxThreadPool.)
        pd_dst = tree / "product"
        ov_dst = tree / "my_product/product_overlay"
        for rel in PD_FILES:
            s = pd_src / rel
            if s.is_file():
                backup_and_copy(s, pd_dst / rel, f"product/{rel}")
                print(f"  [COPY] product/{rel} ({s.stat().st_size:,} B)")
                if (ov_dst / rel).is_file() or rel.endswith(".jar"):
                    backup_and_copy(s, ov_dst / rel, f"my_product/product_overlay/{rel}")
                    print(f"  [COPY] my_product/product_overlay/{rel} ({s.stat().st_size:,} B)")

        # 5. Register any newly added my_product/lib64 libs in config
        if new_libs:
            cfg_dir = tree / "config"
            fc_p = cfg_dir / "my_product_file_contexts"
            fs_p = cfg_dir / "my_product_fs_config"
            fc_txt = fc_p.read_text(encoding="utf-8") if fc_p.is_file() else ""
            fs_txt = fs_p.read_text(encoding="utf-8") if fs_p.is_file() else ""
            fc_add = ""
            fs_add = ""
            for name in new_libs:
                ctx_pat = f"/my_product/lib64/{re.escape(name)} "
                if f"/my_product/lib64/{name} " not in fc_txt and ctx_pat not in fc_txt:
                    fc_add += f"/my_product/lib64/{re.escape(name)} u:object_r:system_file:s0\n"
                if f"my_product/lib64/{name} " not in fs_txt:
                    fs_add += f"my_product/lib64/{name} 0 0 0644\n"
            if fc_add:
                fc_p.write_text(fc_txt + ("" if fc_txt.endswith("\n") else "\n") + fc_add, encoding="utf-8")
            if fs_add:
                fs_p.write_text(fs_txt + ("" if fs_txt.endswith("\n") else "\n") + fs_add, encoding="utf-8")

    check(tree)
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["decisions"]["camera"] = "155 OplusCamera 7.006.123 / vc60000 (stage129)"
    state["stages"]["129_camera_155"] = (
        f"done (transplanted 155 OplusCamera 7.006.123 APK/prof/oat + configs + "
        f"{libs_copied} lib64 JNI libs + product/framework SDK jars/oat; "
        f"backup v2/50_patches/pre129_camera)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("stage129 applied and STATE.json updated.")


if __name__ == "__main__":
    main()
