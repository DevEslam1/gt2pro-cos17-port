#!/usr/bin/env python3
"""Stage 72 (OPT-IN) — OP16 camera as a KernelSU module with NoMount support.

Same transplant as stage71 (fastboot images), packaged as a flashable
KernelSU module instead of partition images, following the proven pattern
of the GT2ProTweaks module (`work/gt2pro_tweaks_ksu/module`, v1.45):

Module payload (partition-root dirs, injected by the NoMount metamodule
via `nm module load`, which walks exactly these partition names —
`my_*` prefixes included, see NoMount userspace `nm.h`):

  odm/apex/*.apex                    3 PYB110 camera APEXes (needs the
                                     synthesized /odm/apex virtual dir;
                                     kernel nm_generate_virtual_topology)
  odm/lib64/libApsLoader.so          REAL file (not the donor symlink:
                                     nm's walk skips symlinks whose target
                                     does not exist yet at injection time;
                                     identical bytes to the aps payload)
  odm/lib64/vendor.oplus.hardware.osense.client-V1-ndk.so
  odm/etc/camera/CameraHWConfiguration.config   (stage71: type 19->6)
  odm/etc/camera/config/camera_unit_config      (stage71: rear_tele)
  odm/etc/camera/config/oplus_camera_config     (FindX10 tags, 42e6b277)
  vendor/lib64/*-V2-ndk.so           offlinecamera/device/metadata
  my_product/app/OplusCamera/.remove           whiteout: stock app gone
  my_product/lib/.remove                       whiteout: old 32-bit JNI gone
  my_product/lib64/.replace + 2 Dolby libs     opaque: 40 old JNI gone,
                                               Dolby kept byte-identical
  my_product/product_overlay/framework/.remove whiteout: old unit-sdk gone
  my_product/product_overlay/etc/permissions/
      com.oplus.camera.unit.sdk_product.xml/.remove
                                               whiteout (dir+marker trick:
                                               nm emits a whiteout rule for
                                               the dir's vpath)

NoMount handling (mirrors GT2ProTweaks v1.45):
  * post-fs-data.sh fixes owners/modes/SELinux contexts on module files.
  * NoMount metamodule active  -> injection is done by the metamodule's
    `nm module load` (post-fs-data only sets contexts, no binds).
  * `nm` binary available but no metamodule -> direct `nm rule add`
    rules (files + whiteouts + opaque) for kernel-integrated NoMount.
  * Neither -> fallback bind-mounts for replacement files + empty-dir/
    file binds for whiteouts (best effort; APEX injection needs NoMount).

Requires stage71 first (patched CameraHW/unit_config source tree):
    python3 v2/scripts/stage71_camera_op16.py

Outputs:
  work/op16cam_module/GT2Pro_OP16Camera_KSU_v1.0.zip
  work/op16cam_module/build/   staging module tree (inspectable, ~1.2 GB)

Usage:
    python3 v2/scripts/stage72_camera_op16_module.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
REF = ROM / "work/op16cam_ref"
OP16_TREE = ROM / "work/op16cam_tree"
V2_TREE = ROM / "v2/30_tree"
OUT = ROM / "work/op16cam_module"
BUILD = OUT / "build"
ZIP_PATH = OUT / "GT2Pro_OP16Camera_KSU_v1.0.zip"

PINNED = {
    REF / "odm/apex/com.oplus.camera.app.apex":
        "b9f418afd0e1eba103ce878fe7c04eedd8e6ee835aeea9fe419a35de3e3b4fdf",
    REF / "odm/apex/com.oplus.camera.aps.apex":
        "4db54eb2742e0e9a20e02b5e3ab27c8895c51f6345c4a73abe2769a143c0136c",
    REF / "odm/apex/com.oplus.camera.aps.algo.library.apex":
        "73e5299aa05f4d64e483545e6f9cdecca7f9f010de34e1d1875107c1c8f62b11",
    REF / "odm/lib64/libApsLoader.so":
        "4db39b3c17049a23db16d698ca6959a6114a007f8985faad9904d2dd642a26c8",
    REF / "odm/lib64/vendor.oplus.hardware.osense.client-V1-ndk.so":
        "d4181c26366ceda5ec9cf4b47b6bb6fccddb3a46cc8498dfa537669472b7fcd8",
    REF / "vendor/lib64/vendor.qti.hardware.camera.offlinecamera-V2-ndk.so":
        "25d331a2f8aaeb69ef009555dcce792ef7877a8bcd02b06f93350668a08d3028",
    REF / "vendor/lib64/android.hardware.camera.device-V2-ndk.so":
        "2c45656fb3dd99ad52cb302be4e9f3876abd8a29e7cbcf939cc54359ec45f03b",
    REF / "vendor/lib64/android.hardware.camera.metadata-V2-ndk.so":
        "11b950e005946dc611d4f53e6a3fdb16ab70d5856d60acc177e2ac0fb48bd61d",
    REF / "odm/etc/camera/config/oplus_camera_config":
        "42e6b2778294115d0c70f9770c5c1f66a52932eb4ca877cc41372df784eae94a",
    V2_TREE / "my_product/lib64/libdolbyeffect_5.0.so":
        "123e7c10c5236ef7af40376af196cf2c16fb1cbb2839eeb6a9ce9588ebf481c4",
    V2_TREE / "my_product/lib64/liboplusdolbyeffect_5.0.so":
        "d1ec6789334924ef4630ffeb74a82d2c43c6da574d7cce8405ce0bef921629f3",
}

# module-relative payload files (regular injection rules)
FILE_PAYLOAD = [
    "odm/apex/com.oplus.camera.app.apex",
    "odm/apex/com.oplus.camera.aps.apex",
    "odm/apex/com.oplus.camera.aps.algo.library.apex",
    "odm/lib64/libApsLoader.so",
    "odm/lib64/vendor.oplus.hardware.osense.client-V1-ndk.so",
    "odm/etc/camera/CameraHWConfiguration.config",
    "odm/etc/camera/config/camera_unit_config",
    "odm/etc/camera/config/oplus_camera_config",
    "vendor/lib64/vendor.qti.hardware.camera.offlinecamera-V2-ndk.so",
    "vendor/lib64/android.hardware.camera.device-V2-ndk.so",
    "vendor/lib64/android.hardware.camera.metadata-V2-ndk.so",
    "my_product/lib64/libdolbyeffect_5.0.so",
    "my_product/lib64/liboplusdolbyeffect_5.0.so",
]
# virtual paths hidden by whiteout (dir contains a .remove marker)
WHITEOUT_DIRS = [
    "my_product/app/OplusCamera",
    "my_product/lib",
    "my_product/product_overlay/framework",
    "my_product/product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml",
]
# virtual dirs replaced opaquely (dir contains a .replace marker)
OPAQUE_DIRS = ["my_product/lib64"]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_pins() -> None:
    for path, want in PINNED.items():
        if not path.is_file():
            raise SystemExit(f"staged file missing: {path}")
        got = sha256_file(path)
        if got != want:
            raise SystemExit(f"hash mismatch {path.name}: {got} != {want}")
    print(f"  [OK] {len(PINNED)} staged files hash-pinned")


def check_stage71_sources() -> tuple[Path, Path]:
    hw = OP16_TREE / "odm/etc/camera/CameraHWConfiguration.config"
    uc = OP16_TREE / "odm/etc/camera/config/camera_unit_config"
    if not hw.is_file() or not uc.is_file():
        raise SystemExit("stage71 tree missing — run: python3 v2/scripts/stage71_camera_op16.py")
    txt = hw.read_text(encoding="utf-8")
    assert "Mode[3]      =    3;        6" in txt, "CameraHW type6 patch missing in stage71 tree"
    assert "[OemSupportedCustomImageSizes3]" in txt, "CustomImageSizes3 missing in stage71 tree"
    data = json.loads(uc.read_text(encoding="utf-8"))
    assert "rear_tele" in data["mode_type_list"], "rear_tele missing in stage71 camera_unit_config"
    print("  [OK] stage71 patched CameraHW + camera_unit_config verified")
    return hw, uc


def put(dst_rel: str, src: Path, mode: int = 0o644) -> None:
    dst = BUILD / dst_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    os.chmod(dst, mode)


def marker(dst_rel: str, name: str) -> None:
    d = BUILD / dst_rel
    d.mkdir(parents=True, exist_ok=True)
    (d / name).touch()
    os.chmod(d / name, 0o644)


def build_stage() -> None:
    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)
    hw, uc = check_stage71_sources()

    for name in ("com.oplus.camera.app.apex", "com.oplus.camera.aps.apex",
                 "com.oplus.camera.aps.algo.library.apex"):
        put(f"odm/apex/{name}", REF / "odm/apex" / name)
    put("odm/lib64/libApsLoader.so", REF / "odm/lib64/libApsLoader.so")
    put("odm/lib64/vendor.oplus.hardware.osense.client-V1-ndk.so",
        REF / "odm/lib64/vendor.oplus.hardware.osense.client-V1-ndk.so")
    put("odm/etc/camera/CameraHWConfiguration.config", hw)
    put("odm/etc/camera/config/camera_unit_config", uc)
    put("odm/etc/camera/config/oplus_camera_config",
        REF / "odm/etc/camera/config/oplus_camera_config")
    for name in ("vendor.qti.hardware.camera.offlinecamera-V2-ndk.so",
                 "android.hardware.camera.device-V2-ndk.so",
                 "android.hardware.camera.metadata-V2-ndk.so"):
        put(f"vendor/lib64/{name}", REF / "vendor/lib64" / name)
    put("my_product/lib64/libdolbyeffect_5.0.so",
        V2_TREE / "my_product/lib64/libdolbyeffect_5.0.so")
    put("my_product/lib64/liboplusdolbyeffect_5.0.so",
        V2_TREE / "my_product/lib64/liboplusdolbyeffect_5.0.so")

    # whiteouts: dir + empty .remove marker (nm emits NM_FLAG_WHITEOUT
    # for the dir's virtual path and does not descend)
    for d in WHITEOUT_DIRS:
        marker(d, ".remove")
    # opaque: hides every stock file except the injected Dolby libs
    marker("my_product/lib64", ".replace")

    (BUILD / "module.prop").write_text(MODULE_PROP, encoding="utf-8")
    (BUILD / "customize.sh").write_text(CUSTOMIZE_SH, encoding="utf-8")
    os.chmod(BUILD / "customize.sh", 0o755)
    (BUILD / "post-fs-data.sh").write_text(post_fs_data_sh(), encoding="utf-8")
    os.chmod(BUILD / "post-fs-data.sh", 0o755)
    (BUILD / "service.sh").write_text(SERVICE_SH, encoding="utf-8")
    os.chmod(BUILD / "service.sh", 0o755)
    (BUILD / "uninstall.sh").write_text(UNINSTALL_SH, encoding="utf-8")
    os.chmod(BUILD / "uninstall.sh", 0o755)
    (BUILD / "INSTRUCTIONS.txt").write_text(INSTRUCTIONS, encoding="utf-8")
    print(f"  [OK] module staging tree built at {BUILD}")


def simulate_nm_walk() -> list[tuple[str, str]]:
    """Replicates nm.h nm_directory_rule/walk: returns (vpath, kind)."""
    rules: list[tuple[str, str]] = []

    def walk(rel: Path) -> None:
        full = BUILD / rel
        if full.is_dir():
            entries = [e.name for e in full.iterdir()]
            if ".remove" in entries:
                rules.append(("/" + rel.as_posix(), "whiteout"))
                return
            has_replace = ".replace" in entries
            has_content = any(e not in (".replace", ".remove") for e in entries)
            if has_replace and not has_content:
                rules.append(("/" + rel.as_posix(), "whiteout"))
                return
            if has_replace:
                rules.append(("/" + rel.as_posix(), "opaque"))
            for e in sorted(full.iterdir(), key=lambda p: p.name):
                if e.name in (".replace", ".remove"):
                    continue
                walk(rel / e.name)
        elif full.is_file():
            rules.append(("/" + rel.as_posix(), "file"))

    for part in ("odm", "vendor", "my_product"):
        if (BUILD / part).is_dir():
            walk(Path(part))
    kinds = {(p, k) for p, k in rules}
    for rel in FILE_PAYLOAD:
        assert ("/" + rel, "file") in kinds, f"missing file rule: {rel}"
    for rel in WHITEOUT_DIRS:
        assert ("/" + rel, "whiteout") in kinds, f"missing whiteout rule: {rel}"
    for rel in OPAQUE_DIRS:
        assert ("/" + rel, "opaque") in kinds, f"missing opaque rule: {rel}"
    print(f"  [OK] simulated nm module-load walk: {len(rules)} rules "
          f"({sum(1 for _, k in rules if k == 'file')} files, "
          f"{sum(1 for _, k in rules if k == 'whiteout')} whiteouts, "
          f"{sum(1 for _, k in rules if k == 'opaque')} opaque)")
    return rules


def zip_module() -> None:
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    exec_names = {"customize.sh", "post-fs-data.sh", "service.sh", "uninstall.sh"}
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_STORED,
                         allowZip64=True) as zf:
        for path in sorted(BUILD.rglob("*"), key=lambda p: p.as_posix()):
            arc = path.relative_to(BUILD).as_posix()
            if path.is_dir():
                zi = zipfile.ZipInfo(arc + "/")
                zi.external_attr = (0o40755 << 16) | 0x10
                zf.writestr(zi, "")
            else:
                zi = zipfile.ZipInfo(arc)
                mode = 0o100755 if path.name in exec_names else 0o100644
                zi.external_attr = mode << 16
                zf.write(path, arc, compress_type=zipfile.ZIP_STORED)
    print(f"  [ZIP] {ZIP_PATH.name} {ZIP_PATH.stat().st_size:,} B "
          f"SHA256={sha256_file(ZIP_PATH)[:16]}...")


def verify_zip() -> None:
    with zipfile.ZipFile(ZIP_PATH) as zf:
        bad = zf.testzip()
        assert bad is None, f"corrupt zip member: {bad}"
        names = set(zf.namelist())
        for need in ("module.prop", "customize.sh", "post-fs-data.sh",
                     "service.sh", "uninstall.sh", "INSTRUCTIONS.txt",
                     "odm/apex/com.oplus.camera.app.apex",
                     "odm/apex/com.oplus.camera.aps.apex",
                     "odm/apex/com.oplus.camera.aps.algo.library.apex",
                     "odm/lib64/libApsLoader.so",
                     "odm/etc/camera/CameraHWConfiguration.config",
                     "vendor/lib64/vendor.qti.hardware.camera.offlinecamera-V2-ndk.so",
                     "my_product/app/OplusCamera/.remove",
                     "my_product/lib/.remove",
                     "my_product/lib64/.replace",
                     "my_product/product_overlay/framework/.remove",
                     "my_product/product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml/.remove"):
            assert need in names, f"missing zip entry: {need}"
        for src, want in PINNED.items():
            if src.parent.name == "apex" or src.name == "libApsLoader.so":
                arc = ("odm/apex/" if src.parent.name == "apex" else "odm/lib64/") + src.name
                h = hashlib.sha256(zf.read(arc)).hexdigest()
                assert h == want, f"zip entry hash mismatch: {arc}"
    sums = (f"{sha256_file(ZIP_PATH)}  {ZIP_PATH.name}\n")
    (OUT / "SHA256SUMS.txt").write_text(sums, encoding="utf-8")
    print("  [OK] zip verified (testzip, entries, APEX/libApsLoader hashes)")


MODULE_PROP = """id=gt2pro_op16_camera
name=GT2 Pro OP16 Camera (PYB110 7.012.185) + NoMount
version=v1.0
versionCode=100
author=Dev_Eslam
description=OnePlus 16 camera APEX stack injected via NoMount VFS (whiteouts hide the GT2 stock camera; HAL cam3 reclassified rear_tele type 6). Requires the NoMount metamodule (or nm kernel support). Disable/remove this module and reboot to restore the stock camera — partitions are never modified. See INSTRUCTIONS.txt.
"""

CUSTOMIZE_SH = r"""#!/system/bin/sh
ui_print "**************************************************"
ui_print "  GT2 Pro OP16 Camera v1.0 (KernelSU + NoMount)"
ui_print "  OnePlus 16 (PYB110) OplusCamera 7.012.185 APEX"
ui_print "  Stock GT2 camera is hidden by VFS whiteouts while"
ui_print "  this module is enabled. Partitions untouched."
ui_print "**************************************************"

