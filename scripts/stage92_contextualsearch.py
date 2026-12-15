#!/usr/bin/env python3
"""Stage 92 — bake the ContextualSearch permission bypass into the ROM.

The tweaks LSPosed hook made ContextualSearchManagerService.enforcePermission
a no-op for callers in com.android.systemui / com.android.launcher so
Circle-to-Search works on the port. Baked equivalent: patch
enforcePermission(String) in services.jar (classes2.dex of the stage31
patched system image) to return immediately (whole first 3-unit invoke
-> return-void + nop + nop; a 1-unit overwrite misaligns the instruction
stream and ART's verifier rejects the class -> bootloop).
Trade-off: the check is skipped for all callers (personal ROM).

fs-verity metadata for services.jar is regenerated (stage31 algorithm,
oracle-verified against the shipped meta) and the stale services oat
is dropped; system.erofs is repacked with the donor
UUID/configs/timestamp on top of the stage31 patched image (kept as
v2/50_patches/system.img.pre92 backup). Idempotent: always rebuilt
from the pre92 backup image.

Usage:
    python3 v2/scripts/stage92_contextualsearch.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
BASE_IMG = ROM / "v2/50_patches/system.img"
BACKUP_IMG = ROM / "v2/50_patches/system.img.pre92"
TMP = ROM / "v2/50_patches/.tmp92"
TMP.mkdir(parents=True, exist_ok=True)

CLASS_DESC = "Lcom/android/server/contextualsearch/ContextualSearchManagerService;"
METHOD = "enforcePermission"


def load_stage31():
    spec = importlib.util.spec_from_file_location(
        "stage31", ROM / "v2/scripts/stage31_system_patch.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Dex:
    """Minimal dex reader (from stage91, class search returns [])."""

    def __init__(self, d: bytes):
        self.d = d
        self.str_off = struct.unpack_from("<I", d, 60)[0]
        self.type_off = struct.unpack_from("<I", d, 68)[0]
        self.meth_off = struct.unpack_from("<I", d, 92)[0]
        self.cdef_off = struct.unpack_from("<I", d, 100)[0]
        self.cdef_size = struct.unpack_from("<I", d, 96)[0]

    def uleb(self, o: int):
        r = s = 0
        d = self.d
        while True:
            b = d[o]; o += 1
            r |= (b & 0x7F) << s; s += 7
            if not b & 0x80:
                return r, o

    def get_str(self, i: int) -> str:
        o = struct.unpack_from("<I", self.d, self.str_off + i * 4)[0]
        _, o = self.uleb(o)
        return self.d[o:self.d.find(b"\x00", o)].decode("utf-8", "replace")

    def get_type(self, i: int) -> str:
        return self.get_str(struct.unpack_from("<I", self.d, self.type_off + i * 4)[0])

    def class_methods(self, desc: str):
        d = self.d
        for i in range(self.cdef_size):
            ci, _af, _sup, _io, _sfi, _ao, cdo, _svo = struct.unpack_from(
                "<IIIIIIII", d, self.cdef_off + i * 32)
            if self.get_type(ci) != desc:
                continue
            p = cdo
            sz = []
            for _ in range(4):
                v, p = self.uleb(p)
                sz.append(v)
            for _ in range(sz[0] + sz[1]):
                _diff, p = self.uleb(p)
                _af2, p = self.uleb(p)
            res = []
            for count in (sz[2], sz[3]):
                idx = 0
                for _ in range(count):
                    diff, p = self.uleb(p)
                    _af2, p = self.uleb(p)
                    coff, p = self.uleb(p)
                    idx += diff
                    _cls, _proto, name_idx = struct.unpack_from(
                        "<HHI", d, self.meth_off + idx * 8)
                    res.append((self.get_str(name_idx), coff))
            return res
        return []

    def insns(self, coff: int):
        isz = struct.unpack_from("<I", self.d, coff + 12)[0]
        return [struct.unpack_from("<H", self.d, coff + 16 + j * 2)[0]
                for j in range(isz)]


def refresh_dex(dex: bytes) -> bytes:
    b = bytearray(dex)
    assert b[:4] == b"dex\n"
    b[12:32] = hashlib.sha1(bytes(b[32:])).digest()
    b[8:12] = struct.pack("<I", zlib.adler32(bytes(b[12:])) & 0xFFFFFFFF)
    return bytes(b)


def dex_valid(dex: bytes) -> bool:
    return (hashlib.sha1(dex[32:]).digest() == dex[12:32]
            and struct.unpack_from("<I", dex, 8)[0] ==
            zlib.adler32(dex[12:]) & 0xFFFFFFFF)


def find_enforce(dex: bytes):
    """Return (code_off, first_unit) or None if class/method absent."""
    dx = Dex(dex)
    hits = [coff for name, coff in dx.class_methods(CLASS_DESC) if name == METHOD]
    if not hits:
        return None
    assert len(hits) == 1, f"{len(hits)} enforcePermission methods - aborting"
    coff = hits[0]
    return coff, dx.insns(coff)[0]


def patch_jar(src_jar: Path, dst_jar: Path) -> str:
    zin = zipfile.ZipFile(src_jar)
    patched_name = None
    patched_dex = None
    for info in zin.infolist():
        if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
            continue
        dex = zin.read(info.filename)
        found = find_enforce(dex)
        if found is None:
            continue
        coff, first = found
        assert patched_name is None, "enforcePermission found in multiple dexes"
        b = bytearray(dex)
        # Overwrite the ENTIRE first instruction: enforcePermission(String)
        # starts with a 3-unit invoke-*. Writing only its first unit leaves
        # orphan words that ART's verifier rejects (bootloop on v1 attempt).
        op = first & 0xFF
        assert 0x6E <= op <= 0x78, \
            f"unexpected first opcode {op:#x} at {coff:#x} - refusing blind patch"
        struct.pack_into("<HHH", b, coff + 16, 0x000E, 0x0000, 0x0000)
        patched_dex = refresh_dex(bytes(b))
        patched_name = info.filename
        print(f"  patched {info.filename}: enforcePermission first insn "
              f"{first:#06x} -> return-void (fileoff {coff + 16:#x})")
    assert patched_name is not None, "enforcePermission not found in any dex"
    assert dex_valid(patched_dex)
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


def jar_patched(jar: Path) -> bool:
    with zipfile.ZipFile(jar) as z:
        for info in z.infolist():
            if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
                continue
            found = find_enforce(z.read(info.filename))
            if found is not None:
                return found[1] == 0x000E
    raise SystemExit("enforcePermission not found in jar")


def build() -> None:
    s31 = load_stage31()
    src_img = BACKUP_IMG if BACKUP_IMG.is_file() else BASE_IMG
    assert src_img.is_file(), f"missing base system image {src_img}"
    with tempfile.TemporaryDirectory(prefix="stage92_", dir=str(TMP)) as td_s:
        td = Path(td_s)
        jar0 = td / "services.jar"
        meta0 = td / "services.jar.fsv_meta"
        s31.extract_one(src_img, "system/framework/services.jar", jar0)
        s31.extract_one(src_img, "system/framework/services.jar.fsv_meta", meta0)
        orig_jar = jar0.read_bytes()
        assert s31.build_meta(orig_jar) == meta0.read_bytes(), \
            "fs-verity oracle mismatch on base services.jar - aborting"
        print("oracle OK: regenerated meta == shipped meta for base services.jar")
        assert not jar_patched(jar0) or src_img == BACKUP_IMG, \
            "base image already patched but no pre92 backup - aborting"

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
            print(f"backed up stage31 system image: {BACKUP_IMG}")
        shutil.copyfile(tmp_img, BASE_IMG)
    print(f"patched system: {BASE_IMG} ({BASE_IMG.stat().st_size:,} B)")


def check() -> None:
    s31 = load_stage31()
    with tempfile.TemporaryDirectory(dir=str(TMP)) as td_s:
        td = Path(td_s)
        s31.extract_one(BASE_IMG, "system/framework/services.jar", td / "s.jar")
        s31.extract_one(BASE_IMG, "system/framework/services.jar.fsv_meta", td / "s.meta")
        assert jar_patched(td / "s.jar"), "enforcePermission patch missing"
        jar_bytes = (td / "s.jar").read_bytes()
        root, _tree = s31.merkle_tree(jar_bytes)
        meta = (td / "s.meta").read_bytes()
        assert meta[20:52] == root, "meta root mismatch"
        assert struct.unpack_from("<Q", meta, 12)[0] == len(jar_bytes)
    print("check OK: enforcePermission patched, meta root+size match")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage92_contextualsearch ==")
    if args.check:
        check()
        return
    build()
    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["92_contextualsearch"] = (
        "done (services.jar classes2 ContextualSearchManagerService."
        "enforcePermission -> return-void; dex SHA1/Adler refreshed; "
        "fs-verity meta regenerated+oracle-verified; stale oat dropped; "
        "system.erofs repacked on stage31 image -> v2/50_patches/system.img)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
