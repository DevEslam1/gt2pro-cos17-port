#!/usr/bin/env python3
"""Unified system-app DEX patcher for GT 2 Pro ColorOS 17 port.

Ports verified in-place DEX patches from Stefan-Atanasov/pipa-cos17-port without external
dependencies (no androguard/baksmali) and always preserves OPPO's APK Signing Block 42:
  1. patch_contacts_preinflate   : Fixes Contacts.apk background StackOverflowError (BUGS 288)
  2. patch_oshare_tee            : Bypasses OShare BLE TEE exception when GukManager absent
  3. patch_cts_navhandle_600ms   : Sets Circle to Search nav-handle long press 800ms -> 600ms
  4. patch_wallpapers_blur_entry : Shows Textured visual effects at any anim tier
  5. patch_launcher_corner_rot   : Fixes RoundCornerLoader.a() stadium corners if pattern matches
  6. patch_themestore_region     : Skips account/SIM country in Theme Store ("No Data" fix)

Usage:
    python3 patch_system_apps.py --self-test <tree_dir>
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import struct
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path
from typing import Callable

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from patch_sau import Dex, _uleb, version_code_offset  # noqa: E402


def _sleb(b: bytearray, o: int) -> tuple[int, int]:
    r = s = 0
    while True:
        x = b[o]
        o += 1
        r |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            if x & 0x40:
                r -= 1 << s
            return r, o


def _log_msg(log_fn: Callable[[str, str], None] | None, level: str, msg: str) -> None:
    if log_fn:
        log_fn(level, msg)
    else:
        print(msg)


def _rewrite_apk_entries(
    apk_path: Path,
    replacements: dict[str, bytes],
) -> None:
    """Update APK entries in-place when stored/same-size, else repack keeping OPPO Sig Block 42."""
    with zipfile.ZipFile(apk_path, "r") as zf:
        infos = {name: zf.getinfo(name) for name in replacements}
        can_inplace = all(
            infos[name].compress_type == zipfile.ZIP_STORED and len(data) == infos[name].file_size
            for name, data in replacements.items()
        )

    if can_inplace:
        b = bytearray(apk_path.read_bytes())
        crcs: dict[bytes, int] = {}
        for name, data in replacements.items():
            info = infos[name]
            lh = info.header_offset
            assert b[lh:lh + 4] == b"PK\x03\x04", f"bad local header for {name}"
            fn_len, ex_len = struct.unpack_from("<HH", b, lh + 26)
            off = lh + 30 + fn_len + ex_len
            b[off:off + len(data)] = data
            crc = zlib.crc32(data) & 0xFFFFFFFF
            struct.pack_into("<I", b, lh + 14, crc)
            crcs[name.encode("utf-8")] = crc
        eocd = b.rfind(b"PK\x05\x06")
        p = struct.unpack_from("<I", b, eocd + 16)[0]
        while b[p:p + 4] == b"PK\x01\x02":
            nl, xl, cl = struct.unpack_from("<HHH", b, p + 28)
            nm = bytes(b[p + 46:p + 46 + nl])
            if nm in crcs:
                struct.pack_into("<I", b, p + 16, crcs[nm])
            p += 46 + nl + xl + cl
        with tempfile.NamedTemporaryFile(dir=str(apk_path.parent), delete=False) as tf:
            tmp_p = Path(tf.name)
        try:
            tmp_p.write_bytes(b)
            with zipfile.ZipFile(tmp_p, "r") as zcheck:
                bad = zcheck.testzip()
                assert bad is None, f"corrupt entry after patch: {bad}"
            tmp_p.chmod(0o644)
            shutil.move(str(tmp_p), str(apk_path))
        finally:
            if tmp_p.exists():
                tmp_p.unlink()
    else:
        spec = importlib.util.spec_from_file_location(
            "repack_keep_sigblock", TOOLS_DIR / "repack_keep_sigblock.py"
        )
        assert spec and spec.loader
        rks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rks)
        with tempfile.TemporaryDirectory(prefix="sysapp_repack_") as td:
            td_p = Path(td)
            repl_paths: dict[str, str] = {}
            for idx, (name, data) in enumerate(replacements.items()):
                fp = td_p / f"entry_{idx}_{Path(name).name}"
                fp.write_bytes(data)
                repl_paths[name] = str(fp)
            out_apk = td_p / apk_path.name
            rks.main(str(apk_path), str(out_apk), repl_paths)
            shutil.copy2(out_apk, apk_path)
            apk_path.chmod(0o644)

    oat_dir = apk_path.parent / "oat"
    if oat_dir.is_dir():
        shutil.rmtree(oat_dir)


# ---------------------------------------------------------------------------
# 1. Contacts.apk: NightModeUtils/preInflate StackOverflowError fix (BUGS 288)
# ---------------------------------------------------------------------------

def patch_contacts_preinflate(
    apk_path: Path,
    log_fn: Callable[[str, str], None] | None = None,
) -> bool:
    if not apk_path.is_file():
        return False
    sig = "(Landroid/content/Context;ILjava/lang/String;F)F"
    old_bytes = bytes.fromhex("15 01 80 bf")  # const/high16 v1, -1.0f
    new_bytes = bytes.fromhex("01 71 00 00")  # move v1, v7 ; nop
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            dex_names = [i.filename for i in zf.infolist() if i.filename.endswith(".dex")]
            for dname in dex_names:
                raw = zf.read(dname)
                if b"DarkMode_BackgroundMaxL_System" not in raw:
                    continue
                d = Dex(raw)
                hits: list[tuple[str, str, int]] = []
                already = False
                for i in range(d.met_n):
                    c, pr, n = struct.unpack_from("<HHI", d.b, d.met_o + 8 * i)
                    if d.proto(pr) != sig:
                        continue
                    cls, mname = d.type(c), d.string(n)
                    try:
                        co = d.code_off(cls, mname, sig)
                    except ValueError:
                        continue
                    regs, ins = struct.unpack_from("<HH", d.b, co)
                    if (regs, ins) != (8, 5):
                        continue
                    off = co + 16 + 10
                    chunk = bytes(d.b[off:off + 4])
                    if chunk == old_bytes and d.b[off + 4] == 0x59:
                        hits.append((cls, mname, off))
                    elif chunk == new_bytes and d.b[off + 4] == 0x59:
                        already = True
                if already and not hits:
                    _log_msg(log_fn, "info", f"  [PATCH] {apk_path.name}: Contacts preInflate already patched")
                    return True
                if len(hits) == 1:
                    cls, mname, off = hits[0]
                    d.b[off:off + 4] = new_bytes
                    d.fix_header()
                    _rewrite_apk_entries(apk_path, {dname: bytes(d.b)})
                    _log_msg(
                        log_fn,
                        "info",
                        f"  [PATCH] {apk_path.name}: fixed Contacts preInflate ({cls}->{mname} in {dname})",
                    )
                    return True
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: preInflate pattern not found; skipped")
        return False
    except Exception as exc:
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: Contacts preInflate skipped ({exc})")
        return False


# ---------------------------------------------------------------------------
# 2. OShare.apk: bypass TEE GukManager TAInterfaceException in catch handler
# ---------------------------------------------------------------------------

def patch_oshare_tee(
    apk_path: Path,
    log_fn: Callable[[str, str], None] | None = None,
) -> bool:
    if not apk_path.is_file():
        return False
    pkg_prefix = "Lcom/oplus/oshare/utils/"
    sig = "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)Z"
    tag = "EncryptOrDecryptUtil"
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            for info in zf.infolist():
                if not info.filename.endswith(".dex"):
                    continue
                raw = zf.read(info.filename)
                if tag.encode("ascii") not in raw:
                    continue
                d = Dex(raw)
                try:
                    s_tag = d.find_string(tag)
                except ValueError:
                    continue
                hits: list[tuple[str, int]] = []
                for i in range(d.met_n):
                    c, pr, n = struct.unpack_from("<HHI", d.b, d.met_o + 8 * i)
                    cls = d.type(c)
                    if not cls.startswith(pkg_prefix) or d.string(n) != "y" or d.proto(pr) != sig:
                        continue
                    try:
                        co = d.code_off(cls, "y", sig)
                    except ValueError:
                        continue
                    insns = struct.unpack_from("<I", d.b, co + 12)[0]
                    code = bytes(d.b[co + 16:co + 16 + 2 * insns])
                    if any(
                        code[k] == 0x1A and struct.unpack_from("<H", code, k + 2)[0] == s_tag
                        for k in range(0, len(code) - 3, 2)
                    ):
                        hits.append((cls, co))
                if not hits:
                    continue
                assert len(hits) == 1, f"multiple y() hits: {hits}"
                cls, co = hits[0]
                regs, ins_n, _, tries, _, insns = struct.unpack_from("<4HII", d.b, co)
                assert ins_n == 4 and tries == 1, (regs, ins_n, tries)
                start = co + 16
                code = bytes(d.b[start:start + 2 * insns])
                assert code[-2] == 0x0F, "y() does not end with return"
                reg_r = code[-1]
                assert reg_r < 16 and bytes([0x12, reg_r]) in [code[k:k + 2] for k in range(0, 12, 2)]
                t = start + 2 * insns + (2 if insns % 2 else 0)
                _, _, h_off = struct.unpack_from("<IHH", d.b, t)
                hl = t + 8
                _, o = _uleb(d.b, hl)
                o = hl + h_off
                csize, o = _sleb(d.b, o)
                assert csize == 1, f"catch handler size {csize}"
                _, o = _uleb(d.b, o)
                addr, _ = _uleb(d.b, o)
                a = 2 * addr
                want = bytes([0x12, 0x10 | reg_r])
                if bytes(code[a:a + 2]) == want:
                    _log_msg(log_fn, "info", f"  [PATCH] {apk_path.name}: OShare TEE catch already patched")
                    return True
                assert code[a] == 0x0D, f"catch does not start with move-exception ({code[a:a + 2].hex()})"
                d.b[start + a:start + a + 2] = want
                d.fix_header()
                _rewrite_apk_entries(apk_path, {info.filename: bytes(d.b)})
                _log_msg(
                    log_fn,
                    "info",
                    f"  [PATCH] {apk_path.name}: OShare TEE catch patched ({cls}->y in {info.filename}, v{reg_r}=1)",
                )
                return True
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: OShare y() pattern not found; skipped")
        return False
    except Exception as exc:
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: OShare patch skipped ({exc})")
        return False


# ---------------------------------------------------------------------------
# 3. SystemUI.apk & OplusLauncher.apk: Circle to Search 800ms -> 600ms
# ---------------------------------------------------------------------------

def patch_cts_navhandle_600ms(
    apk_path: Path,
    ms: int = 600,
    log_fn: Callable[[str, str], None] | None = None,
) -> bool:
    if not apk_path.is_file():
        return False
    assert 300 <= ms < 800
    mark = "NavigationGestureDetector#init"
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            for info in zf.infolist():
                if not info.filename.endswith(".dex"):
                    continue
                raw = zf.read(info.filename)
                if mark.encode("ascii") not in raw:
                    continue
                d = Dex(raw)
                try:
                    s_mark = d.find_string(mark)
                except ValueError:
                    continue
                hits: list[tuple[str, int, int]] = []
                already = False
                for ci in range(d.cls_n):
                    cidx, _, _, _, _, _, cdata, _ = struct.unpack_from("<8I", d.b, d.cls_o + 32 * ci)
                    if cdata == 0:
                        continue
                    o = cdata
                    sf, o = _uleb(d.b, o)
                    inf, o = _uleb(d.b, o)
                    dm, o = _uleb(d.b, o)
                    vm, o = _uleb(d.b, o)
                    for _ in range(sf + inf):
                        _, o = _uleb(d.b, o)
                        _, o = _uleb(d.b, o)
                    for count in (dm, vm):
                        m = 0
                        for _ in range(count):
                            delta, o = _uleb(d.b, o)
                            m += delta
                            _, o = _uleb(d.b, o)
                            co, o = _uleb(d.b, o)
                            if co == 0:
                                continue
                            _, _, mn = struct.unpack_from("<HHI", d.b, d.met_o + 8 * m)
                            if d.string(mn) != "<init>":
                                continue
                            insns = struct.unpack_from("<I", d.b, co + 12)[0]
                            cb = d.b[co + 16:co + 16 + 2 * insns]
                            has_mark = False
                            for k in range(0, len(cb) - 3, 2):
                                if cb[k] == 0x1A and struct.unpack_from("<H", cb, k + 2)[0] == s_mark:
                                    has_mark = True
                                    break
                                if cb[k] == 0x1B and k + 6 <= len(cb) and struct.unpack_from("<I", cb, k + 2)[0] == s_mark:
                                    has_mark = True
                                    break
                            if not has_mark:
                                continue
                            for k in range(0, len(cb) - 5, 2):
                                if cb[k] == 0x13:
                                    val = struct.unpack_from("<h", cb, k + 2)[0]
                                    reg = cb[k + 1]
                                    if cb[k + 4] == 0x59 and (cb[k + 5] & 0x0F) == reg:
                                        if val == 800:
                                            hits.append((d.type(cidx), co + 16 + k, val))
                                        elif val == ms:
                                            already = True
                if already and not hits:
                    _log_msg(log_fn, "info", f"  [PATCH] {apk_path.name}: CTS navhandle already {ms}ms")
                    return True
                if len(hits) == 1:
                    cls, off, old_val = hits[0]
                    assert d.b[off] == 0x13
                    struct.pack_into("<h", d.b, off + 2, ms)
                    d.fix_header()
                    _rewrite_apk_entries(apk_path, {info.filename: bytes(d.b)})
                    _log_msg(
                        log_fn,
                        "info",
                        f"  [PATCH] {apk_path.name}: CTS long-press {old_val}ms->{ms}ms ({cls} in {info.filename})",
                    )
                    return True
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: CTS 800ms site not found; skipped")
        return False
    except Exception as exc:
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: CTS patch skipped ({exc})")
        return False


# ---------------------------------------------------------------------------
# 4. Wallpapers.apk: Textured visual effects blur entry at any anim tier
# ---------------------------------------------------------------------------

def patch_wallpapers_blur_entry(
    apk_path: Path,
    log_fn: Callable[[str, str], None] | None = None,
) -> bool:
    if not apk_path.is_file():
        return False
    diu = "Lcom/oplus/wallpapers/rely/utils/DeviceInfoUtilsKt;"
    key = "page_blurred_texture_key"
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            for info in zf.infolist():
                if not info.filename.endswith(".dex"):
                    continue
                raw = zf.read(info.filename)
                if key.encode("ascii") not in raw:
                    continue
                d = Dex(raw)
                try:
                    m_b = d.find_method(diu, "b", "()I")
                    s_key = d.find_string(key)
                except ValueError:
                    continue
                inv = bytes([0x71, 0x00]) + struct.pack("<H", m_b) + b"\x00\x00"
                ks = struct.pack("<H", s_key)
                hits: list[int] = []
                already = False
                o = 0
                while True:
                    o = d.b.find(inv, o)
                    if o < 0:
                        break
                    if o % 2 == 0 and o + 10 < len(d.b) and d.b[o + 6] == 0x0A:
                        reg_a = d.b[o + 7]
                        j = o + 8
                        if d.b[j] == 0x12 and (d.b[j + 1] >> 4) == 2:
                            reg_b = d.b[j + 1] & 0x0F
                            j += 2
                        else:
                            reg_b = None
                        if any(d.b[k] == 0x1A and d.b[k + 2:k + 4] == ks for k in range(max(0, o - 64), o, 2)):
                            if d.b[j] == 0x37 and (d.b[j + 1] & 0x0F) == reg_a and (reg_b is None or (d.b[j + 1] >> 4) == reg_b):
                                hits.append(j)
                            elif d.b[j:j + 2] == b"\x29\x00":
                                already = True
                    o += 1
                if already and not hits:
                    _log_msg(log_fn, "info", f"  [PATCH] {apk_path.name}: blur entry already patched")
                    return True
                if len(hits) == 1:
                    i = hits[0]
                    off = struct.unpack_from("<h", d.b, i + 2)[0]
                    assert off > 0
                    d.b[i:i + 2] = b"\x29\x00"
                    d.fix_header()
                    _rewrite_apk_entries(apk_path, {info.filename: bytes(d.b)})
                    _log_msg(
                        log_fn,
                        "info",
                        f"  [PATCH] {apk_path.name}: unlocked Textured visual effects entry ({info.filename})",
                    )
                    return True
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: blur entry tier check not found; skipped")
        return False
    except Exception as exc:
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: blur entry patch skipped ({exc})")
        return False


# ---------------------------------------------------------------------------
# 5. OplusLauncher.apk: RoundCornerLoader.a() rotation corner fix (if matched)
# ---------------------------------------------------------------------------

def patch_launcher_corner_rot(
    apk_path: Path,
    log_fn: Callable[[str, str], None] | None = None,
) -> bool:
    if not apk_path.is_file():
        return False
    old_pat = bytes.fromhex("54227a07 38030500 5222b601 2809 5223b601 5222b701")
    new_pat = bytes.fromhex("54227a07 28050000 5222b601 2809 5223b601 5222b701")
    cls_bytes = b"Lcom/oplus/quickstep/utils/b;"
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            for info in zf.infolist():
                if not info.filename.endswith(".dex"):
                    continue
                raw = zf.read(info.filename)
                if cls_bytes not in raw:
                    continue
                if new_pat in raw and old_pat not in raw:
                    _log_msg(log_fn, "info", f"  [PATCH] {apk_path.name}: RoundCornerLoader already patched")
                    return True
                if raw.count(old_pat) == 1:
                    d = Dex(raw)
                    pos = d.b.find(old_pat)
                    d.b[pos:pos + len(old_pat)] = new_pat
                    d.fix_header()
                    _rewrite_apk_entries(apk_path, {info.filename: bytes(d.b)})
                    _log_msg(
                        log_fn,
                        "info",
                        f"  [PATCH] {apk_path.name}: RoundCornerLoader.a() corner rotation patched ({info.filename})",
                    )
                    return True
        _log_msg(
            log_fn,
            "info",
            f"  [PATCH] {apk_path.name}: RoundCornerLoader exact pattern absent (not affected / newer build); skipped",
        )
        return False
    except Exception as exc:
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: RoundCornerLoader patch skipped ({exc})")
        return False


# ---------------------------------------------------------------------------
# 6. KeKeThemeSpace.apk: Theme Store region-mismatch fix (no billing changes)
# ---------------------------------------------------------------------------

def patch_themestore_region(
    apk_path: Path,
    log_fn: Callable[[str, str], None] | None = None,
) -> bool:
    if not apk_path.is_file():
        return False
    cls = "Lcom/nearme/themespace/UserInfoManager;"
    name = "B"
    sig = "()Ljava/lang/String;"
    old_head = [0x0062, None, 0x0038, 0x000D, 0x106E, None, 0x0000, 0x000C, 0x0038, 0x0007,
                0x106E, None, 0x0000, 0x000C, 0x0228, 0x0012]
    new_branch = (0x0D28, 0x0000)
    sim_at = 24
    sim_old = (0x0071, None, 0x0000, 0x000C)
    sim_new = (0x0012, 0x0000, 0x0000, 0x0000)
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            target_dex = None
            target_d = None
            target_co = 0
            for info in zf.infolist():
                if not info.filename.endswith(".dex"):
                    continue
                raw = zf.read(info.filename)
                if b"Lcom/nearme/themespace/UserInfoManager;" not in raw:
                    continue
                d = Dex(raw)
                try:
                    co = d.code_off(cls, name, sig)
                except ValueError:
                    continue
                target_dex = info.filename
                target_d = d
                target_co = co
                break
            if target_d is None or target_dex is None:
                _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: UserInfoManager.B() not found; skipped")
                return False

            insns = struct.unpack_from("<I", target_d.b, target_co + 12)[0]
            assert insns == 53, f"B() has {insns} units, expected 53"
            base = target_co + 16
            units = [struct.unpack_from("<H", target_d.b, base + 2 * k)[0] for k in range(len(old_head))]
            already_acct = (units[2], units[3]) == new_branch
            if not already_acct:
                for k, (u, want) in enumerate(zip(units, old_head)):
                    assert want is None or u == want, f"unit {k}: {u:04x} != {want:04x}"
                m = struct.unpack_from("<H", target_d.b, base + 22)[0]
                mname = target_d.string(struct.unpack_from("<I", target_d.b, target_d.met_o + 8 * m + 4)[0])
                assert mname == "getCountry", f"unit 11 calls {mname}"
                struct.pack_into("<HH", target_d.b, base + 4, *new_branch)

            sim = [struct.unpack_from("<H", target_d.b, base + 2 * (sim_at + k))[0] for k in range(4)]
            already_sim = tuple(sim) == sim_new
            if not already_sim:
                for k, (u, want) in enumerate(zip(sim, sim_old)):
                    assert want is None or u == want, f"sim unit {sim_at + k}: {u:04x} != {want:04x}"
                c, _, n = struct.unpack_from("<HHI", target_d.b, target_d.met_o + 8 * sim[1])
                assert (target_d.type(c), target_d.string(n)) == ("Lcom/nearme/themespace/util/DeviceUtilKt;", "b"), (
                    f"expected DeviceUtilKt->b, got {target_d.type(c)}->{target_d.string(n)}"
                )
                struct.pack_into("<4H", target_d.b, base + 2 * sim_at, *sim_new)

            repl: dict[str, bytes] = {}
            if not (already_acct and already_sim):
                target_d.fix_header()
                repl[target_dex] = bytes(target_d.b)

            old_man = zf.read("AndroidManifest.xml")
            at = version_code_offset(old_man)
            assert old_man[at:at + 4] == b"\x08\x00\x00\x10"
            old_vc = struct.unpack_from("<I", old_man, at + 4)[0]
            new_vc = old_vc if (old_vc % 10) >= 2 else old_vc + 2
            if new_vc != old_vc:
                repl["AndroidManifest.xml"] = old_man[:at + 4] + struct.pack("<I", new_vc) + old_man[at + 8:]

            if not repl:
                _log_msg(log_fn, "info", f"  [PATCH] {apk_path.name}: Theme Store region already patched (vc={old_vc})")
                return True

        _rewrite_apk_entries(apk_path, repl)
        _log_msg(
            log_fn,
            "info",
            f"  [PATCH] {apk_path.name}: Theme Store region patched (account+SIM bypass in {target_dex}, vc {old_vc}->{new_vc}, OPPO sig kept)",
        )
        return True
    except Exception as exc:
        _log_msg(log_fn, "warn", f"  [PATCH] {apk_path.name}: Theme Store region patch skipped ({exc})")
        return False


def apply_all_system_app_patches(
    tree_dir: Path,
    options: dict[str, bool],
    log_fn: Callable[[str, str], None] | None = None,
) -> dict[str, bool]:
    results: dict[str, bool] = {}
    if options.get("patch_contacts_boot_crash", True):
        results["contacts"] = patch_contacts_preinflate(
            tree_dir / "my_stock/priv-app/Contacts/Contacts.apk", log_fn=log_fn
        )
    if options.get("patch_oshare_and_wallpapers", True):
        results["oshare"] = patch_oshare_tee(
            tree_dir / "my_stock/priv-app/OShare/OShare.apk", log_fn=log_fn
        )
        results["wallpapers"] = patch_wallpapers_blur_entry(
            tree_dir / "my_stock/priv-app/Wallpapers/Wallpapers.apk", log_fn=log_fn
        )
    if options.get("patch_cts_600ms_and_launcher", True):
        results["cts_launcher"] = patch_cts_navhandle_600ms(
            tree_dir / "system_ext/priv-app/OplusLauncher/OplusLauncher.apk", ms=600, log_fn=log_fn
        )
        results["launcher_corner"] = patch_launcher_corner_rot(
            tree_dir / "system_ext/priv-app/OplusLauncher/OplusLauncher.apk", log_fn=log_fn
        )
    if options.get("enable_themestore_region_fix", False):
        del_dir = tree_dir / "my_stock/del-app/KeKeThemeSpace"
        app_dir = tree_dir / "my_stock/app/KeKeThemeSpace"
        if del_dir.is_dir() and not app_dir.exists():
            app_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(del_dir), str(app_dir))
        results["themestore"] = patch_themestore_region(
            app_dir / "KeKeThemeSpace.apk", log_fn=log_fn
        )
    return results


def _run_self_test(tree_dir: Path) -> None:
    apksigner = Path("/run/media/eslam/linux/rom/tools/android-build/build-tools/35.0.1/android-15/apksigner")
    targets = [
        ("contacts", tree_dir / "my_stock/priv-app/Contacts/Contacts.apk", patch_contacts_preinflate),
        ("oshare", tree_dir / "my_stock/priv-app/OShare/OShare.apk", patch_oshare_tee),
        ("wallpapers", tree_dir / "my_stock/priv-app/Wallpapers/Wallpapers.apk", patch_wallpapers_blur_entry),
        ("cts_launcher", tree_dir / "system_ext/priv-app/OplusLauncher/OplusLauncher.apk", patch_cts_navhandle_600ms),
        ("launcher_corner", tree_dir / "system_ext/priv-app/OplusLauncher/OplusLauncher.apk", patch_launcher_corner_rot),
        ("themestore", tree_dir / "my_stock/del-app/KeKeThemeSpace/KeKeThemeSpace.apk", patch_themestore_region),
    ]
    import subprocess
    with tempfile.TemporaryDirectory(prefix="sysapps_selftest_") as td:
        td_p = Path(td)
        for label, src, fn in targets:
            assert src.is_file(), f"Missing {src}"
            copy_apk = td_p / f"{label}_{src.name}"
            shutil.copy2(src, copy_apk)
            ok = fn(copy_apk)
            with zipfile.ZipFile(copy_apk, "r") as zf:
                bad = zf.testzip()
                assert bad is None, f"{label}: testzip failed on {bad}"
            print(f"  [SELFTEST] {label}: ok={ok}, testzip=PASS")
    sui = tree_dir / "system_ext/priv-app/SystemUI/SystemUI.apk"
    if sui.is_file() and apksigner.is_file():
        res = subprocess.run([str(apksigner), "verify", "--print-certs", str(sui)],
                             capture_output=True, text=True, check=True)
        assert "O=Oplus" in res.stdout, f"SystemUI lost O=Oplus cert!\n{res.stdout}"
        print("  [CERT_OK] SystemUI.apk untouched: apksigner verify PASS (O=Oplus)")


def main() -> None:
    ap = argparse.ArgumentParser(description="GT2 Pro ColorOS 17 system-app DEX patcher")
    ap.add_argument("--self-test", type=Path, help="Test all patchers on temp copies from TREE_DIR")
    args = ap.parse_args()
    if args.self_test:
        _run_self_test(args.self_test.resolve())
        return
    ap.print_help()


if __name__ == "__main__":
    main()