STATE_DIR="/data/adb/gt2pro_op16cam"
mkdir -p "$STATE_DIR" 2>/dev/null || true
chmod 0755 "$STATE_DIR" 2>/dev/null || true

set_perm "$MODPATH/module.prop" 0 0 0644
set_perm "$MODPATH/customize.sh" 0 0 0755
set_perm "$MODPATH/post-fs-data.sh" 0 0 0755
set_perm "$MODPATH/service.sh" 0 0 0755
set_perm "$MODPATH/uninstall.sh" 0 0 0755
for part in odm vendor my_product; do
    if [ -d "$MODPATH/$part" ]; then
        set_perm_recursive "$MODPATH/$part" 0 0 0755 0644
    fi
done

sh "$MODPATH/post-fs-data.sh" >/dev/null 2>&1 || true

if [ -L /data/adb/metamodule ] && [ -d /data/adb/modules/nomount ] \
    && [ ! -f /data/adb/modules/nomount/disable ] \
    && [ ! -f /data/adb/modules/nomount/remove ] \
    && { [ -x /data/adb/metamodule/metamount.sh ] || command -v nm >/dev/null 2>&1; }; then
    ui_print "- NoMount metamodule detected: VFS injection active"
elif command -v nm >/dev/null 2>&1; then
    ui_print "- nm/NoMount kernel support detected: direct rules will be added"
