#!/usr/bin/env python3
"""Patch ColorOS SystemAppUpdateService.apk (com.oplus.sau) for unlocked/unverified ROM ports.

Adapted from Stefan-Atanasov/pipa-cos17-port (maintainer/sau/patch_sau.py + bump_version.py):
  1. SAUAppService.onStartCommand: skips the dm-verity exit gate ("verity is disable, only exit")
     for APK app updates only (opex system-partition patches remain safely blocked).
  2. Helper K(): returns android.os.Build.MODEL instead of SystemProperties.get("ro.product.name").
  3. AndroidManifest.xml: bumps android:versionCode into 17999xxx so SAU does not overwrite the
     patched system APK with an unpatched update in /data/app.
  4. Preserves OPPO's original APK Signing Block 42 (via in-place patch or repack_keep_sigblock.py)
     and deletes any stale sibling oat/ directory.

Usage:
    python3 patch_sau.py <SystemAppUpdateService.apk> [out.apk]
"""
from __future__ import annotations

import hashlib
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path
from typing import Callable

VERSION_CODE_ATTR = 0x0101021B  # android:versionCode


def _uleb(b: bytearray, o: int) -> tuple[int, int]:
    r = s = 0
    while True:
        x = b[o]
        o += 1
        r |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return r, o


class Dex:
    def __init__(self, data: bytes) -> None:
        self.b = bytearray(data)
        assert self.b[:4] == b"dex\n", "not a dex file"
        h = struct.unpack_from("<20I", self.b, 0x38)
        (
            self.str_n, self.str_o,
            self.typ_n, self.typ_o,
            self.pro_n, self.pro_o,
            self.fld_n, self.fld_o,
            self.met_n, self.met_o,
            self.cls_n, self.cls_o,
        ) = h[0:12]

    def string(self, i: int) -> str:
        off = struct.unpack_from("<I", self.b, self.str_o + 4 * i)[0]
        _, o = _uleb(self.b, off)
        e = self.b.index(0, o)
        return bytes(self.b[o:e]).decode("utf-8", "replace")

    def type(self, i: int) -> str:
        return self.string(struct.unpack_from("<I", self.b, self.typ_o + 4 * i)[0])

    def proto(self, i: int) -> str:
        _, ret, poff = struct.unpack_from("<3I", self.b, self.pro_o + 12 * i)
        params: list[str] = []
        if poff:
            n = struct.unpack_from("<I", self.b, poff)[0]
            params = [self.type(struct.unpack_from("<H", self.b, poff + 4 + 2 * k)[0]) for k in range(n)]
        return "(" + "".join(params) + ")" + self.type(ret)

    def find_string(self, s: str) -> int:
        for i in range(self.str_n):
            if self.string(i) == s:
                return i
        raise ValueError(f"string not in dex: {s}")

    def find_method(self, cls: str, name: str, sig: str) -> int:
        for i in range(self.met_n):
            c, p, n = struct.unpack_from("<HHI", self.b, self.met_o + 8 * i)
            if self.type(c) == cls and self.string(n) == name and self.proto(p) == sig:
                return i
        raise ValueError(f"method not in dex: {cls}->{name}{sig}")

    def find_field(self, cls: str, name: str) -> int:
        for i in range(self.fld_n):
            c, _, n = struct.unpack_from("<HHI", self.b, self.fld_o + 8 * i)
            if self.type(c) == cls and self.string(n) == name:
                return i
        raise ValueError(f"field not in dex: {cls}->{name}")

    def code_off(self, cls: str, name: str, sig: str) -> int:
        mid = self.find_method(cls, name, sig)
        for i in range(self.cls_n):
            cidx, _, _, _, _, _, cdata, _ = struct.unpack_from("<8I", self.b, self.cls_o + 32 * i)
            if self.type(cidx) != cls or cdata == 0:
                continue
            o = cdata
            sf, o = _uleb(self.b, o)
            inf, o = _uleb(self.b, o)
            dm, o = _uleb(self.b, o)
            vm, o = _uleb(self.b, o)
            for _ in range(sf + inf):
                _, o = _uleb(self.b, o)
                _, o = _uleb(self.b, o)
            for count in (dm, vm):
                m = 0
                for _ in range(count):
                    d, o = _uleb(self.b, o)
                    m += d
                    _, o = _uleb(self.b, o)
                    co, o = _uleb(self.b, o)
                    if m == mid:
                        return co
        raise ValueError(f"code not found: {cls}->{name}{sig}")

    def fix_header(self) -> None:
        self.b[12:32] = hashlib.sha1(self.b[32:]).digest()
        struct.pack_into("<I", self.b, 8, zlib.adler32(bytes(self.b[12:])) & 0xFFFFFFFF)


