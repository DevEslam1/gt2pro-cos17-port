#!/usr/bin/env python3
"""Stage 106 — remove VNDK v32-shadowing A17 libs from vendor and odm.

Offline ELF/VNDK audit showed two separate boot-breaking VNDK shadows:
  1. Stage 105 planted Android 17 vendor/lib64/{libcutils,libprocessgroup}.so,
     which shadow /apex/com.android.vndk.v32/lib64/ and reference C++ symbols
     (e.g. __libcpp_verbose_abort, __hash_memory, WriteStringToFd) absent
     from VNDK v32 libc++.so/libbase.so, breaking vendor services (including
     USB HAL, leaving the device off USB/ADB).
  2. Stage 103 planted Android 17 odm/lib64/libtinyxml2.so (150,944 B), which
     shadowed VNDK v32 libtinyxml2.so (79,432 B). GT2 stock has no
     libtinyxml2.so in odm or vendor; libsnapdragoncolor-manager.so (composer)
     links VNDK v32 libtinyxml2.so, causing StcOrderParserImpl::Init() SIGSEGV.

Run:  python3 v2/scripts/stage106_vndk_shadow_bootfix.py
Then: python3 v2/scripts/stage90_package.py --skip-zip --parts odm,vendor
"""
from __future__ import annotations

from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"

REMOVE_LIBS = [
    TREE / "vendor/lib64/libcutils.so",
    TREE / "vendor/lib64/libprocessgroup.so",
    TREE / "odm/lib64/libtinyxml2.so",
]

CONFIG_DROPS: list[tuple[str, str, tuple[str, ...]]] = [
    ("vendor", "file_contexts", ("/lib64/libcutils", "/lib64/libprocessgroup")),
    ("vendor", "fs_config", ("/lib64/libcutils.so", "/lib64/libprocessgroup.so")),
    ("odm", "file_contexts", ("/lib64/libtinyxml2",)),
    ("odm", "fs_config", ("/lib64/libtinyxml2.so",)),
]


def drop_config_entries(part: str, fname: str, needles: tuple[str, ...]) -> None:
    """Drop non-comment lines whose path token matches any prefix in needles."""
    cfg = TREE / "config" / f"{part}_{fname}"
    if not cfg.is_file():
        print(f"  [skip] missing {cfg.relative_to(ROM)}")
        return
    lines = cfg.read_text(encoding="utf-8", errors="ignore").splitlines()
    kept: list[str] = []
    removed = 0
    for line in lines:
        token = line.split(None, 1)[0] if line.strip() and not line.startswith("#") else ""
        if any(token.startswith(n) for n in needles):
            removed += 1
            continue
        kept.append(line)
    if removed:
        cfg.write_text("\n".join(kept) + "\n", encoding="utf-8")
    print(f"  [cfg ] {cfg.name}: removed {removed} line(s)")


def main() -> None:
    print("== stage106_vndk_shadow_bootfix ==")
    for path in REMOVE_LIBS:
        if path.exists() or path.is_symlink():
            path.unlink()
            print(f"  [del ] {path.relative_to(ROM)}")
        else:
            print(f"  [skip] already absent: {path.relative_to(ROM)}")

    for part, fname, needles in CONFIG_DROPS:
        drop_config_entries(part, fname, needles)

    print("\ndone. Next: python3 v2/scripts/stage90_package.py --skip-zip --parts odm,vendor")


if __name__ == "__main__":
    main()