else
    ui_print "! WARNING: NoMount not detected. This module needs the"
    ui_print "  NoMount metamodule (or a NoMount-patched kernel)."
    ui_print "  Without it only fallback bind-mounts apply and the"
    ui_print "  APEX camera will NOT activate. Reboot + check log:"
    ui_print "  /data/adb/gt2pro_op16cam/post-fs-data.log"
fi

ui_print "--------------------------------------------------"
ui_print " Reboot required. First boot clears the old camera"
ui_print " data once (photos are kept). Verify afterwards:"
ui_print "   pm path com.oplus.camera"
ui_print "   -> /apex/com.oplus.camera.app@*/app/OplusCamera"
ui_print " Disable/remove module + reboot = stock camera back."
ui_print "--------------------------------------------------"
"""

SERVICE_SH = r"""#!/system/bin/sh
# Late-start: verify APEX activation, log status, one-time camera data clear.
export PATH="/data/adb/ksu/bin:/data/adb/ap/bin:$PATH"
STATE_DIR="/data/adb/gt2pro_op16cam"
MODDIR="${0%/*}"
mkdir -p "$STATE_DIR" 2>/dev/null || true
LOG="$STATE_DIR/service.log"

i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ "$i" -lt 60 ]; do
    i=$((i + 1)); sleep 2
