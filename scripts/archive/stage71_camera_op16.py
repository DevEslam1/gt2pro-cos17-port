#!/usr/bin/env python3
"""Stage 71 (OPT-IN, does not touch v2/30_tree) — OnePlus 16 camera on GT2 Pro.

Builds a fastbootd update package (my_product + odm + vendor) that replaces
the GT2-stock OplusCamera 5.020.849 shipped by stage70 with the donor
OnePlus 16 (PYB110, `op16 ota.zip`) camera stack, **plus the HAL
reclassification that made the earlier transplant (§14 V3) fail**:

Why V3 failed (on-device proven, CHANGELOG §14): the new app's SAT session
requires a `rear_tele` camera. GT2 HAL published physical camera 3 as
type 19 = `rear_microscope`, so `getCustomRawMaxSize("rear_tele")` returned
null -> `PREVIEW_CONFIG_FAILED (10002)` -> black viewfinder, then
`CF_DECISION_RESULT_IS_NULL` on capture. PYB110 has a real tele sensor
(`CameraTypeList = 0;1;2;6`, `pokemontele = 6`); GT2 Pro has none — its
3rd rear sensor (gc02m1, id 3) is a microscope that GT2's own HAL already
treats as the SAT tele slave (`[OemCamSensorSettingMap] Mode[2] COMMON SAT
TELE sensor_mask 0x0008`, `TeleCameraId = 3`).

The fix is config-only and reversible:
  * `odm/etc/camera/CameraHWConfiguration.config` `[OemCameraTypeMap]`:
    `Mode[3] = 3; 19` -> `3; 6`. GT2 `libextensionlayer.so` reads exactly
    this table ("Start using cameratype config by
    CameraHWConfiguration") and publishes it as the
    `com.oplus.supported.cameraid.type` vendor tag the new unit SDK maps
    6 -> rear_tele / 19 -> rear_microscope. `MicCameraID = 3` is kept, so
    HAL microscope torch/routing stays intact; the microscope *mode* in
    the app will disappear (accepted tradeoff — main/SAT photo+video is
    the goal, and the "tele" zoom now drives the microscope sensor).
  * `odm/etc/camera/config/camera_unit_config`: add the OP16 `rear_tele`
    entry to `mode_type_list` (GT2 modes only), mirroring OP16's aps
    `camera_unit_config`.

Transplant (all hash-pinned, donor PYB110 17.0.1.201, same as §14 V3 which
was proven to activate the app and open preview):
  * my_product: drop app/OplusCamera, the 40 camera JNI libs in lib64
    (keep the 2 Dolby libs), both 32-bit libAPSClient libs,
    product_overlay/framework unit-sdk jars+oat and
    `com.oplus.camera.unit.sdk_product.xml` (APEX carries its own).
    Keep `oplus_camera_default_grant_permissions_list.xml`.
  * odm/apex: com.oplus.camera.app.apex (7.012.185),
    com.oplus.camera.aps.apex, com.oplus.camera.aps.algo.library.apex
    (the last two are the namespace providers for libstdc++/libApsLoader/
    libAlgoProcess/libAlgoInterface — without them the app dies with
    `UnsatisfiedLinkError ... not found in namespace com_oplus_camera_app`).
    GT2 apexd scans /odm/apex (NOT /my_product/apex, §14 live-verified).
  * odm/lib64/libApsLoader.so -> donor symlink into the aps APEX;
    vendor.oplus.hardware.osense.client-V1-ndk.so (already in v2 odm,
    hash-verified, kept).
  * vendor/lib64: offlinecamera-V2-ndk, camera.device-V2-ndk,
    camera.metadata-V2-ndk (DT_NEEDED of PYB libAlgoProcess; their own
    deps graphics.common-V7/allocator-V2/common-V1/common-V2/fmq-V1 come
    from the donor OP16 system.img that v2 ships unmodified).

GT2 HAL + odm AlgoProcess/Interface/models stay byte-untouched (PYB110
camerahalserver[.project].apex / aps.algo.model.apex are pokemon-sensor
bound and are NOT transplanted).

Outputs (v2/30_tree and the v2 zip are never modified):
  work/op16cam_tree/{my_product,odm,vendor,config}   patched copies
  work/op16cam_out/images/{my_product,odm,vendor}.img  UUID-preserving EROFS
  work/op16cam_out/{SHA256SUMS,flash_op16_camera.sh,restore_v2_camera.sh,collect_diag.sh}

Usage:
    python3 v2/scripts/stage71_camera_op16.py [--check]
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
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
sys.path.insert(0, str(ROM / "v2/scripts"))
from erofs_util import rebuild_erofs_configs  # noqa: E402

SRC_TREE = ROM / "v2/30_tree"
TREE = ROM / "work/op16cam_tree"
REF = ROM / "work/op16cam_ref"
OUT = ROM / "work/op16cam_out"
OUT_IMGS = OUT / "images"
DONOR_CFG = ROM / "work/unpacked/op16/config"
GT2_CFG = ROM / "work/unpacked/gt2/config"

MKFS = ROM / "tools/bin/mkfs.erofs"
FSCK = ROM / "tools/bin/fsck.erofs"
DUMP = ROM / "tools/bin/dump.erofs"

UUIDS = {
    "my_product": "816ad0af-373e-437c-8cf5-33b8a1c5b494",
    "odm": "747cfd94-2ecb-4f73-a515-2f4bd8c22fa5",
    "vendor": "48a6bc91-ec4d-e875-26bd-a31b14733b47",
}
SUPER_GROUP_LIMIT = 11270094848
LOGICAL_PARTS = [
    "my_bigball", "my_carrier", "my_company", "my_engineering", "my_heytap",
    "my_manifest", "my_preload", "my_product", "my_region", "my_stock",
    "odm", "odm_dlkm", "product", "system", "system_ext", "vendor",
    "vendor_dlkm",
]
DOLBY_KEEP = {"libdolbyeffect_5.0.so", "liboplusdolbyeffect_5.0.so"}

# PYB110 donor files (op16 ota.zip). Hashes cross-checked against
# CHANGELOG §14 V3 + a fresh extraction of the OP16 odm/vendor images.
PINNED = {
    REF / "odm/apex/com.oplus.camera.app.apex":
        "b9f418afd0e1eba103ce878fe7c04eedd8e6ee835aeea9fe419a35de3e3b4fdf",
    REF / "odm/apex/com.oplus.camera.aps.apex":
        "4db54eb2742e0e9a20e02b5e3ab27c8895c51f6345c4a73abe2769a143c0136c",
    REF / "odm/apex/com.oplus.camera.aps.algo.library.apex":
        "73e5299aa05f4d64e483545e6f9cdecca7f9f010de34e1d1875107c1c8f62b11",
    REF / "odm/lib64/vendor.oplus.hardware.osense.client-V1-ndk.so":
        "d4181c26366ceda5ec9cf4b47b6bb6fccddb3a46cc8498dfa537669472b7fcd8",
    REF / "vendor/lib64/vendor.qti.hardware.camera.offlinecamera-V2-ndk.so":
        "25d331a2f8aaeb69ef009555dcce792ef7877a8bcd02b06f93350668a08d3028",
    REF / "vendor/lib64/android.hardware.camera.device-V2-ndk.so":
        "2c45656fb3dd99ad52cb302be4e9f3876abd8a29e7cbcf939cc54359ec45f03b",
    REF / "vendor/lib64/android.hardware.camera.metadata-V2-ndk.so":
        "11b950e005946dc611d4f53e6a3fdb16ab70d5856d60acc177e2ac0fb48bd61d",
    # GT2 stock oplus_camera_config (245 entries) + 8 FindX10/COS17 tags
    # (master filters, AI enhancement video3, livephoto bitrate, watermark).
    # Built and round-trip-verified AES-128-ECB by the §184 patch that
    # shipped in _audit/final + work/port odm (same hash in both trees).
    REF / "odm/etc/camera/config/oplus_camera_config":
        "42e6b2778294115d0c70f9770c5c1f66a52932eb4ca877cc41372df784eae94a",
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str]) -> None:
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


def check_pins() -> None:
    for path, want in PINNED.items():
        if not path.is_file():
            raise SystemExit(f"staged donor file missing: {path}")
        got = sha256_file(path)
        if got != want:
            raise SystemExit(f"hash mismatch {path.name}: {got} != {want}")
    print(f"  [OK] {len(PINNED)} donor files hash-pinned")


def copy_tree(part: str) -> None:
    dst = TREE / part
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(SRC_TREE / part, dst, symlinks=True)
    print(f"  [COPY] {part} <- v2/30_tree/{part}")


def patch_my_product() -> None:
    mp = TREE / "my_product"
    app = mp / "app/OplusCamera"
    assert app.is_dir(), "v2 my_product app/OplusCamera missing"
    # sanity: v2 ships exactly GT2 5.020.849 here (stage70 decision)
    apk_sha = sha256_file(app / "OplusCamera.apk")
    assert apk_sha == "9193280507b65cd35b0dda690d86a9f041392ba832fe5b036900207e409f0850", \
        f"unexpected v2 camera apk {apk_sha}"
    shutil.rmtree(app)
    kept = removed = 0
    for lib in sorted((mp / "lib64").glob("*.so")):
        if lib.name in DOLBY_KEEP:
            kept += 1
            continue
        lib.unlink()
        removed += 1
    for lib in sorted((mp / "lib").glob("*.so")):
        lib.unlink()
        removed += 1
    fw = mp / "product_overlay/framework"
    if fw.is_dir():
        shutil.rmtree(fw)
    sdk_xml = mp / "product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml"
    if sdk_xml.is_file():
        sdk_xml.unlink()
    # keep the default-grant list: stage70/restore scripts require it
    grant = mp / "product_overlay/etc/permissions/oplus_camera_default_grant_permissions_list.xml"
    assert grant.is_file() and 'package="com.oplus.camera"' in grant.read_text(encoding="utf-8", errors="ignore"), \
        "camera default-grant XML missing/broken"
    print(f"  [OK] my_product: app removed, {removed} JNI libs removed, "
          f"{kept} Dolby libs kept, unit-sdk jars+xml removed")


def patch_odm() -> None:
    odm = TREE / "odm"
    apex_dir = odm / "apex"
    apex_dir.mkdir(parents=True, exist_ok=True)
    for name in ("com.oplus.camera.app.apex", "com.oplus.camera.aps.apex",
                 "com.oplus.camera.aps.algo.library.apex"):
        shutil.copy2(REF / "odm/apex" / name, apex_dir / name)
        os.chmod(apex_dir / name, 0o644)
    # donor symlink: GT2 libAPSClient-cmd-jni (in APEX lib64) dlopens it
    loader = odm / "lib64/libApsLoader.so"
    if loader.exists() or loader.is_symlink():
        loader.unlink()
    loader.symlink_to("//apex/com.oplus.camera.aps/lib64/libApsLoader.so")
    # osense V1-ndk: already in v2 odm — verify, don't overwrite
    osense = odm / "lib64/vendor.oplus.hardware.osense.client-V1-ndk.so"
    assert sha256_file(osense) == PINNED[REF / "odm/lib64/vendor.oplus.hardware.osense.client-V1-ndk.so"], \
        "v2 odm osense V1 hash mismatch"
    # GT2 HAL Algo libs stay byte-untouched
    for lib in ("libAlgoProcess.so", "libAlgoInterface.so"):
        assert (odm / "lib64" / lib).is_file(), f"{lib} missing in odm"
    # VendorTag config: FindX10-patched GT2 file (stock 245 preserved +
    # master-filter LUTs Radiance/Serenity/Emerald, AI-enhancement-video3,
    # scene hint, livephoto gyro/bitrate, frame watermark). The LUTs are
    # already in GT2 odm/etc/camera/meishe_lut/. Reverting this alone is
    # safe if AI video misbehaves (stock file = work/unpacked/gt2 copy).
    camcfg = odm / "etc/camera/config/oplus_camera_config"
    shutil.copy2(REF / "odm/etc/camera/config/oplus_camera_config", camcfg)
    os.chmod(camcfg, 0o644)
    assert sha256_file(camcfg) == PINNED[REF / "odm/etc/camera/config/oplus_camera_config"]

    # --- the actual V3 fix: publish physical cam 3 as rear_tele (type 6) ---
    hw = odm / "etc/camera/CameraHWConfiguration.config"
    txt = hw.read_text(encoding="utf-8")
    old = "Mode[3]      =    3;        19"
    assert txt.count(old) == 1, "OemCameraTypeMap Mode[3] (3;19) not found exactly once"
    txt = txt.replace(
        "[OemCameraTypeMap]",
        "[OemCameraTypeMap]\n"
        "# GT2P-OP16CAM: physical 3 reclassified 19(rear_microscope) -> 6(rear_tele)\n"
        "# so the OP16 (PYB110) camera SAT session finds a tele unit.\n"
        "# MicCameraID=3 below is unchanged (HAL mic routing); microscope\n"
        "# app mode is lost. Revert: set Mode[3] type back to 19.", 1)
    txt = txt.replace(old, "Mode[3]      =    3;        6", 1)
    # Insurance for getCustomRawMaxSize("rear_tele"): libextensionlayer
    # publishes per-logical-id custom sizes from
    # [OemSupportedCustomImageSizes<logicalId>] (loop at 0x50300, missing
    # section = silently no custom sizes). GT2 has sections 0/1/2/4 but
    # none for 3 (microscope used generic sizes). Add section 3 with
    # sizes already in GT2's generic SupportedImageSizes for this sensor.
    anchor4 = "[OemSupportedCustomImageSizes4]\n"
    assert txt.count(anchor4) == 1 and "[OemSupportedCustomImageSizes3]" not in txt
    txt = txt.replace(
        anchor4,
        "[OemSupportedCustomImageSizes3]\n"
        "# GT2P-OP16CAM: cam3 now rear_tele; microscope-safe custom sizes\n"
        "    ImageSizes[0]  = 2592;   1944    # oplus microscope (generic list)\n"
        "    ImageSizes[1]  = 1600;   1200\n"
        "\n" + anchor4, 1)
    assert "MicCameraID = 3" in txt, "MicCameraID=3 must stay"
    assert "TeleCameraId         = 3" in txt, "TeleCameraId=3 must stay"
    assert "0x0008" in txt, "SAT TELE sensor map must stay"
    hw.write_text(txt, encoding="utf-8")

    # --- unit config: give the new SDK a rear_tele unit (OP16 modes ∩ GT2) ---
    uc = odm / "etc/camera/config/camera_unit_config"
    utxt = uc.read_text(encoding="utf-8")
    anchor = '"rear_microscope":["microscope_capture_mode", "microscope_video_mode"]'
    assert utxt.count(anchor) == 1 and '"rear_tele":[' not in utxt.split(anchor)[0].split("mode_type_list")[-1], \
        "camera_unit_config anchor unexpected"
    utxt = utxt.replace(
        anchor,
        anchor + ',\n    "rear_tele":["video_mode", "photo_mode", "professional_mode", "movie_mode", "slowvideo_mode"]', 1)
    json.loads(utxt)  # must stay valid JSON
    uc.write_text(utxt, encoding="utf-8")
    print("  [OK] odm: 3 camera APEXes + libApsLoader symlink, "
          "CameraHW type 19->6, camera_unit_config rear_tele added")


def patch_vendor() -> None:
    vlib = TREE / "vendor/lib64"
    for src in sorted((REF / "vendor/lib64").glob("*.so")):
        dst = vlib / src.name
        shutil.copy2(src, dst)
        os.chmod(dst, 0o644)
        assert sha256_file(dst) == PINNED[src]
    print(f"  [OK] vendor: {len(list((REF / 'vendor/lib64').glob('*.so')))} PYB110 V2 libs added")


def repack(part: str) -> Path:
    uuid = UUIDS[part]
    cfg_dir = TREE / "config"
    n_fs, n_fc = rebuild_erofs_configs(part, TREE / part, DONOR_CFG, GT2_CFG,
                                       cfg_dir, base_cfg=SRC_TREE / "config")
    if part == "odm":
        # apexd needs vendor_apex_file on the APEXes (plat_file_contexts);
        # rebuild defaults them to vendor_file, so fix the generated config.
        fc = cfg_dir / "odm_file_contexts"
        lines = fc.read_text(encoding="utf-8").splitlines()
        fixed = []
        for line in lines:
            if line.startswith("/apex/com.oplus.camera."):
                line = re.sub(r"u:object_r:\S+", "u:object_r:vendor_apex_file:s0", line)
            fixed.append(line)
        # /apex dir itself
        if not any(l.startswith("/apex ") for l in fixed):
            fixed.append("/apex u:object_r:vendor_apex_file:s0")
        fc.write_text("\n".join(fixed) + "\n", encoding="utf-8")
    img = OUT_IMGS / f"{part}.img"
    img.parent.mkdir(parents=True, exist_ok=True)
    if img.exists():
        img.unlink()
    run([str(MKFS), "-d2", "-zlz4hc,12", "-C", "16384", "-T", "1230768000",
         "-U", uuid,
         f"--fs-config-file={cfg_dir / f'{part}_fs_config'}",
         f"--file-contexts={cfg_dir / f'{part}_file_contexts'}",
         str(img), str(TREE / part)])
    run([str(FSCK), str(img)])
    assert img_uuid(img) == uuid, f"{part} UUID mismatch"
    print(f"  [EROFS] {part:<12} {img.stat().st_size:>13,} B  "
          f"({img.stat().st_size / 1024 ** 2:8.1f} MiB)  cfg {n_fs}/{n_fc}  "
          f"SHA256={sha256_file(img)[:16]}...")
    return img


def check_budget() -> None:
    total = 0
    for part in LOGICAL_PARTS:
        src = OUT_IMGS / f"{part}.img" if part in UUIDS else ROM / "v2/40_out/images" / f"{part}.img"
        if not src.is_file():
            raise SystemExit(f"missing image for budget: {src}")
        total += (src.stat().st_size + 4095) // 4096 * 4096
    head = (SUPER_GROUP_LIMIT - total) / 1024 ** 2
    print(f"  [SUPER] {total:,} / {SUPER_GROUP_LIMIT:,} B  headroom {head:+.1f} MiB")
    assert total <= SUPER_GROUP_LIMIT, "super budget exceeded"


def verify_packed() -> None:
    # dump.erofs --cat the app APEX back out of the packed odm and hash it;
    # check CameraHW type line + no old APK in my_product + vendor libs.
    odm_img = OUT_IMGS / "odm.img"
    proc = subprocess.run([str(DUMP), "--path=/apex/com.oplus.camera.app.apex",
                           "--cat", str(odm_img)], capture_output=True)
    assert hashlib.sha256(proc.stdout).hexdigest() == PINNED[REF / "odm/apex/com.oplus.camera.app.apex"], \
        "packed camera.app.apex hash mismatch"
    proc = subprocess.run([str(DUMP), "--path=/etc/camera/CameraHWConfiguration.config",
                           "--cat", str(odm_img)], capture_output=True, text=True)
    assert "Mode[3]      =    3;        6" in proc.stdout, "packed CameraHW type6 missing"
    assert "[OemSupportedCustomImageSizes3]" in proc.stdout, "packed CameraHW custom sizes3 missing"
    proc = subprocess.run([str(DUMP), "--path=/etc/camera/config/oplus_camera_config",
                           "--cat", str(odm_img)], capture_output=True)
    assert hashlib.sha256(proc.stdout).hexdigest() == \
        PINNED[REF / "odm/etc/camera/config/oplus_camera_config"], \
        "packed oplus_camera_config (FindX10 tags) hash mismatch"
    proc = subprocess.run([str(DUMP), "--path=/app/OplusCamera/OplusCamera.apk",
                           str(OUT_IMGS / "my_product.img")], capture_output=True)
    assert proc.returncode != 0 or b"read inode failed" in (proc.stdout + proc.stderr), \
        "old OplusCamera.apk still in packed my_product!"
    for name, p in PINNED.items():
        if name.parent.name != "lib64" or "vendor" not in str(name):
            continue
        r = subprocess.run([str(DUMP), "--path=/lib64/" + name.name, str(OUT_IMGS / "vendor.img")],
                           capture_output=True)
        assert r.returncode == 0, f"{name.name} missing in packed vendor.img"
    print("  [PACKED OK] APEX hash, CameraHW type6, old-APK absence, vendor V2 libs verified")


FLASH_TMPL = r"""#!/usr/bin/env bash
# OP16 (PYB110) camera for GT2 Pro ColorOS 17 port — fastbootd update.
# Flashes ONLY my_product_a + odm_a + vendor_a (+ vbmeta flags), keeps /data.
# Built by v2/scripts/stage71_camera_op16.py from the v2 tree. Reversible:
# run restore_v2_camera.sh to go back to the stage70 GT2-stock camera.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROM="$(cd "$ROOT/../../.." && pwd)"
FB="$ROM/tools/platform-tools/fastboot"
IMG_DIR="$ROOT/images"
[ -x "$FB" ] || { echo "ERROR: fastboot not found at $FB"; exit 1; }
for p in my_product odm vendor; do
  [ -f "$IMG_DIR/$p.img" ] || { echo "ERROR: missing $IMG_DIR/$p.img"; exit 1; }
  echo "$p.img: $(stat -c%s "$IMG_DIR/$p.img") bytes  SHA256=$(sha256sum "$IMG_DIR/$p.img" | cut -d' ' -f1)"
