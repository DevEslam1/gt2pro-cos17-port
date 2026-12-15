#!/usr/bin/env python3
"""Stage 109 — in-place same-length ELF64 .dynstr rename for donor A17 libs.

Stage 108 showed Android init strips LD_LIBRARY_PATH on domain transition
(AT_SECURE), while stage 107 showed patchelf breaks ELF headers on 16KB-aligned
donor binaries.

This stage leaves every ELF program header, PT_INTERP, PT_LOAD, alignment, and
file size bit-for-bit identical to the pristine donor binaries:
  * Extracts the 9 A17 libraries directly to /odm/lib64/<renamed> (on the
    default vendor search path, with ZERO VNDK v32 shadowing).
  * Overwrites DT_NEEDED, DT_SONAME, and VERNEED.vn_file strings in-place
    inside .dynstr using exact same-length *17.so names.
  * Removes /odm/lib64/a17 and unused LD_LIBRARY_PATH lines from .rc files
    (keeping `disabled` on gameopt_hal_service-1-0 for safe boot bisection).

Run:  python3 v2/scripts/stage109_a17_inplace_soname.py
Then: python3 v2/scripts/stage90_package.py --skip-zip --parts odm
"""
from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
ODM = TREE / "odm"
DUMP = ROM / "tools/bin/dump.erofs"

DONOR_BIN = Path("/tmp/opencode/donor_odm")
DONOR_LIB_SOURCES = [
    (Path("/tmp/opencode/op16_extra/vendor.img"), "/lib64"),
    (Path("/tmp/opencode/op16_odm/odm.img"), "/lib64"),
    (ROM / "v2/10_donor/images/system.img", "/system/lib64"),
]

RENAME_MAP: dict[str, str] = {
    "libc++.so": "liba17.so",
    "libbase.so": "libbs17.so",
    "libcutils.so": "libcuti17.so",
    "libprocessgroup.so": "libprocessgro17.so",
    "libtinyxml2.so": "libtinyxm17.so",
    "libui.so": "lib17.so",
    "libbinder.so": "libbind17.so",
    "libgralloctypes.so": "libgralloctyp17.so",
    "libutils.so": "libuti17.so",
    "libapexsupport.so": "libapexsuppo17.so",
}

for _old, _new in RENAME_MAP.items():
    assert len(_old) == len(_new), f"length mismatch: {_old} vs {_new}"

SERVICE_BINS = [
    "vendor-oplus-hardware-performance-V1-service",
    "vendor.oplus.hardware.gameopt-service",
    "vendor.oplus.hardware.gameinference-service",
]

NDK_CLIENT_LIBS = [
    "vendor.oplus.hardware.performance-V5-ndk.so",
    "vendor.oplus.hardware.gameopt-V2-ndk.so",
    "vendor.oplus.hardware.gameinference-V1-ndk.so",
    "libosensenativeproxy_client.so",
]

RC_FILES = [
    "vendor-oplus-hardware-performance-V1-service.rc",
    "vendor.oplus.hardware.gameopt-service.rc",
    "vendor.oplus.hardware.gameinference.rc",
]

SHT_STRTAB = 3
SHT_DYNAMIC = 6
SHT_GNU_VERNEED = 0x6FFFFFFE
DT_NULL = 0
DT_NEEDED = 1
DT_SONAME = 14


def regex_escape(path_str: str) -> str:
    return re.sub(r"([.+*?^$()\[\]{}|\\])", r"\\\1", path_str)


def patch_elf64_dynstr(path: Path) -> list[tuple[str, str]]:
    """Patch DT_NEEDED, DT_SONAME, and VERNEED.vn_file in-place in .dynstr."""
    orig = path.read_bytes()
    data = bytearray(orig)
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise SystemExit(f"unsupported ELF format (need ELF64 LE): {path}")

    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum = struct.unpack_from("<HH", data, 58)
    sections = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh = struct.unpack_from("<IIQQQQIIQQ", data, off)
        sections.append(
            {
                "type": sh[1],
                "offset": sh[4],
                "size": sh[5],
                "link": sh[6],
                "info": sh[7],
            }
        )

    targets: set[tuple[int, int]] = set()  # (strtab_sec_idx, str_offset)
    for sec in sections:
        if sec["type"] == SHT_DYNAMIC:
            str_sec_idx = sec["link"]
            pos = sec["offset"]
            end = pos + sec["size"]
            while pos + 16 <= end:
                d_tag, d_val = struct.unpack_from("<qQ", data, pos)
                pos += 16
                if d_tag == DT_NULL:
                    break
                if d_tag in (DT_NEEDED, DT_SONAME):
                    targets.add((str_sec_idx, d_val))
        elif sec["type"] == SHT_GNU_VERNEED:
            str_sec_idx = sec["link"]
            pos = sec["offset"]
            for _ in range(sec["info"]):
                if pos + 16 > sec["offset"] + sec["size"]:
                    break
                _ver, _cnt, vn_file, _aux, vn_next = struct.unpack_from("<HHIII", data, pos)
                targets.add((str_sec_idx, vn_file))
                if vn_next == 0:
                    break
                pos += vn_next

    replaced: list[tuple[str, str]] = []
    for str_sec_idx, str_off in sorted(targets):
        str_sec = sections[str_sec_idx]
        assert str_sec["type"] == SHT_STRTAB, f"unexpected linked strtab type for {path}"
        abs_off = str_sec["offset"] + str_off
        nul = data.index(0, abs_off, str_sec["offset"] + str_sec["size"])
        old_name = bytes(data[abs_off:nul]).decode("ascii")
        if old_name in RENAME_MAP:
            assert str_off == 0 or data[abs_off - 1] == 0, (
                f"tail-merged string collision at {old_name} in {path}"
            )
            new_name = RENAME_MAP[old_name]
            old_b = old_name.encode("ascii")
            new_b = new_name.encode("ascii")
            assert len(old_b) == len(new_b)
            data[abs_off:nul] = new_b
            replaced.append((old_name, new_name))

    assert len(data) == len(orig), f"size changed unexpectedly for {path}"
    if data != orig:
        path.write_bytes(bytes(data))
    return replaced


