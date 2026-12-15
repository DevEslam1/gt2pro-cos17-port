#!/usr/bin/env python3
"""Stage 105 — vendor libprocessgroup/libcutils bootfix (logo hang).

Diagnosis from the hanging device (adb available while stuck on logo):
  * vendor.qti.hardware.display.composer-service SIGSEGV in
    snapdragoncolor::StcOrderParserImpl::Init() (libsnapdragoncolor-manager)
    -> SurfaceFlinger has no composer HAL -> boot never completes.
    Chain: STC parser dlopens libsnapdragoncolor-pxlw.so (present in
    odm/lib64) whose NEEDED libprocessgroup.so is absent from the vendor
    namespace -> dlopen fails -> parser dereferences null.
  * vendor-oplus-hardware-performance-V1-service (donor V5 binary):
    CANNOT LINK ... CgroupGetControllerPath (libprocessgroup).
  * vendor.oplus.hardware.gameopt-service (donor V2 binary):
    CANNOT LINK ... atrace_instant_body (libcutils).
  * poweropt-service SIGTRAP in pmCoreThread (same cgroup helper family).

The donor system copies of these libs carry the symbols, but they are
not visible to the vendor/odm linker namespace. The donor *vendor*
image ships vendor-namespace copies (libcutils.so with
atrace_instant_body, libprocessgroup.so with CgroupGetControllerPath) —
plant those into vendor/lib64 (+ build configs).

Then: python3 v2/scripts/stage90_package.py --parts vendor
Flash vendor via fastbootd (adb reboot fastboot from recovery works).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
DUMP = ROM / "tools/bin/dump.erofs"
DONOR_VENDOR_IMG = Path("/tmp/opencode/op16_extra/vendor.img")
LIBS = ["libcutils.so", "libprocessgroup.so"]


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
    print(f"  [cfg ] {cfg.name}: upserted {len(entries)}")


def main() -> None:
    print("== stage105_vendorlibs_bootfix ==")
    dest = TREE / "vendor/lib64"
    for name in LIBS:
        res = subprocess.run([str(DUMP), "--cat", f"--path=/lib64/{name}", str(DONOR_VENDOR_IMG)],
                             capture_output=True)
        if res.returncode != 0 or not res.stdout:
            raise SystemExit(f"cannot extract {name} from donor vendor.img")
        (dest / name).write_bytes(res.stdout)
        os.chmod(dest / name, 0o644)
        print(f"  [lib ] vendor/lib64/{name} ({len(res.stdout):,} B)")
    fc = {f"/lib64/{re.sub(r'([.+*?^$()\\[\\]{}|\\\\])', r'\\\\\\1', n)}":
          f"/lib64/{re.sub(r'([.+*?^$()\\[\\]{}|\\\\])', r'\\\\\\1', n)} u:object_r:vendor_file:s0"
          for n in LIBS}
    fs = {f"/lib64/{n}": f"/lib64/{n} 0 0 0644" for n in LIBS}
    upsert_config("vendor", "file_contexts", fc)
    upsert_config("vendor", "fs_config", fs)
    print("\ndone. Next: python3 v2/scripts/stage90_package.py --parts vendor")


if __name__ == "__main__":
    main()
