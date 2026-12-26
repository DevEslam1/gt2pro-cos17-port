#!/usr/bin/env python3
"""ADB Health Check, Fastboot Partition Flasher & Post-Flash Automation for GT2 Pro."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

DEFAULT_OUT_IMAGES = Path("/run/media/eslam/Data/op16_1702_port/out_images")
FALLBACK_OUT_IMAGES = Path("/run/media/eslam/linux/rom/v2/40_out/images")

FLASHABLE_PARTITIONS = (
    "system",
    "system_ext",
    "product",
    "my_product",
    "my_stock",
    "my_region",
    "my_manifest",
    "my_carrier",
    "odm",
    "vendor",
    "vendor_dlkm",
    "boot",
    "vendor_boot",
    "dtbo",
    "recovery",
)


def _run(cmd: list[str], timeout: int = 15) -> tuple[int, str, str]:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return res.returncode, res.stdout.strip(), res.stderr.strip()
    except FileNotFoundError:
        return 127, "", f"binary not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout after {timeout}s"


def _adb_shell(shell_cmd: str, timeout: int = 10) -> tuple[int, str]:
    rc, out, err = _run(["adb", "shell", shell_cmd], timeout=timeout)
    return rc, out if out else err


def get_device_status(images_dir: str | None = None) -> dict[str, Any]:
    """Detect connected device (ADB / Fastboot) and list available partition images."""
    adb_bin = shutil.which("adb")
    fb_bin = shutil.which("fastboot")
    mode = "none"
    serial = ""
    info: dict[str, str] = {}

    if adb_bin:
        rc, out, _ = _run(["adb", "devices", "-l"], timeout=5)
        if rc == 0:
            for ln in out.splitlines()[1:]:
                parts = ln.split()
                if len(parts) >= 2 and parts[1] == "device":
                    mode = "adb"
                    serial = parts[0]
                    break
    if mode == "adb":
        _, model = _adb_shell("getprop ro.product.model")
        _, ota = _adb_shell("getprop ro.build.display.ota")
        _, disp = _adb_shell("getprop ro.build.display.id")
        _, kern = _adb_shell("uname -r")
        _, enf = _adb_shell("getenforce")
        info = {
            "model": model,
            "ota": ota or disp,
            "kernel": kern,
            "selinux": enf,
        }
    elif fb_bin:
        rc, out, _ = _run(["fastboot", "devices"], timeout=5)
        if rc == 0:
            for ln in out.splitlines():
                parts = ln.split()
                if len(parts) >= 2 and "fastboot" in parts[1]:
                    mode = "fastboot"
                    serial = parts[0]
                    _, _, fb_err = _run(["fastboot", "getvar", "is-userspace"], timeout=5)
                    if "yes" in fb_err.lower():
                        mode = "fastbootd"
                    break

    # List available .img files
    img_root = Path(images_dir) if images_dir else DEFAULT_OUT_IMAGES
    if not img_root.is_dir():
        img_root = FALLBACK_OUT_IMAGES
    available_images: list[dict[str, Any]] = []
    if img_root.is_dir():
        for part in FLASHABLE_PARTITIONS:
            p = img_root / f"{part}.img"
            if p.is_file():
                available_images.append({
                    "partition": part,
                    "path": str(p),
                    "size_bytes": p.stat().st_size,
                    "size_mb": round(p.stat().st_size / (1024 * 1024), 1),
                })

    return {
        "ok": True,
        "mode": mode,
        "serial": serial,
        "info": info,
        "adb_installed": bool(adb_bin),
        "fastboot_installed": bool(fb_bin),
        "images_dir": str(img_root),
        "available_images": available_images,
    }


def _hc(cid: str, title: str, status: str, detail: str) -> dict[str, Any]:
    return {"id": cid, "title": title, "status": status, "detail": detail}


def run_health_check() -> dict[str, Any]:
    """Run fast 15s live ADB post-boot health check on the connected GT2 Pro."""
    st = get_device_status()
    if st["mode"] != "adb":
        return {
            "ok": False,
            "error": f"الجهاز غير متصل بوضع ADB حالياً (الحالة: {st['mode']})",
            "checks": [],
            "summary": {"pass": 0, "warn": 0, "fail": 1, "total": 1},
        }

    checks: list[dict[str, Any]] = []

    # 1. Boot completed & uptime
    _, boot_done = _adb_shell("getprop sys.boot_completed")
    _, uptime = _adb_shell("uptime -p 2>/dev/null || uptime")
    checks.append(_hc(
        "boot", "حالة الإقلاع (Boot & Uptime)",
        "pass" if boot_done.strip() == "1" else "fail",
        f"sys.boot_completed={boot_done.strip()} | {uptime.strip()[:80]}",
    ))

    # 2. SELinux Enforcing + AVC denials
    _, enf = _adb_shell("getenforce")
    _, avc_out = _adb_shell("su -c 'dmesg | grep -c \"avc:  denied\"' 2>/dev/null || echo N/A")
    avc_str = avc_out.splitlines()[-1].strip() if avc_out else "N/A"
    enf_ok = enf.strip() == "Enforcing"
    avc_warn = avc_str.isdigit() and int(avc_str) > 20
    checks.append(_hc(
        "selinux", "SELinux & AVC Denials",
        "fail" if not enf_ok else ("warn" if avc_warn else "pass"),
        f"Mode: {enf.strip()} | AVC denials: {avc_str}",
    ))

    # 3. Crash buffer (SystemUI / Bluetooth / Camera)
    _, crash_txt = _adb_shell("logcat -b crash -d -t 80 2>/dev/null")
    fatal_lines = [ln for ln in crash_txt.splitlines() if "FATAL EXCEPTION" in ln or "Fatal signal" in ln]
    bad_hits = [
        k for k in ("broadcaster.cc", "com.android.systemui", "com.oplus.camera", "bluetooth")
        if k in crash_txt.lower()
    ]
    if bad_hits:
        checks.append(_hc("crashes", "سجل الانهيارات (logcat -b crash)", "fail",
                          f"تم رصد crash لـ: {', '.join(bad_hits)} ({len(fatal_lines)} أحداث)"))
    elif fatal_lines:
        checks.append(_hc("crashes", "سجل الانهيارات (logcat -b crash)", "warn",
                          f"يوجد {len(fatal_lines)} crash غير حرج في logcat -b crash"))
    else:
        checks.append(_hc("crashes", "سجل الانهيارات (logcat -b crash)", "pass",
                          "0 crashes في logcat -b crash"))

    # 4. SystemUI PID & SELinux context (must be u:r:platform_app)
    _, sui_ps = _adb_shell("ps -AZ | grep 'com.android.systemui$' | head -n 1")
    if "u:r:platform_app" in sui_ps:
        checks.append(_hc("systemui", "SystemUI (platform_app)", "pass", sui_ps[:110]))
    elif sui_ps:
        checks.append(_hc("systemui", "SystemUI (platform_app)", "fail",
                          f"يعمل بصلاحية خاطئة (تأكد من البصمة الأصلية!): {sui_ps[:90]}"))
    else:
        checks.append(_hc("systemui", "SystemUI (platform_app)", "fail", "SystemUI غير شغال!"))

    # 5. Bluetooth LE Audio / BAP prop
    _, bap = _adb_shell("getprop bluetooth.profile.bap.broadcast.source.enabled")
    checks.append(_hc(
        "bluetooth", "إعدادات البلوتوث (BAP Off)",
        "pass" if bap.strip().lower() in ("false", "0", "") else "fail",
        f"bap.broadcast.source.enabled={bap.strip() or '(unset)'}",
    ))

    # 6. Camera dexopt status (speed)
    _, cam_dex = _adb_shell("dumpsys package com.oplus.camera | grep -m 1 'status='")
    if "status=speed" in cam_dex:
        checks.append(_hc("camera_dex", "تسريع كاميرا 17.0.2 (dex2oat speed)", "pass", cam_dex.strip()[:90]))
    else:
        checks.append(_hc("camera_dex", "تسريع كاميرا 17.0.2 (dex2oat speed)", "warn",
                          f"الحالة: {cam_dex.strip()[:80] or 'غير معروفة'} — اضغط زر Post-Flash لتشغيل speed"))

    # 7. LTPO / ADFR 2.0 config
    _, vrr_check = _adb_shell("grep -E 'adfr_enable|hw_enable' /my_product/etc/oplus_vrr_config.json 2>/dev/null | head -n 4")
    if "adfr_enable" in vrr_check:
        checks.append(_hc("ltpo", "إعدادات الشاشة LTPO (ADFR 2.0)", "pass",
                          " ".join(vrr_check.split())[:100]))
    else:
        checks.append(_hc("ltpo", "إعدادات الشاشة LTPO (ADFR 2.0)", "warn",
                          "تعذّر التحقق من adfr_enable في /my_product/etc/oplus_vrr_config.json"))

    # 8. Kernel & KSU modules
    _, kern = _adb_shell("uname -r")
    _, ksu_dis = _adb_shell("su -c 'ls /data/adb/modules/*/disable 2>/dev/null | wc -l' 2>/dev/null || echo 0")
    dis_str = ksu_dis.splitlines()[-1].strip() if ksu_dis else "0"
    checks.append(_hc(
        "kernel_ksu", "الكيرنل وموديولات KernelSU",
        "pass",
        f"Kernel: {kern.strip()} | Disabled KSU modules: {dis_str}",
    ))

    counts = {
        "pass": sum(1 for c in checks if c["status"] == "pass"),
        "warn": sum(1 for c in checks if c["status"] == "warn"),
        "fail": sum(1 for c in checks if c["status"] == "fail"),
        "total": len(checks),
    }
    return {
        "ok": counts["fail"] == 0,
        "device": st["info"],
        "serial": st["serial"],
        "summary": counts,
        "checks": checks,
    }


def run_post_flash_adb() -> dict[str, Any]:
    """Run zero-manual-ADB post-flash optimization on a booted device."""
    st = get_device_status()
    if st["mode"] != "adb":
        return {"ok": False, "error": f"الجهاز غير متصل بوضع ADB (الحالة: {st['mode']})"}
    logs: list[str] = []
    # 1. Compile OplusCamera with speed profile
    rc, out = _adb_shell("cmd package compile -m speed -f com.oplus.camera", timeout=90)
    logs.append(f"[dex2oat com.oplus.camera] rc={rc} {out}")

    # 2. Check SystemUI context & packages.xml cert index
    _, sui_ps = _adb_shell("ps -AZ | grep 'com.android.systemui$' | head -n 1")
    logs.append(f"[SystemUI] {sui_ps or 'not running'}")

    # 3. Install KSU service.d post-flash hook if KernelSU is present
    hook_src = Path("/run/media/eslam/linux/rom/v2/scripts/port_1702/post_flash_setup.sh")
    _, has_ksu = _adb_shell("su -c '[ -d /data/adb/service.d ] && echo YES || echo NO'")
    if "YES" in has_ksu and hook_src.is_file():
        _run(["adb", "push", str(hook_src), "/data/local/tmp/99_gt2pro_postflash.sh"], timeout=15)
        rc2, out2 = _adb_shell(
            "su -c 'mv /data/local/tmp/99_gt2pro_postflash.sh /data/adb/service.d/99_gt2pro_postflash.sh "
            "&& chmod 0755 /data/adb/service.d/99_gt2pro_postflash.sh'"
        )
        logs.append(f"[KSU service.d hook] installed (rc={rc2}) {out2}")

    return {"ok": rc == 0, "logs": logs}


def flash_partitions(
    partitions: list[str],
    images_dir: str | None = None,
    reboot_after: bool = False,
    on_log: Callable[[str, str], None] | None = None,
) -> dict[str, Any]:
    """Flash selected partition images via fastboot/fastbootd."""
    def emit(lvl: str, msg: str) -> None:
        if on_log:
            on_log(lvl, msg)

    st = get_device_status(images_dir)
    if st["mode"] not in ("fastboot", "fastbootd"):
        return {
            "ok": False,
            "error": f"الجهاز لازم يكون في وضع fastboot / fastbootd (الحالة الحالية: {st['mode']})",
        }
    if not partitions:
        return {"ok": False, "error": "لم يتم اختيار أي بارتشن للتفليش"}

    img_root = Path(st["images_dir"])
    flashed: list[str] = []
    for part in partitions:
        if part not in FLASHABLE_PARTITIONS:
            return {"ok": False, "error": f"بارتشن غير مدعوم: {part}"}
        img = img_root / f"{part}.img"
        if not img.is_file():
            return {"ok": False, "error": f"الصورة غير موجودة: {img}"}

        emit("info", f"[FLASH] fastboot flash {part} {img.name} ({img.stat().st_size / 1024**2:.1f} MiB)...")
        rc, out, err = _run(["fastboot", "flash", part, str(img)], timeout=300)
        combined = (out + "\n" + err).strip()
        if rc != 0:
            emit("error", f"[FLASH] فشل تفليش {part}: {combined[-400:]}")
            return {"ok": False, "error": f"فشل تفليش {part}: {combined[-300:]}", "flashed": flashed}
        emit("ok", f"[FLASH] تم تفليش {part} بنجاح")
        flashed.append(part)

    if reboot_after:
        emit("info", "[FLASH] إعادة تشغيل الجهاز...")
        _run(["fastboot", "reboot"], timeout=15)

    return {"ok": True, "flashed": flashed, "rebooted": reboot_after}
