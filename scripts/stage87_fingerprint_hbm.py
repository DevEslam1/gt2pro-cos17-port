#!/usr/bin/env python3
"""Stage 87 — fingerprint full-screen HBM flash fix (SystemUI dex patches).

Symptom (device): pressing the under-display fingerprint flashes the whole
screen at HBM brightness instead of only the finger area.

Root cause (verified against GT2 stock A15 SystemUI + COS17 donor):
highlightControl() always requests global HBM for optical FP auth
(DP feature 22 -> HAL SetDisplayPanelHBM -> /sys/kernel/oplus_display/hbm=1,
identical in stock and port). The flash is masked by the app dim-layer
window "OnScreenFingerprintDimLayer" (opaque black ImageView) on devices
where the panel/FP path is non-local. COS17 UiMech.access$initWindow only
creates that window when optical && !isDisableAppDimLayer && !isLocalHBM,
and COS17 isDisableAppDimLayer($r8$lambda$vh89...) yields true on
fpType==0 (GT2 A15 fallback triggers on -1), so on the GT2 panel the
masking window is not reliably created/shown -> raw global HBM flash.
SF transact 20005, HAL feature 22 and fpType bit handling were verified
identical between GT2 stock and donor; only these SystemUI framework
gates differ in effect.

ROM-side fix (framework/SystemUI, restores the stock masking):
 1. classes4.dex: KeyguardFeatureOption.$r8$lambda$vh89...()Z (the
    isDisableAppDimLayer delegate body) -> return false immediately.
    App dim layer enabled (same result as GT2 stock for its fpType).
 2. classes3.dex: OnScreenFingerprintUiMech.access$initWindow codeoff
    0x3b `goto skip-dim-window` (taken when isLocalHBM) -> nop.
    The dim-layer window is now always created for optical FP.

Dex SHA1/Adler are refreshed, the stale oat/ is dropped (ART re-dexopts),
and SystemUI.apk is re-signed with a locally generated key: SystemUI uses
sharedUserId android.uid.systemui (sole member), so no platform-cert
conflict arises (the Oplus platform private key is not available).
The pristine donor apk is backed up to v2/50_patches/SystemUI.apk.orig.

Usage:
    python3 v2/scripts/stage87_fingerprint_hbm.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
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
APK_REL = "system_ext/priv-app/SystemUI/SystemUI.apk"
APK = ROM / "v2/30_tree" / APK_REL
OAT_DIR = ROM / "v2/30_tree/system_ext/priv-app/SystemUI/oat/arm64"
BACKUP = ROM / "v2/50_patches/SystemUI.apk.orig"
KEYSTORE = ROM / "v2/50_patches/systemui-resign.keystore"
BT = ROM / "tools/android-build/build-tools/35.0.1/android-15"
APKSIGNER = BT / "apksigner"
ZIPALIGN = BT / "zipalign"

KS_PASS = "android"
KS_ALIAS = "systemui"

# Patch sites (dexdump + parser verified against donor COS17 dexes):
# (dex_name, fileoff_in_dex, orig_bytes, new_bytes, label)
PATCHES = (
    ("classes4.dex", 0x59C1DC, bytes.fromhex("1a00322c"), bytes.fromhex("12000f00"),
     "vh89 isDisableAppDimLayer -> return false (const/4 v0,#0; return v0)"),
    ("classes3.dex", 0x4CB59A, bytes.fromhex("285b"), bytes.fromhex("0000"),
     "UiMech.access$initWindow goto-skip-dim-layer -> nop"),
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


def apk_state(apk_bytes: bytes) -> str:
    """Return 'pristine', 'patched' or raise on unexpected content."""
    with zipfile.ZipFile(__import__("io").BytesIO(apk_bytes)) as z:
        state = "pristine"
        for dex_name, off, orig, new, label in PATCHES:
            info = z.getinfo(dex_name)
            assert info.compress_type == zipfile.ZIP_STORED, \
                f"{dex_name} not STORED (type {info.compress_type}) - layout changed?"
            dex = z.read(dex_name)
            cur = dex[off:off + len(orig)]
            if cur == orig:
                pass
            elif cur == new:
                state = "patched"
            else:
                raise SystemExit(
                    f"{label}: unexpected bytes at {dex_name}+{off:#x}: "
                    f"{cur.hex()} (expected {orig.hex()} or {new.hex()}) - aborting")
        return state


def rebuild_apk(src_apk: Path, dst_apk: Path) -> None:
    """Rewrite the apk with patched dexes (fresh zip CRCs), preserving
    per-entry compression/attrs exactly like stage31's jar rebuild."""
    patched_dex = {}
    zin = zipfile.ZipFile(src_apk)
    for dex_name, off, orig, new, label in PATCHES:
        info = zin.getinfo(dex_name)
        assert info.compress_type == zipfile.ZIP_STORED, \
            f"{dex_name} not STORED (type {info.compress_type}) - layout changed?"
        dex = bytearray(zin.read(dex_name))
        cur = bytes(dex[off:off + len(orig)])
        if cur == new:
            print(f"  already patched: {label}")
        else:
            assert cur == orig, f"{label}: bytes mismatch {cur.hex()} != {orig.hex()}"
            dex[off:off + len(new)] = new
            print(f"  patched: {label}")
        patched_dex[dex_name] = refresh_dex(bytes(dex))
    with zipfile.ZipFile(dst_apk, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = patched_dex.get(info.filename)
            if data is None:
                data = zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)
    zin.close()


