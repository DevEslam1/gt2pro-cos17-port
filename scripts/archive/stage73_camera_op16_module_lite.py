#!/usr/bin/env python3
"""Stage 73 (OPT-IN, EXPERIMENTAL) — slim OP16 camera module.

Builds a lite variant of the stage72 KernelSU/NoMount module in which the
1,081,606,144 B `com.oplus.camera.aps.algo.library.apex` is replaced by a
repacked ~1.5 MB apex containing only:

    libstdc++.so     (68,232 B)  <- the only algo.library lib the camera
                                    app namespace actually requires
                                    (apex manifest requires_libs)
    libc++.so        (1,152,760 B)
    libc++_shared.so (1,794,776 B)
    etc/linker.config.pb, apex_manifest.pb (provides_libs trimmed to the 3)

The other 84 ArcSoft libs (turbo HDR 311 MB, fusion/super-night, DetailMagic,
bokeh, ...) are dlopen'ed by PYB110 AlgoProcess only when those advanced
modes run. Without them those modes cannot load the PYB110 versions; they
may fall back to the GT2-stock ArcSoft libs already in /odm/lib64 (~545 MB
already on the phone) or fail — that is the accepted lite tradeoff.

Repack method (offline-verified, on-device unverified):
  * generic-protobuf edit of apex_manifest.pb (field 7 provides_libs kept
    to the 3 libs; field numbers verified by wire parsing) and of
    apex_build_info.pb field 3 (fs_config text regenerated for the slim
    file set); every other field/entry preserved byte-for-byte.
  * payload rebuilt with mkfs.erofs (same uid/gid/modes/contexts and the
    original payload UUID as the donor apex), then AVB hashtree footer
    re-added exactly like the donor (SHA256_RSA4096, empty partition name,
    prop apex.key=com.oplus.camera, rollback 0, no FEC) but signed with
    the repo test key (tools/keys/testkey_rsa4096.pem) and apex_pubkey
    regenerated from it (1032 B, AVB RSA4096 pubkey format — same size/
    format as the donor's).
  * `avbtool verify_image` must pass on the repacked payload.

Residual risks (why this stays EXPERIMENTAL and stage72 full stays default):
  * apexd might reject a vendor APEX signed with a non-OEM key. If so the
    camera namespace simply loses libstdc++.so again (the §14 V2 failure);
    flash the full stage72 module (same module id) to recover.
  * Advanced modes (turbo HDR, super-night fusion, AI portrait...) may
    error or silently use GT2 fallback libs.

Outputs:
  work/op16cam_module_lite/com.oplus.camera.aps.algo.library.apex  (~1.5 MB)
  work/op16cam_module_lite/GT2Pro_OP16Camera_Lite_Experimental_KSU_v1.0.zip
  work/op16cam_module_lite/build/   staging module tree (lite payload)

Usage:
    python3 v2/scripts/stage73_camera_op16_module_lite.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
REF_APEX = ROM / "work/op16cam_ref/odm/apex/com.oplus.camera.aps.algo.library.apex"
FULL_APEX_SHA256 = "73e5299aa05f4d64e483545e6f9cdecca7f9f010de34e1d1875107c1c8f62b11"
OUT = ROM / "work/op16cam_module_lite"
BUILD = OUT / "build"
LITE_ZIP = OUT / "GT2Pro_OP16Camera_Lite_Experimental_KSU_v1.0.zip"
SLIM_APEX = OUT / "com.oplus.camera.aps.algo.library.apex"
TMP = OUT / "_tmp_slim"
AVBTOOL = ROM / "tools/bin/avbtool.py"
SIGN_KEY = ROM / "tools/keys/testkey_rsa4096.pem"
MKFS = ROM / "tools/bin/mkfs.erofs"
DUMP = ROM / "tools/bin/dump.erofs"

SLIM_LIBS = {
    "libstdc++.so": "c1e1b5537c2c62de198c7e6d275ef138d85ac689cb04a9c189600576b379ad27",
    "libc++.so": "cb118e98c74d3454858921123b9b51ba13df9cad7dfa141dd892c453661a4d78",
    "libc++_shared.so": "04ad8780784ba799b87944a663d9b7847bc4d74fb4d78e788287e6e16051fa9f",
}
LINKER_CONFIG_SHA256 = "0ec1973c1dd9822c403a2f9834e3bcd139277593c809cea61db1b7c366c2e0f8"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.stderr.write(r.stdout[-3000:] + r.stderr[-3000:])
        raise SystemExit(f"command failed ({r.returncode}): {' '.join(cmd)}")
    return r


# --- generic protobuf wire helpers (length-delimited fields only here) ---
def _read_varint(d: bytes, i: int) -> tuple[int, int]:
    shift = val = 0
    while True:
        b = d[i]; i += 1; val |= (b & 0x7F) << shift; shift += 7
        if not b & 0x80:
            return val, i


def _write_varint(v: int) -> bytes:
    out = bytearray()
    while True:
        b = v & 0x7F; v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _parse(d: bytes) -> list[tuple[int, int, bytes, bytes]]:
    i, out = 0, []
    while i < len(d):
        s = i
        tag, i = _read_varint(d, i)
        fn, wire = tag >> 3, tag & 7
        if wire == 0:
            v, i = _read_varint(d, i)
            raw_v = _write_varint(v)
        elif wire == 2:
            ln, i = _read_varint(d, i)
            raw_v = d[i:i + ln]; i += ln
        else:
            raise SystemExit(f"unexpected protobuf wire type {wire}")
        out.append((fn, wire, raw_v, d[s:i]))
    return out


def _field(fn: int, payload: bytes) -> bytes:
    return _write_varint((fn << 3) | 2) + _write_varint(len(payload)) + payload


def slim_manifest(orig: bytes) -> bytes:
    keep_after_shared = b"libc++.so"
    kept = {b"libstdc++.so", b"libc++_shared.so"}
    out = b""
    for fn, _w, v, raw in _parse(orig):
        if fn == 7:  # provides_libs
            if v in kept:
                out += raw
                if v == b"libc++_shared.so":
                    out += _field(7, keep_after_shared)
            continue
        out += raw
    # sanity: exactly the 3 provides, name/version untouched
    prov = sorted(v.decode() for fn, _w, v, _r in _parse(out) if fn == 7)
    assert prov == ["libc++.so", "libc++_shared.so", "libstdc++.so"], prov
    return out


def slim_build_info(orig: bytes) -> bytes:
    lines = ["/ 1000 1000 0755",
             "/apex_manifest.json 1000 1000 0644",
             "/apex_manifest.pb 1000 1000 0644",
             "/etc/linker.config.pb 1000 1000 0644",
             "/lib64/libc++.so 1000 1000 0644",
             "/lib64/libc++_shared.so 1000 1000 0644",
             "/lib64/libstdc++.so 1000 1000 0644", ""]
    fscfg = "\n".join(lines).encode()
    assert b"/lib64/libstdc++.so" in fscfg
    out = b""
    for fn, _w, _v, raw in _parse(orig):
        out += _field(3, fscfg) if fn == 3 else raw
    return out


def extract_payload_file(payload_img: Path, erofs_path: str, dst: Path) -> None:
    with open(dst, "wb") as fh:
        r = subprocess.run([str(DUMP), f"--path={erofs_path}", "--cat", str(payload_img)],
                           stdout=fh, stderr=subprocess.DEVNULL)
    assert r.returncode == 0 and dst.stat().st_size > 0, f"extract failed: {erofs_path}"


def build_slim_apex() -> Path:
    assert sha256_file(REF_APEX) == FULL_APEX_SHA256, "full algo.library apex hash mismatch"
    assert SIGN_KEY.is_file(), f"signing key missing: {SIGN_KEY}"
    if TMP.exists():
        shutil.rmtree(TMP)
    tree = TMP / "payload"
    (tree / "lib64").mkdir(parents=True)
    (tree / "etc").mkdir(parents=True)

    with zipfile.ZipFile(REF_APEX) as z:
        orig_entries = z.infolist()
        orig_data = {i.filename: z.read(i.filename) for i in orig_entries}
        (TMP / "orig_payload.img").write_bytes(orig_data["apex_payload.img"])
    orig_payload = TMP / "orig_payload.img"

    # original payload UUID -> reuse for reproducibility/contexts parity
    info = run([str(DUMP), "-s", str(orig_payload)]).stdout
    m = re.search(r"Filesystem UUID:\s+([0-9a-f-]+)", info)
    assert m, "cannot read original payload UUID"
    orig_uuid = m.group(1)

    for name, want in SLIM_LIBS.items():
        dst = tree / "lib64" / name
        extract_payload_file(orig_payload, f"/lib64/{name}", dst)
        assert sha256_file(dst) == want, f"{name} hash mismatch"
        os.chmod(dst, 0o644)
    extract_payload_file(orig_payload, "/etc/linker.config.pb", tree / "etc/linker.config.pb")
    assert sha256_file(tree / "etc/linker.config.pb") == LINKER_CONFIG_SHA256
    os.chmod(tree / "etc/linker.config.pb", 0o644)

    new_manifest = slim_manifest(orig_data["apex_manifest.pb"])
    (tree / "apex_manifest.pb").write_bytes(new_manifest)
    os.chmod(tree / "apex_manifest.pb", 0o644)
    new_build_info = slim_build_info(orig_data["apex_build_info.pb"])

    (TMP / "fs_config").write_text(
        "/ 1000 1000 0755\n"
        "/apex_manifest.pb 1000 1000 0644\n"
        "/etc 1000 1000 0755\n"
        "/etc/linker.config.pb 1000 1000 0644\n"
        "/lib64 0 2000 0755\n"
        "/lib64/libstdc++.so 1000 1000 0644\n"
        "/lib64/libc++.so 1000 1000 0644\n"
        "/lib64/libc++_shared.so 1000 1000 0644\n", encoding="utf-8")
    (TMP / "file_contexts").write_text(
        "/ u:object_r:vendor_file:s0\n"
        "/apex_manifest.pb u:object_r:vendor_apex_metadata_file:s0\n"
        "/etc u:object_r:vendor_configs_file:s0\n"
        "/etc/linker.config.pb u:object_r:vendor_configs_file:s0\n"
        "/lib64 u:object_r:same_process_hal_file:s0\n"
        "/lib64/libstdc++.so u:object_r:same_process_hal_file:s0\n"
        "/lib64/libc++.so u:object_r:same_process_hal_file:s0\n"
        "/lib64/libc++_shared.so u:object_r:same_process_hal_file:s0\n", encoding="utf-8")

    payload = TMP / "apex_payload.img"
    run([str(MKFS), "-zlz4hc,12", "-C", "16384", "-T", "0", "-U", orig_uuid,
         f"--fs-config-file={TMP / 'fs_config'}",
         f"--file-contexts={TMP / 'file_contexts'}", str(payload), str(tree)])
    raw_size = payload.stat().st_size
    part = ((raw_size + 4095) // 4096) * 4096
    with open(payload, "ab") as fh:
        fh.truncate(part)
    run(["python3", str(AVBTOOL), "add_hashtree_footer",
         "--image", str(payload), "--partition_size", str(part + 262144),
         "--partition_name", "", "--hash_algorithm", "sha256",
         "--salt", "00" * 32, "--block_size", "4096",
         "--do_not_generate_fec", "--algorithm", "SHA256_RSA4096",
         "--key", str(SIGN_KEY), "--prop", "apex.key:com.oplus.camera",
         "--rollback_index", "0", "--flags", "0"])
    v = run(["python3", str(AVBTOOL), "verify_image", "--image", str(payload)])
    assert "Successfully verified" in v.stdout, v.stdout

    pubkey = TMP / "apex_pubkey"
    run(["python3", str(AVBTOOL), "extract_public_key",
         "--key", str(SIGN_KEY), "--output", str(pubkey)])
    assert pubkey.stat().st_size == 1032, pubkey.stat().st_size

    OUT.mkdir(parents=True, exist_ok=True)
    if SLIM_APEX.exists():
        SLIM_APEX.unlink()
    repls = {"apex_payload.img": payload.read_bytes(),
             "apex_manifest.pb": new_manifest,
             "apex_build_info.pb": new_build_info,
             "apex_pubkey": pubkey.read_bytes()}
    with zipfile.ZipFile(SLIM_APEX, "w", compression=zipfile.ZIP_STORED) as z:
        for info_ in orig_entries:
            zi = zipfile.ZipInfo(info_.filename)
            zi.external_attr = info_.external_attr
            zi.compress_type = zipfile.ZIP_STORED
            z.writestr(zi, repls.get(info_.filename, orig_data[info_.filename]))
    print(f"  [OK] slim apex {SLIM_APEX.name} {SLIM_APEX.stat().st_size:,} B "
          f"(full: {REF_APEX.stat().st_size:,}) SHA256={sha256_file(SLIM_APEX)[:16]}...")
    shutil.rmtree(TMP, ignore_errors=True)
    return SLIM_APEX


def load_stage72():
    spec = importlib.util.spec_from_file_location(
        "stage72_camera_op16_module", ROM / "v2/scripts/stage72_camera_op16_module.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.BUILD = BUILD
    mod.ZIP_PATH = LITE_ZIP
    return mod


LITE_INSTRUCTIONS = """GT2 Pro OP16 Camera LITE (experimental) — v1.0-lite
======================================================
Same module as GT2Pro_OP16Camera_KSU_v1.0.zip (same id
gt2pro_op16_camera, replaces it when flashed), except the
1,081,606,144 B com.oplus.camera.aps.algo.library.apex is replaced by a
repacked ~1.5 MB apex holding only libstdc++.so / libc++.so /
libc++_shared.so — the libs the camera namespace needs to open.

