#!/usr/bin/env python3
"""Stage 108 — restore pristine donor ELFs + isolated LD_LIBRARY_PATH in .rc.

Stage 107 used patchelf --set-rpath (which rewrote ELF program headers,
shifting PT_INTERP after PT_LOAD/PT_TLS) and enabled both root HALs at early
boot, causing a pre-adbd boot hang.

Stage 108 restores untouched donor binaries and untouched donor A17 shared
libraries into /odm/lib64/a17/, passes `setenv LD_LIBRARY_PATH /odm/lib64/a17`
inside the three service stanzas in odm/etc/init/*.rc, and temporarily marks
gameopt `disabled` to safely bisect boot with performance-V5 first.

Run:  python3 v2/scripts/stage108_a17_ldpath_safe.py
Then: python3 v2/scripts/stage90_package.py --skip-zip --parts odm
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
ODM = TREE / "odm"
DUMP = ROM / "tools/bin/dump.erofs"

DONOR_BIN = Path("/tmp/opencode/donor_odm")
DONOR_IMGS = [
    Path("/tmp/opencode/op16_extra/vendor.img"),
    Path("/tmp/opencode/op16_odm/odm.img"),
]

A17_LD_PATH = "/odm/lib64/a17"
A17_DIR = ODM / "lib64/a17"

SERVICE_BINS = [
    "vendor-oplus-hardware-performance-V1-service",
    "vendor.oplus.hardware.gameopt-service",
    "vendor.oplus.hardware.gameinference-service",
]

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

RC_PATCHES: list[tuple[str, str, list[str]]] = [
    (
        "vendor-oplus-hardware-performance-V1-service.rc",
        "oplus.performance.hal.service-1-0",
        [f"    setenv LD_LIBRARY_PATH {A17_LD_PATH}"],
    ),
    (
        "vendor.oplus.hardware.gameopt-service.rc",
        "gameopt_hal_service-1-0",
        [f"    setenv LD_LIBRARY_PATH {A17_LD_PATH}", "    disabled"],
    ),
    (
        "vendor.oplus.hardware.gameinference.rc",
        "gameinference",
        [f"    setenv LD_LIBRARY_PATH {A17_LD_PATH}"],
    ),
]


def extract_donor_lib(name: str, dst: Path) -> None:
    """Extract pristine /lib64/<name> from donor images (no ELF mutation)."""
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


def patch_rc_service_stanza(rc_path: Path, service_name: str, directives: list[str]) -> None:
    """Ensure every directive line is present inside `service <service_name>`."""
    if not rc_path.is_file():
        raise SystemExit(f"missing rc file: {rc_path}")
    lines = rc_path.read_text(encoding="utf-8").splitlines()
    header_prefix = f"service {service_name} "

    start = next((i for i, ln in enumerate(lines) if ln.startswith(header_prefix)), None)
    if start is None:
        raise SystemExit(f"service '{service_name}' not found in {rc_path.name}")

    end = start + 1
    while end < len(lines) and (lines[end].startswith(" ") or lines[end].startswith("\t")):
        end += 1

    stanza = lines[start:end]
    existing = {ln.strip() for ln in stanza}
    added = [d for d in directives if d.strip() not in existing]
    if added:
        new_lines = lines[:end] + added + lines[end:]
        rc_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    print(f"  [rc  ] {rc_path.name} ({service_name}): added {len(added)} directive(s)")


def verify_configs() -> None:
    for cfg_name in ("odm_file_contexts", "odm_fs_config"):
        cfg = TREE / "config" / cfg_name
        text = cfg.read_text(encoding="utf-8", errors="ignore")
        missing = [lib for lib in A17_LIBS if lib not in text and lib.replace("+", "\\+").replace(".", "\\.") not in text]
        if "/lib64/a17" not in text or missing:
            raise SystemExit(f"{cfg_name} missing /lib64/a17 entries: {missing}")
        print(f"  [cfg ] {cfg_name}: verified /lib64/a17 + {len(A17_LIBS)} libs present")


def main() -> None:
    print("== stage108_a17_ldpath_safe ==")
    for name in SERVICE_BINS:
        src = DONOR_BIN / name
        dst = ODM / "bin/hw" / name
        if not src.is_file():
            raise SystemExit(f"missing pristine donor binary: {src}")
        shutil.copy2(src, dst)
        os.chmod(dst, 0o755)
        print(f"  [bin ] {name} restored pristine ({dst.stat().st_size:,} B)")

    A17_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(A17_DIR, 0o755)
    for name in A17_LIBS:
        extract_donor_lib(name, A17_DIR / name)

    for rc_name, svc_name, directives in RC_PATCHES:
        patch_rc_service_stanza(ODM / "etc/init" / rc_name, svc_name, directives)

    verify_configs()
    print("\ndone. Next: python3 v2/scripts/stage90_package.py --skip-zip --parts odm")


if __name__ == "__main__":
    main()