def ensure_keystore() -> None:
    if KEYSTORE.is_file():
        return
    keytool = shutil.which("keytool")
    if not keytool:
        raise SystemExit("keytool not found - cannot generate resign keystore")
    KEYSTORE.parent.mkdir(parents=True, exist_ok=True)
    run([keytool, "-genkeypair", "-v", "-keystore", str(KEYSTORE),
         "-alias", KS_ALIAS, "-keyalg", "RSA", "-keysize", "4096",
         "-validity", "10000", "-storepass", KS_PASS, "-keypass", KS_PASS,
         "-dname", "CN=GT2Pro Port SystemUI Resign, O=Local, L=Dev, ST=Dev, C=US"])
    print(f"generated resign keystore: {KEYSTORE}")


def resign(apk_path: Path) -> Path:
    ensure_keystore()
    with tempfile.TemporaryDirectory(prefix="stage87_") as td:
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
        out = ROM / "v2/50_patches/SystemUI.apk.signed"
        shutil.copyfile(signed, out)
        return out


def build() -> None:
    assert APK.is_file(), f"missing {APK}"
    # Always patch from the pristine donor backup (idempotent + self-healing:
    # a previously patched/resigned tree apk is rebuilt from the original).
    if not BACKUP.is_file():
        assert apk_state(APK.read_bytes()) == "pristine", \
            "tree apk already patched but no pristine backup exists - aborting"
        BACKUP.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(APK, BACKUP)
        print(f"backed up pristine apk: {BACKUP}")
    assert apk_state(BACKUP.read_bytes()) == "pristine", "backup apk is not pristine!"

    work = ROM / "v2/50_patches/.tmp87/SystemUI.patched.apk"
    work.parent.mkdir(parents=True, exist_ok=True)
    rebuild_apk(BACKUP, work)
    print(f"dexes patched (zip rebuilt, fresh CRCs): {work.stat().st_size:,} B")

    signed = resign(work)
    shutil.copyfile(signed, APK)
    print(f"re-signed apk installed: {APK} ({APK.stat().st_size:,} B)")

    removed = []
    if OAT_DIR.is_dir():
        for f in sorted(OAT_DIR.glob("SystemUI.*")):
            if f.suffix in (".art", ".odex", ".vdex"):
                f.unlink()
                removed.append(f.name)
    print(f"removed stale oat: {removed}")
    print("stage87 done: isDisableAppDimLayer=false + dim-layer window always created")


def check() -> None:
    apk_bytes = APK.read_bytes()
    state = apk_state(apk_bytes)
    assert state == "patched", f"SystemUI.apk not patched (state={state})"
    with zipfile.ZipFile(__import__("io").BytesIO(apk_bytes)) as z:
        for dex_name, off, _orig, new, label in PATCHES:
            dex = z.read(dex_name)
            assert dex[off:off + len(new)] == new, label
            assert dex_valid(dex), f"{dex_name} dex checksum/signature invalid"
    res = subprocess.run([str(APKSIGNER), "verify", str(APK)],
                         capture_output=True, text=True)
    assert res.returncode == 0, "apksigner verify failed on tree SystemUI.apk"
    assert not list(OAT_DIR.glob("SystemUI.*")) if OAT_DIR.is_dir() else True
    print("check OK: dim-layer patches present, dex SHA1/Adler valid, apk signature valid")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage87_fingerprint_hbm ==")
    if args.check:
        check()
        return
    build()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["87_fingerprint_hbm"] = (
        "done (SystemUI classes4 vh89 isDisableAppDimLayer->false + classes3 "
        "UiMech.initWindow dim-layer goto->nop; dex SHA1/Adler refreshed; "
        "stale oat dropped; SystemUI.apk re-signed android.uid.systemui key; "
        "fixes full-screen HBM flash on fingerprint auth)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