Tradeoff: PYB110 ArcSoft advanced modes (turbo HDR, super-night fusion,
DetailMagic, AI bokeh...) are NOT shipped. They may fall back to the
GT2-stock ArcSoft libs already in /odm/lib64 or fail outright.
Basic photo/video/preview is the target of this variant.

The slim apex is re-signed with the ROM test key (SHA256_RSA4096,
prop apex.key=com.oplus.camera preserved). If apexd rejects it, the
camera app will fail to link libstdc++.so — recover by flashing the
full GT2Pro_OP16Camera_KSU_v1.0.zip module instead (same id).

Install: NoMount metamodule enabled -> flash in KernelSU Manager ->
reboot -> pm path com.oplus.camera must show
/apex/com.oplus.camera.app@*/app/OplusCamera.
Logs: /data/adb/gt2pro_op16cam/{post-fs-data,service}.log
"""


def build_lite_module(slim_apex: Path) -> None:
    s72 = load_stage72()
    s72.check_pins()
    s72.build_stage()
    # swap in the slim apex + lite identity
    shutil.copy2(slim_apex, BUILD / "odm/apex/com.oplus.camera.aps.algo.library.apex")
    os.chmod(BUILD / "odm/apex/com.oplus.camera.aps.algo.library.apex", 0o644)
    prop_path = BUILD / "module.prop"
    prop = prop_path.read_text(encoding="utf-8")
    prop = prop.replace("name=GT2 Pro OP16 Camera (PYB110 7.012.185) + NoMount",
                        "name=GT2 Pro OP16 Camera LITE Experimental (PYB110 7.012.185) + NoMount")
    prop = prop.replace("version=v1.0", "version=v1.0-lite")
    prop = prop.replace("versionCode=100", "versionCode=101")
    prop_path.write_text(prop, encoding="utf-8")
    (BUILD / "INSTRUCTIONS.txt").write_text(LITE_INSTRUCTIONS, encoding="utf-8")
    s72.simulate_nm_walk()
    s72.zip_module()
    verify_lite_zip(slim_apex)
    (OUT / "SHA256SUMS.txt").write_text(
        f"{sha256_file(LITE_ZIP)}  {LITE_ZIP.name}\n"
        f"{sha256_file(slim_apex)}  {slim_apex.name}\n", encoding="utf-8")


def verify_lite_zip(slim_apex: Path) -> None:
    with zipfile.ZipFile(LITE_ZIP) as zf:
        assert zf.testzip() is None
        names = set(zf.namelist())
        assert "odm/apex/com.oplus.camera.aps.algo.library.apex" in names
        inside = zf.read("odm/apex/com.oplus.camera.aps.algo.library.apex")
    assert hashlib.sha256(inside).hexdigest() == sha256_file(slim_apex)
    # slim apex internals: payload AVB + manifest provides + file list
    with zipfile.ZipFile(slim_apex) as az:
        assert az.testzip() is None
        prov = sorted(v.decode() for fn, _w, v, _r in _parse(az.read("apex_manifest.pb")) if fn == 7)
        assert prov == ["libc++.so", "libc++_shared.so", "libstdc++.so"], prov
        payload = TMP / "verify_payload.img"
        TMP.mkdir(parents=True, exist_ok=True)
        payload.write_bytes(az.read("apex_payload.img"))
    v = run(["python3", str(AVBTOOL), "verify_image", "--image", str(payload)])
    assert "Successfully verified" in v.stdout
    out = run([str(DUMP), "--path=/lib64", "--ls", str(payload)]).stdout
    for lib in SLIM_LIBS:
        assert lib in out, f"{lib} missing in slim payload"
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"  [OK] lite zip verified: slim apex inside matches, AVB hashtree "
          f"valid, provides={prov}, zip {LITE_ZIP.stat().st_size:,} B "
          f"({LITE_ZIP.stat().st_size / 1024 ** 2:.0f} MiB vs full 1189 MiB)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify the built lite zip + slim apex (no rebuild)")
    args = ap.parse_args()

    print("== stage73_camera_op16_module_lite (EXPERIMENTAL) ==")
    if args.check:
        assert LITE_ZIP.is_file(), f"lite zip missing: {LITE_ZIP}"
        assert SLIM_APEX.is_file(), f"slim apex missing: {SLIM_APEX}"
        verify_lite_zip(SLIM_APEX)
        print("(check mode: all assertions passed)")
        return

    print("[1/3] repacking slim algo.library apex (libstdc++/libc++ only)")
    slim = build_slim_apex()
    print("[2/3] building lite module (stage72 logic, slim apex swapped in)")
    build_lite_module(slim)
    print("[3/3] done")
    print(f"\nLite module: {LITE_ZIP} ({LITE_ZIP.stat().st_size:,} B)")
    print("Flash in KernelSU Manager over the full module (same id), reboot, verify:")
    print("  adb shell pm path com.oplus.camera")
    print("If the camera dies on libstdc++/namespace (check service.log),")
    print("flash the full GT2Pro_OP16Camera_KSU_v1.0.zip instead.")


if __name__ == "__main__":
    main()