done

{
    echo "===== GT2Pro OP16 Camera service $(date) ====="
    echo "-- pm path --"; pm path com.oplus.camera 2>&1
    echo "-- version --"
    dumpsys package com.oplus.camera 2>/dev/null | grep -E 'versionCode|versionName|codePath' | head -n 5
    echo "-- apex mounts --"; ls -ld /apex/com.oplus.camera* 2>&1
    echo "-- HAL camera types --"
    dumpsys media.camera 2>/dev/null | grep -i -A2 'supported.cameraid.type' | head -n 20
    echo "-- nomount rules (if nm present) --"
    if command -v nm >/dev/null 2>&1; then nm rule list 2>&1 | grep -i -E 'camera|OplusCamera|oplus_camera|CameraHW' | head -n 40; fi
} >> "$LOG" 2>&1

# One-time: drop the old (5.020) camera app data so the new app does not
# trip over stale preferences. Photos/files in DCIM are untouched.
if [ ! -f "$STATE_DIR/camera-data-cleared" ]; then
    if pm path com.oplus.camera 2>/dev/null | grep -q '/apex/com.oplus.camera.app'; then
        pm clear com.oplus.camera >/dev/null 2>&1 || true
        touch "$STATE_DIR/camera-data-cleared"
        echo "$(date) cleared com.oplus.camera data (one-time)" >> "$LOG"
    fi
