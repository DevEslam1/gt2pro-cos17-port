#!/usr/bin/env python3
"""Stage 110 — promote com.oplus.gtmode to priv-app with privapp-permissions.

On-device logcat showed com.oplus.gtmode crashing with:
  SecurityException: getCurrentUser() requires android.permission.INTERACT_ACROSS_USERS
because GTMode.apk resided in my_product/app/GTMode/ (non-privileged) with no
privapp-permissions allowlist.

This stage moves my_product/app/GTMode -> my_product/priv-app/GTMode, adds
my_product/etc/permissions/privapp-permissions-com.oplus.gtmode.xml, and updates
my_product_file_contexts + my_product_fs_config idempotently.

Run:  python3 v2/scripts/stage110_gtmode_privapp.py
Then: python3 v2/scripts/stage90_package.py --skip-zip --parts my_product
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
MY_PROD = TREE / "my_product"

SRC_DIR = MY_PROD / "app/GTMode"
DST_DIR = MY_PROD / "priv-app/GTMode"
PERM_XML = MY_PROD / "etc/permissions/privapp-permissions-com.oplus.gtmode.xml"

PERM_CONTENT = """<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.oplus.gtmode">
        <permission name="android.permission.INTERACT_ACROSS_USERS" />
        <permission name="android.permission.WRITE_SECURE_SETTINGS" />
        <permission name="android.permission.DEVICE_POWER" />
        <permission name="android.permission.SCHEDULE_EXACT_ALARM" />
    </privapp-permissions>
</permissions>
"""


def update_config(fname: str, drop_keys: set[str], upserts: dict[str, str]) -> None:
    cfg = TREE / "config" / f"my_product_{fname}"
    existing: dict[str, str] = {}
    order: list[str] = []
    dropped = 0
    for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
        key = line.split(None, 1)[0] if line.strip() and not line.startswith("#") else None
        if key in drop_keys:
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
    print(f"  [cfg ] {cfg.name}: dropped {dropped}, upserted {len(upserts)}")


def main() -> None:
    print("== stage110_gtmode_privapp ==")
    DST_DIR.parent.mkdir(parents=True, exist_ok=True)
    if SRC_DIR.exists():
        if DST_DIR.exists():
            shutil.rmtree(DST_DIR)
        shutil.move(str(SRC_DIR), str(DST_DIR))
        print("  [mov ] my_product/app/GTMode -> my_product/priv-app/GTMode")
    elif not (DST_DIR / "GTMode.apk").is_file():
        raise SystemExit(f"GTMode.apk missing in both {SRC_DIR} and {DST_DIR}")
    else:
        print("  [ok  ] already at my_product/priv-app/GTMode")

    os.chmod(DST_DIR, 0o755)
    os.chmod(DST_DIR / "GTMode.apk", 0o644)

    PERM_XML.parent.mkdir(parents=True, exist_ok=True)
    PERM_XML.write_text(PERM_CONTENT, encoding="utf-8")
    os.chmod(PERM_XML, 0o644)
    print(f"  [xml ] {PERM_XML.relative_to(ROM)}")

    update_config(
        "file_contexts",
        {"/app/GTMode", r"/app/GTMode/GTMode\.apk"},
        {
            "/priv-app/GTMode": "/priv-app/GTMode u:object_r:system_file:s0",
            r"/priv-app/GTMode/GTMode\.apk": r"/priv-app/GTMode/GTMode\.apk u:object_r:system_file:s0",
            r"/etc/permissions/privapp-permissions-com\.oplus\.gtmode\.xml":
                r"/etc/permissions/privapp-permissions-com\.oplus\.gtmode\.xml u:object_r:system_file:s0",
        },
    )
    update_config(
        "fs_config",
        {"/app/GTMode", "/app/GTMode/GTMode.apk"},
        {
            "/priv-app/GTMode": "/priv-app/GTMode 0 0 0755",
            "/priv-app/GTMode/GTMode.apk": "/priv-app/GTMode/GTMode.apk 0 0 0644",
            "/etc/permissions/privapp-permissions-com.oplus.gtmode.xml":
                "/etc/permissions/privapp-permissions-com.oplus.gtmode.xml 0 0 0644",
        },
    )
    print("\ndone. Next: python3 v2/scripts/stage90_package.py --skip-zip --parts my_product")


if __name__ == "__main__":
    main()