done
DEV="$("$FB" devices | awk 'NF{print $1; exit}')"
[ -n "$DEV" ] || { echo "ERROR: no fastboot device. Put the phone in bootloader/fastbootd."; exit 1; }
echo "Device: $DEV"
PROD="$("$FB" getvar product 2>&1 | awk -F': ' '/^product:/ {print $2}' | tr -d '\r')"
case "$PROD" in
  taro|ferrarri|ferrari|RMX3301|RMX3300|RED8ACL1) echo "Verified product: $PROD" ;;
  *) echo "ERROR: unexpected product '$PROD' (expected GT2 Pro). Aborting."; exit 1 ;;
esac
IS_USERSPACE="$("$FB" getvar is-userspace 2>&1 | awk -F': ' '/^is-userspace:/ {print $2}' | tr -d '\r')"
if [ "$IS_USERSPACE" != "yes" ]; then
  echo "[1/4] Rebooting to fastbootd..."; "$FB" reboot fastboot; sleep 3
else
  echo "[1/4] Already in fastbootd."
fi
echo "[2/4] Disabling verity/verification (vbmeta_a / vbmeta_b)..."
for v in vbmeta_a vbmeta_b; do
  "$FB" --disable-verity --disable-verification flash "$v" "$ROM/v2/40_out/images/vbmeta.img" || true
