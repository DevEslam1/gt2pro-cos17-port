#!/usr/bin/env python3
"""Build or inspect the standalone Realme GT 2 Pro Base Pack (gt2pro_base_pack.tar.zst).

Packages the 13 fixed GT 2 Pro hardware/boot images + OS overlay assets (VNDK v32,
SM8450 GPU drivers, samsung1024 display/EyeProtect, ADFR 2.0 VRR, overlays, GMS,
Egypt carriers, and Camera 17.0.2 safe libs) into a single zstd tarball using a
zero-copy symlink staging tree so no extra raw disk space is needed.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROM_ROOT = Path("/run/media/eslam/linux/rom")
V2_ROOT = ROM_ROOT / "v2"
V2_IMGS = V2_ROOT / "40_out/images"
V2_TREE = V2_ROOT / "30_tree"
GT2_UNPACKED = ROM_ROOT / "work/unpacked/gt2"
ADDONS_DIR = ROM_ROOT / "inputs/addons"
DEFAULT_OUT = Path("/run/media/eslam/Data/gt2pro_base_pack.tar.zst")

FIXED_IMAGES = (
    "odm.img",
    "vendor.img",
    "boot.img",
    "vendor_boot.img",
    "vendor_dlkm.img",
    "recovery.img",
    "dtbo.img",
    "odm_dlkm.img",
    "vbmeta.img",
    "vbmeta_system.img",
    "vbmeta_vendor.img",
    "my_preload.img",
    "my_company.img",
)

# Relative paths under v2/30_tree/ (glob patterns supported)
OS_OVERLAY_PATTERNS: list[str] = [
    # system_ext
    "system_ext/apex/com.android.vndk.v32.apex",
    "system_ext/priv-app/DolbyServiceBridge",
    "system_ext/priv-app/ChargeLimit",
    "system_ext/priv-app/ColorLab",
    "system_ext/app/OplusOtaStub",
    "system_ext/bin/gt2pro_*.sh",
    "system_ext/etc/init/gt2pro_*.rc",
    "system_ext/etc/sysconfig/dolby_service_bridge.xml",
    "system_ext/etc/sysconfig/charge_limit.xml",
    "system_ext/etc/default-permissions/gt2pro_charge_limit.xml",
    "system_ext/etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml",
    # product
    "product/overlay",
    "product/bin/init.oplus.nandswap.sh",
    # my_product (GT2 hardware, display, GPU, libs, bootanimation, GMS)
    "my_product/vendor/etc",
    "my_product/etc/extension",
    "my_product/etc/permissions",
    "my_product/etc/display_brightness",
    "my_product/etc/camera",
    "my_product/etc/sysconfig",
    "my_product/etc/refresh_rate_config.xml",
    "my_product/etc/sys_resolution_switch_config.xml",
    "my_product/etc/sys_display_feature_config.xml",
    "my_product/etc/multimedia_display_*",
    "my_product/etc/bsp_memory_app_heap_opt_list.xml",
    "my_product/priv-app/GTMode",
    "my_product/overlay",
    "my_product/app/com.oplus.gpudrivers.sm8450.api31",
    "my_product/app/com.oplus.vulkanLayer",
    "my_product/lib",
    "my_product/lib64",
    "my_product/media/bootanimation/bootanimation.zip",
    "my_product/priv-app/GmsCore",
    "my_product/priv-app/Phonesky",
    "my_product/priv-app/GoogleOneTimeInitializer",
    "my_product/priv-app/GooglePartnerSetup",
    "my_product/app/LatinImeGoogle",
    "my_product/app/TrichromeLibrary64",
    "my_product/app/WebViewGoogle64",
    "my_product/non_overlay/priv-app/GoogleFeedback",
    # my_region (Egypt carriers + EUEX configs)
    "my_region/global/etc/extension",
    "my_region/etc/oplus_carrier_config.xml",
    "my_region/etc/battery/sys_deviceidle_whitelist.xml",
    "my_region/etc/cellular_network_config.xml",
    "my_region/etc/wifi_network_config.xml",
    "my_region/etc/engineermode/config.json",
    "my_region/R/etc/extension/com.oplus.app-features.xml",
    "my_region/etc/extension/sys_hans_config.xml",
    # my_stock
    "my_stock/etc/extension/realme_stock_app_common_extend_features.xml",
    "my_stock/etc/permissions/privapp-permissions-com.coloros.weather2.xml",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dir_size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    total = 0
    for root, _dirs, files in os.walk(path):
        for fn in files:
            p = Path(root) / fn
            try:
                if not p.is_symlink():
                    total += p.stat().st_size
            except OSError:
                pass
    return total


def inspect_base_pack(pack_path: Path) -> dict[str, Any]:
    """Read manifest.json from an existing gt2pro_base_pack.tar.zst without full extract."""
    if not pack_path.is_file():
        return {"ok": False, "exists": False, "path": str(pack_path), "error": "Base pack not found"}
    zstd_bin = shutil.which("zstd")
    if not zstd_bin:
        return {"ok": False, "exists": True, "path": str(pack_path), "error": "zstd not installed"}
    try:
        res = subprocess.run(
            ["tar", "--use-compress-program=zstd", "-xOf", str(pack_path), "manifest.json"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if res.returncode != 0:
            return {"ok": False, "exists": True, "path": str(pack_path), "error": res.stderr.strip()[:300]}
        manifest = json.loads(res.stdout)
        return {
            "ok": True,
            "exists": True,
            "path": str(pack_path),
            "size_bytes": pack_path.stat().st_size,
            "manifest": manifest,
        }
    except Exception as exc:
        return {"ok": False, "exists": True, "path": str(pack_path), "error": str(exc)}


def build_base_pack(output_path: Path = DEFAULT_OUT, zstd_level: int = 6) -> dict[str, Any]:
    zstd_bin = shutil.which("zstd")
    tar_bin = shutil.which("tar")
    if not zstd_bin or not tar_bin:
        raise SystemExit("Both 'tar' and 'zstd' are required to build the Base Pack.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = output_path.with_suffix(output_path.suffix + ".tmp")
    if tmp_out.exists():
        tmp_out.unlink()

    manifest: dict[str, Any] = {
        "format": "gt2pro_base_pack_v1",
        "device": "RMX3301 (Realme GT 2 Pro / SM8450)",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "images": {},
        "os_overlay_entries": [],
        "addons": [],
        "missing_optional": [],
    }

    with tempfile.TemporaryDirectory(prefix="gt2_basepack_stage_") as stage_str:
        stage = Path(stage_str)
        img_stage = stage / "images"
        ov_stage = stage / "os_overlay"
        addons_stage = stage / "addons"
        img_stage.mkdir(parents=True)
        ov_stage.mkdir(parents=True)
        addons_stage.mkdir(parents=True)

        # 1. Fixed hardware & boot images
        missing_imgs: list[str] = []
        raw_total = 0
        for name in FIXED_IMAGES:
            src = V2_IMGS / name
            if not src.is_file():
                missing_imgs.append(name)
                continue
            os.symlink(src, img_stage / name)
            sz = src.stat().st_size
            raw_total += sz
            manifest["images"][name] = {
                "size": sz,
                "sha256": sha256_file(src),
            }
            print(f"  [IMG] {name:<22} {sz / 1024**2:8.2f} MiB", flush=True)

        if missing_imgs:
            raise SystemExit(f"Missing required fixed images in {V2_IMGS}: {', '.join(missing_imgs)}")

        # 2. OS overlay assets from v2/30_tree/
        for pattern in OS_OVERLAY_PATTERNS:
            matches = sorted(glob.glob(str(V2_TREE / pattern)))
            if not matches:
                manifest["missing_optional"].append(pattern)
                continue
            for m_str in matches:
                src = Path(m_str)
                rel = src.relative_to(V2_TREE)
                dst = ov_stage / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists() and not dst.is_symlink():
                    os.symlink(src, dst)
                sz = dir_size(src)
                raw_total += sz
                manifest["os_overlay_entries"].append({"path": str(rel), "size": sz})

        # 2b. Ensure stock GT2 ADFR 2.0 VRR config is always included
        gt2_vrr = GT2_UNPACKED / "my_product/etc/oplus_vrr_config.json"
        if gt2_vrr.is_file():
            dst = ov_stage / "my_product/etc/oplus_vrr_config.json"
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() or dst.is_symlink():
                dst.unlink()
            os.symlink(gt2_vrr, dst)
            manifest["os_overlay_entries"].append({
                "path": "my_product/etc/oplus_vrr_config.json",
                "size": gt2_vrr.stat().st_size,
                "source": "gt2_stock_adfr2",
            })

        # 3. Camera 17.0.2 safe libs KSU zip (if present)
        cam_libs = ADDONS_DIR / "GT2Pro_Cam1702_Libs_KSU.zip"
        if cam_libs.is_file():
            os.symlink(cam_libs, addons_stage / cam_libs.name)
            sz = cam_libs.stat().st_size
            raw_total += sz
            manifest["addons"].append({"name": cam_libs.name, "size": sz, "sha256": sha256_file(cam_libs)})

        manifest["raw_total_bytes"] = raw_total
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

        print(
            f"\n== Archiving {len(manifest['images'])} images + {len(manifest['os_overlay_entries'])} overlay entries "
            f"({raw_total / 1024**3:.2f} GiB raw) -> {output_path} ==",
            flush=True,
        )
        # Stream tar -h (dereference top-level symlinks) | zstd directly to output
        tar_proc = subprocess.Popen(
            [tar_bin, "-C", str(stage), "-chf", "-", "manifest.json", "images", "os_overlay", "addons"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        zstd_proc = subprocess.Popen(
            [zstd_bin, "-T0", f"-{zstd_level}", "-q", "-f", "-o", str(tmp_out)],
            stdin=tar_proc.stdout,
            stderr=subprocess.PIPE,
        )
        assert tar_proc.stdout is not None
        tar_proc.stdout.close()
        _, z_err = zstd_proc.communicate()
        _, t_err = tar_proc.communicate()
        if tar_proc.returncode != 0:
            raise SystemExit(f"tar failed ({tar_proc.returncode}): {t_err.decode(errors='replace')[-1000:]}")
        if zstd_proc.returncode != 0:
            raise SystemExit(f"zstd failed ({zstd_proc.returncode}): {z_err.decode(errors='replace')[-1000:]}")

    os.replace(tmp_out, output_path)
    out_sz = output_path.stat().st_size
    print(f"[DONE] {output_path} ({out_sz / 1024**3:.2f} GiB compressed, ratio {out_sz / max(raw_total, 1) * 100:.1f}%)")
    return {
        "ok": True,
        "path": str(output_path),
        "size_bytes": out_sz,
        "raw_total_bytes": raw_total,
        "image_count": len(manifest["images"]),
        "overlay_count": len(manifest["os_overlay_entries"]),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Build or verify GT2 Pro Standalone Base Pack (.tar.zst)")
    ap.add_argument("-o", "--output", type=Path, default=DEFAULT_OUT, help=f"Output path (default: {DEFAULT_OUT})")
    ap.add_argument("-l", "--level", type=int, default=6, help="zstd compression level (default: 6)")
    ap.add_argument("--verify", action="store_true", help="Inspect existing Base Pack manifest")
    args = ap.parse_args()

    if args.verify:
        res = inspect_base_pack(args.output)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        sys.exit(0 if res.get("ok") else 1)

    build_base_pack(args.output, args.level)


if __name__ == "__main__":
    main()