fi
exit 0
"""

UNINSTALL_SH = r"""#!/system/bin/sh
# Ran by KernelSU when the module is removed. Partitions were never
# modified, so a reboot after removal fully restores the stock camera.
rm -rf /data/adb/gt2pro_op16cam
exit 0
"""

INSTRUCTIONS = """GT2 Pro OP16 Camera (KernelSU module, NoMount) — v1.0
=====================================================
What this module does
--------------------
Injects the OnePlus 16 (PYB110, ColorOS 17.0.1.201) camera stack into the
GT 2 Pro (RMX3301) port WITHOUT modifying any partition image:

  * 3 donor APEXes in /odm/apex (camera.app 7.012.185, camera.aps,
    camera.aps.algo.library — the namespace providers).
  * /odm/lib64/libApsLoader.so + osense V1 client, 3 PYB110 V2 vendor libs.
  * CameraHWConfiguration with physical camera 3 reclassified
    rear_microscope (19) -> rear_tele (6), plus CustomImageSizes3.
  * camera_unit_config with a rear_tele unit; oplus_camera_config with
    FindX10/COS17 master-filter + AI-video tags.
  * VFS whiteouts hide the stock GT2 camera app, its 40 JNI libs (the
    2 Dolby libs are kept via an opaque lib64), 32-bit libs, unit-sdk
    jars and the unit-sdk permissions XML.

Requirements
------------
* KernelSU / SukiSU (this ROM ships WildCustom + SukiSU-Nova).
* The NoMount metamodule installed and enabled (primary path), or a
  NoMount-patched kernel exposing the `nm` userspace tool.
  Install the NoMount metamodule FIRST, then this module, then reboot.
