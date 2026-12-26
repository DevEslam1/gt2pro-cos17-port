#!/usr/bin/env python3
"""Stage 107 — isolated /odm/lib64/a17 private DT_RUNPATH for donor A17 services.

The donor Android 17 services (performance-V5, gameopt-V2, gameinference) need
Android 17 versions of 9 libraries (e.g. CgroupGetControllerPath in
libprocessgroup, atrace_instant_body in libcutils, A17 libui/libtinyxml2/libc++).
Placing any of those into /odm/lib64 or /vendor/lib64 shadows VNDK v32 and breaks
GT2 stock HALs (composer StcOrderParserImpl SIGSEGV, USB HAL, etc.).

Instead, we extract those 9 A17 libraries into /odm/lib64/a17/ and set
DT_RUNPATH=/odm/lib64/a17 via patchelf ONLY on the 3 donor service binaries and
the 9 libraries inside /odm/lib64/a17/. Every other vendor/odm process stays
isolated on VNDK v32.

Run:  python3 v2/scripts/stage107_a17_private_runpath.py
Then: python3 v2/scripts/stage90_package.py --skip-zip --parts odm
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
ODM = TREE / "odm"
DUMP = ROM / "tools/bin/dump.erofs"
PATCHELF = Path("/usr/bin/patchelf")

DONOR_IMGS = [
    Path("/tmp/opencode/op16_extra/vendor.img"),
    Path("/tmp/opencode/op16_odm/odm.img"),
]

A17_RPATH = "/odm/lib64/a17"
A17_DIR = ODM / "lib64/a17"

A17_LIBS = [
    "libc++.so",
    "libbase.so",
    "libcutils.so",
    "libprocessgroup.so",
    "libtinyxml2.so",
    "libui.so",
    "libbinder.so",
    "libgralloctypes.so",
    "libutils.so",
]

TARGET_BINS = [
    ODM / "bin/hw/vendor-oplus-hardware-performance-V1-service",
    ODM / "bin/hw/vendor.oplus.hardware.gameopt-service",
    ODM / "bin/hw/vendor.oplus.hardware.gameinference-service",
]


def regex_escape(path_str: str) -> str:
    return re.sub(r"([.+*?^$()\[\]{}|\\])", r"\\\1", path_str)


def extract_donor_lib(name: str, dst: Path) -> None:
    """Extract /lib64/<name> from donor vendor.img (falling back to odm.img)."""
    for img in DONOR_IMGS:
        if not img.is_file():
            continue
        res = subprocess.run(
            [str(DUMP), "--cat", f"--path=/lib64/{name}", str(img)],
            capture_output=True,
        )
        if res.returncode == 0 and res.stdout:
            dst.write_bytes(res.stdout)
            os.chmod(dst, 0o644)
            print(f"  [lib ] a17/{name} <- {img.name} ({len(res.stdout):,} B)")
            return
    raise SystemExit(f"failed to extract /lib64/{name} from donor images")


def set_runpath(elf_path: Path, mode: int) -> None:
    if not elf_path.is_file():
        raise SystemExit(f"missing ELF target: {elf_path}")
    subprocess.run([str(PATCHELF), "--set-rpath", A17_RPATH, str(elf_path)], check=True)
    os.chmod(elf_path, mode)
    print(f"  [rpath] {elf_path.relative_to(ODM)} -> {A17_RPATH}")


def upsert_config(part: str, fname: str, entries: dict[str, str]) -> None:
    cfg = TREE / "config" / f"{part}_{fname}"
    existing: dict[str, str] = {}
    order: list[str] = []
    for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
        key = line.split(None, 1)[0] if line.strip() and not line.startswith("#") else None
        if key:
            if key not in existing:
                order.append(key)
            existing[key] = line
    for key, line in entries.items():
        if key not in existing:
            order.append(key)
        existing[key] = line
    cfg.write_text("\n".join(existing[k] for k in order) + "\n", encoding="utf-8")
    print(f"  [cfg ] {cfg.name}: upserted {len(entries)} entries")


def main() -> None:
    print("== stage107_a17_private_runpath ==")
    if not PATCHELF.is_file():
        raise SystemExit(f"patchelf missing at {PATCHELF}")
    if not DUMP.is_file():
        raise SystemExit(f"dump.erofs missing at {DUMP}")

    A17_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(A17_DIR, 0o755)

    for name in A17_LIBS:
        dst = A17_DIR / name
        extract_donor_lib(name, dst)
        set_runpath(dst, 0o644)

    for bin_path in TARGET_BINS:
        set_runpath(bin_path, 0o755)

    fc = {"/lib64/a17": "/lib64/a17 u:object_r:vendor_file:s0"}
    fs = {"/lib64/a17": "/lib64/a17 0 2000 0755"}
    for name in A17_LIBS:
        esc_path = f"/lib64/a17/{regex_escape(name)}"
        fc[esc_path] = f"{esc_path} u:object_r:vendor_file:s0"
        fs[f"/lib64/a17/{name}"] = f"/lib64/a17/{name} 0 0 0644"

    upsert_config("odm", "file_contexts", fc)
    upsert_config("odm", "fs_config", fs)
    print("\ndone. Next: python3 v2/scripts/stage90_package.py --skip-zip --parts odm")


if __name__ == "__main__":
    main()