done
echo "[3/4] Flashing my_product_a + odm_a + vendor_a (deleting stale -cow snapshots first)..."
for p in my_product odm vendor; do
  "$FB" delete-logical-partition "${p}_a-cow" 2>/dev/null || true
  if ! "$FB" flash "${p}_a" "$IMG_DIR/$p.img"; then
    echo "Direct flash of ${p}_a failed; recreating at the new size..."
    "$FB" delete-logical-partition "${p}_a" 2>/dev/null || true
    "$FB" create-logical-partition "${p}_a" 0
    "$FB" flash "${p}_a" "$IMG_DIR/$p.img"
  fi
done
echo "[4/4] Setting active slot A and rebooting (data is preserved)..."
"$FB" set_active a
"$FB" reboot
echo
echo "DONE. After boot verify:  adb shell pm path com.oplus.camera"
echo "Expected: /apex/com.oplus.camera.app@*/app/OplusCamera  (versionName 7.012.185)"
echo "If the camera is black/crashes, clear its data:  adb shell pm clear com.oplus.camera"
echo "Log check:  adb logcat -d | grep -E 'PREVIEW_CONFIG_FAILED|10002|CF_DECISION'"
echo "HAL check:  adb shell dumpsys media.camera | grep -A2 supported.cameraid.type"
"""

RESTORE_TMPL = r"""#!/usr/bin/env bash
# Roll back to the v2 stage70 camera (GT2-stock OplusCamera 5.020.849):
# reflashes the untouched v2/40_out images for my_product + odm + vendor.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROM="$(cd "$ROOT/../../.." && pwd)"
FB="$ROM/tools/platform-tools/fastboot"
IMG_DIR="$ROM/v2/40_out/images"
[ -x "$FB" ] || { echo "ERROR: fastboot not found at $FB"; exit 1; }
DEV="$("$FB" devices | awk 'NF{print $1; exit}')"
[ -n "$DEV" ] || { echo "ERROR: no fastboot device. Put the phone in bootloader/fastbootd."; exit 1; }
IS_USERSPACE="$("$FB" getvar is-userspace 2>&1 | awk -F': ' '/^is-userspace:/ {print $2}' | tr -d '\r')"
if [ "$IS_USERSPACE" != "yes" ]; then "$FB" reboot fastboot; sleep 3; fi
for v in vbmeta_a vbmeta_b; do
  "$FB" --disable-verity --disable-verification flash "$v" "$IMG_DIR/vbmeta.img" || true
