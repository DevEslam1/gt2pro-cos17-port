#!/usr/bin/env python3
"""Prepare OS partition trees for OnePlus 16 17.0.2.302 (PYB110) -> Realme GT 2 Pro (RMX3301).

Preserves v2/30_tree/ untouched. Includes ALL lessons verified live on 2ddcd81c:
  - Keeps system_ext/apex/com.android.vndk.v32.apex (required for GT2 VNDK v32 vendor/odm)
  - Copies GT2 SM8450 gpudrivers, vulkanLayer, GMS, overlays, samsung1024 vendor/etc, libs
  - Removes donor my_product/apex/com.oplus.camera.app.apex & apexkeys.txt (camera_155 used)
  - Strips 25 OP16-only display/apollo/CN props & disables 6 LE Audio / BAP props (broadcaster.cc:1532)
  - Syncs missing system_ext_property_contexts (sys.persist.browser_swipeup_anim.enable)
  - Keeps SystemUI.apk with ORIGINAL OPPO signature (never re-signs -> stays u:r:platform_app)
  - Explicitly omits Colab & Spatial Audio.
"""
from __future__ import annotations

import hashlib
import importlib.util
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
OLD = ROM / "v2/30_tree"
NEW = Path("/run/media/eslam/Data/op16_1702_port/tree")
CAM155 = ROM / "archive/legacy/camera_155_7.006.123"
COLORLAB_APK = ROM / "inputs/addons/ColorLab_v2.2.apk"
PUI_ZIP = ROM / "inputs/addons/PUIInstaller-3.8.90-magisk.zip"
APKSIGNER = ROM / "tools/android-build/build-tools/35.0.1/android-15/apksigner"

# Protected CN framework traps in my_region (KNOWN_PITFALLS.md #5) — NEVER touch!
PROTECTED_REGION_SUBSTRINGS = (
    "deepthinker",
    "com.android.phone.",
    "com.android.incallui.",
    "com.android.server.telecom.",
    "usb_service_for_cta",
    "oplus.software.radio.",
    "com.oplus.simsettings.region_cn",
    "com.oplus.lockassistant.",
)

# Non-protected CN leftovers in my_region/etc/extension/com.oplus.app-features.xml (AUDIT_STUBS_AND_REGION.md #7)
REGION_CN_LEFTOVERS = {
    "com.oplus.satellite.package_activation_link",
    "com.oplus.trafficmonitor.wallet_H5_uri",
    "com.oplus.trafficmonitor.wallet_uri",
    "com.oplus.camera.skin_detect_3rd_party_url",
    "com.oplus.camera.skin_detect_3rd_party_privacy_url",
    "com.oplus.camera.skin_detect_test_url",
    "com.oplus.camera.sticker_test_url",
    "com.oplus.aiunit.tools.transmit",
    "com.android.systemui.display_cnsv_logo",
}

# Dead CN app feature prefixes/names in my_stock/etc/extension/com.oplus.app-features.xml (AUDIT_MY_STOCK.md #9)
MY_STOCK_DEAD_FEATURE_PREFIXES = (
    "com.oplus.ocar.",
    "com.coloros.sceneservice.public_transport_",
)
MY_STOCK_DEAD_FEATURES = {
    "os.carlink.ocar.xgui",
    "com.oplus.travelengine.shake.enable",
    "com.finshell.wallet.official_warranty_url",
}

# Removed CN bloat packages in my_stock for cleaning stale privapp-permissions-*.xml entries
REMOVED_MY_STOCK_CN_PKGS = {
    "com.oppo.ctautoregist", "com.oplus.contentportal", "com.oplus.cota",
    "com.oplus.statistics.rom", "com.oplus.framework.network.drs",
    "com.heytap.quicksearchbox", "com.heytap.speechassist", "com.oplus.appdetail",
    "com.oplus.themestore", "com.ted.number", "com.oplus.ocar",
    "com.coloros.remoteguardservice", "com.oplus.sos", "com.coloros.sceneservice",
    "com.oplus.travelengine", "com.oplus.dmp",
    "com.opos.ads", "com.coloros.assistantscreen", "com.heytap.browser",
    "com.heytap.opluscarlink", "com.nearme.instant.card", "com.coloros.childrenspace",
    "com.oplus.cardigitalkey", "com.oplus.gleanerservice", "com.nearme.instant.platform",
    "com.oppo.instant.local.service", "com.coloros.karaoke", "com.oplus.pay",
    "com.coloros.mapcom.frame", "com.oplus.matrix", "com.oplus.ovoicemanager",
    "com.oplus.owork", "com.coloros.operationManual", "com.coloros.activation",
    "com.oplus.phonenoareainquire", "com.heytap.pictorial", "com.coloros.regservice",
    "com.oplus.romupdate", "com.coloros.securepay", "com.heytap.tas", "com.oplus.viewtalk",
    "com.heytap.yoli", "com.coloros.familyguard", "com.finshell.wallet",
    "com.nearme.gamecenter", "com.heytap.health", "com.heytap.music",
    "com.oneplus.bbs", "com.oppo.store", "com.oplus.play", "com.oplus.phonemanagerlite",
    "com.oplus.riderMode", "com.redteamobile.roaming", "com.tick.service", "com.oplus.tips",
}

