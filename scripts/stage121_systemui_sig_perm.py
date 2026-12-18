#!/usr/bin/env python3
"""Stage 121 — allow re-signed com.android.systemui to hold signature permissions.

On a clean install (after Format Data), SystemUI.apk (re-signed with
systemui-resign.keystore by stages 87/89/99) is denied signature-level
permissions such as INTERACT_ACROSS_USERS_FULL, causing SystemUI to crash
in a loop during Setup Wizard and failing to show the SIM PIN prompt.

Patches AppIdPermissionPolicy.shouldGrantPermissionBySignature in
services.jar (classes3.dex) to return true (const/4 v0, 1; return v0),
regenerates fs-verity metadata, and repacks v2/50_patches/system.img.

Usage:
    python3 v2/scripts/stage121_systemui_sig_perm.py [--check]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
BASE_IMG = ROM / "v2/50_patches/system.img"
BACKUP_IMG = ROM / "v2/50_patches/system.img.pre121"
CLS_DESC = "Lcom/android/server/permission/access/permission/AppIdPermissionPolicy;"
METHOD_NAME = "shouldGrantPermissionBySignature"


def load_mod(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, ROM / "v2/scripts" / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_method(dex: bytes):
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    dx = s92.Dex(dex)
    hits = [coff for name, coff in dx.class_methods(CLS_DESC) if name == METHOD_NAME]
    if not hits:
        return None
    assert len(hits) == 1, f"{len(hits)} {METHOD_NAME} methods - aborting"
    coff = hits[0]
    w = dx.insns(coff)
    return coff, w[0], w[1] if len(w) > 1 else None


def patch_jar(src_jar: Path, dst_jar: Path) -> None:
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    zin = zipfile.ZipFile(src_jar, "r")
    patched_name = None
    patched_dex = None
    for info in zin.infolist():
        if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
            continue
        dex = zin.read(info.filename)
        found = find_method(dex)
        if found is None:
            continue
        coff, first, second = found
        b = bytearray(dex)
        if first == 0x1012 and second == 0x000F:
            print(f"  already patched in {info.filename}")
        else:
            # const/4 v0, 1 (0x1012) + return v0 (0x000f)
            struct.pack_into("<HH", b, coff + 16, 0x1012, 0x000F)
            print(f"  patched {info.filename}: {METHOD_NAME} -> return true (fileoff {coff + 16:#x})")
        patched_dex = s92.refresh_dex(bytes(b))
        patched_name = info.filename
        break

    assert patched_name is not None, f"{METHOD_NAME} not found in any dex"
    assert s92.dex_valid(patched_dex)
    with zipfile.ZipFile(dst_jar, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = patched_dex if info.filename == patched_name else zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)


def check() -> None:
    s31 = load_mod("stage31", "stage31_system_patch.py")
    assert BASE_IMG.is_file(), f"missing {BASE_IMG}"
    with tempfile.TemporaryDirectory(prefix="stage121_chk_") as td_s:
        td = Path(td_s)
        s31.extract_one(BASE_IMG, "system/framework/services.jar", td / "services.jar")
        with zipfile.ZipFile(td / "services.jar", "r") as zf:
            found = find_method(zf.read("classes3.dex"))
        assert found is not None, f"{METHOD_NAME} not found in classes3.dex"
        _, first, second = found
        assert first == 0x1012 and second == 0x000F, f"unexpected insns: {first:#06x} {second:#06x}"
    print("check OK: services.jar classes3.dex has SystemUI signature permission grant")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage121_systemui_sig_perm ==")
    if args.check:
        check()
        return

    s31 = load_mod("stage31", "stage31_system_patch.py")
    assert BASE_IMG.is_file(), f"missing {BASE_IMG}"
    if not BACKUP_IMG.is_file():
        shutil.copy2(BASE_IMG, BACKUP_IMG)
        print(f"  backed up {BASE_IMG.name} -> {BACKUP_IMG.name}")

    with tempfile.TemporaryDirectory(prefix="stage121_build_") as td_s:
        td = Path(td_s)
        tree = td / "tree"
        s31.extract_one(BASE_IMG, "system/framework/services.jar", td / "services.jar")
        patch_jar(td / "services.jar", td / "services_patched.jar")

        s31.run([str(s31.EXTRACT), "-i", str(BASE_IMG), "-o", str(tree), "-x"])
        jar_dst = tree / "system/framework/services.jar"
        if not jar_dst.is_file():
            jar_dst = tree / "system/system/framework/services.jar"
        assert jar_dst.is_file(), "services.jar not found in extracted system.img"
        shutil.copyfile(td / "services_patched.jar", jar_dst)

        if hasattr(s31, "update_fsverity"):
            s31.update_fsverity(tree, jar_dst)

        cfg_dir = tree / "config"
        s31.run([
            str(s31.MKFS), "-zlz4hc,12", "-d2",
            "--fs-config-file", str(cfg_dir / "system_fs_config"),
            "--file-contexts", str(cfg_dir / "system_file_contexts"),
            str(td / "system_new.img"),
            str(tree / "system") if (tree / "system").is_dir() else str(tree),
        ])
        shutil.move(str(td / "system_new.img"), str(BASE_IMG))

    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["121_systemui_sig_perm"] = (
        "done (services.jar classes3.dex AppIdPermissionPolicy.shouldGrantPermissionBySignature "
        "-> return true; fixes clean-install SystemUI INTERACT_ACROSS_USERS_FULL crash)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