* ~1.3 GB free on /data (module payload). Reboot after install.

Install / uninstall
-------------------
1. Flash this zip in KernelSU Manager (or SukiSU app).
2. Reboot.
3. Verify:  pm path com.oplus.camera
   -> /apex/com.oplus.camera.app@<ver>/app/OplusCamera
   Log: /data/adb/gt2pro_op16cam/service.log and post-fs-data.log
4. Uninstall: remove/disable the module in the manager and reboot.
   The stock camera returns automatically (images untouched).

Notes
-----
* Microscope mode disappears (camera 3 is now the tele unit);
  tele zoom drives the microscope sensor.
* First boot clears the old camera app data once (photos kept).
* If the viewfinder is black, run the ROM-side collector from the
  stage71 package (collect_diag.sh) and check for
  PREVIEW_CONFIG_FAILED / CF_DECISION in the logs.
"""


def post_fs_data_sh() -> str:
    joiner = " \\\n        "
    files = joiner.join(FILE_PAYLOAD)
    bind_files = joiner.join(
        r for r in FILE_PAYLOAD
        if not r.startswith("odm/apex/") and r != "my_product/lib64/libdolbyeffect_5.0.so"
        and r != "my_product/lib64/liboplusdolbyeffect_5.0.so")
    whiteouts = joiner.join(WHITEOUT_DIRS)
    tmpl = r"""#!/system/bin/sh
# GT2Pro OP16 Camera — post-fs-data (NoMount-first, mirrors GT2ProTweaks v1.45)
export PATH="/data/adb/ksu/bin:/data/adb/ap/bin:$PATH"
umask 022
case "$0" in
    */*) MODDIR="${0%/*}" ;;
    *)   MODDIR="." ;;
esac

STATE_DIR="/data/adb/gt2pro_op16cam"
LOG="$STATE_DIR/post-fs-data.log"
mkdir -p "$STATE_DIR" 2>/dev/null || true
chmod 0755 "$STATE_DIR" 2>/dev/null || true
echo "===== post-fs-data $(date) MODDIR=$MODDIR =====" >> "$LOG"

is_nomount_active() {
    [ -L /data/adb/metamodule ] || return 1
    meta_tgt=$(readlink /data/adb/metamodule 2>/dev/null)
    meta_real=$(readlink -f /data/adb/metamodule 2>/dev/null)
    meta_base="${meta_tgt%/}"
    case "$meta_real:${meta_base##*/}" in
        /data/adb/modules/nomount:*|*:nomount) ;;
        *) return 1 ;;
    esac
    [ -d /data/adb/modules/nomount ] || return 1
    [ ! -f /data/adb/modules/nomount/disable ] || return 1
    [ ! -f /data/adb/modules/nomount/remove ] || return 1
    if [ -x /data/adb/metamodule/metamount.sh ] || command -v nm >/dev/null 2>&1; then
        return 0
    fi
    return 1
}

find_nm() {
    if command -v nm >/dev/null 2>&1; then command -v nm; return 0; fi
    for c in /data/adb/modules/nomount/bin/nm /data/adb/metamodule/bin/nm /data/adb/ksu/bin/nm; do
        if [ -x "$c" ]; then echo "$c"; return 0; fi
    done
    return 1
}

