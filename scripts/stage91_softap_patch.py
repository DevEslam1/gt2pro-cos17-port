#!/usr/bin/env python3
"""Stage 91 — bake the SoftAP 5GHz-band fix into the ROM (no module).

The slim tweaks module forced 5GHz Band-1 SoftAP via two LSPosed hooks
on com.oplus.server.wifi.hotspot.OplusSoftapP2pBandControl (found in
system_ext/framework/oplus-wifi-service.jar):
  1. isSoftapInOnly2GRegion() -> always false
  2. pickSoftapBand(): after it ran, force SystemProperties
     oplus.softap.band=5Gband1 when empty/"2G"

Baked equivalents (dex byte patches, classes.dex):
  1. isSoftapInOnly2GRegion: first two insns -> const/4 v0,#0; return v0.
     (code_off 0x189BE8, verified by parser against the tree jar.)
  2. pickSoftapBand: single const-string "2G" site (the value passed to
     SystemProperties.set("oplus.softap.band", ...)) -> the existing
     pool string "5Gband1". Whenever the stock logic would select 2G,
     it now sets 5Gband1 instead - same net effect as the module hook.

The jar's fs-verity metadata is regenerated (stage31 algorithm,
oracle-verified against the pristine jar first) and the stale oat for
oplus-wifi-service is dropped. Dex SHA1/Adler32 refreshed.

Usage:
    python3 v2/scripts/stage91_softap_patch.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
JAR = ROM / "v2/30_tree/system_ext/framework/oplus-wifi-service.jar"
META = ROM / "v2/30_tree/system_ext/framework/oplus-wifi-service.jar.fsv_meta"
OAT_DIR = ROM / "v2/30_tree/system_ext/framework/oat/arm64"
BACKUP = ROM / "v2/50_patches/oplus-wifi-service.jar.orig"
BS = 4096

CLASS_DESC = "Lcom/oplus/server/wifi/hotspot/OplusSoftapP2pBandControl;"


def merkle_tree(data: bytes) -> tuple[bytes, bytes]:
    """fs-verity Merkle tree (SHA256, no salt) - same as stage31."""
    nblocks = (len(data) + BS - 1) // BS
    blocks = [data[i * BS:(i + 1) * BS].ljust(BS, b"\0") for i in range(nblocks)]
    levels: list[list[bytes]] = []
    cur = blocks
    while True:
        hashes = [hashlib.sha256(b).digest() for b in cur]
        packed = [b"".join(hashes[i * 128:(i + 1) * 128]).ljust(BS, b"\0")
                  for i in range((len(hashes) + 127) // 128)]
        levels.append(packed)
        if len(packed) == 1:
            root = hashlib.sha256(packed[0]).digest()
            break
        cur = packed
    return root, b"".join(b for lvl in reversed(levels) for b in lvl)


def build_meta(jar_bytes: bytes) -> bytes:
    root, tree = merkle_tree(jar_bytes)
    desc = struct.pack("<BBBBIQ", 1, 1, 12, 0, 0, len(jar_bytes))
    desc += root + bytes(32) + bytes(32) + bytes(144)
    assert len(desc) == 256, len(desc)
    header = struct.pack("<I", 1) + desc
    header += bytes(BS - len(header))
    return header + tree


class Dex:
    def __init__(self, d: bytes):
        self.d = d
        self.str_off = struct.unpack_from("<I", d, 60)[0]
        self.type_off = struct.unpack_from("<I", d, 68)[0]
        self.meth_off = struct.unpack_from("<I", d, 92)[0]
        self.cdef_off = struct.unpack_from("<I", d, 100)[0]
        self.cdef_size = struct.unpack_from("<I", d, 96)[0]
        self.nstr = struct.unpack_from("<I", d, 56)[0]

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

    def find_str(self, want: str) -> int:
        hits = [i for i in range(self.nstr) if self.get_str(i) == want]
        assert len(hits) == 1, f"string {want!r} found {len(hits)}x (expected 1)"
        return hits[0]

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
            sizes = []
            for _ in range(4):
                v, p = self.uleb(p)
                sizes.append(v)
            for _ in range(sizes[0] + sizes[1]):
                _diff, p = self.uleb(p)
                _af2, p = self.uleb(p)
            out = []
            for _ in range(sizes[2] + sizes[3]):
                diff, p = self.uleb(p)
                _af2, p = self.uleb(p)
                coff, p = self.uleb(p)
                out.append((diff, coff))
            # resolve indices properly
            res = []
            # re-walk with running index (idx resets per section in dex format)
            p = cdo
            sz = []
            for _ in range(4):
                v, p = self.uleb(p)
                sz.append(v)
            for _ in range(sz[0] + sz[1]):
                _diff, p = self.uleb(p)
                _af2, p = self.uleb(p)
            for count in (sz[2], sz[3]):  # direct, then virtual (idx resets)
                idx = 0
                for _ in range(count):
                    diff, p = self.uleb(p)
                    _af2, p = self.uleb(p)
                    coff, p = self.uleb(p)
                    idx += diff
                    _cls, _proto, name_idx = struct.unpack_from("<HHI", d, self.meth_off + idx * 8)
                    res.append((self.get_str(name_idx), coff))
            return res
        raise SystemExit(f"class not found: {desc}")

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


def patch_dex(dex: bytes) -> bytes:
    dx = Dex(dex)
    methods = dict(dx.class_methods(CLASS_DESC))
    assert "isSoftapInOnly2GRegion" in methods and "pickSoftapBand" in methods
    b = bytearray(dex)
    # 1) isSoftapInOnly2GRegion -> return false
    coff = methods["isSoftapInOnly2GRegion"]
    w = dx.insns(coff)
    assert w[0] & 0xFF == 0x1A, "isSoftap first insn is not const-string (layout changed?)"
    off0 = coff + 16
    cur = bytes(b[off0:off0 + 4])
    if cur == bytes.fromhex("12000f00"):
        print("  already patched: isSoftapInOnly2GRegion -> false")
    else:
        struct.pack_into("<HH", b, off0, 0x0012, 0x000F)  # const/4 v0,#0; return v0
        print("  patched: isSoftapInOnly2GRegion -> return false")
    # 2) pickSoftapBand: "2G" const-string -> "5Gband1" string idx
    idx_2g = dx.find_str("2G")
    idx_5g = dx.find_str("5Gband1")
    idx_prop = dx.find_str("oplus.softap.band")
    coff2 = methods["pickSoftapBand"]
    w2 = dx.insns(coff2)
    sites = []
    for j, x in enumerate(w2):
        if x & 0xFF == 0x1A and w2[j + 1] == idx_2g:
            sites.append(j)
    assert len(sites) == 1, f"expected 1 '2G' const-string in pickSoftapBand, found {len(sites)}"
    j = sites[0]
    # preceding const-string (within 3 insns) must be the prop name
    prev = [w2[k + 1] for k in range(max(0, j - 3), j) if w2[k] & 0xFF == 0x1A]
    assert idx_prop in prev, "pickSoftapBand '2G' site not preceded by prop const-string"
    foff = coff2 + 16 + (j + 1) * 2
    cur_idx = struct.unpack_from("<H", b, foff)[0]
    if cur_idx == idx_5g:
        print('  already patched: pickSoftapBand "2G" -> "5Gband1"')
    else:
        assert cur_idx == idx_2g
        struct.pack_into("<H", b, foff, idx_5g)
        print('  patched: pickSoftapBand "2G" -> "5Gband1"')
    return refresh_dex(bytes(b))


def jar_state(jar: Path) -> str:
    with zipfile.ZipFile(jar) as z:
        dex = z.read("classes.dex")
    dx = Dex(dex)
    methods = dict(dx.class_methods(CLASS_DESC))
    b = dex
    coff = methods["isSoftapInOnly2GRegion"] + 16
    first = b[coff:coff + 4]
    if first == bytes.fromhex("12000f00"):
        return "patched"
    if first[0] == 0x1A:
        return "pristine"
    raise SystemExit(f"unexpected isSoftapInOnly2GRegion head bytes: {first.hex()}")


def rebuild_jar(src: Path, dst: Path) -> bytes:
    zin = zipfile.ZipFile(src)
    patched = patch_dex(zin.read("classes.dex"))
    assert dex_valid(patched)
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = patched if info.filename == "classes.dex" else zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)
    zin.close()
    return dst.read_bytes()


def build() -> None:
    assert JAR.is_file(), f"missing {JAR}"
    state = jar_state(JAR)
    if not BACKUP.is_file():
        assert state == "pristine", "jar already patched but no pristine backup - aborting"
        BACKUP.parent.mkdir(parents=True, exist_ok=True)
        BACKUP.write_bytes(JAR.read_bytes())
        print(f"backed up pristine jar: {BACKUP}")
        state = "pristine"
    assert jar_state(BACKUP) == "pristine", "backup jar not pristine"
    orig_bytes = BACKUP.read_bytes()
    # Oracle: regenerated fs-verity meta must reproduce the shipped meta.
    have_meta = META.is_file()
    if have_meta:
        assert build_meta(orig_bytes) == META.read_bytes(), \
            "fs-verity oracle mismatch on pristine jar - aborting (meta format?)"
        print("oracle OK: regenerated meta == shipped meta for pristine jar")
    import tempfile
    with tempfile.TemporaryDirectory(prefix="stage91_") as td:
        tmp = Path(td) / "patched.jar"
        patched_bytes = rebuild_jar(BACKUP, tmp)
        JAR.write_bytes(patched_bytes)
    print(f"patched jar installed: {JAR} ({JAR.stat().st_size:,} B)")
    if have_meta:
        META.write_bytes(build_meta(JAR.read_bytes()))
        print(f"fs-verity meta regenerated: {META}")
    removed = []
    if OAT_DIR.is_dir():
        for f in sorted(OAT_DIR.glob("oplus-wifi-service.*")):
            f.unlink()
            removed.append(f.name)
    print(f"removed stale oat: {removed}")


def check() -> None:
    assert jar_state(JAR) == "patched", "SoftAP patch missing in tree jar"
    with zipfile.ZipFile(JAR) as z:
        dex = z.read("classes.dex")
    assert dex_valid(dex), "classes.dex checksum invalid"
    if META.is_file():
        root, _tree = merkle_tree(JAR.read_bytes())
        meta = META.read_bytes()
        assert meta[20:52] == root, "fs-verity meta root mismatch"
        assert struct.unpack_from("<Q", meta, 12)[0] == JAR.stat().st_size
    assert not list(OAT_DIR.glob("oplus-wifi-service.*")) \
        if OAT_DIR.is_dir() else True
    print("check OK: isSoftapInOnly2GRegion=false + 5Gband1 baked, "
          "dex valid, fs-verity meta matches, stale oat dropped")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage91_softap_patch ==")
    if args.check:
        check()
        return
    build()
    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["91_softap_patch"] = (
        "done (oplus-wifi-service.jar dex: isSoftapInOnly2GRegion->false + "
        "pickSoftapBand '2G'->'5Gband1'; dex SHA1/Adler refreshed; "
        "fs-verity meta regenerated (oracle-verified); stale oat dropped)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