GALLERY_AI_FULL_FEATURES: dict[str, str] = {
    "os.graphic.gallery.photoeditor.aibesttake": "int:1",
    "os.graphic.gallery.photoeditor.ailighting": "boolean:true",
    "os.graphic.gallery.photoeditor.ai_retoucher": "boolean:true",
    "os.graphic.gallery.photoeditor.eliminate_pen": "boolean:true",
    "os.graphic.gallery.photoeditor.auto_correction": "boolean:true",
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
    # Leaked OP16 LE-Audio & BT RF/SAR/RSSI calibration props (AUDIT_MY_PRODUCT.md #4)
    "persist.sys.bt.leacoexist",
    "ro.oplus.audio.support.a2dp_lea_delay_optimize",
    "persist.bluetooth.ble.bg_cn.ctrl.mode",
    "persist.bluetooth.support.sar",
    "persist.bluetooth.dc_sar.support",
    "persist.bluetooth.dc_sar.version",
    "persist.sys.bluetooth.rssi_offset_of_phone",
    "persist.sys.bluetooth.rssi_offset_of_ap_model",
    "persist.sys.oplus.bt.cs_key_params",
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


def load_mod(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, ROM / "v2/scripts" / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def copy_any(src: Path, dst: Path) -> None:
    if dst.exists():
        if dst.is_dir():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst)


def set_props(prop_path: Path, updates: dict[str, str],
              remove_keys: set[str] | tuple[str, ...] = (),
              remove_prefixes: tuple[str, ...] = ()) -> None:
    rk = set(remove_keys)
    lines = prop_path.read_text(encoding="utf-8", errors="replace").splitlines()
    out, seen = [], set()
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


def _upsert_app_features(xml_path: Path, updates: dict[str, str],
                         remove_names: set[str] = frozenset(),
                         remove_prefixes: tuple[str, ...] = ()) -> None:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    seen: set[str] = set()
    to_remove = []
    for elem in list(root):
        if elem.tag != "app_feature":
            continue
        name = elem.attrib.get("name", "")
        if name in remove_names or any(name.startswith(p) for p in remove_prefixes):
            to_remove.append(elem)
            continue
        if name in updates:
            elem.attrib["args"] = updates[name]
            seen.add(name)
    for elem in to_remove:
        root.remove(elem)
    for name, args in updates.items():
        if name not in seen:
            el = ET.SubElement(root, "app_feature", {"name": name, "args": args})
            el.tail = "\n"
    ET.indent(tree, space="    ")
    xml_path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n",
        encoding="utf-8",
    )
    ET.parse(xml_path)


def _ensure_oplus_features(xml_path: Path, features: tuple[str, ...]) -> None:
    if not xml_path.is_file():
        return
    txt = xml_path.read_text(encoding="utf-8", errors="replace")
    to_add = [f'\t<oplus-feature name="{feat}"/>' for feat in features if f'"{feat}"' not in txt]
    if to_add and "</oplus-config>" in txt:
        txt = txt.replace("</oplus-config>", "\n".join(to_add) + "\n</oplus-config>", 1)
        xml_path.write_text(txt, encoding="utf-8")
        ET.parse(xml_path)


def _patch_dual_sta_wifi_list(xml_path: Path) -> None:
    if not xml_path.is_file():
        return
    txt = xml_path.read_text(encoding="utf-8", errors="replace")
    changed = False
    if ",com.android.chrome</NETWORK_DUAL_STA_APPS_EXP>" not in txt and "</NETWORK_DUAL_STA_APPS_EXP>" in txt:
        txt = txt.replace("</NETWORK_DUAL_STA_APPS_EXP>", ",com.android.chrome</NETWORK_DUAL_STA_APPS_EXP>", 1)
        changed = True
    if ",com.android.vending</NETWORK_DUAL_STA_DOWNLOAD_APPS>" not in txt and "</NETWORK_DUAL_STA_DOWNLOAD_APPS>" in txt:
        txt = txt.replace("</NETWORK_DUAL_STA_DOWNLOAD_APPS>", ",com.android.vending</NETWORK_DUAL_STA_DOWNLOAD_APPS>", 1)
        changed = True
    if changed:
        xml_path.write_text(txt, encoding="utf-8")
        ET.parse(xml_path)


def _extract_apk_arm64_libs(app_dir: Path, apk_name: str, cfg_dir: Path | None = None, part_name: str = "my_stock") -> int:
    apk_p = app_dir / apk_name
    if not apk_p.is_file():
        return 0
    extracted: list[str] = []
    with zipfile.ZipFile(apk_p, "r") as zf:
        sos = [i for i in zf.infolist() if i.filename.startswith("lib/arm64-v8a/") and i.filename.endswith(".so")]
        if not sos:
            return 0
        lib_root = app_dir / "lib"
        arm64_dir = lib_root / "arm64"
        lib_root.mkdir(exist_ok=True)
        lib_root.chmod(0o755)
        arm64_dir.mkdir(exist_ok=True)
        arm64_dir.chmod(0o755)
        for info in sos:
            so_name = Path(info.filename).name
            dst = arm64_dir / so_name
            dst.write_bytes(zf.read(info.filename))
            dst.chmod(0o644)
            extracted.append(so_name)
    if cfg_dir and cfg_dir.is_dir():
        rel_dir = f"/{app_dir.parent.name}/{app_dir.name}"
        fc = cfg_dir / f"{part_name}_file_contexts"
        if fc.is_file():
            fc_t = fc.read_text(encoding="utf-8", errors="replace")
            fc_lines = [f"{rel_dir}/lib u:object_r:system_file:s0", f"{rel_dir}/lib/arm64 u:object_r:system_file:s0"] + [
                f"{rel_dir}/lib/arm64/{n.replace('.', r'\\.')} u:object_r:system_file:s0" for n in sorted(extracted)
            ]
            add_fc = [ln for ln in fc_lines if ln not in fc_t]
            if add_fc:
                fc.write_text(fc_t.rstrip("\n") + "\n" + "\n".join(add_fc) + "\n", encoding="utf-8")
        fs = cfg_dir / f"{part_name}_fs_config"
        if fs.is_file():
            fs_t = fs.read_text(encoding="utf-8", errors="replace")
            fs_lines = [f"{rel_dir}/lib 0 0 0755", f"{rel_dir}/lib/arm64 0 0 0755"] + [
                f"{rel_dir}/lib/arm64/{n} 0 0 0644" for n in sorted(extracted)
            ]
            add_fs = [ln for ln in fs_lines if ln not in fs_t]
            if add_fs:
                fs.write_text(fs_t.rstrip("\n") + "\n" + "\n".join(add_fs) + "\n", encoding="utf-8")
    print(f"  {part_name}: extracted {len(extracted)} arm64 .so libs for {app_dir.name}")
    return len(extracted)