fix_dir_tree() {
    d="$1"; ctx="$2"
    [ -d "$d" ] || return 0
    chown 0:0 "$d" >/dev/null 2>&1 || true
    chmod 0755 "$d" >/dev/null 2>&1 || true
    chcon "$ctx" "$d" >/dev/null 2>&1 || true
    for child in "$d"/*; do
        [ ! -L "$child" ] && [ -d "$child" ] && fix_dir_tree "$child" "$ctx"
    done
}

set_vfs_file_context() {
    rel="$1"; owner="$2"; mode="$3"; fallback_ctx="$4"
    f="$MODDIR/$rel"; ref="/$rel"
    [ -f "$f" ] || return 0
    chown "$owner" "$f" >/dev/null 2>&1 || true
    chmod "$mode" "$f" >/dev/null 2>&1 || true
    if [ -e "$ref" ]; then
        chcon --reference="$ref" "$f" >/dev/null 2>&1 || chcon "$fallback_ctx" "$f" >/dev/null 2>&1 || true
    else
        chcon "$fallback_ctx" "$f" >/dev/null 2>&1 || true
    fi
}

ensure_overlay_contexts() {
    fix_dir_tree "$MODDIR/odm" "u:object_r:vendor_configs_file:s0"
    fix_dir_tree "$MODDIR/odm/apex" "u:object_r:vendor_apex_file:s0"
    fix_dir_tree "$MODDIR/vendor" "u:object_r:vendor_configs_file:s0"
    fix_dir_tree "$MODDIR/my_product" "u:object_r:system_file:s0"
    for f in odm/apex/com.oplus.camera.app.apex odm/apex/com.oplus.camera.aps.apex odm/apex/com.oplus.camera.aps.algo.library.apex; do
        set_vfs_file_context "$f" "0:0" "0644" "u:object_r:vendor_apex_file:s0"
    done
    set_vfs_file_context "odm/lib64/libApsLoader.so" "0:0" "0644" "u:object_r:vendor_file:s0"
    set_vfs_file_context "odm/lib64/vendor.oplus.hardware.osense.client-V1-ndk.so" "0:0" "0644" "u:object_r:vendor_file:s0"
    set_vfs_file_context "odm/etc/camera/CameraHWConfiguration.config" "0:0" "0644" "u:object_r:vendor_configs_file:s0"
    set_vfs_file_context "odm/etc/camera/config/camera_unit_config" "0:0" "0644" "u:object_r:vendor_configs_file:s0"
    set_vfs_file_context "odm/etc/camera/config/oplus_camera_config" "0:0" "0644" "u:object_r:vendor_configs_file:s0"
    set_vfs_file_context "vendor/lib64/vendor.qti.hardware.camera.offlinecamera-V2-ndk.so" "0:0" "0644" "u:object_r:vendor_file:s0"
    set_vfs_file_context "vendor/lib64/android.hardware.camera.device-V2-ndk.so" "0:0" "0644" "u:object_r:vendor_file:s0"
    set_vfs_file_context "vendor/lib64/android.hardware.camera.metadata-V2-ndk.so" "0:0" "0644" "u:object_r:vendor_file:s0"
    set_vfs_file_context "my_product/lib64/libdolbyeffect_5.0.so" "0:0" "0644" "u:object_r:system_file:s0"
    set_vfs_file_context "my_product/lib64/liboplusdolbyeffect_5.0.so" "0:0" "0644" "u:object_r:system_file:s0"
}

# Direct NoMount rules (kernel-integrated NoMount, no metamodule).
nm_direct_rules() {
    NM_BIN="$(find_nm)" || { echo "nm binary not found, direct rules skipped" >> "$LOG"; return 1; }
    echo "nm_direct_rules via $NM_BIN" >> "$LOG"
    for rel in __FILE_LIST__; do
        [ -f "$MODDIR/$rel" ] || continue
        "$NM_BIN" rule add "/$rel" "$MODDIR/$rel" >> "$LOG" 2>&1 || true
    done
    for rel in __WHITEOUT_LIST__; do
        "$NM_BIN" rule add --whiteout "/$rel" >> "$LOG" 2>&1 || true
    done
    "$NM_BIN" rule add --opaque /my_product/lib64 "$MODDIR/my_product/lib64" >> "$LOG" 2>&1 || true
    return 0
}

# Fallback (no NoMount at all): staged bind-mounts. Best effort only —
# new files (APEXes) cannot be created on read-only erofs this way.
bind_one_file() {
    rel="$1"; src="$MODDIR/$rel"; dst="$STATE_DIR/overlays/$rel"
    [ -f "$src" ] || return 0
    for t in "/$rel"; do
        [ -f "$t" ] || { echo "bind skip (no live target): $t" >> "$LOG"; continue; }
        mkdir -p "${dst%/*}" >/dev/null 2>&1 || true
        cp -f "$src" "$dst" >/dev/null 2>&1 || continue
        chown --reference="$t" "$dst" >/dev/null 2>&1 || chown 0:0 "$dst" >/dev/null 2>&1 || true
        chmod --reference="$t" "$dst" >/dev/null 2>&1 || chmod 0644 "$dst" >/dev/null 2>&1 || true
        chcon --reference="$t" "$dst" >/dev/null 2>&1 || true
        if grep -qF " $t " /proc/mounts 2>/dev/null; then continue; fi
        mount --bind "$dst" "$t" >/dev/null 2>&1 && echo "bind ok: $t" >> "$LOG" || echo "bind FAILED: $t" >> "$LOG"
    done
}

bind_empty_dir_over() {
    t="$1"; empty="$STATE_DIR/empty_dir"
    [ -d "$t" ] || { echo "bind-dir skip (missing): $t" >> "$LOG"; return 0; }
    mkdir -p "$empty" >/dev/null 2>&1 || return 0
    if grep -qF " $t " /proc/mounts 2>/dev/null; then return 0; fi
    mount --bind "$empty" "$t" >/dev/null 2>&1 && echo "bind empty-dir ok: $t" >> "$LOG" || echo "bind empty-dir FAILED: $t" >> "$LOG"
}

stage_and_bind_fallback() {
    echo "WARNING fallback bind mode: NoMount unavailable, APEX will likely not activate" >> "$LOG"
    for rel in __BIND_FILE_LIST__; do
        bind_one_file "$rel"
    done
    # opaque lib64 fallback: staged dir with only the Dolby libs
    staged_lib64="$STATE_DIR/overlays/my_product/lib64"
    mkdir -p "$staged_lib64" >/dev/null 2>&1 || true
    cp -f "$MODDIR/my_product/lib64/libdolbyeffect_5.0.so" "$staged_lib64/" >/dev/null 2>&1 || true
    cp -f "$MODDIR/my_product/lib64/liboplusdolbyeffect_5.0.so" "$staged_lib64/" >/dev/null 2>&1 || true
    if [ -d /my_product/lib64 ] && ! grep -qF " /my_product/lib64 " /proc/mounts 2>/dev/null; then
        mount --bind "$staged_lib64" /my_product/lib64 >/dev/null 2>&1 && echo "bind opaque lib64 ok" >> "$LOG" || echo "bind opaque lib64 FAILED" >> "$LOG"
    fi
    for rel in __WHITEOUT_LIST__; do
        bind_empty_dir_over "/$rel"
    done
    # single XML file whiteout via staged empty file
    xml_t="/my_product/product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml"
    if [ -f "$xml_t" ] && ! grep -qF " $xml_t " /proc/mounts 2>/dev/null; then
        mkdir -p "$STATE_DIR/overlays/my_product/product_overlay/etc/permissions" >/dev/null 2>&1 || true
        : > "$STATE_DIR/overlays/my_product/product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml"
        mount --bind "$STATE_DIR/overlays/my_product/product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml" "$xml_t" >/dev/null 2>&1 && echo "bind empty xml ok" >> "$LOG" || echo "bind empty xml FAILED" >> "$LOG"
    fi
}

ensure_overlay_contexts
if is_nomount_active; then
    echo "NoMount metamodule active: VFS injection via metamount (nm module load); binds skipped" >> "$LOG"
elif find_nm >/dev/null 2>&1; then
    echo "NoMount kernel + nm tool, no metamodule: adding direct rules" >> "$LOG"
    nm_direct_rules || stage_and_bind_fallback
else
    echo "NoMount unavailable: fallback bind mode" >> "$LOG"
    stage_and_bind_fallback
fi
exit 0
"""
    out = (tmpl
           .replace("__FILE_LIST__", files)
           .replace("__BIND_FILE_LIST__", bind_files)
           .replace("__WHITEOUT_LIST__", whiteouts))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify the built module zip (pins, entries, hashes, walk sim)")
    args = ap.parse_args()

    print("== stage72_camera_op16_module ==")
    check_pins()
    if args.check:
        assert ZIP_PATH.is_file(), f"module zip missing: {ZIP_PATH} (run without --check first)"
        # re-run walk sim on the staging tree if present
        if (BUILD / "module.prop").is_file():
            simulate_nm_walk()
        verify_zip()
        print(f"  [OK] {ZIP_PATH.name} {ZIP_PATH.stat().st_size:,} B")
        print("(check mode: all assertions passed)")
        return

    print("[1/3] building module staging tree (work/op16cam_module/build)")
    build_stage()
    print("[2/3] simulating NoMount `nm module load` walk")
    simulate_nm_walk()
    print("[3/3] packing stored zip + verifying")
    OUT.mkdir(parents=True, exist_ok=True)
    zip_module()
    verify_zip()
    print("\nDone. Flash in KernelSU/SukiSU Manager, then reboot:")
    print(f"  {ZIP_PATH}")
    print("Verify after boot:  adb shell pm path com.oplus.camera")
    print("  expect /apex/com.oplus.camera.app@*/app/OplusCamera")
    print("Rollback: disable/remove the module in the manager, reboot")
    print("  (stock camera returns; no partition was modified).")


if __name__ == "__main__":
    main()

