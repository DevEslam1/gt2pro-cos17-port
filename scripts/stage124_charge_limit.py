#!/usr/bin/env python3
"""Stage 124 — manual battery charge limit (80/85/90%) with auto stop/resume.

Builds and installs the privileged ChargeLimit app (com.gt2pro.chargelimit)
and a root init-shell daemon that drives the existing Oplus kernel interface
/sys/class/oplus_chg/common/chg_up_limit.  No kernel edit is performed: the
locked WildCustom v3.4 kernel already implements the stop/resume logic
(oplus_charger.c monitor_ui_soc_to_enable_chg_up_limit).

Payload written by the daemon: enable,limit,force,recharge,callname
  enabled        1,<limit>,0,<limit-5>,0   (stops at limit, resumes below limit-5)
  disabled       0,0,0,0,0

Components installed into system_ext:
  priv-app/ChargeLimit/ChargeLimit.apk
    - MainActivity: 80 / 85 / 90 / Off radio choices + current battery level
    - ChargeTileService: Quick Settings tile cycling 80 -> 85 -> 90 -> Off
    - ongoing status notification with "Turn off" action
    - reads/writes Settings.Global gt2pro_charge_limit
  etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml
    - WRITE_SECURE_SETTINGS (privapp allowlist; ro.control_privapp_permissions=enforce)
  etc/default-permissions/gt2pro_charge_limit.xml
    - initial POST_NOTIFICATIONS grant (user-revocable)
  etc/sysconfig/charge_limit.xml
    - allow-in-power-save
  bin/gt2pro_charge_limit.sh + etc/init/gt2pro_charge_limit.rc
    - root init service in shell domain polling settings every 2 s
    - init chmod 0666 on chg_up_limit at boot + boot_completed so shell domain
      can write without dac_override (file is owned system:system by charger rc)
  vendor/etc/selinux/vendor_sepolicy.cil + vendor_sepolicy_debug.cil
    - explicit shell -> vendor_sysfs_usb_supply allows for chg_up_limit

Precompiled SELinux policy binaries and their intentionally mismatched .sha256
side files (stage104) are NOT touched; on-device secpolicyd compiles the tree
CIL including the stage124 block at boot.

Usage:
    python3 v2/scripts/stage124_charge_limit.py [--check]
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

SRC_DIR = ROM / "v2/50_patches/bake_src/charge_limit"
MANIFEST = SRC_DIR / "AndroidManifest.xml"
RES_DIR = SRC_DIR / "res"
JAVA_ROOT = SRC_DIR / "src"

DAEMON_SRC = ROM / "v2/50_patches/bake_src/gt2pro_charge_limit.sh"
OUT_APK = TREE / "system_ext/priv-app/ChargeLimit/ChargeLimit.apk"
OUT_DAEMON = TREE / "system_ext/bin/gt2pro_charge_limit.sh"
OUT_RC = TREE / "system_ext/etc/init/gt2pro_charge_limit.rc"
PRIVAPP_XML = TREE / "system_ext/etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml"
DEFAULT_PERM_DIR = TREE / "system_ext/etc/default-permissions"
DEFAULT_PERM_XML = DEFAULT_PERM_DIR / "gt2pro_charge_limit.xml"
SYSCONFIG_XML = TREE / "system_ext/etc/sysconfig/charge_limit.xml"

SYS_EXT_FS = TREE / "config/system_ext_fs_config"
SYS_EXT_FC = TREE / "config/system_ext_file_contexts"
VENDOR_CIL = TREE / "vendor/etc/selinux/vendor_sepolicy.cil"
VENDOR_CIL_DEBUG = TREE / "vendor/etc/selinux/vendor_sepolicy_debug.cil"

TOOLS = ROM / "tools/android-build"
JAVAC = TOOLS / "jdk17/bin/javac"
ANDROID_JAR = TOOLS / "platforms/android-35/android-35/android.jar"
D8 = TOOLS / "build-tools/35.0.1/android-15/d8"
AAPT2 = TOOLS / "build-tools/35.0.1/android-15/aapt2"

DAEMON_CONTENT = DAEMON_SRC.read_text(encoding="utf-8").replace("\r\n", "\n")
if not DAEMON_CONTENT.endswith("\n"):
    DAEMON_CONTENT += "\n"

RC_CONTENT = """# GT2Pro ROM manual charge limit (stage124).
# Init chmods the existing Oplus kernel sysfs interface so the shell-domain
# daemon can write it without dac_override; the daemon then applies
# Settings.Global gt2pro_charge_limit (0/80/85/90) every 2 seconds.
service gt2pro_charge_limit /system/bin/sh /system_ext/bin/gt2pro_charge_limit.sh
    class core
    user root
    group root
    seclabel u:r:shell:s0
    disabled

