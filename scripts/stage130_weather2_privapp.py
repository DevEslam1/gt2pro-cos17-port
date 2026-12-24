#!/usr/bin/env python3
"""Stage 130 — promote com.coloros.weather2 (OppoWeather2) from del-app to
priv-app with privapp-permissions for com.oplus.permission.safe.ASSISTANT.

On-device logcat showed com.coloros.weather2 (installed as a user app from
my_stock/del-app/OppoWeather2/) being denied Pantanal widget IPC:
  Permission Denial: opening provider com.pantanal.server.decision.result.DecisionProvider
  from com.coloros.weather2 requires com.oplus.permission.safe.ASSISTANT
and returning `pullCommand, result.byteArray is null` for both
WeatherSeedlingCardWidgetProvider and WeatherQuickCardWidgetProvider.

Moves my_stock/del-app/OppoWeather2 -> my_stock/priv-app/OppoWeather2, adds
my_stock/etc/permissions/privapp-permissions-com.coloros.weather2.xml, and
updates my_stock_file_contexts + my_stock_fs_config idempotently.

Usage:
    python3 v2/scripts/stage130_weather2_privapp.py
    python3 v2/scripts/stage130_weather2_privapp.py --check
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
MY_STOCK = TREE / "my_stock"

SRC_DIR = MY_STOCK / "del-app/OppoWeather2"
DST_DIR = MY_STOCK / "priv-app/OppoWeather2"
PERM_XML = MY_STOCK / "etc/permissions/privapp-permissions-com.coloros.weather2.xml"

PERM_CONTENT = """<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.coloros.weather2">
        <permission name="com.oplus.permission.safe.ASSISTANT" />
    </privapp-permissions>
</permissions>
"""


def update_config(fname: str, drop_keys: set[str], upserts: dict[str, str]) -> None:
    cfg = TREE / "config" / f"my_stock_{fname}"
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


def check() -> None:
    assert not SRC_DIR.exists(), f"stale source dir still exists: {SRC_DIR}"
    assert (DST_DIR / "OppoWeather2.apk").is_file(), f"missing {DST_DIR / 'OppoWeather2.apk'}"
    assert PERM_XML.is_file(), f"missing {PERM_XML}"
    txt = PERM_XML.read_text(encoding="utf-8")
    ET.fromstring(txt)
    assert "com.oplus.permission.safe.ASSISTANT" in txt
    fc = (TREE / "config/my_stock_file_contexts").read_text(encoding="utf-8")
    fs = (TREE / "config/my_stock_fs_config").read_text(encoding="utf-8")
    assert "/priv-app/OppoWeather2/OppoWeather2\\.apk" in fc
    assert "/priv-app/OppoWeather2/OppoWeather2.apk" in fs
    assert "/del-app/OppoWeather2" not in fs
    print("  [OK] OppoWeather2 promoted to my_stock/priv-app with safe.ASSISTANT allowlist")
    print("stage130 --check PASS")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    print("== stage130_weather2_privapp ==")
    if args.check:
        check()
        return

    DST_DIR.parent.mkdir(parents=True, exist_ok=True)
    if SRC_DIR.exists():
        if DST_DIR.exists():
            shutil.rmtree(DST_DIR)
        shutil.move(str(SRC_DIR), str(DST_DIR))
        print("  [mov ] my_stock/del-app/OppoWeather2 -> my_stock/priv-app/OppoWeather2")
    elif not (DST_DIR / "OppoWeather2.apk").is_file():
        raise SystemExit(f"OppoWeather2.apk missing in both {SRC_DIR} and {DST_DIR}")
    else:
        print("  [ok  ] already at my_stock/priv-app/OppoWeather2")

    os.chmod(DST_DIR, 0o755)
    os.chmod(DST_DIR / "OppoWeather2.apk", 0o644)

    PERM_XML.parent.mkdir(parents=True, exist_ok=True)
    PERM_XML.write_text(PERM_CONTENT, encoding="utf-8")
    os.chmod(PERM_XML, 0o644)
    print(f"  [xml ] {PERM_XML.relative_to(ROM)}")

    update_config(
        "file_contexts",
        {"/del-app/OppoWeather2", r"/del-app/OppoWeather2/OppoWeather2\.apk"},
        {
            "/priv-app/OppoWeather2": "/priv-app/OppoWeather2 u:object_r:system_file:s0",
            r"/priv-app/OppoWeather2/OppoWeather2\.apk": r"/priv-app/OppoWeather2/OppoWeather2\.apk u:object_r:system_file:s0",
            r"/etc/permissions/privapp-permissions-com\.coloros\.weather2\.xml":
                r"/etc/permissions/privapp-permissions-com\.coloros\.weather2\.xml u:object_r:system_file:s0",
        },
    )
    update_config(
        "fs_config",
        {"/del-app/OppoWeather2", "/del-app/OppoWeather2/OppoWeather2.apk"},
        {
            "/priv-app/OppoWeather2": "/priv-app/OppoWeather2 0 0 0755",
            "/priv-app/OppoWeather2/OppoWeather2.apk": "/priv-app/OppoWeather2/OppoWeather2.apk 0 0 0644",
            "/etc/permissions/privapp-permissions-com.coloros.weather2.xml":
                "/etc/permissions/privapp-permissions-com.coloros.weather2.xml 0 0 0644",
        },
    )

    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["130_weather2_privapp"] = (
        "done (moved my_stock/del-app/OppoWeather2 -> my_stock/priv-app/OppoWeather2 + "
        "privapp-permissions-com.coloros.weather2.xml granting com.oplus.permission.safe.ASSISTANT "
        "for Pantanal weather widget/seedling IPC; updated my_stock fs_config/file_contexts)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("stage130 applied and STATE.json updated.")


if __name__ == "__main__":
    main()