def _code(d: Dex, cls: str, name: str, sig: str) -> tuple[int, int]:
    co = d.code_off(cls, name, sig)
    insns = struct.unpack_from("<I", d.b, co + 12)[0]
    return co + 16, insns


def patch_dex(data: bytes) -> tuple[bytes, str]:
    d = Dex(data)
    # a) Skip dm-verity exit in SAUAppService.onStartCommand
    start, n = _code(
        d,
        "Lcom/oplusos/sau/service/SAUAppService;",
        "onStartCommand",
        "(Landroid/content/Intent;II)I",
    )
    c = bytes(d.b[start:start + 2 * n])
    s_tag = d.find_string("SAUAppService")
    s_msg = d.find_string("verity is disable, only exit")
    tail = b"\x00\x00\x0a\x02\x1a\x0a" + struct.pack("<H", s_tag) + b"\x38\x02"
    hits = [
        i for i in range(0, len(c) - 4 - len(tail), 2)
        if c[i:i + 2] == b"\x71\x00" and c[i + 4:i + 4 + len(tail)] == tail
    ]
    assert len(hits) == 1, f"verity gate pattern found {len(hits)} times"
    e0 = struct.unpack_from("<H", c, hits[0] + 2)[0]
    hc, hp, hn = struct.unpack_from("<HHI", d.b, d.met_o + 8 * e0)
    helper = d.type(hc)
    assert d.proto(hp) == "()Z", f"verity gate call is not ()Z: {d.string(hn)}{d.proto(hp)}"
    i = hits[0] + 4 + len(tail) - 2
    off = struct.unpack_from("<h", c, i + 2)[0]
    assert c[i + 4:i + 6] == b"\x1a\x00" and struct.unpack_from("<H", c, i + 6)[0] == s_msg, (
        "verity exit message does not follow if-eqz"
    )
    assert off > 0, "if-eqz target is not forward"
    d.b[start + i:start + i + 2] = b"\x29\x00"  # goto/16 +off

    # b) Helper ro.product.name getter (K() on C.07/C.09, L() on 17.0.30): return Build.MODEL
    s_name = d.find_string("ro.product.name")
    get_mid = d.find_method(
        "Landroid/os/SystemProperties;",
        "get",
        "(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;",
    )
    k_hits: list[tuple[str, int]] = []
    for mi in range(d.met_n):
        mc, mp, mn = struct.unpack_from("<HHI", d.b, d.met_o + 8 * mi)
        if d.type(mc) != helper or d.proto(mp) != "()Ljava/lang/String;":
            continue
        mname = d.string(mn)
        try:
            st, insns_n = _code(d, helper, mname, "()Ljava/lang/String;")
        except ValueError:
            continue
        if insns_n != 9:
            continue
        kc = bytes(d.b[st:st + 18])
        if (
            kc[0:4] == b"\x1a\x00" + struct.pack("<H", s_name)
            and kc[4:6] == b"\x1a\x01"
            and kc[8:10] == b"\x71\x20"
            and struct.unpack_from("<H", kc, 10)[0] == get_mid
            and kc[14:18] == b"\x0c\x00\x11\x00"
        ):
            k_hits.append((mname, st))
    assert len(k_hits) == 1, f"expected 1 ro.product.name getter in {helper}, found {len(k_hits)}"
    mname, k_start = k_hits[0]
    model_fid = d.find_field("Landroid/os/Build;", "MODEL")
    d.b[k_start:k_start + 18] = b"\x62\x00" + struct.pack("<H", model_fid) + b"\x11\x00" + b"\x00\x00" * 6
    d.fix_header()
    return bytes(d.b), f"{helper}->{mname}()"