def extract_donor_lib(name: str, dst: Path) -> None:
    for img, prefix in DONOR_LIB_SOURCES:
        if not img.is_file():
            continue
        res = subprocess.run(
            [str(DUMP), "--cat", f"--path={prefix}/{name}", str(img)],
            capture_output=True,
        )
        if res.returncode == 0 and res.stdout:
            dst.write_bytes(res.stdout)
            os.chmod(dst, 0o644)
            return
    raise SystemExit(f"failed to extract {name} from donor images")


def update_config(part: str, fname: str, drop_prefix: str, upserts: dict[str, str]) -> None:
    cfg = TREE / "config" / f"{part}_{fname}"
    existing: dict[str, str] = {}
    order: list[str] = []
    dropped = 0
    for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
        key = line.split(None, 1)[0] if line.strip() and not line.startswith("#") else None
        if key and key.startswith(drop_prefix):
            dropped += 1
            continue
        if key:
            if key not in existing:
                order.append(key)
            existing[key] = line
    for key, line in upserts.items():
        if key not in existing:
            order.append(key)
        existing[key] = line
    cfg.write_text("\n".join(existing[k] for k in order) + "\n", encoding="utf-8")
    print(f"  [cfg ] {cfg.name}: dropped {dropped} '{drop_prefix}*', upserted {len(upserts)}")


def clean_rc_ldpath(rc_path: Path) -> None:
    lines = rc_path.read_text(encoding="utf-8").splitlines()
    kept = [ln for ln in lines if ln.strip() != "setenv LD_LIBRARY_PATH /odm/lib64/a17"]
    if len(kept) != len(lines):
        rc_path.write_text("\n".join(kept) + "\n", encoding="utf-8")
        print(f"  [rc  ] {rc_path.name}: removed LD_LIBRARY_PATH")


def main() -> None:
    print("== stage109_a17_inplace_soname ==")
    a17_dir = ODM / "lib64/a17"
    if a17_dir.exists():
        shutil.rmtree(a17_dir)
        print("  [del ] removed v2/30_tree/odm/lib64/a17")

    lib64 = ODM / "lib64"
    for old_name, new_name in RENAME_MAP.items():
        dst = lib64 / new_name
        extract_donor_lib(old_name, dst)
        reps = patch_elf64_dynstr(dst)
        print(f"  [lib ] {new_name} ({dst.stat().st_size:,} B, {len(reps)} dynstr edits)")

    for name in SERVICE_BINS:
        src = DONOR_BIN / name
        dst = ODM / "bin/hw" / name
        if not src.is_file():
            raise SystemExit(f"missing pristine donor binary: {src}")
        shutil.copy2(src, dst)
        os.chmod(dst, 0o755)
        reps = patch_elf64_dynstr(dst)
        print(f"  [bin ] {name} ({dst.stat().st_size:,} B, {len(reps)} dynstr edits)")

    for name in NDK_CLIENT_LIBS:
        dst = lib64 / name
        if not dst.is_file():
            raise SystemExit(f"missing NDK/client lib: {dst}")
        reps = patch_elf64_dynstr(dst)
        print(f"  [ndk ] {name} ({len(reps)} dynstr edits)")

    for rc_name in RC_FILES:
        clean_rc_ldpath(ODM / "etc/init" / rc_name)

    fc: dict[str, str] = {}
    fs: dict[str, str] = {}
    for new_name in RENAME_MAP.values():
        esc = f"/lib64/{regex_escape(new_name)}"
        fc[esc] = f"{esc} u:object_r:vendor_file:s0"
        fs[f"/lib64/{new_name}"] = f"/lib64/{new_name} 0 0 0644"
    update_config("odm", "file_contexts", "/lib64/a17", fc)
    update_config("odm", "fs_config", "/lib64/a17", fs)

    print("\ndone. Next: python3 v2/scripts/stage90_package.py --skip-zip --parts odm")


if __name__ == "__main__":
    main()