def _append_sepolicy_dontaudit(tree_root: Path) -> None:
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
        if map_bytes:
            h = hashlib.sha256(cil_p.read_bytes() + map_bytes).hexdigest()
            (se_dir / sha_name).write_text(h + "\n", encoding="utf-8")


def step_my_stock() -> None:
    print("== [1/6] my_stock ==")
    # Promote donor 17.0.2.302 del-app/OppoWeather2 -> priv-app/OppoWeather2 BEFORE debloating del-app/!
    w_dst = NEW / "my_stock/priv-app/OppoWeather2"
    w_del = NEW / "my_stock/del-app/OppoWeather2"
    if w_del.exists():
        if w_dst.exists():
            shutil.rmtree(w_dst)
        shutil.move(str(w_del), str(w_dst))
        print("  my_stock: promoted donor del-app/OppoWeather2 -> priv-app/OppoWeather2")
    elif not w_dst.exists():
        copy_any(OLD / "my_stock/priv-app/OppoWeather2", w_dst)
    _extract_apk_arm64_libs(w_dst, "OppoWeather2.apk", NEW / "config", "my_stock")

    # Whitelist extra apps to keep from donor 17.0.2.302 (AIMemory, promoted OppoWeather2, KeKeMarket, SukiSUNova)
    keep_extra = {
        "app": {"AIMemory"},
        "priv-app": {"OppoWeather2", "KeKeMarket"},
        "del-app": {"SukiSUNova"},
    }
    always_remove_stock = {
        "KeKeUserCenterMember",  # My OnePlus (com.oneplus.member)
        "heytapbook",            # Books
        "HeytapBook",
        "RemoteControl",         # IR Remote (GT2 Pro has no IR blaster)
        "ConsumerIRApp",
    }
    for sub in ("app", "priv-app", "del-app"):
        old_d = OLD / "my_stock" / sub
        new_d = NEW / "my_stock" / sub
        old_names = {p.name for p in old_d.iterdir() if p.is_dir()} if old_d.is_dir() else set()
        old_names |= keep_extra.get(sub, set())
        old_names -= always_remove_stock
        removed = 0
        for p in sorted(new_d.iterdir()):
            if p.is_dir() and (p.name not in old_names or p.name in always_remove_stock):
                shutil.rmtree(p)
                removed += 1
        print(f"  my_stock/{sub}: removed {removed} donor apps")

    copy_any(
        OLD / "my_stock/etc/permissions/privapp-permissions-com.coloros.weather2.xml",
        NEW / "my_stock/etc/permissions/privapp-permissions-com.coloros.weather2.xml",
    )
    copy_any(
        OLD / "my_stock/etc/extension/realme_stock_app_common_extend_features.xml",
        NEW / "my_stock/etc/extension/realme_stock_app_common_extend_features.xml",
    )
    if (OLD / "my_stock/del-app/SukiSUNova").is_dir() and not (NEW / "my_stock/del-app/SukiSUNova").exists():
        copy_any(OLD / "my_stock/del-app/SukiSUNova", NEW / "my_stock/del-app/SukiSUNova")

    # Remove 141 MB wasted Omoji.opex (com.oplus.omoji is disabled in app_v2.xml)
    omoji = NEW / "my_stock/opex/Omoji.opex"
    if omoji.exists():
        omoji.unlink()
        print("  my_stock: removed disabled opex/Omoji.opex")

    # Remove CN HTTP device-name audit URL config
    verify_name = NEW / "my_stock/etc/settings/sys_settings_verify_device_name_config.xml"
    if verify_name.exists():
        verify_name.unlink()
        print("  my_stock: removed CN sys_settings_verify_device_name_config.xml")

    # Fix ThermalServiceConfig/sys_thermal_config.xml (remove OP16 thermal_zone84 & DCS upload)
    therm = NEW / "my_stock/etc/ThermalServiceConfig/sys_thermal_config.xml"
    if therm.is_file():
        t_txt = therm.read_text(encoding="utf-8", errors="replace")
        t_txt = t_txt.replace("/sys/class/thermal/thermal_zone84/temp", "/sys/class/power_supply/battery/temp")
        t_txt = t_txt.replace("<is_upload_dcs>1</is_upload_dcs>", "<is_upload_dcs>0</is_upload_dcs>")
        t_txt = t_txt.replace("<is_upload_log>1</is_upload_log>", "<is_upload_log>0</is_upload_log>")
        t_txt = t_txt.replace("<is_upload_errlog>1</is_upload_errlog>", "<is_upload_errlog>0</is_upload_errlog>")
        therm.write_text(t_txt, encoding="utf-8")
        ET.parse(therm)
        print("  my_stock: sanitized ThermalServiceConfig/sys_thermal_config.xml")

    # Replace dead MediaTek helper in build.prop with com.oplus.gesture (from GT2 stock)
    set_props(NEW / "my_stock/build.prop", {
        "ro.camera.privileged.3rdpartyApp": "com.aiunit.aon;com.oplus.gesture;",
    })

    s127 = load_mod("s127", "stage127_unlock_features.py")
    s128 = load_mod("s128", "stage128_ai_unirender_fixes.py")
    s127.patch_lightfeature_shade(NEW, check_only=False)
    s128.patch_app_v2(NEW, check_only=False)
    s128.patch_my_stock_features(NEW, check_only=False)

    sysapps = load_mod("patch_system_apps", "tools/patch_system_apps.py")
    # Contacts.apk must keep original OPPO v3 signature (CHUNKED_SHA512); in-place DEX edit breaks Contacts on clean flash.
    # sysapps.patch_contacts_preinflate(NEW / "my_stock/priv-app/Contacts/Contacts.apk")
    sysapps.patch_oshare_tee(NEW / "my_stock/priv-app/OShare/OShare.apk")
    sysapps.patch_wallpapers_blur_entry(NEW / "my_stock/priv-app/Wallpapers/Wallpapers.apk")

    # Unlock all Gallery AI Photo Editor flags, EU uxdesign hosts, disable Breeno entry, strip dead CN flags
    _upsert_app_features(
        NEW / "my_stock/etc/extension/com.oplus.app-features.xml",
        updates={
            **GALLERY_AI_FULL_FEATURES,
            "com.oplus.uxdesign.icons.host": "String:https://gui-server-eu.allawnos.com",
            "com.oplus.uxdesign.language.host": "String:https://lang-server-eu.allawnos.com",
            "com.oplus.uxdesign.uxcolor.host": "String:https://globalcolor-service-eu.allawnos.com",
            "com.android.settings.auth_base_url": "String:https://spk-service-eu.allawnos.com/",
            "com.android.launcher.INDICATOR_BREENO_ENTRY_ENABLE": "boolean:false",
        },
        remove_names=MY_STOCK_DEAD_FEATURES,
        remove_prefixes=MY_STOCK_DEAD_FEATURE_PREFIXES,
    )

    # Restore oplus.software.forwardly_freeze in my_stock com.oplus.oplus-feature.xml
    of_xml = NEW / "my_stock/etc/extension/com.oplus.oplus-feature.xml"
    if of_xml.is_file():
        of_tree = ET.parse(of_xml)
        of_root = of_tree.getroot()
        names = {e.attrib.get("name") for e in of_root if e.tag == "oplus-feature"}
        if "oplus.software.forwardly_freeze" not in names:
            el = ET.SubElement(of_root, "oplus-feature", {"name": "oplus.software.forwardly_freeze"})
            el.tail = "\n"
            ET.indent(of_tree, space="    ")
            of_xml.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(of_root, encoding="unicode") + "\n",
                encoding="utf-8",
            )
            ET.parse(of_xml)

    # Clean stale applist/applist.txt to only APKs actually present in my_stock
    applist = NEW / "my_stock/applist/applist.txt"
    if applist.is_file():
        present_apks = {p.name for p in (NEW / "my_stock").rglob("*.apk")}
        kept = []
        for ln in applist.read_text(encoding="utf-8", errors="replace").splitlines():
            s = ln.strip()
            if not s:
                continue
            parts = s.split(":")
            if len(parts) >= 2 and parts[1] in present_apks:
                kept.append(s)
        applist.write_text("\n".join(kept) + "\n", encoding="utf-8")
        print(f"  my_stock/applist/applist.txt: kept {len(kept)} present APKs")

    # Clean stale privapp-permissions-*.xml entries for removed CN bloat packages
    perm_dir = NEW / "my_stock/etc/permissions"
    if perm_dir.is_dir():
        cleaned_perms = 0
        for pxml in sorted(perm_dir.glob("privapp-permissions-*.xml")):
            if pxml.name == "privapp-permissions-com.coloros.weather2.xml":
                continue
            ptree = ET.parse(pxml)
            proot = ptree.getroot()
            removed_here = [
                el for el in list(proot)
                if el.tag == "privapp-permissions" and el.attrib.get("package") in REMOVED_MY_STOCK_CN_PKGS
            ]
            if removed_here:
                for el in removed_here:
                    proot.remove(el)
                ET.indent(ptree, space="    ")
                pxml.write_text(
                    '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(proot, encoding="unicode") + "\n",
                    encoding="utf-8",
                )
                ET.parse(pxml)
                cleaned_perms += len(removed_here)
        print(f"  my_stock/etc/permissions: removed {cleaned_perms} stale CN privapp-permissions blocks")