def version_code_offset(man: bytes) -> int:
    assert struct.unpack_from("<HH", man, 0) == (0x0003, 8), "AndroidManifest.xml is not binary XML"
    p, end, strings, resmap = 8, len(man), None, []
    while p < end:
        typ, hsz, size = struct.unpack_from("<HHI", man, p)
        if typ == 0x0001:
            n, _, flags, sstart = struct.unpack_from("<IIII", man, p + 8)
            offs = struct.unpack_from(f"<{n}I", man, p + hsz)
            base = p + sstart

            def _get(idx: int, offs=offs, base=base, utf8=bool(flags & 0x100)) -> str:
                q = base + offs[idx]
                if utf8:
                    q += 2 if man[q] & 0x80 else 1
                    ln = man[q] & 0x7F if not (man[q] & 0x80) else ((man[q] & 0x7F) << 8) | man[q + 1]
                    q += 2 if man[q] & 0x80 else 1
                    return man[q:q + ln].decode("utf-8", "replace")
                (ln,) = struct.unpack_from("<H", man, q)
                return man[q + 2:q + 2 + 2 * ln].decode("utf-16-le", "replace")

            strings = _get
        elif typ == 0x0180:
            resmap = list(struct.unpack_from(f"<{(size - hsz) // 4}I", man, p + hsz))
        elif typ == 0x0102:
            (name,) = struct.unpack_from("<I", man, p + 20)
            astart, asize, acount = struct.unpack_from("<HHH", man, p + 24)
            if strings and strings(name) == "manifest":
                for k in range(acount):
                    a = p + 16 + astart + k * asize
                    (an,) = struct.unpack_from("<I", man, a + 4)
                    if an < len(resmap) and resmap[an] == VERSION_CODE_ATTR:
                        return a + 12
                raise ValueError("no android:versionCode on <manifest>")
        p += size
    raise ValueError("no <manifest> element")


def _bump_manifest_bytes(man: bytes) -> tuple[bytes, int, int]:
    at = version_code_offset(man)
    assert man[at:at + 4] == b"\x08\x00\x00\x10", "android:versionCode is not TYPE_INT_DEC"
    old_vc = struct.unpack_from("<I", man, at + 4)[0]
    if old_vc >= 17999000:
        return man, old_vc, old_vc
    new_vc = 17999000 + (old_vc % 1000)
    return man[:at + 4] + struct.pack("<I", new_vc) + man[at + 8:], old_vc, new_vc


def _try_deflate_best(data: bytes) -> bytes:
    if shutil.which("libdeflate-gzip"):
        g = subprocess.run(["libdeflate-gzip", "-12", "-n", "-c"], input=data, capture_output=True, check=True).stdout
        raw = g[10:-8]
        assert zlib.decompress(raw, -15) == data
        return raw
    co = zlib.compressobj(level=9, wbits=-15)
    raw = co.compress(data) + co.flush()
    assert zlib.decompress(raw, -15) == data
    return raw


