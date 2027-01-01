#!/usr/bin/env python3
"""Stage 125 — display color controls (KCAL-style RGB gain / gamma / saturation /
color temperature) on top of the existing ColorOS display stack.

Builds and installs the privileged DisplayColor app (com.gt2pro.displaycolor)
plus a root init-shell daemon that applies a compositor color matrix through
SurfaceFlinger transaction 1015.  No kernel edit and no display HAL/PCC change:
  - locked WildCustom v3.4 kernel is untouched
  - stage97 Direct Backlight (display_apollo_list.xml PCC = 1.00000) is untouched
  - existing Oplus color modes / eye-protect remain active; the client matrix is
    multiplied by SurfaceFlinger's global saturation/daltonizer path

Components installed into system_ext:
  priv-app/DisplayColor/DisplayColor.apk
    - MainActivity: enable switch + sliders for Red/Green/Blue gain (0-200%),
      Saturation (0-200%), Gamma / mid-tone (50-200%, 100% neutral) and
      Color temperature (3000-8500 K, default 6500 K) + reset
    - writes Settings.Global gt2pro_color_* keys and the derived 16-float
      column-major matrix string gt2pro_color_matrix
  etc/permissions/privapp-permissions-com.gt2pro.displaycolor.xml
    - WRITE_SECURE_SETTINGS privapp allowlist
  bin/gt2pro_display_color.sh + etc/init/gt2pro_display_color.rc
    - root init service in shell domain polling settings every 2 s and calling
      `service call SurfaceFlinger 1015 i32 1 f ...` (16 floats), applying the
      identity matrix when disabled; re-applied while enabled so SurfaceFlinger
      resets are recovered
  vendor/etc/selinux/vendor_sepolicy.cil + vendor_sepolicy_debug.cil
    - explicit shell -> surfaceflinger_service find + shell -> surfaceflinger
      binder call/transfer allows for transaction 1015

Precompiled SELinux policy binaries and their intentionally mismatched .sha256
side files (stage104) are NOT touched; on-device secpolicyd compiles the tree
CIL including the stage125 block at boot.

Usage:
    python3 v2/scripts/stage125_display_color.py [--check]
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

SRC_DIR = ROM / "v2/50_patches/bake_src/display_color"
MANIFEST = SRC_DIR / "AndroidManifest.xml"
RES_DIR = SRC_DIR / "res"
JAVA_ROOT = SRC_DIR / "src"

DAEMON_SRC = ROM / "v2/50_patches/bake_src/gt2pro_display_color.sh"
OUT_APK = TREE / "system_ext/priv-app/DisplayColor/DisplayColor.apk"
OUT_DAEMON = TREE / "system_ext/bin/gt2pro_display_color.sh"
OUT_RC = TREE / "system_ext/etc/init/gt2pro_display_color.rc"
PRIVAPP_XML = TREE / "system_ext/etc/permissions/privapp-permissions-com.gt2pro.displaycolor.xml"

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

RC_CONTENT = """# GT2Pro ROM display color / KCAL-style controls (stage125).
# Root init-shell daemon polls Settings.Global gt2pro_color_enabled and
# gt2pro_color_matrix and applies them through SurfaceFlinger transaction 1015.
service gt2pro_display_color /system/bin/sh /system_ext/bin/gt2pro_display_color.sh
    class core
    user root
    group root
    seclabel u:r:shell:s0
    disabled

on property:sys.boot_completed=1
    start gt2pro_display_color
"""

PRIVAPP_CONTENT = """<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.gt2pro.displaycolor">
        <permission name="android.permission.WRITE_SECURE_SETTINGS" />
    </privapp-permissions>