def step_my_manifest() -> None:
    print("== [2/6] my_manifest ==")
    set_props(NEW / "my_manifest/build.prop", {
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
        "ro.build.display.id": "RMX3301_17.0.2.302(Dev_Eslam)",
        "ro.build.display.id.show": "RMX3301_17.0.2.302_Dev_Eslam",
        "ro.build.display.ota": "RMX3301_17.0.2.302_Dev_Eslam",
        "ro.build.version.oplusrom.display": "17.0.2 | Dev_Eslam",
        "ro.build.version.security_patch": "2026-12-01",
        "ro.vendor.build.security_patch": "2026-12-01",
        "ro.build.oplus_ext_partitions": "my_engineering my_product my_heytap my_stock my_region my_carrier my_preload my_bigball my_company",
    })


def step_my_region() -> None:
    print("== [3/6] my_region ==")
    copy_any(OLD / "my_region/etc/extension", NEW / "my_region/etc/extension")

    # Copy 5 critical EUEX configs from v2/30_tree/my_region/ (AUDIT_STUBS_AND_REGION.md #2-#5)
    for rel in (
        "etc/battery/sys_deviceidle_whitelist.xml",
        "etc/cellular_network_config.xml",
        "etc/wifi_network_config.xml",
        "etc/engineermode/config.json",
        "R/etc/extension/com.oplus.app-features.xml",
    ):
        copy_any(OLD / "my_region" / rel, NEW / "my_region" / rel)

    # Remove CN-only bt_config.xml (AUDIT_STUBS_AND_REGION.md #6)
    bt_cfg = NEW / "my_region/etc/bt_config.xml"
    if bt_cfg.exists():
        bt_cfg.unlink()
        print("  my_region: removed CN etc/bt_config.xml")

    # Clean non-protected CN leftovers in my_region/etc/extension/com.oplus.app-features.xml
    # NEVER touch protected CN framework traps (KNOWN_PITFALLS.md #5)
    for k in REGION_CN_LEFTOVERS:
        assert not any(p in k for p in PROTECTED_REGION_SUBSTRINGS), f"refusing to touch protected key {k}"
    _upsert_app_features(
        NEW / "my_region/etc/extension/com.oplus.app-features.xml",
        updates={},
        remove_names=REGION_CN_LEFTOVERS,
    )

    # Apply stage123 Egypt carrier profiles (Orange 60201, Vodafone 60202, Etisalat 60203, WE 60204)
    # while preserving all other 17.0.2.302 global carrier updates
    s123 = load_mod("s123", "stage123_egypt_carriers.py")
    ext_root = NEW / "my_region/global/etc/extension"
    for c in s123.CARRIERS:
        base = ext_root / c["id"] / "carrierReady"
        base.mkdir(parents=True, exist_ok=True)
        for fname, data in (
            ("oplus_carrier_config.xml", s123.carrier_config_xml(c)),
            ("com.oplus.app-features.xml", s123.app_features_xml(c)),
        ):
            p = base / fname
            p.write_text(data, encoding="utf-8", newline="\n")
            p.chmod(0o644)
        base.chmod(0o755)
        base.parent.chmod(0o755)
    main_cfg = NEW / "my_region/etc/oplus_carrier_config.xml"
    txt = main_cfg.read_text(encoding="utf-8")
    block = s123.main_egypt_block()
    if s123.BEGIN_MARK in txt and s123.END_MARK in txt:
        s_idx = txt.find(s123.BEGIN_MARK)
        e_idx = txt.find(s123.END_MARK) + len(s123.END_MARK)
        new_txt = txt[:s_idx] + block + txt[e_idx:]
    else:
        close = "</carrier_config_list>"
        assert close in txt, f"missing {close} in {main_cfg}"
        idx = txt.rfind(close)
        new_txt = txt[:idx] + block + "\n" + txt[idx:]
    ET.fromstring(new_txt)
    main_cfg.write_text(new_txt, encoding="utf-8", newline="\n")
    print("  my_region: applied stage123 Egypt carriers (60201-60204) + main oplus_carrier_config.xml")

    for sub in ("app", "priv-app"):
        old_d = OLD / "my_region" / sub
        new_d = NEW / "my_region" / sub
        if new_d.is_dir():
            old_names = {p.name for p in old_d.iterdir() if p.is_dir()} if old_d.is_dir() else set()
            for p in list(new_d.iterdir()):
                if p.is_dir() and p.name not in old_names:
                    shutil.rmtree(p)
    set_props(
        NEW / "my_region/build.prop",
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


def step_my_product() -> None:
    print("== [4/6] my_product ==")
    def read_props(p: Path) -> dict[str, str]:
        d = {}
        for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
            s = ln.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                d[k.strip()] = v
        return d

    old_p = read_props(OLD / "my_product/build.prop")
    new_p = read_props(NEW / "my_product/build.prop")
    keep_new_keys = {
        "ro.oplus.image.my_product.date",
        "ro.oplus.image.my_product.date.utc",
        "ro.oplus.image.my_product.version",
        "ro.com.google.gmsversion",
    }
    updates = {
        k: v for k, v in old_p.items()
        if k not in keep_new_keys and "spatial" not in k.lower()
    }
    mp_ver = new_p.get("ro.oplus.image.my_product.version", "")
    if mp_ver.startswith("25825_"):
        mp_ver = "216AC_" + mp_ver[len("25825_"):]
    elif not mp_ver:
        mp_ver = old_p.get("ro.oplus.image.my_product.version", "216AC_1700_C.1.0")
    updates.update({
        "ro.build.display.ota": "RMX3301_17.0.2.302_Dev_Eslam",
        "ro.build.version.ota": "RMX3301_17.0.2.302_Dev_Eslam",
        "ro.oplus.image.my_product.version": mp_ver,
        "ro.oplus.radio.dual_nr_toggle_enabled": "false",
        "ro.oplus.sys.unirender.composeuni.enable": "0",
        "ro.sf.lcd_density": "480",
        "ro.oplus.resolution.high": "1440,3216",
        "ro.oplus.resolution.low": "1080,2412",
        "persist.sys.feature.uhdr.support": "true",
        "ro.oplus.audio.support.stepless_volume": "true",
    })
    updates.update(DISABLE_LE_AUDIO_PROPS)
    set_props(
        NEW / "my_product/build.prop",
        updates,
        remove_keys=OP16_ONLY_MY_PRODUCT_PROPS,
        remove_prefixes=SPATIAL_PREFIXES,
    )

    # GT2 Pro hardware configs (INCLUDING vendor/etc samsung1024 panel!)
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
        src = OLD / "my_product" / rel
        if src.exists():
            copy_any(src, NEW / "my_product" / rel)

    # GT2 Pro SM8450 uses ADFR 2.0 (adfr_enable=true, hw_enable=false, feature_sa=true, feature_osync=2);
    # Donor OP16 OSync4 (adfr_enable=false) leaves kernel auto_counter=0 (LTPO dead).
    # Raise low-brightness floor to 60Hz (<400/4095) to prevent dark-gray OLED flicker.
    vrr_dst = NEW / "my_product/etc/oplus_vrr_config.json"
    vrr_src = ROM / "work/unpacked/gt2/my_product/etc/oplus_vrr_config.json"
    if not vrr_src.is_file():
        vrr_src = OLD / "my_product/etc/oplus_vrr_config.json"
    if vrr_src.is_file():
        copy_any(vrr_src, vrr_dst)
    if vrr_dst.is_file():
        vrr_data = json.loads(vrr_dst.read_text(encoding="utf-8"))
        safe_curve = ["400:30", "600:10", "800:5", "1000:1"]
        for obj in vrr_data:
            if not isinstance(obj, dict):
                continue
            if "sa_backlight_strategy" in obj:
                for entry in obj["sa_backlight_strategy"]:
                    if entry.get("fps") in (120, 60):
                        entry["list"] = list(safe_curve)
            if "touch_idle" in obj:
                obj["adfr_enable"] = True
                obj["hw_enable"] = True
                obj["sw_enable"] = False
                obj["darkmode_enable"] = True
                obj["timeout"] = 2000
                obj["hw_nit_limit"] = -1
                obj["hw_brightness_limit"] = 400
                obj["lowest_rate"] = 30
                if isinstance(obj.get("blacklist"), list):
                    obj["blacklist"] = [x for x in obj["blacklist"] if x != "com.android.settings"]
        vrr_dst.write_text(json.dumps(vrr_data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")

    # Missing SM8450 / camera libs
    for sub in ("lib64", "lib"):
        od, nd = OLD / "my_product" / sub, NEW / "my_product" / sub
        if od.is_dir():
            nd.mkdir(parents=True, exist_ok=True)
            for f in od.iterdir():
                if not (nd / f.name).exists():
                    copy_any(f, nd / f.name)

    # Remove donor camera APEX, OP16-only hardware configs/overlays, and 10 CN/IR bloat apps (~741 MB)
    for rel in (
        "apex",
        "apexkeys.txt",
        "etc/power_profile",
        "etc/fusionlight_profile",
        "etc/hw/usb_params.json",
        "etc/hw",
        "etc/atomconfig.xml",
        "etc/camera/mt105CalibrationCfg.xml",
        "media/spatializer",
        "overlay/CarrierConfigOverlay.product.25825.apk",
        "overlay/android_framework_res_overlay.display.product.25825.apk",
        "overlay/com.android.SystemUIResOverlay.25825.apk",
        "overlay/com.android.wallpaper.livepicker.overlay.25825.apk",
        "overlay/framework_res_overlay.network.25825.apk",
        "overlay/oplus_framework_res_rro_oneplus.apk",
        "overlay/GmsConfigOverlayCommonCN",
        "app/WebViewGoogle64CN",
        "app/Keyboard",
        "priv-app/AndroidAutoStubCN",
        "priv-app/OplusCamera",
        "app/OplusCamera",
        "priv-app/NewCallSdk",
        "priv-app/RemoteControl",
        "priv-app/AICallAssistant",
        "priv-app/OVoiceManagerService",
        "priv-app/SystemHelper-release-20260609",
        "del-app/BaiduInput_U_Product_Del",
        "del-app/SogouInput_U_Product_Del",
        "del-app/heytapbook",
        "del-app/ConsumerIRApp",
    ):
        p = NEW / "my_product" / rel
        if p.exists():
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
    for p in list((NEW / "my_product/overlay").glob("SystemUIFingerprintRes*")):
        p.unlink()
    for p in list((NEW / "my_product/overlay").glob("*25825*")):
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()

    # Install standalone camera_155_7.006.123
    for src_f in (CAM155 / "my_product").rglob("*"):
        if src_f.is_file():
            rel = src_f.relative_to(CAM155 / "my_product")
            dst_f = NEW / "my_product" / rel
            dst_f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_f, dst_f)

    s127 = load_mod("s127", "stage127_unlock_features.py")
    s127.patch_call_recording(NEW, check_only=False)
    s127.patch_my_product_oplus_features(NEW, check_only=False)
    _ensure_oplus_features(
        NEW / "my_product/etc/extension/com.oplus.oplus-feature.xml",
        (
            "oplus.software.wlan.dual_sta",
            "oplus.software.screen_off_never_support",
            "oplus.software.audio.super_volume",
            "oplus.software.audio.super_volume_3x",
            "oplus.software.audio.super_volume.multi_level",
            "oplus.software.audio.haptic_channel_support",
            "oplus.software.display.wcg_2.0_support",
        ),
    )
    _upsert_app_features(
        NEW / "my_product/etc/extension/com.oplus.app-features.xml",
        {"com.android.settings.show_never_timeout": "boolean:true"},
    )


def step_product() -> None:
    print("== [5/6] product ==")
    set_props(
        NEW / "product/etc/build.prop",
        {
            "oplus.debug.sf.latch_unsignaled": "0",
            "debug.sf.latch_unsignaled": "0",
            "debug.sf.disable_backpressure": "0",
            "persist.sys.oplus.disableCompressDedup": "1",
            "persist.sys.oplus.disableTurboPocket": "1",
            "ro.oplus.audio.support.audio_sharing": "true",
        },
        remove_keys={"ro.vulkan.layers.oem"},
    )

    # Remove orphaned OP16 Vulkan layer binaries (ro.vulkan.layers.oem already stripped)
    for rel in ("lib/vulkan/libVkLayerColorX.so", "lib64/vulkan/libVkLayerColorX.so"):
        p = NEW / "product" / rel
        if p.exists():
            p.unlink()
            print(f"  product: removed orphaned {rel}")

    # Copy GT2 Pro tuned init.oplus.nandswap.sh (vm_swappiness=120, zram_increase_limit=0)
    copy_any(
        OLD / "product/bin/init.oplus.nandswap.sh",
        NEW / "product/bin/init.oplus.nandswap.sh",
    )
    (NEW / "product/bin/init.oplus.nandswap.sh").chmod(0o755)

    # Google Photos Pixel XL NEXUS_PRELOAD feature XML
    photos_xml = OLD / "product/etc/sysconfig/gt2pro-photos.xml"
    if photos_xml.is_file():
        copy_any(photos_xml, NEW / "product/etc/sysconfig/gt2pro-photos.xml")
        (NEW / "product/etc/sysconfig/gt2pro-photos.xml").chmod(0o644)

    for src_f in (CAM155 / "product/framework").rglob("*"):
        if src_f.is_file():
            rel = src_f.relative_to(CAM155 / "product/framework")
            dst_f = NEW / "product/framework" / rel
            dst_f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_f, dst_f)
    new_oat = NEW / "product/framework/oat/arm64"
    if new_oat.is_dir():
        for f in list(new_oat.iterdir()):
            if "camera" in f.name.lower() or "ocs" in f.name.lower():
                f.unlink()

    # Copy GT2 / OMS overlays into /product/overlay (ColorOS 17 OMS scans /product/overlay ONLY).
    # NEVER copy Gt2ExtraSmallDisplayOverlay (compiled for 17.0.1 Settings.apk -> scrambles Display & Brightness on 17.0.2+).
    keep_overlays = {
        "Gt2FpFrameworkOverlay",
        "ContextualSearchOverlay",
        "GmsConfigOverlayCommonEx",
    }
    for d in sorted((OLD / "product/overlay").iterdir()):
        if d.name.startswith("SystemUIFingerprintRes") or d.name in keep_overlays:
            copy_any(d, NEW / "product/overlay" / d.name)
    stale_disp_ovl = NEW / "product/overlay/Gt2ExtraSmallDisplayOverlay"
    if stale_disp_ovl.exists():
        shutil.rmtree(stale_disp_ovl)


def patch_softap_1702() -> None:
    s91 = load_mod("s91", "stage91_softap_patch.py")
    jar = NEW / "system_ext/framework/oplus-wifi-service.jar"
    meta = NEW / "system_ext/framework/oplus-wifi-service.jar.fsv_meta"
    oat_dir = NEW / "system_ext/framework/oat/arm64"
    with tempfile.TemporaryDirectory(prefix="s91_1702_") as td:
        tmp = Path(td) / "patched.jar"
        s91.rebuild_jar(jar, tmp)
        shutil.copy2(tmp, jar)
    if meta.is_file():
        meta.write_bytes(s91.build_meta(jar.read_bytes()))
    if oat_dir.is_dir():
        for f in list(oat_dir.glob("oplus-wifi-service.*")):
            f.unlink()


def step_system_ext() -> None:
    print("== [6/6] system_ext ==")
    # CRITICAL: VNDK v32 APEX required by GT2 Pro vendor/odm HALs
    copy_any(OLD / "system_ext/apex/com.android.vndk.v32.apex", NEW / "system_ext/apex/com.android.vndk.v32.apex")
    copy_any(OLD / "system_ext/bin/storage.tracing.services", NEW / "system_ext/bin/storage.tracing.services")
    copy_any(OLD / "system_ext/etc/init/storage_tracing.rc", NEW / "system_ext/etc/init/storage_tracing.rc")

    # Sync missing property_contexts lines (incl. sys.persist.browser_swipeup_anim.enable)
    v2_pc = OLD / "system_ext/etc/selinux/system_ext_property_contexts"
    n_pc = NEW / "system_ext/etc/selinux/system_ext_property_contexts"
    v2_lines = v2_pc.read_text(encoding="utf-8", errors="replace").splitlines()
    n_text = n_pc.read_text(encoding="utf-8", errors="replace")
    n_set = {ln.strip() for ln in n_text.splitlines() if ln.strip() and not ln.strip().startswith("#")}
    missing = [ln for ln in v2_lines if ln.strip() and not ln.strip().startswith("#") and ln.strip() not in n_set]
    if missing:
        n_pc.write_text(n_text.rstrip("\n") + "\n" + "\n".join(missing) + "\n", encoding="utf-8")

    set_props(
        NEW / "system_ext/etc/build.prop",
        {
            "ro.oplus.image.system_ext.brand": "realme",
            "bluetooth.leaudio.dual_bidirection_swb.supported": "false",
            "persist.bluetooth.leaudio.bypass_allow_list": "false",
            "persist.bluetooth.leaudio_offload.disabled": "true",
            "ro.bluetooth.leaudio_offload.supported": "false",
            "persist.bluetooth.leaudio.allow.multiple.context": "false",
            "persist.sys.oplus.bt.cache_hcilog_mode": "0",
            "persist.sys.oplus.bt.diagnose_tool_on": "false",
            "persist.sys.oplus.bt.switch_log.enable": "false",
            "persist.vendor.service.bt.iot.enablelogging": "false",
            "persist.vendor.service.bt.iotinfo.report.enable": "false",
            # Silence 8 reverted OPLUS telemetry/logging props (AUDIT_SYSTEM_EXT.md #4)
            "persist.sys.ostatsd.enable": "0",
            "persist.sys.ostats_pullerd.enable": "0",
            "persist.sys.ostats_tpd.enable": "0",
            "persist.sys.log.lfeh": "false",
            "persist.sys.oppo.junkmonitor": "false",
            "persist.sys.oplusdebug.tpcatcher": "0",
            "persist.vendor.tracing.hsuart.enabled": "0",
            "log.tag.DeviceStatisticsService": "WARN",
        },
        remove_keys={"ro.hardware.uwb_uci", "persist.vendor.bluetooth.haltest"},
    )

    # Remove app/OTA (duplicate com.oplus.ota collision with OplusOtaStub) + 18 CN/OTA/Satellite/Logging/Subsys apps
    # Keep app/SystemAppUpdateService + app/SAUHelper for ColorOS system app updates (patched below via patch_sau.py)
    for rel in (
        "app/OTA",
        "app/LogTrialCommercial",
        "app/PostmanService",
        "app/OplusLocationService",
        "app/OplusCredentialCN",
        "app/CrsVcrbtSwitch",
        "app/NtnSatApp",
        "app/RsmcSatelliteAuth",
        "app/TTSatelliteAuth",
        "app/SubsystemApp",
        "priv-app/UpgradeGuide",
        "priv-app/BeidouMsgService",
        "priv-app/SubsysInterfacePlugin",
    ):
        p = NEW / "system_ext" / rel
        if p.exists():
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    for p in list((NEW / "system_ext/app").glob("SubsysPlugins_plugin_*")):
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    for p in list((NEW / "system_ext/framework").rglob("subsys-swnet-llm-plugin.*")):
        p.unlink()

    for rel in (
        "priv-app/DolbyServiceBridge",
        "app/OplusOtaStub",
    ):
        src = OLD / "system_ext" / rel
        if src.is_dir():
            copy_any(src, NEW / "system_ext" / rel)

    # Copy missing Dolby bridge sysconfig (ChargeLimit & DisplayColor apps intentionally excluded; ColorLab handles both)
    for rel in (
        "etc/sysconfig/dolby_service_bridge.xml",
    ):
        src = OLD / "system_ext" / rel
        if src.is_file():
            copy_any(src, NEW / "system_ext" / rel)
    for obsolete_app in (
        "priv-app/ChargeLimit",
        "priv-app/DisplayColor",
        "etc/sysconfig/charge_limit.xml",
        "etc/default-permissions/gt2pro_charge_limit.xml",
        "etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml",
        "etc/permissions/privapp-permissions-com.gt2pro.displaycolor.xml",
    ):
        ob_p = NEW / "system_ext" / obsolete_app
        if ob_p.exists():
            shutil.rmtree(ob_p) if ob_p.is_dir() else ob_p.unlink()

    for pattern in ("gt2pro_*", "dolby_*"):
        for f in (OLD / "system_ext/bin").glob(pattern):
            if f.name in ("gt2pro_flashd", "gt2pro_flashd.sh"):
                continue
            copy_any(f, NEW / "system_ext/bin" / f.name)
        for f in (OLD / "system_ext/etc/init").glob(pattern):
            copy_any(f, NEW / "system_ext/etc/init" / f.name)
    for obsolete in ("bin/gt2pro_flashd", "bin/gt2pro_flashd.sh"):
        p = NEW / "system_ext" / obsolete
        if p.exists():
            p.unlink()
    for pat in ("*gt2pro*", "*dolby*"):
        for f in (OLD / "system_ext/etc/permissions").glob(pat):
            if "chargelimit" in f.name.lower() or "displaycolor" in f.name.lower():
                continue
            copy_any(f, NEW / "system_ext/etc/permissions" / f.name)

    # Install latest ColorLab APK + mandatory privapp-permissions allowlist (dropping stale oat)
    if COLORLAB_APK.is_file():
        cl_dir = NEW / "system_ext/priv-app/ColorLab"
        cl_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(COLORLAB_APK, cl_dir / "ColorLab.apk")
        (cl_dir / "ColorLab.apk").chmod(0o644)
        if (cl_dir / "oat").exists():
            shutil.rmtree(cl_dir / "oat")
        cl_perm = NEW / "system_ext/etc/permissions/privapp-permissions-com.gt2pro.colorlab.xml"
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
        cl_perm.chmod(0o644)

    # Install PUI Installer as user del-app (my_stock/del-app/PUIInstaller) while PRESERVING
    # stock OppoPackageInstaller as the ONLY system priv-app installer (Android 17 enforces exactly one).
    stale_sys_pui = NEW / "system_ext/priv-app/PUIInstaller"
    if stale_sys_pui.exists():
        shutil.rmtree(stale_sys_pui)
    stale_pui_perm = NEW / "system_ext/etc/permissions/privapp-permissions-pui.xml"
    if stale_pui_perm.exists():
        stale_pui_perm.unlink()
    if PUI_ZIP.is_file():
        pui_dir = NEW / "my_stock/del-app/PUIInstaller"
        pui_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(PUI_ZIP) as zf:
            names = set(zf.namelist())
            src_member = "files/GooglePackageInstaller.apk" if "files/GooglePackageInstaller.apk" in names else "files/PackageInstaller.apk"
            (pui_dir / "PUIInstaller.apk").write_bytes(zf.read(src_member))
            (pui_dir / "PUIInstaller.apk").chmod(0o644)

    dc_sh = NEW / "system_ext/bin/gt2pro_display_color.sh"
    assert dc_sh.is_file() and 'LAST="off"' in dc_sh.read_text(encoding="utf-8")

    # Verify SystemUI.apk retains ORIGINAL OPPO signature (never re-signed!)
    sui = NEW / "system_ext/priv-app/SystemUI/SystemUI.apk"
    cert = subprocess.run([str(APKSIGNER), "verify", "--print-certs", str(sui)],
                          capture_output=True, text=True, check=True).stdout
    assert "O=Oplus" in cert, f"SystemUI.apk is NOT signed with original OPPO key!\n{cert}"

    sysapps = load_mod("patch_system_apps", "tools/patch_system_apps.py")
    launcher_apk = NEW / "system_ext/priv-app/OplusLauncher/OplusLauncher.apk"
    sysapps.patch_cts_navhandle_600ms(launcher_apk, ms=600)
    sysapps.patch_launcher_corner_rot(launcher_apk)

    patch_softap_1702()
    _patch_dual_sta_wifi_list(NEW / "system_ext/etc/sys_wifi_par_config_list.xml")

    sau_apk = NEW / "system_ext/app/SystemAppUpdateService/SystemAppUpdateService.apk"
    if sau_apk.is_file():
        sau_mod = load_mod("patch_sau", "tools/patch_sau.py")
        sau_mod.patch_sau_apk(sau_apk)

    _append_sepolicy_dontaudit(NEW)


def main() -> None:
    step_my_stock()
    step_my_manifest()
    step_my_region()
    step_my_product()
    step_product()
    step_system_ext()
    print("\nALL 6 TREE STEPS DONE.")


if __name__ == "__main__":
    main()
