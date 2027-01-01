#!/usr/bin/env python3
"""ColorOS 17 Port Builder Engine for Realme GT 2 Pro (RMX3301).

Clean, modular, reusable build engine wrapping the verified OnePlus 16 -> GT 2 Pro
porting pipeline:
  - Dynamic DEX patching for services.jar & oplus-services.jar with opcode/unit guards
  - 6-partition OS tree preparation (VNDK v32, SM8450 GPU, samsung1024 vendor/etc,
    GT2 stock ADFR 2.0 VRR, camera_155, OPPO SystemUI cert check, LE Audio BAP off,
    SELinux browser_swipeup_anim context, Call Recording, AI apps, Egypt carriers)
  - 6 preflight regression gates
  - EROFS repack + fsck + Super partition headroom verification
  - Zstd flashable ZIP assembly with MD5SUMS & testzip integrity check
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid as uuid_mod
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

CPU_THREADS = max(1, os.cpu_count() or 8)

ROM_ROOT = Path(os.environ.get("ROM_ROOT") or "/run/media/eslam/linux/rom")
TOOLS_BIN = ROM_ROOT / "tools/bin"
APKSIGNER = ROM_ROOT / "tools/android-build/build-tools/35.0.1/android-15/apksigner"
JDK17_JAVAC = ROM_ROOT / "tools/android-build/jdk17/bin/javac"
D8_BIN = ROM_ROOT / "tools/android-build/build-tools/35.0.1/android-15/d8"
ZIPALIGN_BIN = ROM_ROOT / "tools/android-build/build-tools/35.0.1/android-15/zipalign"
ANDROID_JAR_35 = ROM_ROOT / "tools/android-build/platforms/android-35/android-35/android.jar"
APKTOOL_JAR = TOOLS_BIN / "apktool_3.0.3.jar"
CAM155_DIR = ROM_ROOT / "archive/legacy/camera_155_7.006.123"
INSTALLER_DIR = ROM_ROOT / "work/out"

SUPER_GROUP_LIMIT = 11270094848

DEFAULT_STOCK_PATH = str(ROM_ROOT / "work/unpacked/gt2")
DEFAULT_DONOR_PATH = (
    str(ROM_ROOT / "inputs/donor/op16 17.0.2.zip")
    if (ROM_ROOT / "inputs/donor/op16 17.0.2.zip").is_file()
    else "/run/media/eslam/Data/op16_1702_images"
)
DEFAULT_BASE_PORT_PATH = str(ROM_ROOT / "v2")
DEFAULT_KERNEL_PATH = str(ROM_ROOT / "kernels/wild-510/out/boot_wild_custom_v3.4_hz250.img")
DEFAULT_RECOVERY_PATH = str(ROM_ROOT / "inputs/recovery/OrangeFox-R12.0_261227_A17-ColorOS-AOSP-Unofficial-ferrarri.img")
DEFAULT_COLORLAB_PATH = str(ROM_ROOT / "inputs/addons/ColorLab_v2.3.apk")
DEFAULT_PUI_INSTALLER_PATH = str(ROM_ROOT / "inputs/addons/PUIInstaller-3.8.90-magisk.zip")
DEFAULT_CAMERA_LIBS_ZIP = str(ROM_ROOT / "inputs/addons/GT2Pro_Cam1702_Libs_KSU.zip")
DEFAULT_CAMERA_APK_PATH = str(ROM_ROOT / "inputs/addons/OplusCamera_17.0.2.apk")
ODM_UUID = "747cfd94-2ecb-4f73-a515-2f4bd8c22fa5"
CAMERA_SAFE_LIBS = (
    "system/odm/lib64/libImplicitWatermark.so",
    "system/odm/lib64/libai_perception_scene_detect.so",
    "system/odm/lib64/libaisd.so",
    "system/odm/lib64/libaisd_fullfov.so",
    "system/odm/lib64/libmsnativefilter.so",
    "system/product/lib64/libMsEffectSdk.so",
    "system/my_product/lib64/libMsEffectSdk.so",
)
DEFAULT_DOWNLOADS_DIR = str(Path(__file__).resolve().parent / "downloads")
DEFAULT_GITHUB_REPOS: dict[str, str] = {
    "colorlab": "thesajidalam/coloroslab",
    "pui_installer": "sakurakingfifth-debug/PUIInstaller",
}
DEFAULT_WORK_DIR = os.environ.get("PORT_WORK_DIR") or "/run/media/eslam/Data/port_builder_work"
DEFAULT_OUTPUT_ZIP = os.environ.get("PORT_OUTPUT_ZIP") or "/run/media/eslam/Data/ColorOS17_RMX3301_GT2Pro_Port.zip"

BROKEN_VENDOR_BOOT_SHA256 = "db2e8dd2d1cf2f237639032ba68b812fb42d777cbcce82adb79aa8a2e601d2a2"

READY_PARTITIONS = (
    "odm",
    "vendor",
    "vendor_dlkm",
    "odm_dlkm",
    "dtbo",
    "vendor_boot",
    "vbmeta",
    "vbmeta_system",
    "vbmeta_vendor",
    "my_preload",
    "my_company",
)

DEFAULT_OPTIONS: dict[str, bool] = {
    "dry_run": False,
    "use_donor_camera_latest": True,
    "use_camera_155": False,
    "keep_original_systemui": True,
    "use_gt2_adfr2_vrr": True,
    "disable_le_audio_bap": True,
    "unlock_call_recording": True,
    "unlock_flag_secure": True,
    "unblock_ai_apps": True,
    "egypt_carriers": True,
    "include_colorlab": True,
    "include_pui_installer": True,
    "sf_no_unsignaled_latch": True,
    "disable_unsupported_idle_maint": True,
    "bt_audio_sharing": True,
    "enable_dual_wifi": True,
    "enable_never_screen_timeout": True,
    "runtime_kswapd_ui_aot_privacy": True,
    "enable_gallery_ai_full": True,
    "enable_app_market_sau_updates": True,
    "patch_contacts_boot_crash": False,
    "patch_oshare_and_wallpapers": True,
    "patch_cts_600ms_and_launcher": True,
    "enable_themestore_region_fix": False,
    "enable_per_app_identity_spoof": True,
    "auto_fetch_github": False,
    "vbmeta_disable_verity": False,
    "reuse_extracted_donor": True,
    "cleanup_work_after_build": False,
    "skip_zip": False,
}

GALLERY_AI_BASELINE_FEATURES: dict[str, str] = {
    "os.graphic.gallery.photoeditor.ailighting": "boolean:true",
    "os.graphic.gallery.photoeditor.eliminate_pen": "boolean:true",
    "os.graphic.gallery.photoeditor.ai_retoucher": "boolean:true",
    "os.graphic.gallery.photoeditor.auto_correction": "boolean:true",
}

GALLERY_AI_EXTRA_FEATURES: dict[str, str] = {
    "os.graphic.gallery.photoeditor.aibesttake": "int:1",
    "os.graphic.gallery.photoeditor.ai_deblur": "boolean:true",
    "os.graphic.gallery.photoeditor.ai_dereflection": "boolean:true",
    "os.graphic.gallery.photoeditor.ai_composition": "boolean:true",
    "os.graphic.gallery.photoeditor.ai_hd": "boolean:true",
    "os.graphic.gallery.photoeditor.ai_eliminate": "boolean:true",
    "os.graphic.gallery.photoeditor.local_hdr": "boolean:true",
    "os.graphic.gallery.photoeditor.olive.slow_motion": "boolean:true",
    "com.oplus.gallery3d.rm_ai_deblur_support": "boolean:true",
    "com.oplus.gallery3d.aihd_support": "boolean:true",
    "com.oplus.gallery3d.ai_eliminate_rm_support": "boolean:true",
    "os.graphic.gallery.search.andes_search": "boolean:true",
    "os.graphic.gallery.supertextv2": "boolean:true",
    "os.graphic.gallery.supertextv1.ocr": "boolean:true",
}

GALLERY_AI_FULL_FEATURES: dict[str, str] = {
    **GALLERY_AI_BASELINE_FEATURES,
    **GALLERY_AI_EXTRA_FEATURES,
}

GALLERY_AI_EXTRA_KEYS: tuple[str, ...] = tuple(
    k for k in GALLERY_AI_EXTRA_FEATURES if k != "os.graphic.gallery.photoeditor.aibesttake"
)

DEFAULT_BASE_PACK_PATH = Path(os.environ.get("GT2PRO_BASE_PACK") or "/run/media/eslam/Data/gt2pro_base_pack.tar.zst")


def _patch_vbmeta_flags_0x3(src_img: Path, dst_img: Path) -> None:
    """Copy an AVB vbmeta image and set flags (offset 120, uint32 big-endian) to 0x3 (disable verity+verification)."""
    data = bytearray(src_img.read_bytes())
    if len(data) >= 124 and data[:4] == b"AVB0":
        struct.pack_into(">I", data, 120, 3)
    dst_img.write_bytes(data)


def _ensure_base_pack_extracted(work_dir: Path, log_fn: Callable[[str, str], None]) -> Path | None:
    """Extract gt2pro_base_pack.tar.zst into work_dir/base_pack once if present."""
    if not DEFAULT_BASE_PACK_PATH.is_file():
        return None
    dest = work_dir / "base_pack"
    if (dest / "manifest.json").is_file() and (dest / "images").is_dir() and (dest / "os_overlay").is_dir():
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    log_fn("info", f"  [BASE PACK] Extracting {DEFAULT_BASE_PACK_PATH.name} -> {dest}...")
    res = subprocess.run(
        ["tar", "--use-compress-program=zstd", "-xf", str(DEFAULT_BASE_PACK_PATH), "-C", str(dest)],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        log_fn("warn", f"  [BASE PACK] Extract failed: {res.stderr[-200:]}")
        return None
    return dest

PIPELINE_STEPS: list[dict[str, str]] = [
    {"id": "validate", "title": "Validate Inputs & Disk Space"},
    {"id": "extract_donor", "title": "Extract Donor OTA / Partition Images"},
    {"id": "patch_system", "title": "Patch system.img (DEX & fs-verity)"},
    {"id": "prepare_trees", "title": "Prepare OS Partition Trees"},
    {"id": "preflight", "title": "Preflight Regression Gates"},
    {"id": "repack_erofs", "title": "Repack EROFS Images & Super Budget"},
    {"id": "package_zip", "title": "Assemble Flashable ZIP"},
]

REPACK_UUIDS: dict[str, str] = {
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
PHYSICAL_PARTS = ("boot", "vendor_boot", "dtbo", "recovery", "vbmeta", "vbmeta_system", "vbmeta_vendor")

LOGICAL_PARTS = [
    "my_bigball", "my_carrier", "my_company", "my_engineering", "my_heytap",
    "my_manifest", "my_preload", "my_product", "my_region", "my_stock",
    "odm", "odm_dlkm", "product", "system", "system_ext", "vendor",
    "vendor_dlkm",
]

DONOR_EXTRACT_PARTS = [
    "system", "system_ext", "product", "my_product", "my_stock",
    "my_manifest", "my_region", "my_carrier", "my_bigball",
    "my_engineering", "my_heytap",
]

OP16_ONLY_MY_PRODUCT_PROPS = (
    "persist.vendor.oplus.display.apollo.data_remapping",
    "persist.oplus.display.ogfr.exclusive",
    "persist.performance.rapid.refresh_rate.enable_app.off_rate",
    "persist.performance.rapid.refresh_rate.is_perf_mode",
    "persist.performance.rapid.refresh_rate.level",
    "persist.sys.block.fingerprint",
    "persist.sys.oplus.dp.hdcp.v2.support",
    "persist.sys.oplus.region",
    "persist.sys.timezone",
    "ro.com.baidu.searchbox",
    "ro.display.brightness.curve.name",
    "ro.display.brightness.dobly.enter.rate",
    "ro.display.brightness.dobly.exit.rate",
    "ro.display.brightness.new.animation",
    "ro.display.underscreen.lightsensor.screenshot.period",
    "ro.display.underscreen.lightsensor.support",
    "ro.lcd.display.screen.underlightsensor.region",
    "ro.oplus.lcd.display.screen.underlightsensor.region",
    "ro.oplus.lcd.display.screen.underlightsensor.screensize",
    "ro.oplus.fusionlight",
    "ro.oplus.key.actionbutton",
    "ro.oplus.radio.hide_nr_switch",
    "ro.product.locale",
    "ro.vendor.oplus.version",
    "vendor.display.force_tonemapping",
    # #20 audit: leaked OP16 BT/RF/SAR/LE-Audio props
    "persist.sys.bt.leacoexist",
    "ro.oplus.audio.support.a2dp_lea_delay_optimize",
    "persist.bluetooth.ble.bg_cn.ctrl.mode",
    "persist.bluetooth.support.sar",
    "persist.bluetooth.dc_sar.support",
    "persist.bluetooth.dc_sar.version",
    "persist.sys.bluetooth.rssi_offset_of_phone",
    "persist.sys.bluetooth.rssi_offset_of_ap_model",
    "persist.sys.oplus.bt.cs_key_params",
    # CAMERA_1702_FULL_GUIDE: eliminates 9k+ IPU_BaseProcessUnitSDK log spam lines
    "persist.sys.camera.enable.all.log.in.pre",
)

SPATIAL_PREFIXES = (
    "audio.spatializer.",
    "ro.audio.spatializer",
    "persist.bluetooth.spatial_audio",
)

DISABLE_LE_AUDIO_PROPS = {
    "bluetooth.profile.bap.broadcast.assist.enabled": "false",
    "bluetooth.profile.bap.broadcast.source.enabled": "false",
    "bluetooth.profile.bap.unicast.client.enabled": "false",
    "persist.sys.oplus.bt.le_audio": "false",
    "persist.sys.oplus.bt.le_audio_over_spp": "false",
    "persist.sys.oplus.bt.le_audio_white_list_enable": "false",
}


class BuildCancelled(Exception):
    """Raised when the user cancels an in-progress build."""


def _nearest_existing_dir(path: Path) -> Path:
    cur = path
    while not cur.exists() and cur != cur.parent:
        cur = cur.parent
    return cur if cur.is_dir() else cur.parent


def get_disk_info(path: str | Path) -> dict[str, Any]:
    target = _nearest_existing_dir(Path(path))
    usage = shutil.disk_usage(target)
    total_gb = round(usage.total / (1024 ** 3), 2)
    free_gb = round(usage.free / (1024 ** 3), 2)
    used_pct = round((usage.used / usage.total) * 100, 1) if usage.total else 0.0
    return {
        "path": str(target),
        "total_gb": total_gb,
        "free_gb": free_gb,
        "used_pct": used_pct,
    }


def get_host_disks() -> list[dict[str, Any]]:
    candidates = [
        ("Data", "/run/media/eslam/Data"),
        ("Linux ROM", "/run/media/eslam/linux/rom"),
        ("Root", "/"),
    ]
    disks: list[dict[str, Any]] = []
    seen_devs: set[int] = set()
    for label, path_str in candidates:
        p = Path(path_str)
        if not p.exists():
            continue
        try:
            dev = p.stat().st_dev
            if dev in seen_devs:
                continue
            seen_devs.add(dev)
            info = get_disk_info(p)
            info["label"] = label
            disks.append(info)
        except OSError:
            continue
    return disks


WORK_TEMP_TARGETS = ("tree", "donor_images", "stock_images", "patches", "out_images", "boot.img", "recovery.img")


def _path_size_bytes(p: Path) -> int:
    if p.is_file() or p.is_symlink():
        try:
            return p.lstat().st_size
        except OSError:
            return 0
    total = 0
    for root, _dirs, files in os.walk(p):
        for fn in files:
            fp = Path(root) / fn
            try:
                if not fp.is_symlink():
                    total += fp.stat().st_size
            except OSError:
                pass
    return total


def get_work_dir_usage(work_dir: str | Path) -> dict[str, Any]:
    wd = Path(work_dir)
    breakdown: dict[str, float] = {}
    total_bytes = 0
    if wd.is_dir():
        for name in WORK_TEMP_TARGETS:
            p = wd / name
            if p.exists():
                sz = _path_size_bytes(p)
                total_bytes += sz
                breakdown[name] = round(sz / (1024 ** 3), 2)
        for p in wd.glob("pb_*"):
            sz = _path_size_bytes(p)
            total_bytes += sz
            breakdown[p.name] = round(sz / (1024 ** 3), 2)
    free_gb = round(shutil.disk_usage(wd.parent if not wd.exists() else wd).free / (1024 ** 3), 2) if wd.parent.exists() else 0.0
    return {
        "ok": True,
        "work_dir": str(wd),
        "total_bytes": total_bytes,
        "total_gb": round(total_bytes / (1024 ** 3), 2),
        "breakdown_gb": breakdown,
        "free_gb": free_gb,
    }


def cleanup_work_dir(work_dir: str | Path, keep_donor_images: bool = False) -> dict[str, Any]:
    wd = Path(work_dir)
    if not wd.is_dir():
        return {"ok": True, "freed_bytes": 0, "freed_gb": 0.0, "removed": [], "free_gb": 0.0}
    removed: list[str] = []
    freed_bytes = 0
    targets = [t for t in WORK_TEMP_TARGETS if not (keep_donor_images and t == "donor_images")]
    for name in targets:
        p = wd / name
        if p.exists():
            sz = _path_size_bytes(p)
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
            freed_bytes += sz
            removed.append(name)
    for p in list(wd.glob("pb_*")):
        sz = _path_size_bytes(p)
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            p.unlink(missing_ok=True)
        freed_bytes += sz
        removed.append(p.name)
    free_gb = round(shutil.disk_usage(wd).free / (1024 ** 3), 2)
    return {
        "ok": True,
        "work_dir": str(wd),
        "freed_bytes": freed_bytes,
        "freed_gb": round(freed_bytes / (1024 ** 3), 2),
        "removed": removed,
        "free_gb": free_gb,
    }


def _version_sort_key(path: Path) -> tuple[tuple[int, ...], float, str]:
    """Natural numeric version key extracted from filename, with mtime tiebreaker."""
    nums = tuple(int(m.group(0)) for m in re.finditer(r"\d+", path.stem))
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = 0.0
    return (nums, mtime, path.name.lower())


def _find_latest_asset(
    search_dirs: tuple[Path, ...],
    include_re: str,
    exclude_re: str | None = None,
    validator: Callable[[Path], bool] | None = None,
) -> str:
    """Find the highest-versioned valid file matching include_re without falling back to wrong apps."""
    inc_pat = re.compile(include_re, re.IGNORECASE)
    exc_pat = re.compile(exclude_re, re.IGNORECASE) if exclude_re else None
    ignore_suffixes = (".idsig", ".sha256", ".md5", ".tmp", ".bak", ".orig", ".old")
    candidates: list[Path] = []
    seen_real: set[Path] = set()
    for d in search_dirs:
        if not d.is_dir():
            continue
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for p in entries:
            if not p.is_file():
                continue
            nl = p.name.lower()
            if nl.endswith(ignore_suffixes):
                continue
            if not inc_pat.search(p.name):
                continue
            if exc_pat and exc_pat.search(p.name):
                continue
            rp = p.resolve()
            if rp in seen_real:
                continue
            seen_real.add(rp)
            candidates.append(p)
    candidates.sort(key=_version_sort_key, reverse=True)
    for cand in candidates:
        try:
            if validator is None or validator(cand):
                return str(cand)
        except Exception:
            continue
    return ""


def _manifest_has_any(zf: zipfile.ZipFile, needles: tuple[str, ...]) -> bool:
    """Check binary AndroidManifest.xml for UTF-8 or UTF-16LE package/identity markers."""
    try:
        man = zf.read("AndroidManifest.xml")
    except (KeyError, zipfile.BadZipFile, OSError):
        return False
    for needle in needles:
        if needle.encode("utf-8") in man or needle.encode("utf-16-le") in man:
            return True
    return False


def resolve_latest_defaults() -> dict[str, str]:
    """Dynamically pick the latest valid version of every required input asset on disk."""
    dl_dir = Path(DEFAULT_DOWNLOADS_DIR)
    addons_dir = ROM_ROOT / "inputs/addons"

    donor = _find_latest_asset(
        (ROM_ROOT / "inputs/donor",),
        r"\.zip$",
        exclude_re=r"(stock|realme|gt2|rmx3301)",
        validator=lambda p: _inspect_donor(str(p)).get("has_payload", False),
    )
    if not donor and Path("/run/media/eslam/Data/op16_1702_images").is_dir():
        donor = "/run/media/eslam/Data/op16_1702_images"

    kernel = _find_latest_asset(
        (ROM_ROOT / "inputs/kernel", ROM_ROOT / "kernels/wild-510/out"),
        r"^boot.*\.img$",
        exclude_re=r"(vendor_boot|recovery|dtbo|ak3)",
        validator=lambda p: _validate_img_header("boot", p)[0],
    )
    if not kernel:
        kernel = _find_latest_asset(
            (ROM_ROOT / "kernels/stock-510",),
            r"^boot.*\.img$",
            exclude_re=r"(vendor_boot|recovery|dtbo|ak3)",
            validator=lambda p: _validate_img_header("boot", p)[0],
        )

    recovery = _find_latest_asset(
        (ROM_ROOT / "inputs/recovery",),
        r"(orangefox|ofox|twrp|pbrp|recovery).*\.(img|zip)$",
        exclude_re=r"(vendor_boot|boot_wild)",
        validator=lambda p: inspect_recovery(str(p))["ok"],
    )

    colorlab = _find_latest_asset(
        (addons_dir, dl_dir, ROM_ROOT),
        r"^colorlab.*\.apk$",
        validator=lambda p: inspect_colorlab(str(p))["ok"],
    )

    pui_installer = _find_latest_asset(
        (addons_dir, dl_dir),
        r"pui.*installer.*\.(zip|apk)$",
        validator=lambda p: inspect_pui_installer(str(p))["ok"],
    )

    camera_libs = _find_latest_asset(
        (addons_dir,),
        r"(cam.*lib|camera.*lib).*\.zip$",
        validator=lambda p: inspect_camera_libs(str(p))["ok"],
    )

    camera_apk = _find_latest_asset(
        (addons_dir,),
        r"^opluscamera.*\.apk$",
        validator=lambda p: inspect_camera_apk(str(p))["ok"],
    )

    stock = DEFAULT_STOCK_PATH
    if not Path(stock).is_dir():
        stock_zip = _find_latest_asset(
            (ROM_ROOT / "inputs/stock",),
            r"(stock|realme|gt2|rmx3301).*\.zip$",
        )
        stock = stock_zip or DEFAULT_STOCK_PATH

    return {
        "stock_path": stock,
        "donor_path": donor,
        "base_port_path": DEFAULT_BASE_PORT_PATH,
        "kernel_path": kernel,
        "recovery_path": recovery,
        "colorlab_path": colorlab,
        "pui_installer_path": pui_installer,
        "camera_libs_zip": camera_libs,
        "camera_apk_path": camera_apk,
    }


def get_defaults() -> dict[str, Any]:
    latest = resolve_latest_defaults()
    return {
        "stock_path": latest["stock_path"],
        "donor_path": latest["donor_path"],
        "base_port_path": latest["base_port_path"],
        "kernel_path": latest["kernel_path"],
        "recovery_path": latest["recovery_path"],
        "colorlab_path": latest["colorlab_path"],
        "pui_installer_path": latest["pui_installer_path"],
        "camera_libs_zip": latest["camera_libs_zip"],
        "camera_apk_path": latest["camera_apk_path"],
        "github_repos": dict(DEFAULT_GITHUB_REPOS),
        "work_dir": DEFAULT_WORK_DIR,
        "output_zip": DEFAULT_OUTPUT_ZIP,
        "options": dict(DEFAULT_OPTIONS),
        "disks": get_host_disks(),
        "super_limit": SUPER_GROUP_LIMIT,
    }


def _parse_kv_text(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def check_tools() -> list[dict[str, Any]]:
    tool_specs = [
        ("payload-dumper-go", TOOLS_BIN / "payload-dumper-go"),
        ("extract.erofs", TOOLS_BIN / "extract.erofs"),
        ("mkfs.erofs", TOOLS_BIN / "mkfs.erofs"),
        ("fsck.erofs", TOOLS_BIN / "fsck.erofs"),
        ("dump.erofs", TOOLS_BIN / "dump.erofs"),
        ("zstd", Path(shutil.which("zstd") or "/usr/bin/zstd")),
        ("apksigner", APKSIGNER),
        ("apktool_3.0.3.jar", APKTOOL_JAR),
        ("javac", JDK17_JAVAC),
        ("d8", D8_BIN),
        ("zipalign", ZIPALIGN_BIN),
        ("android.jar", ANDROID_JAR_35),
        ("java", Path(shutil.which("java") or str(ROM_ROOT / "tools/android-build/jdk17/bin/java"))),
        ("python3", Path(shutil.which("python3") or sys.executable)),
    ]
    results: list[dict[str, Any]] = []
    for name, path in tool_specs:
        is_jar = path.suffix.lower() == ".jar"
        ok = path.is_file() if is_jar else (path.is_file() and os.access(path, os.X_OK))
        detail = str(path) if ok else f"Missing or not executable: {path}"
        results.append({"name": name, "ok": ok, "path": str(path), "detail": detail})
    return results


def check_patches(
    base_port_path: str | Path,
    camera_libs_zip: str = DEFAULT_CAMERA_LIBS_ZIP,
) -> list[dict[str, Any]]:
    scripts_dir = Path(base_port_path) / "scripts"
    specs = [
        ("stage31_system_patch.py", scripts_dir / "stage31_system_patch.py", False),
        ("stage91_softap_patch.py", scripts_dir / "stage91_softap_patch.py", False),
        ("stage92_contextualsearch.py", scripts_dir / "stage92_contextualsearch.py", False),
        ("stage127_unlock_features.py", scripts_dir / "stage127_unlock_features.py", False),
        ("stage128_ai_unirender_fixes.py", scripts_dir / "stage128_ai_unirender_fixes.py", False),
        ("stage129_camera_1702.py", scripts_dir / "stage129_camera_1702.py", False),
        ("erofs_util.py", scripts_dir / "erofs_util.py", False),
        ("tools/repack_keep_sigblock.py", scripts_dir / "tools/repack_keep_sigblock.py", False),
        ("tools/patch_sau.py", scripts_dir / "tools/patch_sau.py", False),
        ("tools/patch_system_apps.py", scripts_dir / "tools/patch_system_apps.py", False),
        ("tools/patch_battery_hal_loop.py", scripts_dir / "tools/patch_battery_hal_loop.py", False),
        ("tools/propspoof/patch_framework_propspoof.py", scripts_dir / "tools/propspoof/patch_framework_propspoof.py", False),
        ("tools/propspoof/Gt2AppIdentity.java", scripts_dir / "tools/propspoof/src/com/android/internal/util/gt2pro/Gt2AppIdentity.java", False),
    ]
    results: list[dict[str, Any]] = []
    for name, path, is_dir in specs:
        ok = path.is_dir() if is_dir else path.is_file()
        detail = str(path) if ok else f"Missing: {path}"
        results.append({"name": name, "ok": ok, "detail": detail})
    cam_libs = inspect_camera_libs(camera_libs_zip)
    results.append({"name": "GT2Pro_Cam1702_Libs_KSU.zip", "ok": cam_libs["ok"], "detail": cam_libs["detail"]})
    return results


def inspect_camera_libs(camera_libs_zip: str) -> dict[str, Any]:
    p = Path(camera_libs_zip) if camera_libs_zip else Path("")
    info: dict[str, Any] = {
        "ok": False,
        "kind": "missing",
        "size_mb": 0.0,
        "detail": "Camera libs ZIP not set",
        "path": str(p) if camera_libs_zip else "",
        "found_libs": [],
        "missing_libs": list(CAMERA_SAFE_LIBS),
    }
    if not camera_libs_zip or not p.is_file():
        if camera_libs_zip:
            info["detail"] = f"Camera libs ZIP not found: {camera_libs_zip}"
        return info
    info["kind"] = "zip"
    info["size_mb"] = round(p.stat().st_size / (1024 ** 2), 2)
    try:
        with zipfile.ZipFile(p, "r") as zf:
            names = set(zf.namelist())
        found = [lib for lib in CAMERA_SAFE_LIBS if lib in names]
        missing = [lib for lib in CAMERA_SAFE_LIBS if lib not in names]
        info["found_libs"] = found
        info["missing_libs"] = missing
        info["ok"] = len(missing) == 0
        info["detail"] = (
            f"All 6 safe camera algo libs verified ({len(found)}/7 paths in {p.name})"
            if info["ok"]
            else f"Missing camera lib(s): {', '.join(Path(m).name for m in missing)}"
        )
    except (zipfile.BadZipFile, OSError) as exc:
        info["detail"] = f"Invalid ZIP: {exc}"
    return info


def inspect_camera_apk(camera_apk_path: str) -> dict[str, Any]:
    if not (camera_apk_path or "").strip():
        return {
            "ok": True,
            "kind": "auto",
            "size_mb": 0.0,
            "detail": "Auto-extract latest OplusCamera.apk from Donor",
            "path": "",
        }
    p = Path(camera_apk_path)
    if not p.is_file():
        return {
            "ok": False,
            "kind": "missing",
            "size_mb": 0.0,
            "detail": f"Camera APK override not found: {camera_apk_path}",
            "path": str(p),
        }
    size_mb = round(p.stat().st_size / (1024 ** 2), 2)
    try:
        with zipfile.ZipFile(p, "r") as zf:
            has_manifest = "AndroidManifest.xml" in zf.namelist()
            if not has_manifest:
                return {"ok": False, "kind": "apk", "size_mb": size_mb, "detail": "Invalid APK (missing AndroidManifest.xml)", "path": str(p)}
            is_cam = "camera" in p.name.lower() or _manifest_has_any(zf, ("com.oplus.camera",))
            if not is_cam:
                return {
                    "ok": False,
                    "kind": "apk",
                    "size_mb": size_mb,
                    "detail": f"Wrong APK selected for Camera (expected com.oplus.camera, got {p.name})",
                    "path": str(p),
                }
        return {
            "ok": True,
            "kind": "apk",
            "size_mb": size_mb,
            "detail": f"Override APK ready ({p.name}, {size_mb} MiB)",
            "path": str(p),
        }
    except (zipfile.BadZipFile, OSError) as exc:
        return {"ok": False, "kind": "apk", "size_mb": size_mb, "detail": f"Invalid APK: {exc}", "path": str(p)}


def _resolve_ready_images_dir(base_port_path: str | Path) -> Path:
    bp = Path(base_port_path)
    for cand in (bp / "40_out/images", bp / "images"):
        if cand.is_dir():
            return cand
    return bp / "40_out/images"


def _validate_img_header(part: str, path: Path) -> tuple[bool, str, int | None]:
    """Validate binary magic header for a partition image."""
    try:
        with path.open("rb") as fh:
            head = fh.read(2048)
    except OSError as exc:
        return False, f"Unreadable: {exc}", None

    if len(head) < 16:
        return False, "File too small", None

    if part in ("boot", "recovery"):
        ok = head[:8] == b"ANDROID!"
        return ok, "ANDROID! boot header OK" if ok else f"Bad header: {head[:8]!r}", None

    if part == "vendor_boot":
        if head[:8] != b"VNDRBOOT":
            return False, f"Bad header (expected VNDRBOOT): {head[:8]!r}", None
        sha = _sha256_file(path)
        if sha == BROKEN_VENDOR_BOOT_SHA256:
            return False, "BLOCKED: broken device_backup/vendor_boot_a.img (63 tp_* CRC mismatches)", None
        return True, "VNDRBOOT header OK (CRC-safe)", None

    if part == "dtbo":
        ok = head[:4] == b"\xd7\xb7\xab\x1e"
        return ok, "DTBO (0xd7b7ab1e) OK" if ok else f"Bad DTBO header: {head[:4].hex()}", None

    if part.startswith("vbmeta"):
        if head[:4] != b"AVB0":
            return False, f"Bad AVB0 header: {head[:4]!r}", None
        flags = struct.unpack_from(">I", head, 120)[0] if len(head) >= 124 else 0
        return True, f"AVB0 OK (flags=0x{flags:x})", flags

    # Logical / FS partitions: EROFS (0xe0f5e1e2 @ 1024) or ext2/3/4 (0xef53 @ 1080)
    is_erofs = len(head) >= 1028 and head[1024:1028] == b"\xe2\xe1\xf5\xe0"
    is_ext = len(head) >= 1082 and head[1080:1082] == b"\x53\xef"
    if is_erofs:
        return True, "EROFS filesystem OK", None
    if is_ext:
        return True, "ext2/ext4 filesystem OK", None
    return False, "Unrecognized filesystem magic (not EROFS/ext4)", None


def check_ready_partitions(base_port_path: str | Path) -> tuple[list[dict[str, Any]], bool, list[str]]:
    imgs_dir = _resolve_ready_images_dir(base_port_path)
    results: list[dict[str, Any]] = []
    vbmeta_zero: list[str] = []
    for part in READY_PARTITIONS:
        img = imgs_dir / f"{part}.img"
        if not img.is_file():
            results.append({
                "name": part,
                "ok": False,
                "size_mb": 0.0,
                "header_ok": False,
                "detail": f"Missing {img}",
            })
            continue
        size_bytes = img.stat().st_size
        size_mb = round(size_bytes / (1024 ** 2), 3)
        header_ok, detail, vb_flags = _validate_img_header(part, img)
        if vb_flags == 0:
            vbmeta_zero.append(part)
        results.append({
            "name": part,
            "ok": header_ok and size_bytes > 0,
            "size_mb": size_mb,
            "header_ok": header_ok,
            "detail": detail,
        })
    stock_required = any(not r["ok"] for r in results)
    return results, stock_required, vbmeta_zero


def inspect_kernel(kernel_path: str) -> dict[str, Any]:
    p = Path(kernel_path) if kernel_path else Path("")
    info: dict[str, Any] = {
        "ok": False,
        "kind": "missing",
        "size_mb": 0.0,
        "detail": "Kernel path not set",
        "path": str(p) if kernel_path else "",
        "zip_member": None,
    }
    if not kernel_path or not p.is_file():
        if kernel_path:
            info["detail"] = f"Kernel file not found: {kernel_path}"
        return info

    info["size_mb"] = round(p.stat().st_size / (1024 ** 2), 2)
    if p.suffix.lower() == ".zip":
        info["kind"] = "zip"
        try:
            with zipfile.ZipFile(p, "r") as zf:
                names = zf.namelist()
                boot_member = None
                for n in names:
                    if n.lower().endswith("boot.img"):
                        with zf.open(n) as fh:
                            if fh.read(8) == b"ANDROID!":
                                boot_member = n
                                break
                if not boot_member:
                    for n in names:
                        if n.lower().endswith(".img"):
                            with zf.open(n) as fh:
                                if fh.read(8) == b"ANDROID!":
                                    boot_member = n
                                    break
                if boot_member:
                    info["ok"] = True
                    info["zip_member"] = boot_member
                    info["detail"] = f"ZIP containing ANDROID! image ({boot_member})"
                elif any(n.lower().endswith("anykernel.sh") for n in names):
                    info["ok"] = False
                    info["kind"] = "anykernel3"
                    info["detail"] = "AnyKernel3 ZIP detected (no raw boot.img — provide a boot.img or flash AnyKernel3 in recovery)"
                else:
                    info["detail"] = "ZIP does not contain a valid ANDROID! boot.img"
        except (zipfile.BadZipFile, OSError) as exc:
            info["detail"] = f"Invalid ZIP: {exc}"
    else:
        if re.search(r"(orangefox|ofox|twrp|pbrp|recovery)", p.name, re.I) and "boot" not in p.name.lower():
            info["detail"] = f"Wrong image for Kernel (looks like Recovery, got {p.name})"
            return info
        info["kind"] = "img"
        ok, detail, _ = _validate_img_header("boot", p)
        info["ok"] = ok
        info["detail"] = detail
    return info


def inspect_recovery(recovery_path: str) -> dict[str, Any]:
    p = Path(recovery_path) if recovery_path else Path("")
    info: dict[str, Any] = {
        "ok": False,
        "kind": "missing",
        "size_mb": 0.0,
        "detail": "Recovery path not set",
        "path": str(p) if recovery_path else "",
        "zip_member": None,
    }
    if not recovery_path or not p.is_file():
        if recovery_path:
            info["detail"] = f"Recovery file not found: {recovery_path}"
        return info

    info["size_mb"] = round(p.stat().st_size / (1024 ** 2), 2)
    if p.suffix.lower() == ".zip":
        info["kind"] = "zip"
        try:
            with zipfile.ZipFile(p, "r") as zf:
                names = zf.namelist()
                rec_member = None
                # Prefer explicit recovery.img first
                for n in names:
                    if Path(n).name.lower() == "recovery.img":
                        with zf.open(n) as fh:
                            if fh.read(8) == b"ANDROID!":
                                rec_member = n
                                break
                if not rec_member:
                    for n in names:
                        if n.lower().endswith(".img"):
                            with zf.open(n) as fh:
                                if fh.read(8) == b"ANDROID!":
                                    rec_member = n
                                    break
                if rec_member:
                    info["ok"] = True
                    info["zip_member"] = rec_member
                    info["detail"] = f"ZIP containing ANDROID! recovery ({rec_member} — auto-extracted at build)"
                else:
                    info["detail"] = "ZIP does not contain an ANDROID! recovery.img"
        except (zipfile.BadZipFile, OSError) as exc:
            info["detail"] = f"Invalid ZIP: {exc}"
    else:
        if p.name.lower().startswith("boot") and not re.search(r"(recovery|orangefox|ofox|twrp|pbrp)", p.name, re.I):
            info["detail"] = f"Wrong image for Recovery (looks like Boot/Kernel, got {p.name})"
            return info
        info["kind"] = "img"
        ok, detail, _ = _validate_img_header("recovery", p)
        info["ok"] = ok
        info["detail"] = detail
    return info


def inspect_colorlab(colorlab_path: str) -> dict[str, Any]:
    p = Path(colorlab_path) if colorlab_path else Path("")
    info: dict[str, Any] = {
        "ok": False,
        "kind": "missing",
        "size_mb": 0.0,
        "detail": "ColorLab APK path not set",
        "path": str(p) if colorlab_path else "",
    }
    if not colorlab_path or not p.is_file():
        if colorlab_path:
            info["detail"] = f"ColorLab APK not found: {colorlab_path}"
        return info
    info["size_mb"] = round(p.stat().st_size / (1024 ** 2), 3)
    if p.suffix.lower() != ".apk":
        info["kind"] = "file"
        info["detail"] = f"Expected .apk file, got {p.name}"
        return info
    try:
        with zipfile.ZipFile(p, "r") as zf:
            has_manifest = "AndroidManifest.xml" in zf.namelist()
            if not has_manifest:
                info["kind"] = "apk"
                info["detail"] = "Invalid APK (missing AndroidManifest.xml)"
                return info
            is_colorlab = _manifest_has_any(zf, ("com.gt2pro.colorlab",))
        info["kind"] = "apk"
        if not is_colorlab:
            info["ok"] = False
            info["detail"] = f"Wrong APK selected for ColorLab (expected com.gt2pro.colorlab / ColorLab*.apk, got {p.name})"
            return info
        info["ok"] = True
        info["detail"] = f"Valid ColorLab APK ({p.name}, {p.stat().st_size:,} B)"
    except (zipfile.BadZipFile, OSError) as exc:
        info["detail"] = f"Invalid APK: {exc}"
    return info


def inspect_pui_installer(pui_path: str) -> dict[str, Any]:
    p = Path(pui_path) if pui_path else Path("")
    info: dict[str, Any] = {
        "ok": False,
        "kind": "missing",
        "size_mb": 0.0,
        "detail": "PUI Installer path not set",
        "path": str(p) if pui_path else "",
        "has_perm_xml": False,
    }
    if not pui_path or not p.is_file():
        if pui_path:
            info["detail"] = f"PUI Installer not found: {pui_path}"
        return info
    info["size_mb"] = round(p.stat().st_size / (1024 ** 2), 2)
    try:
        with zipfile.ZipFile(p, "r") as zf:
            names = set(zf.namelist())
            if p.suffix.lower() == ".apk":
                info["kind"] = "apk"
                if "AndroidManifest.xml" not in names:
                    info["detail"] = "Invalid APK (missing AndroidManifest.xml)"
                    return info
                is_pui = ("pui" in p.name.lower() or "packageinstaller" in p.name.lower()) and _manifest_has_any(zf, ("packageinstaller",))
                if not is_pui and not _manifest_has_any(zf, ("packageinstaller",)):
                    info["detail"] = f"Wrong APK selected for PUI Installer (expected PackageInstaller, got {p.name})"
                    return info
                info["ok"] = True
                info["detail"] = f"Valid standalone PUI APK ({p.name})"
            else:
                info["kind"] = "zip"
                has_apk = ("files/PackageInstaller.apk" in names or "files/GooglePackageInstaller.apk" in names)
                has_perm = "privapp-permissions-pui.xml" in names
                info["has_perm_xml"] = has_perm
                info["ok"] = has_apk
                if has_apk and has_perm:
                    info["detail"] = f"Magisk ZIP OK ({p.name}: PackageInstaller + privapp-permissions-pui.xml)"
                elif has_apk:
                    info["detail"] = f"ZIP contains PackageInstaller APK ({p.name}, no privapp-permissions-pui.xml)"
                else:
                    info["detail"] = f"Wrong ZIP or missing files/PackageInstaller.apk ({p.name})"
    except (zipfile.BadZipFile, OSError) as exc:
        info["detail"] = f"Invalid archive: {exc}"
    return info


def _inspect_donor(donor_path: str) -> dict[str, Any]:
    p = Path(donor_path)
    info: dict[str, Any] = {
        "exists": False,
        "kind": "missing",
        "path": str(p),
        "size_gb": 0.0,
        "display_os_version": "",
        "ota_version": "",
        "android_version": "",
        "security_patch": "",
        "device": "",
        "has_payload": False,
        "image_count": 0,
        "images": [],
    }
    if not donor_path or not p.exists():
        return info

    info["exists"] = True
    if p.is_file() and p.suffix.lower() == ".zip":
        info["kind"] = "zip"
        info["size_gb"] = round(p.stat().st_size / (1024 ** 3), 2)
        try:
            with zipfile.ZipFile(p, "r") as zf:
                names = set(zf.namelist())
                info["has_payload"] = "payload.bin" in names
                meta: dict[str, str] = {}
                if "payload_properties.txt" in names:
                    meta.update(_parse_kv_text(zf.read("payload_properties.txt").decode("utf-8", "replace")))
                if "META-INF/com/android/metadata" in names:
                    meta.update(_parse_kv_text(zf.read("META-INF/com/android/metadata").decode("utf-8", "replace")))
                info["display_os_version"] = meta.get("display_os_version") or meta.get("os_version", "")
                info["ota_version"] = meta.get("ota_version") or meta.get("ota_target_version") or meta.get("ota-id", "")
                info["android_version"] = meta.get("android_version", "")
                sp = meta.get("security_patch") or meta.get("google_patch", "")
                if len(sp) == 8 and sp.isdigit():
                    sp = f"{sp[:4]}-{sp[4:6]}-{sp[6:8]}"
                info["security_patch"] = sp
                info["device"] = meta.get("post-build", "").split(":")[0] if meta.get("post-build") else meta.get("oplus_project_numbers", "")
        except (zipfile.BadZipFile, OSError) as exc:
            info["error"] = str(exc)
    elif p.is_dir():
        info["kind"] = "dir"
        imgs = sorted(f.name for f in p.glob("*.img") if f.is_file())
        info["images"] = imgs
        info["image_count"] = len(imgs)
        total_b = sum((p / n).stat().st_size for n in imgs)
        info["size_gb"] = round(total_b / (1024 ** 3), 2)
        # Try reading sibling tree/my_manifest/build.prop if available
        for candidate in (p / "my_manifest/build.prop", p.parent / "op16_1702_port/tree/my_manifest/build.prop"):
            if candidate.is_file():
                props = _parse_kv_text(candidate.read_text(encoding="utf-8", errors="replace"))
                info["display_os_version"] = props.get("ro.build.version.oplusrom.display", "")
                info["ota_version"] = props.get("ro.build.display.id", "")
                info["security_patch"] = props.get("ro.build.version.security_patch", "")
                info["android_version"] = props.get("ro.build.version.release", "17")
                break
        if not info["display_os_version"] and "1702" in p.name:
            info["display_os_version"] = "17.0.2"
    else:
        info["kind"] = "file"
    return info


def _inspect_stock(stock_path: str) -> dict[str, Any]:
    p = Path(stock_path)
    info: dict[str, Any] = {
        "exists": False,
        "kind": "missing",
        "path": str(p),
        "model": "",
        "display_id": "",
        "security_patch": "",
        "has_vrr_config": False,
        "has_config": False,
    }
    if not stock_path or not p.exists():
        return info

    info["exists"] = True
    if p.is_dir():
        info["kind"] = "dir"
        info["has_vrr_config"] = (p / "my_product/etc/oplus_vrr_config.json").is_file()
        info["has_config"] = (p / "config").is_dir()
        for rel in ("my_manifest/build.prop", "my_product/build.prop", "odm/build.prop"):
            fp = p / rel
            if fp.is_file():
                props = _parse_kv_text(fp.read_text(encoding="utf-8", errors="replace"))
                info["model"] = info["model"] or props.get("ro.product.model") or props.get("ro.product.odm.model", "")
                info["display_id"] = info["display_id"] or props.get("ro.build.display.id", "")
                info["security_patch"] = info["security_patch"] or props.get("ro.build.version.security_patch", "")
    elif p.is_file() and p.suffix.lower() == ".zip":
        info["kind"] = "zip"
        try:
            with zipfile.ZipFile(p, "r") as zf:
                names = set(zf.namelist())
                if "META-INF/com/android/metadata" in names:
                    meta = _parse_kv_text(zf.read("META-INF/com/android/metadata").decode("utf-8", "replace"))
                    info["display_id"] = meta.get("ota_version", "")
                    info["model"] = meta.get("post-build", "").split(":")[0]
                    info["security_patch"] = meta.get("google_patch", "")
        except (zipfile.BadZipFile, OSError) as exc:
            info["error"] = str(exc)
    return info


def inspect_inputs(
    stock_path: str | None = None,
    donor_path: str | None = None,
    work_dir: str = DEFAULT_WORK_DIR,
    base_port_path: str = DEFAULT_BASE_PORT_PATH,
    kernel_path: str | None = None,
    recovery_path: str | None = None,
    colorlab_path: str | None = None,
    pui_installer_path: str | None = None,
    camera_libs_zip: str | None = None,
    camera_apk_path: str | None = None,
    options: dict[str, bool] | None = None,
) -> dict[str, Any]:
    latest: dict[str, str] | None = None
    if any(v is None for v in (stock_path, donor_path, kernel_path, recovery_path, colorlab_path, pui_installer_path, camera_libs_zip, camera_apk_path)):
        latest = resolve_latest_defaults()
    stock_path = latest["stock_path"] if stock_path is None else stock_path
    donor_path = latest["donor_path"] if donor_path is None else donor_path
    kernel_path = latest["kernel_path"] if kernel_path is None else kernel_path
    recovery_path = latest["recovery_path"] if recovery_path is None else recovery_path
    colorlab_path = latest["colorlab_path"] if colorlab_path is None else colorlab_path
    pui_installer_path = latest["pui_installer_path"] if pui_installer_path is None else pui_installer_path
    camera_libs_zip = latest["camera_libs_zip"] if camera_libs_zip is None else camera_libs_zip
    camera_apk_path = latest["camera_apk_path"] if camera_apk_path is None else camera_apk_path
    opts = {**DEFAULT_OPTIONS, **(options or {})}

    tools = check_tools()
    patches = check_patches(base_port_path, camera_libs_zip)
    ready_partitions, stock_required, vbmeta_zero = check_ready_partitions(base_port_path)
    kernel_info = inspect_kernel(kernel_path)
    recovery_info = inspect_recovery(recovery_path)
    colorlab_info = inspect_colorlab(colorlab_path)
    pui_installer_info = inspect_pui_installer(pui_installer_path)
    camera_libs_info = inspect_camera_libs(camera_libs_zip)
    camera_apk_info = inspect_camera_apk(camera_apk_path)
    patches.append({"name": "ColorLab APK", "ok": colorlab_info["ok"], "detail": colorlab_info["detail"]})
    patches.append({"name": "PUI Installer", "ok": pui_installer_info["ok"], "detail": pui_installer_info["detail"]})
    donor_info = _inspect_donor(donor_path)
    stock_info = _inspect_stock(stock_path)
    base_p = Path(base_port_path)
    base_port_info = {
        "exists": base_p.is_dir(),
        "path": str(base_p),
        "has_tree": (base_p / "30_tree").is_dir(),
        "has_out_images": _resolve_ready_images_dir(base_p).is_dir(),
        "has_scripts": (base_p / "scripts").is_dir(),
    }

    disk = get_disk_info(work_dir or DEFAULT_WORK_DIR)
    warnings: list[str] = []

    if not donor_info["exists"]:
        warnings.append(f"Donor path not found: {donor_path}")
    elif donor_info["kind"] == "zip" and not donor_info.get("has_payload"):
        warnings.append("Donor ZIP does not contain payload.bin")
    elif donor_info["kind"] == "dir" and "system.img" not in donor_info.get("images", []):
        warnings.append("Donor images directory is missing system.img")

    if stock_required:
        missing_rp = [r["name"] for r in ready_partitions if not r["ok"]]
        warnings.append(f"Missing/invalid ready partitions ({', '.join(missing_rp)}) — Stock ROM is required")
        if not stock_info["exists"]:
            warnings.append(f"Stock GT2 Pro path not found: {stock_path}")
    elif stock_info["exists"] and stock_info["kind"] == "dir" and not stock_info.get("has_vrr_config"):
        warnings.append("Stock GT2 Pro is missing my_product/etc/oplus_vrr_config.json (will use base_port fallback)")

    if not base_port_info["exists"] or not base_port_info["has_tree"]:
        warnings.append(f"Base port reference (v2/30_tree) not found at {base_port_path}")

    if not kernel_info["ok"]:
        warnings.append(f"Kernel issue: {kernel_info['detail']}")

    if not recovery_info["ok"]:
        warnings.append(f"Recovery issue: {recovery_info['detail']}")

    if (opts.get("include_colorlab", True) or (colorlab_path or "").strip()) and not colorlab_info["ok"]:
        warnings.append(f"ColorLab APK missing or invalid: {colorlab_info['detail']}")

    if (opts.get("include_pui_installer", True) or (pui_installer_path or "").strip()) and not pui_installer_info["ok"]:
        warnings.append(f"PUI Installer missing or invalid: {pui_installer_info['detail']}")

    need_cam_libs = opts.get("use_donor_camera_latest", True) or opts.get("use_camera_155", False)
    if (need_cam_libs or (camera_libs_zip or "").strip()) and not camera_libs_info["ok"]:
        warnings.append(f"Camera Libs ZIP missing or invalid: {camera_libs_info['detail']}")

    if (camera_apk_path or "").strip() and not camera_apk_info["ok"]:
        warnings.append(f"Camera APK override invalid: {camera_apk_info['detail']}")

    if vbmeta_zero:
        warnings.append(
            f"AVB notice: {', '.join(vbmeta_zero)} has flags=0x0 (stock dm-verity enabled; ensure bootloader/recovery handles AVB)"
        )

    missing_patches = [p["name"] for p in patches if not p["ok"]]
    if missing_patches:
        warnings.append(f"Missing patch modules/assets: {', '.join(missing_patches)}")

    missing_tools = [t["name"] for t in tools if not t["ok"]]
    if missing_tools:
        warnings.append(f"Missing required tools: {', '.join(missing_tools)}")

    if disk["free_gb"] < 25.0:
        warnings.append(
            f"Low free disk space on {disk['path']}: {disk['free_gb']} GiB free "
            f"(recommend >= 25 GiB for full build; dry-run works with less)"
        )

    optional_tools = {"apksigner", "java", "apktool_3.0.3.jar", "javac", "d8", "zipalign", "android.jar"}
    core_tools_ok = all(t["ok"] for t in tools if t["name"] not in optional_tools)
    propspoof_tools_ok = True
    if opts.get("enable_per_app_identity_spoof", True):
        propspoof_tools_ok = all(
            t["ok"] for t in tools if t["name"] in ("apktool_3.0.3.jar", "javac", "d8", "zipalign", "android.jar")
        )
    stock_ok = (not stock_required) or stock_info["exists"]
    colorlab_ok = (not opts.get("include_colorlab", True)) or colorlab_info["ok"]
    pui_ok = (not opts.get("include_pui_installer", True)) or pui_installer_info["ok"]
    cam_libs_ok = (not need_cam_libs) or camera_libs_info["ok"]
    cam_apk_ok = (not (camera_apk_path or "").strip()) or camera_apk_info["ok"]
    ok = (
        donor_info["exists"]
        and stock_ok
        and base_port_info["exists"]
        and base_port_info["has_tree"]
        and kernel_info["ok"]
        and recovery_info["ok"]
        and colorlab_ok
        and pui_ok
        and cam_libs_ok
        and cam_apk_ok
        and not missing_patches
        and core_tools_ok
        and propspoof_tools_ok
    )

    return {
        "ok": ok,
        "tools": tools,
        "patches": patches,
        "ready_partitions": ready_partitions,
        "stock_required": stock_required,
        "kernel_info": kernel_info,
        "recovery_info": recovery_info,
        "colorlab_info": colorlab_info,
        "pui_installer_info": pui_installer_info,
        "camera_libs_info": camera_libs_info,
        "camera_apk_info": camera_apk_info,
        "donor_info": donor_info,
        "stock_info": stock_info,
        "base_port_info": base_port_info,
        "disk_free_gb": disk["free_gb"],
        "disk_total_gb": disk["total_gb"],
        "disk_path": disk["path"],
        "warnings": warnings,
    }


def run_preflight_checks(
    tree_dir: Path,
    options: dict[str, bool],
    log_fn: Callable[[str, str], None] | None = None,
    base_port_path: str | Path = DEFAULT_BASE_PORT_PATH,
    kernel_path: str = DEFAULT_KERNEL_PATH,
    recovery_path: str = DEFAULT_RECOVERY_PATH,
) -> list[dict[str, Any]]:
    """Run all 16 ColorOS 17.0.2+ regression & physical-partition gates."""
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})
        if log_fn:
            log_fn("info" if ok else "error", f"  [PREFLIGHT] {'PASS' if ok else 'FAIL'} {name}: {detail}")

    # 1. VNDK v32 APEX
    vndk = tree_dir / "system_ext/apex/com.android.vndk.v32.apex"
    add(
        "VNDK v32 APEX",
        vndk.is_file(),
        "Present in system_ext/apex" if vndk.is_file() else "Missing com.android.vndk.v32.apex (causes Realme logo hang)",
    )

    # 2. SM8450 GPU driver
    gpu = tree_dir / "my_product/app/com.oplus.gpudrivers.sm8450.api31"
    add(
        "SM8450 GPU Driver",
        gpu.is_dir(),
        "Present in my_product/app" if gpu.is_dir() else "Missing com.oplus.gpudrivers.sm8450.api31",
    )

    # 3. No donor camera APEX
    cam_apex = tree_dir / "my_product/apex/com.oplus.camera.app.apex"
    if options.get("use_donor_camera_latest", True) or options.get("use_camera_155", False):
        ok = not cam_apex.exists()
        mode = "donor latest OplusCamera + 6 safe libs" if options.get("use_donor_camera_latest", True) else "camera_155"
        add(
            "No Camera APEX",
            ok,
            f"Donor camera APEX removed ({mode} active)" if ok else "Donor com.oplus.camera.app.apex still present",
        )
    else:
        add("No Camera APEX", True, "Skipped (camera replacement disabled)")

    # 4. LE Audio BAP disabled
    mp_prop_path = tree_dir / "my_product/build.prop"
    if options.get("disable_le_audio_bap", True):
        if mp_prop_path.is_file():
            mp_txt = mp_prop_path.read_text(encoding="utf-8", errors="replace")
            bap_off = "bluetooth.profile.bap.broadcast.source.enabled=false" in mp_txt
            add(
                "LE Audio BAP Off",
                bap_off,
                "BAP broadcast source disabled (no broadcaster.cc crash)"
                if bap_off
                else "bluetooth.profile.bap.broadcast.source.enabled=false missing",
            )
        else:
            add("LE Audio BAP Off", False, "my_product/build.prop not found")
    else:
        add("LE Audio BAP Off", True, "Skipped (disable_le_audio_bap disabled)")

    # 5. SELinux browser_swipeup_anim property_context
    pc_path = tree_dir / "system_ext/etc/selinux/system_ext_property_contexts"
    if pc_path.is_file():
        pc_txt = pc_path.read_text(encoding="utf-8", errors="replace")
        has_ctx = "sys.persist.browser_swipeup_anim.enable" in pc_txt
        add(
            "SELinux property_context",
            has_ctx,
            "sys.persist.browser_swipeup_anim.enable present"
            if has_ctx
            else "Missing sys.persist.browser_swipeup_anim.enable",
        )
    else:
        add("SELinux property_context", False, "system_ext_property_contexts not found")

    # 6. Original OPPO SystemUI certificate
    sui = tree_dir / "system_ext/priv-app/SystemUI/SystemUI.apk"
    if options.get("keep_original_systemui", True):
        if not sui.is_file():
            add("SystemUI OPPO Cert", False, "SystemUI.apk not found")
        elif not APKSIGNER.is_file():
            add("SystemUI OPPO Cert", True, "apksigner unavailable (skipped cert check)")
        else:
            res = subprocess.run(
                [str(APKSIGNER), "verify", "--print-certs", str(sui)],
                capture_output=True,
                text=True,
            )
            cert_out = res.stdout + res.stderr
            ok = res.returncode == 0 and "O=Oplus" in cert_out
            add(
                "SystemUI OPPO Cert",
                ok,
                "Original OPPO/Oplus platform signature verified"
                if ok
                else "SystemUI.apk is NOT signed with original OPPO key",
            )
    else:
        add("SystemUI OPPO Cert", True, "Skipped (keep_original_systemui disabled)")

    # 7. EUEX DeviceIdle Whitelist (GMS/Play Store Doze exemption)
    wl_path = tree_dir / "my_region/etc/battery/sys_deviceidle_whitelist.xml"
    if wl_path.is_file():
        wl_txt = wl_path.read_text(encoding="utf-8", errors="replace")
        has_gms = "com.google.android.gms" in wl_txt
        add(
            "EUEX DeviceIdle Whitelist",
            has_gms,
            "EUEX GMS/Play Store whitelist present"
            if has_gms
            else "CN-only whitelist detected (missing com.google.android.gms)",
        )
    else:
        add("EUEX DeviceIdle Whitelist", False, "my_region/etc/battery/sys_deviceidle_whitelist.xml not found")

    # 8. Realme stock common extend features XML
    rm_feat = tree_dir / "my_stock/etc/extension/realme_stock_app_common_extend_features.xml"
    add(
        "Realme Stock Features XML",
        rm_feat.is_file(),
        "Present in my_stock/etc/extension"
        if rm_feat.is_file()
        else "Missing realme_stock_app_common_extend_features.xml",
    )

    # 9. Gt2FpFrameworkOverlay in product/overlay/
    fp_ovl = tree_dir / "product/overlay/Gt2FpFrameworkOverlay/Gt2FpFrameworkOverlay.apk"
    add(
        "Gt2FpFrameworkOverlay",
        fp_ovl.is_file(),
        "Present in product/overlay/"
        if fp_ovl.is_file()
        else "Missing product/overlay/Gt2FpFrameworkOverlay/Gt2FpFrameworkOverlay.apk",
    )

    # 9b. No stale 17.0.1 Gt2ExtraSmallDisplayOverlay in product/overlay/
    stale_disp_ovl = tree_dir / "product/overlay/Gt2ExtraSmallDisplayOverlay"
    add(
        "No Stale 17.0.1 Display Overlay",
        not stale_disp_ovl.exists(),
        "Clean (Gt2ExtraSmallDisplayOverlay absent)"
        if not stale_disp_ovl.exists()
        else "Stale 17.0.1 Gt2ExtraSmallDisplayOverlay present (scrambles Display & Brightness on 17.0.2+)",
    )

    # 10. No OP16 power_profile.xml (9000 mAh / 3-3-2 clusters)
    pp_xml = tree_dir / "my_product/etc/power_profile/power_profile.xml"
    if pp_xml.is_file():
        pp_txt = pp_xml.read_text(encoding="utf-8", errors="replace")
        has_9000 = "9000" in pp_txt
        add(
            "No OP16 Power Profile",
            not has_9000,
            "OP16 9000mAh power_profile.xml still present" if has_9000 else "Non-OP16 power_profile.xml",
        )
    else:
        add("No OP16 Power Profile", True, "OP16 power_profile.xml absent (GT2 uses framework default)")

    # 11. No OP16 25825 / OnePlus overlays in my_product/overlay/
    mp_ovl_dir = tree_dir / "my_product/overlay"
    bad_ovls: list[str] = []
    if mp_ovl_dir.is_dir():
        for p in mp_ovl_dir.iterdir():
            if "25825" in p.name or p.name == "oplus_framework_res_rro_oneplus.apk":
                bad_ovls.append(p.name)
    add(
        "No OP16/OnePlus Overlays",
        len(bad_ovls) == 0,
        "Clean (no 25825 or oneplus overlays)"
        if not bad_ovls
        else f"Found OP16/OnePlus overlays: {', '.join(sorted(bad_ovls))}",
    )

    # 12. No OTA package collision (app/OTA absent when app/OplusOtaStub present)
    has_ota = (tree_dir / "system_ext/app/OTA").exists()
    has_stub = (tree_dir / "system_ext/app/OplusOtaStub").exists()
    ota_ok = not (has_ota and has_stub)
    add(
        "No OTA Collision",
        ota_ok,
        "No duplicate com.oplus.ota (app/OTA removed)"
        if ota_ok
        else "Both system_ext/app/OTA and app/OplusOtaStub present (com.oplus.ota collision)",
    )

    # 13. Dolby Service Bridge sysconfig (Doze + hidden API whitelist)
    dolby_sc = tree_dir / "system_ext/etc/sysconfig/dolby_service_bridge.xml"
    add(
        "Dolby Bridge Sysconfig",
        dolby_sc.is_file(),
        "Present in system_ext/etc/sysconfig"
        if dolby_sc.is_file()
        else "Missing system_ext/etc/sysconfig/dolby_service_bridge.xml",
    )

    # 14. Boot Image Magic (Custom Kernel)
    kinfo = inspect_kernel(kernel_path)
    add("Boot Image Magic", kinfo["ok"], kinfo["detail"])

    # 15. Vendor Boot & DTBO Magic (CRC-safe vendor_boot + valid DTBO)
    imgs_dir = _resolve_ready_images_dir(base_port_path)
    vb_img = imgs_dir / "vendor_boot.img"
    dtbo_img = imgs_dir / "dtbo.img"
    vb_ok, vb_det = (False, f"Missing {vb_img}") if not vb_img.is_file() else _validate_img_header("vendor_boot", vb_img)[:2]
    dt_ok, dt_det = (False, f"Missing {dtbo_img}") if not dtbo_img.is_file() else _validate_img_header("dtbo", dtbo_img)[:2]
    add("Vendor Boot & DTBO Magic", vb_ok and dt_ok, f"vendor_boot: {vb_det}; dtbo: {dt_det}")

    # 16. Recovery Image Magic (.img or .zip)
    rinfo = inspect_recovery(recovery_path)
    add("Recovery Image Magic", rinfo["ok"], rinfo["detail"])

    return checks


# ---------------------------------------------------------------------------
# Helpers reused from proven v2 / 17.0.2 scripts
# ---------------------------------------------------------------------------

def _load_v2_mod(scripts_dir: Path, name: str, fname: str):
    path = scripts_dir / fname
    if not path.is_file():
        raise FileNotFoundError(f"Required v2 helper script not found: {path}")
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _copy_any(src: Path, dst: Path) -> None:
    if dst.exists() or dst.is_symlink():
        if dst.is_dir() and not dst.is_symlink():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir() and not src.is_symlink():
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst, follow_symlinks=False)


def _set_props(
    prop_path: Path,
    updates: dict[str, str],
    remove_keys: set[str] | tuple[str, ...] = (),
    remove_prefixes: tuple[str, ...] = (),
) -> None:
    rk = set(remove_keys)
    lines = prop_path.read_text(encoding="utf-8", errors="replace").splitlines()
    out: list[str] = []
    seen: set[str] = set()
    for ln in lines:
        s = ln.strip()
        if s and not s.startswith("#") and "=" in s:
            k = s.split("=", 1)[0].strip()
            if k in rk or any(k.startswith(p) for p in remove_prefixes):
                continue
            if k in updates:
                out.append(f"{k}={updates[k]}")
                seen.add(k)
                continue
        out.append(ln)
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={v}")
    prop_path.write_text("\n".join(out) + "\n", encoding="utf-8")


def _upsert_app_features(xml_path: Path, features: dict[str, str]) -> None:
    """Replace or insert <app_feature name="..." args="..."/> entries in an XML file."""
    if not xml_path.is_file():
        return
    text = xml_path.read_text(encoding="utf-8", errors="replace")
    to_append: list[str] = []
    for name, args_val in features.items():
        tag = f'<app_feature name="{name}" args="{args_val}"/>'
        pat = re.compile(rf'<app_feature\s+name="{re.escape(name)}"[^/]*/>')
        if pat.search(text):
            text = pat.sub(tag, text)
        else:
            to_append.append(f"    {tag}")
    if to_append:
        close_tag = "</extend_features>"
        if close_tag in text:
            text = text.replace(close_tag, "\n".join(to_append) + f"\n{close_tag}", 1)
        else:
            text = text.rstrip("\n") + "\n" + "\n".join(to_append) + "\n"
    xml_path.write_text(text, encoding="utf-8")


def _remove_app_features(xml_path: Path, names: tuple[str, ...]) -> None:
    """Remove matching <app_feature name="..." .../> lines from an XML file."""
    if not xml_path.is_file():
        return
    text = xml_path.read_text(encoding="utf-8", errors="replace")
    orig = text
    for name in names:
        text = re.sub(rf'^[ \t]*<app_feature\s+name="{re.escape(name)}"[^/]*/>\r?\n?', "", text, flags=re.MULTILINE)
    if text != orig:
        xml_path.write_text(text, encoding="utf-8")


def _ensure_oplus_features(xml_path: Path, features: tuple[str, ...]) -> None:
    """Append missing <oplus-feature name="..."/> entries before </oplus-config>."""
    if not xml_path.is_file():
        return
    text = xml_path.read_text(encoding="utf-8", errors="replace")
    to_add = [f'    <oplus-feature name="{feat}"/>' for feat in features if f'"{feat}"' not in text]
    if to_add and "</oplus-config>" in text:
        text = text.replace("</oplus-config>", "\n".join(to_add) + "\n</oplus-config>", 1)
        xml_path.write_text(text, encoding="utf-8")


def _remove_oplus_features(xml_path: Path, features: tuple[str, ...]) -> None:
    """Remove matching <oplus-feature name="..."/> lines from an XML file."""
    if not xml_path.is_file():
        return
    text = xml_path.read_text(encoding="utf-8", errors="replace")
    orig = text
    for feat in features:
        text = re.sub(rf'^[ \t]*<oplus-feature\s+name="{re.escape(feat)}"[^/]*/>\r?\n?', "", text, flags=re.MULTILINE)
    if text != orig:
        xml_path.write_text(text, encoding="utf-8")


def _patch_dual_sta_wifi_list(xml_path: Path) -> None:
    """Add Chrome and Play Store to Dual Wi-Fi acceleration lists in sys_wifi_par_config_list.xml."""
    if not xml_path.is_file():
        return
    text = xml_path.read_text(encoding="utf-8", errors="replace")
    changed = False
    if ",com.android.chrome</NETWORK_DUAL_STA_APPS_EXP>" not in text and "</NETWORK_DUAL_STA_APPS_EXP>" in text:
        text = text.replace("</NETWORK_DUAL_STA_APPS_EXP>", ",com.android.chrome</NETWORK_DUAL_STA_APPS_EXP>", 1)
        changed = True
    if ",com.android.vending</NETWORK_DUAL_STA_DOWNLOAD_APPS>" not in text and "</NETWORK_DUAL_STA_DOWNLOAD_APPS>" in text:
        text = text.replace("</NETWORK_DUAL_STA_DOWNLOAD_APPS>", ",com.android.vending</NETWORK_DUAL_STA_DOWNLOAD_APPS>", 1)
        changed = True
    if changed:
        xml_path.write_text(text, encoding="utf-8")


RUNTIME_PIPA_KSWAPD_MARKER = "# Pin kswapd threads off Prime core"
RUNTIME_PIPA_ADOPTIONS_MARKER = "# One-time per ROM build: disable Privacy Sandbox adservices"
RUNTIME_PIPA_BLOCK = (
    "\n# Pin kswapd threads off Prime core (CPU 7 -> CPUs 0-6) so ZRAM/hybridswap reclaim does not stall UI/games\n"
    "for c in /proc/[0-9]*/comm; do\n"
    "    read -r n < \"$c\" 2>/dev/null || continue\n"
    "    case \"$n\" in\n"
    "        kswapd*)\n"
    "            p=${c#/proc/}; p=${p%/comm}\n"
    "            taskset -p 7f \"$p\" >/dev/null 2>&1 || true\n"
    "            ;;\n"
    "    esac\n"
    "done\n"
    "\n# One-time per ROM build: disable Privacy Sandbox adservices & AOT-compile core UI packages\n"
    "PIPA_STAMP=\"$STATE_DIR/pipa_adoptions_ver\"\n"
    "ROM_BUILD_ID=\"$(getprop ro.build.display.ota)\"\n"
    "[ -z \"$ROM_BUILD_ID\" ] && ROM_BUILD_ID=\"$(getprop ro.build.display.id)\"\n"
    "[ -z \"$ROM_BUILD_ID\" ] && ROM_BUILD_ID=\"unknown\"\n"
    "if [ \"$(cat \"$PIPA_STAMP\" 2>/dev/null)\" != \"$ROM_BUILD_ID\" ]; then\n"
    "    (\n"
    "        pm disable-user --user 0 com.android.adservices.api >/dev/null 2>&1 || true\n"
    "        for pkg in com.android.systemui com.android.launcher com.android.settings; do\n"
    "            if pm path \"$pkg\" >/dev/null 2>&1; then\n"
    "                cmd package compile -m speed -f \"$pkg\" >/dev/null 2>&1 || true\n"
    "            fi\n"
    "        done\n"
    "        printf '%s\\n' \"$ROM_BUILD_ID\" > \"$PIPA_STAMP\"\n"
    "    ) &\n"
    "fi\n"
)


def _sync_runtime_pipa_block(rt_sh: Path, enabled: bool) -> None:
    """Ensure or strip the pipa runtime block (kswapd pinning, UI speed compile, adservices disable)."""
    if not rt_sh.is_file():
        return
    text = rt_sh.read_text(encoding="utf-8", errors="replace")
    if enabled:
        if RUNTIME_PIPA_KSWAPD_MARKER in text and "pipa_adoptions_ver" in text:
            return
    cleaned = re.sub(
        r'\n?# Pin kswapd threads off Prime core[^\n]*\n.*?done\r?\n?',
        "\n",
        text,
        flags=re.DOTALL,
    )
    cleaned = re.sub(
        r'\n?# One-time per ROM build: disable Privacy Sandbox adservices[^\n]*\n.*?\nfi\r?\n?',
        "\n",
        cleaned,
        flags=re.DOTALL,
    )
    if enabled:
        rt_sh.write_text(cleaned.rstrip("\n") + "\n" + RUNTIME_PIPA_BLOCK, encoding="utf-8")
    elif cleaned != text:
        rt_sh.write_text(cleaned.rstrip("\n") + "\n", encoding="utf-8")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _img_uuid(img: Path) -> str:
    res = subprocess.run([str(TOOLS_BIN / "dump.erofs"), "-s", str(img)], capture_output=True, text=True, check=True)
    m = re.search(r"Filesystem UUID:\s+([0-9a-f-]+)", res.stdout)
    if not m:
        raise RuntimeError(f"Cannot read EROFS UUID from {img}")
    return m.group(1)


def _patch_method_head(
    dx_cls,
    dex: bytes,
    cls_desc: str,
    meth_name: str,
    insns: tuple[int, ...],
    label: str,
    expect_first_opcode: int | None = None,
    expect_head_units: int | None = None,
    log_fn: Callable[[str, str], None] | None = None,
) -> bytes:
    dx = dx_cls(dex)
    hits = [coff for n, coff in dx.class_methods(cls_desc) if n == meth_name]
    if len(hits) != 1:
        raise RuntimeError(f"{label}: expected 1 hit for {cls_desc}->{meth_name}, got {len(hits)}")
    coff = hits[0]
    w = dx.insns(coff)
    if expect_first_opcode is not None and (w[0] & 0xFF) != expect_first_opcode:
        raise RuntimeError(
            f"{label}: unexpected first opcode {w[0] & 0xFF:#x} (expected {expect_first_opcode:#x})"
        )
    if expect_head_units is not None and len(insns) != expect_head_units:
        raise RuntimeError(f"{label}: patch len {len(insns)} != expected width {expect_head_units}")
    b = bytearray(dex)
    struct.pack_into(f"<{len(insns)}H", b, coff + 16, *insns)
    if log_fn:
        log_fn("info", f"  [PATCH] {label}: {cls_desc}->{meth_name} @ {coff + 16:#x} ({len(insns)} units)")
    return bytes(b)


def _patch_method_uoff(
    dx_cls,
    dex: bytes,
    cls_desc: str,
    meth_name: str,
    exp_len: int,
    uoff: int,
    old_w: tuple[int, ...],
    new_w: tuple[int, ...],
    label: str,
    wildcard_last: bool = False,
    log_fn: Callable[[str, str], None] | None = None,
) -> bytes:
    dx = dx_cls(dex)
    hits = [coff for n, coff in dx.class_methods(cls_desc) if n == meth_name]
    if len(hits) != 1:
        raise RuntimeError(f"{label}: expected 1 hit for {cls_desc}->{meth_name}, got {len(hits)}")
    coff = hits[0]
    w = tuple(dx.insns(coff))
    if len(w) != exp_len:
        raise RuntimeError(f"{label}: len {len(w)} != {exp_len}")
    cur = w[uoff : uoff + len(old_w)]
    matched = cur[:-1] == old_w[:-1] if wildcard_last else cur == old_w
    if not matched:
        raise RuntimeError(f"{label}: unexpected insns {[hex(x) for x in cur]} != {[hex(x) for x in old_w]}")
    b = bytearray(dex)
    off = coff + 16 + uoff * 2
    struct.pack_into(f"<{len(new_w)}H", b, off, *new_w)
    if log_fn:
        log_fn("info", f"  [PATCH] {label}: {cls_desc}->{meth_name} @ {off:#x}")
    return bytes(b)


def _patch_color_mode(dex: bytes, log_fn: Callable[[str, str], None] | None = None) -> bytes:
    b = bytearray(dex)
    sites = [
        ("301 keep", bytes.fromhex("13042d01"), None),
        ("303->256", bytes.fromhex("13032f01"), 256),
        ("307->256", bytes.fromhex("13013301"), 256),
    ]
    for label, pat, new_val in sites:
        i = b.find(pat)
        if i == -1 or b.find(pat, i + 1) != -1:
            raise RuntimeError(f"stage31: colorMode pattern {label} not unique")
        if new_val is not None:
            b[i + 2 : i + 4] = struct.pack("<H", new_val)
        if log_fn:
            log_fn("info", f"  [PATCH] stage31: colorMode {label} @ {i:#x}")
    return bytes(b)


def _append_sepolicy_dontaudit(tree_root: Path, log_fn: Callable[[str, str], None] | None = None) -> None:
    """Append harmless SELinux dontaudit rules to system_ext_sepolicy.cil and refresh mapping hashes."""
    se_dir = tree_root / "system_ext/etc/selinux"
    map_p = se_dir / "mapping/202604.cil"
    if not se_dir.is_dir():
        return
    map_bytes = map_p.read_bytes() if map_p.is_file() else b""
    rules = (
        "(dontaudit system_server vendor_tcmd (unix_stream_socket (connectto)))",
        "(dontaudit crash_dump init (process (ptrace)))",
        "(dontaudit vendor_hal_perf_default priv_app (dir (search getattr open read)))",
    )
    updated = 0
    for cil_name, sha_name in (
        ("system_ext_sepolicy.cil", "system_ext_sepolicy_and_mapping.sha256"),
        ("system_ext_sepolicy_debug.cil", "system_ext_sepolicy_and_mapping_debug.sha256"),
    ):
        cil_p = se_dir / cil_name
        if not cil_p.is_file():
            continue
        txt = cil_p.read_text(encoding="utf-8", errors="replace")
        missing = [r for r in rules if r not in txt]
        if missing:
            hdr = "" if "; GT2 Pro port: silence harmless recurring SELinux denials" in txt else "\n; GT2 Pro port: silence harmless recurring SELinux denials in dmesg"
            cil_p.write_text(txt.rstrip("\n") + hdr + "\n" + "\n".join(missing) + "\n", encoding="utf-8")
            updated += 1
        if map_bytes:
            h = hashlib.sha256(cil_p.read_bytes() + map_bytes).hexdigest()
            (se_dir / sha_name).write_text(h + "\n", encoding="utf-8")
    if log_fn and updated:
        log_fn("info", f"  [SELINUX] Added dontaudit rules ({updated} CIL file(s))")


def _write_zip_with_replacements(src_jar: Path, dst_jar: Path, repl: dict[str, bytes]) -> None:
    with zipfile.ZipFile(src_jar, "r") as zin, zipfile.ZipFile(dst_jar, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = repl.get(info.filename, zin.read(info.filename))
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)


# ---------------------------------------------------------------------------
# Staged Pipeline Runner
# ---------------------------------------------------------------------------

class PortBuilderJob:
    def __init__(
        self,
        stock_path: str | None = None,
        donor_path: str | None = None,
        base_port_path: str = DEFAULT_BASE_PORT_PATH,
        work_dir: str = DEFAULT_WORK_DIR,
        output_zip: str = DEFAULT_OUTPUT_ZIP,
        options: dict[str, Any] | None = None,
        on_log: Callable[[str, str], None] | None = None,
        on_status: Callable[[dict[str, Any]], None] | None = None,
        kernel_path: str | None = None,
        recovery_path: str | None = None,
        colorlab_path: str | None = None,
        pui_installer_path: str | None = None,
        camera_libs_zip: str | None = None,
        camera_apk_path: str | None = None,
    ) -> None:
        self.job_id = uuid_mod.uuid4().hex[:10]
        latest = resolve_latest_defaults()
        s_stock = latest["stock_path"] if stock_path is None else stock_path
        s_donor = latest["donor_path"] if donor_path is None else donor_path
        s_kernel = latest["kernel_path"] if kernel_path is None else kernel_path
        s_rec = latest["recovery_path"] if recovery_path is None else recovery_path
        s_cl = latest["colorlab_path"] if colorlab_path is None else colorlab_path
        s_pui = latest["pui_installer_path"] if pui_installer_path is None else pui_installer_path
        s_cam_libs = latest["camera_libs_zip"] if camera_libs_zip is None else camera_libs_zip
        s_cam_apk = latest["camera_apk_path"] if camera_apk_path is None else camera_apk_path

        self._raw_paths = {
            "stock": s_stock,
            "donor": s_donor,
            "kernel": s_kernel,
            "recovery": s_rec,
            "colorlab": s_cl,
            "pui": s_pui,
            "cam_libs": s_cam_libs,
            "cam_apk": s_cam_apk,
        }
        self.stock_path = Path(s_stock) if (s_stock or "").strip() else Path("/nonexistent_stock_unset")
        self.donor_path = Path(s_donor) if (s_donor or "").strip() else Path("/nonexistent_donor_unset")
        self.base_port_path = Path(base_port_path or DEFAULT_BASE_PORT_PATH)
        self.kernel_path = Path(s_kernel) if (s_kernel or "").strip() else Path("/nonexistent_kernel_unset")
        self.recovery_path = Path(s_rec) if (s_rec or "").strip() else Path("/nonexistent_recovery_unset")
        self.colorlab_path = Path(s_cl) if (s_cl or "").strip() else Path("/nonexistent_colorlab_unset")
        self.pui_installer_path = Path(s_pui) if (s_pui or "").strip() else Path("/nonexistent_pui_unset")
        self.camera_libs_zip = Path(s_cam_libs) if (s_cam_libs or "").strip() else Path("/nonexistent_camlibs_unset")
        self.camera_apk_path = Path(s_cam_apk) if (s_cam_apk or "").strip() else None
        self.work_dir = Path(work_dir or DEFAULT_WORK_DIR)
        self.output_zip = Path(output_zip or DEFAULT_OUTPUT_ZIP)

        merged_opts = dict(DEFAULT_OPTIONS)
        if options:
            for k in merged_opts:
                if k in options:
                    merged_opts[k] = bool(options[k])
        self.options = merged_opts

        self._on_log = on_log
        self._on_status = on_status
        self._cancel_event = threading.Event()
        self._proc_lock = threading.Lock()
        self._current_proc: subprocess.Popen[str] | None = None
        self._state_lock = threading.Lock()

        self._state: dict[str, Any] = {
            "running": False,
            "job_id": self.job_id,
            "step": "",
            "percent": 0,
            "steps": [{"id": s["id"], "title": s["title"], "status": "pending"} for s in PIPELINE_STEPS],
            "super_used": 0,
            "super_limit": SUPER_GROUP_LIMIT,
            "preflight": [],
            "output_zip": str(self.output_zip),
            "error": None,
            "dry_run": self.options["dry_run"],
        }

    def snapshot(self) -> dict[str, Any]:
        with self._state_lock:
            return {
                **self._state,
                "steps": [dict(s) for s in self._state["steps"]],
                "preflight": [dict(p) for p in self._state["preflight"]],
            }

    def _emit_status(self) -> None:
        if self._on_status:
            self._on_status(self.snapshot())

    def log(self, level: str, message: str) -> None:
        if self._on_log:
            self._on_log(level, message)

    def _check_cancel(self) -> None:
        if self._cancel_event.is_set():
            raise BuildCancelled("Build cancelled by user")

    def cancel(self) -> bool:
        self._cancel_event.set()
        with self._proc_lock:
            proc = self._current_proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
            except OSError:
                pass
        return True

    def _set_step(self, step_id: str, status: str, percent: int | None = None) -> None:
        with self._state_lock:
            self._state["step"] = step_id
            if percent is not None:
                self._state["percent"] = percent
            for s in self._state["steps"]:
                if s["id"] == step_id:
                    s["status"] = status
                    break
        self._emit_status()

    def _run_cmd(self, cmd: list[str], cwd: Path | None = None) -> str:
        self._check_cancel()
        self.log("debug", f"  $ {' '.join(cmd)}")
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd) if cwd else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        with self._proc_lock:
            self._current_proc = proc

        lines: list[str] = []
        try:
            assert proc.stdout is not None
            for raw in proc.stdout:
                self._check_cancel()
                line = raw.rstrip("\r\n")
                if line:
                    lines.append(line)
                    if len(lines) <= 40 or line.startswith(("[", "Error", "WARN", "FAIL")):
                        self.log("debug", f"    {line}")
            rc = proc.wait()
        finally:
            with self._proc_lock:
                self._current_proc = None

        self._check_cancel()
        if rc != 0:
            tail = "\n".join(lines[-20:])
            raise RuntimeError(f"Command failed (exit {rc}): {' '.join(cmd)}\n{tail}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Pipeline Stages
    # ------------------------------------------------------------------

    def _stage_validate(self) -> dict[str, Any]:
        self._set_step("validate", "running", 5)
        mode = "DRY-RUN" if self.options["dry_run"] else "FULL BUILD"
        self.log("info", f"=== Stage 1/7: Validate Inputs & Disk Space ({mode}) ===")
        if self.options.get("auto_fetch_github", False) and not self.options.get("dry_run", False):
            self.log("info", "  [GITHUB] Auto-fetching latest PUI Installer from GitHub...")
            gh = fetch_github_release("pui_installer")
            if gh.get("ok") and gh.get("path"):
                self.pui_installer_path = Path(gh["path"])
                self._raw_paths["pui"] = str(gh["path"])
                self.log("info", f"  [GITHUB] Updated PUI Installer -> {self.pui_installer_path.name} ({gh.get('tag', '')})")
            else:
                self.log("warn", f"  [GITHUB] Offline/skip ({gh.get('error', 'n/a')}) — using local {self.pui_installer_path.name}")
        info = inspect_inputs(
            self._raw_paths["stock"],
            self._raw_paths["donor"],
            str(self.work_dir),
            str(self.base_port_path),
            self._raw_paths["kernel"],
            self._raw_paths["recovery"],
            self._raw_paths["colorlab"],
            self._raw_paths["pui"],
            self._raw_paths["cam_libs"],
            self._raw_paths["cam_apk"],
            options=self.options,
        )
        donor = info["donor_info"]
        stock = info["stock_info"]
        self.log(
            "info",
            f"  Donor   : {donor['path']} ({donor['kind']}, OS={donor['display_os_version'] or 'unknown'}, "
            f"OTA={donor['ota_version'] or 'n/a'}, Patch={donor['security_patch'] or 'n/a'})",
        )
        self.log(
            "info",
            f"  Kernel  : {self.kernel_path} ({info['kernel_info']['detail']})",
        )
        self.log(
            "info",
            f"  Recovery: {self.recovery_path} ({info['recovery_info']['detail']})",
        )
        self.log(
            "info",
            f"  Stock   : {'REQUIRED' if info['stock_required'] else 'OPTIONAL (all 11 ready partitions present)'} — {stock['path']}",
        )
        self.log(
            "info",
            f"  Disk  : {info['disk_free_gb']} GiB free / {info['disk_total_gb']} GiB on {info['disk_path']}",
        )
        for w in info["warnings"]:
            self.log("warn", f"  [WARN] {w}")
        if not info["ok"]:
            raise RuntimeError("Input validation failed: " + "; ".join(info["warnings"]))
        if not self.options["dry_run"] and info["disk_free_gb"] < 15.0:
            raise RuntimeError(
                f"Insufficient disk space on {info['disk_path']}: {info['disk_free_gb']} GiB free (need >= 15 GiB)"
            )
        self._set_step("validate", "done", 12)
        return info

    def _stage_extract_donor(self, inspect_res: dict[str, Any]) -> tuple[Path, Path]:
        self._set_step("extract_donor", "running", 15)
        self.log("info", "=== Stage 2/7: Extract Donor OTA / Partition Images ===")
        donor = inspect_res["donor_info"]

        if self.options["dry_run"]:
            if donor["kind"] == "zip":
                self.log("info", f"  [DRY-RUN] Verified payload.bin in {self.donor_path.name} ({donor['size_gb']} GiB)")
            else:
                self.log("info", f"  [DRY-RUN] Verified {donor['image_count']} donor .img files in {self.donor_path}")
            self._set_step("extract_donor", "done", 28)
            return self.donor_path, self.base_port_path / "30_tree"

        self.work_dir.mkdir(parents=True, exist_ok=True)
        tree_dir = self.work_dir / "tree"
        if donor["kind"] == "zip":
            donor_imgs = self.work_dir / "donor_images"
            donor_imgs.mkdir(parents=True, exist_ok=True)
            stamp_file = donor_imgs / ".donor_stamp.json"
            zip_stat = self.donor_path.stat()
            cur_sig = {
                "source_name": self.donor_path.name,
                "source_size": zip_stat.st_size,
                "parts": list(DONOR_EXTRACT_PARTS),
            }

            reuse_ok = False
            if self.options.get("reuse_extracted_donor", True):
                all_valid = True
                for part in DONOR_EXTRACT_PARTS:
                    p_img = donor_imgs / f"{part}.img"
                    if not p_img.is_file() or p_img.stat().st_size == 0:
                        all_valid = False
                        break
                    ok_hdr, _, _ = _validate_img_header(part, p_img)
                    if not ok_hdr:
                        all_valid = False
                        break
                if all_valid:
                    if stamp_file.is_file():
                        try:
                            saved_sig = json.loads(stamp_file.read_text(encoding="utf-8"))
                            if (
                                saved_sig.get("source_name") == cur_sig["source_name"]
                                and saved_sig.get("source_size") == cur_sig["source_size"]
                            ):
                                reuse_ok = True
                        except Exception:
                            reuse_ok = False
                    else:
                        reuse_ok = True
                        stamp_file.write_text(json.dumps(cur_sig, indent=2), encoding="utf-8")

            if reuse_ok:
                self.log(
                    "info",
                    f"  [SMART REUSE] Verified {len(DONOR_EXTRACT_PARTS)}/{len(DONOR_EXTRACT_PARTS)} valid donor .img files in {donor_imgs} — skipping payload-dumper-go!",
                )
            else:
                for old_f in list(donor_imgs.glob("*.img")):
                    old_f.unlink(missing_ok=True)
                stamp_file.unlink(missing_ok=True)
                self.log("info", f"  Extracting {len(DONOR_EXTRACT_PARTS)} partitions via payload-dumper-go ({CPU_THREADS} threads)...")
                self._run_cmd([
                    str(TOOLS_BIN / "payload-dumper-go"),
                    "-c", str(CPU_THREADS),
                    "-p", ",".join(DONOR_EXTRACT_PARTS),
                    "-o", str(donor_imgs),
                    str(self.donor_path),
                ])
                stamp_file.write_text(json.dumps(cur_sig, indent=2), encoding="utf-8")
        else:
            donor_imgs = self.donor_path
            self.log("info", f"  [SMART REUSE] Verifying pre-extracted donor images directory: {donor_imgs}")
            for part in DONOR_EXTRACT_PARTS:
                p_img = donor_imgs / f"{part}.img"
                if not p_img.is_file():
                    raise RuntimeError(f"Missing pre-extracted donor image: {p_img}")
                ok_hdr, detail, _ = _validate_img_header(part, p_img)
                if not ok_hdr:
                    raise RuntimeError(f"Corrupt pre-extracted donor image {part}.img: {detail}")
            self.log("info", f"  [SMART REUSE] All {len(DONOR_EXTRACT_PARTS)} pre-extracted donor images verified OK!")

        if tree_dir.exists():
            shutil.rmtree(tree_dir)
        (tree_dir / "config").mkdir(parents=True, exist_ok=True)

        # Extract all 7 EROFS partitions in parallel to saturate all CPU cores
        parts_list = list(REPACK_UUIDS.keys())
        for part in parts_list:
            img = donor_imgs / f"{part}.img"
            if not img.is_file():
                raise RuntimeError(f"Missing donor partition image: {img}")

        max_extract_workers = min(len(parts_list), CPU_THREADS)
        self.log("info", f"  Extracting {len(parts_list)} EROFS partitions in parallel ({max_extract_workers} workers)...")

        def _extract_one(part_name: str) -> str:
            self._check_cancel()
            img = donor_imgs / f"{part_name}.img"
            self._run_cmd([str(TOOLS_BIN / "extract.erofs"), "-i", str(img), "-x", "-o", str(tree_dir)])
            return part_name

        done_cnt = 0
        with ThreadPoolExecutor(max_workers=max_extract_workers) as pool:
            futs = {pool.submit(_extract_one, p): p for p in parts_list}
            for fut in as_completed(futs):
                part_done = fut.result()
                done_cnt += 1
                self.log("info", f"  [{done_cnt}/{len(parts_list)}] Extracted {part_done}.img")
                self._set_step("extract_donor", "running", 15 + int(done_cnt * 13 / len(parts_list)))

        self._set_step("extract_donor", "done", 28)
        return donor_imgs, tree_dir

    def _stage_patch_system(self, donor_imgs: Path) -> Path:
        self._set_step("patch_system", "running", 30)
        self.log("info", "=== Stage 3/7: Patch system.img (DEX & fs-verity) ===")
        scripts_dir = self.base_port_path / "scripts"
        s31 = _load_v2_mod(scripts_dir, "s31", "stage31_system_patch.py")
        s92 = _load_v2_mod(scripts_dir, "s92", "stage92_contextualsearch.py")

        if self.options["dry_run"]:
            self.log("info", "  [DRY-RUN] Verified stage31_system_patch.py & stage92_contextualsearch.py loaded OK")
            self.log(
                "info",
                f"  [DRY-RUN] Planned patches: ContextualSearch, AutoBrightness, SignaturePerm, "
                f"ScreenLayout, DPI480, ColorMode"
                + (", FLAG_SECURE bypass" if self.options["unlock_flag_secure"] else "")
                + (", Per-App Identity Spoof (framework.jar)" if self.options.get("enable_per_app_identity_spoof", True) else ""),
            )
            self._set_step("patch_system", "done", 45)
            return self.work_dir / "patches/system.img"

        donor_sys = donor_imgs / "system.img"
        if not donor_sys.is_file():
            raise RuntimeError(f"Missing donor system.img: {donor_sys}")
        out_sys = self.work_dir / "patches/system.img"
        out_sys.parent.mkdir(parents=True, exist_ok=True)

        sys_uuid = _img_uuid(donor_sys)
        self.log("info", f"  Donor system.img UUID: {sys_uuid}")

        with tempfile.TemporaryDirectory(prefix="pb_sys_", dir=str(self.work_dir)) as td_s:
            td = Path(td_s)
            tree = td / "tree"
            tree.mkdir()
            self._run_cmd([str(TOOLS_BIN / "extract.erofs"), "-i", str(donor_sys), "-x", "-o", str(tree)])
            src_root = tree / "system" if (tree / "system/system/framework").is_dir() else tree
            fw = src_root / "framework" if (src_root / "framework").is_dir() else src_root / "system/framework"
            cfg = tree / "config"

            # 1. services.jar
            s_jar = fw / "services.jar"
            if not s_jar.is_file():
                raise RuntimeError(f"services.jar not found under {fw}")
            with zipfile.ZipFile(s_jar, "r") as zf:
                d2 = zf.read("classes2.dex")
                d2 = _patch_method_head(
                    s92.Dex, d2,
                    "Lcom/android/server/contextualsearch/ContextualSearchManagerService;",
                    "enforcePermission", (0x000E, 0x0000, 0x0000), "stage92",
                    expect_first_opcode=0x6E, expect_head_units=3, log_fn=self.log,
                )
                d2 = _patch_method_head(
                    s92.Dex, d2,
                    "Lcom/android/server/display/AutomaticBrightnessController$ShortTermModel;",
                    "set", (0x000E, 0x0000), "stage93",
                    expect_first_opcode=0x59, expect_head_units=2, log_fn=self.log,
                )
                d3 = _patch_method_head(
                    s92.Dex, zf.read("classes3.dex"),
                    "Lcom/android/server/permission/access/permission/AppIdPermissionPolicy;",
                    "shouldGrantPermissionBySignature", (0x1012, 0x000F), "stage121",
                    expect_first_opcode=0x08, expect_head_units=2, log_fn=self.log,
                )
                d4 = zf.read("classes4.dex")
                d4 = _patch_method_uoff(
                    s92.Dex, d4,
                    "Lcom/android/server/wm/WindowContainer;",
                    "computeScreenLayout", 15, 0x00, (0x03DD, 0x3F03), (0x0313, 0x0022), "stage98",
                    log_fn=self.log,
                )
                d4 = _patch_method_uoff(
                    s92.Dex, d4,
                    "Lcom/android/server/wm/DisplayContent;",
                    "setForcedDensity", 134, 0x77,
                    (0x0533, 0x0003, 0x0512), (0x0533, 0x0003, 0x0000), "stage114-svc",
                    log_fn=self.log,
                )
                if self.options["unlock_flag_secure"]:
                    d4 = _patch_method_head(
                        s92.Dex, d4,
                        "Lcom/android/server/wm/WindowState;",
                        "isSecureLocked", (0x0012, 0x000F), "stage127",
                        expect_first_opcode=0x54, expect_head_units=2, log_fn=self.log,
                    )

            d2 = s92.refresh_dex(d2)
            d3 = s92.refresh_dex(d3)
            d4 = s92.refresh_dex(d4)
            if not (s92.dex_valid(d2) and s92.dex_valid(d3) and s92.dex_valid(d4)):
                raise RuntimeError("DEX checksum validation failed for services.jar")

            patched_s = td / "services_patched.jar"
            _write_zip_with_replacements(s_jar, patched_s, {"classes2.dex": d2, "classes3.dex": d3, "classes4.dex": d4})
            shutil.copyfile(patched_s, s_jar)
            (fw / "services.jar.fsv_meta").write_bytes(s31.build_meta(s_jar.read_bytes()))

            # 2. oplus-services.jar
            o_jar = fw / "oplus-services.jar"
            if not o_jar.is_file():
                raise RuntimeError(f"oplus-services.jar not found under {fw}")
            with zipfile.ZipFile(o_jar, "r") as zf:
                od1 = _patch_color_mode(zf.read("classes.dex"), log_fn=self.log)
                bhl_mod = _load_v2_mod(scripts_dir / "tools", "patch_battery_hal_loop", "patch_battery_hal_loop.py")
                od1 = bhl_mod.patch_battery_hal_dex(od1, log_fn=self.log)
                od3 = zf.read("classes3.dex")
                od3 = _patch_method_uoff(
                    s92.Dex, od3,
                    "Lcom/android/server/wm/OplusResolutionSwitchImpl;",
                    "getDensityForResolution", 66, 0x00,
                    (0x0438, 0x0041), (0x040F, 0x0000), "stage114-ops1",
                    log_fn=self.log,
                )
                od3 = _patch_method_uoff(
                    s92.Dex, od3,
                    "Lcom/android/server/wm/OplusResolutionSwitchImpl;",
                    "adjustDensityForUser", 297, 0xA0,
                    (0x0C0A, 0xB252, 0x0000), (0x0C0A, 0x0C0F, 0x0000), "stage114-ops2",
                    wildcard_last=True, log_fn=self.log,
                )
                od3 = _patch_method_uoff(
                    s92.Dex, od3,
                    "Lcom/android/server/wm/DisplayContentExtImpl;",
                    "setForcedDisplayInfoForWmSize", 96, 0x4C,
                    (0x0533, 0x0003, 0x0512), (0x0533, 0x0003, 0x0000), "stage114-ops3",
                    log_fn=self.log,
                )

            od1 = s92.refresh_dex(od1)
            od3 = s92.refresh_dex(od3)
            if not (s92.dex_valid(od1) and s92.dex_valid(od3)):
                raise RuntimeError("DEX checksum validation failed for oplus-services.jar")

            patched_o = td / "oplus-services_patched.jar"
            _write_zip_with_replacements(o_jar, patched_o, {"classes.dex": od1, "classes3.dex": od3})
            shutil.copyfile(patched_o, o_jar)
            (fw / "oplus-services.jar.fsv_meta").write_bytes(s31.build_meta(o_jar.read_bytes()))

            # 3. framework.jar (Per-App Device Identity Spoofing)
            if self.options.get("enable_per_app_identity_spoof", True):
                fw_jar = fw / "framework.jar"
                if fw_jar.is_file():
                    ps_mod = _load_v2_mod(scripts_dir / "tools/propspoof", "patch_framework_propspoof", "patch_framework_propspoof.py")
                    ps_mod.patch_framework_jar(fw_jar, log_fn=self.log)
                    (fw / "framework.jar.fsv_meta").write_bytes(s31.build_meta(fw_jar.read_bytes()))

            # 4. subsystem-framework.jar (silence infinite ISubsysRadio waitForService retry spam)
            sf_jar = fw / "subsystem-framework.jar"
            if sf_jar.is_file():
                with zipfile.ZipFile(sf_jar, "r") as zf:
                    sf_d1 = _patch_method_head(
                        s92.Dex, zf.read("classes.dex"),
                        "Lcom/oplus/internal/ClientMessengerHelper$1;",
                        "run", (0x000E, 0x0000), "subsys_radio_nospam",
                        expect_first_opcode=0x54, expect_head_units=2, log_fn=self.log,
                    )
                sf_d1 = s92.refresh_dex(sf_d1)
                if not s92.dex_valid(sf_d1):
                    raise RuntimeError("DEX checksum validation failed for subsystem-framework.jar")
                patched_sf = td / "subsystem-framework_patched.jar"
                _write_zip_with_replacements(sf_jar, patched_sf, {"classes.dex": sf_d1})
                shutil.copyfile(patched_sf, sf_jar)
                if (fw / "subsystem-framework.jar.fsv_meta").is_file():
                    (fw / "subsystem-framework.jar.fsv_meta").write_bytes(s31.build_meta(sf_jar.read_bytes()))

            for arch_oat in (fw / "oat/arm64", fw / "oat/arm"):
                if arch_oat.is_dir():
                    for pat in ("services.*", "oplus-services.*", "framework.*", "subsystem-framework.*"):
                        for f in list(arch_oat.glob(pat)):
                            f.unlink()

            tmp_img = td / "system_new.img"
            self._run_cmd([
                str(TOOLS_BIN / "mkfs.erofs"), "-d2", "-zlz4hc,12", "-C", "16384", "-T", s31.SYSTEM_TS,
                f"--workers={CPU_THREADS}",
                "-U", sys_uuid,
                f"--fs-config-file={cfg / 'system_fs_config'}",
                f"--file-contexts={cfg / 'system_file_contexts'}",
                str(tmp_img), str(src_root),
            ])
            self._run_cmd([str(TOOLS_BIN / "fsck.erofs"), str(tmp_img)])
            shutil.move(str(tmp_img), str(out_sys))
            self.log("info", f"  [DONE] Patched system.img ({out_sys.stat().st_size / 1024**2:.1f} MiB, fsck PASS)")

        self._set_step("patch_system", "done", 45)
        return out_sys

    def _stage_prepare_trees(self, tree_dir: Path, inspect_res: dict[str, Any]) -> None:
        self._set_step("prepare_trees", "running", 48)
        self.log("info", "=== Stage 4/7: Prepare OS Partition Trees ===")
        old_tree = self.base_port_path / "30_tree"
        scripts_dir = self.base_port_path / "scripts"
        donor_ver = inspect_res["donor_info"].get("display_os_version") or "17.0.2"
        sec_patch = inspect_res["donor_info"].get("security_patch") or "2026-12-01"

        if self.options["dry_run"]:
            self.log("info", f"  [DRY-RUN] Base port tree: {old_tree}")
            self.log("info", f"  [DRY-RUN] Target version: {donor_ver} (security patch {sec_patch})")
            enabled = [k for k, v in self.options.items() if v and k != "dry_run"]
            self.log("info", f"  [DRY-RUN] Active patch toggles: {', '.join(enabled)}")
            self._set_step("prepare_trees", "done", 65)
            return

        s127 = _load_v2_mod(scripts_dir, "s127", "stage127_unlock_features.py")
        s128 = _load_v2_mod(scripts_dir, "s128", "stage128_ai_unirender_fixes.py")
        s91 = _load_v2_mod(scripts_dir, "s91", "stage91_softap_patch.py")

        adoption_keys = (
            "sf_no_unsignaled_latch",
            "disable_unsupported_idle_maint",
            "bt_audio_sharing",
            "enable_dual_wifi",
            "enable_never_screen_timeout",
            "runtime_kswapd_ui_aot_privacy",
            "enable_gallery_ai_full",
            "enable_app_market_sau_updates",
            "patch_contacts_boot_crash",
            "patch_oshare_and_wallpapers",
            "patch_cts_600ms_and_launcher",
            "enable_themestore_region_fix",
            "enable_per_app_identity_spoof",
        )
        active_adoptions = [k for k in adoption_keys if self.options.get(k, True)]
        self.log(
            "info",
            f"  [PIPA] Active adoptions: {', '.join(active_adoptions) if active_adoptions else 'none'}",
        )

        # 1. my_stock
        self.log("info", "  [1/6] Preparing my_stock...")
        # Promote donor del-app/OppoWeather2 -> priv-app/OppoWeather2 BEFORE debloating del-app/
        w_dst = tree_dir / "my_stock/priv-app/OppoWeather2"
        w_del = tree_dir / "my_stock/del-app/OppoWeather2"
        if w_del.is_dir():
            if w_dst.exists():
                shutil.rmtree(w_dst)
            shutil.move(str(w_del), str(w_dst))
        elif not w_dst.exists() and (old_tree / "my_stock/priv-app/OppoWeather2").is_dir():
            _copy_any(old_tree / "my_stock/priv-app/OppoWeather2", w_dst)
        # Extract native arm64-v8a .so libs (e.g. libprivate-constants-v3.so) so priv-app OppoWeather2 never crashes
        w_apk = w_dst / "OppoWeather2.apk"
        if w_apk.is_file():
            w_lib64 = w_dst / "lib/arm64"
            w_lib64.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(w_apk, "r") as wzf:
                extracted_w = 0
                for zn in wzf.namelist():
                    if zn.startswith("lib/arm64-v8a/") and zn.endswith(".so"):
                        so_name = Path(zn).name
                        with wzf.open(zn) as src_so, (w_lib64 / so_name).open("wb") as dst_so:
                            shutil.copyfileobj(src_so, dst_so)
                        extracted_w += 1
            if extracted_w:
                self.log("info", f"  [WEATHER] Extracted {extracted_w} arm64 native libs for OppoWeather2")

        always_remove_stock = {
            "KeKeUserCenterMember",  # My OnePlus (com.oneplus.member)
            "heytapbook",            # Books
            "HeytapBook",
            "RemoteControl",         # IR Remote (GT2 Pro has no IR blaster)
            "ConsumerIRApp",
        }
        for sub in ("app", "priv-app", "del-app"):
            old_d = old_tree / "my_stock" / sub
            new_d = tree_dir / "my_stock" / sub
            if new_d.is_dir():
                old_names = {p.name for p in old_d.iterdir() if p.is_dir()} if old_d.is_dir() else set()
                old_names -= always_remove_stock
                if sub == "priv-app":
                    old_names.add("OppoWeather2")
                    if self.options.get("enable_app_market_sau_updates", True):
                        old_names.add("KeKeMarket")
                if sub == "app" and self.options["unblock_ai_apps"]:
                    old_names.add("AIMemory")
                if sub == "del-app" and self.options.get("enable_themestore_region_fix", False):
                    old_names.add("KeKeThemeSpace")
                for p in sorted(new_d.iterdir()):
                    if p.is_dir() and (p.name not in old_names or p.name in always_remove_stock):
                        shutil.rmtree(p)

        sysapps = _load_v2_mod(scripts_dir / "tools", "patch_system_apps", "patch_system_apps.py")
        if self.options.get("enable_themestore_region_fix", False):
            ts_del = tree_dir / "my_stock/del-app/KeKeThemeSpace"
            ts_app = tree_dir / "my_stock/app/KeKeThemeSpace"
            if ts_del.is_dir():
                if ts_app.exists():
                    shutil.rmtree(ts_app)
                ts_app.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(ts_del), str(ts_app))
            elif not ts_app.exists() and (old_tree / "my_stock/del-app/KeKeThemeSpace").is_dir():
                _copy_any(old_tree / "my_stock/del-app/KeKeThemeSpace", ts_app)
            if (ts_app / "KeKeThemeSpace.apk").is_file():
                sysapps.patch_themestore_region(ts_app / "KeKeThemeSpace.apk", log_fn=self.log)

        weather_perm = old_tree / "my_stock/etc/permissions/privapp-permissions-com.coloros.weather2.xml"
        if weather_perm.is_file():
            _copy_any(weather_perm, tree_dir / "my_stock/etc/permissions/privapp-permissions-com.coloros.weather2.xml")
        if (old_tree / "my_stock/del-app/SukiSUNova").is_dir() and not (tree_dir / "my_stock/del-app/SukiSUNova").exists():
            _copy_any(old_tree / "my_stock/del-app/SukiSUNova", tree_dir / "my_stock/del-app/SukiSUNova")

        # Restore Realme stock common extend features XML
        rm_feat_src = old_tree / "my_stock/etc/extension/realme_stock_app_common_extend_features.xml"
        if not rm_feat_src.is_file():
            rm_feat_src = self.stock_path / "my_stock/etc/extension/realme_stock_app_common_extend_features.xml"
        if rm_feat_src.is_file():
            _copy_any(rm_feat_src, tree_dir / "my_stock/etc/extension/realme_stock_app_common_extend_features.xml")

        # Unlock Gallery AI Photo Editor flags + EU uxdesign hosts + disable Breeno launcher entry
        ms_app_xml = tree_dir / "my_stock/etc/extension/com.oplus.app-features.xml"
        ms_updates: dict[str, str] = {
            "com.oplus.uxdesign.icons.host": "String:https://gui-server-eu.allawnos.com",
            "com.oplus.uxdesign.language.host": "String:https://lang-server-eu.allawnos.com",
            "com.oplus.uxdesign.uxcolor.host": "String:https://globalcolor-service-eu.allawnos.com",
            "com.android.launcher.INDICATOR_BREENO_ENTRY_ENABLE": "boolean:false",
        }
        if self.options.get("enable_gallery_ai_full", True):
            ms_updates.update(GALLERY_AI_FULL_FEATURES)
        else:
            ms_updates.update(GALLERY_AI_BASELINE_FEATURES)
            _remove_app_features(ms_app_xml, GALLERY_AI_EXTRA_KEYS)
        _upsert_app_features(ms_app_xml, ms_updates)

        # Remove 141 MB disabled Omoji.opex
        omoji_opex = tree_dir / "my_stock/opex/Omoji.opex"
        if omoji_opex.exists():
            omoji_opex.unlink()

        # Replace OP16 ThermalServiceConfig with GT2/v2 thermal config
        therm_src = old_tree / "my_stock/etc/ThermalServiceConfig/sys_thermal_config.xml"
        if therm_src.is_file():
            _copy_any(therm_src, tree_dir / "my_stock/etc/ThermalServiceConfig/sys_thermal_config.xml")

        s127.patch_lightfeature_shade(tree_dir, check_only=False)
        if self.options["unblock_ai_apps"]:
            s128.patch_app_v2(tree_dir, check_only=False)
            s128.patch_my_stock_features(tree_dir, check_only=False)

        if self.options.get("patch_contacts_boot_crash", False):
            sysapps.patch_contacts_preinflate(
                tree_dir / "my_stock/priv-app/Contacts/Contacts.apk", log_fn=self.log
            )
        if self.options.get("patch_oshare_and_wallpapers", True):
            sysapps.patch_oshare_tee(
                tree_dir / "my_stock/priv-app/OShare/OShare.apk", log_fn=self.log
            )
            sysapps.patch_wallpapers_blur_entry(
                tree_dir / "my_stock/priv-app/Wallpapers/Wallpapers.apk", log_fn=self.log
            )

        # 2. my_manifest
        self._check_cancel()
        self.log("info", "  [2/6] Preparing my_manifest...")
        _set_props(tree_dir / "my_manifest/build.prop", {
            "ro.product.brand": "realme",
            "ro.product.vendor.brand": "realme",
            "ro.product.odm.brand": "realme",
            "ro.product.bootimage.brand": "realme",
            "ro.product.manufacturer": "realme",
            "ro.product.vendor.manufacturer": "realme",
            "ro.product.odm.manufacturer": "realme",
            "ro.product.bootimage.manufacturer": "realme",
            "ro.product.model": "RMX3301",
            "ro.product.vendor.model": "RMX3301",
            "ro.product.odm.model": "RMX3301",
            "ro.product.bootimage.model": "RMX3301",
            "ro.product.name": "RMX3301",
            "ro.product.vendor.name": "RMX3301",
            "ro.product.odm.name": "RMX3301",
            "ro.product.bootimage.name": "RMX3301",
            "ro.build.product": "RMX3301",
            "ro.product.device": "RED8ACL1",
            "ro.product.vendor.device": "RED8ACL1",
            "ro.product.odm.device": "RED8ACL1",
            "ro.product.bootimage.device": "RED8ACL1",
            "ro.product.first_api_level": "31",
            "ro.oplus.image.my_product.type": "216AC",
            "ro.oplus.market.name": "Realme GT2 pro",
            "ro.oplus.market.enname": "Realme GT2 pro",
            "ro.vendor.oplus.market.name": "Realme GT2 pro",
            "ro.vendor.oplus.market.enname": "Realme GT2 pro",
            "ro.oplus.image.my_region.type": "EUEX_all",
            "ro.build.display.id": f"RMX3301_{donor_ver}(Dev_Eslam)",
            "ro.build.display.id.show": f"RMX3301_{donor_ver}_Dev_Eslam",
            "ro.build.display.ota": f"RMX3301_{donor_ver}_Dev_Eslam",
            "ro.build.version.oplusrom.display": f"{donor_ver} | Dev_Eslam",
            "ro.build.version.security_patch": sec_patch,
            "ro.vendor.build.security_patch": sec_patch,
            "ro.build.oplus_ext_partitions": "my_engineering my_product my_heytap my_stock my_region my_carrier my_preload my_bigball my_company",
        })

        # 3. my_region
        self._check_cancel()
        self.log("info", "  [3/6] Preparing my_region...")
        # Preserves protected CN framework traps in my_region/etc/extension (KNOWN_PITFALLS.md)
        if (old_tree / "my_region/etc/extension").is_dir():
            _copy_any(old_tree / "my_region/etc/extension", tree_dir / "my_region/etc/extension")
        # Copy EUEX battery/network/engineermode/AI-HD configs (fixes #9 CN regressions)
        for rel in (
            "my_region/etc/battery/sys_deviceidle_whitelist.xml",
            "my_region/etc/cellular_network_config.xml",
            "my_region/etc/wifi_network_config.xml",
            "my_region/etc/engineermode/config.json",
            "my_region/R/etc/extension/com.oplus.app-features.xml",
        ):
            src = old_tree / rel
            if not src.is_file():
                src = self.stock_path / rel
            if src.is_file():
                _copy_any(src, tree_dir / rel)
        # Remove CN-only bt_config.xml
        bt_cfg = tree_dir / "my_region/etc/bt_config.xml"
        if bt_cfg.is_file():
            bt_cfg.unlink()
        if self.options["egypt_carriers"]:
            if (old_tree / "my_region/global/etc/extension").is_dir():
                _copy_any(old_tree / "my_region/global/etc/extension", tree_dir / "my_region/global/etc/extension")
            if (old_tree / "my_region/etc/oplus_carrier_config.xml").is_file():
                _copy_any(
                    old_tree / "my_region/etc/oplus_carrier_config.xml",
                    tree_dir / "my_region/etc/oplus_carrier_config.xml",
                )
        for sub in ("app", "priv-app"):
            old_d = old_tree / "my_region" / sub
            new_d = tree_dir / "my_region" / sub
            if new_d.is_dir():
                old_names = {p.name for p in old_d.iterdir() if p.is_dir()} if old_d.is_dir() else set()
                for p in list(new_d.iterdir()):
                    if p.is_dir() and p.name not in old_names:
                        shutil.rmtree(p)
        _set_props(
            tree_dir / "my_region/build.prop",
            {
                "ro.oplus.image.my_region.type": "EUEX_all",
                "ro.oplus.pipeline.region": "EUEX",
                "ro.vendor.oplus.regionmark": "EUEX",
                "ro.vendor.oplus.radio.sar_regionmark": "EUEX",
                "ro.oplus.radio.user_nr_mode_by_sub": "1",
                "ro.vendor.oplus.nwopt": "true",
                "ro.vendor.oplus.radio.always_send_plmn_name": "true",
                "persist.radio.is_vonr_enabled_0": "true",
                "persist.radio.is_vonr_enabled_1": "true",
                "ro.oplus.server_url_1": "https://fourier-newds01-eu.allawnos.com/autotime/dateandtime.xml?number=",
                "ro.oplus.server_url_2": "https://fourier-newds02-eu.allawnos.com/autotime/dateandtime.xml?number=",
            },
            remove_keys={
                "persist.sys.ocloud.newurl",
                "remote_provisioning.hostname",
                "ro.oplus.ltw.domestic",
                "ro.oplus.radio.enable_cmcc_nitz",
                "ro.oplus.radio.auto_select_oem_cid",
                "ro.vendor.oplus.radio.cn_ims_register",
                "ro.vendor.oplus.radio.cn_nvbk",
                "ro.vendor.oplus.radio.cn_use_3gpp2",
            },
        )

        # 4. my_product
        self._check_cancel()
        self.log("info", "  [4/6] Preparing my_product...")
        old_p = _parse_kv_text((old_tree / "my_product/build.prop").read_text(encoding="utf-8", errors="replace"))
        keep_new_keys = {
            "ro.oplus.image.my_product.date",
            "ro.oplus.image.my_product.date.utc",
            "ro.com.google.gmsversion",
        }
        updates = {k: v for k, v in old_p.items() if k not in keep_new_keys and "spatial" not in k.lower()}
        updates.update({
            "ro.build.display.ota": f"RMX3301_{donor_ver}_Dev_Eslam",
            "ro.build.version.ota": f"RMX3301_{donor_ver}_Dev_Eslam",
            "ro.oplus.sys.unirender.composeuni.enable": "0",
            "ro.oplus.radio.dual_nr_toggle_enabled": "false",
            "ro.sf.lcd_density": "480",
            "ro.oplus.resolution.high": "1440,3216",
            "ro.oplus.resolution.low": "1080,2412",
        })
        if self.options["disable_le_audio_bap"]:
            updates.update(DISABLE_LE_AUDIO_PROPS)
        _set_props(
            tree_dir / "my_product/build.prop",
            updates,
            remove_keys=OP16_ONLY_MY_PRODUCT_PROPS,
            remove_prefixes=SPATIAL_PREFIXES,
        )

        for rel in (
            "etc/extension",
            "etc/permissions",
            "etc/display_brightness",
            "etc/bsp_memory_app_heap_opt_list.xml",
            "etc/camera/mtCalibrationCfg.xml",
            "etc/camera/mwCalibrationCfg.xml",
            "etc/camera/mtInputparam.xml",
            "etc/camera/mwInputparam.xml",
            "etc/multimedia_display_feature_config.xml",
            "etc/multimedia_display_brightness_config.xml",
            "etc/refresh_rate_config.xml",
            "etc/sys_resolution_switch_config.xml",
            "etc/sys_display_feature_config.xml",
            "etc/vibrator_config.json",
            "etc/sysconfig/google-initial-package-stopped-states.xml",
            "etc/sysconfig/google_experience.xml",
            "etc/sysconfig/oplus_screenshot_exemptions.xml",
            "media/bootanimation/bootanimation.zip",
            "vendor/etc",
            "app/com.oplus.gpudrivers.sm8450.api31",
            "app/com.oplus.vulkanLayer",
            "app/LatinImeGoogle",
            "app/TrichromeLibrary64",
            "app/WebViewGoogle64",
            "priv-app/GTMode",
            "priv-app/GmsCore",
            "priv-app/GoogleOneTimeInitializer",
            "priv-app/GooglePartnerSetup",
            "priv-app/Phonesky",
            "non_overlay/priv-app/GoogleFeedback",
            "overlay/CarrierConfig.platform.8475.8450.7450.apk",
            "overlay/ContextualSearchOverlay",
            "overlay/GmsConfigOverlayCommonEx",
            "overlay/OplusGmsConfigOverlayCommon",
            "overlay/aon_framework_res_overlay.display.product.apk",
            "overlay/oplus_framework_res_rro_realme.apk",
            "product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml",
        ):
            src = old_tree / "my_product" / rel
            if not src.exists():
                src = self.stock_path / "my_product" / rel
            if src.exists():
                _copy_any(src, tree_dir / "my_product" / rel)

        if self.options["use_gt2_adfr2_vrr"]:
            # Use v2/30_tree COS17 30-nit low-brightness floor oplus_vrr_config.json
            # (30:120 / 30:60, hw_nit_limit=30, hw_nit_limit_pwm=30, hw_nit_lower_limit_dark=[30,2000], timeout=4000)
            # to eliminate OLED dark-screen gamma shifting while preserving 1-10Hz LTPO above 30 nits.
            vrr_dst = tree_dir / "my_product/etc/oplus_vrr_config.json"
            vrr_src = old_tree / "my_product/etc/oplus_vrr_config.json"
            if not vrr_src.is_file():
                vrr_src = self.stock_path / "my_product/etc/oplus_vrr_config.json"
            if vrr_src.is_file():
                _copy_any(vrr_src, vrr_dst)
                self.log("info", "  [VRR/LTPO] Installed COS17 30-nit floor oplus_vrr_config.json from v2/30_tree")

        for sub in ("lib64", "lib"):
            od, nd = old_tree / "my_product" / sub, tree_dir / "my_product" / sub
            if od.is_dir():
                nd.mkdir(parents=True, exist_ok=True)
                for f in od.iterdir():
                    if not (nd / f.name).exists():
                        _copy_any(f, nd / f.name)

        remove_rels = [
            "overlay/CarrierConfigOverlay.product.25825.apk",
            "overlay/android_framework_res_overlay.display.product.25825.apk",
            "overlay/com.android.SystemUIResOverlay.25825.apk",
            "overlay/com.android.wallpaper.livepicker.overlay.25825.apk",
            "overlay/framework_res_overlay.network.25825.apk",
            "overlay/oplus_framework_res_rro_oneplus.apk",
            "overlay/GmsConfigOverlayCommonCN",
            "app/WebViewGoogle64CN",
            "priv-app/AndroidAutoStubCN",
            # #20 audit: OP16 HW leftovers & 10 CN/IR bloat apps (~741 MB)
            "etc/power_profile/power_profile.xml",
            "etc/fusionlight_profile",
            "etc/hw/usb_params.json",
            "etc/atomconfig.xml",
            "etc/camera/mt105CalibrationCfg.xml",
            "media/spatializer",
            "priv-app/NewCallSdk",
            "del-app/BaiduInput_U_Product_Del",
            "app/Keyboard",
            "del-app/SogouInput_U_Product_Del",
            "del-app/heytapbook",
            "priv-app/RemoteControl",
            "priv-app/AICallAssistant",
            "priv-app/OVoiceManagerService",
            "del-app/ConsumerIRApp",
            "priv-app/SystemHelper-release-20260609",
        ]
        # Capture latest donor OplusCamera.apk BEFORE deleting donor apex/app/OplusCamera
        captured_donor_cam: Path | None = None
        use_latest_cam = self.options.get("use_donor_camera_latest", True) and not self.options.get("use_camera_155", False)
        if use_latest_cam:
            cam_stage = self.work_dir / "camera_extracted.apk"
            donor_cam_apk = tree_dir / "my_product/app/OplusCamera/OplusCamera.apk"
            donor_cam_priv = tree_dir / "my_product/priv-app/OplusCamera/OplusCamera.apk"
            donor_cam_apex = tree_dir / "my_product/apex/com.oplus.camera.app.apex"
            if donor_cam_apk.is_file():
                shutil.copy2(donor_cam_apk, cam_stage)
                captured_donor_cam = cam_stage
            elif donor_cam_priv.is_file():
                shutil.copy2(donor_cam_priv, cam_stage)
                captured_donor_cam = cam_stage
            elif donor_cam_apex.is_file():
                with tempfile.TemporaryDirectory(prefix="pb_cam_apex_", dir=str(self.work_dir)) as td_s:
                    td = Path(td_s)
                    try:
                        with zipfile.ZipFile(donor_cam_apex, "r") as zf:
                            if "apex_payload.img" in zf.namelist():
                                payload_img = td / "apex_payload.img"
                                with zf.open("apex_payload.img") as src, payload_img.open("wb") as dst:
                                    shutil.copyfileobj(src, dst, 1 << 20)
                                apex_out = td / "apex_out"
                                apex_out.mkdir()
                                res = subprocess.run(
                                    [str(TOOLS_BIN / "extract.erofs"), "-i", str(payload_img), "-x", "-o", str(apex_out)],
                                    capture_output=True, text=True,
                                )
                                found_apks = list(apex_out.rglob("OplusCamera*.apk")) if res.returncode == 0 else []
                                if found_apks:
                                    shutil.copy2(found_apks[0], cam_stage)
                                    captured_donor_cam = cam_stage
                                elif shutil.which("debugfs"):
                                    # Fallback for ext4 apex_payload.img
                                    ls_out = subprocess.run(["debugfs", "-R", "ls -p app/OplusCamera", str(payload_img)], capture_output=True, text=True).stdout
                                    if "OplusCamera.apk" in ls_out:
                                        subprocess.run(["debugfs", "-R", f"dump app/OplusCamera/OplusCamera.apk {cam_stage}", str(payload_img)], check=False)
                                        if cam_stage.is_file() and cam_stage.stat().st_size > 0:
                                            captured_donor_cam = cam_stage
                    except (zipfile.BadZipFile, OSError):
                        pass
            if captured_donor_cam is None and self.camera_apk_path and self.camera_apk_path.is_file():
                shutil.copy2(self.camera_apk_path, cam_stage)
                captured_donor_cam = cam_stage

        if use_latest_cam or self.options["use_camera_155"]:
            remove_rels.extend(["apex", "apexkeys.txt", "priv-app/OplusCamera", "app/OplusCamera"])
        for rel in remove_rels:
            p = tree_dir / "my_product" / rel
            if p.exists():
                if p.is_dir():
                    shutil.rmtree(p)
                else:
                    p.unlink()
        for p in list((tree_dir / "my_product/overlay").glob("SystemUIFingerprintRes*")):
            p.unlink()
        for p in list((tree_dir / "my_product/overlay").glob("*25825*")):
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()

        if use_latest_cam:
            if captured_donor_cam and captured_donor_cam.is_file():
                cam_dst_dir = tree_dir / "my_product/app/OplusCamera"
                cam_dst_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(captured_donor_cam, cam_dst_dir / "OplusCamera.apk")
                cam_oat = cam_dst_dir / "oat"
                if cam_oat.is_dir():
                    shutil.rmtree(cam_oat)
                cam_prof = cam_dst_dir / "OplusCamera.apk.prof"
                if cam_prof.is_file():
                    cam_prof.unlink()
                self.log("info", "  [CAMERA] Installed latest Donor OplusCamera.apk -> my_product/app/OplusCamera/OplusCamera.apk")
            if self.camera_libs_zip.is_file():
                with zipfile.ZipFile(self.camera_libs_zip, "r") as zf:
                    if "system/my_product/lib64/libMsEffectSdk.so" in zf.namelist():
                        dst_lib = tree_dir / "my_product/lib64/libMsEffectSdk.so"
                        dst_lib.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open("system/my_product/lib64/libMsEffectSdk.so") as src, dst_lib.open("wb") as dst:
                            shutil.copyfileobj(src, dst, 1 << 16)
                self.log("info", "  [CAMERA] Installed my_product/lib64/libMsEffectSdk.so")
        elif self.options["use_camera_155"] and (CAM155_DIR / "my_product").is_dir():
            for src_f in (CAM155_DIR / "my_product").rglob("*"):
                if src_f.is_file():
                    rel = src_f.relative_to(CAM155_DIR / "my_product")
                    dst_f = tree_dir / "my_product" / rel
                    dst_f.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_f, dst_f)

        if self.options["unlock_call_recording"]:
            s127.patch_call_recording(tree_dir, check_only=False)
        s127.patch_my_product_oplus_features(tree_dir, check_only=False)
        mp_oplus_xml = tree_dir / "my_product/etc/extension/com.oplus.oplus-feature.xml"
        mp_app_xml = tree_dir / "my_product/etc/extension/com.oplus.app-features.xml"
        if self.options.get("enable_dual_wifi", True):
            _ensure_oplus_features(mp_oplus_xml, ("oplus.software.wlan.dual_sta",))
        else:
            _remove_oplus_features(mp_oplus_xml, ("oplus.software.wlan.dual_sta",))
        if self.options.get("enable_never_screen_timeout", True):
            _ensure_oplus_features(mp_oplus_xml, ("oplus.software.screen_off_never_support",))
            _upsert_app_features(mp_app_xml, {"com.android.settings.show_never_timeout": "boolean:true"})
        else:
            _remove_oplus_features(mp_oplus_xml, ("oplus.software.screen_off_never_support",))
            _remove_app_features(mp_app_xml, ("com.android.settings.show_never_timeout",))

        # 5. product
        self._check_cancel()
        self.log("info", "  [5/6] Preparing product...")
        prod_props: dict[str, str] = {}
        prod_remove: set[str] = {"ro.vulkan.layers.oem"}
        if self.options.get("sf_no_unsignaled_latch", True):
            prod_props["oplus.debug.sf.latch_unsignaled"] = "0"
        else:
            prod_remove.add("oplus.debug.sf.latch_unsignaled")
        if self.options.get("disable_unsupported_idle_maint", True):
            prod_props["persist.sys.oplus.disableCompressDedup"] = "1"
            prod_props["persist.sys.oplus.disableTurboPocket"] = "1"
        else:
            prod_remove.update({"persist.sys.oplus.disableCompressDedup", "persist.sys.oplus.disableTurboPocket"})
        if self.options.get("bt_audio_sharing", True):
            prod_props["ro.oplus.audio.support.audio_sharing"] = "true"
        else:
            prod_remove.add("ro.oplus.audio.support.audio_sharing")
        _set_props(
            tree_dir / "product/etc/build.prop",
            prod_props,
            remove_keys=prod_remove,
        )
        # Remove orphaned OP16 Vulkan ColorX layer
        for rel in ("product/lib/vulkan/libVkLayerColorX.so", "product/lib64/vulkan/libVkLayerColorX.so"):
            vk_so = tree_dir / rel
            if vk_so.exists():
                vk_so.unlink()
        # Copy GT2 Pro tuned nandswap script (vm_swappiness=120, zram_increase_limit=0)
        nand_src = old_tree / "product/bin/init.oplus.nandswap.sh"
        if nand_src.is_file():
            _copy_any(nand_src, tree_dir / "product/bin/init.oplus.nandswap.sh")
        photos_xml_dst = tree_dir / "product/etc/sysconfig/gt2pro-photos.xml"
        if self.options.get("enable_per_app_identity_spoof", True):
            photos_xml_dst.parent.mkdir(parents=True, exist_ok=True)
            photos_xml_dst.write_text(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<!-- GT2 Pro ColorOS 17: Google Photos Pixel XL (PIXEL_2016) original-quality unlimited backup feature -->\n'
                '<config>\n'
                '    <feature name="com.google.android.apps.photos.NEXUS_PRELOAD" />\n'
                '    <feature name="com.google.android.apps.photos.nexus_preload" />\n'
                '</config>\n',
                encoding="utf-8",
            )
            photos_xml_dst.chmod(0o644)
            p_fc = tree_dir / "config/product_file_contexts"
            if p_fc.is_file():
                fc_t = p_fc.read_text(encoding="utf-8", errors="replace")
                fc_ln = r"/etc/sysconfig/gt2pro-photos\.xml u:object_r:system_file:s0"
                if fc_ln not in fc_t:
                    p_fc.write_text(fc_t.rstrip("\n") + "\n" + fc_ln + "\n", encoding="utf-8")
            p_fs = tree_dir / "config/product_fs_config"
            if p_fs.is_file():
                fs_t = p_fs.read_text(encoding="utf-8", errors="replace")
                fs_ln = "/etc/sysconfig/gt2pro-photos.xml 0 0 0644"
                if fs_ln not in fs_t:
                    p_fs.write_text(fs_t.rstrip("\n") + "\n" + fs_ln + "\n", encoding="utf-8")
        elif photos_xml_dst.exists():
            photos_xml_dst.unlink()
        if use_latest_cam:
            if self.camera_libs_zip.is_file():
                with zipfile.ZipFile(self.camera_libs_zip, "r") as zf:
                    if "system/product/lib64/libMsEffectSdk.so" in zf.namelist():
                        dst_lib = tree_dir / "product/lib64/libMsEffectSdk.so"
                        dst_lib.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open("system/product/lib64/libMsEffectSdk.so") as src, dst_lib.open("wb") as dst:
                            shutil.copyfileobj(src, dst, 1 << 16)
                self.log("info", "  [CAMERA] Installed product/lib64/libMsEffectSdk.so")
            # Keep donor's matching camera SDK jars in product/framework/ and sync to my_product/product_overlay/framework/
            prod_fw = tree_dir / "product/framework"
            ovl_fw = tree_dir / "my_product/product_overlay/framework"
            if prod_fw.is_dir():
                ovl_fw.mkdir(parents=True, exist_ok=True)
                for jar_name in ("com.oplus.camera.unit.sdk.jar", "com.oplus.camera.unit.sdk.adapter.jar"):
                    src_j = prod_fw / jar_name
                    if not src_j.is_file() and (old_tree / "product/framework" / jar_name).is_file():
                        src_j = old_tree / "product/framework" / jar_name
                        shutil.copy2(src_j, prod_fw / jar_name)
                    if src_j.is_file():
                        shutil.copy2(src_j, ovl_fw / jar_name)
                # Apply Starry Mode v2 guard patch via stage129_camera_1702.py (drops stale oat too)
                try:
                    s129 = _load_v2_mod(scripts_dir, "s129", "stage129_camera_1702.py")
                    s129.ensure_starry_mode_patch(tree_dir)
                    self.log("info", "  [CAMERA] Starry Mode v2 patch verified/applied to product & product_overlay unit.sdk.jar")
                except Exception as exc:
                    self.log("warn", f"  [CAMERA] Starry Mode v2 patch skipped ({exc})")
                # Drop any stale oat for unit.sdk
                for rel_oat in (
                    "product/framework/oat/arm64/com.oplus.camera.unit.sdk.odex",
                    "product/framework/oat/arm64/com.oplus.camera.unit.sdk.vdex",
                    "my_product/product_overlay/framework/oat/arm64/com.oplus.camera.unit.sdk.odex",
                    "my_product/product_overlay/framework/oat/arm64/com.oplus.camera.unit.sdk.vdex",
                ):
                    p_oat = tree_dir / rel_oat
                    if p_oat.is_file():
                        p_oat.unlink()
        elif self.options["use_camera_155"] and (CAM155_DIR / "product/framework").is_dir():
            for src_f in (CAM155_DIR / "product/framework").rglob("*"):
                if src_f.is_file():
                    rel = src_f.relative_to(CAM155_DIR / "product/framework")
                    dst_f = tree_dir / "product/framework" / rel
                    dst_f.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_f, dst_f)
            new_oat = tree_dir / "product/framework/oat/arm64"
            if new_oat.is_dir():
                for f in list(new_oat.iterdir()):
                    if "camera" in f.name.lower() or "ocs" in f.name.lower():
                        f.unlink()
        if (old_tree / "product/overlay").is_dir():
            # NOTE: Never copy Gt2ExtraSmallDisplayOverlay (compiled for 17.0.1 Settings.apk
            # with hardcoded 0x7f resource IDs; scrambles Display & Brightness on 17.0.2+!)
            keep_product_ovls = {
                "Gt2FpFrameworkOverlay",
                "ContextualSearchOverlay",
                "GmsConfigOverlayCommonEx",
            }
            for d in sorted((old_tree / "product/overlay").iterdir()):
                if d.name.startswith("SystemUIFingerprintRes") or d.name in keep_product_ovls:
                    _copy_any(d, tree_dir / "product/overlay" / d.name)
            stale_disp_ovl = tree_dir / "product/overlay/Gt2ExtraSmallDisplayOverlay"
            if stale_disp_ovl.exists():
                shutil.rmtree(stale_disp_ovl)

        # 6. system_ext
        self._check_cancel()
        self.log("info", "  [6/6] Preparing system_ext...")
        _copy_any(
            old_tree / "system_ext/apex/com.android.vndk.v32.apex",
            tree_dir / "system_ext/apex/com.android.vndk.v32.apex",
        )
        for rel in ("system_ext/bin/storage.tracing.services", "system_ext/etc/init/storage_tracing.rc"):
            if (old_tree / rel).exists():
                _copy_any(old_tree / rel, tree_dir / rel)

        v2_pc = old_tree / "system_ext/etc/selinux/system_ext_property_contexts"
        n_pc = tree_dir / "system_ext/etc/selinux/system_ext_property_contexts"
        if v2_pc.is_file() and n_pc.is_file():
            v2_lines = v2_pc.read_text(encoding="utf-8", errors="replace").splitlines()
            n_text = n_pc.read_text(encoding="utf-8", errors="replace")
            n_set = {ln.strip() for ln in n_text.splitlines() if ln.strip() and not ln.strip().startswith("#")}
            missing = [ln for ln in v2_lines if ln.strip() and not ln.strip().startswith("#") and ln.strip() not in n_set]
            if missing:
                n_pc.write_text(n_text.rstrip("\n") + "\n" + "\n".join(missing) + "\n", encoding="utf-8")

        se_props = {
            "ro.oplus.image.system_ext.brand": "realme",
            "persist.sys.oplus.bt.cache_hcilog_mode": "0",
            "persist.sys.oplus.bt.diagnose_tool_on": "false",
            "persist.sys.oplus.bt.switch_log.enable": "false",
            "persist.vendor.service.bt.iot.enablelogging": "false",
            "persist.vendor.service.bt.iotinfo.report.enable": "false",
            # #29 audit: silence 8 OPLUS telemetry/logging props
            "persist.sys.ostatsd.enable": "0",
            "persist.sys.ostats_pullerd.enable": "0",
            "persist.sys.ostats_tpd.enable": "0",
            "persist.sys.log.lfeh": "false",
            "persist.sys.oppo.junkmonitor": "false",
            "persist.sys.oplusdebug.tpcatcher": "0",
            "persist.vendor.tracing.hsuart.enabled": "0",
            "log.tag.DeviceStatisticsService": "WARN",
        }
        if self.options["disable_le_audio_bap"]:
            se_props.update({
                "bluetooth.leaudio.dual_bidirection_swb.supported": "false",
                "persist.bluetooth.leaudio.bypass_allow_list": "false",
                "persist.bluetooth.leaudio_offload.disabled": "true",
                "ro.bluetooth.leaudio_offload.supported": "false",
                "persist.bluetooth.leaudio.allow.multiple.context": "false",
            })
        _set_props(
            tree_dir / "system_ext/etc/build.prop",
            se_props,
            remove_keys={"ro.hardware.uwb_uci", "persist.vendor.bluetooth.haltest"},
        )

        # #29 audit: remove app/OTA (duplicate com.oplus.ota collision) + CN/OTA/Satellite/Logging/Subsys apps
        se_bloat_rels = [
            "app/OTA",
            "app/CrsVcrbtSwitch",
            "app/LogTrialCommercial",
            "app/NtnSatApp",
            "app/OplusCredentialCN",
            "app/OplusLocationService",
            "app/PostmanService",
            "app/RsmcSatelliteAuth",
            "app/SubsystemApp",
            "app/TTSatelliteAuth",
            "priv-app/BeidouMsgService",
            "priv-app/SubsysInterfacePlugin",
            "priv-app/UpgradeGuide",
        ]
        if not self.options.get("enable_app_market_sau_updates", True):
            se_bloat_rels.extend(["app/SAUHelper", "app/SystemAppUpdateService"])
        for rel in se_bloat_rels:
            p = tree_dir / "system_ext" / rel
            if p.is_dir():
                shutil.rmtree(p)
        if (tree_dir / "system_ext/app").is_dir():
            for p in list((tree_dir / "system_ext/app").glob("SubsysPlugins_plugin_*")):
                if p.is_dir():
                    shutil.rmtree(p)
        if (tree_dir / "system_ext/framework").is_dir():
            for p in list((tree_dir / "system_ext/framework").glob("subsys-swnet-llm-plugin.jar*")):
                if p.is_file():
                    p.unlink()
        se_fw_oat = tree_dir / "system_ext/framework/oat/arm64"
        if se_fw_oat.is_dir():
            for p in list(se_fw_oat.glob("subsys-swnet-llm-plugin.*")):
                if p.is_file():
                    p.unlink()

        for rel in (
            "priv-app/DolbyServiceBridge",
            "app/OplusOtaStub",
            "etc/sysconfig/dolby_service_bridge.xml",
        ):
            src = old_tree / "system_ext" / rel
            if src.exists():
                _copy_any(src, tree_dir / "system_ext" / rel)
        for obsolete_app in (
            "priv-app/ChargeLimit",
            "priv-app/DisplayColor",
            "etc/sysconfig/charge_limit.xml",
            "etc/default-permissions/gt2pro_charge_limit.xml",
            "etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml",
            "etc/permissions/privapp-permissions-com.gt2pro.displaycolor.xml",
        ):
            ob_p = tree_dir / "system_ext" / obsolete_app
            if ob_p.exists():
                shutil.rmtree(ob_p) if ob_p.is_dir() else ob_p.unlink()

        obsolete_bins = {"gt2pro_flashd", "gt2pro_flashd.sh"}
        for pattern in ("gt2pro_*", "dolby_*"):
            for f in (old_tree / "system_ext/bin").glob(pattern):
                if f.name in obsolete_bins:
                    continue
                _copy_any(f, tree_dir / "system_ext/bin" / f.name)
            for f in (old_tree / "system_ext/etc/init").glob(pattern):
                _copy_any(f, tree_dir / "system_ext/etc/init" / f.name)
        for obsolete in obsolete_bins:
            ob_p = tree_dir / "system_ext/bin" / obsolete
            if ob_p.exists():
                ob_p.unlink()
        # Ensure gt2pro_runtime.sh carries synchronous AOT `cmd package compile -m speed -f com.oplus.camera`
        rt_sh = tree_dir / "system_ext/bin/gt2pro_runtime.sh"
        if rt_sh.is_file():
            rt_txt = rt_sh.read_text(encoding="utf-8", errors="replace")
            if "dumpsys package dexopt 2>/dev/null | grep -A 3 \"com.oplus.camera\" | grep -q \"status=speed\"" not in rt_txt:
                cam_compile_block = (
                    '\n# Synchronous AOT speed compilation check for OplusCamera (cannot background in oneshot service or init kills child)\n'
                    'if pm path com.oplus.camera >/dev/null 2>&1; then\n'
                    '    if ! dumpsys package dexopt 2>/dev/null | grep -A 3 "com.oplus.camera" | grep -q "status=speed"; then\n'
                    '        cmd package compile -m speed -f com.oplus.camera >/dev/null 2>&1 || true\n'
                    '    fi\n'
                    'fi\n'
                )
                rt_sh.write_text(rt_txt.rstrip("\n") + "\n" + cam_compile_block, encoding="utf-8")
            _sync_runtime_pipa_block(rt_sh, self.options.get("runtime_kswapd_ui_aot_privacy", True))
        for pat in ("*gt2pro*", "*dolby*"):
            for f in (old_tree / "system_ext/etc/permissions").glob(pat):
                if "chargelimit" in f.name.lower() or "displaycolor" in f.name.lower():
                    continue
                _copy_any(f, tree_dir / "system_ext/etc/permissions" / f.name)

        # Install latest ColorLab APK (dropping stale oat) + mandatory privapp-permissions allowlist
        if self.options.get("include_colorlab", True) and self.colorlab_path.is_file():
            cl_dir = tree_dir / "system_ext/priv-app/ColorLab"
            cl_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.colorlab_path, cl_dir / "ColorLab.apk")
            cl_oat = cl_dir / "oat"
            if cl_oat.is_dir():
                shutil.rmtree(cl_oat)
            cl_perm = tree_dir / "system_ext/etc/permissions/privapp-permissions-com.gt2pro.colorlab.xml"
            cl_perm.parent.mkdir(parents=True, exist_ok=True)
            cl_perm.write_text(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<permissions>\n'
                '    <privapp-permissions package="com.gt2pro.colorlab">\n'
                '        <permission name="android.permission.WRITE_SECURE_SETTINGS"/>\n'
                '        <permission name="android.permission.PACKAGE_USAGE_STATS"/>\n'
                '    </privapp-permissions>\n'
                '</permissions>\n',
                encoding="utf-8",
            )
            self.log("info", f"  [COLORLAB] Installed {self.colorlab_path.name} + privapp-permissions-com.gt2pro.colorlab.xml")

        # Install PUI Installer as a user-space del-app (my_stock/del-app/PUIInstaller) while PRESERVING
        # stock OppoPackageInstaller (com.android.packageinstaller) as the ONLY system priv-app installer!
        # Android 17 PackageManagerService.getRequiredInstallerLPr() crashes with "There must be exactly
        # one installer" if two FLAG_SYSTEM installers exist in system_ext/priv-app/.
        stale_sys_pui = tree_dir / "system_ext/priv-app/PUIInstaller"
        if stale_sys_pui.exists():
            shutil.rmtree(stale_sys_pui)
        stale_pui_perm = tree_dir / "system_ext/etc/permissions/privapp-permissions-pui.xml"
        if stale_pui_perm.exists():
            stale_pui_perm.unlink()
        if self.options.get("include_pui_installer", True) and self.pui_installer_path.is_file():
            pui_dir = tree_dir / "my_stock/del-app/PUIInstaller"
            pui_dir.mkdir(parents=True, exist_ok=True)
            installed_pui = False
            if self.pui_installer_path.suffix.lower() == ".apk":
                shutil.copy2(self.pui_installer_path, pui_dir / "PUIInstaller.apk")
                installed_pui = True
            else:
                with zipfile.ZipFile(self.pui_installer_path, "r") as zf:
                    names = set(zf.namelist())
                    src_member = (
                        "files/GooglePackageInstaller.apk"
                        if "files/GooglePackageInstaller.apk" in names
                        else ("files/PackageInstaller.apk" if "files/PackageInstaller.apk" in names else None)
                    )
                    if src_member:
                        with zf.open(src_member) as src, (pui_dir / "PUIInstaller.apk").open("wb") as dst:
                            shutil.copyfileobj(src, dst, 1 << 20)
                        installed_pui = True
            if installed_pui:
                self.log(
                    "info",
                    "  [PUI] Installed PUIInstaller as user del-app (my_stock/del-app/PUIInstaller) + preserved stock OppoPackageInstaller (1 system installer rule)",
                )
            self.log("info", f"  [PUI] Installed {self.pui_installer_path.name} -> OppoPackageInstaller + privapp-permissions-pui.xml")

        # SoftAP 5GHz patch
        jar = tree_dir / "system_ext/framework/oplus-wifi-service.jar"
        meta = tree_dir / "system_ext/framework/oplus-wifi-service.jar.fsv_meta"
        oat_dir = tree_dir / "system_ext/framework/oat/arm64"
        if jar.is_file():
            with tempfile.TemporaryDirectory(prefix="pb_s91_") as td:
                tmp = Path(td) / "patched.jar"
                s91.rebuild_jar(jar, tmp)
                shutil.copy2(tmp, jar)
            if meta.is_file():
                meta.write_bytes(s91.build_meta(jar.read_bytes()))
            if oat_dir.is_dir():
                for f in list(oat_dir.glob("oplus-wifi-service.*")):
                    f.unlink()

        if self.options.get("enable_dual_wifi", True):
            _patch_dual_sta_wifi_list(tree_dir / "system_ext/etc/sys_wifi_par_config_list.xml")

        if self.options.get("enable_app_market_sau_updates", True):
            sau_apk = tree_dir / "system_ext/app/SystemAppUpdateService/SystemAppUpdateService.apk"
            if sau_apk.is_file():
                sau_mod = _load_v2_mod(scripts_dir / "tools", "patch_sau", "patch_sau.py")
                sau_mod.patch_sau_apk(sau_apk, log_fn=self.log)

        if self.options.get("patch_cts_600ms_and_launcher", True):
            # Patch OplusLauncher.apk only (keeps SystemUI.apk 100% original for apksigner O=Oplus verification)
            launcher_apk = tree_dir / "system_ext/priv-app/OplusLauncher/OplusLauncher.apk"
            sysapps.patch_cts_navhandle_600ms(launcher_apk, ms=600, log_fn=self.log)
            sysapps.patch_launcher_corner_rot(launcher_apk, log_fn=self.log)

        _append_sepolicy_dontaudit(tree_dir, log_fn=self.log)

        self._set_step("prepare_trees", "done", 65)

    def _stage_preflight(self, tree_dir: Path) -> None:
        self._set_step("preflight", "running", 68)
        self.log("info", "=== Stage 5/7: Preflight Regression Gates ===")
        target_tree = tree_dir
        if self.options["dry_run"]:
            # Prefer an existing 17.0.2 tree if present for realistic dry-run preview
            alt_tree = Path("/run/media/eslam/Data/op16_1702_port/tree")
            if alt_tree.is_dir():
                target_tree = alt_tree
            self.log("info", f"  [DRY-RUN] Checking preflight gates against {target_tree}")

        results = run_preflight_checks(
            target_tree,
            self.options,
            log_fn=self.log,
            base_port_path=self.base_port_path,
            kernel_path=str(self.kernel_path),
            recovery_path=str(self.recovery_path),
        )
        with self._state_lock:
            self._state["preflight"] = results
        self._emit_status()

        failed = [c for c in results if not c["ok"]]
        if failed and not self.options["dry_run"]:
            raise RuntimeError("Preflight gate(s) failed: " + ", ".join(c["name"] for c in failed))
        if failed and self.options["dry_run"]:
            self.log("warn", f"  [DRY-RUN] {len(failed)} gate(s) flagged on reference tree (will be patched on full build)")
        self._set_step("preflight", "done", 74)

    def _stage_repack_erofs(self, tree_dir: Path, donor_imgs: Path, patched_sys: Path) -> dict[str, Path]:
        self._set_step("repack_erofs", "running", 76)
        self.log("info", "=== Stage 6/7: Repack EROFS Images & Super Budget ===")
        v2_imgs = self.base_port_path / "40_out/images"

        if self.options["dry_run"]:
            # Estimate Super usage from existing images if available
            total = 0
            counted = 0
            alt_out = Path("/run/media/eslam/Data/op16_1702_port/out_images")
            for part in LOGICAL_PARTS:
                for cand in (alt_out / f"{part}.img", donor_imgs / f"{part}.img", v2_imgs / f"{part}.img"):
                    if cand.is_file():
                        total += (cand.stat().st_size + 4095) // 4096 * 4096
                        counted += 1
                        break
            with self._state_lock:
                self._state["super_used"] = total
            self._emit_status()
            head_mib = (SUPER_GROUP_LIMIT - total) / 1024**2
            self.log(
                "info",
                f"  [DRY-RUN] Estimated Super usage ({counted}/{len(LOGICAL_PARTS)} imgs): "
                f"{total / 1024**2:.1f} / {SUPER_GROUP_LIMIT / 1024**2:.1f} MiB (headroom {head_mib:+.1f} MiB)",
            )
            self._set_step("repack_erofs", "done", 88)
            return {}

        scripts_dir = self.base_port_path / "scripts"
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        from erofs_util import rebuild_erofs_configs  # type: ignore

        out_imgs = self.work_dir / "out_images"
        out_imgs.mkdir(parents=True, exist_ok=True)
        donor_cfg = tree_dir / "config"
        gt2_cfg = self.stock_path / "config"

        img_map: dict[str, Path] = {}
        repack_items = list(REPACK_UUIDS.items())
        # Run up to 4 partitions concurrently with split mkfs.erofs workers so
        # Python config rebuild + mkfs.erofs + single-threaded fsck.erofs saturate all CPU cores.
        repack_concurrency = min(4, len(repack_items), max(1, CPU_THREADS // 2))
        per_mkfs_workers = max(2, CPU_THREADS // repack_concurrency)
        self.log(
            "info",
            f"  Repacking {len(repack_items)} EROFS partitions in parallel "
            f"({repack_concurrency} concurrent × {per_mkfs_workers} mkfs workers, total {CPU_THREADS} CPU threads)...",
        )

        def _repack_one(part: str, part_uuid: str) -> tuple[str, Path, int, int]:
            self._check_cancel()
            root = tree_dir / part
            n_fs, n_fc = rebuild_erofs_configs(part, root, donor_cfg, gt2_cfg, donor_cfg, base_cfg=donor_cfg)
            img = out_imgs / f"{part}.img"
            self._run_cmd([
                str(TOOLS_BIN / "mkfs.erofs"), "-d2", "-zlz4hc,12", "-C", "16384", "-T", "1230768000",
                f"--workers={per_mkfs_workers}",
                "-U", part_uuid,
                f"--fs-config-file={donor_cfg / f'{part}_fs_config'}",
                f"--file-contexts={donor_cfg / f'{part}_file_contexts'}",
                str(img), str(root),
            ])
            self._run_cmd([str(TOOLS_BIN / "fsck.erofs"), str(img)])
            if _img_uuid(img) != part_uuid:
                raise RuntimeError(f"UUID mismatch for repacked {part}.img")
            return part, img, n_fs, n_fc

        repack_done = 0
        with ThreadPoolExecutor(max_workers=repack_concurrency) as pool:
            futs = [pool.submit(_repack_one, p, u) for p, u in repack_items]
            for fut in as_completed(futs):
                part, img, n_fs, n_fc = fut.result()
                img_map[part] = img
                repack_done += 1
                self.log("info", f"  [EROFS] {part:<12} {img.stat().st_size / 1024**2:7.1f} MiB (cfg {n_fs}/{n_fc})")
                self._set_step("repack_erofs", "running", 76 + int(repack_done * 10 / len(repack_items)))

        img_map["system"] = patched_sys
        for p in UNMODIFIED_DONOR:
            img_map[p] = donor_imgs / f"{p}.img"

        ready_dir = _resolve_ready_images_dir(self.base_port_path)
        missing_ready = [
            p for p in (*REUSE_V2_LOGICAL, *(x for x in PHYSICAL_PARTS if x not in ("boot", "recovery")))
            if not (ready_dir / f"{p}.img").is_file()
        ]
        # Fallback 1: Standalone GT2Pro Base Pack (gt2pro_base_pack.tar.zst)
        base_pack_imgs: Path | None = None
        if missing_ready:
            bp_dir = _ensure_base_pack_extracted(self.work_dir, self.log)
            if bp_dir and (bp_dir / "images").is_dir():
                base_pack_imgs = bp_dir / "images"
                missing_ready = [p for p in missing_ready if not (base_pack_imgs / f"{p}.img").is_file()]
        stock_imgs_dir: Path | None = None
        if missing_ready and self.stock_path.exists():
            if self.stock_path.is_file() and self.stock_path.suffix.lower() == ".zip":
                stock_imgs_dir = self.work_dir / "stock_images"
                stock_imgs_dir.mkdir(parents=True, exist_ok=True)
                self.log("info", f"  Extracting missing stock partitions ({', '.join(missing_ready)}) from Stock OTA ZIP ({CPU_THREADS} threads)...")
                self._run_cmd([
                    str(TOOLS_BIN / "payload-dumper-go"),
                    "-c", str(CPU_THREADS),
                    "-p", ",".join(missing_ready),
                    "-o", str(stock_imgs_dir),
                    str(self.stock_path),
                ])
            elif self.stock_path.is_dir():
                stock_imgs_dir = self.stock_path / "images" if (self.stock_path / "images").is_dir() else self.stock_path

        for p in REUSE_V2_LOGICAL:
            cand = ready_dir / f"{p}.img"
            if not cand.is_file() and base_pack_imgs and (base_pack_imgs / f"{p}.img").is_file():
                cand = base_pack_imgs / f"{p}.img"
            if not cand.is_file() and stock_imgs_dir and (stock_imgs_dir / f"{p}.img").is_file():
                cand = stock_imgs_dir / f"{p}.img"
            img_map[p] = cand

        # Inject all 6 safe camera algo libs into odm.img natively (zero KSU module needed):
        # 5 from camera_libs_zip + 7th lib libODNN.so (libzlib.so -> libz.so DT_NEEDED patch).
        # NEVER touch odm/lib64/libAncFilter.so (17.0.2 is a 5.9 KB stub!).
        use_latest_cam = self.options.get("use_donor_camera_latest", True) and not self.options.get("use_camera_155", False)
        if use_latest_cam and self.camera_libs_zip.is_file() and img_map["odm"].is_file():
            self.log("info", "  [CAMERA] Injecting 6 safe camera algo libs (incl. patched libODNN.so) into odm.img...")
            odm_work = self.work_dir / "odm_tree"
            if odm_work.exists():
                shutil.rmtree(odm_work)
            odm_work.mkdir(parents=True, exist_ok=True)
            self._run_cmd([str(TOOLS_BIN / "extract.erofs"), "-i", str(img_map["odm"]), "-x", "-o", str(odm_work)])
            odm_root = odm_work / "odm" if (odm_work / "odm").is_dir() else odm_work
            odm_cfg = odm_work / "config"
            odm_cam_libs: list[str] = []
            with zipfile.ZipFile(self.camera_libs_zip, "r") as zf:
                for entry in CAMERA_SAFE_LIBS:
                    if entry.startswith("system/odm/lib64/") and entry in zf.namelist():
                        lib_name = Path(entry).name
                        if lib_name == "libAncFilter.so":
                            continue
                        dst_so = odm_root / "lib64" / lib_name
                        dst_so.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(entry) as src, dst_so.open("wb") as dst:
                            shutil.copyfileobj(src, dst, 1 << 16)
                        os.chmod(dst_so, 0o644)
                        odm_cam_libs.append(lib_name)
            # 7th library: odm/lib64/libODNN.so (with DT_NEEDED libzlib.so\0 -> libz.so\0\0\0\0 patch)
            odnn_dst = odm_root / "lib64/libODNN.so"
            odnn_v2 = self.base_port_path / "30_tree/odm/lib64/libODNN.so"
            if odnn_v2.is_file():
                odnn_bytes = odnn_v2.read_bytes()
            elif (donor_imgs / "odm.img").is_file():
                s129 = _load_v2_mod(scripts_dir, "s129_odnn", "stage129_camera_1702.py")
                with tempfile.TemporaryDirectory(prefix="pb_odnn_", dir=str(self.work_dir)) as td_od:
                    algo_apex = s129.extract_file_from_erofs(
                        donor_imgs / "odm.img", "/apex/com.oplus.camera.aps.algo.library.apex", Path(td_od)
                    )
                    ext = s129.extract_from_apex(algo_apex, ["/lib64/libODNN.so"], Path(td_od))
                    odnn_bytes = ext["/lib64/libODNN.so"].read_bytes()
            else:
                odnn_bytes = b""
            if odnn_bytes:
                odnn_bytes = odnn_bytes.replace(b"libzlib.so\x00", b"libz.so\x00\x00\x00\x00")
                odnn_dst.parent.mkdir(parents=True, exist_ok=True)
                odnn_dst.write_bytes(odnn_bytes)
                os.chmod(odnn_dst, 0o644)
                odm_cam_libs.append("libODNN.so")
            # Guard: verify real GT2 libAncFilter.so was NEVER clobbered
            anc = odm_root / "lib64/libAncFilter.so"
            if anc.is_file() and anc.stat().st_size < 1_000_000:
                raise RuntimeError(f"Refusing to pack stub odm/lib64/libAncFilter.so ({anc.stat().st_size} B)")

            rebuild_erofs_configs("odm", odm_root, odm_cfg, gt2_cfg, odm_cfg, base_cfg=odm_cfg)
            # Guarantee u:object_r:same_process_hal_file:s0 + 0 0 0644 for all 6 odm/lib64 camera algo libs
            fc_p = odm_cfg / "odm_file_contexts"
            fs_p = odm_cfg / "odm_fs_config"
            fc_lines = [
                ln for ln in fc_p.read_text(encoding="utf-8", errors="replace").splitlines()
                if not any(f"/lib64/{lib} " in ln or f"/lib64/{re.escape(lib)} " in ln for lib in odm_cam_libs)
            ]
            fs_lines = [
                ln for ln in fs_p.read_text(encoding="utf-8", errors="replace").splitlines()
                if not any(ln.startswith(f"/lib64/{lib} ") for lib in odm_cam_libs)
            ]
            for lib in odm_cam_libs:
                fc_lines.append(f"/lib64/{re.escape(lib)} u:object_r:same_process_hal_file:s0")
                fs_lines.append(f"/lib64/{lib} 0 0 0644")
            fc_p.write_text("\n".join(fc_lines) + "\n", encoding="utf-8")
            fs_p.write_text("\n".join(fs_lines) + "\n", encoding="utf-8")

            odm_out = out_imgs / "odm.img"
            self._run_cmd([
                str(TOOLS_BIN / "mkfs.erofs"), "-d2", "-zlz4hc,12", "-C", "16384", "-T", "1230768000",
                f"--workers={CPU_THREADS}",
                "-U", ODM_UUID,
                f"--fs-config-file={fs_p}",
                f"--file-contexts={fc_p}",
                str(odm_out), str(odm_root),
            ])
            self._run_cmd([str(TOOLS_BIN / "fsck.erofs"), str(odm_out)])
            if _img_uuid(odm_out) != ODM_UUID:
                raise RuntimeError("UUID mismatch for repacked odm.img")
            img_map["odm"] = odm_out
            self.log("info", f"  [EROFS] odm          {odm_out.stat().st_size / 1024**2:7.1f} MiB ({len(odm_cam_libs)} camera algo libs baked, fsck PASS)")

        for p in PHYSICAL_PARTS:
            if p == "boot":
                kinfo = inspect_kernel(str(self.kernel_path))
                if kinfo["kind"] == "zip" and kinfo["zip_member"]:
                    dst_boot = self.work_dir / "boot.img"
                    with zipfile.ZipFile(self.kernel_path, "r") as zf, zf.open(kinfo["zip_member"]) as src, dst_boot.open("wb") as dst:
                        shutil.copyfileobj(src, dst, 1 << 20)
                    img_map["boot"] = dst_boot
                    self.log("info", f"  [KERNEL] Extracted {kinfo['zip_member']} -> {dst_boot}")
                else:
                    img_map["boot"] = self.kernel_path
            elif p == "recovery":
                rinfo = inspect_recovery(str(self.recovery_path))
                if rinfo["kind"] == "zip" and rinfo["zip_member"]:
                    dst_rec = self.work_dir / "recovery.img"
                    with zipfile.ZipFile(self.recovery_path, "r") as zf, zf.open(rinfo["zip_member"]) as src, dst_rec.open("wb") as dst:
                        shutil.copyfileobj(src, dst, 1 << 20)
                    img_map["recovery"] = dst_rec
                    self.log("info", f"  [RECOVERY] Extracted {rinfo['zip_member']} -> {dst_rec}")
                else:
                    img_map["recovery"] = self.recovery_path
            else:
                cand = ready_dir / f"{p}.img"
                if not cand.is_file() and base_pack_imgs and (base_pack_imgs / f"{p}.img").is_file():
                    cand = base_pack_imgs / f"{p}.img"
                if not cand.is_file() and stock_imgs_dir and (stock_imgs_dir / f"{p}.img").is_file():
                    cand = stock_imgs_dir / f"{p}.img"
                if self.options.get("vbmeta_disable_verity", False) and p.startswith("vbmeta") and cand.is_file():
                    patched_vb = out_imgs / f"{p}.img"
                    _patch_vbmeta_flags_0x3(cand, patched_vb)
                    img_map[p] = patched_vb
                    self.log("info", f"  [VBMETA] Patched {p}.img flags -> 0x3 (AVB/verity disabled for clean flash)")
                else:
                    img_map[p] = cand

        total = 0
        for part in LOGICAL_PARTS:
            p = img_map[part]
            if not p.is_file():
                raise RuntimeError(f"Missing logical partition image: {part} ({p})")
            total += (p.stat().st_size + 4095) // 4096 * 4096
        with self._state_lock:
            self._state["super_used"] = total
        self._emit_status()

        head_mib = (SUPER_GROUP_LIMIT - total) / 1024**2
        self.log("info", f"  [SUPER] {total / 1024**2:.1f} / {SUPER_GROUP_LIMIT / 1024**2:.1f} MiB (headroom {head_mib:+.1f} MiB)")
        if total > SUPER_GROUP_LIMIT:
            raise RuntimeError(f"Super partition budget exceeded by {-head_mib:.1f} MiB")

        self._set_step("repack_erofs", "done", 88)
        return img_map

    def _stage_package_zip(self, img_map: dict[str, Path]) -> None:
        self._set_step("package_zip", "running", 90)
        self.log("info", "=== Stage 7/7: Assemble Flashable ZIP ===")

        if self.options["dry_run"]:
            installer_ok = (INSTALLER_DIR / "META-INF/com/google/android/update-binary").is_file()
            self.log(
                "info",
                f"  [DRY-RUN] Installer payload: {'OK' if installer_ok else 'MISSING'} ({INSTALLER_DIR}); "
                f"target ZIP: {self.output_zip}",
            )
            self._set_step("package_zip", "done", 100)
            return

        if self.options["skip_zip"]:
            self.log("info", "  [SKIP] skip_zip enabled — leaving images in work_dir/out_images/")
            self._set_step("package_zip", "done", 100)
            return

        zstd_bin = shutil.which("zstd")
        if not zstd_bin:
            raise RuntimeError("zstd binary not found in PATH")

        self.output_zip.parent.mkdir(parents=True, exist_ok=True)
        tmp_zip = self.output_zip.with_suffix(".zip.tmp")
        if tmp_zip.exists():
            tmp_zip.unlink()

        md5_lines: list[str] = []
        all_parts = list(PHYSICAL_PARTS) + list(LOGICAL_PARTS)
        # Dynamically stamp the actual donor version & kernel name into update-binary
        donor_info = _inspect_donor(str(self.donor_path))
        donor_ver = donor_info.get("display_os_version") or donor_info.get("ota_version") or "17.0.2"
        kernel_label = self.kernel_path.stem if self.kernel_path else "Custom Kernel"
        DET_DT = (2026, 1, 1, 0, 0, 0)

        def _zwrite_bytes(zf: zipfile.ZipFile, arcname: str, data: bytes, compress_type: int = zipfile.ZIP_DEFLATED) -> None:
            zi = zipfile.ZipInfo(arcname, date_time=DET_DT)
            zi.compress_type = compress_type
            zi.external_attr = 0o100755 << 16 if arcname.startswith(("bin/", "scripts/", "META-INF/com/google/android/update-binary")) else 0o100644 << 16
            zf.writestr(zi, data)

        def _zwrite_file(zf: zipfile.ZipFile, src: Path, arcname: str, compress_type: int = zipfile.ZIP_DEFLATED) -> None:
            zi = zipfile.ZipInfo(arcname, date_time=DET_DT)
            zi.compress_type = compress_type
            zi.external_attr = (0o100755 if os.access(src, os.X_OK) else 0o100644) << 16
            with src.open("rb") as fh, zf.open(zi, "w", force_zip64=True) as dst:
                shutil.copyfileobj(fh, dst, length=4 * 1024 * 1024)

        with tempfile.TemporaryDirectory(prefix="pb_zst_", dir=str(self.work_dir)) as ztd:
            zst_dir = Path(ztd)
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9, allowZip64=True) as zf:
                ub_raw = (INSTALLER_DIR / "META-INF/com/google/android/update-binary").read_text(encoding="utf-8")
                ub_raw = re.sub(
                    r'ui_print " ColorOS [^"]+ Port -> Realme GT 2 Pro"',
                    f'ui_print " ColorOS {donor_ver} Port -> Realme GT 2 Pro"',
                    ub_raw,
                )
                ub_raw = re.sub(
                    r'ui_print " - WildCustom [^"]+"',
                    f'ui_print " - Kernel: {kernel_label}"',
                    ub_raw,
                )
                _zwrite_bytes(zf, "META-INF/com/google/android/update-binary", ub_raw.encode("utf-8"))
                _zwrite_file(
                    zf,
                    INSTALLER_DIR / "META-INF/com/google/android/updater-script",
                    "META-INF/com/google/android/updater-script",
                )
                for f in sorted((INSTALLER_DIR / "bin/android").iterdir()):
                    if f.is_file():
                        _zwrite_file(zf, f, f"bin/android/{f.name}")
                post_hook = ROM_ROOT / "v2/scripts/port_1702/post_flash_setup.sh"
                if post_hook.is_file():
                    _zwrite_file(zf, post_hook, "scripts/post_flash_setup.sh")

                # Print deterministic raw partition SHA-256 checksums before compression
                self.log("info", "  [SHA256] Raw partition images (pre-zstd):")
                for name in all_parts:
                    raw_h = _sha256_file(img_map[name])
                    self.log("info", f"    {raw_h}  {name}.img")

                # Pipeline: compress with deterministic zstd thread count/level (parity across PC & Colab)
                zst_threads = os.environ.get("PORT_ZSTD_THREADS", "2")
                zst_level = os.environ.get("PORT_ZSTD_LEVEL", "12")

                def _compress_one(part_name: str) -> tuple[str, Path, str]:
                    self._check_cancel()
                    src_img = img_map[part_name]
                    zst_path = zst_dir / f"{part_name}.img.zst"
                    self._run_cmd([zstd_bin, f"-T{zst_threads}", f"-{zst_level}", "-q", "-f", str(src_img), "-o", str(zst_path)])
                    return part_name, zst_path, _md5_file(zst_path)

                self.log("info", f"  Compressing & writing {len(all_parts)} images with zstd -T{zst_threads} -{zst_level} (pipelined)...")
                with ThreadPoolExecutor(max_workers=2) as zpool:
                    pending = [zpool.submit(_compress_one, all_parts[0])] if all_parts else []
                    for idx, name in enumerate(all_parts, 1):
                        if idx < len(all_parts):
                            pending.append(zpool.submit(_compress_one, all_parts[idx]))
                        done_name, zst_path, digest_md5 = pending.pop(0).result()
                        md5_lines.append(f"{digest_md5}  images/{done_name}.img.zst\n")
                        _zwrite_file(zf, zst_path, f"images/{done_name}.img.zst", compress_type=zipfile.ZIP_STORED)
                        zst_path.unlink()
                        self.log("info", f"  [ZST  ] ({idx}/{len(all_parts)}) {done_name}.img.zst added")
                        self._set_step("package_zip", "running", 90 + int(idx * 9 / len(all_parts)))
                _zwrite_bytes(zf, "MD5SUMS", "".join(md5_lines).encode("utf-8"))

        os.replace(tmp_zip, self.output_zip)
        with zipfile.ZipFile(self.output_zip) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimeError(f"ZIP integrity check failed at {bad}")
            n_entries = len(zf.namelist())
        digest = _sha256_file(self.output_zip)
        self.log(
            "info",
            f"  [DONE] {self.output_zip} ({self.output_zip.stat().st_size / 1024**3:.3f} GiB, "
            f"{n_entries} entries, SHA-256: {digest[:16]}...)",
        )
        if self.options.get("cleanup_work_after_build", False):
            cl = cleanup_work_dir(self.work_dir, keep_donor_images=False)
            self.log(
                "info",
                f"  [CLEANUP] Freed {cl['freed_gb']} GiB from {self.work_dir} (disk free now: {cl['free_gb']} GiB)",
            )
        self._set_step("package_zip", "done", 100)

    def run(self) -> dict[str, Any]:
        with self._state_lock:
            self._state["running"] = True
            self._state["error"] = None
        self._emit_status()

        t0 = time.monotonic()
        try:
            inspect_res = self._stage_validate()
            donor_imgs, tree_dir = self._stage_extract_donor(inspect_res)
            patched_sys = self._stage_patch_system(donor_imgs)
            self._stage_prepare_trees(tree_dir, inspect_res)
            self._stage_preflight(tree_dir)
            img_map = self._stage_repack_erofs(tree_dir, donor_imgs, patched_sys)
            self._stage_package_zip(img_map)
            elapsed = time.monotonic() - t0
            self.log("info", f"Build job {self.job_id} completed successfully in {elapsed:.1f}s.")
        except BuildCancelled as exc:
            with self._state_lock:
                self._state["error"] = str(exc)
                for s in self._state["steps"]:
                    if s["status"] == "running":
                        s["status"] = "cancelled"
            self.log("warn", f"Build job {self.job_id} cancelled.")
        except Exception as exc:
            with self._state_lock:
                self._state["error"] = str(exc)
                for s in self._state["steps"]:
                    if s["status"] == "running":
                        s["status"] = "error"
            self.log("error", f"Build job {self.job_id} failed: {exc}")
        finally:
            with self._state_lock:
                self._state["running"] = False
            self._emit_status()

        return self.snapshot()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def fetch_github_release(
    target: str,
    repo: str | None = None,
    dest_dir: str | None = None,
) -> dict[str, Any]:
    """Fetch latest GitHub release asset (.apk/.zip) for colorlab or pui_installer."""
    tgt = (target or "").strip().lower()
    repo_str = (repo or "").strip() or DEFAULT_GITHUB_REPOS.get(tgt, "")
    out: dict[str, Any] = {
        "ok": False,
        "path": "",
        "tag": "",
        "asset_name": "",
        "size_mb": 0.0,
        "repo": repo_str,
        "error": None,
    }
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo_str):
        out["error"] = f"Invalid GitHub repo format (expected owner/repo): {repo_str!r}"
        return out

    api_url = f"https://api.github.com/repos/{repo_str}/releases/latest"
    headers = {
        "User-Agent": "GT2Pro-Port-Builder",
        "Accept": "application/vnd.github+json",
    }
    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            rel = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            out["error"] = f"GitHub API rate limit or access denied (HTTP 403) for {repo_str}"
        elif exc.code == 404:
            out["error"] = f"No latest release found for {repo_str} (HTTP 404)"
        else:
            out["error"] = f"GitHub API error HTTP {exc.code}: {exc.reason}"
        return out
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        out["error"] = f"Network/API error querying {repo_str}: {exc}"
        return out

    tag = str(rel.get("tag_name") or rel.get("name") or "")
    out["tag"] = tag
    assets = [a for a in (rel.get("assets") or []) if isinstance(a, dict) and a.get("browser_download_url")]

    def _pick_asset(items: list[dict[str, Any]]) -> dict[str, Any] | None:
        if tgt == "pui_installer":
            for a in items:
                n = str(a.get("name", "")).lower()
                if n.endswith(".zip") and "magisk" in n:
                    return a
            for a in items:
                if str(a.get("name", "")).lower().endswith(".zip"):
                    return a
            for a in items:
                if str(a.get("name", "")).lower().endswith(".apk"):
                    return a
            return None
        if tgt == "colorlab":
            for a in items:
                if str(a.get("name", "")).lower().endswith(".apk"):
                    return a
            return None
        for ext in (".apk", ".zip"):
            for a in items:
                if str(a.get("name", "")).lower().endswith(ext):
                    return a
        return None

    chosen = _pick_asset(assets)
    if not chosen:
        names = [str(a.get("name", "")) for a in assets]
        out["error"] = f"No matching .apk/.zip asset in {repo_str} ({tag}); found: {names or 'none'}"
        return out

    asset_name = Path(str(chosen["name"])).name
    dl_url = str(chosen["browser_download_url"])
    target_dir = Path(dest_dir or DEFAULT_DOWNLOADS_DIR)
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        dst_path = target_dir / asset_name
        tmp_path = target_dir / f".{asset_name}.part"
        dl_req = urllib.request.Request(dl_url, headers={"User-Agent": "GT2Pro-Port-Builder"})
        with urllib.request.urlopen(dl_req, timeout=60) as resp, tmp_path.open("wb") as fh:
            shutil.copyfileobj(resp, fh, 1 << 16)
        os.replace(tmp_path, dst_path)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
        out["error"] = f"Failed downloading {asset_name}: {exc}"
        return out

    out["ok"] = True
    out["path"] = str(dst_path)
    out["asset_name"] = asset_name
    out["size_mb"] = round(dst_path.stat().st_size / (1024 ** 2), 3)
    return out