done
for p in my_product odm vendor; do
  "$FB" delete-logical-partition "${p}_a-cow" 2>/dev/null || true
  if ! "$FB" flash "${p}_a" "$IMG_DIR/$p.img"; then
    "$FB" delete-logical-partition "${p}_a" 2>/dev/null || true
    "$FB" create-logical-partition "${p}_a" 0
    "$FB" flash "${p}_a" "$IMG_DIR/$p.img"
  fi
done
"$FB" set_active a
"$FB" reboot
echo "Restored v2 (stage70 GT2-stock camera). After boot: adb shell pm clear com.oplus.camera"
"""


DIAG_TMPL = r"""#!/usr/bin/env bash
# GT2 Pro OP16-camera diagnostics collector (run on PC, phone booted + adb).
# Usage: ./collect_diag.sh [label]   -> writes op16cam_diag_<label>_<ts>.txt
# Run once after flashing the OP16 camera AND once after restore_v2_camera.sh
# so the two runs can be diffed. No root needed; dumpsys/logcat only.
set -uo pipefail
LABEL="${1:-op16cam}"
ADB="${ADB:-adb}"
command -v "$ADB" >/dev/null 2>&1 || { echo "ERROR: adb not found (set ADB=/path/to/adb)"; exit 1; }
"$ADB" get-state >/dev/null 2>&1 || { echo "ERROR: no adb device. Connect phone (booted, USB debugging)."; exit 1; }
OUT="op16cam_diag_${LABEL}_$(date +%Y%m%d_%H%M%S).txt"
{
  echo "===== device ====="
  "$ADB" shell getprop ro.product.model; "$ADB" shell getprop ro.build.display.id
  "$ADB" shell getprop ro.oplus.image.my_region.type
  echo; echo "===== camera package ====="
  "$ADB" shell pm path com.oplus.camera
  "$ADB" shell dumpsys package com.oplus.camera | grep -E 'versionCode|versionName|codePath|seinfo'
  echo; echo "===== apex mounts ====="
  "$ADB" shell ls -ld /apex/com.oplus.camera* 2>&1
  "$ADB" shell ls /apex/com.oplus.camera.app@*/app/OplusCamera 2>&1 | head -n 5
  echo; echo "===== HAL camera types (cam3 must be 6=tele with OP16 build) ====="
  "$ADB" shell dumpsys media.camera 2>&1 | grep -i -A3 -B1 'supported.cameraid.type\|cameraid.type' | head -n 60
  echo; echo "===== physical cameras / focal lengths ====="
  "$ADB" shell dumpsys media.camera 2>&1 | grep -i -E 'Camera ID:|focal|physical.*id|lens.info.availableFocalLengths' | head -n 80
  echo; echo "===== CameraHW config as flashed ====="
  "$ADB" shell grep -A8 'OemCameraTypeMap' /odm/etc/camera/CameraHWConfiguration.config 2>&1 | head -n 20
  echo; echo "===== logcat (camera, last 4000 filtered) ====="
  "$ADB" logcat -d -t 4000 2>&1 | grep -i -E 'oplus.camera|OplusCamera|PREVIEW_CONFIG_FAILED|10002|CF_DECISION|UnsatisfiedLink|NoClassDefFound|com_oplus_camera|getCustomRawMaxSize|rear_tele|microscope' | head -n 300
  echo; echo "===== crashes (recent) ====="
  "$ADB" shell dumpsys dropbox --print system_app_crash 2>&1 | tail -n 120
} > "$OUT" 2>&1
echo "Wrote $OUT ($(stat -c%s "$OUT") bytes). Send this file back for analysis."
"""

def write_package_files() -> None:
    (OUT / "flash_op16_camera.sh").write_text(FLASH_TMPL, encoding="utf-8")
    os.chmod(OUT / "flash_op16_camera.sh", 0o755)
    (OUT / "collect_diag.sh").write_text(DIAG_TMPL, encoding="utf-8")
    os.chmod(OUT / "collect_diag.sh", 0o755)
    (OUT / "restore_v2_camera.sh").write_text(RESTORE_TMPL, encoding="utf-8")
    os.chmod(OUT / "restore_v2_camera.sh", 0o755)
    sums = []
    for part in ("my_product", "odm", "vendor"):
        p = OUT_IMGS / f"{part}.img"
        sums.append(f"{sha256_file(p)}  images/{part}.img")
    (OUT / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print("  [PKG] flash_op16_camera.sh + restore_v2_camera.sh + SHA256SUMS written")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify an already-built package (pins, packed images, budget)")
    args = ap.parse_args()

    print("== stage71_camera_op16 ==")
    check_pins()
    if args.check:
        for part in ("my_product", "odm", "vendor"):
            img = OUT_IMGS / f"{part}.img"
            assert img.is_file(), f"missing built image {img}"
            assert img_uuid(img) == UUIDS[part], f"{part} UUID mismatch"
            print(f"  [OK] {part}.img UUID {UUIDS[part]} SHA256={sha256_file(img)[:16]}...")
        check_budget()
        verify_packed()
        print("\n(check mode: all assertions passed)")
        return

    print("[1/4] copying v2 partitions -> work/op16cam_tree")
    for part in ("my_product", "odm", "vendor"):
        copy_tree(part)
    print("[2/4] applying OP16 camera transplant + HAL tele reclassification")
    patch_my_product()
    patch_odm()
    patch_vendor()
    print("[3/4] repacking EROFS (UUID-preserving)")
    OUT.mkdir(parents=True, exist_ok=True)
    for part in ("my_product", "odm", "vendor"):
        repack(part)
    check_budget()
    verify_packed()
    print("[4/4] writing flash/rollback package")
    write_package_files()
    print("\nDone. Flash with:  work/op16cam_out/flash_op16_camera.sh")
    print("Rollback with:       work/op16cam_out/restore_v2_camera.sh")
    print("On-device check after boot:")
    print("  adb shell pm path com.oplus.camera   # expect /apex/com.oplus.camera.app@*/app/OplusCamera")
    print("  adb shell dumpsys package com.oplus.camera | grep versionName   # expect 7.012.185")
    print("  adb shell dumpsys media.camera | grep -A2 supported.cameraid.type  # cam3 must be 6 now")


if __name__ == "__main__":
    main()