</permissions>
"""

FS_ENTRIES = [
    "/bin/gt2pro_display_color.sh 0 2000 0755",
    "/etc/init/gt2pro_display_color.rc 0 0 0644",
    "/priv-app/DisplayColor 0 0 0755",
    "/priv-app/DisplayColor/DisplayColor.apk 0 0 0644",
    "/etc/permissions/privapp-permissions-com.gt2pro.displaycolor.xml 0 0 0644",
]
FC_ENTRIES = [
    r"/bin/gt2pro_display_color\.sh u:object_r:system_file:s0",
    r"/etc/init/gt2pro_display_color\.rc u:object_r:system_file:s0",
    "/priv-app/DisplayColor u:object_r:system_file:s0",
    r"/priv-app/DisplayColor/DisplayColor\.apk u:object_r:system_file:s0",
    r"/etc/permissions/privapp-permissions-com\.gt2pro\.displaycolor\.xml u:object_r:system_file:s0",
]

CIL_BEGIN = ";; BEGIN stage125 display color shell surfaceflinger allows"
CIL_END = ";; END stage125 display color shell surfaceflinger allows"
CIL_BLOCK = "\n".join([
    CIL_BEGIN,
    "(allow shell_32_0 surfaceflinger_service_32_0 (service_manager (find)))",
    "(allow shell_32_0 surfaceflinger_32_0 (binder (call transfer)))",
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

    with tempfile.TemporaryDirectory(prefix="stage125_") as td_s:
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
        assert class_files, "no .class files compiled for DisplayColor"
        for expected in (
            "com/gt2pro/displaycolor/MainActivity.class",
            "com/gt2pro/displaycolor/DisplayColorStore.class",
            "com/gt2pro/displaycolor/ColorMatrix.class",
            "com/gt2pro/displaycolor/R$drawable.class",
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
        # Standalone DisplayColor priv-app was superseded by ColorLab and removed.
        assert not OUT_APK.parent.exists() or not any(OUT_APK.parent.iterdir()), \
            f"{OUT_APK.parent} exists without apk — clean up or rerun stage125"
        print("note: standalone DisplayColor priv-app intentionally absent "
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
                b"Lcom/gt2pro/displaycolor/MainActivity;",
                b"Lcom/gt2pro/displaycolor/DisplayColorStore;",
                b"Lcom/gt2pro/displaycolor/ColorMatrix;",
            ):
                assert desc in dex_bytes, f"{desc!r} missing from classes.dex"
            for key in (b"gt2pro_color_enabled", b"gt2pro_color_matrix",
                        b"gt2pro_color_red", b"gt2pro_color_saturation",
                        b"gt2pro_color_gamma", b"gt2pro_color_temp"):
                assert key in dex_bytes, f"{key!r} missing from classes.dex"

        dump = subprocess.run([
            str(AAPT2), "dump", "xmltree", "--file", "AndroidManifest.xml", str(OUT_APK),
        ], capture_output=True, text=True)
        assert dump.returncode == 0, f"aapt2 dump failed: {dump.stderr}"
        manifest_dump = dump.stdout
        for needle in (
            'package="com.gt2pro.displaycolor"',
            '=".MainActivity"',
            "android.permission.WRITE_SECURE_SETTINGS",
        ):
            assert needle in manifest_dump, f"manifest missing {needle}"
        assert "android.intent.action.MAIN" in manifest_dump, "manifest launcher missing"

        assert PRIVAPP_XML.is_file(), f"missing {PRIVAPP_XML}"
        ET.parse(PRIVAPP_XML)
        priv_root = ET.parse(PRIVAPP_XML).getroot()
        perms = {el.attrib.get("name") for el in priv_root.iter("permission")}
        assert "android.permission.WRITE_SECURE_SETTINGS" in perms, \
            "WRITE_SECURE_SETTINGS missing from privapp allowlist"
        assert "com.gt2pro.displaycolor" in PRIVAPP_XML.read_text(encoding="utf-8")

    assert OUT_DAEMON.is_file(), f"missing {OUT_DAEMON}"
    assert OUT_DAEMON.read_text(encoding="utf-8") == DAEMON_CONTENT, \
        "installed daemon script differs from bake_src"
    assert OUT_DAEMON.stat().st_mode & 0o777 == 0o755, "daemon mode must be 0755"
    for needle in (
        "service call \"$@\"",
        "SurfaceFlinger 1015 i32 1",
        "gt2pro_color_enabled",
        "gt2pro_color_matrix",
        "[ \"$count\" -eq 16 ]",
        "IDENTITY=\"1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1\"",
    ):
        assert needle in DAEMON_CONTENT, f"daemon missing {needle!r}"

    assert OUT_RC.is_file(), f"missing {OUT_RC}"
    rc_text = OUT_RC.read_text(encoding="utf-8")
    for needle in (
        "service gt2pro_display_color /system/bin/sh "
        "/system_ext/bin/gt2pro_display_color.sh",
        "seclabel u:r:shell:s0",
        "start gt2pro_display_color",
        "on property:sys.boot_completed=1",
    ):
        assert needle in rc_text, f"init rc missing {needle!r}"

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
            f"{cil}: stage125 CIL markers must occur exactly once"
        for rule in CIL_BLOCK.splitlines():
            assert rule in text, f"{cil}: missing CIL rule {rule}"

    apk_note = "DisplayColor.apk signed+aligned + " if has_apk else "DisplayColor.apk absent (ColorLab active), "
    print(
        f"check OK: {apk_note}daemon+init rc, system_ext fs entries, and "
        "stage125 CIL shell->surfaceflinger find/call rules in both vendor policies"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage125_display_color ==")
    if args.check:
        check()
        return

    s87 = load_stage87()
    install_files(s87)
    check()

    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["125_display_color"] = (
        "done (DisplayColor.apk com.gt2pro.displaycolor built+signed in "
        "system_ext/priv-app/DisplayColor: Activity enable switch + RGB gain "
        "0-200%, saturation 0-200%, gamma/midtone 50-200%, color temp 3000-8500K, "
        "reset; writes Settings.Global gt2pro_color_* + 16-float column-major "
        "matrix; privapp WRITE_SECURE_SETTINGS; root init-shell daemon "
        "gt2pro_display_color.sh applies SurfaceFlinger transaction 1015 every 2s "
        "and identity when disabled; shell->surfaceflinger_service find + "
        "shell->surfaceflinger binder call/transfer CIL appended to vendor and "
        "debug policies; kernel untouched, stage97 Direct Backlight untouched, "
        "stage104 mismatched policy hashes untouched)"
    )
    state["docs"]["display_color"] = "v2/docs/DISPLAY_COLOR.md"
    state["notes"]["display_color"] = (
        "stage125 DisplayColor priv-app + root shell daemon applying a compositor "
        "color matrix via SurfaceFlinger transaction 1015 (RGB gain/gamma/saturation/"
        "color temp); no kernel or display HAL/PCC change, stage97 Direct Backlight "
        "and Oplus color modes preserved; stage104 mismatched policy hashes kept; "
        "see v2/docs/DISPLAY_COLOR.md"
    )
    state_path.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
