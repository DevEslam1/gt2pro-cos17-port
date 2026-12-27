#!/usr/bin/env python3
"""Smart Donor Diff & Preflight Guard for Realme GT 2 Pro ColorOS 17 ports.

Scans a port tree (or unpacked donor/port directory) before packaging or flashing
to catch every known 17.0.2+ regression:
  - Missing VNDK v32 / SM8450 GPU drivers (Realme logo hang)
  - Re-signed SystemUI.apk (drops from platform_app to priv_app -> crash-loop)
  - Missing SELinux property_contexts (browser_swipeup_anim)
  - Enabled BT LE Audio / BAP props (broadcaster.cc:1532 crash-loop)
  - Leaked OP16 25825 overlays, 9000 mAh power_profile.xml, Omoji.opex, app/OTA
  - Wrong LTPO / VRR config (missing GT2 ADFR 2.0)
  - Camera 17.0.2 native deps (libODNN.so libzlib.so check, libAncFilter.so stub guard)
  - stage92 3-unit VerifyError fix & opcode guards
  - Egypt carrier configs (60201-60204)
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any

ROM_ROOT = Path("/run/media/eslam/linux/rom")
V2_ROOT = ROM_ROOT / "v2"
APKSIGNER = ROM_ROOT / "tools/android-build/build-tools/35.0.1/android-15/apksigner"
DEFAULT_TREE = Path("/run/media/eslam/Data/op16_1702_port/tree")
DEFAULT_CAMERA_LIBS_ZIP = ROM_ROOT / "inputs/addons/GT2Pro_Cam1702_Libs_KSU.zip"


def _check(cid: str, title: str, status: str, detail: str, fix_hint: str = "") -> dict[str, Any]:
    return {
        "id": cid,
        "title": title,
        "status": status,  # "pass" | "warn" | "fail"
        "detail": detail,
        "fix_hint": fix_hint,
    }


def _find_tree(tree_path: str | None) -> Path | None:
    candidates = []
    if tree_path:
        p = Path(tree_path)
        candidates.extend([p, p / "tree"])
    candidates.extend([
        DEFAULT_TREE,
        Path("/run/media/eslam/Data/port_builder_work/tree"),
        V2_ROOT / "30_tree",
    ])
    for c in candidates:
        if c.is_dir() and ((c / "my_product").is_dir() or (c / "system_ext").is_dir()):
            return c
    return None


def _check_systemui_sig(tree: Path) -> dict[str, Any]:
    apk = tree / "system_ext/priv-app/SystemUI/SystemUI.apk"
    if not apk.is_file():
        return _check("systemui_sig", "بصمة SystemUI الأصلية (O=Oplus)", "warn",
                      f"SystemUI.apk غير موجود في {apk}", "تأكد من تفكيك system_ext")
    if not APKSIGNER.is_file():
        return _check("systemui_sig", "بصمة SystemUI الأصلية (O=Oplus)", "warn",
                      "apksigner غير موجود للفحص", "ثبّت build-tools")
    res = subprocess.run(
        [str(APKSIGNER), "verify", "--print-certs", str(apk)],
        capture_output=True, text=True, timeout=20,
    )
    out = res.stdout + "\n" + res.stderr
    if res.returncode == 0 and ("O=Oplus" in out or "O=OPPO" in out or "CN=oplus" in out.lower()):
        dn_line = next((ln.strip() for ln in out.splitlines() if "certificate DN:" in ln), "O=Oplus")
        return _check("systemui_sig", "بصمة SystemUI الأصلية (O=Oplus)", "pass", dn_line)
    return _check(
        "systemui_sig",
        "بصمة SystemUI الأصلية (O=Oplus)",
        "fail",
        "SystemUI.apk مُعاد توقيعه أو بصمته غير أصلية — هيسبب crash-loop في platform_app!",
        "استرجع SystemUI.apk الأصلي من الدونر بدون re-sign",
    )


def _check_camera_libs(tree: Path, cam_libs_zip: Path) -> dict[str, Any]:
    issues: list[str] = []
    notes: list[str] = []

    # 1. Check my_product/build.prop does not enable camera pre-log spam
    mp_prop = tree / "my_product/build.prop"
    if mp_prop.is_file():
        txt = mp_prop.read_text(encoding="utf-8", errors="replace")
        if re.search(r"^\s*persist\.sys\.camera\.enable\.all\.log\.in\.pre\s*=\s*(1|true)", txt, re.M | re.I):
            issues.append("persist.sys.camera.enable.all.log.in.pre ما زالت مفعّلة (تسبب log spam)")

    # 2. Check donor camera apex removed
    if (tree / "my_product/apex/com.oplus.camera.app.apex").exists():
        issues.append("my_product/apex/com.oplus.camera.app.apex موجود (لازم يتحذف)")

    # 3. Check libODNN.so inside GT2Pro_Cam1702_Libs_KSU.zip for libzlib.so vs libz.so
    readelf = shutil.which("readelf")
    if cam_libs_zip.is_file():
        with zipfile.ZipFile(cam_libs_zip) as zf:
            names = zf.namelist()
            if any("libAncFilter.so" in n for n in names):
                info = next(zf.getinfo(n) for n in names if "libAncFilter.so" in n)
                if info.file_size < 16384:
                    issues.append(f"libAncFilter.so في حزمة المكتبات حجمه {info.file_size} B (stub خطر!)")
            odnn = next((n for n in names if n.endswith("libODNN.so")), None)
            if odnn:
                raw = zf.read(odnn)
                if b"libzlib.so\x00" in raw:
                    issues.append("libODNN.so ما زالت تطلب libzlib.so بدلاً من libz.so!")
                else:
                    notes.append("libODNN.so → libz.so ✓")
            notes.append(f"حزمة المكتبات جاهزة ({len(names)} عنصر)")
    else:
        issues.append(f"ملف مكتبات الكاميرا غير موجود: {cam_libs_zip.name}")

    # 4. If odm tree exists, verify libAncFilter.so is NOT the 5.9KB stub
    odm_anc = tree / "odm/lib64/libAncFilter.so"
    if odm_anc.is_file() and odm_anc.stat().st_size < 16384:
        issues.append(f"odm/lib64/libAncFilter.so هو stub ({odm_anc.stat().st_size} B) — هيبوظ الفلاتر!")

    if issues:
        return _check("camera_1702", "فحص مكتبات كاميرا 17.0.2 (ELF / Stubs)", "fail",
                      " | ".join(issues), "شغّل stage129_camera_1702.py أو استخدم GT2Pro_Cam1702_Libs_KSU.zip")
    extra = f" ({', '.join(notes)})" if notes else ""
    if not readelf:
        extra += " [readelf optional]"
    return _check("camera_1702", "فحص مكتبات كاميرا 17.0.2 (ELF / Stubs)", "pass",
                  f"مكتبات الكاميرا سليمة، libAncFilter محمي، وبدون log spam{extra}")


def scan_port_guard(
    tree_path: str | None = None,
    camera_libs_zip: str | None = None,
) -> dict[str, Any]:
    """Run all Donor Diff & Preflight Guard checks and return structured report."""
    tree = _find_tree(tree_path)
    cam_zip = Path(camera_libs_zip) if camera_libs_zip else DEFAULT_CAMERA_LIBS_ZIP
    checks: list[dict[str, Any]] = []

    if tree is None:
        checks.append(_check(
            "tree_missing",
            "شجرة البورت المفكوكة",
            "warn",
            "لم يتم العثور على شجرة بورت مفكوكة حالياً (سيتم فحصها تلقائياً أثناء البناء).",
            "اختر مجلد tree مفكوك أو شغّل Build أولاً",
        ))
    else:
        # 1. Boot blockers: VNDK v32 & SM8450 GPU driver
        vndk = tree / "system_ext/apex/com.android.vndk.v32.apex"
        gpu = tree / "my_product/app/com.oplus.gpudrivers.sm8450.api31"
        boot_missing = []
        if not vndk.is_file():
            boot_missing.append("com.android.vndk.v32.apex")
        if not gpu.is_dir():
            boot_missing.append("com.oplus.gpudrivers.sm8450.api31")
        if boot_missing:
            checks.append(_check("boot_assets", "ملفات الإقلاع الأساسية (VNDK v32 + SM8450 GPU)", "fail",
                                 f"ناقص: {', '.join(boot_missing)} (يسبب ثبات على شعار ريلمي)",
                                 "تأكد من حقن طبقة Base Pack / os_overlay"))
        else:
            checks.append(_check("boot_assets", "ملفات الإقلاع الأساسية (VNDK v32 + SM8450 GPU)", "pass",
                                 "com.android.vndk.v32.apex و com.oplus.gpudrivers.sm8450.api31 موجودين"))

        # 2. SystemUI original OPPO signature
        checks.append(_check_systemui_sig(tree))

        # 3. SELinux browser_swipeup_anim property_contexts
        pc = tree / "system_ext/etc/selinux/system_ext_property_contexts"
        if pc.is_file() and "sys.persist.browser_swipeup_anim.enable" in pc.read_text(encoding="utf-8", errors="replace"):
            checks.append(_check("selinux_ctx", "SELinux property_contexts (SystemUI)", "pass",
                                 "sys.persist.browser_swipeup_anim.enable معرّفة بـ theme_prop:s0"))
        else:
            checks.append(_check("selinux_ctx", "SELinux property_contexts (SystemUI)", "fail",
                                 "sys.persist.browser_swipeup_anim.enable ناقصة من system_ext_property_contexts",
                                 "أضفها بـ u:object_r:theme_prop:s0"))

        # 4. BT LE Audio / BAP crash-loop guard
        mp_prop = tree / "my_product/build.prop"
        bt_bad: list[str] = []
        if mp_prop.is_file():
            txt = mp_prop.read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r"^\s*(bluetooth\.profile\.bap\.[^\s=]+|persist\.sys\.oplus\.bt\.le_audio[^\s=]*)\s*=\s*(.+)$", txt, re.M):
                if m.group(2).strip().lower() in ("true", "1"):
                    bt_bad.append(f"{m.group(1)}={m.group(2).strip()}")
            if "bluetooth.profile.bap.broadcast.source.enabled=false" not in txt:
                bt_bad.append("bap.broadcast.source.enabled=false غير موجودة")
        if bt_bad:
            checks.append(_check("bt_le_audio", "حماية البلوتوث (BAP / LE Audio)", "fail",
                                 f"خصائص مسببة لـ broadcaster.cc crash-loop: {', '.join(bt_bad[:4])}",
                                 "اضبط كل خصائص bap.* و le_audio* على false"))
        else:
            checks.append(_check("bt_le_audio", "حماية البلوتوث (BAP / LE Audio)", "pass",
                                 "كل خصائص BAP/LE Audio مقفولة (false) — لا يوجد crash-loop"))

        # 5. Leaked OP16 bloat / 9000mAh power_profile / Omoji / OTA
        leaks: list[str] = []
        if (tree / "my_stock/priv-app/Omoji.opex").exists() or (tree / "my_stock/app/Omoji.opex").exists():
            leaks.append("Omoji.opex (141 MB)")
        if (tree / "system_ext/app/OTA").exists():
            leaks.append("system_ext/app/OTA")
        if (tree / "product/overlay/Gt2ExtraSmallDisplayOverlay").exists():
            leaks.append("Gt2ExtraSmallDisplayOverlay (يكسر Display & Brightness على 17.0.2)")
        if (tree / "system_ext/priv-app/PUIInstaller").exists() and (tree / "system_ext/priv-app/OppoPackageInstaller").exists():
            leaks.append("تعارض اتنين System PackageInstaller (يسبب bootloop: There must be exactly one installer)")
        pp = tree / "my_product/etc/power_profile/power_profile.xml"
        if pp.is_file() and "9000" in pp.read_text(encoding="utf-8", errors="replace"):
            leaks.append("OP16 power_profile.xml (9000 mAh)")
        ov_dir = tree / "my_product/overlay"
        if ov_dir.is_dir():
            op16_ovs = [p.name for p in ov_dir.iterdir() if "25825" in p.name]
            if op16_ovs:
                leaks.append(f"OP16 overlays ({len(op16_ovs)})")
        if leaks:
            checks.append(_check("op16_leaks", "تنظيف بقايا OP16 والـ Bloatware", "warn",
                                 f"تم رصد بقايا: {', '.join(leaks)}",
                                 "شغّل خطوة تنظيف الأشجار قبل التجميع"))
        else:
            checks.append(_check("op16_leaks", "تنظيف بقايا OP16 والـ Bloatware", "pass",
                                 "لا توجد بقايا OP16 (25825 / 9000mAh / Omoji / OTA)"))

        # 6. LTPO / ADFR 2.0 VRR config
        vrr = tree / "my_product/etc/oplus_vrr_config.json"
        if vrr.is_file():
            vrr_txt = vrr.read_text(encoding="utf-8", errors="replace")
            compact_vrr = vrr_txt.replace(" ", "")
            if '"adfr_enable":true' in compact_vrr and '"400:60"' in compact_vrr:
                checks.append(_check("ltpo_vrr", "ملف الشاشة LTPO ADFR 2.0 (60Hz ليلي + 1-120Hz)", "pass",
                                     "GT2 ADFR 2.0 (adfr_enable=true) مع عتبة 400:60 للإضاءة المنخفضة"))
            elif '"adfr_enable":true' in compact_vrr:
                checks.append(_check("ltpo_vrr", "ملف الشاشة LTPO ADFR 2.0", "pass",
                                     "GT2 ADFR 2.0 (adfr_enable=true) مفعّل"))
            else:
                checks.append(_check("ltpo_vrr", "ملف الشاشة LTPO ADFR 2.0", "warn",
                                     "adfr_enable=false في oplus_vrr_config.json (يوقف هاردوير LTPO على GT2 Pro ويترك auto_counter=0)",
                                     "استخدم GT2 ADFR 2.0 (adfr_enable=true) مع عتبة 400:60"))
        else:
            checks.append(_check("ltpo_vrr", "ملف الشاشة LTPO / ADFR 2.0", "warn",
                                 "oplus_vrr_config.json غير موجود"))

        # 7. Camera 17.0.2 native deps & stub guard
        checks.append(_check_camera_libs(tree, cam_zip))

        # 8. Egypt carriers (60201-60204)
        cc = tree / "my_region/etc/oplus_carrier_config.xml"
        if cc.is_file():
            cc_txt = cc.read_text(encoding="utf-8", errors="replace")
            found_eg = [m for m in ("60201", "60202", "60203", "60204") if m in cc_txt]
            if len(found_eg) == 4:
                checks.append(_check("eg_carriers", "شبكات مصر (Orange/Vodafone/Etisalat/WE)", "pass",
                                     "كل الشبكات الـ 4 (60201-60204) موجودة في oplus_carrier_config.xml"))
            else:
                checks.append(_check("eg_carriers", "شبكات مصر (Orange/Vodafone/Etisalat/WE)", "warn",
                                     f"موجود {len(found_eg)}/4 شبكات فقط ({', '.join(found_eg)})"))
        else:
            checks.append(_check("eg_carriers", "شبكات مصر (Orange/Vodafone/Etisalat/WE)", "warn",
                                 "oplus_carrier_config.xml غير موجود في my_region"))

    # 9. Verify stage92 VerifyError 3-unit patch guard in repo scripts
    s92 = V2_ROOT / "scripts/stage92_contextualsearch.py"
    if s92.is_file():
        s92_txt = s92.read_text(encoding="utf-8", errors="replace")
        if "0x000E, 0x0000, 0x0000" in s92_txt or "0x000e, 0x0000, 0x0000" in s92_txt.lower():
            checks.append(_check("stage92_guard", "حماية باتش DEX (stage92 VerifyError Guard)", "pass",
                                 "stage92 يستخدم 3 وحدات (0x000E, 0x0000, 0x0000) — محمي من لوب 96%"))
        else:
            checks.append(_check("stage92_guard", "حماية باتش DEX (stage92 VerifyError Guard)", "fail",
                                 "stage92 لا يحتوي إصلاح الـ 3 وحدات (خطر VerifyError عند 96%)"))

    # 10. ColorLab privapp-permissions allowlist guard (prevents enforce bootloop)
    if tree is not None and (tree / "system_ext/priv-app/ColorLab/ColorLab.apk").is_file():
        cl_xml = tree / "system_ext/etc/permissions/privapp-permissions-com.gt2pro.colorlab.xml"
        if cl_xml.is_file() and "WRITE_SECURE_SETTINGS" in cl_xml.read_text(encoding="utf-8", errors="replace"):
            checks.append(_check("colorlab_privapp", "صلاحيات ColorLab (privapp-permissions)", "pass",
                                 "privapp-permissions-com.gt2pro.colorlab.xml موجود (محمي من bootloop enforce)"))
        else:
            checks.append(_check("colorlab_privapp", "صلاحيات ColorLab (privapp-permissions)", "fail",
                                 "privapp-permissions-com.gt2pro.colorlab.xml ناقص! (هيسبب bootloop مع ro.control_privapp_permissions=enforce)",
                                 "أضف privapp-permissions-com.gt2pro.colorlab.xml داخل system_ext/etc/permissions/"))

    counts = {
        "pass": sum(1 for c in checks if c["status"] == "pass"),
        "warn": sum(1 for c in checks if c["status"] == "warn"),
        "fail": sum(1 for c in checks if c["status"] == "fail"),
        "total": len(checks),
    }
    return {
        "ok": counts["fail"] == 0,
        "target_tree": str(tree) if tree else None,
        "summary": counts,
        "checks": checks,
    }


if __name__ == "__main__":
    print(json.dumps(scan_port_guard(), indent=2, ensure_ascii=False))