def _patch_apk_file(src: Path, dst: Path) -> tuple[str, int, int]:
    with zipfile.ZipFile(src, "r") as zin:
        dex_info = zin.getinfo("classes.dex")
        man_info = zin.getinfo("AndroidManifest.xml")
        old_dex = zin.read("classes.dex")
        old_man = zin.read("AndroidManifest.xml")

    new_dex, helper = patch_dex(old_dex)
    new_man, old_vc, new_vc = _bump_manifest_bytes(old_man)

    # Fast path: in-place rewrite when classes.dex is stored and manifest deflate fits with padding
    if dex_info.compress_type == zipfile.ZIP_STORED and len(new_dex) == len(old_dex):
        can_inplace_man = (new_man == old_man)
        comp_man = b""
        if not can_inplace_man and man_info.compress_type == zipfile.ZIP_DEFLATED:
            comp_man = _try_deflate_best(new_man)
            d = man_info.compress_size - len(comp_man)
            can_inplace_man = (d == 0 or d >= 4)
        if can_inplace_man:
            b = bytearray(src.read_bytes())
            # Update classes.dex in place
            lh_d = dex_info.header_offset
            fn_d, ex_d = struct.unpack_from("<HH", b, lh_d + 26)
            off_d = lh_d + 30 + fn_d + ex_d
            b[off_d:off_d + len(new_dex)] = new_dex
            crc_d = zlib.crc32(new_dex) & 0xFFFFFFFF
            struct.pack_into("<I", b, lh_d + 14, crc_d)

            crc_m = None
            if new_man != old_man:
                lh_m = man_info.header_offset
                fn_m, ex_m = struct.unpack_from("<HH", b, lh_m + 26)
                off_m = lh_m + 30 + fn_m + ex_m
                d = man_info.compress_size - len(comp_man)
                if ex_m + d <= 0xFFFF:
                    pad = struct.pack("<HH", 0xD935, d - 4) + bytes(d - 4) if d >= 4 else b""
                    entry = bytes(b[lh_m + 30:lh_m + 30 + fn_m + ex_m]) + pad + comp_man
                    assert len(entry) == fn_m + ex_m + man_info.compress_size
                    b[lh_m + 30:off_m + man_info.compress_size] = entry
                    crc_m = zlib.crc32(new_man) & 0xFFFFFFFF
                    struct.pack_into("<I", b, lh_m + 14, crc_m)
                    struct.pack_into("<I", b, lh_m + 18, len(comp_man))
                    struct.pack_into("<H", b, lh_m + 28, ex_m + d)
                    flags_m = struct.unpack_from("<H", b, lh_m + 6)[0]
                    if flags_m & 8:
                        dd = off_m + man_info.compress_size
                        q = dd + 4 if b[dd:dd + 4] == b"PK\x07\x08" else dd
                        if struct.unpack_from("<I", b, q + 4)[0] == man_info.compress_size:
                            struct.pack_into("<II", b, q, crc_m, len(comp_man))
                else:
                    crc_m = None
                    can_inplace_man = False

            if can_inplace_man:
                cd_eocd = b.rfind(b"PK\x05\x06")
                p = struct.unpack_from("<I", b, cd_eocd + 16)[0]
                while b[p:p + 4] == b"PK\x01\x02":
                    nl, xl, cl = struct.unpack_from("<HHH", b, p + 28)
                    name = bytes(b[p + 46:p + 46 + nl])
                    if name == b"classes.dex":
                        struct.pack_into("<I", b, p + 16, crc_d)
                    elif crc_m is not None and name == b"AndroidManifest.xml":
                        struct.pack_into("<I", b, p + 16, crc_m)
                        struct.pack_into("<I", b, p + 20, len(comp_man))
                    p += 46 + nl + xl + cl
                dst.write_bytes(b)
                return helper, old_vc, new_vc

    # General fallback: repack_keep_sigblock preserves OPPO's APK Signing Block 42 for any compression/size
    import importlib.util
    rks_path = Path(__file__).resolve().parent / "repack_keep_sigblock.py"
    spec = importlib.util.spec_from_file_location("repack_keep_sigblock", rks_path)
    assert spec and spec.loader
    rks = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rks)

    with tempfile.TemporaryDirectory(prefix="sau_repack_") as td:
        td_p = Path(td)
        dex_f = td_p / "classes.dex"
        man_f = td_p / "AndroidManifest.xml"
        dex_f.write_bytes(new_dex)
        repl = {"classes.dex": str(dex_f)}
        if new_man != old_man:
            man_f.write_bytes(new_man)
            repl["AndroidManifest.xml"] = str(man_f)
        out_f = td_p / "out.apk"
        rks.main(str(src), str(out_f), repl)
        shutil.copy2(out_f, dst)
    return helper, old_vc, new_vc


def patch_sau_apk(apk_path: Path, log_fn: Callable[[str, str], None] | None = None) -> bool:
    """Patch SystemAppUpdateService.apk in-place and drop stale sibling oat/. Never throws on layout drift."""
    def _log(lvl: str, msg: str) -> None:
        if log_fn:
            log_fn(lvl, msg)
        else:
            print(msg)

    if not apk_path.is_file():
        _log("warn", f"  [SAU] Missing {apk_path}; skipped")
        return False

    try:
        with tempfile.TemporaryDirectory(prefix="sau_patch_") as td:
            out_apk = Path(td) / apk_path.name
            helper, old_vc, new_vc = _patch_apk_file(apk_path, out_apk)
            shutil.copy2(out_apk, apk_path)
            apk_path.chmod(0o644)
        oat_dir = apk_path.parent / "oat"
        if oat_dir.is_dir():
            shutil.rmtree(oat_dir)
        _log(
            "info",
            f"  [SAU] Patched {apk_path.name} (verity gate bypassed, K()->Build.MODEL via {helper}, "
            f"versionCode {old_vc}->{new_vc}, OPPO sig kept)",
        )
        return True
    except Exception as exc:
        _log("warn", f"  [SAU] Bytecode/manifest layout changed; skipped patch ({exc})")
        return False


def main() -> None:
    if len(sys.argv) < 2 or len(sys.argv) > 3:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) == 3 else src
    if dst == src:
        with tempfile.TemporaryDirectory(prefix="sau_cli_") as td:
            tmp = Path(td) / src.name
            helper, old_vc, new_vc = _patch_apk_file(src, tmp)
            shutil.copy2(tmp, dst)
        oat_dir = dst.parent / "oat"
        if oat_dir.is_dir():
            shutil.rmtree(oat_dir)
    else:
        helper, old_vc, new_vc = _patch_apk_file(src, dst)
    print(f"SAU patched OK: {dst} (helper={helper}, versionCode {old_vc}->{new_vc})")


if __name__ == "__main__":
    main()
