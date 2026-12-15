#!/usr/bin/env python3
"""Stage 102: Build and install OplusOtaStub.apk (com.oplus.ota) into system_ext/app.

Enables Settings -> About device -> OtaUpdateController natively without touching
Settings.apk (platform-signed sharedUserId=android.uid.system) or LSPosed.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
SRC_DIR = ROM / "v2/50_patches/bake_src/ota_stub"
MANIFEST = SRC_DIR / "AndroidManifest.xml"
JAVA_SRC = SRC_DIR / "src/com/oplus/ota/OtaPortActivity.java"

OUT_APK = TREE / "system_ext/app/OplusOtaStub/OplusOtaStub.apk"
SYS_EXT_FS = TREE / "config/system_ext_fs_config"
SYS_EXT_FC = TREE / "config/system_ext_file_contexts"

FS_ENTRIES = [
    "/app/OplusOtaStub 0 0 0755",
    "/app/OplusOtaStub/OplusOtaStub.apk 0 0 0644",
]
FC_ENTRIES = [
    "/app/OplusOtaStub u:object_r:system_file:s0",
    r"/app/OplusOtaStub/OplusOtaStub\.apk u:object_r:system_file:s0",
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
    s87.ensure_keystore()
    OUT_APK.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(OUT_APK.parent, 0o755)

    with tempfile.TemporaryDirectory(prefix="stage102_") as td_s:
        td = Path(td_s)
        cls_dir = td / "classes"
        dex_dir = td / "dex"
        cls_dir.mkdir()
        dex_dir.mkdir()

        s87.run([
            str(JAVAC), "--release", "11",
            "-cp", str(ANDROID_JAR),
            "-d", str(cls_dir),
            str(JAVA_SRC),
        ])
        class_files = sorted(str(p) for p in cls_dir.rglob("*.class"))
        assert class_files, "no .class files compiled for OplusOtaStub"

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
        unsigned = td / "unsigned.apk"
        with zipfile.ZipFile(base_apk, "r") as zin, zipfile.ZipFile(unsigned, "w") as zout:
            for info in zin.infolist():
                zout.writestr(info, zin.read(info.filename))
            zi = zipfile.ZipInfo("classes.dex")
            zi.compress_type = zipfile.ZIP_STORED
            zout.writestr(zi, dex_bytes)

        aligned = td / "aligned.apk"
        s87.run([str(s87.ZIPALIGN), "-p", "-f", "4", str(unsigned), str(aligned)])
        signed = td / "signed.apk"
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
    _ensure_lines(SYS_EXT_FS, FS_ENTRIES)
    _ensure_lines(SYS_EXT_FC, FC_ENTRIES)
    print(f"  built {OUT_APK.relative_to(ROM)} ({OUT_APK.stat().st_size:,} B)")


def check() -> None:
    s87 = load_stage87()
    assert OUT_APK.is_file(), f"missing {OUT_APK}"
    res = subprocess.run([str(s87.APKSIGNER), "verify", str(OUT_APK)], capture_output=True, text=True)
    assert res.returncode == 0, f"apksigner verify failed:\n{res.stdout}\n{res.stderr}"
    with zipfile.ZipFile(OUT_APK) as z:
        info = z.getinfo("classes.dex")
        assert info.compress_type == zipfile.ZIP_STORED
        assert s87.dex_valid(z.read("classes.dex"))
        assert b"Lcom/oplus/ota/OtaPortActivity;" in z.read("classes.dex")
    if SYS_EXT_FS.is_file():
        fs_lines = set(SYS_EXT_FS.read_text(encoding="utf-8").splitlines())
        for ln in FS_ENTRIES:
            assert ln in fs_lines, f"missing {ln!r} in {SYS_EXT_FS}"
    if SYS_EXT_FC.is_file():
        fc_lines = set(SYS_EXT_FC.read_text(encoding="utf-8").splitlines())
        for ln in FC_ENTRIES:
            assert ln in fc_lines, f"missing {ln!r} in {SYS_EXT_FC}"
    print("check OK: OplusOtaStub.apk signed+aligned, OtaPortActivity present, system_ext entries intact")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage102_ota_port_card ==")
    if args.check:
        check()
        return
    s87 = load_stage87()
    build_apk(s87)
    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["102_ota_port_card"] = (
        "done (OplusOtaStub.apk built+signed into system_ext/app/OplusOtaStub/; "
        "package com.oplus.ota answers com.oplus.ota.MAIN so Settings About device "
        "displays the ColorOS 17 Port card natively)"
    )
    state_path.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
