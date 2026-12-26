#!/usr/bin/env python3
"""Stage 129 — integrate OplusCamera 7.012.379 (ColorOS 17.0.2, vc60000) and
its 6 verified pure-Bionic/NDK/GLES camera libraries directly into v2/30_tree.

Replaces stage129_camera_155.py and eliminates the need for the
GT2Pro_Cam1702_Libs_KSU.zip runtime module.

What this stage installs into v2/30_tree (with backups in v2/50_patches/pre129_cam1702/):
  1. my_product/app/OplusCamera/OplusCamera.apk (7.012.379, vc60000)
     - Removes stale oat/arm64/* and .prof from older APK versions
     - Keeps product/framework & my_product/product_overlay/framework SDK jars in sync
  2. odm/lib64/ (0644, u:object_r:same_process_hal_file:s0):
     - libImplicitWatermark.so          (3,008,240 B)
     - libai_perception_scene_detect.so (  313,464 B)
     - libaisd.so                       (1,859,072 B)
     - libaisd_fullfov.so               (1,849,496 B)
     - libmsnativefilter.so             (11,264,144 B, exports MsSetEffectIntValue/StringValue)
  3. my_product/lib64/ (0644, u:object_r:system_file:s0):
     - libMsEffectSdk.so                (  382,232 B, exports 17 new JNI methods incl.
                                         nativeInitWithOptions & nativeMsIsRenderCapabilitySupported
                                         — fixes black Meishe filters across 155 & 17.0.2!)
  4. Safety guards:
     - Preserves GT2 Pro's real 1.2 MB odm/lib64/libAncFilter.so (17.0.2's copy is a 5.9 KB stub!)
     - Registers any new library entries in odm/my_product file_contexts & fs_config

Usage:
    python3 v2/scripts/stage129_camera_1702.py
    python3 v2/scripts/stage129_camera_1702.py --from-donor
    python3 v2/scripts/stage129_camera_1702.py --check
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
BACKUP_DIR = ROM / "v2/50_patches/pre129_cam1702"

EXTRACT_EROFS = ROM / "tools/bin/extract.erofs"
PAYLOAD_DUMPER = ROM / "tools/bin/payload-dumper-go"

DONOR_ZIP = ROM / "inputs/donor/op16 17.0.2.zip"
DONOR_MY_PRODUCT_IMG = Path("/run/media/eslam/Data/op16_1702_images/my_product.img")
SAVED_APK = ROM / "inputs/addons/OplusCamera_17.0.2.apk"
KSU_MODULE_ZIP = ROM / "inputs/addons/GT2Pro_Cam1702_Libs_KSU.zip"

EXPECTED_APK_SIZE = 176_732_758
EXPECTED_APK_MD5 = "b383101077ea7813fc70161b9f09b1c3"

# All 7 verified pure-Bionic/NDK/GLES 17.0.2 libraries
ODM_LIBS: dict[str, dict[str, object]] = {
    "libImplicitWatermark.so": {"size": 3_008_240},
    "libai_perception_scene_detect.so": {"size": 313_464},
    "libaisd.so": {"size": 1_859_072},
    "libaisd_fullfov.so": {"size": 1_849_496},
    "libmsnativefilter.so": {"size": 11_264_144, "md5": "d15379addfdfb2c33a4cd761ad3210f8"},
    "libODNN.so": {"size": 1_640_872, "md5": "d01af34fee35a8bcab40d928095fee98"},
}

MY_PRODUCT_LIBS: dict[str, dict[str, object]] = {
    "libMsEffectSdk.so": {"size": 382_232, "md5": "427faacacd447632b703709054da4e80"},
}

# Libraries we explicitly verify are NOT clobbered with stubs
REAL_ANCFILTER_MIN_SIZE = 1_000_000


def md5_file(p: Path) -> str:
    h = hashlib.md5()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def backup_and_copy(src: Path, dst: Path, rel_tag: str) -> None:
    if dst.is_file():
        bak = BACKUP_DIR / rel_tag
        if not bak.is_file():
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, bak)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o644)


def ensure_config_entry(
    fc_path: Path,
    fs_path: Path,
    rel_entry: str,
    context: str,
    mode: str = "0644",
) -> None:
    """Idempotently add a file_contexts + fs_config entry (leading slash style)."""
    rel_entry = rel_entry.lstrip("/")
    fc_txt = fc_path.read_text(encoding="utf-8") if fc_path.is_file() else ""
    fs_txt = fs_path.read_text(encoding="utf-8") if fs_path.is_file() else ""

    escaped = re.escape(rel_entry)
    if f"/{rel_entry} " not in fc_txt and f"/{escaped} " not in fc_txt:
        sep = "" if (not fc_txt or fc_txt.endswith("\n")) else "\n"
        fc_path.write_text(f"{fc_txt}{sep}/{escaped} {context}\n", encoding="utf-8")
        print(f"  [CFG ] {fc_path.name}: +{rel_entry} ({context})")

    if f"/{rel_entry} " not in fs_txt and f"{rel_entry} " not in fs_txt:
        sep = "" if (not fs_txt or fs_txt.endswith("\n")) else "\n"
        fs_path.write_text(f"{fs_txt}{sep}/{rel_entry} 0 0 {mode}\n", encoding="utf-8")
        print(f"  [CFG ] {fs_path.name}: +{rel_entry} ({mode})")


def extract_file_from_erofs(img: Path, inner_path: str, out_dir: Path) -> Path:
    """Extract a single file from an erofs image using extract.erofs."""
    img_stem = img.stem
    target_parent = out_dir / img_stem / Path(inner_path).parent.as_posix().lstrip("/")
    target_parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [str(EXTRACT_EROFS), "-f", "-i", str(img), "-o", str(out_dir), "-X", inner_path],
        check=True,
        capture_output=True,
    )
    matches = list(out_dir.rglob(Path(inner_path).name))
    assert matches, f"Failed to extract {inner_path} from {img}"
    return matches[0]


def extract_from_apex(apex_path: Path, inner_paths: list[str], out_dir: Path) -> dict[str, Path]:
    payload = out_dir / f"{apex_path.stem}_payload.img"
    with zipfile.ZipFile(apex_path) as z:
        with z.open("apex_payload.img") as src, payload.open("wb") as dst:
            shutil.copyfileobj(src, dst, length=1 << 20)
    results: dict[str, Path] = {}
    ext_dir = out_dir / f"ext_{apex_path.stem}"
    ext_dir.mkdir(parents=True, exist_ok=True)
    for ip in inner_paths:
        results[ip] = extract_file_from_erofs(payload, ip, ext_dir)
    payload.unlink(missing_ok=True)
    return results


def obtain_sources(td: Path, from_donor: bool) -> tuple[Path, dict[str, Path], dict[str, Path]]:
    """Return (apk_path, odm_lib_paths, my_product_lib_paths)."""
    odm_sources: dict[str, Path] = {}
    mp_sources: dict[str, Path] = {}
    apk_src: Path | None = None

    # 1. OplusCamera_17.0.2.apk
    if not from_donor and SAVED_APK.is_file() and SAVED_APK.stat().st_size == EXPECTED_APK_SIZE:
        apk_src = SAVED_APK
        print(f"  [SRC ] APK: {SAVED_APK}")
    elif DONOR_MY_PRODUCT_IMG.is_file() or DONOR_ZIP.is_file():
        mp_img = DONOR_MY_PRODUCT_IMG
        if not mp_img.is_file():
            print("  [SRC ] extracting my_product.img from op16 17.0.2.zip...")
            dump_dir = td / "dump_mp"
            dump_dir.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [str(PAYLOAD_DUMPER), "-p", "my_product", "-o", str(dump_dir), str(DONOR_ZIP)],
                check=True,
            )
            mp_img = dump_dir / "my_product.img"
        print("  [SRC ] extracting com.oplus.camera.app.apex from my_product.img...")
        apex_dir = td / "app_apex"
        app_apex = extract_file_from_erofs(mp_img, "/apex/com.oplus.camera.app.apex", apex_dir)
        extracted = extract_from_apex(
            app_apex,
            ["/app/OplusCamera/OplusCamera.apk", "/lib64/libMsEffectSdk.so"],
            apex_dir,
        )
        apk_src = extracted["/app/OplusCamera/OplusCamera.apk"]
        mp_sources["libMsEffectSdk.so"] = extracted["/lib64/libMsEffectSdk.so"]
        app_apex.unlink(missing_ok=True)

    assert apk_src and apk_src.is_file(), "Could not locate OplusCamera 7.012.379 APK source."

    # 2. Try KSU module zip for fast local extraction of the 6 verified libs
    if not from_donor and KSU_MODULE_ZIP.is_file():
        print(f"  [SRC ] libs: {KSU_MODULE_ZIP}")
        lib_dir = td / "ksu_libs"
        lib_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(KSU_MODULE_ZIP) as z:
            names = set(z.namelist())
            for lib in ODM_LIBS:
                zn = f"system/odm/lib64/{lib}"
                if zn in names:
                    dst = lib_dir / lib
                    dst.write_bytes(z.read(zn))
                    odm_sources[lib] = dst
            for lib in MY_PRODUCT_LIBS:
                zn = f"system/my_product/lib64/{lib}"
                if zn in names and lib not in mp_sources:
                    dst = lib_dir / lib
                    dst.write_bytes(z.read(zn))
                    mp_sources[lib] = dst

    # 3. Extract any missing MY_PRODUCT_LIBS from donor my_product.img apex
    missing_mp = [l for l in MY_PRODUCT_LIBS if l not in mp_sources]
    if missing_mp:
        mp_img = DONOR_MY_PRODUCT_IMG
        if not mp_img.is_file():
            dump_dir = td / "dump_mp2"
            dump_dir.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [str(PAYLOAD_DUMPER), "-p", "my_product", "-o", str(dump_dir), str(DONOR_ZIP)],
                check=True,
            )
            mp_img = dump_dir / "my_product.img"
        apex_dir = td / "app_apex_libs"
        app_apex = extract_file_from_erofs(mp_img, "/apex/com.oplus.camera.app.apex", apex_dir)
        extracted = extract_from_apex(app_apex, [f"/lib64/{l}" for l in missing_mp], apex_dir)
        for l in missing_mp:
            mp_sources[l] = extracted[f"/lib64/{l}"]
        app_apex.unlink(missing_ok=True)

    # 4. Extract any missing ODM_LIBS from donor odm.img -> com.oplus.camera.aps.algo.library.apex
    missing_odm = [l for l in ODM_LIBS if l not in odm_sources]
    if missing_odm:
        assert DONOR_ZIP.is_file(), f"Missing donor zip for odm libs: {DONOR_ZIP}"
        print("  [SRC ] extracting odm.img from op16 17.0.2.zip...")
        dump_dir = td / "dump_odm"
        dump_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [str(PAYLOAD_DUMPER), "-p", "odm", "-o", str(dump_dir), str(DONOR_ZIP)],
            check=True,
        )
        odm_img = dump_dir / "odm.img"
        algo_dir = td / "algo_apex"
        algo_apex = extract_file_from_erofs(
            odm_img, "/apex/com.oplus.camera.aps.algo.library.apex", algo_dir
        )
        odm_img.unlink(missing_ok=True)
        extracted = extract_from_apex(algo_apex, [f"/lib64/{l}" for l in missing_odm], algo_dir)
        for l in missing_odm:
            odm_sources[l] = extracted[f"/lib64/{l}"]
        algo_apex.unlink(missing_ok=True)

    return apk_src, odm_sources, mp_sources


def ensure_starry_mode_patch(tree: Path) -> None:
    """Ensure StarryMode.getSurfaceSize guards null/empty getPictureSurfaces()
    and routes raw*/reprocess_input streams to getSizeByFormat(..., 4/3, 32)."""
    import struct, zlib
    jar_pd = tree / "product/framework/com.oplus.camera.unit.sdk.jar"
    jar_ov = tree / "my_product/product_overlay/framework/com.oplus.camera.unit.sdk.jar"
    code_ins_base = 0x2f95e0
    tramp1 = bytes.fromhex(
        "1105" "38031000" "7210928e0300" "0a00" "39000a00"
        "72208f8e7300" "0c03" "1f033d06" "29002200" "13017200" "2817"
    )
    tramp2 = bytes.fromhex("2900d9ff" "6e20cf8c7400" "0a00" "32108800" "2843")
    orig_0c = bytes.fromhex("22020b0f1a03ad787020ff8c32006e20068d52006e100f8d02000c021a03214a7120ba5a23001105")
    orig_5c = bytes.fromhex("72208f8e73000c031f033d066e10dc8c0400")

    with zipfile.ZipFile(jar_pd, "r") as z:
        infos = z.infolist()
        contents = {i.filename: z.read(i.filename) for i in infos}
    dex = bytearray(contents["classes.dex"])
    if bytes(dex[code_ins_base + 0x0c : code_ins_base + 0x34]) == tramp1 and \
       bytes(dex[code_ins_base + 0x5c : code_ins_base + 0x6e]) == tramp2:
        print("  [OK] StarryMode.getSurfaceSize v2 guard already applied")
        return
    bak_pd = BACKUP_DIR / "product/framework/com.oplus.camera.unit.sdk.jar"
    src_jar = bak_pd if bak_pd.is_file() else jar_pd
    with zipfile.ZipFile(src_jar, "r") as z:
        infos = z.infolist()
        contents = {i.filename: z.read(i.filename) for i in infos}
    dex = bytearray(contents["classes.dex"])
    assert bytes(dex[code_ins_base + 0x0c : code_ins_base + 0x34]) == orig_0c, "StarryMode orig_0c mismatch"
    assert bytes(dex[code_ins_base + 0x5c : code_ins_base + 0x6e]) == orig_5c, "StarryMode orig_5c mismatch"
    dex[code_ins_base + 0x0c : code_ins_base + 0x34] = tramp1
    dex[code_ins_base + 0x5c : code_ins_base + 0x6e] = tramp2
    dex[12:32] = hashlib.sha1(dex[32:]).digest()
    dex[8:12] = struct.pack("<I", zlib.adler32(dex[12:]) & 0xFFFFFFFF)
    contents["classes.dex"] = bytes(dex)
    for out_jar in (jar_pd, jar_ov):
        bak = BACKUP_DIR / out_jar.relative_to(tree)
        if not bak.is_file():
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out_jar, bak)
        tmp = out_jar.with_suffix(".jar.tmp")
        with zipfile.ZipFile(tmp, "w") as zout:
            for info in infos:
                zout.writestr(info, contents[info.filename])
        tmp.replace(out_jar)
        os.chmod(out_jar, 0o644)
        print(f"  [PATCH] {out_jar.relative_to(tree)} (StarryMode v2 guard)")
    for rel in (
        "product/framework/oat/arm64/com.oplus.camera.unit.sdk.odex",
        "product/framework/oat/arm64/com.oplus.camera.unit.sdk.vdex",
        "my_product/product_overlay/framework/oat/arm64/com.oplus.camera.unit.sdk.odex",
        "my_product/product_overlay/framework/oat/arm64/com.oplus.camera.unit.sdk.vdex",
    ):
        p = tree / rel
        if p.is_file():
            bak = BACKUP_DIR / rel
            if not bak.is_file():
                bak.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, bak)
            p.unlink()
            print(f"  [DEL ] stale {rel}")


def check(tree: Path) -> None:
    apk = tree / "my_product/app/OplusCamera/OplusCamera.apk"
    assert apk.is_file(), f"missing {apk}"
    sz = apk.stat().st_size
    md5 = md5_file(apk)
    assert sz == EXPECTED_APK_SIZE, f"APK size mismatch: {sz} != {EXPECTED_APK_SIZE}"
    assert md5 == EXPECTED_APK_MD5, f"APK md5 mismatch: {md5} != {EXPECTED_APK_MD5}"
    print(f"  [OK] OplusCamera 7.012.379 APK ({sz:,} B, md5 {md5})")

    # Stale oat/prof should be absent
    oat_dir = tree / "my_product/app/OplusCamera/oat/arm64"
    stale_oat = list(oat_dir.iterdir()) if oat_dir.is_dir() else []
    assert not stale_oat, f"stale OplusCamera oat files found: {stale_oat}"
    prof = tree / "my_product/app/OplusCamera/OplusCamera.apk.prof"
    assert not prof.is_file(), f"stale OplusCamera.apk.prof found: {prof}"

    # Verify SDK jars stay in sync between product and my_product/product_overlay
    for jar in ("com.oplus.camera.unit.sdk.jar", "com.oplus.camera.unit.sdk.adapter.jar"):
        pd_j = tree / "product/framework" / jar
        ov_j = tree / "my_product/product_overlay/framework" / jar
        assert pd_j.is_file() and ov_j.is_file(), f"missing SDK jar: {jar}"
        assert md5_file(pd_j) == md5_file(ov_j), f"SDK jar shadow mismatch: {jar}"
    print("  [OK] product & product_overlay SDK jars match")

    # Verify StarryMode.getSurfaceSize v2 guard patch
    with zipfile.ZipFile(tree / "product/framework/com.oplus.camera.unit.sdk.jar", "r") as z:
        d = z.read("classes.dex")
    assert d[0x2f95e0 + 0x5c : 0x2f95e0 + 0x6e] == bytes.fromhex(
        "2900d9ff6e20cf8c74000a00321088002843"
    ), "StarryMode.getSurfaceSize v2 patch missing in unit.sdk.jar"
    print("  [OK] StarryMode.getSurfaceSize v2 RAW-size guard verified")

    # Verify verbose camera log spam prop is removed
    bp = (tree / "my_product/build.prop").read_text(encoding="utf-8")
    assert "\npersist.sys.camera.enable.all.log.in.pre=" not in "\n" + bp, (
        "persist.sys.camera.enable.all.log.in.pre still enabled in my_product/build.prop"
    )
    print("  [OK] persist.sys.camera.enable.all.log.in.pre removed")

    # Verify odm/lib64 libs + config
    odm_fc = (tree / "config/odm_file_contexts").read_text(encoding="utf-8")
    odm_fs = (tree / "config/odm_fs_config").read_text(encoding="utf-8")
    for lib, meta in ODM_LIBS.items():
        p = tree / "odm/lib64" / lib
        assert p.is_file(), f"missing odm/lib64/{lib}"
        assert p.stat().st_size == meta["size"], f"{lib} size {p.stat().st_size} != {meta['size']}"
        if "md5" in meta:
            m = md5_file(p)
            assert m == meta["md5"], f"{lib} md5 {m} != {meta['md5']}"
        assert f"/lib64/{re.escape(lib)} " in odm_fc or f"/lib64/{lib} " in odm_fc, (
            f"odm_file_contexts missing /lib64/{lib}"
        )
        assert f"/lib64/{lib} " in odm_fs or f"lib64/{lib} " in odm_fs, (
            f"odm_fs_config missing /lib64/{lib}"
        )
        print(f"  [OK] odm/lib64/{lib} ({p.stat().st_size:,} B)")

    # Verify my_product/lib64 libs + config
    mp_fc = (tree / "config/my_product_file_contexts").read_text(encoding="utf-8")
    mp_fs = (tree / "config/my_product_fs_config").read_text(encoding="utf-8")
    for lib, meta in MY_PRODUCT_LIBS.items():
        p = tree / "my_product/lib64" / lib
        assert p.is_file(), f"missing my_product/lib64/{lib}"
        assert p.stat().st_size == meta["size"], f"{lib} size {p.stat().st_size} != {meta['size']}"
        if "md5" in meta:
            m = md5_file(p)
            assert m == meta["md5"], f"{lib} md5 {m} != {meta['md5']}"
        assert f"/lib64/{re.escape(lib)} " in mp_fc or f"/lib64/{lib} " in mp_fc, (
            f"my_product_file_contexts missing /lib64/{lib}"
        )
        assert f"/lib64/{lib} " in mp_fs or f"lib64/{lib} " in mp_fs, (
            f"my_product_fs_config missing /lib64/{lib}"
        )
        print(f"  [OK] my_product/lib64/{lib} ({p.stat().st_size:,} B)")

    # Safety guard: ensure real GT2 Pro libAncFilter.so is intact (NOT the 5.9 KB 17.0.2 stub)
    anc = tree / "odm/lib64/libAncFilter.so"
    assert anc.is_file() and anc.stat().st_size >= REAL_ANCFILTER_MIN_SIZE, (
        f"odm/lib64/libAncFilter.so is missing or replaced with 17.0.2 stub!"
    )
    print(f"  [OK] odm/lib64/libAncFilter.so real GT2 Pro intact ({anc.stat().st_size:,} B)")
    print("stage129_camera_1702 --check PASS")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--from-donor", action="store_true",
                    help="Extract APK and all 6 libs straight from op16 17.0.2 donor images")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()

    print("== stage129_camera_1702 ==")
    if args.check:
        check(tree)
        return

    with tempfile.TemporaryDirectory(prefix="stage129_1702_") as td_s:
        td = Path(td_s)
        apk_src, odm_sources, mp_sources = obtain_sources(td, from_donor=args.from_donor)

        # 1. Remove stale oat/arm64/* and OplusCamera.apk.prof, install 7.012.379 APK
        app_dir = tree / "my_product/app/OplusCamera"
        oat_dir = app_dir / "oat/arm64"
        if oat_dir.is_dir():
            for f in list(oat_dir.iterdir()):
                bak = BACKUP_DIR / "my_product/app/OplusCamera/oat/arm64" / f.name
                if not bak.is_file():
                    bak.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, bak)
                f.unlink()
                print(f"  [DEL ] stale {f.relative_to(tree)}")
        prof = app_dir / "OplusCamera.apk.prof"
        if prof.is_file():
            bak = BACKUP_DIR / "my_product/app/OplusCamera/OplusCamera.apk.prof"
            if not bak.is_file():
                bak.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(prof, bak)
            prof.unlink()
            print(f"  [DEL ] stale {prof.relative_to(tree)}")

        apk_dst = app_dir / "OplusCamera.apk"
        backup_and_copy(apk_src, apk_dst, "my_product/app/OplusCamera/OplusCamera.apk")
        print(f"  [COPY] my_product/app/OplusCamera/OplusCamera.apk ({apk_dst.stat().st_size:,} B)")

        # 2. Install 5 safe 17.0.2 libs into odm/lib64/
        odm_fc = tree / "config/odm_file_contexts"
        odm_fs = tree / "config/odm_fs_config"
        for lib, src in odm_sources.items():
            dst = tree / "odm/lib64" / lib
            backup_and_copy(src, dst, f"odm/lib64/{lib}")
            ensure_config_entry(odm_fc, odm_fs, f"lib64/{lib}", "u:object_r:same_process_hal_file:s0")
            print(f"  [COPY] odm/lib64/{lib} ({dst.stat().st_size:,} B)")

        # 3. Install 17.0.2 libMsEffectSdk.so into my_product/lib64/
        mp_fc = tree / "config/my_product_file_contexts"
        mp_fs = tree / "config/my_product_fs_config"
        for lib, src in mp_sources.items():
            dst = tree / "my_product/lib64" / lib
            backup_and_copy(src, dst, f"my_product/lib64/{lib}")
            ensure_config_entry(mp_fc, mp_fs, f"lib64/{lib}", "u:object_r:system_file:s0")
            print(f"  [COPY] my_product/lib64/{lib} ({dst.stat().st_size:,} B)")

        # 4. Patch StarryMode.getSurfaceSize null/empty guard & strip verbose camera log prop
        ensure_starry_mode_patch(tree)
        bp_path = tree / "my_product/build.prop"
        bp_lines = bp_path.read_text(encoding="utf-8").splitlines(keepends=True)
        bp_new = [l for l in bp_lines if not l.startswith("persist.sys.camera.enable.all.log.in.pre=")]
        if len(bp_new) != len(bp_lines):
            bp_path.write_text("".join(bp_new), encoding="utf-8")
            print("  [EDIT] removed persist.sys.camera.enable.all.log.in.pre from my_product/build.prop")

    check(tree)

    # Update STATE.json
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["decisions"]["camera"] = (
        "17.0.2 OplusCamera 7.012.379 / vc60000 + 6 safe 17.0.2 libs incl. libMsEffectSdk.so (stage129)"
    )
    state["stages"].pop("129_camera_155", None)
    state["stages"]["129_camera_1702"] = (
        "done (OplusCamera 7.012.379 APK + 5 odm/lib64 libs + my_product/lib64/libMsEffectSdk.so; "
        "fixes black Meishe filters natively without KSU module; see docs/CAMERA_1702.md)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("stage129_camera_1702 applied and STATE.json updated.")


if __name__ == "__main__":
    main()
