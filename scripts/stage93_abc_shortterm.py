#!/usr/bin/env python3
"""Stage 93 — stop ABC short-term-model poisoning after fingerprint scan.

Symptom (device, persists with LSPosed module hooks removed and with
stage89 applied): after a fingerprint scan/unlock the brightness stays
at the floor (perceived 0/black) until the user moves the brightness
slider. Auto-brightness is ON and screen_auto_brightness_adj was found
corrupted to 1487.0 (legacy UiMech adj-write bug, persisted in /data;
the ROM watcher/runtime now sanitize |adj|>10 back to 0).

Root cause: during the FP dim-layer/HBM transient the ALS lux samples
are garbage, but AutomaticBrightnessController feeds them into
ShortTermModel.set(anchor, brightness, valid), poisoning the learned
model; its debounced update after unlock then drives brightness to
the floor. Manual slider movement calls setUserBrightness() instead,
which is why touching the slider "fixes" it.

Baked fix: ShortTermModel.set(FFZ)V -> return-void (whole first 2-unit
iput overwritten with return-void + nop). The short-term model then
never learns from lux events (base curve + setUserBrightness still
work; maybeReset/reset still run), so FP-transient lux can never be
learned. This replaces the module's LSPosed freeze observer, which
never fully solved it on-device.

Applied on top of the stage92 system image (services.jar already
carries the ContextualSearch patch; both patches coexist in
classes2.dex of services.jar). fs-verity meta regenerated
(oracle-verified), stale services oat dropped (already absent after
stage92), system.erofs repacked. Backup: system.img.pre93.

Usage:
    python3 v2/scripts/stage93_abc_shortterm.py [--check]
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
BACKUP_IMG = ROM / "v2/50_patches/system.img.pre93"
TMP = ROM / "v2/50_patches/.tmp93"
TMP.mkdir(parents=True, exist_ok=True)

STM_DESC = "Lcom/android/server/display/AutomaticBrightnessController$ShortTermModel;"


def load_mod(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, ROM / "v2/scripts" / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_set(dex: bytes):
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    dx = s92.Dex(dex)
    hits = [coff for name, coff in dx.class_methods(STM_DESC) if name == "set"]
    if not hits:
        return None
    assert len(hits) == 1, f"{len(hits)} ShortTermModel.set methods - aborting"
    coff = hits[0]
    w = dx.insns(coff)
    return coff, w[0], w[1] if len(w) > 1 else None


def patch_jar(src_jar: Path, dst_jar: Path) -> str:
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    zin = zipfile.ZipFile(src_jar)
    patched_name = None
    patched_dex = None
    for info in zin.infolist():
        if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
            continue
        dex = zin.read(info.filename)
        found = find_set(dex)
        if found is None:
            continue
        coff, first, second = found
        assert patched_name is None, "ShortTermModel.set found in multiple dexes"
        b = bytearray(dex)
        if first == 0x000E and second == 0x0000:
            print(f"  already patched in {info.filename}")
        else:
            # set(FFZ)V starts with iput (0x59, format 23x, 2 units).
            assert first & 0xFF == 0x59, \
                f"unexpected first opcode {first & 0xFF:#x} at {coff:#x} - refusing blind patch"
            struct.pack_into("<HH", b, coff + 16, 0x000E, 0x0000)
            print(f"  patched {info.filename}: ShortTermModel.set first insn "
                  f"{first:#06x} -> return-void+nop (fileoff {coff + 16:#x})")
        patched_dex = s92.refresh_dex(bytes(b))
        patched_name = info.filename
    assert patched_name is not None, "ShortTermModel.set not found in any dex"
    assert s92.dex_valid(patched_dex)
    with zipfile.ZipFile(dst_jar, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = patched_dex if info.filename == patched_name \
                else zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)
    zin.close()
    return patched_name


def jar_patched93(jar: Path) -> bool:
    with zipfile.ZipFile(jar) as z:
        for info in z.infolist():
            if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
                continue
            found = find_set(z.read(info.filename))
            if found is not None:
                _coff, first, second = found
                return first == 0x000E and second == 0x0000
    raise SystemExit("ShortTermModel.set not found in jar")


def build() -> None:
    s31 = load_mod("stage31", "stage31_system_patch.py")
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    src_img = BACKUP_IMG if BACKUP_IMG.is_file() else BASE_IMG
    assert src_img.is_file(), f"missing base system image {src_img}"
    with tempfile.TemporaryDirectory(prefix="stage93_", dir=str(TMP)) as td_s:
        td = Path(td_s)
        jar0 = td / "services.jar"
        meta0 = td / "services.jar.fsv_meta"
        s31.extract_one(src_img, "system/framework/services.jar", jar0)
        s31.extract_one(src_img, "system/framework/services.jar.fsv_meta", meta0)
        orig_jar = jar0.read_bytes()
        assert s31.build_meta(orig_jar) == meta0.read_bytes(), \
            "fs-verity oracle mismatch on base services.jar - aborting"
        print("oracle OK: regenerated meta == shipped meta for base services.jar")
        assert not jar_patched93(jar0) or src_img == BACKUP_IMG, \
            "base image already stage93-patched but no pre93 backup - aborting"
        assert s92.jar_patched(jar0), "stage92 ContextualSearch patch missing in base jar"

        jar1 = td / "services.patched.jar"
        patch_jar(jar0, jar1)
        meta1 = s31.build_meta(jar1.read_bytes())

        tree = td / "tree"
        tree.mkdir()
        s31.run([str(s31.EXTRACT), "-i", str(src_img), "-x", "-o", str(tree)])
        if (tree / "system" / "system" / "framework").is_dir():
            src_root = tree / "system"
        elif (tree / "system" / "framework").is_dir():
            src_root = tree
        else:
            src_root = tree
        fw = src_root / "framework" if (src_root / "framework").is_dir() \
            else src_root / "system" / "framework"
        assert (fw / "services.jar").is_file(), f"services.jar not found under {fw}"
        shutil.copyfile(jar1, fw / "services.jar")
        (fw / "services.jar.fsv_meta").write_bytes(meta1)
        oat_dir = fw / "oat/arm64"
        removed = []
        if oat_dir.is_dir():
            for f in sorted(oat_dir.glob("services.*")):
                f.unlink()
                removed.append(f.name)
        print(f"removed stale oat: {removed}")

        tmp_img = td / "system.img"
        s31.run([
            str(s31.MKFS), "-d2", "-zlz4hc,12", "-C", "16384", "-T", s31.SYSTEM_TS,
            "-U", s31.SYSTEM_UUID,
            f"--fs-config-file={s31.DONOR_CFG / 'system_fs_config'}",
            f"--file-contexts={s31.DONOR_CFG / 'system_file_contexts'}",
            str(tmp_img), str(src_root),
        ])
        s31.run([str(s31.FSCK), str(tmp_img)])
        base_paths = s31.image_paths(src_img)
        new_paths = s31.image_paths(tmp_img)
        oat_paths = {p for p in base_paths if "/framework/oat/arm64/services." in p}
        assert new_paths == base_paths - oat_paths, \
            f"path mismatch: missing={sorted(base_paths - oat_paths - new_paths)[:5]} " \
            f"extra={sorted(new_paths - base_paths)[:5]}"
        print(f"path set OK: {len(new_paths)} entries (base {len(base_paths)} - oat {len(oat_paths)})")

        if not BACKUP_IMG.is_file():
            shutil.copyfile(BASE_IMG, BACKUP_IMG)
            print(f"backed up stage92 system image: {BACKUP_IMG}")
        shutil.copyfile(tmp_img, BASE_IMG)
    print(f"patched system: {BASE_IMG} ({BASE_IMG.stat().st_size:,} B)")


def check() -> None:
    s31 = load_mod("stage31", "stage31_system_patch.py")
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    with tempfile.TemporaryDirectory(dir=str(TMP)) as td_s:
        td = Path(td_s)
        s31.extract_one(BASE_IMG, "system/framework/services.jar", td / "s.jar")
        s31.extract_one(BASE_IMG, "system/framework/services.jar.fsv_meta", td / "s.meta")
        assert jar_patched93(td / "s.jar"), "ShortTermModel.set patch missing"
        assert s92.jar_patched(td / "s.jar"), "stage92 patch lost"
        jar_bytes = (td / "s.jar").read_bytes()
        root, _tree = s31.merkle_tree(jar_bytes)
        meta = (td / "s.meta").read_bytes()
        assert meta[20:52] == root, "meta root mismatch"
        assert struct.unpack_from("<Q", meta, 12)[0] == len(jar_bytes)
    print("check OK: ShortTermModel.set patched, stage92 intact, meta matches")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage93_abc_shortterm ==")
    if args.check:
        check()
        return
    build()
    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["93_abc_shortterm"] = (
        "done (services.jar classes2 ShortTermModel.set -> return-void: "
        "ABC short-term model never learns FP-transient lux, stuck-at-floor "
        "after unlock eliminated at source; slider setUserBrightness kept; "
        "dex SHA1/Adler refreshed; fs-verity meta regenerated+oracle-verified; "
        "system.erofs repacked on stage92 image -> v2/50_patches/system.img)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
