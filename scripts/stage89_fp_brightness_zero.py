#!/usr/bin/env python3
"""Stage 89 — fingerprint-unlock brightness-stuck-at-zero fix (ROM-baked).

Symptom (device): sometimes after fingerprint unlock the screen stays
black — brightness is 0, even lockscreen lines/icons are invisible.

Root cause (COS17 donor SystemUI, classes3.dex
OnScreenFingerprintUiMech.access$updateScreenBrightness):
- On fingerprint show (local-HBM gate), the method captures the current
  `screen_brightness` setting into mCurBrightness and, if it is below the
  15-nit floor level, raises the screen brightness and sets
  mAdjustmentBrightness=true.
- On hide it restores by writing the captured string back through
  setScreenBrightness(), which writes the SAME string to both
  `screen_brightness` and `screen_auto_brightness_adj`.
- If the captured value is "0" (captured during a dim/doze transition),
  the restore writes screen_brightness=0 and adj=0 -> stuck black until
  the user moves the slider. (The GT2ProTweaks module previously masked
  this by no-op-hooking updateScreenBrightness; the in-ROM fix below
  removes the faulty capture/raise/restore cycle at the source.)

Fix: at the capture-site compare `if-ge v0, v8, end` (codeoff 0x94 in
access$updateScreenBrightness, fileoff 0x4CBF54 in classes3.dex) change
the opcode to `if-gez v0, end` (0x35 -> 0x3b, same 21t/23x size). A parsed
brightness is always >= 0, so the raise branch is never taken,
mAdjustmentBrightness stays false, and neither the 15-nit raise nor the
"0"/adj restore (nor the adj-write bug) can execute. Fingerprint
illumination is unaffected: it comes from HBM feature 22 + the stage87
dim-layer masking, exactly as with the module's former no-op hook
(verified excellent on device).

The dex SHA1/Adler32 are refreshed and SystemUI.apk is re-signed with
the stage87 key (sharedUserId android.uid.systemui, sole member).
Requires stage87 to have been applied first (asserted). Idempotent.

Usage:
    python3 v2/scripts/stage89_fp_brightness_zero.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
APK = ROM / "v2/30_tree/system_ext/priv-app/SystemUI/SystemUI.apk"
KEYSTORE = ROM / "v2/50_patches/systemui-resign.keystore"
BT = ROM / "tools/android-build/build-tools/35.0.1/android-15"
APKSIGNER = BT / "apksigner"
ZIPALIGN = BT / "zipalign"
KS_PASS = "android"
KS_ALIAS = "systemui"

# SB0 patch site in classes3.dex (parser + dexdump verified):
# access$updateScreenBrightness codeoff 0x94: if-ge v0, v8, +0x4d
# word0 bytes 35 80 -> if-gez v0, +0x4d : 3b 00 ; word1 (target) kept 4d 00.
SB0_OFF = 0x4CBF54
SB0_ORIG = bytes.fromhex("35804d00")
SB0_NEW = bytes.fromhex("3b004d00")

# stage87 sites that must already be present (guard against wrong apk):
S87_SITES = (
    ("classes4.dex", 0x59C1DC, bytes.fromhex("12000f00")),
    ("classes3.dex", 0x4CB59A, bytes.fromhex("0000")),
)


def run(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write(res.stdout[-3000:] + res.stderr[-3000:])
        raise SystemExit(f"command failed ({res.returncode}): {' '.join(cmd)}")


def refresh_dex(dex: bytes) -> bytes:
    b = bytearray(dex)
    assert b[:4] == b"dex\n", "not a dex"
    b[12:32] = hashlib.sha1(bytes(b[32:])).digest()
    b[8:12] = struct.pack("<I", zlib.adler32(bytes(b[12:])) & 0xFFFFFFFF)
    return bytes(b)


def dex_valid(dex: bytes) -> bool:
    return (hashlib.sha1(dex[32:]).digest() == dex[12:32]
            and struct.unpack_from("<I", dex, 8)[0] ==
            zlib.adler32(dex[12:]) & 0xFFFFFFFF)


def sb0_state(z: zipfile.ZipFile) -> str:
    dex = z.read("classes3.dex")
    cur = dex[SB0_OFF:SB0_OFF + 4]
    if cur == SB0_ORIG:
        return "pristine"
    if cur == SB0_NEW:
        return "patched"
    raise SystemExit(
        f"SB0 site bytes mismatch at classes3.dex+{SB0_OFF:#x}: {cur.hex()} "
        f"(expected {SB0_ORIG.hex()} or {SB0_NEW.hex()}) - aborting")


def assert_stage87(z: zipfile.ZipFile) -> None:
    for dex_name, off, new in S87_SITES:
        dex = z.read(dex_name)
        assert dex[off:off + len(new)] == new, \
            f"stage87 patch missing at {dex_name}+{off:#x} - run stage87 first"


def rebuild_apk(src: Path, dst: Path) -> None:
    zin = zipfile.ZipFile(src)
    assert_stage87(zin)
    state = sb0_state(zin)
    dex = bytearray(zin.read("classes3.dex"))
    if state == "patched":
        print("  SB0 patch already present")
        patched = bytes(dex)
    else:
        dex[SB0_OFF:SB0_OFF + 4] = SB0_NEW
        patched = refresh_dex(bytes(dex))
        print("  patched: access$updateScreenBrightness if-ge -> if-gez "
              "(capture/raise/restore cycle disabled)")
    assert dex_valid(patched), "patched dex checksum invalid"
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = patched if info.filename == "classes3.dex" \
                else zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)
    zin.close()


def resign(apk_path: Path) -> Path:
    assert KEYSTORE.is_file(), f"stage87 keystore missing: {KEYSTORE}"
    with tempfile.TemporaryDirectory(prefix="stage89_") as td:
        aligned = Path(td) / "aligned.apk"
        signed = Path(td) / "signed.apk"
        run([str(ZIPALIGN), "-f", "-p", "4", str(apk_path), str(aligned)])
        run([str(APKSIGNER), "sign", "--ks", str(KEYSTORE),
             "--ks-key-alias", KS_ALIAS, "--ks-pass", f"pass:{KS_PASS}",
             "--key-pass", f"pass:{KS_PASS}", "--out", str(signed), str(aligned)])
        res = subprocess.run([str(APKSIGNER), "verify", str(signed)],
                             capture_output=True, text=True)
        if res.returncode != 0:
            sys.stderr.write(res.stdout[-2000:] + res.stderr[-2000:])
            raise SystemExit("apksigner verify failed after resign")
        out = ROM / "v2/50_patches/SystemUI.apk.stage89"
        shutil_copy(signed, out)
        return out


def shutil_copy(src: Path, dst: Path) -> None:
    import shutil
    shutil.copyfile(src, dst)


def build() -> None:
    assert APK.is_file(), f"missing {APK}"
    work = ROM / "v2/50_patches/.tmp89/SystemUI.sb0.apk"
    work.parent.mkdir(parents=True, exist_ok=True)
    rebuild_apk(APK, work)
    print(f"dex patched: {work.stat().st_size:,} B")
    signed = resign(work)
    import shutil
    shutil.copyfile(signed, APK)
    print(f"re-signed apk installed: {APK} ({APK.stat().st_size:,} B)")
    print("stage89 done: FP brightness capture/raise/restore cycle disabled "
          "(no stuck-at-zero restore, no adj corruption)")


def check() -> None:
    with zipfile.ZipFile(APK) as z:
        assert_stage87(z)
        assert sb0_state(z) == "patched", "SB0 patch missing in tree SystemUI.apk"
        dex = z.read("classes3.dex")
        assert dex_valid(dex), "classes3.dex checksum/signature invalid"
    res = subprocess.run([str(APKSIGNER), "verify", str(APK)],
                         capture_output=True, text=True)
    assert res.returncode == 0, "apksigner verify failed on tree SystemUI.apk"
    print("check OK: stage87 sites present, SB0 if-gez patch present, "
          "dex SHA1/Adler valid, apk signature valid")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage89_fp_brightness_zero ==")
    if args.check:
        check()
        return
    build()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["89_fp_brightness_zero"] = (
        "done (SystemUI classes3 UiMech.updateScreenBrightness if-ge->if-gez "
        "@0x4CBF54: FP brightness capture/15nit-raise/restore cycle disabled, "
        "stuck-at-zero + adj corruption eliminated at source; dex SHA1/Adler "
        "refreshed; apk re-signed with stage87 key)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
