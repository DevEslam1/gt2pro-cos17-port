#!/usr/bin/env python3
"""Stage 100: Native Dolby Atmos SoundFX bridge (libaudiox_dolby_bridge.so).

Compiles audiox_dolby_bridge.c cleanly for aarch64 Android bionic (API 31+)
without glibc or libc++ dependencies, installs it into 30_tree/odm/lib64/soundfx/,
registers AudioX UUID 41f6c0f4-5d8f-11ec-bf63-0242ac130002 in
30_tree/odm/etc/audio_effects.xml forwarding to libswdap_v3_6.so, and
updates odm fs_config / file_contexts + STATE.json.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
SRC_DIR = ROM / "v2/50_patches/bake_src/dolby_bridge"
C_SRC = SRC_DIR / "audiox_dolby_bridge.c"
SYSLIB = SRC_DIR / "syslib"

OUT_SO = TREE / "odm/lib64/soundfx/libaudiox_dolby_bridge.so"
EFFECTS_XML = TREE / "odm/etc/audio_effects.xml"
EFFECTS_BACKUP = ROM / "v2/50_patches/audio_effects.xml.pre100"

ODM_FS_CFG = TREE / "config/odm_fs_config"
ODM_FC_CFG = TREE / "config/odm_file_contexts"
FS_ENTRY = "/lib64/soundfx/libaudiox_dolby_bridge.so 0 0 0644"
FC_ENTRY = "/lib64/soundfx/libaudiox_dolby_bridge\\.so u:object_r:vendor_file:s0"

CLANG = Path("/usr/bin/clang")
LD_LLD = ROM / "tools/bin/ld.lld"

AUDIOX_LIB_NAME = "audiox_dolby"
AUDIOX_SO_NAME = "libaudiox_dolby_bridge.so"
AUDIOX_UUID = "41f6c0f4-5d8f-11ec-bf63-0242ac130002"
DOLBY_DAP_UUID = "9d4921da-8225-4f29-aefa-39537a04bcaa"

EXPECTED_NEEDED = {"liblog.so", "libdl.so", "libc.so"}


def _clang_builtin_include() -> Path:
    res = subprocess.check_output(
        [str(CLANG), "--target=aarch64-linux-android31", "-print-resource-dir"],
        text=True,
    ).strip()
    inc = Path(res) / "include"
    assert inc.is_dir(), f"missing clang resource include dir: {inc}"
    return inc


def build_bridge_so() -> None:
    assert CLANG.is_file(), f"missing {CLANG}"
    assert LD_LLD.is_file(), f"missing {LD_LLD}"
    assert C_SRC.is_file(), f"missing {C_SRC}"
    for lib in ("libc.so", "libdl.so", "liblog.so"):
        assert (SYSLIB / lib).is_file(), f"missing bionic stub {SYSLIB / lib}"

    inc_dir = _clang_builtin_include()
    OUT_SO.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="stage100_") as td_s:
        obj = Path(td_s) / "audiox_dolby_bridge.o"
        tmp_so = Path(td_s) / AUDIOX_SO_NAME
        subprocess.run(
            [
                str(CLANG),
                "--target=aarch64-linux-android31",
                "-nostdinc",
                "-isystem", str(inc_dir),
                "-fvisibility=hidden",
                "-O2",
                "-fPIC",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-c",
                str(C_SRC),
                "-o", str(obj),
            ],
            check=True,
        )
        subprocess.run(
            [
                str(LD_LLD),
                "-shared",
                "-soname", AUDIOX_SO_NAME,
                "--hash-style=gnu",
                "--build-id=sha1",
                "-z", "relro",
                "-z", "now",
                "--no-undefined",
                "-o", str(tmp_so),
                str(obj),
                str(SYSLIB / "liblog.so"),
                str(SYSLIB / "libdl.so"),
                str(SYSLIB / "libc.so"),
            ],
            check=True,
        )
        shutil.copyfile(tmp_so, OUT_SO)
    os.chmod(OUT_SO, 0o644)
    print(f"  built {OUT_SO.relative_to(ROM)} ({OUT_SO.stat().st_size:,} B)")


def patch_audio_effects_xml() -> None:
    assert EFFECTS_XML.is_file(), f"missing {EFFECTS_XML}"
    if not EFFECTS_BACKUP.is_file():
        EFFECTS_BACKUP.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(EFFECTS_XML, EFFECTS_BACKUP)
        print(f"  backed up {EFFECTS_XML.relative_to(ROM)} -> {EFFECTS_BACKUP.relative_to(ROM)}")

    raw = EFFECTS_BACKUP.read_text(encoding="utf-8")
    assert f'uuid="{AUDIOX_UUID}"' not in raw, "backup already contains audiox_dolby"

    lib_anchor = '<library name="dap" path="libswdap_v3_6.so"/>'
    lib_add = f'        <library name="{AUDIOX_LIB_NAME}" path="{AUDIOX_SO_NAME}"/>'
    assert raw.count(lib_anchor) == 1, f"expected 1 dap library anchor in {EFFECTS_XML}"

    eff_anchor = f'<effect name="dap" library="dap" uuid="{DOLBY_DAP_UUID}"/>'
    eff_add = f'        <effect name="{AUDIOX_LIB_NAME}" library="{AUDIOX_LIB_NAME}" uuid="{AUDIOX_UUID}"/>'
    assert raw.count(eff_anchor) == 1, f"expected 1 dap effect anchor in {EFFECTS_XML}"

    patched = raw.replace(lib_anchor, f"{lib_anchor}\n{lib_add}", 1)
    patched = patched.replace(eff_anchor, f"{eff_anchor}\n{eff_add}", 1)

    with EFFECTS_XML.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(patched)
    print(f"  updated {EFFECTS_XML.relative_to(ROM)}")


def _ensure_cfg_line(path: Path, line: str) -> None:
    if not path.is_file():
        return
    txt = path.read_text(encoding="utf-8")
    lines = txt.splitlines()
    if line in lines:
        return
    txt = txt.rstrip("\n") + "\n" + line + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(txt)
    print(f"  appended entry to {path.relative_to(ROM)}")


def patch_erofs_configs() -> None:
    _ensure_cfg_line(ODM_FS_CFG, FS_ENTRY)
    _ensure_cfg_line(ODM_FC_CFG, FC_ENTRY)


def check() -> None:
    assert OUT_SO.is_file(), f"missing {OUT_SO}"
    f_out = subprocess.check_output(["file", str(OUT_SO)], text=True).strip()
    assert "ELF 64-bit LSB shared object" in f_out and "ARM aarch64" in f_out, (
        f"unexpected ELF type: {f_out}"
    )

    dyn = subprocess.check_output(["readelf", "-d", str(OUT_SO)], text=True)
    m_soname = re.search(r"\(SONAME\)\s+Library soname:\s+\[([^\]]+)\]", dyn)
    assert m_soname and m_soname.group(1) == AUDIOX_SO_NAME, f"bad SONAME in:\n{dyn}"
    needed = set(re.findall(r"\(NEEDED\)\s+Shared library:\s+\[([^\]]+)\]", dyn))
    assert needed == EXPECTED_NEEDED, f"unexpected DT_NEEDED {needed}, expected {EXPECTED_NEEDED}"

    ver = subprocess.check_output(["readelf", "-V", str(OUT_SO)], text=True)
    assert "GLIBC" not in ver, f"GLIBC symbol version leaked into {OUT_SO}:\n{ver}"

    syms = subprocess.check_output(["readelf", "--dyn-syms", "-W", str(OUT_SO)], text=True)
    aeli_lines = [ln for ln in syms.splitlines() if re.search(r"\bAELI\b", ln)]
    assert len(aeli_lines) == 1, f"expected 1 exported AELI symbol, got {aeli_lines}"
    aeli_parts = aeli_lines[0].split()
    assert "56" in aeli_parts and "OBJECT" in aeli_parts and "GLOBAL" in aeli_parts, (
        f"unexpected AELI symbol attributes: {aeli_lines[0]}"
    )

    assert EFFECTS_XML.is_file(), f"missing {EFFECTS_XML}"
    root = ET.parse(EFFECTS_XML).getroot()
    ns = {"ae": "http://schemas.android.com/audio/audio_effects_conf/v2_0"}
    libs = {(el.attrib.get("name"), el.attrib.get("path")) for el in root.findall(".//ae:library", ns)}
    effs = {
        (el.attrib.get("name"), el.attrib.get("library"), el.attrib.get("uuid"))
        for el in root.findall(".//ae:effect", ns)
    }
    assert ("dap", "libswdap_v3_6.so") in libs, "dap library missing in audio_effects.xml"
    assert (AUDIOX_LIB_NAME, AUDIOX_SO_NAME) in libs, "audiox_dolby library missing in audio_effects.xml"
    assert ("dap", "dap", DOLBY_DAP_UUID) in effs, "dap effect missing in audio_effects.xml"
    assert (AUDIOX_LIB_NAME, AUDIOX_LIB_NAME, AUDIOX_UUID) in effs, (
        "audiox_dolby effect missing in audio_effects.xml"
    )

    if ODM_FS_CFG.is_file():
        assert FS_ENTRY in ODM_FS_CFG.read_text(encoding="utf-8").splitlines(), (
            f"missing {FS_ENTRY!r} in {ODM_FS_CFG}"
        )
    if ODM_FC_CFG.is_file():
        assert FC_ENTRY in ODM_FC_CFG.read_text(encoding="utf-8").splitlines(), (
            f"missing {FC_ENTRY!r} in {ODM_FC_CFG}"
        )

    print(
        f"check OK: {AUDIOX_SO_NAME} valid aarch64 bionic shared object, "
        f"AELI (56B OBJECT) exported, NEEDED={sorted(needed)}, "
        f"odm/etc/audio_effects.xml valid with dap + audiox_dolby ({AUDIOX_UUID})"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage100_native_dolby_bridge ==")
    if args.check:
        check()
        return
    build_bridge_so()
    patch_audio_effects_xml()
    patch_erofs_configs()
    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["100_native_dolby_bridge"] = (
        "done (pure C aarch64 bionic soundfx bridge /odm/lib64/soundfx/libaudiox_dolby_bridge.so "
        "exporting 56B AELI registered under AudioX UUID 41f6c0f4-5d8f-11ec-bf63-0242ac130002 "
        "in /odm/etc/audio_effects.xml forwarding AudioEffectCenter commands/profiles/20-band GEQ "
        "to libswdap_v3_6.so [Dolby DAX 3.6]; backup audio_effects.xml.pre100)"
    )
    state_path.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