on boot
    chmod 0666 /sys/class/oplus_chg/common/chg_up_limit

on property:sys.boot_completed=1
    chmod 0666 /sys/class/oplus_chg/common/chg_up_limit
    start gt2pro_charge_limit
"""

PRIVAPP_CONTENT = """<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.gt2pro.chargelimit">
        <permission name="android.permission.WRITE_SECURE_SETTINGS" />
    </privapp-permissions>
</permissions>
"""

DEFAULT_PERM_CONTENT = """<?xml version="1.0" encoding="utf-8"?>
<exceptions>
    <exception package="com.gt2pro.chargelimit">
        <permission name="android.permission.POST_NOTIFICATIONS" fixed="false" />
    </exception>
</exceptions>
"""

SYSCONFIG_CONTENT = """<?xml version="1.0" encoding="utf-8"?>
<config>
    <allow-in-power-save package="com.gt2pro.chargelimit" />
</config>
"""

FS_ENTRIES = [
    "/bin/gt2pro_charge_limit.sh 0 2000 0755",
    "/etc/init/gt2pro_charge_limit.rc 0 0 0644",
    "/priv-app/ChargeLimit 0 0 0755",
    "/priv-app/ChargeLimit/ChargeLimit.apk 0 0 0644",
    "/etc/sysconfig/charge_limit.xml 0 0 0644",
    "/etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml 0 0 0644",
    "/etc/default-permissions 0 0 0755",
    "/etc/default-permissions/gt2pro_charge_limit.xml 0 0 0644",
]
FC_ENTRIES = [
    r"/bin/gt2pro_charge_limit\.sh u:object_r:system_file:s0",
    r"/etc/init/gt2pro_charge_limit\.rc u:object_r:system_file:s0",
    "/priv-app/ChargeLimit u:object_r:system_file:s0",
    r"/priv-app/ChargeLimit/ChargeLimit\.apk u:object_r:system_file:s0",
    r"/etc/sysconfig/charge_limit\.xml u:object_r:system_file:s0",
    r"/etc/permissions/privapp-permissions-com\.gt2pro\.chargelimit\.xml u:object_r:system_file:s0",
    "/etc/default-permissions u:object_r:system_file:s0",
    r"/etc/default-permissions/gt2pro_charge_limit\.xml u:object_r:system_file:s0",
]

CIL_BEGIN = ";; BEGIN stage124 charge limit shell sysfs allows"
CIL_END = ";; END stage124 charge limit shell sysfs allows"
CIL_BLOCK = "\n".join([
    CIL_BEGIN,
    "(allow shell_32_0 vendor_sysfs_usb_supply (file (read write getattr open)))",
    "(allow shell_32_0 vendor_sysfs_usb_supply (lnk_file (read write open)))",
    "(allow shell_32_0 vendor_sysfs_usb_supply (dir (search)))",
    CIL_END,
])


def load_stage87():
    spec = importlib.util.spec_from_file_location(
        "stage87", ROM / "v2/scripts/stage87_fingerprint_hbm.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_if_changed(path: Path, data: str | bytes, mode: int, is_bytes: bool = False) -> bool:
    raw = data if is_bytes else data.encode("utf-8")
    changed = True
    if path.is_file() and path.read_bytes() == raw:
        changed = False
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    path.chmod(mode)
    return changed


def ensure_lines(path: Path, lines_to_add: list[str]) -> int:
    assert path.is_file(), f"missing {path}"
    txt = path.read_text(encoding="utf-8")
    existing = set(txt.splitlines())
    missing = [ln for ln in lines_to_add if ln not in existing]
    if not missing:
        return 0
    new_txt = txt.rstrip("\n") + "\n" + "\n".join(missing) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(new_txt)
    return len(missing)


def update_cil(path: Path) -> bool:
    assert path.is_file(), f"missing {path}"
    text = path.read_text(encoding="utf-8")
    if CIL_BEGIN in text and CIL_END in text:
        start = text.index(CIL_BEGIN)
        end = text.index(CIL_END, start) + len(CIL_END)
        new_text = text[:start] + CIL_BLOCK + text[end:]
        if new_text == text:
            return False
        path.write_text(new_text, encoding="utf-8", newline="\n")
        return True
    assert CIL_BEGIN not in text and CIL_END not in text, f"broken CIL markers in {path}"
    new_text = text.rstrip("\n") + "\n" + CIL_BLOCK + "\n"
    path.write_text(new_text, encoding="utf-8", newline="\n")
    return True


def build_apk(s87) -> None:
    assert MANIFEST.is_file(), f"missing {MANIFEST}"
    assert RES_DIR.is_dir(), f"missing {RES_DIR}"
    java_files = sorted(str(p) for p in JAVA_ROOT.rglob("*.java"))
    assert java_files, f"no .java files under {JAVA_ROOT}"
    assert AAPT2.is_file(), f"missing {AAPT2}"

    s87.ensure_keystore()
    OUT_APK.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(OUT_APK.parent, 0o755)

    with tempfile.TemporaryDirectory(prefix="stage124_") as td_s:
        td = Path(td_s)
        cls_dir = td / "classes"
        dex_dir = td / "dex"
        gen_dir = td / "gen"
        for d in (cls_dir, dex_dir, gen_dir):
            d.mkdir()

        res_zip = td / "res.zip"
        s87.run([
            str(AAPT2), "compile",
            "--dir", str(RES_DIR),
            "-o", str(res_zip),
        ])

        base_apk = td / "base.apk"
        s87.run([
            str(AAPT2), "link",
            "-I", str(ANDROID_JAR),
            "--manifest", str(MANIFEST),
            "--java", str(gen_dir),
            "-o", str(base_apk),
            str(res_zip),
        ])

        r_java = sorted(str(p) for p in gen_dir.rglob("R.java"))
        assert r_java, "aapt2 did not generate R.java"
        s87.run([
            str(JAVAC), "--release", "11",
            "-cp", str(ANDROID_JAR),
            "-d", str(cls_dir),
            *r_java,
            *java_files,
        ])
        class_files = sorted(str(p) for p in cls_dir.rglob("*.class"))
        assert class_files, "no .class files compiled for ChargeLimit"
        for expected in (
            "com/gt2pro/chargelimit/MainActivity.class",
            "com/gt2pro/chargelimit/ChargeTileService.class",
            "com/gt2pro/chargelimit/ChargeLimitReceiver.class",
            "com/gt2pro/chargelimit/ChargeLimitStore.class",
            "com/gt2pro/chargelimit/R$drawable.class",
        ):
            assert (cls_dir / expected).is_file(), f"missing compiled {expected}"

        s87.run([
            str(D8), "--release", "--min-api", "31",
            "--lib", str(ANDROID_JAR),
            "--output", str(dex_dir),
            *class_files,
        ])
        dex_bytes = (dex_dir / "classes.dex").read_bytes()
        assert s87.dex_valid(dex_bytes), "compiled classes.dex failed checksum check"

        merged = td / "merged.apk"
        with zipfile.ZipFile(base_apk, "r") as zin, \
                zipfile.ZipFile(merged, "w") as zout:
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
        res = subprocess.run([str(s87.APKSIGNER), "verify", str(signed)],
                             capture_output=True, text=True)
        assert res.returncode == 0, f"apksigner verify failed:\n{res.stdout}\n{res.stderr}"
        shutil.copyfile(signed, OUT_APK)

    OUT_APK.chmod(0o644)


def install_files(s87) -> None:
    build_apk(s87)

    assert DAEMON_SRC.is_file(), f"missing {DAEMON_SRC}"
    write_if_changed(OUT_DAEMON, DAEMON_CONTENT, 0o755)
    write_if_changed(OUT_RC, RC_CONTENT, 0o644)
    write_if_changed(PRIVAPP_XML, PRIVAPP_CONTENT, 0o644)
    write_if_changed(DEFAULT_PERM_XML, DEFAULT_PERM_CONTENT, 0o644)
    write_if_changed(SYSCONFIG_XML, SYSCONFIG_CONTENT, 0o644)
    DEFAULT_PERM_DIR.chmod(0o755)

    n_fs = ensure_lines(SYS_EXT_FS, FS_ENTRIES)
    n_fc = ensure_lines(SYS_EXT_FC, FC_ENTRIES)
    print(f"  system_ext fs_config +{n_fs}, file_contexts +{n_fc}")

    for cil in (VENDOR_CIL, VENDOR_CIL_DEBUG):
        changed = update_cil(cil)
        print(f"  {cil.relative_to(TREE)}: {'updated' if changed else 'unchanged'}")


def check() -> None:
    s87 = load_stage87()
    has_apk = OUT_APK.is_file()
    if not has_apk:
        # The standalone ChargeLimit priv-app was removed from the ROM
        # (superseded by ColorLab v3.x, which owns the charge limit UX and
        # signal file); only the daemon/rc/SELinux part of this stage lives on.
        assert not OUT_APK.parent.exists() or not any(OUT_APK.parent.iterdir()), \
            f"{OUT_APK.parent} exists without apk — clean up or rerun stage124"
        print("note: standalone ChargeLimit priv-app intentionally absent "
              "(superseded by ColorLab); daemon checks continue below")
    else:
        res = subprocess.run([str(s87.APKSIGNER), "verify", str(OUT_APK)],
                             capture_output=True, text=True)
        assert res.returncode == 0, f"apksigner verify failed:\n{res.stdout}\n{res.stderr}"

        with zipfile.ZipFile(OUT_APK) as z:
            names = set(z.namelist())
            assert "AndroidManifest.xml" in names, "AndroidManifest.xml missing"
            assert "resources.arsc" in names, "resources.arsc missing"
            assert any(n.startswith("res/") for n in names), "compiled resources missing"
            info = z.getinfo("classes.dex")
            assert info.compress_type == zipfile.ZIP_STORED, "classes.dex must be ZIP_STORED"
            dex_bytes = z.read("classes.dex")
            assert s87.dex_valid(dex_bytes), "classes.dex checksum invalid"
            for desc in (
                b"Lcom/gt2pro/chargelimit/MainActivity;",
                b"Lcom/gt2pro/chargelimit/ChargeTileService;",
                b"Lcom/gt2pro/chargelimit/ChargeLimitReceiver;",
                b"Lcom/gt2pro/chargelimit/ChargeLimitStore;",
            ):
                assert desc in dex_bytes, f"{desc!r} missing from classes.dex"

        dump = subprocess.run([
            str(AAPT2), "dump", "xmltree", "--file", "AndroidManifest.xml", str(OUT_APK),
        ], capture_output=True, text=True)
        assert dump.returncode == 0, f"aapt2 dump failed: {dump.stderr}"
        manifest_dump = dump.stdout
        for needle in (
            'package="com.gt2pro.chargelimit"',
            '=".MainActivity"',
            '=".ChargeTileService"',
            '=".ChargeLimitReceiver"',
            "android.permission.BIND_QUICK_SETTINGS_TILE",
            "android.permission.WRITE_SECURE_SETTINGS",
            "android.service.quicksettings.action.QS_TILE",
            "android.service.quicksettings.action.QS_TILE_PREFERENCES",
        ):
            assert needle in manifest_dump, f"manifest missing {needle}"
        assert "android.intent.action.MAIN" in manifest_dump, "manifest launcher missing"

        for xml_path in (PRIVAPP_XML, DEFAULT_PERM_XML, SYSCONFIG_XML):
            assert xml_path.is_file(), f"missing {xml_path}"
            ET.parse(xml_path)
        priv_root = ET.parse(PRIVAPP_XML).getroot()
        perms = {el.attrib.get("name") for el in priv_root.iter("permission")}
        assert "android.permission.WRITE_SECURE_SETTINGS" in perms, \
            "WRITE_SECURE_SETTINGS missing from privapp allowlist"
        assert "com.gt2pro.chargelimit" in PRIVAPP_XML.read_text(encoding="utf-8")
        assert "com.gt2pro.chargelimit" in DEFAULT_PERM_XML.read_text(encoding="utf-8")
        assert "POST_NOTIFICATIONS" in DEFAULT_PERM_XML.read_text(encoding="utf-8")
        assert "com.gt2pro.chargelimit" in SYSCONFIG_XML.read_text(encoding="utf-8")

    assert OUT_DAEMON.is_file(), f"missing {OUT_DAEMON}"
    assert OUT_DAEMON.read_text(encoding="utf-8") == DAEMON_CONTENT, \
        "installed daemon script differs from bake_src"
    assert OUT_DAEMON.stat().st_mode & 0o777 == 0o755, "daemon mode must be 0755"
    assert "chg_up_limit" in DAEMON_CONTENT and "gt2pro_charge_limit" in DAEMON_CONTENT
    assert 'payload="1,$limit,0,$recharge,0"' in DAEMON_CONTENT
    assert 'payload="0,0,0,0,0"' in DAEMON_CONTENT

    assert OUT_RC.is_file(), f"missing {OUT_RC}"
    rc_text = OUT_RC.read_text(encoding="utf-8")
    for needle in (
        "service gt2pro_charge_limit /system/bin/sh /system_ext/bin/gt2pro_charge_limit.sh",
        "seclabel u:r:shell:s0",
        "start gt2pro_charge_limit",
        "on property:sys.boot_completed=1",
    ):
        assert needle in rc_text, f"init rc missing {needle!r}"
    assert any(
        f"chmod {mode} /sys/class/oplus_chg/common/chg_up_limit" in rc_text
        for mode in ("0644", "0666")
    ), "init rc missing chmod 0644/0666 for chg_up_limit"

    fs_lines = set(SYS_EXT_FS.read_text(encoding="utf-8").splitlines())
    fc_lines = set(SYS_EXT_FC.read_text(encoding="utf-8").splitlines())
    check_fs = FS_ENTRIES if has_apk else FS_ENTRIES[:2]
    check_fc = FC_ENTRIES if has_apk else FC_ENTRIES[:2]
    for ln in check_fs:
        assert ln in fs_lines, f"fs_config missing {ln!r}"
    for ln in check_fc:
        assert ln in fc_lines, f"file_contexts missing {ln!r}"

    for cil in (VENDOR_CIL, VENDOR_CIL_DEBUG):
        assert cil.is_file(), f"missing {cil}"
        text = cil.read_text(encoding="utf-8")
        assert text.count(CIL_BEGIN) == 1 and text.count(CIL_END) == 1, \
            f"{cil}: stage124 CIL markers must occur exactly once"
        for rule in CIL_BLOCK.splitlines():
            assert rule in text, f"{cil}: missing CIL rule {rule}"
        # stage104 must keep using the secpolicyd CIL compile path, not matching hashes.
        assert "vendor_sysfs_usb_supply" in text

    apk_note = "ChargeLimit.apk signed+aligned + " if has_apk else "ChargeLimit.apk absent (ColorLab active), "
    print(
        f"check OK: {apk_note}daemon+init rc, system_ext fs entries, and "
        "stage124 CIL shell->vendor_sysfs_usb_supply rules in both policies"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage124_charge_limit ==")
    if args.check:
        check()
        return

    s87 = load_stage87()
    install_files(s87)
    check()

    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["124_charge_limit"] = (
        "done (ChargeLimit.apk com.gt2pro.chargelimit built+signed in system_ext/"
        "priv-app/ChargeLimit: Activity 80/85/90/Off, Quick Tile cycle 80->85->90->Off, "
        "ongoing notification with Turn off, Settings.Global gt2pro_charge_limit; "
        "privapp WRITE_SECURE_SETTINGS + default POST_NOTIFICATIONS + sysconfig; "
        "root init-shell daemon gt2pro_charge_limit.sh polls setting and writes "
        "chg_up_limit 1,<limit>,0,<limit-5>,0 / 0,0,0,0,0 with kernel auto stop/resume; "
        "init rc chmod 0666; shell->vendor_sysfs_usb_supply CIL appended to vendor "
        "and debug policies; kernel untouched, stage104 mismatched policy hashes untouched)"
    )
    state_path.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
