#!/usr/bin/env python3
"""Stage 101: Build and install DolbyServiceBridge.apk into system_ext/priv-app.

Answers Settings' com.oplus.dolbyeffect.controlservice.START intent and
transparently forwards IOplusEffectService Binder calls to AudioEffectCenter's
AudioxService (com.oplus.audioxeffect.controlservice.START), connecting the
Settings Dolby Atmos UI to AudioxService -> libaudiox_dolby_bridge.so.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
SRC_DIR = ROM / "v2/50_patches/bake_src/dolby_service_bridge"
MANIFEST = SRC_DIR / "AndroidManifest.xml"
JAVA_SRC = SRC_DIR / "src/com/gt2pro/dolbybridge/DolbyBridgeService.java"

OUT_APK = TREE / "system_ext/priv-app/DolbyServiceBridge/DolbyServiceBridge.apk"
SYSCONFIG_XML = TREE / "system_ext/etc/sysconfig/dolby_service_bridge.xml"
PRIVAPP_XML = TREE / "system_ext/etc/permissions/privapp-permissions-com.gt2pro.dolbybridge.xml"
SYS_EXT_FS = TREE / "config/system_ext_fs_config"
SYS_EXT_FC = TREE / "config/system_ext_file_contexts"

SYSCONFIG_CONTENT = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    "<config>\n"
    '    <allow-in-power-save package="com.gt2pro.dolbybridge" />\n'
    '    <hidden-api-whitelisted-app package="com.gt2pro.dolbybridge" />\n'
    "</config>\n"
)

PRIVAPP_CONTENT = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    "<permissions>\n"
    '    <privapp-permissions package="com.gt2pro.dolbybridge">\n'
    '        <permission name="android.permission.REBOOT" />\n'
    "    </privapp-permissions>\n"
    "</permissions>\n"
)

FS_ENTRIES = [
    "/priv-app/DolbyServiceBridge 0 0 0755",
    "/priv-app/DolbyServiceBridge/DolbyServiceBridge.apk 0 0 0644",
    "/etc/sysconfig/dolby_service_bridge.xml 0 0 0644",
    "/etc/permissions/privapp-permissions-com.gt2pro.dolbybridge.xml 0 0 0644",
]
FC_ENTRIES = [
    "/priv-app/DolbyServiceBridge u:object_r:system_file:s0",
    r"/priv-app/DolbyServiceBridge/DolbyServiceBridge\.apk u:object_r:system_file:s0",
    r"/etc/sysconfig/dolby_service_bridge\.xml u:object_r:system_file:s0",
    r"/etc/permissions/privapp-permissions-com\.gt2pro\.dolbybridge\.xml u:object_r:system_file:s0",
]

TOOLS = ROM / "tools/android-build"
JAVAC = TOOLS / "jdk17/bin/javac"
ANDROID_JAR = TOOLS / "platforms/android-35/android-35/android.jar"
D8 = TOOLS / "build-tools/35.0.1/android-15/d8"
AAPT2 = TOOLS / "build-tools/35.0.1/android-15/aapt2"


def load_stage87():
    spec = importlib.util.spec_from_file_location("stage87", ROM / "v2/scripts/stage87_fingerprint_hbm.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ensure_lines(path: Path, lines_to_add: list[str]) -> None:
    if not path.is_file():
        return
    txt = path.read_text(encoding="utf-8")
    existing = set(txt.splitlines())
    missing = [ln for ln in lines_to_add if ln not in existing]
    if not missing:
        return
    new_txt = txt.rstrip("\n") + "\n" + "\n".join(missing) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(new_txt)
    print(f"  added {len(missing)} line(s) to {path.relative_to(ROM)}")


def build_apk(s87) -> None:
    assert MANIFEST.is_file(), f"missing {MANIFEST}"
    assert JAVA_SRC.is_file(), f"missing {JAVA_SRC}"
    assert AAPT2.is_file(), f"missing {AAPT2}"

    s87.ensure_keystore()
    OUT_APK.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(OUT_APK.parent, 0o755)

    with tempfile.TemporaryDirectory(prefix="stage101_") as td_s:
        td = Path(td_s)
        cls_dir = td / "classes"
        dex_dir = td / "dex"
        cls_dir.mkdir()
        dex_dir.mkdir()

        java_files = sorted(str(p) for p in (SRC_DIR / "src").rglob("*.java"))
        assert java_files, f"no .java files under {SRC_DIR / 'src'}"
        s87.run([
            str(JAVAC), "--release", "11",
            "-cp", str(ANDROID_JAR),
            "-d", str(cls_dir),
            *java_files,
        ])
        class_files = sorted(str(p) for p in cls_dir.rglob("*.class"))
        assert class_files, "no .class files compiled for DolbyBridgeService"

        s87.run([
            str(D8), "--release", "--min-api", "31",
            "--lib", str(ANDROID_JAR),
            "--output", str(dex_dir),
            *class_files,
        ])
        dex_bytes = (dex_dir / "classes.dex").read_bytes()
        assert s87.dex_valid(dex_bytes), "compiled classes.dex failed checksum check"

        base_apk = td / "base.apk"
        s87.run([
            str(AAPT2), "link",
            "-I", str(ANDROID_JAR),
            "--manifest", str(MANIFEST),
            "-o", str(base_apk),
        ])

        merged = td / "merged.apk"
        with zipfile.ZipFile(base_apk, "r") as zin, zipfile.ZipFile(merged, "w") as zout:
            for info in zin.infolist():
                if info.filename == "classes.dex" or info.filename.startswith("META-INF/"):
                    continue
                zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                zi.compress_type = info.compress_type
                zout.writestr(zi, zin.read(info.filename))
            zidex = zipfile.ZipInfo("classes.dex", date_time=(2009, 1, 1, 0, 0, 0))
            zidex.compress_type = zipfile.ZIP_STORED
            zout.writestr(zidex, dex_bytes)

        aligned = td / "aligned.apk"
        signed = td / "signed.apk"
        s87.run([str(s87.ZIPALIGN), "-f", "-p", "4", str(merged), str(aligned)])
        s87.run([
            str(s87.APKSIGNER), "sign",
            "--ks", str(s87.KEYSTORE),
            "--ks-key-alias", s87.KS_ALIAS,
            "--ks-pass", f"pass:{s87.KS_PASS}",
            "--key-pass", f"pass:{s87.KS_PASS}",
            "--out", str(signed),
            str(aligned),
        ])
        res = subprocess.run([str(s87.APKSIGNER), "verify", str(signed)], capture_output=True, text=True)
        assert res.returncode == 0, f"apksigner verify failed:\n{res.stdout}\n{res.stderr}"
        shutil.copyfile(signed, OUT_APK)

    os.chmod(OUT_APK, 0o644)
    SYSCONFIG_XML.parent.mkdir(parents=True, exist_ok=True)
    with SYSCONFIG_XML.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(SYSCONFIG_CONTENT)
    os.chmod(SYSCONFIG_XML, 0o644)
    PRIVAPP_XML.parent.mkdir(parents=True, exist_ok=True)
    with PRIVAPP_XML.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(PRIVAPP_CONTENT)
    os.chmod(PRIVAPP_XML, 0o644)
    _ensure_lines(SYS_EXT_FS, FS_ENTRIES)
    _ensure_lines(SYS_EXT_FC, FC_ENTRIES)
    print(f"  built {OUT_APK.relative_to(ROM)} ({OUT_APK.stat().st_size:,} B)")
    print(f"  wrote {SYSCONFIG_XML.relative_to(ROM)}")


def check() -> None:
    s87 = load_stage87()
    assert OUT_APK.is_file(), f"missing {OUT_APK}"
    res = subprocess.run([str(s87.APKSIGNER), "verify", str(OUT_APK)], capture_output=True, text=True)
    assert res.returncode == 0, f"apksigner verify failed:\n{res.stdout}\n{res.stderr}"

    with zipfile.ZipFile(OUT_APK) as z:
        info = z.getinfo("classes.dex")
        assert info.compress_type == zipfile.ZIP_STORED, "classes.dex must be ZIP_STORED"
        dex_bytes = z.read("classes.dex")
        assert s87.dex_valid(dex_bytes), "classes.dex checksum invalid"
        assert b"Lcom/gt2pro/dolbybridge/DolbyBridgeService;" in dex_bytes, (
            "DolbyBridgeService missing from classes.dex"
        )
        assert "AndroidManifest.xml" in z.namelist(), "AndroidManifest.xml missing"

    assert SYSCONFIG_XML.is_file(), f"missing {SYSCONFIG_XML}"
    root = ET.parse(SYSCONFIG_XML).getroot()
    pkgs = {el.attrib.get("package") for el in root.findall("allow-in-power-save")}
    assert "com.gt2pro.dolbybridge" in pkgs, f"sysconfig whitelist missing in {SYSCONFIG_XML}"
    hapi_pkgs = {el.attrib.get("package") for el in root.findall("hidden-api-whitelisted-app")}
    assert "com.gt2pro.dolbybridge" in hapi_pkgs, f"hidden-api whitelist missing in {SYSCONFIG_XML}"

    if SYS_EXT_FS.is_file():
        fs_lines = set(SYS_EXT_FS.read_text(encoding="utf-8").splitlines())
        for ln in FS_ENTRIES:
            assert ln in fs_lines, f"missing {ln!r} in {SYS_EXT_FS}"
    if SYS_EXT_FC.is_file():
        fc_lines = set(SYS_EXT_FC.read_text(encoding="utf-8").splitlines())
        for ln in FC_ENTRIES:
            assert ln in fc_lines, f"missing {ln!r} in {SYS_EXT_FC}"

    print(
        "check OK: DolbyServiceBridge.apk signed+aligned, classes.dex STORED+valid, "
        "DolbyBridgeService present, sysconfig allow-in-power-save + "
        "system_ext_fs_config/file_contexts entries intact"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage101_dolby_service_bridge ==")
    if args.check:
        check()
        return
    s87 = load_stage87()
    build_apk(s87)
    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["101_dolby_service_bridge"] = (
        "done (DolbyServiceBridge.apk built+signed into system_ext/priv-app/"
        "DolbyServiceBridge/; exports com.oplus.dolbyeffect.controlservice.START "
        "and transparently proxies IOplusEffectService transactions to "
        "com.oplus.audio.effectcenter/.service.AudioxService; system_ext fs_config/"
        "file_contexts entries added)"
    )
    state_path.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
